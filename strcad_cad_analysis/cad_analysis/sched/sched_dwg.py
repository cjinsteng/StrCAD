"""일람표 도면 조각 — 휴대폰 '일람표 도면 보기' 용.

일람표 DXF 를 읽을 때(schedlist.parse_dxf) 부재 칸마다 범위(box)를 기억해 두고,
휴대폰으로 내보낼 때 그 범위 안의 선·글자·원만 잘라 작은 벡터 묶음으로 넣는다.
    dwg = {"w": 폭, "h": 높이, "l": [x1, y1, x2, y2, …](정수, 칸 왼쪽아래 기준), "t": [[글자, x, y, 높이, 각도], …],
           "c": [[x, y, r], …]}
(이미지가 아니라 선이라서 작고, 휴대폰에서 확대해도 선명함)
"""
from __future__ import annotations

import math
import os

_CACHE = {}          # path → (mtime, segs, texts, circles)
MAX_SEG = 6000       # 한 칸 최대 선 수 (너무 크면 자름)


def _read(path):
    from cad_analysis.recog.dxf_loader import read_doc
    return read_doc(path)


def _clean(s):
    """깨진 글자(서로게이트) 빼기 — JSON·DB 에 못 넣음"""
    return "".join(ch for ch in str(s) if not 0xD800 <= ord(ch) <= 0xDFFF).strip()


def collect(path):
    """DXF 전체 → (선분, 글자, 원) — 블록·치수는 풀어서"""
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    c = _CACHE.get(path)
    if c and c[0] == mt:
        return c[1:]
    from ezdxf import disassemble
    doc = _read(path)
    segs, texts, cirs = [], [], []
    ents = list(disassemble.recursive_decompose(doc.modelspace()))
    for e in ents:
        t = e.dxftype()
        try:
            if t in ("TEXT", "ATTRIB"):
                p = e.dxf.insert
                if (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) and e.dxf.hasattr("align_point"):
                    p = e.dxf.align_point
                s = _clean(e.dxf.text or "")
                if s:
                    h = float(e.dxf.get("height", 100.0))
                    al = "c" if e.dxf.get("halign", 0) in (1, 4) else ("r" if e.dxf.get("halign", 0) == 2 else "l")
                    texts.append((s, p.x, p.y, h, float(e.dxf.get("rotation", 0.0)), al))
                continue
            if t == "MTEXT":
                p = e.dxf.insert
                h = float(e.dxf.get("char_height", 100.0))
                ap = e.dxf.get("attachment_point", 1)
                al = "c" if ap in (2, 5, 8) else ("r" if ap in (3, 6, 9) else "l")
                lines = [_clean(x) for x in e.plain_text().split("\n")]
                y0 = p.y - (h if ap in (1, 2, 3) else 0)
                for k, line in enumerate(lines):
                    if line:
                        texts.append((line, p.x, y0 - k * h * 1.6, h, float(e.dxf.get("rotation", 0.0)), al))
                continue
            if t == "CIRCLE":
                cirs.append((e.dxf.center.x, e.dxf.center.y, float(e.dxf.radius)))
                continue
        except Exception:       # noqa: BLE001
            continue
    for prim in disassemble.to_primitives(e for e in ents if e.dxftype() not in ("TEXT", "ATTRIB", "MTEXT", "CIRCLE", "POINT")):
        try:
            if prim.is_empty:
                continue
            vs = [(v.x, v.y) for v in prim.vertices()]
        except Exception:       # noqa: BLE001
            continue
        for a, b in zip(vs, vs[1:]):
            if a != b:
                segs.append((a[0], a[1], b[0], b[1]))
    _CACHE[path] = (mt, segs, texts, cirs)
    return segs, texts, cirs


def _clip(x1, y1, x2, y2, bx0, by0, bx1, by1):
    """Liang–Barsky — 범위 밖 부분을 자름"""
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - bx0), (dx, bx1 - x1), (-dy, y1 - by0), (dy, by1 - y1)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    return x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy


def crop(path, box, margin=0.04):
    """일람표 DXF 의 한 칸 → dwg (없거나 못 읽으면 None)"""
    if not path or not box or not os.path.exists(path):
        return None
    data = collect(path)
    if not data:
        return None
    segs, texts, cirs = data
    x0, y0, x1, y1 = box
    mx, my = (x1 - x0) * margin, (y1 - y0) * margin * 0.25
    x0, y0, x1, y1 = x0 - mx, y0 - my, x1 + mx, y1 + my
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    k = 1000.0 / max(w, h)                       # 긴 변 = 1000 (정수로 줄여 담기)
    L = []
    for s in segs:
        if max(s[0], s[2]) < x0 or min(s[0], s[2]) > x1 or max(s[1], s[3]) < y0 or min(s[1], s[3]) > y1:
            continue
        c = _clip(*s, x0, y0, x1, y1)
        if c:
            L += [round((c[0] - x0) * k), round((c[1] - y0) * k), round((c[2] - x0) * k), round((c[3] - y0) * k)]
            if len(L) >= MAX_SEG * 4:
                break
    T = [[s, round((x - x0) * k), round((y - y0) * k), round(hh * k, 1), round(rot), al]
         for s, x, y, hh, rot, al in texts if x0 <= x <= x1 and y0 <= y <= y1
         and "占" not in s and "\ufffd" not in s]          # 인코딩이 깨진 한글(占쏙옙…)은 뺌
    C = [[round((x - x0) * k), round((y - y0) * k), max(1, round(r * k, 1))] for x, y, r in cirs
         if x0 <= x <= x1 and y0 <= y <= y1]
    if not L and not T:
        return None
    return {"w": round(w * k), "h": round(h * k), "l": L, "t": T, "c": C}


MAX_WHOLE = 300000   # 파일 하나 최대 선 수


def whole(path, rect=None):
    """일람표 DXF 전체 → 휴대폰 '일람표 도면 보기'(캡쳐본 위치 이동·인식) 용 벡터 한 묶음
    {"ox", "oy": 기준(파일 왼쪽아래), "l": [x1, y1, x2, y2, …](정수 mm, 기준에서), "t": [[글자, x, y, 높이, 각도, 정렬], …], "c": [[x, y, r], …]}
    부재마다 잘라 보내던 것(crop)을 파일당 한 번만 — 칸 범위(box)는 부재마다 따로. 옆 칸으로 옮겨 맞출 수 있음"""
    if not path or not os.path.exists(path):
        return None
    data = collect(path)
    if not data:
        return None
    segs, texts, cirs = data
    if rect:                                        # 일람표 도면 영역만 (합본 DXF) — 조금 여유
        rx0, ry0, rx1, ry1 = rect
        mx, my = (rx1 - rx0) * 0.03, (ry1 - ry0) * 0.03
        rx0, ry0, rx1, ry1 = rx0 - mx, ry0 - my, rx1 + mx, ry1 + my
        segs = [s for s in segs if not (max(s[0], s[2]) < rx0 or min(s[0], s[2]) > rx1 or max(s[1], s[3]) < ry0 or min(s[1], s[3]) > ry1)]
        texts = [t for t in texts if rx0 <= t[1] <= rx1 and ry0 <= t[2] <= ry1]
        cirs = [c for c in cirs if rx0 <= c[0] <= rx1 and ry0 <= c[1] <= ry1]
    xs = [v for s in segs for v in (s[0], s[2])] + [t[1] for t in texts]
    ys = [v for s in segs for v in (s[1], s[3])] + [t[2] for t in texts]
    if not xs:
        return None
    ox, oy = math.floor(min(xs)), math.floor(min(ys))
    L = []
    for s in segs:
        if abs(s[2] - s[0]) + abs(s[3] - s[1]) < 1:
            continue
        L += [round(s[0] - ox), round(s[1] - oy), round(s[2] - ox), round(s[3] - oy)]
        if len(L) >= MAX_WHOLE * 4:
            break
    T = [[s, round(x - ox), round(y - oy), round(hh, 1), round(rot), al] for s, x, y, hh, rot, al in texts
         if "占" not in s and "\ufffd" not in s]
    C = [[round(x - ox), round(y - oy), max(1, round(r, 1))] for x, y, r in cirs]
    return {"ox": ox, "oy": oy, "l": L, "t": T, "c": C}


def area_of_bars(txt):
    """'4-HD22' → 4 × 387 mm² (참고용)"""
    import re
    A = {10: 71.3, 13: 126.7, 16: 198.6, 19: 286.5, 22: 387.1, 25: 506.7, 29: 642.4, 32: 794.2, 35: 956.6}
    tot = 0.0
    for n, d in re.findall(r"(\d+)\s*-\s*[A-Z]*D(\d{2})", str(txt or "").upper()):
        tot += int(n) * A.get(int(d), math.pi * int(d) ** 2 / 4)
    return round(tot)
