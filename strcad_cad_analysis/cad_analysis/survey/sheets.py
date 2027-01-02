"""도면 없이 현장조사 — 빈 도면(격자) · 사진/이미지 도면 만들기, 축척 맞추기, 배경 이미지 그리기.

좌표 단위는 mm, y 위쪽(+). 이미지 픽셀 (u, v)[v 아래쪽] → 도면 (x0 + u·k, y1 − v·k).
배경 이미지는 ~/.strcad/sheets/<uid>.jpg 로 복사해 두고 분석 결과(res.bg_image)에 경로를 기록한다.
"""
from __future__ import annotations

import math
import os
import re
import threading
import uuid

from cad_analysis.common.model import AnalysisResult, Segment
from cad_analysis.recog import pdf_plan as PD

SHEET_DIR = os.path.join(os.path.expanduser("~"), ".strcad", "sheets")
MAX_SIDE = 4000            # 저장할 배경 이미지 최대 변 (px)


def new_uid() -> str:
    return "sh_" + uuid.uuid4().hex[:16]


def grid_lines(w, h, layer="blank"):
    """빈 도면용 연한 격자 (1 m, 넓으면 5 m) + 테두리."""
    step = 1000.0 if max(w, h) <= 60000 else 5000.0
    out = []
    x = 0.0
    while x <= w + 1:
        out.append(Segment(x, 0.0, x, h, layer))
        x += step
    y = 0.0
    while y <= h + 1:
        out.append(Segment(0.0, y, w, y, layer))
        y += step
    return out


def new_blank(width_m=30.0, height_m=20.0) -> AnalysisResult:
    w, h = float(width_m) * 1000, float(height_m) * 1000
    res = AnalysisResult(extents=(0.0, 0.0, w, h), source_file="", kind="blank")
    res.background = grid_lines(w, h)
    res.sheet_uid = new_uid()
    return res


def image_ok(path) -> bool:
    """도면 그림 파일이 온전한지 — 없음 · 빈 파일 · 저장하다 끊긴 파일이면 False (그림 전체를 풀지 않고 앞뒤만 봄)"""
    try:
        if not path or os.path.getsize(path) < 16:
            return False
        Image, _ = _pil()
        with Image.open(path) as im:
            fmt = im.format
        with open(path, "rb") as f:
            f.seek(-min(64, os.path.getsize(path)), os.SEEK_END)
            tail = f.read()
    except Exception:       # noqa: BLE001
        return False
    if {"JPEG": b"\xff\xd9", "PNG": b"IEND"}.get(fmt, b"") in tail:
        return True
    try:                                    # 끝 표시 뒤에 카메라 정보가 붙은 사진(갤럭시 등)일 수 있음 → 실제로 풀어 봄
        with Image.open(path) as im:
            im.load()
        return True
    except Exception:       # noqa: BLE001
        return False


def store_bytes(data: bytes, uid: str) -> str:
    """받은 그림(조사 파일 안의 도면 그림)을 도면 폴더에 저장 → 경로. 다 쓴 뒤에 이름을 바꿔 반쪽 파일이 남지 않게"""
    os.makedirs(SHEET_DIR, exist_ok=True)
    path = os.path.join(SHEET_DIR, f"{uid}.jpg")
    if image_ok(path):                  # 같은 도면이 다른 프로젝트에도 있음 → 그 그림(원본 크기)은 건드리지 않음
        with open(path, "rb") as f:
            if f.read() == data:
                return path
        path = os.path.join(SHEET_DIR, f"{uid}_{uuid.uuid4().hex[:6]}.jpg")
    tmp = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        os.replace(tmp, path)
    except OSError:                     # 윈도우: 다른 화면이 그 파일을 열고 있음 → 새 이름으로
        path = os.path.join(SHEET_DIR, f"{uid}_{uuid.uuid4().hex[:6]}.jpg")
        os.replace(tmp, path)
    return path


def _pil():
    try:
        from PIL import Image, ImageOps
        return Image, ImageOps
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("사진 도면에는 Pillow 패키지가 필요합니다 (pip install pillow).") from e


