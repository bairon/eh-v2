from __future__ import annotations

from ..engine import GameCatalog
from ..model import ArtifactDef, AssetDef, ConditionDef, MonsterDef
from .investigators import INVESTIGATORS_BY_ID
from .spells import SPELLS


MONSTERS: tuple[MonsterDef, ...] = (
    # Cultists (Azathoth default 1/1/1; ancient-specific overrides handled in combat/reckoning triggers)
    MonsterDef("cultist", "Культист", horror=1, damage=1, toughness=1, special="cultist_azathoth"),
    MonsterDef("ghoul", "Гуль", horror=1, damage=1, toughness=1),
    MonsterDef("skeleton", "Скелет", horror=1, damage=1, toughness=2),
    MonsterDef("goat_spawn", "Отпрыск козы", horror=1, damage=2, toughness=2),
    MonsterDef("warlock", "Варлок", horror=1, damage=2, toughness=2, will_mod=-1, reckoning="warlock_hex"),
    MonsterDef("wraith", "Дух", horror=2, damage=1, toughness=2),
    MonsterDef("riot", "Бунт", horror=2, damage=1, toughness=3),
    MonsterDef("star_spawn", "Звёздное отродье", horror=2, damage=2, toughness=2),
    MonsterDef("vampire", "Вампир", horror=2, damage=2, toughness=3, reckoning="move_to_city"),
    MonsterDef("hound", "Гончая Тиндалоса", horror=2, damage=2, toughness=2, reckoning="hunt_nearest"),
    MonsterDef("deep_one", "Глубоководный", horror=1, damage=2, toughness=2),
    MonsterDef("high_priest", "Верховный жрец", horror=2, damage=2, toughness=2, will_mod=-1, reckoning="warlock_hex"),
)

MONSTER_POOL_IDS: tuple[str, ...] = (
    "cultist", "cultist", "cultist", "cultist",
    "ghoul", "skeleton", "goat_spawn", "warlock",
    "wraith", "riot", "star_spawn", "vampire", "hound", "deep_one", "high_priest",
)

