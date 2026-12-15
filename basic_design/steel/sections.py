"""
basic_design/steel/sections.py
강재 단면 목록과 단면 성능 계산 (Tk 비의존)

  · H형강  KS D 3502  — 광폭(HW, 주로 기둥) / 중폭(HM, 보·기둥 겸용) / 세폭(HN, 주로 보)
  · 강관   KS D 3566 (원형강관)      · 강봉 (원형)
  · 각형강관 KS D 3568 (박스, 모서리 외측 반지름 2t · 내측 t)
  · ㄷ형강 KS D 3502 (플랜지 안쪽면 경사 8% · 끝 둥글기 r1/2 로 모델링)
  · ㄱ형강 KS D 3502 (등변 · 부등변, 끝 둥글기 r1/2)

  성능은 치수(필릿 r 포함)로 직접 계산한다 — 다각형 적분.  KS 표값과 대개 ±1~2% 이내(ㄷ형강 Iy 는 ±6% 정도).
  단위: 치수 mm, A cm², 단위중량 kg/m, I cm⁴, Z cm³, r cm
"""
import math

DENSITY = 7.85e-3          # kg/m per mm²

# ── 치수 목록 ────────────────────────────────────────────────
H_HW = [  # H, B, t1, t2, r   광폭 (B ≈ H) — 주로 기둥
    (100, 100, 6, 8, 10), (125, 125, 6.5, 9, 10), (150, 150, 7, 10, 11), (175, 175, 7.5, 11, 12),
    (200, 200, 8, 12, 13), (200, 204, 12, 12, 13), (208, 202, 10, 16, 13),
    (244, 252, 11, 11, 16), (248, 249, 8, 13, 16), (250, 250, 9, 14, 16), (250, 255, 14, 14, 16),
    (294, 302, 12, 12, 18), (300, 300, 10, 15, 18), (300, 305, 15, 15, 18), (304, 301, 11, 17, 18),
    (310, 305, 15, 20, 18), (310, 310, 20, 20, 18),
    (344, 348, 10, 16, 20), (344, 354, 16, 16, 20), (350, 350, 12, 19, 20), (350, 357, 19, 19, 20),
    (388, 402, 15, 15, 22), (394, 398, 11, 18, 22), (400, 400, 13, 21, 22), (400, 408, 21, 21, 22),
    (414, 405, 18, 28, 22), (428, 407, 20, 35, 22), (458, 417, 30, 50, 22), (498, 432, 45, 70, 22),
]
H_HM = [  # 중폭 — 보 · 기둥 겸용 (큰 보, 트러스, 가새)
    (148, 100, 6, 9, 11), (194, 150, 6, 9, 13), (244, 175, 7, 11, 16), (294, 200, 8, 12, 18),
    (298, 201, 9, 14, 18), (336, 249, 8, 12, 20), (340, 250, 9, 14, 20), (386, 299, 9, 14, 22),
    (390, 300, 10, 16, 22), (434, 299, 10, 15, 24), (440, 300, 11, 18, 24), (482, 300, 11, 15, 26),
    (488, 300, 11, 18, 26), (582, 300, 12, 17, 28), (588, 300, 12, 20, 28), (594, 302, 14, 23, 28),
]
H_HN = [  # 세폭 (B ≈ H/2) — 주로 보
    (100, 50, 5, 7, 8), (125, 60, 6, 8, 8), (150, 75, 5, 7, 8), (175, 90, 5, 8, 9),
    (198, 99, 4.5, 7, 11), (200, 100, 5.5, 8, 11), (248, 124, 5, 8, 12), (250, 125, 6, 9, 12),
    (298, 149, 5.5, 8, 13), (300, 150, 6.5, 9, 13), (346, 174, 6, 9, 14), (350, 175, 7, 11, 14),
    (396, 199, 7, 11, 16), (400, 200, 8, 13, 16), (446, 199, 8, 12, 18), (450, 200, 9, 14, 18),
    (496, 199, 9, 14, 20), (500, 200, 10, 16, 20), (506, 201, 11, 19, 20),
    (596, 199, 10, 15, 22), (600, 200, 11, 17, 22), (606, 201, 12, 20, 22), (612, 202, 13, 23, 22),
    (692, 300, 13, 20, 28), (700, 300, 13, 24, 28), (792, 300, 14, 22, 28), (800, 300, 14, 26, 28),
    (890, 299, 15, 23, 28), (900, 300, 16, 28, 28), (912, 302, 18, 34, 28),
]
PIPE = [  # D, t
    (60.5, 3.2), (76.3, 3.2), (89.1, 3.2), (101.6, 4.0), (114.3, 4.5), (139.8, 4.5), (139.8, 6.0),
    (165.2, 5.0), (165.2, 7.1), (190.7, 5.3), (190.7, 7.0), (216.3, 6.0), (216.3, 8.2), (267.4, 6.0),
    (267.4, 9.3), (318.5, 6.9), (318.5, 10.3), (355.6, 7.9), (355.6, 12.7), (406.4, 9.5), (406.4, 12.7),
    (457.2, 9.5), (457.2, 12.7), (508.0, 9.5), (508.0, 12.7), (558.8, 12.7), (609.6, 12.7), (609.6, 16.0),
]
BAR = [9, 12, 13, 16, 19, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63, 70, 80, 90, 100]
BOX = [  # H, B, t   (정사각 · 직사각)
    (100, 100, 3.2), (100, 100, 4.5), (100, 100, 6), (125, 125, 4.5), (125, 125, 6), (150, 150, 4.5),
    (150, 150, 6), (150, 150, 9), (175, 175, 6), (175, 175, 9), (200, 200, 6), (200, 200, 9),
    (200, 200, 12), (250, 250, 6), (250, 250, 9), (250, 250, 12), (300, 300, 9), (300, 300, 12),
    (300, 300, 16), (350, 350, 12), (350, 350, 16), (400, 400, 12), (400, 400, 16), (400, 400, 19),
    (400, 400, 22), (450, 450, 19), (450, 450, 22), (500, 500, 22), (500, 500, 25),
    (100, 50, 3.2), (125, 75, 4.5), (150, 100, 4.5), (150, 100, 6), (200, 100, 6), (200, 150, 6),
    (200, 150, 9), (250, 150, 6), (250, 150, 9), (300, 200, 9), (300, 200, 12), (350, 250, 12),
    (400, 200, 12), (400, 300, 16),
]
CHANNEL = [  # H, B, t1, t2, r1
    (75, 40, 5, 7, 8), (100, 50, 5, 7.5, 8), (125, 65, 6, 8, 8), (150, 75, 6.5, 10, 10),
    (150, 75, 9, 12.5, 15), (180, 75, 7, 10.5, 11), (200, 80, 7.5, 11, 12), (200, 90, 8, 13.5, 14),
    (250, 90, 9, 13, 14), (250, 90, 11, 14.5, 17), (300, 90, 9, 13, 14), (300, 90, 10, 15.5, 19),
    (300, 90, 12, 16, 19), (380, 100, 10.5, 16, 18), (380, 100, 13, 16.5, 18), (380, 100, 13, 20, 24),
]
ANGLE = [  # A, B, t, r1   (A: 세로 다리, B: 가로 다리)
    (40, 40, 3, 4.5), (40, 40, 5, 4.5), (45, 45, 4, 6.5), (50, 50, 4, 6.5), (50, 50, 6, 6.5),
    (60, 60, 4, 6.5), (60, 60, 5, 6.5), (65, 65, 6, 8.5), (65, 65, 8, 8.5), (70, 70, 6, 8.5),
    (75, 75, 6, 8.5), (75, 75, 9, 8.5), (75, 75, 12, 8.5), (80, 80, 6, 8.5), (90, 90, 6, 10),
    (90, 90, 7, 10), (90, 90, 10, 10), (90, 90, 13, 10), (100, 100, 7, 10), (100, 100, 10, 10),
    (100, 100, 13, 10), (120, 120, 8, 12), (130, 130, 9, 12), (130, 130, 12, 12), (130, 130, 15, 12),
    (150, 150, 12, 14), (150, 150, 15, 14), (150, 150, 19, 14), (175, 175, 12, 15), (175, 175, 15, 15),
    (200, 200, 15, 17), (200, 200, 20, 17), (200, 200, 25, 17), (250, 250, 25, 24), (250, 250, 35, 24),
    (90, 75, 9, 8.5), (100, 75, 7, 10), (100, 75, 10, 10), (125, 75, 7, 10), (125, 75, 10, 10),
    (125, 75, 13, 10), (125, 90, 10, 10), (125, 90, 13, 10), (150, 90, 9, 12), (150, 90, 12, 12),
    (150, 100, 9, 12), (150, 100, 12, 12), (150, 100, 15, 12),
]

