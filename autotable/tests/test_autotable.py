"""
Auto Table 점검:  python autotable/tests/test_autotable.py   (또는 pytest)
  · 철근 표기 정리
  · 보/기둥/벽/슬래브 DXF 내보내기 → 다시 가져오기 = 같은 값
  · 엑셀/TXT 내보내기 → 다시 가져오기
  · MIDAS 형(위치 I/M/J) 텍스트 표
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from at_core import model as M  # noqa: E402
from at_core import table_io as TI  # noqa: E402
from at_core.dxf_read import import_dxf  # noqa: E402
from at_core.dxf_write import default_template, export_dxf, plan_beam_sheets  # noqa: E402

BEAMS = [
    dict(name="-1G1", b="350", h="650", slab="200", kind="양단/중앙", e_top="-", e_bot="2-D19", e_stir="D10@250",
         m_top="-", m_bot="4-D19", m_stir="D10@300"),
    dict(name="-1G6", b="450", h="700", slab="200", kind="전단면", e_top="3-D22", e_bot="8-D19", e_stir="D10@200"),
    dict(name="RG12", b="450", h="2550", slab="200", kind="양단/중앙", e_top="-", e_bot="2-D19", e_stir="D10@150",
         m_top="-", m_bot="3-D19", m_stir="D10@200"),
    dict(name="2G3", b="500", h="800", slab="150", kind="외단/중앙/내단", e_top="5/2-HD22", e_bot="3-HD22", e_stir="HD10@150",
         m_top="3-HD22", m_bot="5-HD22", m_stir="HD10@200", j_top="6/2-HD22", j_bot="3-HD22", j_stir="HD10@150"),
] + [dict(name=f"B{i}", b="300", h="600", slab="150", kind="양단/중앙", e_top="3-D19", e_bot="3-D19", e_stir="D10@200",
          m_top="2-D19", m_bot="4-D19", m_stir="D10@250") for i in range(1, 13)]


def _full(mtype, rows):
    out = []
    for r in rows:
        x = M.new_row(mtype)
        x.update(r)
        out.append(x)
    return out


def test_normalize():
    assert M.norm_rebar("3-22") == "3-D22"
    assert M.norm_rebar("4d19", "HD") == "4-D19"
    assert M.norm_rebar("5/2-22", "UHD") == "5/2-UHD22"
    assert M.norm_rebar("D22-4") == "4-D22"
    assert M.norm_stir("10@200", "SHD") == "SHD10@200"
    assert M.norm_stir("2-10-150") == "2-D10@150"
    assert M.norm_spacing("10,13@300") == "D10,D13@300"
    assert M.swap_prefix("4-D19", "rebar", "UHD") == "4-UHD19"
    assert M.next_name("RG9") == "RG10"


def _cmp(mtype, a, b, skip=()):
    assert len(a) == len(b), (len(a), len(b))
    for x, y in zip(a, b):
        for c in M.cols(mtype):
            if c.key in skip or M.disabled(mtype, x, c.key):
                continue
            assert (x.get(c.key) or "") == (y.get(c.key) or ""), (x["name"], c.key, x.get(c.key), y.get(c.key))


def test_beam_dxf_roundtrip():
    assert os.path.isfile(default_template())
    rows = _full("beam", BEAMS)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "b.dxf")
        n = export_dxf(p, "beam", rows, opts={"drawing_no": "S-201", "notes": ["1. 테스트"]}, log=lambda *a: None)
        assert n == 2
        res, warn, meta = import_dxf(p, log=lambda *a: None)
        _cmp("beam", rows, res["beam"], skip=("note", "drawn", "floor", "src"))
        assert meta["drawing_no"] == "S-201"
        assert meta["notes"] == ["1. 테스트"]


def test_column_dxf_roundtrip():
    rows = _full("column", [dict(name=f"C{i}", floor="", b="600", h="700", shape="사각", main="12-D22", hoop_e="D10@150",
                                 hoop_m="D10@300") for i in range(1, 6)])
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "c.dxf")
        export_dxf(p, "column", rows, log=lambda *a: None)
        res, _, _ = import_dxf(p, "column", log=lambda *a: None)
        got = res["column"]
        assert [r["name"] for r in got] == [r["name"] for r in rows]
        assert all(r["main"] == "12-D22" and r["b"] == "600" and r["h"] == "700" for r in got)


def test_table_dxf_export():
    walls = _full("wall", [dict(name=f"W{i}", t="250", vert="D13@200", horz="D10@250") for i in range(1, 4)])
    slabs = _full("slab", [dict(name=f"S{i}", t="150", x_te="D10@200", y_bm="D10@300") for i in range(1, 4)])
    with tempfile.TemporaryDirectory() as d:
        for t, r in (("wall", walls), ("slab", slabs)):
            p = os.path.join(d, t + ".dxf")
            export_dxf(p, t, r, log=lambda *a: None)
            res, _, _ = import_dxf(p, t, log=lambda *a: None)
            assert [x["name"] for x in res[t]] == [x["name"] for x in r], res


def test_excel_txt_roundtrip():
    P = M.Project()
    P.rows["beam"] = _full("beam", BEAMS)
    P.rows["slab"] = _full("slab", [dict(name="S1", t="150", kind="2방향", x_te="D10@200")])
    with tempfile.TemporaryDirectory() as d:
        for f, fn in (("p.xlsx", TI.export_excel), ("p.txt", TI.export_txt)):
            p = os.path.join(d, f)
            fn(p, P)
            own = TI.own_format(TI.read_grids(p))
            _cmp("beam", P.rows["beam"], own["beam"])
            assert own["slab"][0]["x_te"] == "D10@200"


def test_midas_long():
    txt = ("  MEMB   SECT   Bc     Hc    POS     TOP REBAR    BOT REBAR    STIRRUPS\n"
           "  101    2G1    400    700   I       4-D22        3-D22        2-D10 @150\n"
           "  101    2G1    400    700   MID     3-D22        4-D22        2-D10 @200\n"
           "  101    2G1    400    700   J       4-D22        3-D22        2-D10 @150\n"
           "  102    2G2    350    600   I       3-D19        3-D19        2-D10 @200\n")
    g = TI.split_text(txt)
    h, hdr, mp, lf = TI.detect_header(g, "beam")
    assert lf and mp["name"] == 1
    rows = TI.apply_mapping(g, h, mp, "beam", lf)
    assert rows[0]["kind"] == "양단/중앙" and rows[0]["m_bot"] == "4-D22" and rows[0]["e_stir"] == "2-D10@150"
    assert rows[1]["kind"] == "전단면"


MGT = """*REBAR-BEAM    ; Modify Beam Rebar Data
; iSEC, iSUBSEC, SBARNAME, DT, DB, CRACK, iDEFLEC, SIDEBAR, iSIDENUM, STIRNAME, SKINNAME, bSAMETOPBOT, bSAMEIMJ, bSAMELAYER ; line 1
  201,    0, D10, 0.0762, 0.0762, 0, 0, , 0, , , YES, YES, YES
       0, 6, 2, D25, D25,   0, 5, 0, D25, D25,   0.15, 2, 0
       0, 5, 0, D25, D25,   0, 6, 2, D25, D25,   0.2, 2, 0
       0, 6, 2, D25, D25,   0, 5, 0, D25, D25,   0.15, 2, 0
  205,    0, D10, 0.0762, 0.0762, 0, 0, , 0, , , YES, YES, YES
       0, 4, 2, D25, D22,   0, 4, 2, D25, D25,   0.15, 3, 0
       0, 4, 2, D25, D22,   0, 4, 2, D25, D25,   0.15, 3, 0
       0, 4, 2, D25, D22,   0, 4, 2, D25, D25,   0.15, 3, 0
