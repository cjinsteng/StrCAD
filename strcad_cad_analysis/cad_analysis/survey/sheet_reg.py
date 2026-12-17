"""도면 등록 창의 계산 부분 (화면 없음) — 도면 제목 글자 읽기 · 도면 종류/층 짐작 · DXF 도곽 · 미리보기 그림

· DXF: 도곽(시트 테두리) 찾기 → 도곽마다 제목(도곽 오른쪽 아래 '도면명' 칸 글자) · 도곽 밖 '인식 안 된 부분'
· PDF: 쪽마다 제목 (pypdfium2 글자 — 오른쪽 아래 도면명 칸 우선)
· 제목 → (도면 종류, 층) 짐작: '지하2층 바닥구조평면도' → ('구조평면도', '지하2층')
"""
from __future__ import annotations

import math
import re

# 도면 제목에 들어가는 말 (점수: 평면도·일람표는 높게)
_KW = (("평면도", 3), ("일람표", 3), ("리스트", 3), ("LIST", 3), ("PLAN", 3), ("현황표", 2), ("위치도", 2), ("배치도", 2),
       ("주심도", 2), ("심도", 1.5), ("단면도", 1), ("입면도", 1), ("상세도", 1), ("배근도", 1), ("구조도", 1), ("계획도", 1), ("도면", 0.5))
_BAD = ("참조", "NOTE", "주기", "※", "*", "단면도참조")
STORY_RE = re.compile(r"(지하\s*(?:\d+|PIT)?\s*층|B\s*\d+\s*F?|\d+\s*층|\d+\s*F\b|옥탑\s*지붕|옥탑\s*\d*\s*층?|지붕\s*층?|"
                      r"\bPH\d*\b|\bRF\b|ROOF|기초)", re.I)


def _kw_score(s):
    u = s.upper().replace(" ", "")
    if any(b in u for b in _BAD) or "KEYPLAN" in u:
        return 0.0
    return max((w for k, w in _KW if k.upper() in u), default=0.0)


def clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" :·-_\"'◈◆■□●○▶►•")
    tk = s.split(" ")
    if len(tk) >= 3 and sum(len(x) == 1 for x in tk) >= len(tk) * 0.6:      # '1 층 주 심 도' → '1층주심도'
        s = "".join(tk)
    return s[:40]


def pick_title(cands):
    """cands = [(글자, 높이, 상대x 0~1, 상대y 0~1 (아래=0))] → 제목 (없으면 '')
    오른쪽 아래(도면명 칸)에 있는 제목 글자를 가장 높게, 그다음 큰 글자."""
    best, bs = "", 0.0
    hmax = max((h for _t, h, _x, _y in cands), default=1.0) or 1.0
    for t, h, x, y in cands:
        t = clean(t)
        if not t or len(t) > 30:
            continue
        k = _kw_score(t)
        if k <= 0:
            if x >= 0.82 and y <= 0.3 and re.search(r"[가-힣]{2}", t) and re.search(r"[도표]$", t.replace(" ", "")):
                k = 0.5                                   # 도면명 칸의 '…도' '…표' 글자
            else:
                continue
        sc = k + 2.0 * (h / hmax)
        if x >= 0.82 and y <= 0.3:              # 도면명 칸 (오른쪽 아래)
            sc += 4
        elif y <= 0.2:
            sc += 1
        if sc > bs:
            best, bs = t, sc
    return best


def dxf_texts(dd):
    """DXF 글자 [(글자, x, y, 높이)] — 도곽마다 다시 훑지 않게 한 번만"""
    out = []
    for ld in dd.layers.values():
        for t in getattr(ld, "texts", []):
            s = str(t.text or "").strip()
            if s:
                out.append((s, t.x, t.y, float(t.height or 0)))
    return out


def dxf_title(texts, rect):
    x0, y0, x1, y1 = rect
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    c = [(s, hh, (x - x0) / w, (y - y0) / h) for s, x, y, hh in texts if x0 <= x <= x1 and y0 <= y <= y1]
    return pick_title(c)


