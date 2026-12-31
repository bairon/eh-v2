from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OtherWorldEncounterDef:
    id: str
    intro_ru: str
    skill1: str
    mod1: int
    pass1_text_ru: str
    skill2: str
    mod2: int
    pass2_bonus: str  # "clue_sanity" | "two_clues" | "spell" | "artifact"
    fail1_effect: str  # "sanity_2" | "sanity_3_or_clue" | "cond:paranoia" | "cond:amnesia" | "cond:hallucinations" | "cond:injury" | "cond:detained" | "hp_san_1"
    fail2_effect: str


OTHER_WORLD_ENCOUNTERS: tuple[OtherWorldEncounterDef, ...] = (
    OtherWorldEncounterDef(
        id="ow01",
        intro_ru="В закрытом отделе библиотеки Мискатоника вы подсматриваете за чародеем, читающим фолиант (Наблюдение - 1; при провале: -3 рассудка или 1 улика).",
        skill1="observation",
        mod1=-1,
        pass1_text_ru="Вы понимаете, как он открыл врата, и закрываете их! Затем вы изучаете фолиант (Знание; успех: +1 доп. улика, провал: -2 рассудка).",
        skill2="lore",
        mod2=0,
        pass2_bonus="two_clues",
        fail1_effect="sanity_3_or_clue",
        fail2_effect="sanity_2",
    ),
    OtherWorldEncounterDef(
        id="ow02",
        intro_ru="На безлюдной мостовой Каркозы вы вслушиваетесь в обрывки шёпота (Наблюдение; при провале: -2 рассудка).",
        skill1="observation",
        mod1=0,
        pass1_text_ru="Слова складываются в древнюю формулу! Вы произносите её, чтобы закрыть врата (Знание; успех: +1 рассудок, провал: Паранойя и -1 рассудок).",
        skill2="lore",
        mod2=0,
        pass2_bonus="clue_sanity",
        fail1_effect="sanity_2",
        fail2_effect="cond:paranoia",
    ),
    OtherWorldEncounterDef(
        id="ow03",
        intro_ru="Вы стоите перед древним механизмом ми-го, испещрённым криволинейными символами (Знание - 1; при провале: Амнезия и -1 рассудок).",
        skill1="lore",
        mod1=-1,
        pass1_text_ru="Машина оживает и открывает путь домой! Вы настраиваете фокусировку портала (Воля; успех: заклинание, провал: -1 здоровье и -1 рассудок).",
        skill2="will",
        mod2=0,
        pass2_bonus="spell",
        fail1_effect="cond:amnesia",
        fail2_effect="hp_san_1",
    ),
    OtherWorldEncounterDef(
        id="ow04",
        intro_ru="Из мутных вод озера Хали поднимаются щупальца — вы пытаетесь собраться с духом (Воля; при провале: Галлюцинации и -1 рассудок).",
        skill1="will",
        mod1=0,
        pass1_text_ru="Вы вспоминаете формулу перехода и создаёте выход в свой мир (Знание - 1; успех: артефакт, провал: -2 рассудка).",
        skill2="lore",
        mod2=-1,
        pass2_bonus="artifact",
        fail1_effect="cond:hallucinations",
        fail2_effect="sanity_2",
    ),
    OtherWorldEncounterDef(
        id="ow05",
        intro_ru="Ночные призраки пытаются оставить вас в Бездне — вы ищете путь наверх (Наблюдение; при провале: Травма и -1 рассудок).",
        skill1="observation",
        mod1=0,
        pass1_text_ru="Тяжёлый подъём закалил разум! Теперь нужно открыть древнюю дверь (Сила - 1; успех: +1 рассудок, провал: -1 здоровье и -1 рассудок).",
        skill2="strength",
        mod2=-1,
        pass2_bonus="clue_sanity",
        fail1_effect="cond:injury",
        fail2_effect="hp_san_1",
    ),
    OtherWorldEncounterDef(
        id="ow06",
        intro_ru="Вы оказались среди упырей, которые не проявляют вражды — вы убеждаете их помочь (Влияние; при провале: -1 здоровье и -1 рассудок).",
        skill1="influence",
        mod1=0,
        pass1_text_ru="Они ведут вас к башне Котх! Вы сохраняете самообладание под взглядом гуга (Воля; успех: +1 доп. улика, провал: -2 рассудка).",
        skill2="will",
        mod2=0,
        pass2_bonus="two_clues",
        fail1_effect="hp_san_1",
        fail2_effect="sanity_2",
    ),
    OtherWorldEncounterDef(
        id="ow07",
        intro_ru="В тёмном зале Великой Расы вы отчаянно ищете скрытую книгу ритуалов (Воля - 1; при провале: Заключение и -1 рассудок).",
        skill1="will",
        mod1=-1,
        pass1_text_ru="Книга найдена! Вы следуете инструкциям на полях, чтобы закрыть врата (Знание; успех: заклинание, провал: -2 рассудка).",
        skill2="lore",
        mod2=0,
        pass2_bonus="spell",
        fail1_effect="cond:detained",
        fail2_effect="sanity_2",
    ),
    OtherWorldEncounterDef(
        id="ow08",
        intro_ru="В огненной пещере жрецы Нашт и Каман-Та требуют доказать вашу решимость (Воля - 1; при провале: Галлюцинации и -1 рассудок).",
        skill1="will",
        mod1=-1,
        pass1_text_ru="Вы вступаете в Мир грёз и пробиваетесь сквозь лунных тварей к разлому (Сила; успех: артефакт, провал: -1 здоровье и -1 рассудок).",
        skill2="strength",
        mod2=0,
        pass2_bonus="artifact",
        fail1_effect="cond:hallucinations",
        fail2_effect="hp_san_1",
    ),
)


