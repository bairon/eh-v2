from __future__ import annotations

import inspect
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Generator, Iterable

from .choices import Ask, Answer, AskDieReroll, AskYesNo
from .events import (
    ArtifactGained,
    AssetDiscarded,
    AssetGained,
    BeforeCloseGate,
    BeforeConditionGain,
    BeforeSanityLoss,
    BeforeSkillTest,
    ClueGained,
    ClueSpawned,
    ClueSpent,
    ConditionDiscarded,
    ConditionGained,
    DoomChanged,
    Event,
    FocusGained,
    GameEnded,
    GateClosed,
    GateOpened,
    HealthChanged,
    InvestigatorDefeated,
    MonsterDamaged,
    MonsterSpawned,
    MysteryProgressed,
    MysterySolved,
    NoteEvent,
    RumorEnded,
    RumorStarted,
    SanityChanged,
    SkillImproved,
    SkillTestFinished,
    SkillTestRolled,
    DieRerolled,
    FreeDieReroll,
    SpellFlipped,
    SpellGained,
)
from .model import (
    ArtifactDef,
    AssetDef,
    BoardLocation,
    ConditionDef,
    GameState,
    InvestigatorDef,
    MonsterDef,
    OMEN_RU,
    SKILL_RU,
    SpellDef,
)
from . import render_ru

GeneratorStep = Generator[Ask, Any, Any]
ModifierFn = Callable[["GameCtx", Any], Any]
PredicateFn = Callable[["GameCtx", Any], bool]
ReactFn = Callable[["GameCtx", Any], Any]


@dataclass(frozen=True)
class ReactTrigger:
    name: str
    event_type: type
    fn: ReactFn
    when: PredicateFn | None = None
    priority: int = 50


class EventBus:
    """Pure event-trigger registry with `modify` and `react` hooks."""

    def __init__(self) -> None:
        self._modifiers: list[tuple[type, int, str, ModifierFn, PredicateFn | None]] = []
        self._reactors: list[ReactTrigger] = []

    def modify(
        self,
        event_type: type,
        *,
        when: PredicateFn | None = None,
        priority: int = 50,
        name: str = "",
    ) -> Callable[[ModifierFn], ModifierFn]:
        def decorator(fn: ModifierFn) -> ModifierFn:
            self._modifiers.append((event_type, priority, name or fn.__name__, fn, when))
            self._modifiers.sort(key=lambda item: item[1])
            return fn
        return decorator

    def react(
        self,
        event_type: type,
        *,
        when: PredicateFn | None = None,
        priority: int = 50,
        name: str = "",
    ) -> Callable[[ReactFn], ReactFn]:
        def decorator(fn: ReactFn) -> ReactFn:
            self._reactors.append(
                ReactTrigger(name=name or fn.__name__, event_type=event_type, fn=fn, when=when, priority=priority)
            )
            self._reactors.sort(key=lambda t: t.priority)
            return fn
        return decorator

    def add_modifier(
        self,
        event_type: type,
        fn: ModifierFn,
        *,
        when: PredicateFn | None = None,
        priority: int = 50,
        name: str = "",
    ) -> None:
        self._modifiers.append((event_type, priority, name or fn.__name__, fn, when))
        self._modifiers.sort(key=lambda item: item[1])

    def add_reactor(
        self,
        event_type: type,
        fn: ReactFn,
        *,
        when: PredicateFn | None = None,
        priority: int = 50,
        name: str = "",
    ) -> None:
        self._reactors.append(
            ReactTrigger(name=name or fn.__name__, event_type=event_type, fn=fn, when=when, priority=priority)
        )
        self._reactors.sort(key=lambda t: t.priority)

    def apply_modifiers(self, ctx: GameCtx, ev: Any) -> Any:
        current = ev
        for ev_type, _prio, _name, fn, pred in self._modifiers:
            if isinstance(current, ev_type) and (pred is None or pred(ctx, current)):
                res = fn(ctx, current)
                if res is not None:
                    current = res
        return current

    def matching_reacts(self, ctx: GameCtx, ev: Any) -> list[ReactTrigger]:
        return [
            t for t in self._reactors
            if isinstance(ev, t.event_type) and (t.when is None or t.when(ctx, ev))
        ]