def pdf_title(path, page):
    """PDF 쪽 제목 (글자 없는 스캔 PDF = '') — pdfminer(글자 크기·위치) → 없으면 pypdfium2"""
    try:
        from cad_analysis.recog import pdf_plan as PD
        d0 = PD._doc(path)
        try:
            W, H = d0[page].get_size()
        finally:
            d0.close()
        tx = PD.pdf_texts(path, page, H, PD.PT_MM)          # 1px = 1pt
        if tx:
            c = []
            for t, cx, cy, ang, hh, _c in tx:
                for part in re.split(r"\s{3,}", t):          # 한 줄에 붙은 다른 칸 글자
                    c.append((part, hh, cx / max(W, 1), 1 - cy / max(H, 1)))
            ti = pick_title(c)
            if ti:
                return ti
    except Exception:       # noqa: BLE001
        pass
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return ""
    try:
        d = pdfium.PdfDocument(path)
    except Exception:       # noqa: BLE001
        return ""
    try:
        pg = d[page]
        W, H = pg.get_size()
        tp = pg.get_textpage()
        try:
            full = tp.get_text_range() or ""
            corner = tp.get_text_bounded(left=W * 0.6, bottom=0, right=W, top=H * 0.32) or ""
        finally:
            tp.close()
        lines = [clean(x) for x in re.split(r"[\r\n]+", full) if clean(x)]
        cset = {clean(x) for x in re.split(r"[\r\n]+", corner) if clean(x)}
        cands = [(t, 1.0, 0.9 if t in cset else 0.3, 0.1 if t in cset else 0.6) for t in lines]
        return pick_title(cands)
    except Exception:       # noqa: BLE001
        return ""
    finally:
        d.close()


def guess(title, types=("구조평면도", "건축평면도", "일람표")):
    """제목 → (도면 종류 또는 None, 층 글자 또는 '')"""
    t = (title or "").replace(" ", "")
    typ = None
    if re.search(r"일람|리스트|LIST|SCHEDULE", t, re.I):
        typ = "일람표"
    elif "평면도" in t or re.search(r"PLAN", t, re.I):
        typ = "구조평면도" if ("구조" in t or "STR" in t.upper()) else "건축평면도"
    else:
        for k in types:
            if k not in ("구조평면도", "건축평면도", "일람표") and k.replace(" ", "") in t:
                typ = k
                break
    m = STORY_RE.search(title or "")
    story = re.sub(r"\s+", "", m.group(1)) if m else ""
    if story.endswith("지붕"):
        story += "층"
    return typ, story


def norm_story(s):
    """층 이름 비교용: '지하2층' = 'B2' = 'B2F', '1층' = '1F', '지붕층' = 'RF' (옥탑지붕 = 'PHRF')"""
    s = (s or "").replace(" ", "")
    if re.search(r"지하.*PIT|PIT", s, re.I):
        return "BPIT"
    m = re.search(r"지하(\d*)층?", s)
    if m:
        return "B" + (m.group(1) or "1")
    m = re.match(r"B(\d+)F?$", s, re.I)
    if m:
        return "B" + m.group(1)
    if re.search(r"옥탑", s):
        return "PHRF" if "지붕" in s else "PH" + (re.search(r"\d+", s).group(0) if re.search(r"\d+", s) else "1")
    if re.search(r"^PH\d*$", s, re.I):
        return s.upper() if s[2:] else "PH1"
    if re.search(r"지붕|옥상|^RF$|ROOF", s, re.I):
        return "RF"
    m = re.search(r"(\d+)층", s) or re.match(r"(\d+)F$", s, re.I)
    return (m.group(1) + "F") if m else s.upper()


def story_rank(s):
    """층 순서 (위층이 큼): 지붕 > 옥탑 > 3층 > 1층 > 지하1층 > 지하2층 > PIT · 모르면 None"""
    n = norm_story(s)
    m = re.match(r"^(\d+)F$", n)
    if m:
        return float(m.group(1))
    m = re.match(r"^B(\d+)$", n)
    if m:
        return -float(m.group(1))
    if n == "BPIT":
        return -99.0
    if n == "RF":
        return 500.0
    m = re.match(r"^PH(\d+)$", n)
    if m:
        return 500.0 + float(m.group(1))
    if n == "PHRF":
        return 600.0
    if n == "기초":
        return -200.0
    return None


