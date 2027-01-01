from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any

from .bot import SoloBot
from .choices import Ask, AskChoice, AskDieReroll, AskYesNo
from .data.board import BOARD_COORDS, PORTAL_OMEN_BY_LOCATION
from .data.investigators import INVESTIGATORS
from .engine import GameCtx, GameEngine
from .game_logger import GameLogger, default_log_dir
from .model import OMEN_RU, SKILL_RU
from .render_ru import DIFFICULTY_RU
from .rules.ancients import ANCIENT_ONES
from .rules.session import create_game, load_game
from .serialization import save_game

PHASE_RU: dict[str, str] = {
    "setup": "Подготовка",
    "action": "Действия",
    "encounter": "Контакты",
    "mythos": "Миф",
}

COLOR_RU: dict[str, str] = {
    "green": "Зелёная",
    "yellow": "Жёлтая",
    "blue": "Синяя",
}

ASSET_CLASS_RU: dict[str, str] = {
    "ally": "Союзник",
    "item": "Вещь",
    "item-tome": "Вещь — Книга",
    "item-weapon": "Вещь — Оружие",
    "item-weapon-magical": "Вещь — Волшебное оружие",
    "item-magical": "Вещь — Волшебная",
    "trinket": "Безделушка",
    "trinket-weapon": "Безделушка — Оружие",
    "service": "Услуга",
}

COND_KIND_RU: dict[str, str] = {
    "boon": "Дар",
    "bane": "Напасть / Бедствие",
    "obstacle": "Препятствие",
}

COND_SUBTITLE_RU: dict[str, str] = {
    "bless": "Дар",
    "cursed": "Проклятие",
    "detained": "Препятствие",
    "debt": "Соглашение",
    "injury": "Ранение",
    "paranoia": "Безумие",
    "amnesia": "Безумие",
    "hallucinations": "Безумие",
    "dark_pact": "Пакт",
}

MONSTER_SPECIAL_RU: dict[str, str] = {
    "cultist_azathoth": "Культист Азатота: Ужас 1, Урон 1, Стойкость 1. После успешной проверки Ужаса потеряйте 1 здоровье и победите культиста.",
    "cultist_cthulhu": "Культист Ктулху: Ужас 1, Урон 1, Стойкость 1 (проверка Силы - 1). Перед проверкой Силы потеряйте 1 рассудок.",
    "cultist_shub": "Культист Шуб-Ниггурат: Ужас 1, Урон 1, Стойкость 1 (проверка Силы - 1). При расплате порождает Отпрыска козы в своей локации и сбрасывается.",
    "cultist_yog": "Культист Йог-Сотота: Ужас 1, Урон 1, Стойкость 1. При победе над культистом потеряйте 1 рассудок и изучите 1 случайное заклинание.",
    "warlock_hex": "При расплате каждый Варлок на поле насылает порчу: ближайший сыщик теряет 1 рассудок (или получает Проклятие).",
    "move_to_city": "При расплате перемещается в ближайший город.",
    "hunt_nearest": "При расплате охотится: перемещается к ближайшему сыщику.",
}

SPELL_PHASE_RU: dict[str, str] = {
    "action": "Фаза действий",
    "contact": "Фаза контактов",
    "combat": "Боевой контакт",
    "sanity_loss": "При потере рассудка",
}

MYTHOS_EVENT_RU: dict[str, str] = {
    "reduce_doom_1": "Снизьте безысходность на 1.",
    "lose_hp_san_1": "Каждый сыщик теряет 1 здоровье и 1 рассудок.",
    "lose_hp_san_2": "Каждый сыщик теряет 2 здоровье и 2 рассудка.",
    "lose_sanity_1": "Каждый сыщик теряет 1 рассудок.",
    "all_lose_sanity_2": "Все сыщики теряют 2 рассудка.",
    "discard_random_asset": "Каждый сыщик сбрасывает 1 случайный актив (или теряет 1 рассудок).",
    "rest_forbidden_1_round": "На следующий раунд нельзя выполнять действие «Отдых».",
    "gain_clue": "Каждый сыщик получает 1 улику.",
    "heal_1": "Каждый сыщик восстанавливает 1 здоровье и 1 рассудок.",
    "gain_hallucinations": "Проверка Воли - 1; при провале получите состояние Галлюцинации.",
    "gain_amnesia": "Проверка Знания - 1; при провале получите состояние Амнезия.",
    "gain_dark_pact": "Выбор: взять состояние Тёмный пакт и 1 улику ИЛИ потерять 1 рассудок.",
    "spawn_monster_near": "В текущей локации активного сыщика появляется монстр.",
    "pick_omen": "Выберите новое деление на круге знамений (или оставьте текущее).",
    "spawn_clue_near": "Выложите 1 улику в текущей локации сыщика.",
    "gain_debt_or_clue": "Выбор: получить 1 улику ИЛИ взять состояние Долг и восстановить 1 рассудок.",
}

SPACE_RU: dict[str, str] = {
    "city": "Город",
    "wild": "Глушь",
    "sea": "Море",
}

ROUTE_RU: dict[str, str] = {
    "train": "поезд",
    "ship": "корабль",
    "uncharted": "тропа",
}

ANCEINT_OMEN_ICON: dict[str, str] = {
    "green": "зелёная комета",
    "blue": "синие звёзды",
    "red": "красное затмение",
}


def catalog_payload() -> dict[str, Any]:
    from .data.board import LOCATIONS_BY_ID
    from .data.cards import build_default_catalog

    cat = build_default_catalog()
    invs = []
    for idef in INVESTIGATORS:
        invs.append({
            "id": idef.id,
            "name_ru": idef.name_ru,
            "title_ru": idef.title_ru,
            "start_location": idef.start_location,
            "start_location_ru": LOCATIONS_BY_ID[idef.start_location].name_ru,
            "max_hp": idef.max_hp,
            "max_sanity": idef.max_sanity,
            "skills": dict(idef.skills),
            "ability_ru": idef.ability_ru,
            "starting_assets_ru": [cat.assets[a].name_ru for a in idef.starting_assets if a in cat.assets],
            "starting_spells_ru": [cat.spells[s].name_ru for s in idef.starting_spells if s in cat.spells],
        })
    ancients = []
    for adef in ANCIENT_ONES.values():
        ancients.append({
            "id": adef.id,
            "name_ru": adef.name_ru,
            "base_doom": adef.base_doom,
            "elder_tokens_on_omen": adef.elder_tokens_on_omen,
            "awakening_title_ru": adef.awakening_title_ru,
            "awakening_story_ru": adef.awakening_story_ru,
        })
    difficulties = [
        {"id": "easy", "name_ru": "Лёгкая", "desc_ru": "+6 к пределу безысходности, старт +1 жетон фокуса"},
        {"id": "normal", "name_ru": "Обычная", "desc_ru": "+3 буфер безысходности для живой доски"},
        {"id": "hard", "name_ru": "Сложная", "desc_ru": "Строгий предел безысходности по карте Древнего"},
    ]
    return {"investigators": invs, "ancients": ancients, "difficulties": difficulties}


