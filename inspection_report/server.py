# -*- coding: utf-8 -*-
"""편집 화면(web/)을 이 PC 안에서만 여는 작은 서버와 창

Session(R, store) = 보고서 하나.  start() → 주소,  open_window(S) → 엣지의 앱 창(주소창 없는 창), 엣지가 없으면 기본 브라우저
밖에서 못 들어오게: 127.0.0.1 에만 열고, 처음 주소에 든 열쇠(t)를 쿠키로 바꿔 그 쿠키가 있는 요청만 받음
길: / · /web/… 화면   /img?f=사진   /src?i=&p= PDF 쪽   /api/state · /api/do · /api/upload · /api/export · /api/ai/…
"""
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import ai, out_doc, out_pdf
from .draft import DraftError
from .edit import Edit

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
MAX = 300 << 20                                               # 한 번에 올리는 파일의 한도
AWAY = 180                                                    # 화면에서 이만큼(초) 소식이 없으면 닫힌 것으로 봄 (최소화하면 1분에 한 번만 옴)


def out_name(d):
    rep = d["report"]
    return re.sub(r'[\\/:*?"<>|\r\n]', "·", "_".join(x for x in (rep["site"], rep["obj"], rep["r"], "정기안전점검보고서") if x))


class Session:
    def __init__(self, R, store):
        self.E, self.lock, self.key = Edit(R, store), threading.RLock(), secrets.token_urlsafe(24)
        self.ai, self.seen, self.bye, self.proc = ai.Helper(self), 0.0, False, None
        self.http = None

    # ---------------------------------------------- 켜기 · 끄기
    def start(self):
        S = self

        class H(Handler):
            session = S
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.began = time.monotonic()
        return self.url()

    def url(self):
        return f"http://127.0.0.1:{self.port}/?t={self.key}"

    def stop(self):
        self.ai.stop()
        self.ai._quit()
        if self.http:
            self.http.shutdown()
            self.http.server_close()
            self.http = None

    def closed(self):
        """편집 창이 닫혔는가"""
        now = time.monotonic()
        if self.bye and self.seen < self.bye:                 # 닫힘 (새로 고침이면 곧 다시 소식이 옴)
            return now - self.bye > 3
        return now - (self.seen or self.began) > AWAY and not self._alive()

    def _alive(self):
        """창을 띄운 엣지가 살아 있으면(절전 · 최소화로 소식만 늦은 것) 닫힌 것이 아님"""
        return self.proc is not None and self.proc.poll() is None

    # ---------------------------------------------- 하는 일
    def state(self):
        with self.lock:
            return dict(self.E.state(), out=out_name(self.E.R.d))

    def do(self, q):
        with self.lock:
            if q.get("op") in ("undo", "redo"):
                self.E.step(q["op"] == "undo")
                out = None
            else:
                out = self.E.do(q)
            return dict(self.state(), got=out)

    def upload(self, kind, name, path, i):
        """사진 · PDF 자료 · 붙임 서류 넣기"""
        with self.lock:
            R = self.E.R
            if kind == "photo":
                return self.do({"op": "_put", "fn": lambda: R.add_photo(path)})
            if kind == "src":
                return self.do({"op": "_put", "fn": lambda: R.add_src(path, name)})
            if kind == "ref":
                return self.do({"op": "_put", "fn": lambda: R.d["refs"][i]["files"].append(dict(R.add_doc(path), name=name))})
            raise DraftError("모르는 파일입니다.")

    def export(self, ext):
        """→ 만든 파일 경로 (다 보낸 뒤 지움)"""
        with self.lock:
            M = self.E.M
            fd, tmp = tempfile.mkstemp("." + ext)
            os.close(fd)
            try:
                if ext == "pdf":
                    out_pdf.pdf(M, tmp, lambda p: io.BytesIO(out_doc.jpeg(p)[0]))
                else:
                    getattr(out_doc, ext)(M, tmp)
            except BaseException:
                os.remove(tmp)
                raise
            return tmp