def store_image(src, uid=None, img=None) -> tuple[str, int, int]:
    """이미지를 SHEET_DIR 로 JPEG 저장 (EXIF 회전 반영, 너무 크면 줄임). → (경로, 폭px, 높이px)"""
    Image, ImageOps = _pil()
    os.makedirs(SHEET_DIR, exist_ok=True)
    if img is None:
        img = Image.open(src)
        img = ImageOps.exif_transpose(img)
    img = img.convert("RGB")
    k = min(1.0, MAX_SIDE / max(img.size))
    if k < 1.0:
        img = img.resize((round(img.size[0] * k), round(img.size[1] * k)), Image.LANCZOS)
    path = os.path.join(SHEET_DIR, f"{uid or new_uid()}.jpg")
    img.save(path, "JPEG", quality=88)
    return path, img.size[0], img.size[1]


def new_image(src, width_m=None, mm_per_px=None, img=None, kind="photo") -> AnalysisResult:
    """사진·스캔 도면을 배경으로 하는 조사 도면. width_m: 이미지 가로 실제 길이(m)."""
    uid = new_uid()
    if img is None:
        Image, ImageOps = _pil()
        img = ImageOps.exif_transpose(Image.open(src))
    iw, ih = img.size                       # 축척(mm/px)은 원래 크기 기준 — 저장본은 줄어들 수 있음
    path, _w, _h = store_image(src, uid, img=img)
    if mm_per_px:
        k = float(mm_per_px)
    else:
        k = float(width_m or 40.0) * 1000 / iw
    w, h = iw * k, ih * k
    res = AnalysisResult(extents=(0.0, 0.0, w, h), source_file=src or "", kind=kind)
    res.bg_image = path
    res.bg_rect = (0.0, 0.0, w, h)
    res.sheet_uid = uid
    return res


def rescale(res, f: float, ox=0.0, oy=0.0):
    """축척 맞추기: (ox, oy) 기준으로 모든 좌표 × f (배경·격자·검측위치·스케치·부재)."""
    def P(x, y):
        return ox + (x - ox) * f, oy + (y - oy) * f
    x0, y0, x1, y1 = res.extents
    res.extents = (*P(x0, y0), *P(x1, y1))
    if res.bg_rect:
        a, b, c, d = res.bg_rect
        res.bg_rect = (*P(a, b), *P(c, d))
    for lst in (res.background, res.grid):
        for s in lst:
            s.x1, s.y1 = P(s.x1, s.y1)
            s.x2, s.y2 = P(s.x2, s.y2)
    for r in res.surveys:
        if r.get("x") is not None and r.get("y") is not None:
            r["x"], r["y"] = P(r["x"], r["y"])
        for k in ("bx", "by", "dx", "dy"):
            if isinstance(r.get(k), (int, float)):
                r[k] = r[k] * f
        if r.get("area") and len(r["area"]) == 4:
            a = r["area"]
            r["area"] = [*P(a[0], a[1]), *P(a[2], a[3])]
        if r.get("poly"):
            pl = r["poly"]
            r["poly"] = [round(v) for i in range(0, len(pl) - 1, 2) for v in P(pl[i], pl[i + 1])]
        if r.get("line"):                                  # (v2.125) 기울기 · 부동침하
            pl = r["line"]
            r["line"] = [round(v) for i in range(0, len(pl) - 1, 2) for v in P(pl[i], pl[i + 1])]
    for sk in getattr(res, "sketches", []):
        p = sk.get("pts") or []
        q = []
        for i in range(0, len(p) - 1, 2):
            q += list(P(p[i], p[i + 1]))
        sk["pts"] = [round(v) for v in q]
        if sk.get("kind") == "column" and sk.get("b") and sk.get("h") and len(q) >= 4:     # 기둥 크기(mm) 유지
            cx, cy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
            sk["pts"] = [round(cx - sk["b"] / 2), round(cy - sk["h"] / 2), round(cx + sk["b"] / 2), round(cy + sk["h"] / 2)]
    for a in getattr(res, "axes", None) or []:                # (v2.111) 축도 같이 — 두 축 거리로 축척을 맞추면 그 거리가 되게
        if a.get("p1") and a.get("p2"):
            a["p1"], a["p2"] = P(*a["p1"]), P(*a["p2"])
    for n in res.nodes.values():
        n.x, n.y = P(n.x, n.y)
    for m in res.members:
        for k in ("p1", "p2", "c1", "c2", "center"):
            v = getattr(m, k, None)
            if v:
                setattr(m, k, P(*v))
        if m.polygon:
            m.polygon = [P(*q) for q in m.polygon]
        for k in ("b", "h", "width", "length_cc", "length_clear"):
            v = getattr(m, k, None)
            if isinstance(v, (int, float)) and v:
                setattr(m, k, v * f)