def full_cards_catalog() -> dict[str, Any]:
    """Rich full-text Russian card reference for rich UI tooltips and card inspection modal."""
    from .data.board import LOCATIONS_BY_ID
    from .data.cards import MYTHOS_CARDS, build_default_catalog
    from .rules.ancients import make_ancient_mysteries

    cat = build_default_catalog()
    ancients_full = {}
    ancient_details = {
        "azathoth": {
            "cultist_ru": "Ужас 1, Урон 1, Стойкость 1 (проверка Силы без модификатора). После успешной проверки Ужаса потеряйте 1 здоровье, и вы немедленно побеждаете этого культиста.",
            "reckoning_ru": "В фазе Мифа при каждой расплате повысьте безысходность на +1.",
            "setup_ru": "Начальная безысходность по карте: 15 (обычная сложность: 19, лёгкая: 21). Положите 1 жетон Древних на зелёное деление круга знамений. Когда знамение впервые за игру сдвинется на зелёное деление, безысходность вырастет на +1 за этот жетон, затем жетон сбрасывается.",
            "win_ru": "Чтобы победить, сыщики должны разгадать 3 тайны Азатота до того, как безысходность достигнет предела.",
            "mysteries_ru": "4 тайны Азатота: «Зов из глуши» (Тунгуска), «Следы по всему миру» (сбор улик), «Врата открываются» (закрытие врат в текущем знамении), «Истинное имя» (городское заклинание без проверки).",
        },
        "cthulhu": {
            "cultist_ru": "Ужас 1, Урон 1, Стойкость 1 (проверка Силы - 1). Перед каждой проверкой Силы в бою с этим культистом потеряйте 1 рассудок.",
            "reckoning_ru": "В фазе Мифа при каждой расплате каждый сыщик, находящийся в морской локации, кладёт 1 жетон Древних на лист Ктулху. Когда жетонов на листе накапливается 3 (в соло) или len(сыщиков)+2, сбросьте их и повысьте безысходность на +1.",
            "setup_ru": "Начальная безысходность по карте: 12 (обычная сложность: 16, лёгкая: 18). При подготовке партии 1 улика с поля перемещается в случайную морскую локацию.",
            "win_ru": "Чтобы победить, сыщики должны разгадать 3 тайны Ктулху до того, как безысходность достигнет предела.",
            "mysteries_ru": "4 тайны Ктулху: «Шёпот из глубины» (сбор улик), «Тайна Аркхэма» (Аркхэм, Воля), «Врата глубин» (закрытие врат в текущем знамении), «Знак в открытом море» (морская локация).",
        },
        "shub": {
            "cultist_ru": "Ужас 1, Урон 1, Стойкость 1 (проверка Силы - 1). При расплате (если остаётся на поле) порождает монстра «Отпрыск козы» в своей текущей локации и сбрасывается.",
            "reckoning_ru": "В фазе Мифа при каждой расплате: если на поле меньше 6 монстров, выложите 1 случайного монстра в случайной локации. Если после этого на поле 8 или более монстров — повысьте безысходность на +2.",
            "setup_ru": "Начальная безысходность по карте: 13 (обычная сложность: 17, лёгкая: 19). Тёмные чащи кишат отпрысками: при переполнении лимита монстров на поле безысходность растёт быстрее.",
            "win_ru": "Чтобы победить, сыщики должны разгадать 3 тайны Шуб-Ниггурат до того, как безысходность достигнет предела.",
            "mysteries_ru": "4 тайны Шуб-Ниггурат: «Зов дикой глуши» (Тунгуска), «Охота на отпрысков» (победа над монстром), «Разрывы в чаще» (закрытие врат в текущем знамении), «Следы в дебрях» (сбор улик).",
        },
        "yog": {
            "cultist_ru": "Ужас 1, Урон 1, Стойкость 1 (проверка Силы без модификатора). Когда вы побеждаете культиста Йог-Сотота, потеряйте 1 рассудок и немедленно изучите 1 случайное заклинание.",
            "reckoning_ru": "В фазе Мифа при каждой расплате каждый сыщик, находящийся в локации с открытыми вратами, должен сбросить 1 заклинание; если заклинаний нет — повысьте безысходность на +1.",
            "setup_ru": "Начальная безысходность по карте: 14 (обычная сложность: 18, лёгкая: 20). Врата между измерениями нестабильны, а заклинания играют ключевую роль.",
            "win_ru": "Чтобы победить, сыщики должны разгадать 3 тайны Йог-Сотота до того, как безысходность достигнет предела.",
            "mysteries_ru": "4 тайны Йог-Сотота: «Ключ извне» (сбор улик), «Печать на вратах» (закрытие любых врат), «Тайное знание» (успешное чтение заклинания), «Ужас Данвича» (Аркхэм).",
        },
    }
    for adef in ANCIENT_ONES.values():
        extra = ancient_details.get(adef.id, {})
        m_names = [m.title_ru for m in make_ancient_mysteries(adef.id, random.Random(1))]
        if "mysteries_ru" not in extra:
            extra["mysteries_ru"] = "Тайны Древнего: " + ", ".join(f"«{t}»" for t in m_names) + "."
        ancients_full[adef.id] = {
            "id": adef.id,
            "name_ru": adef.name_ru,
            "subtitle": f"Древний · Базовая безысходность {adef.base_doom} (обычная: {adef.base_doom + 4})",
            "badge": "ДРЕВНИЙ",
            "theme": "ancient",
            "base_doom": adef.base_doom,
            "normal_doom": adef.base_doom + 4,
            "easy_doom": adef.base_doom + 6,
            "elder_tokens_on_omen": adef.elder_tokens_on_omen,
            "awakening_title_ru": adef.awakening_title_ru,
            "awakening_story_ru": adef.awakening_story_ru,
            **extra,
        }

    invs_full = {}
    for idef in INVESTIGATORS:
        sk_line = " · ".join(f"{SKILL_RU[k].capitalize()} {v}" for k, v in idef.skills.items())
        start_ru = LOCATIONS_BY_ID[idef.start_location].name_ru if idef.start_location in LOCATIONS_BY_ID else idef.start_location
        gear_parts: list[str] = []
        for a in idef.starting_assets:
            if a in cat.assets:
                ad = cat.assets[a]
                gear_parts.append(f"{ad.name_ru} — {ad.description_ru}")
        for s in idef.starting_spells:
            if s in cat.spells:
                sd = cat.spells[s]
                gear_parts.append(f"{sd.name_ru} ({sd.id}) — {sd.description_ru}")
        gear_full = "; ".join(gear_parts) if gear_parts else "Нет"
        invs_full[idef.id] = {
            "id": idef.id,
            "name_ru": idef.name_ru,
            "subtitle": f"{idef.title_ru} · Старт: {start_ru}",
            "badge": "СЫЩИК",
            "theme": "investigator",
            "hp": idef.max_hp,
            "sanity": idef.max_sanity,
            "start_location_ru": start_ru,
            "skills_ru": sk_line,
            "ability_ru": idef.ability_ru,
            "starting_gear_ru": gear_full,
            "starting_clues_ru": f"1 стартовая улика в локации «{start_ru}»",
        }

    assets_full = {}
    for a in cat.assets.values():
        assets_full[a.id] = {
            "id": a.id,
            "name_ru": a.name_ru,
            "subtitle": f"{ASSET_CLASS_RU.get(a.classification, a.classification)} · Цена {a.cost}",
            "badge": "АКТИВ",
            "theme": "asset",
            "classification_ru": ASSET_CLASS_RU.get(a.classification, a.classification),
            "cost": a.cost,
            "description_ru": a.description_ru,
        }

    artifacts_full = {}
    for a in cat.artifacts.values():
        artifacts_full[a.id] = {
            "id": a.id,
            "name_ru": a.name_ru,
            "subtitle": "Артефакт · Редкая реликвия",
            "badge": "АРТЕФАКТ",
            "theme": "artifact",
            "description_ru": a.description_ru,
        }

    conds_full = {}
    for c in cat.conditions.values():
        conds_full[c.id] = {
            "id": c.id,
            "name_ru": c.name_ru,
            "subtitle": COND_SUBTITLE_RU.get(c.id, COND_KIND_RU.get(c.kind, c.kind)),
            "badge": "СОСТОЯНИЕ",
            "theme": f"cond-{c.kind}",
            "kind": c.kind,
            "kind_ru": COND_SUBTITLE_RU.get(c.id, COND_KIND_RU.get(c.kind, c.kind)),
            "description_ru": c.description_ru,
            "reckoning_ru": c.reckoning_ru,
        }

    spells_full = {}
    for sp in cat.spells.values():
        mod_s = f"+{sp.skill_mod}" if sp.skill_mod > 0 else (f"{sp.skill_mod}" if sp.skill_mod < 0 else "+0")
        spells_full[sp.id] = {
            "id": sp.id,
            "name_ru": sp.name_ru,
            "subtitle": f"{SPELL_PHASE_RU.get(sp.phase, sp.phase)} · Проверка: {SKILL_RU.get(sp.skill, sp.skill).capitalize()} {mod_s}",
            "badge": "ЗАКЛИНАНИЕ",
            "theme": "spell",
            "phase_ru": SPELL_PHASE_RU.get(sp.phase, sp.phase),
            "skill_ru": SKILL_RU.get(sp.skill, sp.skill).capitalize(),
            "skill_mod": sp.skill_mod,
            "description_ru": sp.description_ru,
            "flip_penalty_ru": sp.flip_penalty_ru,
        }

    mythos_full = {}
    for cid, card in MYTHOS_CARDS.items():
        fx: list[str] = []
        if card.get("open_gates"):
            n = card["open_gates"]
            fx.append(f"Открыть врата: {n} (и выложить по 1 монстру в каждом).")
        if card.get("spawn_clues"):
            n = card["spawn_clues"]
            fx.append(f"Выложить улик на поле: {n}.")
        if card.get("event") and card["event"] in MYTHOS_EVENT_RU:
            fx.append(MYTHOS_EVENT_RU[card["event"]])
        rum = card.get("rumor")
        if rum:
            loc_r = LOCATIONS_BY_ID[rum["location"]].name_ru if rum.get("location") in LOCATIONS_BY_ID else "поле"
            fx.append(f"Начать слух «{rum['name_ru']}» ({loc_r}, жетонов Древних: {rum.get('tokens', 3)}).")
            if rum.get("how_to_solve_ru"):
                fx.append(f"Как закрыть: {rum['how_to_solve_ru']}")
        col = card["color"]
        mythos_full[cid] = {
            "id": cid,
            "name_ru": card["name_ru"],
            "subtitle": f"{COLOR_RU.get(col, col)} карта Мифа · Стадия {card['stage']}",
            "badge": f"МИФ · {COLOR_RU.get(col, col).upper()}",
            "theme": f"mythos-{col}",
            "color": col,
            "color_ru": COLOR_RU.get(col, col),
            "stage": card["stage"],
            "effects_ru": fx,
        }

    monsters_full = {}
    for m in cat.monsters.values():
        wmod = f" (Воля {m.will_mod:+d})" if m.will_mod else ""
        spec = MONSTER_SPECIAL_RU.get(m.special, "")
        desc = (
            f"Проверка Ужаса: Воля{wmod} — при провале потеря рассудка {m.horror}. "
            f"Затем проверка Силы: каждый успех наносит 1 урон монстру; при нехватке успехов (ниже стойкости {m.toughness}) "
            f"вы получаете урон {m.damage} (минимум 1)."
        )
        if spec:
            desc += f" Особое свойство: {spec}"
        monsters_full[m.id] = {
            "id": m.id,
            "name_ru": m.name_ru,
            "subtitle": f"Ужас {m.horror} · Урон {m.damage} · Стойкость {m.toughness}{wmod}",
            "badge": "МОНСТР",
            "theme": "cond-bane",
            "horror": m.horror,
            "damage": m.damage,
            "toughness": m.toughness,
            "will_mod": m.will_mod,
            "special_ru": spec,
            "description_ru": desc,
        }

    return {
        "ancients": ancients_full,
        "investigators": invs_full,
        "assets": assets_full,
        "artifacts": artifacts_full,
        "conditions": conds_full,
        "spells": spells_full,
        "mythos": mythos_full,
        "monsters": monsters_full,
    }


