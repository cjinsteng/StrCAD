"""PC 장비조사 보기 시험 (v2.119) — 어플에서 적은 값 · 메모 · 철근 · 사진이 하나도 빠지지 않는지"""
import csv
import os
import re
import sqlite3

import pytest

import strsv_util as U
from cad_analysis.common import db, settings
from cad_analysis.link import sync
from cad_analysis.survey import equip_ui as EU
from cad_analysis.survey import survey as SV
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401

PRJ = "청사"
ph = lambda k: f"ph_{k:016x}"        # noqa: E731


def pack(path):
    """1F: 시험 여러 개를 적은 검측점 · 번호를 안 붙인 시험 · 시험 없는 사진 / 2F: 도막두께"""
    def R(uid, no, eq, photos=(), **kw):
        return dict(U.rec(uid, no, 5000 * no, 9000), purpose="장비조사", name=kw.pop("name", ""), fields={"eq": eq}, photos=list(photos),
                    inspector="홍길동", date="2026-12-24", **kw)
    e1 = R("e1", 1, {"SH": {"no": "1", "v": {"r": "42", "ang": "-90", "fc": "35.1", "memo": "마감 제거 후\n타격"}, "ph": [ph(1), ph(2)]},
                     "UPV": {"no": "3", "v": {"L": "300, 300", "T": "75, 80", "V": "4, 3.75", "fm": "일본건축학회", "fc": "20.9"}},
                     "DS": {"no": "7", "v": {"mat": "SRC", "sec": "H-400×200×8×13", "stype": "H형강"}, "ph": [ph(3)]},
                     "RC": {"no": "2,3", "v": {"cover": "40"}, "ph": [ph(9)]}},
           [ph(1), ph(2), ph(3), ph(4)], name="보 G1", exist="존재", size_b="400", size_h="700",
           rebar={"상부근|I단": "4-HD22", "하부근|중앙": "3-HD22", "스터럽|중앙": "HD10@200"}, rebar_ok={"상부근|I단": 1},
           notes=[{"t": "text", "text": "추가로 적은 글"}])
    e2 = R("e2", 2, {"CD": {"v": {"d": "35, -, 41", "us": "-, 52, -"}}, "ZZ": {"no": "1", "v": {"new": "9"}}})
    e3 = R("e3", 1, {"CT": {"no": "1", "v": {"t1": "120, 118", "t2": "125, 121", "t3": "122, 119", "t": "122.3, 119.3"}}})
    f = U.make(path, [dict(name="1F 구조평면도", suid="s1", image=U.png(1600, 1200), cat="구조평면도", lv="1F"),
                      dict(name="2F 구조평면도", suid="s2", image=U.png(1600, 1200), cat="구조평면도", lv="2F")], project=PRJ, recs=[(1, e1), (1, e2), (2, e3)])
    con = sqlite3.connect(f)
    for k in (1, 2, 3, 4):
        con.execute("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,?,'')", (ph(k), "e1", f"사진_{k}.jpg", "image/jpeg", U.png(400 + k, 300)))
    con.commit()
    con.close()
    return f


@pytest.fixture
def recs(home):
    r = sync.import_package(str(pack(home / "a.strsv")), settings.load(), log=lambda m: None, originals_dir=None, project=PRJ)
    assert not r["failed"]
    return {s["uid"]: s for aid, _n in db.project_sheets(PRJ) for s in db.load(aid)[1].surveys}


def test_nothing_is_dropped(recs):
    T = {t["lab"]: t for t in EU.tests(recs["e1"])}
    assert list(T) == ["DS-07", "RC-02,03", "SH-01", "UPV-03", "기타"]
    assert T["DS-07"]["vals"] == [("부재유무", "존재"), ("구조", "SRC"), ("부재명", "보 G1"), ("치수", "400×700"), ("형강", "H형강 H-400×200×8×13")]
    assert T["SH-01"]["vals"] == [("평균 반발경도", "42 R"), ("타격 각도", "-90 °"), ("추정 강도", "35.1 MPa")]
    assert T["SH-01"]["memo"] == "마감 제거 후\n타격"
    assert T["UPV-03"]["head"] == ["측점", "전달거리(mm)", "전달시간(μs)", "전달속도(km/s)"]
    assert T["UPV-03"]["rows"] == [["1", "300", "75", "4"], ["2", "300", "80", "3.75"]]
    assert T["UPV-03"]["vals"] == [("추정식", "일본건축학회"), ("추정 강도", "20.9 MPa")]
    assert T["RC-02,03"]["vals"][-1] == ("피복 두께", "40 mm")
    assert T["RC-02,03"]["rebar"] == (["I단", "중앙"], [("상부근", [("4-HD22", True), ("", False)]), ("하부근", [("", False), ("3-HD22", False)]),
                                                      ("스터럽", [("", False), ("HD10@200", False)])])
    assert [len(t["photos"]) for t in T.values()] == [1, 0, 2, 0, 1]          # 시험 없이 찍은 사진도
    assert T["RC-02,03"]["lost"] == 1 and T["SH-01"]["lost"] == 0              # 파일에 없는 사진은 알려 줌
    # 번호를 안 붙인 시험 · 이 PC 가 모르는 새 시험 · 빈 측점
    T = {t["lab"]: t for t in EU.tests(recs["e2"])}
    assert T["CRD (번호 없음)"]["rows"] == [["1", "35", "-"], ["2", "-", "52"], ["3", "41", "-"]]
    assert T["ZZ-01"]["vals"] == [("new", "9")]