ASSETS: tuple[AssetDef, ...] = (
    AssetDef("asset01", "Учёный-оккультист", "ally", 2, "+1 к Знанию и бесплатный переброс в проверках Знания", skill_bonus=(("lore", 1),)),
    AssetDef("asset02", "Рыболовная сеть", "item", 2, "-1 урон от монстров (мин 1)", special="net_reduce_damage"),
    AssetDef("asset03", "Дорогая одежда", "item", 2, "Каждая 6 при покупке активов считается за 2 успеха", special="fine_clothes"),
    AssetDef("asset04", "Карантинная служба", "service", 4, "При взятии: все монстры в вашей локации теряют 4 здоровья", special="immediate_quarantine"),
    AssetDef("asset05", "Частная клиника", "service", 2, "При взятии: полное восстановление здоровья и рассудка", special="immediate_heal_full"),
    AssetDef("asset06", "Радиограмма", "service", 1, "При взятии: получить 1 улику", special="immediate_gain_clue"),
    AssetDef("asset07", "Оккультные рукописи", "item-tome", 1, "+1 кубик при чтении заклинаний (Знание)", special="arcane_manuscripts"),
    AssetDef("asset08", "Портсигар", "trinket", 2, "1 раз за партию: сбросьте, добавив +1 кубик в любую проверку", special="cigarette_case"),
    AssetDef("asset09", "Кроличья лапка", "trinket", 1, "1 раз за раунд: бесплатный переброс 1 кубика в любой проверке", special="rabbit_foot"),
    AssetDef("asset10", "Вор-домушник", "ally", 1, "Особое действие: бросок 1 кубика, при 5-6 взять дешёвый актив, затем сбросить", special="cat_burglar"),
    AssetDef("asset12", "Личный помощник", "ally", 2, "+1 к Влиянию и бесплатный переброс Влияния", skill_bonus=(("influence", 1),)),
    AssetDef("asset14", "Частный детектив", "ally", 2, "+1 к Наблюдению и бесплатный переброс Наблюдения", skill_bonus=(("observation", 1),)),
    AssetDef("asset15", "Телохранитель", "ally", 2, "+1 к Силе и бесплатный переброс Силы", skill_bonus=(("strength", 1),)),
    AssetDef("asset16", "Ватиканский миссионер", "ally", 2, "+1 к Воле и бесплатный переброс Воли", skill_bonus=(("will", 1),)),
    AssetDef("asset17", "Сумеречный серебряный ритуал", "service", 3, "При взятии: безысходность -1", special="immediate_doom_1"),
    AssetDef("asset18", "Убежище", "service", 2, "При взятии: сбросить 1 состояние", special="immediate_discard_cond"),
    AssetDef("asset19", "Чартерский рейс", "service", 1, "При взятии: бесплатный перелёт в любую локацию мира", special="immediate_charter_flight"),
    AssetDef("asset20", "Библия короля Якова", "item-tome", 2, "При отдыхе восстановите +1 рассудок", special="king_james_bible"),
    AssetDef("asset21", "Шкатулка с секретом", "trinket", 3, "При отдыхе: Наблюдение - 2; при успехе сбросьте и возьмите 1 артефакт", special="puzzle_box"),
    AssetDef("asset22", "Бинты", "item", 1, "При потере здоровья: можно сбросить, уменьшив потерю на 2", special="bandages"),
    AssetDef("asset23", "Виски", "item", 1, "При потере рассудка: можно сбросить, уменьшив потерю на 2", special="whiskey"),
    AssetDef("asset24", "Двуствольный дробовик", "item-weapon", 4, "+4 кубика в бою (сила); каждая 6 в бою считается за 2 успеха", combat_strength_bonus=4, special="shotgun_double_six"),
    AssetDef("asset25", "Топор", "item-weapon", 4, "+2 кубика в бою (сила)", combat_strength_bonus=2),
    AssetDef("asset26", "Кнут", "item-weapon", 1, "+1 кубик в бою (сила)", combat_strength_bonus=1),
    AssetDef("asset27", "Динамит", "item-weapon", 3, "Особое действие: 3 урона каждому монстру в локации, сбросить", special="dynamite"),
    AssetDef("asset28", "Знахарь", "ally", 3, "При отдыхе: дополнительно +1 здоровье или сбросить Проклятие", special="witch_doctor"),
    AssetDef("asset29", "Святой крест", "item", 2, "+2 кубика в бою (воля)", combat_will_bonus=2),
    AssetDef("asset31", "Кинжал душ", "item-weapon-magical", 2, "+1 воля и +2 сила в бою", combat_strength_bonus=2, combat_will_bonus=1),
    AssetDef("asset32", "Дерринджер", "trinket-weapon", 1, "+1 кубик в бою (сила)", combat_strength_bonus=1),
    AssetDef("asset33", "Керосин", "item", 1, "В бою: можно сбросить, чтобы получить +5 кубиков Силы в одной проверке", special="kerosene_discard"),
    AssetDef("asset34", "Исследователь Ложи", "ally", 3, "При победе над монстром: +1 рассудок и +1 улика", special="lodge_researcher"),
    AssetDef("asset35", "Защитный амулет", "item", 1, "+1 кубик в бою (воля)", combat_will_bonus=1),
    AssetDef("asset36", "Пистолет 45-го калибра", "item-weapon", 2, "+3 кубика в бою (сила)", combat_strength_bonus=3),
    AssetDef("asset37", "Револьвер 38-го калибра", "item-weapon", 1, "+2 кубика в бою (сила)", combat_strength_bonus=2),
    AssetDef("asset38", "Святая вода", "item-magical", 2, "Особое действие: Благословение и сбросить; или в бою +5 сила/воля и сбросить", combat_strength_bonus=5, combat_will_bonus=5, special="holy_water"),
    AssetDef("asset39", "Городской проводник", "ally", 4, "+1 кубик ко всем проверкам навыков в городе", special="urban_guide"),
    AssetDef("asset40", "Карманные часы", "trinket", 1, "Вас нельзя задержать (иммунитет к Заключению)", special="pocket_watch"),
)

