from __future__ import annotations

from ..choices import AskChoice, ChoiceOption
from ..data.board import BOARD_LOCATIONS, CITY_IDS, GATE_SPAWN_LOCATIONS, LOCATION_IDS, PORTAL_OMEN_BY_LOCATION
from ..data.cards import MYTHOS_CARDS
from ..engine import (
    GameCtx,
    apply_doom_delta,
    apply_health_delta,
    apply_sanity_delta,
    discard_asset,
    emit,
    gain_clue,
    gain_condition,
    note,
    open_gate,
    spawn_clue_on_board,
    spawn_monster,
)
from ..events import (
    BeforeCloseGate,
    ConditionReckoned,
    GameEnded,
    MonsterReckoned,
    MonsterSurge,
    MythosCardDrawn,
    MythosResolved,
    OmenAdvanced,
    PhaseEntered,
    ReckoningStarted,
    RumorEnded,
    RumorReckoned,
    RumorStarted,
)
from ..model import OMEN_RU, OMEN_TRACK, RumorState


def _nearest_step_toward(ctx: GameCtx, src: str, candidates: list[str]) -> str | None:
    if not candidates:
        return None
    if src in candidates:
        return src
    loc_map = {loc.id: loc for loc in BOARD_LOCATIONS}
    q: list[tuple[str, str | None]] = [(src, None)]
    seen = {src}
    while q:
        cur, first_step = q.pop(0)
        loc = loc_map.get(cur)
        if not loc:
            continue
        for nb in loc.neighbors():
            step = nb if first_step is None else first_step
            if nb in candidates:
                return step
            if nb not in seen:
                seen.add(nb)
                q.append((nb, step))
    return None


def advance_omen_track(ctx: GameCtx):
    st = ctx.state
    st.omen_index = (st.omen_index + 1) % len(OMEN_TRACK)
    sym = st.omen
    matching_gates = [g for g in st.gates if g.omen == sym]
    elder_triggered = False
    doom_added = len(matching_gates)
    if st.omen_index == 0 and st.elder_tokens_on_omen > 0:
        elder_triggered = True
        doom_added += st.elder_tokens_on_omen
        st.elder_tokens_on_omen = 0  # Azathoth sheet + EH rules: discard Elder tokens from green omen space once triggered
    yield from apply_doom_delta(ctx, doom_added, f"сдвиг знамения ({OMEN_RU[sym]})")
    yield from emit(
        ctx,
        OmenAdvanced(
            new_index=st.omen_index,
            symbol=sym,
            doom_added=doom_added,
            elder_token_triggered=elder_triggered,
        ),
    )


def _reckon_monsters(ctx: GameCtx):
    st = ctx.state
    for m in list(st.monsters):
        if st.status != "ongoing" or m not in st.monsters:
            continue
        mdef = ctx.monster_def(m.monster_id)
        # Ancient-specific Shub-Niggurath cultist reckoning: spawns a goat_spawn and discards itself
        if mdef.special == "cultist_shub":
            loc = m.location
            st.monsters.remove(m)
            yield from spawn_monster(ctx, "goat_spawn", loc)
            yield from emit(ctx, MonsterReckoned(mdef.name_ru, f"породил Отпрыска козы в локации {ctx.loc_name(loc)} и сброшен."))
            continue
        if not mdef.reckoning:
            continue
        if mdef.reckoning == "move_to_city":
            step = _nearest_step_toward(ctx, m.location, list(CITY_IDS))
            if step and step != m.location:
                m.location = step
                yield from emit(ctx, MonsterReckoned(mdef.name_ru, f"переместился в {ctx.loc_name(step)}."))
        elif mdef.reckoning == "hunt_nearest":
            inv_locs = [i.location for i in st.investigators]
            step = _nearest_step_toward(ctx, m.location, inv_locs)
            if step and step != m.location:
                m.location = step
                yield from emit(ctx, MonsterReckoned(mdef.name_ru, f"подвинулся к сыщику в {ctx.loc_name(step)}."))
            elif m.location in inv_locs:
                yield from emit(ctx, MonsterReckoned(mdef.name_ru, f"настиг сыщика в локации {ctx.loc_name(m.location)}!"))
        elif mdef.reckoning == "warlock_hex":
            if any(i.location == m.location for i in st.investigators):
                yield from apply_doom_delta(ctx, 1, f"проклятие монстра {mdef.name_ru}")
                yield from emit(ctx, MonsterReckoned(mdef.name_ru, "навёл порчу в локации сыщика: безысходность +1."))