def turn_fn(extents, deg):
    """도면을 시계 방향으로 deg(90 · 180 · 270) 돌릴 때 (점 함수, 방향 함수). 왼쪽 아래 모서리는 제자리 — 어플 newsheet.js applyTurn 과 같음"""
    x0, y0, x1, y1 = extents
    w, h = x1 - x0, y1 - y0
    P = {90: lambda x, y: (x0 + (y - y0), y0 + w - (x - x0)), 180: lambda x, y: (x0 + w - (x - x0), y0 + h - (y - y0)),
         270: lambda x, y: (x0 + h - (y - y0), y0 + (x - x0))}[deg]
    V = {90: lambda x, y: (y, -x), 180: lambda x, y: (-x, -y), 270: lambda x, y: (-y, x)}[deg]
    return P, V


def _turn_png(path, deg):
    """그림 파일을 시계 방향으로 돌려 새 파일로 → 경로 (원래 파일은 다른 도면이 쓸 수 있어 그대로 둠)"""
    Image, _ = _pil()
    root, ext = os.path.splitext(path)
    dst = f"{re.sub(r'_t[0-9a-f]{6}$', '', root)}_t{uuid.uuid4().hex[:6]}{ext}"
    with Image.open(path) as im:
        fmt = im.format
        out = im.transpose({90: Image.ROTATE_270, 180: Image.ROTATE_180, 270: Image.ROTATE_90}[deg])       # PIL 은 반시계 방향
    out.save(dst, fmt, **({"quality": 92} if fmt == "JPEG" else {}))
    return dst


def orig_rect(res):
    """돌린 도면의 영역(region) → 돌리기 전, 원본 DXF · PDF 좌표의 영역. 안 돌린 도면은 그대로"""
    r, deg = getattr(res, "region", None), int(getattr(res, "turn", 0) or 0) % 360
    if not r or deg not in (90, 180, 270):
        return tuple(r) if r else None
    P = turn_fn(res.extents, 360 - deg)[0]
    (ax, ay), (bx, by) = P(r[0], r[1]), P(r[2], r[3])
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def turn_drawing(dd, res):
    """원본에서 읽은 선 · 글자(DrawingData, 돌리기 전 좌표)를 돌린 도면과 같은 방향으로 → 새 DrawingData (원래 것은 그대로)"""
    from dataclasses import replace
    deg = int(getattr(res, "turn", 0) or 0) % 360
    if deg not in (90, 180, 270) or dd is None:
        return dd
    x0, y0, x1, y1 = res.extents
    P = turn_fn((x0, y0, x0 + (y1 - y0), y0 + (x1 - x0)) if deg != 180 else res.extents, deg)[0]
    seg = lambda s: replace(s, **dict(zip(("x1", "y1", "x2", "y2"), (*P(s.x1, s.y1), *P(s.x2, s.y2)))))          # noqa: E731
    poly = lambda p: [P(*q) for q in p]                                                                       # noqa: E731
    th = math.radians(deg)
    layers = {}
    for name, ld in dd.layers.items():
        new = {id(s): seg(s) for s in ld.segments}                  # line_segments 는 segments 와 같은 선을 가리킴
        layers[name] = replace(
            ld, segments=list(new.values()), line_segments=[new.get(id(s)) or seg(s) for s in ld.line_segments],
            arcs=[replace(a, **dict(zip(("cx", "cy"), P(a.cx, a.cy))), a0=a.a0 - th, a1=a.a1 - th) for a in ld.arcs],
            circles=[(*P(c[0], c[1]), *c[2:]) for c in ld.circles], polygons=[poly(p) for p in ld.polygons],
            hatches=[poly(p) for p in ld.hatches],
            texts=[replace(t, **dict(zip(("x", "y"), P(t.x, t.y))), rot=(t.rot - deg) % 360) for t in ld.texts])
    (ax, ay), (bx, by) = P(*dd.extents[:2]), P(*dd.extents[2:4])
    return replace(dd, layers=layers, extents=(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))


