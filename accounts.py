"""StrCAD PC 로그인 — 어플(StrCAD 현장조사)과 같은 계정 서버(Supabase)를 씁니다.

· 가입 · 비밀번호 찾기 = 브라우저에서 구글 계정으로 본인 확인 (google()) → 가입 정보 (signup()) / 새 비밀번호 (reset_password())
    서버가 구글 계정으로만 가입을 받음. 이 PC 의 127.0.0.1 로 결과를 돌려받음 (PKCE — 주소에 토큰이 나오지 않음)
· 관리자 창(admin_window.py)은 rpc() 로 서버의 admin_* 함수를 부름 — 관리자인지는 서버가 확인
· 내 정보 수정(변경 요청)은 어플에서. 쿠폰 등록은 PC 에서도 (redeem())
· 로그인 순서 = 어플 mobile/js/account.js 의 signInPw() 와 같음
    login_lookup(아이디, 비밀번호) → 로그인 이메일 → 비밀번호 로그인(토큰) → my_status(이름 · 소속 · 등급)
· '로그인 유지' 를 켜면 토큰을 이 PC 에 저장 (비밀번호는 저장하지 않음, Windows 는 DPAPI 로 암호화)
    → 다음 실행 때 자동 로그인. 인터넷이 없으면 마지막 확인 뒤 offline_days(서버 설정, 기본 3일)까지 허용
· PC 는 어플의 기기 수(베이직 1대 · 프로 2대)에 넣지 않음 — license 함수 · claim_device 를 부르지 않음
· 로그아웃은 이 PC 만 (scope=local) — 휴대폰 · 탭 로그인은 그대로
등급(베이직 · 프로)으로 열리는 프로그램은 cad_analysis/license/licensing.py 의 BASIC_MODULES.
화면 없음(계산만). 창은 launcher.py 의 LoginDlg · SignupDlg · ResetDlg · PlanDlg.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 어플 mobile/js/account.js 의 CFG 와 같은 값 (공개 키라 저장소에 있어도 됨)
URL = "https://badacceioyimzjszakox.supabase.co"
KEY = "sb_publishable_9DOM_Nvm2OK9dMz04VHKsA_F1ytla3J"
TIMEOUT = 15
GOOGLE_WAIT = 300                                    # 브라우저에서 구글 계정을 고를 때까지 기다리는 시간(초)
PRIVACY = "https://cjinsteng.github.io/StrCAD/privacy.html"

DIR = os.path.join(os.path.expanduser("~"), ".strcad")
SESSION_PATH = os.path.join(DIR, "session.dat")      # 로그인 유지 (토큰 · 마지막 상태)
LAST_ID_PATH = os.path.join(DIR, "last_id.txt")      # 마지막 아이디 (로그인 창에 미리 채움)

_lock = threading.RLock()                            # 토큰은 한 번만 쓸 수 있어 새로 받기를 겹치지 않게
_sess: dict | None = None                            # {access_token, refresh_token, expires_at, status, checked, keep}


class AccountError(ValueError):
    """로그인할 수 없음 (화면에 그대로 보여 주는 글)."""


class OfflineError(AccountError):
    """서버에 연결하지 못함."""


class ExpiredError(AccountError):
    """저장된 로그인이 끝남 — 다시 로그인."""


# ------------------------------------------------------------------ 서버
def _http(path: str, body: dict, token: str | None = None, method: str = "POST"):
    h = {"apikey": KEY, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode("utf-8"), headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            txt = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode("utf-8"))
        except (ValueError, OSError):
            d = None
        if e.code >= 500 or e.code == 429 or not isinstance(d, dict):      # 서버 점검 · 회사 방화벽 화면 등
            raise OfflineError("계정 서버가 응답하지 않습니다. 조금 뒤에 다시 해 주세요.") from None
        msg = d.get("error_description") or d.get("msg") or d.get("message") or d.get("error") or f"서버 오류 (HTTP {e.code})"
        err = AccountError(str(msg))
        err.status = e.code
        raise err from None
    except (OSError, ValueError):                    # 연결 실패 · 시간 초과 · 인증서
        raise OfflineError("계정 서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요.") from None
    if not txt:
        return None
    try:
        return json.loads(txt)
    except ValueError:                               # 와이파이 로그인 화면 등 엉뚱한 응답
        raise OfflineError("계정 서버에 연결할 수 없습니다. 인터넷 연결을 확인하세요.") from None


def _tokens(r: dict) -> dict:
    try:
        return {"access_token": r["access_token"], "refresh_token": r["refresh_token"],
                "expires_at": int(r.get("expires_at") or time.time() + int(r.get("expires_in") or 3600))}
    except (KeyError, TypeError, ValueError):
        raise AccountError("계정 서버의 응답을 읽을 수 없습니다.") from None


def _check(st) -> dict:
    """my_status 결과로 PC 를 써도 되는지. 안 되면 AccountError."""
    if not isinstance(st, dict):
        raise AccountError("계정 정보를 읽을 수 없습니다.")
    if st.get("source") == "revoked":
        raise AccountError("관리자가 이용을 정지한 계정입니다. 관리자에게 문의하세요.")
    if st.get("profile_ok") is False:
        raise AccountError("가입 정보 입력이 끝나지 않았습니다.\n로그인 창의 [회원가입]에서 같은 구글 계정으로 마저 입력해 주세요.")
    return st


def _status(s: dict) -> dict:
    """내 상태 + 등급별 PC 권한(pc_plan). 서버에 02_pc_plan.sql 을 아직 안 넣었으면 pc_plan = None (기본값 사용)."""
    st = _http("/rest/v1/rpc/my_status", {}, s["access_token"])
    if isinstance(st, dict):
        try:
            st["pc_plan"] = _http("/rest/v1/rpc/pc_plan", {}, s["access_token"])
        except OfflineError:
            raise
        except AccountError as e:
            if getattr(e, "status", None) != 404:
                raise
            st["pc_plan"] = None
    return st


def plan_text(st: dict) -> str:
    p = st.get("plan")
    if p == "pro":
        src = {"admin": "관리자", "company": "회사", "coupon": "쿠폰"}.get(st.get("source"), "")
        return "프로" + (f" ({src})" if src else "")
    return {"trial": "베이직 · 무료 체험", "expired": "무료 체험 끝"}.get(p, "")


def public(st: dict, offline: bool = False) -> dict:
    """런처 · 각 프로그램이 쓰는 사용자 정보."""
    uid = st.get("login_id") or st.get("email") or ""
    return {"id": uid, "name": st.get("name") or uid, "company": st.get("org") or "", "email": st.get("email") or "",
            "plan": st.get("plan") or "", "plan_text": plan_text(st), "is_admin": bool(st.get("is_admin")),
            "trial_until": st.get("trial_until"), "pro_until": st.get("pro_until"), "source": st.get("source") or "",
            "pc_plan": st.get("pc_plan"), "offline": offline}


# ------------------------------------------------------------------ 이 PC 에 저장
def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows 사용자 계정으로 암호화/복호화 — 다른 PC · 다른 Windows 사용자는 못 읽음."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):      # 1 = 창 띄우지 않음
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(out.p, ctypes.c_void_p))


def _write(path: str, data: bytes):
    os.makedirs(DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _store():
    """로그인 유지면 저장, 아니면 저장된 것 지움."""
    if not _sess or not _sess.get("keep"):
        _forget_file()
        return
    data = json.dumps(_sess, ensure_ascii=False).encode("utf-8")
    try:
        if sys.platform.startswith("win"):
            data = _dpapi(data, True)
        _write(SESSION_PATH, base64.b64encode(data))
    except Exception:  # noqa: BLE001  — 저장 문제로 로그인까지 막지 않게
        _forget_file()                               # 저장 못 하면 다음에 다시 로그인


def _forget_file():
    try:
        os.remove(SESSION_PATH)
    except OSError:
        pass


def _load() -> dict | None:
    try:
        with open(SESSION_PATH, "rb") as f:
            data = base64.b64decode(f.read())
        if sys.platform.startswith("win"):
            data = _dpapi(data, False)
        d = json.loads(data.decode("utf-8"))
        return d if isinstance(d, dict) and d.get("refresh_token") and isinstance(d.get("status"), dict) else None
    except Exception:  # noqa: BLE001  — 파일이 없거나 못 읽으면 다시 로그인
        return None


def last_id() -> str:
    try:
        with open(LAST_ID_PATH, encoding="utf-8") as f:
            return f.read().strip()[:80]
    except (OSError, ValueError):
        return ""


# ------------------------------------------------------------------ 로그인 · 로그아웃
def login(uid: str, pw: str, keep: bool = True, canceled=lambda: False) -> dict:
    """어플의 아이디(또는 가입 이메일) · 비밀번호로 로그인 → 사용자 정보. 실패하면 AccountError.
    canceled() 가 True 면(로그인 중에 창을 닫음) 로그인하지 않은 것으로 되돌림."""
    global _sess
    uid = (uid or "").strip().lower()
    if not uid or not pw:
        raise AccountError("아이디와 비밀번호를 입력하세요.")
    r = _http("/rest/v1/rpc/login_lookup", {"p_login": uid, "p_pw": pw}) or {}
    if r.get("error"):
        raise AccountError(r["error"])
    if not r.get("email"):
        raise AccountError("계정 서버의 응답을 읽을 수 없습니다.")
    with _lock:
        s = _tokens(_http("/auth/v1/token?grant_type=password", {"email": r["email"], "password": pw}) or {})
        try:
            s["status"] = _check(_status(s))
            if canceled():
                raise AccountError("취소했습니다.")
        except AccountError:
            _signout(s)
            raise
        s.update(checked=time.time(), keep=bool(keep))
        _sess = s
        _store()
    try:
        _write(LAST_ID_PATH, uid.encode("utf-8"))
    except OSError:
        pass
    return public(s["status"])


def _renew(s: dict):
    """토큰(1시간)이 끝나가면 새로 받음."""
    if s["expires_at"] - 90 < time.time():
        s.update(_tokens(_http("/auth/v1/token?grant_type=refresh_token", {"refresh_token": s["refresh_token"]}) or {}))
        if s is _sess:
            _store()                                 # 옛 토큰은 못 쓰게 되므로 바로 저장


def _refresh(s: dict):
    """토큰(1시간)이 끝나가면 새로 받고, 이름 · 소속 · 등급을 다시 확인."""
    try:
        _renew(s)
        st = _status(s)
    except AccountError as e:
        if getattr(e, "status", None) in (400, 401, 403):
            raise ExpiredError("로그인이 만료되었습니다. 다시 로그인하세요.") from None
        raise
    s["status"] = _check(st)
    s["checked"] = time.time()
    _store()


def _offline_ok(s: dict) -> bool:
    try:
        days = min(30, max(1, int(s["status"].get("offline_days") or 3)))
    except (TypeError, ValueError):
        days = 3
    return -600 <= time.time() - float(s.get("checked") or 0) <= days * 86400      # 날짜를 되돌려도 안 됨


def resume() -> dict | None:
    """저장된 로그인으로 자동 로그인. 저장된 것이 없으면 None, 못 쓰면 AccountError."""
    global _sess
    with _lock:
        s = _load()
        if s is None:
            return None
        _sess = s
        return recheck()


def recheck() -> dict | None:
    """지금 로그인을 서버에 다시 확인 (자동 로그인 · 1시간마다). 이용 정지 · 만료면 로그인을 지우고 AccountError."""
    global _sess
    with _lock:
        s = _sess
        if s is None:
            return None
        try:
            _refresh(s)
            return public(s["status"])
        except OfflineError:
            if _offline_ok(s):
                return public(s["status"], offline=True)
            _sess = None                             # 저장은 남김 → 인터넷이 되면 다음 실행 때 자동 로그인
            raise OfflineError("오프라인 사용 기간이 지났습니다. 인터넷에 연결한 뒤 다시 로그인하세요.") from None
        except AccountError:
            _sess = None
            _forget_file()
            raise


# ------------------------------------------------------------------ 구글로 가입 · 비밀번호 찾기
_PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>StrCAD</title>
<body style="font-family:'Malgun Gothic',sans-serif;text-align:center;margin-top:18vh;color:#1C2433">
<h2>%s</h2><p>이 창을 닫고 StrCAD 프로그램으로 돌아가세요.</p></body></html>"""


