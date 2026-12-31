from __future__ import annotations

from ..engine import (
    EventBus,
    GameCtx,
    discard_asset,
    emit,
    gain_artifact,
    note,
    perform_skill_test,
    roll_die,
)
from ..events import InvestigatorDefeated, Rested
from ..model import ArtifactDef


def register_core_triggers(bus: EventBus) -> None:
    @bus.react(Rested, priority=30, name="puzzle_box_rest_trigger")
    def _puzzle_box_on_rest(ctx: GameCtx, _ev: Rested):
        if not ctx.inv.has_asset("asset21"):
            return
        from ..choices import AskYesNo

        want_open = yield AskYesNo(
            prompt_ru="У вас есть Шкатулка с секретом (asset21): пройти проверку Наблюдения - 2, чтобы попытаться открыть её и получить 1 артефакт?",
            yes_label_ru="Попробовать открыть Шкатулку с секретом (Наблюдение - 2)",
            no_label_ru="Не открывать шкатулку",
            kind="puzzle_box_rest",
        )
        if not want_open:
            yield from note(ctx, "Шкатулка с секретом не открывалась.")
            return
        res = yield from perform_skill_test(ctx, "observation", -2, purpose="Шкатулка с секретом", context_tag="puzzle_box")
        if res.passed:
            yield from discard_asset(ctx, "asset21", "успешно открыта")
            yield from gain_artifact(ctx, None, "Шкатулка с секретом")
        else:
            yield from note(ctx, "Шкатулка с секретом остаётся у сыщика.")

    @bus.react(InvestigatorDefeated, priority=5, name="investigator_defeated_handler")
    def _on_investigator_defeated(ctx: GameCtx, ev: InvestigatorDefeated):
        from ..events import GameEnded, InvestigatorReplaced
        inv = ctx.inv
        st = ctx.state
        if len(st.investigators) <= 1:
            if st.status == "ongoing":
                yield from emit(ctx, GameEnded("defeat", f"{ev.reason} Сыщик {inv.name_ru} выбыл — в соло-партии сыщики проиграли."))
            return
        # Cooperative game: replace defeated investigator with an unused investigator from the pool (Azathoth/EH rule)
        used_ids = {i.id for i in st.investigators}
        spares = [idef for iid, idef in ctx.catalog.investigators.items() if iid not in used_ids]
        if spares:
            new_def = spares[0]
            old_name = inv.name_ru
            from ..model import Investigator
            new_inv = Investigator(
                id=new_def.id,
                name_ru=new_def.name_ru,
                title_ru=new_def.title_ru,
                location=inv.location,
                hp=new_def.hp,
                max_hp=new_def.max_hp,
                sanity=new_def.sanity,
                max_sanity=new_def.max_sanity,
                skills=dict(new_def.skills),
                female=new_def.female,
                clues=[ctx.draw_clue_id() for _ in new_def.starting_clues],
                assets=list(new_def.starting_assets),
                spells=list(new_def.starting_spells),
            )
            # Lead investigator (if defeated) keeps most clues (up to 2) and half assets per EH rules
            st.investigators[st.active_investigator_index] = new_inv
            st.inv = new_inv
            yield from emit(ctx, InvestigatorReplaced(old_name_ru=old_name, new_name_ru=new_inv.name_ru))
        else:
            st.investigators_lost += 1
            inv.hp = inv.max_hp
            inv.sanity = inv.max_sanity
            inv.conditions.clear()
            inv.location = ctx.rng.choice(list(ctx.catalog.locations.keys()))
            yield from note(ctx, f"Все резервные сыщики закончились — {inv.name_ru} чудом оправился в локации {ctx.loc_name(inv.location)}.")
            if st.investigators_lost >= len(st.investigators) * 2 and st.status == "ongoing":
                yield from emit(ctx, GameEnded("defeat", f"Все сыщики побеждены ({ev.reason}). Сыщики проиграли."))


def ensure_extra_artifacts(catalog) -> None:
    if "artifact11" not in catalog.artifacts:
        catalog.artifacts["artifact11"] = ArtifactDef("artifact11", "Молниемет", "+5 сила в бою")
    if "artifact07" not in catalog.artifacts:
        catalog.artifacts["artifact07"] = ArtifactDef("artifact07", "Некрономикон", "Древний фолиант")