def turn(res, deg, image=True):
    """(v2.111) 도면 돌리기 (시계 방향) — 그림 · PDF 원본 · 격자 · 검측점 · 스케치 · 축 · 부재 모두 같이.
    image=False: 그림 파일은 두고 좌표만 (어플 자료를 합치는 동안 잠깐 돌릴 때)"""
    deg = int(deg) % 360
    if deg not in (90, 180, 270):
        return
    P, V = turn_fn(res.extents, deg)
    side = deg != 180

    def box(a):
        (ax, ay), (bx, by) = P(a[0], a[1]), P(a[2], a[3])
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    def flat(p, r=round):
        return [r(v) for i in range(0, len(p) - 1, 2) for v in P(p[i], p[i + 1])]
    if image and res.bg_image and image_ok(res.bg_image):              # 그림 먼저 (실패하면 아무것도 안 바뀌게)
        pdf = pdf_source(res)
        new = _turn_png(res.bg_image, deg)
        if pdf:                                              # 확대할 때 쓰는 PDF 한 쪽도 같은 방향으로
            _turn_pdf(pdf, os.path.splitext(new)[0] + ".pdf", deg)
        gray = _turn_gray(res, pdf, deg)
        res.bg_image = new
        if gray:
            from cad_analysis.survey import mono
            mono.save_gray(res, gray)
    if res.bg_rect:
        res.bg_rect = box(res.bg_rect)
    if res.region and len(res.region) == 4:
        res.region = box(res.region)
    for lst in (res.background, res.grid):
        for s in lst:
            s.x1, s.y1 = P(s.x1, s.y1)
            s.x2, s.y2 = P(s.x2, s.y2)
    org = getattr(res, "orig", None) or {}
    if org.get("l"):
        org["l"] = flat(org["l"], float)
    for k in ("t", "ax"):
        for t in org.get(k) or []:
            t[1], t[2] = P(t[1], t[2])
            if len(t) > 4:
                t[4] = ((t[4] or 0) - deg) % 360
    for r in res.surveys:
        if r.get("x") is not None and r.get("y") is not None:
            r["x"], r["y"] = P(r["x"], r["y"])
        for a, b in (("bx", "by"), ("dx", "dy")):
            if isinstance(r.get(a), (int, float)) and isinstance(r.get(b), (int, float)):
                r[a], r[b] = V(r[a], r[b])
        if r.get("area") and len(r["area"]) == 4:
            r["area"] = list(box(r["area"]))
        if r.get("poly"):
            r["poly"] = flat(r["poly"])
        if r.get("line"):
            r["line"] = flat(r["line"])
    for sk in getattr(res, "sketches", []) or []:
        p = sk.get("pts") or []
        col = sk.get("kind") == "column" and len(p) == 4
        sk["pts"] = [round(v) for v in box(p)] if col else flat(p)
        if col and side and sk.get("b") and sk.get("h"):
            sk["b"], sk["h"] = sk["h"], sk["b"]
        if sk.get("kind") == "img":
            sk["rot"] = ((sk.get("rot") or 0) - deg) % 360   # rot = 반시계 방향
    for a in getattr(res, "axes", None) or []:
        if a.get("p1") and a.get("p2"):
            a["p1"], a["p2"] = P(*a["p1"]), P(*a["p2"])
        if a.get("ang") is not None:
            a["ang"] = round((a["ang"] - deg) % 180, 2)
        if side and a.get("grp") in ("v", "h"):
            a["grp"] = "h" if a["grp"] == "v" else "v"
    for n in res.nodes.values():
        n.x, n.y = P(n.x, n.y)
    for m in res.members:
        for k in ("p1", "p2", "c1", "c2", "center"):
            if getattr(m, k, None):
                setattr(m, k, P(*getattr(m, k)))
        if m.polygon:
            m.polygon = [P(*q) for q in m.polygon]
        m.angle = ((m.angle or 0) - deg) % 180
        if m.arc:
            m.arc = {**m.arc, **dict(zip(("cx", "cy"), P(m.arc["cx"], m.arc["cy"]))), "a0": m.arc["a0"] - math.radians(deg), "a1": m.arc["a1"] - math.radians(deg)}
    for sl in getattr(res, "slabs", None) or []:
        sl["polygon"] = [P(*q) for q in sl.get("polygon", [])]
        if sl.get("center"):
            sl["center"] = P(*sl["center"])
    x0, y0, x1, y1 = res.extents
    if side:
        res.extents = (x0, y0, x0 + (y1 - y0), y0 + (x1 - x0))
    res.turn = (int(getattr(res, "turn", 0) or 0) + deg) % 360


