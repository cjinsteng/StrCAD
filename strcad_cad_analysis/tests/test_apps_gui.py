"""두 프로그램 화면 시험 — CAD Analysis(분석 전용) · BDOI(현장조사 전용).  화면이 없으면 건너뜀 (리눅스: xvfb-run -a pytest)"""
import os
import time
import tkinter as tk

import pytest

from cad_analysis.common import db
from cad_analysis.survey import bdoi_store as BS
import strsv_util as U
from point_util import crack_new, drag, press

SAMPLE = os.path.join(os.path.dirname(__file__), "..", "samples", "건축평면_예제.dxf")


@pytest.fixture
def root(home, monkeypatch, tkroot):
    r = tkroot
    said = []
    from tkinter import messagebox, simpledialog
    for n, v in (("showinfo", "ok"), ("showwarning", "ok"), ("showerror", "ok"), ("askyesno", True), ("askyesnocancel", False)):
        monkeypatch.setattr(messagebox, n, lambda t="", m="", v=v, n=n, **k: (said.append((n, str(m))), v)[1])
    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: k.get("initialvalue") or "이름")
    err = []
    r.report_callback_exception = lambda *e: err.append(e)
    r.said = said
    yield r
    for w in list(r.winfo_children()):
        w.destroy()
    assert not err, err


def pump(app, cond=lambda: False, sec=0.6):
    t = time.time()
    while time.time() - t < sec and not cond():
        app.root.update()
        time.sleep(0.01)
    app.root.update()


def wait(app, cond, sec=60):
    pump(app, cond, sec)
    assert cond(), "시간 초과"


@pytest.fixture
def cad(root):
    from cad_analysis.ui.app import open_window
    app = open_window(root)
    pump(app)
    return app


@pytest.fixture
def bdoi(root, home):
    from cad_analysis.survey.bdoi_app import open_project
    st = BS.Store(str(home / "bdoi"))
    tid = st.add_task("과업")
    st.add_project(tid, "청사")
    task, proj = st.tasks()[0], st.projects(tid)[0]
    app = open_project(root, st, task, proj, "홍길동")
    app.bd_sheet_reg = lambda: None                 # 처음 뜨는 도면 등록 창은 시험하지 않음
    pump(app)
    return app


def drawn(app):
    """바탕 그림이 화면 안에 보이게 그려졌나"""
    app.root.update()
    b = app.cv.bbox("bgimg")
    W, H = app.cv.winfo_width(), app.cv.winfo_height()
    return b is not None and b[0] < W and b[2] > 0 and b[1] < H and b[3] > 0 and max((b[2] - b[0]) / W, (b[3] - b[1]) / H) > 0.6


def test_cad_is_analysis_only(cad):
    assert list(cad.tabs) == ["file", "struct", "arch", "sched", "help"]
    for n in ("mobile_import", "damage_report", "survey_dxf", "_survey_click", "show_survey", "collab_dialog"):
        assert not hasattr(cad, n), n
    for k in cad.tabs:
        cad._goto_tab(k)
        pump(cad, sec=0.1)


def test_bdoi_is_survey_only(bdoi):
    for n in ("start_analysis", "stage_start", "ai_review", "toggle_member", "batch_analyze", "bd_analyze", "analysis_settings"):
        assert not hasattr(bdoi, n), n
    for n in ("bd_axes_only", "bd_axes_edit", "bd_axes_copy", "mobile_import", "damage_report"):
        assert hasattr(bdoi, n), n
    for k, _t in bdoi.RB_TABS:
        bdoi.bd_tab(k)
        pump(bdoi, sec=0.05)


def test_apps_do_not_import_each_other():
    import subprocess
    import sys
    base = os.path.join(os.path.dirname(__file__), "..")
    for mod, no in (("cad_analysis.ui.app", ("survey_app", "mobile_ui", "damage_ui", "bdoi_app")),
                    ("cad_analysis.survey.bdoi_app", ("ui.app", "analysis_ui", "stage_ui", "member_edit"))):
        out = subprocess.run([sys.executable, "-c", f"import sys, {mod}; print(*sys.modules)"], cwd=base, capture_output=True,
                             text=True, check=True).stdout.split()
        assert not [m for m in out if m.endswith(no)], mod


