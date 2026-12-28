"""과업 목록 공유 (survey/task_share.py) — PC 여러 대 · 어플이 같은 계정으로 맞추는 경우. 서버는 03_work_share.sql 과 같은 규칙의 가짜"""
import os
import sqlite3
import sys
import time
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cad_analysis.survey import bdoi_store as BS  # noqa: E402
from cad_analysis.survey import task_share as TS  # noqa: E402


class Server:
    """work_sync() 흉내 (한 계정)"""
    PAGE = 1000

    def __init__(self):
        self.rows, self.rev = {}, 0

    def rpc(self, since, items, space=None):
        since = since if 0 <= since <= self.rev else 0
        ok, lost, now = {}, [], int(time.time() * 1000)
        for it in items:
            r, at = self.rows.get(it["id"]), min(it["at"], now)
            if r and r["rev"] != it["base"] and at < r["at"]:
                lost.append(it["id"])
                continue
            self.rev += 1
            self.rows[it["id"]] = dict(id=it["id"], kind=it["kind"], parent=it["parent"], data={} if it["deleted"] else it["data"], at=at,
                                       deleted=it["deleted"], rev=self.rev)
            if it["deleted"]:
                self.rows = {k: v for k, v in self.rows.items() if v["parent"] != it["id"] or v["kind"] not in ("act", "prog")}
            ok[it["id"]] = self.rev
        out = sorted((r for r in self.rows.values() if r["rev"] > since and r["id"] not in ok), key=lambda r: r["rev"])[:self.PAGE]
        more = len(out) == self.PAGE
        return {"rev": out[-1]["rev"] if more else self.rev, "more": more, "ok": ok,
                "items": out + [self.rows[i] for i in lost if self.rows[i]["rev"] <= since]}


@pytest.fixture()
def srv():
    return Server()


@pytest.fixture()
def pc(tmp_path):
    return lambda n: BS.Store(str(tmp_path / f"pc{n}"))


def go(st, srv, acct="u1"):
    return TS.sync(st, acct, srv.rpc)


def app_item(id_, kind, parent, data, ago=0):
    """어플이 올리는 줄"""
    return {"id": id_, "kind": kind, "parent": parent, "data": data, "at": int(time.time() * 1000) - ago, "deleted": False, "base": None}


def tdata(name, **kw):
    return dict({"name": name, "kind": "", "client": "", "start": "", "end": "", "members": [], "state": "", "created": "2026-12-01T09:00:00"}, **kw)


def names(st):
    return sorted(t["name"] for t in st.tasks())


def legacy(st):
    with st._con() as c:
        c.execute("UPDATE tasks SET pre=1")


def test_two_pcs(srv, pc):
    a, b = pc(1), pc(2)
    tid = a.add_task("청사 점검", "2026-12-31", "2026-11-01")
    pid = a.add_project(tid, "본관", "홍길동")
    a.set_progress(pid, "홍길동", "외관조사", "진행중", 40)
    go(a, srv), go(b, srv)
    t = b.tasks()[0]
    p = b.projects(t["id"])[0]
    assert (t["name"], t["start"], t["due"], p["name"], p["members"]) == ("청사 점검", "2026-11-01", "2026-12-31", "본관", "홍길동")
    assert b.my_progress(p["id"], "홍길동")["외관조사"] == ("진행중", 40)
    assert go(a, srv) == go(b, srv) == 0                    # 더 바뀐 것 없음
    rev = srv.rev
    go(a, srv), go(b, srv)
    assert srv.rev == rev                                   # 서로 주고받기를 되풀이하지 않음
    b.delete_task(t["id"])
    go(b, srv), go(a, srv)
    assert a.tasks() == [] and a.projects() == []


def test_app_task_appears_and_keeps_app_fields(srv, pc):
    a = pc(1)
    go(a, srv)
    srv.rpc(0, [app_item("p1", "task", "", tdata("주차장", kind="정밀점검", members=["김조사"], end="2027-01-10")),
                app_item("b1", "bld", "p1", {"name": "A동", "addr": "안양", "target": "50", "owners": ["김조사"], "done": False, "sort": 0}),
                app_item("a:b1:dev", "act", "b1", {"n": 20, "who": ["이현장"], "last": {"who": "이현장", "at": "2026-12-20T10:00:00", "text": "x"}})])
    assert go(a, srv) == 3
    t, p = a.tasks()[0], a.projects()[0]
    s = BS.project_summary(p, a.progress(), a.acts())
    assert (s["pct"], s["state"], s["worked"], s["workers"]) == (40, "진행중", "2026-12-20 10:00:00", ["김조사", "이현장"])
    assert BS.task_state(t, [s]) == "진행중" and BS.task_members(t) == ["김조사"]
    a.update_task(t["id"], state="중지", due="2027-02-01")
    go(a, srv)
    d = srv.rows["p1"]["data"]
    assert (d["state"], d["end"], d["kind"], d["members"]) == ("중지", "2027-02-01", "정밀점검", ["김조사"])
    assert srv.rows["b1"]["data"]["addr"] == "안양"


