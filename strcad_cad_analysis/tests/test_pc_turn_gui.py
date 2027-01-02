"""PC 에서 도면 돌리기 — 화면: 리본 · Works, PDF 여는 창 세 가지"""
import pytest

pytest.importorskip("tkinter")
pytest.importorskip("reportlab")

from cad_analysis.common import db
from cad_analysis.survey import sheets as SH
import test_prev_multi_pdf as MP
from test_apps_gui import bdoi, drawn, pump, root, wait  # noqa: F401
from test_pc_turn import _page, _red


def _check(res, deg):
    from PIL import Image
    x0, y0, x1, y1 = res.extents
    assert res.turn == deg and (x1 - x0 < y1 - y0) == (deg % 180 != 0)
    with Image.open(res.bg_image) as im:
        assert _red(im, deg) and (im.width < im.height) == (deg % 180 != 0)
    if SH.pdf_source(res):
        assert _red(SH.pdf_region(SH.pdf_source(res), (0, 0, 1, 1), (300, 300)), deg)       # 확대할 때 쓰는 PDF 도 같은 방향


def test_open_pdf_turned_then_turn_again(bdoi, tmp_path, monkeypatch):
    from tkinter import filedialog, messagebox
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **k: _page(tmp_path / "a.pdf", 3))
    monkeypatch.setattr(messagebox, "askokcancel", lambda *a, **k: True)
    bdoi.bd_open_pdf()
    d = bdoi._bd_pdf_dlg
    assert d.pv_on                                   # 쪽 그림은 처음부터 펼쳐져 있음
    d.mode.set("multi")
    d._mode()
    pump(bdoi, lambda: len(d.pv.thumbs) == 3, 5)
    d.pv.set_sel([1, 2])
    d._grid_pick([1, 2])
    d.pv.turn(90)
    pump(bdoi, lambda: len(d.pv.thumbs) == 3, 5)
    assert d.pv.rot == {1: 90, 2: 90} and d.pv.thumbs[1].height() > d.pv.thumbs[1].width() and d.pv.thumbs[0].height() < d.pv.thumbs[0].width()
    d.pages.set("1-2")
    d._ok()
    wait(bdoi, lambda: not bdoi.busy and bdoi.db_id is not None)
    ids = [i for i, _n in db.project_sheets(bdoi.bd_project)]
    _check(db.load(ids[0])[1], 0)
    _check(db.load(ids[1])[1], 90)
    # 리본: 지금 연 도면 → 저장 안 한 것이 있으면 저장부터
    bdoi.res.surveys.append({"id": 1, "uid": "r1", "no": 1, "purpose": "균열검토", "x": 1000.0, "y": 2000.0, "fields": {}, "photos": []})
    bdoi._set_dirty(True)
    w = bdoi.res.extents[2]
    bdoi.bd_turn(90)
    wait(bdoi, lambda: not bdoi.busy)
    _check(bdoi.res, 90)
    s = bdoi.res.surveys[0]
    assert (round(s["x"]), round(s["y"])) == (2000, round(w - 1000)) and drawn(bdoi) and not bdoi.dirty
    # Works: 여러 장
    bdoi.bd_turn(270, ids)
    wait(bdoi, lambda: not bdoi.busy)
    _check(bdoi.res, 0)
    _check(db.load(ids[1])[1], 0)


def test_prev_open_turned(bdoi, tmp_path):
    """돌려 넣은 전차도면: 손상 위치도 돌린 자리"""
    from cad_analysis.survey import prev_report as PR
    from cad_analysis.survey.prev_ui import PrevOpenDialog
    f = MP.make(tmp_path / "손상.pdf", [("dwg", "1층"), ("table", "1층")])
    pts = []
    for deg in (0, 90):
        d = PrevOpenDialog(bdoi.root, PR.Book([f]), bdoi._bd_prev_go)
        if deg:
            d.grid_.set_sel([0])
            d.grid_.turn(deg)
        d._ok()
        wait(bdoi, lambda: not bdoi.busy)
        pr = bdoi._pinfo()["prev_report"]
        assert len(pr["items"]) == 2 and all(it["pts"] for it in pr["items"])
        pts.append([it["pts"][0][:2] for it in pr["items"]])
        res = db.load(pr["floors"][0]["sheets"][0])[1]
        assert res.turn == deg and res.source_file == f
    w = 842 * 25.4 / 72 * 100
    for (x, y), (a, b) in zip(*pts):
        assert abs(a - y) < 400 and abs(b - (w - x)) < 400


def test_sheet_reg_turned(bdoi, tmp_path):
    from cad_analysis.survey.sheet_reg_ui import SheetRegWindow
    w = SheetRegWindow(bdoi)
    w.load_pdfs([_page(tmp_path / "a.pdf", 2)])
    pump(bdoi, lambda: len(w.pool) == 2, 10)
    w.sel = {1}
    w.turn_sel(270)
    assert w.pool[1]["img"].height > w.pool[1]["img"].width and not w.pool[0].get("rot")
    w.drop([1])
    pump(bdoi, lambda: bool(w.pool[1].get("done")), 15)
    _check(db.load(w.pool[1]["done"][2])[1], 270)
    w.close()
