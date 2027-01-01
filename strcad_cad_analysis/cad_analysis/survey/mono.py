"""전차도면에서 색 표시(손상 번호 · 균열 · 보수공법 색)만 빼고 흑백 도면만 남기기 — 화면 · DXF 용. 원래 그림과 PDF 는 그대로 둠

· render(src, scale, crop) : PDF 에서 색 있는 선 · 글자를 빼고 그림 → 표시 밑에 가려졌던 도면선도 나옴
· wipe(img)                : 그림(스캔 · 사진)에서 색 있는 점만 하얗게 (PDF 가 없을 때, 남은 로고 등)
· make(res)                : 도면 한 장의 흑백 그림 파일 만들기 ({그림}_mono.png)
"""
from __future__ import annotations

import ctypes
import json
import os

SAT = 40                                               # 색으로 보는 기준: RGB 가장 큰 값 - 작은 값 (0 ~ 255)


def mono_path(res):
    p = getattr(res, "bg_image", "") or ""
    return os.path.splitext(p)[0] + "_mono.png" if p else ""


def ready(res):
    """이미 만든 흑백 그림이 있나 (도면 그림보다 새것)"""
    q = mono_path(res)
    try:
        return bool(q) and os.path.getmtime(q) >= os.path.getmtime(res.bg_image)
    except OSError:
        return False


def wipe(img):
    """색 있는 점 → 흰색 (가장자리는 부드럽게)"""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB"))
    s = a.max(axis=2).astype(np.int16) - a.min(axis=2)
    if int(s.max(initial=0)) <= SAT // 2:
        return img.convert("RGB")
    k = np.clip((s - SAT / 2) / (SAT / 2), 0, 1)[..., None].astype(np.float32)
    return Image.fromarray((a * (1 - k) + 255 * k).astype(np.uint8), "RGB")


def gray_marks(src):
    """회색 손상 번호(유지관리 등) → {'rings': [(cx, cy, r)], 'bars': [(x0, y0, x1, y1)]} (pdfminer 쪽 좌표).
    도면선도 회색이라 색으로는 못 가르므로, 동그라미 안의 번호와 거기 닿은 화살표만"""
    from cad_analysis.survey import prev_report as PR
    pl = PR._layout(src[0], src[1], laparams=False)
    return gray_of(PR.ring_numbers(pl) if pl is not None else [])


def gray_of(nums):
    """ring_numbers 결과 → 회색 번호만"""
    out = {"rings": [], "bars": [], "areas": []}        # areas = 화살표 하나가 차지하는 범위 (머리 · 자루가 한 도형인 것)
    for n in nums:
        if max(n["col"]) - min(n["col"]) <= SAT / 255:
            out["rings"].append([*n["c"], n["r"]])
            out["bars"] += [list(b) for b in n["bars"] + n["glyphs"]]
            bs = n["bars"]
            a = [f(b[i] for b in bs) for i, f in enumerate((min, min, max, max))] if bs else None
            if a and max(a[2] - a[0], a[3] - a[1]) < 90:
                out["areas"].append(a)
    return out


def _colors(o, R):
    """화면에 실제로 칠해지는 색들 [(r, g, b)]"""
    fill = stroke = True
    if o.type == R.FPDF_PAGEOBJ_PATH:
        m, s = ctypes.c_int(), ctypes.c_int()
        R.FPDFPath_GetDrawMode(o, m, s)
        fill, stroke = bool(m.value), bool(s.value)
    elif o.type == R.FPDF_PAGEOBJ_TEXT:
        stroke = False
    out = []
    for on, f in ((fill, R.FPDFPageObj_GetFillColor), (stroke, R.FPDFPageObj_GetStrokeColor)):
        v = [ctypes.c_uint() for _ in range(4)]
        if on and f(o, *v):
            out.append(tuple(x.value for x in v[:3]))
    return out


def _filled(o, R):
    import ctypes
    m, s = ctypes.c_int(), ctypes.c_int()
    R.FPDFPath_GetDrawMode(o, m, s)
    return bool(m.value)


