from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# --- Lifecycle & Phase ---
@dataclass(frozen=True)
class GameStarted:
    seed: int
    ancient_name_ru: str
    investigator_name_ru: str
    start_location: str


@dataclass(frozen=True)
class RoundStarted:
    round_number: int


@dataclass(frozen=True)
class InvestigatorTurnStarted:
    investigator_id: str
    investigator_name_ru: str
    is_lead: bool
    phase: str


@dataclass(frozen=True)
class LeadTokenPassed:
    from_investigator: str
    to_investigator: str


@dataclass(frozen=True)
class ItemsTraded:
    from_investigator: str
    to_investigator: str
    summary: str


@dataclass(frozen=True)
class InvestigatorReplaced:
    old_name_ru: str
    new_name_ru: str


@dataclass(frozen=True)
class PhaseEntered:
    phase: str


# --- Actions ---
@dataclass(frozen=True)
class ActionPhaseStarted:
    remaining_actions: int


@dataclass(frozen=True)
class MoveAttempted:
    from_location: str
    to_location: str
    route_type: str
    spent_ticket: str | None


@dataclass(frozen=True)
class Moved:
    from_location: str
    to_location: str
    route_type: str
    spent_ticket: str | None


@dataclass(frozen=True)
class Rested:
    hp_before: int
    hp_after: int
    max_hp: int
    sanity_before: int
    sanity_after: int
    max_sanity: int
    focus_after: int


@dataclass(frozen=True)
class RestCompleted:
    source: str  # "rest" | "special_action"


@dataclass(frozen=True)
class TravelPrepared:
    ticket: str


@dataclass(frozen=True)
class AcquireAssetsStarted:
    successes: int


@dataclass(frozen=True)
class AssetAcquired:
    asset_id: str
    cost: int


@dataclass(frozen=True)
class ActionCompleted:
    action: str
    summary: str


@dataclass(frozen=True)
class ActionsSkipped:
    investigator_name_ru: str


@dataclass(frozen=True)
class ActionPhaseEnded:
    investigator_id: str


# --- Skill Checks & Rerolls ---
@dataclass
class BeforeSkillTest:
    skill: str
    base_dice: int
    modifier: int
    success_faces: tuple[int, ...]
    purpose: str
    allow_clue_reroll: bool = True
    allow_free_reroll: bool = True
    allow_cigarette_case: bool = True
    bonus_dice: int = 0
    context_tag: str = ""
    other_world: bool = False
    bonus_sources: list[str] = field(default_factory=list)

    def add_bonus(self, amount: int, source_ru: str) -> None:
        if amount != 0:
            self.bonus_dice += amount
            sign = "+" if amount > 0 else ""
            self.bonus_sources.append(f"{source_ru} ({sign}{amount})")

    @property
    def dice_pool(self) -> int:
        return max(1, self.base_dice + self.modifier + self.bonus_dice)


@dataclass(frozen=True)
class SkillTestRolled:
    skill: str
    purpose: str
    dice_pool: int
    rolls: tuple[int, ...]
    successes: int
    needed: int
    passed: bool
    success_faces: tuple[int, ...]
    can_reroll: bool
    dice_breakdown_ru: str = ""


@dataclass(frozen=True)
class DieRerolled:
    skill: str
    purpose: str
    die_index: int
    old_value: int
    new_value: int
    cost_type: str  # "clue"
    clue_id: str | None
    rolls_after: tuple[int, ...]
    successes_after: int


@dataclass(frozen=True)
class SkillTestFinished:
    skill: str
    purpose: str
    rolls: tuple[int, ...]
    successes: int
    needed: int
    passed: bool
    rerolls_count: int


# --- Combat ---
@dataclass(frozen=True)
class CombatStarted:
    monster_instance_id: str
    monster_name_ru: str


@dataclass(frozen=True)
class HorrorChecked:
    monster_name_ru: str
    passed: bool
    lost_sanity: int
    defeated_by_special: bool


@dataclass(frozen=True)
class StrengthChecked:
    monster_name_ru: str
    successes: int
    damage_taken: int
    monster_defeated: bool
    hp_left: int


@dataclass(frozen=True)
class MonsterDefeated:
    monster_instance_id: str
    monster_id: str
    monster_name_ru: str
    location: str


@dataclass(frozen=True)
class CombatEnded:
    monster_name_ru: str
    monster_defeated: bool
    bonus_contact_granted: bool


# --- Contacts & Gates ---
@dataclass(frozen=True)
class LocationContactResolved:
    location: str
    space: str
    passed: bool
    summary: str


@dataclass(frozen=True)
class SearchContactResolved:
    location: str
    passed: bool
    summary: str


@dataclass(frozen=True)
class OtherWorldContactStarted:
    location: str
    is_mu_portal: bool


@dataclass
class BeforeCloseGate:
    location: str
    blocked: bool = False
    block_reason_ru: str = ""
    is_mu_portal: bool = False


@dataclass(frozen=True)
class GateClosed:
    location: str
    omen: str
    doom_before: int
    doom_after: int
    omen_matched: bool
    rumor_cleared_id: str | None = None


@dataclass(frozen=True)
class ExpeditionContactResolved:
    location: str
    passed: bool
    summary: str


