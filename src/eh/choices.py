from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ChoiceOption:
    id: str
    label_ru: str


@dataclass(frozen=True)
class AskChoice:
    prompt_ru: str
    options: tuple[ChoiceOption, ...]
    kind: str = "choice"


@dataclass(frozen=True)
class AskYesNo:
    prompt_ru: str
    yes_label_ru: str = "Да"
    no_label_ru: str = "Нет"
    kind: str = "yes_no"


@dataclass(frozen=True)
class AskDieReroll:
    prompt_ru: str
    skill: str
    purpose: str
    rolls: tuple[int, ...]
    success_faces: tuple[int, ...]
    clues_count: int
    needed: int = 1
    free_reroll_source: str | None = None
    can_cigarette_case: bool = False
    dice_breakdown_ru: str = ""
    kind: str = "reroll_die"


Ask = AskChoice | AskYesNo | AskDieReroll
Answer = Any
