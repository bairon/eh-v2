from __future__ import annotations

from ..choices import AskChoice, AskYesNo, ChoiceOption
from ..data.board import EXPEDITION_LOCATIONS
from ..data.encounters import CITY_SIGNATURE_CONTACTS, EXPEDITION_ENCOUNTERS, LOCATION_ENCOUNTER_DECKS, OTHER_WORLD_ENCOUNTERS
from ..engine import (
    GameCtx,
    apply_doom_delta,
    apply_health_delta,
    apply_sanity_delta,
    close_gate,
    discard_condition,
    emit,
    gain_artifact,
    gain_asset,
    gain_clue,
    gain_condition,
    gain_spell,
    improve_skill,
    note,
    perform_skill_test,
)
from ..events import (
    ClueSpent,
    ExpeditionContactResolved,
    LeadTokenPassed,
    LocationContactResolved,
    MysteryContactResolved,
    MysteryProgressed,
    OtherWorldContactStarted,
    PhaseEntered,
    RumorContactResolved,
    SearchContactResolved,
)
from ..model import SKILL_RU
from ..rules.combat import run_monster_combat
from ..rules.spells import available_contact_spells, cast_clairvoyance, cast_mists_of_rlyeh


def run_encounter_phase(ctx: GameCtx, *, emit_phase: bool = True):
    ctx.state.phase = "encounter"
    ctx.state.encounter_done = False
    ctx.state.ignored_monsters_this_encounter = False
    ctx.state.combat_cleared_bonus_contact = False
    if emit_phase:
        yield from emit(ctx, PhaseEntered("encounter"))

    inv = ctx.inv
    st = ctx.state
    loc_id = inv.location
    loc = ctx.catalog.locations[loc_id]

    # 1. Monsters & Contact-Phase spells (Mists of R'lyeh, Clairvoyance)
    monsters_here = [m for m in st.monsters if m.location == loc_id]
    if monsters_here:
        has_ignore = any(
            ctx.artifact_def(a).ignore_monsters for a in inv.artifacts if a in ctx.catalog.artifacts
        )
        if has_ignore:
            st.ignored_monsters_this_encounter = True
        else:
            mists_spells = [s for s in available_contact_spells(ctx, monsters_present=True) if s in ("spell09", "spell10")]
            if mists_spells:
                m_sid = mists_spells[0]
                sname = ctx.spell_def(m_sid).name_ru
                want_mists = yield AskYesNo(
                    prompt_ru=f"В локации {loc.name_ru} есть монстры ({len(monsters_here)}). Разыграть «{sname}» ({m_sid}, Наблюдение), чтобы пройти контакт мимо них?",
                    yes_label_ru=f"Разыграть «{sname}»",
                    no_label_ru="Сразиться с монстрами",
                    kind="cast_mists",
                )
                if want_mists:
                    passed = yield from cast_mists_of_rlyeh(ctx, m_sid)
                    if passed:
                        yield from note(ctx, f"«{sname}» скрыли сыщика от монстров — можно выбрать обычный контакт.")
                    else:
                        yield from note(ctx, f"«{sname}» не сработали — придётся сразиться с монстрами.")

        if not st.ignored_monsters_this_encounter:
            for m in list(monsters_here):
                if st.status != "ongoing":
                    return
                won = yield from run_monster_combat(ctx, m)
                if won:
                    st.combat_cleared_bonus_contact = True
                else:
                    # Monster survived -> encounter ends without normal contact
                    return

    if st.status != "ongoing":
        return

    # 2. Choose one contact
    while not st.encounter_done and st.status == "ongoing":
        choice = yield _build_contact_choice(ctx)
        if choice.startswith("CAST_CONTACT_SPELL:"):
            sid = choice.split(":", 1)[1]
            if sid in ("spell01", "spell02"):
                passed, target_loc = yield from cast_clairvoyance(ctx, sid)
                if passed and target_loc:
                    yield from _resolve_search_contact_at_location(ctx, target_loc)
                    st.encounter_done = True
                continue
            elif sid in ("spell09", "spell10"):
                passed = yield from cast_mists_of_rlyeh(ctx, sid)
                if passed:
                    continue
        elif choice == "CONTACT_LOCATION":
            yield from _resolve_location_contact(ctx)
            st.encounter_done = True
        elif choice == "CONTACT_RESEARCH_CLUE":
            yield from _resolve_search_contact(ctx)
            st.encounter_done = True
        elif choice == "CONTACT_OTHER_WORLD_GATE":
            is_mu = st.rumor is not None and st.rumor.contact_kind == "mu_portal" and st.rumor.location == loc_id
            yield from _resolve_other_world_contact(ctx, is_mu_portal=is_mu)
            st.encounter_done = True
        elif choice == "CONTACT_EXPEDITION":
            yield from _resolve_expedition_contact(ctx)
            _advance_expedition(ctx)
            st.encounter_done = True
        elif choice == "CONTACT_MYSTERY":
            yield from _resolve_mystery_contact(ctx)
            st.encounter_done = True
        elif choice == "CONTACT_RUMOR":
            yield from _resolve_rumor_contact(ctx)
            st.encounter_done = True
        else:
            st.encounter_done = True

    # In cooperative play (2+ investigators), Lead Investigator may keep or pass the Lead token at the end of Encounter Phase
    if len(st.investigators) > 1 and st.status == "ongoing" and st.active_investigator_index == st.lead_index:
        others = [(idx, i) for idx, i in enumerate(st.investigators) if idx != st.lead_index]
        if others:
            opts = [ChoiceOption("KEEP", f"Оставить жетон ведущего у {st.lead_investigator.name_ru}")] + [
                ChoiceOption(str(idx), f"Передать жетон ведущего: {other.name_ru}") for idx, other in others
            ]
            picked = yield AskChoice(
                prompt_ru=f"Конец фазы контактов: оставьте жетон ведущего у {st.lead_investigator.name_ru} или передайте другому сыщику.",
                options=tuple(opts),
                kind="pass_lead_token",
            )
            if picked != "KEEP" and picked.isdigit():
                new_lead = int(picked) % len(st.investigators)
                old_lead_name = st.lead_investigator.name_ru
                st.lead_index = new_lead
                yield from emit(ctx, LeadTokenPassed(from_investigator=old_lead_name, to_investigator=st.lead_investigator.name_ru))


