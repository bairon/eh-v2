from __future__ import annotations

from ..choices import AskChoice, AskYesNo, ChoiceOption
from ..engine import (
    GameCtx,
    apply_health_delta,
    apply_sanity_delta,
    damage_monster,
    discard_asset,
    emit,
    gain_asset,
    gain_clue,
    improve_skill,
    note,
    perform_skill_test,
)
from ..events import ClueSpent, SpellCast, SpellFlipped, SpellDiscarded
from ..model import SKILL_RU


def spell_name_ru(ctx: GameCtx, spell_id: str) -> str:
    sdef = ctx.catalog.spells.get(spell_id)
    return sdef.name_ru if sdef else spell_id


def _discard_spell(ctx: GameCtx, spell_id: str, reason: str):
    if spell_id in ctx.inv.spells:
        ctx.inv.spells.remove(spell_id)
        yield from emit(ctx, SpellDiscarded(spell_id=spell_id, name_ru=spell_name_ru(ctx, spell_id), reason=reason))


def flip_spell_card(ctx: GameCtx, spell_id: str, successes: int):
    """Card-faithful flip & back-side resolution for Eldritch Horror double-sided spells."""
    name = spell_name_ru(ctx, spell_id)
    ctx.inv.flipped_spells.append(spell_id)
    yield from emit(ctx, SpellFlipped(spell_id=spell_id, name_ru=name, flipped_now=True))

    if spell_id == "spell09":  # Туманы Р'льеха #2: 1+ -> -1 sanity, 0 -> -1 hp & -1 sanity
        if successes >= 1:
            yield from apply_sanity_delta(ctx, -1, "оборот «Туманы Р'льеха» (1+)")
        else:
            yield from apply_health_delta(ctx, -1, "оборот «Туманы Р'льеха» (0)")
            if ctx.state.status == "ongoing":
                yield from apply_sanity_delta(ctx, -1, "оборот «Туманы Р'льеха» (0)")
    elif spell_id == "spell10":  # Туманы Р'льеха #1: 2+ -> none, 0-1 -> -1 hp & -1 sanity
        if successes <= 1:
            yield from apply_health_delta(ctx, -1, "оборот «Туманы Р'льеха» (0-1)")
            if ctx.state.status == "ongoing":
                yield from apply_sanity_delta(ctx, -1, "оборот «Туманы Р'льеха» (0-1)")
    elif spell_id == "spell01":  # Ясновидение #1: 0 -> -1 sanity, 1+ -> none
        if successes == 0:
            yield from apply_sanity_delta(ctx, -1, "оборот «Ясновидение» (0)")
    elif spell_id == "spell02":  # Ясновидение #2: 0 -> discard 1 clue or -1 sanity, 1-2 -> -1 sanity, 3+ -> +1 clue
        if successes == 0:
            if ctx.inv.clues:
                cid = ctx.inv.clues.pop()
                yield from emit(ctx, ClueSpent(clue_id=cid, purpose="оборот «Ясновидение» (0)"))
            else:
                yield from apply_sanity_delta(ctx, -1, "оборот «Ясновидение» (0)")
        elif successes <= 2:
            yield from apply_sanity_delta(ctx, -1, "оборот «Ясновидение» (1-2)")
        else:
            yield from gain_clue(ctx, "оборот «Ясновидение» (3+)")
    elif spell_id == "spell03":  # Лишение силы #1: 0-1 -> сброс или -2 рассудка; 2+ -> -1 рассудок (+5 Силы)
        if successes <= 1:
            if ctx.inv.sanity > 2 and ctx.inv.hp >= 2:
                want_drop = yield AskYesNo(
                    prompt_ru="Оборот «Лишение силы» (0-1): сбросить заклинание, чтобы не терять 2 рассудка?",
                    yes_label_ru="Сбросить заклинание",
                    no_label_ru="Потерять 2 рассудка",
                    kind="spell_discard_or_sanity",
                )
                if want_drop:
                    yield from _discard_spell(ctx, spell_id, "оборот «Лишение силы» (0-1)")
                else:
                    yield from apply_sanity_delta(ctx, -2, "оборот «Лишение силы» (0-1)")
            else:
                yield from apply_sanity_delta(ctx, -2, "оборот «Лишение силы» (0-1)")
        else:
            yield from apply_sanity_delta(ctx, -1, "оборот «Лишение силы» (2+)")
            ctx.inv.combat_spell_bonus = 5
    elif spell_id == "spell04":  # Лишение силы #2: 0 -> сброс или -2 рассудка, 1 -> -1 рассудок, 2+ -> без потерь
        if successes == 0:
            yield from apply_sanity_delta(ctx, -2, "оборот «Лишение силы» (0)")
        elif successes == 1:
            yield from apply_sanity_delta(ctx, -1, "оборот «Лишение силы» (1)")
    elif spell_id == "spell05":  # Иссушение #1: 0-1 -> -2 рассудка или сброс
        if successes <= 1:
            yield from apply_sanity_delta(ctx, -2, "оборот «Иссушение» (0-1)")
    elif spell_id == "spell06":  # Иссушение #2: 0 -> -2 hp, 1 -> -1 sanity, 2+ -> none
        if successes == 0:
            yield from apply_health_delta(ctx, -2, "оборот «Иссушение» (0)")
        elif successes == 1:
            yield from apply_sanity_delta(ctx, -1, "оборот «Иссушение» (1)")
    elif spell_id == "spell07":  # Сотворение #1: 0 -> сброс или потерять 1 вещь; 1 -> -1 рассудок
        if successes == 0:
            items = [a for a in ctx.inv.assets if ctx.catalog.assets[a].classification.startswith("item")]
            if items:
                yield from discard_asset(ctx, items[0], "оборот «Сотворение» (0)")
            else:
                yield from _discard_spell(ctx, spell_id, "оборот «Сотворение» (0)")
        elif successes == 1:
            yield from apply_sanity_delta(ctx, -1, "оборот «Сотворение» (1)")
    elif spell_id == "spell08":  # Сотворение #2: 0-1 -> -1 рассудок
        if successes <= 1:
            yield from apply_sanity_delta(ctx, -1, "оборот «Сотворение» (0-1)")
    elif spell_id in ("spell11", "spell12"):  # Вселить отвагу: 0 -> -1 рассудок, 1+ -> -1 здоровье
        if successes == 0:
            yield from apply_sanity_delta(ctx, -1, f"оборот «{name}» (0)")
        else:
            yield from apply_health_delta(ctx, -1, f"оборот «{name}» (1+)")

    # Flip back face-up so the spell remains reusable per Eldritch Horror rules
    if spell_id in ctx.inv.flipped_spells:
        ctx.inv.flipped_spells.remove(spell_id)
        yield from emit(ctx, SpellFlipped(spell_id=spell_id, name_ru=name, flipped_now=False))


