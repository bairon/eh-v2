from __future__ import annotations

from ..model import BoardLocation


def _loc(
    id_: str,
    name_ru: str,
    space: str,
    train: tuple[str, ...] = (),
    ship: tuple[str, ...] = (),
    uncharted: tuple[str, ...] = (),
) -> BoardLocation:
    return BoardLocation(id=id_, name_ru=name_ru, space=space, train=train, ship=ship, uncharted=uncharted)  # type: ignore[arg-type]


# All 36 locations and reciprocal train/ship/uncharted routes verified from eh/locations.properties
BOARD_LOCATIONS: tuple[BoardLocation, ...] = (
    _loc("location01", "Аляска", "city", ship=("sanfrancisco", "location19"), uncharted=("location04",)),
    _loc("location02", "Тихий океан (запад)", "sea", ship=("tokyo", "sanfrancisco")),
    _loc("location03", "Южная часть Тихого океана", "sea", ship=("buenosaires", "sydney")),
    _loc("location04", "Северо-Западная глушь", "wild", uncharted=("location01", "location05")),
    _loc("location05", "Средний Запад", "city", train=("sanfrancisco", "arkham"), uncharted=("location04",)),
    _loc("location06", "Центральная Америка", "city", train=("sanfrancisco", "arkham", "location07")),
    _loc("location07", "Панама", "city", train=("location06",), ship=("sanfrancisco", "buenosaires", "location08"), uncharted=("amazon",)),
    _loc("location08", "Карибское море", "sea", ship=("arkham", "buenosaires", "location07", "location10")),
    _loc("location09", "Гренландия", "wild", ship=("arkham",)),
    _loc("location10", "Западная Африка", "wild", ship=("rome", "location08", "location15"), uncharted=("pyramids",)),
    _loc("location11", "Южная Атлантика", "sea", ship=("buenosaires", "location15")),
    _loc("location12", "Море Уэдделла", "sea", ship=("buenosaires", "antarctica")),
    _loc("location13", "Северное море", "sea", ship=("london",)),
    _loc("location14", "Восточная Европа", "city", train=("london", "rome", "istanbul", "location16")),
    _loc("location15", "Южная Африка", "city", ship=("location10", "location11", "location17", "location18"), uncharted=("africa",)),
    _loc("location16", "Западная Сибирь", "city", train=("istanbul", "tunguska", "location14")),
    _loc("location17", "Индия", "city", train=("istanbul", "shanghai"), ship=("location15", "location20"), uncharted=("himalayas",)),
    _loc("location18", "Индийский океан", "sea", ship=("sydney", "location15")),
    _loc("location19", "Дальний Восток", "wild", train=("shanghai", "tunguska"), ship=("tokyo", "location01")),
    _loc("location20", "Юго-Восточная Азия", "city", ship=("shanghai", "tokyo", "sydney", "location17")),
    _loc("location21", "Австралийская глушь", "wild", uncharted=("sydney",)),
    _loc("rome", "Рим", "city", train=("london", "istanbul", "location14"), ship=("london", "pyramids", "location10")),
    _loc("london", "Лондон", "city", train=("location14", "rome"), ship=("arkham", "rome", "location13")),
    _loc("istanbul", "Стамбул", "city", train=("rome", "pyramids", "location16", "location17", "location14")),
    _loc("buenosaires", "Буэнос-Айрес", "city", ship=("location03", "location07", "location08", "location11", "location12"), uncharted=("amazon",)),
    _loc("arkham", "Аркхэм", "city", train=("location05", "location06"), ship=("london", "location08", "location09")),
    _loc("sanfrancisco", "Сан-Франциско", "city", train=("location05", "location06"), ship=("location01", "location02", "location07")),
    _loc("antarctica", "Антарктика", "sea", ship=("sydney", "location12")),
    _loc("tunguska", "Тунгуска", "wild", train=("location16", "location19")),
    _loc("tokyo", "Токио", "city", ship=("shanghai", "location02", "location19", "location20")),
    _loc("pyramids", "Пирамиды", "wild", train=("istanbul",), ship=("rome",), uncharted=("africa", "location10")),
    _loc("himalayas", "Гималаи", "wild", uncharted=("shanghai", "location17")),
    _loc("africa", "Сердце Африки", "wild", uncharted=("pyramids", "location15")),
    _loc("sydney", "Сидней", "city", ship=("antarctica", "location03", "location18", "location20"), uncharted=("location21",)),
    _loc("amazon", "Амазонка", "wild", uncharted=("buenosaires", "location07")),
    _loc("shanghai", "Шанхай", "city", train=("location17", "location19"), ship=("tokyo", "location20"), uncharted=("himalayas",)),
)