@dataclass(frozen=True)
class MysteryContactResolved:
    mystery_id: str
    summary: str


@dataclass(frozen=True)
class RumorContactResolved:
    rumor_id: str
    solved: bool
    summary: str


# --- Mythos, Omen & Reckoning ---
@dataclass(frozen=True)
class OmenAdvanced:
    new_index: int
    symbol: str
    doom_added: int
    elder_token_triggered: bool


@dataclass(frozen=True)
class ReckoningStarted:
    round_number: int


@dataclass(frozen=True)
class MonsterReckoned:
    monster_name_ru: str
    summary: str


@dataclass(frozen=True)
class MonsterSurge:
    monsters_spawned: int
    reason: str


@dataclass(frozen=True)
class AncientOneAwakened:
    ancient_id: str
    title_ru: str
    story_ru: str


@dataclass(frozen=True)
class MythosCardPeeked:
    card_id: str
    name_ru: str


@dataclass(frozen=True)
class AncientOneReckoned:
    ancient_name_ru: str
    summary: str


@dataclass(frozen=True)
class RumorReckoned:
    rumor_name_ru: str
    summary: str


@dataclass(frozen=True)
class ConditionReckoned:
    condition_id: str
    summary: str


@dataclass(frozen=True)
class ConditionRecoveryChecked:
    condition_id: str
    die: int
    needed: str
    passed: bool
    context: str  # "отдых" | "особое действие"


@dataclass(frozen=True)
class MythosCardDrawn:
    card_id: str
    name_ru: str
    stage: int


@dataclass(frozen=True)
class MythosResolved:
    card_id: str
    name_ru: str
    summary: str


# --- State Changes ---
@dataclass(frozen=True)
class DoomChanged:
    old: int
    new: int
    max_doom: int
    reason: str


@dataclass(frozen=True)
class HealthChanged:
    old: int
    new: int
    max_hp: int
    reason: str


@dataclass(frozen=True)
class SanityChanged:
    old: int
    new: int
    max_sanity: int
    reason: str


@dataclass(frozen=True)
class ClueGained:
    clue_id: str
    source: str


@dataclass(frozen=True)
class ClueSpent:
    clue_id: str
    purpose: str


@dataclass(frozen=True)
class FocusGained:
    delta: int
    source: str


@dataclass(frozen=True)
class AssetGained:
    asset_id: str
    name_ru: str
    source: str


@dataclass(frozen=True)
class AssetDiscarded:
    asset_id: str
    name_ru: str
    reason: str


@dataclass(frozen=True)
class ArtifactGained:
    artifact_id: str
    name_ru: str
    source: str


@dataclass(frozen=True)
class ConditionGained:
    condition_id: str
    name_ru: str
    source: str


@dataclass(frozen=True)
class ConditionDiscarded:
    condition_id: str
    name_ru: str
    reason: str


@dataclass(frozen=True)
class SpellDiscarded:
    spell_id: str
    name_ru: str
    reason: str


@dataclass(frozen=True)
class MonsterSpawned:
    monster_instance_id: str
    monster_id: str
    monster_name_ru: str
    location: str


@dataclass(frozen=True)
class ClueSpawned:
    clue_id: str
    location: str


@dataclass(frozen=True)
class GateOpened:
    location: str
    omen: str


@dataclass(frozen=True)
class RumorStarted:
    rumor_id: str
    name_ru: str
    location: str | None
    replaced_rumor_id: str | None = None


@dataclass(frozen=True)
class RumorEnded:
    rumor_id: str
    name_ru: str
    solved: bool
    reason: str


@dataclass(frozen=True)
class MysteryTokenPlaced:
    mystery_id: str
    location: str | None
    clue_id: str | None = None


@dataclass(frozen=True)
class MysteryProgressed:
    mystery_id: str
    title_ru: str
    current: int
    needed: int


@dataclass(frozen=True)
class MysterySolved:
    mystery_id: str
    title_ru: str
    solved_count: int
    needed_total: int


@dataclass(frozen=True)
class InvestigatorDefeated:
    cause: str
    reason: str


@dataclass(frozen=True)
class GameEnded:
    result: str  # "won" | "defeat"
    reason_ru: str


@dataclass(frozen=True)
class NoteEvent:
    text_ru: str


@dataclass(frozen=True)
class SkillImproved:
    skill: str
    old_bonus: int
    new_bonus: int
    source: str


@dataclass(frozen=True)
class SpellGained:
    spell_id: str
    name_ru: str
    source: str


@dataclass(frozen=True)
class SpellCast:
    spell_id: str
    name_ru: str
    phase: str
    passed: bool
    summary: str


@dataclass(frozen=True)
class SpellFlipped:
    spell_id: str
    name_ru: str
    flipped_now: bool


@dataclass(frozen=True)
class FreeDieReroll:
    skill: str
    die_index: int
    old_value: int
    new_value: int
    source: str


@dataclass(frozen=True)
class MonsterDamaged:
    monster_instance_id: str
    monster_name_ru: str
    damage: int
    defeated: bool


@dataclass
class BeforeConditionGain:
    condition_id: str
    blocked: bool = False
    block_reason_ru: str = ""


@dataclass
class BeforeSanityLoss:
    amount: int
    reason: str
    reduced_by: int = 0
    source_ru: str = ""


Event = Any
