from __future__ import annotations

from ..choices import AskChoice, ChoiceOption
from ..engine import (
    EventBus,
    GameCtx,
    apply_doom_delta,
    apply_health_delta,
    apply_sanity_delta,
    discard_condition,
    emit,
    note,
    perform_skill_test,
)
from ..events import BeforeSkillTest, ConditionReckoned, Event, ReckoningStarted
from ..model import SKILL_RU


def register_condition_triggers(bus: EventBus) -> None:
    @bus.modify(BeforeSkillTest, priority=10, name="bless_curse_success_faces")
    def _bless_curse_faces(ctx: GameCtx, ev: BeforeSkillTest) -> BeforeSkillTest:
        if "cursed" in ctx.inv.conditions:
            ev.success_faces = (6,)
        elif "bless" in ctx.inv.conditions:
            ev.success_faces = (4, 5, 6)
        return ev

    @bus.react(ReckoningStarted, priority=40, name="conditions_reckoning")
    def _conditions_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        orig_idx = ctx.state.active_investigator_index
        for inv_idx in range(len(ctx.state.investigators)):
            if ctx.state.status != "ongoing":
                break
            ctx.set_active_investigator(inv_idx)
            for cond_id in list(ctx.inv.conditions):
                if ctx.state.status != "ongoing":
                    break
                yield from _reckon_single_condition(ctx, cond_id)
        ctx.set_active_investigator(orig_idx)


def _reckon_single_condition(ctx: GameCtx, cond_id: str):
    if cond_id == "bless":
        die = ctx.rng.randint(1, 6)
        if die <= 2:
            yield from discard_condition(ctx, "bless", f"расплата (выпало {die})")
            yield from emit(ctx, ConditionReckoned("bless", f"бросок кубика: {die}, Благословение сброшено."))
        else:
            yield from emit(ctx, ConditionReckoned("bless", f"бросок кубика: {die}, Благословение остаётся."))
    elif cond_id == "cursed":
        die = ctx.rng.randint(1, 6)
        if die == 6:
            yield from discard_condition(ctx, "cursed", "расплата (выпало 6)")
            yield from emit(ctx, ConditionReckoned("cursed", "бросок кубика: 6, Проклятие сброшено."))
        else:
            yield from emit(ctx, ConditionReckoned("cursed", f"бросок кубика: {die}, Проклятие остаётся."))
    elif cond_id == "detained":
        yield from _resolve_detained_reckoning(ctx)
    elif cond_id == "debt":
        res = yield from perform_skill_test(ctx, "will", -1, purpose="Расплата: Долг (воля-1)")
        if res.passed:
            yield from discard_condition(ctx, "debt", "выплачен по расплате")
            yield from emit(ctx, ConditionReckoned("debt", "проверка воли-1 пройдена, Долг сброшен."))
        else:
            yield from apply_sanity_delta(ctx, -2, "расплата Долга")
            yield from discard_condition(ctx, "debt", "взыскан по расплате")
            yield from emit(ctx, ConditionReckoned("debt", "проверка воли-1 провалена, потеряно 2 рассудка, Долг сброшен."))
    elif cond_id == "paranoia":
        res = yield from perform_skill_test(ctx, "will", -1, purpose="Расплата: Паранойя (воля-1)")
        if res.passed:
            yield from emit(ctx, ConditionReckoned("paranoia", "проверка воли-1 пройдена, Паранойя остаётся."))
        else:
            yield from apply_sanity_delta(ctx, -1, "расплата Паранойи")
            yield from discard_condition(ctx, "paranoia", "расплата провалена")
            yield from emit(ctx, ConditionReckoned("paranoia", "проверка воли-1 провалена, потеряно 1 рассудок, Паранойя сброшена."))
    elif cond_id == "injury":
        die = ctx.rng.randint(1, 6)
        if die >= 5:
            yield from discard_condition(ctx, "injury", f"расплата (выпало {die})")
            yield from emit(ctx, ConditionReckoned("injury", f"бросок кубика: {die}, Травма сброшена."))
        else:
            yield from emit(ctx, ConditionReckoned("injury", f"бросок кубика: {die}, Травма остаётся."))
    elif cond_id == "amnesia":
        res = yield from perform_skill_test(ctx, "lore", -1, purpose="Расплата: Амнезия (знание-1)")
        if res.passed:
            yield from emit(ctx, ConditionReckoned("amnesia", "проверка знания-1 пройдена, Амнезия остаётся."))
        else:
            if ctx.inv.spells:
                lost_spell = ctx.inv.spells.pop(0)
                yield from note(ctx, f"Амнезия: забыто заклинание ({lost_spell}).")
            else:
                yield from apply_sanity_delta(ctx, -1, "расплата Амнезии")
            yield from discard_condition(ctx, "amnesia", "расплата провалена")
            yield from emit(ctx, ConditionReckoned("amnesia", "проверка знания-1 провалена, Амнезия сброшена."))
    elif cond_id == "hallucinations":
        res = yield from perform_skill_test(ctx, "will", -1, purpose="Расплата: Галлюцинации (воля-1)")
        if res.passed:
            yield from discard_condition(ctx, "hallucinations", "пройдена проверка воли-1")
            yield from emit(ctx, ConditionReckoned("hallucinations", "проверка воли-1 пройдена, Галлюцинации сброшены."))
        else:
            lost_cnt = len(ctx.inv.clues)
            if lost_cnt > 0:
                ctx.inv.clues.clear()
                yield from note(ctx, f"Галлюцинации: потеряны все улики ({lost_cnt}).")
            else:
                yield from apply_sanity_delta(ctx, -1, "расплата Галлюцинаций")
            yield from discard_condition(ctx, "hallucinations", "расплата провалена")
            yield from emit(ctx, ConditionReckoned("hallucinations", "проверка воли-1 провалена, Галлюцинации сброшены."))
    elif cond_id == "dark_pact":
        yield from apply_doom_delta(ctx, 1, "расплата Тёмного пакта")
        yield from discard_condition(ctx, "dark_pact", "расплата Тёмного пакта")
        yield from emit(ctx, ConditionReckoned("dark_pact", "безысходность +1, Тёмный пакт сброшен."))


