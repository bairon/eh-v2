from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .events import (
    ActionCompleted,
    ActionPhaseStarted,
    ActionsSkipped,
    AncientOneAwakened,
    AncientOneReckoned,
    ArtifactGained,
    AssetAcquired,
    AssetDiscarded,
    AssetGained,
    ClueGained,
    ClueSpawned,
    ClueSpent,
    CombatEnded,
    CombatStarted,
    ConditionDiscarded,
    ConditionGained,
    ConditionReckoned,
    ConditionRecoveryChecked,
    DieRerolled,
    DoomChanged,
    ExpeditionContactResolved,
    FocusGained,
    FreeDieReroll,
    GameEnded,
    GameStarted,
    GateClosed,
    GateOpened,
    HealthChanged,
    HorrorChecked,
    InvestigatorDefeated,
    InvestigatorReplaced,
    InvestigatorTurnStarted,
    ItemsTraded,
    LeadTokenPassed,
    LocationContactResolved,
    MonsterDamaged,
    MonsterDefeated,
    MonsterReckoned,
    MonsterSpawned,
    MonsterSurge,
    Moved,
    MysteryContactResolved,
    MysteryProgressed,
    MysterySolved,
    MysteryTokenPlaced,
    MythosCardDrawn,
    MythosCardPeeked,
    MythosResolved,
    NoteEvent,
    OmenAdvanced,
    PhaseEntered,
    Rested,
    RoundStarted,
    RumorContactResolved,
    RumorEnded,
    RumorReckoned,
    RumorStarted,
    SanityChanged,
    SearchContactResolved,
    SkillImproved,
    SkillTestFinished,
    SkillTestRolled,
    SpellCast,
    SpellDiscarded,
    SpellFlipped,
    SpellGained,
    StrengthChecked,
    TravelPrepared,
)
from .model import OMEN_RU, SKILL_RU

if TYPE_CHECKING:
    from .engine import GameCtx

DIFFICULTY_RU: dict[str, str] = {
    "easy": "лёгкая",
    "normal": "обычная",
    "hard": "сложная",
}


