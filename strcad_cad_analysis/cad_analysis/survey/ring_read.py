"""글자가 아니라 '선 · 면'으로 그려진 손상번호 읽기 (v2.130)

CAD 에서 PDF 로 뽑을 때 글자가 외곽선(면)으로 바뀌면 PDF 안에는 숫자가 없고 모양만 남음.
그 모양을 똑바로 세워 그린 뒤 글자 인식(RapidOCR)으로 읽음. 같은 숫자는 모양이 똑같으므로
여러 동그라미에서 읽은 값을 모아 모양마다 숫자 하나로 정함 → 한두 개를 잘못 읽어도 바로잡힘.
"""
from __future__ import annotations

import math
import re
from collections import Counter

UP = 48                 # 읽을 때 숫자 높이 (px)
VOTES = 6               # 모양마다 읽어 볼 동그라미 수


def _pts(c):
    return [tuple(p) for p in (getattr(c, "pts", None) or [])]


def _groups(rings, shapes):
    """동그라미마다 안에 든 같은 색 면 → {동그라미 번호: [글자 = [점 목록(바깥 · 구멍), …]]}"""
    near, edge, todo, count = {}, {}, [], Counter()
    for at, (col, c) in enumerate(shapes):
        x0, y0, x1, y1 = c.bbox
        ps = _pts(c)
        if not getattr(c, "fill", False) or len(ps) < 4:
            continue
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        cand = []
        for i, (cx, cy, r, rc) in enumerate(rings):
            if rc == col and abs(x - cx) < r and abs(y - cy) < r:
                far = max(math.hypot(px - cx, py - cy) for px, py in ps)
                if far < 1.25 * r and max(x1 - x0, y1 - y0) < 1.5 * r:
                    cand.append((far, i))
                    count[i] += far < r
        if cand:
            todo.append((cand, ((x0, y0, x1, y1, at), ps)))
    for cand, v in todo:                               # 가까운 동그라미에 — 단, 숫자 하나에만 걸친 작은 도면 기호보다 번호 전체를 담은 동그라미가 먼저
        cand = [(f, i) for f, i in cand if not any(rings[j][2] > 1.2 * rings[i][2] and count[j] > count[i] for _f, j in cand)]
        far, i = min(cand)
        (near if far < rings[i][2] else edge).setdefault(i, []).append(v)
    for i, lst in edge.items():                        # 동그라미 밖으로 조금 나간 것 = 다른 숫자와 줄이 맞을 때만 (세 자리 번호 · 화살표는 빼고)
        e = .12 * rings[i][2]
        for b, ps in lst:
            if any(abs(b[k] - o[k]) < e and abs(b[k + 2] - o[k + 2]) < e for o, _p in near.get(i, [])[:8] for k in (0, 1)):
                near[i].append((b, ps))
    out = {}
    for i, lst in near.items():
        lst.sort(key=lambda v: -(v[0][2] - v[0][0]) * (v[0][3] - v[0][1]))
        gs = []
        for b, ps in lst:                              # 다른 면 안에 든 면 = 구멍 (0 · 4 · 6 · 8 · 9)
            for gb, g in gs:
                if b[0] >= gb[0] - .05 and b[1] >= gb[1] - .05 and b[2] <= gb[2] + .05 and b[3] <= gb[3] + .05:
                    if ps not in g:
                        g.append(ps)
                    break
            else:
                gs.append((b, [ps]))
        gs = _tidy(gs)
        if 1 <= len(gs) <= 6:
            out[i] = gs
    return out


def _tidy(gs):
    """번호가 아닌 것 빼기 — 동그라미 위에 겹친 네모 테두리 · 잔글씨"""
    def bar(b, g):                                     # 가늘고 긴 네모 → 가로 1 · 세로 2 · 아니면 0
        w, h = b[2] - b[0], b[3] - b[1]
        return 0 if len(g[0]) > 5 or max(w, h) < 5 * min(w, h) else 1 if w > h else 2
    if {1, 2} <= {bar(b, g) for b, g in gs}:
        gs = [(b, g) for b, g in gs if not bar(b, g)]
    if not gs:
        return []
    size = [max(b[2] - b[0], b[3] - b[1]) for b, _g in gs]
    top = max(size)
    dots = [s for s in size if s < .33 * top]
    gs = [v for v, s in zip(gs, size) if s > .55 * top or (s < .33 * top and len(dots) <= 2)]

    def under(a, b):                                   # a 위에 나중에 그린 b 가 겹침 = a 는 가려진 옛 번호
        w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        return a[4] < b[4] and w > 0 and h > 0 and w * h > .35 * min((v[2] - v[0]) * (v[3] - v[1]) for v in (a, b))
    return [g for b, g in gs if not any(under(b, o) for o, _g in gs)]


def _turn(g, a):
    """글자를 -a(rad) 만큼 돌려 오른쪽으로 읽게 (위 = +y)"""
    c, s = math.cos(-a), math.sin(-a)
    return [[(x * c - y * s, x * s + y * c) for x, y in ps] for ps in g]


def _box(g):
    xs, ys = [p[0] for ps in g for p in ps], [p[1] for ps in g for p in ps]
    return min(xs), min(ys), max(xs), max(ys)


def _axis_of(gs):
    """숫자가 늘어선 방향 (0 ~ 180°) · 한 글자면 None"""
    bs = [_box(g) for g in gs]
    top = max(max(b[2] - b[0], b[3] - b[1]) for b in bs)
    cs = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in bs if max(b[2] - b[0], b[3] - b[1]) > top * .4]
    if len(cs) < 2:
        return None
    p, q = max(((p, q) for p in cs for q in cs), key=lambda v: math.dist(*v))
    return round(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) / 5) * 5 % 180