ARTIFACTS: tuple[ArtifactDef, ...] = (
    ArtifactDef("artifact01", "Талоны Ттка", "Особое действие: Знание -> 3 урона монстру в локации за 1 рассудок"),
    ArtifactDef("artifact02", "Шкатулка врат", "+1 кубик в Ином мире; при закрытии врат +1 улика", other_world_bonus=1, gate_closed_bonus_clue=True),
    ArtifactDef("artifact03", "Флейта Внешних богов", "Особое действие: -2 здоровье и -2 рассудка -> победить всех монстров в локации"),
    ArtifactDef("artifact04", "Серебряный ключ", "Трата улик в тайнах требует на 1 улику меньше"),
    ArtifactDef("artifact05", "Рубин Р'льеха", "Особое действие: 1 доп. действие за 1 рассудок"),
    ArtifactDef("artifact06", "Бледная маска", "Контакт в локации без монстров", ignore_monsters=True),
    ArtifactDef("artifact07", "Некрономикон", "Особое действие: Знание -> получить заклинание"),
    ArtifactDef("artifact08", "De Vermis Mysteriis", "Особое действие: Знание -> улучшить 1 навык на выбор"),
    ArtifactDef("artifact09", "Cultes des Goules", "Особое действие: -1 рассудок -> получить 1 улику"),
    ArtifactDef("artifact10", "Меч святого Иеронима", "+2 воля и +3 сила в бою", combat_will_bonus=2),
    ArtifactDef("artifact11", "Молниемет", "+5 сила в бою; особое действие: -1 HP всем монстрам в локации"),
    ArtifactDef("artifact12", "Контейнер мозга Ми-го", "Особое действие: переместиться в соседнюю локацию"),
    ArtifactDef("artifact13", "Причудливая статуя", "При взятии: +1 улика; 1 раз за раунд защищает от потери 1 рассудка", sanity_protection=True),
    ArtifactDef("artifact14", "Бокал Мортлана", "Каждая 6 в проверках считается за 2 успеха", double_sixes=True),
)

CONDITIONS: tuple[ConditionDef, ...] = (
    ConditionDef("bless", "Благословение", "boon", "Успехами на проверках считаются 4, 5 и 6."),
    ConditionDef("cursed", "Проклятие", "bane", "Успехом на проверках считается только 6."),
    ConditionDef("detained", "Заключение", "obstacle", "Мешает двигаться и требует действия: проверка Влияния."),
    ConditionDef("debt", "Долг", "obstacle", "Расплата: проверка Воли - 1 или потеря 2 рассудка."),
    ConditionDef("injury", "Травма", "bane", "При отдыхе и расплате может сброситься (бросок 5-6)."),
    ConditionDef("paranoia", "Паранойя", "bane", "Расплата: проверка Воли - 1 или потеря 1 рассудка."),
    ConditionDef("amnesia", "Амнезия", "bane", "Расплата: проверка Знания - 1 или потеря заклинания."),
    ConditionDef("hallucinations", "Галлюцинации", "bane", "При отдыхе 5-6 сбросить; расплата: Воля - 1 или сбросить улики."),
    ConditionDef("dark_pact", "Тёмный пакт", "bane", "Расплата: безысходность +1, затем сбросить."),
)

