from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from eh.choices import AskChoice, AskDieReroll, AskYesNo, ChoiceOption
from eh.engine import GameEngine
from eh.rules.session import create_solo_game
from eh.web_api import GameSession, ask_to_dict, catalog_payload, map_payload, serialize_engine
from eh.web_server import create_web_server


class TestWebUiAndApi(unittest.TestCase):
    def test_catalog_and_map_payloads_cover_all_12_investigators_4_ancients_and_36_locations(self) -> None:
        cat = catalog_payload()
        self.assertEqual(12, len(cat["investigators"]))
        self.assertEqual(4, len(cat["ancients"]))
        self.assertEqual(3, len(cat["difficulties"]))

        sess = GameSession()
        st = sess.new_game(seed=7, investigator_ids=("akachi", "diana"), ancient_id="cthulhu", difficulty="normal")
        self.assertEqual("ongoing", st["status"])
        self.assertEqual(2, len(st["investigators"]))
        self.assertIsNotNone(st["current_ask"])

        m = sess.get_map()
        total_locs = len(m["cities"]) + len(m["wilds"]) + len(m["seas"])
        self.assertEqual(36, total_locs)
        self.assertTrue(m["current_location"]["is_here"])
        # Verify SVG geographic board data: every location has valid (x, y) coordinates and roads are exposed
        all_locs = m["cities"] + m["wilds"] + m["seas"]
        for loc in all_locs:
            self.assertIsInstance(loc["x"], int)
            self.assertIsInstance(loc["y"], int)
            self.assertTrue(0 <= loc["x"] <= 1000 and 0 <= loc["y"] <= 560)
        self.assertGreaterEqual(len(m["roads"]), 40)
        self.assertTrue(any(r["route_type"] == "train" for r in m["roads"]))
        self.assertTrue(any(r["route_type"] == "ship" for r in m["roads"]))
        self.assertTrue(any(r["route_type"] == "uncharted" for r in m["roads"]))

    def test_ask_to_dict_serializes_choice_yesno_and_die_reroll(self) -> None:
        c = ask_to_dict(AskChoice("Куда?", (ChoiceOption("A", "Вариант А"),), kind="move"))
        self.assertEqual("choice", c["kind"])
        self.assertEqual("A", c["options"][0]["id"])

        yn = ask_to_dict(AskYesNo("Точно?", "Да!", "Нет!", kind="test_yn"))
        self.assertEqual("yes_no", yn["kind"])
        self.assertEqual("Да!", yn["yes_label_ru"])

        dr = ask_to_dict(AskDieReroll("Переброс?", "lore", "тест", (1, 5, 2), (5, 6), 2, 1, free_reroll_source="Кроличья лапка", can_cigarette_case=True))
        self.assertEqual("reroll_die", dr["kind"])
        self.assertEqual([1, 5, 2], dr["rolls"])
        self.assertEqual([5, 6], dr["success_faces"])
        self.assertEqual("Кроличья лапка", dr["free_reroll_source"])
        self.assertTrue(dr["can_cigarette_case"])

    def test_http_server_serves_static_assets_and_full_json_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sess = GameSession(save_dir=Path(tmp))
            srv = create_web_server(host="127.0.0.1", port=0, session=sess)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                def req(method: str, path: str, payload=None) -> tuple[int, str, dict | None]:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    headers = {}
                    body = None
                    if payload is not None:
                        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                        headers["Content-Type"] = "application/json"
                    conn.request(method, path, body=body, headers=headers)
                    resp = conn.getresponse()
                    text = resp.read().decode("utf-8")
                    ctype = resp.getheader("Content-Type", "")
                    conn.close()
                    parsed = json.loads(text) if "json" in ctype else None
                    return resp.status, text, parsed

                # 1. Static UI files
                code, html_txt, _ = req("GET", "/")
                self.assertEqual(200, code)
                self.assertIn("Древний Ужас", html_txt)
                self.assertIn("/app.js", html_txt)

                code, css_txt, _ = req("GET", "/app.css")
                self.assertEqual(200, code)
                self.assertIn("--gold:", css_txt)

                code, js_txt, _ = req("GET", "/app.js")
                self.assertEqual(200, code)
                self.assertIn("/api/state", js_txt)

                code, _, manifest = req("GET", "/manifest.json")
                self.assertEqual(200, code)
                self.assertEqual("standalone", manifest["display"])

                # 2. Catalog & default state & map
                code, _, cat_res = req("GET", "/api/catalog")
                self.assertEqual(200, code)
                self.assertEqual(12, len(cat_res["catalog"]["investigators"]))

                code, _, cards_res = req("GET", "/api/cards")
                self.assertEqual(200, code)
                self.assertEqual(4, len(cards_res["cards"]["ancients"]))
                self.assertEqual(12, len(cards_res["cards"]["investigators"]))
                self.assertGreaterEqual(len(cards_res["cards"]["assets"]), 30)
                self.assertGreaterEqual(len(cards_res["cards"]["conditions"]), 9)
                self.assertGreaterEqual(len(cards_res["cards"]["spells"]), 12)
                self.assertGreaterEqual(len(cards_res["cards"]["mythos"]), 20)

                code, _, st_res = req("GET", "/api/state")
                self.assertEqual(200, code)
                self.assertTrue(st_res["ok"])
                self.assertEqual("azathoth", st_res["game"]["ancient_id"])
                self.assertIn("new_visual_events", st_res["game"])

                code, _, map_res = req("GET", "/api/map")
                self.assertEqual(200, code)
                self.assertEqual(36, len(map_res["map"]["cities"]) + len(map_res["map"]["wilds"]) + len(map_res["map"]["seas"]))

                # 3. New game (coop vs Yog-Sothoth)
                code, _, new_res = req("POST", "/api/new", {
                    "seed": 11,
                    "investigator_ids": ["lily", "charlie"],
                    "ancient_id": "yog",
                    "difficulty": "normal",
                })
                self.assertEqual(200, code)
                self.assertEqual("yog", new_res["game"]["ancient_id"])
                self.assertEqual(2, len(new_res["game"]["investigators"]))

                # 4. Advance via bot_step and direct answer
                code, _, step_res = req("POST", "/api/bot_step", {})
                self.assertEqual(200, code)
                self.assertTrue(step_res["ok"])

                ask_now = step_res["game"]["current_ask"]
                if ask_now and ask_now["kind"] == "choice":
                    code, _, ans_res = req("POST", "/api/answer", {"reply": ask_now["options"][0]["id"]})
                    self.assertEqual(200, code)
                    self.assertTrue(ans_res["ok"])

                # 5. Save -> list -> load cycle
                code, _, save_res = req("POST", "/api/save", {"name": "mobile_test"})
                self.assertEqual(200, code)
                self.assertEqual("mobile_test", save_res["slot"])

                code, _, list_res = req("GET", "/api/saves")
                self.assertEqual(200, code)
                self.assertTrue(any(s["slot"] == "mobile_test" for s in list_res["saves"]))

                code, _, load_res = req("POST", "/api/load", {"name": "mobile_test"})
                self.assertEqual(200, code)
                self.assertEqual("yog", load_res["game"]["ancient_id"])
                self.assertEqual(2, len(load_res["game"]["investigators"]))
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=3)

    def test_legacy_saved_blue_myth_01_migrates_to_antarctica_with_instructions(self) -> None:
        from eh.model import RumorState
        from eh.serialization import state_from_dict, state_to_dict

        eng = create_solo_game(seed=5, investigator_id="akachi")
        eng.state.rumor = RumorState(id="blue_myth_01", name_ru="Таинственное сияние", location=None, contact_kind="", tokens=3, gate_close_forbidden=True)
        raw = state_to_dict(eng.state)
        restored = state_from_dict(raw)
        self.assertIsNotNone(restored.rumor)
        self.assertEqual("antarctica", restored.rumor.location)
        self.assertEqual("observation_spend_clues", restored.rumor.contact_kind)
        self.assertIn("Антарктику", restored.rumor.how_to_solve_ru)

    def test_active_mystery_always_includes_how_to_solve_and_live_hint_for_all_ancients(self) -> None:
        for aid in ("azathoth", "cthulhu", "shub", "yog"):
            eng = create_solo_game(seed=10, investigator_id="akachi", ancient_id=aid)
            eng.start()
            ser = serialize_engine(eng)
            am = ser["active_mystery"]
            self.assertIsNotNone(am)
            self.assertTrue(len(am["how_to_solve_ru"]) > 20, f"{aid} mystery missing how_to_solve_ru")
            self.assertTrue(len(am["live_hint_ru"]) > 5, f"{aid} mystery missing live_hint_ru")
            # Board summary in console also shows how to solve the active mystery
            from eh.render_ru import format_board_summary
            summary = format_board_summary(eng.ctx)
            self.assertIn("Как разгадать тайну", summary)

    def test_game_session_persists_logs_and_trace_to_disk_and_passes_engine_audit(self) -> None:
        from eh.game_logger import audit_game_engine

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            sess = GameSession(save_dir=tmp_p / "saves", log_dir=tmp_p / "logs")
            st = sess.new_game(seed=42, investigator_ids=("akachi",), ancient_id="azathoth", difficulty="normal")
            self.assertIsNotNone(st["log_file"])
            for _ in range(250):
                if st["finished"]:
                    break
                st = sess.bot_step()
            self.assertTrue(st["finished"])
            assert sess.engine is not None
            self.assertEqual([], audit_game_engine(sess.engine), "Full game through GameSession must pass 100% engine rules audit")

            log_files = list((tmp_p / "logs").glob("*.log"))
            trace_files = list((tmp_p / "logs").glob("*_trace.json"))
            self.assertEqual(1, len(log_files))
            self.assertEqual(1, len(trace_files))
            log_text = log_files[0].read_text(encoding="utf-8")
            self.assertIn("Аудит правил движка: OK (0 нарушений)", log_text)
            trace_json = json.loads(trace_files[0].read_text(encoding="utf-8"))
            self.assertEqual("azathoth", trace_json["config"]["ancient_id"])
            self.assertGreater(len(trace_json["steps"]), 10)

            # Verify autosave, log listing, log reading, and shortest route on world map!
            self.assertTrue((tmp_p / "saves" / "autosave.json").exists(), "autosave.json should be written automatically")
            logs_list = sess.list_logs()
            self.assertEqual(1, len(logs_list))
            self.assertTrue(logs_list[0]["audit_ok"])
            log_view = sess.read_log(logs_list[0]["log_file"])
            self.assertIn("ИТОГОВОЕ СОСТОЯНИЕ", log_view["text"])

            mp = sess.get_map()
            ant = next(l for l in mp["seas"] if l["id"] == "antarctica")
            self.assertTrue(len(ant["path_from_here"]) >= 1 or ant["is_here"])
            self.assertTrue(len(ant["route_summary_ru"]) >= 1 or ant["is_here"])

    def test_full_cards_catalog_and_visual_events_cover_all_entities_and_rest_checks(self) -> None:
        from eh.events import (
            ConditionGained,
            ConditionRecoveryChecked,
            HealthChanged,
            MythosCardDrawn,
            Rested,
            SanityChanged,
            SpellCast,
        )
        from eh.web_api import extract_visual_events, full_cards_catalog

        cards = full_cards_catalog()
        self.assertEqual(4, len(cards["ancients"]))
        self.assertEqual(12, len(cards["investigators"]))
        self.assertGreaterEqual(len(cards["assets"]), 30)
        self.assertEqual(14, len(cards["artifacts"]))
        self.assertEqual(9, len(cards["conditions"]))
        self.assertEqual(12, len(cards["spells"]))
        self.assertGreaterEqual(len(cards["mythos"]), 20)
        self.assertGreaterEqual(len(cards["monsters"]), 12)

        # Full unabridged Russian card texts (not simplified placeholders)
        for aid, anc in cards["ancients"].items():
            self.assertGreater(len(anc["setup_ru"]), 40, f"ancient {aid} setup_ru too short")
            self.assertGreater(len(anc["cultist_ru"]), 35, f"ancient {aid} cultist_ru too short")
            self.assertGreater(len(anc["reckoning_ru"]), 25, f"ancient {aid} reckoning_ru too short")
            self.assertGreater(len(anc["mysteries_ru"]), 30, f"ancient {aid} mysteries_ru too short")
        for cid, cond in cards["conditions"].items():
            self.assertGreater(len(cond["description_ru"]), 45, f"condition {cid} description_ru too short")
            self.assertGreater(len(cond["reckoning_ru"]), 30, f"condition {cid} reckoning_ru too short")
        for sid, sp in cards["spells"].items():
            self.assertGreater(len(sp["description_ru"]), 55, f"spell {sid} description_ru too short")
            self.assertGreater(len(sp["flip_penalty_ru"]), 45, f"spell {sid} flip_penalty_ru too short")
        for iid, inv in cards["investigators"].items():
            self.assertGreater(len(inv["ability_ru"]), 35, f"investigator {iid} ability_ru too short")
            self.assertGreater(len(inv["starting_gear_ru"]), 25, f"investigator {iid} starting_gear_ru too short")

        # Visual events capture Mythos card with effects, Spell cast, HP/Sanity, Condition gained, Rest + Condition check
        eng = create_solo_game(seed=42, investigator_id="akachi")
        eng.start()
        evs = [
            MythosCardDrawn("yellow_13", "Провал в памяти", 2),
            HealthChanged(5, 4, 5, "Пора отчаяния"),
            SanityChanged(7, 6, 7, "Пора отчаяния"),
            ConditionGained("amnesia", "Амнезия", "Провал в памяти"),
            Rested(4, 5, 5, 6, 7, 7, 1),
            ConditionRecoveryChecked("injury", 2, "5–6", False, "отдых"),
            SpellCast("spell09", "Туманы Р'льеха", "contact", True, "Контакт без монстров."),
        ]
        vis = extract_visual_events(eng.ctx, evs)
        kinds = [v["kind"] for v in vis]
        self.assertIn("mythos_card", kinds)
        myth_ev = next(v for v in vis if v["kind"] == "mythos_card")
        self.assertTrue(len(myth_ev["effects_ru"]) >= 1, "Mythos card visual event must include effects_ru")
        self.assertIn("health", kinds)
        self.assertIn("sanity", kinds)
        self.assertIn("condition_card", kinds)
        self.assertIn("rest", kinds)
        self.assertIn("condition_check", kinds)
        chk_ev = next(v for v in vis if v["kind"] == "condition_check")
        self.assertIn("неуспех", chk_ev["title_ru"])
        self.assertIn("2", chk_ev["detail_ru"])
        self.assertIn("spell_card", kinds)

        # Reloading / opening from a second device (phone) via ensure_game() must still populate log & visual events
        with tempfile.TemporaryDirectory() as tmp:
            s2 = GameSession(save_dir=Path(tmp) / "saves", log_dir=Path(tmp) / "logs")
            s2.new_game(seed=3, investigator_ids=("akachi",), ancient_id="azathoth", difficulty="normal")
            first = s2.ensure_game()
            second = s2.ensure_game()
            self.assertTrue(len(first["new_log"]) >= 1)
            self.assertTrue(len(second["new_log"]) >= 1, "Second load / phone reload must still receive log lines")
            self.assertTrue(len(second["new_visual_events"]) >= 1, "Second load / phone reload must still receive visual events")


if __name__ == "__main__":
    unittest.main()
