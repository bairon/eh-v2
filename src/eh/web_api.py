from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .bot import SoloBot
from .choices import Ask, AskChoice, AskDieReroll, AskYesNo
from .data.board import BOARD_COORDS, PORTAL_OMEN_BY_LOCATION
from .data.investigators import INVESTIGATORS
from .engine import GameCtx, GameEngine
from .game_logger import GameLogger, default_log_dir
from .model import OMEN_RU, SKILL_RU
from .render_ru import DIFFICULTY_RU
from .rules.ancients import ANCIENT_ONES
from .rules.session import create_game, load_game
from .serialization import save_game

PHASE_RU: dict[str, str] = {
    "setup": "Подготовка",
    "action": "Действия",
    "encounter": "Контакты",
    "mythos": "Миф",
}

SPACE_RU: dict[str, str] = {
    "city": "Город",
    "wild": "Глушь",
    "sea": "Море",
}

ROUTE_RU: dict[str, str] = {
    "train": "поезд",
    "ship": "корабль",
    "uncharted": "тропа",
}

ANCEINT_OMEN_ICON: dict[str, str] = {
    "green": "зелёная комета",
    "blue": "синие звёзды",
    "red": "красное затмение",
}


def catalog_payload() -> dict[str, Any]:
    from .data.board import LOCATIONS_BY_ID
    from .data.cards import build_default_catalog

    cat = build_default_catalog()
    invs = []
    for idef in INVESTIGATORS:
        invs.append({
            "id": idef.id,
            "name_ru": idef.name_ru,
            "title_ru": idef.title_ru,
            "start_location": idef.start_location,
            "start_location_ru": LOCATIONS_BY_ID[idef.start_location].name_ru,
            "max_hp": idef.max_hp,
            "max_sanity": idef.max_sanity,
            "skills": dict(idef.skills),
            "ability_ru": idef.ability_ru,
            "starting_assets_ru": [cat.assets[a].name_ru for a in idef.starting_assets if a in cat.assets],
            "starting_spells_ru": [cat.spells[s].name_ru for s in idef.starting_spells if s in cat.spells],
        })
    ancients = []
    for adef in ANCIENT_ONES.values():
        ancients.append({
            "id": adef.id,
            "name_ru": adef.name_ru,
            "base_doom": adef.base_doom,
            "elder_tokens_on_omen": adef.elder_tokens_on_omen,
            "awakening_title_ru": adef.awakening_title_ru,
            "awakening_story_ru": adef.awakening_story_ru,
        })
    difficulties = [
        {"id": "easy", "name_ru": "Лёгкая", "desc_ru": "+6 к пределу безысходности, старт +1 жетон фокуса"},
        {"id": "normal", "name_ru": "Обычная", "desc_ru": "+3 буфер безысходности для живой доски"},
        {"id": "hard", "name_ru": "Сложная", "desc_ru": "Строгий предел безысходности по карте Древнего"},
    ]
    return {"investigators": invs, "ancients": ancients, "difficulties": difficulties}


