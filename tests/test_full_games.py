from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from eh.bot import SoloBot
from eh.choices import AskDieReroll
from eh.data.investigators import INVESTIGATORS
from eh.events import DieRerolled, RumorStarted
from eh.rules.ancients import ANCIENT_ONES
from eh.rules.session import create_game


def play_one_bot_game(seed: int, investigator_id: str = "akachi", ancient_id: str = "azathoth", difficulty: str = "normal", max_steps: int = 600):
    eng = create_game(seed=seed, investigator_ids=(investigator_id,), ancient_id=ancient_id, difficulty=difficulty)
    bot = SoloBot(seed=seed + 1000)
    ask = eng.start()
    steps = 0
    rerolls_asked = 0
    while ask is not None and not eng.finished and steps < max_steps:
        steps += 1
        if isinstance(ask, AskDieReroll):
            rerolls_asked += 1
        reply = bot.decide(ask, eng.state)
        ask = eng.answer(reply)
    return eng, steps, rerolls_asked


def play_coop_bot_game(seed: int, team: tuple[str, ...], ancient_id: str = "azathoth", max_steps: int = 800):
    eng = create_game(seed=seed, investigator_ids=team, ancient_id=ancient_id, difficulty="normal")
    bot = SoloBot(seed=seed + 2000)
    ask = eng.start()
    steps = 0
    while ask is not None and not eng.finished and steps < max_steps:
        steps += 1
        reply = bot.decide(ask, eng.state)
        ask = eng.answer(reply)
    return eng, steps


class TestFullSoloGames(unittest.TestCase):
    def test_200_bot_games_complete_cleanly_without_hangs_and_include_both_outcomes(self) -> None:
        wins = 0
        defeats = 0
        max_steps_seen = 0
        rerolls_offered = 0
        rerolls_used = 0
        rumors_seen = 0

        for seed in range(1, 201):
            eng, steps, rerolls_asked = play_one_bot_game(seed, investigator_id="akachi")
            st = eng.state
            self.assertIn(st.status, ("won", "defeat"), f"Seed {seed} hung after {steps} steps! log={st.log[-5:]}")
            self.assertLess(steps, 400, f"Seed {seed} exceeded step limit")
            if steps > max_steps_seen:
                max_steps_seen = steps
            if st.status == "won":
                wins += 1
            else:
                defeats += 1
            self.assertGreater(len(st.log), 5, f"Seed {seed} produced too few log lines")
            self.assertTrue(st.end_reason_ru, f"Seed {seed} missing end_reason_ru")
            rerolls_offered += rerolls_asked
            rerolls_used += sum(1 for ev in eng.ctx.events if isinstance(ev, DieRerolled))
            rumors_seen += sum(1 for ev in eng.ctx.events if isinstance(ev, RumorStarted))

        self.assertGreater(defeats, 0, "Azathoth should win some games")
        self.assertGreater(wins, 0, f"Skilled bot should win at least some games out of 200 (got wins={wins}, defeats={defeats})")
        self.assertGreater(rerolls_offered, 0, "Clue/card die rerolls should be offered naturally across 200 games")
        self.assertGreater(rerolls_used, 0, "Clue/card die rerolls should be spent naturally across 200 games")
        self.assertGreater(rumors_seen, 0, "Rumors should trigger naturally across 200 games")

    def test_all_twelve_investigators_play_cleanly_without_hangs_and_can_win(self) -> None:
        for idef in INVESTIGATORS:
            wins = 0
            defeats = 0
            for seed in range(1, 16):
                eng, steps, _ = play_one_bot_game(seed, investigator_id=idef.id, ancient_id="azathoth")
                st = eng.state
                self.assertIn(st.status, ("won", "defeat"), f"{idef.id} seed {seed} hung after {steps} steps!")
                if st.status == "won":
                    wins += 1
                else:
                    defeats += 1
            self.assertGreater(wins, 0, f"Investigator {idef.id} should win at least some of 15 games")
            self.assertGreater(defeats, 0, f"Investigator {idef.id} should lose at least some of 15 games")

    def test_all_four_ancient_ones_play_cleanly_without_hangs_and_can_be_defeated(self) -> None:
        for aid in ANCIENT_ONES:
            wins = 0
            defeats = 0
            for seed in range(1, 21):
                eng, steps, _ = play_one_bot_game(seed, investigator_id="akachi", ancient_id=aid)
                st = eng.state
                self.assertIn(st.status, ("won", "defeat"), f"Ancient {aid} seed {seed} hung after {steps} steps!")
                if st.status == "won":
                    wins += 1
                else:
                    defeats += 1
            self.assertGreater(wins, 0, f"Ancient {aid} should be defeatable in at least some of 20 games")
            self.assertGreater(defeats, 0, f"Ancient {aid} should win at least some of 20 games")

    def test_cooperative_2p_and_3p_games_complete_cleanly_without_hangs(self) -> None:
        for team, aid in ((("akachi", "diana"), "azathoth"), (("lily", "charlie"), "cthulhu"), (("norman", "leo", "trish"), "azathoth")):
            wins = 0
            defeats = 0
            for seed in range(1, 16):
                eng, steps = play_coop_bot_game(seed, team, ancient_id=aid)
                st = eng.state
                self.assertIn(st.status, ("won", "defeat"), f"Coop {team} vs {aid} seed {seed} hung after {steps} steps!")
                if st.status == "won":
                    wins += 1
                else:
                    defeats += 1
            self.assertGreater(wins, 0, f"Coop {team} vs {aid} should win at least some of 15 games")
            self.assertGreater(defeats, 0, f"Coop {team} vs {aid} should lose at least some of 15 games")

    def test_same_seed_produces_identical_full_game(self) -> None:
        for inv_id, aid in (("akachi", "azathoth"), ("diana", "cthulhu"), ("lily", "yog")):
            eng1, steps1, r1 = play_one_bot_game(123, investigator_id=inv_id, ancient_id=aid)
            eng2, steps2, r2 = play_one_bot_game(123, investigator_id=inv_id, ancient_id=aid)
            self.assertEqual(steps1, steps2)
            self.assertEqual(r1, r2)
            self.assertEqual(eng1.state.status, eng2.state.status)
            self.assertEqual(eng1.state.doom, eng2.state.doom)
            self.assertEqual(eng1.state.log, eng2.state.log)


if __name__ == "__main__":
    unittest.main()
