"""(v2.111) 어플에서 돌린 도면 · 축으로 맞춘 축척 → PC 가져오기, 전개도 검측점 → DXF, 부재검측 표시 DS-01"""
import json
import math
import re
import sqlite3

import pytest

import strsv_util as U
from cad_analysis.common import db, settings
from cad_analysis.link import sync
from cad_analysis.survey import prev_report as PR
from cad_analysis.survey import sheets as SH
from cad_analysis.survey import survey as SV

W, H = 40000, 30000
F = {90: lambda x, y: (y, W - x), 180: lambda x, y: (W - x, H - y), 270: lambda x, y: (H - y, x)}


def _sk(path, sks):
    con = sqlite3.connect(path)
    for s in sks:
        con.execute("INSERT OR REPLACE INTO sketches VALUES (?,1,?,0,?)", (s["uid"], s["updated"], json.dumps(s, ensure_ascii=False)))
    con.commit()
    con.close()


def _origin(path, **kw):
    con = sqlite3.connect(path)
    o = json.loads(con.execute("SELECT origin FROM sheets WHERE id=1").fetchone()[0])
    con.execute("UPDATE sheets SET origin=? WHERE id=1", (json.dumps({**o, **kw}),))
    con.commit()
    con.close()


def _pack(path, deg=0, f=1.0, t="2026-12-01T00:00:00.000Z"):
    """어플이 deg 만큼 돌리고(시계 방향) f 배로 축척을 맞춘 조사 파일"""
    from io import BytesIO
    from PIL import Image
    P = (lambda x, y: tuple(v * f for v in F[deg](x, y))) if deg else (lambda x, y: (x * f, y * f))
    im = Image.open(BytesIO(U.png(400, 300))).convert("RGB")
    im.paste((255, 0, 0), (0, 0, 60, 60))                       # 왼쪽 위 = 빨강
    b = BytesIO()
    (im.rotate(-deg, expand=True) if deg else im).save(b, "JPEG", quality=95)
    w, h = (H, W) if deg in (90, 270) else (W, H)
    U.make(path, [dict(name="1F", suid="sh_a", image=b.getvalue(), w=round(w * f), h=round(h * f))], recs=[(1, U.rec("r1", 1, *P(10000, 5000), updated=t))])
    if deg:
        _origin(path, turn=deg)
    ln = lambda *a: [round(v) for v in (*P(a[0], a[1]), *P(a[2], a[3]))]          # noqa: E731
    x = ln(7000, 20000, 7500, 20800)
    side = deg in (90, 270)
    _sk(path, [dict(uid="ax4", kind="axis", text="4", pts=ln(8000, -900, 8000, 30900), updated=t),
               dict(uid="axD", kind="axis", text="D", pts=ln(-900, 9000, 40900, 9000), updated=t),
               dict(uid="c1", kind="column", name="C1", b=800 if side else 500, h=500 if side else 800, updated=t,
                    pts=[min(x[0], x[2]), min(x[1], x[3]), max(x[0], x[2]), max(x[1], x[3])])])
    return str(path)


def _imp(f):
    r = sync.import_package(str(f), settings.load(), log=lambda m: None, originals_dir=None, project="건물A")
    assert not r["failed"]
    ids = db.project_sheets("건물A")
    assert len(ids) == 1
    return ids[0][0], db.load(ids[0][0])[1]


@pytest.mark.parametrize("deg", [90, 180, 270])
def test_import_turned_sheet(home, deg):
    """이미 받은 도면을 어플에서 돌리면 PC 도면도 돌고, 등록한 축 · 부재가 두 개가 되지 않음"""
    from PIL import Image
    _imp(_pack(home / "a.strsv"))
    aid, res = _imp(_pack(home / "b.strsv", deg, t="2026-12-02T00:00:00.000Z"))
    w, h = (H, W) if deg != 180 else (W, H)
    assert res.turn == deg and res.extents == (0, 0, w, h) and tuple(res.bg_rect) == (0, 0, w, h)
    assert (res.surveys[0]["x"], res.surveys[0]["y"]) == F[deg](10000, 5000)
    assert [a["name"] for a in res.axes] == ["4", "D"] and [a["grp"] for a in res.axes] == (["v", "h"] if deg == 180 else ["h", "v"])
    assert math.dist(res.axes[0]["p1"], F[deg](8000, -900)) < 2
    assert len(res.members) == 1
    m = res.members[0]
    assert math.dist(m.center, F[deg](7250, 20400)) < 10
    xs, ys = [p[0] for p in m.polygon], [p[1] for p in m.polygon]
    assert (round(max(xs) - min(xs)), round(max(ys) - min(ys))) == ((500, 800) if deg == 180 else (800, 500))
    with Image.open(res.bg_image) as im:
        assert im.size == ((400, 300) if deg == 180 else (300, 400))
        px = {90: (im.width - 20, 20), 180: (im.width - 20, im.height - 20), 270: (20, im.height - 20)}[deg]
        r, g, _b = im.convert("RGB").getpixel(px)
        assert r > 200 and g < 80
    # 같은 파일을 또 받아도 그대로 · 다시 내보내면 돌린 각도가 같이 감 · 돌리기 전 파일을 받으면 제자리
    assert _imp(home / "b.strsv")[1].surveys[0]["x"] == res.surveys[0]["x"]
    sync.export_package(str(home / "c.strsv"), "건물A", settings.load(), log=lambda m: None)
    con = sqlite3.connect(home / "c.strsv")
    assert json.loads(con.execute("SELECT origin FROM sheets").fetchone()[0])["turn"] == deg
    con.close()
    back = _imp(home / "a.strsv")[1]
    assert back.turn == 0 and (back.surveys[0]["x"], back.surveys[0]["y"]) == (10000, 5000) and back.extents == (0, 0, W, H)


