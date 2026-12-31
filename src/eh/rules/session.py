from __future__ import annotations

import random
from pathlib import Path

from ..data.board import CITY_IDS, GATE_SPAWN_LOCATIONS, LOCATION_IDS, PORTAL_OMEN_BY_LOCATION, SEA_IDS
from ..data.cards import MONSTER_POOL_IDS, MYTHOS_CARDS, build_default_catalog
from ..data.spells import SPELL_DECK_IDS
from ..engine import EventBus, GameCtx, GameEngine, emit, open_gate, spawn_clue_on_board, spawn_monster
from ..events import GameEnded, GameStarted, InvestigatorTurnStarted, RoundStarted
from ..model import GameState, Investigator
from ..serialization import decode_answer_history, load_game_payload, state_from_dict
from .actions import run_action_phase
from .ancients import ANCIENT_ONES, ancient_cultist_special, make_ancient_mysteries, register_ancient_triggers
from .azathoth import make_azathoth_mysteries, register_azathoth_triggers
from .card_triggers import register_card_and_investigator_triggers
from .conditions import register_condition_triggers
from .contacts import run_encounter_phase
from .core_triggers import register_core_triggers
from .mythos import register_mythos_triggers, run_mythos_phase


def create_event_bus() -> EventBus:
    bus = EventBus()
    register_condition_triggers(bus)
    register_core_triggers(bus)
    register_card_and_investigator_triggers(bus)
    register_ancient_triggers(bus)
    register_mythos_triggers(bus)
    return bus


def _build_mythos_deck_for_ancient(ancient_id: str, rng) -> tuple[list[str], dict[int, list[str]]]:
    adef = ANCIENT_ONES.get(ancient_id, ANCIENT_ONES["azathoth"])
    pools: dict[str, list[str]] = {"green": [], "yellow": [], "blue": []}
    for cid, card in MYTHOS_CARDS.items():
        pools[card["color"]].append(cid)
    for lst in pools.values():
        rng.shuffle(lst)

    # Per-stage base card pools (respecting Azathoth's exact classic stage decks first when possible)
    stage_defaults: dict[int, dict[str, list[str]]] = {
        1: {
            "green": ["green_01", "green_02"],
            "yellow": ["yellow_01", "yellow_02", "yellow_05"],
            "blue": ["blue_01", "blue_09"],
        },
        2: {
            "green": ["green_03", "green_17", "green_04"],
            "yellow": ["yellow_04", "yellow_11", "yellow_16", "yellow_09", "yellow_13"],
            "blue": ["blue_05", "blue_12"],
        },
        3: {
            "green": ["green_06", "green_11", "green_12"],
            "yellow": ["yellow_03", "yellow_08", "yellow_12", "yellow_14", "yellow_17"],
            "blue": [],
        },
    }

    # Scale stage color counts cleanly to ~8 cards per stage (~24 cards total) while preserving exact Ancient One color ratios
    scaled_counts: dict[int, tuple[int, int, int]] = {}
    for stage in (1, 2, 3):
        g, y, b = adef.stage_color_counts[stage]
        tot = g + y + b
        if tot < 8:
            if b == 0:
                # No blue cards in this stage (e.g. Stage 3 for all, or Stage 2 for Cthulhu): scale green & yellow to 8
                new_g = max(g, round(g * 8 / tot))
                new_y = 8 - new_g
                scaled_counts[stage] = (new_g, new_y, 0)
            else:
                new_b = b
                rem = 8 - new_b
                new_g = max(g, round(g * rem / max(1, g + y)))
                new_y = rem - new_g
                scaled_counts[stage] = (new_g, new_y, new_b)
        else:
            scaled_counts[stage] = (g, y, b)

    used: set[str] = set()
    stages: dict[int, list[str]] = {}
    for stage in (1, 2, 3):
        need_g, need_y, need_b = scaled_counts[stage]
        picked_stage: list[str] = []
        for color, need_n in (("green", need_g), ("yellow", need_y), ("blue", need_b)):
            avail = [c for c in stage_defaults[stage][color] if c not in used]
            rng.shuffle(avail)
            if len(avail) < need_n:
                extra = [c for c in pools[color] if c not in used and c not in avail]
                avail.extend(extra)
            chosen = avail[:need_n]
            used.update(chosen)
            picked_stage.extend(chosen)
        rng.shuffle(picked_stage)
        stages[stage] = picked_stage

    full = stages[1] + stages[2] + stages[3]
    return full, stages


