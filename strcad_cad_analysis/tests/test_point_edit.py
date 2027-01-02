"""PC 검측점 편집 = 어플과 같은 방식 (point_ui · record_form · crack_add · equip_in · sketch_pad)"""
import json
import os

import pytest

import strsv_util as U
from cad_analysis.common import db
from cad_analysis.survey import equip_in as EI
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey import survey as SV
from cad_analysis.survey import survey_ui as SU
from point_util import add, at, click, crack, drag, press, texts
from test_apps_gui import bdoi, pump, root, wait      # noqa: F401 — 시험 준비물


# ---------------------------------------------------------------------------- 규칙 (화면 없음)
def test_member_name_parts():
    r = {"name": "큰보 G12"}
    assert PR.name_parts3(r) == ("큰보", "G", "12")
    PR.set_name_part(r, "mkind", "기둥")                       # 기호도 저절로
    assert r["name"] == "기둥 C12" and PR.name_parts3(r) == ("기둥", "C", "12")
    PR.set_name_part(r, "mcode", "tc")
    PR.set_name_part(r, "mkind", "작은보")                      # 직접 고른 기호는 그대로
    assert r["name"] == "작은보 TC12"
    assert PR.size_kind({"name": "슬래브 S1"}) == "thk" and PR.size_kind({"name": "조적벽 MW1"}) == "mw" and not PR.size_kind({"name": "큰보 G1"})


def test_crack_numbers():
    P = SV.DEFAULT_PURPOSES
    R = [{"uid": str(i), "purpose": "균열검토", "label": n, "fields": f} for i, (n, f) in enumerate((("1", {}), ("4", {}), ("9", {"prev_key": "k"})))]
    assert PR.crack_next(R, P, {11}) == 12 and PR.crack_missing(R, P, {2}) == [3]
    assert not PR.same_crack(R[0], {**R[2], "label": "1"}) and len(PR.crack_dups(R, P, "4")) == 1
    a, b = {"fields": {"ctype": "균열", "crack_w": "0.3", "ea": "2"}}, {"fields": {"ctype": "균열", "crack_w": "0.2", "ea": "5"}}
    assert PR.crack_changed(a, b) and not PR.crack_changed(a, {"fields": {**a["fields"], "ea": "9"}})
    PR.crack_sync(a, b)
    assert b["fields"] == {"ctype": "균열", "crack_w": "0.3", "ea": "5"}            # 개소는 위치마다


def test_equip_compute_like_app():
    f = lambda c, v, rows=(): EI.finish(c, v, [dict(r) for r in rows], EI.typed_keys(c, v))      # noqa: E731
    assert f("UPV", {"fm": "일본건축학회"}, [{"L": "300", "T": "75"}, {"L": "300", "T": "80"}])["V"] == "4, 3.75"
    assert f("UPV", {"fm": "일본건축학회"}, [{"L": "300", "T": "75"}])["fc"] == "23.5"
    v = f("CG", {"prev": "0.2"}, [{"w": "0.2"}, {}, {"w": "0.35"}])
    assert v == {"w": "0.2, 0.35", "wmax": "0.35", "prev": "0.2", "dw": "0.15"}
    assert f("BT", {"ref": "200"}, [{"tq": "210"}, {"tq": "190.1"}]) == {"tq": "210, 190.1", "avg": "200.1", "ref": "200", "dt": "0.1", "dp": "0"}
    assert f("CT", {}, [{"t1": "2", "t2": "2.5"}])["t"] == "2.3"                     # 2.25 → 2.3 (어플 toFixed 처럼)
    assert f("MT", {}, [{"len": "3"}, {"len": "4"}])["n"] == "2" and f("MT", {"n": "7"}, [{"len": "3"}])["n"] == "7"
    assert f("SDS", {"shape": "형강"}) == {} and f("SDS", {"shape": "강판", "pt": "9", "H": "1"}) == {"shape": "강판", "pt": "9"}
    assert EI.rows_of("CD", {"d": "1, -, 3", "us": "5"}) == [{"d": "1", "gap": "", "us": "5"}, {"d": "", "gap": "", "us": ""}, {"d": "3", "gap": "", "us": ""}]


