"""전경사진 외부/내부 · 한글 사진첩 4가지 구분 · 사진번호 NO.01 시험 (v2.114)"""
import base64
import json
import os
import sqlite3

import pytest

import strsv_util as U
from cad_analysis.common import db, settings
from cad_analysis.link import sync
from cad_analysis.survey import report_out as RO
from cad_analysis.survey import survey as SV

SITE, PRJ = "경부선 동대구역사 정밀안전진단 용역", "경부선 동대구역사(최초 신축부)"


def R(uid, no, purpose, fields, ph=(), **kw):
    return dict(U.rec(uid, no, 3000 * no, 9000), purpose=purpose, name="", fields=fields, photos=list(ph), date="2026-12-24", **kw)


def pack(path):
    ph = lambda k: f"ph_{k:016x}"        # noqa: E731
    recs = [(1, R("v1", 1, "전경사진", {"loc": "정면"}, [ph(1)])),                                 # 구분이 없던 예전 기록 = 외부
            (1, R("v2", 2, "전경사진", {"side": "내부", "room": "시설지부 사무실", "loc": "정면"}, [ph(2)])),
            (1, R("c1", 1, "균열검토", {"ctype": "누수", "leak_w": "2", "leak_l": "2"}, [ph(3), ph(4)], label="1")),
            (1, R("c2", 2, "균열검토", {"ctype": "균열"}, [], label="2")),
            (1, R("e1", 1, "장비조사", {"eq": {"SH": {"no": "1", "v": {}, "ph": [ph(5)]}, "CT": {"no": "1", "v": {}, "ph": [ph(6)]}}}, [ph(5), ph(6)])),
            (2, R("d1", 1, "균열검토", {"ctype": "균열", "crack_w": "0.3", "crack_l": "1.5"}, [ph(7)], label="1"))]
    f = U.make(path, [dict(name="1F 구조평면도", suid="s1", image=U.png()), dict(name="B1", suid="s2", image=U.png())], project=PRJ, recs=recs)
    con = sqlite3.connect(f)
    for (_s, r) in recs:
        for p in r["photos"]:
            k = int(p[3:], 16)
            con.execute("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,?,'')",
                        (p, r["uid"], f"원래이름_{k}.jpg", "image/jpeg", U.png(400 + k, 300) if k % 2 else U.png(300, 400 + k)))
    con.commit()
    con.close()
    return f


@pytest.fixture
def groups(home):
    cfg = settings.load()
    r = sync.import_package(str(pack(home / "a.strsv")), cfg, log=lambda m: None, originals_dir=None, project=PRJ)
    assert not r["failed"]
    P = SV.purposes(cfg)
    out = []
    for aid, nm in db.project_sheets(PRJ):
        out.append((nm, RO.items(db.load(aid)[1], P, ("전경사진", "균열검토", "장비조사"), sheet=nm)))
    return RO.apply_pick(out)


def test_floor_text():
    for a, b in {"1F": "1층", "1F(2)": "1층", "1F-01": "1층", "지상4층 평면도": "4층", "B1F 구조평면도": "지하1층", "지하2층": "지하2층", "RF": "지붕층",
                 "PH1": "옥탑1층", "2~5F": "2~5층", "입면도": "입면도"}.items():
        assert RO.floor_text(a) == b, a
    assert RO.floor_text("구조평면도", "3F") == "3층" and RO.floor_text("", None) == ""