def google(canceled=lambda: False) -> dict:
    """브라우저에서 구글 계정으로 본인 확인 → 아직 로그인 처리하지 않은 세션 (status 포함).
    이어서 signup() / reset_password() / commit(), 그만두면 discard()."""
    got: dict = {}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            hit = "code" in q or "error" in q
            b = (_PAGE % ("확인했습니다" if "code" in q else "확인하지 못했습니다")).encode("utf-8")
            self.send_response(200 if hit else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            if hit and not got:
                got.update({k: v[0] for k, v in q.items()})

    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": .1}, daemon=True).start()
        try:
            url = URL + "/auth/v1/authorize?" + urllib.parse.urlencode({
                "provider": "google", "redirect_to": f"http://127.0.0.1:{srv.server_port}/", "prompt": "select_account",
                "code_challenge": challenge, "code_challenge_method": "s256"})
            if not webbrowser.open(url):
                raise AccountError("인터넷 브라우저를 열 수 없습니다.")
            end = time.time() + GOOGLE_WAIT
            while not got:
                if canceled():
                    raise AccountError("취소했습니다.")
                if time.time() > end:
                    raise AccountError("구글 계정 확인 시간이 지났습니다. 다시 해 주세요.")
                time.sleep(.1)
            time.sleep(.2)                           # 브라우저에 안내 글이 다 가도록
        finally:
            srv.shutdown()
    if not got.get("code"):
        if got.get("error") == "access_denied":
            raise AccountError("구글 계정 확인을 취소했습니다.")
        raise AccountError("구글 계정 확인에 실패했습니다.\n" + str(got.get("error_description") or got.get("error") or ""))
    s = _tokens(_http("/auth/v1/token?grant_type=pkce", {"auth_code": got["code"], "code_verifier": verifier}) or {})
    try:
        st = s["status"] = _status(s)
        if not isinstance(st, dict):
            raise AccountError("계정 정보를 읽을 수 없습니다.")
        if st.get("source") == "revoked":
            _check(st)
        if canceled():
            raise AccountError("취소했습니다.")
    except AccountError:
        discard(s)
        raise
    return s


def missing(s: dict) -> set:
    """가입에서 아직 빠진 것: info(가입 정보) · login(아이디) · pw(비밀번호)"""
    st = s["status"]
    return {k for k, no in (("info", st.get("profile_ok") is False), ("login", not st.get("login_id")),
                            ("pw", st.get("has_pw") is False)) if no}


def pw_rule(pw: str, pw2: str) -> str:
    """맞으면 '', 아니면 안내 글 (어플과 같은 규칙)."""
    if not 8 <= len(pw) <= 64:
        return "비밀번호는 8~64자로 넣어 주세요."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"[0-9]", pw):
        return "비밀번호는 영문과 숫자를 섞어 주세요."
    return "" if pw == pw2 else "비밀번호 확인이 다릅니다."


