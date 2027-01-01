from __future__ import annotations

import json
import mimetypes
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .game_logger import default_log_dir
from .web_api import GameSession, catalog_payload, full_cards_catalog

STATIC_DIR = Path(__file__).parent / "static"


def find_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


class EhWebServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], session: GameSession) -> None:
        self.session = session
        super().__init__(server_address, EhRequestHandler)


class EhRequestHandler(BaseHTTPRequestHandler):
    server: EhWebServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        # Keep stdout clean unless debugging
        return

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._send_json({"ok": False, "error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(str(path))
        if path.suffix == ".json":
            ctype = "application/manifest+json; charset=utf-8"
        elif path.suffix in (".html", ".css", ".js"):
            ctype = f"{ctype or 'text/plain'}; charset=utf-8"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._send_file(STATIC_DIR / "index.html")
            return
        if path in ("/app.css", "/app.js", "/manifest.json"):
            self._send_file(STATIC_DIR / path.lstrip("/"))
            return

        try:
            if path == "/api/catalog":
                self._send_json({"ok": True, "catalog": catalog_payload()})
                return
            if path == "/api/cards":
                self._send_json({"ok": True, "cards": full_cards_catalog()})
                return
            if path == "/api/state":
                st = self.server.session.ensure_game()
                self._send_json({"ok": True, "game": st})
                return
            if path == "/api/map":
                m = self.server.session.get_map()
                self._send_json({"ok": True, "map": m})
                return
            if path == "/api/saves":
                saves = self.server.session.list_saves()
                self._send_json({"ok": True, "saves": saves})
                return
            if path == "/api/logs":
                logs = self.server.session.list_logs()
                self._send_json({"ok": True, "logs": logs})
                return
            if path == "/api/logs/view":
                fname = (qs.get("file") or [""])[0]
                res = self.server.session.read_log(fname)
                self._send_json({"ok": True, "log": res})
                return
            if path == "/api/health":
                self._send_json({"ok": True, "status": "up"})
                return
            self._send_json({"ok": False, "error": f"Unknown route: {path}"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
            sess = self.server.session
            if path == "/api/new":
                inv_ids = body.get("investigator_ids") or ["akachi"]
                st = sess.new_game(
                    seed=int(body.get("seed", 42)),
                    investigator_ids=inv_ids,
                    ancient_id=str(body.get("ancient_id", "azathoth")),
                    difficulty=str(body.get("difficulty", "normal")),
                )
                self._send_json({"ok": True, "game": st})
                return
            if path == "/api/answer":
                reply = body.get("reply")
                st = sess.answer(reply)
                self._send_json({"ok": True, "game": st})
                return
            if path == "/api/bot_step":
                st = sess.bot_step()
                self._send_json({"ok": True, "game": st})
                return
            if path == "/api/bot_play":
                max_steps = int(body.get("max_steps", 25))
                st = sess.bot_play_until_action(max_steps=max_steps)
                self._send_json({"ok": True, "game": st})
                return
            if path == "/api/save":
                slot = str(body.get("name", "quick"))
                res = sess.save_slot(slot)
                self._send_json(res)
                return
            if path == "/api/load":
                slot = str(body.get("name", "quick"))
                st = sess.load_slot(slot)
                self._send_json({"ok": True, "game": st})
                return
            self._send_json({"ok": False, "error": f"Unknown route: {path}"}, status=HTTPStatus.NOT_FOUND)
        except FileNotFoundError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def create_web_server(host: str = "0.0.0.0", port: int = 8765, session: GameSession | None = None) -> EhWebServer:
    return EhWebServer((host, port), session or GameSession())


def run_web_server(host: str = "0.0.0.0", port: int = 8765) -> None:
    srv = create_web_server(host=host, port=port)
    actual_port = srv.server_address[1]
    lan_ip = find_lan_ip()
    print("=== Eldritch Horror v2 — Web UI (Mobile & Desktop) ===")
    print(f"  На компьютере: http://localhost:{actual_port}")
    if host in ("0.0.0.0", "::") and lan_ip != "127.0.0.1":
        print(f"  На телефоне (в той же Wi-Fi сети): http://{lan_ip}:{actual_port}")
    print(f"  Логи партий сохраняются в: {srv.session.logger.log_dir}")
    print("  Для остановки нажмите Ctrl+C.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        srv.server_close()