def _resolve_detained_reckoning(ctx: GameCtx):
    """«Заключение» (detained) Reckoning: spend 1 clue vs influence-1 test, then discard."""
    if ctx.inv.clues:
        clue_id = ctx.inv.clues[-1]
        choice = yield AskChoice(
            prompt_ru=f"Расплата состояния «Заключение» (detained): потратить 1 улику ({clue_id}) или пройти проверку Влияния - 1?",
            options=(
                ChoiceOption("test", f"Пройти проверку Влияния - 1 (сохранить улику {clue_id})"),
                ChoiceOption("spend_clue", f"Потратить 1 улику ({clue_id}) и сбросить Заключение"),
            ),
            kind="detained_reckoning",
        )
        if choice == "spend_clue" and ctx.inv.clues:
            spent_id = ctx.inv.clues.pop()
            from ..events import ClueSpent
            yield from emit(ctx, ClueSpent(clue_id=spent_id, purpose="расплата Заключения"))
            yield from discard_condition(ctx, "detained", f"потрачена улика {spent_id}")
            yield from emit(ctx, ConditionReckoned("detained", f"потрачена улика {spent_id}, Заключение сброшено."))
            return

    res = yield from perform_skill_test(ctx, "influence", -1, purpose="Расплата: Заключение (влияние-1)")
    if res.passed:
        yield from discard_condition(ctx, "detained", "пройдена проверка влияния-1")
        yield from emit(ctx, ConditionReckoned("detained", "проверка влияния-1 пройдена, Заключение сброшено."))
    else:
        yield from apply_health_delta(ctx, -1, "провал расплаты Заключения")
        if ctx.state.status == "ongoing":
            yield from apply_sanity_delta(ctx, -1, "провал расплаты Заключения")
        if ctx.state.status == "ongoing":
            yield from discard_condition(ctx, "detained", "завершено после провала проверки")
        yield from emit(ctx, ConditionReckoned("detained", "проверка влияния-1 провалена, потеряно 1 здоровье и 1 рассудок, Заключение сброшено."))
