"""전차보고서 — 외관조사망도 PDF 여러 개 (손상위치도 · 손상현황표가 따로인 PDF)"""
import os

import pytest

from cad_analysis.survey import prev_report as PR
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401
from test_task_file_gui import shot

rl = pytest.importorskip("reportlab.pdfgen.canvas")

FLOORS = ("지하1층", "1층", "2층")
HEADS = (("구분", 40), ("부재", 60), ("손상내용", 130), ("손상규모", 150), ("개소", 50))


def _font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
    return "HYSMyeongJo-Medium"


def _dwg(c, floor, k, font):
    c.setFont(font, 16)
    c.drawString(60, 540, f"{floor} 손상위치도" if floor else " ")
    c.rect(100, 100, 600, 400)
    c.setFillColorRGB(1, 0, 0)
    c.setFont("Helvetica", 8)
    for i in range(1, 3):
        x, y = 150 + 100 * i + 20 * k, 200 + 50 * i
        c.drawString(x, y, str(i))
        c.rect(x + 8, y + 1, 3, 3, stroke=0, fill=1)
    c.setFillColorRGB(0, 0, 0)
    c.showPage()


def _table(c, floor, font):
    c.setFont(font, 14)
    c.drawString(60, 540, f"◈ {floor} 손상현황표")
    c.setFont(font, 9)
    x, rows = 60, [[h for h, _w in HEADS], ["1", "벽체", f"균열 {floor}", "cw= 0.2 mm / 1.2 m", "1개소"],
                   ["2", "보", "누수", "A= 0.2 m × 0.3 m", "2개소"]]
    W = sum(w for _h, w in HEADS)
    for r in range(4):
        c.line(60, 500 - 20 * r, 60 + W, 500 - 20 * r)
    for j, (_h, w) in enumerate(HEADS):
        c.line(x, 500, x, 440)
        for r, row in enumerate(rows):
            c.drawString(x + 5, 486 - 20 * r, row[j])
        x += w
    c.line(x, 500, x, 440)
    c.showPage()


def make(path, pages):
    font = _font()
    c = rl.Canvas(str(path), pagesize=(842, 595))
    for k, (kind, floor) in enumerate(pages):
        _dwg(c, floor, k, font) if kind == "dwg" else _table(c, floor, font)
    c.save()
    return str(path)


@pytest.fixture
def two(tmp_path):
    return (make(tmp_path / "손상위치도.pdf", [("dwg", f) for f in FLOORS]),
            make(tmp_path / "손상현황표.pdf", [("table", f) for f in ("1층", "2층", "B1F", "외부")]))


def test_book_pages(two):
    b = PR.Book(two)
    assert len(b) == 7 and b.locate(0) == (two[0], 0) and b.locate(3) == (two[1], 0) and b.locate(6) == (two[1], 3)
    assert not b.add(two[0]) and len(b) == 7
    # 층 이름으로 짝 (차례가 달라도 · 지하1층 = B1F) · 위치도가 없는 '외부' 는 표만
    assert b.pairs() == [([1], [3]), ([2], [4]), ([0], [5]), ([], [6])]
    assert PR.Book(two[::-1]).pairs() == [([5], [0]), ([6], [1]), ([4], [2]), ([], [3])]


def test_bad_pdf_keeps_book(two, tmp_path):
    p = tmp_path / "깨짐.pdf"
    p.write_bytes(b"no")
    b = PR.Book(two[:1])
    with pytest.raises(Exception):
        b.add(str(p))
    assert len(b) == 3 and b.paths == [two[0]]


