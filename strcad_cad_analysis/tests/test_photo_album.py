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
    d["go"]()
    fs = sorted(os.listdir(out))
    assert len(fs) == 2 and said, (fs, said)
    ws = openpyxl.load_workbook(out / next(x for x in fs if x.endswith("xlsx")))
    assert [ws["B1"].cell(2, RO.XL_PH).value, len(ws.sheetnames)] == ["NO.03", 3]
    w.destroy()
    app.root.destroy() if app.root is not tkroot else None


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
