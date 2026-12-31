from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .engine import GameCtx, GameEngine
from .model import (
    BoardMonster,
    ClueOnBoard,
    GameState,
    Gate,
    Investigator,
    MysteryState,
    RumorState,
)


def investigator_to_dict(inv: Investigator) -> dict[str, Any]:
    return {
        "id": inv.id,
        "name_ru": inv.name_ru,
        "title_ru": inv.title_ru,
        "location": inv.location,
        "hp": inv.hp,
        "max_hp": inv.max_hp,
        "sanity": inv.sanity,
        "max_sanity": inv.max_sanity,
        "skills": dict(inv.skills),
        "female": inv.female,
        "skill_bonuses": dict(inv.skill_bonuses),
        "clues": list(inv.clues),
        "focus": inv.focus,
        "tickets": list(inv.tickets),
        "assets": list(inv.assets),
        "artifacts": list(inv.artifacts),
        "spells": list(inv.spells),
        "flipped_spells": list(inv.flipped_spells),
        "spell_uses_this_round": sorted(inv.spell_uses_this_round),
        "conditions": list(inv.conditions),
        "rabbit_foot_used_round": inv.rabbit_foot_used_round,
        "cigarette_case_used": inv.cigarette_case_used,
        "statue_used_round": inv.statue_used_round,
        "investigator_reroll_used_round": inv.investigator_reroll_used_round,
        "ally_reroll_used_round": inv.ally_reroll_used_round,
        "combat_spell_bonus": inv.combat_spell_bonus,
        "ship_move_used_round": inv.ship_move_used_round,
        "bonus_damage_soak_round": inv.bonus_damage_soak_round,
    }


def investigator_from_dict(d: dict[str, Any]) -> Investigator:
    return Investigator(
        id=d["id"],
        name_ru=d["name_ru"],
        title_ru=d["title_ru"],
        location=d["location"],
        hp=d["hp"],
        max_hp=d["max_hp"],
        sanity=d["sanity"],
        max_sanity=d["max_sanity"],
        skills=dict(d["skills"]),
        female=d.get("female", False),
        skill_bonuses=dict(d.get("skill_bonuses", {})),
        clues=list(d.get("clues", [])),
        focus=d.get("focus", 0),
        tickets=list(d.get("tickets", [])),
        assets=list(d.get("assets", [])),
        artifacts=list(d.get("artifacts", [])),
        spells=list(d.get("spells", [])),
        flipped_spells=list(d.get("flipped_spells", [])),
        spell_uses_this_round=set(d.get("spell_uses_this_round", [])),
        conditions=list(d.get("conditions", [])),
        rabbit_foot_used_round=d.get("rabbit_foot_used_round", 0),
        cigarette_case_used=d.get("cigarette_case_used", False),
        statue_used_round=d.get("statue_used_round", 0),
        investigator_reroll_used_round=d.get("investigator_reroll_used_round", 0),
        ally_reroll_used_round=d.get("ally_reroll_used_round", 0),
        combat_spell_bonus=d.get("combat_spell_bonus", 0),
        ship_move_used_round=d.get("ship_move_used_round", 0),
        bonus_damage_soak_round=d.get("bonus_damage_soak_round", 0),
    )