def test_new_sheet_already_turned(home):
    _aid, res = _imp(_pack(home / "a.strsv", 90))
    assert res.turn == 90 and res.extents == (0, 0, H, W) and (res.surveys[0]["x"], res.surveys[0]["y"]) == F[90](10000, 5000)


def test_rescaled_axes_not_doubled(home):
    """축으로 축척을 맞춘 뒤 다시 받아도 축은 그대로 두 개, 새 자리"""
    _imp(_pack(home / "a.strsv"))
    _aid, res = _imp(_pack(home / "b.strsv", f=1.25, t="2026-12-02T00:00:00.000Z"))
    assert [a["name"] for a in res.axes] == ["4", "D"] and round(res.axes[0]["p1"][0]) == 10000


def test_axes_recognized_again(home):
    """어플에서 축을 다시 인식하면(예전 것 지움 + 새로 만듦) PC 축은 두 개가 되지 않음"""
    _imp(_pack(home / "a.strsv"))
    con = sqlite3.connect(home / "a.strsv")
    d = json.loads(con.execute("SELECT data FROM sketches WHERE uid='ax4'").fetchone()[0])
    t = "2026-12-03T00:00:00.000Z"
    con.execute("UPDATE sketches SET deleted=1, updated=? WHERE uid='ax4'", (t,))
    con.commit()
    con.close()
    _sk(home / "a.strsv", [{**d, "uid": "ax4b", "pts": [8010, -900, 8010, 30900], "updated": t}])
    _aid, res = _imp(home / "a.strsv")
    assert sorted(a["name"] for a in res.axes) == ["4", "D"] and next(a for a in res.axes if a["name"] == "4")["p1"][0] == 8010


def test_turn_four_times_and_pdf(home, tmp_path):
    import pypdfium2 as pdfium
    from PIL import Image
    im = Image.new("RGB", (400, 300), "white")
    im.paste((255, 0, 0), (0, 0, 80, 80))
    im.save(tmp_path / "p.pdf")
    res = SH.new_image(None, width_m=40, img=im)
    assert SH.keep_pdf_page(str(tmp_path / "p.pdf"), 0, res.sheet_uid)
    res.surveys = [{"x": 1000.0, "y": 2000.0, "bx": 300.0, "by": 100.0}]
    SH.turn(res, 90)
    src = SH.pdf_source(res)
    assert src and res.surveys[0]["bx"] == 100 and res.surveys[0]["by"] == -300
    r, g, _b = SH.pdf_region(src, (0.8, 0, 1, 0.1), (60, 40)).getpixel((40, 10))        # 오른쪽 위가 빨강
    assert r > 200 and g < 80
    d = pdfium.PdfDocument(src[0])
    pw, ph = d[0].get_size()
    d.close()
    assert ph > pw
    for _ in range(3):
        SH.turn(res, 90)
    assert res.turn == 0 and res.extents == (0, 0, 40000, 30000) and (res.surveys[0]["x"], res.surveys[0]["y"]) == (1000, 2000)


@pytest.mark.parametrize("deg", [90, 180, 270])
def test_prev_overlay_follows(deg):
    ap = lambda T, z: complex(*T[:2]) * z + complex(*T[2:])      # noqa: E731
    ext = (0, 0, W, H)
    T = [1.1, 0.2, 500, -300]
    z = 12000 + 7000j
    pr = {"items": [{"pts": [[1000, 2000, 1500, 2500, 7]]}], "overlays": [{"src": 5, "dst": 7, "T": list(T), "rect": [0, 0, 100, 200]}]}
    assert PR.turn(pr, 7, deg, ext) == 1 and tuple(pr["items"][0]["pts"][0][:2]) == F[deg](1000, 2000)
    q = ap(T, z)
    assert abs(ap(pr["overlays"][0]["T"], z) - complex(*F[deg](q.real, q.imag))) < 1            # 겹쳐진 평면도를 돌림
    pr = {"overlays": [{"src": 5, "dst": 7, "T": list(T), "rect": [0, 0, 1, 1]}]}
    PR.turn(pr, 5, deg, ext)
    assert abs(ap(pr["overlays"][0]["T"], complex(*F[deg](z.real, z.imag))) - q) < 1             # 전차도면을 돌림


