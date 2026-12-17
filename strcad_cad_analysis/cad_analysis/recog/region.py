"""Several plans in one DXF: find plan blocks and crop a drawing to a window."""
from __future__ import annotations

import math
from collections import deque, Counter

from cad_analysis.recog.dxf_loader import DrawingData, LayerData


def _inside(x, y, r):
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]


def crop(dd: DrawingData, rect) -> DrawingData:
    """New DrawingData with only entities whose middle lies inside rect=(x0,y0,x1,y1)."""
    x0, y0, x1, y1 = rect
    r = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    layers = {}
    for name, ld in dd.layers.items():
        nl = LayerData(name)
        nl.segments = [s for s in ld.segments if _inside((s.x1 + s.x2) / 2, (s.y1 + s.y2) / 2, r)]
        nl.line_segments = [s for s in ld.line_segments if _inside((s.x1 + s.x2) / 2, (s.y1 + s.y2) / 2, r)]
        nl.arcs = [a for a in ld.arcs if _inside(a.cx + a.r * math.cos((a.a0 + a.a1) / 2),
                                                  a.cy + a.r * math.sin((a.a0 + a.a1) / 2), r)]
        nl.circles = [c for c in ld.circles if _inside(c[0], c[1], r)]
        nl.polygons = [p for p in ld.polygons
                       if _inside(sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p), r)]
        nl.texts = [t for t in ld.texts if _inside(t.x, t.y, r)]
        nl.hatches = [p for p in ld.hatches
                      if _inside(sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p), r)]
        n = len(nl.segments) + len(nl.arcs) + len(nl.circles) + len(nl.texts) + len(nl.hatches)
        if n == 0:
            continue
        # entity counts for the classifier (approximate, by kind of primitive)
        nl.counts["LINE"] = len(nl.segments)
        if nl.arcs:
            nl.counts["ARC"] = len(nl.arcs)
        if nl.circles:
            nl.counts["CIRCLE"] = len(nl.circles)
        if nl.polygons:
            nl.counts["LWPOLYLINE"] = len(nl.polygons)
        if nl.texts:
            nl.counts["TEXT"] = len(nl.texts)
        if nl.hatches:
            nl.counts["HATCH"] = len(nl.hatches)
        layers[name] = nl
    return DrawingData(dd.path, layers, r, dd.insunits)


def outside(dd: DrawingData, rects) -> DrawingData:
    """rects(도곽들) 밖에 있는 것만 남긴 DrawingData — 도곽 밖 '인식 안 된 부분' 찾기용"""
    rs = [(min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])) for r in rects]

    def out(x, y):
        return not any(_inside(x, y, r) for r in rs)
    layers = {}
    for name, ld in dd.layers.items():
        nl = LayerData(name)
        nl.segments = [s for s in ld.segments if out((s.x1 + s.x2) / 2, (s.y1 + s.y2) / 2)]
        nl.line_segments = []
        nl.arcs = [a for a in ld.arcs if out(a.cx, a.cy)]
        nl.circles = [c for c in ld.circles if out(c[0], c[1])]
        nl.polygons = []
        nl.texts = [t for t in ld.texts if out(t.x, t.y)]
        nl.hatches = []
        if nl.segments or nl.texts or nl.arcs or nl.circles:
            layers[name] = nl
    return DrawingData(dd.path, layers, dd.extents, dd.insunits)


def all_segments(dd: DrawingData):
    for ld in dd.layers.values():
        yield from ld.segments


def robust_extents(dd: DrawingData, q=0.01):
    xs, ys = [], []
    for s in all_segments(dd):
        xs += [s.x1, s.x2]
        ys += [s.y1, s.y2]
    if not xs:
        return dd.extents
    xs.sort(); ys.sort()
    n = len(xs)
    i0, i1 = int(n * q), max(int(n * (1 - q)) - 1, 0)
    return xs[i0], ys[i0], xs[i1], ys[i1]