@PD.locked
def _turn_gray(res, pdf, deg):
    """회색 손상 번호 자리(mono.gray_of — PDF 쪽 좌표)도 같은 방향으로 → 돌린 것 · 없으면 None"""
    from cad_analysis.survey import mono
    g = mono.load_gray(res)
    if not pdf or not g.get("rings"):
        return None
    try:
        import pypdfium2 as pdfium
        d = pdfium.PdfDocument(pdf[0])
        try:
            w, h = d[pdf[1]].get_size()
        finally:
            d.close()
    except Exception:       # noqa: BLE001 — PDF 를 못 열면 색 숨기기를 켤 때 다시 찾음
        return None
    P = turn_fn((0, 0, w, h), deg)[0]
    bars = [(*P(b[0], b[1]), *P(b[2], b[3])) for b in g.get("bars", [])]
    return {**g, "rings": [[*P(x, y), r] for x, y, r in g["rings"]],
            "bars": [[min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])] for b in bars]}


def _turn_pdf(src, dst, deg):
    try:
        rotated_page(src[0], src[1], dst, deg)
    except Exception:       # noqa: BLE001 — PDF 는 확대용이라 없어도 그림으로 보임
        pass


@PD.locked
def rotated_page(src, page, dst, deg=0):
    """PDF 의 한 쪽만 시계 방향으로 deg 돌려 새 PDF 로 → dst (글자 · 선은 그대로 살아 있음)"""
    import pypdfium2 as pdfium
    s = pdfium.PdfDocument(src)
    try:
        n = pdfium.PdfDocument.new()
        try:
            n.import_pages(s, [int(page)])
            if deg % 360:
                pg = n[0]
                pg.set_rotation((pg.get_rotation() + deg) % 360)
            n.save(dst)
        finally:
            n.close()
    finally:
        s.close()
    return dst


def keep_pdf_page(src, page, uid, deg=0):
    """PDF 도면을 넣을 때 그 한 쪽만 도면 폴더에 같이 보관 ({uid}.pdf) — 확대할 때 선명하게 다시 그리기 · 일람표 글자 읽기용
    (원본 PDF 를 옮기거나 다른 PC 여도). deg = 여는 창에서 돌린 각도. 실패해도 조용히 None"""
    try:
        os.makedirs(SHEET_DIR, exist_ok=True)
        return rotated_page(src, page, os.path.join(SHEET_DIR, f"{uid}.pdf"), deg)
    except Exception:       # noqa: BLE001
        return None


def pdf_source(res):
    """이 도면의 PDF 원본 → (경로, 쪽) 또는 None — 보관한 한 쪽 PDF 먼저, 없으면 원본 PDF 파일"""
    p = getattr(res, "bg_image", "") or ""
    if p:
        q = os.path.splitext(p)[0] + ".pdf"
        if os.path.isfile(q):
            return q, 0
    if getattr(res, "turn", 0):                              # 돌린 도면: 돌린 PDF 가 없으면 원본(안 돌린 방향)은 쓰지 않음
        return None
    pg = getattr(res, "pdf_page", None)
    sf = getattr(res, "source_file", "") or ""
    if pg is not None and sf.lower().endswith(".pdf") and os.path.isfile(sf):
        return sf, int(pg)
    return None




