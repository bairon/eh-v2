from __future__ import annotations

from ..choices import AskChoice, ChoiceOption
from ..engine import (
    GameCtx,
    apply_health_delta,
    apply_sanity_delta,
    damage_monster,
    discard_asset,
    discard_condition,
    emit,
    gain_asset,
    gain_clue,
    gain_condition,
    gain_focus,
    gain_spell,
    improve_skill,
    note,
    perform_skill_test,
    roll_die,
)
from ..events import (
    ActionCompleted,
    ActionPhaseEnded,
    ActionPhaseStarted,
    ActionsSkipped,
    AssetAcquired,
    ConditionReckoned,
    ItemsTraded,
    Moved,
    Rested,
    RestCompleted,
    TravelPrepared,
)
from ..model import SKILL_RU
from ..rules.spells import available_action_spells, cast_action_spell


def run_action_phase(ctx: GameCtx):
    ctx.state.phase = "action"
    base_actions = 2
    if ctx.inv.id == "leo" and any(
        ctx.catalog.assets.get(aid) and ctx.catalog.assets[aid].classification == "ally"
        for aid in ctx.inv.assets
    ):
        base_actions = 3
    ctx.state.remaining_actions = base_actions
    ctx.state.used_actions.clear()
    ctx.state.free_move_used_this_turn = False
    ctx.inv.spell_uses_this_round.clear()
    yield from emit(ctx, ActionPhaseStarted(remaining_actions=base_actions))

    while ctx.state.remaining_actions > 0 and ctx.state.status == "ongoing":
        choice = yield _build_action_choice(ctx)
        if choice == "SKIP_ACTIONS":
            ctx.state.remaining_actions = 0
            yield from emit(ctx, ActionsSkipped(ctx.inv.name_ru))
            break
        ok = yield from _execute_action(ctx, choice)
        if ctx.state.status != "ongoing":
            return
        if ok:
            if choice != "SPECIAL_EXTRA_ACTION":
                ctx.state.remaining_actions -= 1
            yield from emit(ctx, ActionCompleted(action=choice, summary=""))
        else:
            if choice not in ("MOVE", "PREPARE_FOR_TRAVEL", "CAST_SPELL", "SPECIAL_ACTION"):
                ctx.state.remaining_actions -= 1
                yield from emit(ctx, ActionCompleted(action=choice, summary=""))

    if ctx.state.status == "ongoing":
        yield from emit(ctx, ActionPhaseEnded(investigator_id=ctx.inv.id))


def _available_special_actions(ctx: GameCtx) -> list[tuple[str, str]]:
    inv = ctx.inv
    st = ctx.state
    out: list[tuple[str, str]] = []
    if "detained" in inv.conditions and "SPECIAL:detained" not in st.used_actions:
        out.append(("detained", "Сбросить Заключение (проверка Влияния)"))
    if "debt" in inv.conditions and "SPECIAL:debt" not in st.used_actions:
        out.append(("debt", "Сбросить Долг (проверка Влияния)"))
    if inv.id == "diana" and "SPECIAL:diana_expel" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
        out.append(("diana_expel", "Способность Дианы: изгнать 1 монстра в локации"))
    if inv.id == "lily" and "SPECIAL:lily_balance" not in st.used_actions:
        if (inv.hp > 1 and inv.sanity < inv.max_sanity) or (inv.sanity > 1 and inv.hp < inv.max_hp):
            out.append(("lily_balance", "Способность Лили: обмен 1 здоровья <-> 1 рассудка"))
    if inv.id == "charlie" and "SPECIAL:charlie_extra" not in st.used_actions:
        has_ally = any(
            ctx.catalog.assets.get(aid) and ctx.catalog.assets[aid].classification == "ally"
            for aid in inv.assets
        )
        if has_ally:
            out.append(("charlie_extra", "Способность Чарли (при союзнике): +1 дополнительное действие"))
    if inv.has_asset("asset10") and "SPECIAL:asset10" not in st.used_actions:
        out.append(("asset10", "Вор-домушник (1 кубик: 5-6 -> взять актив цены <=1, затем сбросить)"))
    if inv.has_asset("asset27") and "SPECIAL:asset27" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
        out.append(("asset27", "Динамит (3 урона каждому монстру в локации, сбросить)"))
    if inv.has_asset("asset38") and "SPECIAL:asset38" not in st.used_actions:
        out.append(("asset38", "Святая вода (получить Благословение и сбросить)"))
    if inv.has_artifact("artifact01") and "SPECIAL:artifact01" not in st.used_actions and inv.sanity > 1 and any(m.location == inv.location for m in st.monsters):
        out.append(("artifact01", "Талоны Ттка (Знание -> -1 рассудок и 3 урона монстру в локации)"))
    if inv.has_artifact("artifact03") and "SPECIAL:artifact03" not in st.used_actions and inv.hp > 2 and inv.sanity > 2 and any(m.location == inv.location for m in st.monsters):
        out.append(("artifact03", "Флейта Внешних богов (-2 здоровье, -2 рассудка -> победить всех монстров в локации)"))
    if inv.has_artifact("artifact05") and "SPECIAL:artifact05" not in st.used_actions and inv.sanity > 1:
        out.append(("artifact05", "Рубин Р'льеха (-1 рассудок -> +1 дополнительное действие)"))
    if inv.has_artifact("artifact07") and "SPECIAL:artifact07" not in st.used_actions:
        out.append(("artifact07", "Некрономикон (Знание -> получить заклинание)"))
    if inv.has_artifact("artifact08") and "SPECIAL:artifact08" not in st.used_actions:
        out.append(("artifact08", "De Vermis Mysteriis (Знание -> улучшить 1 навык на выбор)"))
    if inv.has_artifact("artifact09") and "SPECIAL:artifact09" not in st.used_actions and inv.sanity > 1:
        out.append(("artifact09", "Cultes des Goules (-1 рассудок -> получить 1 улику)"))
    if inv.has_artifact("artifact11") and "SPECIAL:artifact11" not in st.used_actions and any(m.location == inv.location for m in st.monsters):
        out.append(("artifact11", "Молниемет (-1 здоровье всем монстрам в локации)"))
    if inv.has_artifact("artifact12") and "SPECIAL:artifact12" not in st.used_actions and not any(m.location == inv.location for m in st.monsters):
        out.append(("artifact12", "Контейнер мозга Ми-го (переместиться в соседнюю локацию)"))
    return out


