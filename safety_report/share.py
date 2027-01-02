# -*- coding: utf-8 -*-
"""같은 보고서를 여러 명이 함께 만들 때 공유 폴더에 두는 것.   Book 이 이어받음

<report/건물>/<장>/lock.json     누가 수정 중인가 {"id", "who", "pc", "at", "beat"}.   beat = 살아 있다는 소식(1분마다)
             /<장>/asks.json     다른 장에서 바뀌어 이 장에도 반영할 것 [{"id", "src", "who", "at", "now", "want", "why", "fix"}]
             /people/….json      작업자 {"id", "name", "state": "in" | "asked", "by", "at"}
             /talk/….json        메모로 남긴 알림 {"id", "k", "from", "to", "text", "at", "done"}
<report>/_news/<사람>/….json      그 사람이 아직 안 본 알림 {"id", "kind": "ask" 요청 | "talk" 메모 | "lock" 대신 수정 | "edit" 누가 고쳐 보냄, "uid", "task", "building", "k", "who", "text", "at", "ref"}
사람 = 로그인한 계정의 번호.  번호를 모르고 이름만 적어 부른 사람은 "n:이름"
한 파일을 두 PC 가 같은 때에 고치지 않게 mutex() 안에서 읽고 씀
"""
import contextlib
import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime

ON, OLD = 180, 1800                                                # 소식이 이만큼(초) 없으면 꺼진 것 · 다른 사람이 이어받을 수 있음
PC = os.path.join(os.path.expanduser("~"), ".strcad", "pc_id")


class BookError(Exception):
    """화면에 그대로 보여 줄 글"""


class Clash(BookError):
    """내가 고치는 동안 다른 사람이 먼저 보냄"""


class Busy(BookError):
    """다른 사람이 수정 중"""


def read(path, d):
    for i in range(3):                                             # 공유 폴더에서 다른 PC 가 바꾸는 순간을 넘김
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return d
        except (OSError, ValueError) as e:
            if i == 2:
                raise BookError(f"자료를 읽지 못했습니다. 잠시 뒤 다시 해 주세요. ({os.path.basename(os.path.dirname(path))}: {e})") from e
            time.sleep(.15)


def write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    for i in range(5):
        try:
            return os.replace(tmp, path)
        except PermissionError:                                    # 윈도우: 다른 PC 가 읽는 중
            if i == 4:
                os.remove(tmp)
                raise
            time.sleep(.2)


@contextlib.contextmanager
def mutex(path, wait=10):
    """공유 폴더의 그 파일을 한 번에 한 PC 만.   쓰던 PC 가 꺼져 남은 것은 기다려도 그대로면 치움"""
    f = path + ".busy"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t, was = time.monotonic(), None
    while True:
        try:
            os.close(os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError) as e:
            try:
                now = os.stat(f).st_mtime_ns
            except OSError:
                now = None
            if now != was:
                t, was = time.monotonic(), now
            if time.monotonic() - t > wait:
                if was is None:
                    raise BookError(f"공유 폴더에 쓰지 못했습니다. ({e})") from None
                with contextlib.suppress(OSError):
                    os.remove(f)
            time.sleep(.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(f)


def pc_id():
    try:
        with open(PC, encoding="utf-8") as f:
            s = f.read().strip()
        if s:
            return s
    except OSError:
        pass
    s = secrets.token_hex(8)
    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(PC), exist_ok=True)
        with open(PC, "w", encoding="utf-8") as f:
            f.write(s)
    return s


def _key(pid):
    return hashlib.sha1(pid.encode("utf-8")).hexdigest()[:20]


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _new():
    return f"{int(time.time() * 1000):013d}-{secrets.token_hex(4)}"


def _all(d):
    """폴더 안의 json 을 이름 차례로"""
    try:
        L = sorted(x for x in os.listdir(d) if x.endswith(".json"))
    except OSError:
        return []
    out = []
    for x in L:
        with contextlib.suppress(BookError):
            v = read(os.path.join(d, x), None)
            if isinstance(v, dict):
                out.append(v)
    return out


def me(name):
    """지금 로그인한 사람 → {"id", "name"}"""
    try:
        import accounts
        u = accounts.uid()
    except Exception:  # noqa: BLE001      # 계정 부품 없이 연 때
        u = ""
    return {"id": u or "n:" + name, "name": name}


def _boxes(folder, who):
    return [os.path.join(folder, "report", "_news", _key(x)) for x in dict.fromkeys((who["id"], "n:" + who["name"]))]


