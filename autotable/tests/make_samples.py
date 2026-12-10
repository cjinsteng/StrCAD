"""
시험용 일람표 DXF 만들기 — 사용자 화면 예시 4가지 모양
  · 기둥 A : C1 (부호 아래 '(-1~5F)', 왼쪽 '3~RF', 단면 아래 주근·대근·대근)   C2 는 층 구간 2개
  · 기둥 B : -2C2 (단면 아래 '지하 2층' · 주근 · 대근 · '-')
  · 보 C   : -3G1A (양단부 · '중 앙 부', 줄 이름 없음, 단부 상부 9-HD25 = 그림 6+3)
  · 보 D   : 1G2,1G3 (INT.END · EXT.END 가 한 단면 위, CENTER)
python autotable/tests/make_samples.py [출력폴더]
"""
import math
import os
import sys

import ezdxf


def _doc():
    d = ezdxf.new("R2010", setup=True)
    for n, c in (("TXT", 3), ("SEC", 1), ("BAR", 2), ("DIM", 7), ("GRID", 1), ("FRAME", 4)):
        d.layers.add(n, color=c)
    return d


def _t(msp, s, x, y, h, rot=0):
    from ezdxf.enums import TextEntityAlignment
    t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": "TXT"})
    t.set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)


def _rect(msp, x0, y0, x1, y1, layer="SEC"):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def _bar(msp, x, y, r=18):
    p = msp.add_lwpolyline([(x - r / 2, y, 0, 0, 1), (x + r / 2, y, 0, 0, 1)], format="xyseb", close=True,
                           dxfattribs={"layer": "BAR"})
    p.dxf.const_width = r


def _dim(msp, p1, p2, base, angle):
    msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle="Standard",
                       override={"dimtxt": 60, "dimasz": 30, "dimexo": 20, "dimgap": 15},
                       dxfattribs={"layer": "DIM"}).render()


def _col_section(msp, cx, cy, B, D, nx, ny, dim_below=True):
    _rect(msp, cx - B / 2, cy - D / 2, cx + B / 2, cy + D / 2)
    _rect(msp, cx - B / 2 + 40, cy - D / 2 + 40, cx + B / 2 - 40, cy + D / 2 - 40, "BAR")
    ins = 70
    xs = [cx - B / 2 + ins + i * (B - 2 * ins) / (nx - 1) for i in range(nx)]
    ys = [cy - D / 2 + ins + i * (D - 2 * ins) / (ny - 1) for i in range(ny)]
    pts = {(round(x, 1), round(ys[0], 1)) for x in xs} | {(round(x, 1), round(ys[-1], 1)) for x in xs}
    pts |= {(round(xs[0], 1), round(y, 1)) for y in ys} | {(round(xs[-1], 1), round(y, 1)) for y in ys}
    for x, y in pts:
        _bar(msp, x, y)
    if dim_below:
        _dim(msp, (cx - B / 2, cy - D / 2), (cx + B / 2, cy - D / 2), (cx, cy - D / 2 - 350), 0)
        _dim(msp, (cx + B / 2, cy - D / 2), (cx + B / 2, cy + D / 2), (cx + B / 2 + 350, cy), 90)
    else:
        _dim(msp, (cx - B / 2, cy + D / 2), (cx + B / 2, cy + D / 2), (cx, cy + D / 2 + 350), 0)
        _dim(msp, (cx - B / 2, cy - D / 2), (cx - B / 2, cy + D / 2), (cx - B / 2 - 350, cy), 90)
    return len(pts)


def columns_a(path):
    """C1 모양 (GRID 선, 층 구간이 왼쪽 칸)"""
    d = _doc()
    m = d.modelspace()
    for k, (name, head, groups) in enumerate((
            ("C1", "( -1~5F)", [("3~RF", 500, 500, 4, 4, ["12 - HD22", "HD10 @ 300", "HD10 @ 900"])]),
            ("C2", "( -1~RF)", [("3~RF", 500, 500, 4, 4, ["12 - HD22", "HD10 @ 300", "HD10 @ 600"]),
                                ("-1~2F", 600, 600, 5, 5, ["16 - HD22", "HD10 @ 150", "HD10 @ 300"])]))):
        ox = k * 3000
        top = 8000
        _rect(m, ox, 0, ox + 2900, top, "FRAME")
        m.add_line((ox, top - 700), (ox + 2900, top - 700), dxfattribs={"layer": "FRAME"})
        _t(m, name, ox + 1500, top - 280, 250)
        _t(m, head, ox + 1500, top - 560, 110)
        y = top - 700
        for fl, B, D, nx, ny, vals in groups:
            m.add_line((ox + 450, y), (ox + 450, y - 3500), dxfattribs={"layer": "FRAME"})
            cy = y - 1300
            _t(m, fl, ox + 225, cy, 180)
            _col_section(m, ox + 1500, cy, B, D, nx, ny, dim_below=True)
            m.add_line((ox + 1500, cy - 900), (ox + 1500, cy + 900), dxfattribs={"layer": "GRID"})
            _t(m, "GRID", ox + 1500, cy + 1000, 80)
            vy = y - 2600
            for v in vals:
                _t(m, v, ox + 1650, vy, 110)
                m.add_line((ox + 450, vy - 150), (ox + 2900, vy - 150), dxfattribs={"layer": "FRAME"})
                vy -= 300
            y -= 3550
    d.saveas(path)
    return path