def _build_action_choice(ctx: GameCtx) -> AskChoice:
    inv = ctx.inv
    st = ctx.state
    loc = ctx.catalog.locations[inv.location]
    monsters_here = [m for m in st.monsters if m.location == inv.location]
    has_detained = "detained" in inv.conditions
    rem = st.remaining_actions

    opts: list[ChoiceOption] = []
    if has_detained:
        if "SPECIAL:detained" not in st.used_actions:
            opts.append(ChoiceOption("SPECIAL_ACTION", "Особое действие: сбросить Заключение (проверка Влияния)"))
    else:
        can_move, paid_only = _move_options_available(ctx)
        if can_move:
            if not paid_only:
                opts.append(ChoiceOption("MOVE", "Перемещение (1-й переход бесплатно)"))
            else:
                opts.append(ChoiceOption("MOVE", "Перемещение (только по билету)"))
        if "REST" not in st.used_actions and not monsters_here and not st.rest_forbidden:
            hint = " (+1 здоровье, +1 рассудок, +1 фокус"
            if inv.focus >= 1 and (inv.hp < inv.max_hp or inv.sanity < inv.max_sanity):
                hint += ", можно потратить фокус на доп. лечение"
            if inv.has_asset("asset20"):
                hint += ", +1 рассудок от Библии"
            if inv.has_asset("asset21"):
                hint += ", можно открыть Шкатулку с секретом"
            if inv.has_asset("asset28"):
                hint += ", +1 помощь Знахаря"
            hint += ")"
            opts.append(ChoiceOption("REST", "Отдых" + hint))
        if "PREPARE_FOR_TRAVEL" not in st.used_actions and loc.space == "city" and not monsters_here and len(inv.tickets) < 2:
            opts.append(ChoiceOption("PREPARE_FOR_TRAVEL", "Подготовка к путешествию (получить билет)"))
        if "ACQUIRE_ASSET" not in st.used_actions and loc.space == "city" and not monsters_here and not st.reserve_forbidden and st.reserve_assets:
            opts.append(ChoiceOption("ACQUIRE_ASSET", "Приобретение активов"))
        if "TRADE" not in st.used_actions and loc.space == "city" and not monsters_here and len(st.investigators) > 1:
            if any(idx != st.active_investigator_index and other.location == inv.location for idx, other in enumerate(st.investigators)):
                opts.append(ChoiceOption("TRADE", "Обмен с другим сыщиком в этой локации"))
        if available_action_spells(ctx):
            opts.append(ChoiceOption("CAST_SPELL", "Разыграть заклинание в фазе действий"))
        if _available_special_actions(ctx):
            opts.append(ChoiceOption("SPECIAL_ACTION", "Особое действие"))
    skip_label = "Пропустить все действия в этом ходу" if rem >= 2 else "Пропустить оставшееся действие (перейти дальше)"
    opts.append(ChoiceOption("SKIP_ACTIONS", skip_label))
    return AskChoice(
        prompt_ru=f"Фаза действий (осталось действий: {rem}, локация: {loc.name_ru}): выберите действие.",
        options=tuple(opts),
        kind="action",
    )