def _build_contact_choice(ctx: GameCtx) -> AskChoice:
    st = ctx.state
    inv = ctx.inv
    loc_id = inv.location
    loc = ctx.catalog.locations[loc_id]
    opts: list[ChoiceOption] = [
        ChoiceOption("CONTACT_LOCATION", f"Контакт в локации ({loc.name_ru}, {loc.space})"),
    ]

    if any(c.location == loc_id for c in st.clues_on_board):
        opts.append(ChoiceOption("CONTACT_RESEARCH_CLUE", "Исследовать улику (поисковый контакт)"))

    has_gate = any(g.location == loc_id for g in st.gates)
    has_mu_rumor = st.rumor is not None and st.rumor.contact_kind == "mu_portal" and st.rumor.location == loc_id
    if has_gate:
        opts.append(ChoiceOption("CONTACT_OTHER_WORLD_GATE", "Войти во врата (контакт в Ином мире)"))
    elif has_mu_rumor:
        opts.append(ChoiceOption("CONTACT_OTHER_WORLD_GATE", f"Войти в древний портал Му — контакт слуха «{st.rumor.name_ru}» (без открытых врат!)"))

    if loc_id == st.expedition_location:
        opts.append(ChoiceOption("CONTACT_EXPEDITION", f"Экспедиционный контакт ({loc.name_ru})"))

    m = st.active_mystery
    if m and not m.solved:
        if (m.kind in ("tunguska_elder", "true_name")) and loc_id == m.token_location:
            opts.append(ChoiceOption("CONTACT_MYSTERY", f"Контакт тайны «{m.title_ru}»"))

    if st.rumor and st.rumor.contact_kind != "mu_portal" and st.rumor.location == loc_id:
        r = st.rumor
        if r.contact_kind == "observation_spend_clues" or r.id == "blue_myth_01":
            need_c = max(1, r.clues_needed)
            opts.append(ChoiceOption(
                "CONTACT_RUMOR",
                f"Контакт слуха «{r.name_ru}» (Наблюдение -> потратить {need_c} ул., чтобы снять слух)",
            ))
        elif r.contact_kind == "spend_clues":
            opts.append(ChoiceOption(
                "CONTACT_RUMOR",
                f"Контакт слуха «{r.name_ru}» (потратить 1 улику -> -1 жетон Древних слуха, осталось {r.tokens})",
            ))
        else:
            opts.append(ChoiceOption("CONTACT_RUMOR", f"Контакт слуха «{r.name_ru}» ({r.id})"))

    for sid in available_contact_spells(ctx, monsters_present=False):
        sdef = ctx.spell_def(sid)
        opts.append(ChoiceOption(f"CAST_CONTACT_SPELL:{sid}", f"Разыграть заклинание «{sdef.name_ru}» ({sid}) — {sdef.description_ru}"))

    return AskChoice(
        prompt_ru=f"Фаза контактов ({loc.name_ru}): выберите контакт.",
        options=tuple(opts),
        kind="contact",
    )