@dataclass
class GameCatalog:
    locations: dict[str, BoardLocation] = field(default_factory=dict)
    monsters: dict[str, MonsterDef] = field(default_factory=dict)
    assets: dict[str, AssetDef] = field(default_factory=dict)
    artifacts: dict[str, ArtifactDef] = field(default_factory=dict)
    conditions: dict[str, ConditionDef] = field(default_factory=dict)
    spells: dict[str, SpellDef] = field(default_factory=dict)
    investigators: dict[str, InvestigatorDef] = field(default_factory=dict)


@dataclass
class GameCtx:
    state: GameState
    catalog: GameCatalog
    bus: EventBus
    rng: random.Random
    events: list[Event] = field(default_factory=list)
    answer_history: list[tuple[str, Answer]] = field(default_factory=list)
    game_config: dict[str, Any] = field(default_factory=dict)
    _active_ask: Ask | None = None

    @property
    def inv(self):
        return self.state.investigators[self.state.active_investigator_index]

    @property
    def investigators(self):
        return self.state.investigators

    def set_active_investigator(self, index: int):
        self.state.active_investigator_index = index % len(self.state.investigators)
        self.state.inv = self.state.investigators[self.state.active_investigator_index]
        return self.state.inv

    def loc_name(self, loc_id: str) -> str:
        loc = self.catalog.locations.get(loc_id)
        return loc.name_ru if loc else loc_id

    def monster_def(self, monster_id: str) -> MonsterDef:
        return self.catalog.monsters[monster_id]

    def asset_def(self, asset_id: str) -> AssetDef:
        return self.catalog.assets[asset_id]

    def artifact_def(self, artifact_id: str) -> ArtifactDef:
        return self.catalog.artifacts[artifact_id]

    def condition_def(self, cond_id: str) -> ConditionDef:
        return self.catalog.conditions[cond_id]

    def spell_def(self, spell_id: str) -> SpellDef:
        return self.catalog.spells[spell_id]

    def draw_clue_id(self) -> str:
        if self.state.clue_bank:
            return self.state.clue_bank.pop(0)
        self.state.clue_seq += 1
        return f"clue{self.state.clue_seq:02d}"

    def draw_artifact_id(self) -> str | None:
        if self.state.artifact_deck:
            return self.state.artifact_deck.pop(0)
        return None

    def draw_asset_id(self) -> str | None:
        if self.state.asset_deck:
            return self.state.asset_deck.pop(0)
        return None

    def draw_spell_id(self) -> str | None:
        if self.state.spell_deck:
            return self.state.spell_deck.pop(0)
        if self.catalog.spells:
            ids = list(self.catalog.spells.keys())
            return ids[self.state.spell_seq % len(ids)]
        return None


def emit(ctx: GameCtx, ev: Event) -> GeneratorStep:
    """Emit an event through modifiers, record/render it, and invoke all matching react triggers."""
    ev = ctx.bus.apply_modifiers(ctx, ev)
    ctx.events.append(ev)
    line = render_ru.format_event(ctx, ev)
    if line:
        ctx.state.log.append(line)
        ctx.state.last_outcome = line
    if isinstance(ev, GameEnded):
        ctx.state.status = ev.result  # type: ignore[assignment]
        ctx.state.end_reason_ru = ev.reason_ru

    for trig in ctx.bus.matching_reacts(ctx, ev):
        if ctx.state.status != "ongoing" and not isinstance(ev, GameEnded):
            break
        res = trig.fn(ctx, ev)
        if inspect.isgenerator(res):
            yield from res
        elif isinstance(res, Event) and res is not ev:
            yield from emit(ctx, res)
        elif isinstance(res, Iterable) and not isinstance(res, (str, bytes, dict)):
            for sub_ev in res:
                if isinstance(sub_ev, Event):
                    yield from emit(ctx, sub_ev)


def note(ctx: GameCtx, text_ru: str) -> GeneratorStep:
    yield from emit(ctx, NoteEvent(text_ru))


# --- Core Reusable Domain Primitives (all emit events, never duplicate logic) ---

def roll_die(ctx: GameCtx) -> int:
    return ctx.rng.randint(1, 6)


