# -*- coding: utf-8 -*-
"""이 PC 안에서만 여는 작은 서버와 창

Web    = 열쇠가 있는 창만 들어오는 서버 (127.0.0.1).  Handler 를 이어받아 길을 더함
Host   = 앱의 팀 자료(team.js)를 쓰는 창 하나.   Host("insp", 화면 폴더, api={"이름": 함수(받은 값) → 돌려줄 값})
         길: / · /web/… 그 창의 화면   /pc/… 공용(boot.js · pc.js · pc.css)   /mobile/… 앱 파일(읽기만)
             /api/rpc 계정 서버 부르기(RPC 에 있는 것만)   /api/keep 아직 못 보낸 자료를 이 PC 에 저장   /api/prefs 화면 설정(localStorage) 저장   /api/module 다른 창 열기   /api/<이름> 그 창의 일
open_window(S, 폴더) = 엣지의 앱 창(주소창 없는 창), 엣지가 없으면 기본 브라우저
밖에서 못 들어오게: 처음 주소에 든 열쇠(t)를 쿠키로 바꿔 그 쿠키가 있는 요청만 받음
"""
import contextlib
import hmac
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = getattr(sys, "_MEIPASS", None) or os.path.dirname(HERE)
MOBILE = next((p for p in (os.path.join(ROOT, "mobile"), os.path.join(ROOT, "strcad_cad_analysis", "mobile")) if os.path.isdir(p)), "")
KEEP = os.path.join(os.path.expanduser("~"), ".strcad", "team")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".wasm": "application/wasm", ".bcmap": "application/octet-stream", ".pfb": "application/octet-stream", ".ttf": "font/ttf"}
MAX = 300 << 20                                               # 한 번에 받는 것의 한도
AWAY = 180                                                    # 화면에서 이만큼(초) 소식이 없으면 닫힌 것으로 봄 (최소화하면 1분에 한 번만 옴)
RPC = ("team_sync", "team_my")                                          # 화면이 부를 수 있는 계정 서버 함수


class HostError(Exception):
    """화면에 그대로 보여 주는 글"""


# ------------------------------------------------------------------ 서버
class Web:
    handler = None

    def __init__(self):
        self.key, self.seen, self.bye, self.proc, self.http, self.kin = secrets.token_urlsafe(24), 0.0, 0.0, None, None, None

    def start(self):
        H = type("H", (self.handler,), {"session": self})
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.began = time.monotonic()
        return self.url()

    def url(self):
        return f"http://127.0.0.1:{self.port}/?t={self.key}"

    def stop(self):
        if self.http:
            self.http.shutdown()
            self.http.server_close()
            self.http = None

    def closed(self):
        """창이 닫혔는가"""
        now = time.monotonic()
        if self.bye and self.seen < self.bye:                 # 닫힘 (새로 고침이면 곧 다시 소식이 옴)
            return now - self.bye > 3
        return now - (self.seen or self.began) > AWAY and not self._alive()

    def _alive(self):
        """창을 띄운 엣지가 살아 있으면(절전 · 최소화로 소식만 늦은 것) 닫힌 것이 아님.  kin = 같은 엣지로 먼저 띄운 창"""
        return (self.proc is not None and self.proc.poll() is None) or (self.kin is not None and self.kin._alive())