def _strip(pg, gray):
    """쪽에서 색 표시를 뺌 (열어 둔 동안만 — 파일로 저장하지 않음)"""
    import pypdfium2.raw as R
    x0, y0, x1, y1 = pg.get_mediabox()
    a, b, c, d, e, f = {90: (0, -1, 1, 0, -y0, x1), 180: (-1, 0, 0, -1, x1, y1), 270: (0, 1, -1, 0, y1, -x0)}.get(
        pg.get_rotation(), (1, 0, 0, 1, -x0, -y0))     # PDF 좌표 → pdfminer 쪽 좌표

    def box(o):
        p = o.get_bounds()
        xs, ys = [a * p[i] + c * p[j] + e for i, j in ((0, 1), (2, 3))], [b * p[i] + d * p[j] + f for i, j in ((0, 1), (2, 3))]
        return min(xs), min(ys), max(xs), max(ys)
    rings = [tuple(r) for r in gray.get("rings", ())]
    bars = {}
    for q in gray.get("bars", ()):
        bars.setdefault((round((q[0] + q[2]) / 2), round((q[1] + q[3]) / 2)), []).append(q)
    gone, white, spots = [], [], [(x, y, r) for x, y, r in rings]
    for o in list(pg.get_objects(max_depth=1)):
        if o.type not in (R.FPDF_PAGEOBJ_PATH, R.FPDF_PAGEOBJ_TEXT):
            continue
        cs = _colors(o, R)
        if any(max(v) - min(v) > SAT for v in cs):
            gone.append(o)
            q = box(o)
            if q[2] - q[0] < 60 and q[3] - q[1] < 60:
                spots.append(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, 0))
            continue
        if cs and all(min(v) > 250 for v in cs):
            white.append(o)
            continue
        if not rings or not cs or max(cs[0]) < 50:
            continue
        q = box(o)
        cx, cy, half = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2, max(q[2] - q[0], q[3] - q[1]) / 2
        hit = False
        for rx, ry, r in rings:
            dist = ((cx - rx) ** 2 + (cy - ry) ** 2) ** 0.5
            if dist > r + 2:
                continue
            if o.type == R.FPDF_PAGEOBJ_TEXT:
                hit = dist < r
            else:                                      # 동그라미 전체 또는 테두리 조각
                hit = (dist < 1 and abs(half - r) < 1.5) or (half < 0.35 * r and abs(dist - r) < 0.12 * r)
            if hit:
                break
        if not hit and bars and o.type == R.FPDF_PAGEOBJ_PATH:
            kx, ky = round(cx), round(cy)
            edge = 3 if 4 <= R.FPDFPath_CountSegments(o) <= 6 and not _filled(o, R) else 1.2       # 막대 테두리는 선 굵기 · 모서리만큼 범위가 큼
            hit = any(all(abs(u - v) < edge for u, v in zip(q, w)) and abs(cx - (w[0] + w[2]) / 2) < 1.2 and abs(cy - (w[1] + w[3]) / 2) < 1.2
                      for i in (-1, 0, 1) for j in (-1, 0, 1) for w in bars.get((kx + i, ky + j), ()))
        if not hit and o.type == R.FPDF_PAGEOBJ_PATH and _filled(o, R):        # 숫자 여러 개 · 화살표 전체가 한 도형인 것
            hit = (any(((cx - rx) ** 2 + (cy - ry) ** 2) ** 0.5 < 0.5 * r and half < r for rx, ry, r in rings)
                   or any(q[0] > v[0] - 3 and q[1] > v[1] - 3 and q[2] < v[2] + 3 and q[3] < v[3] + 3 for v in gray.get("areas", ())))
        if hit:
            gone.append(o)
    grid = {}
    for x, y, r in spots:
        grid.setdefault((int(x // 30), int(y // 30)), []).append((x, y))
    for o in white:                                    # 번호 밑에 깔린 흰 바탕 → 같이 빼야 가려진 도면선이 보임
        q = box(o)
        if q[2] - q[0] > 60 or q[3] - q[1] > 60:
            continue
        gx, gy = int((q[0] + q[2]) / 60), int((q[1] + q[3]) / 60)
        if any(q[0] <= x <= q[2] and q[1] <= y <= q[3] for i in (-1, 0, 1) for j in (-1, 0, 1) for x, y in grid.get((gx + i, gy + j), ())):
            gone.append(o)
    for o in gone:
        pg.remove_obj(o)
    return len(gone)


def render(src, gray, size=None, long_px=6000, frac=(0, 0, 1, 1)):
    """PDF (경로, 쪽) → 색 표시를 뺀 그림. frac = 보이는 부분 (위가 0), size = 그 그림 크기"""
    import pypdfium2 as pdfium
    from cad_analysis.survey.sheets import _PDF_LOCK
    with _PDF_LOCK:
        doc = pdfium.PdfDocument(src[0])
        try:
            pg = doc[src[1]]
            _strip(pg, gray)
            pw, ph = pg.get_size()
            x0, y0, x1, y1 = frac
            k = size[0] / max((x1 - x0) * pw, 1e-6) if size else long_px / max(pw, ph)
            im = pg.render(scale=k, crop=(x0 * pw, (1 - y1) * ph, (1 - x1) * pw, y0 * ph),
                           fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
        finally:
            doc.close()
    im = wipe(im)
    return im.resize(tuple(size)) if size and im.size != tuple(size) else im


def _gray_path(res):
    return os.path.splitext(mono_path(res))[0] + ".json"


def save_gray(res, gray):
    with open(_gray_path(res), "w", encoding="utf-8") as f:
        json.dump(gray, f)


def load_gray(res):
    try:
        with open(_gray_path(res), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def make(res):
    """흑백 그림 만들기 → 파일 경로 (몇 초 걸림 — 작업 스레드에서)"""
    from PIL import Image
    from cad_analysis.survey import sheets as SH
    out = mono_path(res)
    with Image.open(res.bg_image) as im:
        size = im.size
        src = SH.pdf_source(res)
        if src is None:
            img = wipe(im)
    if src is not None:
        gray = load_gray(res)                           # 분석할 때 이미 찾아 둔 것
        if not gray:
            gray = gray_marks(src)
            save_gray(res, gray)
        img = render(src, gray, size=size)
    tmp = out + ".tmp"
    img.save(tmp, "PNG")
    os.replace(tmp, out)
    return out