def perform_skill_test(
    ctx: GameCtx,
    skill: str,
    modifier: int = 0,
    *,
    purpose: str = "",
    needed: int = 1,
    allow_clue_reroll: bool = True,
    allow_free_reroll: bool = True,
    allow_cigarette_case: bool = True,
    extra_bonus: int = 0,
    context_tag: str = "",
    other_world: bool = False,
) -> Generator[Ask, Any, SkillTestFinished]:
    before = BeforeSkillTest(
        skill=skill,
        base_dice=ctx.inv.skill_value(skill),
        modifier=modifier,
        success_faces=(5, 6),
        purpose=purpose or SKILL_RU.get(skill, skill),
        allow_clue_reroll=allow_clue_reroll,
        allow_free_reroll=allow_free_reroll,
        allow_cigarette_case=allow_cigarette_case,
        bonus_dice=extra_bonus,
        context_tag=context_tag,
        other_world=other_world,
        bonus_sources=[f"бонус (+{extra_bonus})"] if extra_bonus != 0 else [],
    )
    before = ctx.bus.apply_modifiers(ctx, before)
    pool = before.dice_pool
    rolls = [roll_die(ctx) for _ in range(pool)]
    faces = before.success_faces
    has_double_sixes = any(
        ctx.artifact_def(aid).double_sixes for aid in ctx.inv.artifacts if aid in ctx.catalog.artifacts
    ) or (context_tag == "combat_strength" and ctx.inv.has_asset("asset24"))

    def count_succ(rs: list[int]) -> int:
        if has_double_sixes and faces == (5, 6):
            return sum(2 if r == 6 else (1 if r == 5 else 0) for r in rs)
        return sum(1 for r in rs if r in faces)

    def free_reroll_source_now() -> str | None:
        if not before.allow_free_reroll:
            return None
        if ctx.inv.has_asset("asset09") and ctx.inv.rabbit_foot_used_round != ctx.state.round_number:
            return "Кроличья лапка"
        if ctx.inv.id == "lily" and ctx.inv.investigator_reroll_used_round != ctx.state.round_number:
            return "Боевые искусства Лили"
        if ctx.inv.ally_reroll_used_round != ctx.state.round_number:
            ally_map = {
                "lore": ("asset01", "Учёный-оккультист"),
                "influence": ("asset12", "Личный помощник"),
                "observation": ("asset14", "Частный детектив"),
                "strength": ("asset15", "Телохранитель"),
                "will": ("asset16", "Ватиканский миссионер"),
            }
            pair = ally_map.get(skill)
            if pair and ctx.inv.has_asset(pair[0]):
                return pair[1]
        return None

    def can_cig_now() -> bool:
        return (
            before.allow_cigarette_case
            and ctx.inv.has_asset("asset08")
            and not ctx.inv.cigarette_case_used
        )

    successes = count_succ(rolls)
    rerolls_count = 0
    passed = successes >= needed

    def can_reroll_now() -> bool:
        if passed:
            return False
        if not rolls:
            return False
        can_clue = before.allow_clue_reroll and bool(ctx.inv.clues)
        can_free = free_reroll_source_now() is not None
        return can_clue or can_free or can_cig_now()

    bonus_sources = list(before.bonus_sources)
    if modifier != 0:
        sign = "+" if modifier > 0 else ""
        bonus_sources.insert(0, f"модификатор ({sign}{modifier})")
    cond_notes: list[str] = []
    if faces == (4, 5, 6):
        cond_notes.append("Благословение: успех 4-6")
    elif faces == (6,):
        cond_notes.append("Проклятие: успех только 6")
    if has_double_sixes and faces == (5, 6):
        cond_notes.append("6 = 2 успеха")
    base_sk_val = ctx.inv.skills.get(skill, 1)
    base_sk_imp = ctx.inv.skill_bonuses.get(skill, 0)
    base_sk_str = f"{SKILL_RU.get(skill, skill)} {base_sk_val}" + (f" (+{base_sk_imp})" if base_sk_imp else "")
    parts = [base_sk_str] + bonus_sources
    dice_breakdown = " + ".join(parts) + f" = {pool} куб."
    if cond_notes:
        dice_breakdown += " [" + "; ".join(cond_notes) + "]"

    rolled_ev = SkillTestRolled(
        skill=skill,
        purpose=before.purpose,
        dice_pool=pool,
        rolls=tuple(rolls),
        successes=successes,
        needed=needed,
        passed=passed,
        success_faces=faces,
        can_reroll=can_reroll_now(),
        dice_breakdown_ru=dice_breakdown,
    )
    yield from emit(ctx, rolled_ev)

    while can_reroll_now():
        free_src = free_reroll_source_now()
        cig_ok = can_cig_now()
        extra_hint = []
        if free_src:
            extra_hint.append(f"бесплатный переброс ({free_src})")
        if cig_ok:
            extra_hint.append("сбросить Портсигар (+1 кубик)")
        extra_s = (", " + ", ".join(extra_hint)) if extra_hint else ""
        ask = AskDieReroll(
            prompt_ru=(
                f"Проверка ({before.purpose}): броски {rolls}, успехов {successes} (нужно {needed}). "
                f"Улик: {len(ctx.inv.clues)}{extra_s}. Перебросить кубик?"
            ),
            skill=skill,
            purpose=before.purpose,
            rolls=tuple(rolls),
            success_faces=faces,
            clues_count=len(ctx.inv.clues) if before.allow_clue_reroll else 0,
            needed=needed,
            free_reroll_source=free_src,
            can_cigarette_case=cig_ok,
            dice_breakdown_ru=dice_breakdown,
        )
        reply = yield ask
        if reply == "accept_fail" or reply is None:
            break
        if reply == "cigarette_case" and cig_ok:
            ctx.inv.cigarette_case_used = True
            yield from discard_asset(ctx, "asset08", "использован Портсигар (+1 кубик)")
            new_val = roll_die(ctx)
            rolls.append(new_val)
            rerolls_count += 1
            successes = count_succ(rolls)
            passed = successes >= needed
            yield from note(ctx, f"Портсигар: дополнительный кубик -> {new_val} (броски={rolls}, успехов={successes}).")
            continue

        cost_type, die_idx = reply
        if not isinstance(die_idx, int) or die_idx < 0 or die_idx >= len(rolls):
            continue
        if cost_type == "free" and free_src is not None:
            if free_src == "Кроличья лапка":
                ctx.inv.rabbit_foot_used_round = ctx.state.round_number
            elif free_src == "Боевые искусства Лили":
                ctx.inv.investigator_reroll_used_round = ctx.state.round_number
            else:
                ctx.inv.ally_reroll_used_round = ctx.state.round_number
            old_val = rolls[die_idx]
            new_val = roll_die(ctx)
            rolls[die_idx] = new_val
            rerolls_count += 1
            successes = count_succ(rolls)
            passed = successes >= needed
            yield from emit(
                ctx,
                FreeDieReroll(
                    skill=skill,
                    die_index=die_idx,
                    old_value=old_val,
                    new_value=new_val,
                    source=free_src,
                ),
            )
        elif cost_type == "clue" and before.allow_clue_reroll and ctx.inv.clues:
            spent_id = ctx.inv.clues.pop()
            yield from emit(ctx, ClueSpent(clue_id=spent_id, purpose=f"переброс кубика ({before.purpose})"))
            old_val = rolls[die_idx]
            new_val = roll_die(ctx)
            rolls[die_idx] = new_val
            rerolls_count += 1
            successes = count_succ(rolls)
            passed = successes >= needed
            yield from emit(
                ctx,
                DieRerolled(
                    skill=skill,
                    purpose=before.purpose,
                    die_index=die_idx,
                    old_value=old_val,
                    new_value=new_val,
                    cost_type="clue",
                    clue_id=spent_id,
                    rolls_after=tuple(rolls),
                    successes_after=successes,
                ),
            )

    finished = SkillTestFinished(
        skill=skill,
        purpose=before.purpose,
        rolls=tuple(rolls),
        successes=successes,
        needed=needed,
        passed=passed,
        rerolls_count=rerolls_count,
    )
    yield from emit(ctx, finished)
    return finished


