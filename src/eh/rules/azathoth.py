from __future__ import annotations

from ..events import GameEnded
from ..rules.ancients import make_ancient_mysteries, register_ancient_triggers
from ..model import MysteryState


def register_azathoth_triggers(bus) -> None:
    register_ancient_triggers(bus)


def make_azathoth_mysteries(true_name_location: str = "tokyo", half_ic_count: int = 1) -> list[MysteryState]:
    import random
    return make_ancient_mysteries("azathoth", random.Random(0), half_ic_count=half_ic_count, true_name_location=true_name_location)