def map_payload(ctx: GameCtx) -> dict[str, Any]:
    st = ctx.state
    inv = ctx.inv
    gates_by_loc: dict[str, list[dict[str, str]]] = {}
    for g in st.gates:
        gates_by_loc.setdefault(g.location, []).append({
            "omen": g.omen,
            "omen_ru": ANCEINT_OMEN_ICON.get(g.omen, g.omen),
        })
    mons_by_loc: dict[str, list[dict[str, Any]]] = {}
    for m in st.monsters:
        mons_by_loc.setdefault(m.location, []).append({
            "instance_id": m.instance_id,
            "name_ru": ctx.monster_def(m.monster_id).name_ru,
            "toughness_left": m.toughness_left,
            "monster_id": m.monster_id,
        })
    invs_by_loc: dict[str, list[dict[str, Any]]] = {}
    for idx, cur_inv in enumerate(st.investigators):
        invs_by_loc.setdefault(cur_inv.location, []).append({
            "id": cur_inv.id,
            "name_ru": cur_inv.name_ru,
            "first_name": cur_inv.name_ru.split()[0],
            "is_active": idx == st.active_investigator_index,
            "is_lead": idx == st.lead_index,
        })
    clues_at = {c.location for c in st.clues_on_board}
    myst_loc = st.active_mystery.token_location if (st.active_mystery and not st.active_mystery.solved) else None
    rumor_loc = st.rumor.location if st.rumor else None
    rumor_mu = bool(st.rumor and st.rumor.contact_kind == "mu_portal")

    cur_loc = ctx.catalog.locations[inv.location]
    cur_neighbors = cur_loc.neighbors()
    cur_gates_here = any(g.location == inv.location for g in st.gates)
    free_left = not st.free_move_used_this_turn
    loc_map = ctx.catalog.locations

    def _bfs_route(src: str, dst: str) -> list[dict[str, str]]:
        if src == dst:
            return []
        q: list[tuple[str, list[dict[str, str]]]] = [(src, [])]
        seen = {src}
        while q:
            cur_id, path = q.pop(0)
            loc_obj = loc_map.get(cur_id)
            if not loc_obj:
                continue
            for nid, rtype in loc_obj.neighbors().items():
                step = {"id": nid, "name_ru": ctx.loc_name(nid), "route_type": rtype, "route_ru": ROUTE_RU.get(rtype, rtype)}
                new_path = path + [step]
                if nid == dst:
                    return new_path
                if nid not in seen:
                    seen.add(nid)
                    q.append((nid, new_path))
        return []

    def _loc_entry(loc_id: str) -> dict[str, Any]:
        loc = loc_map[loc_id]
        nbs = []
        for nid, rtype in loc.neighbors().items():
            can_reach = False
            needs_ticket = False
            if loc_id == inv.location and "detained" not in inv.conditions:
                if not free_left and not cur_gates_here:
                    if rtype in ("train", "ship"):
                        want_t = rtype
                        can_reach = want_t in inv.tickets
                        needs_ticket = True
                    else:
                        # Uncharted trail cannot be taken once free move for this turn is already spent (and is NEVER a ship!)
                        can_reach = False
                        needs_ticket = False
                elif cur_gates_here:
                    if rtype in ("train", "ship"):
                        want_t = rtype
                        can_reach = want_t in inv.tickets
                        needs_ticket = True
                    else:
                        can_reach = False
                        needs_ticket = False
                else:
                    can_reach = True
                    needs_ticket = False
            nbs.append({
                "id": nid,
                "name_ru": ctx.loc_name(nid),
                "route_type": rtype,
                "route_ru": ROUTE_RU.get(rtype, rtype),
                "reachable_now": can_reach,
                "needs_ticket": needs_ticket,
                "is_free": bool(loc_id == inv.location and can_reach and not needs_ticket),
            })
        path_steps = _bfs_route(inv.location, loc_id) if loc_id != inv.location else []
        path_summary = ""
        if path_steps:
            step_strs = [f"{s['name_ru']} ({s['route_ru']})" for s in path_steps]
            hops = len(path_steps)
            hop_word = "переход" if hops == 1 else ("перехода" if 2 <= hops <= 4 else "переходов")
            path_summary = f"Маршрут ({hops} {hop_word}): " + " -> ".join(step_strs)
        coords = BOARD_COORDS.get(loc_id, (500, 280))
        portal_omen = PORTAL_OMEN_BY_LOCATION.get(loc_id)
        return {
            "id": loc_id,
            "name_ru": loc.name_ru,
            "space": loc.space,
            "space_ru": SPACE_RU.get(loc.space, loc.space),
            "x": coords[0],
            "y": coords[1],
            "portal_omen": portal_omen,
            "is_here": loc_id == inv.location,
            "investigators": invs_by_loc.get(loc_id, []),
            "gates": gates_by_loc.get(loc_id, []),
            "monsters": mons_by_loc.get(loc_id, []),
            "has_clue": loc_id in clues_at,
            "is_expedition": loc_id == st.expedition_location,
            "is_mystery_target": loc_id == myst_loc,
            "is_rumor_target": loc_id == rumor_loc,
            "rumor_name_ru": st.rumor.name_ru if (loc_id == rumor_loc and st.rumor) else None,
            "rumor_how_to_solve_ru": st.rumor.how_to_solve_ru if (loc_id == rumor_loc and st.rumor) else None,
            "is_mu_rumor": bool(loc_id == rumor_loc and rumor_mu),
            "is_neighbor": loc_id in cur_neighbors,
            "neighbor_route": ROUTE_RU.get(cur_neighbors[loc_id], "") if loc_id in cur_neighbors else "",
            "neighbors": nbs,
            "path_from_here": path_steps,
            "route_summary_ru": path_summary,
        }

    cities = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "city"]
    wilds = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "wild"]
    seas = [_loc_entry(lid) for lid, loc in ctx.catalog.locations.items() if loc.space == "sea"]

    # Deduplicated undirected roads across all 36 board locations for SVG world map
    roads: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for lid, loc in ctx.catalog.locations.items():
        for nid, rtype in loc.neighbors().items():
            a, b = (lid, nid) if lid < nid else (nid, lid)
            key = (a, b, rtype)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            ca = BOARD_COORDS.get(a, (500, 280))
            cb = BOARD_COORDS.get(b, (500, 280))
            wrap = abs(ca[0] - cb[0]) > 620
            roads.append({
                "from": a,
                "to": b,
                "route_type": rtype,
                "wrap": wrap,
            })

    return {
        "cities": cities,
        "wilds": wilds,
        "seas": seas,
        "roads": roads,
        "current_location": _loc_entry(inv.location),
        "free_move_available": free_left,
        "tickets": list(inv.tickets),
    }