def _apply_mythos_to_all_investigators(ctx: GameCtx, fn):
    orig_idx = ctx.state.active_investigator_index
    for idx in range(len(ctx.state.investigators)):
        if ctx.state.status != "ongoing":
            break
        ctx.set_active_investigator(idx)
        res = fn(ctx)
        if res is not None:
            yield from res
    ctx.set_active_investigator(orig_idx)


def run_mythos_phase(ctx: GameCtx, *, forced_card_id: str | None = None):
    st = ctx.state
    st.phase = "mythos"
    st.rest_forbidden = False  # reset 1-round rest_forbidden from previous mythos
    yield from emit(ctx, PhaseEntered("mythos"))

    if forced_card_id is not None:
        card_id = forced_card_id
    elif st.mythos_deck:
        card_id = st.mythos_deck.pop(0)
    else:
        yield from emit(ctx, GameEnded("defeat", "Колода Мифа опустела. Сыщики проиграли."))
        return

    # Norman Withers peeked at the top Mythos card earlier this round -> emit MythosCardPeeked
    if any(i.id == "norman" for i in st.investigators):
        from ..events import MythosCardPeeked
        yield from emit(ctx, MythosCardPeeked(card_id=card_id, name_ru=MYTHOS_CARDS[card_id]["name_ru"]))

    card = MYTHOS_CARDS[card_id]
    actual_stage = card["stage"]
    for st_num, deck_ids in st.mythos_stage_decks.items():
        if card_id in deck_ids:
            actual_stage = st_num
            break
    st.discard_mythos.append(card_id)
    yield from emit(ctx, MythosCardDrawn(card_id=card_id, name_ru=card["name_ru"], stage=actual_stage))

    # 1. Omen advance (or player pick on yellow_11)
    summaries: list[str] = []
    if card.get("event") == "pick_omen":
        opts = [ChoiceOption("KEEP", f"Оставить текущее ({OMEN_RU[st.omen]})")] + [
            ChoiceOption(str(i), f"Поставить {OMEN_RU[sym]} (поз. {i + 1})") for i, sym in enumerate(OMEN_TRACK)
        ]
        picked = yield AskChoice(prompt_ru="Карта Мифа «Знамение удачи»: выберите деление круга знамений.", options=tuple(opts), kind="pick_omen")
        if picked != "KEEP" and picked.isdigit():
            st.omen_index = int(picked) % len(OMEN_TRACK)
            yield from note(ctx, f"Знамение установлено на {OMEN_RU[st.omen]}.")
            summaries.append(f"знамение установлено на {OMEN_RU[st.omen]}")
        else:
            yield from advance_omen_track(ctx)
    else:
        yield from advance_omen_track(ctx)

    if st.status != "ongoing":
        yield from emit(ctx, MythosResolved(card_id=card_id, name_ru=card["name_ru"], summary="партия завершена после сдвига знамения."))
        return

    # 2. Reckoning: monsters -> Ancient One -> active Rumor -> investigator conditions
    yield from emit(ctx, ReckoningStarted(round_number=st.round_number))
    if st.status != "ongoing":
        yield from emit(ctx, MythosResolved(card_id=card_id, name_ru=card["name_ru"], summary="партия завершена во время расплаты."))
        return

    # 3. Open gates (+ spawn monster per gate, respecting Monster Limit & Surge!)
    for _ in range(card.get("open_gates", 0)):
        if st.status != "ongoing":
            return
        yield from _open_random_gate(ctx, spawn_m=True)

    # 4. Spawn clues (in coop: 1 per investigator up to card spawn_clues, minimum card spawn_clues)
    clue_cnt = card.get("spawn_clues", 0)
    if clue_cnt > 0 and len(st.investigators) > 1:
        clue_cnt = max(clue_cnt, len(st.investigators))
    for _ in range(clue_cnt):
        loc = _pick_clue_location(ctx)
        yield from spawn_clue_on_board(ctx, loc)

    # 5. Text events & Rumors
    ev_kind = card.get("event", "")
    if ev_kind == "reduce_doom_1":
        if st.doom > 0:
            yield from apply_doom_delta(ctx, -1, card["name_ru"])
            summaries.append("безысходность снижена на 1")
    elif ev_kind == "spawn_monster":
        loc = ctx.rng.choice(list(GATE_SPAWN_LOCATIONS))
        yield from spawn_monster_with_limit(ctx, ctx.rng.choice(st.monster_pool), loc)
        summaries.append("добавлен монстр на поле")
    elif ev_kind == "spawn_monster_near":
        loc = st.inv.location
        yield from spawn_monster_with_limit(ctx, ctx.rng.choice(st.monster_pool), loc)
        summaries.append(f"монстр появился в локации {ctx.loc_name(loc)}")
    elif ev_kind == "lose_hp_san_1":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: _lose_hp_san(c, -1, card["name_ru"]))
        summaries.append("потеряно 1 здоровье и 1 рассудка")
    elif ev_kind == "lose_hp_san_2":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: _lose_hp_san(c, -2, card["name_ru"]))
        summaries.append("потеряно 2 здоровья и 2 рассудка")
    elif ev_kind == "lose_sanity_1":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: apply_sanity_delta(c, -1, card["name_ru"]))
        summaries.append("потеряно 1 рассудка")
    elif ev_kind == "all_lose_sanity_2":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: apply_sanity_delta(c, -2, card["name_ru"]))
        summaries.append("потеряно 2 рассудка")
    elif ev_kind == "discard_random_asset":
        def _drop_a(c: GameCtx):
            if c.inv and c.inv.assets:
                aid = c.rng.choice(list(c.inv.assets))
                return discard_asset(c, aid, card["name_ru"])
            return apply_sanity_delta(c, -1, card["name_ru"])
        yield from _apply_mythos_to_all_investigators(ctx, _drop_a)
        summaries.append("сыщики потеряли случайный актив (или 1 рассудок)")
    elif ev_kind == "rest_forbidden_1_round":
        st.rest_forbidden = True
        summaries.append("на следующий раунд отдых запрещён")
    elif ev_kind == "gain_clue":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: gain_clue(c, card["name_ru"]))
        summaries.append("получена 1 улика")
    elif ev_kind == "heal_1":
        yield from _apply_mythos_to_all_investigators(ctx, lambda c: _heal_one(c, card["name_ru"]))
        summaries.append("восстановлено 1 здоровье и 1 рассудок")
    elif ev_kind == "gain_hallucinations":
        def _hal(c: GameCtx):
            from ..engine import perform_skill_test
            res = yield from perform_skill_test(c, "will", -1, purpose=f"Миф «{card['name_ru']}» (Воля - 1)", context_tag="mythos_check")
            if not res.passed:
                yield from gain_condition(c, "hallucinations", card["name_ru"])
        yield from _apply_mythos_to_all_investigators(ctx, _hal)
        summaries.append("проверка Воли - 1 или Галлюцинации")
    elif ev_kind == "gain_amnesia":
        def _amn(c: GameCtx):
            from ..engine import perform_skill_test
            res = yield from perform_skill_test(c, "lore", -1, purpose=f"Миф «{card['name_ru']}» (Знание - 1)", context_tag="mythos_check")
            if not res.passed:
                yield from gain_condition(c, "amnesia", card["name_ru"])
        yield from _apply_mythos_to_all_investigators(ctx, _amn)
        summaries.append("проверка Знания - 1 или Амнезия")
    elif ev_kind == "gain_dark_pact":
        def _pact(c: GameCtx):
            ch = yield AskChoice(
                prompt_ru="Карта Мифа «Тёмный пакт»: что выберете?",
                options=(
                    ChoiceOption("accept", "Взять состояние Тёмный пакт и получить 1 улику"),
                    ChoiceOption("refuse", "Отказаться и потерять 1 рассудок"),
                ),
                kind="mythos_dark_pact",
            )
            if ch == "accept":
                yield from gain_condition(c, "dark_pact", card["name_ru"])
                yield from gain_clue(c, card["name_ru"])
                yield from note(c, "Принят Тёмный пакт и получена 1 улика.")
            else:
                yield from note(c, "Отказ от Тёмного пакта: потеря 1 рассудка.")
                yield from apply_sanity_delta(c, -1, card["name_ru"])
        yield from _apply_mythos_to_all_investigators(ctx, _pact)
        summaries.append("испытание Тёмного пакта")
    elif ev_kind == "surge":
        spawned = yield from trigger_monster_surge(ctx, "карта Мифа")
        summaries.append(f"наплыв монстров: {spawned}")
    elif ev_kind == "spawn_clue_near":
        yield from spawn_clue_on_board(ctx, st.inv.location)
        summaries.append("выложена улика в текущей локации")
    elif ev_kind == "gain_debt_or_clue":
        def _debt_or_clue(c: GameCtx):
            if "debt" not in c.inv.conditions:
                want_clue = yield AskChoice(
                    prompt_ru="Карта Мифа «У каждого есть цена»: что выберете?",
                    options=(
                        ChoiceOption("clue", "Взять 1 улику"),
                        ChoiceOption("debt", "Взять состояние Долг и восстановить 1 рассудок"),
                    ),
                    kind="yellow_12_choice",
                )
                if want_clue == "debt":
                    yield from gain_condition(c, "debt", card["name_ru"])
                    yield from apply_sanity_delta(c, 1, card["name_ru"])
                else:
                    yield from gain_clue(c, card["name_ru"])
            else:
                yield from gain_clue(c, card["name_ru"])
        yield from _apply_mythos_to_all_investigators(ctx, _debt_or_clue)
        summaries.append("выбор «У каждого есть цена»")

    # Rumor start (single active rumor rule: replaces previous active rumor!)
    rumor_spec = card.get("rumor")
    if rumor_spec and st.status == "ongoing":
        replaced_id = None
        if st.rumor is not None:
            replaced_id = st.rumor.id
            old_name = st.rumor.name_ru
            st.rumor = None
            yield from emit(ctx, RumorEnded(rumor_id=replaced_id, name_ru=old_name, solved=False, reason="заменён новым слухом"))
        new_rumor = RumorState(
            id=rumor_spec["id"],
            name_ru=rumor_spec["name_ru"],
            location=rumor_spec.get("location"),
            contact_kind=rumor_spec.get("contact_kind", ""),
            tokens=rumor_spec.get("tokens", 3),
            gate_close_forbidden=rumor_spec.get("gate_close_forbidden", False),
            clues_needed=max(1, st.half_ic_count),
            on_zero_doom_per_gate=rumor_spec.get("on_zero_doom_per_gate", False),
            on_zero_doom=rumor_spec.get("on_zero_doom", 0),
            how_to_solve_ru=rumor_spec.get("how_to_solve_ru", ""),
            effect_ru=rumor_spec.get("effect_ru", ""),
        )
        st.rumor = new_rumor
        yield from emit(ctx, RumorStarted(rumor_id=new_rumor.id, name_ru=new_rumor.name_ru, location=new_rumor.location, replaced_rumor_id=replaced_id))
        loc_r_s = f" ({ctx.loc_name(new_rumor.location)})" if new_rumor.location else ""
        summaries.append(f"начат слух «{new_rumor.name_ru}»{loc_r_s}")
        if new_rumor.how_to_solve_ru:
            yield from note(ctx, f"Как закрыть слух «{new_rumor.name_ru}»: {new_rumor.how_to_solve_ru}")

    if st.status != "ongoing":
        yield from emit(ctx, MythosResolved(card_id=card_id, name_ru=card["name_ru"], summary="; ".join(summaries) or "эффекты применены"))
        return

    yield from emit(ctx, MythosResolved(card_id=card_id, name_ru=card["name_ru"], summary="; ".join(summaries) if summaries else "без спецэффектов"))