def check_signup(need: set, f: dict) -> str:
    """가입 칸 확인 → '' 또는 안내 글. 맞으면 f['birth'] 를 YYYY-MM-DD 로 바꿈."""
    if "login" in need and not re.fullmatch(r"[a-z][a-z0-9_]{3,19}", f["login"]):
        return "아이디: 영문 소문자로 시작, 영문 소문자 · 숫자 · _ 4~20자"
    if "pw" in need and pw_rule(f["pw"], f["pw2"]):
        return pw_rule(f["pw"], f["pw2"])
    if "info" in need:
        if len(f["name"]) < 2:
            return "성함을 넣어 주세요."
        d = re.sub(r"\D", "", f["birth"])
        try:
            if len(d) != 8:
                raise ValueError
            b = date(int(d[:4]), int(d[4:6]), int(d[6:]))
        except ValueError:
            return "생년월일을 8자리로 넣어 주세요 (예: 1990-01-31)"
        if not date(1900, 1, 1) <= b <= date.today():
            return "생년월일을 확인해 주세요."
        f["birth"] = b.isoformat()
        if not re.fullmatch(r"01[016789]\d{7,8}", re.sub(r"\D", "", f["phone"])):
            return "휴대폰 번호를 확인해 주세요 (예: 010-1234-5678)"
        if f["org_type"] not in ("company", "personal", "student"):
            return "소속(회사 · 개인 · 학생)을 골라 주세요."
        if f["org_type"] != "personal" and not f["org"]:
            return "학교 이름을 넣어 주세요." if f["org_type"] == "student" else "회사 이름을 넣어 주세요."
        if f["org_type"] == "student" and not f["dept"]:
            return "학과를 넣어 주세요."
        if not f["agree"]:
            return "개인정보 수집 · 이용에 동의해 주세요 (필수)."
    return ""