def test_equip_spec_matches_names():
    for c, sp in EI.SPEC.items():
        have = set(EI.NAMES[c][1])
        assert {k for k, _o in sp["f"]} | {k for k, _o in (sp.get("rows") or ("", []))[1]} <= have, c
    assert {c for _n, cs in EI.GROUPS for c in cs} == set(EI.NAMES)


def test_sched_rebar_and_story():
    from cad_analysis.survey import find_dlg as FD
    assert FD.story_list("B2~1, R") == ["B2", "B1", "1", "R"]
    r = {"name": "", "fields": {}}
    n = PR.apply_sched(r, {"name": "G1", "code": "G1", "kind": "girder", "b": 400, "h": 700, "pos": [{"pos": "단부", "top": "4/2-HD22", "stir": "HD10@200"}]})
    assert (r["name"], r["size_b"], r["size_h"], n) == ("큰보 G1", "400", "700", 6) and r["rebar"]["상부근2|J단"] == "2-HD22"


# ---------------------------------------------------------------------------- 화면
@pytest.fixture
def app(bdoi, home):      # noqa: F811
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png(1600, 1200), cat="구조평면도", lv="1F")])
    bdoi.mobile_import(str(f))
    wait(bdoi, lambda: bdoi.res is not None and not bdoi.busy, 10)
    bdoi.bd_tool.set("sv:")
    bdoi.bd_tool_changed()
    pump(bdoi, sec=0.3)
    return bdoi


def test_place_needs_drag_then_mark_then_purpose(app):
    click(app, 10000, 10000)
    assert not app.res.surveys and "끌어서" in app.status.cget("text")
    drag(app, (10000, 10000), (13000, 13000))
    assert not app.res.surveys and app.cv.find_withtag("ptdraft")                 # 고르는 동안 자리가 보임
    app._pt_sheet.cancel()
    assert not app.cv.find_withtag("ptdraft") and not app.res.surveys
    r = add(app, "전경사진")
    assert (r["purpose"], r["mark"], r["no"]) == ("전경사진", "dot", 1) and app._sv_edit is not None
    bx, by = SV.bubble(r, {})
    assert abs(bx - 13000) < 150 and abs(by - 13000) < 150
    press(app.sv_form, "내부")
    assert app._sv_edit["fields"]["side"] == "내부" and app._sv_save_edit()
    app.undo()
    assert app.res.surveys[0]["fields"] == {}
    app.undo()
    assert not app.res.surveys
    app.redo()
    assert len(app.res.surveys) == 1


def test_form_member_section(app, monkeypatch):
    app.sv_ask.set(False)
    app.sv_purpose.set("부재검측")
    drag(app, (10000, 10000), (13000, 13000))
    press(app._pt_sheet, "①")                                          # 조사를 미리 고름 → 지시선만 물음
    r = app.res.surveys[-1]
    assert (r["purpose"], r["mark"], r["exist"]) == ("부재검측", "none", "존재")
    ans = iter(["큰보", "3", "400", "700", "슬래브", "150"])
    monkeypatch.setattr(SU, "PickDialog", lambda m, t, g, cur, done, *a, **k: done(next(ans)))
    for t in ("종류", "번호"):
        press(app.sv_form, t) if t == "종류" else app._sv_pick("mnum", choices=["1"])
    app._sv_pick("size_b")
    pump(app, sec=0.2)                                                    # 폭을 적으면 춤도 이어서
    e = app._sv_edit
    assert e["name"] == "큰보 G3" and (e["size_b"], e["size_h"]) == ("400", "700")
    app._sv_pick("mkind", choices=PR.MEMBER_KINDS)
    assert any(s == "두께" for s, _c in texts(app.sv_form)) and not any(s == "X" for s, _c in texts(app.sv_form))
    press(app.sv_form, "＋")
    assert app._sv_edit["fields"]["schmidt"] == "1"