def test_sections_and_numbers(groups):
    assert RO.number_photos(groups) == 3
    S = dict(RO.album_sections(groups, project=PRJ, site=SITE))
    assert list(S) == ["외부전경", "내부전경", "손상현황", "장비조사"]
    row = lambda k: [(c["lab"], c["loc"], c["body"]) for c in S[k]]       # noqa: E731
    assert row("외부전경") == [("위 치", "외부", f"{PRJ} 정면 전경")]
    assert row("내부전경") == [("위 치", "내부", "1층 시설지부 사무실")]
    assert row("손상현황") == [("NO.01", "1층(최초 신축부)", "누수 2.0m X 2.0m"), ("NO.02", "1층(최초 신축부)", "누수 2.0m X 2.0m"),
                           ("NO.03", "지하1층(최초 신축부)", "균열 cw=0.3mm, L=1.5m")]
    assert row("장비조사") == [("위 치", "1층(최초 신축부)", "반발경도 조사 현황"), ("위 치", "1층(최초 신축부)", "도막두께 조사 현황")]
    assert S["장비조사"][0]["board"] == [("현 장 명", SITE), ("조사일시", "26.12.24"), ("조사항목", "반발경도 조사"), ("위    치", "1층")]
    # 구분 글자를 고치면 그대로, 사진 없는 항목 칸 = 규모를 안 적었으면 손상내용만
    S = dict(RO.album_sections(groups, titles={"damage": "외관조사"}, with_nophoto=True))
    assert [(c["lab"], c["body"]) for c in S["외관조사"]][2] == ("-", "균열")


def test_numbers_follow_picked_order(groups):
    first = next(it for it in groups[0][1] if it["desc"] == "누수")["photos"][0]
    g = RO.apply_pick(groups[::-1], photo_off=[first])
    RO.number_photos(g)
    c = dict(RO.album_sections(g))["손상현황"]
    assert [(x["lab"], x["loc"]) for x in c] == [("NO.01", "지하1층"), ("NO.02", "1층")]


