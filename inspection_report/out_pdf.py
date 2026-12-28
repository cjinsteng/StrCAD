# -*- coding: utf-8 -*-
"""정기점검 최종보고서 → PDF

pdf(M, 파일 경로 또는 BytesIO, pic) → 쪽마다 누를 수 있는 자리 [[(x0, y0, x1, y1 (mm, 위에서부터), go), …], …]
    M = report.build() 결과,  pic(사진) → 파일 경로 또는 BytesIO (JPEG)
글꼴은 PC 의 맑은 고딕을 파일 안에 넣음 (없는 PC 는 나눔고딕)
"""
import math
import os

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .out_doc import back, fit_pic
from .report import CELL, LINE, PAGE, PT, SHAPE, ST, downs, gaps, heights, high, page_no, paper, room, row_h, rows_of, size, spans, ups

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


# 직접 고른 글꼴 → (파일, 파일 안 번호).  굵은 글꼴이 따로 없어 굵게는 테두리를 덧그려 냄
FACES = {"바탕": ((_FONTS[0][0], "batang.ttc", 0), ("/usr/share/fonts/truetype/nanum", "NanumMyeongjo.ttf", 0)), "돋움": ((_FONTS[0][0], "gulim.ttc", 2),)}


def face(o):
    """글자 모양 → (글꼴 이름, 굵게를 덧그려야 하나)"""
    for d, f, i in FACES.get(o["f"], ()):
        if os.path.exists(os.path.join(d, f)):
            if o["f"] not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(o["f"], os.path.join(d, f), subfontIndex=i))
            return o["f"], bool(o["b"])
    return f"K{1 if o['b'] else 0}", False


def _wd(t, o):
    return pdfmetrics.stringWidth(t, face(o)[0], o["z"])


