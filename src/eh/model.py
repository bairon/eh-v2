from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Skill = Literal["lore", "influence", "observation", "strength", "will"]
SpaceType = Literal["city", "wild", "sea"]
GameStatus = Literal["ongoing", "won", "defeat"]

OMEN_TRACK: tuple[str, str, str, str] = ("green", "blue", "red", "blue")
OMEN_RU: dict[str, str] = {
    "green": "зелёное (комета)",
    "blue": "синее (звёзды)",
    "red": "красное (затмение)",
}
SKILL_RU: dict[str, str] = {
    "lore": "знание",
    "influence": "влияние",
    "observation": "наблюдение",
    "strength": "сила",
    "will": "воля",
}


@dataclass(frozen=True)
class BoardLocation:
    id: str
    name_ru: str
    space: SpaceType
    train: tuple[str, ...] = ()
    ship: tuple[str, ...] = ()
    uncharted: tuple[str, ...] = ()

    def neighbors(self) -> dict[str, str]:
        """Return neighbor_id -> route_type ('train' | 'ship' | 'uncharted')."""
        out: dict[str, str] = {}
        for loc in self.train:
            out[loc] = "train"
        for loc in self.ship:
            out.setdefault(loc, "ship")
        for loc in self.uncharted:
            out.setdefault(loc, "uncharted")
        return out


@dataclass(frozen=True)
class MonsterDef:
    id: str
    name_ru: str
    horror: int
    damage: int
    toughness: int
    will_mod: int = 0
    strength_mod: int = 0
    special: str = ""
    reckoning: str = ""
    is_epic: bool = False


@dataclass
class BoardMonster:
    instance_id: str
    monster_id: str
    location: str
    toughness_left: int


@dataclass
class Gate:
    location: str
    omen: str


@dataclass
class ClueOnBoard:
    clue_id: str
    location: str


@dataclass(frozen=True)
class SpellDef:
    id: str
    name_ru: str
    phase: Literal["action", "contact", "combat", "sanity_loss"]
    skill: Skill
    skill_mod: int = 0
    description_ru: str = ""
    flip_penalty_ru: str = ""


@dataclass(frozen=True)
class InvestigatorDef:
    id: str
    name_ru: str
    title_ru: str
    start_location: str
    hp: int
    max_hp: int
    sanity: int
    max_sanity: int
    skills: dict[str, int]
    starting_clues: tuple[str, ...] = ()
    starting_assets: tuple[str, ...] = ()
    starting_spells: tuple[str, ...] = ()
    ability_ru: str = ""
    female: bool = False
    special: str = ""


@dataclass(frozen=True)
class ArtifactDef:
    id: str
    name_ru: str
    description_ru: str = ""
    double_sixes: bool = False
    ignore_monsters: bool = False
    sanity_protection: bool = False
    other_world_bonus: int = 0
    gate_closed_bonus_clue: bool = False
    combat_will_bonus: int = 0
    combat_strength_bonus: int = 0


@dataclass(frozen=True)
class AssetDef:
    id: str
    name_ru: str
    classification: str
    cost: int
    description_ru: str = ""
    combat_strength_bonus: int = 0
    combat_will_bonus: int = 0
    skill_bonus: tuple[tuple[str, int], ...] = ()
    special: str = ""


@dataclass(frozen=True)
class ConditionDef:
    id: str
    name_ru: str
    kind: Literal["boon", "bane", "obstacle"]
    description_ru: str = ""
    reckoning_ru: str = ""


@dataclass
class RumorState:
    id: str
    name_ru: str
    location: str | None = None
    contact_kind: str = ""  # "mu_portal" | "observation_spend_clues" | "spend_clues" | "will_remove_token"
    tokens: int = 0
    gate_close_forbidden: bool = False
    epic_monster_id: str | None = None
    clues_needed: int = 1
    on_zero_doom_per_gate: bool = False
    on_zero_doom: int = 0
    how_to_solve_ru: str = ""
    effect_ru: str = ""


@dataclass
class MysteryState:
    id: str
    title_ru: str
    kind: Literal[
        "tunguska_elder",
        "clue_on_gain",
        "gate_match_omen",
        "true_name",
        "monster_hunt",
        "yog_gate_seal",
        "yog_spell_cast",
    ]
    tokens_needed: int = 1
    elder_tokens: int = 0
    clue_tokens: int = 0
    token_location: str | None = None
    solved: bool = False
    special: str = ""
    counter_tokens: int = 0