def apply_health_delta(ctx: GameCtx, delta: int, reason: str) -> GeneratorStep:
    if delta < 0:
        loss = -delta
        if loss > 0 and ctx.inv.id == "mark" and ctx.inv.focus > 0 and ctx.inv.bonus_damage_soak_round != ctx.state.round_number:
            from .choices import AskYesNo
            want_soak = yield AskYesNo(
                prompt_ru=f"Потеря здоровья ({loss}, {reason}). Способность Марка Харригана: потратить 1 фокус, чтобы уменьшить потерю на 1?",
                yes_label_ru="Потратить 1 фокус (-1 к потере здоровья)",
                no_label_ru="Не тратить фокус",
                kind="mark_soak_damage",
            )
            if want_soak and ctx.inv.focus > 0:
                ctx.inv.focus -= 1
                ctx.inv.bonus_damage_soak_round = ctx.state.round_number
                loss = max(0, loss - 1)
                yield from note(ctx, "Марк Харриган потратил 1 фокус и уменьшил потерю здоровья на 1.")
        if loss > 0 and ctx.inv.has_asset("asset22"):
            from .choices import AskYesNo
            want_bandages = yield AskYesNo(
                prompt_ru=f"Потеря здоровья ({loss}, {reason}). Сбросить «Бинты» (asset22), чтобы уменьшить потерю на 2?",
                yes_label_ru="Сбросить Бинты (-2 к потере здоровья)",
                no_label_ru="Не использовать Бинты",
                kind="use_bandages",
            )
            if want_bandages:
                yield from discard_asset(ctx, "asset22", f"защита здоровья ({reason})")
                loss = max(0, loss - 2)
        delta = -loss
    old = ctx.inv.hp
    ctx.inv.hp = max(0, min(ctx.inv.max_hp, old + delta))
    if ctx.inv.hp != old:
        yield from emit(ctx, HealthChanged(old=old, new=ctx.inv.hp, max_hp=ctx.inv.max_hp, reason=reason))
    if ctx.inv.hp <= 0 and ctx.state.status == "ongoing":
        yield from emit(ctx, InvestigatorDefeated(cause="health", reason=f"Здоровье упало до 0 ({reason})."))