def _rpc(s: dict, fn: str, args: dict):
    _renew(s)
    r = _http(f"/rest/v1/rpc/{fn}", args, s["access_token"])
    if isinstance(r, dict) and r.get("error"):
        raise AccountError(r["error"])
    return r


def _set_password(s: dict, pw: str):
    _renew(s)
    try:
        _http("/auth/v1/user", {"password": pw}, s["access_token"], "PUT")
    except OfflineError:
        raise
    except AccountError as e:
        m = str(e).lower()
        if "different" in m:
            raise AccountError("지금 비밀번호와 같습니다. 다른 비밀번호를 넣어 주세요.") from None
        if "at least" in m or "short" in m or "weak" in m:
            raise AccountError("비밀번호가 너무 짧거나 쉽습니다.") from None
        raise AccountError(f"비밀번호를 저장하지 못했습니다: {e}") from None


def signup(s: dict, f: dict):
    """가입 마무리 — 빠진 것만 저장 (중간에 끊겨도 다시 누르면 남은 것부터). f 는 check_signup() 을 통과한 값."""
    need = missing(s)
    if "info" in need:
        s["status"] = _rpc(s, "save_profile", {
            "p_name": f["name"], "p_birth": f["birth"], "p_phone": f["phone"], "p_org_type": f["org_type"],
            "p_org": "개인" if f["org_type"] == "personal" else f["org"],
            "p_org_dept": f["dept"] if f["org_type"] == "student" else None,
            "p_marketing": bool(f["marketing"]), "p_login": f["login"] if "login" in need else None})
    elif "login" in need:
        s["status"] = _rpc(s, "set_login_id", {"p_login": f["login"]})
    if "pw" in need:
        _set_password(s, f["pw"])
        s["status"] = _status(s)