def test_bdoi_import_open_edit_save(bdoi, home, root):
    f = U.make(home / "a.strsv", [dict(name="1F 구조평면도", suid="sh_a", image=U.png(1600, 1200), cat="구조평면도", lv="1F")],
               recs=[(1, U.rec("r1", 1, 10000, 10000))])
    bdoi.mobile_import(str(f))
    wait(bdoi, lambda: bdoi.res is not None and not bdoi.busy, 10)
    pump(bdoi)
    assert drawn(bdoi) and len(bdoi.res.surveys) == 1
    assert bdoi._bd_sheet_of("구조평면도", "1F") == bdoi.db_id              # Works › Story 에 표시
    # 검측점 찍기 → 저장 → 다시 열기
    bdoi.bd_tool.set("sv:균열검토")
    bdoi.bd_tool_changed()
    assert bdoi._survey_tab() and bdoi.sv_box.winfo_manager()
    drag(bdoi, (25000, 15000), (28000, 18000))                       # 점을 누른 채 끌어서 번호 자리에 (어플과 같게)
    press(bdoi._pt_sheet, "● ")
    press(crack_new(bdoi).sheet, "저장")
    assert len(bdoi.res.surveys) == 2 and bdoi.res.surveys[-1]["label"] == "1"
    bdoi._sv_begin_edit()
    bdoi._ctrl_s()
    assert not bdoi.dirty
    bdoi.undo()
    aid = bdoi.db_id
    bdoi.dirty = False
    assert bdoi._open_db_id(aid) and len(bdoi.res.surveys) == 2
    pump(bdoi)
    assert drawn(bdoi)


def test_bdoi_missing_image_shows_reason_then_restored(bdoi, home):
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png(), cat="구조평면도", lv="1F")])
    bdoi.mobile_import(str(f))
    wait(bdoi, lambda: bdoi.res is not None and not bdoi.busy, 10)
    os.remove(bdoi.res.bg_image)
    bdoi._bgimg.path = None
    bdoi.redraw()
    assert bdoi.cv.find_withtag("bgerr")
    bdoi.mobile_import(str(f))
    wait(bdoi, lambda: not bdoi.busy, 10)
    pump(bdoi, sec=0.2)
    assert not bdoi.cv.find_withtag("bgerr") and drawn(bdoi)


def test_open_before_window_is_laid_out(root, home):
    """창이 다 뜨기 전에 도면을 열어도 뜬 뒤 화면에 맞게 보임"""
    from cad_analysis.survey import sheets as SH
    from cad_analysis.survey.bdoi_app import BdoiApp
    from PIL import Image
    aid = db.save(SH.new_image("", mm_per_px=20, img=Image.new("RGB", (1600, 1200), "gray")), None, "1F", None, project="[과업] 청사")
    st = BS.Store(str(home / "bdoi"))
    win = tk.Toplevel(root)
    app = BdoiApp(win, st, {"id": 1, "name": "과업"}, {"id": 1, "name": "청사"}, "홍길동")
    app._open_db_id(aid)                              # 아직 한 번도 그려지지 않은 창
    pump(app, sec=1)
    assert drawn(app)


def test_cad_analyses_and_keeps_survey(cad):
    cad.load_path(SAMPLE)
    wait(cad, lambda: cad.mode == "preview" and not cad.busy)
    cad.use_ai.set(False)
    cad.region = cad.plans[0] if cad.plans else cad.dd.extents
    from cad_analysis.recog.region import crop
    cad.sub = crop(cad.dd, cad.region)
    cad.analysis_kind = "arch"
    cad.auto_review.set(False)
    cad._run_analysis({k: v[0] for k, v in cad._classify_roles(cad.sub, "arch", cad._roles_ctx("arch")).items()})
    wait(cad, lambda: cad.mode == "result" and not cad.busy)
    assert cad.res.members
    cad.project, cad.db_name = "P", "1F"
    cad.res.surveys.append(U.rec("r1", 1, 0, 0))        # BDOI 에서 쌓은 기록이 있는 도면을 CAD 에서 열어 저장해도 그대로
    cad.db_id = db.save(cad.res, None, "1F", None, project="P")
    aid = cad.db_id
    cad._open_db_id(aid)
    cad.select(cad.members[0])
    cad.delete_selected()
    cad.undo()
    assert cad.save_db() and len(db.load(aid)[1].surveys) == 1
    cad.toggle_member(True)
    assert cad._edit_tab()
    cad.toggle_schedule(True)
    pump(cad, sec=0.3)
    assert cad.sched_box.winfo_ismapped() and not cad.member_mode.get()
    cad._goto_tab("file")
    pump(cad, sec=0.3)
    assert cad.info_box.winfo_ismapped() and not cad.sched_box.winfo_ismapped()