def state_to_dict(st: GameState) -> dict[str, Any]:
    return {
        "seed": st.seed,
        "ancient_id": st.ancient_id,
        "ancient_name_ru": st.ancient_name_ru,
        "doom": st.doom,
        "max_doom": st.max_doom,
        "omen_index": st.omen_index,
        "elder_tokens_on_omen": st.elder_tokens_on_omen,
        "mysteries_to_win": st.mysteries_to_win,
        "investigators": [investigator_to_dict(i) for i in st.investigators],
        "active_investigator_index": st.active_investigator_index,
        "lead_index": st.lead_index,
        "difficulty": st.difficulty,
        "gates": [asdict(g) for g in st.gates],
        "monsters": [asdict(m) for m in st.monsters],
        "clues_on_board": [asdict(c) for c in st.clues_on_board],
        "reserve_assets": list(st.reserve_assets),
        "asset_deck": list(st.asset_deck),
        "artifact_deck": list(st.artifact_deck),
        "spell_deck": list(st.spell_deck),
        "clue_bank": list(st.clue_bank),
        "monster_pool": list(st.monster_pool),
        "mythos_stage_decks": {str(k): list(v) for k, v in st.mythos_stage_decks.items()},
        "mythos_deck": list(st.mythos_deck),
        "discard_mythos": list(st.discard_mythos),
        "expedition_location": st.expedition_location,
        "active_mystery": asdict(st.active_mystery) if st.active_mystery else None,
        "pending_mysteries": [asdict(m) for m in st.pending_mysteries],
        "rumor": asdict(st.rumor) if st.rumor else None,
        "half_ic_count": st.half_ic_count,
        "monster_limit": st.monster_limit,
        "elder_tokens_on_ancient": st.elder_tokens_on_ancient,
        "investigators_lost": st.investigators_lost,
        "round_number": st.round_number,
        "phase": st.phase,
        "remaining_actions": st.remaining_actions,
        "used_actions": sorted(st.used_actions),
        "free_move_used_this_turn": st.free_move_used_this_turn,
        "rest_forbidden": st.rest_forbidden,
        "reserve_forbidden": st.reserve_forbidden,
        "encounter_done": st.encounter_done,
        "ignored_monsters_this_encounter": st.ignored_monsters_this_encounter,
        "combat_cleared_bonus_contact": st.combat_cleared_bonus_contact,
        "monster_seq": st.monster_seq,
        "clue_seq": st.clue_seq,
        "spell_seq": st.spell_seq,
        "solved_mysteries": list(st.solved_mysteries),
        "status": st.status,
        "end_reason_ru": st.end_reason_ru,
        "log": list(st.log),
        "last_outcome": st.last_outcome,
    }


def _migrate_rumor(r: RumorState | None) -> RumorState | None:
    if r is None:
        return None
    if r.id == "blue_myth_01":
        if not r.location:
            r.location = "antarctica"
        if not r.contact_kind:
            r.contact_kind = "observation_spend_clues"
        if not r.how_to_solve_ru:
            r.how_to_solve_ru = "Отправьтесь в Антарктику и выберите контакт слуха «Таинственное сияние»: пройдите проверку Наблюдения и при успехе потратьте улики (1 в соло), чтобы прекратить слух."
        if not r.effect_ru:
            r.effect_ru = "Пока слух активен, врата нельзя закрывать. Если закончатся жетоны Древних, безысходность вырастет на +1 за каждые открытые врата."
        r.gate_close_forbidden = True
        r.on_zero_doom_per_gate = True
    elif r.id == "blue_myth_05":
        if not r.location:
            r.location = "location02"
        if not r.how_to_solve_ru:
            r.how_to_solve_ru = "Отправьтесь в локацию «Тихий океан (запад)» (location02) и выберите контакт «Войти в древний портал Му» (Знание или Воля - 1)."
        if not r.effect_ru:
            r.effect_ru = "Если закончатся жетоны Древних, безысходность вырастет на +1 за каждые открытые врата."
    elif r.id == "blue_myth_12":
        if not r.location:
            r.location = "rome"
        if not r.how_to_solve_ru:
            r.how_to_solve_ru = "Отправьтесь в Рим и выберите контакт слуха «Тайное общество», чтобы потратить 1 улику и убрать 1 жетон Древних."
        if not r.effect_ru:
            r.effect_ru = "Если закончатся жетоны Древних, безысходность вырастет на +2."
    elif r.id == "blue_myth_09":
        if not r.location:
            r.location = "arkham"
        if not r.contact_kind:
            r.contact_kind = "observation_spend_clues"
        if not r.how_to_solve_ru:
            r.how_to_solve_ru = "Отправьтесь в Аркхэм и выберите контакт слуха «Знак Древних»: пройдите проверку Наблюдения и при успехе потратьте 1 улику."
        if not r.effect_ru:
            r.effect_ru = "Если закончатся жетоны Древних, безысходность вырастет на +2."
    return r


