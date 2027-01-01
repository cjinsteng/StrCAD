"""PC 에서 도면 돌리기 — 저장된 도면 · PDF 여는 창 · 돌리기 전에 내보낸 어플 자료 합치기"""
import json
import math
import sqlite3

import pytest

import strsv_util as U
from cad_analysis.common import db, settings
from cad_analysis.common.model import CoordSystem
from cad_analysis.link import sync
from cad_analysis.recog import pdf_vector as PV
from cad_analysis.survey import sheet_turn as TN
from cad_analysis.survey import sheets as SH
from test_sheet_turn import F, H, W, _imp, _pack

rl = pytest.importorskip("reportlab.pdfgen.canvas")
DEGS = [90, 180, 270]


def _page(path, n=1):
    """가로 A4: 왼쪽 위에 빨간 칸, 축선 하나, 글자 하나"""
    c = rl.Canvas(str(path), pagesize=(842, 595))
    for k in range(n):
        c.setFillColorRGB(1, 0, 0)
        c.rect(0, 535, 60, 60, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.line(200, 100, 200, 500)
        c.drawString(300, 200, f"2G{k + 1}")
        c.showPage()
    c.save()
    return str(path)


def _red(im, deg):
    w, h = im.size
    x, y = {0: (.02, .02), 90: (.98, .02), 180: (.98, .98), 270: (.02, .98)}[deg]
    r, g, _b = im.convert("RGB").getpixel((int(w * x), int(h * y)))
    return r > 200 and g < 80


@pytest.mark.parametrize("deg", DEGS)
def test_turn_sheet(home, deg):
    """검측점 · 좌표계 · 전차 위치 · 일람표 칸이 그림과 같이 돌고, 반대로 돌리면 제자리"""
    from PIL import Image
    aid, res = _imp(_pack(home / "a.strsv"))
    db.save(res, CoordSystem(1000, 2000, 10), "1F", aid, project="건물A")
    info = db.project_info("건물A")
    info["prev_report"] = {"items": [{"key": "1", "pts": [[1000, 2000, 1500, 2500, aid]]}]}
    info["schedule"] = {"x": [{"code": "G1", "aid": aid, "box": [100, 200, 300, 600], "rect": [0, 0, W, H]}]}
    db.save_project_info("건물A", info)
    assert TN.turn_sheet(aid, deg)["prev"] == 1
    _n, r, cs = db.load(aid)
    i = db.project_info("건물A")
    assert r.turn == deg and r.turn_old == [0] and (r.surveys[0]["x"], r.surveys[0]["y"]) == F[deg](10000, 5000)
    assert (cs.x0, cs.y0) == F[deg](1000, 2000) and math.isclose((cs.rot + deg) % 360, 10)
    assert tuple(i["prev_report"]["items"][0]["pts"][0][:2]) == F[deg](1000, 2000)
    b, (ax, ay), (bx, by) = i["schedule"]["x"][0]["box"], F[deg](100, 200), F[deg](300, 600)
    assert b == [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]
    with Image.open(r.bg_image) as im:
        assert _red(im, deg)
    TN.turn_sheet(aid, 360 - deg)
    _n, r, cs = db.load(aid)
    assert r.turn == 0 and r.turn_old == [] and (r.surveys[0]["x"], r.surveys[0]["y"]) == (10000, 5000) and round(cs.rot, 6) == 10
    assert db.project_info("건물A")["schedule"]["x"][0]["box"] == [100, 200, 300, 600]


@pytest.mark.parametrize("deg", DEGS)
def test_old_phone_file_keeps_pc_turn(home, deg):
    """PC 에서 돌린 뒤, 돌리기 전에 내보낸 어플 자료를 받아도 PC 방향 그대로 · 새 검측점은 돌린 자리에"""
    aid, _r = _imp(_pack(home / "a.strsv"))
    info = db.project_info("건물A")
    info["prev_report"] = {"items": [{"key": "1", "pts": [[1000, 2000, 1500, 2500, aid]]}], "photos": [{"uid": "p1"}]}
    db.save_project_info("건물A", info)
    TN.turn_sheet(aid, deg)
    bg = db.load(aid)[1].bg_image
    _pack(home / "b.strsv", t="2026-12-02T00:00:00.000Z")
    con = sqlite3.connect(home / "b.strsv")
    con.execute("INSERT INTO surveys SELECT 'r2', sheet_id, updated, 0, ? FROM surveys WHERE uid='r1'", (json.dumps(U.rec("r2", 2, 3000, 4000)),))
    con.execute("UPDATE sheets SET analysis_id=?", (aid,))
    con.execute("INSERT OR REPLACE INTO meta VALUES ('prev_marks', ?)", (json.dumps({"p1": {"aid": aid, "x": 7000, "y": 8000}}),))
    con.commit()
    con.close()
    _a, r = _imp(home / "b.strsv")
    assert r.turn == deg and r.bg_image == bg and r.extents == ((0, 0, H, W) if deg != 180 else (0, 0, W, H))
    assert [(s["x"], s["y"]) for s in r.surveys] == [F[deg](10000, 5000), F[deg](3000, 4000)]
    assert len(r.axes) == 2 and math.dist(r.axes[0]["p1"], F[deg](8000, -900)) < 2 and len(r.members) == 1
    pr = db.project_info("건물A")["prev_report"]
    assert tuple(pr["photos"][0]["pos"][:2]) == F[deg](7000, 8000) and tuple(pr["items"][0]["pts"][0][:2]) == F[deg](1000, 2000)
    # 돌린 뒤 내보낸 것을 어플에서 더 돌리면 그때는 어플 방향으로
    sync.export_package(str(home / "c.strsv"), "건물A", settings.load(), log=lambda m: None)
    con = sqlite3.connect(home / "c.strsv")
    o = json.loads(con.execute("SELECT origin FROM sheets").fetchone()[0])
    con.close()
    assert o["turn"] == deg


def test_phone_turn_wins_when_new(home):
    aid, _r = _imp(_pack(home / "a.strsv"))
    TN.turn_sheet(aid, 90)
    _a, r = _imp(_pack(home / "b.strsv", 180, t="2026-12-02T00:00:00.000Z"))
    assert r.turn == 180 and r.turn_old == [] and (r.surveys[0]["x"], r.surveys[0]["y"]) == F[180](10000, 5000)


@pytest.mark.parametrize("deg", [0] + DEGS)
def test_pdf_lines_follow(home, tmp_path, deg):
    """원본 PDF 에서 다시 읽은 선 · 글자(축 읽기)가 돌린 그림과 같은 자리"""
    from cad_analysis.recog.pdf_plan import pdf_words
    from cad_analysis.recog.region import crop
    src = _page(tmp_path / "a.pdf")
    dd = PV.load_pdf_vector(src, 0, 100, log=lambda *a: None, min_paths=1)[0]
    res = SH.new_image(None, width_m=842 * PV.PT_MM / 10, img=__import__("PIL.Image").Image.new("RGB", (842, 595), "white"))
    res.source_file, res.pdf_page, res.region = src, 0, tuple(res.extents)
    SH.keep_pdf_page(src, 0, res.sheet_uid)
    SH.turn(res, deg)
    sub = SH.turn_drawing(crop(dd, SH.orig_rect(res)), res)
    ws, size = pdf_words(*SH.pdf_source(res))
    t = next(t for ld in sub.layers.values() for t in ld.texts)
    k = res.extents[2] / size[0]
    at = [sum(w[i] for w in ws) / len(ws) * k for i in (1, 2)]             # 누운 글자는 한 자씩 나뉨 → 가운데로 비교
    assert sorted("".join(w[0] for w in ws)) == ["1", "2", "G"] and math.dist(at, (t.x, t.y)) < 300
    s = max((s for ld in sub.layers.values() for s in ld.segments), key=lambda s: s.length)
    assert (abs(s.x1 - s.x2) < 1) == (deg % 180 == 0)


def test_refuse(home):
    res = SH.new_blank(10, 10)
    assert TN.why(res) == ""
    res.dev = {"label": "A"}
    assert "전개도" in TN.why(res)
    res = SH.new_blank(10, 10)
    res.kind, res.source_file = "struct", "a.dxf"
    assert "CAD" in TN.why(res)
