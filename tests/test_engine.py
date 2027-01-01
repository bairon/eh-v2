from __future__ import annotations

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from eh.choices import AskChoice, AskYesNo, ChoiceOption
from eh.data.board import BOARD_LOCATIONS, GATE_SPAWN_LOCATIONS, LOCATIONS_BY_ID, PORTAL_OMEN_BY_LOCATION
from eh.data.investigators import INVESTIGATORS
from eh.engine import EventBus, GameCatalog, GameCtx, GameEngine, emit
from eh.events import BeforeSkillTest, NoteEvent
from eh.model import GameState, Investigator
from eh.render_ru import format_world_map
from eh.rules.ancients import ANCIENT_ONES
from eh.rules.session import create_game, create_solo_akachi_vs_azathoth, create_solo_game
from eh.serialization import save_game, state_from_dict, state_to_dict


class TestEngineCore(unittest.TestCase):
    def test_all_36_board_locations_have_reciprocal_routes(self) -> None:
        self.assertEqual(36, len(BOARD_LOCATIONS))
        for loc in BOARD_LOCATIONS:
            for nb_id in loc.train + loc.ship + loc.uncharted:
                self.assertIn(nb_id, LOCATIONS_BY_ID, f"Unknown neighbor {nb_id} from {loc.id}")
                self.assertIn(loc.id, LOCATIONS_BY_ID[nb_id].neighbors(), f"Non-reciprocal route {loc.id} -> {nb_id}")

    def test_event_bus_modify_and_react_with_yield_ask(self) -> None:
        bus = EventBus()
        seen: list[str] = []

        @bus.modify(BeforeSkillTest, priority=10)
        def _boost(ctx, ev: BeforeSkillTest) -> BeforeSkillTest:
            ev.bonus_dice += 2
            return ev

        @bus.react(NoteEvent, priority=10)
        def _on_note(ctx, ev: NoteEvent):
            ans = yield AskYesNo("Подтвердить заметку?")
            seen.append(f"{ev.text_ru}:{ans}")

        state = GameState(
            seed=1, ancient_id="azathoth", ancient_name_ru="Азатот", doom=0, max_doom=15,
            omen_index=0, elder_tokens_on_omen=1, mysteries_to_win=3,
            inv=Investigator("akachi", "Акачи", "Зов", "location15", 5, 5, 5, 5, {"lore": 4}),
        )
        ctx = GameCtx(state=state, catalog=GameCatalog(), bus=bus, rng=random.Random(1))
        bst = bus.apply_modifiers(ctx, BeforeSkillTest("lore", 4, 0, (5, 6), "test"))
        self.assertEqual(6, bst.dice_pool)

        def root():
            yield from emit(ctx, NoteEvent("привет"))

        eng = GameEngine(ctx, root())
        ask = eng.start()
        self.assertIsInstance(ask, AskYesNo)
        self.assertEqual([], seen)
        eng.answer(True)
        self.assertTrue(eng.finished)
        self.assertEqual(["привет:True"], seen)

    def test_deterministic_replay_restores_exact_state_and_log(self) -> None:
        from eh.bot import SoloBot

        eng1 = create_solo_akachi_vs_azathoth(seed=7)
        bot = SoloBot(seed=77)
        ask = eng1.start()
        for _ in range(15):
            if ask is None or eng1.finished:
                break
            ask = eng1.answer(bot.decide(ask, eng1.state))

        hist = list(eng1.ctx.answer_history)
        eng2 = create_solo_akachi_vs_azathoth(seed=7)
        eng2.ctx.answer_history = list(hist)
        # Construct fresh engine with saved answer history
        from eh.rules.session import _setup_and_run_game
        eng_replayed = GameEngine(eng2.ctx, _setup_and_run_game(eng2.ctx))

        self.assertEqual(eng1.state.doom, eng_replayed.state.doom)
        self.assertEqual(eng1.state.omen_index, eng_replayed.state.omen_index)
        self.assertEqual(eng1.state.inv.hp, eng_replayed.state.inv.hp)
        self.assertEqual(eng1.state.inv.sanity, eng_replayed.state.inv.sanity)
        self.assertEqual(eng1.state.inv.location, eng_replayed.state.inv.location)
        self.assertEqual(eng1.state.log, eng_replayed.state.log)
        self.assertEqual(eng1.current_ask, eng_replayed.current_ask)

    def test_create_solo_game_supports_all_four_investigators_and_difficulties(self) -> None:
        expected = {
            "akachi": ("Акачи Оньеле", "location15", 5, 7, 19),
            "diana": ("Диана Стэнли", "location07", 7, 5, 19),
            "lily": ("Лилия Чен", "shanghai", 6, 6, 19),
            "charlie": ("Чарли Кейн", "sanfrancisco", 4, 8, 19),
        }
        self.assertEqual(12, len(INVESTIGATORS), "All 12 core investigators should be registered")
        self.assertEqual(4, len(ANCIENT_ONES), "All 4 Ancient Ones should be registered")
        for inv_id, (name_ru, start_loc, max_hp, max_san, max_doom) in expected.items():
            eng = create_solo_game(seed=10, investigator_id=inv_id, difficulty="normal")
            eng.start()
            inv = eng.state.inv
            self.assertEqual(name_ru, inv.name_ru)
            self.assertEqual(start_loc, inv.location)
            self.assertEqual(max_hp, inv.max_hp)
            self.assertEqual(max_san, inv.max_sanity)
            self.assertEqual(max_doom, eng.state.max_doom)
            self.assertGreaterEqual(len(eng.state.log), 1)

        eng_easy = create_solo_game(seed=1, investigator_id="akachi", difficulty="easy")
        self.assertEqual(21, eng_easy.state.max_doom)
        eng_hard = create_solo_game(seed=1, investigator_id="akachi", difficulty="hard")
        self.assertEqual(15, eng_hard.state.max_doom)

    def test_format_world_map_shows_all_36_locations_and_active_markers(self) -> None:
        eng = create_solo_game(seed=5, investigator_id="diana")
        eng.start()
        m = eng.state.active_mystery
        if m:
            m.token_location = "tunguska"
        txt = format_world_map(eng.ctx)
        self.assertIn("КАРТА МИРА (36 локаций)", txt)
        self.assertIn("[ВЫ]", txt)
        self.assertIn("Панама", txt)
        self.assertIn("Тунгуска", txt)
        self.assertIn("[ЭКСП]", txt)
        self.assertIn("Соседние переходы", txt)
        # Every single board location name appears on the map
        for loc in BOARD_LOCATIONS:
            self.assertIn(loc.name_ru, txt, f"Location {loc.name_ru} missing from map")

    def test_gates_only_ever_open_in_the_nine_named_portal_cities(self) -> None:
        from eh.bot import SoloBot
        from eh.rules.mythos import _open_random_gate
        from eh.rules.session import create_event_bus
        from eh.model import Gate

        expected_cities = {"sydney", "buenosaires", "london", "shanghai", "arkham", "sanfrancisco", "tokyo", "istanbul", "rome"}
        self.assertEqual(expected_cities, set(GATE_SPAWN_LOCATIONS))
        self.assertEqual(expected_cities, set(PORTAL_OMEN_BY_LOCATION.keys()))
        for cid in GATE_SPAWN_LOCATIONS:
            self.assertEqual("city", LOCATIONS_BY_ID[cid].space, f"Gate location {cid} must be a named city")

        # Run 30 full solo games and assert NO gate EVER opens outside the 9 named cities (never location02!)
        for seed in range(1, 31):
            eng = create_solo_game(seed=seed, investigator_id="akachi")
            bot = SoloBot(seed=seed + 1000)
            ask = eng.start()
            for _ in range(400):
                if ask is None or eng.finished:
                    break
                ask = eng.answer(bot.decide(ask, eng.state))
            for ev in eng.ctx.events:
                if type(ev).__name__ == "GateOpened":
                    self.assertIn(ev.location, expected_cities, f"Gate opened outside 9 portal cities: {ev.location}")
                    self.assertEqual(PORTAL_OMEN_BY_LOCATION[ev.location], ev.omen)

        # When all 9 portal cities are already occupied, opening another gate increases Doom by +1 instead of spawning in location02
        eng_full = create_solo_game(seed=1, investigator_id="akachi")
        eng_full.start()
        eng_full.state.gates = [Gate(loc, PORTAL_OMEN_BY_LOCATION[loc]) for loc in GATE_SPAWN_LOCATIONS]
        eng_full.state.monsters.clear()
        doom_before = eng_full.state.doom
        eng_full2 = GameEngine(eng_full.ctx, _open_random_gate(eng_full.ctx, spawn_m=True))
        eng_full2.start()
        self.assertEqual(doom_before + 1, eng_full.state.doom, "Full 9 portal cities must add +1 doom per EH rules")
        self.assertEqual(expected_cities, {g.location for g in eng_full.state.gates})

    def test_multi_investigator_setup_and_json_save_load_roundtrip(self) -> None:
        import tempfile
        from pathlib import Path
        from eh.bot import SoloBot
        from eh.rules.session import load_game

        eng = create_game(seed=42, investigator_ids=("akachi", "diana"), ancient_id="cthulhu", difficulty="normal")
        self.assertEqual(2, len(eng.state.investigators))
        self.assertEqual(1, eng.state.half_ic_count)
        self.assertEqual(4, eng.state.monster_limit)
        self.assertEqual("Ктулху", eng.state.ancient_name_ru)

        bot = SoloBot(seed=99)
        ask = eng.start()
        for _ in range(18):
            if ask is None or eng.finished:
                break
            ask = eng.answer(bot.decide(ask, eng.state))

        # Round-trip GameState dict serialization
        d = state_to_dict(eng.state)
        st_copy = state_from_dict(d)
        self.assertEqual(eng.state.doom, st_copy.doom)
        self.assertEqual(len(eng.state.investigators), len(st_copy.investigators))
        self.assertEqual(eng.state.log, st_copy.log)

        # Full mid-game save/load to JSON file and continue deterministically
        with tempfile.TemporaryDirectory() as tmp:
            save_file = Path(tmp) / "save_test.json"
            save_game(eng, save_file)
            loaded = load_game(save_file)
            self.assertEqual(eng.current_ask, loaded.current_ask)
            self.assertEqual(eng.state.log, loaded.state.log)
            # Advance both engines 5 more steps -> identical outcome & log!
            a1, a2 = eng.current_ask, loaded.current_ask
            for _ in range(5):
                if a1 is None or a2 is None:
                    break
                r1 = bot.decide(a1, eng.state)
                r2 = bot.decide(a2, loaded.state)
                a1 = eng.answer(r1)
                a2 = loaded.answer(r2)
            self.assertEqual(eng.state.doom, loaded.state.doom)
            self.assertEqual(eng.state.log, loaded.state.log)


if __name__ == "__main__":
    unittest.main()
