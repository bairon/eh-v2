from __future__ import annotations

from ..model import InvestigatorDef


INVESTIGATORS: tuple[InvestigatorDef, ...] = (
    InvestigatorDef(
        id="akachi",
        name_ru="Акачи Оньеле",
        title_ru="Шаманка",
        start_location="location15",  # Южная Африка
        hp=5,
        max_hp=5,
        sanity=7,
        max_sanity=7,
        skills={"lore": 3, "influence": 2, "observation": 2, "strength": 2, "will": 4},
        starting_clues=("clue15",),
        starting_assets=("asset32",),  # Дерринджер
        starting_spells=("spell09", "spell10"),  # Туманы Р'льеха (x2)
        ability_ru="+1 кубик Воли в бою и +1 кубик в проверках контактов в Ином мире, поисковых контактах и контактах тайн; после закрытия врат может немедленно переместиться в любую локацию с уликой на поле.",
        female=True,
        special="akachi",
    ),
    InvestigatorDef(
        id="charlie",
        name_ru="Чарли Кейн",
        title_ru="Политик",
        start_location="sanfrancisco",  # Сан-Франциско
        hp=4,
        max_hp=4,
        sanity=8,
        max_sanity=8,
        skills={"lore": 2, "influence": 4, "observation": 3, "strength": 2, "will": 2},
        starting_clues=("clue27",),
        starting_assets=("asset12",),  # Личный помощник
        starting_spells=(),
        ability_ru="Пока есть союзник: +1 кубик ко всем проверкам навыков; особое действие — +1 доп. действие.",
        female=False,
        special="charlie",
    ),
    InvestigatorDef(
        id="diana",
        name_ru="Диана Стэнли",
        title_ru="Культистка-отступница",
        start_location="location07",  # Панама
        hp=7,
        max_hp=7,
        sanity=5,
        max_sanity=5,
        skills={"lore": 4, "influence": 2, "observation": 3, "strength": 3, "will": 1},
        starting_clues=("clue07",),
        starting_assets=("asset07", "asset35", "asset32"),  # Оккультные рукописи + Защитный амулет + Дерринджер
        starting_spells=("spell03",),  # Лишение силы
        ability_ru="Ужас монстров снижается до 1; +1 кубик при чтении заклинаний; +1 рассудок за победу; изгнание монстра.",
        female=True,
        special="diana",
    ),
    InvestigatorDef(
        id="jacqueline",
        name_ru="Жаклин Файн",
        title_ru="Медиум",
        start_location="location05",  # Средний Запад
        hp=4,
        max_hp=4,
        sanity=6,
        max_sanity=6,
        skills={"lore": 5, "influence": 1, "observation": 2, "strength": 1, "will": 5},
        starting_clues=("clue05",),
        starting_assets=("asset16", "asset23", "asset09"),  # Ватиканский миссионер + Виски + Кроличья лапка
        starting_spells=("spell01", "spell02"),  # Ясновидение
        ability_ru="+1 кубик Воли; 1 раз за раунд добавляет +1 кубик к любой проверке навыка.",
        female=True,
        special="jacqueline",
    ),
    InvestigatorDef(
        id="jim",
        name_ru="Джим Калвер",
        title_ru="Джазовый трубач",
        start_location="location06",  # Центральная Америка
        hp=6,
        max_hp=6,
        sanity=4,
        max_sanity=4,
        skills={"lore": 2, "influence": 3, "observation": 3, "strength": 3, "will": 4},
        starting_clues=("clue06",),
        starting_assets=("asset29", "asset23"),  # Святой крест + Виски
        starting_spells=("spell05", "spell06"),  # Иссушение
        ability_ru="+1 кубик Воли в бою; 1 раз за раунд игнорирует потерю 1 рассудка от заклинания.",
        female=False,
        special="jim",
    ),
    InvestigatorDef(
        id="leo",
        name_ru="Лео Андерсон",
        title_ru="Командир отряда",
        start_location="buenosaires",  # Буэнос-Айрес
        hp=6,
        max_hp=6,
        sanity=4,
        max_sanity=4,
        skills={"lore": 1, "influence": 4, "observation": 3, "strength": 3, "will": 3},
        starting_clues=("clue25",),
        starting_assets=("asset15", "asset32"),  # Телохранитель + Дерринджер
        starting_spells=(),
        ability_ru="Пока есть союзник: +1 дополнительное действие в фазе действий и +1 кубик Силы в бою.",
        female=False,
        special="leo",
    ),
    InvestigatorDef(
        id="lily",
        name_ru="Лилия Чен",
        title_ru="Мастер боевых искусств",
        start_location="shanghai",  # Шанхай
        hp=6,
        max_hp=6,
        sanity=6,
        max_sanity=6,
        skills={"lore": 2, "influence": 2, "observation": 3, "strength": 4, "will": 3},
        starting_clues=("clue01",),
        starting_assets=("asset09", "asset35"),  # Кроличья лапка + Защитный амулет
        starting_spells=(),
        ability_ru="+1 кубик в бою с монстрами; 1 раз за раунд получает 1 бесплатный переброс кубика; в конце фазы действий улучшает свой самый низкий навык; может обмениваться здоровьем и рассудком 1 к 1 (до максимума).",
        female=True,
        special="lily",
    ),
    InvestigatorDef(
        id="lola",
        name_ru="Лола Хейз",
        title_ru="Актриса",
        start_location="tokyo",  # Токио
        hp=5,
        max_hp=5,
        sanity=5,
        max_sanity=5,
        skills={"lore": 2, "influence": 4, "observation": 3, "strength": 2, "will": 3},
        starting_clues=("clue30",),
        starting_assets=("asset32", "asset09"),  # Дерринджер + Кроличья лапка
        starting_spells=(),
        ability_ru="В каждом раунде временно получает +1 кубик к своему самому низкому навыку.",
        female=True,
        special="lola",
    ),
    InvestigatorDef(
        id="mark",
        name_ru="Марк Харриган",
        title_ru="Солдат",
        start_location="location14",  # Восточная Европа
        hp=7,
        max_hp=7,
        sanity=3,
        max_sanity=3,
        skills={"lore": 2, "influence": 2, "observation": 4, "strength": 4, "will": 2},
        starting_clues=("clue14",),
        starting_assets=("asset37", "asset23"),  # Револьвер 38-го калибра + Виски
        starting_spells=(),
        ability_ru="+1 кубик Силы в бою; 1 раз за раунд может потратить 1 фокус, чтобы уменьшить потерю здоровья на 1.",
        female=False,
        special="mark",
    ),
    InvestigatorDef(
        id="norman",
        name_ru="Норман Уизерс",
        title_ru="Астроном",
        start_location="arkham",  # Аркхэм
        hp=3,
        max_hp=3,
        sanity=7,
        max_sanity=7,
        skills={"lore": 5, "influence": 1, "observation": 2, "strength": 1, "will": 5},
        starting_clues=("clue26",),
        starting_assets=("asset01", "asset22", "asset09"),  # Учёный-оккультист + Бинты + Кроличья лапка
        starting_spells=("spell05", "spell09"),  # Иссушение + Туманы Р'льеха
        ability_ru="В начале фазы Мифа видит следующую карту колоды Мифа; +2 кубика Знания при чтении заклинаний.",
        female=False,
        special="norman",
    ),
    InvestigatorDef(
        id="silas",
        name_ru="Сайлас Марш",
        title_ru="Моряк",
        start_location="sydney",  # Сидней
        hp=6,
        max_hp=6,
        sanity=4,
        max_sanity=4,
        skills={"lore": 3, "influence": 3, "observation": 2, "strength": 3, "will": 2},
        starting_clues=("clue34",),
        starting_assets=("asset02", "asset29"),  # Рыболовная сеть + Святой крест
        starting_spells=("spell09",),  # Туманы Р'льеха
        ability_ru="После перемещения морем получает +1 фокус; +1 кубик при морских контактах.",
        female=False,
        special="silas",
    ),
    InvestigatorDef(
        id="trish",
        name_ru="Триш Скарборо",
        title_ru="Агент",
        start_location="location16",  # Западная Сибирь
        hp=5,
        max_hp=5,
        sanity=5,
        max_sanity=5,
        skills={"lore": 2, "influence": 3, "observation": 4, "strength": 2, "will": 3},
        starting_clues=("clue16",),
        starting_assets=("asset36", "asset08"),  # Пистолет 45-го калибра + Портсигар
        starting_spells=(),
        ability_ru="+1 кубик Наблюдения в городах и при поиске улик.",
        female=True,
        special="trish",
    ),
)

INVESTIGATORS_BY_ID: dict[str, InvestigatorDef] = {inv.id: inv for inv in INVESTIGATORS}