class Handler(BaseHTTPRequestHandler):
    session = None
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass

    # ---------------------------------------------- 보내기
    def _send(self, code, body=b"", kind="text/plain; charset=utf-8", **head):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Cache-Control", head.pop("cache", "no-store"))
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, x, code=200):
        self._send(code, json.dumps(x, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _ok(self):
        """이 창에서 온 요청인가"""
        S = self.session
        if self.headers.get("Host") != f"127.0.0.1:{S.port}":
            return False
        c = dict(x.strip().partition("=")[::2] for x in (self.headers.get("Cookie") or "").split(";"))
        return hmac.compare_digest(c.get(f"strcad{S.port}", "").encode(), S.key.encode())

    # ---------------------------------------------- 받기
    def do_GET(self):
        u, S = urlsplit(self.path), self.session
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/" and q.get("t") and self.headers.get("Host") == f"127.0.0.1:{S.port}" and hmac.compare_digest(q["t"].encode(), S.key.encode()):
            return self._send(303, Location="/", Set_Cookie=f"strcad{S.port}={S.key}; HttpOnly; SameSite=Strict; Path=/")
        if not self._ok():
            return self._send(403, "StrCAD 의 정기점검에서 보고서를 열어 주세요.".encode("utf-8"))
        try:
            if u.path == "/":
                S.seen = time.monotonic()
                return self._file("index.html")
            if u.path.startswith("/web/"):
                return self._file(u.path[5:])
            if u.path == "/img":
                with S.lock:
                    if q.get("f") not in S.E.R.d["photos"]:
                        raise DraftError("없는 사진")
                    path = S.E.R.file(q["f"]) if q.get("big") else S.E.R.thumb(q["f"])
                with open(path, "rb") as f:
                    return self._send(200, f.read(), "image/jpeg", cache="private, max-age=86400")
            if u.path == "/src":
                with S.lock:
                    im = S.E.R.src_page(int(q["i"]), int(q["p"]))
                b = io.BytesIO()
                im.save(b, "JPEG", quality=85)
                return self._send(200, b.getvalue(), "image/jpeg", cache="private, max-age=3600")
            if u.path == "/api/state":
                return self._json(S.state())
            if u.path == "/api/ping":
                S.seen = time.monotonic()
                return self._json({})
            if u.path == "/api/ai":
                return self._json(S.ai.view())
        except (DraftError, OSError, KeyError, ValueError, IndexError):
            pass
        return self._send(404)

    def _file(self, name):
        path = os.path.join(WEB, name)
        if name not in os.listdir(WEB) or os.path.splitext(name)[1] not in TYPES:
            return self._send(404)
        with open(path, "rb") as f:
            return self._send(200, f.read(), TYPES[os.path.splitext(name)[1]])

    def do_POST(self):
        u, S, n = urlsplit(self.path), self.session, int(self.headers.get("Content-Length") or 0)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self._ok() or n > MAX or (self.headers.get("X-Strcad") != "1" and u.path != "/api/bye"):
            self.close_connection = True
            return self._send(403)
        try:
            if u.path == "/api/upload":
                return self._upload(S, q, n)
            body = self.rfile.read(n)
            if u.path == "/api/bye":                          # 창이 닫히거나 새로 고침
                S.bye = time.monotonic()
                return self._json({})
            j = json.loads(body or b"{}")
            if u.path == "/api/do":
                if str(j.get("op", "")).startswith("_"):
                    raise DraftError("모르는 명령입니다.")
                return self._json(S.do(j))
            if u.path == "/api/export" and j.get("ext") in ("hwpx", "docx", "pdf"):
                return self._export(S, j["ext"])
            if u.path.startswith("/api/ai/"):
                return self._json(S.ai.call(u.path[8:], j))
        except DraftError as e:
            return self._json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError):
            return None
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"처리하지 못했습니다. ({type(e).__name__}: {e})"}, 500)
        return self._send(404)

    def _upload(self, S, q, n):
        name = os.path.basename(unquote(q.get("name", "")).replace("\\", "/")) or "파일"
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, "f" + os.path.splitext(name)[1][:8])
            with open(path, "wb") as f:
                while n > 0:
                    b = self.rfile.read(min(n, 1 << 20))
                    if not b:
                        raise ConnectionError
                    f.write(b)
                    n -= len(b)
            return self._json(S.upload(q.get("kind"), name, path, int(q.get("i") or 0)))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def _export(self, S, ext):
        tmp = S.export(ext)
        try:
            with open(tmp, "rb") as f:
                b = f.read()
        finally:
            os.remove(tmp)
        kind = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "hwpx": "application/hwp+zip"}[ext]
        self._send(200, b, kind, Content_Disposition=f"attachment; filename*=UTF-8''{quote(out_name(S.E.R.d))}.{ext}")


# ------------------------------------------------------------------ 창
def edge():
    """엣지(없으면 크롬) 실행 파일.  Windows 10 · 11 에는 엣지가 들어 있음"""
    if os.name == "nt":
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            for p in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
                f = os.path.join(os.environ.get(base) or "", p)
                if os.environ.get(base) and os.path.exists(f):
                    return f
        return None
    return next((p for p in map(shutil.which, ("microsoft-edge", "google-chrome", "chromium")) if p), None)


def open_window(S, folder):
    """편집 창 띄우기.  창 설정을 따로 두어(folder) 쓰던 인터넷 창과 섞이지 않음"""
    exe = edge()
    if exe:
        try:
            S.proc = subprocess.Popen([exe, f"--app={S.url()}", f"--user-data-dir={folder}", "--start-maximized", "--no-first-run", "--no-default-browser-check", "--disable-sync"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
            return "window"
        except OSError:
            pass
    return "browser" if webbrowser.open(S.url()) else ""
