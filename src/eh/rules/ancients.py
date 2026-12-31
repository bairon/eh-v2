from __future__ import annotations

from dataclasses import dataclass

from ..choices import AskYesNo
from ..data.board import SEA_IDS
from ..engine import (
    EventBus,
    GameCtx,
    apply_doom_delta,
    apply_sanity_delta,
    close_gate,
    discard_asset,
    emit,
    gain_clue,
    gain_spell,
    note,
    spawn_monster,
)
from ..events import (
    AncientOneAwakened,
    AncientOneReckoned,
    ClueGained,
    ClueSpent,
    DoomChanged,
    GameEnded,
    GateClosed,
    MonsterDefeated,
    MysteryProgressed,
    MysterySolved,
    MysteryTokenPlaced,
    MythosResolved,
    ReckoningStarted,
    SpellCast,
)
from ..model import OMEN_RU, SKILL_RU, MysteryState


def mystery_how_to_solve_ru(m: MysteryState, ctx: GameCtx) -> tuple[str, str]:
    """Return (how_to_solve_ru, live_hint_ru) in clear Russian for any active mystery."""
    st = ctx.state
    inv = st.inv
    need = max(1, m.tokens_needed)
    need_c = max(1, need - (1 if inv and "artifact04" in inv.artifacts else 0))
    phase_note = "Тайна разгадывается в конце фазы Мифа (награда: безысходность -1 и +1 улика)."
    how = ""
    hint = ""

    if m.kind == "tunguska_elder":
        sk = m.special if m.special in SKILL_RU else "observation"
        sk_ru = SKILL_RU[sk]
        loc_ru = ctx.loc_name(m.token_location) if m.token_location else "целевую локацию"
        how = (
            f"Отправьтесь в локацию «{loc_ru}» и в фазе контактов выберите контакт тайны «{m.title_ru}»: "
            f"пройдите проверку ({sk_ru}) и при успехе потратьте улики: {need_c}, чтобы положить жетон Древних. {phase_note}"
        )
        if inv and m.token_location and inv.location == m.token_location:
            if len(inv.clues) < need_c:
                hint = f"Вы в локации «{loc_ru}», но нужно улик: {need_c} (сейчас {len(inv.clues)}) — сначала соберите улику!"
            else:
                hint = f"Вы уже в локации «{loc_ru}»! Выберите контакт тайны «{m.title_ru}» в фазе контактов."
        elif inv and len(inv.clues) < need_c:
            hint = f"Сначала соберите улик: {need_c} (сейчас {len(inv.clues)}), затем двигайтесь в «{loc_ru}»."
        else:
            hint = f"У вас достаточно улик ({len(inv.clues)}) — отправляйтесь в «{loc_ru}» и пройдите контакт тайны."
    elif m.kind == "true_name":
        loc_ru = ctx.loc_name(m.token_location) if m.token_location else "целевую локацию"
        how = (
            f"Отправьтесь в локацию «{loc_ru}» и в фазе контактов выберите контакт тайны «{m.title_ru}»: "
            f"потратьте улики: {need_c} (проверка навыка не нужна!), чтобы положить жетон Древних. {phase_note}"
        )
        if inv and m.token_location and inv.location == m.token_location:
            if len(inv.clues) < need_c:
                hint = f"Вы в локации «{loc_ru}», но нужно улик: {need_c} (сейчас {len(inv.clues)})."
            else:
                hint = f"Вы уже в локации «{loc_ru}»! Выберите контакт тайны «{m.title_ru}» в фазе контактов."
        elif inv and len(inv.clues) < need_c:
            hint = f"Нужно собрать улик: {need_c} (сейчас {len(inv.clues)}), затем отправиться в «{loc_ru}»."
        else:
            hint = f"У вас достаточно улик ({len(inv.clues)}) — отправляйтесь в «{loc_ru}» и выберите контакт тайны."
    elif m.kind == "clue_on_gain":
        how = (
            f"Получите новую улику любым способом (поисковый контакт, контакт в локации, экспедиция, карта Мифа или артефакт) — "
            f"игра сразу предложит положить её на карту тайны «{m.title_ru}». Нужно улик на карте тайны: {need}. Проверка не требуется. {phase_note}"
        )
        if m.clue_tokens >= need:
            hint = f"Улик на карте достаточно ({m.clue_tokens}/{need}) — тайна будет разгадана в конце фазы Мифа этого раунда!"
        elif st.clues_on_board:
            clocs = ", ".join(dict.fromkeys(ctx.loc_name(c.location) for c in st.clues_on_board))
            hint = f"На поле сейчас есть улики в локациях: {clocs}. Исследуйте их или пройдите контакт в локации."
        else:
            hint = "Получите улику через контакт в локации, экспедицию или карту Мифа."
    elif m.kind == "gate_match_omen":
        om_ru = OMEN_RU.get(st.omen, st.omen)
        need_g = max(1, need - (1 if inv and "artifact04" in inv.artifacts else 0))
        how = (
            f"Закройте открытые врата, символ которых совпадает с текущим знамением ({om_ru}): "
            f"при закрытии игра предложит потратить улики: {need_g} и положить жетон Древних. {phase_note}"
        )
        matching = [g for g in st.gates if g.omen == st.omen]
        if st.rumor and st.rumor.gate_close_forbidden:
            hint = "Внимание: сейчас действует слух «Таинственное сияние» — сначала закройте слух в Антарктике!"
        elif matching:
            glocs = ", ".join(f"{ctx.loc_name(g.location)} ({OMEN_RU.get(g.omen, g.omen)})" for g in matching)
            hint = f"Сейчас на поле есть врата с текущим знамением ({om_ru}): {glocs}."
        elif st.gates:
            glocs = ", ".join(f"{ctx.loc_name(g.location)} [{OMEN_RU.get(g.omen, g.omen)}]" for g in st.gates)
            hint = f"Сейчас текущее знамение — {om_ru}, но таких врат нет. Открытые врата: {glocs} (знамение сдвигается каждый раунд)."
        else:
            hint = "Сейчас на поле нет открытых врат — дождитесь, пока они откроются по карте Мифа."
    elif m.kind == "monster_hunt":
        how = (
            f"Победите любого монстра в боевом контакте — после победы игра предложит потратить 1 улику "
            f"и положить жетон охоты на тайну (нужно жетонов: {need}). {phase_note}"
        )
        if st.monsters:
            mlocs = ", ".join(dict.fromkeys(f"{ctx.loc_name(mn.location)} ({ctx.monster_def(mn.monster_id).name_ru})" for mn in st.monsters))
            hint = f"Монстры на поле: {mlocs}."
        else:
            hint = "Сейчас монстров на поле нет — дождитесь их появления или откройте врата."
    elif m.kind == "yog_gate_seal":
        how = (
            f"Закройте любые открытые врата — после закрытия игра предложит потратить 1 улику (или сбросить заклинание), "
            f"чтобы наложить печать на врата (нужно печатей: {need}). {phase_note}"
        )
        if st.gates:
            glocs = ", ".join(f"{ctx.loc_name(g.location)} ({OMEN_RU.get(g.omen, g.omen)})" for g in st.gates)
            hint = f"Открытые врата на поле: {glocs}."
        else:
            hint = "Сейчас открытых врат нет — дождитесь открытия врат по карте Мифа."
    elif m.kind == "yog_spell_cast":
        how = (
            f"Успешно разыграйте любое заклинание (в фазе действий, бою или контактах) — игра предложит потратить 1 улику "
            f"и положить жетон Древних (нужно жетонов: {need}). {phase_note}"
        )
        if inv and not inv.spells:
            hint = "У вас нет заклинаний — изучите заклинание в контакте города (Знание/Воля) или в Некрономиконе."
        elif inv and inv.spells:
            sps = ", ".join(ctx.spell_def(sp).name_ru for sp in inv.spells if sp in ctx.catalog.spells)
            hint = f"Ваши заклинания: {sps}. Разыграйте подходящее в нужной фазе."
    else:
        how = f"Выполните условие карты тайны «{m.title_ru}» (нужно жетонов: {need}). {phase_note}"
    return how, hint


