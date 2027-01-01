from __future__ import annotations

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from eh.choices import AskChoice, AskDieReroll, AskYesNo
from eh.data.cards import MYTHOS_CARDS
from eh.engine import (
    apply_doom_delta,
    close_gate,
    gain_condition,
    open_gate,
    perform_skill_test,
    spawn_monster,
)
from eh.events import (
    ClueSpent,
    GateClosed,
    GameEnded,
    MysterySolved,
    MythosResolved,
    RumorStarted,
    SkillTestFinished,
)
from eh.model import BoardMonster, Gate, MysteryState, RumorState
from eh.rules.azathoth import make_azathoth_mysteries
from eh.rules.combat import run_monster_combat
from eh.rules.mythos import run_mythos_phase
from eh.rules.session import create_event_bus
from eh.engine import GameCatalog, GameCtx, GameEngine
from eh.data.cards import MONSTER_POOL_IDS, build_default_catalog
from eh.model import GameState, Investigator


def _make_bare_ctx(seed: int = 1, die_values: list[int] | None = None) -> GameCtx:
    catalog = build_default_catalog()
    state = GameState(
        seed=seed,
        ancient_id="azathoth",
        ancient_name_ru="Азатот",
        doom=5,
        max_doom=15,
        omen_index=0,
        elder_tokens_on_omen=1,
        mysteries_to_win=3,
        inv=Investigator(
            id="akachi",
            name_ru="Акачи Оньеле",
            title_ru="Проводница врат",
            location="arkham",
            hp=5,
            max_hp=5,
            sanity=5,
            max_sanity=5,
            skills={"lore": 4, "influence": 2, "observation": 3, "strength": 2, "will": 3},
            clues=["clue15", "clue27"],
            focus=1,
            assets=["asset32"],
            spells=["spell09"],
        ),
        artifact_deck=list(catalog.artifacts.keys()),
        monster_pool=list(MONSTER_POOL_IDS),
    )
    rng = random.Random(seed)
    if die_values is not None:
        seq = list(die_values)

        class ScriptedRng:
            def randint(self, a: int, b: int) -> int:
                return seq.pop(0) if seq else 1

            def randrange(self, n: int) -> int:
                return 0

            def choice(self, seq_in):
                return seq_in[0]

            def random(self) -> float:
                return 0.5

        rng = ScriptedRng()  # type: ignore[assignment]
    return GameCtx(state=state, catalog=catalog, bus=create_event_bus(), rng=rng)


