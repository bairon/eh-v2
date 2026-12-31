from __future__ import annotations

from ..choices import AskYesNo
from ..engine import (
    GameCtx,
    apply_health_delta,
    apply_sanity_delta,
    discard_asset,
    emit,
    perform_skill_test,
)
from ..events import (
    CombatEnded,
    CombatStarted,
    HorrorChecked,
    MonsterDefeated,
    StrengthChecked,
)
from ..model import BoardMonster
from .spells import available_combat_spells, cast_wither_combat_spell


def run_monster_combat(ctx: GameCtx, monster: BoardMonster):
    """Resolve interactive combat against one monster. Returns True if investigator won (monster defeated)."""
    mdef = ctx.monster_def(monster.monster_id)
    extra_will = 0
    extra_str = 0

    yield from emit(ctx, CombatStarted(monster_instance_id=monster.instance_id, monster_name_ru=mdef.name_ru))
    monster_defeated = False
    ctx.inv.combat_spell_bonus = 0
    holy_water_boost = False
    kerosene_boost = False

    while monster.toughness_left > 0 and ctx.state.status == "ongoing":
        # Optional combat spell «Лишение силы» (spell03/spell04) before combat round
        combat_spells = available_combat_spells(ctx)
        if combat_spells and ctx.inv.combat_spell_bonus == 0:
            csid = combat_spells[0]
            sname = ctx.spell_def(csid).name_ru
            want_cs = yield AskYesNo(
                prompt_ru=f"Бой с {mdef.name_ru}: разыграть заклинание «{sname}» ({csid}, Знание) для +3 Силы в этом бою?",
                yes_label_ru=f"Разыграть «{sname}»",
                no_label_ru="Не разыгрывать",
                kind="cast_combat_spell",
            )
            if want_cs:
                yield from cast_wither_combat_spell(ctx, csid)
                if ctx.state.status != "ongoing":
                    break

        # 1. Horror (Will) check
        effective_horror = min(mdef.horror, 1) if ctx.inv.id == "diana" else mdef.horror
        will_res = yield from perform_skill_test(
            ctx,
            "will",
            modifier=mdef.will_mod,
            extra_bonus=extra_will,
            purpose=f"Воля против {mdef.name_ru}",
            context_tag="combat_will",
        )
        if will_res.passed:
            yield from emit(ctx, HorrorChecked(monster_name_ru=mdef.name_ru, passed=True, lost_sanity=0, defeated_by_special=False))
        else:
            diff = max(0, effective_horror - will_res.successes)
            if mdef.special == "cultist_azathoth":
                yield from apply_health_delta(ctx, -1, f"культист {mdef.name_ru}")
                yield from emit(ctx, HorrorChecked(monster_name_ru=mdef.name_ru, passed=False, lost_sanity=0, defeated_by_special=True))
                if ctx.state.status == "ongoing":
                    monster_defeated = True
                    break
                break
            if diff > 0:
                yield from apply_sanity_delta(ctx, -diff, f"ужас монстра {mdef.name_ru}")
            yield from emit(ctx, HorrorChecked(monster_name_ru=mdef.name_ru, passed=False, lost_sanity=diff, defeated_by_special=False))
            if ctx.state.status != "ongoing":
                break

        # Ancient One specific cultist before-strength effects (cthulhu cultist: -1 sanity before strength)
        if mdef.special == "cultist_cthulhu" and ctx.state.status == "ongoing":
            yield from apply_sanity_delta(ctx, -1, f"культист Ктулху ({mdef.name_ru})")
            if ctx.state.status != "ongoing":
                break

        # Optional Holy Water (asset38) boost before Strength check if still fighting
        if ctx.inv.has_asset("asset38") and monster.toughness_left > 0:
            want_hw = yield AskYesNo(
                prompt_ru=f"Бой с {mdef.name_ru}: сбросить «Святая вода» (asset38) ради +5 кубиков Силы в этой проверке?",
                yes_label_ru="Сбросить Святую воду (+5 Силы)",
                no_label_ru="Сохранить Святую воду",
                kind="use_holy_water_combat",
            )
            if want_hw:
                yield from discard_asset(ctx, "asset38", f"бой с {mdef.name_ru}")
                holy_water_boost = True

        # Optional Kerosene (asset33) boost before Strength check if still fighting
        if ctx.inv.has_asset("asset33") and monster.toughness_left > 0:
            want_ker = yield AskYesNo(
                prompt_ru=f"Бой с {mdef.name_ru}: сбросить «Керосин» (asset33) ради +5 кубиков Силы в этой проверке?",
                yes_label_ru="Сбросить Керосин (+5 Силы)",
                no_label_ru="Сохранить Керосин",
                kind="use_kerosene_combat",
            )
            if want_ker:
                yield from discard_asset(ctx, "asset33", f"бой с {mdef.name_ru}")
                kerosene_boost = True

        # 2. Combat (Strength) check (passive weapon bonuses are added once by card_triggers.py!)
        if holy_water_boost:
            ctag = "combat_strength_holy_water"
        elif kerosene_boost:
            ctag = "combat_strength_kerosene"
        else:
            ctag = "combat_strength"
        str_res = yield from perform_skill_test(
            ctx,
            "strength",
            modifier=mdef.strength_mod,
            extra_bonus=extra_str + ctx.inv.combat_spell_bonus,
            purpose=f"Сила против {mdef.name_ru}",
            context_tag=ctag,
        )
        holy_water_boost = False
        kerosene_boost = False
        if str_res.passed:
            dmg_taken = 0
        else:
            dmg_taken = max(0, mdef.damage - str_res.successes)
            if dmg_taken > 0 and ctx.inv.has_asset("asset02"):
                dmg_taken = max(1, dmg_taken - 1)
            if dmg_taken > 0:
                yield from apply_health_delta(ctx, -dmg_taken, f"урон монстра {mdef.name_ru}")
        monster.toughness_left = max(0, monster.toughness_left - str_res.successes)
        if monster.toughness_left <= 0 and ctx.state.status == "ongoing":
            monster_defeated = True
            yield from emit(
                ctx,
                StrengthChecked(
                    monster_name_ru=mdef.name_ru,
                    successes=str_res.successes,
                    damage_taken=dmg_taken,
                    monster_defeated=True,
                    hp_left=monster.toughness_left,
                ),
            )
            break
        yield from emit(
            ctx,
            StrengthChecked(
                monster_name_ru=mdef.name_ru,
                successes=str_res.successes,
                damage_taken=dmg_taken,
                monster_defeated=False,
                hp_left=monster.toughness_left,
            ),
        )

    ctx.inv.combat_spell_bonus = 0
    if monster_defeated and ctx.state.status == "ongoing":
        if monster in ctx.state.monsters:
            ctx.state.monsters.remove(monster)
        if mdef.special == "cultist_yog":
            yield from apply_sanity_delta(ctx, -1, f"победа над культистом Йог-Сотота ({mdef.name_ru})")
            if ctx.state.status == "ongoing":
                yield from gain_spell(ctx, None, f"трофей культиста Йог-Сотота ({mdef.name_ru})")
        yield from emit(
            ctx,
            MonsterDefeated(
                monster_instance_id=monster.instance_id,
                monster_id=monster.monster_id,
                monster_name_ru=mdef.name_ru,
                location=monster.location,
            ),
        )

    yield from emit(
        ctx,
        CombatEnded(
            monster_name_ru=mdef.name_ru,
            monster_defeated=monster_defeated,
            bonus_contact_granted=monster_defeated,
        ),
    )
    return monster_defeated