def pdf_region(src, frac, size):
    """PDF (경로, 쪽) 의 한 부분 → 그 크기 그림 (RGB). frac = (x0, y0, x1, y1) 쪽 전체에 대한 비율, 위가 0"""
    import pypdfium2 as pdfium
    sw, sh = size
    with PD.LOCK:
        d = pdfium.PdfDocument(src[0])
        try:
            pg = d[src[1]]
            pw, ph = pg.get_size()
            fx0, fy0, fx1, fy1 = frac
            k = sw / max((fx1 - fx0) * pw, 1e-6)
            im = pg.render(scale=k, crop=(fx0 * pw, (1 - fy1) * ph, (1 - fx1) * pw, fy0 * ph),
                           fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
        finally:
            d.close()
    if im.size != (sw, sh):
        im = im.resize((sw, sh))
    return im


# 마지막에 본 도면 그림 몇 장은 풀어 둔 채로 (층을 오갈 때 6000px 그림을 다시 풀지 않게)
KEEP_IMGS = 3
_IMGS = {}                                              # {경로: ((수정 시각, 크기), 그림 RGB)} — 오래된 것이 앞


def _stamp(path):
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def remember(path, img):
    """방금 만든 도면 그림 → 열 때 파일을 다시 풀지 않게"""
    st = _stamp(path)
    if st is None:
        return
    _IMGS.pop(path, None)
    _IMGS[path] = (st, img)
    for k in list(_IMGS)[:-KEEP_IMGS]:
        _IMGS.pop(k, None)


def remembered(path):
    """→ 풀어 둔 그림 · 없거나 파일이 바뀌었으면 None"""
    got = _IMGS.get(path)
    if got is None or got[0] != _stamp(path):
        _IMGS.pop(path, None)
        return None
    _IMGS[path] = _IMGS.pop(path)                       # 방금 본 것 = 맨 뒤
    return got[1]


def save_png(img, path):
    """도면 그림 저장 — 압축을 약하게 (파일 크기는 비슷하고 저장은 더 빠름)"""
    img.save(path, compress_level=1)


def add_pdf_page(path, page, turn=0, long_px=6000):
    """PDF 한 쪽 → 도면 그림 + 그 쪽 PDF 를 도면 폴더에 → (uid, 그림 경로, (폭, 높이) px, 용지 mm/px)
    여러 쪽을 작업 스레드 몇 개에서 같이 불러도 됨 (그리기는 차례로, 저장은 동시에)"""
    os.makedirs(SHEET_DIR, exist_ok=True)
    pil, mm_px = PD.render(path, page, long_px, turn=turn)
    uid = new_uid()
    fp = os.path.join(SHEET_DIR, f"{uid}.png")
    save_png(pil, fp)
    remember(fp, pil)
    keep_pdf_page(path, page, uid, turn)               # 확대할 때 선명하게 · 일람표 글자 읽기 (PDF 한 쪽 같이 보관)
    return uid, fp, pil.size, mm_px


class BgImage:
    """캔버스에 배경 이미지 그리기 (보이는 부분만 잘라서 확대/축소, 결과 캐시)."""

    def __init__(self, mode="RGB", tag="bgimg"):
        self.path = None
        self.stamp = None                               # (수정 시각, 크기) — 같은 이름으로 다시 저장된 그림도 새로 읽게
        self.error = ""                                 # 그림을 못 열었을 때 이유 (화면에 안내)
        self.img = None
        self.key = None
        self.photo = None
        self.mode, self.tag = mode, tag                 # 'RGBA' = 투명 그림 (전차도면 겹치기)
        self.on_ready = None                            # PDF 를 선명하게 다시 그린 뒤 부를 함수 (본 화면 다시 그리기)
        self.hi = None                                  # (key, PhotoImage) — 확대한 곳을 PDF 에서 바로 그린 그림
        self._hi_want = None

    def draw(self, cv, res, w2s, view_box, W, H):
        self.error = ""
        path = getattr(res, "bg_image", "") if res else ""
        if not path or not res.bg_rect:
            return
        try:
            Image, _ = _pil()
            from PIL import ImageTk
        except (RuntimeError, ImportError) as e:
            self.error = f"그림을 여는 부품(Pillow)이 없어 도면을 그릴 수 없습니다 ({e})"
            return
        stamp = _stamp(path)
        if path != self.path or (stamp is not None and stamp != self.stamp):
            self.path, self.stamp, self.key, self.photo, self.img = path, stamp, None, None, None
            try:
                self.img = remembered(path) if self.mode == "RGB" else None
                if self.img is None:
                    with Image.open(path) as im:
                        self.img = im.convert(self.mode)
                    if self.mode == "RGB":
                        remember(path, self.img)
            except Exception:       # noqa: BLE001 — 없는 파일 · 깨진 파일 · 모르는 형식
                self.stamp = None                       # 다음에 그릴 때 다시 열어 봄
        if self.img is None:
            self.error = "도면 그림 파일이 없습니다" if stamp is None else "도면 그림 파일을 열 수 없습니다"
            return
        x0, y0, x1, y1 = res.bg_rect
        vx0, vy0, vx1, vy1 = view_box
        ix0, iy0, ix1, iy1 = max(x0, vx0), max(y0, vy0), min(x1, vx1), min(y1, vy1)
        if ix1 <= ix0 or iy1 <= iy0:
            return
        iw, ih = self.img.size
        kx, ky = iw / (x1 - x0), ih / (y1 - y0)
        box = (int((ix0 - x0) * kx), int((y1 - iy1) * ky), int(min(iw, (ix1 - x0) * kx + 1)),
               int(min(ih, (y1 - iy0) * ky + 1)))
        a = w2s(box[0] / kx + x0, y1 - box[1] / ky)
        b = w2s(box[2] / kx + x0, y1 - box[3] / ky)
        sw, sh = max(1, round(b[0] - a[0])), max(1, round(b[1] - a[1]))
        if sw > 4 * W + 2000 or sh > 4 * H + 2000:
            return
        key = (path, box, sw, sh)
        if self.mode == "RGB" and sw > (box[2] - box[0]) * 1.1:      # 그림보다 크게 확대 → PDF 원본에서 그 부분만 선명하게
            if self.hi is not None and self.hi[0] == key:
                cv.create_image(a[0], a[1], image=self.hi[1], anchor="nw", tags=(self.tag,))
                cv.tag_lower(self.tag)
                return
            self._want_pdf(cv, res, key, box, (iw, ih), sw, sh)
        if key != self.key:
            crop = self.img.resize((sw, sh), Image.NEAREST if sw > 3 * (box[2] - box[0]) else Image.BILINEAR, box=box, reducing_gap=2.0)
            self.photo = ImageTk.PhotoImage(crop)
            self.key = key
        cv.create_image(a[0], a[1], image=self.photo, anchor="nw", tags=(self.tag,))
        cv.tag_lower(self.tag)
        if self.tag != "bgimg" and cv.find_withtag("bgimg"):
            cv.tag_raise(self.tag, "bgimg")            # 배경 사진 바로 위

    def _want_pdf(self, cv, res, key, box, isz, sw, sh):
        """보이는 부분을 PDF 에서 화면 크기로 다시 그리기 (작업 스레드 · 잠깐 멈춘 뒤 — 끌기/휠 도중엔 안 함)"""
        if self._hi_want == key:
            return
        mono = getattr(res, "mono_of", None)            # '색 표시 숨기기' 로 보는 전차도면 → survey/mono.py
        src = pdf_source(mono or res)
        if not src:
            return
        self._hi_want = key
        iw, ih = isz

        def go():
            if self._hi_want != key:
                return
            box_ = {}

            def run():
                try:
                    fr = (box[0] / iw, box[1] / ih, box[2] / iw, box[3] / ih)
                    if mono is not None:
                        from cad_analysis.survey import mono as MN
                        box_["im"] = MN.render(src, MN.load_gray(mono), (sw, sh), frac=fr)
                    else:
                        box_["im"] = pdf_region(src, fr, (sw, sh))
                except Exception:       # noqa: BLE001
                    box_["im"] = None
            th = threading.Thread(target=run, daemon=True)
            th.start()

            def poll():
                if th.is_alive():
                    cv.after(50, poll)
                    return
                if self._hi_want != key or box_.get("im") is None:
                    return
                try:
                    from PIL import ImageTk
                    self.hi = (key, ImageTk.PhotoImage(box_["im"]))
                except Exception:       # noqa: BLE001
                    return
                if self.on_ready:
                    self.on_ready()
            cv.after(50, poll)
        try:
            cv.after(180, go)
        except Exception:       # noqa: BLE001
            pass