FAMILIES = [
    ("H", "H형강", "KS D 3502"), ("PIPE", "강관(파이프)", "KS D 3566"), ("BAR", "강봉", "원형 봉강"),
    ("BOX", "각형강관(박스)", "KS D 3568"), ("C", "ㄷ형강(C)", "KS D 3502"), ("L", "ㄱ형강(L)", "KS D 3502"),
]
H_CLASS = {  # 키: (이름, 용도, 색)
    "HW": ("광폭 HW", "기둥", "#2563EB"),
    "HM": ("중폭 HM", "보·기둥", "#059669"),
    "HN": ("세폭 HN", "보", "#EA580C"),
}


# ── 기하 ────────────────────────────────────────────────────
def _arc(cx, cy, r, a0, a1, n=10):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def _poly_moments(p):
    """다각형(반시계 +) → A, Sx(=∫y), Sy(=∫x), Ixx(=∫y²), Iyy(=∫x²), Ixy(=∫xy) (원점 기준)"""
    a = sx = sy = ixx = iyy = ixy = 0.0
    m = len(p)
    for k in range(m):
        x0, y0 = p[k]
        x1, y1 = p[(k + 1) % m]
        c = x0 * y1 - x1 * y0
        a += c / 2
        sy += (x0 + x1) * c / 6
        sx += (y0 + y1) * c / 6
        iyy += (x0 * x0 + x0 * x1 + x1 * x1) * c / 12
        ixx += (y0 * y0 + y0 * y1 + y1 * y1) * c / 12
        ixy += (x0 * y1 + 2 * x0 * y0 + 2 * x1 * y1 + x1 * y0) * c / 24
    return a, sx, sy, ixx, iyy, ixy


