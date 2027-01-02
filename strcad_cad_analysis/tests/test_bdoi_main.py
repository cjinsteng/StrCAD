"""BDOI Manager 메인 화면 — 왼쪽 과업 목록 · 오른쪽 고른 과업"""
import os
import tkinter as tk
from datetime import date, timedelta

import pytest

from cad_analysis.survey import task_file as TF
from cad_analysis.survey import task_share as TS
from test_apps_gui import pump, root  # noqa: F401
from test_task_file_gui import shot

LONG = "공공시설물 통합 정밀안전점검 및 내진성능평가 용역"


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def m(root, home, monkeypatch):  # noqa: F811
    from cad_analysis.common import settings
    from cad_analysis.survey import bdoi_main as BM
    settings.save({"bdoi_dir": str(home / "bdoi")})
    monkeypatch.setattr(TS, "sync_account", lambda st: 0)
    monkeypatch.setattr(TF, "download_dirs", lambda: [])
    from cad_analysis.survey import bdoi_store as BS
    st = BS.Store(str(home / "bdoi"))
    for name, a, b, blds in (("평촌 지하주차장 정밀안전진단", -50, 24, ("주차장 A동", "주차장 B동")), ("군포 청사 정기안전점검", -21, 6, ("본관", "별관")),
                             ("과천 체육관 정밀점검", 13, 50, ("체육관",)), (LONG, None, None, ()), ("안양 상가 구조검토", -80, -20, ("상가동",))):
        k = st.add_task(name, due=day(b) if b is not None else "", start=day(a) if a is not None else "")
        for x in blds:
            st.add_project(k, x, "박점검" if x == "별관" else "박점검, 지창진")
    st.update_task(next(t["id"] for t in st.tasks() if t["name"].startswith("안양")), state="완료")
    w = BM.open_window(root, "지창진")
    pump(w)
    yield w
    w._alive = False


def names(m):
    return [t["name"].split()[0] for t in m.shown]


def texts(w):
    out = [str(w.cget("text"))] if w.winfo_class() in ("Label", "Button") else []
    return out + [x for c in w.winfo_children() for x in texts(c)]


def button(w, text):
    return next(b for b in walk(w) if b.winfo_class() == "Button" and text in b.cget("text"))


def walk(w):
    for c in w.winfo_children():
        yield c
        yield from walk(c)


def test_list_and_detail(m):
    assert names(m) == ["군포", "평촌", "과천", "공공시설물"]                 # 준공마감 순, 날짜 없는 것은 끝, 완료는 접어 둠
    assert "D-6" in texts(m.lrows) and "마감 미정" in texts(m.lrows)
    d = texts(m.pane)
    assert {"군포 청사 정기안전점검", "6일 남음", "건물 2동", "본관", "별관"} <= set(d)
    gone = ("진행률", "진행중", "작업전", "외관조사", "하중조사", "재료시험")
    assert not [x for x in texts(m.root) if any(g in x for g in gone)]
    shot(m.root, "main_1")
    m.pick(next(t["id"] for t in m.tasks if t["name"] == LONG))
    pump(m)
    assert "건물이 없습니다" in texts(m.pane) and "기간을 넣지 않음" in texts(m.pane)
    shot(m.root, "main_long")
    m.root.geometry("1100x720")
    m.pick(m.shown[0]["id"])
    pump(m)
    shot(m.root, "main_small")
    b = button(m.pane, "삭제")
    assert b.winfo_rootx() + b.winfo_width() <= m.root.winfo_rootx() + m.root.winfo_width()


def test_find_mine_sort(m):
    m.find.set("별관")
    assert names(m) == ["군포"]
    m.find.set("없는 것")
    assert not m.shown and m._sel_task() is None and "찾는 과업이 없습니다." in texts(m.lrows)
    m.find.set("")
    m.mine_btn.invoke()
    assert names(m) == ["군포", "평촌", "과천"]
    m.mine_btn.invoke()
    m.sort.set("이름순")
    m._draw()
    assert names(m) == ["공공시설물", "과천", "군포", "평촌"]


def test_end_and_reopen(m):
    t = m._sel_task()
    m._set_state(t, "중지")
    assert names(m) == ["평촌", "과천", "공공시설물"] and "(2)" in m.end_btn.cget("text")
    m.end_btn.invoke()
    assert names(m)[-2:] == ["안양", "군포"]
    m.pick(t["id"])
    pump(m)
    shot(m.root, "main_ended")
    m.state_btn.invoke()                                                      # 다시 진행
    assert names(m) == ["군포", "평촌", "과천", "공공시설물", "안양"] and m.cur == t["id"]