@dataclass(frozen=True)
class LocationEncounterDef:
    skill: str
    mod: int
    label_ru: str
    pass_reward: str  # "clue" | "clue_or_spell" | "improve_skill_clue" | "asset" | "heal_clue" | "reduce_doom_clue" | "artifact" | "sea_clue_or_gate" | "bless"
    fail_effect: str  # "sanity_1" | "sanity_2" | "hp_1" | "hp_san_1" | "cond:paranoia" | "cond:amnesia" | "cond:hallucinations" | "cond:debt" | "cond:detained" | "cond:injury" | "cond:dark_pact"


LOCATION_ENCOUNTER_DECKS: dict[str, tuple[LocationEncounterDef, ...]] = {
    "city": (
        LocationEncounterDef("lore", 0, "Изучение древних рукописей в архиве", "clue_or_spell", "cond:amnesia"),
        LocationEncounterDef("influence", 0, "Сбор сведений и покупка припасов в городе", "asset", "cond:debt"),
        LocationEncounterDef("observation", -1, "Передышка и наблюдение за культистами", "heal_clue", "cond:paranoia"),
        LocationEncounterDef("will", 0, "Тайная встреча с occult-обществом", "bless", "cond:hallucinations"),
        LocationEncounterDef("influence", 0, "Розыск информатора в трущобах", "improve_skill_clue", "cond:detained"),
    ),
    "wild": (
        LocationEncounterDef("observation", 0, "Разведка в дикой глуши", "clue", "hp_1"),
        LocationEncounterDef("will", 0, "Древнее святилище в глуши", "reduce_doom_clue", "cond:dark_pact"),
        LocationEncounterDef("strength", 0, "Закалка в суровой глуши", "improve_skill_clue", "cond:injury"),
        LocationEncounterDef("lore", 0, "Забытая библиотека в глуши", "improve_skill_clue", "sanity_2"),
    ),
    "sea": (
        LocationEncounterDef("observation", 0, "Обломки судна в открытом море", "sea_clue_or_gate", "hp_1"),
        LocationEncounterDef("will", 0, "Туман на морском горизонте", "clue_or_spell", "sanity_2"),
        LocationEncounterDef("lore", -1, "Затонувший артефакт на дне", "artifact", "cond:dark_pact"),
        LocationEncounterDef("strength", 0, "Борьба со штормом на палубе", "heal_clue", "hp_san_1"),
    ),
}


EXPEDITION_ENCOUNTERS: dict[str, tuple[str, int, str, str]] = {
    # loc_id -> (skill, mod, label_ru, fail_effect)
    "tunguska": ("observation", 0, "Исследовать кратер Тунгуски", "hp_1"),
    "pyramids": ("lore", 0, "Спуститься вглубь Великой пирамиды", "cond:dark_pact"),
    "himalayas": ("will", -1, "Найти монастырь в Гималаях", "sanity_2"),
    "antarctica": ("strength", 0, "Пробиться сквозь льды Антарктики", "cond:injury"),
}

# Signature named-city encounters (inspired by cards_ru.properties)
CITY_SIGNATURE_CONTACTS: dict[str, LocationEncounterDef] = {
    "arkham": LocationEncounterDef("lore", 0, "Изучить закрытый отдел библиотеки Мискатоника (Аркхэм)", "clue_or_spell", "cond:amnesia"),
    "sanfrancisco": LocationEncounterDef("influence", 0, "Встретиться с информаторами Чайна-тауна (Сан-Франциско)", "improve_skill_clue", "cond:debt"),
    "shanghai": LocationEncounterDef("influence", 0, "Навестить оккультиста Му Сяня в Шанхае", "improve_skill_clue", "hp_1"),
    "tokyo": LocationEncounterDef("will", 0, "Просить помощи лордов-драконов в Токио", "reduce_doom_clue", "cond:injury"),
    "london": LocationEncounterDef("observation", 0, "Осмотреть архивы Британского музея (Лондон)", "clue_or_spell", "cond:paranoia"),
    "rome": LocationEncounterDef("lore", 0, "Исследовать подземные катакомбы Ватикана (Рим)", "bless", "sanity_2"),
    "istanbul": LocationEncounterDef("observation", 0, "Изучить свитки на Большом базаре (Стамбул)", "heal_clue", "cond:detained"),
    "buenosaires": LocationEncounterDef("lore", 0, "Осмотреть подземелье змеиного народа (Буэнос-Айрес)", "clue_or_spell", "sanity_2"),
    "sydney": LocationEncounterDef("will", 0, "Разведать тоннели под мостом Харбор-Бридж (Сидней)", "improve_skill_clue", "cond:hallucinations"),
}