LOCATIONS_BY_ID: dict[str, BoardLocation] = {loc.id: loc for loc in BOARD_LOCATIONS}
LOCATION_IDS: tuple[str, ...] = tuple(loc.id for loc in BOARD_LOCATIONS)
CITY_IDS: tuple[str, ...] = tuple(loc.id for loc in BOARD_LOCATIONS if loc.space == "city")
SEA_IDS: tuple[str, ...] = tuple(loc.id for loc in BOARD_LOCATIONS if loc.space == "sea")
WILD_IDS: tuple[str, ...] = tuple(loc.id for loc in BOARD_LOCATIONS if loc.space == "wild")
EXPEDITION_LOCATIONS: tuple[str, ...] = ("tunguska", "amazon", "himalayas", "pyramids")
# Official Eldritch Horror core game board has exactly 9 printed portal spaces, all in named cities (portals.properties)
GATE_SPAWN_LOCATIONS: tuple[str, ...] = (
    "sydney",
    "buenosaires",
    "london",
    "shanghai",
    "arkham",
    "sanfrancisco",
    "tokyo",
    "istanbul",
    "rome",
)
PORTAL_OMEN_BY_LOCATION: dict[str, str] = {
    "sydney": "red",
    "buenosaires": "blue",
    "london": "blue",
    "shanghai": "red",
    "arkham": "red",
    "sanfrancisco": "green",
    "tokyo": "blue",
    "istanbul": "green",
    "rome": "red",
}

# Geographic (x, y) coordinates on a 1000x560 SVG board matching official Eldritch Horror game-field.png
BOARD_COORDS: dict[str, tuple[int, int]] = {
    # North America
    "location01": (76, 140),       # Аляска
    "location04": (192, 146),      # Северо-Западная глушь
    "sanfrancisco": (148, 248),    # Сан-Франциско
    "location02": (58, 282),       # Тихий океан (запад)
    "location05": (232, 212),      # Средний Запад
    "arkham": (326, 186),          # Аркхэм
    "location06": (206, 286),      # Центральная Америка
    "location08": (290, 268),      # Карибское море
    "location07": (252, 352),      # Панама
    "amazon": (332, 392),          # Амазонка
    # South America & South Pacific
    "buenosaires": (342, 474),     # Буэнос-Айрес
    "location03": (122, 452),      # Южная часть Тихого океана
    # Europe & North Atlantic
    "location09": (342, 114),      # Гренландия
    "london": (420, 170),          # Лондон
    "location13": (500, 100),      # Северное море
    "rome": (486, 238),            # Рим
    "location14": (558, 160),      # Восточная Европа
    "istanbul": (622, 224),       # Стамбул
    # Africa & South Atlantic / Antarctica
    "location10": (426, 298),      # Западная Африка
    "pyramids": (546, 294),        # Пирамиды
    "africa": (544, 378),          # Сердце Африки
    "location11": (440, 470),      # Южная Атлантика
    "location15": (572, 466),      # Южная Африка
    "location12": (394, 532),      # Море Уэдделла
    "antarctica": (636, 532),     # Антарктика
    # Asia & Oceania
    "location16": (690, 158),      # Западная Сибирь
    "tunguska": (772, 178),        # Тунгуска
    "location19": (856, 156),      # Дальний Восток
    "tokyo": (936, 276),           # Токио
    "shanghai": (802, 294),        # Шанхай
    "himalayas": (734, 260),       # Гималаи
    "location17": (678, 322),      # Индия
    "location20": (808, 374),      # Юго-Восточная Азия
    "location18": (730, 452),      # Индийский океан
    "location21": (888, 400),      # Австралийская глушь
    "sydney": (924, 480),          # Сидней
}