@dataclass(frozen=True)
class AncientOneDef:
    id: str
    name_ru: str
    base_doom: int
    elder_tokens_on_omen: int
    awakening_title_ru: str
    awakening_story_ru: str
    stage_color_counts: dict[int, tuple[int, int, int]]  # stage -> (green, yellow, blue)


ANCIENT_ONES: dict[str, AncientOneDef] = {
    "azathoth": AncientOneDef(
        id="azathoth",
        name_ru="Азатот",
        base_doom=15,
        elder_tokens_on_omen=1,
        awakening_title_ru="Мир уничтожен!",
        awakening_story_ru="Мир уничтожен. Сыщики проиграли.",
        stage_color_counts={1: (1, 2, 1), 2: (2, 3, 1), 3: (2, 4, 0)},
    ),
    "cthulhu": AncientOneDef(
        id="cthulhu",
        name_ru="Ктулху",
        base_doom=12,
        elder_tokens_on_omen=0,
        awakening_title_ru="Поднявшийся из моря",
        awakening_story_ru="Ктулху пробудился в Р'льехе и поднялся из морских глубин! Сыщики проиграли.",
        stage_color_counts={1: (0, 2, 2), 2: (1, 3, 0), 3: (2, 4, 0)},
    ),
    "shub": AncientOneDef(
        id="shub",
        name_ru="Шуб-Ниггурат",
        base_doom=13,
        elder_tokens_on_omen=0,
        awakening_title_ru="Битва в чащах",
        awakening_story_ru="Чёрный Козл Тысячи Отпрысков вырвался из тёмных чащ! Сыщики проиграли.",
        stage_color_counts={1: (1, 2, 1), 2: (2, 3, 1), 3: (2, 4, 0)},
    ),
    "yog": AncientOneDef(
        id="yog",
        name_ru="Йог-Сотот",
        base_doom=14,
        elder_tokens_on_omen=0,
        awakening_title_ru="Ключ и Врата",
        awakening_story_ru="Йог-Сотот открыл Ключ и Врата между измерениями! Сыщики проиграли.",
        stage_color_counts={1: (0, 2, 1), 2: (2, 3, 1), 3: (2, 4, 0)},
    ),
}