def ask_to_dict(ask: Ask | None) -> dict[str, Any] | None:
    if ask is None:
        return None
    if isinstance(ask, AskChoice):
        return {
            "kind": "choice",
            "choice_kind": ask.kind,
            "prompt_ru": ask.prompt_ru,
            "options": [{"id": o.id, "label_ru": o.label_ru} for o in ask.options],
        }
    if isinstance(ask, AskYesNo):
        return {
            "kind": "yes_no",
            "yes_kind": ask.kind,
            "prompt_ru": ask.prompt_ru,
            "yes_label_ru": ask.yes_label_ru,
            "no_label_ru": ask.no_label_ru,
        }
    if isinstance(ask, AskDieReroll):
        return {
            "kind": "reroll_die",
            "prompt_ru": ask.prompt_ru,
            "skill": ask.skill,
            "skill_ru": SKILL_RU.get(ask.skill, ask.skill),
            "purpose": ask.purpose,
            "rolls": list(ask.rolls),
            "success_faces": list(ask.success_faces),
            "clues_count": ask.clues_count,
            "needed": ask.needed,
            "free_reroll_source": ask.free_reroll_source,
            "can_cigarette_case": ask.can_cigarette_case,
            "dice_breakdown_ru": ask.dice_breakdown_ru,
        }
    return None


def _mythos_effects_list(card: dict[str, Any]) -> list[str]:
    from .data.board import LOCATIONS_BY_ID
    fx: list[str] = []
    if card.get("open_gates"):
        n = card["open_gates"]
        fx.append(f"Открыть врата: {n} (и выложить по 1 монстру в каждом).")
    if card.get("spawn_clues"):
        n = card["spawn_clues"]
        fx.append(f"Выложить улик на поле: {n}.")
    if card.get("event") and card["event"] in MYTHOS_EVENT_RU:
        fx.append(MYTHOS_EVENT_RU[card["event"]])
    rum = card.get("rumor")
    if rum:
        loc_r = LOCATIONS_BY_ID[rum["location"]].name_ru if rum.get("location") in LOCATIONS_BY_ID else "поле"
        fx.append(f"Начать слух «{rum['name_ru']}» ({loc_r}, жетонов Древних: {rum.get('tokens', 3)}).")
        if rum.get("how_to_solve_ru"):
            fx.append(f"Как закрыть: {rum['how_to_solve_ru']}")
    return fx