MYTHOS_CARDS: dict[str, dict] = {
    # Stage 1 (Azathoth: 1 green, 2 yellow, 1 blue)
    "green_01": {"name_ru": "Затишье перед бурей", "stage": 1, "color": "green", "spawn_clues": 1, "event": "reduce_doom_1"},
    "yellow_01": {"name_ru": "Древние стражи", "stage": 1, "color": "yellow", "open_gates": 1},
    "yellow_02": {"name_ru": "Пора отчаяния", "stage": 1, "color": "yellow", "event": "lose_hp_san_1"},
    "blue_01": {
        "name_ru": "Таинственное сияние",
        "stage": 1,
        "color": "blue",
        "spawn_clues": 1,
        "rumor": {
            "id": "blue_myth_01",
            "name_ru": "Таинственное сияние",
            "location": "antarctica",
            "contact_kind": "observation_spend_clues",
            "gate_close_forbidden": True,
            "tokens": 4,
            "clues_needed": 1,
            "on_zero_doom_per_gate": True,
            "how_to_solve_ru": "Отправьтесь в Антарктику и выберите контакт слуха «Таинственное сияние»: пройдите проверку Наблюдения и при успехе потратьте улики (1 в соло), чтобы прекратить слух.",
            "effect_ru": "Пока слух активен, врата нельзя закрывать. Если закончатся жетоны Древних, безысходность вырастет на +1 за каждые открытые врата.",
        },
    },
    # Stage 2 (Azathoth: 2 green, 3 yellow, 1 blue)
    "green_03": {"name_ru": "Тяжёлые времена", "stage": 2, "color": "green", "event": "rest_forbidden_1_round"},
    "green_17": {"name_ru": "Всплеск активности", "stage": 2, "color": "green", "spawn_clues": 2, "event": "gain_clue"},
    "yellow_04": {"name_ru": "Тёмная сила", "stage": 2, "color": "yellow", "open_gates": 1, "event": "lose_sanity_1"},
    "yellow_11": {"name_ru": "Знамение удачи", "stage": 2, "color": "yellow", "event": "pick_omen"},
    "yellow_16": {"name_ru": "Удар по припасам", "stage": 2, "color": "yellow", "event": "discard_random_asset"},
    "blue_05": {
        "name_ru": "Расколотая реальность",
        "stage": 2,
        "color": "blue",
        "spawn_clues": 1,
        "rumor": {
            "id": "blue_myth_05",
            "name_ru": "Расколотая реальность",
            "location": "location02",
            "contact_kind": "mu_portal",
            "tokens": 4,
            "on_zero_doom_per_gate": True,
            "how_to_solve_ru": "Отправьтесь в локацию «Тихий океан (запад)» (location02) и выберите контакт «Войти в древний портал Му» (Знание или Воля - 1) — врата для этого не требуются.",
            "effect_ru": "Древний портал Му в Тихом океане (запад). Если закончатся жетоны Древних, безысходность вырастет на +1 за каждые открытые врата.",
        },
    },
    # Stage 3 (Azathoth: 2 green, 4 yellow, 0 blue)
    "green_06": {"name_ru": "Хрупкое равновесие", "stage": 3, "color": "green", "spawn_clues": 2, "event": "heal_1"},
    "green_11": {"name_ru": "Проблеск надежды", "stage": 3, "color": "green", "spawn_clues": 1, "event": "reduce_doom_1"},
    "yellow_03": {"name_ru": "Отчаянные времена", "stage": 3, "color": "yellow", "event": "lose_hp_san_1"},
    "yellow_08": {"name_ru": "Сдвиг границ", "stage": 3, "color": "yellow", "open_gates": 1, "event": "spawn_clue_near"},
    "yellow_12": {"name_ru": "У каждого есть цена", "stage": 3, "color": "yellow", "event": "gain_debt_or_clue"},
    "yellow_17": {"name_ru": "Мир содрогается", "stage": 3, "color": "yellow", "event": "all_lose_sanity_2"},
    # Additional Mythos variety across stages (respecting Ancient One stage color ratios)
    "green_02": {"name_ru": "Дыхание надежды", "stage": 1, "color": "green", "spawn_clues": 1, "event": "heal_1"},
    "green_04": {"name_ru": "Свет маяка", "stage": 2, "color": "green", "spawn_clues": 1, "event": "reduce_doom_1"},
    "green_12": {"name_ru": "Ясное небо", "stage": 3, "color": "green", "spawn_clues": 2, "event": "gain_clue"},
    "yellow_05": {"name_ru": "Шёпот безумия", "stage": 1, "color": "yellow", "event": "gain_hallucinations"},
    "yellow_06": {"name_ru": "Зловещие сны", "stage": 1, "color": "yellow", "event": "lose_sanity_1"},
    "yellow_07": {"name_ru": "Разлом ткани мира", "stage": 1, "color": "yellow", "open_gates": 1, "event": "lose_hp_san_1"},
    "yellow_09": {"name_ru": "Тёмный пакт", "stage": 2, "color": "yellow", "event": "gain_dark_pact"},
    "yellow_13": {"name_ru": "Провал в памяти", "stage": 2, "color": "yellow", "event": "gain_amnesia"},
    "yellow_14": {"name_ru": "Засада из тени", "stage": 3, "color": "yellow", "event": "spawn_monster_near"},
    "yellow_15": {"name_ru": "Давление бездны", "stage": 3, "color": "yellow", "event": "lose_hp_san_1"},
    "green_08": {"name_ru": "Передышка", "stage": 2, "color": "green", "spawn_clues": 1, "event": "heal_1"},
    "blue_12": {
        "name_ru": "Тайное общество",
        "stage": 2,
        "color": "blue",
        "spawn_clues": 1,
        "rumor": {
            "id": "blue_myth_12",
            "name_ru": "Тайное общество",
            "location": "rome",
            "contact_kind": "spend_clues",
            "tokens": 3,
            "on_zero_doom": 2,
            "how_to_solve_ru": "Отправьтесь в Рим и выберите контакт слуха «Тайное общество», чтобы потратить 1 улику и убрать 1 жетон Древних (нужно убрать все 3 жетона).",
            "effect_ru": "Если закончатся жетоны Древних, безысходность вырастет на +2.",
        },
    },
    "blue_09": {
        "name_ru": "Знак Древних",
        "stage": 1,
        "color": "blue",
        "spawn_clues": 1,
        "rumor": {
            "id": "blue_myth_09",
            "name_ru": "Знак Древних",
            "location": "arkham",
            "contact_kind": "observation_spend_clues",
            "tokens": 3,
            "clues_needed": 1,
            "on_zero_doom": 2,
            "how_to_solve_ru": "Отправьтесь в Аркхэм и выберите контакт слуха «Знак Древних»: пройдите проверку Наблюдения и при успехе потратьте 1 улику, чтобы прекратить слух.",
            "effect_ru": "Если закончатся жетоны Древних, безысходность вырастет на +2.",
        },
    },
}