def apply_sanity_delta(ctx: GameCtx, delta: int, reason: str) -> GeneratorStep:
    if delta < 0:
        loss = -delta
        if loss > 0:
            bsl = ctx.bus.apply_modifiers(ctx, BeforeSanityLoss(amount=loss, reason=reason))
            if bsl.reduced_by > 0:
                loss = max(0, loss - bsl.reduced_by)
                if bsl.source_ru:
                    yield from note(ctx, f"{bsl.source_ru} снижает потерю рассудка на {bsl.reduced_by} ({reason}).")
        if loss > 0 and any(
            ctx.artifact_def(aid).sanity_protection for aid in ctx.inv.artifacts if aid in ctx.catalog.artifacts
        ):
            # Причудливая статуя (artifact13): 1 раз за раунд снижает потерю рассудка на 1
            if ctx.inv.statue_used_round != ctx.state.round_number:
                ctx.inv.statue_used_round = ctx.state.round_number
                loss = max(0, loss - 1)
                yield from note(ctx, f"Причудливая статуя снижает потерю рассудка на 1 ({reason}).")
        if loss > 0 and ("spell11" in ctx.inv.spells or "spell12" in ctx.inv.spells):
            avail_bravery = [
                sid for sid in ctx.inv.spells
                if sid in ("spell11", "spell12") and sid not in ctx.inv.spell_uses_this_round
            ]
            if avail_bravery:
                from .choices import AskYesNo
                from .rules.spells import cast_heroic_spirit
                bsid = avail_bravery[0]
                bname = ctx.spell_def(bsid).name_ru
                want_cast = yield AskYesNo(
                    prompt_ru=f"Потеря рассудка ({loss}, {reason}). Разыграть заклинание «{bname}» ({bsid}, Знание), чтобы предотвратить до 2 рассудка?",
                    yes_label_ru=f"Разыграть «{bname}»",
                    no_label_ru="Не разыгрывать",
                    kind="cast_heroic_spirit",
                )
                if want_cast:
                    prevented = yield from cast_heroic_spirit(ctx, bsid, loss)
                    loss = max(0, loss - prevented)
        if loss > 0 and ctx.inv.has_asset("asset23"):
            from .choices import AskYesNo
            want_whiskey = yield AskYesNo(
                prompt_ru=f"Потеря рассудка ({loss}, {reason}). Сбросить «Виски» (asset23), чтобы уменьшить потерю на 2?",
                yes_label_ru="Сбросить Виски (-2 к потере рассудка)",
                no_label_ru="Не использовать Виски",
                kind="use_whiskey",
            )
            if want_whiskey:
                yield from discard_asset(ctx, "asset23", f"защита рассудка ({reason})")
                loss = max(0, loss - 2)
        delta = -loss
    old = ctx.inv.sanity
    ctx.inv.sanity = max(0, min(ctx.inv.max_sanity, old + delta))
    if ctx.inv.sanity != old:
        yield from emit(ctx, SanityChanged(old=old, new=ctx.inv.sanity, max_sanity=ctx.inv.max_sanity, reason=reason))
    if ctx.inv.sanity <= 0 and ctx.state.status == "ongoing":
        yield from emit(ctx, InvestigatorDefeated(cause="sanity", reason=f"Рассудок упал до 0 ({reason})."))