def cast_action_spell(ctx: GameCtx, spell_id: str):
    """Cast an action-phase spell (Иссушение spell05/06, Сотворение spell07/08)."""
    if spell_id not in ctx.inv.spells or spell_id not in ctx.catalog.spells:
        yield from note(ctx, f"Заклинание {spell_id} отсутствует в руке.")
        return False
    sdef = ctx.spell_def(spell_id)
    if sdef.phase != "action":
        yield from note(ctx, f"Заклинание «{sdef.name_ru}» нельзя разыграть в фазе действий.")
        return False
    if spell_id in ctx.inv.spell_uses_this_round:
        yield from note(ctx, f"Заклинание «{sdef.name_ru}» уже разыгрывалось в этом раунде.")
        return False

    ctx.inv.spell_uses_this_round.add(spell_id)
    res = yield from perform_skill_test(
        ctx,
        sdef.skill,
        sdef.skill_mod,
        purpose=f"Заклинание «{sdef.name_ru}»",
        context_tag="spell_cast",
    )
    summary = ""
    if res.passed:
        if spell_id in ("spell05", "spell06"):  # Иссушение: 2 (или 3 при 3+) урона монстру в локации
            mons_here = [m for m in ctx.state.monsters if m.location == ctx.inv.location]
            if not mons_here:
                summary = "проверка пройдена, но в локации нет монстров."
            else:
                if len(mons_here) == 1:
                    target = mons_here[0]
                else:
                    picked = yield AskChoice(
                        prompt_ru=f"«{sdef.name_ru}»: выберите монстра в локации для урона.",
                        options=tuple(
                            ChoiceOption(m.instance_id, f"{ctx.monster_def(m.monster_id).name_ru} (стойкость {m.toughness_left})")
                            for m in mons_here
                        ),
                        kind="spell_fireball_target",
                    )
                    target = next((m for m in mons_here if m.instance_id == picked), mons_here[0])
                dmg = 3 if res.successes >= 3 else 2
                mname = ctx.monster_def(target.monster_id).name_ru
                yield from damage_monster(ctx, target.instance_id, dmg)
                summary = f"монстр {mname} получил {dmg} урона."
        elif spell_id in ("spell07", "spell08"):  # Сотворение: взять из резерва вещь/безделушку ценой <= успехов
            budget = res.successes
            if ctx.inv.has_asset("asset03"):
                budget += sum(1 for r in res.rolls if r == 6)
            eligible = [
                aid for aid in ctx.state.reserve_assets
                if aid in ctx.catalog.assets
                and ctx.catalog.assets[aid].classification in ("item", "item-tome", "item-weapon", "item-weapon-magical", "item-magical", "trinket", "trinket-weapon")
                and ctx.catalog.assets[aid].cost <= budget
                and aid not in ctx.inv.assets
            ]
            if eligible:
                if len(eligible) == 1:
                    picked_a = eligible[0]
                else:
                    opts = [ChoiceOption("SKIP", "Ничего не брать")] + [
                        ChoiceOption(aid, f"{ctx.asset_def(aid).name_ru} (цена {ctx.asset_def(aid).cost})") for aid in eligible
                    ]
                    picked_a = yield AskChoice(
                        prompt_ru=f"«{sdef.name_ru}»: успехов {budget}. Выберите актив из резерва.",
                        options=tuple(opts),
                        kind="conjuration_asset",
                    )
                if picked_a in eligible:
                    ctx.state.reserve_assets.remove(picked_a)
                    if ctx.state.asset_deck:
                        ctx.state.reserve_assets.append(ctx.state.asset_deck.pop(0))
                    yield from gain_asset(ctx, picked_a, f"заклинание «{sdef.name_ru}»")
                    summary = f"сотворён актив {ctx.asset_def(picked_a).name_ru} (цена {ctx.asset_def(picked_a).cost})."
                else:
                    summary = "актив не выбран."
            else:
                # Fallback: improve lowest skill (allows progression even when reserve is expensive)
                cands = ["lore", "will", "observation", "strength", "influence"]
                cands.sort(key=lambda sk: (ctx.inv.skill_bonuses.get(sk, 0), -ctx.inv.skills.get(sk, 1)))
                best_sk = cands[0]
                if ctx.inv.skill_bonuses.get(best_sk, 0) < 2:
                    yield from improve_skill(ctx, best_sk, 1, f"заклинание «{sdef.name_ru}»")
                    summary = f"подходящих активов в резерве нет — улучшен навык {SKILL_RU[best_sk]}."
                else:
                    yield from gain_clue(ctx, f"заклинание «{sdef.name_ru}»")
                    summary = "подходящих активов в резерве нет — получена 1 улика."
    else:
        summary = "проверка провалена."

    yield from emit(ctx, SpellCast(spell_id=spell_id, name_ru=sdef.name_ru, phase="action", passed=res.passed, summary=summary))
    if ctx.state.status == "ongoing":
        yield from flip_spell_card(ctx, spell_id, res.successes)
    return True


