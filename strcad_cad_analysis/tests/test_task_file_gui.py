"""BDOI 메인 화면의 과업 보내기 · 받기 창"""
import os
import tkinter as tk

import pytest

from cad_analysis.survey import task_file as TF
from cad_analysis.survey import task_file_ui as TU
from cad_analysis.survey import task_share as TS
from test_apps_gui import pump, root, wait  # noqa: F401
from test_task_file import app_edit, edit_app, pc, recs, set_pc, T1  # noqa: F401

SHOT = os.environ.get("STRCAD_SHOT")                 # 폴더를 주면 창 그림을 저장


def shot(w, name):
    if SHOT:
        from PIL import ImageGrab
        w.update()
        ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(os.path.join(SHOT, name + ".png"))


@pytest.fixture
def main(root, pc, home, monkeypatch):  # noqa: F811
    from cad_analysis.common import settings
    from cad_analysis.survey import bdoi_main as BM
    settings.save({"bdoi_dir": str(home / "bdoi")})
    monkeypatch.setattr(TS, "sync_account", lambda st: 0)
    monkeypatch.setattr(TU, "OUT_DIR", str(home / "sent"))
    monkeypatch.setattr(TU, "show_in_folder", lambda p: None)
    monkeypatch.setattr(TF, "download_dirs", lambda: [str(home / "sent")])
    tid = pc.add_task("끝난 과업")
    pc.update_task(tid, state="완료")
    m = BM.open_window(root, "진")
    pump(m)
    yield m
    m._alive = False


def top(m, title):
    return next(w for w in m.root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == title)


def test_send_all_and_receive(main, pc, home):  # noqa: F811
    m = main
    m.tf_send(True)
    d = m._tf_dlg
    names = {t["id"]: t["name"] for t in m.tasks}
    assert {names[k]: v.get() for k, v in d.vars.items()} == {"안전점검": True, "끝난 과업": False}       # 전체 = 완료는 빼 둠
    shot(d, "pc_send")
    d.go()
    wait(m, lambda: not m._tf_busy)
    f = [str(home / "sent" / x) for x in os.listdir(home / "sent")]
    assert len(f) == 1 and len(TF.read(f[0])["tasks"]) == 1
    shot(m._tf_dlg, "pc_sent")
    m._tf_dlg.destroy()
    m.tf_scan()
    assert not m._tf_path                                                         # 내가 만든 파일은 알리지 않음

    set_pc(pc, "r3", T1, size_b=500)
    back = edit_app(f[0], home, app_edit)
    new = str(home / "sent" / "과업_안전점검_휴대폰_1223-1410.strtask")
    os.replace(back, new)
    m.tf_scan()
    assert m._tf_path == new
    pump(m)
    shot(m.root, "pc_banner")
    m.tf_receive(new)
    wait(m, lambda: not m._tf_busy)
    d = m._tf_dlg
    assert not m._tf_path and d.vars[0].get() == "merge"
    shot(d, "pc_receive")
    d.vars[0].set("over")
    d.go()
    wait(m, lambda: not m._tf_busy)
    assert set(recs(pc)) == {"r1", "r3", "r9"} and any("덮어쓸까요" in t for _k, t in m.root.master.said)
    assert m.rx[pc.tasks()[0]["uid"]]["app"]["act"] == "덮어쓰기"
    pump(m)
    shot(m.root, "pc_main")
    t = pc.tasks()[0]
    m.tf_history(t)
    shot(m._tf_dlg, "pc_history")
    m._tf_dlg.undo()
    assert set(recs(pc)) == {"r1", "r2", "r3"}


def test_detail_list(main, pc, home):  # noqa: F811
    from cad_analysis.common import settings
    m = main
    f = str(home / "a.strtask")
    TF.export(pc, [pc.tasks()[0]["id"]], f, settings.load())
    set_pc(pc, "r3", T1, size_b=500)
    back = edit_app(f, home, app_edit)
    (home / "x").mkdir()
    pl = TF.plan(pc, back, settings.load(), str(home / "x"))
    m._tf_detail(m.root, pl["tasks"][0], "어플")
    tv = m._tf_det.tv
    rows = [tv.item(c, "values") for h in tv.get_children() for c in tv.get_children(h)]
    assert [r[0] for r in rows] == ["추가", "수정", "삭제", "수정"] and rows[1][3] == "부재 G1 → G9"
    shot(m._tf_det, "pc_detail")


def test_receive_while_project_is_open(main, pc, home):  # noqa: F811
    from cad_analysis.common import settings
    m = main
    f = str(home / "a.strtask")
    TF.export(pc, [pc.tasks()[0]["id"]], f, settings.load())
    back = edit_app(f, home, app_edit)
    m.open_project(pc.tasks()[0], pc.projects()[0])
    app = next(iter(m.wins.values()))
    pump(app)
    m.tf_receive(back)
    wait(m, lambda: not m._tf_busy)
    m._tf_dlg.go()
    wait(m, lambda: not m._tf_busy)
    assert set(recs(pc)) == {"r1", "r3", "r9"} and {r["uid"] for r in app.res.surveys} == {"r1", "r3", "r9"}
    app.root.destroy()


def test_bad_file_says_why(main, home):
    p = home / "bad.strtask"
    p.write_bytes(b"x")
    main.tf_receive(str(p))
    wait(main, lambda: not main._tf_busy)
    assert any(k == "showerror" and "과업 파일" in t for k, t in main.root.master.said)


def test_send_picked_building(main, pc, home):  # noqa: F811
    from test_task_file import two
    p2 = two(pc, home)
    m = main
    m.tf_send(True)
    d = m._tf_dlg
    k = pc.tasks()[0]["id"]
    d.fold(k)
    p1 = pc.projects()[0]
    d.bvars[k][p1["id"]].set(False)
    d.one(k)
    assert d.vars[k].get()
    shot(d, "pc_send_bld")
    d.go()
    wait(m, lambda: not m._tf_busy)
    f = os.listdir(home / "sent")
    assert len(f) == 1 and "안전점검_별관" in f[0]
    assert [b["id"] for b in TF.read(str(home / "sent" / f[0]))["tasks"][0]["buildings"]] == [p2["uid"]]
