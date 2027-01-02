"""
One Tool - opens the Land Cover Tool window (double-click one_tool.bat)

This file is a small web server that only this computer can reach (127.0.0.1). The window is the page
in web/, shown by Microsoft Edge without an address bar. The real work is in landcover/onetool.py.
The server stops by itself a little after the window is closed.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import select
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

from landcover.onetool import LandCoverRun, Problem, Workspace, shown  # noqa: E402
from landcover.settings import build_classes, load_config  # noqa: E402

WEB = PROJECT_DIR / "web"
PAGES = {       # the only files the server gives out
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/leaflet.js": ("vendor/leaflet/leaflet.js", "text/javascript; charset=utf-8"),
    "/leaflet.css": ("vendor/leaflet/leaflet.css", "text/css; charset=utf-8"),
}
MAX_UPLOAD = 2 * 1024 ** 3      # 2 GB
MAX_MESSAGE = 1024 ** 2
CLOSE_AFTER = 30                # seconds without a window before the server stops
APP_NAME = "LandCoverOneTool/1.0"
SEARCH = "https://nominatim.openstreetmap.org/search?"


def say(msg: str = "") -> None:
    print(msg, flush=True)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False         # on Windows, True would let another program share our port

    def __init__(self, workspace: Workspace):
        super().__init__(("127.0.0.1", 0), Handler)
        self.workspace = workspace
        self.key = secrets.token_urlsafe(24)
        self.address = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.address}/?k={self.key}"
        self.lock = threading.RLock()       # one job at a time
        self.overlay = ("", b"")            # (photo id, picture for its map check)
        self.search_lock, self.last_search = threading.Lock(), 0.0
        self.window_lock = threading.Lock()
        self.windows, self.was_open, self.last_seen = 0, False, time.monotonic()
        self.run: LandCoverRun | None = None    # the land-cover run, or the last one
        self.gpu = False

    def log_error_text(self, text: str) -> None:
        with open(self.workspace.base / "one_tool_log.txt", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n{text}\n")

    def find_place(self, text: str) -> dict:
        """Ask OpenStreetMap where a place is. Only the typed text is sent, at most once per second."""
        question = urllib.parse.urlencode({"q": text, "format": "jsonv2", "limit": 1})
        with self.search_lock:
            time.sleep(max(0.0, self.last_search + 1.1 - time.monotonic()))
            try:
                request = urllib.request.Request(SEARCH + question, headers={"User-Agent": APP_NAME})
                with urllib.request.urlopen(request, timeout=15) as answer:
                    found = json.load(answer)
            except (OSError, ValueError):       # no internet, or the service refused
                raise Problem("noNet") from None
            finally:
                self.last_search = time.monotonic()
        if not found:
            raise Problem("notFound")
        south, north, west, east = (float(v) for v in found[0]["boundingbox"])
        return {"bounds": [[south, west], [north, east]], "name": found[0].get("display_name", "")}


def nvidia_gpu() -> bool:
    """Can the AI use an NVIDIA GPU? Asked in another process, because loading the AI library is heavy."""
    if not shutil.which("nvidia-smi"):
        return False
    test = "import sys, classify; sys.exit(0 if classify.gpu_available() else 1)"
    return subprocess.run([sys.executable, "-c", test], cwd=PROJECT_DIR, capture_output=True).returncode == 0


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Server

    def log_message(self, *args) -> None:
        pass

    # ---- who may ask

    def _allowed(self) -> bool:
        """Only our own window: right address, right key, and not another website."""
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        key = self.headers.get("X-Key") or (query.get("k") or [""])[0]
        origin = self.headers.get("Origin")
        return (self.headers.get("Host") == self.server.address
                and hmac.compare_digest(key.encode(), self.server.key.encode())
                and origin in (None, f"http://{self.server.address}"))

    def do_GET(self) -> None:
        self._answer(self._get)

    def do_POST(self) -> None:
        self._answer(self._post)

    def _answer(self, work) -> None:
        url = urllib.parse.urlsplit(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            if not self._allowed():
                self.close_connection = True
                return self._json({"error": "forbidden"}, 403)
            work(url.path, query)
        except Problem as p:
            self._json({"error": p.code, "text": p.text}, 400)
        except ConnectionError:         # the window was closed while we were answering
            self.close_connection = True
        except Exception:
            text = traceback.format_exc()
            say(text)
            self.server.log_error_text(text)
            self._json({"error": "crash"}, 500)

    # ---- answers

    def _send(self, data: bytes, kind: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Map servers must see which page asks (OpenStreetMap needs it), but never the key in the address
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: https: http:; "
                                                    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, data, status: int = 200) -> None:
        self._send(json.dumps(data).encode(), "application/json", status)

    # ---- the page asks for something

    def _get(self, path: str, query: dict) -> None:
        srv, photo_id = self.server, query.get("id", "")
        if path in PAGES:
            name, kind = PAGES[path]
            data = (WEB / name).read_bytes()
            return self._send(data.replace(b"{{KEY}}", srv.key.encode()) if path == "/" else data, kind)
        if path == "/api/alive":
            return self._alive()
        if path == "/api/find":
            return self._json(srv.find_place(query.get("q", "")[:200]))
        with srv.lock:
            if path == "/api/start":
                cfg = load_config()
                classes = [{"name": c.name, "color": c.color, "phrases": len(c.ai_prompts)}
                           for c in build_classes(list(cfg["classes"]), cfg)]
                return self._json({"settings": srv.workspace.settings(), "recent": srv.workspace.recent(),
                                   "classes": classes, "run": self._run_status()})
            if path == "/api/run":
                return self._json(self._run_status())
            if path == "/api/result":
                return self._json(srv.workspace.photo(photo_id).result())
            if path == "/img/photo":
                return self._send(srv.workspace.photo(photo_id).view(), "image/jpeg")
            if path == "/img/thumb":
                return self._send((srv.workspace.photo(photo_id).folder / "thumb.jpg").read_bytes(), "image/jpeg")
            if path == "/img/overlay" and srv.overlay[0] == photo_id:
                return self._send(srv.overlay[1], "image/png")
        self._json({"error": "unknown"}, 404)

    def _post(self, path: str, query: dict) -> None:
        srv, work = self.server, self.server.workspace
        if path == "/api/upload":
            return self._json(self._upload(query.get("name", "")))
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_MESSAGE:
            self.close_connection = True
            raise Problem("tooBig")
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
            photo_id, anyway = str(body.get("id", "")), body.get("anyway") is True
        except (ValueError, AttributeError):
            return self._json({"error": "unknown"}, 400)
        if path == "/api/stop":             # without the lock: a run that is just finishing needs it
            if srv.run:
                srv.run.stop()
            return self._json(self._run_status())
        with srv.lock:
            if path == "/api/settings":
                return self._json(work.save_settings(body))
            if path == "/api/open":
                return self._json({**work.open_again(photo_id).summary(), "gpu": srv.gpu})
            if path not in ("/api/points", "/api/check", "/api/confirm", "/api/save", "/api/folder", "/api/run"):
                return self._json({"error": "unknown"}, 404)
            photo = work.photo(photo_id)
            if path == "/api/points":
                photo.set_points(body.get("points"))
                return self._json({**photo.check(), "confirmed": photo.info["confirmed"]})
            if path == "/api/check":
                picture, bounds = photo.map_check(anyway)
                srv.overlay = (photo_id, picture)
                return self._json({"bounds": bounds})
            if path == "/api/run":
                if srv.run and srv.run.state == "running":
                    raise Problem("busy")
                known = body.get("classes")
                srv.run = LandCoverRun(photo, known if isinstance(known, list) else [], str(body.get("other", "")),
                                       body.get("quick") is True, srv.lock)
                return self._json(self._run_status())
            if path == "/api/confirm":
                photo.confirm(anyway)
                return self._json({"result": photo.result_state()})
            if path == "/api/save":
                return self._json({"saved": shown(photo.save_geotiff())})
            os.startfile(photo.folder)
            self._json({"ok": True})

    def _run_status(self) -> dict | None:
        return self.server.run and self.server.run.status()

    def _upload(self, name: str) -> dict:
        """Copy the chosen photo into our own folder. The original file is only read."""
        srv = self.server
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_UPLOAD:
            self.close_connection = True
            raise Problem("tooBig" if size else "notPhoto")
        tmp = srv.workspace.base / f"upload-{secrets.token_hex(8)}.tmp"
        try:
            with open(tmp, "wb") as f:
                left = size
                while left:
                    part = self.rfile.read(min(left, 1024 ** 2))
                    if not part:
                        raise ConnectionError("upload stopped")
                    f.write(part)
                    left -= len(part)
            with srv.lock:
                return {**srv.workspace.open_upload(tmp, name).summary(), "gpu": srv.gpu}
        finally:
            tmp.unlink(missing_ok=True)

    def _alive(self) -> None:
        """The window keeps this connection open. When it closes, the window is gone."""
        srv = self.server
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b": hello\n\n")
        with srv.window_lock:
            srv.windows += 1
            srv.was_open = True
        try:
            while True:
                ready, _, _ = select.select([self.connection], [], [], 15)
                if ready and not self.connection.recv(64):
                    break
                self.wfile.write(b": still here\n\n")
        finally:
            with srv.window_lock:
                srv.windows -= 1
                srv.last_seen = time.monotonic()


# ------------------------------------------------------------------ start and stop

def find_edge() -> Path | None:
    for place in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        edge = Path(os.environ.get(place) or "C:/") / "Microsoft/Edge/Application/msedge.exe"
        if edge.is_file():
            return edge
    return None


def open_window(url: str) -> None:
    edge = find_edge()
    try:
        if edge:
            subprocess.Popen([str(edge), f"--app={url}", "--window-size=1320,860"])
            return
    except OSError:
        pass
    webbrowser.open(url)


def wait_until_closed(srv: Server, close_after: float = CLOSE_AFTER, never_opened: float = 600) -> None:
    while srv.windows or time.monotonic() - srv.last_seen < (close_after if srv.was_open else never_opened):
        time.sleep(0.5)


def main() -> int:
    say(" Land Cover Tool khul raha hai... / is opening...")
    srv = Server(Workspace())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=lambda: setattr(srv, "gpu", nvidia_gpu()), daemon=True).start()
    open_window(srv.url)
    say("")
    say(" Is kaali window ko khula rakhiye. Tool band karne par yeh khud band ho jayegi.")
    say(" Keep this black window open. It closes by itself after you close the tool.")
    say("")
    say(" Tool nahi khula? Yeh link browser mein kholiye / Nothing opened? Open this link:")
    say(f"   {srv.url}")
    try:
        wait_until_closed(srv)
    except KeyboardInterrupt:
        pass
    if srv.run:
        srv.run.stop()
    with srv.lock:              # let a save that is still running finish
        srv.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
