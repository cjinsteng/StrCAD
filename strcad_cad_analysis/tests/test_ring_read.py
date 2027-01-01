"""글자가 아니라 모양(외곽선)으로 그려진 손상번호 읽기 — survey/ring_read.py"""
import math
import os

import pytest

from cad_analysis.survey import mono as MN
from cad_analysis.survey import prev_report as PR

rl = pytest.importorskip("reportlab.pdfgen.canvas")
tt = pytest.importorskip("fontTools.ttLib")
pytest.importorskip("rapidocr_onnxruntime")

GREEN, GRAY = (0, .5, .37), (.5, .5, .5)
NOS = ["1", "2", "6", "9", "16", "19", "66", "99", "68", "89", "40", "57", "103", "130", "111", "25", "34", "78", "1.2"]


def _outline(ch, size, cache={}):
    """글자 하나 → ([점 목록], 폭) — CAD 가 내보낸 것처럼 곡선을 짧은 직선으로"""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    if not cache:
        import reportlab
        cache["f"] = tt.TTFont(os.path.join(os.path.dirname(reportlab.__file__), "fonts", "VeraBd.ttf"))
    f = cache["f"]
    gs, nm = f.getGlyphSet(), f.getBestCmap()[ord(ch)]
    pen = DecomposingRecordingPen(gs)
    gs[nm].draw(pen)
    k, out = size / f["head"].unitsPerEm, []
    for op, a in pen.value:
        if op == "moveTo":
            out.append([a[0]])
        elif op == "lineTo":
            out[-1].append(a[0])
        elif op == "qCurveTo":
            for i, c in enumerate(a[:-1]):
                p0 = out[-1][-1]
                e = a[-1] if i == len(a) - 2 else ((c[0] + a[i + 1][0]) / 2, (c[1] + a[i + 1][1]) / 2)
                out[-1] += [tuple((1 - t) ** 2 * p0[j] + 2 * t * (1 - t) * c[j] + t * t * e[j] for j in (0, 1)) for t in (.25, .5, .75, 1)]
    return [[(x * k, y * k) for x, y in c] for c in out], gs[nm].width * k


def bubble(c, x, y, t, deg, col, size=9, r=12):
    c.setFillColorRGB(1, 1, 1)
    c.circle(x, y, r, stroke=0, fill=1)
    c.setStrokeColorRGB(*col)
    c.setFillColorRGB(*col)
    p = c.beginPath()
    for i in range(21):
        a = math.pi * i / 10
        (p.lineTo if i else p.moveTo)(x + r * math.cos(a), y + r * math.sin(a))
    c.drawPath(p)
    gl = [_outline(ch, size) for ch in t]
    at, w = 0, sum(g[1] for g in gl)
    ca, sa = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    for cs, adv in gl:
        p = c.beginPath()
        for pts in cs:
            for i, (u, v) in enumerate(pts):
                u, v = u + at - w / 2, v - size * .36
                (p.lineTo if i else p.moveTo)(x + u * ca - v * sa, y + u * sa + v * ca)
            p.close()
        c.drawPath(p, stroke=0, fill=1, fillMode=0)
        at += adv


@pytest.mark.parametrize("deg", (0, 90, 270))
def test_outlined_numbers(tmp_path, deg):
    p = str(tmp_path / "a.pdf")
    c = rl.Canvas(p, pagesize=(842, 595))
    c.line(50, 480, 800, 480)
    for i, t in enumerate(NOS):
        bubble(c, 80 + 110 * (i % 7), 480 - 110 * (i // 7), t, deg, GRAY if t == "25" else GREEN)
    c.setStrokeColorRGB(*GREEN)
    c.circle(80 + 110 * 3 + 3, 370, 6)                 # 번호 40 의 0 둘레에 걸친 작은 도면 기호
    c.save()
    bs = PR.parse_bubbles(p, 0)
    assert {b["no"]: (round(b["x"]), round(b["y"])) for b in bs} == {t: (80 + 110 * (i % 7), 480 - 110 * (i // 7)) for i, t in enumerate(NOS)}
    g = MN.gray_marks((p, 0))
    assert len(g["rings"]) == 1
    im = MN.render((p, 0), g, size=(842, 595)).convert("L")
    assert min(im.crop((52, 130, 830, 590)).getextrema()) > 200      # 회색 25 까지 모두 빠지고
    assert min(im.crop((75, 110, 85, 120)).getextrema()) < 170        # 번호 밑 도면선은 보임


def test_ring_touching_other_lines(tmp_path):
    """동그라미 조각이 도면선과 끝이 닿아 한 덩어리가 된 것"""
    p = str(tmp_path / "a.pdf")
    c = rl.Canvas(p, pagesize=(400, 300))
    c.setStrokeColorRGB(*GREEN)
    for k, x in enumerate((60, 160, 260)):
        q = [(x + 10 * math.cos(math.pi * i / 10), 150 + 10 * math.sin(math.pi * i / 10)) for i in range(21)]
        for a, b in zip(q, q[1:]):
            c.line(*a, *b)
        if k == 2:
            c.line(*q[0], 300, 180)
            c.line(300, 180, 305, 175)
    c.save()
    pl = PR._layout(p, 0, laparams=False)
    rings = PR._rings([(GREEN, o) for o in PR._walk(pl) if hasattr(o, "pts")])
    assert sorted(round(r[0]) for r in rings) == [60, 160, 260]


def test_pair_by_numbers():
    a, b = {str(i) for i in range(1, 65)}, {str(i) for i in range(1, 181)}
    assert PR.pair_by_numbers({4: b, 5: a}, {17: set(a)}) == {5: 17}
    assert PR.pair_by_numbers({4: a, 5: a}, {17: set(a)}) == {}      # 둘 다 맞으면 정하지 않음
    assert PR.pair_by_numbers({4: b}, {17: set(a)}) == {}