def test_dev_points_in_dxf(home):
    """전개도에 찍은 검측점이 DXF 의 그 전개도 자리와 목록 표에 나옴"""
    ezdxf = pytest.importorskip("ezdxf")
    from cad_analysis.survey import survey_dxf
    res = SH.new_blank(30, 20)
    res.surveys = [{"uid": "p", "no": 9, "purpose": "부재검측", "x": 5000, "y": 5000, "fields": {}}]
    P = SV.purposes(settings.load())
    box = {"kind": "free", "color": "#dc2626", "pts": [3000, 3000, 8000, 3000, 8000, 6000, 3000, 6000, 3000, 3000]}
    recs = [{"uid": "d1", "no": 1, "label": "1", "purpose": "균열검토", "x": 4000, "y": 4500, "bx": 600, "by": 600, "fields": {"ctype": "균열"}},
            {"uid": "d2", "no": 2, "purpose": "장비조사", "x": 7000, "y": 5000, "bx": 600, "by": -600, "fields": {"eq": {"DS": {"no": "3", "v": {"mat": "SRC"}}}}},
            {"uid": "d3", "no": 3, "purpose": "균열검토", "x": None, "y": None, "fields": {}}]
    dev = {"label": "A", "X": 5000, "Y": 3000, "base": [3000, 3000]}
    survey_dxf.export(str(home / "a.dxf"), res, P, devs=[(dev, [box], "1F 전개도 A", recs), ({**dev, "label": "B"}, [box], "1F 전개도 B")])
    msp = ezdxf.readfile(home / "a.dxf").modelspace()
    xs = [p for e in msp.query("LWPOLYLINE") if e.dxf.layer == "SK-FREE-CDC2626" for p in e.get_points("xy")]
    top = max(p[1] for p in xs)
    x0 = min(p[0] for p in xs)
    dots = [(c.dxf.center.x, c.dxf.center.y) for c in msp.query("CIRCLE") if c.dxf.layer.startswith("SV-") and c.dxf.center.x > x0 - 1]
    assert any(math.dist(d, (x0 + 1000, top - 1500)) < 1 for d in dots)            # 균열 점 = 전개도 안 같은 자리
    assert any(math.dist(d, (x0 + 4000, top - 1000)) < 1 for d in dots)
    txt = [re.sub(r"\\U\+([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), t.dxf.text) for t in msp.query("TEXT")]
    assert txt.count("DS-03") == 2 and any(t.startswith("전개도 A") for t in txt) and res.surveys[0]["x"] == 5000 and recs[0]["x"] == 4000


def test_ds_mark_has_no_structure():
    for mat in ("RC", "철골", "SRC", None):
        assert SV.eq_labels({"fields": {"eq": {"DS": {"no": "1", "v": {"mat": mat}}}}}) == ["DS-01"]


def test_dxf_layer_rgb_is_screen_color(home):
    """(v2.115) 검측점 레이어 · 목록 표 번호 = 화면 색 RGB 그대로"""
    ezdxf = pytest.importorskip("ezdxf")
    from cad_analysis.survey import survey_dxf
    res = SH.new_blank(30, 20)
    P = {**SV.purposes({}), "추가": {"color": "#db2777", "fields": []}, "검정": {"color": "#111111", "fields": []}}
    res.surveys = [{"uid": p, "no": i, "purpose": p, "x": 2000 * i, "y": 5000, "bx": 600, "by": 600, "fields": {"ctype": "균열"} if p == "균열검토" else {}}
                   for i, p in enumerate(P, 1)]
    survey_dxf.export(str(home / "c.dxf"), res, P)
    doc = ezdxf.readfile(home / "c.dxf")
    rgb = {ly.dxf.name: tuple(ly.rgb) if ly.rgb else None for ly in doc.layers if ly.dxf.name.startswith("SV-")}
    assert rgb["SV-CRACK-CR"] == (220, 38, 38) and rgb["SV-LOAD"] == (15, 118, 110) and rgb["SV-SEC"] == (214, 40, 40)
    assert rgb["SV-ETC"] == (100, 116, 139) and rgb["SV-TABLE"] is None
    assert [rgb[f"SV-U{i}"] for i in (1, 2, 3, 4)] == [(124, 58, 237), (37, 99, 235), (219, 39, 119), None]
    assert doc.layers.get("SV-CRACK-CR").dxf.color == 20                     # RGB 를 모르는 프로그램용 색 번호도 남김
    tab = {tuple(t.rgb) for t in doc.modelspace().query("TEXT") if t.dxf.layer == "SV-TABLE-TXT" and t.rgb}
    assert {(220, 38, 38), (15, 118, 110)} <= tab and not doc.audit().errors