def _execute_action(ctx: GameCtx, action: str):
    if action == "MOVE":
        return (yield from _do_move(ctx))
    if action == "REST":
        return (yield from _do_rest(ctx))
    if action == "PREPARE_FOR_TRAVEL":
        return (yield from _do_prepare_travel(ctx))
    if action == "ACQUIRE_ASSET":
        return (yield from _do_acquire_assets(ctx))
    if action == "TRADE":
        return (yield from _do_trade(ctx))
    if action == "CAST_SPELL":
        return (yield from _do_cast_spell_action(ctx))
    if action == "SPECIAL_ACTION":
        return (yield from _do_special_action(ctx))
    return True


def _can_traverse(ctx: GameCtx, route_type: str, require_ticket: bool) -> tuple[bool, str | None]:
    if not require_ticket:
        return True, None
    if route_type == "uncharted":
        # Wilderness trails (тропы) are NEVER ships/trains — and cannot be used as a second free move in the same turn!
        return False, None
    want = "train" if route_type == "train" else "ship"
    if want in ctx.inv.tickets:
        return True, want
    return False, None


def _move_options_available(ctx: GameCtx) -> tuple[bool, bool]:
    """Return (can_move_now, is_paid_move_only) for the current location & turn state."""
    inv = ctx.inv
    loc = ctx.catalog.locations[inv.location]
    nbs = loc.neighbors()
    if not nbs:
        return False, False
    if not ctx.state.free_move_used_this_turn:
        return True, False
    # Free move already used this turn: can only move if holding a matching ticket (train/ship) for at least one neighbor
    has_paid_step = any(
        rt in ("train", "ship") and (("train" if rt == "train" else "ship") in inv.tickets)
        for rt in nbs.values()
    )
    return has_paid_step, True


def _do_move(ctx: GameCtx):
    inv = ctx.inv
    st = ctx.state
    cur_loc_id = inv.location
    legs = 0
    moved_any = False

    while True:
        loc = ctx.catalog.locations[cur_loc_id]
        # Require a ticket whenever: (a) leg > 0, OR (b) the turn's single free move was already spent!
        require_ticket = legs > 0 or st.free_move_used_this_turn
        neighbors = loc.neighbors()
        opts: list[ChoiceOption] = []
        for nid, rtype in neighbors.items():
            can_go, ticket_needed = _can_traverse(ctx, rtype, require_ticket)
            if not can_go:
                continue
            dest = ctx.catalog.locations[nid]
            if not require_ticket:
                rlabel = {"train": "поезд", "ship": "корабль", "uncharted": "тропа"}.get(rtype, rtype)
                label = f"{dest.name_ru} ({rlabel}, бесплатно)"
            else:
                if ticket_needed == "train":
                    label = f"{dest.name_ru} (поезд, -1 билет)"
                elif ticket_needed == "ship":
                    label = f"{dest.name_ru} (корабль, -1 билет)"
                else:
                    label = f"{dest.name_ru} (тропа, без билета)"
            opts.append(ChoiceOption(nid, label))

        if require_ticket:
            opts.insert(0, ChoiceOption("CANCEL", f"Завершить перемещение в локации {loc.name_ru}"))
            prompt = f"Перемещение ({'по билету' if st.free_move_used_this_turn and legs == 0 else f'переход {legs + 1}'}): выберите следующую локацию или завершите."
        else:
            opts.insert(0, ChoiceOption("CANCEL", "Отменить перемещение"))
            prompt = f"Перемещение из {loc.name_ru} (бесплатный переход на 1 локацию): выберите соседнюю локацию или отмените."

        dest_choice = yield AskChoice(prompt_ru=prompt, options=tuple(opts), kind="move")
        if dest_choice == "CANCEL" or dest_choice not in neighbors:
            if moved_any:
                return True
            return False

        rtype = neighbors[dest_choice]
        can_go, ticket_needed = _can_traverse(ctx, rtype, require_ticket)
        if not can_go:
            continue
        if ticket_needed is not None:
            inv.tickets.remove(ticket_needed)
        elif not require_ticket:
            # The turn's single free move has now been used!
            st.free_move_used_this_turn = True
        yield from emit(ctx, Moved(from_location=cur_loc_id, to_location=dest_choice, route_type=rtype, spent_ticket=ticket_needed))
        if inv.id == "silas" and rtype == "ship" and inv.ship_move_used_round != ctx.state.round_number:
            inv.ship_move_used_round = ctx.state.round_number
            yield from gain_focus(ctx, 1, "мореходный талант Сайласа Марша")
        cur_loc_id = dest_choice
        inv.location = dest_choice
        legs += 1
        moved_any = True

        if len(inv.tickets) == 0:
            return True