def test_excel_same_numbers(groups, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    RO.number_photos(groups)
    dg = RO.damage_groups(groups)
    RO.write_excel(str(tmp_path / "a.xlsx"), dg, log=lambda m: None)
    wb = openpyxl.load_workbook(tmp_path / "a.xlsx")
    got = {ws.title: [[c.value for c in r[RO.XL_PH - 1:]] for r in ws.iter_rows(min_row=2)] for ws in wb if ws.title != "물량집계"}
    assert got == {"1F 구조평면도": [["NO.01", "NO.02"], [None, None]], "B1": [["NO.03"]]}
    assert [r[0].value for r in wb["1F 구조평면도"].iter_rows(min_row=2)] == [1, 2]


def test_album_file(groups, tmp_path):
    docx = pytest.importorskip("docx")
    RO.number_photos(groups)
    f = os.path.join(os.environ.get("STRCAD_SHOT") or str(tmp_path), "album.docx")
    log = []
    assert RO.write_album_docx(f, RO.album_sections(groups, project=PRJ, site=SITE), title=SITE, header="현황조사 사진첩", log=log.append) == 4
    d = docx.Document(f)
    assert [p.text.split("\t")[1] for p in d.paragraphs if "\t" in p.text] == ["<외부전경>", "<내부전경>", "<손상현황>", "<장비조사>"]
    t = d.tables[2]
    assert [t.cell(1, 0).text, t.cell(1, 2).text, t.cell(4, 0).text, t.cell(2, 0).text] == ["NO.01", "NO.02", "NO.03", "내 용"]
    assert not log or "글꼴" in log[0]


def test_window_exports_both(home, tkroot, monkeypatch):
    from cad_analysis.survey import damage_ui as DU
    from test_apps_gui import pump
    from cad_analysis.survey import bdoi_store as BS
    from cad_analysis.survey.bdoi_app import open_project
    openpyxl = pytest.importorskip("openpyxl")
    st = BS.Store(str(home / "bdoi"))
    tid = st.add_task(SITE)
    st.add_project(tid, PRJ)
    app = open_project(tkroot, st, st.tasks()[0], st.projects(tid)[0], "홍길동")
    app.bd_sheet_reg = lambda: None
    pump(app)
    sync.import_package(str(pack(home / "a.strsv")), app.cfg, log=lambda m: None, originals_dir=None, project=app.project)
    aid, nm = db.project_sheets(app.project)[0]
    app.db_id, app.db_name, app.res = aid, nm, db.load(aid)[1]
    out = home / "out"
    out.mkdir()
    said = []
    monkeypatch.setattr(DU.filedialog, "askdirectory", lambda **k: str(out))
    monkeypatch.setattr(DU.messagebox, "showinfo", lambda t, m, **k: said.append(m))
    monkeypatch.setattr(DU.messagebox, "showerror", lambda t, m, **k: pytest.fail(m))
    w = app.damage_report()
    d = w._dr
    assert {k: v.get() for k, v in d["sects"].items()} == dict(RO.SECTIONS)
    d["lb_l"].selection_set(0, "end")
    d["move_sheet"](True)
    d["reload"]()
    assert [it["purpose"] for _n, it in d["st"]["rows"]].count("전경사진") == 2
    pump(app, sec=0.3)
    if os.environ.get("STRCAD_SHOT"):
        from PIL import ImageGrab
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(os.path.join(os.environ["STRCAD_SHOT"], "damage_window.png"))
    # (v2.117) 장비조사 표 탭 — 미리 보고 고치기
    bt, val = d["bt"], lambda b: list(map(str, d["bt"].item(b, "values")))        # noqa: E731
    assert [val(b)[1:7] for b in bt.get_children()] == [["1F 구조평면도", "SH-01", SITE, "26.12.24", "반발경도 조사", "1층"],
                                                        ["1F 구조평면도", "DFT-01", SITE, "26.12.24", "도막두께 조사", "1층"]]
    d["nb"].select(1)
    bt.selection_set("0")
    d["board_set"](("0", "1"), "site", "동대구역사 정밀안전진단")
    d["board_set"](("0",), "place", "1층 내부")
    d["board_set"](("1",), "item", "도막 조사")
    d["board_set"](("1",), "item", "도막두께 조사")                                  # 처음 값과 같으면 표시 지움
    pump(app, sec=0.3)
    assert val("0")[3] == "✎ 동대구역사 정밀안전진단" and val("0")[6] == "✎ 1층 내부" and val("1")[5] == "도막두께 조사"
    if os.environ.get("STRCAD_SHOT"):
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(os.path.join(os.environ["STRCAD_SHOT"], "board_tab.png"))
    bt.see("1")
    d["board_edit"]("1", "date")
    app.root.update()
    ent = [c for c in bt.winfo_children() if c.winfo_class() == "Entry"][0]
    ent.delete(0, "end")
    ent.insert(0, "26.12.25")
    ent.focus_force()
    app.root.update()
    ent.event_generate("<Return>")
    app.root.update()
    assert val("1")[4] == "✎ 26.12.25"
    d["board_toggle"]("0")
    d["reload"]()
    assert [val(b)[0] for b in ("0", "1")] == ["☐", "☑"] and val("1")[4] == "✎ 26.12.25"
    d["board_toggle"]("0")
    d["big"]()
    got = {}
    real = RO.album_sections
    monkeypatch.setattr(RO, "album_sections", lambda *a, **k: got.setdefault("s", real(*a, **k)))
    d["go"]()
    S = dict(got["s"])
    assert S["외부전경"][0]["body"] == f"{PRJ} 정면 전경"                              # 과업명 없이 건물명만
    assert [v for _t, v in S["장비조사"][0]["board"]] == ["동대구역사 정밀안전진단", "26.12.24", "반발경도 조사", "1층 내부"]
    assert S["장비조사"][0]["loc"] == "1층 내부(최초 신축부)" and S["장비조사"][1]["board"][1][1] == "26.12.25"
    # 닫았다 열어도 그대로, 되돌리면 처음 값
    w2 = app.damage_report()
    b2 = w2._dr["bt"]
    assert b2.item("0", "values")[6] == "✎ 1층 내부"
    b2.selection_set("0")
    w2._dr["board_undo"]()
    assert b2.item("0", "values")[3] == SITE and str(b2.item("1", "values")[4]) == "✎ 26.12.25"
    w2.destroy()
    fs = sorted(os.listdir(out))
    assert len(fs) == 2 and said, (fs, said)
    ws = openpyxl.load_workbook(out / next(x for x in fs if x.endswith("xlsx")))
    assert [ws["B1"].cell(2, RO.XL_PH).value, len(ws.sheetnames)] == ["NO.03", 3]
    w.destroy()
    app.root.destroy() if app.root is not tkroot else None


def test_summary_formulas(tmp_path):
    """물량집계: 소계 · 합계는 식 — 엑셀(LibreOffice)로 계산한 값 = 보이는 물량의 합"""
    import shutil
    import subprocess
    import openpyxl
    it = lambda rp, st, q: {"repair": rp, "struct": st, "kind": "length", "F": q, "I": None, "count": 1}      # noqa: E731
    one = [("남동구청-1", [it("표면", 1, 27.704), it("주입", 1, 12.0), it("도장", 1, .234), it("표면", 0, 41.504), it("충전", 0, 31.704)])]
    two = [("1F", [it("표면", 1, 10), it("주입", 1, 2), it("도장", 0, 5)]), ("2F", [it("표면", 1, 1), it("충전", 0, .5)])]
    want = []
    for k, g in enumerate((one, two, [("1F", [it("도장", 0, 3)])])):
        wb = openpyxl.Workbook()
        RO.write_summary(wb, g)
        wb.remove(wb.worksheets[0])
        wb.save(tmp_path / f"s{k}.xlsx")
        want.append(wb.worksheets[0])
    a, b, c = want
    assert (a["D3"].value, a["I4"].value, a["M3"].value, a["N3"].value) == ("=SUM(C3:C3)", "=SUM(H4:H4)", "=SUM(C3:C5)+SUM(H3:H4)", "=SUM(M3:M3)")
    assert (b["D3"].value, b["M3"].value, b["M4"].value, b["N3"].value) == ("=SUM(C3:C4)", "=C3+C5+H3+H5", "=C4+C6+H4+H6", "=SUM(M3:M4)")
    if not shutil.which("soffice"):
        return
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/lo", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path / "o"),
                    *[str(tmp_path / f"s{k}.xlsx") for k in range(3)]], check=True, capture_output=True, timeout=100)
    v = [openpyxl.load_workbook(tmp_path / "o" / f"s{k}.xlsx", data_only=True).worksheets[0] for k in range(3)]
    assert round(v[0]["N3"].value, 6) == 113.13 and round(v[0]["D3"].value, 6) == 27.70                      # 보이는 값끼리 더한 값 (원래 값은 113.146)
    assert (v[1]["D3"].value, v[1]["M3"].value, v[1]["M4"].value, v[1]["N3"].value) == (11, 17, 1.5, 18.5)
    assert (v[2]["D3"].value, v[2]["N3"].value) == (0, 3)