def test_cad_stage_flow(cad):
    """구조도면 단계 인식 ① → ② → ③"""
    cad.load_path(SAMPLE)
    wait(cad, lambda: cad.mode == "preview" and not cad.busy)
    cad.use_ai.set(False)
    cad.select_region(cad.plans[0] if cad.plans else cad.dd.extents, "1F")
    from cad_analysis.recog.region import crop
    cad.sub = crop(cad.dd, cad.region)
    cad.stage_start({k: v[0] for k, v in cad._classify_roles(cad.sub, "struct", cad._roles_ctx()).items()})
    wait(cad, lambda: cad.stage == "vert" and not cad.busy)
    cad.fit()
    cad._esc()
    cad.stage_next()
    wait(cad, lambda: cad.stage == "horz" and not cad.busy)
    cad.undo()
    cad.stage_next() if cad.stage == "horz" else cad.stage_finish()
    wait(cad, lambda: cad.mode == "result" and not cad.busy)
    assert not cad.stage_box.winfo_ismapped()


def test_bdoi_dxf_axes(bdoi):
    """DXF 영역 넣기 → 축 읽기(선 고르기 화면) → 축 편집 창"""
    bdoi.load_path(SAMPLE)
    wait(bdoi, lambda: bdoi.mode == "preview" and not bdoi.busy)
    bdoi.use_ai.set(False)
    bdoi.region = bdoi.plans[0] if bdoi.plans else bdoi.dd.extents
    bdoi.bd_story.set("1F")
    bdoi.bd_place(stay=False)
    wait(bdoi, lambda: bdoi.mode == "result" and not bdoi.busy and bdoi.db_id)
    pump(bdoi, sec=0.3)
    assert drawn(bdoi)
    bdoi.bd_axes_only()
    wait(bdoi, lambda: bdoi._axpick is not None)
    pump(bdoi, sec=0.2)
    bdoi._axpick.run() if hasattr(bdoi._axpick, "run") else None
    pump(bdoi, sec=0.5)
    bdoi.bd_axes_edit()
    pump(bdoi, sec=0.2)


def test_bdoi_takes_members_from_cad(bdoi, monkeypatch):
    from cad_analysis.common.model import AnalysisResult
    from cad_analysis.recog import topology as T
    from cad_analysis.survey import sheets as SH
    src = AnalysisResult(extents=(0, 0, 30000, 20000), source_file="C:\\도면\\a.dxf", kind="struct")
    T.add_column(src, 5000, 5000, 600, 600, 0, 1.0, name="C1")
    sid = db.save(src, None, "1F 분석", None, project="구조검토")
    cur = SH.new_blank(30, 20)
    cur.source_file = "/x/a.dxf"
    cur.surveys.append(dict(U.rec("r1", 1, 1000, 1000), id=1))
    bdoi._open_db_id(db.save(cur, None, "1F 구조평면도", None, project=bdoi.bd_project))
    from cad_analysis.ui import dialogs
    monkeypatch.setattr(dialogs, "DbDialog", lambda root, go, **k: go(sid))
    bdoi.bd_import_members()
    assert [m.name for m in bdoi.res.members] == ["C1"] and len(bdoi.res.surveys) == 1 and bdoi.dirty
    bdoi.undo()
    assert not bdoi.res.members
    bdoi.dirty = False