def news(folder, who):
    """그 사람의 안 본 알림 (새것부터).   BDOI 메인(bdoi_main.py)도 부름"""
    return sorted((x for d in _boxes(folder, who) for x in _all(d)), key=lambda x: x.get("id", ""), reverse=True)


def seen(folder, who, i):
    if re.fullmatch(r"[0-9a-f-]{10,40}", str(i)):
        for d in _boxes(folder, who):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(d, f"{i}.json"))


SHOWN = set()                                                      # 보고서 창이 이미 띄운 알림 (같은 프로그램의 BDOI 메인이 또 띄우지 않게)


class Share:
    """Book 에 더하는 것.   self.dir · self.folder · self.uid · self.me · self.pc · self.held"""

    # ---------------------------------------------- 누가 수정 중인가
    def _lock(self, k):
        return read(self._p(k, "lock.json"), None) or None

    def _mine(self, d):
        return bool(d) and d.get("id") == self.me["id"] and d.get("pc") == self.pc

    def lock(self, k):
        """화면에 보일 것 → None 또는 {"me", "who", "at", "on" 지금 켜 둠, "old" 오래 소식이 없음}"""
        d = self._lock(k)
        if not d:
            return None
        age = time.time() - float(d.get("beat") or 0)
        return {"me": self._mine(d), "who": d.get("who", ""), "at": d.get("at", ""), "on": age < ON, "old": age > OLD, "same": d.get("id") == self.me["id"]}

    def guard(self, k):
        """다른 사람이 수정 중이면 Busy"""
        d = self.lock(k)
        if d and not d["me"]:
            raise Busy(f"{'다른 PC에서 ' if d['same'] else ''}{d['who']} 님이 {d['at'][5:]}부터 수정 중입니다. 끝난 뒤에 고칠 수 있습니다")

    def hold(self, k, force=False):
        """수정 시작.   force = 오래 소식이 없는 사람 대신"""
        with mutex(self._p(k, "lock.json")):
            d = self._lock(k)
            if d and not self._mine(d):
                x = self.lock(k)
                if not (force and x["old"]):
                    self.guard(k)
                self.tell({"id": d["id"], "name": d["who"]}, "lock", k, f"{self.who} 님이 대신 수정을 시작했습니다. 보내지 않은 내용은 그 PC에 그대로 있습니다")
                d = None
            write(self._p(k, "lock.json"), {"id": self.me["id"], "who": self.who, "pc": self.pc, "at": d["at"] if d else _now(), "beat": time.time()})
        self.held.add(k)

    def free(self, k):
        """수정 끝"""
        self.held.discard(k)
        if self._mine(self._lock(k)):
            with mutex(self._p(k, "lock.json")):
                if self._mine(self._lock(k)):
                    with contextlib.suppress(OSError):
                        os.remove(self._p(k, "lock.json"))

    def beat(self):
        """살아 있다는 소식.  → 그 사이 다른 사람이 이어받은 장들"""
        lost = []
        for k in list(self.held):
            with mutex(self._p(k, "lock.json")):
                d = self._lock(k)
                if self._mine(d):
                    write(self._p(k, "lock.json"), dict(d, beat=time.time()))
                else:
                    self.held.discard(k)
                    lost.append(k)
        return lost

    # ---------------------------------------------- 다른 장에서 바뀌어 반영할 것
    def asks(self, k):
        return read(self._p(k, "asks.json"), [])

    def ask(self, k, L, src=""):
        """반영할 것을 그 장에 남김 (같은 것이 이미 있으면 한 번만)"""
        with mutex(self._p(k, "asks.json")):
            have = self.asks(k)
            old = [(x["fix"], x["now"] if not x["fix"] else "") for x in have]
            new = [dict(x, id=_new(), src=src, who=self.who, at=_now()) for x in L if (x["fix"], x["now"] if not x["fix"] else "") not in old]
            if new:
                write(self._p(k, "asks.json"), (have + new)[-200:])
        return len(new)

    def asked(self, k, fn):
        """fn(목록) → 새 목록"""
        if os.path.exists(self._p(k, "asks.json")):
            with mutex(self._p(k, "asks.json")):
                a = self.asks(k)
                b = fn(a)
                if a != b:
                    write(self._p(k, "asks.json"), b)

    def met(self, k, d=None):
        """처음 열 때 견준 기록 {"sig": {장: 판}, "v": k 의 판, "no": [그 판에서 안 하기로 한 것]} (meet.py)"""
        p = self._p(k, "met.json")
        if d is None:
            return read(p, {})
        write(p, d)

    # ---------------------------------------------- 작업자
    def _who(self, pid):
        return os.path.join(self.dir, "people", _key(pid) + ".json")

    def people(self):
        return sorted(_all(os.path.join(self.dir, "people")), key=lambda x: (x.get("state") != "in", x.get("t", 0)))

    def join(self):
        write(self._who(self.me["id"]), {**self.me, "state": "in", "by": "", "at": _now(), "t": time.time()})
        if self.me["id"] != "n:" + self.me["name"]:                # 이름으로 부른 것도 함께 끝냄
            with contextlib.suppress(OSError):
                os.remove(self._who("n:" + self.me["name"]))
        self._invited()

    def leave(self):
        for p in {self.me["id"], "n:" + self.me["name"]}:
            with contextlib.suppress(OSError):
                os.remove(self._who(p))
        self._invited()

    def _invited(self):
        """이 보고서에 부른 알림을 치움"""
        for x in news(self.folder, self.me):
            if x.get("kind") == "ask" and x.get("uid") == self.uid:
                seen(self.folder, self.me, x["id"])

    def invite(self, pid, name):
        name, pid = str(name or "").strip()[:40], str(pid or "").strip()[:80]
        if not name:
            raise BookError("부를 사람을 골라 주세요")
        p = {"id": pid or "n:" + name, "name": name}
        if any(x["state"] == "in" and (x["id"] == p["id"] or not pid and x["name"] == name) for x in self.people()):
            raise BookError(f"{name} 님은 이미 참여하고 있습니다")
        write(self._who(p["id"]), {**p, "state": "asked", "by": self.who, "at": _now(), "t": time.time()})
        self.tell(p, "ask", "", "보고서를 함께 만들자고 요청했습니다")

    def uninvite(self, pid):
        if any(x["id"] == pid and x["state"] == "asked" for x in self.people()):
            os.remove(self._who(pid))

    # ---------------------------------------------- 메모로 알리기
    def talks(self):
        return _all(os.path.join(self.dir, "talk"))

    def talk(self, k, to, text):
        text = str(text or "").strip()[:1000]
        if not text:
            raise BookError("알릴 내용을 적어 주세요")
        p = next((x for x in self.people() if x["id"] == to), None)
        if not p:
            raise BookError("알릴 사람을 골라 주세요")
        i = _new()
        write(os.path.join(self.dir, "talk", i + ".json"), {"id": i, "k": k, "from": self.me, "to": {"id": p["id"], "name": p["name"]}, "text": text, "at": _now(), "done": ""})
        self.tell(p, "talk", k, text, i)

    def done(self, i):
        """받은 사람이 확인함"""
        x = next((x for x in self.talks() if x["id"] == i), None)
        if x and not x["done"] and self._to_me(x["to"]):
            write(os.path.join(self.dir, "talk", i + ".json"), dict(x, done=_now()))
        for n in news(self.folder, self.me):
            if n.get("ref") == i:
                seen(self.folder, self.me, n["id"])

    def _to_me(self, p):
        return p["id"] in (self.me["id"], "n:" + self.me["name"])

    def changed(self, k, text, ref=""):
        """참여한 다른 사람들에게: 누가 무엇을 고쳐 보냈는가.   아직 안 본 같은 장의 알림은 새것으로 바꿈 (ref = "put" 은 넣은 파일의 이름을 이어 적음)"""
        for p in self.people():
            if p.get("state") != "in" or self._to_me(p):
                continue
            s = text
            for x in news(self.folder, p):
                if x.get("kind") == "edit" and x.get("uid") == self.uid and x.get("who") == self.who and x.get("k") == k and x.get("ref") == ref:
                    if ref == "put" and text not in x["text"]:
                        s = f"{x['text']}, {text}"[:300]
                    seen(self.folder, p, x["id"])
            self.tell(p, "edit", k, s, ref)

    def saw(self, i):
        """알림을 봤음 (메모로 온 것은 확인함으로)"""
        x = next((x for x in news(self.folder, self.me) if x["id"] == i), None)
        if x and x["kind"] == "talk":
            self.done(x["ref"])
        seen(self.folder, self.me, i)

    def tell(self, to, kind, k, text, ref=""):
        """그 사람의 알림함에 넣음"""
        i = _new()
        write(os.path.join(self.folder, "report", "_news", _key(to["id"]), i + ".json"),
              {"id": i, "kind": kind, "uid": self.uid, "task": self.task, "building": self.building, "k": k, "part": self.parts.label(k) if k else "", "who": self.who, "text": text, "at": _now(), "ref": ref})