def apply_doom_delta(ctx: GameCtx, delta: int, reason: str) -> GeneratorStep:
    old = ctx.state.doom
    ctx.state.doom = max(0, min(ctx.state.max_doom, old + delta))
    if ctx.state.doom != old:
        yield from emit(
            ctx,
            DoomChanged(old=old, new=ctx.state.doom, max_doom=ctx.state.max_doom, reason=reason),
        )


def gain_clue(ctx: GameCtx, source: str, clue_id: str | None = None) -> GeneratorStep:
    cid = clue_id or ctx.draw_clue_id()
    ctx.inv.clues.append(cid)
    yield from emit(ctx, ClueGained(clue_id=cid, source=source))


def gain_focus(ctx: GameCtx, delta: int, source: str) -> GeneratorStep:
    if delta <= 0:
        return
    old = ctx.inv.focus
    ctx.inv.focus = min(1, old + delta)
    if ctx.inv.focus > old:
        yield from emit(ctx, FocusGained(delta=ctx.inv.focus - old, source=source))


def gain_asset(ctx: GameCtx, asset_id: str, source: str) -> GeneratorStep:
    if asset_id not in ctx.inv.assets and asset_id in ctx.catalog.assets:
        ctx.inv.assets.append(asset_id)
        yield from emit(ctx, AssetGained(asset_id=asset_id, name_ru=ctx.asset_def(asset_id).name_ru, source=source))
        # Immediate Service Assets (assets.properties: immediate=)
        if asset_id == "asset04":  # Карантинная служба: все монстры в текущей локации теряют 4 здоровья
            mons_here = [m.instance_id for m in ctx.state.monsters if m.location == ctx.inv.location]
            for mid in mons_here:
                yield from damage_monster(ctx, mid, 4)
            yield from note(ctx, f"Карантинная служба (asset04): все монстры в локации ({len(mons_here)}) получили 4 урона.")
        elif asset_id == "asset05":  # Частная клиника: полное восстановление здоровья и рассудка
            ctx.inv.hp = ctx.inv.max_hp
            ctx.inv.sanity = ctx.inv.max_sanity
            yield from emit(ctx, HealthChanged(ctx.inv.hp, ctx.inv.hp, ctx.inv.max_hp, "Частная клиника"))
            yield from emit(ctx, SanityChanged(ctx.inv.sanity, ctx.inv.sanity, ctx.inv.max_sanity, "Частная клиника"))
        elif asset_id == "asset06":  # Радиограмма: +1 улика
            yield from gain_clue(ctx, "Радиограмма (asset06)")
        elif asset_id == "asset17":  # Сумеречный серебряный ритуал: -1 безысходность
            if ctx.state.doom > 0:
                yield from apply_doom_delta(ctx, -1, "Сумеречный серебряный ритуал (asset17)")
        elif asset_id == "asset18":  # Убежище: сбросить 1 состояние
            if ctx.inv.conditions:
                yield from discard_condition(ctx, ctx.inv.conditions[0], "Убежище")
        elif asset_id == "asset19":  # Чартерский рейс: бесплатный перелёт в выбранную локацию
            loc_ids = [lid for lid in ctx.catalog.locations if lid != ctx.inv.location]
            if loc_ids:
                from .choices import AskChoice, ChoiceOption
                from .events import Moved
                dest = yield AskChoice(
                    prompt_ru="Чартерский рейс (asset19): выберите любую локацию мира для бесплатного перелёта.",
                    options=tuple(ChoiceOption(lid, ctx.loc_name(lid)) for lid in loc_ids),
                    kind="charter_flight",
                )
                if dest in ctx.catalog.locations and dest != ctx.inv.location:
                    old_loc = ctx.inv.location
                    ctx.inv.location = dest
                    ctx.state.free_move_used_this_turn = True
                    yield from emit(ctx, Moved(from_location=old_loc, to_location=dest, route_type="charter_flight", spent_ticket=None))


def discard_asset(ctx: GameCtx, asset_id: str, reason: str) -> GeneratorStep:
    if asset_id in ctx.inv.assets:
        ctx.inv.assets.remove(asset_id)
        yield from emit(ctx, AssetDiscarded(asset_id=asset_id, name_ru=ctx.asset_def(asset_id).name_ru, reason=reason))