def test_one_error_does_not_stop_later_results(bdoi, monkeypatch, root):
    """뒤에서 하던 일 하나가 실패해도 다음 결과는 화면에 반영"""
    seen, got = [], []
    monkeypatch.setattr(root, "report_callback_exception", lambda *e: seen.append(e))
    bdoi.q.put(("call", lambda: 1 / 0))
    bdoi.q.put(("call", lambda: got.append(1)))
    pump(bdoi, lambda: bool(got), 3)
    assert got and len(seen) == 1


# ---------------------------------------------------------------- BDOI › Works 탭 (도면보기 | 단면보기 | 현장조사)
SIX = ["구조평면도", "건축평면도", "일람표", "단면도", "주심도", "전차도면"]


def tops(app):
    tv = app.trees[1]
    return [tv.item(i, "text") for i in tv.get_children()]


def load(app, home, sheets, recs=(), name="a.strsv"):
    app.mobile_import(U.make(home / name, sheets, recs=recs))
    pump(app, sec=0.1)
    wait(app, lambda: not app.busy, 15)
    pump(app, sec=0.3)


def dbl(app, iid, col="#0"):
    """줄의 글자 부분을 실제 마우스처럼 더블클릭"""
    tv = app.trees[1]
    tv.see(iid)
    app.root.update()
    x, y, w, h = tv.bbox(iid, col)
    for ev in ("<ButtonPress-1>", "<ButtonRelease-1>") * 2:            # 같은 자리 두 번 = Tk 가 더블클릭으로 봄
        tv.event_generate(ev, x=x + min(w - 5, 90), y=y + h // 2)
    pump(app, sec=0.1)


def test_works_same_groups_as_phone(bdoi, home):
    """어플 도면 LIST 와 같은 분류 · 순서 · 개수, 분류를 안 정한 현장 PDF 도 보임"""
    load(bdoi, home, [dict(name="B1 구조평면도", suid="s1", image=U.png(), cat="구조평면도", lv="B1"),
                      dict(name="2층 평면", suid="s2", image=U.png(), cat="평면도(건축)"),      # PC 없이 어플에서 시작한 조사
                      dict(name="현장.pdf-1", suid="s3", image=U.png()),
                      dict(name="주심도", suid="s4", image=U.png(), cat="주심도")], recs=[(3, U.rec("r1", 1, 10, 10)), (3, U.rec("r2", 2, 20, 20))])
    assert tops(bdoi) == ["구조평면도 (1)", "건축평면도 (1)", "일람표 (0)", "단면도 (0)", "주심도 (1)", "전차도면 (0)", "미정 (1)"]
    tv = bdoi.trees[1]
    aid = next(a for a, n in db.project_sheets(bdoi.bd_project) if n == "현장.pdf-1")
    assert tv.item(f"B2:SH:{aid}", "values")[0] == "2건" == tv.item("B2:ST:미정", "values")[0]
    assert "work" in tv.item(f"B2:SH:{aid}", "tags")
    # 분류를 정하면 어플로도 같은 이름 · 순서로 나감
    bdoi.bd_move_type(aid, "단면도")
    pump(bdoi, sec=0.2)
    assert "단면도 (1)" in tops(bdoi) and not any(t.startswith("미정") for t in tops(bdoi))
    from cad_analysis.link import sync
    import json
    import sqlite3
    out = str(home / "out.strsv")
    sync.export_package(out, bdoi.bd_project, bdoi.cfg)
    con = sqlite3.connect(out)
    assert json.loads(con.execute("SELECT value FROM meta WHERE key='sheet_cats'").fetchone()[0]) == SIX
    cats = {n: json.loads(o).get("cat") for n, o in con.execute("SELECT name, origin FROM sheets")}
    con.close()
    assert cats == {"B1 구조평면도": "구조평면도", "2층 평면": "건축평면도", "현장.pdf-1": "단면도", "주심도": "주심도"}


def test_works_same_story_twice_shows_both(bdoi, home):
    """PC 에 1F 가 있는데 현장에서 PDF 로 또 1F 를 열어 조사 → 둘 다 목록에"""
    load(bdoi, home, [dict(name="1F 구조평면도", suid="s1", image=U.png(), cat="구조평면도", lv="1F")])
    load(bdoi, home, [dict(id=9, name="1F 현장 PDF", suid="s9", image=U.png(500, 300), w=50000, cat="평면도(구조)", lv="1F")],
         recs=[(9, U.rec("r9", 1, 10, 10))], name="b.strsv")
    tv = bdoi.trees[1]
    ids = [i for i in tv.get_children("B2:ST:구조평면도") if i.startswith("B2:SH:")]
    assert len(ids) == 2 and [tv.item(i, "values")[0] for i in ids] == ["", "1건"]
    n = len(db.project_sheets(bdoi.bd_project))
    load(bdoi, home, [dict(id=9, name="1F 현장 PDF", suid="s9", image=U.png(500, 300), w=50000, cat="평면도(구조)", lv="1F")], name="c.strsv")
    assert len(db.project_sheets(bdoi.bd_project)) == n and tops(bdoi)[0] == "구조평면도 (2)"      # 다시 받아도 그대로


def test_works_double_click_text_toggles_and_opens(bdoi, home):
    load(bdoi, home, [dict(name="1F", suid="s1", image=U.png(), cat="구조평면도", lv="1F"), dict(name="A단면", suid="s2", image=U.png(), cat="단면도")])
    tv = bdoi.trees[1]
    tv.item("B2:ST:단면도", open=False)
    dbl(bdoi, "B2:ST:단면도")
    assert tv.item("B2:ST:단면도", "open")
    aid = next(a for a, n in db.project_sheets(bdoi.bd_project) if n == "A단면")
    dbl(bdoi, f"B2:SH:{aid}")
    assert bdoi.db_id == aid and bdoi.bd_type.get() == "단면도"
    dbl(bdoi, "B2:ST:단면도")
    assert not tv.item("B2:ST:단면도", "open")


def test_works_counts_follow_edits_and_tabs(bdoi, home):
    load(bdoi, home, [dict(name="1F", suid="s1", image=U.png(), cat="구조평면도", lv="1F")], recs=[(1, U.rec("r1", 1, 10000, 10000))])
    tv, iid = bdoi.trees[1], f"B2:SH:{bdoi.db_id}"
    bdoi.bd_tool.set("sv:균열검토")
    bdoi.bd_tool_changed()
    drag(bdoi, (25000, 15000), (28000, 18000))
    press(bdoi._pt_sheet, "● ")
    press(crack_new(bdoi).sheet, "저장")
    bdoi.res.sketches.append({"uid": "k1", "kind": "free", "pts": [0, 0, 100, 100]})
    bdoi._set_dirty(True)
    pump(bdoi, sec=0.2)
    assert tuple(tv.item(iid, "values")) == ("2건", "✏ 1")             # 저장 전에도
    bdoi.bd_works_tab("sv")
    pump(bdoi, sec=0.1)
    assert tops(bdoi) == ["부재검측", "균열검토", "스케치"]
    bdoi.bd_works_tab("sec")
    pump(bdoi, sec=0.1)
    assert tops(bdoi) == ["부재 Elements", "단면 Section", "인식 단면 Section"]
    bdoi.bd_works_tab("sheet")
    assert tv.exists(iid) and tv.item("B2:ST:구조평면도", "open")
    bdoi.dirty = False


def test_old_project_is_repaired_on_open(bdoi):
    """예전에 같은 층 이름으로 겹쳐 안 보이던 도면 · 분류 표시가 없던 도면이 프로젝트를 열면 보임"""
    from cad_analysis.survey import sheets as SH
    a, b, c = (db.save(SH.new_blank(30, 20), None, n, None, project=bdoi.bd_project) for n in ("1F", "1F 추가", "그냥"))
    info = bdoi._pinfo()
    info["bdoi_sheets"] = {str(a): {"type": "평면도(구조)", "story": "1F"}, str(b): {"type": "평면도(구조)", "story": "1F"}}
    info["bdoi_levels"] = {"평면도(구조)": ["1F"]}
    bdoi._pinfo_save(info)
    bdoi._bd_start()
    pump(bdoi, sec=0.3)
    assert tops(bdoi)[0] == "구조평면도 (2)" and tops(bdoi)[-1] == "미정 (1)"
    assert all(bdoi.trees[1].exists(f"B2:SH:{x}") for x in (a, b, c))


def _add_sk(path, sid, **sk):
    """어플 스케치 하나를 .strsv 에 (mobile/js/devview.js putSk 와 같은 모양)"""
    import json
    import sqlite3
    con = sqlite3.connect(path)
    sk = dict({"updated": "2026-12-01T00:00:00.000Z", "inspector": "홍길동", "date": "2026-12-01"}, **sk)
    con.execute("INSERT INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,0,?)", (sk["uid"], sid, sk["updated"], json.dumps(sk, ensure_ascii=False)))
    con.commit()
    con.close()


def test_phone_devview_square_and_letter(bdoi, home):
    """(v2.110) 어플 전개도: 빨간 사각형은 네모 그대로, 평면의 구간 표시에는 전개도 이름(A) 삼각형"""
    import json
    import sqlite3
    red, base, X, Y = "#dc2626", 3000, 2400, 3000
    p = U.make(home / "d.strsv", [dict(name="1F", suid="s1", image=U.png(), cat="구조평면도", lv="1F"),
                                  dict(name="1F 전개도 A", suid="s2", kind="blank", w=X + 6000, h=Y + 6000, cat="전개도")])
    line = [10000, 10000, 10000 + X, 10000]
    con = sqlite3.connect(p)
    o = json.loads(con.execute("SELECT origin FROM sheets WHERE id=2").fetchone()[0])
    o["dev"] = {"parent": 1, "pname": "1F", "label": "A", "X": X, "Y": Y, "names": ["X1", "X2", "Y1", "Y2"], "base": [base, base], "mk": ["m1"], "line": line}
    con.execute("UPDATE sheets SET origin=? WHERE id=2", (json.dumps(o),))
    con.commit()
    con.close()
    _add_sk(p, 1, uid="m1", kind="dim", color=red, pts=line, val=X, dev="A")
    _add_sk(p, 1, uid="m0", kind="text", color=red, pts=[11200, 11000], text="A", dev="A")      # 예전(v2.75) 글자 — 겹쳐 그리지 않음
    x1, y1, e = base + X, base + Y, 1800
    for k, (t, pts) in enumerate((("X1", [base, base - e, base, y1 + e]), ("X2", [x1, base - e, x1, y1 + e]),
                                  ("Y1", [base - e, base, x1 + e, base]), ("Y2", [base - e, y1, x1 + e, y1]))):
        _add_sk(p, 2, uid=f"a{k}", kind="axis", color="#111827", text=t, pts=pts, gen=1, dev="A")
    _add_sk(p, 2, uid="box", kind="free", color=red, pts=[base, base, x1, base, x1, y1, base, y1, base, base], gen=1, dev="A")
    bdoi.mobile_import(p)
    pump(bdoi, sec=0.5)
    ids = {n: a for a, n in db.project_sheets(bdoi.bd_project)}
    cv = bdoi.cv

    def show(name):
        bdoi.open_sheet_id(ids[name]) if hasattr(bdoi, "open_sheet_id") else dbl(bdoi, f"B2:SH:{ids[name]}")
        pump(bdoi, sec=0.5)
        shot = os.environ.get("STRCAD_SHOT")
        if shot:
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(shot, name + ".png"))
        return [i for i in cv.find_withtag("sketch")]
    its = show("1F")
    letters = [i for i in its if cv.type(i) == "text" and cv.itemcget(i, "text") == "A"]
    assert len(letters) == 1
    x, y = cv.coords(letters[0])
    tri = [cv.coords(i) for i in its if cv.type(i) == "polygon" and len(cv.coords(i)) == 6]      # (v2.116) 이름은 삼각형 안
    assert len(tri) == 1 and min(tri[0][::2]) < x < max(tri[0][::2]) and min(tri[0][1::2]) < y < max(tri[0][1::2])
    its = show("1F 전개도 A")
    box = [i for i in its if cv.type(i) == "line" and len(cv.coords(i)) == 10]
    assert len(box) == 1 and cv.itemcget(box[0], "smooth") == "0"
    assert not any("홍길동" in cv.itemcget(i, "text") for i in its if cv.type(i) == "text")     # 바탕 네모에는 서명 없음