"""


def test_midas_mgt():
    assert TI.is_mgt(MGT)
    rows, warn = TI.parse_mgt(MGT)
    a, b = rows
    assert (a["name"], a["kind"], a["e_top"], a["e_bot"], a["e_stir"]) == ("201", "양단/중앙", "6/2-D25", "5-D25", "D10@150")
    assert (a["m_top"], a["m_bot"], a["m_stir"]) == ("5-D25", "6/2-D25", "D10@200")
    assert (b["kind"], b["e_top"], b["e_stir"]) == ("전단면", "4-D25/2-D22", "3-D10@150")
    assert M.parse_rebar(b["e_top"])["total"] == 6
    sec = "*UNIT\n   KN, M, KJ, C\n*SECTION\n   201, DBUSER, 2G1, CC, 0, 0, 0, 0, 0, 0, YES, NO, SB, 2, 0.7, 0.4, 0, 0\n"
    rows, _ = TI.parse_mgt(sec + MGT)
    assert (rows[0]["name"], rows[0]["b"], rows[0]["h"]) == ("2G1", "400", "700")


def test_drawn_layers():
    """글자 6-D19 + 그림 4/2 → 4/2-D19, 다르면 표시."""
    r = _full("beam", [dict(name="G1", kind="양단/중앙", e_bot="2-D19", m_bot="6-D19")])[0]
    r["drawn"] = M.drawn_format({"e_bot": (2, 0), "m_bot": (4, 2)})
    assert M.apply_drawn(r) == [] and r["m_bot"] == "4/2-D19" and M.drawn_label(r) == "✓ 일치"
    r["m_bot"] = "5-D19"
    assert [k for k, _ in M.drawn_issues(r)] == ["m_bot"] and M.drawn_label(r).startswith("≠")
    rows = _full("beam", BEAMS)
    rows[0]["m_bot"] = "4/2-D19"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "b.dxf")
        export_dxf(p, "beam", rows, opts={"layer_text": "total"}, log=lambda *a: None)
        res, warn, _ = import_dxf(p, log=lambda *a: None)
        g = res["beam"][0]
        assert g["m_bot"] == "4/2-D19" and M.drawn_label(g) == "✓ 일치", (g["m_bot"], g.get("drawn"))
        assert all(M.drawn_label(x) == "✓ 일치" for x in res["beam"] if x.get("drawn"))


def test_deep_beam_bands():
    """깊은 보 단은 늘리고(1:1), 시트에 넣으려 보통 단을 줄임 — 예제 도면 시트 3·4 와 같은 구성."""
    mk = lambda n, h: dict(name=n, b="450", h=str(h), kind="전단면")
    rows = [mk(f"A{i}", 800) for i in range(9)] + [mk("D1", 1950), mk("D2", 1800), mk("D3", 2550),
                                                   mk("D4", 2750), mk("D5", 2600), mk("D6", 1400),
                                                   mk("N1", 1100), mk("N2", 800), mk("N3", 900),
                                                   mk("N4", 950), mk("N5", 800), mk("N6", 800),
                                                   mk("N7", 800), mk("N8", 900), mk("N9", 650),
                                                   mk("N10", 650), mk("D7", 2700), mk("D8", 2550), mk("N11", 850)]
    plan = plan_beam_sheets(rows)
    hs = [[round(h) for bm, h in sh if bm] for sh in plan]
    assert hs == [[2674, 2674, 2674], [3574, 3574, 2674], [2374, 2374, 3574, 2374]], hs


def _recog(kind, mtype):
    import make_samples as MS
    from at_core.drawing import Drawing
    from at_core.recognize import recognize
    with tempfile.TemporaryDirectory() as d:
        p = getattr(MS, kind)(os.path.join(d, kind + ".dxf"))
        dr = Drawing.load(p, log=lambda *a: None)
        return recognize(dr, mtype, dr.bounds, log=lambda *a: None)


def test_column_cards_a():
    """C1 모양: 부호 아래 (-1~5F), 왼쪽 층 구간 3~RF, 단면 아래 주근·대근·대근. C2 는 층 구간 2개 → 2행"""
    rows, _ = _recog("columns_a", "column")
    got = [(r["name"], r["floor"], r["b"], r["h"], r["main"], r["hoop_e"], r["hoop_m"], r["arr"]) for r in rows]
    assert got == [("C1", "3~RF", "500", "500", "12-HD22", "HD10@300", "HD10@900", "4×4"),
                   ("C2", "3~RF", "500", "500", "12-HD22", "HD10@300", "HD10@600", "4×4"),
                   ("C2", "-1~2F", "600", "600", "16-HD22", "HD10@150", "HD10@300", "5×5")], got
    assert all(r["src"] and M.drawn_label(r, "column") == "✓ 일치" for r in rows)


def test_column_cards_b():
    """-2C2 모양: 단면 아래 '지하 2층' · 주근 · 대근 · '-'"""
    rows, _ = _recog("columns_b", "column")
    got = [(r["name"], r["floor"], r["b"], r["main"], r["hoop_m"], r["arr"]) for r in rows]
    assert got == [("-2C2", "지하2층", "600", "16-D19", "D10@250", "5×5"),
                   ("-1C3", "지하1층", "500", "12-D22", "D10@300", "4×4")], got


def test_beam_spaced_zone_and_layers():
    """-3G1A: '중 앙 부' 띄어쓰기, 줄 이름 없음, 단부 상부 9-HD25 = 그림 6+3 → 6/3-HD25, 층 B3"""
    rows, _ = _recog("beam_c", "beam")
    r = rows[0]
    assert (r["name"], r["floor"], r["kind"], r["b"], r["h"]) == ("-3G1A", "B3", "양단/중앙", "500", "800")
    assert (r["e_top"], r["e_bot"], r["e_stir"], r["m_top"], r["m_bot"], r["m_stir"]) == \
        ("6/3-HD25", "3-HD25", "HD10@125", "3-HD25", "6-HD25", "HD10@300")
    assert M.drawn_label(r) == "✓ 일치"


def test_beam_int_ext_center_multi_name():
    """1G2,1G3: 두 부호 → 2행, INT.END+EXT.END 한 단면 = 양단부, CENTER = 중앙부, 그림과 다른 칸 표시"""
    rows, warn = _recog("beam_d", "beam")
    assert [r["name"] for r in rows] == ["1G2", "1G3"] and all(r["floor"] == "1F" for r in rows)
    r = rows[0]
    assert (r["kind"], r["e_top"], r["e_bot"], r["m_top"], r["m_bot"], r["m_stir"]) == \
        ("양단/중앙", "6/6-HD22", "4-HD22", "4-HD22", "12-HD22", "HD13@150")
    assert [k for k, _ in M.drawn_issues(r)] == ["m_bot"]          # 시험 도면은 중앙 하부를 6개만 그림


def test_floor_from_name():
    assert [M.floor_from_name(n) for n in ("-3G1A", "1G2", "RG1", "-2C2", "C1", "B1G1")] == ["B3", "1F", "RF", "B2", "", "B1"]


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("OK", k)
