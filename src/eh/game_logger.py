from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .engine import GameEngine
from .serialization import state_to_dict


def default_log_dir() -> Path:
    # Repo root D:\Projects\eh-v2\logs (parent of src/)
    return Path(__file__).resolve().parents[2] / "logs"


def _snapshot_summary(engine: GameEngine) -> dict[str, Any]:
    st = engine.state
    return {
        "round": st.round_number,
        "phase": st.phase,
        "status": st.status,
        "doom": st.doom,
        "max_doom": st.max_doom,
        "omen": st.omen,
        "gates": [{"location": g.location, "omen": g.omen} for g in st.gates],
        "monsters": [{"id": m.monster_id, "location": m.location, "toughness": m.toughness_left} for m in st.monsters],
        "rumor": {"id": st.rumor.id, "location": st.rumor.location, "tokens": st.rumor.tokens} if st.rumor else None,
        "active_mystery": {"id": st.active_mystery.id, "elder": st.active_mystery.elder_tokens, "clue": st.active_mystery.clue_tokens, "counter": st.active_mystery.counter_tokens} if st.active_mystery else None,
        "solved_mysteries": list(st.solved_mysteries),
        "investigators": [
            {
                "id": i.id,
                "name_ru": i.name_ru,
                "location": i.location,
                "hp": i.hp,
                "max_hp": i.max_hp,
                "sanity": i.sanity,
                "max_sanity": i.max_sanity,
                "clues": len(i.clues),
                "focus": i.focus,
                "tickets": list(i.tickets),
                "assets": list(i.assets),
                "artifacts": list(i.artifacts),
                "spells": list(i.spells),
                "conditions": list(i.conditions),
                "skill_bonuses": dict(i.skill_bonuses),
            }
            for i in st.investigators
        ],
    }


def audit_game_engine(engine: GameEngine) -> list[str]:
    """Verify core Eldritch Horror engine invariants across state and emitted events. Returns list of violations."""
    issues: list[str] = []
    st = engine.state
    ctx = engine.ctx

    if not (0 <= st.doom <= st.max_doom):
        issues.append(f"Doom out of bounds: {st.doom}/{st.max_doom}")
    if st.elder_tokens_on_omen < 0:
        issues.append(f"Negative elder_tokens_on_omen: {st.elder_tokens_on_omen}")
    seen_gates: set[str] = set()
    for g in st.gates:
        if g.location in seen_gates:
            issues.append(f"Duplicate gate in {g.location}")
        seen_gates.add(g.location)
    if st.active_mystery and not st.active_mystery.solved:
        m = st.active_mystery
        for val in (m.elder_tokens, m.clue_tokens, m.counter_tokens):
            if val < 0 or val > m.tokens_needed:
                issues.append(f"Mystery {m.id} tokens out of bounds: {val}/{m.tokens_needed}")
    for inv in st.investigators:
        if not (0 <= inv.hp <= inv.max_hp):
            issues.append(f"{inv.name_ru} HP out of bounds: {inv.hp}/{inv.max_hp}")
        if not (0 <= inv.sanity <= inv.max_sanity):
            issues.append(f"{inv.name_ru} Sanity out of bounds: {inv.sanity}/{inv.max_sanity}")
        if inv.focus < 0 or inv.focus > 1:
            issues.append(f"{inv.name_ru} focus out of range: {inv.focus}")
        if len(inv.tickets) > 2:
            issues.append(f"{inv.name_ru} >2 tickets: {inv.tickets}")
        for sk, b in inv.skill_bonuses.items():
            if b < 0 or b > 1:
                issues.append(f"{inv.name_ru} skill_bonus out of range: {sk}={b}")
    if st.status in ("won", "defeat") and not st.end_reason_ru:
        issues.append("Finished game missing end_reason_ru")

    # Check event stream invariants across the entire game
    cur_round = 1
    gate_locs: set[str] = set()
    seen_mythos_cards: list[str] = []
    for ev in ctx.events:
        n = type(ev).__name__
        if n == "RoundStarted":
            cur_round = ev.round_number
        elif n == "Moved":
            if ev.from_location == ev.to_location:
                issues.append(f"R{cur_round}: Moved to same location {ev.from_location}")
        elif n == "GateOpened":
            if ev.location in gate_locs:
                issues.append(f"R{cur_round}: Duplicate GateOpened in {ev.location}")
            gate_locs.add(ev.location)
        elif n == "GateClosed":
            gate_locs.discard(ev.location)
        elif n == "DoomChanged":
            if ev.new < 0 or ev.new > ev.max_doom:
                issues.append(f"R{cur_round}: DoomChanged out of range {ev.old}->{ev.new}/{ev.max_doom}")
        elif n == "HealthChanged":
            if ev.new < 0 or ev.new > ev.max_hp:
                issues.append(f"R{cur_round}: HealthChanged out of range {ev.old}->{ev.new}/{ev.max_hp}")
        elif n == "SanityChanged":
            if ev.new < 0 or ev.new > ev.max_sanity:
                issues.append(f"R{cur_round}: SanityChanged out of range {ev.old}->{ev.new}/{ev.max_sanity}")
        elif n == "MythosCardDrawn":
            seen_mythos_cards.append(ev.card_id)
    if len(seen_mythos_cards) != len(set(seen_mythos_cards)):
        issues.append("Duplicate Mythos card drawn in a single game")

    # Check Russian log for obvious raw leaks or awkward bugs
    for line in st.log:
        if "потрачено улик:" in line or "перевёрнуто (оборот)" in line or "возвращено лицевой" in line:
            issues.append(f"Log grammar bug: {line}")
    return issues