def map_payload(ctx: GameCtx) -> dict[str, Any]:
    st = ctx.state
    inv = ctx.inv
    gates_by_loc: dict[str, list[dict[str, str]]] = {}
    for g in st.gates:
        gates_by_loc.setdefault(g.location, []).append({
            "omen": g.omen,
            "omen_ru": ANCEINT_OMEN_ICON.get(g.omen, g.omen),
        })
    mons_by_loc: dict[str, list[dict[str, Any]]] = {}
    for m in st.monsters:
        mons_by_loc.setdefault(m.location, []).append({
            "instance_id": m.instance_id,
            "name_ru": ctx.monster_def(m.monster_id).name_ru,
            "toughness_left": m.toughness_left,
            "monster_id": m.monster_id,
        })
    invs_by_loc: dict[str, list[dict[str, Any]]] = {}
    for idx, cur_inv in enumerate(st.investigators):
        invs_by_loc.setdefault(cur_inv.location, []).append({
            "id": cur_inv.id,
            "name_ru": cur_inv.name_ru,
            "first_name": cur_inv.name_ru.split()[0],
            "is_active": idx == st.active_investigator_index,
            "is_lead": idx == st.lead_index,
        })
    clues_at = {c.location for c in st.clues_on_board}
    myst_loc = st.active_mystery.token_location if (st.active_mystery and not st.active_mystery.solved) else None
    rumor_loc = st.rumor.location if st.rumor else None
    rumor_mu = bool(st.rumor and st.rumor.contact_kind == "mu_portal")

    cur_loc = ctx.catalog.locations[inv.location]
    cur_neighbors = cur_loc.neighbors()
    cur_gates_here = any(g.location == inv.location for g in st.gates)
    free_left = not st.free_move_used_this_turn
    loc_map = ctx.catalog.locations

    def _bfs_route(src: str, dst: str) -> list[dict[str, str]]:
        if src == dst:
            return []
        q: list[tuple[str, list[dict[str, str]]]] = [(src, [])]
        seen = {src}
        while q:
            cur_id, path = q.pop(0)
            loc_obj = loc_map.get(cur_id)
            if not loc_obj:
                continue
            for nid, rtype in loc_obj.neighbors().items():
                step = {"id": nid, "name_ru": ctx.loc_name(nid), "route_type": rtype, "route_ru": ROUTE_RU.get(rtype, rtype)}
                new_path = path + [step]
                if nid == dst:
                    return new_path
                if nid not in seen:
                    seen.add(nid)
                    q.append((nid, new_path))
        return []

    def _loc_entry(loc_id: str) -> dict[str, Any]:
        loc = loc_map[loc_id]
        nbs = []
        for nid, rtype in loc.neighbors().items():
            can_reach = False
            needs_ticket = False
            if loc_id == inv.location and "detained" not in inv.conditions:
                if not free_left and not cur_gates_here:
                    if rtype in ("train", "ship"):
                        want_t = rtype
                        can_reach = want_t in inv.tickets
                        needs_ticket = True
                    else:
                        # Uncharted trail cannot be taken once free move for this turn is already spent (and is NEVER a ship!)
                        can_reach = False
                        needs_ticket = False
                elif cur_gates_here:
                    if rtype in ("train", "ship"):
                        want_t = rtype
                        can_reach = want_t in inv.tickets
                        needs_ticket = True
                    else:
                        can_reach = False
                        needs_ticket = False
                else:
                    can_reach = True
                    needs_ticket = False
            nbs.append({
                "id": nid,
                "name_ru": ctx.loc_name(nid),
                "route_type": rtype,
                "route_ru": ROUTE_RU.get(rtype, rtype),
                "reachable_now": can_reach,
                "needs_ticket": needs_ticket,
                "is_free": bool(loc_id == inv.location and can_reach and not needs_ticket),
            })
        path_steps = _bfs_route(inv.location, loc_id) if loc_id != inv.location else []
        path_summary = ""
        if path_steps:
            step_strs = [f"{s['name_ru']} ({s['route_ru']})" for s in path_steps]
            hops = len(path_steps)
            hop_word = "переход" if hops == 1 else ("перехода" if 2 <= hops <= 4 else "переходов")
            path_summary = f"Маршрут ({hops} {hop_word}): " + " -> ".join(step_strs)
        coords = BOARD_COORDS.get(loc_id, (500, 280))
        portal_omen = PORTAL_OMEN_BY_LOCATION.get(loc_id)
        return {
            "id": loc_id,
            "name_ru": loc.name_ru,
            "space": loc.space,
            "space_ru": SPACE_RU.get(loc.space, loc.space),
            "x": coords[0],
            "y": coords[1],
            "portal_omen": portal_omen,
            "is_here": loc_id == inv.location,
            "investigators": invs_by_loc.get(loc_id, []),
            "gates": gates_by_loc.get(loc_id, []),
            "monsters": mons_by_loc.get(loc_id, []),
            "has_clue": loc_id in clues_at,
            "is_expedition": loc_id == st.expedition_location,
            "is_mystery_target": loc_id == myst_loc,
            "is_rumor_target": loc_id == rumor_loc,
            "rumor_name_ru": st.rumor.name_ru if (loc_id == rumor_loc and st.rumor) else None,
            "rumor_how_to_solve_ru": st.rumor.how_to_solve_ru if (loc_id == rumor_loc and st.rumor) else None,
            "is_mu_rumor": bool(loc_id == rumor_loc and rumor_mu),
            "is_neighbor": loc_id in cur_neighbors,
            "neighbor_route": ROUTE_RU.get(cur_neighbors[loc_id], "") if loc_id in cur_neighbors else "",
            "neighbors": nbs,
            "path_from_here": path_steps,
            "route_summary_ru": path_summary,
        }

    cities = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "city"]
    wilds = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "wild"]
    seas = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "sea"]

    # Deduplicated undirected roads across all 36 board locations for SVG world map
    roads: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for lid, loc in ctx.catalog.locations.items():
        for nid, rtype in loc.neighbors().items():
            a, b = (lid, nid) if lid < nid else (nid, lid)
            key = (a, b, rtype)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            ca = BOARD_COORDS.get(a, (500, 280))
            cb = BOARD_COORDS.get(b, (500, 280))
            wrap = abs(ca[0] - cb[0]) > 620
            roads.append({
                "from": a,
                "to": b,
                "route_type": rtype,
                "wrap": wrap,
            })

    return {
        "cities": cities,
        "wilds": wilds,
        "seas": seas,
        "roads": roads,
        "current_location": _loc_entry(inv.location),
        "free_move_available": free_left,
        "tickets": list(inv.tickets),
    }