def _make_investigator_instance(inv_def, difficulty: str, clue_bank: list[str], used_starts: set[str]) -> Investigator:
    for cid in inv_def.starting_clues:
        if cid in clue_bank:
            clue_bank.remove(cid)
    start_loc = inv_def.start_location
    if start_loc in used_starts:
        avail_cities = [c for c in CITY_IDS if c not in used_starts]
        if avail_cities:
            start_loc = avail_cities[0]
    used_starts.add(start_loc)
    return Investigator(
        id=inv_def.id,
        name_ru=inv_def.name_ru,
        title_ru=inv_def.title_ru,
        location=start_loc,
        hp=inv_def.hp,
        max_hp=inv_def.max_hp,
        sanity=inv_def.sanity,
        max_sanity=inv_def.max_sanity,
        skills=dict(inv_def.skills),
        female=inv_def.female,
        clues=list(inv_def.starting_clues),
        focus=1 if difficulty == "easy" else 0,
        tickets=[],
        assets=list(inv_def.starting_assets),
        artifacts=[],
        spells=list(inv_def.starting_spells),
        conditions=[],
    )


def create_game(
    seed: int = 42,
    investigator_ids: tuple[str, ...] | list[str] = ("akachi",),
    ancient_id: str = "azathoth",
    difficulty: str = "normal",
) -> GameEngine:
    if isinstance(investigator_ids, str):
        investigator_ids = tuple(x.strip() for x in investigator_ids.split(",") if x.strip())
    else:
        investigator_ids = tuple(investigator_ids)
    if not investigator_ids or len(investigator_ids) > 4:
        raise ValueError("Must select between 1 and 4 investigators.")
    if len(set(investigator_ids)) != len(investigator_ids):
        raise ValueError("Duplicate investigators are not allowed.")
    if ancient_id not in ANCIENT_ONES:
        raise ValueError(f"Unknown ancient_id: {ancient_id}")

    catalog = build_default_catalog()
    for iid in investigator_ids:
        if iid not in catalog.investigators:
            raise ValueError(f"Unknown investigator_id: {iid}")
    adef = ANCIENT_ONES[ancient_id]

    rng = random.Random(seed)
    asset_deck = list(catalog.assets.keys())
    rng.shuffle(asset_deck)
    artifact_deck = list(catalog.artifacts.keys())
    rng.shuffle(artifact_deck)
    spell_deck = list(SPELL_DECK_IDS)
    rng.shuffle(spell_deck)

    clue_bank = [f"clue{i:02d}" for i in range(1, 37)]
    used_starts: set[str] = set()
    invs: list[Investigator] = []
    for iid in investigator_ids:
        invs.append(_make_investigator_instance(catalog.investigators[iid], difficulty, clue_bank, used_starts))

    half_ic_count = max(1, len(invs) // 2)  # Official EH rule: 1-3p -> 1, 4p -> 2
    monster_limit = 4 if len(invs) <= 2 else 5  # Official EH rule: 4 for 1-2p, 5 for 3-4p

    mythos_deck, stage_decks = _build_mythos_deck_for_ancient(ancient_id, rng)
    reserve = [asset_deck.pop(0) for _ in range(4)]

    true_name_loc = rng.choice(list(CITY_IDS) + list(SEA_IDS))
    mysteries = make_ancient_mysteries(
        ancient_id,
        rng,
        half_ic_count=half_ic_count,
        true_name_location=true_name_loc,
    )
    first_mystery = mysteries.pop(0)

    # Solo/Coop buffer for live-board normal difficulty (+3 Doom on normal, +5 on easy; hard = exact printed card doom)
    if difficulty == "hard":
        max_doom = adef.base_doom
    elif difficulty == "easy":
        max_doom = adef.base_doom + 5 + (1 if len(invs) >= 3 else 0)
    else:
        max_doom = adef.base_doom + 3 + (1 if len(invs) >= 3 else 0)

    state = GameState(
        seed=seed,
        ancient_id=ancient_id,
        ancient_name_ru=adef.name_ru,
        doom=0,
        max_doom=max_doom,
        omen_index=0,  # green
        elder_tokens_on_omen=adef.elder_tokens_on_omen,
        mysteries_to_win=3,
        investigators=invs,
        active_investigator_index=0,
        lead_index=0,
        difficulty=difficulty,
        gates=[],
        monsters=[],
        clues_on_board=[],
        reserve_assets=reserve,
        asset_deck=asset_deck,
        artifact_deck=artifact_deck,
        spell_deck=spell_deck,
        clue_bank=clue_bank,
        monster_pool=list(MONSTER_POOL_IDS),
        mythos_stage_decks=stage_decks,
        mythos_deck=mythos_deck,
        expedition_location="tunguska",
        active_mystery=first_mystery,
        pending_mysteries=mysteries,
        half_ic_count=half_ic_count,
        monster_limit=monster_limit,
    )

    bus = create_event_bus()
    ctx = GameCtx(
        state=state,
        catalog=catalog,
        bus=bus,
        rng=rng,
        game_config={
            "seed": seed,
            "investigator_ids": list(investigator_ids),
            "ancient_id": ancient_id,
            "difficulty": difficulty,
        },
    )
    return GameEngine(ctx, _setup_and_run_game(ctx))


def create_solo_game(
    seed: int = 42,
    investigator_id: str = "akachi",
    difficulty: str = "normal",
    ancient_id: str = "azathoth",
) -> GameEngine:
    return create_game(seed=seed, investigator_ids=(investigator_id,), ancient_id=ancient_id, difficulty=difficulty)


def create_solo_akachi_vs_azathoth(seed: int = 42, difficulty: str = "normal") -> GameEngine:
    return create_game(seed=seed, investigator_ids=("akachi",), ancient_id="azathoth", difficulty=difficulty)


def load_game(path: str | Path) -> GameEngine:
    """Restore a saved game from JSON (replaying answer_history to exact suspended Ask, or restoring snapshot)."""
    payload = load_game_payload(path)
    cfg = payload.get("game_config") or {}
    if cfg and payload.get("answer_history") is not None:
        eng = create_game(
            seed=cfg["seed"],
            investigator_ids=tuple(cfg["investigator_ids"]),
            ancient_id=cfg["ancient_id"],
            difficulty=cfg["difficulty"],
        )
        eng.ctx.answer_history = decode_answer_history(payload["answer_history"])
        return GameEngine(eng.ctx, _setup_and_run_game(eng.ctx))
    # Snapshot-only restore (useful for scenario injection / unit tests)
    st = state_from_dict(payload["state"])
    catalog = build_default_catalog()
    ctx = GameCtx(state=st, catalog=catalog, bus=create_event_bus(), rng=random.Random(st.seed), game_config=cfg)
    return GameEngine(ctx, iter([]))


def _setup_and_run_game(ctx: GameCtx):
    st = ctx.state
    lead = st.lead_investigator
    cultist_id = ancient_cultist_special(st.ancient_id)

    # Initial board setup (1 gate + 1 monster per solo/2p; +1 extra clue per additional investigator)
    gate_pool = ["arkham", "sanfrancisco", "tokyo", "london", "istanbul", "sydney"]
    for g_i in range(1 if len(st.investigators) <= 2 else 2):
        gate_loc = ctx.rng.choice(gate_pool)
        if any(g.location == gate_loc for g in st.gates):
            rem = [x for x in gate_pool if not any(g.location == x for g in st.gates)]
            gate_loc = rem[0] if rem else gate_loc
        yield from open_gate(ctx, gate_loc, PORTAL_OMEN_BY_LOCATION.get(gate_loc, st.omen))
        m_id = "cultist" if ctx.rng.random() < 0.45 else ctx.rng.choice(st.monster_pool)
        yield from spawn_monster(ctx, m_id, gate_loc)

    taken_locs = {i.location for i in st.investigators} | {g.location for g in st.gates}
    for _ in range(len(st.investigators)):
        cands = [loc for loc in LOCATION_IDS if loc not in taken_locs]
        if not cands:
            cands = list(LOCATION_IDS)
        clue_loc = ctx.rng.choice(cands)
        taken_locs.add(clue_loc)
        yield from spawn_clue_on_board(ctx, clue_loc)

    yield from emit(
        ctx,
        GameStarted(
            seed=st.seed,
            ancient_name_ru=st.ancient_name_ru,
            investigator_name_ru=lead.name_ru,
            start_location=lead.location,
        ),
    )

    # Main event-driven round loop (1..4 investigators, lead token order)
    while st.status == "ongoing":
        yield from emit(ctx, RoundStarted(round_number=st.round_number))

        num_invs = len(st.investigators)
        for step_i in range(num_invs):
            if st.status != "ongoing":
                break
            inv_idx = (st.lead_index + step_i) % num_invs
            ctx.set_active_investigator(inv_idx)
            yield from emit(
                ctx,
                InvestigatorTurnStarted(
                    investigator_id=st.inv.id,
                    investigator_name_ru=st.inv.name_ru,
                    is_lead=(inv_idx == st.lead_index),
                    phase="action",
                ),
            )
            yield from run_action_phase(ctx)
        if st.status != "ongoing":
            break

        num_invs = len(st.investigators)
        encounter_start_lead = st.lead_index
        for step_i in range(num_invs):
            if st.status != "ongoing":
                break
            inv_idx = (encounter_start_lead + step_i) % num_invs
            ctx.set_active_investigator(inv_idx)
            yield from emit(
                ctx,
                InvestigatorTurnStarted(
                    investigator_id=st.inv.id,
                    investigator_name_ru=st.inv.name_ru,
                    is_lead=(inv_idx == st.lead_index),
                    phase="encounter",
                ),
            )
            yield from run_encounter_phase(ctx, emit_phase=(step_i == 0))
        if st.status != "ongoing":
            break

        ctx.set_active_investigator(st.lead_index)
        yield from run_mythos_phase(ctx)
        if st.status != "ongoing":
            break

        if not st.mythos_deck:
            yield from emit(ctx, GameEnded("defeat", "Колода Мифа опустела. Сыщики проиграли."))
            break

        st.round_number += 1
