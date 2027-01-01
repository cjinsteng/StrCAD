"""어플 — 전차도면 색 표시 숨기기 (mobile/js/mono.js), 진짜 어플 화면(브라우저)"""
import base64
import io
import json
import sqlite3

import pytest

pytest.importorskip("playwright.sync_api")
rl = pytest.importorskip("reportlab.pdfgen.canvas")

import strsv_util as U
from test_task_file_app import browser, phone, shot  # noqa: F401

W, H = 400, 300
OPEN = """async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), "a.strsv"); HOME.hide(); }"""
# 보이는 도면(숨김 그림 · 선명한 조각)의 점 → [색 있는 점 수, 어두운가(번호 밑 도면선), 어두운가(회색 번호 자리)]
LOOK = """([bx, tile]) => { const s = S.sheet, t = s.pdfTile, im = tile ? t.c : s.mono || s.img, w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
  const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(im, 0, 0);
  const p = g.getImageData(0, 0, w, h).data; let n = 0; for (let i = 0; i < p.length; i += 4) if (Math.max(p[i], p[i+1], p[i+2]) - Math.min(p[i], p[i+1], p[i+2]) > 40) n++;
  const dark = (x0, y0, x1, y1) => { const d = g.getImageData(Math.round(x0 * w), Math.round(y0 * h), Math.max(1, Math.round((x1 - x0) * w)), Math.max(1, Math.round((y1 - y0) * h))).data;
    for (let i = 0; i < d.length; i += 4) if (d[i] < 170) return true; return false; };
  return [n, ...bx.map((b) => dark(...b))]; }"""
UNDER, GRAYNO = (195 / W, 145 / H, 205 / W, 155 / H), (88 / W, 88 / H, 112 / W, 112 / H)


def pdf():
    b = io.BytesIO()
    c = rl.Canvas(b, pagesize=(W, H))
    c.line(50, 150, 350, 150)                          # 도면선 → 흰 바탕 → 초록 동그라미
    for x, y, col in ((200, 150, (0, .5, .37)), (100, 200, (.5, .5, .5))):
        c.setFillColorRGB(1, 1, 1)
        c.circle(x, y, 10, stroke=0, fill=1)
        c.setStrokeColorRGB(*col)
        c.setFillColorRGB(*col)
        c.circle(x, y, 10)
        c.setFont("Helvetica", 9)
        c.drawCentredString(x, y - 3, "12")
    c.save()
    return b.getvalue()


def strsv(path, with_pdf=True):
    import pypdfium2 as P
    d = pdf()
    im = io.BytesIO()
    P.PdfDocument(d)[0].render(scale=3).to_pil().convert("RGB").save(im, "JPEG")
    s = dict(name="1F 전차도면", suid="s1", cat="전차도면", lv="1F", image=im.getvalue(), w=W * 100, h=H * 100)
    f = U.make(path, [dict(s, pdf=d) if with_pdf else s, dict(name="2F", suid="s2", image=U.png())])
    con = sqlite3.connect(f)
    con.execute("INSERT INTO sheet_marks VALUES (1,?)", (json.dumps({"rings": [[100, 200, 10]], "bars": []}),))
    con.commit()
    con.close()
    return base64.b64encode(open(f, "rb").read()).decode()


def press(pg):
    if not pg.is_visible("#btnNoCol"):
        pg.click("#btnView")
    b = pg.locator("#btnNoCol").bounding_box()
    assert b["width"] >= 44 and b["height"] >= 44
    pg.click("#btnNoCol")


@pytest.mark.parametrize("size", ((412, 900), (1280, 800)))
def test_toggle(browser, tmp_path, size):
    pg = phone(browser, *size)
    pg.evaluate(OPEN, strsv(tmp_path / "a.strsv"))
    pg.wait_for_function("S.sheet && S.sheet.img")
    n, under, gray = pg.evaluate(LOOK, [[UNDER, GRAYNO], False])
    assert n > 100 and under and gray
    press(pg)
    pg.wait_for_function("MONO.active(S.sheet)")
    assert pg.evaluate(LOOK, [[UNDER, GRAYNO], False]) == [0, True, False]      # 색 · 회색 번호는 빠지고 번호 밑 도면선은 보임
    shot(pg, f"nocolor_{size[0]}")
    pg.evaluate("() => { const v = S.view, r = S.sheet.imgRect; v.s *= 12; v.ox = r[2] / 2 - 150 / v.s; v.oy = r[3] / 2 + 250 / v.s; draw(); }")
    pg.wait_for_function("S.sheet.pdfTile && S.sheet.pdfTile.key.endsWith('m')")      # 확대한 선명한 조각도
    assert pg.evaluate(LOOK, [[(0, 0, 1, 1)], True]) == [0, True]
    pg.click("#btnNoCol")                                                            # 다시 켜면 색이 보임
    pg.wait_for_function("S.sheet.pdfTile && !S.sheet.pdfTile.key.endsWith('m')")
    assert pg.evaluate(LOOK, [[], True])[0] > 100
    pg.evaluate("loadSheet(1)")
    assert not pg.is_visible("#btnNoCol")                                            # 전차도면에서만
    assert not pg.errs, pg.errs
    pg.context.close()


def test_picture_only_and_turned(browser, tmp_path):
    """PDF 가 없는 그림 도면 · 어플에서 돌린 도면 · 켜 둔 것은 다시 열어도 그대로"""
    pg = phone(browser)
    pg.evaluate("localStorage.setItem('hideColor', '1'); MONO.on = true")
    pg.evaluate(OPEN, strsv(tmp_path / "a.strsv", False))
    pg.wait_for_function("MONO.active(S.sheet)")
    assert pg.evaluate(LOOK, [[], False]) == [0]
    pg.evaluate(OPEN, strsv(tmp_path / "b.strsv"))
    pg.wait_for_function("MONO.active(S.sheet)")
    pg.evaluate("() => { run(\"UPDATE sheets SET origin=json_set(origin,'$.pdfRot',180) WHERE id=1\"); loadSheet(0); }")
    pg.wait_for_function("MONO.active(S.sheet)")
    flip = [1 - GRAYNO[2], 1 - GRAYNO[3], 1 - GRAYNO[0], 1 - GRAYNO[1]]
    assert pg.evaluate(LOOK, [[UNDER, flip], False]) == [0, True, False]
    assert not pg.errs, pg.errs
    pg.context.close()