def extract_visual_events(ctx: GameCtx, events: list[Any]) -> list[dict[str, Any]]:
    """Convert domain events into rich structured visual cards for the live UI event feed."""
    from .data.cards import MYTHOS_CARDS
    from .events import (
        AncientOneAwakened,
        ArtifactGained,
        AssetAcquired,
        AssetDiscarded,
        AssetGained,
        ClueGained,
        ClueSpent,
        CombatStarted,
        ConditionDiscarded,
        ConditionGained,
        ConditionReckoned,
        ConditionRecoveryChecked,
        DoomChanged,
        ExpeditionContactResolved,
        FocusGained,
        GameEnded,
        GateClosed,
        GateOpened,
        HealthChanged,
        HorrorChecked,
        InvestigatorDefeated,
        LocationContactResolved,
        MonsterDefeated,
        MonsterSpawned,
        MonsterSurge,
        Moved,
        MysteryContactResolved,
        MysterySolved,
        MythosCardDrawn,
        MythosResolved,
        OmenAdvanced,
        Rested,
        RoundStarted,
        RumorContactResolved,
        RumorEnded,
        RumorStarted,
        SanityChanged,
        SearchContactResolved,
        SkillImproved,
        SpellCast,
        SpellFlipped,
        SpellGained,
        StrengthChecked,
    )

    out: list[dict[str, Any]] = []
    inv_name = ctx.inv.name_ru.split()[0]
    has_rested = any(isinstance(e, Rested) for e in events)
    for ev in events:
        if isinstance(ev, MythosCardDrawn):
            c = MYTHOS_CARDS.get(ev.card_id, {})
            col = c.get("color", "yellow")
            out.append({
                "kind": "mythos_card",
                "icon": "МИФ",
                "theme": f"mythos-{col}",
                "title_ru": f"Карта Мифа: «{ev.name_ru}»",
                "detail_ru": f"{COLOR_RU.get(col, col)} карта · Стадия {ev.stage}",
                "effects_ru": _mythos_effects_list(c),
                "card_type": "mythos",
                "card_id": ev.card_id,
                "mythos_color": col,
            })
        elif isinstance(ev, MythosResolved):
            out.append({
                "kind": "mythos_resolved",
                "icon": "ИТОГ",
                "theme": "warn",
                "title_ru": f"Разыграна карта «{ev.name_ru}»",
                "detail_ru": ev.summary,
                "card_type": "mythos",
                "card_id": ev.card_id,
            })
        elif isinstance(ev, HealthChanged):
            if has_rested and ev.reason == "отдых":
                continue
            diff = ev.new - ev.old
            if diff != 0:
                sign = "+" if diff > 0 else ""
                out.append({
                    "kind": "health",
                    "icon": "❤ HP",
                    "theme": "bad" if diff < 0 else "good",
                    "title_ru": f"{inv_name}: Здоровье {sign}{diff} ({ev.old} → {ev.new}/{ev.max_hp})",
                    "detail_ru": ev.reason,
                    "card_type": "investigators",
                    "card_id": ctx.inv.id,
                })
        elif isinstance(ev, SanityChanged):
            if has_rested and ev.reason == "отдых":
                continue
            diff = ev.new - ev.old
            if diff != 0:
                sign = "+" if diff > 0 else ""
                out.append({
                    "kind": "sanity",
                    "icon": "🧠 РАСС",
                    "theme": "warn" if diff < 0 else "good",
                    "title_ru": f"{inv_name}: Рассудок {sign}{diff} ({ev.old} → {ev.new}/{ev.max_sanity})",
                    "detail_ru": ev.reason,
                    "card_type": "investigators",
                    "card_id": ctx.inv.id,
                })
        elif isinstance(ev, Rested):
            parts = []
            if ev.hp_after > ev.hp_before:
                parts.append(f"здоровье +{ev.hp_after - ev.hp_before} ({ev.hp_after}/{ev.max_hp})")
            if ev.sanity_after > ev.sanity_before:
                parts.append(f"рассудок +{ev.sanity_after - ev.sanity_before} ({ev.sanity_after}/{ev.max_sanity})")
            parts.append(f"фокус: {ev.focus_after}")
            out.append({
                "kind": "rest",
                "icon": "ОТДЫХ",
                "theme": "good",
                "title_ru": f"{ctx.inv.name_ru}: Отдых",
                "detail_ru": ", ".join(parts),
                "card_type": "investigators",
                "card_id": ctx.inv.id,
            })
        elif isinstance(ev, DoomChanged):
            diff = ev.new - ev.old
            if diff != 0:
                sign = "+" if diff > 0 else ""
                out.append({
                    "kind": "doom",
                    "icon": "БЕЗЫСХ",
                    "theme": "bad" if diff > 0 else "good",
                    "title_ru": f"Безысходность {sign}{diff} ({ev.old} → {ev.new}/{ev.max_doom})",
                    "detail_ru": ev.reason,
                })
        elif isinstance(ev, ConditionGained):
            cdef = ctx.catalog.conditions.get(ev.condition_id)
            cdesc = (cdef.description_ru[:110] + "…") if (cdef and len(cdef.description_ru) > 110) else (cdef.description_ru if cdef else "")
            out.append({
                "kind": "condition_card",
                "icon": "СОСТ.",
                "theme": "bad",
                "title_ru": f"{inv_name}: Получено состояние «{ev.name_ru}»",
                "detail_ru": f"{ev.source}" + (f" — {cdesc}" if cdesc else ""),
                "card_type": "conditions",
                "card_id": ev.condition_id,
            })
        elif isinstance(ev, ConditionDiscarded):
            out.append({
                "kind": "condition_discarded",
                "icon": "СБРОС",
                "theme": "good",
                "title_ru": f"Сброшено состояние: «{ev.name_ru}»",
                "detail_ru": ev.reason,
                "card_type": "conditions",
                "card_id": ev.condition_id,
            })
        elif isinstance(ev, ConditionRecoveryChecked):
            cname = ctx.condition_def(ev.condition_id).name_ru if ev.condition_id in ctx.catalog.conditions else ev.condition_id
            out.append({
                "kind": "condition_check",
                "icon": "ПРОВ." if not ev.passed else "УСПЕХ",
                "theme": "good" if ev.passed else "warn",
                "title_ru": f"«{cname}» ({ev.context}): {'сброшено!' if ev.passed else 'неуспех — остаётся'}",
                "detail_ru": f"Бросок кубика: {ev.die} (нужно {ev.needed})",
                "card_type": "conditions",
                "card_id": ev.condition_id,
            })
        elif isinstance(ev, ConditionReckoned):
            cname = ctx.condition_def(ev.condition_id).name_ru if ev.condition_id in ctx.catalog.conditions else ev.condition_id
            is_ok = "сброшен" in ev.summary.lower() or "пройдена" in ev.summary.lower()
            out.append({
                "kind": "condition_reckoned",
                "icon": "РАСПЛ.",
                "theme": "good" if is_ok else "warn",
                "title_ru": f"Проверка состояния «{cname}»",
                "detail_ru": ev.summary,
                "card_type": "conditions",
                "card_id": ev.condition_id,
            })
        elif isinstance(ev, AssetGained):
            out.append({
                "kind": "asset_gained",
                "icon": "АКТИВ",
                "theme": "gold",
                "title_ru": f"Получен актив: «{ev.name_ru}»",
                "detail_ru": f"Источник: {ev.source}",
                "card_type": "assets",
                "card_id": ev.asset_id,
            })
        elif isinstance(ev, AssetAcquired):
            aname = ctx.asset_def(ev.asset_id).name_ru if ev.asset_id in ctx.catalog.assets else ev.asset_id
            out.append({
                "kind": "asset_gained",
                "icon": "АКТИВ",
                "theme": "gold",
                "title_ru": f"Куплен актив: «{aname}»",
                "detail_ru": f"Цена: {ev.cost}",
                "card_type": "assets",
                "card_id": ev.asset_id,
            })
        elif isinstance(ev, AssetDiscarded):
            out.append({
                "kind": "asset_discarded",
                "icon": "СБРОС",
                "theme": "warn",
                "title_ru": f"Сброшен актив: «{ev.name_ru}»",
                "detail_ru": ev.reason,
                "card_type": "assets",
                "card_id": ev.asset_id,
            })
        elif isinstance(ev, ArtifactGained):
            out.append({
                "kind": "artifact_gained",
                "icon": "АРТЕФ",
                "theme": "purple",
                "title_ru": f"Получен артефакт: «{ev.name_ru}»",
                "detail_ru": f"Источник: {ev.source}",
                "card_type": "artifacts",
                "card_id": ev.artifact_id,
            })
        elif isinstance(ev, SpellGained):
            out.append({
                "kind": "spell_gained",
                "icon": "МАГИЯ",
                "theme": "spell",
                "title_ru": f"Изучено заклинание: «{ev.name_ru}»",
                "detail_ru": f"Источник: {ev.source}",
                "card_type": "spells",
                "card_id": ev.spell_id,
            })
        elif isinstance(ev, SpellCast):
            out.append({
                "kind": "spell_card",
                "icon": "МАГИЯ",
                "theme": "good" if ev.passed else "bad",
                "title_ru": f"Заклинание «{ev.name_ru}» ({'успех' if ev.passed else 'провал'})",
                "detail_ru": ev.summary,
                "card_type": "spells",
                "card_id": ev.spell_id,
            })
        elif isinstance(ev, SpellFlipped):
            out.append({
                "kind": "spell_flipped",
                "icon": "ОБОРОТ",
                "theme": "warn",
                "title_ru": f"«{ev.name_ru}»: {'оборот карты' if ev.flipped_now else 'снова лицевой стороной'}",
                "detail_ru": "Сработала проверка оборота заклинания" if ev.flipped_now else "Заклинание снова готово к чтению",
                "card_type": "spells",
                "card_id": ev.spell_id,
            })
        elif isinstance(ev, ClueGained):
            out.append({
                "kind": "clue_gained",
                "icon": "УЛИКА",
                "theme": "good",
                "title_ru": f"+1 улика ({ev.clue_id})",
                "detail_ru": ev.source,
            })
        elif isinstance(ev, ClueSpent):
            out.append({
                "kind": "clue_spent",
                "icon": "УЛИКА",
                "theme": "",
                "title_ru": f"Потрачена улика ({ev.clue_id})",
                "detail_ru": ev.purpose,
            })
        elif isinstance(ev, FocusGained):
            out.append({
                "kind": "focus_gained",
                "icon": "ФОКУС",
                "theme": "good",
                "title_ru": f"Получен фокус +{ev.delta}",
                "detail_ru": f"{ev.source} (всего: {ctx.inv.focus})",
            })
        elif isinstance(ev, SkillImproved):
            out.append({
                "kind": "skill_improved",
                "icon": "НАВЫК",
                "theme": "good",
                "title_ru": f"Улучшен навык: {SKILL_RU.get(ev.skill, ev.skill)} (+{ev.new_bonus})",
                "detail_ru": ev.source,
            })
        elif isinstance(ev, Moved):
            rt = {"train": "поезд", "ship": "корабль", "uncharted": "тропа", "akachi_ability": "шаманка"}.get(ev.route_type, ev.route_type)
            out.append({
                "kind": "moved",
                "icon": "ХОД",
                "theme": "",
                "title_ru": f"{inv_name}: {ctx.loc_name(ev.from_location)} → {ctx.loc_name(ev.to_location)}",
                "detail_ru": rt + ("" if ev.spent_ticket else " (бесплатно)"),
            })
        elif isinstance(ev, GateOpened):
            out.append({
                "kind": "gate_opened",
                "icon": "ВРАТА",
                "theme": "bad",
                "title_ru": f"Открыты врата: {ctx.loc_name(ev.location)}",
                "detail_ru": f"Символ: {ANCEINT_OMEN_ICON.get(ev.omen, ev.omen)}",
            })
        elif isinstance(ev, GateClosed):
            out.append({
                "kind": "gate_closed",
                "icon": "ВРАТА",
                "theme": "good",
                "title_ru": f"Врата закрыты: {ctx.loc_name(ev.location)}",
                "detail_ru": f"Безысходность {ev.doom_before} → {ev.doom_after}",
            })
        elif isinstance(ev, MonsterSpawned):
            out.append({
                "kind": "monster_spawned",
                "icon": "МОНСТР",
                "theme": "bad",
                "title_ru": f"Появился монстр: {ev.monster_name_ru}",
                "detail_ru": ctx.loc_name(ev.location),
                "card_type": "monsters",
                "card_id": ev.monster_id,
            })
        elif isinstance(ev, MonsterDefeated):
            out.append({
                "kind": "monster_defeated",
                "icon": "БОЙ",
                "theme": "good",
                "title_ru": f"Побеждён монстр: {ev.monster_name_ru}",
                "detail_ru": ctx.loc_name(ev.location),
            })
        elif isinstance(ev, MonsterSurge):
            out.append({
                "kind": "monster_surge",
                "icon": "НАПЛЫВ",
                "theme": "bad",
                "title_ru": f"Наплыв монстров: +{ev.monsters_spawned}",
                "detail_ru": ev.reason,
            })
        elif isinstance(ev, CombatStarted):
            out.append({
                "kind": "combat_started",
                "icon": "БОЙ",
                "theme": "bad",
                "title_ru": f"Бой с монстром: {ev.monster_name_ru}",
                "detail_ru": "Боевой контакт",
            })
        elif isinstance(ev, HorrorChecked):
            out.append({
                "kind": "horror",
                "icon": "УЖАС",
                "theme": "good" if ev.passed else "warn",
                "title_ru": f"Ужас ({ev.monster_name_ru}): {'пройден' if ev.passed else f'−{ev.lost_sanity} рассудка'}",
                "detail_ru": "Особый эффект победил монстра!" if ev.defeated_by_special else "",
            })
        elif isinstance(ev, StrengthChecked):
            out.append({
                "kind": "strength",
                "icon": "СИЛА",
                "theme": "good" if ev.monster_defeated else "warn",
                "title_ru": f"Сила ({ev.monster_name_ru}): {'победа!' if ev.monster_defeated else f'−{ev.damage_taken} HP'}",
                "detail_ru": f"Успехов: {ev.successes}, осталось стойкости: {ev.hp_left}",
            })
        elif isinstance(ev, (LocationContactResolved, SearchContactResolved, ExpeditionContactResolved)):
            kind_lbl = "Поиск" if isinstance(ev, SearchContactResolved) else ("Экспедиция" if isinstance(ev, ExpeditionContactResolved) else "Контакт")
            out.append({
                "kind": "contact_resolved",
                "icon": kind_lbl[:5].upper(),
                "theme": "good" if ev.passed else "warn",
                "title_ru": f"{kind_lbl} ({ctx.loc_name(ev.location)}): {'успех' if ev.passed else 'неуспех'}",
                "detail_ru": ev.summary,
            })
        elif isinstance(ev, MysteryContactResolved):
            out.append({
                "kind": "mystery_contact",
                "icon": "ТАЙНА",
                "theme": "good",
                "title_ru": f"Контакт тайны ({ev.mystery_id})",
                "detail_ru": ev.summary,
            })
        elif isinstance(ev, RumorContactResolved):
            out.append({
                "kind": "rumor_contact",
                "icon": "СЛУХ",
                "theme": "good" if ev.solved else "warn",
                "title_ru": f"Контакт слуха ({ev.rumor_id})",
                "detail_ru": ev.summary,
            })
        elif isinstance(ev, OmenAdvanced):
            extra = " (жетон Древних!)" if ev.elder_token_triggered else ""
            doom_s = f", безысходность +{ev.doom_added}" if ev.doom_added else ""
            out.append({
                "kind": "omen_advanced",
                "icon": "ЗНАМ.",
                "theme": "bad" if ev.doom_added else "",
                "title_ru": f"Знамение: {OMEN_RU.get(ev.symbol, ev.symbol)}{doom_s}{extra}",
                "detail_ru": "",
            })
        elif isinstance(ev, RumorStarted):
            out.append({
                "kind": "rumor_started",
                "icon": "СЛУХ",
                "theme": "bad",
                "title_ru": f"Начат слух: «{ev.name_ru}»",
                "detail_ru": f"Локация: {ctx.loc_name(ev.location)}" if ev.location else ev.rumor_id,
                "card_type": "rumor",
                "card_id": ev.rumor_id,
            })
        elif isinstance(ev, RumorEnded):
            out.append({
                "kind": "rumor_ended",
                "icon": "СЛУХ",
                "theme": "good" if ev.solved else "bad",
                "title_ru": f"Слух «{ev.name_ru}» {'прекращён' if ev.solved else 'провален'}",
                "detail_ru": ev.reason,
            })
        elif isinstance(ev, MysterySolved):
            out.append({
                "kind": "mystery_solved",
                "icon": "ТАЙНА",
                "theme": "good",
                "title_ru": f"Разгадана тайна: «{ev.title_ru}» ({ev.solved_count}/{ev.needed_total})",
                "detail_ru": ev.mystery_id,
            })
        elif isinstance(ev, AncientOneAwakened):
            out.append({
                "kind": "awakened",
                "icon": "УЖАС",
                "theme": "bad",
                "title_ru": f"Пробуждение Древнего: «{ev.title_ru}»",
                "detail_ru": ev.story_ru,
                "card_type": "ancients",
                "card_id": ev.ancient_id,
            })
        elif isinstance(ev, InvestigatorDefeated):
            out.append({
                "kind": "inv_defeated",
                "icon": "ВЫБЫЛ",
                "theme": "bad",
                "title_ru": f"{ctx.inv.name_ru} выбыл!",
                "detail_ru": ev.reason,
            })
        elif isinstance(ev, GameEnded):
            out.append({
                "kind": "game_ended",
                "icon": "ИТОГ",
                "theme": "good" if ev.result == "won" else "bad",
                "title_ru": "ПОБЕДА!" if ev.result == "won" else "ПОРАЖЕНИЕ",
                "detail_ru": ev.reason_ru,
            })
        elif isinstance(ev, RoundStarted):
            out.append({
                "kind": "round",
                "icon": "РАУНД",
                "theme": "gold",
                "title_ru": f"Раунд {ev.round_number}",
                "detail_ru": "",
            })
    return out