def test_newer_edit_wins(srv, pc):
    a, b = pc(1), pc(2)
    a.add_task("과업")
    go(a, srv), go(b, srv)
    a.update_task(a.tasks()[0]["id"], name="먼저")
    with a._con() as c:
        c.execute("UPDATE tasks SET updated='2026-01-01 00:00:00'")
    b.update_task(b.tasks()[0]["id"], name="나중")
    go(b, srv), go(a, srv), go(b, srv)
    assert names(a) == names(b) == ["나중"]


def test_merge_same_name_from_before(srv, pc):
    a = pc(1)
    tid = a.add_task("청사 점검", "2026-12-31")
    pid = a.add_project(tid, "A 동", "홍길동")
    a.add_project(tid, "경비실")
    a.set_progress(pid, "홍길동", "외관조사", "진행중", 30)
    cad = a.project(pid)["cad_project"]
    legacy(a)
    go(a, srv)                                              # PC 가 먼저 올림
    srv.rpc(0, [app_item("p1", "task", "", tdata("청사점검", pre=1, start="2026-11-01")),
                app_item("b1", "bld", "p1", {"name": "A동", "owners": [], "sort": 0, "done": False})])
    go(a, srv), go(a, srv)
    assert [(x["uid"], x["start"], x["due"]) for x in a.tasks()] == [("p1", "2026-11-01", "2026-12-31")]
    ps = a.projects(tid)
    assert {x["name"] for x in ps} == {"A동", "경비실"} and a.project(pid)["uid"] == "b1" and a.project(pid)["cad_project"] == cad
    live = [r for r in srv.rows.values() if not r["deleted"]]
    assert [r["id"] for r in live if r["kind"] == "task"] == ["p1"] and srv.rows["p1"]["data"]["end"] == "2026-12-31"
    assert {r["parent"] for r in live if r["kind"] == "bld"} == {"p1"} and srv.rows["b1"]["data"]["owners"] == ["홍길동"]
    assert [r["parent"] for r in live if r["kind"] == "prog"] == ["b1"]
    # 어플의 다른 과업이 이름이 같아도 이미 합친 과업은 건드리지 않음
    srv.rpc(0, [app_item("p2", "task", "", tdata("청사 점검", pre=1))])
    go(a, srv)
    assert {x["uid"] for x in a.tasks()} == {"p1", "p2"}


def test_new_same_name_is_not_merged(srv, pc):
    a = pc(1)
    a.add_task("정기점검")
    go(a, srv)
    srv.rpc(0, [app_item("p1", "task", "", tdata("정기점검"))])
    go(a, srv)
    assert len(a.tasks()) == 2


def test_pages_and_order(srv, pc):
    a, b = pc(1), pc(2)
    srv.PAGE = 3
    for i in range(5):
        a.add_project(a.add_task(f"과업{i}"), "건물")
    go(a, srv)
    for t in a.tasks():                                     # 과업이 건물보다 뒤 번호가 됨
        a.update_task(t["id"], due="2027-01-01")
    go(a, srv), go(b, srv)
    assert len(b.tasks()) == 5 and len(b.projects()) == 5


def test_same_cad_name_does_not_mix_drawings(pc):
    a = pc(1)
    p = [a.add_project(a.add_task("점검"), "본관") for _ in range(2)]
    assert a.project(p[0])["cad_project"] != a.project(p[1])["cad_project"]


def test_old_db_is_upgraded(tmp_path):
    con = sqlite3.connect(tmp_path / "bdoi.db")
    con.executescript("""CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, due TEXT DEFAULT '', created TEXT, updated TEXT, note TEXT DEFAULT '');
        CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER NOT NULL, name TEXT NOT NULL, cad_project TEXT, members TEXT DEFAULT '', created TEXT, updated TEXT, sort INTEGER DEFAULT 0);
        INSERT INTO tasks (name, due) VALUES ('옛 과업', '2026.12.31'); INSERT INTO projects (task_id, name, created, updated) VALUES (1, '본관', '2026-01-01', '2026-02-01');""")
    con.commit(), con.close()
    for _ in range(2):
        st = BS.Store(str(tmp_path))
    t, p = st.tasks()[0], st.projects()[0]
    assert t["uid"].startswith("t") and t["pre"] == 1 and p["uid"].startswith("c") and p["worked"] == "2026-02-01"


