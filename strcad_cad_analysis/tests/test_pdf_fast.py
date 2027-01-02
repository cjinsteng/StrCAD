"""PDF 불러오기 — 제목 읽기 · 쪽 그림 · 여는 창에서 층 이름 · 이전/다음 도면 · 저장 버튼"""
import time

import pytest

pytest.importorskip("tkinter")
canvas = pytest.importorskip("reportlab.pdfgen.canvas")

from cad_analysis.common import db
from cad_analysis.recog import pdf_plan as PD
from cad_analysis.survey import sheet_reg as R
from cad_analysis.survey import sheets as SH
from test_apps_gui import bdoi, drawn, pump, root, wait  # noqa: F401

W, H = 1190, 842


def make(path, titles, words=40, origin=(0, 0)):
    """오른쪽 아래 도면명 칸에 제목이 있는 도면 PDF"""
    c = canvas.Canvas(str(path), pagesize=(W, H))
    for t in titles:
        ox, oy = origin
        if origin != (0, 0):
            c.setCropBox((ox, oy, ox + W, oy + H))
            c.translate(ox, oy)
        c.rect(20, 20, W - 40, H - 40)
        c.setFont("Helvetica", 7)
        for i in range(words):
            c.drawString(60 + (i * 53) % 900, 200 + (i * 31) % 600, f"G{i}")
        if t:
            c.setFont("Helvetica", 16)
            c.drawString(W - 190, 60, t)
        c.showPage()
    c.save()
    return str(path)


@pytest.mark.parametrize("origin", [(0, 0), (300, 200)])
def test_title_position(tmp_path, origin):
    p = make(tmp_path / "a.pdf", ["2F STR PLAN", ""], origin=origin)
    assert (R.pdf_title(p, 0), R.pdf_title(p, 1)) == ("2F STR PLAN", "")
    rd = PD.Pages()
    img, lines, size = rd.read(p, 0, (480, 480))
    rd.close()
    x, y = next((x, y) for t, x, y, _h in lines if t == "2F STR PLAN")
    assert max(img.size) == 480 and x / size[0] > 0.82 and y / size[1] < 0.12


@pytest.mark.parametrize("rot", [90, 180, 270])
def test_lines_follow_page_rotation(tmp_path, rot):
    """쪽이 돌아간 PDF: 글자 자리가 화면에 보이는 방향"""
    p = SH.rotated_page(make(tmp_path / "a.pdf", ["2F STR PLAN"]), 0, str(tmp_path / "b.pdf"), rot)
    rd = PD.Pages()
    _i, lines, size = rd.read(p, 0, (300, 300))
    rd.close()
    x, y = next((x / size[0], y / size[1]) for t, x, y, _h in lines if t == "2F STR PLAN")
    want = {90: (0.08, 0.1), 180: (0.1, 0.92), 270: (0.92, 0.9)}[rot]         # 오른쪽 아래가 간 곳
    assert abs(x - want[0]) < 0.06 and abs(y - want[1]) < 0.06
    assert PD.page_sizes(p)[0] == pytest.approx([v * PD.PT_MM for v in size], abs=0.01)


def test_many_words_is_quick(tmp_path):
    """글자가 많은 도면도 제목을 바로 (전에는 한 쪽에 십몇 초)"""
    p = make(tmp_path / "a.pdf", ["1F STR PLAN"], words=3000)
    t = time.time()
    assert R.pdf_title(p, 0) == "1F STR PLAN"
    assert time.time() - t < 2


def test_open_names_from_title(bdoi, tmp_path, monkeypatch):  # noqa: F811
    from tkinter import filedialog
    p = make(tmp_path / "a.pdf", ["1F STR PLAN", "2F STR PLAN", "", "2F STR PLAN"])
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **k: p)
    bdoi.bd_type.set("구조평면도")
    bdoi.bd_open_pdf()
    d = bdoi._bd_pdf_dlg
    pump(bdoi, lambda: len(d.pv.thumbs) == 4, 10)
    assert d.sv.get() == "1F"                       # 고른 쪽의 제목에서
    d.pv.pick(1)
    assert d.sv.get() == "2F"
    d.mode.set("multi")
    d._mode()
    d.pages.set("1-4")
    d._ok()
    wait(bdoi, lambda: not bdoi.busy and bdoi.db_id is not None)
    assert [bdoi._bd_sheet_of("구조평면도", n) is not None for n in ("1F", "2F", "[미정] 3쪽", "[미정] 4쪽")] == [True] * 4
    # 같은 PDF 를 다시: 1F 에는 이미 도면이 있으니 이름을 정하지 않음
    assert bdoi._bd_story_of("구조평면도", "1F STR PLAN") == ""
    # 이전 · 다음 도면 (목록 순서)
    pump(bdoi)
    first = bdoi.db_id
    bdoi.bd_step(-1)
    assert bdoi.db_id == first
    bdoi.bd_step(1)
    assert bdoi.db_id == bdoi._bd_sheet_of("구조평면도", "2F") and drawn(bdoi)
    bdoi._set_dirty(True)
    assert bdoi.bd_quick["save"].cget("text") == "저장 ●"
    bdoi._ctrl_s()
    assert bdoi.bd_quick["save"].cget("text") == "저장"


def test_open_before_titles_are_read(bdoi, tmp_path):  # noqa: F811
    """쪽 그림을 기다리지 않고 [열기] 를 눌러도 이름은 같음"""
    p = make(tmp_path / "a.pdf", ["1F STR PLAN", "2F STR PLAN"])
    bdoi._bd_pdf_go({"path": p, "pages": [0, 1], "scale": 100, "type": "구조평면도", "story": "", "multi": True})
    wait(bdoi, lambda: not bdoi.busy and bdoi.db_id is not None)
    assert [n for n in bdoi._bd_levels("구조평면도") if bdoi._bd_sheet_of("구조평면도", n) is not None] == ["1F", "2F"]


def test_reg_close_stops_reading(bdoi, tmp_path, monkeypatch):  # noqa: F811
    from cad_analysis.survey.sheet_reg_ui import SheetRegWindow
    n = []
    real = PD.Pages.read
    monkeypatch.setattr(PD.Pages, "read", lambda self, *a, **k: (n.append(1), time.sleep(0.05), real(self, *a, **k))[2])
    w = SheetRegWindow(bdoi)
    w.load_pdfs([make(tmp_path / "a.pdf", ["1F STR PLAN"] * 30)])
    pump(bdoi, lambda: len(n) >= 2, 5)
    w.close()
    time.sleep(0.15)
    k = len(n)
    pump(bdoi, sec=0.4)
    assert len(n) == k < 30


def test_changed_image_is_reread(home):
    """풀어 둔 그림도 파일이 바뀌면 새로 읽음 (도면 회전 등)"""
    from PIL import Image
    p = str(home / "a.png")
    Image.new("RGB", (20, 10), "red").save(p)
    SH.remember(p, Image.open(p).convert("RGB"))
    assert SH.remembered(p).size == (20, 10)
    Image.new("RGB", (30, 40), "blue").save(p)
    assert SH.remembered(p) is None


def test_welcome_buttons(bdoi, monkeypatch):  # noqa: F811
    got = []
    monkeypatch.setattr(bdoi, "bd_open_pdf", lambda: got.append("pdf"))
    bdoi.redraw()
    pump(bdoi, sec=0.2)
    x0, y0, x1, y1 = bdoi.cv.bbox("start0")
    for ev in ("<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
        bdoi.cv.event_generate(ev, x=int((x0 + x1) / 2), y=int((y0 + y1) / 2))
    pump(bdoi, lambda: bool(got), 1)
    assert got == ["pdf"]