def test_crack_wizard_copy_and_same_content(app, monkeypatch):
    from cad_analysis.survey import record_form as RF
    crack(app)
    w = app._pt_sheet
    w.rec["fields"].update(crack_w="0.3", crack_l="1.5")
    press(w.sheet, "저장")
    a = app.res.surveys[-1]
    assert (a["label"], a["fields"]["ctype"], a["mark"]) == ("1", "균열", "arrow") and a["fields"]["crack_w"] == "0.3"
    # 같은 번호 위치 추가
    if app._sv_edit is not None:
        app._sv_save_edit()
    app._pt_start("add")
    drag(app, (20000, 10000), (22000, 12000))
    b = app.res.surveys[-1]
    assert len(app.res.surveys) == 2 and b["label"] == "1" and b["uid"] != a["uid"] and b["fields"]["crack_w"] == "0.3"
    # 내용을 바꾸면 모두 / 이 위치만
    app._sv_set_field("crack_w", "0.5")
    monkeypatch.setattr(RF, "choose", lambda *a, **k: None)
    assert app._sv_save_edit() is False and app._sv_edit is not None
    monkeypatch.setattr(RF, "choose", lambda *a, **k: "all")
    assert app._sv_save_edit() and {r["fields"]["crack_w"] for r in app.res.surveys} == {"0.5"}
    app._sv_set_field("crack_w", "0.9")
    monkeypatch.setattr(RF, "choose", lambda *a, **k: "one")
    assert app._sv_save_edit() and {r["label"]: r["fields"]["crack_w"] for r in app.res.surveys} == {"1": "0.5", "2": "0.9"}


def test_typing_keeps_entry_alive(app):
    crack(app)
    press(app._pt_sheet.sheet, "저장") if not app.res.surveys else None
    if app._sv_edit is not None:
        app._sv_save_edit()
    import tkinter as tk
    es = [c for c in _all(app.sv_form) if isinstance(c, tk.Entry) and hasattr(c, "var")]
    w = es[1]                                                            # [0] = 균열번호, [1] = 균열폭
    assert app._sv_edit is None
    w.insert("end", "0")
    w.insert("end", ".4")
    assert w.winfo_exists() and app._sv_edit["fields"]["crack_w"].endswith("0.4") and "편집 중" in app.sv_mode_lbl.cget("text")


def test_quick_second_press_is_not_lost(app):
    """누르고 바로 다시 끌면 더블클릭으로 오는데 그것도 놓기로"""
    a, b = at(app, 10000, 10000)
    for _i in range(2):
        app.cv.event_generate("<ButtonPress-1>", x=a, y=b)
        app.cv.event_generate("<B1-Motion>", x=a + 60, y=b - 60, state=0x100) if _i else None
        app.cv.event_generate("<ButtonRelease-1>", x=a + 60 * _i, y=b - 60 * _i)
    assert app._pt_pick and app._pt_sheet.winfo_exists()
    app._pt_sheet.cancel()


def _all(w):
    return [x for c in w.winfo_children() for x in (c, *_all(c))]


def test_move_copy_multi_and_area(app):
    r = add(app, "장비조사")
    app._sv_cancel_edit()
    app._pt_start("move")
    click(app, 20000, 20000)
    assert abs(r["x"] - 20000) < 150 and abs(SV.bubble(r, {})[0] - 23000) < 300          # 번호는 같은 거리만큼 따라감
    app._pt_start("mcopy")
    click(app, 5000, 5000)
    click(app, 5000, 9000)
    assert [x.get("sub") for x in app.res.surveys] == [None, 1, 2] and app._pt_act
    app._pt_done()
    # 영역선택 → 이동 → 복사 → 지우기
    app.bd_tool.set("area")
    app.bd_tool_changed()
    drag(app, (2000, 2000), (12000, 14000))
    assert len(app._pt_sel) == 2
    drag(app, (5000, 5000), (8000, 5000))
    assert sorted(round(x["x"], -3) for x in app.res.surveys) == [8000, 8000, 20000]
    app._pt_copy_on()
    drag(app, (8000, 5000), (8000, 15000))
    assert len(app.res.surveys) == 5 and len(app._pt_sel) == 2
    app.delete_selected()
    assert len(app.res.surveys) == 3
    app.undo()
    assert len(app.res.surveys) == 5
    app._esc()
    app.bd_tool.set("erase")
    app.bd_tool_changed()
    click(app, 20000, 20000)
    assert len(app.res.surveys) == 4