def ask_to_dict(ask: Ask | None) -> dict[str, Any] | None:
    if ask is None:
        return None
    if isinstance(ask, AskChoice):
        return {
            "kind": "choice",
            "choice_kind": ask.kind,
            "prompt_ru": ask.prompt_ru,
            "options": [{"id": o.id, "label_ru": o.label_ru} for o in ask.options],
        }
    if isinstance(ask, AskYesNo):
        return {
            "kind": "yes_no",
            "yes_kind": ask.kind,
            "prompt_ru": ask.prompt_ru,
            "yes_label_ru": ask.yes_label_ru,
            "no_label_ru": ask.no_label_ru,
        }
    if isinstance(ask, AskDieReroll):
        return {
            "kind": "reroll_die",
            "prompt_ru": ask.prompt_ru,
            "skill": ask.skill,
            "skill_ru": SKILL_RU.get(ask.skill, ask.skill),
            "purpose": ask.purpose,
            "rolls": list(ask.rolls),
            "success_faces": list(ask.success_faces),
            "clues_count": ask.clues_count,
            "needed": ask.needed,
            "free_reroll_source": ask.free_reroll_source,
            "can_cigarette_case": ask.can_cigarette_case,
            "dice_breakdown_ru": ask.dice_breakdown_ru,
        }
    return None