def _apply_fail_effect(ctx: GameCtx, effect: str, reason: str):
    if effect == "sanity_1":
        yield from apply_sanity_delta(ctx, -1, reason)
    elif effect == "sanity_2":
        yield from apply_sanity_delta(ctx, -2, reason)
    elif effect == "sanity_3_or_clue":
        if ctx.inv.clues:
            want = yield AskYesNo(
                prompt_ru=f"{reason}: потеря 3 рассудка или потратить 1 улику, чтобы избежать потери?",
                yes_label_ru=f"Потратить 1 улику ({ctx.inv.clues[-1]})",
                no_label_ru="Потерять 3 рассудка",
                kind="mitigate_sanity_clue",
            )
            if want and ctx.inv.clues:
                cid = ctx.inv.clues.pop()
                yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"защита рассудка ({reason})"))
                yield from note(ctx, f"Потрачена 1 улика ({cid}) — потеря рассудка предотвращена ({reason}).")
                return
            yield from note(ctx, f"Решено не тратить улику — потеряно 3 рассудка ({reason}).")
        else:
            yield from note(ctx, f"Нет улик для защиты — предстоит потеря 3 рассудка ({reason}).")
        yield from apply_sanity_delta(ctx, -3, reason)
    elif effect == "hp_1":
        yield from apply_health_delta(ctx, -1, reason)
    elif effect == "hp_san_1":
        yield from apply_health_delta(ctx, -1, reason)
        if ctx.state.status == "ongoing":
            yield from apply_sanity_delta(ctx, -1, reason)
    elif effect.startswith("cond:"):
        cond_id = effect.split(":", 1)[1]
        yield from gain_condition(ctx, cond_id, reason)
        if ctx.state.status == "ongoing":
            yield from apply_sanity_delta(ctx, -1, f"{reason} (потрясение)")
    else:
        yield from apply_sanity_delta(ctx, -1, reason)


