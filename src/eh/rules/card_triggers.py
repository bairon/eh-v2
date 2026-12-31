from __future__ import annotations

from ..choices import AskChoice, AskYesNo, ChoiceOption
from ..engine import (
    EventBus,
    GameCtx,
    apply_health_delta,
    apply_sanity_delta,
    discard_condition,
    emit,
    gain_clue,
    improve_skill,
    note,
    roll_die,
)
from ..events import (
    ActionPhaseEnded,
    BeforeConditionGain,
    BeforeSkillTest,
    ConditionGained,
    GateClosed,
    MonsterDefeated,
    Rested,
)
from ..model import SKILL_RU


def _pick_lowest_skill(ctx: GameCtx) -> str | None:
    cands = ["lore", "will", "observation", "strength", "influence"]
    improvable = [sk for sk in cands if ctx.inv.skill_bonuses.get(sk, 0) < 2]
    if not improvable:
        return None
    improvable.sort(key=lambda sk: (ctx.inv.skill_bonuses.get(sk, 0), ctx.inv.skills.get(sk, 1)))
    return improvable[0]


def register_card_and_investigator_triggers(bus: EventBus) -> None:
    # --- Investigator passive skill & combat modifiers ---

    @bus.modify(BeforeSkillTest, priority=20, name="investigator_skill_bonuses")
    def _investigator_bonuses(ctx: GameCtx, ev: BeforeSkillTest) -> BeforeSkillTest:
        inv = ctx.inv
        has_ally = any(
            ctx.catalog.assets.get(aid) and ctx.catalog.assets[aid].classification == "ally"
            for aid in inv.assets
        )
        if inv.id == "akachi":
            if ev.context_tag == "combat_will" and ev.skill == "will":
                ev.bonus_dice += 1
            if ev.other_world or ev.context_tag in ("search_contact", "mystery_contact"):
                ev.bonus_dice += 1
        elif inv.id == "diana" and ev.context_tag == "spell_cast":
            ev.bonus_dice += 1
        elif inv.id == "jacqueline":
            if ev.skill == "will":
                ev.bonus_dice += 1
            if inv.investigator_reroll_used_round != ctx.state.round_number:
                inv.investigator_reroll_used_round = ctx.state.round_number
                ev.bonus_dice += 1
        elif inv.id == "jim":
            if ev.context_tag == "combat_will" and ev.skill == "will":
                ev.bonus_dice += 1
        elif inv.id == "leo":
            if ev.context_tag == "combat_strength" and has_ally:
                ev.bonus_dice += 1
        elif inv.id == "lily" and ev.context_tag in ("combat_will", "combat_strength"):
            ev.bonus_dice += 1
        elif inv.id == "lola":
            # +1 die to her lowest base skill
            min_val = min(inv.skills.values())
            if inv.skills.get(ev.skill, 0) == min_val:
                ev.bonus_dice += 1
        elif inv.id == "mark" and ev.context_tag == "combat_strength" and ev.skill == "strength":
            ev.bonus_dice += 1
        elif inv.id == "norman" and ev.context_tag == "spell_cast" and ev.skill == "lore":
            ev.bonus_dice += 2
        elif inv.id == "silas" and ev.context_tag == "location_contact":
            loc = ctx.catalog.locations.get(inv.location)
            if loc and loc.space == "sea":
                ev.bonus_dice += 1
        elif inv.id == "trish":
            if ev.skill == "observation":
                loc = ctx.catalog.locations.get(inv.location)
                if ev.context_tag == "search_contact" or (loc and loc.space == "city" and not ev.other_world):
                    ev.bonus_dice += 1
        elif inv.id == "charlie" and has_ally:
            ev.bonus_dice += 1
        return ev

    # --- Passive Asset & Artifact Skill Bonuses (max 1 per skill per EH rules) ---

    @bus.modify(BeforeSkillTest, priority=25, name="passive_asset_and_artifact_bonuses")
    def _passive_bonuses(ctx: GameCtx, ev: BeforeSkillTest) -> BeforeSkillTest:
        inv = ctx.inv
        best_asset_bonus = 0
        for aid in inv.assets:
            adef = ctx.catalog.assets.get(aid)
            if not adef:
                continue
            # Urban Guide (asset39): +1 die to all skill checks while in a city (not Other World)
            if adef.special == "urban_guide" and not ev.other_world:
                loc = ctx.catalog.locations.get(inv.location)
                if loc and loc.space == "city":
                    best_asset_bonus = max(best_asset_bonus, 1)
            for sk, val in adef.skill_bonus:
                if sk == ev.skill:
                    best_asset_bonus = max(best_asset_bonus, val)
        ev.bonus_dice += best_asset_bonus

        # Artifacts
        if ev.other_world:
            best_art_ow = max(
                (ctx.catalog.artifacts[a].other_world_bonus for a in inv.artifacts if a in ctx.catalog.artifacts),
                default=0,
            )
            ev.bonus_dice += best_art_ow
        if ev.context_tag == "spell_cast" and ev.skill == "lore" and inv.has_asset("asset07"):
            ev.bonus_dice += 1
        if ev.context_tag in ("combat_strength", "combat_strength_holy_water"):
            if ev.context_tag == "combat_strength_holy_water":
                best_weapon = 5
            else:
                best_weapon = max(
                    (ctx.catalog.assets[a].combat_strength_bonus for a in inv.assets if a in ctx.catalog.assets),
                    default=0,
                )
                if "artifact10" in inv.artifacts:
                    best_weapon = max(best_weapon, 3)
                if "artifact11" in inv.artifacts:
                    best_weapon = max(best_weapon, 5)
            ev.bonus_dice += best_weapon
        if ev.context_tag == "combat_will":
            best_will = max(
                (ctx.catalog.assets[a].combat_will_bonus for a in inv.assets if a in ctx.catalog.assets),
                default=0,
            )
            if "artifact10" in inv.artifacts:
                best_will = max(best_will, 2)
            ev.bonus_dice += best_will
        return ev

    # --- Pocket Watch (asset40): immune to detained («Заключение») ---

    @bus.modify(BeforeConditionGain, priority=15, name="pocket_watch_prevents_detained")
    def _pocket_watch(ctx: GameCtx, ev: BeforeConditionGain) -> BeforeConditionGain:
        if ev.condition_id == "detained" and ctx.inv.has_asset("asset40"):
            ev.blocked = True
            ev.block_reason_ru = "Карманные часы (asset40) защищают от состояния «Заключение»!"
        return ev

    # --- Rested triggers (King James Bible, Witch Doctor, injury/hallucinations) ---

    @bus.react(Rested, priority=20, name="king_james_bible_rest_bonus")
    def _king_james_bible(ctx: GameCtx, _ev: Rested):
        if ctx.inv.has_asset("asset20"):
            yield from apply_sanity_delta(ctx, 1, "Библия короля Якова при отдыхе")

    @bus.react(Rested, priority=25, name="witch_doctor_rest_bonus")
    def _witch_doctor(ctx: GameCtx, _ev: Rested):
        if not ctx.inv.has_asset("asset28"):
            return
        if "cursed" in ctx.inv.conditions:
            yield from discard_condition(ctx, "cursed", "Знахарь при отдыхе")
            yield from note(ctx, "Знахарь (asset28) снял Проклятие.")
        else:
            yield from apply_health_delta(ctx, 1, "Знахарь при отдыхе")

    @bus.react(Rested, priority=40, name="rest_condition_recovery")
    def _rest_conditions(ctx: GameCtx, _ev: Rested):
        if "injury" in ctx.inv.conditions and roll_die(ctx) >= 5:
            yield from discard_condition(ctx, "injury", "отдых (бросок 5-6)")
        if "hallucinations" in ctx.inv.conditions and roll_die(ctx) >= 5:
            yield from discard_condition(ctx, "hallucinations", "отдых (бросок 5-6)")

    # --- MonsterDefeated triggers (Diana Stanley, Lodge Researcher asset34, Sword/Lightning Gun) ---

    @bus.react(MonsterDefeated, priority=25, name="monster_defeated_triggers")
    def _on_monster_defeated(ctx: GameCtx, ev: MonsterDefeated):
        if ctx.inv.id == "diana":
            yield from apply_sanity_delta(ctx, 1, f"победа Дианы над {ev.monster_name_ru}")
        if ctx.inv.has_asset("asset34"):
            yield from apply_sanity_delta(ctx, 1, f"Исследователь Ложи ({ev.monster_name_ru})")
            yield from gain_clue(ctx, f"Исследователь Ложи ({ev.monster_name_ru})")
        if "artifact10" in ctx.inv.artifacts or "artifact11" in ctx.inv.artifacts:
            yield from apply_sanity_delta(ctx, 1, f"магическое оружие ({ev.monster_name_ru})")

    # --- GateClosed triggers (Gate Box artifact02 -> +1 clue; Akachi teleport to clue location) ---

    @bus.react(GateClosed, priority=25, name="gate_box_bonus_clue_on_gate_closed")
    def _on_gate_closed(ctx: GameCtx, ev: GateClosed):
        if ev.rumor_cleared_id is not None:
            return
        if any(
            ctx.catalog.artifacts.get(aid) and ctx.catalog.artifacts[aid].gate_closed_bonus_clue
            for aid in ctx.inv.artifacts
        ):
            yield from gain_clue(ctx, "Шкатулка врат (закрытие врат)")
        if ctx.inv.id == "akachi" and ctx.state.status == "ongoing" and ctx.state.clues_on_board:
            from ..events import Moved
            clue_locs = []
            for c in ctx.state.clues_on_board:
                if c.location != ctx.inv.location and c.location not in clue_locs:
                    clue_locs.append(c.location)
            if clue_locs:
                opts = [ChoiceOption("STAY", f"Остаться в {ctx.loc_name(ctx.inv.location)}")] + [
                    ChoiceOption(lid, f"Переместиться в {ctx.loc_name(lid)} (улика на поле)") for lid in clue_locs
                ]
                dest = yield AskChoice(
                    prompt_ru="Способность Акачи Оньеле: врата закрыты! Можете переместиться в любую локацию с уликой на поле.",
                    options=tuple(opts),
                    kind="akachi_teleport",
                )
                if dest in clue_locs:
                    old_loc = ctx.inv.location
                    ctx.inv.location = dest
                    yield from emit(ctx, Moved(from_location=old_loc, to_location=dest, route_type="akachi_ability", spent_ticket=None))
                    yield from note(ctx, f"Акачи Оньеле переместилась в {ctx.loc_name(dest)} благодаря способности Шаманки.")

    # --- ActionPhaseEnded trigger (Lily Chen improves her lowest skill!) ---

    @bus.react(ActionPhaseEnded, priority=30, name="lily_end_of_action_skill_improvement")
    def _lily_end_actions(ctx: GameCtx, _ev: ActionPhaseEnded):
        if ctx.inv.id != "lily" or ctx.state.status != "ongoing":
            return
        best_sk = _pick_lowest_skill(ctx)
        if best_sk:
            yield from improve_skill(ctx, best_sk, 1, "боевые искусства Лили (конец фазы действий)")