def available_action_spells(ctx: GameCtx) -> list[str]:
    out: list[str] = []
    for sid in ctx.inv.spells:
        sdef = ctx.catalog.spells.get(sid)
        if not sdef or sdef.phase != "action" or sid in ctx.inv.spell_uses_this_round:
            continue
        if sid in ("spell05", "spell06") and not any(m.location == ctx.inv.location for m in ctx.state.monsters):
            continue
        out.append(sid)
    return out


def available_contact_spells(ctx: GameCtx, *, monsters_present: bool) -> list[str]:
    out: list[str] = []
    for sid in ctx.inv.spells:
        sdef = ctx.catalog.spells.get(sid)
        if not sdef or sdef.phase != "contact" or sid in ctx.inv.spell_uses_this_round:
            continue
        if sid in ("spell09", "spell10") and monsters_present and not ctx.state.ignored_monsters_this_encounter:
            out.append(sid)
        elif sid in ("spell01", "spell02") and ctx.state.clues_on_board and not ctx.state.ignored_monsters_this_encounter:
            out.append(sid)
    return out


def available_combat_spells(ctx: GameCtx) -> list[str]:
    out: list[str] = []
    for sid in ctx.inv.spells:
        sdef = ctx.catalog.spells.get(sid)
        if sdef and sdef.phase == "combat" and sid not in ctx.inv.spell_uses_this_round:
            out.append(sid)
    return out


def available_sanity_spells(ctx: GameCtx) -> list[str]:
    out: list[str] = []
    for sid in ctx.inv.spells:
        sdef = ctx.catalog.spells.get(sid)
        if sdef and sdef.phase == "sanity_loss" and sid not in ctx.inv.spell_uses_this_round:
            out.append(sid)
    return out