def serialize_engine(engine: GameEngine, log_offset: int = 0, event_offset: int = 0) -> dict[str, Any]:
    ctx = engine.ctx
    st = engine.state
    invs_data = []
    for idx, cur_inv in enumerate(st.investigators):
        skills_detailed = {}
        for sk in ("lore", "influence", "observation", "strength", "will"):
            base = cur_inv.skills.get(sk, 1)
            imp = cur_inv.skill_bonuses.get(sk, 0)
            skills_detailed[sk] = {
                "base": base,
                "bonus": imp,
                "total": cur_inv.skill_value(sk),
                "name_ru": SKILL_RU[sk],
            }
        invs_data.append({
            "index": idx,
            "id": cur_inv.id,
            "name_ru": cur_inv.name_ru,
            "title_ru": cur_inv.title_ru,
            "location": cur_inv.location,
            "location_ru": ctx.loc_name(cur_inv.location),
            "hp": cur_inv.hp,
            "max_hp": cur_inv.max_hp,
            "sanity": cur_inv.sanity,
            "max_sanity": cur_inv.max_sanity,
            "skills": skills_detailed,
            "clues": list(cur_inv.clues),
            "focus": cur_inv.focus,
            "tickets": list(cur_inv.tickets),
            "assets": [
                {
                    "id": a,
                    "name_ru": ctx.asset_def(a).name_ru if a in ctx.catalog.assets else a,
                    "desc_ru": ctx.asset_def(a).description_ru if a in ctx.catalog.assets else "",
                }
                for a in cur_inv.assets
            ],
            "artifacts": [
                {
                    "id": a,
                    "name_ru": ctx.artifact_def(a).name_ru if a in ctx.catalog.artifacts else a,
                    "desc_ru": ctx.artifact_def(a).description_ru if a in ctx.catalog.artifacts else "",
                }
                for a in cur_inv.artifacts
            ],
            "spells": [
                {
                    "id": sp,
                    "name_ru": ctx.spell_def(sp).name_ru if sp in ctx.catalog.spells else sp,
                    "phase": ctx.spell_def(sp).phase if sp in ctx.catalog.spells else "",
                    "desc_ru": ctx.spell_def(sp).description_ru if sp in ctx.catalog.spells else "",
                    "used": sp in cur_inv.spell_uses_this_round,
                }
                for sp in cur_inv.spells
            ],
            "conditions": [
                {
                    "id": c,
                    "name_ru": ctx.condition_def(c).name_ru if c in ctx.catalog.conditions else c,
                    "kind": ctx.condition_def(c).kind if c in ctx.catalog.conditions else "",
                }
                for c in cur_inv.conditions
            ],
            "is_lead": idx == st.lead_index,
            "is_active": idx == st.active_investigator_index,
        })

    active_myst = None
    if st.active_mystery:
        from .rules.ancients import mystery_how_to_solve_ru
        m = st.active_mystery
        how_myst, hint_myst = mystery_how_to_solve_ru(m, ctx)
        # Pick optional quick-focus location (for tunguska_elder / true_name) or matching gate for myst03!
        target_loc = m.token_location
        if not target_loc and m.kind == "gate_match_omen":
            mg = next((g for g in st.gates if g.omen == st.omen), None)
            if mg:
                target_loc = mg.location
        elif not target_loc and m.kind == "monster_hunt" and st.monsters:
            target_loc = st.monsters[0].location
        elif not target_loc and m.kind == "yog_gate_seal" and st.gates:
            target_loc = st.gates[0].location
        if m.kind in ("tunguska_elder", "true_name"):
            cur_tokens = m.elder_tokens
        elif m.kind == "clue_on_gain":
            cur_tokens = m.clue_tokens
        elif m.kind in ("monster_hunt", "yog_gate_seal"):
            cur_tokens = m.counter_tokens
        else:
            cur_tokens = max(m.elder_tokens, m.clue_tokens, m.counter_tokens)
        active_myst = {
            "id": m.id,
            "title_ru": m.title_ru,
            "kind": m.kind,
            "elder_tokens": m.elder_tokens,
            "clue_tokens": m.clue_tokens,
            "counter_tokens": m.counter_tokens,
            "current_tokens": cur_tokens,
            "tokens_needed": m.tokens_needed,
            "token_location": m.token_location,
            "token_location_ru": ctx.loc_name(m.token_location) if m.token_location else None,
            "target_map_location": target_loc,
            "target_map_location_ru": ctx.loc_name(target_loc) if target_loc else None,
            "investigator_at_target": bool(target_loc and st.inv.location == target_loc),
            "how_to_solve_ru": how_myst,
            "live_hint_ru": hint_myst,
            "solved": m.solved,
        }

    rumor_d = None
    if st.rumor:
        r = st.rumor
        active_inv = st.inv
        need_c = max(1, r.clues_needed)
        need_clues_now = 0 if r.contact_kind == "mu_portal" else need_c
        how_ru = r.how_to_solve_ru
        if not how_ru and r.id == "blue_myth_01":
            how_ru = "Отправьтесь в Антарктику и выберите контакт слуха «Таинственное сияние»: пройдите проверку Наблюдения и при успехе потратьте 1 улику, чтобы прекратить слух."
        elif not how_ru and r.location:
            how_ru = f"Отправьтесь в локацию «{ctx.loc_name(r.location)}» и выберите контакт слуха «{r.name_ru}»."
        eff_ru = r.effect_ru
        if r.gate_close_forbidden:
            eff_ru = (
                f"Пока слух активен, врата нельзя закрывать. Каждую фазу Мифа (во время Расплаты) "
                f"с карты снимается 1 жетон Древних (осталось: {r.tokens}). Когда останется 0 — "
                f"безысходность вырастет на +1 за каждые открытые врата."
            )
        elif not eff_ru and r.on_zero_doom > 0:
            eff_ru = (
                f"Каждую фазу Мифа (во время Расплаты) с карты снимается 1 жетон Древних (осталось: {r.tokens}). "
                f"Когда останется 0 — безысходность вырастет на +{r.on_zero_doom}."
            )
        elif not eff_ru:
            eff_ru = f"Каждую фазу Мифа (во время Расплаты) с карты снимается 1 жетон Древних (осталось: {r.tokens}). Если закончатся — слух провалится."
        rumor_d = {
            "id": r.id,
            "name_ru": r.name_ru,
            "location": r.location,
            "location_ru": ctx.loc_name(r.location) if r.location else None,
            "contact_kind": r.contact_kind,
            "tokens": r.tokens,
            "gate_close_forbidden": r.gate_close_forbidden,
            "clues_needed": need_clues_now,
            "inv_has_enough_clues": len(active_inv.clues) >= need_clues_now,
            "investigator_at_rumor_loc": bool(r.location and active_inv.location == r.location),
            "how_to_solve_ru": how_ru,
            "effect_ru": eff_ru,
        }

    gates_d = [
        {"location": g.location, "location_ru": ctx.loc_name(g.location), "omen": g.omen, "omen_ru": ANCEINT_OMEN_ICON.get(g.omen, g.omen)}
        for g in st.gates
    ]
    monsters_d = [
        {
            "instance_id": m.instance_id,
            "name_ru": ctx.monster_def(m.monster_id).name_ru,
            "location": m.location,
            "location_ru": ctx.loc_name(m.location),
            "toughness_left": m.toughness_left,
        }
        for m in st.monsters
    ]

    return {
        "status": st.status,
        "finished": engine.finished,
        "end_reason_ru": st.end_reason_ru,
        "round_number": st.round_number,
        "phase": st.phase,
        "phase_ru": PHASE_RU.get(st.phase, st.phase),
        "doom": st.doom,
        "max_doom": st.max_doom,
        "omen": st.omen,
        "omen_ru": OMEN_RU.get(st.omen, st.omen),
        "elder_tokens_on_omen": st.elder_tokens_on_omen,
        "elder_tokens_on_ancient": st.elder_tokens_on_ancient,
        "ancient_id": st.ancient_id,
        "ancient_name_ru": st.ancient_name_ru,
        "difficulty": st.difficulty,
        "difficulty_ru": DIFFICULTY_RU.get(st.difficulty, st.difficulty),
        "mysteries_solved_count": len(st.solved_mysteries),
        "mysteries_to_win": st.mysteries_to_win,
        "solved_mysteries": list(st.solved_mysteries),
        "active_mystery": active_myst,
        "rumor": rumor_d,
        "gates": gates_d,
        "monsters": monsters_d,
        "monster_limit": st.monster_limit,
        "clues_on_board_count": len(st.clues_on_board),
        "expedition_location": st.expedition_location,
        "expedition_location_ru": ctx.loc_name(st.expedition_location),
        "lead_index": st.lead_index,
        "active_investigator_index": st.active_investigator_index,
        "investigators": invs_data,
        "current_ask": ask_to_dict(engine.current_ask),
        "log_total": len(st.log),
        "new_log": st.log[max(0, log_offset):],
        "event_total": len(ctx.events),
        "new_visual_events": extract_visual_events(ctx, ctx.events[max(0, event_offset):]),
        "config": dict(ctx.game_config),
    }