def _clip(poly, nx, ny, t0):
    out = []
    m = len(poly)
    for k in range(m):
        p, q = poly[k], poly[(k + 1) % m]
        fp, fq = nx * p[0] + ny * p[1] - t0, nx * q[0] + ny * q[1] - t0
        if fp >= 0:
            out.append(p)
        if (fp >= 0) != (fq >= 0):
            r = fp / (fp - fq)
            out.append((p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1])))
    return out


def _sum(shapes, f):
    tot = [0.0] * 6
    for poly, sign in shapes:
        if len(poly) < 3:
            continue
        v = f(poly)
        for i in range(6):
            tot[i] += sign * v[i]
    return tot


def _orient(p):
    a = _poly_moments(p)[0]
    return p if a > 0 else p[::-1]


def _plastic(shapes, axis, a_tot, lo, hi):
    """소성단면계수: 면적을 반으로 나누는 축을 찾아 Zp = A1·d1 + A2·d2"""
    nx, ny = (0.0, 1.0) if axis == "x" else (1.0, 0.0)

    def part(t0, sgn):
        cl = [(_orient(_clip(p, sgn * nx, sgn * ny, sgn * t0)) if len(_clip(p, sgn * nx, sgn * ny, sgn * t0)) >= 3
               else [], s) for p, s in shapes]
        return _sum(cl, _poly_moments)
    for _ in range(60):
        mid = (lo + hi) / 2
        if part(mid, 1)[0] > a_tot / 2:
            lo = mid
        else:
            hi = mid
    t0 = (lo + hi) / 2
    up, dn = part(t0, 1), part(t0, -1)
    k = 1 if axis == "x" else 2
    return abs(up[k] - up[0] * t0) + abs(dn[k] - dn[0] * t0)


