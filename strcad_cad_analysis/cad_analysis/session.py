"""StrCAD 로그인 세션 (PC 쪽) — 런처 · CAD Analysis · BDOI · 협업 창이 같이 씀.

· 서버 주소: ~/.strcad/server.json  {"url": "http://jin-pc:8780/", "pubkey": …}
    없으면 설치 폴더의 strcad_server.json (회사에서 설치 파일과 같이 배포) → 직원은 주소를 몰라도 됨
· 로그인: POST /api/auth/login (아이디·비번·기기 코드) → 토큰 + 권한표(grant, 서버 서명)
· 세션 파일: ~/.strcad/session.json — CAD Analysis 만 따로 실행해도 협업이 같은 로그인으로 동작
· 서버가 잠시 안 될 때(현장·서버 PC 꺼짐): 마지막 로그인 후 grace_days(기본 7일) 동안 같은 PC·같은 비밀번호로 사용
    (비밀번호는 저장하지 않고, 이 PC 전용 해시만 보관)
· 살아 있음 신호(heartbeat): 1분마다 → 관리자 페이지 '접속 중' · 사용 기간/모듈 바뀌면 바로 반영 · 중지되면 잠금
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

DIR = os.path.join(os.path.expanduser("~"), ".strcad")
CONF_PATH = os.path.join(DIR, "server.json")
SESS_PATH = os.path.join(DIR, "session.json")
CONF_NAME = "strcad_server.json"         # 설치 폴더 기본 서버 주소
HEARTBEAT_SEC = 60
_cur = None                              # 이 프로그램(프로세스)의 현재 세션
_lock = threading.Lock()


class AuthError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code = code


# ---------------------------------------------------------------- 파일
def _rj(p):
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _wj(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _install_dirs():
    out = []
    if getattr(sys, "frozen", False):
        out.append(os.path.dirname(sys.executable))
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))       # strcad_cad_analysis
    out += [here, os.path.dirname(here)]                                     # … 와 StrCAD 루트
    return out


def norm_url(u: str) -> str:
    u = (u or "").strip()
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        u = "http://" + u
    if u.count(":") == 1 and not u.startswith("https"):                     # 포트 없으면 8780
        host = u[7:].split("/")[0]
        u = "http://" + host + ":8780/"
    return u.rstrip("/") + "/"


def config() -> dict:
    c = _rj(CONF_PATH)
    if not c.get("url"):
        for d in _install_dirs():
            dc = _rj(os.path.join(d, CONF_NAME))
            if dc.get("url"):
                c = {**dc, **{k: v for k, v in c.items() if v}}
                break
    return c


def server_url() -> str:
    return norm_url(os.environ.get("STRCAD_SERVER") or config().get("url", ""))


def set_server_url(url: str):
    c = _rj(CONF_PATH)
    url = norm_url(url)
    if c.get("url") != url:                      # 다른 서버 → 고정 공개키 다시 받기
        c = {"url": url}
    _wj(CONF_PATH, c)


# ---------------------------------------------------------------- HTTP
def api(path, body=None, token=None, url=None, timeout=10, raw=None, binary=False):
    base = norm_url(url or server_url())
    if not base:
        raise AuthError("서버 주소가 설정되지 않았습니다.", 0)
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    rq = urllib.request.Request(base + path, data=data, method="POST" if data is not None else "GET")
    if token:
        rq.add_header("Authorization", "Bearer " + token)
    if body is not None:
        rq.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            b = r.read()
            return b if binary else json.loads(b.decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error") or str(e)
        except ValueError:
            msg = str(e)
        raise AuthError(msg, e.code)
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise AuthError(f"서버에 연결할 수 없습니다 ({base})\n{getattr(e, 'reason', e)}", 0)


def ping(url=None):
    r = api("api/auth/info", url=url, timeout=6)
    if not r.get("server_id"):
        raise AuthError("StrCAD 서버가 아닙니다.")
    return r


# ---------------------------------------------------------------- 권한표 서명 확인
def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _pin_pubkey(info):
    """처음 연결한 서버의 공개키를 기억 (다른 서버가 끼어들어 권한표를 위조하지 못하게)."""
    c = _rj(CONF_PATH)
    if not c.get("url"):
        c["url"] = server_url()
    if c.get("server_id") and c.get("server_id") != info.get("server_id"):
        c.update(server_id=info["server_id"], pubkey=info["pubkey"])      # 서버를 새로 만든 경우 (주소는 같음)
    c.setdefault("server_id", info.get("server_id"))
    c.setdefault("pubkey", info.get("pubkey"))
    _wj(CONF_PATH, c)
    return c


def verify(grant: dict, sig: str) -> bool:
    try:
        from .licensing import ed25519_verify
        pub = config().get("pubkey")
        if not pub:
            return False
        msg = json.dumps(grant, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return ed25519_verify(_b64d(pub), msg, _b64d(sig))
    except Exception:  # noqa: BLE001
        return False


def device_code():
    try:
        from .licensing import machine_code
        return machine_code()
    except Exception:  # noqa: BLE001
        return ""


def device_label():
    return (os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "")[:40]


# ---------------------------------------------------------------- 로그인
def _pw_cache(login, pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", f"{login.lower()}|{pw}|{device_code()}".encode(), bytes.fromhex(salt), 120_000).hex()
    return salt, h


def _save(sess):
    d = _rj(SESS_PATH)
    d.update(url=sess["url"], token=sess.get("token", ""), user=sess["user"], grant=sess["grant"], sig=sess["sig"],
             saved=datetime.now().isoformat(timespec="seconds"))
    c = (d.get("cache") or {}).get((sess["grant"].get("login") or "").lower())
    if c:                                   # 오프라인 로그인도 최신 권한(기간·모듈)으로
        c.update(grant=sess["grant"], sig=sess["sig"])
    _wj(SESS_PATH, d)


def _set(sess):
    global _cur
    with _lock:
        _cur = sess
    return sess


def login(uid: str, pw: str, url: str | None = None) -> dict:
    """서버 로그인. 서버에 닿지 않으면 오프라인 로그인(유예 기간 안)."""
    url = norm_url(url or server_url())
    if url:
        set_server_url(url)
    try:
        info = ping(url)
        _pin_pubkey(info)
        r = api("api/auth/login", {"login": uid, "password": pw, "device": device_code(), "client": "launcher",
                                   "label": device_label()}, url=url, timeout=20)
    except AuthError as e:
        if e.code == 0:                                          # 연결 실패 → 오프라인
            return _set(_offline_login(uid, pw, str(e)))
        raise
    if not verify(r["grant"], r["sig"]):
        raise AuthError("서버 권한표 서명이 맞지 않습니다. 서버 주소를 확인하거나 관리자에게 문의하세요.\n"
                        "(서버를 새로 설치했다면 ~/.strcad/server.json 을 지우고 다시 로그인)")
    sess = {"url": url, "token": r["token"], "user": r["user"], "grant": r["grant"], "sig": r["sig"], "offline": False}
    _save(sess)
    d = _rj(SESS_PATH)
    salt, h = _pw_cache(r["user"]["login"], pw)
    d.setdefault("cache", {})[r["user"]["login"].lower()] = {"salt": salt, "hash": h, "grant": r["grant"], "sig": r["sig"]}
    _wj(SESS_PATH, d)
    return _set(sess)


def _offline_login(uid, pw, why):
    d = _rj(SESS_PATH)
    c = (d.get("cache") or {}).get((uid or "").strip().lower())
    if not c:
        raise AuthError(why + "\n\n이 PC에서 서버로 로그인한 적이 없어 오프라인으로 쓸 수 없습니다.", 0)
    _, h = _pw_cache(uid.strip(), pw, c["salt"])
    if not hmac.compare_digest(h, c["hash"]):
        raise AuthError("아이디 또는 비밀번호가 맞지 않습니다. (오프라인)", 401)
    if not verify(c["grant"], c["sig"]):
        raise AuthError("저장된 권한 정보가 손상되었습니다. 서버에 연결해 다시 로그인하세요.", 0)
    g = c["grant"]
    left = grace_left(g)
    if left < 0:
        raise AuthError(why + f"\n\n오프라인 사용 기간({g.get('grace_days', 7)}일)이 지났습니다. 서버에 연결해 로그인하세요.", 0)
    user = {"login": g["login"], "name": g["name"], "role": g["role"], "company": g["company"], "id": g["login"]}
    return {"url": d.get("url") or server_url(), "token": "", "user": user, "grant": g, "sig": c["sig"],
            "offline": True, "offline_reason": why, "grace_left": left}


def grace_left(g) -> int:
    try:
        until = datetime.fromisoformat(g["issued"]).date() + timedelta(days=int(g.get("grace_days", 7)))
        return (until - date.today()).days
    except (KeyError, ValueError):
        return -1


def signup(uid, pw, name, team_code="", email="", phone="", dept="", url=None) -> dict:
    url = norm_url(url or server_url())
    info = ping(url)
    set_server_url(url)
    _pin_pubkey(info)
    return api("api/auth/signup", {"login": uid, "password": pw, "name": name, "team_code": team_code, "email": email,
                                   "phone": phone, "dept": dept, "client": "launcher"}, url=url, timeout=20)


def current() -> dict | None:
    """현재 세션. 런처에서 로그인했으면 그 세션, 아니면 세션 파일(CAD Analysis 단독 실행)."""
    if _cur:
        return _cur
    d = _rj(SESS_PATH)
    if d.get("token") and d.get("grant") and verify(d["grant"], d.get("sig", "")) and grace_left(d["grant"]) >= 0:
        return {"url": d["url"], "token": d["token"], "user": d["user"], "grant": d["grant"], "sig": d["sig"],
                "offline": False, "from_file": True}
    return None


def logout():
    global _cur
    stop_heartbeat()
    s = _cur
    if s and s.get("token"):
        try:
            api("api/logout", {}, token=s["token"], url=s["url"], timeout=4)
        except AuthError:
            pass
    d = _rj(SESS_PATH)
    d.pop("token", None)
    d.pop("user", None)
    try:
        _wj(SESS_PATH, d)
    except OSError:
        pass
    with _lock:
        _cur = None


def is_admin(sess=None) -> bool:
    s = sess or _cur
    return bool(s) and (s.get("grant") or {}).get("role") in ("admin", "owner")


# ---------------------------------------------------------------- 런처 라이선스 표시와 같은 모양
def license_status(sess=None) -> dict:
    """licensing.status() 와 같은 모양 → 런처의 모듈 잠금·표시 코드를 그대로 씀."""
    s = sess or _cur
    base = {"ok": False, "state": "server", "days_left": None, "customer": "", "expiry": None, "edition": "서버 계정",
            "modules": set(), "message": "", "server": True}
    if not s:
        base["message"] = "로그인이 필요합니다."
        return base
    g = s["grant"]
    exp = g.get("expires") or None
    left = None
    if exp:
        try:
            left = (date.fromisoformat(exp) - date.today()).days
        except ValueError:
            left = None
    base.update(customer=g.get("company", ""), expiry=exp, days_left=left, modules=set(g.get("modules") or []))
    if s.get("revoked"):
        base.update(state="revoked", message=s["revoked"])
        return base
    if left is not None and left < 0:
        base.update(state="expired", message=f"사용 기간({exp})이 끝났습니다. 관리자에게 연장을 요청하세요.")
        return base
    off = ""
    if s.get("offline"):
        gl = grace_left(g)
        if gl < 0:
            base.update(state="expired", message="오프라인 사용 기간이 지났습니다. 서버에 연결해 다시 로그인하세요.")
            return base
        off = f" · ⚠ 오프라인 ({gl}일 더 사용 가능)"
        base["state"] = "offline"
    base.update(ok=True, message=f"{g.get('company', '')} · " + (f"{exp}까지 ({left}일 남음)" if exp else "기간 제한 없음") + off)
    return base


def allows(st, module) -> bool:
    """서버 계정 모듈 권한 — 관리자가 고른 모듈만 (예전 라이선스 키의 'CAD Analysis 키로 BDOI도' 규칙은 쓰지 않음)"""
    mods = st.get("modules") or ()
    return bool(st.get("ok")) and ("*" in mods or module in mods)


def short_text(st) -> str:
    if not st.get("ok"):
        return "⛔ " + ("사용 중지" if st.get("state") == "revoked" else "사용 불가")
    dl = st.get("days_left")
    t = f"🏢 {st.get('customer') or '서버 계정'} · " + ("기간 제한 없음" if dl is None else f"{st['expiry']}까지")
    return t + (" · 오프라인" if st.get("state") == "offline" else "")


# ---------------------------------------------------------------- 살아 있음 · 모듈 사용 기록
_hb = {"thread": None, "stop": None, "open": None, "changed": False}


def start_heartbeat(get_open_modules):
    """1분마다 서버에 알림. 권한이 바뀌면 세션에 반영(changed=True), 중지·만료되면 revoked 문구."""
    stop_heartbeat()
    s = _cur
    if not s or not s.get("token"):
        return
    ev = threading.Event()
    _hb.update(stop=ev, open=get_open_modules)

    def run():
        while not ev.wait(HEARTBEAT_SEC):
            beat()
    t = threading.Thread(target=run, daemon=True)
    _hb["thread"] = t
    t.start()


def beat(closing=False):
    s = _cur
    if not s or not s.get("token"):
        return
    try:
        mods = list(_hb["open"]() if _hb["open"] else [])
    except Exception:  # noqa: BLE001
        mods = []
    try:
        r = api("api/auth/heartbeat", {"open": mods, "closing": closing}, token=s["token"], url=s["url"], timeout=8)
    except AuthError as e:
        if e.code in (401, 403):
            s["revoked"] = str(e)
            _hb["changed"] = True
        return
    if verify(r["grant"], r["sig"]) and r["grant"] != s["grant"]:
        old = {k: s["grant"].get(k) for k in ("modules", "expires", "role")}
        s.update(grant=r["grant"], sig=r["sig"], user=r["user"])
        if old != {k: r["grant"].get(k) for k in ("modules", "expires", "role")}:
            _hb["changed"] = True
        try:
            _save(s)
        except OSError:
            pass


def take_changed() -> bool:
    c = _hb["changed"]
    _hb["changed"] = False
    return c


def stop_heartbeat(closing=False):
    if _hb.get("stop"):
        _hb["stop"].set()
    _hb.update(thread=None, stop=None)
    if closing:
        beat(closing=True)


def usage_start(module) -> dict:
    """모듈 열림 기록 (뒤에서 보냄 → 화면 멈춤 없음). 돌려준 핸들을 usage_end 에."""
    h = {"module": module, "id": None, "ended": False}
    s = _cur
    if not s or not s.get("token"):
        return h

    def go():
        try:
            h["id"] = api("api/auth/usage", {"action": "start", "module": module}, token=s["token"], url=s["url"], timeout=8)["id"]
        except AuthError:
            return
        if h["ended"]:
            usage_end(h)
    threading.Thread(target=go, daemon=True).start()
    return h


def usage_end(h):
    h["ended"] = True
    s = _cur
    if not h.get("id") or not s or not s.get("token"):
        return
    hid = h.pop("id")

    def go():
        try:
            api("api/auth/usage", {"action": "end", "id": hid}, token=s["token"], url=s["url"], timeout=8)
        except AuthError:
            pass
    threading.Thread(target=go, daemon=True).start()