def test_see_only_my_team(tmp_path):
    """직급 · 팀에 맞는 과업만 목록에. 가려진 과업은 지워지지 않고 서버에도 지웠다고 가지 않음"""
    srv, st = Server(), BS.Store(str(tmp_path / "pc"))
    srv.rpc(0, [app_item("p1", "task", "", tdata("우리 것")), app_item("p2", "task", "", tdata("남의 것")), app_item("b2", "bld", "p2", {"name": "본관", "owners": []})])
    f = lambda since, items, space: dict({"space": "c:A", "org": "A", "wait": False}, **(srv.rpc(since, items) if space == "c:A" else dict(moved=True, rev=0, more=False, ok={}, items=[])))      # noqa: E731
    st.acct = "u1"
    go2 = lambda: TS.sync(st, "u1", f)      # noqa: E731
    go2()
    assert names(st) == ["남의 것", "우리 것"] and not TS.see(st, "u1", lambda tag: None)      # 예전 서버 = 모두
    assert TS.see(st, "u1", lambda tag: {"tag": "t1", "ids": ["p1"]}) and names(st) == ["우리 것"] and st.projects() == []
    assert not TS.see(st, "u1", lambda tag: {"same": tag == "t1", "tag": tag})
    assert len(st.tasks(hidden=True)) == 2 and len(st.projects(hidden=True)) == 1
    rev = srv.rev
    go2()
    assert srv.rev == rev and not any(r["deleted"] for r in srv.rows.values())
    st.add_task("새 과업")
    assert names(st) == ["새 과업", "우리 것"]                 # 아직 안 올린 것은 보임
    assert BS.Store(st.folder).tasks() is not None
    assert TS.see(st, "u1", lambda tag: {"tag": "all", "all": True}) and names(st) == ["남의 것", "새 과업", "우리 것"]
    assert not TS.see(st, "u1", lambda tag: {"tag": "all", "all": True})


def test_company_change(tmp_path):
    """회사가 바뀌면 보이는 과업이 새 회사 것으로. 예전 회사 과업이 새 회사로 올라가지 않음"""
    box, now = {}, {}

    def rpc(user):
        def f(since, items, space):
            sp = now[user]
            head = {"space": sp, "org": sp if sp.startswith("c:") else None, "wait": False}
            if space != sp:
                return dict(head, moved=True, rev=0, more=False, ok={}, items=[])
            return dict(head, **box.setdefault(sp, Server()).rpc(since, items))
        return f

    def go2(st, user):
        st.acct = user
        return TS.sync(st, user, rpc(user))
    a, b = BS.Store(str(tmp_path / "a")), BS.Store(str(tmp_path / "b"))
    now.update(ua="ua", ub="c:B")
    b.add_task("B 과업")
    go2(b, "ub")
    a.add_task("내 과업")
    go2(a, "ua")
    assert names(a) == ["내 과업"] and a.company()["org"] == ""
    now["ua"] = "c:A"                                       # 회사 확인됨 → 혼자 쓰던 과업도 회사로
    go2(a, "ua")
    assert names(a) == ["내 과업"] and a.company()["org"] == "c:A" and [r["data"]["name"] for r in box["c:A"].rows.values()] == ["내 과업"]
    now["ua"] = "c:B"                                       # 회사 옮김
    a.add_task("아직 안 올린 과업")
    assert go2(a, "ua") > 0
    go2(b, "ub")
    assert names(a) == names(b) == ["B 과업", "아직 안 올린 과업"]
    assert [r["data"]["name"] for r in box["c:A"].rows.values()] == ["내 과업"]
    now["ua"] = "ua"                                        # 확인 취소 → 회사 과업이 안 보임
    assert go2(a, "ua") == 1 and names(a) == []
    now["ua"] = "c:A"                                       # 돌아옴
    go2(a, "ua")
    assert names(a) == ["내 과업"] and not any(r["deleted"] for s in box.values() for r in s.rows.values())


def test_state_pct_days():
    def s(st, pct):
        return {"state": st, "pct": pct}
    assert BS.task_state({}, []) == "작업전" and BS.task_pct({}, []) == 0
    assert BS.task_state({}, [s("완료", 100), s("작업전", 0)]) == "진행중" and BS.task_pct({}, [s("완료", 100), s("작업전", 0)]) == 50
    assert BS.task_state({"state": "중지"}, [s("완료", 100)]) == "중지" and BS.task_pct({"state": "완료"}, [s("작업전", 0)]) == 100
    assert BS.task_pct({}, [s("진행중", None)]) is None
    d = date(2026, 12, 22)
    assert BS.days_left("2026.12.31", d) == ("9일 남음", 9) and BS.days_left("2026-12-22", d)[0] == "오늘 마감"
    assert BS.days_left("2026-12-20", d)[0] == "2일 지남" and BS.days_left("미정", d) == ("", None)
    assert BS.norm_date("2026년 1월 5일") == "2026-01-05" and BS.norm_date("2026-13-01") == ""


def test_stage_kept(pc, srv):
    """어플의 진행 단계(stage)는 PC 가 건물을 고쳐 올려도 남고, 완료(done)는 PC 에서도 완료"""
    srv.rpc(0, [app_item("p1", "task", "", {"name": "가온빌딩"}, 9000), app_item("b1", "bld", "p1", {"name": "본관", "stage": "보고서작성", "done": False}, 9000)])
    st = pc(1)
    go(st, srv)
    with st._con() as c:
        c.execute("UPDATE projects SET name='본관동', updated=? WHERE uid='b1'", (BS.now(),))
    go(st, srv)
    assert srv.rows["b1"]["data"]["name"] == "본관동" and srv.rows["b1"]["data"]["stage"] == "보고서작성"
    srv.rpc(0, [dict(app_item("b1", "bld", "p1", {"name": "본관동", "done": True}), base=srv.rows["b1"]["rev"])])
    go(st, srv)
    p = [x for x in st.projects() if x["uid"] == "b1"][0]
    assert BS.project_summary(p, [])["state"] == "완료"