def test_add_and_open(m, monkeypatch):
    m.find.set("평촌")
    monkeypatch.setattr(m, "_task_form", lambda *a: {"name": "새 과업", "start": "", "due": ""})
    m.add_task()
    assert m._sel_task()["name"] == "새 과업" and m.find.get() == ""           # 새 과업을 바로 보여 줌
    for i in range(14):
        m.store.add_project(m.cur, f"{i + 1:02d}동")
    m.refresh()
    pump(m)
    cv = next(w for w in walk(m.pane) if isinstance(w, tk.Canvas))
    assert cv.yview() != (0.0, 1.0)                                           # 건물이 많으면 스크롤
    shot(m.root, "main_many")
    seen = []
    monkeypatch.setattr(m, "open_project", lambda t, p: seen.append((t["name"], p["name"])))
    button(m.pane, "접속").invoke()
    assert seen == [("새 과업", "01동")]


def test_report_button(m, monkeypatch):
    """[보고서] = 건물마다 창 하나 (safety_report/)"""
    import sys
    import types
    seen = []

    class Door:
        def alive(self):
            return True

        def again(self):
            seen.append("앞으로")

        def close(self):
            seen.append("닫음")
    fake = types.ModuleType("safety_report.app")
    fake.open_report = lambda parent, folder, task, p, who: seen.append((folder == m.store.folder, task, p["name"], bool(p["uid"]), who)) or Door()
    monkeypatch.setitem(sys.modules, "safety_report", types.ModuleType("safety_report"))
    monkeypatch.setitem(sys.modules, "safety_report.app", fake)
    b = button(m.pane, "보고서")
    b.invoke()
    b.invoke()
    assert seen == [(True, "군포 청사 정기안전점검", "본관", True, "지창진"), "앞으로"]
    assert b.winfo_rootx() + b.winfo_width() <= m.root.winfo_rootx() + m.root.winfo_width()


def test_report_news(m):
    """보고서 알림: 오면 위에 단추, [확인]을 누르면 사라짐"""
    import sys
    sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from safety_report import share
    me = share.me(m.user)
    b = type("B", (share.Share,), {"folder": m.store.folder, "uid": "c1", "task": "과업", "building": "본관", "who": "박점검", "parts": None})()
    b.tell(me, "talk", "", "3.2절을 확인해 주세요")
    assert not m.news_btn.winfo_ismapped()
    m._set_news(share.news(m.store.folder, me))
    pump(m)
    assert m.news_btn.winfo_ismapped() and m.news_btn["text"] == "보고서 알림 1"
    assert m._pop is not None and m._pop.winfo_ismapped()                # 화면 위에 뜨는 알림
    shot(m._pop, "main_pop")
    p = m._pop
    m._set_news(share.news(m.store.folder, me))                          # 같은 것은 다시 띄우지 않음
    pump(m)
    assert m._pop is p
    button(p, "닫기").invoke()
    assert m._pop is None
    w = m.show_news()
    pump(m)
    shot(w, "main_news")
    button(w, "확인").invoke()
    pump(m)
    assert not m.news_btn.winfo_ismapped() and not share.news(m.store.folder, me)


def test_send_this_task(m):
    button(m.pane, "보내기").invoke()
    d = m._tf_dlg
    nm = {t["id"]: t["name"] for t in m.tasks}
    assert [nm[k] for k, v in d.vars.items() if v.get()] == ["군포 청사 정기안전점검"]
    d.destroy()


def test_notice_place(m, home):
    m.root.update()
    y = m.pane.winfo_rooty()
    p = os.path.join(str(home), "과업_시험.strtask")
    m._tf_path = p
    import cad_analysis.survey.task_file_ui as TU
    old = TU.TF.new_files
    TU.TF.new_files = lambda: [p]
    try:
        m.tf_scan()
        pump(m)
        shot(m.root, "main_notice")
        assert m.tf_new.winfo_ismapped() and m.pane.winfo_rooty() > y
        TU.TF.new_files = lambda: []
        m.tf_scan()
        pump(m)
        assert m.pane.winfo_rooty() == y
    finally:
        TU.TF.new_files = old


def test_only_my_team(m, monkeypatch):
    """서버가 정해 준 과업만 목록에 (직원 · 팀장). 보던 과업이 가려지면 맨 위 과업으로, 하나도 없으면 까닭을 알려 줌"""
    st = m.store
    st.acct = "u1"
    ids = {t["name"].split()[0]: t["uid"] for t in st.tasks()}
    with st._con() as c:
        c.execute("INSERT OR REPLACE INTO share_acct VALUES ('u1', 'c:A', '예시', 0)")
        c.execute("UPDATE tasks SET space='c:A'")
    m.refresh()
    m.pick(next(t["id"] for t in m.tasks if t["name"].startswith("군포")))
    TS.see(st, "u1", lambda tag: {"tag": "t1", "ids": [ids["평촌"], ids["과천"]]})
    m.refresh()
    assert sorted(names(m)) == ["과천", "평촌"] and m._sel_task()["name"].startswith("평촌")
    TS.see(st, "u1", lambda tag: {"tag": "t2", "ids": []})
    m.refresh()
    assert names(m) == [] and any("우리 팀 과업이 없습니다" in x for x in texts(m.lrows))
    assert len(st.tasks(hidden=True)) == 5
