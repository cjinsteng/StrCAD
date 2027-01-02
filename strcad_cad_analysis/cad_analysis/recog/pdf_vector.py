"""PDF 도면 → DrawingData (벡터 선 그대로)

CAD 에서 내보낸 PDF 는 선이 벡터(경로)로 들어 있다. 그림으로 바꿔 사진처럼 인식하는 것보다
선 좌표를 그대로 읽는 쪽이 훨씬 정확하다 (pdfminer.six · MIT).

· 1pt = 25.4/72 mm (용지) × 축척 N → 실제 mm.  PDF 는 DXF 처럼 Y 가 위로 증가.
· 레이어가 없으므로 [선 색 · 굵기 · 점선 여부] 가 같은 선끼리 하나의 '레이어'로 묶는다
  (CAD 의 레이어별 색·굵기가 PDF 에 그대로 남는 경우가 많음).
· 칠해진 닫힌 도형(기둥 해치 등)은 hatches 로 넣는다.
· 선이 거의 없는 PDF(스캔본) 는 None → 래스터(사진) 방식으로.
"""
from __future__ import annotations

import math
from collections import Counter

from cad_analysis.recog.dxf_loader import DrawingData, LayerData
from cad_analysis.common.model import Segment, TextItem

PT_MM = 25.4 / 72.0
MAX_PATHS = 400_000


def _hex(c):
    if c is None:
        return "000000"
    if isinstance(c, (int, float)):
        v = int(max(0, min(1, float(c))) * 255)
        return f"{v:02x}" * 3
    try:
        vals = [float(x) for x in c]
    except (TypeError, ValueError):
        return "000000"
    if len(vals) == 1:
        v = int(max(0, min(1, vals[0])) * 255)
        return f"{v:02x}" * 3
    if len(vals) == 3:
        return "".join(f"{int(max(0, min(1, v)) * 255):02x}" for v in vals)
    if len(vals) == 4:                         # CMYK
        cc, m, y, k = vals
        return "".join(f"{int(255 * (1 - min(1, x + k))):02x}" for x in (cc, m, y))
    return "000000"


MISSING_HINT = "명령 프롬프트에서  pip install pdfminer.six  (설치 파일 버전에는 들어 있음)"
MISSING_MSG = "PDF 벡터 선을 읽는 모듈(pdfminer.six)이 설치되어 있지 않습니다.\n" + MISSING_HINT


def available():
    try:
        import importlib.util
        return importlib.util.find_spec("pdfminer") is not None
    except Exception:       # noqa: BLE001
        return False