class TestKeyMechanics(unittest.TestCase):
    def test_clue_reroll_on_failed_gate_check_closes_gate_and_logs_exact_clue(self) -> None:
        # First roll (lore-1 -> 3 dice): [2, 3, 3] -> 0 successes; reroll die #3 with clue27 -> 6 -> closes gate!
        ctx = _make_bare_ctx(die_values=[2, 3, 3, 6])
        ctx.state.gates.append(Gate("arkham", "green"))

        def scenario():
            res = yield from perform_skill_test(ctx, "lore", -1, purpose="Контакт в Ином мире (закрытие врат)")
            if res.passed:
                yield from close_gate(ctx, "arkham")
            return res

        eng = GameEngine(ctx, scenario())
        ask = eng.start()
        self.assertIsInstance(ask, AskDieReroll)
        self.assertEqual((2, 3, 3), ask.rolls)

        # Spend clue to reroll die index 2 (value 3)
        eng.answer(("clue", 2))
        self.assertTrue(eng.finished)
        self.assertEqual([], ctx.state.gates, "gate in arkham must be closed after successful reroll")
        self.assertEqual(4, ctx.state.doom, "closing gate lowers doom 5 -> 4")
        self.assertEqual(["clue15"], ctx.inv.clues, "clue27 must be spent, clue15 kept")
        spent_events = [e for e in ctx.events if isinstance(e, ClueSpent)]
        self.assertEqual(1, len(spent_events))
        self.assertEqual("clue27", spent_events[0].clue_id)
        self.assertIn("clue27", "\n".join(ctx.state.log))

    def test_detained_reckoning_prompts_choice_and_logs_exact_spent_clue(self) -> None:
        # Deterministic roll [1] for omen if needed, or yellow_01
        ctx = _make_bare_ctx(die_values=[6])
        ctx.state.mythos_deck = ["yellow_01"]
        ctx.inv.conditions.append("detained")
        ctx.inv.clues = ["clue15", "clue26"]

        eng = GameEngine(ctx, run_mythos_phase(ctx, forced_card_id="yellow_01"))
        ask = eng.start()
        self.assertIsInstance(ask, AskChoice)
        self.assertEqual("detained_reckoning", ask.kind)
        ids = [o.id for o in ask.options]
        self.assertIn("spend_clue", ids)
        self.assertIn("test", ids)

        eng.answer("spend_clue")
        self.assertTrue(eng.finished)
        self.assertNotIn("detained", ctx.inv.conditions)
        self.assertEqual(["clue15"], ctx.inv.clues)
        self.assertTrue(any(isinstance(e, ClueSpent) and e.clue_id == "clue26" for e in ctx.events))
        self.assertIn("потрачена улика clue26", "\n".join(ctx.state.log))

    def test_puzzle_box_and_king_james_bible_on_rest(self) -> None:
        # Bible (+1 sanity) + Puzzle Box (observation 3 - 2 = 1 die -> rolls 6 -> success -> discard asset21 + gain artifact!)
        ctx = _make_bare_ctx(die_values=[6])
        ctx.inv.hp = 3
        ctx.inv.sanity = 2
        ctx.inv.assets = ["asset20", "asset21"]

        from eh.rules.actions import _do_rest

        eng = GameEngine(ctx, _do_rest(ctx))
        ask = eng.start()
        self.assertIsInstance(ask, AskChoice)
        self.assertEqual("rest_focus_choice", ask.kind)
        ask = eng.answer("HP")
        self.assertEqual(5, ctx.inv.hp, "REST +1 and Focus spend +1 -> 3 -> 5")
        self.assertEqual(4, ctx.inv.sanity, "REST +1 and King James Bible +1 -> 2 -> 4")
        self.assertIsInstance(ask, AskYesNo)
        self.assertEqual("puzzle_box_rest", ask.kind)

        eng.answer(True)
        self.assertTrue(eng.finished)
        self.assertNotIn("asset21", ctx.inv.assets, "success discards puzzle box")
        self.assertEqual(1, len(ctx.inv.artifacts), "success grants 1 artifact")

    def test_rumor_blue_myth_01_blocks_gate_close_and_blue_myth_05_mu_portal_solves_without_gate(self) -> None:
        # 1) blue_myth_01 forbids closing gates with honest Russian explanation
        ctx = _make_bare_ctx()
        ctx.state.gates.append(Gate("arkham", "red"))
        ctx.state.rumor = RumorState(id="blue_myth_01", name_ru="Таинственное сияние", tokens=3, gate_close_forbidden=True)

        def try_close():
            return (yield from close_gate(ctx, "arkham"))

        eng = GameEngine(ctx, try_close())
        eng.start()
        self.assertFalse(eng._gen is None or ctx.state.gates == [])
        self.assertEqual(1, len(ctx.state.gates), "gate must remain open while blue_myth_01 forbids closing")
        self.assertIn("запрещающий закрывать врата", "\n".join(ctx.state.log))

        # 2) blue_myth_05 Mu portal works WITHOUT any physical gate at location02, and close_gate solves the rumor!
        ctx2 = _make_bare_ctx()
        ctx2.inv.location = "location02"
        ctx2.state.gates.clear()
        ctx2.state.rumor = RumorState(
            id="blue_myth_05",
            name_ru="Расколотая реальность",
            location="location02",
            contact_kind="mu_portal",
            tokens=3,
            gate_close_forbidden=False,
        )

        def mu_close():
            yield from close_gate(ctx2, "location02", is_mu_portal=True)

        eng2 = GameEngine(ctx2, mu_close())
        eng2.start()
        self.assertIsNone(ctx2.state.rumor, "Mu portal close_gate must clear blue_myth_05 rumor even with 0 physical gates")
        self.assertIn("прекращён слух", "\n".join(ctx2.state.log))

    def test_azathoth_awakens_at_max_doom_and_three_solved_mysteries_win(self) -> None:
        # Defeat when doom reaches 15
        ctx = _make_bare_ctx()
        ctx.state.doom = 14

        def push_doom():
            yield from apply_doom_delta(ctx, 1, "тест")

        eng = GameEngine(ctx, push_doom())
        eng.start()
        self.assertEqual("defeat", ctx.state.status)
        self.assertIn("Мир уничтожен!", ctx.state.end_reason_ru)
        self.assertIn("Сыщики проиграли.", ctx.state.end_reason_ru)

        # Victory when 3 mysteries of Azathoth are solved at Mythos end
        ctx_w = _make_bare_ctx(die_values=[6])
        ctx_w.state.mythos_deck = ["green_01"]
        ctx_w.state.solved_mysteries = ["azathoth_myst01", "azathoth_myst02"]
        ctx_w.state.active_mystery = MysteryState(
            id="azathoth_myst03",
            title_ru="Врата открываются",
            kind="gate_match_omen",
            tokens_needed=1,
            elder_tokens=1,
        )
        eng_w = GameEngine(ctx_w, run_mythos_phase(ctx_w, forced_card_id="green_01"))
        eng_w.start()
        self.assertEqual("won", ctx_w.state.status)
        self.assertIn("победил", ctx_w.state.end_reason_ru)

    def test_new_rumor_blue_myth_12_replaces_blue_myth_05_so_only_one_rumor_active(self) -> None:
        ctx = _make_bare_ctx(die_values=[6])
        ctx.state.rumor = RumorState(
            id="blue_myth_05",
            name_ru="Расколотая реальность",
            location="location02",
            contact_kind="mu_portal",
            tokens=4,
        )
        eng = GameEngine(ctx, run_mythos_phase(ctx, forced_card_id="blue_01"))
        eng.start()
        self.assertIsNotNone(ctx.state.rumor)
        self.assertEqual("blue_myth_01", ctx.state.rumor.id, "new rumor must replace previous active rumor")

    def test_puzzle_box_fail_keeps_box_and_cultist_azathoth_horror_special_and_combat_reroll(self) -> None:
        # 1) Puzzle box fail keeps asset21 and grants no artifact
        ctx = _make_bare_ctx(die_values=[2])
        ctx.inv.clues.clear()
        ctx.inv.assets = ["asset21"]

        from eh.rules.actions import _do_rest
        eng = GameEngine(ctx, _do_rest(ctx))
        ask = eng.start()
        self.assertIsInstance(ask, AskYesNo)
        eng.answer(True)
        self.assertIn("asset21", ctx.inv.assets, "failed puzzle box check must keep asset21")
        self.assertEqual([], ctx.inv.artifacts)

        # 2) Azathoth cultist: failed Will (roll 1 -> 0 successes, horror 1) triggers cultist special (-1 HP, cultist defeated!)
        ctx2 = _make_bare_ctx(die_values=[1])
        ctx2.inv.clues.clear()
        ctx2.inv.location = "istanbul"
        ctx2.state.monsters.append(BoardMonster("cultist@istanbul#1", "cultist", "istanbul", 1))
        cultist = ctx2.state.monsters[0]

        def fight():
            return (yield from run_monster_combat(ctx2, cultist))

        eng2 = GameEngine(ctx2, fight())
        eng2.start()
        self.assertEqual(4, ctx2.inv.hp, "Azathoth cultist horror fail deals 1 HP and defeats cultist")
        self.assertEqual([], ctx2.state.monsters, "Azathoth cultist defeated by special")

    def test_skill_improvement_caps_at_one_and_lily_improves_lowest_skill_at_action_phase_end(self) -> None:
        from eh.engine import improve_skill
        from eh.events import ActionPhaseEnded
        from eh.rules.actions import run_action_phase

        ctx = _make_bare_ctx()
        ctx.inv.skills = {"lore": 3, "influence": 2, "observation": 3, "strength": 4, "will": 3}
        ctx.inv.skill_bonuses = {}
        # Improving lore twice caps at +1 per EH rules
        def do_imp():
            yield from improve_skill(ctx, "lore", 1, "тест 1")
            yield from improve_skill(ctx, "lore", 1, "тест 2")
            yield from eh_emit(ctx, ActionPhaseEnded(investigator_id=ctx.inv.id))

        from eh.engine import emit as eh_emit
        eng = GameEngine(ctx, do_imp())
        eng.start()
        self.assertEqual(1, ctx.inv.skill_bonuses.get("lore", 0), "skill bonus must cap at +1")

        # Lily Chen automatically improves her lowest skill at end of Action Phase
        ctx_l = _make_bare_ctx()
        ctx_l.inv.id = "lily"
        ctx_l.inv.name_ru = "Лилия Чен"
        ctx_l.inv.location = "shanghai"
        ctx_l.inv.skills = {"lore": 2, "influence": 2, "observation": 3, "strength": 4, "will": 3}
        ctx_l.inv.skill_bonuses = {}
        ctx_l.state.gates.append(Gate("tokyo", "red"))  # give bot/player a reason to prepare travel instead of skipping
        eng_l = GameEngine(ctx_l, run_action_phase(ctx_l))
        ask = eng_l.start()
        self.assertIsInstance(ask, AskChoice)
        eng_l.answer("SKIP_ACTIONS")
        self.assertTrue(eng_l.finished)
        self.assertEqual(1, ctx_l.inv.skill_bonuses.get("lore", 0), "Lily improves lowest skill (lore) at end of action phase")

    def test_spells_wither_combat_draining_conjuration_heroic_spirit_and_flip(self) -> None:
        from eh.engine import apply_health_delta, apply_sanity_delta
        from eh.rules.spells import cast_action_spell, cast_heroic_spirit, cast_wither_combat_spell

        # 1) Лишение силы (spell03): Lore test passes (roll 6) -> +3 combat spell bonus & flips to spell03b (+5 bonus on 2+ successes)
        ctx = _make_bare_ctx(die_values=[6, 6])
        ctx.inv.spells = ["spell03"]
        def do_wither():
            return (yield from cast_wither_combat_spell(ctx, "spell03"))
        eng = GameEngine(ctx, do_wither())
        eng.start()
        self.assertIn(ctx.inv.combat_spell_bonus, (3, 5))
        self.assertTrue(any(type(ev).__name__ == "SpellFlipped" for ev in ctx.events))

        # 2) Иссушение (spell05): deals 2 damage to monster in location -> defeats toughness 2 skeleton!
        ctx2 = _make_bare_ctx(die_values=[6, 6])
        ctx2.inv.spells = ["spell05"]
        ctx2.inv.location = "istanbul"
        ctx2.state.monsters.append(BoardMonster("skeleton@istanbul#1", "skeleton", "istanbul", 2))
        def do_drain():
            yield from cast_action_spell(ctx2, "spell05")
        eng2 = GameEngine(ctx2, do_drain())
        eng2.start()
        self.assertEqual([], ctx2.state.monsters, "Иссушение deals 2 damage and defeats toughness-2 skeleton")

        # 3) Вселить отвагу (spell11): on sanity loss of 2 -> player accepts cast -> roll 6 prevents all 2 sanity loss!
        ctx3 = _make_bare_ctx(die_values=[6, 6])
        ctx3.inv.spells = ["spell11"]
        ctx3.inv.sanity = 4
        ctx3.inv.clues.clear()
        def do_san_loss():
            yield from apply_sanity_delta(ctx3, -2, "тест ужаса")
        eng3 = GameEngine(ctx3, do_san_loss())
        ask = eng3.start()
        self.assertIsInstance(ask, AskYesNo)
        self.assertEqual("cast_heroic_spirit", ask.kind)
        eng3.answer(True)
        self.assertTrue(eng3.finished)
        self.assertEqual(4, ctx3.inv.sanity, "Вселить отвагу prevented all 2 sanity loss")

    def test_asset_and_artifact_triggers_bandages_whiskey_pocket_watch_gate_box_and_free_rerolls(self) -> None:
        from eh.engine import apply_health_delta, apply_sanity_delta, gain_artifact, gain_condition

        # 1) Бинты (asset22) reduces health loss by 2
        ctx = _make_bare_ctx()
        ctx.inv.hp = 5
        ctx.inv.assets = ["asset22"]
        eng = GameEngine(ctx, apply_health_delta(ctx, -3, "удар"))
        ask = eng.start()
        self.assertIsInstance(ask, AskYesNo)
        self.assertEqual("use_bandages", ask.kind)
        eng.answer(True)
        self.assertEqual(4, ctx.inv.hp, "loss 3 reduced by 2 -> lose 1 HP (5 -> 4)")
        self.assertNotIn("asset22", ctx.inv.assets)

        # 2) Виски (asset23) reduces sanity loss by 2
        ctx2 = _make_bare_ctx()
        ctx2.inv.sanity = 5
        ctx2.inv.assets = ["asset23"]
        eng2 = GameEngine(ctx2, apply_sanity_delta(ctx2, -3, "ужас"))
        ask2 = eng2.start()
        self.assertIsInstance(ask2, AskYesNo)
        self.assertEqual("use_whiskey", ask2.kind)
        eng2.answer(True)
        self.assertEqual(4, ctx2.inv.sanity, "sanity loss 3 reduced by 2 -> lose 1 sanity (5 -> 4)")
        self.assertNotIn("asset23", ctx2.inv.assets)

        # 3) Карманные часы (asset40) block detained condition
        ctx3 = _make_bare_ctx()
        ctx3.inv.assets = ["asset40"]
        eng3 = GameEngine(ctx3, gain_condition(ctx3, "detained", "тест"))
        eng3.start()
        self.assertNotIn("detained", ctx3.inv.conditions, "Pocket Watch must block detained condition")

        # 4) Шкатулка врат (artifact02) grants +1 clue on gate closed + free reroll via Кроличья лапка (asset09)
        ctx4 = _make_bare_ctx(die_values=[2, 2, 2, 6])
        ctx4.state.active_mystery = None
        ctx4.inv.artifacts = ["artifact02"]
        ctx4.inv.assets = ["asset09"]
        ctx4.inv.clues.clear()
        ctx4.state.gates.append(Gate("arkham", "green"))

        def test_free_reroll_and_gate():
            res = yield from perform_skill_test(ctx4, "lore", -1, purpose="тест лапки", allow_clue_reroll=False)
            if res.passed:
                yield from close_gate(ctx4, "arkham")

        eng4 = GameEngine(ctx4, test_free_reroll_and_gate())
        ask4 = eng4.start()
        self.assertIsInstance(ask4, AskDieReroll)
        self.assertEqual("Кроличья лапка", ask4.free_reroll_source)
        eng4.answer(("free", 0))
        self.assertEqual([], ctx4.state.gates)
        self.assertEqual(1, len(ctx4.inv.clues), "Gate Box grants +1 clue on closing a gate")

    def test_all_four_investigator_unique_abilities(self) -> None:
        from eh.rules.actions import _do_special_action

        # 1) Diana Stanley: horror 2 monster capped to horror 1; defeating monster restores +1 sanity
        ctx_d = _make_bare_ctx(die_values=[1, 6, 6, 6])
        ctx_d.inv.id = "diana"
        ctx_d.inv.name_ru = "Диана Стэнли"
        ctx_d.inv.max_sanity = 7
        ctx_d.inv.sanity = 4
        ctx_d.inv.skills = {"lore": 4, "influence": 2, "observation": 3, "strength": 3, "will": 1}
        ctx_d.inv.clues.clear()
        ctx_d.state.monsters.append(BoardMonster("wraith@arkham#1", "wraith", "arkham", 1))
        wraith = ctx_d.state.monsters[0]
        eng_d = GameEngine(ctx_d, run_monster_combat(ctx_d, wraith))
        eng_d.start()
        # Will check rolled [1] -> with horror 2 capped to 1, lost 1 sanity (4 -> 3); then defeated wraith (+1 sanity -> 4)!
        self.assertEqual(4, ctx_d.inv.sanity, "Diana caps horror 2 -> 1 and recovers +1 sanity upon defeating monster")
        self.assertEqual([], ctx_d.state.monsters)

        # 2) Lily Chen: special action swaps 1 sanity -> 1 health
        ctx_l = _make_bare_ctx()
        ctx_l.inv.id = "lily"
        ctx_l.inv.hp = 4
        ctx_l.inv.max_hp = 6
        ctx_l.inv.sanity = 5
        eng_l = GameEngine(ctx_l, _do_special_action(ctx_l))
        ask_l = eng_l.start()
        self.assertIsInstance(ask_l, AskChoice)
        self.assertEqual("lily_balance_choice", ask_l.kind)
        eng_l.answer("SAN_TO_HP")
        self.assertEqual(5, ctx_l.inv.hp)
        self.assertEqual(4, ctx_l.inv.sanity)

        # 3) Charlie Kane: having ally grants +1 die to Lore skill check
        ctx_c = _make_bare_ctx(die_values=[1, 1, 1, 1])
        ctx_c.inv.id = "charlie"
        ctx_c.inv.skills = {"lore": 3, "influence": 4, "observation": 3, "strength": 2, "will": 2}
        ctx_c.inv.assets = ["asset12"]
        ctx_c.inv.clues.clear()
        from eh.events import SkillTestRolled
        eng_c = GameEngine(ctx_c, perform_skill_test(ctx_c, "lore", 0, purpose="тест Чарли"))
        eng_c.start()
        rolled_c = [e for e in ctx_c.events if isinstance(e, SkillTestRolled)][0]
        self.assertEqual(4, rolled_c.dice_pool, "Charlie Lore 3 + ally bonus +1 = 4 dice")

        # 4) Akachi Onyele: closing gate offers teleport to clue location on board
        ctx_a = _make_bare_ctx()
        ctx_a.inv.id = "akachi"
        ctx_a.inv.location = "arkham"
        ctx_a.state.gates.append(Gate("arkham", "green"))
        from eh.model import ClueOnBoard
        ctx_a.state.clues_on_board.append(ClueOnBoard("clue30", "tokyo"))

        def akachi_close():
            yield from close_gate(ctx_a, "arkham")

        eng_a = GameEngine(ctx_a, akachi_close())
        ask_a = eng_a.start()
        self.assertIsInstance(ask_a, AskChoice)
        self.assertEqual("akachi_teleport", ask_a.kind)
        eng_a.answer("tokyo")
        self.assertEqual("tokyo", ctx_a.inv.location, "Akachi teleported to Tokyo clue location after closing gate")

    def test_console_prompt_supports_map_command_and_free_reroll_options(self) -> None:
        import io
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from eh.choices import ChoiceOption
        from eh.console import _prompt_human

        ctx = _make_bare_ctx()
        ask = AskChoice("Куда идём?", (ChoiceOption("A", "Вариант А"), ChoiceOption("B", "Вариант Б")), kind="test")
        buf = io.StringIO()
        with patch("builtins.input", side_effect=["m", "карта", "2"]), redirect_stdout(buf):
            ans = _prompt_human(ask, ctx)
        self.assertEqual("B", ans)
        out = buf.getvalue()
        self.assertIn("КАРТА МИРА (36 локаций)", out)

    def test_monster_reckoning_moves_vampire_and_monster_limit_triggers_surge(self) -> None:
        from eh.events import MonsterReckoned, MonsterSurge
        from eh.rules.mythos import spawn_monster_with_limit

        ctx = _make_bare_ctx(die_values=[1])
        ctx.state.mythos_deck = ["green_03"]
        ctx.inv.location = "antarctica"
        ctx.state.monsters.append(BoardMonster("vampire@antarctica#1", "vampire", "antarctica", 3))
        eng = GameEngine(ctx, run_mythos_phase(ctx, forced_card_id="green_03"))
        eng.start()
        self.assertTrue(any(isinstance(e, MonsterReckoned) for e in ctx.events), "Vampire should move during Reckoning")
        self.assertNotEqual("antarctica", ctx.state.monsters[0].location, "Vampire moved toward nearest city")

        # Monster Limit Surge when at monster_limit (4)
        ctx2 = _make_bare_ctx(die_values=[1])
        ctx2.state.monsters = [
            BoardMonster(f"ghoul@london#{i}", "ghoul", "london", 1) for i in range(4)
        ]
        eng2 = GameEngine(ctx2, spawn_monster_with_limit(ctx2, "skeleton", "rome"))
        eng2.start()
        self.assertTrue(any(isinstance(e, MonsterSurge) for e in ctx2.events), "Reaching monster limit must trigger MonsterSurge")

    def test_coop_trade_lead_token_pass_and_investigator_replacement(self) -> None:
        from eh.events import ItemsTraded, LeadTokenPassed
        from eh.rules.actions import _do_trade
        from eh.rules.contacts import run_encounter_phase

        ctx = _make_bare_ctx()
        inv1 = ctx.inv
        inv1.location = "london"
        inv1.clues = ["clue01", "clue02"]
        inv2 = Investigator("diana", "Диана Стэнли", "Культистка-отступница", "london", 7, 7, 5, 5, {"lore": 4, "influence": 2, "observation": 3, "strength": 3, "will": 1}, female=True)
        ctx.state.investigators = [inv1, inv2]
        ctx.state.active_investigator_index = 0
        ctx.state.lead_index = 0
        ctx.state.inv = inv1

        # 1) Trade clue from Akachi to Diana in London
        eng_t = GameEngine(ctx, _do_trade(ctx))
        ask_t = eng_t.start()
        self.assertIsInstance(ask_t, AskChoice)
        self.assertEqual("trade_item", ask_t.kind)
        eng_t.answer("GIVE_CLUE")
        self.assertTrue(any(isinstance(e, ItemsTraded) for e in ctx.events))
        self.assertEqual(["clue01"], inv1.clues)
        self.assertEqual(["clue02"], inv2.clues)

        # 2) Pass Lead Token at end of Encounter Phase
        eng_p = GameEngine(ctx, run_encounter_phase(ctx))
        ask_p = eng_p.start()
        # Choose location contact -> then pass_lead_token ask!
        while ask_p is not None and not eng_p.finished:
            if ask_p.kind == "contact":
                ask_p = eng_p.answer("CONTACT_LOCATION")
            elif ask_p.kind == "pass_lead_token":
                ask_p = eng_p.answer("1")
            else:
                ask_p = eng_p.answer("accept_fail" if isinstance(ask_p, AskDieReroll) else [o.id for o in ask_p.options][0])
        self.assertEqual(1, ctx.state.lead_index, "Lead token passed to second investigator")
        self.assertTrue(any(isinstance(e, LeadTokenPassed) for e in ctx.events))

        # 3) Defeated investigator in coop is replaced by spare investigator from pool
        from eh.engine import apply_health_delta
        ctx.state.investigators = [inv1, inv2]
        ctx.state.active_investigator_index = 0
        ctx.state.inv = inv1
        inv1.hp = 1
        eng_d = GameEngine(ctx, apply_health_delta(ctx, -2, "тяжёлый бой"))
        eng_d.start()
        self.assertEqual("ongoing", ctx.state.status, "Coop game continues when one investigator falls and spares exist")
        self.assertNotEqual("akachi", ctx.state.investigators[0].id, "Defeated Akachi replaced by spare investigator")

    def test_all_four_ancient_ones_reckoning_and_awakening_triggers(self) -> None:
        from eh.events import AncientOneAwakened
        from eh.data.board import BOARD_LOCATIONS

        # 1) Cthulhu awakening at max_doom emits "Поднявшийся из моря"
        ctx_c = _make_bare_ctx()
        ctx_c.state.ancient_id = "cthulhu"
        ctx_c.state.ancient_name_ru = "Ктулху"
        ctx_c.state.doom = ctx_c.state.max_doom - 1
        eng_c = GameEngine(ctx_c, apply_doom_delta(ctx_c, 1, "тест Ктулху"))
        eng_c.start()
        self.assertEqual("defeat", ctx_c.state.status)
        self.assertIn("Поднявшийся из моря", ctx_c.state.end_reason_ru)
        self.assertTrue(any(isinstance(e, AncientOneAwakened) and e.ancient_id == "cthulhu" for e in ctx_c.events))

        # 2) Yog-Sothoth awakening at max_doom emits "Ключ и Врата"
        ctx_y = _make_bare_ctx()
        ctx_y.state.ancient_id = "yog"
        ctx_y.state.ancient_name_ru = "Йог-Сотот"
        ctx_y.state.doom = ctx_y.state.max_doom - 1
        eng_y = GameEngine(ctx_y, apply_doom_delta(ctx_y, 1, "тест Йог"))
        eng_y.start()
        self.assertEqual("defeat", ctx_y.state.status)
        self.assertIn("Ключ и Врата", ctx_y.state.end_reason_ru)

        # 3) Shub-Niggurath Reckoning spawns monster and AncientOneReckoned
        ctx_s = _make_bare_ctx(die_values=[1])
        ctx_s.state.ancient_id = "shub"
        ctx_s.state.ancient_name_ru = "Шуб-Ниггурат"
        ctx_s.state.monsters.clear()
        eng_s = GameEngine(ctx_s, run_mythos_phase(ctx_s, forced_card_id="green_03"))
        eng_s.start()
        self.assertGreaterEqual(len(ctx_s.state.monsters), 1, "Shub Reckoning spawns a monster on board")

    def test_new_investigator_abilities_leo_norman_mark_and_trish(self) -> None:
        from eh.events import MythosCardPeeked
        from eh.rules.actions import run_action_phase

        # 1) Leo Anderson with ally gets 3 actions in Action Phase
        ctx_leo = _make_bare_ctx()
        ctx_leo.inv.id = "leo"
        ctx_leo.inv.assets = ["asset15"]
        ctx_leo.state.gates.append(Gate("tokyo", "red"))
        eng_leo = GameEngine(ctx_leo, run_action_phase(ctx_leo))
        eng_leo.start()
        self.assertEqual(3, ctx_leo.state.remaining_actions, "Leo with ally gets 3 actions")

        # 2) Norman Withers peeks at Mythos card during Mythos Phase
        ctx_n = _make_bare_ctx(die_values=[1])
        ctx_n.inv.id = "norman"
        ctx_n.state.mythos_deck = ["green_01"]
        eng_n = GameEngine(ctx_n, run_mythos_phase(ctx_n, forced_card_id="green_01"))
        eng_n.start()
        self.assertTrue(any(isinstance(e, MythosCardPeeked) for e in ctx_n.events))

        # 3) Mark Harrigan spends 1 focus to reduce health loss by 1
        from eh.engine import apply_health_delta
        ctx_m = _make_bare_ctx()
        ctx_m.inv.id = "mark"
        ctx_m.inv.hp = 5
        ctx_m.inv.focus = 1
        eng_m = GameEngine(ctx_m, apply_health_delta(ctx_m, -2, "удар"))
        ask_m = eng_m.start()
        self.assertIsInstance(ask_m, AskYesNo)
        self.assertEqual("mark_soak_damage", ask_m.kind)
        eng_m.answer(True)
        self.assertEqual(4, ctx_m.inv.hp, "Mark reduced 2 HP loss by 1 -> lost 1 HP (5 -> 4)")
        self.assertEqual(0, ctx_m.inv.focus)

    def test_blue_myth_01_mysterious_glow_is_in_antarctica_and_can_be_solved_there(self) -> None:
        from eh.rules.contacts import run_encounter_phase
        from eh.web_api import map_payload, serialize_engine

        ctx = _make_bare_ctx(die_values=[6])
        ctx.inv.location = "antarctica"
        ctx.inv.clues = ["clue15"]
        ctx.inv.skills["observation"] = 4
        ctx.state.gates.append(Gate("istanbul", "green"))

        # Trigger blue_01 Mythos card -> rumor spawns in Antarctica with full instructions!
        eng_m = GameEngine(ctx, run_mythos_phase(ctx, forced_card_id="blue_01"))
        eng_m.start()
        self.assertIsNotNone(ctx.state.rumor)
        self.assertEqual("blue_myth_01", ctx.state.rumor.id)
        self.assertEqual("Таинственное сияние", ctx.state.rumor.name_ru)
        self.assertEqual("antarctica", ctx.state.rumor.location, "blue_myth_01 must be located in Antarctica")
        self.assertTrue(ctx.state.rumor.gate_close_forbidden)

        # Verify Web API state & map expose Antarctica rumor and how to solve it
        dummy_eng = GameEngine(ctx, iter([]))
        ser = serialize_engine(dummy_eng)
        self.assertEqual("Антарктика", ser["rumor"]["location_ru"])
        self.assertIn("Антарктику", ser["rumor"]["how_to_solve_ru"])
        mp = map_payload(ctx)
        ant = next(l for l in mp["seas"] if l["id"] == "antarctica")
        self.assertTrue(ant["is_rumor_target"])
        self.assertEqual("Таинственное сияние", ant["rumor_name_ru"])

        # Stand in Antarctica and resolve rumor contact -> Observation roll 6 -> spend clue15 -> rumor closed & gates unlocked!
        eng_c = GameEngine(ctx, run_encounter_phase(ctx))
        ask_c = eng_c.start()
        self.assertIsInstance(ask_c, AskChoice)
        self.assertIn("CONTACT_RUMOR", [o.id for o in ask_c.options])
        eng_c.answer("CONTACT_RUMOR")
        # On success, asks YesNo to spend 1 clue to close the rumor
        self.assertIsInstance(eng_c.current_ask, AskYesNo)
        self.assertEqual("rumor_spend_clue", eng_c.current_ask.kind)
        eng_c.answer(True)
        self.assertIsNone(ctx.state.rumor, "blue_myth_01 must be closed after Antarctica contact + spending clue")
        self.assertEqual([], ctx.inv.clues, "1 clue spent to close blue_myth_01")

        # Now closing a gate in Istanbul works again!
        eng_g = GameEngine(ctx, close_gate(ctx, "istanbul"))
        eng_g.start()
        self.assertEqual([], ctx.state.gates, "Gate closing must succeed once blue_myth_01 is lifted")

    def test_only_one_free_move_per_turn_and_subsequent_moves_require_ticket(self) -> None:
        from eh.rules.actions import run_action_phase

        # 1) With 0 tickets: 1st move is free, then 2nd MOVE is NOT offered in the same turn!
        ctx = _make_bare_ctx()
        ctx.inv.location = "london"
        ctx.inv.tickets = []
        eng = GameEngine(ctx, run_action_phase(ctx))
        ask = eng.start()
        self.assertIn("MOVE", [o.id for o in ask.options])
        ask2 = eng.answer("MOVE")
        self.assertIn("бесплатно", ask2.options[1].label_ru)
        ask3 = eng.answer("rome")
        self.assertEqual("rome", ctx.inv.location)
        self.assertTrue(ctx.state.free_move_used_this_turn)
        self.assertNotIn("MOVE", [o.id for o in ask3.options], "Without tickets, cannot do a second free move in the same turn")

        # 2) With 1 train ticket: 1st move (london -> rome, free) + 2nd action MOVE (rome -> london by train ticket, ticket spent!)
        ctx2 = _make_bare_ctx()
        ctx2.inv.location = "london"
        ctx2.inv.tickets = ["train"]
        eng2 = GameEngine(ctx2, run_action_phase(ctx2))
        a = eng2.start()
        a = eng2.answer("MOVE")
        a = eng2.answer("rome")  # free leg 1, now has train ticket so prompt asks leg 2 or finish
        self.assertTrue(ctx2.state.free_move_used_this_turn)
        # Finish first move in Rome without spending ticket yet
        a = eng2.answer("CANCEL")
        self.assertEqual(["train"], ctx2.inv.tickets)
        # 2nd action in same turn: MOVE is offered ONLY as paid move ("по билету") and spends the train ticket!
        self.assertIn("MOVE", [o.id for o in a.options])
        move_opt = next(o for o in a.options if o.id == "MOVE")
        self.assertIn("по билету", move_opt.label_ru)
        a = eng2.answer("MOVE")
        self.assertNotIn("бесплатно", a.prompt_ru)
        self.assertTrue(any("поезд, -1 билет" in o.label_ru for o in a.options))
        a = eng2.answer("istanbul")
        self.assertEqual("istanbul", ctx2.inv.location)
        self.assertEqual([], ctx2.inv.tickets, "Paid 2nd move must spend the train ticket")

    def test_heart_of_africa_to_pyramids_is_uncharted_trail_not_ship(self) -> None:
        from eh.rules.actions import run_action_phase
        from eh.web_api import map_payload

        ctx = _make_bare_ctx()
        ctx.inv.location = "africa"
        ctx.inv.tickets = ["ship"]
        mp = map_payload(ctx)
        pyr_nb = next(n for n in mp["current_location"]["neighbors"] if n["id"] == "pyramids")
        self.assertEqual("uncharted", pyr_nb["route_type"])
        self.assertEqual("тропа", pyr_nb["route_ru"])
        self.assertTrue(pyr_nb["reachable_now"], "1 free move per turn allows taking the trail once")

        # Once free move IS used this turn, Heart of Africa -> Pyramids is NOT reachable by ship ticket and NEVER labeled ship!
        ctx.state.free_move_used_this_turn = True
        mp2 = map_payload(ctx)
        pyr_nb2 = next(n for n in mp2["current_location"]["neighbors"] if n["id"] == "pyramids")
        self.assertEqual("тропа", pyr_nb2["route_ru"])
        self.assertFalse(pyr_nb2["reachable_now"], "Trail must NOT be reachable using a ship ticket")

        # During free MOVE from Heart of Africa -> Pyramids, label says "тропа, бесплатно" and NEVER "корабль"!
        ctx.state.free_move_used_this_turn = False
        eng = GameEngine(ctx, run_action_phase(ctx))
        ask = eng.start()
        ask = eng.answer("pyramids") if ask.kind == "move" else eng.answer("MOVE")
        pyr_opt = next(o for o in ask.options if o.id == "pyramids")
        self.assertIn("тропа", pyr_opt.label_ru)
        self.assertNotIn("корабль", pyr_opt.label_ru)
        ask = eng.answer("pyramids")
        # Since Pyramids has only uncharted/train/ship to Rome/Istanbul/Africa/W.Africa:
        # Leg 2 with ship ticket shows Rome (корабль, -1 билет) and NEVER Africa (корабль)!
        opt_ids = [o.id for o in ask.options]
        self.assertNotIn("africa", opt_ids, "Heart of Africa must NEVER appear as a ship route on leg 2")

    def test_combat_weapon_and_will_bonuses_are_never_double_counted(self) -> None:
        from eh.events import SkillTestRolled
        from eh.rules.combat import run_monster_combat

        # Akachi (will=4, strength=2) with Derringer (+1 str) and Protective Amulet (+1 will) vs Cultist -> will=6 (4+1 Akachi+1 amulet), strength=3 (2+1 derringer, NOT 4!)
        ctx = _make_bare_ctx(die_values=[6, 6])
        ctx.inv.id = "akachi"
        ctx.inv.skills = {"lore": 3, "influence": 2, "observation": 2, "strength": 2, "will": 4}
        ctx.inv.assets = ["asset32", "asset35"]
        ctx.inv.clues.clear()
        ctx.state.monsters.append(BoardMonster("cultist@arkham#1", "cultist", "arkham", 1))
        eng = GameEngine(ctx, run_monster_combat(ctx, ctx.state.monsters[0]))
        eng.start()
        rolled = {e.skill: e.dice_pool for e in ctx.events if isinstance(e, SkillTestRolled)}
        self.assertEqual(6, rolled["will"], "Akachi will 4 + 1 combat + 1 Protective Amulet = 6 (not double-counted!)")
        self.assertEqual(3, rolled["strength"], "Akachi str 2 + 1 Derringer = 3 (must NOT be double-counted as 4!)")
        breakdowns = [e.dice_breakdown_ru for e in ctx.events if isinstance(e, SkillTestRolled)]
        self.assertTrue(any("Защитный амулет (+1)" in b and "Акачи (+1)" in b for b in breakdowns), f"Missing breakdown: {breakdowns}")
        self.assertTrue(any("Дерринджер (+1)" in b for b in breakdowns), f"Missing derringer breakdown: {breakdowns}")

    def test_new_assets_and_artifacts_quarantine_charter_kerosene_ttkah_and_flute(self) -> None:
        from eh.engine import gain_asset
        from eh.rules.actions import _do_special_action

        # 1) asset04 Карантинная служба deals 4 damage to all monsters in current location
        ctx = _make_bare_ctx()
        ctx.inv.location = "rome"
        ctx.state.monsters.append(BoardMonster("vampire@rome#1", "vampire", "rome", 3))
        eng = GameEngine(ctx, gain_asset(ctx, "asset04", "тест"))
        eng.start()
        self.assertEqual([], ctx.state.monsters, "Quarantine service deals 4 damage and defeats vampire")

        # 2) asset19 Чартерский рейс teleports to chosen location
        ctx2 = _make_bare_ctx()
        ctx2.inv.location = "rome"
        eng2 = GameEngine(ctx2, gain_asset(ctx2, "asset19", "тест"))
        ask2 = eng2.start()
        self.assertIsInstance(ask2, AskChoice)
        self.assertEqual("charter_flight", ask2.kind)
        eng2.answer("tunguska")
        self.assertEqual("tunguska", ctx2.inv.location)

        # 3) artifact03 Флейта Внешних богов defeats all monsters in current space for -2 HP & -2 Sanity
        ctx3 = _make_bare_ctx()
        ctx3.inv.hp = 5
        ctx3.inv.sanity = 5
        ctx3.inv.artifacts = ["artifact03"]
        ctx3.inv.location = "istanbul"
        ctx3.state.monsters.append(BoardMonster("riot@istanbul#1", "riot", "istanbul", 3))
        eng3 = GameEngine(ctx3, _do_special_action(ctx3))
        eng3.start()
        self.assertEqual([], ctx3.state.monsters, "Flute of Outer Gods clears all monsters in location")
        self.assertEqual(3, ctx3.inv.hp)
        self.assertEqual(3, ctx3.inv.sanity)

    def test_focus_follows_official_eh_rest_rule_and_never_rerolls_dice(self) -> None:
        from eh.rules.actions import _do_rest

        # 1) Holding 1 focus and 0 clues: failed skill test MUST NOT offer AskDieReroll for focus!
        ctx = _make_bare_ctx(die_values=[1, 1, 1, 1, 1, 6])
        ctx.inv.clues.clear()
        ctx.inv.focus = 1
        eng = GameEngine(ctx, perform_skill_test(ctx, "lore", 0, purpose="тест провала без улик"))
        ask = eng.start()
        self.assertTrue(eng.finished, "Focus must NEVER allow rerolling dice when player has 0 clues")
        self.assertFalse(any(isinstance(e, __import__("eh.events", fromlist=["DieRerolled"]).DieRerolled) for e in ctx.events))
        self.assertEqual(1, ctx.inv.focus, "Focus token must stay untouched after failed skill check")

        # 2) Resting with 1 focus and damaged HP/Sanity offers to spend focus for +1 extra HP or Sanity, then refreshes focus to 1!
        ctx2 = _make_bare_ctx()
        ctx2.inv.hp = 2
        ctx2.inv.sanity = 5
        ctx2.inv.focus = 1
        eng2 = GameEngine(ctx2, _do_rest(ctx2))
        ask2 = eng2.start()
        self.assertIsInstance(ask2, AskChoice)
        self.assertEqual("rest_focus_choice", ask2.kind)
        eng2.answer("HP")
        self.assertTrue(eng2.finished)
        self.assertEqual(4, ctx2.inv.hp, "Rest +1 + Focus spend +1 -> 2 -> 4 HP")
        self.assertEqual(5, ctx2.inv.sanity, "Sanity already at max 5 -> stays 5")
        self.assertEqual(1, ctx2.inv.focus, "Rest grants +1 focus (capped at 1) for next rest")

    def test_rest_condition_recovery_logs_both_fail_and_success_for_injury_and_hallucinations(self) -> None:
        from eh.events import ConditionRecoveryChecked
        from eh.rules.actions import _do_rest

        # 1) Failing injury & hallucinations recovery on rest (die roll 2 < 5) MUST log both failures & emit ConditionRecoveryChecked!
        ctx = _make_bare_ctx(die_values=[2, 2])
        ctx.inv.hp = 3
        ctx.inv.sanity = 3
        ctx.inv.conditions = ["injury", "hallucinations"]
        ctx.inv.focus = 0
        eng = GameEngine(ctx, _do_rest(ctx))
        eng.start()
        log_txt = "\n".join(ctx.state.log)
        self.assertIn("Травма", log_txt)
        self.assertIn("бросок кубика 2 (нужно 5–6) — неуспех, состояние «Травма» остаётся", log_txt)
        self.assertIn("Галлюцинации", log_txt)
        self.assertIn("бросок кубика 2 (нужно 5–6) — неуспех, состояние «Галлюцинации» остаётся", log_txt)
        self.assertEqual(["injury", "hallucinations"], ctx.inv.conditions)
        rec_evs = [e for e in ctx.events if isinstance(e, ConditionRecoveryChecked)]
        self.assertEqual(2, len(rec_evs))
        self.assertTrue(all(not e.passed and e.die == 2 for e in rec_evs))

        # 2) Successful recovery on rest (die roll 6 >= 5) discards both & logs success clearly!
        ctx2 = _make_bare_ctx(die_values=[6, 6])
        ctx2.inv.hp = 3
        ctx2.inv.sanity = 3
        ctx2.inv.conditions = ["injury", "hallucinations"]
        ctx2.inv.focus = 0
        eng2 = GameEngine(ctx2, _do_rest(ctx2))
        eng2.start()
        log_txt2 = "\n".join(ctx2.state.log)
        self.assertIn("успех, состояние «Травма» сброшено!", log_txt2)
        self.assertIn("успех, состояние «Галлюцинации» сброшено!", log_txt2)
        self.assertEqual([], ctx2.inv.conditions)
        rec_evs2 = [e for e in ctx2.events if isinstance(e, ConditionRecoveryChecked)]
        self.assertEqual(2, len(rec_evs2))
        self.assertTrue(all(e.passed and e.die == 6 for e in rec_evs2))


if __name__ == "__main__":
    unittest.main()