def test_building_name():
    f = RO.building_name
    assert f(f"[{SITE}] {PRJ}", SITE) == f(f"[{SITE}] {PRJ}") == f(f"{SITE} {PRJ}", SITE) == f(PRJ, SITE) == PRJ
    assert f("과업[1차] 본관", "") == "과업[1차] 본관" and f(SITE, SITE) == SITE and f("[A[1]] 본관", "A[1]") == "본관"


def test_rebar_exposure():
    f = lambda **k: dict({"ctype": "철근노출"}, **k)        # noqa: E731
    assert [SV.crack_size(x) for x in (f(rb_b="0.2", rb_d="0.5"), f(rb_d="0.5"), f(rebar_l="500"))] == ["0.2m × 0.5m", "L=0.5m", "L=500mm"]
    res = SV_res([R("a", 1, "균열검토", f(rb_b="0.2", rb_d="0.5", ea="3"), label="1"), R("b", 2, "균열검토", f(rebar_l="500"), label="2")])
    a, b = RO.items(res, SV.DEFAULT_PURPOSES, sheet="1F")
    assert (a["E"], a["F"], a["H"], a["I"], a["J"]) == ("A=", 0.2, "x", 0.5, "m") and abs(a["qty"] - 0.3) < 1e-9 and RO.scale_text(a) == "0.2m X 0.5m"
    assert (b["E"], b["F"], b["qty"]) == ("L=", 0.5, 0.5)


def SV_res(recs):
    from cad_analysis.common.model import AnalysisResult
    r = AnalysisResult.__new__(AnalysisResult)
    r.surveys, r.sketches, r.members = recs, [], []
    r.by_id = lambda: {}
    return r


