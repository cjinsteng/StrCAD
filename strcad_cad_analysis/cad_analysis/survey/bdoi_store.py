"""BDOI Manager 데이터 — 과업(Task) · 프로젝트(건물) · 작업자별 현장조사 진행 (SQLite).

· 과업 = 계약 단위 (정기안전점검·정밀안전진단 …), 준공 마감일
· 프로젝트 = 과업 안의 건물·시설 (청사, 경비실 …) — CAD Analysis 도면은 프로젝트 이름(cad_project)으로 묶임
· 진행 = 작업자마다 외관조사·하중조사·재료시험 각각 상태(작업전·진행중·완료·해당없음) + 진행률(%)
  메인 화면에서는 작업자 평균 (해당없음인 작업자는 빼고, 작업전·진행중·완료만 평균)

· 상태 = 작업전 · 진행중 · 완료 · 중지 — 비워 두면 진행률에 따라 자동 (task_state)
· 어플과 공유 = task_share.py (uid = 어플과 같은 번호, extra = 어플에만 있는 칸, acts = 어플 조사 요약)
  지운 과업 · 프로젝트는 줄을 없애지 않고 deleted=1 로 둠 (어플에도 지움을 알리려고)

데이터 폴더(기본 ~/.strcad/bdoi)를 공유 폴더로 바꾸면 여러 사람이 같은 과업 현황을 봄.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from datetime import date, datetime

CATS = ("외관조사", "하중조사", "재료시험")
STATES = ("작업전", "진행중", "완료", "해당없음")
TASK_STATES = ("작업전", "진행중", "완료", "중지")
TASK_ORDER = ("진행중", "작업전", "중지", "완료")         # 전체 보기에서 놓는 차례
STATE_COL = {"중지": "#64748b", "완료": "#16a34a", "진행중": "#f59e0b", "작업전": "#dc2626", "해당없음": "#9ca3af"}
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), ".strcad", "bdoi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, due TEXT DEFAULT '',
    created TEXT, updated TEXT, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL, name TEXT NOT NULL,
    cad_project TEXT, members TEXT DEFAULT '', created TEXT, updated TEXT, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS progress (project_id INTEGER, worker TEXT, cat TEXT, status TEXT DEFAULT '작업전',
    pct INTEGER DEFAULT 0, updated TEXT, PRIMARY KEY (project_id, worker, cat));
CREATE TABLE IF NOT EXISTS acts (id TEXT PRIMARY KEY, uid TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS share_state (acct TEXT PRIMARY KEY, rev INTEGER DEFAULT 0, at TEXT);
CREATE TABLE IF NOT EXISTS share_acct (acct TEXT PRIMARY KEY, space TEXT, org TEXT, wait INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS share_left (acct TEXT, space TEXT, PRIMARY KEY (acct, space));
CREATE TABLE IF NOT EXISTS share_see (acct TEXT PRIMARY KEY, space TEXT, tag TEXT, ids TEXT);
CREATE TABLE IF NOT EXISTS share_items (acct TEXT, id TEXT, rev INTEGER, h TEXT, PRIMARY KEY (acct, id));
"""
# 나중에 더한 칸 (예전 bdoi.db 에도 더함)
ADDED = {"tasks": (("uid", "TEXT"), ("start", "TEXT DEFAULT ''"), ("state", "TEXT DEFAULT ''"), ("extra", "TEXT DEFAULT '{}'"),
                   ("pre", "INTEGER DEFAULT 0"), ("deleted", "INTEGER DEFAULT 0"), ("space", "TEXT DEFAULT ''")),      # space: 회사 과업함 (빈 칸 = 회사에 올린 적 없음)
         "projects": (("uid", "TEXT"), ("extra", "TEXT DEFAULT '{}'"), ("deleted", "INTEGER DEFAULT 0"), ("worked", "TEXT DEFAULT ''"))}


def new_uid(kind):
    """PC 에서 만든 것: 과업 t… · 프로젝트 c… (어플에서 만든 것은 p… · b…)"""
    return kind + uuid.uuid4().hex[:12]


