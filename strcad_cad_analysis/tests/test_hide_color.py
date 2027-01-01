"""전차도면 — 색 표시(손상 번호 · 균열) 숨기기"""
import numpy as np
import pytest

from cad_analysis.survey import mono as MN
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401
from test_prev_multi_pdf import COLORS, make_color, rl


def colored(im):
    a = np.asarray(im.convert("RGB")).astype(int)
    return int((a.max(2) - a.min(2) > 30).sum())


def dark(im, x, y, h, k, w=3):
    """PDF 좌표 (x, y) 둘레에 어두운 점이 있나"""
    a = np.asarray(im.convert("L"))
    X, Y = int(x * k), int((h - y) * k)
    return bool((a[max(0, Y - w):Y + w + 1, max(0, X - w):X + w + 1] < 170).any())


def test_lines_under_marks_come_back(tmp_path):
    p = tmp_path / "a.pdf"
    c = rl.Canvas(str(p), pagesize=(400, 300))
    c.line(50, 150, 350, 150)                          # 도면선 → 흰 바탕 → 초록 동그라미
    c.setFillColorRGB(1, 1, 1)
    c.circle(200, 150, 10, stroke=0, fill=1)
    c.setStrokeColorRGB(*COLORS["초록"])
    c.circle(200, 150, 10)
    c.save()
    im = MN.render((str(p), 0), {}, size=(800, 600))
    assert im.size == (800, 600) and not colored(im)
    assert dark(im, 200, 150, 300, 2) and not dark(im, 200, 160, 300, 2)
    part = MN.render((str(p), 0), {}, size=(400, 300), frac=(0.25, 0.25, 0.75, 0.75))      # 확대한 부분
    assert dark(part.resize((400, 300)), 100, 75, 150, 2)


@pytest.mark.parametrize("rot", (0, 90, 180, 270))
def test_gray_numbers(tmp_path, rot):
    import pypdfium2 as P
    p = make_color(tmp_path / "a.pdf")
    d = P.PdfDocument(p)
    d[0].set_rotation(rot)
    q = str(tmp_path / "r.pdf")
    d.save(q)
    d.close()
    g = MN.gray_marks((q, 0))
    assert len(g["rings"]) == 1                        # 회색 3.1
    im = MN.render((q, 0), g, long_px=2380).rotate(rot, expand=True)
    assert not colored(im)
    assert not dark(im, 400, 300, 1190, 2, 24)         # 회색 번호도 빠짐
    assert dark(im, 110, 300, 1190, 2) and dark(im, 300, 1005, 1190, 2)      # 검은 축 번호 · 도면선은 그대로


def test_wipe_scan():
    from PIL import Image
    im = Image.new("RGB", (30, 10), "white")
    im.paste((0, 0, 0), (0, 0, 10, 10))
    im.paste((0, 128, 90), (10, 0, 20, 10))
    w = MN.wipe(im)
    assert w.getpixel((5, 5)) == (0, 0, 0) and w.getpixel((15, 5)) == (255, 255, 255)


def test_gui_toggle(bdoi, tmp_path, monkeypatch):  # noqa: F811
    from tkinter import filedialog
    p = make_color(tmp_path / "a.pdf")
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **k: (p,))
    bdoi.bd_prev_dmg()
    bdoi._prev_dlg._ok()
    wait(bdoi, lambda: not bdoi.busy, 60)
    aid = bdoi._pinfo()["prev_report"]["floors"][0]["sheets"][0]
    assert bdoi._open_db_id(aid)
    pump(bdoi)
    orig = bdoi.res.bg_image
    before = open(orig, "rb").read()
    assert colored(bdoi._bgimg.img)
    bdoi.hide_color.set(True)
    bdoi.bd_hide_color()
    wait(bdoi, lambda: MN.ready(bdoi.res) and not bdoi.busy, 30)
    pump(bdoi)
    assert not colored(bdoi._bgimg.img) and bdoi.res.bg_image == orig and open(orig, "rb").read() == before
    assert bdoi._bg_dxf_res().bg_image == MN.mono_path(bdoi.res)
    from cad_analysis.survey import mono
    real, drawn = MN.render, []                        # 확대 → PDF 에서 다시 그린 것도 흑백
    monkeypatch.setattr(mono, "render", lambda *a, **k: (drawn.append(real(*a, **k)), drawn[-1])[1])
    bdoi._zoom_at(bdoi.cv.winfo_width() / 2, bdoi.cv.winfo_height() / 2, 30)
    wait(bdoi, lambda: drawn and bdoi._bgimg.hi, 10)
    assert not any(colored(i) for i in drawn)
    bdoi.hide_color.set(False)
    bdoi.bd_hide_color()
    pump(bdoi)
    assert colored(bdoi._bgimg.img) and bdoi._bg_dxf_res() is bdoi.res
