"""검측·스케치 DXF — 바탕 고르기 (원본 도면 · 전차도면 · 전차 색 숨김 · 없음), 다른 도면이 바탕이어도 같은 자리"""
import glob
import os
import re

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("reportlab")
ezdxf = pytest.importorskip("ezdxf")

from cad_analysis.common import db
from cad_analysis.survey import mono as MN
from cad_analysis.survey import prev_overlay as PO
from cad_analysis.survey import sheets as SH
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401
from test_hide_color import colored
from test_prev_multi_pdf import make_color

REC = {"id": 1, "uid": "r1", "no": 1, "purpose": "균열검토", "x": 9000.0, "y": 9000.0, "fields": {"ctype": "균열"}, "photos": []}


def at(e, res, x, y):
    """도면 res 의 점 (x, y) 이 DXF 에 들어간 그림 e 에서 놓인 자리"""
    x0, y0, x1, y1 = res.bg_rect
    w, h = e.dxf.image_size.x, e.dxf.image_size.y
    p = e.dxf.insert + e.dxf.u_pixel * ((x - x0) / (x1 - x0) * w) + e.dxf.v_pixel * ((y - y0) / (y1 - y0) * h)
    return p.x, p.y


def ko(t):
    """R2004 DXF 의 한글 (\\U+XXXX) 풀기"""
    return re.sub(r"\\U\+([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), t)


def near(p, q, d=2):
    return abs(p[0] - q[0]) < d and abs(p[1] - q[1]) < d


@pytest.fixture
def export(bdoi, tmp_path, monkeypatch):  # noqa: F811
    from tkinter import filedialog
    n = [0]

    def go(kind, over=None):
        n[0] += 1
        d = tmp_path / f"out{n[0]}"
        d.mkdir()
        f = str(d / "a.dxf")
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **k: f)
        bdoi.survey_dxf()
        w = bdoi._dxf_dlg
        assert not w.rb[kind].instate(["disabled"])
        w.kind.set(kind)
        if over is not None:
            w.over.set(over)
        w._ok()
        wait(bdoi, lambda: not bdoi.busy and os.path.exists(f), 30)
        msp = ezdxf.readfile(f).modelspace()
        im = {}
        for e in msp.query("IMAGE"):
            im.setdefault(ko(e.dxf.layer), []).append((e, str(d / ko(e.image_def.dxf.filename))))
        assert msp.query('CIRCLE[layer=="SV-CRACK-CR"]')
        return msp, im, glob.glob(str(d / "*.png"))
    return go


def test_choose_base(bdoi, export, tmp_path, monkeypatch):  # noqa: F811
    from PIL import Image
    from tkinter import filedialog
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **k: (make_color(tmp_path / "a.pdf"),))
    bdoi.bd_prev_dmg()
    bdoi._prev_dlg._ok()
    wait(bdoi, lambda: not bdoi.busy, 60)
    src = bdoi._pinfo()["prev_report"]["floors"][0]["sheets"][0]
    plan = SH.new_blank(60, 40)
    plan.orig = {"l": [1000, 2000, 11000, 2000], "t": [["X1", 1000, 2000, 300, 0]]}
    plan.surveys = [dict(REC)]
    dst = db.save(plan, {}, "1층 평면", project=bdoi.bd_project)
    info = bdoi._pinfo()
    info["bdoi_sheets"][str(dst)] = {"type": "구조평면도", "story": "1층"}
    bdoi._pinfo_save(info)

    # 전차도면만 있을 때: 원본은 못 고르고 까닭을 알려 줌 · 색 숨기기를 켜 두었으면 그것이 처음 선택
    assert bdoi._open_db_id(src)
    pump(bdoi)
    bdoi.res.surveys.append(dict(REC))
    sres = bdoi.res
    bdoi.survey_dxf()
    w = bdoi._dxf_dlg
    assert w.rb["orig"].instate(["disabled"]) and w.kind.get() == "prev"
    w.destroy()
    _m, im, files = export("prev")
    (e, f), = im["BASE-IMAGE"]
    assert colored(Image.open(f)) and len(files) == 1 and near(at(e, sres, 9000, 9000), (9000, 9000))
    assert not MN.ready(sres)
    _m, im, files = export("mono")                     # 아직 안 만든 흑백 도면도 만들어서
    (e, f), = im["BASE-IMAGE"]
    assert not colored(Image.open(f)) and len(files) == 1 and near(at(e, sres, 9000, 9000), (9000, 9000))
    m, im, files = export("none")
    assert not im and not files
    bdoi.hide_color.set(True)
    bdoi.survey_dxf()
    assert bdoi._dxf_dlg.kind.get() == "mono"
    bdoi._dxf_dlg.destroy()
    bdoi.hide_color.set(False)
    bdoi._set_dirty(False)

    # 맞춘 뒤 (90° 돌아가고 크기 2배)
    assert bdoi._open_db_id(dst)
    sp, dp = [(5000, 5000), (15000, 5000)], [(8000, 2000), (8000, 22000)]
    T = PO.similarity(*sp, *dp)
    bdoi._prev_ov_make(src, dst, sp, dp)
    wait(bdoi, lambda: not bdoi.busy and bdoi._prev_ovs(dst), 30)
    m, im, _f = export("orig", True)                   # 원본 + 전차 표시
    assert len(m.query('LINE[layer=="BASE-ORIG"]')) == 1 and "BASE-IMAGE" not in im
    assert im["BASE-전차도면"][0][0].dxf.flags & 8       # 투명 — 밑의 도면을 가리지 않음
    assert not export("orig", False)[1]
    for kind in ("prev", "mono"):
        m, im, _f = export(kind)
        (e, f), = im["BASE-IMAGE"]
        assert bool(colored(Image.open(f))) == (kind == "prev") and not m.query('LINE[layer=="BASE-ORIG"]')
        assert near(at(e, sres, 9000, 7000), PO.apply(T, 9000, 7000))
    # 평면도를 돌려도 그대로 맞음
    F = SH.turn_fn(bdoi.res.extents, 90)[0]
    bdoi.bd_turn(90)
    wait(bdoi, lambda: not bdoi.busy)
    (e, _f), = export("prev")[1]["BASE-IMAGE"]
    assert near(at(e, sres, 9000, 7000), F(*PO.apply(T, 9000, 7000)))
    bdoi.bd_turn(270)
    wait(bdoi, lambda: not bdoi.busy)

    # 전차도면에서 원본(평면도)을 바탕으로
    assert bdoi._open_db_id(src)
    bdoi.res.surveys.append(dict(REC))
    m, im, _f = export("orig", True)
    ln, = m.query('LINE[layer=="BASE-ORIG"]')
    back = PO.similarity(*dp, *sp)
    assert near(ln.dxf.start, PO.apply(back, 1000, 2000)) and near(ln.dxf.end, PO.apply(back, 11000, 2000))
    t, = m.query('TEXT[layer=="BASE-ORIG-TXT"]')
    assert near(t.dxf.insert, ln.dxf.start) and abs(t.dxf.height - 150) < 0.1 and abs(t.dxf.rotation % 360 - 270) < 0.1
    e, _f = im["BASE-전차도면"][0]
    o = bdoi._prev_ovs(dst)[0]
    x0, y0 = o["rect"][:2]
    assert near(e.dxf.insert, PO.apply(back, x0, y0), 3)
    bdoi._set_dirty(False)