def _safe_slot_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-а-яА-ЯёЁ]+", "_", (name or "quick").strip()).strip("_")
    return cleaned[:48] or "quick"


class GameSession:
    """Holds an active GameEngine instance and executes UI / mobile JSON actions."""

    def __init__(self, save_dir: str | Path | None = None, log_dir: str | Path | None = None) -> None:
        self.save_dir = Path(save_dir) if save_dir else Path.cwd() / "saves"
        self.logger = GameLogger(log_dir=log_dir if log_dir else default_log_dir())
        self.engine: GameEngine | None = None
        self.bot: SoloBot = SoloBot(seed=1042)
        self.log_cursor: int = 0
        self.event_cursor: int = 0

    def _consume_payload(self) -> dict[str, Any]:
        assert self.engine is not None
        payload = serialize_engine(self.engine, log_offset=self.log_cursor, event_offset=self.event_cursor)
        payload["log_file"] = self.logger.current_log_name
        self.log_cursor = payload["log_total"]
        self.event_cursor = payload["event_total"]
        if self.engine.finished or self.engine.state.round_number >= 1:
            try:
                self.save_slot("autosave")
            except Exception:
                pass
        return payload

    def ensure_game(self) -> dict[str, Any]:
        if self.engine is None:
            return self.new_game(seed=42, investigator_ids=("akachi",), ancient_id="azathoth", difficulty="normal")
        # On fresh page load / reload / phone connection, include recent log lines & visual events immediately
        if self.log_cursor >= len(self.engine.state.log) and self.engine.state.log:
            self.log_cursor = max(0, len(self.engine.state.log) - 60)
        if self.event_cursor >= len(self.engine.ctx.events) and self.engine.ctx.events:
            self.event_cursor = max(0, len(self.engine.ctx.events) - 12)
        return self._consume_payload()

    def new_game(
        self,
        *,
        seed: int = 42,
        investigator_ids: tuple[str, ...] | list[str] = ("akachi",),
        ancient_id: str = "azathoth",
        difficulty: str = "normal",
    ) -> dict[str, Any]:
        if isinstance(investigator_ids, str):
            investigator_ids = tuple(x.strip() for x in investigator_ids.split(",") if x.strip())
        else:
            investigator_ids = tuple(investigator_ids)
        self.engine = create_game(
            seed=int(seed),
            investigator_ids=investigator_ids or ("akachi",),
            ancient_id=ancient_id or "azathoth",
            difficulty=difficulty or "normal",
        )
        self.bot = SoloBot(seed=int(seed) + 1000)
        self.log_cursor = 0
        self.event_cursor = 0
        self.engine.start()
        self.logger.start_game(self.engine, label="ui")
        return self._consume_payload()

    def answer(self, reply: Any) -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        cur_ask = self.engine.current_ask
        if not self.engine.finished and cur_ask is not None:
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
        return self._consume_payload()

    def bot_step(self) -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        cur_ask = self.engine.current_ask
        if not self.engine.finished and cur_ask is not None:
            reply = self.bot.decide(cur_ask, self.engine.state)
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
        return self._consume_payload()

    def bot_play_until_action(self, max_steps: int = 25) -> dict[str, Any]:
        """Let bot play until it finishes current action/encounter phase or finishes game (useful in coop!)."""
        if self.engine is None:
            raise RuntimeError("No active game")
        steps = 0
        while (
            self.engine is not None
            and not self.engine.finished
            and self.engine.current_ask is not None
            and steps < max_steps
        ):
            cur_ask = self.engine.current_ask
            if steps > 0 and isinstance(cur_ask, AskChoice) and cur_ask.kind == "action":
                break
            reply = self.bot.decide(cur_ask, self.engine.state)
            self.engine.answer(reply)
            self.logger.record_step(self.engine, ask=cur_ask, reply=reply)
            steps += 1
        return self._consume_payload()

    def get_map(self) -> dict[str, Any]:
        if self.engine is None:
            self.ensure_game()
        assert self.engine is not None
        return map_payload(self.engine.ctx)

    def save_slot(self, name: str = "quick") -> dict[str, Any]:
        if self.engine is None:
            raise RuntimeError("No active game")
        self.save_dir.mkdir(parents=True, exist_ok=True)
        slot = _safe_slot_name(name)
        path = self.save_dir / f"{slot}.json"
        save_game(self.engine, path)
        return {"ok": True, "slot": slot, "path": str(path)}

    def load_slot(self, name: str = "quick") -> dict[str, Any]:
        slot = _safe_slot_name(name)
        path = self.save_dir / f"{slot}.json"
        if not path.exists():
            raise FileNotFoundError(f"Сохранение «{slot}» не найдено.")
        self.engine = load_game(path)
        self.log_cursor = max(0, len(self.engine.state.log) - 60)
        self.event_cursor = max(0, len(self.engine.ctx.events) - 12)
        self.logger.start_game(self.engine, label=f"load_{slot}")
        return self._consume_payload()

    def list_saves(self) -> list[dict[str, Any]]:
        if not self.save_dir.exists():
            return []
        out = []
        for p in sorted(self.save_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                st = raw.get("state", {})
                invs = [i.get("name_ru", "") for i in st.get("investigators", [])]
                out.append({
                    "slot": p.stem,
                    "ancient_name_ru": st.get("ancient_name_ru", ""),
                    "round_number": st.get("round_number", 1),
                    "status": st.get("status", "ongoing"),
                    "investigators": invs,
                })
            except Exception:
                continue
        return out

    def list_logs(self) -> list[dict[str, Any]]:
        anc_names = {k: v.name_ru for k, v in ANCIENT_ONES.items()}
        inv_names = {i.id: i.name_ru for i in INVESTIGATORS}
        out = self.logger.list_logs()
        for rec in out:
            aid = rec.get("ancient_id", "")
            rec["ancient_name_ru"] = anc_names.get(aid, aid)
            rec["investigators_ru"] = [inv_names.get(i, i) for i in rec.get("investigators", [])]
        return out

    def read_log(self, filename: str) -> dict[str, Any]:
        text = self.logger.read_log_text(filename)
        return {"file": filename, "text": text}