def cast_wither_combat_spell(ctx: GameCtx, spell_id: str):
    """«Лишение силы» (spell03/spell04): Lore test -> +3 Strength this combat, then flip."""
    sdef = ctx.spell_def(spell_id)
    ctx.inv.spell_uses_this_round.add(spell_id)
    res = yield from perform_skill_test(ctx, sdef.skill, sdef.skill_mod, purpose=f"Заклинание «{sdef.name_ru}»", context_tag="spell_cast")
    if res.passed:
        ctx.inv.combat_spell_bonus += 3
        summary = "+3 кубика Силы в этом боевом контакте!"
    else:
        summary = "провал."
    yield from emit(ctx, SpellCast(spell_id=spell_id, name_ru=sdef.name_ru, phase="combat", passed=res.passed, summary=summary))
    if ctx.state.status == "ongoing":
        yield from flip_spell_card(ctx, spell_id, res.successes)
    return res.passed


def cast_heroic_spirit(ctx: GameCtx, spell_id: str, incoming_loss: int):
    """«Вселить отвагу» (spell11/spell12): Lore test -> prevent up to 2 sanity loss, then flip."""
    sdef = ctx.spell_def(spell_id)
    ctx.inv.spell_uses_this_round.add(spell_id)
    res = yield from perform_skill_test(ctx, sdef.skill, sdef.skill_mod, purpose=f"Заклинание «{sdef.name_ru}»", context_tag="spell_cast")
    prevented = 0
    if res.passed:
        prevented = min(incoming_loss, 2)
        summary = f"предотвращена потеря рассудка: {prevented}."
    else:
        summary = "провал."
    yield from emit(ctx, SpellCast(spell_id=spell_id, name_ru=sdef.name_ru, phase="sanity_loss", passed=res.passed, summary=summary))
    if ctx.state.status == "ongoing":
        yield from flip_spell_card(ctx, spell_id, res.successes)
    return prevented


def cast_mists_of_rlyeh(ctx: GameCtx, spell_id: str):
    sdef = ctx.spell_def(spell_id)
    ctx.inv.spell_uses_this_round.add(spell_id)
    res = yield from perform_skill_test(ctx, sdef.skill, sdef.skill_mod, purpose=f"Заклинание «{sdef.name_ru}»", context_tag="spell_cast")
    if res.passed:
        ctx.state.ignored_monsters_this_encounter = True
        summary = "скрывает от монстров для этого контакта!"
    else:
        summary = "провал."
    yield from emit(ctx, SpellCast(spell_id=spell_id, name_ru=sdef.name_ru, phase="contact", passed=res.passed, summary=summary))
    if ctx.state.status == "ongoing":
        yield from flip_spell_card(ctx, spell_id, res.successes)
    return res.passed


def cast_clairvoyance(ctx: GameCtx, spell_id: str):
    """«Ясновидение» (spell01/spell02): Will test -> pick clue location -> run search contact ignoring monsters."""
    sdef = ctx.spell_def(spell_id)
    ctx.inv.spell_uses_this_round.add(spell_id)
    res = yield from perform_skill_test(ctx, sdef.skill, sdef.skill_mod, purpose=f"Заклинание «{sdef.name_ru}»", context_tag="spell_cast")
    target_loc: str | None = None
    if res.passed and ctx.state.clues_on_board:
        clue_locs = []
        for c in ctx.state.clues_on_board:
            if c.location not in clue_locs:
                clue_locs.append(c.location)
        if len(clue_locs) == 1:
            target_loc = clue_locs[0]
        else:
            picked = yield AskChoice(
                prompt_ru="«Ясновидение»: выберите локацию с уликой для поискового контакта (игнорируя монстров).",
                options=tuple(ChoiceOption(lid, ctx.loc_name(lid)) for lid in clue_locs),
                kind="clairvoyance_location",
            )
            target_loc = picked if picked in clue_locs else clue_locs[0]
        summary = f"выбрана локация {ctx.loc_name(target_loc)} для поискового контакта без монстров."
    else:
        summary = "провал." if not res.passed else "на поле нет улик."
    yield from emit(ctx, SpellCast(spell_id=spell_id, name_ru=sdef.name_ru, phase="contact", passed=res.passed, summary=summary))
    if ctx.state.status == "ongoing":
        yield from flip_spell_card(ctx, spell_id, res.successes)
    return res.passed, target_loc
