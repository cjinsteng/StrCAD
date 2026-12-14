"""전차도면 → 구조평면도/건축평면도 겹치기 — 두 기준점으로 맞추고(크기·회전·이동), 색 있는 부분만 투명 그림으로

· similarity(s1, s2, d1, d2) : 전차도면 점 → 평면도 점 (z' = a·z + b, 복소수)
· color_only(img)            : 회색·검정 도면선과 흰 바탕은 지우고 색(빨강 번호 · 표시 …)만 남김 (RGBA)
· build(...)                 : 평면도 좌표로 옮긴 투명 그림 + 그 범위 (mm)
"""
from __future__ import annotations


def similarity(s1, s2, d1, d2):
    """두 점 짝 → (a, b) 복소수 : 평면도 = a · 전차도면 + b"""
    zs1, zs2, zd1, zd2 = complex(*s1), complex(*s2), complex(*d1), complex(*d2)
    if abs(zs2 - zs1) < 1e-9:
        raise ValueError("전차도면 기준점 두 개가 같은 자리입니다.")
    a = (zd2 - zd1) / (zs2 - zs1)
    return a, zd1 - a * zs1


def apply(T, x, y):
    a, b = T
    z = a * complex(x, y) + b
    return z.real, z.imag


def color_only(img, sat=60, keep_dark_color=True):
    """RGB → RGBA : 채도(max-min)가 sat 이상인 곳만 남김 (가장자리는 반투명)"""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    mx, mn = a.max(axis=2), a.min(axis=2)
    s = mx - mn
    alpha = np.clip((s - sat * 0.5) * (255.0 / max(1, sat * 0.5)), 0, 255)
    if keep_dark_color:
        alpha[mx < 40] = 0                                   # 검정은 버림
    out = np.dstack([a.astype(np.uint8), alpha.astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def build(src_img_path, src_rect, T, clip=None, long_px=6000):
    """→ (RGBA 그림, 평면도 범위 (x0, y0, x1, y1)) · clip = 평면도 범위(넘치는 곳 자르기)"""
    from PIL import Image
    img = Image.open(src_img_path)
    rgba = color_only(img)
    sx0, sy0, sx1, sy1 = src_rect
    iw, ih = rgba.size
    ks = (sx1 - sx0) / iw                                   # 전차도면 mm / px
    cs = [apply(T, x, y) for x, y in ((sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1))]
    R = [min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs)]
    if clip:
        cx0, cy0, cx1, cy1 = clip
        mx, my = (cx1 - cx0) * 0.1, (cy1 - cy0) * 0.1
        R = [max(R[0], cx0 - mx), max(R[1], cy0 - my), min(R[2], cx1 + mx), min(R[3], cy1 + my)]
        if R[2] <= R[0] or R[3] <= R[1]:
            raise ValueError("맞춘 전차도면이 평면도 범위 밖에 있습니다 — 기준점을 확인하세요.")
    a, b = T
    k = ks * abs(a)                                          # 평면도 mm / px (해상도 그대로)
    W, H = (R[2] - R[0]) / k, (R[3] - R[1]) / k
    if max(W, H) > long_px:
        k *= max(W, H) / long_px
        W, H = (R[2] - R[0]) / k, (R[3] - R[1]) / k
    W, H = max(1, int(round(W))), max(1, int(round(H)))
    ia = 1 / a
    br = -b / a
    ar, ai = ia.real, ia.imag
    # 출력 (u, v) → 평면도 X = R0 + u·k, Y = R3 − v·k → 전차도면 z = ia·Z + br → 픽셀 i = (x − sx0)/ks, j = (sy1 − y)/ks
    c0 = ar * R[0] - ai * R[3] + br.real
    f0 = ai * R[0] + ar * R[3] + br.imag
    data = (ar * k / ks, ai * k / ks, (c0 - sx0) / ks,
            -ai * k / ks, ar * k / ks, (sy1 - f0) / ks)
    out = rgba.transform((W, H), Image.AFFINE, data, resample=Image.BILINEAR, fillcolor=(0, 0, 0, 0))
    return out, tuple(R)