def columns_b(path):
    """-2C2 모양 (층이 값 줄)"""
    d = _doc()
    m = d.modelspace()
    for k, (name, fl, n, nx, B, main, hoop) in enumerate((("-2C2", "지하 2층", 16, 5, 600, "16-D19", "D10@250"),
                                                           ("-1C3", "지하 1층", 12, 4, 500, "12-D22", "D10@300"))):
        ox = k * 2200
        _rect(m, ox, 0, ox + 2100, 5200, "FRAME")
        _t(m, name, ox + 1050, 4900, 200)
        _col_section(m, ox + 1050, 3100, B, B, nx, nx, dim_below=False)
        _t(m, str(nx), ox + 1050 + B / 2 + 90, 3100, 50)
        for j, v in enumerate((fl, main, hoop, "-")):
            _t(m, v, ox + 1050, 1700 - j * 330, 120)
    d.saveas(path)
    return path


def _beam_section(m, cx, cy, B, H, top1, top2, bot):
    _rect(m, cx - B / 2, cy - H / 2, cx + B / 2, cy + H / 2)
    m.add_line((cx - B / 2 - 150, cy + H / 2), (cx + B / 2 + 150, cy + H / 2), dxfattribs={"layer": "SEC"})
    m.add_line((cx - B / 2 - 150, cy + H / 2 - 150), (cx - B / 2, cy + H / 2 - 150), dxfattribs={"layer": "SEC"})
    m.add_line((cx + B / 2, cy + H / 2 - 150), (cx + B / 2 + 150, cy + H / 2 - 150), dxfattribs={"layer": "SEC"})
    ins = 70

    def row(n, y):
        for i in range(n):
            _bar(m, cx - B / 2 + ins + i * (B - 2 * ins) / max(1, n - 1), y)
    row(top1, cy + H / 2 - ins)
    if top2:
        row(top2, cy + H / 2 - ins - 90)
    row(bot, cy - H / 2 + ins)
    _dim(m, (cx - B / 2, cy + H / 2), (cx + B / 2, cy + H / 2), (cx, cy + H / 2 + 400), 0)
    _dim(m, (cx - B / 2, cy - H / 2), (cx - B / 2, cy + H / 2), (cx - B / 2 - 300, cy), 90)


def beam_c(path):
    """-3G1A 모양: 양단부 · '중 앙 부', 값 줄 이름 없음"""
    d = _doc()
    m = d.modelspace()
    _rect(m, 0, 0, 3700, 5100, "FRAME")
    _t(m, "-3G1A", 1850, 4850, 160)
    _t(m, "양단부", 620, 4450, 90)
    _t(m, "중 앙 부", 1850, 4450, 90)
    _beam_section(m, 650, 3300, 500, 800, 6, 3, 3)
    _t(m, "6", 650 + 330, 3300 + 330, 50)
    _t(m, "3", 650 + 330, 3300 + 240, 50)
    _beam_section(m, 1880, 3300, 500, 800, 3, 0, 6)
    for j, (a, b) in enumerate((("9-HD25", "3-HD25"), ("3-HD25", "6-HD25"), ("HD10@125", "HD10@300"))):
        _t(m, a, 620, 1900 - j * 330, 90)
        _t(m, b, 1850, 1900 - j * 330, 90)
    d.saveas(path)
    return path


def beam_d(path):
    """1G2,1G3 모양: INT.END · EXT.END 한 단면, CENTER"""
    d = _doc()
    m = d.modelspace()
    _rect(m, 0, 0, 3400, 5300, "FRAME")
    _t(m, "1G2,1G3", 1700, 4900, 220)
    for s, x in (("INT.END", 560), ("EXT.END", 1040), ("CENTER", 1800)):
        _t(m, s, x, 4300, 90)
        _rect(m, x - 220, 4230, x + 220, 4370, "TXT")
    _beam_section(m, 800, 3300, 500, 700, 6, 6, 4)
    _beam_section(m, 1800, 3300, 500, 700, 4, 0, 6)
    for j, (a, b) in enumerate((("12 - HD22", "4 - HD22"), ("4 - HD22", "12 - HD22"), ("HD13 @ 150", "HD13 @ 150"))):
        _t(m, a, 800, 1700 - j * 330, 110)
        _t(m, b, 1800, 1700 - j * 330, 110)
    d.saveas(path)
    return path


def all_samples(out):
    os.makedirs(out, exist_ok=True)
    return {"columns_a": columns_a(os.path.join(out, "sample_columns_a.dxf")),
            "columns_b": columns_b(os.path.join(out, "sample_columns_b.dxf")),
            "beam_c": beam_c(os.path.join(out, "sample_beam_c.dxf")),
            "beam_d": beam_d(os.path.join(out, "sample_beam_d.dxf"))}


if __name__ == "__main__":
    print(all_samples(sys.argv[1] if len(sys.argv) > 1 else "."))