def fold_rich(q, w, k):
    """글자마다 모양이 다른 글을 너비 w(mm)에 맞춰 나눔 → [([(글, 모양), …], 문단의 마지막 줄인가, 들여 쓸 너비 pt), …]"""
    W, ind, out = room(q, w) * MM, (q.get("ind") or 0) * MM, []
    for row in rows_of(q, k):
        cs = [(c, o, _wd(c, o)) for t, o in row for c in t]
        i = 0
        while True:
            j, x = i, max(0, ind) if not i else max(0, -ind)
            while j < len(cs) and (x + cs[j][2] <= W or j == i or cs[j][0] == " "):
                x += cs[j][2]
                j += 1
            if j < len(cs):                                  # 낱말 가운데면 앞의 빈칸까지 물러남
                n = next((n for n in range(j, i, -1) if cs[n - 1][0] == " "), i)
                j = n if n > i else j
            L = []
            for c, o, _ in cs[i:j]:
                if L and L[-1][1] is o:
                    L[-1][0] += c
                else:
                    L.append([c, o])
            if L:
                L[-1][0] = L[-1][0].rstrip(" ")
            out.append((L, j >= len(cs), max(0, -ind if i else ind)))
            i = j
            if i >= len(cs):
                break
    return out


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
    H, readers, hits, pg = PAGE["h"], {}, [], M.get("pg") or paper()
    tw, x0, last = pg["tw"], pg["left"], len(M["pages"])

    def text(lines, k, x, y, w, al=None):
        """x, y = 왼쪽 위 (mm)"""
        size, bold, col, al = *ST[k][:3], al or ST[k][3]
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

    def rich(q, L, k, x, y, w):
        """모양을 직접 고친 글"""
        (z, lh), al = size(q, k), q.get("al") or ST[k][3]
        lh *= z * PT
        x, w = x + (q.get("li") or 0), room(q, w)
        for i, (row, end, ind) in enumerate(L):
            by, wide = (H - (y + lh * (i + 0.5) + z * PT * 0.36)) * MM, sum(_wd(t, o) for t, o in row)
            gaps = sum(t.count(" ") for t, _ in row)
            free = w * MM - ind - wide
            add = free / gaps if al == "JUSTIFY" and not end and gaps else 0
            px = x * MM + ind + (max(0, free) * {"CENTER": 0.5, "RIGHT": 1}.get(al, 0))
            for t, o in row:
                name, fat = face(o)
                col = o["c"] or "#000000"
                c.setFillColor(col)
                c.setStrokeColor(col)
                x0 = px
                for n, part in enumerate(t.split(" ") if add else [t]):
                    px += (add + _wd(" ", o)) if n else 0
                    s = c.beginText()
                    s.setFont(name, o["z"])
                    s.setTextTransform(1, 0, math.tan(math.radians(12)) if o["i"] else 0, 1, px, by)
                    if fat:
                        c.setLineWidth(o["z"] * 0.03)
                    s.setTextRenderMode(2 if fat else 0)
                    s.textOut(part)
                    s.setTextRenderMode(0)
                    c.drawText(s)
                    px += _wd(part, o)
                if o["u"]:
                    c.setLineWidth(o["z"] * 0.05)
                    c.line(x0, by - o["z"] * 0.12, px, by - o["z"] * 0.12)
        return lh * len(L)

    def rich_h(q, L, k):
        z, lh = size(q, k)
        return len(L) * z * PT * lh

    def own(q):
        return q.get("rt") or any(q.get(k) for k in SHAPE)

    def table(b, y, hit):
        W, X = b["W"], [x0 + (tw - sum(b["W"])) / 2]
        for w in W:
            X.append(X[-1] + w)
        def need(q, w):
            k = q.get("s") or "td"
            return CELL + (q["h"] if q.get("img") else rich_h(q, fold_rich(q, w - 4, k) if own(q) else fold(q["x"], w - 4, k), k))
        tall = heights(b, need) if ups(b) else []
        tall = [max(h, row_h(r, W)) for h, r in zip(tall, b["rows"])]
        for m, r in enumerate(b["rows"]):
            S = list(spans(r, W))
            L = [None if q.get("img") else fold_rich(q, w - 4, q.get("s") or "td") if own(q) else fold(q["x"], w - 4, q.get("s") or "td") for q, _, w in S]
            HI = [0 if s is None else rich_h(q, s, q.get("s") or "td") for (q, _, _), s in zip(S, L)]
            line = tall[m] if tall else max([row_h(r, W)] + [x + CELL for x in HI])
            for i, (q, n, w) in enumerate(S):
                if q.get("up"):
                    continue
                h = sum(tall[m:m + downs(b["rows"], m, n)]) if tall else line
                bg = back(q)
                if bg or b.get("line"):
                    c.setStrokeColor("#7A8699")
                    c.setLineWidth(0.35)
                    if bg:
                        c.setFillColor(bg)
                    c.rect(X[n] * MM, (H - y - h) * MM, w * MM, h * MM, stroke=1 if b.get("line") else 0, fill=1 if bg else 0)
                p = q.get("img")
                if p:
                    if id(p) not in readers:
                        readers[id(p)] = ImageReader(pic(p))
                    a, d = fit_pic(p, w - 4, h - 3)
                    c.drawImage(readers[id(p)], (X[n] + (w - a) / 2) * MM, (H - y - (h + d) / 2) * MM, a * MM, d * MM)
                else:
                    k, at = q.get("s") or "td", (X[n] + 2, y + (h - HI[i]) / 2, w - 4)
                    rich(q, L[i], k, *at) if own(q) else text(L[i], k, *at)
                go = q.get("go") or r.get("go")
                if go:
                    hit.append((X[n], y, X[n] + w, y + h, go))
            y += line
        return y + 1
    for n, page in enumerate(M["pages"]):
        y, hit = pg["top"], []
        for i, (x, lv, p) in enumerate(M["toc"]):             # PDF 책갈피
            if p == n + 1:
                c.bookmarkPage(f"t{i}")
                c.addOutlineEntry(x, f"t{i}", lv - 1, closed=lv == 1)
        if n:
            text([M["title"] if pg["hd"] is None else pg["hd"]], "small", x0, pg["head"], tw, pg["hda"])
        for b in page:
            if b["k"] == "g":
                y += b["h"]
            elif b["k"] == "p":
                pre, post = gaps(b)
                h = (rich(b, fold_rich(b, tw, b["s"]), b["s"], x0, y + pre, tw) if own(b)
                     else text(fold(b["x"], tw, b["s"]), b["s"], x0, y + pre, tw))
                if b.get("go"):
                    hit.append((x0, y + pre, x0 + tw, y + pre + h, b["go"]))
                y += max(high(b, tw), pre + h + post)
            else:
                y = table(b, y, hit)
        if n:
            t, by = page_no(pg, n + 1, last), pg["foot"] * MM
            both = t and pg["ft"] and pg["fta"] == pg["noa"]
            for s, al, col in ((pg["ft"], pg["fta"], ST["small"][2]), (t, pg["noa"], "#000000")) if not both else ((f"{pg['ft']}   {t}", pg["noa"], "#000000"),):
                c.setFont("K0", 9)
                c.setFillColor(col)
                {"LEFT": c.drawString, "CENTER": c.drawCentredString, "RIGHT": c.drawRightString}[al]((x0 + tw * {"LEFT": 0, "CENTER": 0.5, "RIGHT": 1}[al]) * MM, by, s)
        hits.append(hit)
        c.showPage()
    c.save()
    return hits