def _resolve_location_contact(ctx: GameCtx):
    st = ctx.state
    loc_id = ctx.inv.location
    loc = ctx.catalog.locations[loc_id]
    sig = CITY_SIGNATURE_CONTACTS.get(loc_id)
    if sig is not None and ctx.rng.random() < 0.55:
        enc = sig
    else:
        deck = LOCATION_ENCOUNTER_DECKS[loc.space]
        enc = deck[ctx.rng.randrange(len(deck))]
    res = yield from perform_skill_test(ctx, enc.skill, enc.mod, purpose=f"Контакт в локации: {enc.label_ru}", context_tag="location_contact")
    if res.passed:
        reward = enc.pass_reward
        if reward == "clue":
            yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
            summary = f"{enc.label_ru} — успех, получена 1 улика."
        elif reward == "clue_or_spell":
            want_spell = yield AskChoice(
                prompt_ru=f"{enc.label_ru}: успех! Выберите награду.",
                options=(
                    ChoiceOption("clue", "Получить 1 улику"),
                    ChoiceOption("spell", "Изучить случайное заклинание"),
                ),
                kind="clue_or_spell",
            )
            if want_spell == "spell":
                yield from gain_spell(ctx, None, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех, изучено новое заклинание."
            else:
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех, получена 1 улика."
        elif reward == "improve_skill_clue":
            cands = ["lore", "will", "observation", "strength", "influence"]
            improvable = [sk for sk in cands if ctx.inv.skill_bonuses.get(sk, 0) < 1]
            improvable.sort(key=lambda sk: (ctx.inv.skill_bonuses.get(sk, 0), -ctx.inv.skills.get(sk, 1)))
            if improvable:
                target_sk = improvable[0]
                yield from improve_skill(ctx, target_sk, 1, f"контакт в локации {loc.name_ru}")
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех: навык {SKILL_RU[target_sk]} улучшен (+1) и получена 1 улика."
            else:
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                yield from apply_health_delta(ctx, 1, f"контакт в локации ({loc.name_ru})")
                summary = f"{enc.label_ru} — успех: все навыки на максимуме, получена 1 улика и +1 здоровье."
        elif reward == "heal_clue":
            yield from apply_health_delta(ctx, 1, f"контакт в локации ({loc.name_ru})")
            yield from apply_sanity_delta(ctx, 1, f"контакт в локации ({loc.name_ru})")
            yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
            summary = f"{enc.label_ru} — успех: +1 здоровье, +1 рассудок и 1 улика."
        elif reward == "reduce_doom_clue":
            if st.doom > 0:
                yield from apply_doom_delta(ctx, -1, f"древнее святилище ({loc.name_ru})")
            yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
            summary = f"{enc.label_ru} — успех: безысходность -1 и 1 улика."
        elif reward == "sea_clue_or_gate":
            if any(g.location == loc_id for g in st.gates) and not (st.rumor and st.rumor.gate_close_forbidden):
                closed = yield from close_gate(ctx, loc_id)
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех: {'врата закрыты, ' if closed else ''}получена 1 улика."
            else:
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех, получена 1 улика."
        elif reward == "bless":
            if "cursed" in ctx.inv.conditions:
                yield from discard_condition(ctx, "cursed", f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех: Проклятие снято."
            elif "bless" not in ctx.inv.conditions:
                yield from gain_condition(ctx, "bless", f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех: получено Благословение."
            else:
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех: получена 1 улика."
        elif reward == "asset":
            candidates = [a for a in st.reserve_assets if a not in ctx.inv.assets]
            if not candidates:
                candidates = [a for a in ctx.catalog.assets if a not in ctx.inv.assets and a not in st.reserve_assets]
            if candidates:
                aid = candidates[0]
                if aid in st.reserve_assets:
                    st.reserve_assets.remove(aid)
                    if st.asset_deck:
                        st.reserve_assets.append(st.asset_deck.pop(0))
                yield from gain_asset(ctx, aid, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех, получен актив {ctx.asset_def(aid).name_ru}."
            else:
                yield from gain_clue(ctx, f"контакт в локации {loc.name_ru}")
                summary = f"{enc.label_ru} — успех, получена 1 улика."
        else:
            yield from gain_artifact(ctx, None, f"контакт в локации {loc.name_ru}")
            summary = f"{enc.label_ru} — успех, получен артефакт."
    else:
        yield from _apply_fail_effect(ctx, enc.fail_effect, f"провал контакта в локации ({loc.name_ru})")
        summary = f"{enc.label_ru} — провал."
    yield from emit(ctx, LocationContactResolved(location=loc_id, space=loc.space, passed=res.passed, summary=summary))


def _resolve_search_contact(ctx: GameCtx):
    yield from _resolve_search_contact_at_location(ctx, ctx.inv.location)


def _resolve_search_contact_at_location(ctx: GameCtx, loc_id: str):
    st = ctx.state
    loc = ctx.catalog.locations[loc_id]
    clue_obj = next((c for c in st.clues_on_board if c.location == loc_id), None)
    if not clue_obj:
        return
    skill = "observation" if loc.space != "wild" else "lore"
    res = yield from perform_skill_test(ctx, skill, -1, purpose=f"Поисковый контакт ({loc.name_ru})", context_tag="search_contact")
    if res.passed:
        st.clues_on_board.remove(clue_obj)
        yield from gain_clue(ctx, f"поисковый контакт ({loc.name_ru})", clue_id=clue_obj.clue_id)
        yield from gain_clue(ctx, f"банк улик ({loc.name_ru})")
        extra = ""
        if res.successes >= 2:
            yield from gain_artifact(ctx, None, f"поисковый контакт ({loc.name_ru})")
            extra = " + артефакт за 2+ успеха"
        summary = f"успех, взята улика {clue_obj.clue_id} и ещё 1 улика из банка{extra}."
    else:
        summary = "провал, улика осталась на поле."
    yield from emit(ctx, SearchContactResolved(location=loc_id, passed=res.passed, summary=summary))


def _resolve_other_world_contact(ctx: GameCtx, *, is_mu_portal: bool):
    st = ctx.state
    loc_id = ctx.inv.location
    yield from emit(ctx, OtherWorldContactStarted(location=loc_id, is_mu_portal=is_mu_portal))

    if is_mu_portal:
        res = yield from perform_skill_test(
            ctx,
            "lore" if ctx.rng.random() < 0.5 else "will",
            -1,
            purpose="Контакт в Ином мире (портал Му)",
            context_tag="other_world_contact",
            other_world=True,
        )
        if res.passed:
            closed = yield from close_gate(ctx, loc_id, is_mu_portal=True)
            summary = "проверка пройдена — слух снят через портал Му!" if closed else "проверка пройдена, но закрыть врата не удалось."
        else:
            yield from apply_sanity_delta(ctx, -1, "провал контакта в Ином мире (портал Му)")
            summary = "проверка провалена — потеряно 1 рассудок."
        if st.rumor is not None and st.rumor.id == "blue_myth_05":
            yield from emit(ctx, RumorContactResolved(rumor_id="blue_myth_05", solved=(st.rumor is None), summary=summary))
        return

    # Authentic two-stage Other World encounter (ow01..ow08):
    # Stage 1 success CLOSES the gate (faithful to printed EH cards); Stage 2 grants bonus!
    enc = OTHER_WORLD_ENCOUNTERS[ctx.rng.randrange(len(OTHER_WORLD_ENCOUNTERS))]
    res1 = yield from perform_skill_test(
        ctx,
        enc.skill1,
        enc.mod1,
        purpose=f"Иной мир: {enc.id.upper()}",
        context_tag="other_world_contact",
        other_world=True,
    )
    if not res1.passed:
        yield from _apply_fail_effect(ctx, enc.fail1_effect, f"Иной мир {enc.id}")
        yield from note(ctx, f"Контакт в Ином мире ({enc.id}): провал проверки, врата остались открыты.")
        return

    closed = yield from close_gate(ctx, loc_id, is_mu_portal=False)
    if not closed:
        yield from note(ctx, f"Контакт в Ином мире ({enc.id}): врата закрыть не удалось.")
        return
    yield from gain_clue(ctx, f"контакт в Ином мире ({ctx.loc_name(loc_id)})")
    yield from note(ctx, f"{enc.pass1_text_ru} Врата закрыты!")

    # Optional second check for bonus reward (extra clue / spell / artifact / sanity)
    if ctx.state.status == "ongoing":
        res2 = yield from perform_skill_test(
            ctx,
            enc.skill2,
            enc.mod2,
            purpose=f"Иной мир (бонус {enc.id.upper()})",
            context_tag="other_world_contact",
            other_world=True,
        )
        if res2.passed:
            if enc.pass2_bonus == "two_clues":
                yield from gain_clue(ctx, f"Иной мир {enc.id} (бонус)")
                yield from note(ctx, f"Бонус Иного мира ({enc.id}): успех — получена дополнительная улика.")
            elif enc.pass2_bonus == "spell":
                yield from gain_spell(ctx, None, f"Иной мир {enc.id}")
                yield from note(ctx, f"Бонус Иного мира ({enc.id}): успех — изучено новое заклинание.")
            elif enc.pass2_bonus == "artifact":
                yield from gain_artifact(ctx, None, f"Иной мир {enc.id}")
                yield from note(ctx, f"Бонус Иного мира ({enc.id}): успех — получен артефакт.")
            else:
                yield from apply_sanity_delta(ctx, 1, f"Иной мир {enc.id} (бонус)")
        else:
            yield from note(ctx, f"Бонус Иного мира ({enc.id}): проверка провалена.")
            yield from _apply_fail_effect(ctx, enc.fail2_effect, f"Иной мир {enc.id} (бонус)")


def _resolve_expedition_contact(ctx: GameCtx):
    st = ctx.state
    loc_id = ctx.inv.location
    exp_def = EXPEDITION_ENCOUNTERS.get(loc_id, ("lore", 0, f"Экспедиция ({ctx.loc_name(loc_id)})", "hp_1"))
    skill, mod, label_ru, fail_eff = exp_def
    res = yield from perform_skill_test(ctx, skill, mod, purpose=label_ru, context_tag="expedition")
    if res.passed:
        yield from gain_clue(ctx, f"экспедиция {ctx.loc_name(loc_id)}")
        yield from gain_artifact(ctx, None, f"экспедиция {ctx.loc_name(loc_id)}")
        if res.successes >= 2:
            yield from gain_spell(ctx, None, f"экспедиция {ctx.loc_name(loc_id)}")
        summary = "экспедиция успешна: получены улика и артефакт" + (" и заклинание!" if res.successes >= 2 else ".")
    else:
        yield from _apply_fail_effect(ctx, fail_eff, f"провал экспедиции ({ctx.loc_name(loc_id)})")
        summary = "экспедиция провалена."
    yield from emit(ctx, ExpeditionContactResolved(location=loc_id, passed=res.passed, summary=summary))


def _advance_expedition(ctx: GameCtx) -> None:
    cur = ctx.state.expedition_location
    if cur in EXPEDITION_LOCATIONS:
        idx = EXPEDITION_LOCATIONS.index(cur)
        ctx.state.expedition_location = EXPEDITION_LOCATIONS[(idx + 1) % len(EXPEDITION_LOCATIONS)]


def _resolve_mystery_contact(ctx: GameCtx):
    m = ctx.state.active_mystery
    if not m or m.solved:
        return
    loc_id = ctx.inv.location
    needed_clues = max(1, m.tokens_needed - (1 if "artifact04" in ctx.inv.artifacts else 0))
    if m.kind == "tunguska_elder" and loc_id == m.token_location:
        test_skill = m.special if m.special in ("observation", "will", "lore") else "observation"
        res = yield from perform_skill_test(ctx, test_skill, 0, purpose=f"Тайна «{m.title_ru}»", context_tag="mystery_contact")
        if res.passed and len(ctx.inv.clues) >= needed_clues:
            want = yield AskYesNo(
                prompt_ru=f"Тайна «{m.title_ru}»: проверка пройдена! Потрать {needed_clues} ул., чтобы положить жетон Древних на тайну?",
                yes_label_ru=f"Потратить {needed_clues} ул. и положить жетон Древних",
                no_label_ru="Не тратить улики",
                kind="myst01_contact",
            )
            if want:
                spent_s = "1 улика" if needed_clues == 1 else f"{needed_clues} ул."
                for _ in range(needed_clues):
                    cid = ctx.inv.clues.pop()
                    yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"тайна «{m.title_ru}»"))
                m.elder_tokens += 1
                from ..events import MysteryTokenPlaced
                yield from emit(ctx, MysteryTokenPlaced(mystery_id=m.id, location=m.token_location))
                yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.elder_tokens, needed=m.tokens_needed))
                yield from emit(ctx, MysteryContactResolved(mystery_id=m.id, summary=f"потрачено: {spent_s}, на тайну положен жетон Древних!"))
                return
        summary = f"проверка пройдена (или недостаточно улик — нужно {needed_clues})." if res.passed else "проверка провалена."
        yield from emit(ctx, MysteryContactResolved(mystery_id=m.id, summary=summary))
    elif m.kind == "true_name" and loc_id == m.token_location:
        if len(ctx.inv.clues) >= needed_clues:
            want = yield AskYesNo(
                prompt_ru=f"Тайна «{m.title_ru}»: в локации {ctx.loc_name(loc_id)} найден след! Потрать {needed_clues} ул., чтобы положить жетон Древних на тайну?",
                yes_label_ru=f"Потратить {needed_clues} ул. и положить жетон Древних",
                no_label_ru="Не тратить улики",
                kind="myst04_contact",
            )
            if want:
                spent_s = "1 улика" if needed_clues == 1 else f"{needed_clues} ул."
                for _ in range(needed_clues):
                    cid = ctx.inv.clues.pop()
                    yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"тайна «{m.title_ru}»"))
                m.elder_tokens += 1
                from ..events import MysteryTokenPlaced
                yield from emit(ctx, MysteryTokenPlaced(mystery_id=m.id, location=m.token_location))
                yield from emit(ctx, MysteryProgressed(mystery_id=m.id, title_ru=m.title_ru, current=m.elder_tokens, needed=m.tokens_needed))
                yield from emit(ctx, MysteryContactResolved(mystery_id=m.id, summary=f"потрачено: {spent_s}, на тайну положен жетон Древних!"))
                return
        yield from emit(ctx, MysteryContactResolved(mystery_id=m.id, summary=f"для жетона Древних нужно {needed_clues} ул."))