def props_of(shapes, bbox):
    """shapes: [(다각형, +1 | −1)].  bbox: (xmin, xmax, ymin, ymax).  반환 dict (mm 단위)"""
    shapes = [(_orient(p), s) for p, s in shapes]
    a, sx, sy, ixx, iyy, ixy = _sum(shapes, _poly_moments)
    cx, cy = sy / a, sx / a
    ix = ixx - a * cy * cy
    iy = iyy - a * cx * cx
    ixy_c = ixy - a * cx * cy
    xmin, xmax, ymin, ymax = bbox
    avg = (ix + iy) / 2
    rad = math.sqrt(((ix - iy) / 2) ** 2 + ixy_c ** 2)
    iu, iv = avg + rad, avg - rad
    return {"A": a, "cx": cx, "cy": cy, "Ix": ix, "Iy": iy, "Ixy": ixy_c, "Iu": iu, "Iv": iv,
            "Zx": ix / max(ymax - cy, cy - ymin), "Zy": iy / max(xmax - cx, cx - xmin),
            "Zpx": _plastic(shapes, "x", a, ymin, ymax), "Zpy": _plastic(shapes, "y", a, xmin, xmax),
            "rx": math.sqrt(ix / a), "ry": math.sqrt(iy / a), "rv": math.sqrt(max(iv, 0) / a)}


# ── 단면 모양 ───────────────────────────────────────────────
def h_outline(H, B, t1, t2, r):
    """도심 = 원점"""
    y0, y1 = -H / 2, H / 2
    w = t1 / 2
    p = [(-B / 2, y0), (B / 2, y0), (B / 2, y0 + t2)]
    p += _arc(w + r, y0 + t2 + r, r, 270, 180)
    p += _arc(w + r, y1 - t2 - r, r, 180, 90)
    p += [(B / 2, y1 - t2), (B / 2, y1), (-B / 2, y1), (-B / 2, y1 - t2)]
    p += _arc(-w - r, y1 - t2 - r, r, 90, 0)
    p += _arc(-w - r, y0 + t2 + r, r, 0, -90)
    p += [(-B / 2, y0 + t2)]
    return [p]


CH_SLOPE = 0.08       # ㄷ형강 플랜지 안쪽면 경사 (두께 변화율) — KS 표값에 맞춤


def channel_outline(H, B, t1, t2, r):
    """웨브 바깥면 x = 0, 아래 끝 y = −H/2.  플랜지는 중앙 두께 t2, 안쪽면 경사 CH_SLOPE, 끝 둥글기 r/2"""
    y0, y1 = -H / 2, H / 2
    half = (B - t1) / 2
    ti, to = t2 + CH_SLOPE * half, t2 - CH_SLOPE * half
    r2 = r / 2
    p = [(0, y0), (B, y0), (B, y0 + to - r2)]
    p += _arc(B - r2, y0 + to - r2, r2, 0, 90, 6)
    p += [(t1 + r, y0 + ti - CH_SLOPE * r)]
    p += _arc(t1 + r, y0 + ti + r, r, 270, 180)
    p += _arc(t1 + r, y1 - ti - r, r, 180, 90)
    p += [(t1 + r, y1 - ti + CH_SLOPE * r)]
    p += _arc(B - r2, y1 - to + r2, r2, 270, 360, 6)
    p += [(B, y1), (0, y1)]
    return [p]


def angle_outline(A, B, t, r):
    """모서리(뒷면) = 원점, 세로 다리 높이 A, 가로 다리 폭 B, 끝 둥글기 r/2"""
    r2 = r / 2
    p = [(0, 0), (B, 0), (B, t - r2)]
    p += _arc(B - r2, t - r2, r2, 0, 90, 6)
    p += _arc(t + r, t + r, r, 270, 180)
    p += _arc(t - r2, A - r2, r2, 0, 90, 6)
    p += [(0, A)]
    return [p]