def gain_artifact(ctx: GameCtx, artifact_id: str | None, source: str) -> GeneratorStep:
    aid = artifact_id or ctx.draw_artifact_id()
    if aid and aid in ctx.catalog.artifacts:
        ctx.inv.artifacts.append(aid)
        yield from emit(ctx, ArtifactGained(artifact_id=aid, name_ru=ctx.artifact_def(aid).name_ru, source=source))
        if aid == "artifact13":  # Причудливая статуя: immediate +1 clue
            yield from gain_clue(ctx, "Причудливая статуя (взятие)")


def gain_condition(ctx: GameCtx, cond_id: str, source: str) -> GeneratorStep:
    if cond_id not in ctx.catalog.conditions:
        return
    before = ctx.bus.apply_modifiers(ctx, BeforeConditionGain(condition_id=cond_id))
    if before.blocked:
        if before.block_reason_ru:
            yield from note(ctx, before.block_reason_ru)
        return
    cdef = ctx.condition_def(cond_id)
    if cdef.kind == "boon" and "cursed" in ctx.inv.conditions:
        ctx.inv.conditions.remove("cursed")
        yield from emit(ctx, ConditionDiscarded(condition_id="cursed", name_ru=ctx.condition_def("cursed").name_ru, reason="получено Благословение"))
        return
    if cdef.kind == "boon" and "bless" in ctx.inv.conditions:
        return
    if cdef.kind == "bane" and "bless" in ctx.inv.conditions and cond_id == "cursed":
        ctx.inv.conditions.remove("bless")
        yield from emit(ctx, ConditionDiscarded(condition_id="bless", name_ru=ctx.condition_def("bless").name_ru, reason="получено Проклятие"))
        return
    if cond_id not in ctx.inv.conditions:
        ctx.inv.conditions.append(cond_id)
        yield from emit(ctx, ConditionGained(condition_id=cond_id, name_ru=cdef.name_ru, source=source))


def discard_condition(ctx: GameCtx, cond_id: str, reason: str) -> GeneratorStep:
    if cond_id in ctx.inv.conditions:
        ctx.inv.conditions.remove(cond_id)
        yield from emit(ctx, ConditionDiscarded(condition_id=cond_id, name_ru=ctx.condition_def(cond_id).name_ru, reason=reason))


def spawn_monster(ctx: GameCtx, monster_id: str, location: str) -> GeneratorStep:
    mdef = ctx.monster_def(monster_id)
    ctx.state.monster_seq += 1
    inst_id = f"{monster_id}@{location}#{ctx.state.monster_seq}"
    from .model import BoardMonster
    ctx.state.monsters.append(BoardMonster(instance_id=inst_id, monster_id=monster_id, location=location, toughness_left=mdef.toughness))
    yield from emit(ctx, MonsterSpawned(monster_instance_id=inst_id, monster_id=monster_id, monster_name_ru=mdef.name_ru, location=location))


def damage_monster(ctx: GameCtx, monster_instance_id: str, damage: int) -> GeneratorStep:
    m = next((mn for mn in ctx.state.monsters if mn.instance_id == monster_instance_id), None)
    if m is None or damage <= 0:
        return
    mdef = ctx.monster_def(m.monster_id)
    m.toughness_left = max(0, m.toughness_left - damage)
    defeated = m.toughness_left <= 0
    if defeated and m in ctx.state.monsters:
        ctx.state.monsters.remove(m)
    yield from emit(
        ctx,
        MonsterDamaged(
            monster_instance_id=monster_instance_id,
            monster_name_ru=mdef.name_ru,
            damage=damage,
            defeated=defeated,
        ),
    )


def improve_skill(ctx: GameCtx, skill: str, steps: int = 1, source: str = "") -> GeneratorStep:
    old = ctx.inv.skill_bonuses.get(skill, 0)
    new = min(1, old + steps)
    if new > old:
        ctx.inv.skill_bonuses[skill] = new
        yield from emit(ctx, SkillImproved(skill=skill, old_bonus=old, new_bonus=new, source=source))