# ---------------------------------------------------------------------- DXF 도곽 · 미인식 부분
def dxf_frames(dd):
    """→ (도곽 [rect], 인식 안 된 부분 [rect], 보기 범위 rect)
    도곽이 2개 이상 = 합본 DXF. 도곽이 없으면 그림 덩어리(평면 후보)를 도곽처럼."""
    from cad_analysis.recog.region import detect_frames, detect_plans, robust_extents, outside
    try:
        fr = detect_frames(dd)
    except Exception:       # noqa: BLE001
        fr = []
    left = []
    if len(fr) >= 2:
        try:
            left = detect_plans(outside(dd, fr), use_frames=False)
        except Exception:       # noqa: BLE001
            left = []
        big = max((r[2] - r[0]) * (r[3] - r[1]) for r in fr)

        def ov(a, b):
            w = min(a[2], b[2]) - max(a[0], b[0])
            h = min(a[3], b[3]) - max(a[1], b[1])
            return w * h if w > 0 and h > 0 else 0.0
        keep = []
        for r in left:                                   # 도곽과 많이 겹치거나 도곽보다 큰 덩어리(흩어진 선이 이은 것)는 뺌
            ar = (r[2] - r[0]) * (r[3] - r[1])
            if ar < big * 0.003 or ar > big * 1.5:
                continue
            if sum(ov(r, f) for f in fr) > ar * 0.3:
                continue
            keep.append(r)
        left = keep
    else:
        try:
            fr = detect_plans(dd, use_frames=False)
        except Exception:       # noqa: BLE001
            fr = []
    ex = robust_extents(dd)
    allr = list(fr) + list(left) + [ex]
    view = (min(r[0] for r in allr), min(r[1] for r in allr), max(r[2] for r in allr), max(r[3] for r in allr))
    order = sorted(fr, key=lambda r: (-round(r[3] / max(1.0, (view[3] - view[1]) * 0.2)), r[0]))   # 위 줄부터, 왼쪽부터
    return order, left, view


def endpoints(o, cell):
    """스냅용: 선 끝점 격자 {(i,j): [(x,y)…]}"""
    L = o.get("l") or []
    g = {}
    for i in range(0, len(L) - 3, 4):
        for x, y in ((L[i], L[i + 1]), (L[i + 2], L[i + 3])):
            g.setdefault((int(x // cell), int(y // cell)), []).append((x, y))
    return g


def snap(g, cell, x, y, tol):
    """가장 가까운 선 끝점 (tol 안) → (x, y) 또는 None"""
    best, bd = None, tol
    i0, j0 = int(x // cell), int(y // cell)
    n = max(1, int(math.ceil(tol / cell)))
    for i in range(i0 - n, i0 + n + 1):
        for j in range(j0 - n, j0 + n + 1):
            for px, py in g.get((i, j), ()):
                d = math.hypot(px - x, py - y)
                if d < bd:
                    best, bd = (px, py), d
    return best


def raster(o, rect, max_side=3000, out_px=None, text=True):
    """capture(o) → 회색 그림 (보기·작은 그림용). out_px=(W,H) 이면 그 크기 (확대해서 볼 때)."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = rect
    w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
    if out_px:
        W, H = out_px
        k = min(W / w, H / h)
    else:
        k = max_side / max(w, h)
        W, H = max(1, round(w * k)), max(1, round(h * k))
    img = Image.new("L", (int(W), int(H)), 255)
    g = ImageDraw.Draw(img)
    L = o.get("l") or []
    for i in range(0, len(L) - 3, 4):
        a, b, c, d = L[i], L[i + 1], L[i + 2], L[i + 3]
        if (a < x0 and c < x0) or (a > x1 and c > x1) or (b < y0 and d < y0) or (b > y1 and d > y1):
            continue
        g.line(((a - x0) * k, (y1 - b) * k, (c - x0) * k, (y1 - d) * k), fill=60, width=1)
    if text:
        fonts, fp = {}, None
        try:
            from cad_analysis.recog.orig_dwg import _font_path
            fp = _font_path()
        except Exception:       # noqa: BLE001
            fp = None
        for s, x, y, hh, rot in o.get("t") or []:
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            px = hh * k
            if px < 2:
                continue
            X, Y = (x - x0) * k, (y1 - y) * k
            if fp and px >= 7 and abs(rot % 360) < 1:          # 확대해서 볼 때: 진짜 글자
                f = fonts.get(int(px))
                if f is None:
                    try:
                        from PIL import ImageFont
                        f = fonts[int(px)] = ImageFont.truetype(fp, min(int(px), 200))
                    except Exception:       # noqa: BLE001
                        fp = None
                        continue
                g.text((X, Y), s, fill=40, font=f, anchor="ls")
                continue
            tw = max(2.0, len(s) * px * 0.8)                 # 작은 그림: 글자는 회색 막대로 (빠르게)
            if abs(abs(rot % 180) - 90) < 1:
                g.rectangle((X - px, Y - tw, X, Y), fill=150)
            else:
                g.rectangle((X, Y - px, X + tw, Y), fill=150)
    return img, k