def format_event(ctx: GameCtx, ev: Any) -> str | None:
    if isinstance(ev, GameStarted):
        diff_s = DIFFICULTY_RU.get(ctx.state.difficulty, ctx.state.difficulty)
        if len(ctx.state.investigators) > 1:
            names = ", ".join(i.name_ru for i in ctx.state.investigators)
            return (
                f"Старт кооперативной партии (сид {ev.seed}, сложность: {diff_s}): "
                f"сыщики [{names}] против Древнего {ev.ancient_name_ru}."
            )
        return (
            f"Старт партии (сид {ev.seed}, сложность: {diff_s}): "
            f"{ev.investigator_name_ru} ({ctx.inv.title_ru}) против Древнего {ev.ancient_name_ru} "
            f"({ctx.loc_name(ev.start_location)})."
        )
    if isinstance(ev, RoundStarted):
        return f"=== Раунд {ev.round_number} ==="
    if isinstance(ev, InvestigatorTurnStarted):
        if len(ctx.state.investigators) <= 1:
            return None
        role = ", ведущий" if ev.is_lead else ""
        ph_ru = {"action": "Действия", "encounter": "Контакты"}.get(ev.phase, ev.phase)
        return f"  [Ход сыщика: {ev.investigator_name_ru}{role} | фаза: {ph_ru}]"
    if isinstance(ev, LeadTokenPassed):
        return f"Жетон ведущего сыщика передан: {ev.from_investigator} -> {ev.to_investigator}."
    if isinstance(ev, ItemsTraded):
        return f"Обмен между {ev.from_investigator} и {ev.to_investigator}: {ev.summary}."
    if isinstance(ev, InvestigatorReplaced):
        return f"Сыщик {ev.old_name_ru} выбыл из игры; в партию вступает новый сыщик: {ev.new_name_ru}."
    if isinstance(ev, PhaseEntered):
        names = {"action": "Действия", "encounter": "Контакты", "mythos": "Миф"}
        return f"-- Фаза: {names.get(ev.phase, ev.phase)} --"
    if isinstance(ev, ActionPhaseStarted):
        return None
    if isinstance(ev, Moved):
        verb_move = "переместилась" if ctx.inv.female else "переместился"
        if ev.route_type == "akachi_ability":
            return f"{ctx.inv.name_ru} {verb_move} благодаря способности Шаманки: {ctx.loc_name(ev.from_location)} -> {ctx.loc_name(ev.to_location)}."
        if ev.spent_ticket:
            ticket_note = f" (потрачен билет: {'поезд' if ev.spent_ticket == 'train' else 'корабль'})"
        elif ev.route_type == "uncharted":
            ticket_note = " (тропа)"
        else:
            ticket_note = " (бесплатно)"
        return f"{ctx.inv.name_ru} {verb_move}: {ctx.loc_name(ev.from_location)} -> {ctx.loc_name(ev.to_location)}{ticket_note}."
    if isinstance(ev, Rested):
        parts = []
        if ev.hp_after > ev.hp_before:
            parts.append(f"здоровье +{ev.hp_after - ev.hp_before} ({ev.hp_after}/{ev.max_hp})")
        if ev.sanity_after > ev.sanity_before:
            parts.append(f"рассудок +{ev.sanity_after - ev.sanity_before} ({ev.sanity_after}/{ev.max_sanity})")
        parts.append(f"жетон фокуса: {ev.focus_after}")
        verb_rest = "отдохнула" if ctx.inv.female else "отдохнул"
        return f"{ctx.inv.name_ru} {verb_rest}: {', '.join(parts)}."
    if isinstance(ev, TravelPrepared):
        tname = "на поезд" if ev.ticket == "train" else "на корабль"
        return f"Получен билет {tname} (билеты: {len(ctx.inv.tickets)}/2)."
    if isinstance(ev, AssetAcquired):
        return f"Приобретён актив: {ctx.asset_def(ev.asset_id).name_ru} (цена {ev.cost})."
    if isinstance(ev, ActionCompleted):
        return f"Действие «{ev.action}» выполнено (осталось действий: {ctx.state.remaining_actions})."
    if isinstance(ev, ActionsSkipped):
        verb_skip = "пропустила" if ctx.inv.female else "пропустил"
        return f"{ev.investigator_name_ru} {verb_skip} оставшиеся действия и переходит к фазе контактов."
    if isinstance(ev, SkillTestRolled):
        status = "успех" if ev.passed else "провал"
        reroll_hint = " [доступен переброс]" if ev.can_reroll else ""
        brk = f" [{ev.dice_breakdown_ru}]" if ev.dice_breakdown_ru else ""
        return f"Проверка ({ev.purpose}): кубики={list(ev.rolls)}, успехов={ev.successes} (нужно {ev.needed}) - {status}.{brk}{reroll_hint}"
    if isinstance(ev, DieRerolled):
        cost_s = f"улику {ev.clue_id}" if ev.cost_type == "clue" else ev.cost_type
        return f"  Переброс кубика #{ev.die_index + 1} (потрачено: {cost_s}): {ev.old_value} -> {ev.new_value} (броски={list(ev.rolls_after)}, успехов={ev.successes_after})."
    if isinstance(ev, FreeDieReroll):
        return f"  Бесплатный переброс кубика #{ev.die_index + 1} ({ev.source}): {ev.old_value} -> {ev.new_value}."
    if isinstance(ev, CombatStarted):
        return f"Боевой контакт: {ev.monster_name_ru}!"
    if isinstance(ev, HorrorChecked):
        if ev.defeated_by_special:
            return f"Проверка воли против {ev.monster_name_ru} провалена: потерян рассудок ({ev.lost_sanity}), но особый эффект побеждает монстра!"
        if ev.passed:
            return f"Проверка воли против {ev.monster_name_ru} пройдена (без потерь рассудка)."
        return f"Проверка воли против {ev.monster_name_ru} провалена: потеряно рассудка: {ev.lost_sanity}."
    if isinstance(ev, StrengthChecked):
        if ev.monster_defeated:
            return f"Проверка силы против {ev.monster_name_ru}: успехов={ev.successes}, потеряно здоровья={ev.damage_taken}, монстр побеждён!"
        return f"Проверка силы против {ev.monster_name_ru}: успехов={ev.successes}, потеряно здоровья={ev.damage_taken}, у монстра осталось стойкости: {ev.hp_left}."
    if isinstance(ev, MonsterDamaged):
        st = "побеждён!" if ev.defeated else "ранен."
        return f"Монстр {ev.monster_name_ru} получил {ev.damage} урона и {st}"
    if isinstance(ev, MonsterDefeated):
        return f"Побеждён монстр {ev.monster_name_ru} ({ctx.loc_name(ev.location)})."
    if isinstance(ev, CombatEnded):
        bonus = " Доступен дополнительный контакт." if ev.bonus_contact_granted else ""
        return f"Бой с монстром {ev.monster_name_ru} завершён.{bonus}"
    if isinstance(ev, LocationContactResolved):
        return f"Контакт в локации ({ctx.loc_name(ev.location)}): {ev.summary}"
    if isinstance(ev, SearchContactResolved):
        return f"Поисковый контакт ({ctx.loc_name(ev.location)}): {ev.summary}"
    if isinstance(ev, GateClosed):
        if ev.rumor_cleared_id:
            return f"Вместо закрытия врат прекращён слух ({ev.rumor_cleared_id}) в локации {ctx.loc_name(ev.location)}."
        return f"Врата в локации {ctx.loc_name(ev.location)} закрыты (безысходность {ev.doom_before} -> {ev.doom_after})."
    if isinstance(ev, ExpeditionContactResolved):
        return f"Экспедиционный контакт ({ctx.loc_name(ev.location)}): {ev.summary}"
    if isinstance(ev, MysteryContactResolved):
        return f"Контакт тайны ({ev.mystery_id}): {ev.summary}"
    if isinstance(ev, RumorContactResolved):
        return f"Контакт слуха ({ev.rumor_id}): {ev.summary}"
    if isinstance(ev, OmenAdvanced):
        extra = " (сработал жетон Древних на зелёном делении)" if ev.elder_token_triggered else ""
        doom_s = f", безысходность +{ev.doom_added}{extra}" if ev.doom_added > 0 else ""
        return f"Знамение сдвинуто на {OMEN_RU.get(ev.symbol, ev.symbol)}{doom_s}."
    if isinstance(ev, AncientOneReckoned):
        return f"Расплата Древнего ({ev.ancient_name_ru}): {ev.summary}"
    if isinstance(ev, MonsterReckoned):
        return f"Расплата монстра ({ev.monster_name_ru}): {ev.summary}"
    if isinstance(ev, MonsterSurge):
        return f"НАПЛЫВ МОНСТРОВ ({ev.reason}): добавлено монстров на поле: {ev.monsters_spawned}."
    if isinstance(ev, AncientOneAwakened):
        return f"ДРЕВНИЙ ПРОБУДИЛСЯ ({ev.title_ru})! {ev.story_ru}"
    if isinstance(ev, MythosCardPeeked):
        return f"Норман Уизерс заглянул в колоду Мифа: следующая карта — «{ev.name_ru}» ({ev.card_id})."
    if isinstance(ev, RumorReckoned):
        return f"Расплата слуха «{ev.rumor_name_ru}»: {ev.summary}"
    if isinstance(ev, ConditionReckoned):
        return f"Расплата состояния ({ctx.condition_def(ev.condition_id).name_ru}): {ev.summary}"
    if isinstance(ev, ConditionRecoveryChecked):
        cname = ctx.condition_def(ev.condition_id).name_ru
        if ev.passed:
            return f"Проверка состояния «{cname}» ({ev.context}): бросок кубика {ev.die} (нужно {ev.needed}) — успех, состояние «{cname}» сброшено!"
        return f"Проверка состояния «{cname}» ({ev.context}): бросок кубика {ev.die} (нужно {ev.needed}) — неуспех, состояние «{cname}» остаётся."
    if isinstance(ev, MythosCardDrawn):
        return f"Карта Мифа: «{ev.name_ru}» ({ev.card_id}, стадия {ev.stage})."
    if isinstance(ev, MythosResolved):
        return f"Миф «{ev.name_ru}» ({ev.card_id}): {ev.summary}"
    if isinstance(ev, DoomChanged):
        return f"Безысходность: {ev.old} -> {ev.new}/{ev.max_doom} ({ev.reason})."
    if isinstance(ev, HealthChanged):
        return f"Здоровье: {ev.old} -> {ev.new}/{ev.max_hp} ({ev.reason})."
    if isinstance(ev, SanityChanged):
        return f"Рассудок: {ev.old} -> {ev.new}/{ev.max_sanity} ({ev.reason})."
    if isinstance(ev, ClueGained):
        return f"Получена улика {ev.clue_id} ({ev.source}; всего в руке: {len(ctx.inv.clues)})."
    if isinstance(ev, ClueSpent):
        return f"Потрачена улика {ev.clue_id} ({ev.purpose}; осталось: {len(ctx.inv.clues)})."
    if isinstance(ev, FocusGained):
        return f"Получен фокус +{ev.delta} ({ev.source}; всего: {ctx.inv.focus})."
    if isinstance(ev, SkillImproved):
        sk_ru = SKILL_RU.get(ev.skill, ev.skill)
        return f"Навык улучшен: {sk_ru} (бонус +{ev.old_bonus} -> +{ev.new_bonus}, {ev.source})."
    if isinstance(ev, AssetGained):
        return f"Получен актив: {ev.name_ru} ({ev.asset_id}, {ev.source})."
    if isinstance(ev, AssetDiscarded):
        return f"Сброшен актив: {ev.name_ru} ({ev.asset_id}, {ev.reason})."
    if isinstance(ev, ArtifactGained):
        return f"Получен артефакт: {ev.name_ru} ({ev.artifact_id}, {ev.source})."
    if isinstance(ev, SpellGained):
        return f"Изучено заклинание: {ev.name_ru} ({ev.spell_id}, {ev.source})."
    if isinstance(ev, SpellCast):
        st = "успех" if ev.passed else "провал"
        return f"Заклинание «{ev.name_ru}» ({ev.phase}): {st} - {ev.summary}"
    if isinstance(ev, SpellFlipped):
        state_s = "перевёрнута (оборот)" if ev.flipped_now else "возвращена лицевой стороной вверх"
        return f"  Карта заклинания «{ev.name_ru}» {state_s}."
    if isinstance(ev, SpellDiscarded):
        return f"Заклинание «{ev.name_ru}» ({ev.spell_id}) сброшено ({ev.reason})."
    if isinstance(ev, ConditionGained):
        return f"Получено состояние: {ev.name_ru} ({ev.condition_id}, {ev.source})."
    if isinstance(ev, ConditionDiscarded):
        return f"Сброшено состояние: {ev.name_ru} ({ev.condition_id}, {ev.reason})."
    if isinstance(ev, MonsterSpawned):
        return f"На поле появился монстр {ev.monster_name_ru} ({ctx.loc_name(ev.location)})."
    if isinstance(ev, ClueSpawned):
        return f"На поле выложена улика {ev.clue_id} ({ctx.loc_name(ev.location)})."
    if isinstance(ev, GateOpened):
        return f"Открыты врата в локации {ctx.loc_name(ev.location)}."
    if isinstance(ev, RumorStarted):
        rep = f" (заменил предыдущий слух {ev.replaced_rumor_id})" if ev.replaced_rumor_id else ""
        loc_s = f", локация: {ctx.loc_name(ev.location)}" if ev.location else ""
        return f"Начат слух «{ev.name_ru}» ({ev.rumor_id}{loc_s}, жетонов Древних: {ctx.state.rumor.tokens if ctx.state.rumor else 3}){rep}."
    if isinstance(ev, RumorEnded):
        st = "прекращён" if ev.solved else "провален"
        return f"Слух «{ev.name_ru}» ({ev.rumor_id}) {st}: {ev.reason}."
    if isinstance(ev, MysteryProgressed):
        return f"Прогресс тайны «{ev.title_ru}» ({ev.mystery_id}): {ev.current}/{ev.needed}."
    if isinstance(ev, MysteryTokenPlaced) and ev.clue_id:
        return f"Улика {ev.clue_id} положена на карту тайны ({ev.mystery_id})."
    if isinstance(ev, MysterySolved):
        return f"ТАЙНА РАЗГАДАНА: «{ev.title_ru}» ({ev.mystery_id})! Всего разгадано: {ev.solved_count}/{ev.needed_total}."
    if isinstance(ev, InvestigatorDefeated):
        return f"{ctx.inv.name_ru} побеждён! {ev.reason}"
    if isinstance(ev, GameEnded):
        return f"ИТОГ ПАРТИИ ({'ПОБЕДА' if ev.result == 'won' else 'ПОРАЖЕНИЕ'}): {ev.reason_ru}"
    if isinstance(ev, NoteEvent):
        return ev.text_ru
    return None


