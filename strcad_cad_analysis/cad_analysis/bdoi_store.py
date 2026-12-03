"""BDOI Manager 데이터 — 과업(Task) · 프로젝트(건물) · 작업자별 현장조사 진행 (SQLite).

· 과업 = 계약 단위 (정기안전점검·정밀안전진단 …), 준공 마감일
· 프로젝트 = 과업 안의 건물·시설 (청사, 경비실 …) — CAD Analysis 도면은 프로젝트 이름(cad_project)으로 묶임
· 진행 = 작업자마다 외관조사·하중조사·재료시험 각각 상태(작업전·진행중·완료·해당없음) + 진행률(%)
  메인 화면에서는 작업자 평균 (해당없음인 작업자는 빼고, 작업전·진행중·완료만 평균)

데이터 폴더(기본 ~/.strcad/bdoi)를 공유 폴더로 바꾸면 여러 사람이 같은 과업 현황을 봄.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime

CATS = ("외관조사", "하중조사", "재료시험")
STATES = ("작업전", "진행중", "완료", "해당없음")
STATE_COL = {"완료": "#16a34a", "진행중": "#f59e0b", "작업전": "#dc2626", "해당없음": "#9ca3af"}
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), ".strcad", "bdoi")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, due TEXT DEFAULT '',
    created TEXT, updated TEXT, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL, name TEXT NOT NULL,
    cad_project TEXT, members TEXT DEFAULT '', created TEXT, updated TEXT, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS progress (project_id INTEGER, worker TEXT, cat TEXT, status TEXT DEFAULT '작업전',
    pct INTEGER DEFAULT 0, updated TEXT, PRIMARY KEY (project_id, worker, cat));
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, folder=None):
        self.folder = folder or DEFAULT_DIR
        os.makedirs(self.folder, exist_ok=True)
        self.path = os.path.join(self.folder, "bdoi.db")
        with self._con() as c:
            c.executescript(SCHEMA)

    def _con(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        return con

    # ------------------------------------------------------------------ 과업
    def tasks(self):
        with self._con() as c:
            return [dict(r) for r in c.execute("SELECT * FROM tasks ORDER BY id")]

    def add_task(self, name, due=""):
        t = now()
        with self._con() as c:
            cur = c.execute("INSERT INTO tasks (name, due, created, updated) VALUES (?,?,?,?)", (name, due, t, t))
            return cur.lastrowid

    def update_task(self, tid, **kw):
        if not kw:
            return
        kw["updated"] = now()
        with self._con() as c:
            c.execute(f"UPDATE tasks SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), tid))

    def delete_task(self, tid):
        with self._con() as c:
            pids = [r[0] for r in c.execute("SELECT id FROM projects WHERE task_id=?", (tid,))]
            for pid in pids:
                c.execute("DELETE FROM progress WHERE project_id=?", (pid,))
            c.execute("DELETE FROM projects WHERE task_id=?", (tid,))
            c.execute("DELETE FROM tasks WHERE id=?", (tid,))

    # ------------------------------------------------------------------ 프로젝트
    def projects(self, tid=None):
        with self._con() as c:
            if tid is None:
                rows = c.execute("SELECT * FROM projects ORDER BY task_id, sort, id")
            else:
                rows = c.execute("SELECT * FROM projects WHERE task_id=? ORDER BY sort, id", (tid,))
            return [dict(r) for r in rows]

    def project(self, pid):
        with self._con() as c:
            r = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            return dict(r) if r else None

    def add_project(self, tid, name, members=""):
        t = now()
        task = next((x for x in self.tasks() if x["id"] == tid), {"name": ""})
        with self._con() as c:
            cur = c.execute("INSERT INTO projects (task_id, name, cad_project, members, created, updated) VALUES (?,?,?,?,?,?)",
                            (tid, name, f"[{task['name']}] {name}", members, t, t))
            c.execute("UPDATE tasks SET updated=? WHERE id=?", (t, tid))
            return cur.lastrowid

    def update_project(self, pid, **kw):
        kw["updated"] = now()
        with self._con() as c:
            c.execute(f"UPDATE projects SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), pid))

    def delete_project(self, pid):
        with self._con() as c:
            c.execute("DELETE FROM progress WHERE project_id=?", (pid,))
            c.execute("DELETE FROM projects WHERE id=?", (pid,))

    def touch(self, pid):
        t = now()
        with self._con() as c:
            c.execute("UPDATE projects SET updated=? WHERE id=?", (t, pid))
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
            c.execute("UPDATE projects SET updated=? WHERE id=?", (t, pid))
            c.execute("UPDATE tasks SET updated=? WHERE id=(SELECT task_id FROM projects WHERE id=?)", (t, pid))


# ---------------------------------------------------------------------- 집계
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


def project_summary(p, prog):
    """→ {"cats": {cat: (st, pct)}, "workers": [...], "done": bool, "pct": int, "updated": str}"""
    mine = [r for r in prog if r["project_id"] == p["id"]]
    cats = {}
    for c in CATS:
        st, pct, _w = cat_summary([r for r in mine if r["cat"] == c])
        cats[c] = (st, pct)
    workers = []
    for nm in [x.strip() for x in (p.get("members") or "").split(",") if x.strip()] + [r["worker"] for r in mine]:
        if nm not in workers:
            workers.append(nm)
    act = [v for v in cats.values() if v[0] != "해당없음"]
    done = bool(act) and all(v[0] == "완료" for v in act)
    pct = round(sum(v[1] for v in act) / len(act)) if act else 0
    upd = max([p.get("updated") or ""] + [r.get("updated") or "" for r in mine])
    return {"cats": cats, "workers": workers, "done": done, "pct": pct, "updated": upd}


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