def test_csv_has_equip_values(recs, home):
    out = home / "a.csv"
    SV.export_csv(str(out), [recs["e1"]], {}, SV.purposes({}))
    with open(out, encoding="utf-8-sig", newline="") as f:
        cell = next(csv.DictReader(f))["장비조사"]
    for x in ("SH-01", "42 R", "35.1 MPa", "메모: 마감 제거 후 타격", "측점2: 전달거리(mm) 300 / 전달시간(μs) 80", "상부근 I단 4-HD22"):
        assert x in cell, x


def test_same_items_as_app():
    """어플 app.js EQUIP_TYPES 의 시험 · 칸이 PC 목록에 다 있는지 (어플에 칸을 더하면 여기서 걸림)"""
    js = open(os.path.join(os.path.dirname(__file__), "..", "mobile", "js", "app.js"), encoding="utf-8").read()
    body = js[js.index("const EQUIP_TYPES = ["):js.index("const EQUIP_BY =")]
    pc = {c: {k for k, _l, _u in fs} for c, _t, fs in SV.EQUIP_TYPES}
    parts = re.split(r'\n  \{ c: "', body)[1:]
    assert len(parts) == len(pc)
    for p in parts:
        c = p[:p.index('"')]
        rows = re.search(r'rows: \{ nm: "([^"]+)", cols: \[(.*?\])\]', p, re.S)
        cols = re.findall(r'\["(\w+)", "', rows.group(2)) if rows else []
        keys = set(cols) | set(re.findall(r'\["([a-zA-Z]\w*)", "[^"]*", "', p[p.index(" f: ["):]))
        assert keys <= pc[c], (c, keys - pc[c])
        nm, mine = EU.ROWS.get(c, ("", ()))
        assert (rows.group(1) if rows else "") == nm and set(cols) <= set(mine), c


def texts(w):
    out = [str(w.cget("text"))] if "text" in w.keys() else []
    for c in w.winfo_children():
        out += texts(c)
    return out


def test_window_panel_and_tree(bdoi, home):  # noqa: F811
    bdoi.mobile_import(str(pack(home / "a.strsv")))
    wait(bdoi, lambda: bdoi.res is not None and not bdoi.busy, 10)
    pump(bdoi)
    w = bdoi.equip_view()
    pump(bdoi)
    assert w.count.cget("text") == "시험 7건 · 검측점 3곳 · 사진 4장"
    w.kind.set(next(k for k in w.kinds if k.startswith("DFT")))
    w.fill()
    assert [x["rec"]["uid"] for x in w.shown.values()] == ["e3"]
    w.goto()                                                     # 다른 도면(2F)이 열리고 그 검측점이 골라짐
    pump(bdoi)
    assert bdoi.db_name.startswith("2F") and bdoi._sv_current()["uid"] == "e3"
    got = texts(bdoi.sv_form)
    assert "01" in got and "평균 122.3, 119.3㎛" in got          # 오른쪽 입력창은 어플처럼 시험 줄마다 번호 · 값 · 사진
    w.kind.set(w.ALL)
    w.fill()
    w.tv.selection_set(next(i for i, x in w.shown.items() if x["rec"]["uid"] == "e1"))
    w.goto()
    pump(bdoi)
    for got, want in ((texts(bdoi.sv_form), ("42/-90°/35.1MPa", "피복 40mm / 철근 입력", "SRC / 보 G1 / 400×700 / H-400×200×8×13", "사진 2", "✍ 추가로 적은 글", "어플 사진 중 1장이 PC 에 없습니다")), (texts(w.body), ("SH-01", "42 R", "메모  마감 제거 후\n타격", "3.75", "4-HD22", "H형강 H-400×200×8×13", "✍ 추가로 적은 글", "어플 사진 중 1장이 PC 에 없습니다"))):
        for x in want:
            assert x in got, x
    bdoi.bd_works_tab("sv")
    rows = {r[2]: r[4][1] for r in bdoi._bd_rows()}
    assert rows["장비조사"] == 2 and rows["SH"] == 1 and rows["CRD"] == 1
    if os.environ.get("SHOT"):                                   # 화면 그림 (손으로 볼 때만)
        from PIL import ImageGrab
        bdoi.root.deiconify()
        w.withdraw()
        pump(bdoi, sec=1)
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(os.environ["SHOT"] + "_panel.png")
        w.deiconify()
        w.tv.selection_set(next(i for i, x in w.shown.items() if x["t"]["code"] == "UPV"))
        w.lift()
        pump(bdoi, sec=1)
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(os.environ["SHOT"] + "_win.png")
    w.destroy()
