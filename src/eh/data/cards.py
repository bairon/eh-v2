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
    AssetDef("asset01", "Учёный-оккультист", "ally", 2, "Союзник. Пассивный эффект: +1 кубик к проверкам Знания и бесплатный переброс 1 кубика в проверках Знания.", skill_bonus=(("lore", 1),)),
    AssetDef("asset02", "Рыболовная сеть", "item", 2, "Вещь. Пассивный эффект: когда вы получаете урон от монстра, уменьшите полученный урон на 1 (но не ниже 1).", special="net_reduce_damage"),
    AssetDef("asset03", "Дорогая одежда", "item", 2, "Вещь. Пассивный эффект: при покупке активов каждая выпавшая «6» считается за 2 успеха.", special="fine_clothes"),
    AssetDef("asset04", "Карантинная служба", "service", 4, "Услуга. Сразу при получении: все монстры в вашей текущей локации теряют 4 здоровья (и сбрасываются, если их стойкость падает до 0).", special="immediate_quarantine"),
    AssetDef("asset05", "Частная клиника", "service", 2, "Услуга. Сразу при получении: полностью восстановите своё здоровье и рассудок до максимума.", special="immediate_heal_full"),
    AssetDef("asset06", "Радиограмма", "service", 1, "Услуга. Сразу при получении: немедленно возьмите 1 улику из банка.", special="immediate_gain_clue"),
    AssetDef("asset07", "Оккультные рукописи", "item-tome", 1, "Вещь — Книга. Пассивный эффект: +1 кубик к проверкам Знания при чтении (разыгрывании) заклинаний.", special="arcane_manuscripts"),
    AssetDef("asset08", "Портсигар", "trinket", 2, "Безделушка. 1 раз за партию: когда вы проваливаете любую проверку навыка, вы можете сбросить Портсигар, чтобы добавить +1 кубик к этой проверке (переброс с новым кубиком).", special="cigarette_case"),
    AssetDef("asset09", "Кроличья лапка", "trinket", 1, "Безделушка. 1 раз за раунд: бесплатный переброс 1 любого кубика в любой вашей проверке навыка.", special="rabbit_foot"),
    AssetDef("asset10", "Вор-домушник", "ally", 1, "Союзник. Особое действие (1 раз за раунд): бросьте 1 кубик — при выпадении 5 или 6 возьмите случайный дешёвый актив ценой 1 из резерва, затем сбросьте карту «Вор-домушник».", special="cat_burglar"),
    AssetDef("asset12", "Личный помощник", "ally", 2, "Союзник. Пассивный эффект: +1 кубик к проверкам Влияния и бесплатный переброс 1 кубика в проверках Влияния.", skill_bonus=(("influence", 1),)),
    AssetDef("asset14", "Частный детектив", "ally", 2, "Союзник. Пассивный эффект: +1 кубик к проверкам Наблюдения и бесплатный переброс 1 кубика в проверках Наблюдения.", skill_bonus=(("observation", 1),)),
    AssetDef("asset15", "Телохранитель", "ally", 2, "Союзник. Пассивный эффект: +1 кубик к проверкам Силы и бесплатный переброс 1 кубика в проверках Силы.", skill_bonus=(("strength", 1),)),
    AssetDef("asset16", "Ватиканский миссионер", "ally", 2, "Союзник. Пассивный эффект: +1 кубик к проверкам Воли и бесплатный переброс 1 кубика в проверках Воли.", skill_bonus=(("will", 1),)),
    AssetDef("asset17", "Сумеречный серебряный ритуал", "service", 3, "Услуга. Сразу при получении: снизьте безысходность на 1.", special="immediate_doom_1"),
    AssetDef("asset18", "Убежище", "service", 2, "Услуга. Сразу при получении: вы можете немедленно сбросить 1 активное состояние (Травма, Паранойя, Амнезия, Галлюцинации, Проклятие, Заключение и т.д.).", special="immediate_discard_cond"),
    AssetDef("asset19", "Чартерский рейс", "service", 1, "Услуга. Сразу при получении: бесплатно переместитесь в любую локацию мира (расходует бесплатный переход в этом раунде).", special="immediate_charter_flight"),
    AssetDef("asset20", "Библия короля Якова", "item-tome", 2, "Вещь — Книга. Триггер при отдыхе: когда вы выполняете действие «Отдых», дополнительно восстановите +1 рассудок.", special="king_james_bible"),
    AssetDef("asset21", "Шкатулка с секретом", "trinket", 3, "Безделушка. Триггер при отдыхе: во время действия «Отдых» вы можете пройти проверку Наблюдения - 2; при успехе сбросьте «Шкатулку с секретом» и получите 1 случайный артефакт.", special="puzzle_box"),
    AssetDef("asset22", "Бинты", "item", 1, "Вещь. Реактивный триггер: когда вы теряете здоровье, вы можете сбросить «Бинты», чтобы уменьшить эту потерю здоровья на 2 (но не ниже 0).", special="bandages"),
    AssetDef("asset23", "Виски", "item", 1, "Вещь. Реактивный триггер: когда вы теряете рассудок, вы можете сбросить «Виски», чтобы уменьшить эту потерю рассудка на 2 (но не ниже 0).", special="whiskey"),
    AssetDef("asset24", "Двуствольный дробовик", "item-weapon", 4, "Вещь — Оружие. Боевой бонус (макс. 1 бонус оружия): +4 кубика к проверкам Силы в бою. Каждая выпавшая «6» в проверке Силы против монстра считается за 2 успеха.", combat_strength_bonus=4, special="shotgun_double_six"),
    AssetDef("asset25", "Топор", "item-weapon", 4, "Вещь — Оружие. Боевой бонус (макс. 1 бонус оружия): +2 кубика к проверкам Силы в бою.", combat_strength_bonus=2),
    AssetDef("asset26", "Кнут", "item-weapon", 1, "Вещь — Оружие. Боевой бонус (макс. 1 бонус оружия): +1 кубик к проверкам Силы в бою.", combat_strength_bonus=1),
    AssetDef("asset27", "Динамит", "item-weapon", 3, "Вещь — Оружие. Особое действие (1 раз за раунд): нанесите 3 урона каждому монстру в вашей текущей локации, затем сбросьте «Динамит».", special="dynamite"),
    AssetDef("asset28", "Знахарь", "ally", 3, "Союзник. Триггер при отдыхе: когда вы выполняете действие «Отдых», дополнительно восстановите +1 здоровье (а если на вас есть «Проклятие» — сбросьте его вместо лечения).", special="witch_doctor"),
    AssetDef("asset29", "Святой крест", "item", 2, "Вещь. Боевой бонус (макс. 1 бонус воли): +2 кубика к проверкам Воли в бою (против Ужаса монстров).", combat_will_bonus=2),
    AssetDef("asset31", "Кинжал душ", "item-weapon-magical", 2, "Вещь — Волшебное оружие. Боевой бонус: +1 кубик к проверкам Воли и +2 кубика к проверкам Силы в бою.", combat_strength_bonus=2, combat_will_bonus=1),
    AssetDef("asset32", "Дерринджер", "trinket-weapon", 1, "Безделушка — Оружие. Боевой бонус (макс. 1 бонус оружия): +1 кубик к проверкам Силы в бою.", combat_strength_bonus=1),
    AssetDef("asset33", "Керосин", "item", 1, "Вещь. Боевой триггер: 1 раз во время боя вы можете сбросить «Керосин», чтобы получить +5 кубиков к одной проверке Силы.", special="kerosene_discard"),
    AssetDef("asset34", "Исследователь Ложи", "ally", 3, "Союзник. Триггер при победе над монстром: когда вы побеждаете монстра в бою, восстановите +1 рассудок и получите +1 улику.", special="lodge_researcher"),
    AssetDef("asset35", "Защитный амулет", "item", 1, "Вещь. Боевой бонус (макс. 1 бонус воли): +1 кубик к проверкам Воли в бою (против Ужаса монстров).", combat_will_bonus=1),
    AssetDef("asset36", "Пистолет 45-го калибра", "item-weapon", 2, "Вещь — Оружие. Боевой бонус (макс. 1 бонус оружия): +3 кубика к проверкам Силы в бою.", combat_strength_bonus=3),
    AssetDef("asset37", "Револьвер 38-го калибра", "item-weapon", 1, "Вещь — Оружие. Боевой бонус (макс. 1 бонус оружия): +2 кубика к проверкам Силы в бою.", combat_strength_bonus=2),
    AssetDef("asset38", "Святая вода", "item-magical", 2, "Вещь — Волшебная. Особое действие: получите состояние «Благословение» и сбросьте карту. В бою: можно сбросить, чтобы получить +5 кубиков к одной проверке Силы или Воли.", combat_strength_bonus=5, combat_will_bonus=5, special="holy_water"),
    AssetDef("asset39", "Городской проводник", "ally", 4, "Союзник. Пассивный эффект: пока вы находитесь в локации типа «Город», получайте +1 кубик ко всем проверкам навыков.", special="urban_guide"),
    AssetDef("asset40", "Карманные часы", "trinket", 1, "Безделушка. Пассивный эффект: вас нельзя задержать — иммунитет к получению состояния «Заключение».", special="pocket_watch"),
)