def _do_rest(ctx: GameCtx):
    st = ctx.state
    inv = ctx.inv
    monsters_here = [m for m in st.monsters if m.location == inv.location]
    if st.rest_forbidden or monsters_here:
        reason = "отдых запрещён картой Мифа" if st.rest_forbidden else "в локации находятся монстры"
        yield from note(ctx, f"Нельзя отдыхать: {reason}.")
        return False

    hp_b, san_b = inv.hp, inv.sanity
    extra_hp = 0
    extra_san = 0
    # Official Eldritch Horror Focus rule: during Rest, you may spend 1 Focus token to recover +1 additional Health or +1 additional Sanity
    if inv.focus >= 1 and (inv.hp < inv.max_hp or inv.sanity < inv.max_sanity):
        f_opts: list[ChoiceOption] = [ChoiceOption("SKIP", "Сохранить жетон фокуса (+1 здоровье, +1 рассудок)")]
        if inv.hp < inv.max_hp:
            f_opts.append(ChoiceOption("HP", f"Потратить 1 фокус: дополнительно +1 здоровье ({inv.hp}->{min(inv.max_hp, inv.hp + 2)})"))
        if inv.sanity < inv.max_sanity:
            f_opts.append(ChoiceOption("SANITY", f"Потратить 1 фокус: дополнительно +1 рассудок ({inv.sanity}->{min(inv.max_sanity, inv.sanity + 2)})"))
        f_choice = yield AskChoice(
            prompt_ru="Отдых: у вас есть жетон фокуса. Можете потратить его, чтобы восстановить дополнительно +1 здоровье или +1 рассудок.",
            options=tuple(f_opts),
            kind="rest_focus_choice",
        )
        if f_choice == "HP" and inv.focus >= 1:
            inv.focus -= 1
            extra_hp = 1
            yield from note(ctx, f"Потрачен 1 жетон фокуса при отдыхе: дополнительно +1 здоровье (осталось фокуса: {inv.focus}).")
        elif f_choice == "SANITY" and inv.focus >= 1:
            inv.focus -= 1
            extra_san = 1
            yield from note(ctx, f"Потрачен 1 жетон фокуса при отдыхе: дополнительно +1 рассудок (осталось фокуса: {inv.focus}).")

    yield from apply_health_delta(ctx, 1 + extra_hp, "отдых")
    yield from apply_sanity_delta(ctx, 1 + extra_san, "отдых")
    yield from gain_focus(ctx, 1, "отдых")
    yield from emit(ctx, Rested(hp_before=hp_b, hp_after=inv.hp, max_hp=inv.max_hp, sanity_before=san_b, sanity_after=inv.sanity, max_sanity=inv.max_sanity, focus_after=inv.focus))
    if st.status != "ongoing":
        return True
    yield from emit(ctx, RestCompleted(source="rest"))
    st.used_actions.add("REST")
    return True


def _do_prepare_travel(ctx: GameCtx):
    inv = ctx.inv
    loc = ctx.catalog.locations[inv.location]
    if loc.space != "city" or len(inv.tickets) >= 2:
        return False
    choices: list[ChoiceOption] = []
    if loc.train:
        choices.append(ChoiceOption("train", "Взять билет на поезд"))
    if loc.ship:
        choices.append(ChoiceOption("ship", "Взять билет на корабль"))
    if not choices:
        yield from note(ctx, f"В городе {loc.name_ru} нет доступных билетов.")
        return False
    if len(choices) == 1:
        ticket = choices[0].id
    else:
        choices.insert(0, ChoiceOption("CANCEL", "Отмена"))
        picked = yield AskChoice(prompt_ru="Подготовка к путешествию: выберите билет.", options=tuple(choices), kind="prepare_travel")
        if picked == "CANCEL":
            return False
        ticket = picked
    inv.tickets.append(ticket)
    yield from emit(ctx, TravelPrepared(ticket=ticket))
    ctx.state.used_actions.add("PREPARE_FOR_TRAVEL")
    return True