def rrect(H, B, r, n=8):
    if r <= 0:
        return [(-B / 2, -H / 2), (B / 2, -H / 2), (B / 2, H / 2), (-B / 2, H / 2)]
    p = []
    for cx, cy, a0 in ((B / 2 - r, -H / 2 + r, 270), (B / 2 - r, H / 2 - r, 0), (-B / 2 + r, H / 2 - r, 90),
                       (-B / 2 + r, -H / 2 + r, 180)):
        p += _arc(cx, cy, r, a0, a0 + 90, n)
    return p


# ── 목록 만들기 ──────────────────────────────────────────────
def _fmt(v):
    return f"{v:g}"


def _entry(fam, name, dims, pr, extra=None, cls=None):
    e = {"family": fam, "name": name, "dims": dims, "cls": cls,
         "A": pr["A"] / 100, "W": pr["A"] * DENSITY, "Ix": pr["Ix"] / 1e4, "Iy": pr["Iy"] / 1e4,
         "Zx": pr["Zx"] / 1e3, "Zy": pr["Zy"] / 1e3, "Zpx": pr["Zpx"] / 1e3, "Zpy": pr["Zpy"] / 1e3,
         "rx": pr["rx"] / 10, "ry": pr["ry"] / 10}
    e.update(extra or {})
    return e


def h_torsion(H, B, t1, t2, r):
    """압연 H형강 비틀림상수 (필릿 포함, El Darwish–Johnston 식)"""
    j1 = B * t2 ** 3 * (1 / 3.0 - 0.21 * t2 / B * (1 - t2 ** 4 / (12 * B ** 4)))
    j2 = (H - 2 * t2) * t1 ** 3 / 3.0
    alpha = min(t1, t2) / max(t1, t2) * (0.15 + 0.1 * r / t2)
    dd = ((t2 + r) ** 2 + t1 * (r + t1 / 4)) / (2 * r + t2)
    return 2 * j1 + j2 + 2 * alpha * dd ** 4


def h_entry(H, B, t1, t2, r, cls=None):
    pr = props_of([(p, 1) for p in h_outline(H, B, t1, t2, r)], (-B / 2, B / 2, -H / 2, H / 2))
    j = h_torsion(H, B, t1, t2, r)
    cw = pr["Iy"] * (H - t2) ** 2 / 4.0
    return _entry("H", f"H-{_fmt(H)}×{_fmt(B)}×{_fmt(t1)}×{_fmt(t2)}", {"H": H, "B": B, "t1": t1, "t2": t2, "r": r},
                  pr, {"J": j / 1e4, "Cw": cw / 1e6, "bt": B / 2 / t2, "htw": (H - 2 * t2 - 2 * r) / t1}, cls)


def build_h():
    return [h_entry(*d, cls=cls) for cls, lst in (("HW", H_HW), ("HM", H_HM), ("HN", H_HN)) for d in lst]


def pipe_entry(D, t):
    d = D - 2 * t
    a = math.pi / 4 * (D ** 2 - d ** 2)
    i = math.pi / 64 * (D ** 4 - d ** 4)
    pr = {"A": a, "Ix": i, "Iy": i, "Zx": i / (D / 2), "Zy": i / (D / 2), "Zpx": (D ** 3 - d ** 3) / 6,
          "Zpy": (D ** 3 - d ** 3) / 6, "rx": math.sqrt(i / a), "ry": math.sqrt(i / a)}
    return _entry("PIPE", f"P-{_fmt(D)}×{_fmt(t)}", {"D": D, "t": t}, pr, {"J": 2 * i / 1e4, "Dt": D / t})


def box_entry(H, B, t):
    ro, ri = 2 * t, t
    pr = props_of([(rrect(H, B, ro), 1), (rrect(H - 2 * t, B - 2 * t, ri), -1)], (-B / 2, B / 2, -H / 2, H / 2))
    am = (H - t) * (B - t)
    j = 4 * am ** 2 * t / (2 * ((H - t) + (B - t)))
    return _entry("BOX", f"□-{_fmt(H)}×{_fmt(B)}×{_fmt(t)}", {"H": H, "B": B, "t": t, "r": ro}, pr,
                  {"J": j / 1e4, "bt": (max(H, B) - 3 * t) / t})