@dataclass
class Investigator:
    id: str
    name_ru: str
    title_ru: str
    location: str
    hp: int
    max_hp: int
    sanity: int
    max_sanity: int
    skills: dict[str, int]
    female: bool = False
    skill_bonuses: dict[str, int] = field(default_factory=dict)  # persistent improvements (0..+1)
    clues: list[str] = field(default_factory=list)
    focus: int = 0
    tickets: list[str] = field(default_factory=list)  # "train" | "ship"
    assets: list[str] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)
    spells: list[str] = field(default_factory=list)
    flipped_spells: list[str] = field(default_factory=list)
    spell_uses_this_round: set[str] = field(default_factory=set)
    conditions: list[str] = field(default_factory=list)
    rabbit_foot_used_round: int = 0
    cigarette_case_used: bool = False
    statue_used_round: int = 0
    investigator_reroll_used_round: int = 0
    ally_reroll_used_round: int = 0
    combat_spell_bonus: int = 0
    ship_move_used_round: int = 0
    bonus_damage_soak_round: int = 0

    def skill_value(self, skill: str, extra_bonus: int = 0) -> int:
        imp = self.skill_bonuses.get(skill, 0)
        return max(1, self.skills.get(skill, 1) + imp + extra_bonus)

    def has_asset(self, asset_id: str) -> bool:
        return asset_id in self.assets

    def has_artifact(self, artifact_id: str) -> bool:
        return artifact_id in self.artifacts

    def has_condition(self, kind_or_id: str) -> bool:
        return kind_or_id in self.conditions


@dataclass
class GameState:
    seed: int
    ancient_id: str
    ancient_name_ru: str
    doom: int
    max_doom: int
    omen_index: int
    elder_tokens_on_omen: int
    mysteries_to_win: int
    inv: Investigator | None = None
    investigators: list[Investigator] = field(default_factory=list)
    active_investigator_index: int = 0
    lead_index: int = 0
    difficulty: str = "normal"
    gates: list[Gate] = field(default_factory=list)
    monsters: list[BoardMonster] = field(default_factory=list)
    clues_on_board: list[ClueOnBoard] = field(default_factory=list)
    reserve_assets: list[str] = field(default_factory=list)
    asset_deck: list[str] = field(default_factory=list)
    artifact_deck: list[str] = field(default_factory=list)
    spell_deck: list[str] = field(default_factory=list)
    clue_bank: list[str] = field(default_factory=list)
    monster_pool: list[str] = field(default_factory=list)
    mythos_stage_decks: dict[int, list[str]] = field(default_factory=dict)
    mythos_deck: list[str] = field(default_factory=list)
    discard_mythos: list[str] = field(default_factory=list)
    expedition_location: str = "tunguska"
    active_mystery: MysteryState | None = None
    pending_mysteries: list[MysteryState] = field(default_factory=list)
    rumor: RumorState | None = None
    half_ic_count: int = 1
    monster_limit: int = 4
    elder_tokens_on_ancient: int = 0
    investigators_lost: int = 0
    round_number: int = 1
    phase: str = "setup"
    remaining_actions: int = 2
    used_actions: set[str] = field(default_factory=set)
    free_move_used_this_turn: bool = False
    rest_forbidden: bool = False
    reserve_forbidden: bool = False
    encounter_done: bool = False
    ignored_monsters_this_encounter: bool = False
    combat_cleared_bonus_contact: bool = False
    monster_seq: int = 0
    clue_seq: int = 0
    spell_seq: int = 0
    solved_mysteries: list[str] = field(default_factory=list)
    status: GameStatus = "ongoing"
    end_reason_ru: str = ""
    log: list[str] = field(default_factory=list)
    last_outcome: str = ""

    def __post_init__(self) -> None:
        if self.inv is not None and not self.investigators:
            self.investigators.append(self.inv)
        if self.investigators:
            if self.active_investigator_index >= len(self.investigators):
                self.active_investigator_index = 0
            if self.lead_index >= len(self.investigators):
                self.lead_index = 0
            self.inv = self.investigators[self.active_investigator_index]

    def set_active_investigator(self, index: int) -> Investigator:
        self.active_investigator_index = index % len(self.investigators)
        self.inv = self.investigators[self.active_investigator_index]
        return self.inv

    @property
    def lead_investigator(self) -> Investigator:
        return self.investigators[self.lead_index]

    @property
    def is_solo(self) -> bool:
        return len(self.investigators) <= 1

    @property
    def omen(self) -> str:
        return OMEN_TRACK[self.omen_index % len(OMEN_TRACK)]