def _do_acquire_assets(ctx: GameCtx):
    st = ctx.state
    inv = ctx.inv
    loc = ctx.catalog.locations[inv.location]
    if loc.space != "city" or st.reserve_forbidden or not st.reserve_assets:
        return False
    res = yield from perform_skill_test(ctx, "influence", 0, purpose="Приобретение активов", context_tag="acquire_asset")
    budget = res.successes
    if inv.has_asset("asset03"):  # Дорогая одежда: каждая 6 считается за 2 успеха
        sixes = sum(1 for r in res.rolls if r == 6)
        budget += sixes
    bought = 0
    has_debt = "debt" in inv.conditions
    credit_used = False
    while st.reserve_assets and st.status == "ongoing":
        affordable = [aid for aid in st.reserve_assets if ctx.catalog.assets[aid].cost <= budget and aid not in inv.assets]
        can_credit = not has_debt and not credit_used and any(
            ctx.catalog.assets[aid].cost <= budget + 2 and aid not in inv.assets for aid in st.reserve_assets
        )
        if not affordable and not can_credit:
            break
        opts = [ChoiceOption("DONE", "Завершить приобретение активов")]
        if can_credit:
            opts.append(ChoiceOption("CREDIT", "Взять кредит (+2 успеха, получить состояние Долг)"))
        for aid in st.reserve_assets:
            adef = ctx.catalog.assets[aid]
            if adef.cost <= budget and aid not in inv.assets:
                opts.append(ChoiceOption(aid, f"{adef.name_ru} (цена {adef.cost}) — {adef.description_ru}"))
        picked = yield AskChoice(
            prompt_ru=f"Приобретение активов: бюджет успехов {budget}. Выберите актив, кредит или завершите.",
            options=tuple(opts),
            kind="acquire_asset",
        )
        if picked == "DONE":
            break
        if picked == "CREDIT":
            budget += 2
            credit_used = True
            has_debt = True
            yield from gain_condition(ctx, "debt", "кредит при приобретении активов")
            continue
        if picked in st.reserve_assets and picked not in inv.assets:
            adef = ctx.catalog.assets[picked]
            if adef.cost <= budget:
                st.reserve_assets.remove(picked)
                budget -= adef.cost
                bought += 1
                yield from gain_asset(ctx, picked, "резерв активов")
                yield from emit(ctx, AssetAcquired(asset_id=picked, cost=adef.cost))
    if bought == 0 and st.status == "ongoing":
        yield from note(ctx, f"Активы не приобретены (успехов Влияния: {res.successes}).")
    if bought == 0 and st.reserve_assets and res.passed is False:
        discard_opts = [ChoiceOption("SKIP", "Ничего не сбрасывать")] + [
            ChoiceOption(aid, f"Сбросить из резерва: {ctx.asset_def(aid).name_ru} (цена {ctx.asset_def(aid).cost})")
            for aid in st.reserve_assets
        ]
        drop = yield AskChoice(prompt_ru="Приобретение активов: вы можете сбросить 1 карту из резерва.", options=tuple(discard_opts), kind="discard_reserve")
        if drop in st.reserve_assets:
            st.reserve_assets.remove(drop)
            st.asset_deck.append(drop)
    while len(st.reserve_assets) < 4 and st.asset_deck:
        st.reserve_assets.append(st.asset_deck.pop(0))
    st.used_actions.add("ACQUIRE_ASSET")
    return True


def _do_trade(ctx: GameCtx):
    st = ctx.state
    inv = ctx.inv
    partners = [(idx, other) for idx, other in enumerate(st.investigators) if idx != st.active_investigator_index and other.location == inv.location]
    if not partners:
        return False
    if len(partners) == 1:
        target_idx, partner = partners[0]
    else:
        opts_p = [ChoiceOption("CANCEL", "Отмена")] + [ChoiceOption(str(idx), other.name_ru) for idx, other in partners]
        picked_p = yield AskChoice(prompt_ru="Обмен: выберите сыщика в вашей локации.", options=tuple(opts_p), kind="trade_partner")
        if picked_p == "CANCEL" or not picked_p.isdigit():
            return False
        target_idx = int(picked_p)
        partner = st.investigators[target_idx]

    trade_opts: list[ChoiceOption] = [ChoiceOption("CANCEL", "Завершить обмен")]
    if inv.clues:
        trade_opts.append(ChoiceOption("GIVE_CLUE", f"Передать 1 улику ({inv.clues[-1]}) -> {partner.name_ru}"))
    if partner.clues:
        trade_opts.append(ChoiceOption("TAKE_CLUE", f"Взять 1 улику ({partner.clues[-1]}) у {partner.name_ru}"))
    if inv.tickets:
        trade_opts.append(ChoiceOption("GIVE_TICKET", f"Передать билет ({inv.tickets[-1]}) -> {partner.name_ru}"))
    if partner.tickets:
        trade_opts.append(ChoiceOption("TAKE_TICKET", f"Взять билет ({partner.tickets[-1]}) у {partner.name_ru}"))
    for aid in inv.assets:
        trade_opts.append(ChoiceOption(f"GIVE_ASSET:{aid}", f"Передать актив «{ctx.asset_def(aid).name_ru}» -> {partner.name_ru}"))
    for aid in partner.assets:
        trade_opts.append(ChoiceOption(f"TAKE_ASSET:{aid}", f"Взять актив «{ctx.asset_def(aid).name_ru}» у {partner.name_ru}"))

    picked = yield AskChoice(prompt_ru=f"Обмен между {inv.name_ru} и {partner.name_ru}: выберите, чем обменяться.", options=tuple(trade_opts), kind="trade_item")
    if picked == "GIVE_CLUE" and inv.clues:
        cid = inv.clues.pop()
        partner.clues.append(cid)
        summary = f"улика {cid}"
    elif picked == "TAKE_CLUE" and partner.clues:
        cid = partner.clues.pop()
        inv.clues.append(cid)
        summary = f"улика {cid}"
    elif picked == "GIVE_TICKET" and inv.tickets:
        t = inv.tickets.pop()
        partner.tickets.append(t)
        summary = f"билет ({t})"
    elif picked == "TAKE_TICKET" and partner.tickets:
        t = partner.tickets.pop()
        inv.tickets.append(t)
        summary = f"билет ({t})"
    elif picked.startswith("GIVE_ASSET:"):
        aid = picked.split(":", 1)[1]
        if aid in inv.assets:
            inv.assets.remove(aid)
            if aid not in partner.assets:
                partner.assets.append(aid)
            summary = f"актив {ctx.asset_def(aid).name_ru}"
        else:
            return False
    elif picked.startswith("TAKE_ASSET:"):
        aid = picked.split(":", 1)[1]
        if aid in partner.assets:
            partner.assets.remove(aid)
            if aid not in inv.assets:
                inv.assets.append(aid)
            summary = f"актив {ctx.asset_def(aid).name_ru}"
        else:
            return False
    else:
        return False

    st.used_actions.add("TRADE")
    yield from emit(ctx, ItemsTraded(from_investigator=inv.name_ru, to_investigator=partner.name_ru, summary=summary))
    return True