def ancient_cultist_special(ancient_id: str) -> str:
    return {
        "azathoth": "cultist_azathoth",
        "cthulhu": "cultist_cthulhu",
        "shub": "cultist_shub",
        "yog": "cultist_yog",
    }.get(ancient_id, "cultist_azathoth")


def make_ancient_mysteries(
    ancient_id: str,
    rng,
    half_ic_count: int = 1,
    true_name_location: str | None = None,
) -> list[MysteryState]:
    need = max(1, half_ic_count)
    sea_loc = rng.choice(list(SEA_IDS))
    if ancient_id == "azathoth":
        tn = true_name_location or rng.choice(["tokyo", "arkham", "london", "rome"])
        return [
            MysteryState("azathoth_myst01", "Зов из глуши", "tunguska_elder", tokens_needed=need, token_location="tunguska", special="observation"),
            MysteryState("azathoth_myst02", "Следы по всему миру", "clue_on_gain", tokens_needed=need),
            MysteryState("azathoth_myst03", "Врата открываются", "gate_match_omen", tokens_needed=need),
            MysteryState("azathoth_myst04", "Истинное имя", "true_name", tokens_needed=need, token_location=tn),
        ]
    if ancient_id == "cthulhu":
        return [
            MysteryState("cthulhu_myst01", "Шёпот из глубины", "clue_on_gain", tokens_needed=need),
            MysteryState("cthulhu_myst02", "Тайна Аркхэма", "tunguska_elder", tokens_needed=need, token_location="arkham", special="will"),
            MysteryState("cthulhu_myst03", "Врата глубин", "gate_match_omen", tokens_needed=need),
            MysteryState("cthulhu_myst04", "Знак в открытом море", "true_name", tokens_needed=need, token_location=sea_loc),
        ]
    if ancient_id == "shub":
        return [
            MysteryState("shub_myst01", "Зов дикой глуши", "tunguska_elder", tokens_needed=need, token_location="tunguska", special="observation"),
            MysteryState("shub_myst02", "Охота на отпрысков", "monster_hunt", tokens_needed=need),
            MysteryState("shub_myst03", "Разрывы в чаще", "gate_match_omen", tokens_needed=need),
            MysteryState("shub_myst04", "Следы в дебрях", "clue_on_gain", tokens_needed=need),
        ]
    # yog
    return [
        MysteryState("yog_myst01", "Ключ извне", "clue_on_gain", tokens_needed=need),
        MysteryState("yog_myst02", "Печать на вратах", "yog_gate_seal", tokens_needed=need),
        MysteryState("yog_myst03", "Тайное знание", "yog_spell_cast", tokens_needed=need),
        MysteryState("yog_myst04", "Ужас Данвича", "true_name", tokens_needed=need, token_location="arkham"),
    ]


