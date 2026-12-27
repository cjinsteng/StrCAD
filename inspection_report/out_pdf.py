# -*- coding: utf-8 -*-
"""정기점검 최종보고서 → PDF.  화면 미리보기도 이 PDF 를 그대로 그림 (보이는 것 = 나오는 것)

pdf(M, 파일 경로 또는 BytesIO, pic) → 쪽마다 누를 수 있는 자리 [[(x0, y0, x1, y1 (mm, 위에서부터), go), …], …]
    M = report.build() 결과,  pic(사진) → 파일 경로 또는 BytesIO (JPEG)
글꼴은 PC 의 맑은 고딕을 파일 안에 넣음 (없는 PC 는 나눔고딕)
"""
import os

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .out_doc import back, fit_pic
from .report import CELL, LINE, PAGE, PT, ST, TW, high, row_h

MM = 72 / 25.4
_FONTS = ((os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"), "malgun.ttf", "malgunbd.ttf"),
          (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"), "NanumGothic.ttf", "NanumGothicBold.ttf"),
          ("/usr/share/fonts/truetype/nanum", "NanumGothic.ttf", "NanumGothicBold.ttf"))
_ready = False


def fonts():
    global _ready
    if _ready:
        return
    for d, a, b in _FONTS:
        if os.path.exists(os.path.join(d, a)) and os.path.exists(os.path.join(d, b)):
            pdfmetrics.registerFont(TTFont("K0", os.path.join(d, a)))
            pdfmetrics.registerFont(TTFont("K1", os.path.join(d, b)))
            _ready = True
            return
    raise RuntimeError("PDF 에 쓸 한글 글꼴(맑은 고딕)을 찾지 못했습니다")


_seen = {}


def fold(t, w, k):
    """글을 너비 w(mm)에 맞춰 줄로 나눔 (낱말째, 낱말이 칸보다 길면 글자째)"""
    key = (t, w, k)
    if key in _seen:
        return _seen[key]
    size, font, W, out = ST[k][0], f"K{ST[k][1]}", w * MM, []

    def width(s):
        return pdfmetrics.stringWidth(s, font, size)
    for line in str(t or "").replace("\r", "").split("\n"):
        cur = ""
        for word in line.split(" "):
            s = f"{cur} {word}" if cur else word
            if width(s) <= W or (not cur and not word):
                cur = s
                continue
            if cur.strip():
                out.append(cur)
            cur = word
            while width(cur) > W and len(cur) > 1:
                n = 1
                while n < len(cur) and width(cur[:n + 1]) <= W:
                    n += 1
                out.append(cur[:n])
                cur = cur[n:]
        out.append(cur)
    if len(_seen) > 20000:
        _seen.clear()
    _seen[key] = out
    return out


def pdf(M, path, pic):
    fonts()
    c = canvas.Canvas(path, pagesize=(PAGE["w"] * MM, PAGE["h"] * MM), pageCompression=1)
    c.setTitle(M["title"])
    H, readers, hits = PAGE["h"], {}, []

    def text(lines, k, x, y, w):
        """x, y = 왼쪽 위 (mm)"""
        size, bold, col, al = ST[k][:4]
        c.setFont(f"K{bold}", size)
        c.setFillColor(col or "#000000")
        lh = size * PT * LINE
        for i, s in enumerate(lines):
            by = (H - (y + lh * (i + 0.5) + size * PT * 0.36)) * MM
            if al == "CENTER":
                c.drawCentredString((x + w / 2) * MM, by, s)
            elif al == "RIGHT":
                c.drawRightString((x + w) * MM, by, s)
            else:
                c.drawString(x * MM, by, s)
        return lh * len(lines)

    def table(b, y, hit):
        W, X = b["W"], [PAGE["side"]]
        for w in W:
            X.append(X[-1] + w)
        for r in b["rows"]:
            L = [None if q.get("img") else fold(q["x"], w - 4, q.get("s") or "td") for q, w in zip(r["c"], W)]
            h = max([row_h(r, W)] + [len(s) * ST[q.get("s") or "td"][0] * PT * LINE + CELL for q, s in zip(r["c"], L) if s])
            for i, q in enumerate(r["c"]):
                bg = back(q)
                if bg or b.get("line"):
                    c.setStrokeColor("#7A8699")
                    c.setLineWidth(0.35)
                    if bg:
                        c.setFillColor(bg)
                    c.rect(X[i] * MM, (H - y - h) * MM, W[i] * MM, h * MM, stroke=1 if b.get("line") else 0, fill=1 if bg else 0)
                p = q.get("img")
                if p:
                    if id(p) not in readers:
                        readers[id(p)] = ImageReader(pic(p))
                    a, d = fit_pic(p, W[i] - 4, h - 3)
                    c.drawImage(readers[id(p)], (X[i] + (W[i] - a) / 2) * MM, (H - y - (h + d) / 2) * MM, a * MM, d * MM)
                else:
                    k = q.get("s") or "td"
                    text(L[i], k, X[i] + 2, y + (h - len(L[i]) * ST[k][0] * PT * LINE) / 2, W[i] - 4)
                go = q.get("go") or r.get("go")
                if go:
                    hit.append((X[i], y, X[i + 1], y + h, go))
            y += h
        return y + 1
    for n, pg in enumerate(M["pages"]):
        y, hit = PAGE["top"], []
        for i, (x, lv, page) in enumerate(M["toc"]):          # PDF 책갈피
            if page == n + 1:
                c.bookmarkPage(f"t{i}")
                c.addOutlineEntry(x, f"t{i}", lv - 1, closed=lv == 1)
        if n:
            text([M["title"]], "small", PAGE["side"], PAGE["head"], TW)
        for b in pg:
            if b["k"] == "g":
                y += b["h"]
            elif b["k"] == "p":
                pre, post = ST[b["s"]][4:6]
                h = text(fold(b["x"], TW, b["s"]), b["s"], PAGE["side"], y + pre, TW)
                if b.get("go"):
                    hit.append((PAGE["side"], y + pre, PAGE["side"] + TW, y + pre + h, b["go"]))
                y += max(high(b), pre + h + post)
            else:
                y = table(b, y, hit)
        if n:
            c.setFont("K0", 9)
            c.setFillColor("#000000")
            c.drawCentredString(PAGE["w"] / 2 * MM, PAGE["head"] * MM, str(n + 1))
        hits.append(hit)
        c.showPage()
    c.save()
    return hits