def format_board_summary(ctx: GameCtx) -> str:
    s = ctx.state
    inv = s.inv
    omen_ru = OMEN_RU.get(s.omen, s.omen)
    diff_ru = DIFFICULTY_RU.get(s.difficulty, s.difficulty)
    gates_s = ", ".join(f"{ctx.loc_name(g.location)}[{g.omen}]" for g in s.gates) if s.gates else "-"
    mons_s = ", ".join(
        f"{ctx.monster_def(m.monster_id).name_ru} ({ctx.loc_name(m.location)}, ст={m.toughness_left})"
        for m in s.monsters
    ) if s.monsters else "-"
    clues_s = ", ".join(ctx.loc_name(c.location) for c in s.clues_on_board) if s.clues_on_board else "-"
    myst_s = f"{s.active_mystery.title_ru} (ж={s.active_mystery.elder_tokens}, ул={s.active_mystery.clue_tokens}, сч={s.active_mystery.counter_tokens})" if s.active_mystery else "-"
    if s.rumor:
        rloc = f", локация: {ctx.loc_name(s.rumor.location)}" if s.rumor.location else ""
        rumor_s = f"{s.rumor.name_ru} ({s.rumor.id}, ж={s.rumor.tokens}{rloc})"
    else:
        rumor_s = "-"
    myst_lines = [
        f"Тайны: {len(s.solved_mysteries)}/{s.mysteries_to_win} | Активная тайна: {myst_s} | Слух: {rumor_s}",
    ]
    if s.active_mystery and not s.active_mystery.solved:
        from .rules.ancients import mystery_how_to_solve_ru
        how_m, hint_m = mystery_how_to_solve_ru(s.active_mystery, ctx)
        myst_lines.append(f"Как разгадать тайну «{s.active_mystery.title_ru}»: {how_m}")
        if hint_m:
            myst_lines.append(f"  Подсказка по доске: {hint_m}")
    inv_lines: list[str] = []
    for idx, cur_inv in enumerate(s.investigators):
        lead_tag = " [Ведущий]" if (len(s.investigators) > 1 and idx == s.lead_index) else ""
        marker = "> " if (len(s.investigators) > 1 and idx == s.active_investigator_index) else ""
        assets_s = ", ".join(ctx.asset_def(a).name_ru for a in cur_inv.assets if a in ctx.catalog.assets) if cur_inv.assets else "-"
        arts_s = ", ".join(ctx.artifact_def(a).name_ru for a in cur_inv.artifacts if a in ctx.catalog.artifacts) if cur_inv.artifacts else "-"
        spells_s = ", ".join(
            f"{ctx.spell_def(sp).name_ru}[{sp}]" for sp in cur_inv.spells if sp in ctx.catalog.spells
        ) if cur_inv.spells else "-"
        conds_s = ", ".join(ctx.condition_def(c).name_ru for c in cur_inv.conditions if c in ctx.catalog.conditions) if cur_inv.conditions else "-"
        def _sk_fmt(inv_obj, sk: str) -> str:
            base = inv_obj.skills[sk]
            imp = inv_obj.skill_bonuses.get(sk, 0)
            return f"{sk}={base}(+{imp})" if imp > 0 else f"{sk}={base}"
        skills_line = ", ".join(_sk_fmt(cur_inv, sk) for sk in ("lore", "influence", "observation", "strength", "will"))
        inv_lines.append(
            f"{marker}Сыщик{lead_tag}: {cur_inv.name_ru} ({cur_inv.title_ru}, {ctx.loc_name(cur_inv.location)}) | HP: {cur_inv.hp}/{cur_inv.max_hp} | Рассудок: {cur_inv.sanity}/{cur_inv.max_sanity}"
        )
        inv_lines.append(f"  Навыки: {skills_line}")
        inv_lines.append(f"  Улики: {len(cur_inv.clues)} ({', '.join(cur_inv.clues) if cur_inv.clues else '-'}) | Фокус: {cur_inv.focus} | Билеты: {cur_inv.tickets or '-'}")
        inv_lines.append(f"  Активы: {assets_s} | Артефакты: {arts_s} | Заклинания: {spells_s} | Состояния: {conds_s}")

    ancient_extra = f" | Жетоны Древнего: {s.elder_tokens_on_ancient}" if s.ancient_id == "cthulhu" else ""
    header_lines = [
        f"Раунд {s.round_number} | Фаза: {s.phase} | Древний: {s.ancient_name_ru} ({diff_ru}) | Безысходность: {s.doom}/{s.max_doom}{ancient_extra} | Знамение: {omen_ru}",
        f"Тайны: {len(s.solved_mysteries)}/{s.mysteries_to_win} | Активная тайна: {myst_s} | Слух: {rumor_s}",
        f"Врата ({len(s.gates)}): {gates_s}",
        f"Монстры ({len(s.monsters)}/лимит {s.monster_limit}): {mons_s}",
        f"Улики на поле ({len(s.clues_on_board)}): {clues_s} | Экспедиция: {ctx.loc_name(s.expedition_location)}",
    ]
    return "\n".join(header_lines + myst_lines + inv_lines)


