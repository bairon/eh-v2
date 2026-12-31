from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .bot import SoloBot
from .choices import AskChoice, AskDieReroll, AskYesNo
from .data.investigators import INVESTIGATORS
from .engine import GameCtx
from .render_ru import DIFFICULTY_RU, format_board_summary, format_world_map
from .rules.ancients import ANCIENT_ONES
from .rules.session import create_game, load_game
from .serialization import save_game


def run_console(
    seed: int = 42,
    use_bot: bool = False,
    quiet: bool = False,
    investigator_ids: tuple[str, ...] = ("akachi",),
    ancient_id: str = "azathoth",
    difficulty: str = "normal",
    load_path: str | None = None,
) -> tuple[str, str, int]:
    if load_path:
        engine = load_game(load_path)
        if not quiet:
            print(f"Загружена партия из файла: {load_path}")
    else:
        engine = create_game(
            seed=seed,
            investigator_ids=investigator_ids,
            ancient_id=ancient_id,
            difficulty=difficulty,
        )
    bot = SoloBot(seed=seed + 999) if use_bot else None
    last_log_idx = 0
    steps = 0
    max_steps = 800

    ask = engine.start()
    while ask is not None and not engine.finished and steps < max_steps:
        steps += 1
        if not quiet:
            new_lines = engine.state.log[last_log_idx:]
            for line in new_lines:
                print("  * " + line)
            last_log_idx = len(engine.state.log)

        if bot is not None:
            reply = bot.decide(ask, engine.state)
        else:
            print()
            print(format_board_summary(engine.ctx))
            reply = _prompt_human(ask, engine.ctx, engine)

        ask = engine.answer(reply)

    if not quiet:
        for line in engine.state.log[last_log_idx:]:
            print("  * " + line)
        print()
        print(format_board_summary(engine.ctx))

    return engine.state.status, engine.state.end_reason_ru, steps


def _prompt_human(ask, ctx: GameCtx, engine=None):
    map_cmds = ("m", "map", "карта", "к")
    status_cmds = ("s", "status", "статус", "с")

    def _handle_meta(raw: str) -> bool:
        if raw in map_cmds:
            print(format_world_map(ctx))
            return True
        if raw in status_cmds:
            print(format_board_summary(ctx))
            return True
        if (raw == "save" or raw.startswith("save ")) and engine is not None:
            parts = raw.split(None, 1)
            target = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "eh_save.json"
            save_game(engine, Path(target))
            print(f"Партия сохранена в файл: {target} (продолжить: python -m eh --load \"{target}\")")
            return True
        return False

    if isinstance(ask, AskYesNo):
        print(ask.prompt_ru)
        print(f"  1) {ask.yes_label_ru}")
        print(f"  2) {ask.no_label_ru}")
        print("  (команды: 'm'/'карта' - карта мира, 'save [файл]' - сохранить партию)")
        while True:
            raw = input("Выбор (1/2): ").strip().lower()
            if _handle_meta(raw):
                continue
            if raw in ("1", "y", "yes", "д", "да"):
                return True
            if raw in ("2", "n", "no", "н", "нет"):
                return False
            print("Введите 1 или 2 (или 'm'/'карта'/'save').")

    if isinstance(ask, AskDieReroll):
        print(ask.prompt_ru)
        options: list[tuple[str, object]] = []
        non_succ = [i for i, v in enumerate(ask.rolls) if v not in ask.success_faces]
        if not non_succ:
            non_succ = list(range(len(ask.rolls)))
        if ask.free_reroll_source:
            for i in non_succ:
                options.append((f"Бесплатный переброс кубика #{i + 1} (выпало {ask.rolls[i]}) - {ask.free_reroll_source}", ("free", i)))
        if ask.can_cigarette_case:
            options.append(("Сбросить Портсигар (+1 дополнительный кубик)", "cigarette_case"))
        if ask.clues_count > 0:
            for i in non_succ:
                options.append((f"Перебросить кубик #{i + 1} (выпало {ask.rolls[i]}) - потратить 1 улику (улик: {ask.clues_count})", ("clue", i)))
        if ask.focus_count > 0:
            for i in non_succ:
                options.append((f"Перебросить кубик #{i + 1} (выпало {ask.rolls[i]}) - потратить 1 фокус (фокус: {ask.focus_count})", ("focus", i)))
        options.append(("Принять результат проверки (продолжить)", "accept_fail"))
        for idx, (label, _) in enumerate(options, 1):
            print(f"  {idx}) {label}")
        while True:
            raw = input("Выбор (номер): ").strip().lower()
            if _handle_meta(raw):
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1][1]
            print("Неверный номер (или 'm'/'карта'/'save').")

    if isinstance(ask, AskChoice):
        print(ask.prompt_ru)
        for idx, opt in enumerate(ask.options, 1):
            print(f"  {idx}) {opt.id} - {opt.label_ru}")
        print("  (команды: 'm'/'карта' - карта мира, 'save [файл]' - сохранить партию)")
        while True:
            raw = input("Выбор (номер, id, 'm'/'карта' или 'save'): ").strip().lower()
            if _handle_meta(raw):
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(ask.options):
                return ask.options[int(raw) - 1].id
            for opt in ask.options:
                if opt.id.lower() == raw:
                    return opt.id
            print("Неверный выбор.")
    return None