def test_pairs_variants():
    D, T = (lambda t="": ("dwg", t)), (lambda t="": ("table", t))
    # 합쳐진 PDF 한 개씩 (층마다 PDF)
    assert PR.match_pairs([D("1층"), T("1층"), D("2층"), T("2층")], [0, 2]) == [([0], [1]), ([2], [3])]
    # 여러 쪽짜리 표 (뒤쪽은 제목 없음) · 표지가 위치도로 읽혀도 한 덩어리로 안 묶임
    assert PR.match_pairs([D("1층"), D("2층"), D(), T("1층"), T(""), T("2층")], [0, 2]) == [([0], [3, 4]), ([1], [5])]
    # 층 이름이 없는 한 장씩
    assert PR.match_pairs([D(), T("1층")], [0, 1]) == [([0], [1])]
    # 다른 층끼리는 안 묶음
    assert PR.match_pairs([D("1층"), T("2층")], [0, 1]) == [([], [1])]
    # 한 층에 이름이 둘 → 정확히 같은 것만
    assert PR.match_pairs([D("1층"), D("1층(증축)"), T("1층(증축)"), T("1층")], [0, 2]) == [([1], [2]), ([0], [3])]


def test_file_name_hint(tmp_path):
    p = make(tmp_path / "외관조사망도.pdf", [("dwg", "")])
    assert PR.Book([p]).kinds == [("dwg", "")]


def test_gui_two_pdfs(bdoi, two, monkeypatch, root):  # noqa: F811
    from tkinter import filedialog
    from cad_analysis.common import db
    asked = [two[:1], two[1:]]
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **k: asked.pop(0))
    bdoi.bd_prev_dmg()                              # 위치도만 고르고
    d = bdoi._prev_dlg
    pump(bdoi, lambda: len(d.grid_.thumbs) == 3, 10)
    assert d.pairs == []
    d._add_pdf()                                    # 창 안에서 현황표 추가
    pump(bdoi, lambda: len(d.grid_.thumbs) == 7, 10)
    assert len(d.grid_.thumbs) == 7 and all(d.grid_.thumbs.values())
    assert len(d.pairs) == 4
    shot(d, "외관조사망도_PDF_여러개")
    d._ok()
    wait(bdoi, lambda: not bdoi.busy, 60)
    pr = bdoi._pinfo()["prev_report"]
    assert pr["srcs"] == list(two)
    assert [f["story"] for f in pr["floors"]] == ["1층", "2층", "B1F", "외부"]
    assert len(pr["items"]) == 8
    for it in pr["items"]:                          # 위치 = 그 층 위치도에서
        assert len(it["pts"]) == (0 if it["story"] == "외부" else 1), it
    f = next(f for f in pr["floors"] if f["story"] == "B1F")
    _n, res, _c = db.load(f["sheets"][0])
    assert (res.source_file, res.pdf_page) == (two[0], 0)
    assert os.path.exists(res.bg_image) and os.path.exists(os.path.splitext(res.bg_image)[0] + ".pdf")


def test_gui_edited_pairs_kept(bdoi, two, monkeypatch):  # noqa: F811
    from tkinter import filedialog
    asked = [two[1:], two[:1]]
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **k: asked.pop(0))
    bdoi.bd_prev_dmg()
    d = bdoi._prev_dlg
    d._del(0)
    d.grid_.set_sel([1, 2])
    d._take("tb")
    d._add()
    kept = list(d.pairs)
    d._add_pdf()
    assert d.pairs == kept and len(d.book) == 7     # 직접 고친 짝은 그대로
    d._auto()
    assert len(d.pairs) == 4 and d.pairs[0][0]
    d.close()


def test_gui_single_pdf_same_as_before(bdoi, tmp_path, monkeypatch):  # noqa: F811
    from tkinter import filedialog
    p = make(tmp_path / "한권.pdf", [(k, f) for f in FLOORS for k in ("dwg", "table")])
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda **k: (p,))
    bdoi.bd_prev_dmg()
    d = bdoi._prev_dlg
    assert d.pairs == [([0], [1]), ([2], [3]), ([4], [5])]
    d._ok()
    wait(bdoi, lambda: not bdoi.busy, 60)
    pr = bdoi._pinfo()["prev_report"]
    assert [len(f["sheets"]) for f in pr["floors"]] == [1, 1, 1] and all(len(i["pts"]) == 1 for i in pr["items"])