ARTIFACTS: tuple[ArtifactDef, ...] = (
    ArtifactDef("artifact01", "Талоны Ттка", "Особое действие: пройдите проверку Знания и потеряйте 1 рассудок, чтобы нанести 3 урона одному монстру в вашей локации."),
    ArtifactDef("artifact02", "Шкатулка врат", "Пассивный эффект: +1 кубик во всех проверках контактов в Ином мире. Когда вы закрываете врата, получите 1 улику.", other_world_bonus=1, gate_closed_bonus_clue=True),
    ArtifactDef("artifact03", "Флейта Внешних богов", "Особое действие: потеряйте 2 здоровья и 2 рассудка — победите всех монстров в вашей локации."),
    ArtifactDef("artifact04", "Серебряный ключ", "Пассивный эффект: когда вы тратите улики для продвижения или разгадки тайны, требуются на 1 улику меньше (но не менее 1)."),
    ArtifactDef("artifact05", "Рубин Р'льеха", "Особое действие (1 раз за раунд): потеряйте 1 рассудок, чтобы немедленно получить +1 дополнительное действие."),
    ArtifactDef("artifact06", "Бледная маска", "Пассивный эффект: в фазе контактов вы можете выбирать любой контакт в вашей локации, игнорируя находящихся там монстров."),
    ArtifactDef("artifact07", "Некрономикон", "Особое действие (1 раз за раунд): пройдите проверку Знания; при успехе изучите случайное заклинание."),
    ArtifactDef("artifact08", "De Vermis Mysteriis", "Особое действие (1 раз за раунд): пройдите проверку Знания; при успехе улучшите один из ваших навыков."),
    ArtifactDef("artifact09", "Cultes des Goules", "Особое действие (1 раз за раунд): потеряйте 1 рассудок, чтобы получить 1 улику из банка."),
    ArtifactDef("artifact10", "Меч святого Иеронима", "Боевой бонус: +2 кубика к проверкам Воли и +3 кубика к проверкам Силы в боевых контактах. При победе над монстром восстановите 1 рассудок."),
    ArtifactDef("artifact11", "Молниемет", "Боевой бонус: +5 кубика к проверкам Силы в бою; при победе восстановите 1 рассудок. Особое действие: нанесите 1 урон каждому монстру в вашей локации."),
    ArtifactDef("artifact12", "Контейнер мозга Ми-го", "Особое действие (если в локации нет монстров): переместитесь в любую соседнюю локацию (расходует бесплатный переход хода)."),
    ArtifactDef("artifact13", "Причудливая статуя", "При взятии получите 1 улику. Пассивный эффект: 1 раз за раунд, когда вы теряете рассудок, уменьшите эту потерю на 1."),
    ArtifactDef("artifact14", "Бокал Мортлана", "Пассивный эффект: в любой проверке навыков каждая выпавшая «6» при обычном успехе (5-6) считается за 2 успеха.", double_sixes=True),
)