def register_ancient_triggers(bus: EventBus) -> None:
    # --- Universal Awakening on Doom >= max_doom (all 4 Ancient Ones!) ---

    @bus.react(DoomChanged, priority=10, name="ancient_one_awakens_at_max_doom")
    def _ancient_awakens(ctx: GameCtx, ev: DoomChanged):
        st = ctx.state
        if st.status == "ongoing" and st.doom >= st.max_doom:
            adef = ANCIENT_ONES.get(st.ancient_id, ANCIENT_ONES["azathoth"])
            yield from emit(ctx, AncientOneAwakened(ancient_id=adef.id, title_ru=adef.awakening_title_ru, story_ru=adef.awakening_story_ru))
            yield from emit(
                ctx,
                GameEnded(
                    "defeat",
                    f"ДРЕВНИЙ ПРОБУДИЛСЯ — {adef.name_ru} («{adef.awakening_title_ru}»)! Безысходность достигла {st.doom}/{st.max_doom}. {adef.awakening_story_ru}",
                ),
            )

    # --- Ancient-specific Reckoning triggers ---

    @bus.react(ReckoningStarted, when=lambda ctx, _ev: ctx.state.ancient_id == "azathoth", priority=30, name="azathoth_reckoning_doom_plus_1")
    def _azathoth_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        if ctx.state.status == "ongoing":
            yield from emit(ctx, AncientOneReckoned("Азатот", "безысходность +1"))
            yield from apply_doom_delta(ctx, 1, "расплата Азатота")

    @bus.react(ReckoningStarted, when=lambda ctx, _ev: ctx.state.ancient_id == "cthulhu", priority=30, name="cthulhu_reckoning_sea_tokens")
    def _cthulhu_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        st = ctx.state
        if st.status != "ongoing":
            return
        sea_invs = [i for i in st.investigators if ctx.catalog.locations[i.location].space == "sea"]
        if sea_invs:
            st.elder_tokens_on_ancient += len(sea_invs)
            yield from emit(ctx, AncientOneReckoned("Ктулху", f"сыщики в море ({len(sea_invs)}) положили жетоны Древних ({st.elder_tokens_on_ancient})."))
            if st.elder_tokens_on_ancient >= max(3, len(st.investigators) + 2):
                st.elder_tokens_on_ancient = 0
                yield from apply_doom_delta(ctx, 1, "жетоны Древнего Ктулху в море")
                yield from note(ctx, "Жетоны Древнего на листе Ктулху сработали: безысходность +1.")
        else:
            yield from emit(ctx, AncientOneReckoned("Ктулху", "ни один сыщик не находится в море."))

    @bus.react(ReckoningStarted, when=lambda ctx, _ev: ctx.state.ancient_id == "shub", priority=30, name="shub_reckoning_monster_and_surge")
    def _shub_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        st = ctx.state
        if st.status != "ongoing":
            return
        if len(st.monsters) < 6:
            loc = ctx.rng.choice(list(ctx.catalog.locations.keys()))
            yield from spawn_monster(ctx, ctx.rng.choice(st.monster_pool), loc)
            yield from emit(ctx, AncientOneReckoned("Шуб-Ниггурат", f"добавлен монстр в локации {ctx.loc_name(loc)}."))
        if len(st.monsters) >= 8:
            yield from apply_doom_delta(ctx, 2, "расплата Шуб-Ниггурат (монстров >= 8)")
            yield from emit(ctx, AncientOneReckoned("Шуб-Ниггурат", "на поле 8+ монстров -> безысходность +2!"))

    @bus.react(ReckoningStarted, when=lambda ctx, _ev: ctx.state.ancient_id == "yog", priority=30, name="yog_reckoning_gate_spell_or_doom")
    def _yog_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        st = ctx.state
        if st.status != "ongoing":
            return
        gate_locs = {g.location for g in st.gates}
        for idx, inv in enumerate(st.investigators):
            if st.status != "ongoing":
                break
            if inv.location in gate_locs:
                if inv.spells:
                    lost_sp = inv.spells.pop(0)
                    yield from note(ctx, f"Расплата Йог-Сотота: {inv.name_ru} в локации с вратами — сброшено заклинание ({lost_sp}).")
                else:
                    yield from apply_doom_delta(ctx, 1, f"расплата Йог-Сотота ({inv.name_ru} у врат без заклинаний)")
        yield from emit(ctx, AncientOneReckoned("Йог-Сотот", "проверены сыщики в локациях с открытыми вратами."))

    # --- Mystery Progress Triggers (all 4 Ancient Ones!) ---

    @bus.react(GateClosed, priority=30, name="mystery_gate_closed_triggers")
    def _on_gate_closed_myst(ctx: GameCtx, ev: GateClosed):
        m = ctx.state.active_mystery
        if not m or m.solved or ctx.state.status != "ongoing":
            return
        orig_idx = ctx.state.active_investigator_index
        if m.kind == "gate_match_omen" and ev.omen_matched and not ev.rumor_cleared_id:
            if m.elder_tokens >= m.tokens_needed:
                return
            needed = max(1, m.tokens_needed - (1 if ctx.inv and "artifact04" in ctx.inv.artifacts else 0))
            if ctx.inv and len(ctx.inv.clues) >= needed:
                want = yield AskYesNo(
                    prompt_ru=f"Тайна «{m.title_ru}»: врата с символом текущего знамения закрыты! Потрать {needed} ул., чтобы положить жетон Древних?",
                    yes_label_ru=f"Потратить {needed} ул. и положить жетон Древних",
                    no_label_ru="Не тратить улику",
                    kind="myst03_spend_clue",
                )
                if want and len(ctx.inv.clues) >= needed:
                    for _ in range(needed):
                        spent = ctx.inv.clues.pop()
                        yield from emit(ctx, ClueSpent(clue_id=spent, purpose=f"тайна «{m.title_ru}»"))
                    m.elder_tokens += 1
                    yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.elder_tokens, needed=m.tokens_needed))
        elif m.kind == "yog_gate_seal" and not ev.rumor_cleared_id and ctx.inv:
            if ctx.inv.spells or ctx.inv.clues:
                want = yield AskYesNo(
                    prompt_ru=f"Тайна «{m.title_ru}»: врата закрыты! Потрать 1 улику (или сбросьте заклинание), чтобы наложить печать?",
                    yes_label_ru="Наложить печать (потратить улику/заклинание)",
                    no_label_ru="Пропустить",
                    kind="yog_gate_seal_choice",
                )
                if want:
                    if ctx.inv.spells:
                        sp = ctx.inv.spells.pop(0)
                        yield from note(ctx, f"Тайна «{m.title_ru}»: сброшено заклинание {sp} для печати на вратах.")
                    elif ctx.inv.clues:
                        cid = ctx.inv.clues.pop()
                        yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"тайна «{m.title_ru}»"))
                    m.counter_tokens += 1
                    yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.counter_tokens, needed=m.tokens_needed))
        ctx.set_active_investigator(orig_idx)

    @bus.react(ClueGained, priority=30, name="mystery_clue_on_gain_trigger")
    def _on_clue_gained_myst(ctx: GameCtx, ev: ClueGained):
        m = ctx.state.active_mystery
        if not m or m.solved or m.kind != "clue_on_gain" or ctx.state.status != "ongoing":
            return
        if m.clue_tokens >= m.tokens_needed:
            return
        if not ctx.inv or ev.clue_id not in ctx.inv.clues:
            return
        want = yield AskYesNo(
            prompt_ru=f"Тайна «{m.title_ru}»: получена улика {ev.clue_id}. Положить её на карту тайны?",
            yes_label_ru=f"Положить улику {ev.clue_id} на карту тайны",
            no_label_ru="Оставить улику в руке",
            kind="myst02_place_clue",
        )
        if want and ev.clue_id in ctx.inv.clues:
            ctx.inv.clues.remove(ev.clue_id)
            m.clue_tokens += 1
            yield from emit(ctx, MysteryTokenPlaced(mystery_id=m.id, location=None, clue_id=ev.clue_id))
            yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.clue_tokens, needed=m.tokens_needed))

    @bus.react(MonsterDefeated, priority=35, name="mystery_monster_hunt_trigger")
    def _on_monster_defeated_myst(ctx: GameCtx, ev: MonsterDefeated):
        m = ctx.state.active_mystery
        if not m or m.solved or m.kind != "monster_hunt" or ctx.state.status != "ongoing" or not ctx.inv:
            return
        if m.counter_tokens >= m.tokens_needed or not ctx.inv.clues:
            return
        want = yield AskYesNo(
            prompt_ru=f"Тайна «{m.title_ru}»: побеждён монстр {ev.monster_name_ru}! Потрать 1 улику ({ctx.inv.clues[-1]}), чтобы положить жетон охоты?",
            yes_label_ru="Потратить 1 улику и положить жетон охоты",
            no_label_ru="Не тратить улику",
            kind="shub_monster_hunt",
        )
        if want and ctx.inv.clues:
            cid = ctx.inv.clues.pop()
            yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"тайна «{m.title_ru}»"))
            m.counter_tokens += 1
            yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.counter_tokens, needed=m.tokens_needed))

    @bus.react(SpellCast, priority=30, name="mystery_yog_spell_cast_trigger")
    def _on_spell_cast_myst(ctx: GameCtx, ev: SpellCast):
        m = ctx.state.active_mystery
        if not m or m.solved or m.kind != "yog_spell_cast" or not ev.passed or ctx.state.status != "ongoing" or not ctx.inv:
            return
        if m.elder_tokens >= m.tokens_needed or not ctx.inv.clues:
            return
        want = yield AskYesNo(
            prompt_ru=f"Тайна «{m.title_ru}»: заклинание «{ev.name_ru}» успешно разыграно! Потрать 1 улику ({ctx.inv.clues[-1]}) для жетона Древних?",
            yes_label_ru="Потратить 1 улику и положить жетон Древних",
            no_label_ru="Не тратить улику",
            kind="yog_spell_cast_choice",
        )
        if want and ctx.inv.clues:
            cid = ctx.inv.clues.pop()
            yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"тайна «{m.title_ru}»"))
            m.elder_tokens += 1
            yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.elder_tokens, needed=m.tokens_needed))

    @bus.react(MythosResolved, priority=80, name="check_mystery_solved_all_ancients")
    def _check_mystery_solved(ctx: GameCtx, _ev: MythosResolved):
        st = ctx.state
        if st.status != "ongoing":
            return
        m = st.active_mystery
        if not m or m.solved:
            return
        if m.kind == "clue_on_gain":
            current = m.clue_tokens
        elif m.kind in ("monster_hunt", "yog_gate_seal"):
            current = m.counter_tokens
        else:
            current = m.elder_tokens
        if current >= m.tokens_needed:
            m.solved = True
            st.solved_mysteries.append(m.id)
            yield from emit(
                ctx,
                MysterySolved(
                    mystery_id=m.id,
                    title_ru=m.title_ru,
                    solved_count=len(st.solved_mysteries),
                    needed_total=st.mysteries_to_win,
                ),
            )
            # Cooperative / solo play compensation: -1 doom & +1 clue to lead investigator
            if st.status == "ongoing":
                yield from apply_doom_delta(ctx, -1, f"разгадана тайна «{m.title_ru}»")
                orig_idx = st.active_investigator_index
                ctx.set_active_investigator(st.lead_index)
                yield from gain_clue(ctx, f"награда за тайну «{m.title_ru}»")
                ctx.set_active_investigator(orig_idx)
            if len(st.solved_mysteries) >= st.mysteries_to_win:
                names = ", ".join(i.name_ru for i in st.investigators)
                verb = "победил" if len(st.investigators) == 1 else "победили"
                yield from emit(
                    ctx,
                    GameEnded(
                        "won",
                        f"Все {st.mysteries_to_win} тайны Древнего {st.ancient_name_ru} разгаданы ({', '.join(st.solved_mysteries)})! {names} {verb}!",
                    ),
                )
            elif st.pending_mysteries:
                st.active_mystery = st.pending_mysteries.pop(0)
                yield from note(ctx, f"Активна новая тайна ({st.ancient_name_ru}): «{st.active_mystery.title_ru}» ({st.active_mystery.id}).")