def gain_spell(ctx: GameCtx, spell_id: str | None = None, source: str = "") -> GeneratorStep:
    sid = spell_id or ctx.draw_spell_id()
    if not sid or sid not in ctx.catalog.spells:
        return
    ctx.state.spell_seq += 1
    ctx.inv.spells.append(sid)
    yield from emit(ctx, SpellGained(spell_id=sid, name_ru=ctx.spell_def(sid).name_ru, source=source))


def spawn_clue_on_board(ctx: GameCtx, location: str) -> GeneratorStep:
    from .model import ClueOnBoard
    cid = ctx.draw_clue_id()
    ctx.state.clues_on_board.append(ClueOnBoard(clue_id=cid, location=location))
    yield from emit(ctx, ClueSpawned(clue_id=cid, location=location))


def open_gate(ctx: GameCtx, location: str, omen: str | None = None) -> GeneratorStep:
    sym = omen or ctx.state.omen
    if not any(g.location == location for g in ctx.state.gates):
        from .model import Gate
        ctx.state.gates.append(Gate(location=location, omen=sym))
        yield from emit(ctx, GateOpened(location=location, omen=sym))


def close_gate(ctx: GameCtx, location: str, *, is_mu_portal: bool = False) -> Generator[Ask, Any, bool]:
    before_ev = BeforeCloseGate(location=location, is_mu_portal=is_mu_portal)
    before_ev = ctx.bus.apply_modifiers(ctx, before_ev)
    if before_ev.blocked:
        yield from note(ctx, before_ev.block_reason_ru)
        return False

    omen_matched = False
    closed_omen = ctx.state.omen
    if is_mu_portal:
        ctx.state.gates = [g for g in ctx.state.gates if g.location != location]
        doom_before = ctx.state.doom
        rumor_cleared = None
        if ctx.state.rumor and ctx.state.rumor.contact_kind == "mu_portal":
            rumor_cleared = ctx.state.rumor.id
            rname = ctx.state.rumor.name_ru
            ctx.state.rumor = None
            yield from emit(ctx, RumorEnded(rumor_id=rumor_cleared, name_ru=rname, solved=True, reason="древний портал Му"))
        yield from emit(
            ctx,
            GateClosed(
                location=location,
                omen="mu",
                doom_before=doom_before,
                doom_after=doom_before,
                omen_matched=False,
                rumor_cleared_id=rumor_cleared,
            ),
        )
        return True

    found = next((g for g in ctx.state.gates if g.location == location), None)
    if found is None:
        return False
    closed_omen = found.omen
    omen_matched = closed_omen == ctx.state.omen
    ctx.state.gates.remove(found)
    doom_before = ctx.state.doom
    yield from apply_doom_delta(ctx, -1, f"закрытие врат ({ctx.loc_name(location)})")
    rumor_cleared = None
    yield from emit(
        ctx,
        GateClosed(
            location=location,
            omen=closed_omen,
            doom_before=doom_before,
            doom_after=ctx.state.doom,
            omen_matched=omen_matched,
            rumor_cleared_id=rumor_cleared,
        ),
    )
    return True


class GameEngine:
    """Drives a generator-based game session one Ask at a time, with deterministic answer replay."""

    def __init__(self, ctx: GameCtx, root_gen: Generator[Ask, Answer, Any]) -> None:
        self.ctx = ctx
        self._gen: Generator[Ask, Answer, Any] | None = root_gen
        self.current_ask: Ask | None = None
        self.finished: bool = False
        if self.ctx.answer_history:
            self._replay(self.ctx.answer_history)

    def start(self) -> Ask | None:
        if self.current_ask is None and not self.finished and self._gen is not None:
            return self._advance(None)
        return self.current_ask

    def answer(self, reply: Answer) -> Ask | None:
        if self.finished or self._gen is None:
            return None
        ask_kind = self.current_ask.kind if self.current_ask else "none"
        self.ctx.answer_history.append((ask_kind, reply))
        return self._advance(reply)

    def _advance(self, send_val: Answer) -> Ask | None:
        assert self._gen is not None
        try:
            self.current_ask = self._gen.send(send_val)
            return self.current_ask
        except StopIteration:
            self.current_ask = None
            self.finished = True
            return None

    def _replay(self, history: list[tuple[str, Answer]]) -> None:
        pending = list(history)
        self.ctx.answer_history = []
        self._advance(None)
        for _kind, ans in pending:
            if self.finished:
                break
            self.ctx.answer_history.append((_kind, ans))
            self._advance(ans)

    @property
    def state(self) -> GameState:
        return self.ctx.state