def test_area_rect_and_polygon(app):
    app.bd_tool.set("sv:하중조사")
    app.bd_tool_changed()
    drag(app, (5000, 5000), (15000, 11000))
    r = app.res.surveys[-1]
    assert r["purpose"] == "하중조사" and abs(SV.area_m2(r) - 60) < 3 and r["mark"] == "top"
    app._sv_cancel_edit()
    app._pt_shape("poly")
    for p in ((20000, 5000), (30000, 5000), (30000, 15000)):
        click(app, *p)
    app._pt_poly_done()
    r = app.res.surveys[-1]
    assert len(r["poly"]) == 6 and abs(SV.area_m2(r) - 50) < 3


def test_equip_register_input_photo(app, home):
    add(app, "장비조사")
    press(app.sv_form, "등록")                                             # 첫 줄 = 부재검측(DS)
    app._pt_sheet.put("2")
    assert app._sv_edit["fields"]["eq"]["DS"]["no"] == "2" and EI.missing_nos(app, "DS") == [1]
    w = EI.open_input(app, "CG", app._sv_edit)
    w.rows[0]["w"] = "0.2"
    w.add()
    w.rows[1]["w"] = "0.4"
    w.ok()
    x = app._sv_edit["fields"]["eq"]["CG"]
    assert x["no"] == "1" and x["v"] == {"w": "0.2, 0.4", "wmax": "0.4"}
    p = home / "p.jpg"
    p.write_bytes(U.png())
    got = EI.add_photos(app, "SH", [str(p)])
    assert os.path.basename(got[0]) == "1F_장비조사_SH-01_01.jpg" and "SH_반발경도" in got[0]
    assert app._sv_save_edit()
    r = app.res.surveys[-1]
    assert EI.by_test(r) == {"SH": got}
    EI.open_input(app, "DS", r)                                           # 부재 칸이 아래에 열림
    assert any(s == "철골" for s, _c in texts(app.sv_form))
    press(app.sv_form, "철골")
    assert app._sv_edit["fields"]["eq"]["DS"]["v"]["mat"] == "철골"
    app._sv_photo_del(got[0])
    assert not app._sv_edit["photos"] and not app._sv_edit["fields"]["eq"]["SH"]["ph"]