def _lose_hp_san(c: GameCtx, delta: int, reason: str):
    yield from apply_health_delta(c, delta, reason)
    if c.state.status == "ongoing":
        yield from apply_sanity_delta(c, delta, reason)


def _heal_one(c: GameCtx, reason: str):
    yield from apply_health_delta(c, 1, reason)
    yield from apply_sanity_delta(c, 1, reason)


def trigger_monster_surge(ctx: GameCtx, reason: str):
    """EH Monster Surge: spawn 1 monster at each gate matching current omen (max 4 to stay compact)."""
    st = ctx.state
    matching_gates = [g for g in st.gates if g.omen == st.omen]
    spawned = 0
    if matching_gates:
        for g in matching_gates[:4]:
            yield from spawn_monster(ctx, ctx.rng.choice(st.monster_pool), g.location)
            spawned += 1
    else:
        loc = ctx.rng.choice(list(GATE_SPAWN_LOCATIONS))
        yield from spawn_monster(ctx, ctx.rng.choice(st.monster_pool), loc)
        spawned = 1
    yield from emit(ctx, MonsterSurge(monsters_spawned=spawned, reason=reason))
    return spawned


def spawn_monster_with_limit(ctx: GameCtx, monster_id: str, location: str, *, allow_surge: bool = True):
    if allow_surge and len(ctx.state.monsters) >= ctx.state.monster_limit:
        yield from trigger_monster_surge(ctx, f"превышен лимит монстров ({ctx.state.monster_limit})")
        return
    yield from spawn_monster(ctx, monster_id, location)