def load_pdf_vector(path, page=0, scale=100.0, log=print, min_paths=200):
    """PDF 한 쪽 → (DrawingData, 정보 dict) · 벡터 선이 min_paths 개보다 적으면 (None, 정보)."""
    try:
        from pdfminer.high_level import extract_pages
    except ImportError as e:
        raise RuntimeError(MISSING_MSG) from e
    from pdfminer.layout import LAParams, LTCurve, LTChar
    k = PT_MM * float(scale)                    # mm per pt
    layers: dict[str, LayerData] = {}
    info = {"paths": 0, "texts": 0, "rotate": 0}

    def L(name):
        ld = layers.get(name)
        if ld is None:
            ld = layers[name] = LayerData(name)
        return ld

    def add_curve(o):
        if info["paths"] >= MAX_PATHS:
            return
        pts = [(float(x) * k, float(y) * k) for x, y in (getattr(o, "pts", None) or [])]
        if len(pts) < 2:
            return
        stroke, fill = bool(getattr(o, "stroke", True)), bool(getattr(o, "fill", False))
        lw = float(getattr(o, "linewidth", 0) or 0)
        dash = getattr(o, "dashing_style", None)
        dashed = bool(dash and dash[0]) if isinstance(dash, (tuple, list)) else False
        col = _hex(getattr(o, "stroking_color", None) if stroke else getattr(o, "non_stroking_color", None))
        tag = "FILL" if fill and not stroke else f"W{lw:.2f}" + ("_DASH" if dashed else "")
        ld = L(f"PDF_{col}_{tag}")
        info["paths"] += 1
        closed = math.dist(pts[0], pts[-1]) < 1.0 or type(o).__name__ == "LTRect" or fill
        if closed and math.dist(pts[0], pts[-1]) < 1.0:
            pts = pts[:-1]
        if closed and len(pts) >= 3:
            if fill:
                ld.hatches.append(pts)
                ld.counts["HATCH"] += 1
            else:
                ld.polygons.append(pts)
                ld.counts["LWPOLYLINE"] += 1
        ring = pts + [pts[0]] if closed and len(pts) >= 3 else pts
        for a, b in zip(ring, ring[1:]):
            if math.dist(a, b) < 0.5:
                continue
            sg = Segment(a[0], a[1], b[0], b[1], ld.name)
            ld.segments.append(sg)
            if len(pts) == 2 or (closed and not fill):
                ld.line_segments.append(sg)
        ld.counts["LINE"] += 1

    def add_text(line):
        t = line.get_text().strip()
        if not t:
            return
        chars = [c for c in line if isinstance(c, LTChar)]
        ang = 0.0
        if chars:
            m = chars[0].matrix
            ang = math.degrees(math.atan2(m[1], m[0]))
        x0, y0, x1, y1 = line.bbox
        hh = (min(x1 - x0, y1 - y0) if abs(ang) > 45 else (y1 - y0))
        ld = L("PDF_TEXT")
        ld.texts.append(TextItem(t, (x0 + x1) / 2 * k, (y0 + y1) / 2 * k, ang, hh * k, "PDF_TEXT"))
        ld.counts["TEXT"] += 1
        info["texts"] += 1

    def walk(o):
        for c in getattr(o, "_objs", []):
            nm = type(c).__name__
            if nm in ("LTTextLineHorizontal", "LTTextLineVertical"):
                add_text(c)
            elif isinstance(c, LTCurve):
                add_curve(c)
            elif hasattr(c, "_objs") and not isinstance(c, LTChar):
                walk(c)

    for lp in extract_pages(path, page_numbers=[page], laparams=LAParams(detect_vertical=True, boxes_flow=None)):
        info["rotate"] = getattr(lp, "rotate", 0) % 360
        walk(lp)
        info["size_mm"] = ((lp.bbox[2] - lp.bbox[0]) * PT_MM, (lp.bbox[3] - lp.bbox[1]) * PT_MM)
    log(f"PDF {page + 1}쪽 벡터: 선 경로 {info['paths']:,}개 · 글자 {info['texts']:,}개 · 레이어(색·굵기) {len(layers)}개"
        f" · 1pt = {k:.2f}mm (축척 1/{scale:g})")
    if info["paths"] < min_paths:
        return None, info
    xs, ys = [], []
    for ld in layers.values():
        for s in ld.segments:
            xs += [s.x1, s.x2]; ys += [s.y1, s.y2]
    ext = (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 1.0, 1.0)
    return DrawingData(path, layers, ext, 4), info


def guess_roles(dd: DrawingData) -> dict:
    """PDF 레이어(색·굵기) 역할 추정 → {layer: (role, 근거)}.
    글자 → 부재명 혼합, 도면 폭 절반 넘게 긴 선 위주 → 그리드, 선이 충분하면 형상 자동판별."""
    from cad_analysis.recog.classifier import parse_label
    x0, y0, x1, y1 = dd.extents
    span = max(x1 - x0, y1 - y0, 1.0)
    out = {}
    for name, ld in dd.layers.items():
        if ld.texts and not ld.segments:
            good = sum(1 for t in ld.texts[:400] if parse_label(t.text))
            out[name] = ("member_text", "PDF 글자") if good >= 3 else ("ignore", "PDF 글자")
            continue
        n = len(ld.segments) + len(ld.hatches)
        if n == 0:
            out[name] = ("ignore", "PDF")
            continue
        lens = sorted(s.length for s in ld.segments)
        med = lens[len(lens) // 2] if lens else 0
        if "FILL" in name and name.startswith("PDF_ffffff"):
            out[name] = ("ignore", "PDF 흰 바탕")
        elif lens and (med > 0.35 * span or ("_DASH" in name and med > 0.12 * span)) and len(lens) <= 400:
            out[name] = ("grid", "PDF 긴 선" + (" (점선)" if "_DASH" in name else ""))
        elif "FILL" in name and len(ld.hatches) >= 3:
            out[name] = ("column", "PDF 칠한 도형")
        elif n >= 8:
            out[name] = ("auto", "PDF 형상")
        else:
            out[name] = ("ignore", "PDF 선 적음")
    return out


def raster_drawing(img_path, corners=None, k_mm=None, paper="A3", scale=200, use_ocr=True, log=print):
    """사진·스캔 그림 → (펴진 그림 BGR, DrawingData, k_mm) — 래스터 인식 스타일 (photo_plan.vectorize)."""
    from cad_analysis.recog import photo_plan as PP
    return PP.recognize(img_path, corners=corners, k_mm=k_mm, paper=paper, scale=scale, use_ocr=use_ocr, log=log)


def raster_roles(dd: DrawingData) -> dict:
    from cad_analysis.recog.photo_plan import PHOTO_ROLES
    return {n: (PHOTO_ROLES.get(n, "ignore"), "사진 인식") for n in dd.layers}


def counts(dd):
    c = Counter()
    for ld in dd.layers.values():
        c["segments"] += len(ld.segments)
        c["texts"] += len(ld.texts)
    return c