def _merge_iv(iv, tol):
    iv.sort()
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + tol:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def detect_frames(dd: DrawingData, max_frames=80):
    """도곽(시트 테두리)으로 그린 사각형들 → 시트 영역 (한 DXF 에 여러 도면이 합본된 경우).

    가로·세로 긴 선으로 닫힌 사각형을 찾고, 다른 사각형 안에 든 것(안쪽 테두리·방·표 칸)은 뺀다.
    도면 비율(가로:세로 ≈ 1.2~1.7, 세로 도면 포함)이고 안에 그림이 있는 것만. 2개 이상일 때만 돌려줌."""
    ex = robust_extents(dd)
    span = max(ex[2] - ex[0], ex[3] - ex[1], 1.0)
    tol = span * 0.0006
    minL = span * 0.01
    hs, vs = {}, {}
    mids = []
    for name, ld in dd.layers.items():
        for g in ld.segments:
            dx, dy = g.x2 - g.x1, g.y2 - g.y1
            mids.append(((g.x1 + g.x2) / 2, (g.y1 + g.y2) / 2))
            if abs(dy) <= tol and abs(dx) >= minL:
                hs.setdefault(round(g.y1 / tol), []).append((min(g.x1, g.x2), max(g.x1, g.x2)))
            elif abs(dx) <= tol and abs(dy) >= minL:
                vs.setdefault(round(g.x1 / tol), []).append((min(g.y1, g.y2), max(g.y1, g.y2)))
    # 가로선: 원래 선 그대로 + 이어 붙인 선 (붙어 있는 도곽끼리 아래·위 선이 하나로 이어진 경우도 찾게)
    H = list({(k * tol, round(a / tol) * tol, round(b / tol) * tol) for k, iv in hs.items()
              for a, b in list(iv) + [tuple(x) for x in _merge_iv(list(iv), tol * 2)]})
    V = {k: _merge_iv(iv, tol * 2) for k, iv in vs.items()}

    def vcover(x, ya, yb):
        k = round(x / tol)
        for kk in (k - 1, k, k + 1):
            for a, b in V.get(kk, ()):
                if a <= ya + tol * 2 and b >= yb - tol * 2:
                    return True
        return False
    grp = {}
    for y, a, b in H:
        grp.setdefault((round(a / (tol * 3)), round(b / (tol * 3))), []).append((y, a, b))
    cands = []
    for lst in grp.values():
        if len(lst) < 2:
            continue
        lst.sort()
        for i in range(len(lst)):
            for j in range(len(lst) - 1, i, -1):              # 가장 먼 짝부터 → 바깥 테두리
                y0, a, b = lst[i]
                y1 = lst[j][0]
                w, h = b - a, y1 - y0
                if h < minL:
                    break
                r = w / h
                if not (1.15 <= r <= 1.75 or 1 / 1.75 <= r <= 1 / 1.15):
                    continue
                if vcover(a, y0, y1) and vcover(b, y0, y1):
                    cands.append((a, y0, b, y1))
                    break
    if len(cands) < 2:
        return []
    cands = sorted(set(cands), key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])                 # noqa: E731
    inside = lambda q, r: r[0] - tol <= q[0] and r[1] - tol <= q[1] and q[2] <= r[2] + tol and q[3] <= r[3] + tol   # noqa: E731
    apart = lambda p, q: p[2] <= q[0] + tol or q[2] <= p[0] + tol or p[3] <= q[1] + tol or q[3] <= p[1] + tol      # noqa: E731

    def multi(r):                                            # 도곽 여러 개를 감싼 큰 사각형 (이어진 선이 만든 것) → 도곽 아님
        ins = [q for q in cands if q != r and inside(q, r) and area(q) >= area(r) * 0.12]
        return any(apart(p, q) for i, p in enumerate(ins) for q in ins[i + 1:])
    cands = [r for r in cands if not multi(r)]
    keep = []
    for r in cands:                                          # 다른 사각형 안에 든 것 빼기
        if any(q[0] - tol <= r[0] and q[1] - tol <= r[1] and r[2] <= q[2] + tol and r[3] <= q[3] + tol for q in keep):
            continue
        keep.append(r)
    out = []
    for r in keep:
        n = sum(1 for x, y in mids if r[0] < x < r[2] and r[1] < y < r[3])
        if n >= 30:
            out.append(r)
    if len(out) < 2:
        return []
    big = max((r[2] - r[0]) * (r[3] - r[1]) for r in out)
    out = [r for r in out if (r[2] - r[0]) * (r[3] - r[1]) >= big * 0.02]
    # 읽는 순서: 위 줄부터, 왼쪽에서 오른쪽
    hmed = sorted(r[3] - r[1] for r in out)[len(out) // 2]
    out.sort(key=lambda r: (-round(r[3] / (hmed * 0.5)), r[0]))
    out = [(r[0] - tol, r[1] - tol, r[2] + tol, r[3] + tol) for r in out]      # 테두리 선이 잘리지 않게 조금 넓힘
    return out[:max_frames] if len(out) >= 2 else []


def detect_plans(dd: DrawingData, max_plans=16, use_frames=True):
    """Connected clusters of drawing ink → candidate plan windows (largest first).
    Works on an unbounded cell grid, so stray far-away entities form their own
    small clusters instead of squashing everything.
    한 DXF 에 도곽(시트 테두리)이 여러 개면 → 시트마다 한 영역 (합본 DXF)."""
    try:
        fr = detect_frames(dd) if use_frames else []
    except Exception:       # noqa: BLE001
        fr = []
    if len(fr) >= 2:
        return fr
    ex = robust_extents(dd)
    span = max(ex[2] - ex[0], ex[3] - ex[1], 1.0)
    cell = span / 160.0
    cnt = Counter()
    long_cells = set()     # cells crossed by long lines (walls, grid lines) — they hold sparse plans together
    for name, ld in dd.layers.items():
        if name.upper().startswith("DEFPOINT"):
            continue
        for s in ld.segments:
            L = s.length
            n = min(int(L / cell) + 1, 400)
            is_long = 12 * cell <= L <= span * 0.6
            for i in range(n + 1):
                t = i / n
                c = (int(math.floor((s.x1 + (s.x2 - s.x1) * t) / cell)),
                     int(math.floor((s.y1 + (s.y2 - s.y1) * t) / cell)))
                cnt[c] += 1
                if is_long:
                    long_cells.add(c)
        for t in ld.texts:
            cnt[(int(math.floor(t.x / cell)), int(math.floor(t.y / cell)))] += 2
    # sparse cells (a lone stray line passing through) do not bridge plans
    occ = {c for c, n in cnt.items() if n >= 3} | long_cells
    # dilate by 2 cells so a plan and its dimensions/notes join
    dil = set()
    for gx, gy in occ:
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                dil.add((gx + dx, gy + dy))
    seen = set()
    comps = []
    for c in dil:
        if c in seen:
            continue
        q = deque([c]); seen.add(c)
        cells = []
        while q:
            a = q.popleft()
            cells.append(a)
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                b = (a[0] + d[0], a[1] + d[1])
                if b in dil and b not in seen:
                    seen.add(b); q.append(b)
        gx = [x for x, _ in cells]; gy = [y for _, y in cells]
        comps.append((len(cells), (min(gx) * cell, min(gy) * cell, (max(gx) + 1) * cell, (max(gy) + 1) * cell)))
    # fragments of one plan (sparse drawings: big empty rooms) have overlapping boxes → merge them
    pad = 3 * cell
    merged = True
    while merged and len(comps) > 1:
        merged = False
        for i in range(len(comps)):
            for j in range(i + 1, len(comps)):
                (na, a), (nb, b) = comps[i], comps[j]
                if a[0] - pad <= b[2] and b[0] - pad <= a[2] and a[1] - pad <= b[3] and b[1] - pad <= a[3]:
                    comps[i] = (na + nb, (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])))
                    del comps[j]
                    merged = True
                    break
            if merged:
                break
    comps.sort(key=lambda c: -c[0])
    if not comps:
        return []
    big = comps[0][0]
    rects = [r for n, r in comps if n >= max(60, big * 0.05)][:max_plans]
    # widen each plan a little (grid bubbles, dimensions) without reaching into a neighbouring plan
    out = []
    for i, r in enumerate(rects):
        e = 0.1 * max(r[2] - r[0], r[3] - r[1])
        for j, q in enumerate(rects):
            if i != j:
                gx = max(q[0] - r[2], r[0] - q[2], 0.0)
                gy = max(q[1] - r[3], r[1] - q[3], 0.0)
                e = min(e, max(gx, gy) / 2.0)
        out.append((r[0] - e, r[1] - e, r[2] + e, r[3] + e))
    return out