AZATHOTH_STAGE_DECKS: dict[int, tuple[str, ...]] = {
    1: ("green_01", "yellow_01", "yellow_02", "blue_01"),
    2: ("green_03", "green_17", "yellow_04", "yellow_11", "yellow_16", "blue_05"),
    3: ("green_06", "green_11", "yellow_03", "yellow_08", "yellow_12", "yellow_17"),
}

LOCATION_CONTACT_THEMES: dict[str, tuple[tuple[str, int, int, str, str], ...]] = {
    # (skill, mod, fail_loss, reward_type, label_ru)
    "city": (
        ("lore", 0, 1, "clue_or_spell", "Изучение древних рукописей"),
        ("influence", 0, 1, "asset", "Сбор сведений в городе"),
        ("observation", -1, 1, "heal_and_clue", "Передышка в городе"),
    ),
    "wild": (
        ("observation", 0, 1, "clue", "Разведка в глуши"),
        ("will", 0, 1, "reduce_doom_clue", "Древнее святилище"),
        ("strength", 0, 1, "improve_skill", "Закалка в глуши"),
        ("lore", 0, 1, "improve_skill", "Забытая библиотека"),
    ),
    "sea": (
        ("observation", 0, 1, "sea_clue_or_gate", "Обломки в море"),
        ("will", 0, 1, "clue_or_spell", "Туман на горизонте"),
        ("lore", -1, 1, "artifact", "Затонувший артефакт"),
    ),
}


def build_default_catalog() -> GameCatalog:
    from .board import LOCATIONS_BY_ID

    return GameCatalog(
        locations=dict(LOCATIONS_BY_ID),
        monsters={m.id: m for m in MONSTERS},
        assets={a.id: a for a in ASSETS},
        artifacts={a.id: a for a in ARTIFACTS},
        conditions={c.id: c for c in CONDITIONS},
        spells={s.id: s for s in SPELLS},
        investigators=dict(INVESTIGATORS_BY_ID),
    )