class Handler(BaseHTTPRequestHandler):
    session = None
    protocol_version = "HTTP/1.1"
    timeout = 60
    web, page = "", "index.html"                              # 화면 폴더 · 첫 화면
    who = "StrCAD 에서 창을 열어 주세요."

    def log_message(self, *a):
        pass

    # ---------------------------------------------- 보내기
    def _send(self, code, body=b"", kind="text/plain; charset=utf-8", **head):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; font-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.send_header("Cache-Control", head.pop("cache", "no-store"))
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, x, code=200):
        self._send(code, json.dumps(x, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _file(self, root, name, **head):
        """root 폴더 안의 화면 파일.  폴더 밖이나 모르는 종류면 404"""
        path, ext = os.path.realpath(os.path.join(root, *name.split("/"))), os.path.splitext(name)[1].lower()
        if not root or "\\" in name or ext not in TYPES or not path.startswith(os.path.realpath(root) + os.sep) or not os.path.isfile(path):
            return self._send(404)
        with open(path, "rb") as f:
            return self._send(200, f.read(), TYPES[ext], **head)

    # ---------------------------------------------- 받기
    def _ok(self):
        """이 창에서 온 요청인가"""
        S = self.session
        if self.headers.get("Host") != f"127.0.0.1:{S.port}":
            return False
        c = dict(x.strip().partition("=")[::2] for x in (self.headers.get("Cookie") or "").split(";"))
        return hmac.compare_digest(c.get(f"strcad{S.port}", "").encode(), S.key.encode())

    def do_GET(self):
        u, S = urlsplit(self.path), self.session
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/" and q.get("t") and self.headers.get("Host") == f"127.0.0.1:{S.port}" and hmac.compare_digest(q["t"].encode(), S.key.encode()):
            return self._send(303, Location="/", Set_Cookie=f"strcad{S.port}={S.key}; HttpOnly; SameSite=Strict; Path=/")
        if not self._ok():
            return self._send(403, self.who.encode("utf-8"))
        if u.path == "/":
            S.seen = time.monotonic()
            return self._file(self.web, self.page)
        if u.path.startswith("/web/"):
            return self._file(self.web, u.path[5:])
        if u.path == "/api/ping":
            S.seen = time.monotonic()
            return self._json(self.pong())
        return self.get(u.path, q)

    def do_POST(self):
        u, S, n = urlsplit(self.path), self.session, int(self.headers.get("Content-Length") or 0)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self._ok() or n > MAX or (self.headers.get("X-Strcad") != "1" and u.path != "/api/bye"):
            self.close_connection = True
            return self._send(403)
        if u.path == "/api/bye":                              # 창이 닫히거나 새로 고침
            self.rfile.read(n)
            S.bye = time.monotonic()
            return self._json({})
        try:
            return self.post(u.path, q, n)
        except (BrokenPipeError, ConnectionError):
            return None
        except HostError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"처리하지 못했습니다. ({type(e).__name__}: {e})"}, 500)

    @contextlib.contextmanager
    def saved(self, name, n):
        """올린 파일을 잠깐 저장 → 경로 (끝나면 지움)"""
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
            yield path
        finally:
            shutil.rmtree(d, ignore_errors=True)

    # 이어받아 채우는 것
    def pong(self):
        return {}

    def get(self, path, q):
        return self._send(404)

    def post(self, path, q, n):
        return self._send(404)


# ------------------------------------------------------------------ 앱의 팀 자료를 쓰는 창
def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


class HostHandler(Handler):
    def pong(self):
        S = self.session
        return {"uid": S.uid(), "mail": S.mail is not None}

    def get(self, path, q):
        S = self.session
        if path == "/pc/boot.js":
            return self._send(200, ("window.PC_BOOT = " + json.dumps(S.boot(), ensure_ascii=False).replace("<", "\\u003c") + ";").encode("utf-8"), TYPES[".js"])
        if path.startswith("/pc/"):
            return self._file(os.path.join(HERE, "web"), path[4:])
        if path.startswith("/mobile/"):
            return self._file(MOBILE, path[8:])
        return S.get(self, path, q)

    def post(self, path, q, n):
        S = self.session
        if path == "/api/upload":
            return S.upload(self, q, n)
        j = json.loads(self.rfile.read(n) or b"{}")
        if path == "/api/rpc":
            return self._json(S.rpc(j.get("fn"), j.get("args"), j.get("uid")))
        if path == "/api/keep":
            return self._json({"v": S.keep(j)})
        if path == "/api/prefs":
            return self._json(S.prefs(j))
        if path == "/api/module":
            S.asks.put((str(j.get("id")), j.get("data")))
            return self._json({})
        fn = S.api.get(path[5:]) if path.startswith("/api/") else None
        return self._json(fn(j)) if fn else self._send(404)


