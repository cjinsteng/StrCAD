"""전차보고서 — 현장조사 사진첩: NO.01 번호 · 띠로 나뉜 사진 · 층마다 다시 시작하는 번호 · 현황표 칸 나누기"""
import pytest

from cad_analysis.survey import prev_report as PR
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401
from test_prev_multi_pdf import _font

rl = pytest.importorskip("reportlab.pdfgen.canvas")
W, H = 230, 172


def _photo(c, x, y, strips):
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    im = Image.new("RGB", (320, 240), (20, 90, 60))
    im.paste((230, 30, 30), (0, 0, 320, 40))            # 맨 위 빨강 · 맨 아래 파랑 → 잘렸는지 확인
    im.paste((30, 30, 230), (0, 200, 320, 240))
    for k in range(strips):
        a, b = 240 * k // strips, 240 * (k + 1) // strips
        c.drawImage(ImageReader(im.crop((0, a, 320, b))), x, y + H * (240 - b) / 240, W, H * (b - a) / 240)


def album(path, pages):
    """pages = [[(이름표, 위치, 내용, 띠 수) … 6장까지] …]"""
    font = _font()
    c = rl.Canvas(str(path), pagesize=(595, 841))
    for cells in pages:
        c.setFont(font, 9)
        for i, (lab, loc, txt, strips) in enumerate(cells):
            x, y = 64 + 233 * (i % 2), 575 - 226 * (i // 2)
            _photo(c, x, y, strips)
            c.drawString(x + (-2 if len(lab) > 5 else 6), y - 18, lab)       # NO.160 은 사진보다 왼쪽에서 시작
            c.drawString(x + 90, y - 18, loc)
            c.drawString(x + 6, y - 42, "내  용")
            c.drawString(x + 90, y - 42, txt)
        c.showPage()
    c.save()
    return str(path)


def table(path, title, rows, sub=False):
    """rows = [(번호, 부재, 내용, 규모, 물량, 전차대비, 사진)] · 구분 | 부재 세로선은 머리줄 아래에서 시작 · sub = '구분' 이 두 칸"""
    font = _font()
    c = rl.Canvas(str(path), pagesize=(595, 841))
    heads = ("구분", "부재", "손상내용", "손상규모", "손상물량", "전차대비", "사진번호")
    xs = (60, 100, 160, 240, 380, 411, 450, 500)
    c.setFont(font, 12)
    c.drawString(60, 800, f"◈ {title} 손상현황표")
    c.setFont(font, 7)
    n = len(rows)
    for r in range(n + 2):
        c.line(60, 780 - 17 * r, 500, 780 - 17 * r)
    for x in xs + ((78,) if sub else ()):
        c.line(x, 763 if x in (78, 100) else 780, x, 763 - 17 * n)
    for j, h in enumerate(heads):
        if h == "손상물량":
            c.drawString(382, 769, "손상물량 전차대비")     # 두 칸이 한 줄로 붙어 읽히는 것
        elif h != "전차대비":
            c.drawString(xs[j] + 8, 769, h)
    for r, row in enumerate(rows):
        for j, t in enumerate(row):
            c.drawString(xs[j] + (22 if sub and j == 0 else 3), 752 - 17 * r, t)
        if sub:
            c.drawString(62, 752 - 17 * r, "지하")
    c.showPage()
    c.save()
    return str(path)


ALBUM = [[("위 치", "주차장 지상층", "전경", 3), ("위 치", "지하1층 사무실", "전경", 1)],
         [("NO.01", "지하2층 - 바닥", "바닥균열", 3), ("NO.02", "지하2층 - 바닥", "바닥균열", 1)],
         [("NO.01", "지하2층 - 수직부재", "기둥", 1), ("NO.160", "지하2층 - 수직부재", "벽체", 1)],
         [("NO.01", "계단실1 지상1층", "계단", 1), ("NO.02", "계단실1 지상1층", "보", 1)],
         [("NO.01", "지상1층", "보도", 1)]]


def test_album_read(tmp_path):
    from PIL import Image
    p = album(tmp_path / "a.pdf", ALBUM)
    assert [k for k, _t in PR.page_kinds(p)] == ["photo"] * 5
    ph = PR.parse_photos(p, str(tmp_path / "o"))
    assert [(x["no"], x["loc"], x["content"]) for x in ph][:4] == [
        (None, "주차장 지상층", "전경"), (None, "지하1층 사무실", "전경"), (1, "지하2층 - 바닥", "바닥균열"), (2, "지하2층 - 바닥", "바닥균열")]
    assert [x["no"] for x in ph][4:] == [1, 160, 1, 2, 1]
    for x in ph:                                       # 띠로 나뉘어도 위(빨강) ~ 아래(파랑) 모두
        im = Image.open(x["file"])
        w, h = im.size
        assert abs(w / h - W / H) < 0.02
        assert im.getpixel((w // 2, 10))[0] > 180 and im.getpixel((w // 2, h - 10))[2] > 180


def test_table_columns(tmp_path):
    rows = [("1", "기둥+벽체(조)", "이격균열", "cw= 2.0 mm / 3.0 m", "3.00", "변화없음", "No. 1"),
            ("2", "기둥", "박락", "A= 0.4 m × 0.2 m", "0.08", "신규", "NO.02")]
    t, its = PR.parse_table(table(tmp_path / "t.pdf", "지하2층수직", rows), 0)
    assert t == "지하2층수직" and {i["tt"] for i in its} == {t}
    assert [(i["no"], i["member"], i["qty"], i["cmp"], i["photos"]) for i in its] == [
        ("1", "기둥+벽체(조)", "3.00", "변화없음", [1]), ("2", "기둥", "0.08", "신규", [2])]
    rows = [("6.1", *rows[0][1:]), ("6.2", *rows[1][1:])]
    _t, its = PR.parse_table(table(tmp_path / "s.pdf", "계단실6", rows, sub=True), 0)
    assert [(i["no"], i["member"]) for i in its] == [("6.1", "기둥+벽체(조)"), ("6.2", "기둥")]


def _it(tt, *nos):
    return {"no": "1", "tt": tt, "story": "한 층", "photos": list(nos)}


def _ph(uid, no, loc):
    return {"uid": uid, "no": no, "loc": loc}


def test_link_by_floor():
    photos = [_ph("a", 1, "지하2층 - 바닥"), _ph("b", 1, "지하2층 - 수직부재"), _ph("c", 1, "지하2층 - 상부부재"),
              _ph("d", 1, "계단실1 지상1층"), _ph("e", 1, "계단실10 지상1층"), _ph("f", 1, "지상1층"), _ph("g", 1, "지하1층 바닥")]
    items = [_it("지하2층바닥", 1), _it("B2F 수직", 1), _it("계단실1", 1), _it("계단실10", 1), _it("1층", 1), _it("지하1층", 1), _it("옥상", 1)]
    PR.link_photos(items, photos)
    assert [i["ph"] for i in items] == [["a"], ["b"], ["d"], ["e"], ["f"], ["g"], []]


def test_link_one_numbering_as_before():
    """번호가 책 전체에서 이어지면 전처럼 번호만 봄 (위치 글이 층 이름이 아니어도)"""
    photos = [_ph("a", 1, "외부 계단"), _ph("b", 1, "외부 계단"), _ph("c", 2, "주출입구")]
    items = [_it("지하층", 1), _it("1층", 2), _it("1층")]
    assert PR.link_photos(items, photos) == 2
    assert [i["ph"] for i in items] == [["a", "b"], ["c"], []]


def test_gui_album(bdoi, tmp_path, monkeypatch):  # noqa: F811
    p = album(tmp_path / "a.pdf", ALBUM)
    info = bdoi._pinfo()
    info["prev_report"] = {"items": [dict(_it("지하2층바닥", 2), key="1-1", story="지하2층바닥"),
                                     dict(_it("계단실1", 1), key="2-1", story="계단실1")]}
    bdoi._pinfo_save(info)
    monkeypatch.setattr(bdoi, "_prev_ask_pdf", lambda t: p)
    monkeypatch.setattr(bdoi, "_prev_ready", lambda: True)
    bdoi.bd_prev_photo()
    wait(bdoi, lambda: (bdoi._pinfo().get("prev_report") or {}).get("photos"))
    d = bdoi._pinfo()["prev_report"]
    loc = {x["uid"]: (x["no"], x["loc"]) for x in d["photos"]}
    assert [[loc[u] for u in i["ph"]] for i in d["items"]] == [[(2, "지하2층 - 바닥")], [(1, "계단실1 지상1층")]]