def _do_cast_spell_action(ctx: GameCtx):
    avail = available_action_spells(ctx)
    if not avail:
        return False
    opts = [ChoiceOption("CANCEL", "Отмена")] + [
        ChoiceOption(sid, f"{ctx.spell_def(sid).name_ru} ({sid}) — {ctx.spell_def(sid).description_ru}")
        for sid in avail
    ]
    picked = yield AskChoice(prompt_ru="Выберите заклинание для розыгрыша в фазе действий.", options=tuple(opts), kind="cast_action_spell")
    if picked == "CANCEL" or picked not in avail:
        return False
    ok = yield from cast_action_spell(ctx, picked)
    if ok:
        ctx.state.used_actions.add("CAST_SPELL")
    return ok


def _do_special_action(ctx: GameCtx):
    avail = _available_special_actions(ctx)
    if not avail:
        return False
    if len(avail) == 1:
        key = avail[0][0]
    else:
        opts = [ChoiceOption("CANCEL", "Отмена")] + [ChoiceOption(k, label) for k, label in avail]
        picked = yield AskChoice(prompt_ru="Выберите особое действие.", options=tuple(opts), kind="special_action")
        if picked == "CANCEL":
            return False
        key = picked

    inv = ctx.inv
    st = ctx.state
    if key == "detained":
        res = yield from perform_skill_test(ctx, "influence", 0, purpose="Особое действие: сбросить Заключение", context_tag="discard_detained")
        if res.passed:
            yield from discard_condition(ctx, "detained", "особое действие")
            yield from emit(ctx, ConditionReckoned("detained", "проверка Влияния пройдена — Заключение сброшено."))
        else:
            yield from emit(ctx, ConditionReckoned("detained", "проверка Влияния провалена — Заключение остаётся."))
        st.used_actions.add("SPECIAL:detained")
        return True
    if key == "debt":
        res = yield from perform_skill_test(ctx, "influence", 0, purpose="Особое действие: сбросить Долг", context_tag="discard_debt")
        if res.passed:
            yield from discard_condition(ctx, "debt", "особое действие")
            yield from emit(ctx, ConditionReckoned("debt", "проверка Влияния пройдена — Долг сброшен."))
        else:
            yield from emit(ctx, ConditionReckoned("debt", "проверка Влияния провалена — Долг остаётся."))
        st.used_actions.add("SPECIAL:debt")
        return True
    if key == "diana_expel":
        st.used_actions.add("SPECIAL:diana_expel")
        mons_here = [m for m in st.monsters if m.location == inv.location]
        if mons_here:
            target = mons_here[0]
            if len(mons_here) > 1:
                picked_m = yield AskChoice(
                    prompt_ru="Способность Дианы Стэнли: выберите монстра для изгнания.",
                    options=tuple(
                        ChoiceOption(m.instance_id, f"{ctx.monster_def(m.monster_id).name_ru} (стойкость {m.toughness_left})")
                        for m in mons_here
                    ),
                    kind="diana_expel_target",
                )
                target = next((m for m in mons_here if m.instance_id == picked_m), mons_here[0])
            mname = ctx.monster_def(target.monster_id).name_ru
            st.monsters.remove(target)
            yield from note(ctx, f"Диана Стэнли изгнала монстра {mname} из локации {ctx.loc_name(inv.location)} (способность культистки-отступницы).")
        return True
    if key == "lily_balance":
        st.used_actions.add("SPECIAL:lily_balance")
        choices: list[ChoiceOption] = [ChoiceOption("CANCEL", "Отмена")]
        if inv.hp > 1 and inv.sanity < inv.max_sanity:
            choices.append(ChoiceOption("HP_TO_SAN", f"Потратить 1 здоровье ({inv.hp}->{inv.hp - 1}), восстановить 1 рассудок ({inv.sanity}->{min(inv.max_sanity, inv.sanity + 1)})"))
        if inv.sanity > 1 and inv.hp < inv.max_hp:
            choices.append(ChoiceOption("SAN_TO_HP", f"Потратить 1 рассудок ({inv.sanity}->{inv.sanity - 1}), восстановить 1 здоровье ({inv.hp}->{min(inv.max_hp, inv.hp + 1)})"))
        sub = yield AskChoice(prompt_ru="Способность Лили Чен: выберите обмен здоровья и рассудка.", options=tuple(choices), kind="lily_balance_choice")
        if sub == "HP_TO_SAN":
            yield from apply_health_delta(ctx, -1, "боевые искусства Лили")
            if st.status == "ongoing":
                yield from apply_sanity_delta(ctx, 1, "боевые искусства Лили")
        elif sub == "SAN_TO_HP":
            yield from apply_sanity_delta(ctx, -1, "боевые искусства Лили")
            if st.status == "ongoing":
                yield from apply_health_delta(ctx, 1, "боевые искусства Лили")
        else:
            yield from note(ctx, "Лилия Чен отменила обмен здоровья и рассудка.")
            return True
        return True
    if key == "charlie_extra":
        st.used_actions.add("SPECIAL:charlie_extra")
        st.remaining_actions += 1
        yield from note(ctx, "Чарли Кейн мобилизовал связи союзника: получено +1 дополнительное действие.")
        return "SPECIAL_EXTRA_ACTION"
    if key == "asset10":  # Вор-домушник
        st.used_actions.add("SPECIAL:asset10")
        die = roll_die(ctx)
        yield from discard_asset(ctx, "asset10", "использован Вор-домушник")
        if die >= 5:
            cheap = [a for a in st.reserve_assets if ctx.catalog.assets[a].cost <= 1 and a not in inv.assets]
            if not cheap:
                cheap = [a for a in st.asset_deck if ctx.catalog.assets[a].cost <= 1 and a not in inv.assets]
            if cheap:
                picked_a = cheap[0]
                if picked_a in st.reserve_assets:
                    st.reserve_assets.remove(picked_a)
                elif picked_a in st.asset_deck:
                    st.asset_deck.remove(picked_a)
                yield from gain_asset(ctx, picked_a, "Вор-домушник")
            else:
                yield from note(ctx, f"Вор-домушник (бросок {die}): успех, но дешёвых активов нет.")
        else:
            yield from note(ctx, f"Вор-домушник: бросок {die} — провал.")
        return True
    if key == "asset27":  # Динамит
        st.used_actions.add("SPECIAL:asset27")
        yield from discard_asset(ctx, "asset27", "взорван Динамит")
        mons_here = [m.instance_id for m in st.monsters if m.location == inv.location]
        for mid in mons_here:
            yield from damage_monster(ctx, mid, 3)
        yield from note(ctx, f"Динамит: нанесено 3 урона монстрам в локации ({len(mons_here)}).")
        return True
    if key == "asset38":  # Святая вода -> Благословение
        st.used_actions.add("SPECIAL:asset38")
        yield from discard_asset(ctx, "asset38", "использована Святая вода")
        yield from gain_condition(ctx, "bless", "Святая вода")
        return True
    if key == "artifact01":  # Талоны Ттка: Знание -> -1 рассудок, 3 урона монстру в локации
        st.used_actions.add("SPECIAL:artifact01")
        res = yield from perform_skill_test(ctx, "lore", 0, purpose="Талоны Ттка (Знание)", context_tag="ttkah_halot")
        if res.passed:
            yield from apply_sanity_delta(ctx, -1, "Талоны Ттка")
            mons_here = [m for m in st.monsters if m.location == inv.location]
            if mons_here and st.status == "ongoing":
                target = mons_here[0]
                if len(mons_here) > 1:
                    pm = yield AskChoice(
                        prompt_ru="Талоны Ттка: выберите монстра в локации для 3 урона.",
                        options=tuple(ChoiceOption(m.instance_id, ctx.monster_def(m.monster_id).name_ru) for m in mons_here),
                        kind="ttkah_target",
                    )
                    target = next((m for m in mons_here if m.instance_id == pm), mons_here[0])
                yield from damage_monster(ctx, target.instance_id, 3)
        else:
            yield from note(ctx, "Талоны Ттка: проверка Знания провалена.")
        return True
    if key == "artifact03":  # Флейта Внешних богов: -2 HP, -2 рассудка -> победить всех монстров в локации
        st.used_actions.add("SPECIAL:artifact03")
        yield from apply_health_delta(ctx, -2, "Флейта Внешних богов")
        if st.status == "ongoing":
            yield from apply_sanity_delta(ctx, -2, "Флейта Внешних богов")
        if st.status == "ongoing":
            mons_here = [m.instance_id for m in st.monsters if m.location == inv.location]
            for mid in mons_here:
                yield from damage_monster(ctx, mid, 10)
            yield from note(ctx, f"Флейта Внешних богов: все монстры в локации ({len(mons_here)}) уничтожены!")
        return True
    if key == "artifact05":  # Рубин Р'льеха: -1 рассудок -> +1 доп. действие
        st.used_actions.add("SPECIAL:artifact05")
        yield from apply_sanity_delta(ctx, -1, "Рубин Р'льеха")
        if st.status == "ongoing":
            st.remaining_actions += 1
            yield from note(ctx, "Рубин Р'льеха: потеряно 1 рассудок, получено +1 дополнительное действие.")
            return "SPECIAL_EXTRA_ACTION"
        return True
    if key == "artifact07":  # Некрономикон: Знание -> получить заклинание
        st.used_actions.add("SPECIAL:artifact07")
        res = yield from perform_skill_test(ctx, "lore", 0, purpose="Некрономикон (Знание)", context_tag="necronomicon")
        if res.passed:
            yield from gain_spell(ctx, None, "Некрономикон")
        else:
            yield from note(ctx, "Некрономикон: проверка Знания провалена.")
        return True
    if key == "artifact08":  # De Vermis Mysteriis: Знание -> улучшить навык
        st.used_actions.add("SPECIAL:artifact08")
        res = yield from perform_skill_test(ctx, "lore", 0, purpose="De Vermis Mysteriis (Знание)", context_tag="de_vermis")
        if res.passed:
            improvable = [sk for sk in ("lore", "will", "observation", "strength", "influence") if inv.skill_bonuses.get(sk, 0) < 2]
            if improvable:
                improvable.sort(key=lambda sk: (inv.skill_bonuses.get(sk, 0), -inv.skills.get(sk, 1)))
                target_sk = improvable[0]
                yield from improve_skill(ctx, target_sk, 1, "De Vermis Mysteriis")
            else:
                yield from note(ctx, "De Vermis Mysteriis: все навыки уже улучшены до максимума.")
        else:
            yield from note(ctx, "De Vermis Mysteriis: проверка Знания провалена.")
        return True
    if key == "artifact09":  # Cultes des Goules: -1 рассудок -> +1 улика
        st.used_actions.add("SPECIAL:artifact09")
        yield from apply_sanity_delta(ctx, -1, "Cultes des Goules")
        if st.status == "ongoing":
            yield from gain_clue(ctx, "Cultes des Goules")
        return True
    if key == "artifact11":  # Молниемет: -1 HP всем монстрам в локации
        st.used_actions.add("SPECIAL:artifact11")
        mons_here = [m.instance_id for m in st.monsters if m.location == inv.location]
        for mid in mons_here:
            yield from damage_monster(ctx, mid, 1)
        yield from note(ctx, f"Молниемет: нанесено 1 урона монстрам в локации ({len(mons_here)}).")
        return True
    if key == "artifact12":  # Контейнер мозга Ми-го: переместиться в соседнюю локацию
        st.used_actions.add("SPECIAL:artifact12")
        loc = ctx.catalog.locations[inv.location]
        nbs = list(loc.neighbors().keys())
        if nbs:
            opts = [ChoiceOption("CANCEL", "Отмена")] + [ChoiceOption(nid, ctx.loc_name(nid)) for nid in nbs]
            dest = yield AskChoice(prompt_ru="Контейнер мозга Ми-го: выберите соседнюю локацию.", options=tuple(opts), kind="migo_move")
            if dest != "CANCEL" and dest in nbs:
                old_loc = inv.location
                inv.location = dest
                st.free_move_used_this_turn = True
                yield from emit(ctx, Moved(from_location=old_loc, to_location=dest, route_type="artifact", spent_ticket=None))
        return True
    return False