def state_from_dict(d: dict[str, Any]) -> GameState:
    invs = [investigator_from_dict(i) for i in d["investigators"]]
    rumor_obj = _migrate_rumor(RumorState(**d["rumor"]) if d.get("rumor") else None)
    return GameState(
        seed=d["seed"],
        ancient_id=d["ancient_id"],
        ancient_name_ru=d["ancient_name_ru"],
        doom=d["doom"],
        max_doom=d["max_doom"],
        omen_index=d["omen_index"],
        elder_tokens_on_omen=d["elder_tokens_on_omen"],
        mysteries_to_win=d["mysteries_to_win"],
        investigators=invs,
        active_investigator_index=d.get("active_investigator_index", 0),
        lead_index=d.get("lead_index", 0),
        difficulty=d.get("difficulty", "normal"),
        gates=[Gate(**g) for g in d.get("gates", [])],
        monsters=[BoardMonster(**m) for m in d.get("monsters", [])],
        clues_on_board=[ClueOnBoard(**c) for c in d.get("clues_on_board", [])],
        reserve_assets=list(d.get("reserve_assets", [])),
        asset_deck=list(d.get("asset_deck", [])),
        artifact_deck=list(d.get("artifact_deck", [])),
        spell_deck=list(d.get("spell_deck", [])),
        clue_bank=list(d.get("clue_bank", [])),
        monster_pool=list(d.get("monster_pool", [])),
        mythos_stage_decks={int(k): list(v) for k, v in d.get("mythos_stage_decks", {}).items()},
        mythos_deck=list(d.get("mythos_deck", [])),
        discard_mythos=list(d.get("discard_mythos", [])),
        expedition_location=d.get("expedition_location", "tunguska"),
        active_mystery=MysteryState(**d["active_mystery"]) if d.get("active_mystery") else None,
        pending_mysteries=[MysteryState(**m) for m in d.get("pending_mysteries", [])],
        rumor=rumor_obj,
        half_ic_count=d.get("half_ic_count", 1),
        monster_limit=d.get("monster_limit", 4),
        elder_tokens_on_ancient=d.get("elder_tokens_on_ancient", 0),
        investigators_lost=d.get("investigators_lost", 0),
        round_number=d.get("round_number", 1),
        phase=d.get("phase", "setup"),
        remaining_actions=d.get("remaining_actions", 2),
        used_actions=set(d.get("used_actions", [])),
        free_move_used_this_turn=d.get("free_move_used_this_turn", False),
        rest_forbidden=d.get("rest_forbidden", False),
        reserve_forbidden=d.get("reserve_forbidden", False),
        encounter_done=d.get("encounter_done", False),
        ignored_monsters_this_encounter=d.get("ignored_monsters_this_encounter", False),
        combat_cleared_bonus_contact=d.get("combat_cleared_bonus_contact", False),
        monster_seq=d.get("monster_seq", 0),
        clue_seq=d.get("clue_seq", 0),
        spell_seq=d.get("spell_seq", 0),
        solved_mysteries=list(d.get("solved_mysteries", [])),
        status=d.get("status", "ongoing"),
        end_reason_ru=d.get("end_reason_ru", ""),
        log=list(d.get("log", [])),
        last_outcome=d.get("last_outcome", ""),
    )


def save_game(engine: GameEngine, path: str | Path) -> None:
    payload = {
        "version": 2,
        "game_config": dict(engine.ctx.game_config),
        "answer_history": [[kind, _encode_answer(ans)] for kind, ans in engine.ctx.answer_history],
        "state": state_to_dict(engine.state),
    }
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_game_payload(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _encode_answer(ans: Any) -> Any:
    if isinstance(ans, tuple):
        return {"__tuple__": list(ans)}
    return ans


def _decode_answer(ans: Any) -> Any:
    if isinstance(ans, dict) and "__tuple__" in ans:
        return tuple(ans["__tuple__"])
    return ans


def decode_answer_history(raw: list[list[Any]]) -> list[tuple[str, Any]]:
    return [(item[0], _decode_answer(item[1])) for item in raw]