def serialize_engine(engine: GameEngine, log_offset: int = 0) -> dict[str, Any]:
    ctx = engine.ctx
    st = engine.state
    invs_data = []
    for idx, cur_inv in enumerate(st.investigators):
        skills_detailed = {}
        for sk in ("lore", "influence", "observation", "strength", "will"):
            base = cur_inv.skills.get(sk, 1)
            imp = cur_inv.skill_bonuses.get(sk, 0)
            skills_detailed[sk] = {
                "base": base,
                "bonus": imp,
                "total": cur_inv.skill_value(sk),
                "name_ru": SKILL_RU[sk],
            }
        invs_data.append({
            "index": idx,
            "id": cur_inv.id,
            "name_ru": cur_inv.name_ru,
            "title_ru": cur_inv.title_ru,
            "location": cur_inv.location,
            "location_ru": ctx.loc_name(cur_inv.location),
            "hp": cur_inv.hp,
            "max_hp": cur_inv.max_hp,
            "sanity": cur_inv.sanity,
            "max_sanity": cur_inv.max_sanity,
            "skills": skills_detailed,
            "clues": list(cur_inv.clues),
            "focus": cur_inv.focus,
            "tickets": list(cur_inv.tickets),
            "assets": [
                {
                    "id": a,
                    "name_ru": ctx.asset_def(a).name_ru if a in ctx.catalog.assets else a,
                    "desc_ru": ctx.asset_def(a).description_ru if a in ctx.catalog.assets else "",
                }
                for a in cur_inv.assets
            ],
            "artifacts": [
                {
                    "id": a,
                    "name_ru": ctx.artifact_def(a).name_ru if a in ctx.catalog.artifacts else a,
                    "desc_ru": ctx.artifact_def(a).description_ru if a in ctx.catalog.artifacts else "",
                }
                for a in cur_inv.artifacts
            ],
            "spells": [
                {
                    "id": sp,
                    "name_ru": ctx.spell_def(sp).name_ru if sp in ctx.catalog.spells else sp,
                    "phase": ctx.spell_def(sp).phase if sp in ctx.catalog.spells else "",
                    "desc_ru": ctx.spell_def(sp).description_ru if sp in ctx.catalog.spells else "",
                    "used": sp in cur_inv.spell_uses_this_round,
                }
                for sp in cur_inv.spells
            ],
            "conditions": [
                {
                    "id": c,
                    "name_ru": ctx.condition_def(c).name_ru if c in ctx.catalog.conditions else c,
                    "kind": ctx.condition_def(c).kind if c in ctx.catalog.conditions else "",
                }
                for c in cur_inv.conditions
            ],
            "is_lead": idx == st.lead_index,
            "is_active": idx == st.active_investigator_index,
        })

    active_myst = None
    if st.active_mystery:
        from .rules.ancients import mystery_how_to_solve_ru
        m = st.active_mystery
        how_myst, hint_myst = mystery_how_to_solve_ru(m, ctx)
        # Pick optional quick-focus location (for tunguska_elder / true_name) or matching gate for myst03!
        target_loc = m.token_location
        if not target_loc and m.kind == "gate_match_omen":
            mg = next((g for g in st.gates if g.omen == st.omen), None)
            if mg:
                target_loc = mg.location
        elif not target_loc and m.kind == "monster_hunt" and st.monsters:
            target_loc = st.monsters[0].location
        elif not target_loc and m.kind == "yog_gate_seal" and st.gates:
            target_loc = st.gates[0].location
        if m.kind in ("tunguska_elder", "true_name"):
            cur_tokens = m.elder_tokens
        elif m.kind == "clue_on_gain":
            cur_tokens = m.clue_tokens
        elif m.kind in ("monster_hunt", "yog_gate_seal"):
            cur_tokens = m.counter_tokens
        else:
            cur_tokens = max(m.elder_tokens, m.clue_tokens, m.counter_tokens)
        active_myst = {
            "id": m.id,
            "title_ru": m.title_ru,
            "kind": m.kind,
            "elder_tokens": m.elder_tokens,
            "clue_tokens": m.clue_tokens,
            "counter_tokens": m.counter_tokens,
            "current_tokens": cur_tokens,
            "tokens_needed": m.tokens_needed,
            "token_location": m.token_location,
            "token_location_ru": ctx.loc_name(m.token_location) if m.token_location else None,
            "target_map_location": target_loc,
            "target_map_location_ru": ctx.loc_name(target_loc) if target_loc else None,
            "investigator_at_target": bool(target_loc and st.inv.location == target_loc),
            "how_to_solve_ru": how_myst,
            "live_hint_ru": hint_myst,
            "solved": m.solved,
        }

    rumor_d = None
    if st.rumor:
        r = st.rumor
        active_inv = st.inv
        need_c = max(1, r.clues_needed)
        need_clues_now = 0 if r.contact_kind == "mu_portal" else need_c
        how_ru = r.how_to_solve_ru
        if not how_ru and r.id == "blue_myth_01":
            how_ru = "Отправьтесь в Антарктику и выберите контакт слуха «Таинственное сияние»: пройдите проверку Наблюдения и при успехе потратьте 1 улику, чтобы прекратить слух."
        elif not how_ru and r.location:
            how_ru = f"Отправьтесь в локацию «{ctx.loc_name(r.location)}» и выберите контакт слуха «{r.name_ru}»."
        eff_ru = r.effect_ru
        if r.gate_close_forbidden:
            eff_ru = (
                f"Пока слух активен, врата нельзя закрывать. Каждую фазу Мифа (во время Расплаты) "
                f"с карты снимается 1 жетон Древних (осталось: {r.tokens}). Когда останется 0 — "
                f"безысходность вырастет на +1 за каждые открытые врата."
            )
        elif not eff_ru and r.on_zero_doom > 0:
            eff_ru = (
                f"Каждую фазу Мифа (во время Расплаты) с карты снимается 1 жетон Древних (осталось: {r.tokens}). "
                f"Когда останется 0 — безысходность вырастет на +{r.on_zero_doom}."
            )
        elif not eff_ru:
            eff_ru = f"Каждую фазу Мифа (во время Расплаты) с карты снимается 1 жетон Древних (осталось: {r.tokens}). Если закончатся — слух провалится."
        rumor_d = {
            "id": r.id,
            "name_ru": r.name_ru,
            "location": r.location,
            "location_ru": ctx.loc_name(r.location) if r.location else None,
            "contact_kind": r.contact_kind,
            "tokens": r.tokens,
            "gate_close_forbidden": r.gate_close_forbidden,
            "clues_needed": need_clues_now,
            "inv_has_enough_clues": len(active_inv.clues) >= need_clues_now,
            "investigator_at_rumor_loc": bool(r.location and active_inv.location == r.location),
            "how_to_solve_ru": how_ru,
            "effect_ru": eff_ru,
        }

    gates_d = [
        {"location": g.location, "location_ru": ctx.loc_name(g.location), "omen": g.omen, "omen_ru": ANCEINT_OMEN_ICON.get(g.omen, g.omen)}
        for g in st.gates
    ]
    monsters_d = [
        {
            "instance_id": m.instance_id,
            "name_ru": ctx.monster_def(m.monster_id).name_ru,
            "location": m.location,
            "location_ru": ctx.loc_name(m.location),
            "toughness_left": m.toughness_left,
        }
        for m in st.monsters
    ]

    return {
        "status": st.status,
        "finished": engine.finished,
        "end_reason_ru": st.end_reason_ru,
        "round_number": st.round_number,
        "phase": st.phase,
        "phase_ru": PHASE_RU.get(st.phase, st.phase),
        "doom": st.doom,
        "max_doom": st.max_doom,
        "omen": st.omen,
        "omen_ru": OMEN_RU.get(st.omen, st.omen),
        "elder_tokens_on_omen": st.elder_tokens_on_omen,
        "elder_tokens_on_ancient": st.elder_tokens_on_ancient,
        "ancient_id": st.ancient_id,
        "ancient_name_ru": st.ancient_name_ru,
        "difficulty": st.difficulty,
        "difficulty_ru": DIFFICULTY_RU.get(st.difficulty, st.difficulty),
        "mysteries_solved_count": len(st.solved_mysteries),
        "mysteries_to_win": st.mysteries_to_win,
        "solved_mysteries": list(st.solved_mysteries),
        "active_mystery": active_myst,
        "rumor": rumor_d,
        "gates": gates_d,
        "monsters": monsters_d,
        "monster_limit": st.monster_limit,
        "clues_on_board_count": len(st.clues_on_board),
        "expedition_location": st.expedition_location,
        "expedition_location_ru": ctx.loc_name(st.expedition_location),
        "lead_index": st.lead_index,
        "active_investigator_index": st.active_investigator_index,
        "investigators": invs_data,
        "current_ask": ask_to_dict(engine.current_ask),
        "log_total": len(st.log),
        "new_log": st.log[max(0, log_offset):],
        "config": dict(ctx.game_config),
    }