CONDITIONS: tuple[ConditionDef, ...] = (
    ConditionDef(
        "bless",
        "Благословение",
        "boon",
        "Дар высших сил. Пока действует «Благословение», успехами в ваших проверках навыков считаются значения кубиков 4, 5 и 6 (вместо обычных 5 и 6).",
        "Расплата (в фазе Мифа): бросьте 1 кубик. При выпадении 1 или 2 сбросьте карту «Благословение». При 3–6 Благословение остаётся.",
    ),
    ConditionDef(
        "cursed",
        "Проклятие",
        "bane",
        "Тёмное проклятие. Пока действует «Проклятие», успехом в ваших проверках навыков считается только значение кубика 6.",
        "Расплата (в фазе Мифа): бросьте 1 кубик. При выпадении 6 сбросьте карту «Проклятие». При 1–5 Проклятие остаётся.",
    ),
    ConditionDef(
        "detained",
        "Заключение",
        "obstacle",
        "Пока на вас действует «Заключение», вы не можете перемещаться, отдыхать, готовиться к путешествию и покупать активы. Особое действие (1 раз за раунд): пройдите проверку Влияния, чтобы сбросить «Заключение».",
        "Расплата (в фазе Мифа): потратьте 1 улику, чтобы немедленно сбросить «Заключение», ИЛИ пройдите проверку Влияния - 1. При успехе сбросьте «Заключение»; при провале потеряйте 1 здоровье и 1 рассудок, затем сбросьте «Заключение».",
    ),
    ConditionDef(
        "debt",
        "Долг",
        "obstacle",
        "Вы можете взять «Долг» при покупке активов (+2 успеха) или в контактах. Особое действие (1 раз за раунд): пройдите проверку Влияния, чтобы досрочно сбросить «Долг».",
        "Расплата (в фазе Мифа): пройдите проверку Воли - 1. При успехе сбросьте «Долг»; при провале потеряйте 2 рассудка, затем сбросьте «Долг».",
    ),
    ConditionDef(
        "injury",
        "Травма",
        "bane",
        "Физическое ранение, полученное в контактах, бою или по картам Мифа. При действии «Отдых» бросьте 1 кубик: при выпадении 5 или 6 сбросьте «Травму» (при 1–4 «Травма» остаётся и повторно проверяется при следующем отдыхе или расплате).",
        "Расплата (в фазе Мифа): бросьте 1 кубик. При выпадении 5 или 6 сбросьте «Травму»; при 1–4 «Травма» остаётся.",
    ),
    ConditionDef(
        "paranoia",
        "Паранойя",
        "bane",
        "Тяжёлое нервное расстройство и мания преследования, возникающие от кошмаров в контактах и картах Мифа. Не проходит само по себе, пока не будет снято при расплате.",
        "Расплата (в фазе Мифа): пройдите проверку Воли - 1. При провале потеряйте 1 рассудок и сбросьте «Паранойю». При успехе «Паранойя» остаётся и снова проверяется при следующей расплате.",
    ),
    ConditionDef(
        "amnesia",
        "Амнезия",
        "bane",
        "Потеря памяти от столкновения с запретным знанием или воздействием карт Мифа. Создаёт угрозу забвения изученных заклинаний при расплате.",
        "Расплата (в фазе Мифа): пройдите проверку Знания - 1. При провале забудьте 1 изученное заклинание (или потеряйте 1 рассудок, если заклинаний нет), затем сбросьте «Амнезию». При успехе «Амнезия» остаётся.",
    ),
    ConditionDef(
        "hallucinations",
        "Галлюцинации",
        "bane",
        "Слуховые и зрительные видения от шёпота безумия, Иного мира и карт Мифа. При действии «Отдых» бросьте 1 кубик: при выпадении 5 или 6 сбросьте «Галлюцинации» (при 1–4 «Галлюцинации» остаются).",
        "Расплата (в фазе Мифа): пройдите проверку Воли - 1. При успехе сбросьте «Галлюцинации». При провале сбросьте все улики из руки (или потеряйте 1 рассудок, если улик нет), затем сбросьте «Галлюцинации».",
    ),
    ConditionDef(
        "dark_pact",
        "Тёмный пакт",
        "bane",
        "Мрачная сделка с запретными силами, которую можно заключить в контактах или принять по карте Мифа взамен потери рассудка или иного несчастья.",
        "Расплата (в фазе Мифа): повысьте безысходность на +1, затем сбросьте «Тёмный пакт».",
    ),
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