def _draw(gs, size, box=None):
    """글자들 → 검은 글씨 흰 바탕 그림 (구멍은 비움)"""
    from PIL import Image, ImageChops, ImageDraw
    bs = [_box(g) for g in gs]
    x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
    x1, y1 = max(b[2] for b in bs), max(b[3] for b in bs)
    k = size / max(y1 - y0, 1e-6)
    m = size // 3 if box is None else 0
    w, h = (int((x1 - x0) * k) + 2 * m + 1, size + 2 * m + 1) if box is None else box
    im = Image.new("1", (w, h), 0)
    for g in gs:
        for ps in g:
            t = Image.new("1", (w, h), 0)
            ImageDraw.Draw(t).polygon([(m + (x - x0) * k, m + (y1 - y) * k) for x, y in ps], fill=1)
            im = ImageChops.logical_xor(im, t)
    return im


_OCR = None


def _read(gs):
    """한 줄 그림 → (읽은 글, 확실한 정도)"""
    global _OCR
    import numpy as np
    from PIL import ImageOps
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR
        _OCR = RapidOCR()
    im = ImageOps.invert(_draw(gs, UP).convert("L")).convert("RGB")
    res, _t = _OCR(np.asarray(im)[:, :, ::-1], use_det=False, use_cls=False, use_rec=True)
    return (str(res[0][0]).replace(" ", ""), float(res[0][1])) if res else ("", 0.0)


def available():
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _shape(g):
    """글자 모양 비교용 (가로세로 비 · 작은 그림) — 바깥 테두리만 (구멍 자리에 잔글씨가 겹치기도 함)"""
    import numpy as np
    b = _box(g)
    return (b[2] - b[0]) / max(b[3] - b[1], 1e-6), np.asarray(_draw([g[:1]], 32, (40, 33)), dtype=np.float32)


def _line(gs, a):
    """방향 a 로 세워 왼쪽부터 → [(글자, 점인가)]"""
    ts = sorted((_turn(g, a) for g in gs), key=lambda g: (_box(g)[0] + _box(g)[2]) / 2)
    hs = [_box(g)[3] - _box(g)[1] for g in ts]
    return [(g, h < .35 * max(hs)) for g, h in zip(ts, hs)]


def read(rings, shapes):
    """rings = [(cx, cy, r, 색)], shapes = [(색, 도형)] → {동그라미 번호: ('12', [숫자 모양의 범위])} (못 읽은 것은 뺌)"""
    groups = _groups(rings, shapes)
    if len(groups) < 3 or not available():
        return {}
    axes = {i: _axis_of(gs) for i, gs in groups.items()}
    common = Counter(a for a in axes.values() if a is not None).most_common()
    main = common[0][0] if common else None
    out = {}
    sets = {}
    for i, gs in groups.items():
        sets.setdefault(axes[i] if axes[i] is not None else main, []).append(i)
    for axis, ids in sets.items():
        lst = sorted(ids, key=lambda i: -len(groups[i]))
        step = max(1, len(lst) // 16)
        best = None
        for deg in ((axis, axis + 180) if axis is not None else (0, 90, 180, 270)):    # 위아래가 맞는 쪽 = 숫자로 잘 읽히는 쪽
            a, sc = math.radians(deg), 0.0
            for i in lst[::step][:16]:
                ln = _line(groups[i], a)
                t, s = _read([g for g, _d in ln])
                n = sum(not d for _g, d in ln)
                sc += s if re.fullmatch(r"[\d.]+", t) and len(t.replace(".", "")) == n else 0
            if best is None or sc > best[0]:
                best = (sc, a)
        if best[0] < .4 * len(lst[::step][:16]):
            continue
        _decide({i: _line(groups[i], best[1]) for i in ids}, out)
    for i in list(out):                                # 번호 동그라미 안에 걸친 작은 도면 기호 (맨홀 · 기둥) 는 번호가 아님
        x, y, r = rings[i][:3]
        if any(j != i and rings[j][2] > 1.2 * r and math.hypot(x - rings[j][0], y - rings[j][1]) < rings[j][2] for j in out):
            del out[i]
    return {i: (t, [_box(g) for g in groups[i]]) for i, t in out.items()}


def _decide(lines, out):
    """모양이 같은 글자끼리 묶고, 묶음마다 읽은 숫자를 모아 하나로 정함"""
    import numpy as np
    kinds, seq = [], {}                                # [(비, 그림)] · 동그라미 → [묶음 번호 또는 '.']
    for i, ln in lines.items():
        s = []
        for g, dot in ln:
            if dot:
                s.append(".")
                continue
            asp, im = _shape(g)
            k = next((k for k, (a, m) in enumerate(kinds) if abs(a - asp) < .1 and np.abs(m - im).sum() < .12 * max(m.sum(), 1)), None)
            if k is None:
                k = len(kinds)
                kinds.append((asp, im))
            s.append(k)
        seq[i] = s
    votes = [Counter() for _ in kinds]
    tried = Counter()
    for i in sorted(seq, key=lambda i: -len(seq[i])):
        ks = [k for k in seq[i] if k != "."]
        if all(tried[k] >= VOTES for k in ks):
            continue
        tried.update(set(ks))
        t, s = _read([g for g, _d in lines[i]])
        t = t.replace(".", "")
        if t.isdigit() and len(t) == len(ks):
            for k, ch in zip(ks, t):
                votes[k][ch] += s
    name = [v.most_common(1)[0][0] if v and v.most_common(1)[0][1] > .5 * sum(v.values()) else None for v in votes]
    for i, s in seq.items():
        cs = ["." if k == "." else name[k] for k in s]
        if None not in cs:
            out[i] = "".join(cs)