def reset_password(s: dict, pw: str):
    _set_password(s, pw)


def commit(s: dict, keep: bool = True) -> dict:
    """구글로 확인한 세션을 이 PC 의 로그인으로."""
    global _sess
    with _lock:
        _check(s["status"])
        s.update(checked=time.time(), keep=bool(keep))
        _sess = s
        _store()
    try:
        _write(LAST_ID_PATH, (s["status"].get("login_id") or "").encode("utf-8"))
    except OSError:
        pass
    return public(s["status"])


def discard(s: dict):
    threading.Thread(target=_signout, args=(s,), daemon=True).start()


def rpc(fn: str, args: dict | None = None):
    """로그인한 사람으로 서버 함수 부르기 (관리자 창). 실패하면 AccountError — 서버에 없는 함수면 .status == 404"""
    with _lock:
        s = _sess
        if s is None:
            raise AccountError("먼저 로그인하세요.")
        return _rpc(s, fn, args or {})


def uid() -> str:
    """지금 로그인한 계정의 고유 번호 (로그인 전이면 ''). 과업 공유(cad_analysis/survey/task_share.py)가 씀"""
    s = _sess
    return str((s or {}).get("status", {}).get("id") or "")


def me() -> dict | None:
    """지금 로그인한 사람의 정보 (public() 모양). 로그인 전이면 None. pc_web/host.py 가 화면에 알려 줌"""
    s = _sess
    return public(s["status"]) if s else None


def redeem(code: str) -> tuple[dict, int]:
    """쿠폰 등록 → (사용자 정보, 늘어난 날수)."""
    code = (code or "").strip()
    if not code:
        raise AccountError("쿠폰 번호를 넣어 주세요.")
    with _lock:
        s = _sess
        if s is None:
            raise AccountError("먼저 로그인하세요.")
        r = _rpc(s, "redeem_coupon", {"p_code": code}) or {}
        days = int(r.get("added_days") or 0)
        try:
            _refresh(s)
        except OfflineError:
            pass                                     # 등록은 됨 → 다음 확인 때 반영
        return public(s["status"]), days


def _signout(s: dict):
    try:
        _http("/auth/v1/logout?scope=local", {}, s["access_token"])
    except AccountError:
        pass


def logout():
    """이 PC 에서만 로그아웃 (저장된 로그인은 바로 지우고, 서버에는 뒤에서 알림)."""
    global _sess
    s, _sess = _sess, None                           # _lock 을 기다리지 않음 (다시 확인 중이어도 화면이 멈추지 않게)
    _forget_file()                                   # 확인이 늦게 끝나도 _store() 가 저장하지 않음 (_sess = None)
    if s:
        threading.Thread(target=_signout, args=(s,), daemon=True).start()