def format_world_map(ctx: GameCtx) -> str:
    """Compact ASCII world board overview of all 36 locations with active markers."""
    s = ctx.state
    inv = s.inv
    here = inv.location
    gates_by_loc: dict[str, list[str]] = {}
    for g in s.gates:
        gates_by_loc.setdefault(g.location, []).append(g.omen)
    mons_by_loc: dict[str, list[str]] = {}
    for m in s.monsters:
        mons_by_loc.setdefault(m.location, []).append(ctx.monster_def(m.monster_id).name_ru)
    clues_at = {c.location for c in s.clues_on_board}
    myst_loc = s.active_mystery.token_location if (s.active_mystery and not s.active_mystery.solved) else None
    rumor_loc = s.rumor.location if s.rumor else None

    sym_short = {"green": "зел", "blue": "син", "red": "крс"}

    invs_by_loc: dict[str, list[str]] = {}
    for cur_inv in s.investigators:
        tag_i = "ВЫ" if len(s.investigators) == 1 else cur_inv.name_ru.split()[0]
        invs_by_loc.setdefault(cur_inv.location, []).append(tag_i)

    def _label(loc_id: str) -> str:
        loc = ctx.catalog.locations[loc_id]
        tags: list[str] = []
        if loc_id in invs_by_loc:
            tags.append("СЫЩИК:" + ",".join(invs_by_loc[loc_id]))
        if loc_id in gates_by_loc:
            oms = "/".join(sym_short.get(o, o) for o in gates_by_loc[loc_id])
            tags.append(f"ВРАТА:{oms}")
        if loc_id in mons_by_loc:
            tags.append("М:" + ",".join(mons_by_loc[loc_id]))
        if loc_id in clues_at:
            tags.append("УЛИКА")
        if loc_id == s.expedition_location:
            tags.append("ЭКСП")
        if loc_id == myst_loc:
            tags.append("ТАЙНА")
        if loc_id == rumor_loc and s.rumor:
            tags.append(f"СЛУХ:{s.rumor.name_ru}")
        prefix = "* " if loc_id in invs_by_loc else "  "
        suffix = f" [{' | '.join(tags)}]" if tags else ""
        return f"{prefix}{loc.name_ru} ({loc.id}){suffix}"

    cities = [lid for lid, loc in ctx.catalog.locations.items() if loc.space == "city"]
    wilds = [lid for lid, loc in ctx.catalog.locations.items() if loc.space == "wild"]
    seas = [lid for lid, loc in ctx.catalog.locations.items() if loc.space == "sea"]

    cur_loc = ctx.catalog.locations[here]
    space_ru = {"city": "город", "wild": "глушь", "sea": "море"}.get(cur_loc.space, cur_loc.space)
    nbs = cur_loc.neighbors()
    route_ru = {"train": "поезд", "ship": "корабль", "uncharted": "тропа"}
    nb_lines = [f"    -> {ctx.loc_name(nid)} ({nid}, {route_ru.get(rt, rt)})" for nid, rt in nbs.items()]

    lines = [
        "=== КАРТА МИРА (36 локаций) ===",
        "Легенда: [ВЫ] - сыщик, [ВРАТА:*] - открытые врата, [М:*] - монстры, [УЛИКА] - улика на поле, [ЭКСП] - экспедиция, [ТАЙНА] - цель тайны, [МУ/СЛУХ] - активный слух.",
        "",
        f"ВЫ В ЛОКАЦИИ: {cur_loc.name_ru} ({here}, {space_ru}). Соседние переходы (1-й бесплатно, далее по билету):",
        *nb_lines,
        "",
        f"ГОРОДА ({len(cities)}):",
        *[_label(lid) for lid in cities],
        "",
        f"ГЛУШЬ ({len(wilds)}):",
        *[_label(lid) for lid in wilds],
        "",
        f"МОРЕ ({len(seas)}):",
        *[_label(lid) for lid in seas],
    ]
    return "\n".join(lines)