def _safe_slot_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-а-яА-ЯёЁ]+", "_", (name or "quick").strip()).strip("_")
    return cleaned[:48] or "quick"


class GameSession:
    """Holds an active GameEngine instance and executes UI / mobile JSON actions."""

    def __init__(self, save_dir: str | Path | None = None, log_dir: str | Path | None = None) -> None:
        self.save_dir = Path(save_dir) if save_dir else Path.cwd() / "saves"
        self.logger = GameLogger(log_dir=log_dir if log_dir else default_log_dir())
        self.engine: GameEngine | None = None
        self.bot: SoloBot = SoloBot(seed=1042)
        self.log_cursor: int = 0

    def _consume_payload(self) -> dict[str, Any]:
        assert self.engine is not None
        payload = serialize_engine(self.engine, log_offset=self.log_cursor)
        payload["log_file"] = self.logger.current_log_name
        self.log_cursor = payload["log_total"]
        if self.engine.finished or self.engine.state.round_number >= 1:
            try:
                self.save_slot("autosave")
            except Exception:
                pass
        return payload

    def ensure_game(self) -> dict[str, Any]:
        if self.engine is None:
            return self.new_game(seed=42, investigator_ids=("akachi",), ancient_id="azathoth", difficulty="normal")
        return self._consume_payload()

    def new_game(
        self,
        *,
        seed: int = 42,
        investigator_ids: tuple[str, ...] | list[str] = ("akachi",),
        ancient_id: str = "azathoth",
        difficulty: str = "normal",
    ) -> dict[str, Any]:
        if isinstance(investigator_ids, str):
            investigator_ids = tuple(x.strip() for x in investigator_ids.split(",") if x.strip())
        else:
            investigator_ids = tuple(investigator_ids)
        self.engine = create_game(
            seed=int(seed),
            investigator_ids=investigator_ids or ("akachi",),
            ancient_id=ancient_id or "azathoth",
            difficulty=difficulty or "normal",
        )
        self.bot = SoloBot(seed=int(seed) + 1000)
        self.log_cursor = 0
        self.engine.start()
        self.logger.start_game(self.engine, label="ui")
        return self._consume_payload()

    def answer(self, reply: Any) -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        cur_ask = self.engine.current_ask
        if not self.engine.finished and cur_ask is not None:
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
        return self._consume_payload()

    def bot_step(self) -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        cur_ask = self.engine.current_ask
        if not self.engine.finished and cur_ask is not None:
            reply = self.bot.decide(cur_ask, self.engine.state)
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
        return self._consume_payload()

    def bot_play_until_action(self, max_steps: int = 25) -> dict[str, Any]:
        """Let bot play until it finishes current action/encounter phase or finishes game (useful in coop!)."""
        if self.engine is None:
            raise RuntimeError("No active game")
        steps = 0
        while (
            self.engine is not None
            and not self.engine.finished
            and self.engine.current_ask is not None
            and steps < max_steps
        ):
            cur_ask = self.engine.current_ask
            if steps > 0 and isinstance(cur_ask, AskChoice) and cur_ask.kind == "action":
                break
            reply = self.bot.decide(cur_ask, self.engine.state)
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
            steps += 1
        return self._consume_payload()

    def get_map(self) -> dict[str, Any]:
        if self.engine is None:
            self.ensure_game()
        assert self.engine is not None
        return map_payload(self.engine.ctx)

    def save_slot(self, name: str = "quick") -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        self.save_dir.mkdir(parents=True, exist_ok=True)
        slot = _safe_slot_name(name)
        path = self.save_dir / f"{slot}.json"
        save_game(self.engine, path)
        return {"ok": True, "slot": slot, "path": str(path)}

    def load_slot(self, name: str = "quick") -> dict[str, Any]:
        slot = _safe_slot_name(name)
        path = self.save_dir / f"{slot}.json"
        if not path.exists():
            raise FileNotFoundError(f"Сохранение «{slot}» не найдено.")
        self.engine = load_game(path)
        self.log_cursor = 0
        self.logger.start_game(self.engine, label=f"load_{slot}")
        return self._consume_payload()

    def list_saves(self) -> list[dict[str, Any]]:
        if not self.save_dir.exists():
            return []
        out = []
        for p in sorted(self.save_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                st = raw.get("state", {})
                invs = [i.get("name_ru", "") for i in st.get("investigators", [])]
                out.append({
                    "slot": p.stem,
                    "ancient_name_ru": st.get("ancient_name_ru", ""),
                    "round_number": st.get("round_number", 1),
                    "status": st.get("status", "ongoing"),
                    "investigators": invs,
                })
            except Exception:
                continue
        return out

    def list_logs(self) -> list[dict[str, Any]]:
        anc_names = {k: v.name_ru for k, v in ANCIENT_ONES.items()}
        inv_names = {i.id: i.name_ru for i in INVESTIGATORS}
        out = self.logger.list_logs()
        for rec in out:
            aid = rec.get("ancient_id", "")
            rec["ancient_name_ru"] = anc_names.get(aid, aid)
            rec["investigators_ru"] = [inv_names.get(i, i) for i in rec.get("investigators", [])]
        return out

    def read_log(self, filename: str) -> dict[str, Any]:
        text = self.logger.read_log_text(filename)
        return {"file": filename, "text": text}
