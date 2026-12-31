from __future__ import annotations

import random

from .choices import Answer, Ask, AskChoice, AskDieReroll, AskYesNo
from .data.board import BOARD_LOCATIONS
from .data.cards import ASSETS
from .model import GameState


class SoloBot:
    """Compact heuristic player for solo and 1-4 investigator cooperative games."""

    def __init__(self, seed: int = 0) -> None:
        self.rng = random.Random(seed)

    def decide(self, ask: Ask, state: GameState) -> Answer:
        inv = state.inv
        if isinstance(ask, AskYesNo):
            if ask.kind == "puzzle_box_rest":
                return inv.sanity >= 3 and len(inv.clues) >= 1
            if ask.kind in ("myst02_place_clue", "myst03_spend_clue", "myst01_contact", "myst04_contact", "shub_monster_hunt", "rumor_spend_clue"):
                return True
            if ask.kind == "yog_gate_seal_choice":
                return bool(inv.clues) or len(inv.spells) >= 2
            if ask.kind == "yog_spell_cast_choice":
                return len(inv.clues) >= 2
            if ask.kind == "cast_mists":
                return inv.hp <= 3 or inv.sanity <= 2
            if ask.kind == "use_bandages":
                return inv.hp <= 3
            if ask.kind == "use_whiskey":
                return inv.sanity <= 3
            if ask.kind == "cast_heroic_spirit":
                return inv.sanity <= 3 or inv.skill_value("lore") >= 4
            if ask.kind == "cast_combat_spell":
                return True
            if ask.kind == "use_holy_water_combat":
                return monster_toughness_here(state) >= 2 or inv.hp <= 3
            if ask.kind == "use_kerosene_combat":
                return monster_toughness_here(state) >= 2 or inv.hp <= 3
            if ask.kind == "spell_discard_or_sanity":
                return inv.sanity >= 4
            if ask.kind == "mitigate_sanity_clue":
                return inv.sanity <= 3 and len(inv.clues) >= 1
            if ask.kind == "mark_soak_damage":
                return inv.hp <= 3
            return True

        if isinstance(ask, AskDieReroll):
            non_succ = [i for i, v in enumerate(ask.rolls) if v not in ask.success_faces]
            if not non_succ:
                return "accept_fail"
            idx = non_succ[0]
            if ask.free_reroll_source:
                return ("free", idx)
            critical = any(
                k in ask.purpose
                for k in ("Ином мире", "Тайна", "Воля против", "Сила против", "Туманы", "Заклинание")
            )
            if ask.can_cigarette_case and critical and ask.clues_count == 0:
                return "cigarette_case"
            if ask.purpose.startswith("Приобретение активов") and len(inv.clues) <= 1:
                return "accept_fail"
            if ask.purpose.startswith("Шкатулка с секретом") and len(inv.clues) <= 1:
                return "accept_fail"
            if ask.clues_count > 0 and len(inv.clues) >= 1:
                return ("clue", idx)
            if ask.can_cigarette_case and critical:
                return "cigarette_case"
            return "accept_fail"

        if isinstance(ask, AskChoice):
            return self._decide_choice(ask, state)

        return None

    def _decide_choice(self, ask: AskChoice, state: GameState) -> Answer:
        opts = [o.id for o in ask.options]
        inv = state.inv

        if ask.kind == "action":
            if "SPECIAL_ACTION" in opts and self._wants_special_action(state):
                return "SPECIAL_ACTION"
            if "REST" in opts and (inv.hp <= 2 or inv.sanity <= 2):
                return "REST"
            if "CAST_SPELL" in opts and self._wants_action_spell(state):
                return "CAST_SPELL"
            if "TRADE" in opts and "TRADE" not in state.used_actions and len(inv.clues) >= 3:
                partners_here = [i for i in state.investigators if i is not inv and i.location == inv.location]
                if any(len(p.clues) == 0 for p in partners_here):
                    return "TRADE"
            target = self._preferred_move_target(state)
            wants_move = target is not None and target != inv.location
            can_move_opt = any(o.id == "MOVE" for o in ask.options)
            if "PREPARE_FOR_TRAVEL" in opts and "PREPARE_FOR_TRAVEL" not in state.used_actions and len(inv.tickets) == 0:
                if wants_move or state.gates or (state.active_mystery and state.active_mystery.token_location and state.active_mystery.token_location != inv.location):
                    return "PREPARE_FOR_TRAVEL"
            if can_move_opt and wants_move and self._can_make_progress_move(state, target):
                return "MOVE"
            if "REST" in opts and "REST" not in state.used_actions and (inv.hp < inv.max_hp or inv.sanity < inv.max_sanity):
                return "REST"
            if "ACQUIRE_ASSET" in opts and "ACQUIRE_ASSET" not in state.used_actions and len(inv.assets) < 4:
                if inv.hp >= 3 and inv.sanity >= 3:
                    return "ACQUIRE_ASSET"
            if "PREPARE_FOR_TRAVEL" in opts and "PREPARE_FOR_TRAVEL" not in state.used_actions and len(inv.tickets) < 2:
                return "PREPARE_FOR_TRAVEL"
            return "SKIP_ACTIONS" if "SKIP_ACTIONS" in opts else opts[-1]

        if ask.kind == "special_action":
            return self._pick_special_action(state, opts) or ("CANCEL" if "CANCEL" in opts else opts[0])

        if ask.kind == "lily_balance_choice":
            if "HP_TO_SAN" in opts and inv.hp <= 3 and inv.sanity >= 4:
                return "HP_TO_SAN"
            if "SAN_TO_HP" in opts and inv.sanity <= 3 and inv.hp >= 4:
                return "SAN_TO_HP"
            return "CANCEL"

        if ask.kind == "cast_action_spell":
            mons_here = [m for m in state.monsters if m.location == inv.location]
            if mons_here and any(s in opts for s in ("spell05", "spell06")):
                return next(s for s in opts if s in ("spell05", "spell06"))
            if any(s in opts for s in ("spell07", "spell08")) and inv.skill_value("lore") + 1 >= 3:
                return next(s for s in opts if s in ("spell07", "spell08"))
            return "CANCEL" if "CANCEL" in opts else opts[-1]

        if ask.kind == "conjuration_asset":
            prefs = ("asset37", "asset36", "asset32", "asset26", "asset20", "asset14", "asset15", "asset16", "asset01", "asset08", "asset22", "asset23")
            for p in prefs:
                if p in opts:
                    return p
            non_skip = [o for o in opts if o != "SKIP"]
            return non_skip[0] if non_skip else "SKIP"

        if ask.kind == "contact":
            for o in opts:
                if o.startswith("CAST_CONTACT_SPELL:"):
                    sid = o.split(":", 1)[1]
                    if sid in ("spell01", "spell02") and inv.skill_value("will") >= 3 and "CONTACT_OTHER_WORLD_GATE" not in opts and "CONTACT_MYSTERY" not in opts and "CONTACT_RUMOR" not in opts:
                        return o
            for pref in ("CONTACT_MYSTERY", "CONTACT_RUMOR", "CONTACT_OTHER_WORLD_GATE", "CONTACT_RESEARCH_CLUE", "CONTACT_EXPEDITION", "CONTACT_LOCATION"):
                if pref in opts:
                    return pref
            return opts[0]

        if ask.kind == "akachi_teleport":
            target = self._preferred_move_target(state)
            if target and target in opts:
                return target
            non_stay = [o for o in opts if o != "STAY"]
            if non_stay:
                non_stay.sort(key=lambda lid: self._bfs_dist(inv.location, lid))
                return non_stay[0]
            return "STAY"

        if ask.kind == "clairvoyance_location":
            opts_sorted = sorted(opts, key=lambda lid: self._bfs_dist(inv.location, lid))
            return opts_sorted[0] if opts_sorted else opts[0]

        if ask.kind == "charter_flight":
            target = self._preferred_move_target(state)
            if target and target in opts:
                return target
            for pref_lid in ("antarctica", "tunguska", "london", "tokyo", "sanfrancisco"):
                if pref_lid in opts:
                    return pref_lid
            return opts[0]

        if ask.kind == "move":
            target = self._preferred_move_target(state)
            if target and state.inv.location == target and "CANCEL" in opts:
                return "CANCEL"
            if any("Завершить перемещение" in o.label_ru for o in ask.options) and len(inv.tickets) == 0 and "CANCEL" in opts:
                return "CANCEL"
            if target and target in opts:
                return target
            if target:
                cur_d = self._bfs_dist(state.inv.location, target)
                best = None
                best_d = cur_d
                for o in opts:
                    if o == "CANCEL":
                        continue
                    d = self._bfs_dist(o, target)
                    if d < best_d:
                        best_d = d
                        best = o
                if best:
                    return best
                # If this is a paid move (free move already used and legs == 0) and NO offered option gets closer to target, pick a valid non-cancel or CANCEL cleanly!
                if "CANCEL" in opts:
                    return "CANCEL"
            non_cancel = [o for o in opts if o != "CANCEL"]
            return self.rng.choice(non_cancel) if non_cancel else "CANCEL"

        if ask.kind == "pass_lead_token":
            non_keep = [o for o in opts if o != "KEEP"]
            return non_keep[0] if non_keep else "KEEP"

        if ask.kind == "trade_partner":
            non_cancel = [o for o in opts if o != "CANCEL"]
            return non_cancel[0] if non_cancel else "CANCEL"

        if ask.kind == "trade_item":
            if "GIVE_CLUE" in opts:
                return "GIVE_CLUE"
            return "CANCEL" if "CANCEL" in opts else opts[0]

        if ask.kind == "rest_focus_choice":
            hp_missing = inv.max_hp - inv.hp
            san_missing = inv.max_sanity - inv.sanity
            if "HP" in opts and hp_missing > 0 and hp_missing >= san_missing:
                return "HP"
            if "SANITY" in opts and san_missing > 0:
                return "SANITY"
            if "HP" in opts and hp_missing > 0:
                return "HP"
            return "SKIP"

        if ask.kind == "detained_reckoning":
            return "test"

        if ask.kind == "yellow_12_choice":
            return "clue"

        if ask.kind == "mythos_dark_pact":
            if "accept" in opts and len(inv.clues) <= 1 and inv.sanity <= 3:
                return "accept"
            if "refuse" in opts and inv.sanity >= 3:
                return "refuse"
            return opts[0]

        if ask.kind == "pick_omen":
            gate_omens = [g.omen for g in state.gates]
            if not gate_omens:
                return "KEEP"
            return "KEEP" if state.omen not in gate_omens else opts[1]

        if ask.kind == "acquire_asset":
            prefs = (
                "asset24", "asset25", "asset36", "asset37", "asset31", "asset32", "asset26",
                "asset05", "asset17", "asset18",
                "asset20", "asset28", "asset40", "asset22", "asset23", "asset08", "asset09",
                "asset14", "asset15", "asset16", "asset01", "asset12", "asset34", "asset39",
            )
            has_weapon = any(a in inv.assets for a in ("asset24", "asset25", "asset26", "asset31", "asset32", "asset36", "asset37")) or "artifact11" in inv.artifacts
            has_ally = any(a in ("asset01", "asset10", "asset12", "asset14", "asset15", "asset16", "asset28", "asset34", "asset39") for a in inv.assets)
            for p in prefs:
                if p not in opts:
                    continue
                if inv.id in ("charlie", "leo") and p in ("asset01", "asset12", "asset14", "asset15", "asset16", "asset28", "asset34", "asset39") and has_ally:
                    continue
                if p in ("asset22", "asset23", "asset08") and inv.hp == inv.max_hp and inv.sanity == inv.max_sanity and len(inv.assets) >= 2:
                    continue
                return p
            if "CREDIT" in opts and not has_weapon and len(inv.assets) < 4:
                asset_costs = {a.id: a.cost for a in ASSETS}
                for w in ("asset24", "asset36", "asset37", "asset31"):
                    if w in state.reserve_assets and asset_costs.get(w, 99) <= 4:
                        return "CREDIT"
            return "DONE" if "DONE" in opts else opts[0]

        if ask.kind == "discard_reserve":
            return "SKIP" if "SKIP" in opts else opts[0]

        if ask.kind == "prepare_travel":
            non_cancel = [o for o in opts if o != "CANCEL"]
            return "ship" if "ship" in non_cancel else (non_cancel[0] if non_cancel else "CANCEL")

        return opts[0]

    def _available_special_ids(self, state: GameState) -> list[str]:
        inv = state.inv
        st = state
        out: list[str] = []
        if "detained" in inv.conditions and "SPECIAL:detained" not in st.used_actions:
            out.append("detained")
        if "debt" in inv.conditions and "SPECIAL:debt" not in st.used_actions:
            out.append("debt")
        if inv.id == "diana" and "SPECIAL:diana_expel" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
            out.append("diana_expel")
        if inv.id == "lily" and "SPECIAL:lily_balance" not in st.used_actions:
            can_hp_to_san = inv.hp > 1 and inv.sanity < inv.max_sanity
            can_san_to_hp = inv.sanity > 1 and inv.hp < inv.max_hp
            if can_hp_to_san or can_san_to_hp:
                out.append("lily_balance")
        if inv.id == "charlie" and "SPECIAL:charlie_extra" not in st.used_actions:
            has_ally = any(
                aid in ("asset01", "asset10", "asset12", "asset14", "asset15", "asset16", "asset28", "asset34", "asset39")
                for aid in inv.assets
            )
            if has_ally:
                out.append("charlie_extra")
        if inv.has_asset("asset10") and "SPECIAL:asset10" not in st.used_actions:
            out.append("asset10")
        if inv.has_asset("asset27") and "SPECIAL:asset27" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
            out.append("asset27")
        if inv.has_asset("asset38") and "SPECIAL:asset38" not in st.used_actions:
            out.append("asset38")
        if inv.has_artifact("artifact01") and "SPECIAL:artifact01" not in st.used_actions and inv.sanity > 1 and any(m.location == inv.location for m in st.monsters):
            out.append("artifact01")
        if inv.has_artifact("artifact03") and "SPECIAL:artifact03" not in st.used_actions and inv.hp > 2 and inv.sanity > 2 and any(m.location == inv.location for m in st.monsters):
            out.append("artifact03")
        if inv.has_artifact("artifact05") and "SPECIAL:artifact05" not in st.used_actions and inv.sanity > 1:
            out.append("artifact05")
        if inv.has_artifact("artifact07") and "SPECIAL:artifact07" not in st.used_actions:
            out.append("artifact07")
        if inv.has_artifact("artifact08") and "SPECIAL:artifact08" not in st.used_actions:
            out.append("artifact08")
        if inv.has_artifact("artifact09") and "SPECIAL:artifact09" not in st.used_actions and inv.sanity > 1:
            out.append("artifact09")
        if inv.has_artifact("artifact11") and "SPECIAL:artifact11" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
            out.append("artifact11")
        if inv.has_artifact("artifact12") and "SPECIAL:artifact12" not in st.used_actions and not any(m.location == inv.location for m in st.monsters):
            out.append("artifact12")
        return out

    def _pick_special_action(self, state: GameState, opts: list[str]) -> str | None:
        inv = state.inv
        mons_here = [m for m in state.monsters if m.location == inv.location]
        if "detained" in opts:
            return "detained"
        if "debt" in opts and not mons_here:
            return "debt"
        if "diana_expel" in opts and mons_here and (inv.hp <= 3 or monster_toughness_here(state) >= 2 or inv.id == "diana"):
            return "diana_expel"
        if "asset27" in opts and mons_here and (len(mons_here) >= 2 or monster_toughness_here(state) >= 2):
            return "asset27"
        if "lily_balance" in opts:
            if inv.hp > 1 and inv.sanity < inv.max_sanity and ((inv.hp <= 3 and inv.sanity >= 4) or (inv.sanity <= 2 and inv.hp >= 4)):
                return "lily_balance"
            if inv.sanity > 1 and inv.hp < inv.max_hp and ((inv.sanity <= 3 and inv.hp >= 4) or (inv.hp <= 2 and inv.sanity >= 4)):
                return "lily_balance"
        if "charlie_extra" in opts:
            target = self._preferred_move_target(state)
            in_city = any(l.id == inv.location and l.space == "city" for l in BOARD_LOCATIONS)
            if (target not in (None, inv.location) and len(inv.tickets) > 0) or (in_city and inv.hp >= 3 and inv.sanity >= 3 and "ACQUIRE_ASSET" not in state.used_actions and len(inv.assets) < 3):
                return "charlie_extra"
        if "artifact01" in opts and mons_here and inv.skill_value("lore") >= 4:
            return "artifact01"
        if "artifact03" in opts and mons_here and monster_toughness_here(state) >= 4 and inv.hp >= 5 and inv.sanity >= 5:
            return "artifact03"
        if "artifact11" in opts and mons_here:
            return "artifact11"
        if "asset38" in opts and ("cursed" in inv.conditions or "bless" not in inv.conditions):
            return "asset38"
        if "artifact05" in opts and inv.sanity >= 4 and self._preferred_move_target(state) not in (None, inv.location):
            return "artifact05"
        if "artifact09" in opts and len(inv.clues) == 0 and inv.sanity >= 4:
            return "artifact09"
        if "artifact08" in opts and inv.skill_value("lore") >= 4:
            return "artifact08"
        if "artifact07" in opts and inv.skill_value("lore") >= 4 and len(inv.spells) < 2:
            return "artifact07"
        if "asset10" in opts and len(inv.assets) < 4:
            return "asset10"
        if "debt" in opts:
            return "debt"
        return None

    def _wants_special_action(self, state: GameState) -> bool:
        opts = self._available_special_ids(state)
        return self._pick_special_action(state, opts) is not None

    def _wants_action_spell(self, state: GameState) -> bool:
        inv = state.inv
        mons_here = [m for m in state.monsters if m.location == inv.location]
        if mons_here and any(s in inv.spells and s not in inv.spell_uses_this_round for s in ("spell05", "spell06")):
            return True
        if any(s in inv.spells and s not in inv.spell_uses_this_round for s in ("spell07", "spell08")) and inv.skill_value("lore") + 1 >= 4 and inv.sanity >= 3:
            return True
        return False

    def _can_make_progress_move(self, state: GameState, target: str | None) -> bool:
        if not target:
            return False
        if not state.free_move_used_this_turn:
            return True
        inv = state.inv
        loc_map = {loc.id: loc for loc in BOARD_LOCATIONS}
        loc = loc_map.get(inv.location)
        if not loc:
            return False
        cur_d = self._bfs_dist(inv.location, target)
        for nid, rtype in loc.neighbors().items():
            if rtype in ("train", "ship") and (("train" if rtype == "train" else "ship") in inv.tickets):
                if self._bfs_dist(nid, target) < cur_d:
                    return True
        return False

    def _preferred_move_target(self, state: GameState) -> str | None:
        inv = state.inv
        m = state.active_mystery
        monsters_at = {mn.location for mn in state.monsters}
        has_weapon = any(a in inv.assets for a in ("asset24", "asset25", "asset26", "asset29", "asset31", "asset32", "asset36", "asset37")) or "artifact10" in inv.artifacts or "artifact11" in inv.artifacts
        can_bypass_monsters = (
            any(s in inv.spells for s in ("spell09", "spell10"))
            or "artifact06" in inv.artifacts
            or inv.id == "diana"
            or (inv.hp >= 4 and inv.skill_value("strength") >= 3)
        )
        # 1. If we have a clue and need to place Elder token on tunguska/true_name mystery, go there!
        if m and not m.solved and m.kind in ("tunguska_elder", "true_name") and m.elder_tokens < m.tokens_needed and m.token_location:
            if len(inv.clues) >= m.tokens_needed:
                if inv.location == m.token_location:
                    return None
                return m.token_location
        # 2. Heal if low HP/Sanity and not already in a safe city without monsters
        if (inv.hp <= 2 or inv.sanity <= 2) and (inv.location in monsters_at or not any(l.id == inv.location and l.space == "city" for l in BOARD_LOCATIONS)):
            safe_cities = [loc.id for loc in BOARD_LOCATIONS if loc.space == "city" and loc.id not in monsters_at]
            if safe_cities:
                safe_cities.sort(key=lambda loc_id: self._bfs_dist(inv.location, loc_id))
                return safe_cities[0]
        # 3. Close active rumor if it threatens gate closing or has a known location!
        r = state.rumor
        if r and r.location:
            need_rumor_clues = r.clues_needed if r.contact_kind == "observation_spend_clues" else (1 if r.contact_kind == "spend_clues" else 0)
            if len(inv.clues) >= need_rumor_clues:
                if inv.location == r.location:
                    return None
                return r.location
        # 4. Close open gates (if myst03 is active, strongly prefer remote gate matching current omen!)
        if state.gates and not (state.rumor and state.rumor.gate_close_forbidden):
            if any(g.location == inv.location for g in state.gates):
                return None
            viable_gates = [
                g for g in state.gates
                if g.location != inv.location and (g.location not in monsters_at or has_weapon or can_bypass_monsters or inv.hp >= 4)
            ]
            if viable_gates:
                need_match = bool(m and not m.solved and m.kind == "gate_match_omen")
                viable_gates.sort(
                    key=lambda g: (
                        0 if (need_match and g.omen == state.omen) else 1,
                        sum(mn.toughness_left for mn in state.monsters if mn.location == g.location) * 2
                        + self._bfs_dist(inv.location, g.location),
                        g.omen != state.omen,
                    )
                )
                return viable_gates[0].location
        # 5. Solve non-location mysteries (monster_hunt / yog_gate_seal / yog_spell_cast) by seeking monsters or spells
        if m and not m.solved and m.kind == "monster_hunt" and state.monsters:
            if any(mn.location == inv.location for mn in state.monsters):
                return None
            m_locs = sorted({mn.location for mn in state.monsters}, key=lambda lid: self._bfs_dist(inv.location, lid))
            if m_locs:
                return m_locs[0]
        # 6. Collect closest clue on board (higher priority if active rumor needs a clue to close!)
        if state.clues_on_board and len(inv.clues) < (3 if not (r and r.location) else max(2, r.clues_needed)):
            if any(c.location == inv.location for c in state.clues_on_board):
                return None
            safe_clues = [c.location for c in state.clues_on_board if c.location not in monsters_at]
            pool = safe_clues if safe_clues else [c.location for c in state.clues_on_board]
            if pool:
                pool.sort(key=lambda loc_id: self._bfs_dist(inv.location, loc_id))
                return pool[0]
        # 7. Go to mystery location even without clue yet if true_name / tunguska is active
        if m and not m.solved and m.kind in ("tunguska_elder", "true_name") and m.elder_tokens < m.tokens_needed and m.token_location and m.token_location != inv.location:
            return m.token_location
        return None

    @staticmethod
    def _bfs_dist(src: str, dst: str) -> int:
        if src == dst:
            return 0
        loc_map = {loc.id: loc for loc in BOARD_LOCATIONS}
        q = [(src, 0)]
        seen = {src}
        while q:
            cur, d = q.pop(0)
            loc = loc_map.get(cur)
            if not loc:
                continue
            for nb in loc.neighbors():
                if nb == dst:
                    return d + 1
                if nb not in seen:
                    seen.add(nb)
                    q.append((nb, d + 1))
        return 999


def monster_toughness_here(state: GameState) -> int:
    return sum(m.toughness_left for m in state.monsters if m.location == state.inv.location)