def _interactive_setup() -> tuple[tuple[str, ...], str, str]:
    print("=== Eldritch Horror v2 (1-4 сыщика против Древнего) ===")
    ancients = list(ANCIENT_ONES.values())
    print("Выберите Древнего:")
    for idx, adef in enumerate(ancients, 1):
        print(f"  {idx}) {adef.name_ru} (безысходность {adef.base_doom}, пробуждение: «{adef.awakening_title_ru}»)")
    ancient_id = "azathoth"
    while True:
        raw = input("Номер Древнего (Enter = 1 Азатот): ").strip().lower()
        if not raw:
            break
        if raw.isdigit() and 1 <= int(raw) <= len(ancients):
            ancient_id = ancients[int(raw) - 1].id
            break
        if raw in ANCIENT_ONES:
            ancient_id = raw
            break
        print("Введите номер от 1 до 4 (azathoth/cthulhu/shub/yog).")

    print("\nДоступные сыщики (можно выбрать от 1 до 4 через запятую, например 1,3 или akachi,diana):")
    for idx, idef in enumerate(INVESTIGATORS, 1):
        print(f"  {idx:2d}) {idef.id:10s} | {idef.name_ru} ({idef.title_ru}) - HP {idef.max_hp}/Расс {idef.max_sanity}")
    inv_ids: list[str] = ["akachi"]
    by_id = {i.id for i in INVESTIGATORS}
    while True:
        raw = input("Сыщики (Enter = 1 Акачи): ").strip().lower()
        if not raw:
            break
        tokens = [t.strip() for t in raw.split(",") if t.strip()]
        parsed: list[str] = []
        valid = True
        for tok in tokens:
            if tok.isdigit() and 1 <= int(tok) <= len(INVESTIGATORS):
                iid = INVESTIGATORS[int(tok) - 1].id
            elif tok in by_id:
                iid = tok
            else:
                valid = False
                break
            if iid not in parsed:
                parsed.append(iid)
        if valid and 1 <= len(parsed) <= 4:
            inv_ids = parsed
            break
        print("Введите 1-4 номера или id сыщиков через запятую.")

    print("\nВыберите сложность:")
    print("  1) лёгкая (+4 к пределу безысходности, старт +1 фокус)")
    print("  2) обычная (+2 буфер безысходности)")
    print("  3) сложная (строго по карте Древнего)")
    diff = "normal"
    while True:
        raw = input("Номер сложности (Enter = 2 обычная): ").strip().lower()
        if not raw or raw in ("2", "normal", "обычная"):
            diff = "normal"
            break
        if raw in ("1", "easy", "лёгкая", "легкая"):
            diff = "easy"
            break
        if raw in ("3", "hard", "сложная"):
            diff = "hard"
            break
        print("Введите 1, 2 или 3.")
    print()
    return tuple(inv_ids), ancient_id, diff


def main(argv: list[str] | None = None) -> int:
    inv_choices = sorted(i.id for i in INVESTIGATORS)
    ancient_choices = sorted(ANCIENT_ONES.keys())
    diff_choices = set(DIFFICULTY_RU.keys())
    parser = argparse.ArgumentParser(description="Eldritch Horror v2 (1-4 сыщика против 4 Древних)")
    parser.add_argument("--seed", type=int, default=42, help="Сид генератора случайных чисел")
    parser.add_argument("--inv", "--investigator", dest="inv", default=None, help="Сыщик(и): id или через запятую (1-4), напр. akachi или akachi,diana")
    parser.add_argument("--ancient", choices=ancient_choices, default=None, help="Древний: azathoth, cthulhu, shub, yog")
    parser.add_argument("--difficulty", choices=sorted(diff_choices), default=None, help="Сложность: easy, normal, hard")
    parser.add_argument("--bot", action="store_true", help="Запустить автоматическую партию ботом")
    parser.add_argument("--quiet", action="store_true", help="Не печатать пошаговый лог")
    parser.add_argument("--no-menu", action="store_true", help="Не показывать стартовое меню")
    parser.add_argument("--load", dest="load_path", default=None, help="Загрузить сохранённую партию из JSON-файла")
    parser.add_argument("--web", action="store_true", help="Запустить адаптивный Web UI (компьютер + телефон)")
    parser.add_argument("--host", default="0.0.0.0", help="Адрес Web-сервера (по умолчанию 0.0.0.0 для доступа с телефона)")
    parser.add_argument("--port", type=int, default=8765, help="Порт Web-сервера (по умолчанию 8765)")
    args = parser.parse_args(argv)

    if args.web:
        from .web_server import run_web_server
        run_web_server(host=args.host, port=args.port)
        return 0

    if args.load_path:
        inv_ids = ("akachi",)
        ancient_id = "azathoth"
        diff = "normal"
    elif args.bot or args.no_menu or args.inv is not None or args.difficulty is not None or args.ancient is not None:
        inv_ids = tuple(x.strip() for x in (args.inv or "akachi").split(",") if x.strip())
        for iid in inv_ids:
            if iid not in inv_choices:
                parser.error(f"Неизвестный сыщик: {iid}. Доступны: {', '.join(inv_choices)}")
        ancient_id = args.ancient or "azathoth"
        diff = args.difficulty or "normal"
    else:
        inv_ids, ancient_id, diff = _interactive_setup()

    status, reason, steps = run_console(
        seed=args.seed,
        use_bot=args.bot,
        quiet=args.quiet,
        investigator_ids=inv_ids,
        ancient_id=ancient_id,
        difficulty=diff,
        load_path=args.load_path,
    )
    if args.quiet:
        print(f"anc={ancient_id} invs={','.join(inv_ids)} diff={diff} seed={args.seed} status={status} steps={steps} reason={reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