def dev_pack(path, project):
    """1F · 1F(이름 같음) · 1F 의 전개도 A — 같은 번호 1 (내용 같음) 과 전개도에만 있는 3번"""
    leak = {"ctype": "누수", "leak_w": "2", "leak_l": "1"}
    f = U.make(path, [dict(name="1F", suid="s1", image=U.png()), dict(name="1F", suid="s2", image=U.png()), dict(name="전개도 A", suid="s3", image=U.png())], project=project,
               recs=[(1, R("m1", 1, "균열검토", leak, label="1")), (1, R("m2", 2, "균열검토", {"ctype": "균열"}, label="2")), (2, R("n1", 1, "균열검토", leak, label="1")),
                     (3, R("d1", 1, "균열검토", dict(leak, ea="2"), label="1")), (3, R("d3", 3, "균열검토", {"ctype": "균열", "crack_l": "4"}, label="3"))])
    con = sqlite3.connect(f)
    con.execute("UPDATE sheets SET origin=? WHERE id=3", (json.dumps({"ox": 0, "oy": 0, "cat": "전개도", "dev": {"label": "A", "parent": 1, "X": 5000, "Y": 3000}}),))
    con.commit()
    con.close()
    return f


def test_dev_goes_into_plan(home, tkroot, monkeypatch):
    from cad_analysis.survey import damage_ui as DU, bdoi_store as BS
    from cad_analysis.survey.bdoi_app import open_project
    from test_apps_gui import pump
    openpyxl = pytest.importorskip("openpyxl")
    st = BS.Store(str(home / "bdoi"))
    tid = st.add_task(SITE)
    st.add_project(tid, PRJ)
    app = open_project(tkroot, st, st.tasks()[0], st.projects(tid)[0], "홍길동")
    app.bd_sheet_reg = lambda: None
    pump(app)
    r = sync.import_package(str(dev_pack(home / "d.strsv", PRJ)), app.cfg, log=lambda m: None, originals_dir=None, project=app.project)
    assert not r["failed"]
    ids = [a for a, _n in db.project_sheets(app.project)]
    assert db.dev_parents(app.project) == {ids[2]: ids[0]}
    app.db_id, app.db_name, app.res = ids[2], "전개도 A", db.load(ids[2])[1]          # 전개도를 열어 둔 채로
    out = home / "out"
    out.mkdir()
    monkeypatch.setattr(DU.filedialog, "askdirectory", lambda **k: str(out))
    monkeypatch.setattr(DU.messagebox, "showinfo", lambda *a, **k: None)
    monkeypatch.setattr(DU.messagebox, "showerror", lambda t, m, **k: pytest.fail(m))
    w = app.damage_report()
    d = w._dr
    assert d["chosen"] == [ids[0]] and d["lb_r"].get(0) == "1F  + 전개도 1" and d["lb_l"].get(0, "end") == ("1F(2)",)
    d["lb_l"].selection_set(0, "end")
    d["move_sheet"](True)
    d["reload"]()
    d["go"]()
    wb = openpyxl.load_workbook(out / next(x for x in os.listdir(out) if x.endswith("xlsx")))
    names = [ws.title for ws in wb]
    assert "1F" in names and "1F(2)" in names and len(names) == 3
    rows = lambda n: [[c.value for c in r][:11] for r in wb[n].iter_rows(min_row=2)]       # noqa: E731
    assert [(x[1], x[3], x[10]) for x in rows("1F")] == [("1", "누수", 3), ("2", "균열", None), ("3", "균열", None)]
    assert [(x[1], x[10]) for x in rows("1F(2)")] == [("1", None)]
    w.destroy()


# ------------------------------------------------------------------ 어플
pytest.importorskip("playwright.sync_api")
from test_task_file_app import browser, phone, shot  # noqa: E402,F401