def channel_entry(H, B, t1, t2, r):
    pr = props_of([(p, 1) for p in channel_outline(H, B, t1, t2, r)], (0, B, -H / 2, H / 2))
    return _entry("C", f"C-{_fmt(H)}×{_fmt(B)}×{_fmt(t1)}×{_fmt(t2)}", {"H": H, "B": B, "t1": t1, "t2": t2, "r": r},
                  pr, {"Cy": pr["cx"] / 10})


def angle_entry(A, B, t, r):
    pr = props_of([(p, 1) for p in angle_outline(A, B, t, r)], (0, B, 0, A))
    return _entry("L", f"L-{_fmt(A)}×{_fmt(B)}×{_fmt(t)}", {"A": A, "B": B, "t": t, "r": r}, pr,
                  {"Cx": pr["cx"] / 10, "Cy": pr["cy"] / 10, "rv": pr["rv"] / 10, "eq": A == B})


def make(fam, dims):
    """사용자 치수 → 단면 (dims: 종류별 키)"""
    d = dims
    if fam == "H":
        return h_entry(d["H"], d["B"], d["t1"], d["t2"], d["r"])
    if fam == "BOX":
        return box_entry(d["H"], d["B"], d["t"])
    if fam == "PIPE":
        return pipe_entry(d["D"], d["t"])
    if fam == "C":
        return channel_entry(d["H"], d["B"], d["t1"], d["t2"], d["r"])
    if fam == "L":
        return angle_entry(d["A"], d["B"], d["t"], d["r"])
    raise KeyError(fam)


def find(fam, name):
    return next((e for e in sections(fam) if e["name"] == name), None)


def build_pipe():
    return [pipe_entry(D, t) for D, t in PIPE]


def build_bar():
    out = []
    for D in BAR:
        a = math.pi / 4 * D ** 2
        i = math.pi / 64 * D ** 4
        pr = {"A": a, "Ix": i, "Iy": i, "Zx": i / (D / 2), "Zy": i / (D / 2), "Zpx": D ** 3 / 6, "Zpy": D ** 3 / 6,
              "rx": D / 4, "ry": D / 4}
        out.append(_entry("BAR", f"RB-φ{_fmt(D)}", {"D": D}, pr, {"J": 2 * i / 1e4}))
    return out


def build_box():
    return [box_entry(*d) for d in BOX]


def build_channel():
    return [channel_entry(*d) for d in CHANNEL]


def build_angle():
    return [angle_entry(*d) for d in ANGLE]


_cache = {}


def sections(fam):
    if fam not in _cache:
        _cache[fam] = {"H": build_h, "PIPE": build_pipe, "BAR": build_bar, "BOX": build_box, "C": build_channel,
                       "L": build_angle}[fam]()
    return _cache[fam]


def outline(e):
    """그리기용 [(다각형, 구멍 여부)] — 도심 기준 좌표"""
    d = e["dims"]
    f = e["family"]
    if f == "H":
        return [(p, False) for p in h_outline(d["H"], d["B"], d["t1"], d["t2"], d["r"])]
    if f == "BOX":
        return [(rrect(d["H"], d["B"], 2 * d["t"]), False),
                (rrect(d["H"] - 2 * d["t"], d["B"] - 2 * d["t"], d["t"]), True)]
    if f in ("PIPE", "BAR"):
        D = d["D"]
        out = [(_arc(0, 0, D / 2, 0, 360, 72)[:-1], False)]
        if f == "PIPE":
            out.append((_arc(0, 0, D / 2 - d["t"], 0, 360, 72)[:-1], True))
        return out
    if f == "C":
        cx = e["Cy"] * 10
        return [([(x - cx, y) for x, y in p], False) for p in channel_outline(d["H"], d["B"], d["t1"], d["t2"], d["r"])]
    if f == "L":
        cx, cy = e["Cx"] * 10, e["Cy"] * 10
        return [([(x - cx, y - cy) for x, y in p], False) for p in angle_outline(d["A"], d["B"], d["t"], d["r"])]
    return []