def norm_date(txt):
    """'2026.12.31' · '20261231' · '2026-12-31' → '2026-12-31'. 날짜가 아니면 ''"""
    m = re.fullmatch(r"\s*(\d{4})\s*[-./년]?\s*(\d{1,2})\s*[-./월]?\s*(\d{1,2})\s*[.일]?\s*", str(txt or ""))
    try:
        return date(*map(int, m.groups())).isoformat() if m else ""
    except ValueError:
        return ""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, folder=None):
        self.folder = folder or DEFAULT_DIR
        self.acct = ""                               # 로그인한 계정 → 그 계정의 회사 과업만 보임 (_see)
        os.makedirs(self.folder, exist_ok=True)
        self.path = os.path.join(self.folder, "bdoi.db")
        with self._con() as c:
            c.executescript(SCHEMA)
            self._upgrade(c)

    @staticmethod
    def _upgrade(c):
        c.execute("BEGIN IMMEDIATE")                 # 공유 폴더를 여러 PC 가 같이 열어도 한 번만
        for tb, cols in ADDED.items():
            have = {r[1] for r in c.execute(f"PRAGMA table_info({tb})")}
            for col, typ in cols:
                if col not in have:
                    c.execute(f"ALTER TABLE {tb} ADD COLUMN {col} {typ}")
            if tb == "tasks" and "pre" not in have:
                c.execute("UPDATE tasks SET pre=1")                                  # 공유 전부터 있던 과업
            if tb == "projects" and "worked" not in have:                            # 진행을 넣었거나 도면을 저장한 적이 있으면 그 날
                c.execute("UPDATE projects SET worked=COALESCE(updated,'') WHERE updated<>created "
                          "OR id IN (SELECT project_id FROM progress WHERE status<>'작업전')")
        for tb, k in (("tasks", "t"), ("projects", "c")):
            for r in c.execute(f"SELECT id FROM {tb} WHERE uid IS NULL OR uid=''").fetchall():
                c.execute(f"UPDATE {tb} SET uid=? WHERE id=?", (new_uid(k), r[0]))

    def _con(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        return con

    # ------------------------------------------------------------------ 회사
    def company(self):
        """→ {"space": 과업함, "org": 회사 이름(회사와 공유 중일 때), "wait": 회사 확인 대기}"""
        with self._con() as c:
            r = c.execute("SELECT * FROM share_acct WHERE acct=?", (self.acct,)).fetchone()
        return dict(r) if r else {"space": "", "org": "", "wait": 0}

    def _see(self, hidden=False):
        """보이는 과업 조건 — 회사와 공유 중이면 그 회사 것 + 아직 안 올린 것, 아니면 떠난 회사 것만 빼고.
        직원 · 팀장은 그 가운데 서버가 정해 준 과업만 (share_see, task_share.see). hidden=True 면 가려진 것까지"""
        sp = self.company()["space"] or ""
        if sp.startswith("c:"):
            with self._con() as c:
                r = None if hidden else c.execute("SELECT ids FROM share_see WHERE acct=? AND space=?", (self.acct, sp)).fetchone()
            if r:
                return "deleted=0 AND (space='' OR (space=? AND uid IN (SELECT value FROM json_each(?))))", (sp, r["ids"])
            return "deleted=0 AND space IN ('', ?)", (sp,)
        return "deleted=0 AND space NOT IN (SELECT space FROM share_left WHERE acct=?)", (self.acct,)

    # ------------------------------------------------------------------ 과업
    def tasks(self, hidden=False):
        w, a = self._see(hidden)
        with self._con() as c:
            return [dict(r) for r in c.execute(f"SELECT * FROM tasks WHERE {w} ORDER BY id", a)]

    def add_task(self, name, due="", start=""):
        t = now()
        with self._con() as c:
            cur = c.execute("INSERT INTO tasks (name, due, start, created, updated, uid) VALUES (?,?,?,?,?,?)",
                            (name, due, start, t, t, new_uid("t")))
            return cur.lastrowid

    def update_task(self, tid, **kw):
        if not kw:
            return
        kw["updated"] = now()
        with self._con() as c:
            c.execute(f"UPDATE tasks SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), tid))

    def delete_task(self, tid):
        with self._con() as c:
            t = now()
            c.execute("UPDATE projects SET deleted=1, updated=? WHERE task_id=? AND deleted=0", (t, tid))
            c.execute("UPDATE tasks SET deleted=1, updated=? WHERE id=?", (t, tid))

    # ------------------------------------------------------------------ 프로젝트
    def projects(self, tid=None, hidden=False):
        with self._con() as c:
            if tid is None:
                w, a = self._see(hidden)
                rows = c.execute(f"SELECT * FROM projects WHERE deleted=0 AND task_id IN (SELECT id FROM tasks WHERE {w}) ORDER BY task_id, sort, id", a)
            else:
                rows = c.execute("SELECT * FROM projects WHERE task_id=? AND deleted=0 ORDER BY sort, id", (tid,))
            return [dict(r) for r in rows]

    def project(self, pid):
        with self._con() as c:
            r = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            return dict(r) if r else None

    def add_project(self, tid, name, members=""):
        t = now()
        task = next((x for x in self.tasks() if x["id"] == tid), {"name": ""})
        with self._con() as c:
            n = c.execute("SELECT COALESCE(MAX(sort),-1)+1 FROM projects WHERE task_id=? AND deleted=0", (tid,)).fetchone()[0]
            cur = c.execute("INSERT INTO projects (task_id, name, cad_project, members, created, updated, uid, sort) VALUES (?,?,?,?,?,?,?,?)",
                            (tid, name, self.cad_name(c, task["name"], name), members, t, t, new_uid("c"), n))
            c.execute("UPDATE tasks SET updated=? WHERE id=?", (t, tid))
            return cur.lastrowid

    @staticmethod
    def cad_name(c, task, name):
        """CAD Analysis 도면을 묶는 이름 — 이미 다른 프로젝트가 쓰면 (2), (3) … (도면이 섞이지 않게)"""
        base = f"[{task}] {name}"
        used = {r[0] for r in c.execute("SELECT cad_project FROM projects")}
        k, v = 1, base
        while v in used:
            k += 1
            v = f"{base} ({k})"
        return v

    def update_project(self, pid, **kw):
        kw["updated"] = now()
        with self._con() as c:
            c.execute(f"UPDATE projects SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), pid))

    def delete_project(self, pid):
        with self._con() as c:
            c.execute("UPDATE projects SET deleted=1, updated=? WHERE id=?", (now(), pid))

    def touch(self, pid):
        t = now()
        with self._con() as c:
            c.execute("UPDATE projects SET updated=?, worked=? WHERE id=?", (t, t, pid))
            c.execute("UPDATE tasks SET updated=? WHERE id=(SELECT task_id FROM projects WHERE id=?)", (t, pid))

    # ------------------------------------------------------------------ 진행 (작업자별)
    def progress(self, pid=None):
        with self._con() as c:
            if pid is None:
                rows = c.execute("SELECT * FROM progress")
            else:
                rows = c.execute("SELECT * FROM progress WHERE project_id=?", (pid,))
            return [dict(r) for r in rows]

    def my_progress(self, pid, worker):
        """→ {cat: (status, pct)}"""
        out = {c: ("작업전", 0) for c in CATS}
        for r in self.progress(pid):
            if r["worker"] == worker and r["cat"] in out:
                out[r["cat"]] = (r["status"], int(r["pct"] or 0))
        return out

    def set_progress(self, pid, worker, cat, status, pct):
        t = now()
        if status == "완료":
            pct = 100
        with self._con() as c:
            c.execute("INSERT OR REPLACE INTO progress VALUES (?,?,?,?,?,?)", (pid, worker, cat, status, int(pct), t))
            c.execute("UPDATE projects SET updated=?, worked=? WHERE id=?", (t, t, pid))
            c.execute("UPDATE tasks SET updated=? WHERE id=(SELECT task_id FROM projects WHERE id=?)", (t, pid))


    # ------------------------------------------------------------------ 어플 조사 요약
    def acts(self):
        """→ {프로젝트 uid: [{"n": 검측점, "last": {who, at, text}, "who": [...]}]} — 기기마다 하나"""
        out = {}
        with self._con() as c:
            for r in c.execute("SELECT uid, data FROM acts"):
                try:
                    d = json.loads(r["data"])
                except ValueError:
                    continue
                if isinstance(d, dict):
                    out.setdefault(r["uid"], []).append(d)
        return out


# ---------------------------------------------------------------------- 집계
def _int(v):
    try:
        return int(float(v or 0))
    except (TypeError, ValueError):
        return 0


def cat_summary(rows):
    """한 프로젝트·한 분야의 작업자별 진행 → (상태, 평균%, [작업자])  — 해당없음 작업자는 평균에서 뺌"""
    act = [r for r in rows if r["status"] != "해당없음"]
    workers = [r["worker"] for r in rows]
    if not rows:
        return "작업전", 0, []
    if not act:
        return "해당없음", 0, workers
    pct = round(sum(100 if r["status"] == "완료" else int(r["pct"] or 0) for r in act) / len(act))
    sts = {r["status"] for r in act}
    st = "완료" if sts == {"완료"} else ("작업전" if sts == {"작업전"} else "진행중")
    return st, pct, workers


def project_summary(p, prog, acts=None):
    """→ {"cats": {cat: (st, pct)}, "workers": [...], "done": bool, "pct": int | None, "state": str, "n": int, "updated": str, "worked": str}

    진행률 = PC 에서 작업자가 넣은 값. 없으면 어플 검측점 / 계획 검측점 (계획이 없으면 pct = None — 몇 % 인지 모름)
    어플 mobile/js/taskshare.js 의 bProg 와 같은 규칙
    """
    mine = [r for r in prog if r["project_id"] == p["id"]]
    ax = (acts or {}).get(p.get("uid")) or []
    try:
        extra = json.loads(p.get("extra") or "{}")
    except ValueError:
        extra = {}
    cats = {}
    for c in CATS:
        st, pct, _w = cat_summary([r for r in mine if r["cat"] == c])
        cats[c] = (st, pct)
    workers = []
    for nm in ([x.strip() for x in (p.get("members") or "").split(",") if x.strip()] + [r["worker"] for r in mine]
               + [w for a in ax for w in a.get("who") or []]):
        if nm and nm not in workers:
            workers.append(nm)
    act = [v for v in cats.values() if v[0] != "해당없음"]
    n = max([_int(a.get("n")) for a in ax] or [0])
    done = bool(act) and all(v[0] == "완료" for v in act)
    pct = round(sum(v[1] for v in act) / len(act)) if act else 0
    state = "완료" if done else "진행중"
    if extra.get("done"):
        done, pct, state = True, 100, "완료"
    elif not any(r["status"] not in ("작업전", "해당없음") for r in mine):       # PC 에 넣은 진행이 없음 → 어플 검측점으로
        target = _int(extra.get("target"))
        state = "진행중" if n else "작업전"
        pct = 0 if not n else min(99, round(n / target * 100)) if target > 0 else None
    upd = max([p.get("updated") or ""] + [r.get("updated") or "" for r in mine])
    last = [str((a.get("last") or {}).get("at") or "").replace("T", " ")[:19] for a in ax]
    worked = max([p.get("worked") or ""] + [r.get("updated") or "" for r in mine if r["status"] != "작업전"] + last)
    return {"cats": cats, "workers": workers, "done": done, "pct": pct, "state": state, "n": n, "updated": max([upd] + last), "worked": worked}


def task_state(t, sums):
    """과업 상태 — 정해 둔 것이 있으면 그것, 없으면 프로젝트 진행에 따라"""
    if t.get("state") in TASK_STATES:
        return t["state"]
    sts = [s["state"] for s in sums]
    if sts and all(x == "완료" for x in sts):
        return "완료"
    return "진행중" if any(x != "작업전" for x in sts) else "작업전"


def task_pct(t, sums):
    """과업 진행률(프로젝트 평균). 완료 = 100, 모두 모르면 None"""
    if task_state(t, sums) == "완료":
        return 100
    ps = [s["pct"] for s in sums]
    if ps and all(x is None for x in ps):
        return None
    return round(sum(x or 0 for x in ps) / len(ps)) if ps else 0


def task_members(t):
    try:
        m = json.loads(t.get("extra") or "{}").get("members")
    except (ValueError, AttributeError):
        m = None
    return [str(x) for x in m if x] if isinstance(m, list) else []


def days_left(due, today=None):
    """→ (글, 남은 날수 | None)"""
    d = norm_date(due)
    if not d:
        return "", None
    n = (date.fromisoformat(d) - (today or date.today())).days
    return (f"{n}일 남음" if n > 0 else "오늘 마감" if n == 0 else f"{-n}일 지남"), n


def group_status(states):
    states = [s for s in states if s != "해당없음"]
    if not states:
        return "작업전"
    s = set(states)
    return "완료" if s == {"완료"} else ("작업전" if s == {"작업전"} else "진행중")


def workers_text(ws, n=2):
    ws = list(ws)
    if len(ws) <= n:
        return ", ".join(ws)
    return ", ".join(ws[:n]) + f" 외 {len(ws) - n}명"
