"""StrCAD 서버 — 계정 · 권한 · 기기 · 접속/사용 기록 (협업 서버 Store 에 섞어 쓰는 AuthMixin).

· 등급(role): owner(최고관리자) > admin(관리자) > member(일반)
    - owner 만 관리자 임명·해임, 서버 설정, 업체 추가를 할 수 있음
    - admin 은 일반 계정만 관리 (추가·승인·중지·기간·모듈·비번 초기화)
· 업체(companies): 지금은 사내 1곳. 나중에 외부 판매 때 업체별로 나눠 씀 (users.company_id)
· 계정별: 사용 기간(expires, '' = 무기한) · 사용 모듈(modules, '*' 또는 "cad_analysis,bdoi,…") · 기기 수 한도
· 가입: 팀 코드가 맞으면 바로 사용, 아니면 '승인 대기' (설정 signup_approval) → 관리자가 승인
· 로그인하면 토큰 + 권한표(grant, 서버 서명) → PC 는 권한표로 서버가 잠시 끊겨도 grace_days 동안 사용
· 기록: events (로그인·실패·로그아웃·관리 작업) · usage (모듈 열고 닫은 시간) · tokens (지금 접속 중)
"""
from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import re
import secrets
import time
from datetime import date, datetime, timedelta

ITER = 200_000
TOKEN_DAYS = 120
ONLINE_SEC = 180                 # 마지막 신호가 3분 안이면 '접속 중'
PW_MIN = 6
ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,20}$")
ROLE_RANK = {"member": 0, "admin": 1, "owner": 2}
ROLE_NAME = {"member": "일반", "admin": "관리자", "owner": "최고관리자"}
DEFAULTS = {"signup_approval": "1", "grace_days": "7", "max_devices": "3", "admin_idle_min": "30",
            "server_name": "StrCAD 서버"}