def _resolve_rumor_contact(ctx: GameCtx):
    r = ctx.state.rumor
    if not r:
        return
    if r.contact_kind == "observation_spend_clues" or r.id == "blue_myth_01":
        need_c = max(1, r.clues_needed)
        res = yield from perform_skill_test(ctx, "observation", 0, purpose=f"Контакт слуха «{r.name_ru}» (Наблюдение)", context_tag="rumor_contact")
        if res.passed:
            if len(ctx.inv.clues) >= need_c:
                want = yield AskYesNo(
                    prompt_ru=f"Слух «{r.name_ru}»: проверка Наблюдения пройдена! Потрать {need_c} ул., чтобы прекратить слух" + (" и снова разрешить закрывать врата?" if r.gate_close_forbidden else "?"),
                    yes_label_ru=f"Потратить {need_c} ул. и прекратить слух «{r.name_ru}»",
                    no_label_ru="Не тратить улики",
                    kind="rumor_spend_clue",
                )
                if want and len(ctx.inv.clues) >= need_c:
                    for _ in range(need_c):
                        cid = ctx.inv.clues.pop()
                        yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"закрытие слуха «{r.name_ru}»"))
                    rname = r.name_ru
                    rid = r.id
                    was_ban = r.gate_close_forbidden
                    ctx.state.rumor = None
                    extra = " Врата снова можно закрывать!" if was_ban else ""
                    yield from emit(ctx, RumorContactResolved(rumor_id=rid, solved=True, summary=f"слух «{rname}» прекращён!{extra}"))
                    return
                yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary="улики не потрачены, слух остаётся активен."))
                return
            else:
                yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary=f"проверка пройдена, но нужно улик: {need_c} (сейчас {len(ctx.inv.clues)})."))
                return
        else:
            yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary=f"проверка Наблюдения провалена, слух остаётся активен (жетонов: {r.tokens})."))
            return

    if r.contact_kind == "spend_clues":
        if not ctx.inv.clues:
            yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary="нет улик, чтобы ослабить слух."))
            return
        want = yield AskYesNo(
            prompt_ru=f"Слух «{r.name_ru}»: потратить 1 улику ({ctx.inv.clues[-1]}), чтобы убрать 1 жетон Древних со слуха?",
            yes_label_ru="Потратить 1 улику (-1 жетон Древних слуха)",
            no_label_ru="Не тратить улику",
            kind="rumor_spend_clue",
        )
        if want and ctx.inv.clues:
            cid = ctx.inv.clues.pop()
            yield from emit(ctx, ClueSpent(clue_id=cid, purpose=f"слух «{r.name_ru}»"))
            if r.tokens > 0:
                r.tokens -= 1
            if r.tokens <= 0:
                ctx.state.rumor = None
                yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=True, summary="слух прекращён!"))
                return
            yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary=f"потрачена улика, осталось жетонов Древних: {r.tokens}."))
            return
        yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary="улика не потрачена."))
        return

    res = yield from perform_skill_test(ctx, "will", 0, purpose=f"Контакт слуха «{r.name_ru}»", context_tag="rumor_contact")
    if res.passed and r.tokens > 0:
        r.tokens -= 1
        if r.tokens <= 0:
            ctx.state.rumor = None
            yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=True, summary="слух прекращён!"))
            return
    yield from emit(ctx, RumorContactResolved(rumor_id=r.id, solved=False, summary=f"проверка {'пройдена' if res.passed else 'провалена'}, осталось жетонов Древних: {r.tokens}."))
