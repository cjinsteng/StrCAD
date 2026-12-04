"""원본 DXF 도면 (분석 영역 안의 모든 선·호·원·글자) — 분석 후에도 '원본'으로 보이게.

분석 결과(res.background)는 구조 레이어 선만 갖고 있어서, DB 에서 다시 열거나 휴대폰으로 보내면
원래 DXF 의 글자·치수·다른 레이어가 안 보인다. 분석(또는 '도면만 넣기') 때 영역 안 원본을 작게 담아 둔다.
    res.orig = {"l": [x1, y1, x2, y2, …] (정수 mm, 도면 좌표), "t": [[글자, x, y, 높이, 각도], …]}
"""
from __future__ import annotations

import math

MAX_SEG = 250_000
MAX_TXT = 20_000


def capture(dd, hidden=()):
    if dd is None:
        return {}
    L, T = [], []
    for name, ld in dd.layers.items():
        if name in hidden:
            continue
        for g in ld.segments:
            if abs(g.x2 - g.x1) + abs(g.y2 - g.y1) >= 1:
                L += [round(g.x1), round(g.y1), round(g.x2), round(g.y2)]
        for a in getattr(ld, "arcs", []):
            try:
                cx, cy, r = (a.cx, a.cy, a.r) if hasattr(a, "cx") else (a[0], a[1], a[2])
                a0, a1 = (a.a0, a.a1) if hasattr(a, "a0") else (a[3], a[4])
            except Exception:       # noqa: BLE001
                continue
            if a1 < a0:
                a1 += 2 * math.pi
            n = max(3, min(32, int((a1 - a0) / (math.pi / 12)) + 1))
            pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
            for p, q in zip(pts, pts[1:]):
                L += [round(p[0]), round(p[1]), round(q[0]), round(q[1])]
        for c in getattr(ld, "circles", []):
            try:
                cx, cy, r = c
            except Exception:       # noqa: BLE001
                continue
            n = 8 if r < 100 else 16
            pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
            for p, q in zip(pts, pts[1:]):
                L += [round(p[0]), round(p[1]), round(q[0]), round(q[1])]
        for t in getattr(ld, "texts", []):
            s = "".join(ch for ch in str(t.text or "") if not 0xD800 <= ord(ch) <= 0xDFFF).strip()
            if s and "占" not in s:
                T.append([s[:60], round(t.x), round(t.y), round(float(t.height or 100), 1), round(float(t.rot or 0), 1)])
        if len(L) > MAX_SEG * 4:
            break
    return {"l": L[:MAX_SEG * 4], "t": T[:MAX_TXT]}


def draw(app, o, color="#dcdcdc"):
    """PC 캔버스에 원본 그리기 (보이는 곳만, 너무 짧은 선 빼고, 글자는 확대했을 때)"""
    if not o:
        return
    cv = app.cv
    x0, y0, x1, y1 = app._view_box()
    minlen = 1.2 / app.s
    L = o.get("l") or []
    w2s = app.w2s
    for i in range(0, len(L) - 3, 4):
        a, b, c, d = L[i], L[i + 1], L[i + 2], L[i + 3]
        if (a < x0 and c < x0) or (a > x1 and c > x1) or (b < y0 and d < y0) or (b > y1 and d > y1):
            continue
        if abs(c - a) + abs(d - b) < minlen:
            continue
        cv.create_line(*w2s(a, b), *w2s(c, d), fill=color)
    if app.s * 250 < 4:
        return
    from . import theme as TH
    for s, x, y, h, rot in o.get("t") or []:
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        px = h * app.s
        if px < 4:
            continue
        sx, sy = w2s(x, y)
        r = rot if rot <= 90 or rot >= 270 else rot - 180
        f = (TH.FAM, max(5, min(int(px * 0.75), 40)))
        try:
            cv.create_text(sx, sy, text=s, fill="#9ca3af", angle=r, font=f)
        except Exception:       # noqa: BLE001
            cv.create_text(sx, sy, text=s, fill="#9ca3af", font=f)