def test_notes_sketch_and_request(app, home):
    from cad_analysis.survey import sketch_pad as SP
    add(app, "전경사진")
    SP.type_note(app, lambda t: app._sv_note_put(None, {"t": "text", "text": t}), "첫째").ok()
    app._sv_note_put(None, {"t": "text", "text": "둘째"})
    assert app._sv_edit["memo"] == "첫째\n둘째"
    pad = SP.paper(app, lambda n: app._sv_note_put(None, n))
    pad.strokes.append({"c": "#111827", "w": 3, "p": [[0.1, 0.1], [0.5, 0.5]]})
    pad.ok()
    n = app._sv_edit["notes"][-1]
    assert n["t"] == "sketch" and n["img"].startswith("data:image/png;base64,") and n["strokes"][0]["p"][1] == [0.5, 0.5]
    p = home / "p.jpg"
    p.write_bytes(U.png())
    ph = app._sv_drop_photos([str(p)])[0]
    app._sv_photo_sketch()
    c = [c for s, c in texts(app._pt_sheet) if c.winfo_class() == "Label" and c.cget("image")]
    assert c
    app._pt_sheet.cancel()
    got = []
    pad = SP.on_photo(app, ph, got.append)
    pad.strokes.append({"c": "#ef4444", "w": 0.006, "p": [[0.2, 0.2]]})
    pad.ok()
    assert got[0]["sn"].endswith("_스케치.jpg") and os.path.exists(got[0]["sk"])
    press(app.sv_form, "요청하기")
    app._pt_sheet = None
    s = [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel" and getattr(w, "ok", None)][-1]
    s.entry.insert("end", "반대면")
    s.ok()
    assert app._sv_edit["req"]["note"] == "반대면"
    press(app.sv_form, "✓ 완료")
    assert "req" not in app._sv_edit


def test_sync_roundtrip_photo_refs_and_kinds(app, home):
    """장비조사 시험 사진 · 촬영본 스케치 · 직접 추가한 종류가 휴대폰 파일로 갔다 와도 그대로"""
    import sqlite3

    from cad_analysis.link import sync
    add(app, "장비조사")
    ps = []
    for i in range(2):
        p = home / f"p{i}.jpg"
        p.write_bytes(U.png(300 + i * 10, 200))
        ps.append(str(p))
    a = EI.add_photos(app, "SH", ps[:1])[0]
    b = EI.add_photos(app, "PH", ps[1:])[0]
    app._sv_note_put(None, {"t": "photo", "ph": a, "sk": b, "pn": os.path.basename(a), "sn": os.path.basename(b)})
    assert app._sv_save_edit() and app.save_db(name="1F")
    PR.add_custom(app.cfg, "고정불량")
    app.cfg["crack_kinds"] = ["미장", "단부"]
    out = str(home / "o.strsv")
    sync.export_package(out, app.bd_project, app.cfg)
    con = sqlite3.connect(out)
    rec = json.loads(con.execute("SELECT rec FROM surveys").fetchone()[0])
    uid = {n: u for u, n in con.execute("SELECT uid, name FROM photos")}
    eq = rec["fields"]["eq"]
    assert eq["SH"]["ph"] == [uid[os.path.basename(a)]] and eq["PH"]["ph"] == [uid[os.path.basename(b)]]
    assert (rec["notes"][0]["ph"], rec["notes"][0]["sk"]) == (uid[os.path.basename(a)], uid[os.path.basename(b)])
    assert json.loads(con.execute("SELECT value FROM meta WHERE key='crack_types'").fetchone()[0])[0]["k"] == "고정불량"
    assert app.res.surveys[-1]["fields"]["eq"]["SH"]["ph"] == [a]                    # 원래 기록은 안 바뀜
    # 어플에서 고쳐서 돌아옴
    rec["memo"], rec["updated"] = "고침", "2099-01-01T00:00:00.000Z"
    con.execute("UPDATE surveys SET rec=?, updated=?", (json.dumps(rec), rec["updated"]))
    con.commit()
    con.close()
    cfg = dict(app.cfg, crack_types=[], crack_kinds=["이격"])
    sync.import_package(out, cfg, project=app.bd_project)
    r = db.load(app.db_id)[1].surveys[-1]
    assert r["memo"] == "고침" and {c: [os.path.basename(p) for p in v] for c, v in EI.by_test(r).items()} == {"SH": [os.path.basename(a)], "PH": [os.path.basename(b)]}
    assert cfg["crack_types"][0]["k"] == "고정불량" and cfg["crack_kinds"] == ["미장", "단부", "이격"]


def test_rename_keeps_member_word():
    from cad_analysis.sched import schedule as SC
    sch, r = [], {"name": "큰보 G1", "mkind": "큰보", "mcode": "G", "mnum": "1", "mname": "G1"}
    e = SC.ensure_from_record(sch, r)
    assert e["kind"] == "girder" and SC.rename(sch, [r], e, "G7")[1] == 1
    assert r["name"] == "큰보 G7" and PR.name_parts3(r) == ("큰보", "G", "7")


def test_dev_sheet_shares_numbers_and_content(app, monkeypatch):
    """전개도와 평면도는 균열번호를 이어 쓰고, 같은 번호 내용은 저장할 때 같이 바뀜"""
    from cad_analysis.survey import record_form as RF
    w = crack(app)
    press(w.sheet, "저장")
    assert app.save_db(name="1F")
    import copy
    top, res = app.db_id, copy.deepcopy(app.res)
    res.surveys = [dict(copy.deepcopy(res.surveys[0]), uid="d1"), dict(copy.deepcopy(res.surveys[0]), uid="d2", id=2, label="5", no=5)]
    res.dev, res.sheet_uid = {"parent_aid": top, "name": "A"}, "dev1"
    dev = db.save(res, None, "전개도", None, project=app.bd_project)
    app._open_db_id(top)
    assert app._sv_crack_next() == 6 and app._sv_crack_missing() == [2, 3, 4]
    app._sv_select(app.res.surveys[0]["id"])
    app._sv_set_field("crack_w", "0.7")
    monkeypatch.setattr(RF, "choose", lambda *a, **k: "all")
    assert app._sv_save_edit() and app.save_db()
    assert {r["uid"]: r["fields"].get("crack_w") for r in db.load(dev)[1].surveys}["d1"] == "0.7"