def register_mythos_triggers(bus) -> None:
    @bus.modify(BeforeCloseGate, priority=10, name="blue_myth_01_forbids_closing_gates")
    def _forbid_gates_when_rumor(ctx: GameCtx, ev: BeforeCloseGate) -> BeforeCloseGate:
        r = ctx.state.rumor
        if not ev.is_mu_portal and r is not None and r.gate_close_forbidden:
            loc_hint = f" (чтобы снять запрет, отправьтесь в {ctx.loc_name(r.location)})" if r.location else ""
            ev.blocked = True
            ev.block_reason_ru = (
                f"Нельзя закрыть врата в локации {ctx.loc_name(ev.location)}: "
                f"действует слух «{r.name_ru}» ({r.id}), запрещающий закрывать врата{loc_hint}."
            )
        return ev

    @bus.react(ReckoningStarted, priority=15, name="monsters_reckoning")
    def _monsters_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        if ctx.state.status == "ongoing":
            yield from _reckon_monsters(ctx)

    @bus.react(ReckoningStarted, priority=35, name="active_rumor_reckoning")
    def _rumor_reckoning(ctx: GameCtx, _ev: ReckoningStarted):
        r = ctx.state.rumor
        if r is None or ctx.state.status != "ongoing":
            return
        if r.tokens > 0:
            r.tokens -= 1
            yield from emit(ctx, RumorReckoned(rumor_name_ru=r.name_ru, summary=f"сброшен 1 жетон Древних (осталось: {r.tokens})."))
        if r.tokens <= 0:
            rname = r.name_ru
            rid = r.id
            per_gate = r.on_zero_doom_per_gate
            flat_doom = r.on_zero_doom
            ctx.state.rumor = None
            yield from emit(ctx, RumorEnded(rumor_id=rid, name_ru=rname, solved=False, reason="закончились жетоны Древних"))
            # blue_myth_01 & blue_myth_05 ontokenends: increase doom by 1 per gate on board; blue_myth_12/09: flat doom
            if per_gate:
                gate_count = len(ctx.state.gates)
                if gate_count > 0 and ctx.state.status == "ongoing":
                    yield from apply_doom_delta(ctx, gate_count, f"провал слуха «{rname}» ({gate_count} врат)")
            elif flat_doom > 0 and ctx.state.status == "ongoing":
                yield from apply_doom_delta(ctx, flat_doom, f"провал слуха «{rname}» (безысходность +{flat_doom})")


def _open_random_gate(ctx: GameCtx, *, spawn_m: bool = True):
    st = ctx.state
    existing = {g.location for g in st.gates}
    candidates = [loc for loc in GATE_SPAWN_LOCATIONS if loc not in existing]
    if not candidates:
        # Official Eldritch Horror rule: if no unused portal spaces remain, increase Doom by 1
        yield from apply_doom_delta(ctx, 1, "нет свободных делений врат на поле")
        yield from note(ctx, "Все 9 городских делений врат уже заняты — безысходность +1.")
        return
    loc = ctx.rng.choice(candidates)
    gate_omen = PORTAL_OMEN_BY_LOCATION.get(loc, st.omen)
    yield from open_gate(ctx, loc, gate_omen)
    if spawn_m:
        mid = ctx.rng.choice(st.monster_pool)
        yield from spawn_monster_with_limit(ctx, mid, loc)


def _pick_clue_location(ctx: GameCtx) -> str:
    existing = {c.location for c in ctx.state.clues_on_board} | {g.location for g in ctx.state.gates}
    candidates = [loc for loc in LOCATION_IDS if loc not in existing and loc != ctx.state.inv.location]
    if not candidates:
        candidates = list(LOCATION_IDS)
    return ctx.rng.choice(candidates)