class Host(Web):
    """name 창 이름 (저장 파일 · 다른 창 열기에 씀) · web 화면 폴더 · api {이름: 함수(값) → 값} · account 계정 (accounts.py 와 같은 함수가 있는 것)"""
    def __init__(self, name, web, api=None, account=None, folder=None):
        super().__init__()
        self.handler = type("HH", (HostHandler,), {"web": web})
        self.name, self.api, self.folder = name, api or {}, folder or KEEP
        self.mail, self.asks, self.klock = None, queue.Queue(), threading.Lock()
        if account is None:
            try:
                import accounts as account
            except ImportError:                               # 런처 없이 열었을 때
                pass
        self.account = account

    # 이어받아 채우는 것: 그 창만의 길
    def get(self, h, path, q):
        return h._send(404)

    def upload(self, h, q, n):
        return h._send(404)

    # ---------------------------------------------- 계정
    def uid(self):
        return self.account.uid() if self.account else ""

    def boot(self):
        """화면이 처음 읽는 값.  다른 창에서 보낸 것(mail)은 한 번 주면 없앰"""
        A, m = self.account, self.mail
        self.mail = None
        u = A.me() if A and self.uid() else None
        return {"name": self.name, "uid": self.uid(), "user": u, "inbox": m, "prefs": _read(self._path("prefs")) or {}}

    def rpc(self, fn, args, uid):
        if fn not in RPC or not self.account:
            raise HostError("모르는 명령입니다.")
        if not uid or uid != self.uid():
            return {"fail": "로그인이 바뀌었습니다.", "status": 401}
        try:
            return {"r": self.account.rpc(fn, args or {})}
        except self.account.AccountError as e:
            return {"fail": str(e), "status": getattr(e, "status", 0) or 0, "offline": isinstance(e, self.account.OfflineError)}

    # ---------------------------------------------- 아직 못 보낸 자료 (창마다 · 사람마다 파일 하나)
    def keep(self, j):
        do, k = j.get("do"), str(j.get("k") or "")
        if not re.fullmatch(r"[0-9A-Za-z-]{1,60}", k) or k != self.uid():
            raise HostError("로그인이 바뀌었습니다.")
        path = self._path(k)
        with self.klock:
            if do == "get":
                return _read(path)
            if do == "del":
                if os.path.exists(path):
                    os.remove(path)
            elif do == "put":
                _write(path, j.get("v"))
        return None

    def _path(self, k):
        return os.path.join(self.folder, f"{self.name}-{k}.json")

    def prefs(self, j):
        """화면 설정 (찾은 글 · 보기 …). 포트가 켤 때마다 바뀌어 브라우저에는 남지 않으므로 여기에 둠"""
        with self.klock:
            _write(self._path("prefs"), {str(k): str(v) for k, v in j.items()})
        return {}

    def send(self, frm, data):
        """다른 창이 보낸 값 → 화면이 STR.inbox() 로 받음"""
        self.mail = {"from": frm, "data": data}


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


def front(title):
    """제목이 title 인 창을 앞으로 (윈도우만) → 찾았는가"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        U = ctypes.windll.user32
        U.FindWindowW.restype, U.FindWindowW.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p, ctypes.c_wchar_p]
        for f in (U.IsIconic, U.SetForegroundWindow):
            f.argtypes = [ctypes.c_void_p]
        U.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        w = U.FindWindowW(None, title)
        if not w:
            return False
        if U.IsIconic(w):
            U.ShowWindow(w, 9)                                # 최소화한 창을 원래 크기로
        U.SetForegroundWindow(w)
        return True
    except (OSError, AttributeError):
        return False


def open_window(S, folder):
    """창 띄우기 → "window" · "browser" · "" (못 띄움).  창 설정을 따로 두어(folder) 쓰던 인터넷 창과 섞이지 않음"""
    exe = edge()
    if exe:
        try:
            S.proc = subprocess.Popen([exe, f"--app={S.url()}", f"--user-data-dir={folder}", "--start-maximized", "--no-first-run", "--no-default-browser-check", "--disable-sync"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
            return "window"
        except OSError:
            pass
    return "browser" if webbrowser.open(S.url()) else ""