class GameLogger:
    """Automatically persists every Web UI / session game's Russian log and structured trace to disk."""

    def __init__(self, log_dir: str | Path | None = None) -> None:
        self.log_dir = Path(log_dir) if log_dir else default_log_dir()
        self.current_log_path: Path | None = None
        self.current_trace_path: Path | None = None
        self.current_game_id: str | None = None
        self._log_written_idx: int = 0
        self._event_written_idx: int = 0
        self._trace_steps: list[dict[str, Any]] = []
        self._finished_recorded: bool = False

    @property
    def current_log_name(self) -> str | None:
        return self.current_log_path.name if self.current_log_path else None

    def _ensure_dir(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def start_game(self, engine: GameEngine, label: str = "new") -> None:
        self._ensure_dir()
        now = datetime.now()
        ts = now.strftime("%Y%m%d_%H%M%S")
        st = engine.state
        invs_tag = "-".join(i.id for i in st.investigators)
        base = f"game_{ts}_{st.ancient_id}_{invs_tag}_seed{st.seed}_{label}"
        self.current_game_id = base
        self.current_log_path = self.log_dir / f"{base}.log"
        self.current_trace_path = self.log_dir / f"{base}_trace.json"
        self._log_written_idx = 0
        self._event_written_idx = 0
        self._trace_steps = []
        self._finished_recorded = False

        header = [
            f"=== Eldritch Horror v2 — Лог партии ({now.strftime('%Y-%m-%d %H:%M:%S')}) ===",
            f"Древний: {st.ancient_name_ru} ({st.ancient_id}) | Сложность: {st.difficulty} | Сид: {st.seed}",
            f"Сыщики: {', '.join(f'{i.name_ru} ({i.id})' for i in st.investigators)}",
            "",
        ]
        self.current_log_path.write_text("\n".join(header) + "\n", encoding="utf-8")
        self._append_index({
            "event": "started",
            "game_id": base,
            "timestamp": now.isoformat(timespec="seconds"),
            "ancient_id": st.ancient_id,
            "investigators": [i.id for i in st.investigators],
            "difficulty": st.difficulty,
            "seed": st.seed,
            "log_file": self.current_log_path.name,
        })
        self.record_step(engine, ask=None, reply="__start__")

    def record_step(self, engine: GameEngine, *, ask: Any, reply: Any) -> None:
        if self.current_log_path is None or self.current_trace_path is None:
            return
        st = engine.state
        new_lines = st.log[self._log_written_idx:]
        if new_lines:
            with self.current_log_path.open("a", encoding="utf-8") as f:
                for line in new_lines:
                    f.write(line + "\n")
            self._log_written_idx = len(st.log)

        new_events = engine.ctx.events[self._event_written_idx:]
        self._event_written_idx = len(engine.ctx.events)
        ev_repr = [repr(ev) for ev in new_events]
        self._trace_steps.append({
            "step": len(self._trace_steps),
            "ask": repr(ask) if ask is not None else None,
            "reply": reply if isinstance(reply, (str, int, bool, list, dict, type(None))) else repr(reply),
            "new_log": new_lines,
            "new_events": ev_repr,
            "state": _snapshot_summary(engine),
        })
        self._flush_trace(engine)

        if engine.finished and not self._finished_recorded:
            self._finished_recorded = True
            issues = audit_game_engine(engine)
            footer = [
                "",
                "--- ИТОГОВОЕ СОСТОЯНИЕ ---",
                f"Результат: {st.status} | Причина: {st.end_reason_ru}",
                f"Раунд: {st.round_number} | Безысходность: {st.doom}/{st.max_doom} | Разгадано тайн: {len(st.solved_mysteries)}/{st.mysteries_to_win} ({', '.join(st.solved_mysteries) or '-'})",
                f"Врата на поле: {len(st.gates)} | Монстры: {len(st.monsters)}",
                f"Аудит правил движка: {'OK (0 нарушений)' if not issues else '; '.join(issues)}",
            ]
            with self.current_log_path.open("a", encoding="utf-8") as f:
                f.write("\n".join(footer) + "\n")
            self._append_index({
                "event": "finished",
                "game_id": self.current_game_id,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "status": st.status,
                "round": st.round_number,
                "doom": st.doom,
                "max_doom": st.max_doom,
                "solved_mysteries": list(st.solved_mysteries),
                "end_reason_ru": st.end_reason_ru,
                "audit_issues": issues,
                "log_file": self.current_log_path.name,
            })

    def _flush_trace(self, engine: GameEngine) -> None:
        assert self.current_trace_path is not None
        st = engine.state
        payload = {
            "version": 2,
            "game_id": self.current_game_id,
            "config": dict(engine.ctx.game_config),
            "status": st.status,
            "finished": engine.finished,
            "end_reason_ru": st.end_reason_ru,
            "answer_history": [[k, v] for k, v in engine.ctx.answer_history],
            "steps": self._trace_steps,
            "final_state": state_to_dict(st),
        }
        self.current_trace_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _append_index(self, entry: dict[str, Any]) -> None:
        self._ensure_dir()
        idx_path = self.log_dir / "index.jsonl"
        with idx_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def list_logs(self, limit: int = 30) -> list[dict[str, Any]]:
        """List recent logged games (newest first) from index.jsonl and *.log files."""
        if not self.log_dir.exists():
            return []
        by_file: dict[str, dict[str, Any]] = {}
        idx_path = self.log_dir / "index.jsonl"
        if idx_path.exists():
            for line in idx_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                lf = item.get("log_file")
                if not lf:
                    continue
                rec = by_file.setdefault(lf, {
                    "log_file": lf,
                    "game_id": item.get("game_id", ""),
                    "timestamp": "",
                    "ancient_id": "",
                    "investigators": [],
                    "difficulty": "",
                    "seed": 0,
                    "status": "ongoing",
                    "round": 1,
                    "doom": 0,
                    "max_doom": 0,
                    "solved_mysteries": [],
                    "end_reason_ru": "",
                    "audit_ok": None,
                })
                if item.get("event") == "started":
                    rec["timestamp"] = item.get("timestamp", rec["timestamp"])
                    rec["ancient_id"] = item.get("ancient_id", rec["ancient_id"])
                    rec["investigators"] = item.get("investigators", rec["investigators"])
                    rec["difficulty"] = item.get("difficulty", rec["difficulty"])
                    rec["seed"] = item.get("seed", rec["seed"])
                elif item.get("event") == "finished":
                    rec["timestamp"] = item.get("timestamp", rec["timestamp"])
                    rec["status"] = item.get("status", rec["status"])
                    rec["round"] = item.get("round", rec["round"])
                    rec["doom"] = item.get("doom", rec["doom"])
                    rec["max_doom"] = item.get("max_doom", rec["max_doom"])
                    rec["solved_mysteries"] = item.get("solved_mysteries", rec["solved_mysteries"])
                    rec["end_reason_ru"] = item.get("end_reason_ru", rec["end_reason_ru"])
                    iss = item.get("audit_issues", [])
                    rec["audit_ok"] = len(iss) == 0

        # Include any standalone .log files even if index.jsonl was deleted
        for p in self.log_dir.glob("*.log"):
            if p.name not in by_file:
                by_file[p.name] = {
                    "log_file": p.name,
                    "game_id": p.stem,
                    "timestamp": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
                    "ancient_id": "",
                    "investigators": [],
                    "difficulty": "",
                    "seed": 0,
                    "status": "saved_log",
                    "round": 0,
                    "doom": 0,
                    "max_doom": 0,
                    "solved_mysteries": [],
                    "end_reason_ru": "",
                    "audit_ok": None,
                }
        result = [rec for lf, rec in by_file.items() if (self.log_dir / lf).exists()]
        result.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
        return result[:limit]

    def read_log_text(self, filename: str) -> str:
        safe = Path(filename).name
        if safe != filename or not safe.endswith(".log"):
            raise ValueError("Invalid log filename")
        path = self.log_dir / safe
        if not path.exists():
            raise FileNotFoundError(f"Лог «{safe}» не найден.")
        return path.read_text(encoding="utf-8")