FAIL_MAX, FAIL_WIN = 5, 600      # 10분에 5번 틀리면 10분 잠금 (아이디+IP 기준)

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY, name TEXT, note TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS devices (id INTEGER PRIMARY KEY, user_id INTEGER, code TEXT, label TEXT DEFAULT '',
    first_seen TEXT, last_seen TEXT, last_ip TEXT DEFAULT '', blocked INTEGER DEFAULT 0, UNIQUE (user_id, code));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT, user_id INTEGER, login TEXT, kind TEXT,
    detail TEXT DEFAULT '', device TEXT DEFAULT '', ip TEXT DEFAULT '', client TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS usage (id INTEGER PRIMARY KEY, user_id INTEGER, token TEXT, module TEXT, started TEXT,
    last TEXT, ended TEXT DEFAULT '', device TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ev_ts ON events (ts);
CREATE INDEX IF NOT EXISTS us_st ON usage (started);
"""
USER_COLS = (("company_id", "INTEGER DEFAULT 1"), ("email", "TEXT DEFAULT ''"), ("phone", "TEXT DEFAULT ''"),
             ("dept", "TEXT DEFAULT ''"), ("expires", "TEXT DEFAULT ''"), ("modules", "TEXT DEFAULT '*'"),
             ("pending", "INTEGER DEFAULT 0"), ("max_devices", "INTEGER DEFAULT 0"), ("note", "TEXT DEFAULT ''"))
TOKEN_COLS = (("device", "TEXT DEFAULT ''"), ("client", "TEXT DEFAULT ''"), ("ip", "TEXT DEFAULT ''"),
              ("open", "TEXT DEFAULT '[]'"))


class CollabError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _hash(pw: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, ITER).hex()


def _th(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _ago(sec):
    return (datetime.now() - timedelta(seconds=sec)).isoformat(timespec="seconds")


def _secs(a, b):
    try:
        return max(0, int((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()))
    except (TypeError, ValueError):
        return 0


def module_names():
    try:
        from .licensing import MODULES
        return dict(MODULES)
    except Exception:  # noqa: BLE001
        return {}


class AuthMixin:
    """Store(협업 서버)에 섞어 씀: self.con · self.lock · self.q · self.one · self.kv · self.set_kv 필요."""

    # ---------------------------------------------------------------- 준비 (DB 고치기)
    def _auth_init(self):
        self.con.executescript(AUTH_SCHEMA)
        have = {r[1] for r in self.con.execute("PRAGMA table_info(users)")}
        for c, t in USER_COLS:
            if c not in have:
                self.con.execute(f"ALTER TABLE users ADD COLUMN {c} {t}")
        have = {r[1] for r in self.con.execute("PRAGMA table_info(tokens)")}
        for c, t in TOKEN_COLS:
            if c not in have:
                self.con.execute(f"ALTER TABLE tokens ADD COLUMN {c} {t}")
        if not self.one("SELECT 1 FROM companies WHERE id=1"):
            self.con.execute("INSERT INTO companies (id, name, created) VALUES (1, ?, ?)",
                             (self.kv("home_company") or "사내", now_iso()))
        # 예전 협업 서버: 최고관리자가 없으면 가장 먼저 만든 관리자를 최고관리자로
        if not self.one("SELECT 1 FROM users WHERE role='owner'"):
            a = self.one("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1")
            if a:
                self.con.execute("UPDATE users SET role='owner' WHERE id=?", (a["id"],))
        if not self.kv("sign_seed"):
            self.set_kv("sign_seed", _b64e(secrets.token_bytes(32)))
        if not self.kv("server_id"):
            self.set_kv("server_id", secrets.token_hex(6))
        self._fails = {}
        self.con.commit()

    def setting(self, k):
        return self.kv(k, DEFAULTS.get(k, ""))

    def _seed(self):
        s = self.kv("sign_seed")
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

    def server_info(self):
        from .licensing import ed25519_public
        return {"name": self.setting("server_name"), "server_id": self.kv("server_id"),
                "pubkey": _b64e(ed25519_public(self._seed())), "company": self._company_name(1),
                "signup_approval": self.setting("signup_approval") == "1",
                "first": not self.one("SELECT 1 FROM users"), "modules": module_names()}

    # ---------------------------------------------------------------- 공통
    def _company_name(self, cid):
        r = self.one("SELECT name FROM companies WHERE id=?", (cid or 1,))
        return r["name"] if r else ""

    def is_admin(self, me):
        return ROLE_RANK.get(me["role"], 0) >= 1

    def public(self, u):
        keys = u.keys()
        g = lambda k, d="": (u[k] if k in keys and u[k] is not None else d)   # noqa: E731
        return {"id": u["id"], "login": u["login"], "name": u["name"], "role": u["role"],
                "role_name": ROLE_NAME.get(u["role"], u["role"]), "active": bool(u["active"]),
                "pending": bool(g("pending", 0)), "created": u["created"], "last_seen": u["last_seen"],
                "company_id": g("company_id", 1), "company": self._company_name(g("company_id", 1)),
                "email": g("email"), "phone": g("phone"), "dept": g("dept"), "expires": g("expires"),
                "modules": g("modules", "*"), "max_devices": g("max_devices", 0), "note": g("note")}

    def _event(self, kind, user=None, detail="", device="", ip="", client="", login=""):
        self.con.execute("INSERT INTO events (ts, user_id, login, kind, detail, device, ip, client) VALUES (?,?,?,?,?,?,?,?)",
                         (now_iso(), user["id"] if user else None, user["login"] if user else login, kind,
                          detail, device or "", ip or "", client or ""))

    @staticmethod
    def _expired(u):
        e = (u["expires"] if "expires" in u.keys() else "") or ""
        try:
            return bool(e) and date.fromisoformat(e) < date.today()
        except ValueError:
            return False

    def _check_usable(self, u):
        if u["pending"]:
            raise CollabError("관리자 승인을 기다리는 계정입니다. 승인되면 로그인할 수 있습니다.", 403)
        if not u["active"]:
            raise CollabError("사용이 중지된 계정입니다. 관리자에게 문의하세요.", 403)
        if self._expired(u):
            raise CollabError(f"사용 기간({u['expires']})이 끝났습니다. 관리자에게 연장을 요청하세요.", 403)

    @staticmethod
    def _pw_rule(pw):
        if len(pw or "") < PW_MIN:
            raise CollabError(f"비밀번호는 {PW_MIN}자 이상이어야 합니다.")

    def _new_user(self, login, pw, name, role="member", **extra):
        login, name = (login or "").strip(), (name or "").strip()
        if not ID_RE.match(login):
            raise CollabError("아이디는 영문·숫자·_ . - 로 3~20자입니다.")
        self._pw_rule(pw)
        if not name:
            raise CollabError("이름을 입력하세요.")
        if self.one("SELECT 1 FROM users WHERE login=?", (login,)):
            raise CollabError("이미 있는 아이디입니다.")
        salt = secrets.token_bytes(16)
        cur = self.con.execute(
            "INSERT INTO users (login, name, salt, hash, role, active, created, company_id, email, phone, dept, pending,"
            " modules, expires) VALUES (?,?,?,?,?,1,?,?,?,?,?,?,?,?)",
            (login, name, salt.hex(), _hash(pw, salt), role, now_iso(), int(extra.get("company_id") or 1),
             (extra.get("email") or "").strip(), (extra.get("phone") or "").strip(), (extra.get("dept") or "").strip(),
             1 if extra.get("pending") else 0, extra.get("modules") or "*", extra.get("expires") or ""))
        return self.one("SELECT * FROM users WHERE id=?", (cur.lastrowid,))

    # ---------------------------------------------------------------- 권한표 (서명)
    def grant(self, u):
        from .licensing import ed25519_sign
        mods = (u["modules"] or "*").strip()
        g = {"login": u["login"], "name": u["name"], "role": u["role"], "company": self._company_name(u["company_id"]),
             "modules": ["*"] if mods == "*" else [m for m in mods.split(",") if m],
             "expires": u["expires"] or "", "issued": now_iso(), "grace_days": int(self.setting("grace_days") or 7),
             "server_id": self.kv("server_id")}
        msg = json.dumps(g, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return {"grant": g, "sig": _b64e(ed25519_sign(self._seed(), msg))}

    # ---------------------------------------------------------------- 가입 · 로그인
    def signup(self, login, pw, name, team_code, extra=None, ip="", client="mobile"):
        """처음 가입자 → 최고관리자. 팀 코드 맞으면 바로 사용. 아니면 승인 대기(설정이 켜져 있을 때)."""
        extra = dict(extra or {})
        with self.lock:
            first = not self.one("SELECT 1 FROM users")
            code_ok = (team_code or "").strip().upper() == self.kv("team_code").upper() and bool(team_code)
            if first:
                u = self._new_user(login, pw, name, "owner", **extra)
            elif code_ok:
                u = self._new_user(login, pw, name, "member", **extra)
            elif self.setting("signup_approval") == "1":
                u = self._new_user(login, pw, name, "member", pending=True, **extra)
                self._event("signup", u, "승인 대기", ip=ip, client=client)
                self.con.commit()
                return {"pending": True, "user": self.public(u),
                        "message": "가입 신청이 접수되었습니다. 관리자가 승인하면 로그인할 수 있습니다."}
            else:
                raise CollabError("팀 코드가 맞지 않습니다. 관리자에게 팀 코드를 받으세요.", 403)
            self._event("signup", u, "최고관리자(처음 가입)" if first else "팀 코드", ip=ip, client=client)
            self.con.commit()
            return self._issue(u, client=client, ip=ip)

    def _fail_key(self, login, ip):
        return f"{(login or '').lower()}|{ip}"

    def login(self, login, pw, device="", client="mobile", ip="", label=""):
        login = (login or "").strip()
        key = self._fail_key(login, ip)
        now = time.time()
        fails = [t for t in self._fails.get(key, []) if now - t < FAIL_WIN]
        if len(fails) >= FAIL_MAX:
            raise CollabError("비밀번호를 여러 번 틀려 10분 동안 로그인할 수 없습니다.", 429)
        with self.lock:
            u = self.one("SELECT * FROM users WHERE login=?", (login,))
            if not u or not hmac.compare_digest(u["hash"], _hash(pw or "", bytes.fromhex(u["salt"]))):
                fails.append(now)
                self._fails[key] = fails
                self._event("login_fail", u, "비밀번호 틀림" if u else "없는 아이디", device, ip, client, login=login)
                self.con.commit()
                time.sleep(0.6)
                raise CollabError("아이디 또는 비밀번호가 맞지 않습니다.", 401)
            self._fails.pop(key, None)
            try:
                self._check_usable(u)
                if device:
                    self._device_ok(u, device, ip, label)
            except CollabError as e:
                self._event("login_fail", u, str(e), device, ip, client)
                self.con.commit()
                raise
            self._event("login", u, label, device, ip, client)
            return self._issue(u, device=device, client=client, ip=ip)

    def _device_ok(self, u, code, ip, label=""):
        d = self.one("SELECT * FROM devices WHERE user_id=? AND code=?", (u["id"], code))
        if d and d["blocked"]:
            raise CollabError("이 기기는 관리자가 차단했습니다. 관리자에게 문의하세요.", 403)
        if not d:
            lim = u["max_devices"] or int(self.setting("max_devices") or 0)
            n = self.one("SELECT COUNT(*) AS n FROM devices WHERE user_id=? AND blocked=0", (u["id"],))["n"]
            if lim and n >= lim:
                raise CollabError(f"등록할 수 있는 PC 수({lim}대)를 넘었습니다. 관리자에게 이전 PC 해제를 요청하세요.", 403)
            self.con.execute("INSERT INTO devices (user_id, code, label, first_seen, last_seen, last_ip) VALUES (?,?,?,?,?,?)",
                             (u["id"], code, label or "", now_iso(), now_iso(), ip))
        else:
            self.con.execute("UPDATE devices SET last_seen=?, last_ip=?, label=CASE WHEN ?<>'' THEN ? ELSE label END WHERE id=?",
                             (now_iso(), ip, label or "", label or "", d["id"]))

    def _issue(self, u, device="", client="", ip=""):
        tok = secrets.token_urlsafe(32)
        self.con.execute("INSERT INTO tokens (th, user_id, created, last, device, client, ip) VALUES (?,?,?,?,?,?,?)",
                         (_th(tok), u["id"], now_iso(), now_iso(), device, client, ip))
        self.con.execute("UPDATE users SET last_seen=? WHERE id=?", (now_iso(), u["id"]))
        self.con.commit()
        r = {"token": tok, "user": self.public(u)}
        r.update(self.grant(u))
        return r

    def auth(self, token):
        if not token:
            raise CollabError("로그인이 필요합니다.", 401)
        with self.lock:
            r = self.one("SELECT u.*, t.created AS tc, t.th AS th FROM tokens t JOIN users u ON u.id=t.user_id WHERE t.th=?",
                         (_th(token),))
            if not r:
                raise CollabError("로그인이 만료되었습니다. 다시 로그인하세요.", 401)
            self._check_usable(r)
            try:
                if (datetime.now() - datetime.fromisoformat(r["tc"])).days > TOKEN_DAYS:
                    raise CollabError("로그인이 만료되었습니다. 다시 로그인하세요.", 401)
            except ValueError:
                pass
            self.con.execute("UPDATE users SET last_seen=? WHERE id=?", (now_iso(), r["id"]))
            self.con.execute("UPDATE tokens SET last=? WHERE th=?", (now_iso(), r["th"]))
            self.con.commit()
            return r

    def logout(self, token):
        with self.lock:
            th = _th(token or "")
            t = self.one("SELECT t.*, u.login AS login, u.id AS uid FROM tokens t JOIN users u ON u.id=t.user_id WHERE th=?", (th,))
            if t:
                self.con.execute("UPDATE usage SET ended=?, last=? WHERE token=? AND ended=''", (now_iso(), now_iso(), th))
                self.con.execute("INSERT INTO events (ts, user_id, login, kind, device, ip, client) VALUES (?,?,?,?,?,?,?)",
                                 (now_iso(), t["uid"], t["login"], "logout", t["device"], t["ip"], t["client"]))
            self.con.execute("DELETE FROM tokens WHERE th=?", (th,))
            self.con.commit()

    def change_password(self, me, old, new):
        with self.lock:
            if not hmac.compare_digest(me["hash"], _hash(old or "", bytes.fromhex(me["salt"]))):
                raise CollabError("현재 비밀번호가 맞지 않습니다.", 403)
            self._pw_rule(new)
            salt = secrets.token_bytes(16)
            self.con.execute("UPDATE users SET salt=?, hash=? WHERE id=?", (salt.hex(), _hash(new, salt), me["id"]))
            self._event("password", me, "본인 변경")
            self.con.commit()

    # ---------------------------------------------------------------- PC 프로그램: 살아 있음 · 모듈 사용
    def heartbeat(self, me, token, open_modules=None, closing=False):
        th = _th(token)
        with self.lock:
            self.con.execute("UPDATE tokens SET last=?, open=? WHERE th=?",
                             (now_iso(), json.dumps(list(open_modules or []), ensure_ascii=False), th))
            if closing:
                self.con.execute("UPDATE usage SET ended=?, last=? WHERE token=? AND ended=''", (now_iso(), now_iso(), th))
                self.con.execute("UPDATE tokens SET last=? WHERE th=?", (_ago(ONLINE_SEC + 1), th))
            else:
                self.con.execute("UPDATE usage SET last=? WHERE token=? AND ended=''", (now_iso(), th))
            self.con.commit()
        r = {"user": self.public(me), "server_time": now_iso()}
        r.update(self.grant(me))
        return r

    def usage(self, me, token, body):
        th = _th(token)
        with self.lock:
            if body.get("action") == "start":
                mod = str(body.get("module") or "")[:40]
                t = self.one("SELECT device FROM tokens WHERE th=?", (th,))
                cur = self.con.execute("INSERT INTO usage (user_id, token, module, started, last, device) VALUES (?,?,?,?,?,?)",
                                       (me["id"], th, mod, now_iso(), now_iso(), t["device"] if t else ""))
                self.con.commit()
                return {"id": cur.lastrowid}
            uid = int(body.get("id") or 0)
            self.con.execute("UPDATE usage SET ended=?, last=? WHERE id=? AND user_id=? AND ended=''",
                             (now_iso(), now_iso(), uid, me["id"]))
            self.con.commit()
            return {"ok": True}

    # ---------------------------------------------------------------- 휴대폰 앱 인원 관리 (예전 API 그대로)
    def users(self, me):
        self._admin(me)
        return [self.public(u) for u in self.q("SELECT * FROM users ORDER BY role='owner' DESC, role='admin' DESC, pending DESC, name")]

    def _admin(self, me):
        if not self.is_admin(me):
            raise CollabError("관리자만 할 수 있습니다.", 403)

    def _owner(self, me):
        if me["role"] != "owner":
            raise CollabError("최고관리자만 할 수 있습니다.", 403)

    def _can_manage(self, me, u):
        """최고관리자: 모두 (자기 자신 등급 낮추기 제외는 아래에서). 관리자: 일반 계정만."""
        if me["role"] == "owner":
            return
        if u["role"] != "member":
            raise CollabError("관리자·최고관리자 계정은 최고관리자만 바꿀 수 있습니다.", 403)

    def admin_user(self, me, body, ip=""):
        """add / update / approve / active / role / reset / delete / name"""
        self._admin(me)
        with self.lock:
            act = body.get("action")
            if act == "add":
                role = body.get("role") if body.get("role") in ROLE_RANK else "member"
                if role != "member":
                    self._owner(me)
                u = self._new_user(body.get("login"), body.get("password"), body.get("name"), role,
                                   company_id=body.get("company_id"), email=body.get("email"), phone=body.get("phone"),
                                   dept=body.get("dept"), modules=self._mods(body.get("modules")),
                                   expires=self._exp(body.get("expires")))
                self._event("admin", me, f"계정 추가 {u['login']} ({ROLE_NAME[role]})", ip=ip)
                self.con.commit()
                return self.public(u)
            u = self.one("SELECT * FROM users WHERE id=?", (int(body.get("id") or 0),))
            if not u:
                raise CollabError("없는 계정입니다.", 404)
            self._can_manage(me, u)
            owners = self.one("SELECT COUNT(*) AS n FROM users WHERE role='owner' AND active=1")["n"]
            last_owner = u["role"] == "owner" and owners <= 1
            what = ""
            if act == "approve":
                self.con.execute("UPDATE users SET pending=0, active=1 WHERE id=?", (u["id"],))
                what = "가입 승인"
            elif act == "active":
                on = 1 if body.get("value") else 0
                if not on and last_owner:
                    raise CollabError("마지막 최고관리자는 중지할 수 없습니다.")
                self.con.execute("UPDATE users SET active=? WHERE id=?", (on, u["id"]))
                if not on:      # 토큰은 남겨 둠 → PC 가 다음 신호 때 '사용이 중지된 계정' 문구를 받고 잠김
                    self.con.execute("UPDATE usage SET ended=? WHERE user_id=? AND ended=''", (now_iso(), u["id"]))
                what = "사용 재개" if on else "사용 중지"
            elif act == "role":
                self._owner(me)
                role = body.get("value") if body.get("value") in ROLE_RANK else "member"
                if last_owner and role != "owner":
                    raise CollabError("최고관리자가 한 명은 있어야 합니다. 다른 사람을 먼저 최고관리자로 지정하세요.")
                self.con.execute("UPDATE users SET role=? WHERE id=?", (role, u["id"]))
                what = f"등급 → {ROLE_NAME[role]}"
            elif act == "reset":
                pw = body.get("password") or ""
                self._pw_rule(pw)
                salt = secrets.token_bytes(16)
                self.con.execute("UPDATE users SET salt=?, hash=? WHERE id=?", (salt.hex(), _hash(pw, salt), u["id"]))
                self._kick(u["id"])
                what = "비밀번호 초기화"
            elif act == "name":
                if not (body.get("value") or "").strip():
                    raise CollabError("이름을 입력하세요.")
                self.con.execute("UPDATE users SET name=? WHERE id=?", (body["value"].strip(), u["id"]))
                what = "이름 변경"
            elif act == "update":
                f = {}
                for k in ("name", "email", "phone", "dept", "note"):
                    if k in body:
                        f[k] = (body.get(k) or "").strip()
                if "name" in f and not f["name"]:
                    raise CollabError("이름을 입력하세요.")
                if "expires" in body:
                    f["expires"] = self._exp(body.get("expires"))
                if "modules" in body:
                    f["modules"] = self._mods(body.get("modules"))
                if "max_devices" in body:
                    f["max_devices"] = max(0, int(body.get("max_devices") or 0))
                if "company_id" in body:
                    self._owner(me)
                    if not self.one("SELECT 1 FROM companies WHERE id=?", (int(body["company_id"]),)):
                        raise CollabError("없는 업체입니다.")
                    f["company_id"] = int(body["company_id"])
                if f:
                    self.con.execute(f"UPDATE users SET {', '.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), u["id"]))
                what = "정보 수정 (" + ", ".join(f) + ")"
            elif act == "delete":
                if u["role"] == "owner":
                    raise CollabError("최고관리자 계정은 지울 수 없습니다. 먼저 등급을 바꾸세요.")
                if u["id"] == me["id"]:
                    raise CollabError("자기 계정은 지울 수 없습니다.")
                self._kick(u["id"])
                self.con.execute("DELETE FROM devices WHERE user_id=?", (u["id"],))
                self.con.execute("DELETE FROM users WHERE id=?", (u["id"],))
                self._event("admin", me, f"계정 삭제 {u['login']} ({u['name']})", ip=ip)
                self.con.commit()
                return {"deleted": True, "id": u["id"]}
            else:
                raise CollabError("알 수 없는 작업")
            self._event("admin", me, f"{u['login']}: {what}", ip=ip)
            self.con.commit()
            return self.public(self.one("SELECT * FROM users WHERE id=?", (u["id"],)))

    def _kick(self, uid):
        """로그인 끊기 (중지·비번 초기화·삭제)"""
        self.con.execute("UPDATE usage SET ended=? WHERE user_id=? AND ended=''", (now_iso(), uid))
        self.con.execute("DELETE FROM tokens WHERE user_id=?", (uid,))

    @staticmethod
    def _exp(v):
        v = (v or "").strip()
        if not v:
            return ""
        try:
            return date.fromisoformat(v).isoformat()
        except ValueError:
            raise CollabError("사용 기간은 2027-12-31 처럼 입력하세요.")

    @staticmethod
    def _mods(v):
        if v is None or v == "*" or v == ["*"]:
            return "*"
        if isinstance(v, str):
            v = [m for m in v.split(",")]
        known = module_names()
        v = [str(m).strip() for m in v if str(m).strip()]
        bad = [m for m in v if known and m not in known]
        if bad:
            raise CollabError(f"없는 모듈: {', '.join(bad)}")
        return ",".join(v)

    def team_code(self, me, new=None):
        self._admin(me)
        with self.lock:
            if new is not None:
                new = re.sub(r"\s", "", new).upper()
                if len(new) < 4:
                    raise CollabError("팀 코드는 4자 이상")
                self.set_kv("team_code", new)
                self._event("admin", me, "팀 코드 변경")
                self.con.commit()
            return self.kv("team_code")

    # ---------------------------------------------------------------- 관리자 페이지
    def admin_overview(self, me):
        self._admin(me)
        online = {r["user_id"] for r in self.q("SELECT user_id FROM tokens WHERE last>=?", (_ago(ONLINE_SEC),))}
        ndev = {r["user_id"]: r["n"] for r in self.q("SELECT user_id, COUNT(*) AS n FROM devices WHERE blocked=0 GROUP BY user_id")}
        users = []
        for u in self.q("SELECT * FROM users ORDER BY pending DESC, role='owner' DESC, role='admin' DESC, name"):
            p = self.public(u)
            p.update(online=u["id"] in online, devices=ndev.get(u["id"], 0), expired=self._expired(u))
            users.append(p)
        return {"me": self.public(me), "users": users, "modules": module_names(), "roles": ROLE_NAME,
                "companies": [dict(r) for r in self.q("SELECT * FROM companies ORDER BY id")],
                "settings": {k: self.setting(k) for k in DEFAULTS} | {"team_code": self.kv("team_code")},
                "server": self.server_info()}

    def admin_online(self, me):
        self._admin(me)
        out = []
        for r in self.q("SELECT t.*, u.login, u.name, u.dept FROM tokens t JOIN users u ON u.id=t.user_id "
                        "WHERE t.last>=? ORDER BY t.last DESC", (_ago(ONLINE_SEC),)):
            try:
                op = json.loads(r["open"] or "[]")
            except ValueError:
                op = []
            dv = self.one("SELECT label FROM devices WHERE user_id=? AND code=?", (r["user_id"], r["device"])) if r["device"] else None
            out.append({"login": r["login"], "name": r["name"], "dept": r["dept"], "client": r["client"], "ip": r["ip"],
                        "device": r["device"], "device_label": dv["label"] if dv else "", "since": r["created"],
                        "last": r["last"], "open": op})
        return out

    def admin_events(self, me, limit=300, user="", kind=""):
        self._admin(me)
        sql, p = "SELECT * FROM events WHERE 1=1", []
        if user:
            sql += " AND login=?"
            p.append(user)
        if kind:
            sql += " AND kind=?"
            p.append(kind)
        sql += " ORDER BY id DESC LIMIT ?"
        p.append(max(1, min(int(limit or 300), 5000)))
        return [dict(r) for r in self.q(sql, p)]

    def admin_usage(self, me, days=30):
        self._admin(me)
        since = (datetime.now() - timedelta(days=int(days or 30))).isoformat(timespec="seconds")
        names = module_names()
        rows = self.q("SELECT g.*, u.login, u.name FROM usage g LEFT JOIN users u ON u.id=g.user_id "
                      "WHERE g.started>=? ORDER BY g.started DESC", (since,))
        tot, recent = {}, []
        for r in rows:
            sec = _secs(r["started"], r["ended"] or r["last"])
            k = (r["login"] or "?", r["module"])
            t = tot.setdefault(k, {"login": r["login"], "name": r["name"], "module": r["module"],
                                   "module_name": names.get(r["module"], r["module"]), "count": 0, "seconds": 0,
                                   "last": ""})
            t["count"] += 1
            t["seconds"] += sec
            t["last"] = max(t["last"], r["last"] or "")
            if len(recent) < 300:
                recent.append({"login": r["login"], "name": r["name"], "module": r["module"],
                               "module_name": names.get(r["module"], r["module"]), "started": r["started"],
                               "ended": r["ended"], "last": r["last"], "seconds": sec, "device": r["device"]})
        return {"days": int(days or 30), "totals": sorted(tot.values(), key=lambda t: -t["seconds"]), "recent": recent}

    def admin_devices(self, me):
        self._admin(me)
        return [dict(r) for r in self.q("SELECT d.*, u.login, u.name FROM devices d JOIN users u ON u.id=d.user_id "
                                         "ORDER BY u.name, d.last_seen DESC")]

    def admin_device(self, me, body, ip=""):
        self._admin(me)
        with self.lock:
            d = self.one("SELECT d.*, u.role FROM devices d JOIN users u ON u.id=d.user_id WHERE d.id=?", (int(body.get("id") or 0),))
            if not d:
                raise CollabError("없는 기기입니다.", 404)
            self._can_manage(me, {"role": d["role"]})
            act = body.get("action")
            if act in ("block", "unblock"):
                self.con.execute("UPDATE devices SET blocked=? WHERE id=?", (1 if act == "block" else 0, d["id"]))
                if act == "block":
                    for t in self.q("SELECT th FROM tokens WHERE user_id=? AND device=?", (d["user_id"], d["code"])):
                        self.con.execute("UPDATE usage SET ended=? WHERE token=? AND ended=''", (now_iso(), t["th"]))
                    self.con.execute("DELETE FROM tokens WHERE user_id=? AND device=?", (d["user_id"], d["code"]))
            elif act == "delete":           # 등록 해제 → 기기 수 한도에서 빠짐 (다시 로그인하면 새로 등록)
                self.con.execute("DELETE FROM devices WHERE id=?", (d["id"],))
            elif act == "label":
                self.con.execute("UPDATE devices SET label=? WHERE id=?", ((body.get("value") or "").strip()[:40], d["id"]))
            else:
                raise CollabError("알 수 없는 작업")
            self._event("admin", me, f"기기 {d['code']}: {act}", ip=ip)
            self.con.commit()
            return {"ok": True}

    def admin_settings(self, me, body, ip=""):
        self._owner(me)
        with self.lock:
            changed = []
            for k in DEFAULTS:
                if k in body:
                    v = str(body[k]).strip()
                    if k in ("grace_days", "max_devices", "admin_idle_min"):
                        if not v.isdigit():
                            raise CollabError("숫자로 입력하세요.")
                    if k == "signup_approval":
                        v = "1" if v in ("1", "true", "True") else "0"
                    self.set_kv(k, v)
                    changed.append(k)
            if "team_code" in body:
                self.team_code(me, body["team_code"])
            if "home_company" in body and (body["home_company"] or "").strip():
                self.con.execute("UPDATE companies SET name=? WHERE id=1", (body["home_company"].strip(),))
                self.set_kv("home_company", body["home_company"].strip())
                changed.append("home_company")
            self._event("admin", me, "설정 변경: " + ", ".join(changed), ip=ip)
            self.con.commit()
            return {k: self.setting(k) for k in DEFAULTS}

    def admin_company(self, me, body, ip=""):
        self._owner(me)
        with self.lock:
            name = (body.get("name") or "").strip()
            if not name:
                raise CollabError("업체 이름을 입력하세요.")
            if body.get("action") == "rename":
                self.con.execute("UPDATE companies SET name=?, note=? WHERE id=?",
                                 (name, (body.get("note") or "").strip(), int(body.get("id") or 0)))
            else:
                self.con.execute("INSERT INTO companies (name, note, created) VALUES (?,?,?)",
                                 (name, (body.get("note") or "").strip(), now_iso()))
            self._event("admin", me, f"업체 {body.get('action') or 'add'}: {name}", ip=ip)
            self.con.commit()
            return [dict(r) for r in self.q("SELECT * FROM companies ORDER BY id")]

    def admin_export(self, me, what="events", days=30):
        """엑셀로 열리는 CSV (UTF-8 BOM)"""
        self._admin(me)
        buf = io.StringIO()
        w = csv.writer(buf)
        if what == "usage":
            u = self.admin_usage(me, days)
            w.writerow(["아이디", "이름", "모듈", "시작", "끝", "사용(분)", "기기"])
            for r in u["recent"]:
                w.writerow([r["login"], r["name"], r["module_name"], r["started"], r["ended"] or r["last"],
                            round(r["seconds"] / 60, 1), r["device"]])
        else:
            w.writerow(["시각", "아이디", "종류", "내용", "기기", "IP", "프로그램"])
            for r in self.admin_events(me, 5000):
                w.writerow([r["ts"], r["login"], r["kind"], r["detail"], r["device"], r["ip"], r["client"]])
        return ("﻿" + buf.getvalue()).encode("utf-8")