def test_app_side_and_place(browser, tmp_path):  # noqa: F811
    pg = phone(browser)
    f = pack(tmp_path / "a.strsv")
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 2")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); loadSheet(0); S.picklists['하중조사.use'] = ['역무실']; selectRec('v1', true); }")
    pg.wait_for_selector("#form .side2")
    labs = "() => [...document.querySelectorAll('#form .lab')].map((x) => x.textContent)"
    assert pg.evaluate(labs)[:4] == ["용도", "번호", "구분", "위치"]
    assert pg.evaluate("document.querySelector('#form .side2 .on').textContent") == "외부"          # 예전 기록 = 외부
    place = "#form .row:has(> .lab:text-is('위치')) button.val"
    assert pg.inner_text(place) == "정면"
    pg.click("#form .side2 button:has-text('내부')")
    assert pg.inner_text(place) == "선택"
    shot(pg, "app_inner")
    pg.click(place)
    opts = pg.evaluate("[...document.querySelectorAll('#modal .opt')].map((b) => b.textContent)")
    assert set(pg.evaluate("Object.keys(LL_KDS)")) <= set(opts) and "역무실" in opts and "배면" not in opts
    shot(pg, "app_inner_pick")
    pg.click("#modal .opt:text-is('일반 사무실')")
    assert pg.inner_text(place) == "일반 사무실"
    pg.click("#form .side2 button:has-text('외부')")
    assert pg.inner_text(place) == "정면"
    pg.click(place)
    assert "배면" in pg.evaluate("[...document.querySelectorAll('#modal .opt')].map((b) => b.textContent)")
    pg.click("#modal .opt:text-is('배면')")
    shot(pg, "app_outer")
    pg.click("#form .side2 button:has-text('내부')")
    pg.click("#form .btns .ok")
    got = json.loads(pg.evaluate("q(\"SELECT rec FROM surveys WHERE uid='v1'\")[0].rec"))
    assert got["fields"] == {"loc": "배면", "side": "내부", "room": "일반 사무실"}
    assert pg.evaluate("summary(S.recs.find((r) => r.uid === 'v1'))") == "내부 · 일반 사무실" == SV.summary(got, SV.DEFAULT_PURPOSES)
    assert not pg.errs, pg.errs
    pg.context.close()


def test_app_rebar_b_d(browser, tmp_path):  # noqa: F811
    pg = phone(browser)
    f = U.make(tmp_path / "r.strsv", [dict(name="1F", suid="s1", image=U.png())],
               recs=[(1, R("o1", 1, "균열검토", {"ctype": "철근노출", "rebar_l": "500"}, label="1"))])
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'r.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 1")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); loadSheet(0); }")
    assert pg.evaluate("crackSize(S.recs[0].fields)") == "L=500mm"
    pg.evaluate("selectRec('o1', true)")
    pg.wait_for_selector("#form")
    txt = pg.inner_text("#form")
    assert "B(노출폭)" in txt and "D(노출길이)" in txt
    assert pg.evaluate("[S.sel.fields.rb_d, S.sel.fields.rebar_l, crackSize(S.sel.fields)]") == ["0.5", None, "L=0.5m"]
    shot(pg, "app_rebar_old")
    pg.evaluate("() => { closePanel(); crackAdd({ p: [200, 150], m: null }); }")
    pg.click("#modal .opt:has-text('철근노출')")
    pg.click("#modal .bigbtn:has-text('새로 만들기')")
    rows = pg.locator("#modal .sk-numrow:has(input.sk-num)")
    assert [rows.nth(i).locator(".sk-lab").inner_text() for i in (0, 1)] == ["B(노출폭) (m)", "D(노출길이) (m)"]
    rows.nth(0).locator("input").fill("0.2")
    rows.nth(1).locator("input").fill("0.6")
    shot(pg, "app_rebar_new")
    pg.click("#modal .btns .ok")
    got = pg.evaluate("(() => { const r = S.recs.find((x) => x.uid !== 'o1'); return [r.fields.rb_b, r.fields.rb_d, crackSize(r.fields), shortSum(r)]; })()")
    assert got == ["0.2", "0.6", "0.2m × 0.6m", "철근노출 0.2×0.6"]
    assert not pg.errs, pg.errs
    pg.context.close()
