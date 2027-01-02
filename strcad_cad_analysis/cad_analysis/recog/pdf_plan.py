"""PDF 도면 → 조사 도면 배경 / 부재 인식.

· 페이지를 그림으로 그려(pypdfium2) 배경으로 깐다. PDF 에는 용지 크기(pt)가 들어 있으므로
  축척(1/N)만 정하면 1px 의 실제 길이(mm)가 정확히 정해진다 (사진처럼 모서리 맞추기가 필요 없음).
· 부재 인식은 그린 그림에 사진 인식(photo_plan)을 그대로 쓰되, PDF 안에 글자가 들어 있으면(CAD에서 내보낸 PDF)
  OCR 대신 그 글자를 바로 쓴다 (pdfminer.six). 스캔 PDF 는 OCR.
두 패키지 모두 상업적 사용이 자유로운 라이선스(Apache/BSD, MIT).
"""
from __future__ import annotations

import atexit
import functools
import math
import threading
import weakref

PT_MM = 25.4 / 72.0


class _Lock:
    """pdfium 은 한 번에 한 곳에서만 쓸 수 있음 (동시에 부르면 프로그램이 꺼짐) → PDF 를 만지는 곳은 모두 with LOCK 안에서"""

    def __init__(self):
        self._l = threading.RLock()

    def __enter__(self):
        self._l.acquire()

    def __exit__(self, *_e):
        self._l.release()

    def at_exit(self):
        """프로그램을 끌 때: 그리던 쪽이 끝나기를 기다린 뒤 아무도 더 못 쓰게 (그리는 중에 pdfium 이 먼저 닫히면 오류 창이 뜸)"""
        self._l.acquire(timeout=10)


LOCK = _Lock()
try:
    import pypdfium2  # noqa: F401 — 먼저 불러야 아래 at_exit 가 pdfium 을 닫기 전에 불림
except ImportError:
    pass                # 없으면 available() 이 안내
weakref.finalize(LOCK, int)             # 끌 때 열린 PDF 를 닫는 일(weakref)이 먼저 등록돼 있어야 at_exit 가 그보다 앞서 불림 (나중에 등록한 것부터 불림)
atexit.register(LOCK.at_exit)


def locked(fn):
    """함수 전체를 LOCK 안에서"""
    @functools.wraps(fn)
    def run(*a, **k):
        with LOCK:
            return fn(*a, **k)
    return run


def available() -> tuple[bool, str]:
    try:
        import pypdfium2  # noqa: F401
    except ImportError:
        return False, "PDF 도면에는 pypdfium2 패키지가 필요합니다 (pip install pypdfium2)."
    return True, ""


def _doc(path):
    import pypdfium2 as pdfium
    return pdfium.PdfDocument(path)


@locked
def page_count(path) -> int:
    d = _doc(path)
    try:
        return len(d)
    finally:
        d.close()


@locked
def page_sizes(path) -> list[tuple[float, float]]:
    """각 페이지 (가로 mm, 세로 mm) — 회전 반영, 화면에 보이는 방향."""
    d = _doc(path)
    try:
        out = []
        for i in range(len(d)):
            w, h = d.get_page_size(i)                # 쪽을 열지 않고 크기만 (선이 많은 도면도 바로)
            out.append((w * PT_MM, h * PT_MM))
        return out
    finally:
        d.close()


def paper_name(w_mm, h_mm) -> str:
    a, b = sorted((w_mm, h_mm))
    for n, (x, y) in (("A0", (841, 1189)), ("A1", (594, 841)), ("A2", (420, 594)), ("A3", (297, 420)), ("A4", (210, 297))):
        if abs(a - x) < 8 and abs(b - y) < 8:
            return n
    return f"{w_mm:.0f}×{h_mm:.0f}mm"


@locked
def render(path, page=0, long_px=5000, turn=0):
    """→ (PIL 이미지 RGB, 용지 mm/px). long_px: 긴 변 픽셀 수. turn: 시계 방향으로 더 돌릴 각도 (0 · 90 · 180 · 270)"""
    d = _doc(path)
    try:
        pg = d[page]
        w, h = pg.get_size()                       # pt (회전 반영)
        k = long_px / max(w, h)                    # px per pt
        img = pg.render(scale=k, rotation=turn % 360, fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
        return img, PT_MM / k
    finally:
        d.close()


def page_lines(pg):
    """연 쪽(pdfium)의 글자를 한 줄씩 → [(글자, 가운데 x, 가운데 y, 글자 높이)] (왼쪽 아래가 0, pt).
    제목 찾기용 — pdfminer 로 쪽 전체를 읽는 것보다 훨씬 빠름. 한 줄이어도 사이가 글자 높이 2배보다 넓으면 다른 칸으로 나눔"""
    import pypdfium2.raw as R
    rot = pg.get_rotation()
    ox, oy = pg.get_cropbox()[:2]                  # 원점이 0 이 아닌 도면
    w, h0 = pg.get_size()
    w, h0 = (h0, w) if rot % 180 else (w, h0)      # 돌리기 전 크기

    def turn(b):
        """글자 칸 → 화면에 보이는 방향 · 왼쪽 아래가 0"""
        x0, y0, x1, y1 = b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy
        return {90: (y0, w - x1, y1, w - x0), 180: (w - x1, h0 - y1, w - x0, h0 - y0), 270: (h0 - y1, x0, h0 - y0, x1)}.get(rot, (x0, y0, x1, y1))
    tp = pg.get_textpage()
    out, cs, box, last = [], [], [], None

    def flush():
        t = "".join(cs).strip()
        if t and box:
            x0, y0, x1, y1 = (f(b[i] for b in box) for i, f in enumerate((min, min, max, max)))
            hs = sorted(min(b[2] - b[0], b[3] - b[1]) if (y1 - y0) > 2 * (x1 - x0) else b[3] - b[1] for b in box)
            out.append((t, (x0 + x1) / 2, (y0 + y1) / 2, hs[len(hs) // 2]))
        cs.clear()
        box.clear()
    try:
        for i in range(tp.count_chars()):
            ch = chr(R.FPDFText_GetUnicode(tp.raw, i) or 32)
            if ch in "\r\n":
                flush()
                last = None
                continue
            if ch.isspace():
                cs.append(" ")
                continue
            b = turn(tp.get_charbox(i, loose=True))
            h = max(min(b[2] - b[0], b[3] - b[1]), (b[3] - b[1]) / 2, 0.5)
            if last is not None and max(b[0] - last[2], last[0] - b[2], b[1] - last[3], last[1] - b[3]) > 2 * h:
                flush()
            cs.append(ch)
            box.append(b)
            last = b
        flush()
    finally:
        tp.close()
    return out


class Pages:
    """PDF 쪽을 차례로 그리면서 제목 글자도 같이 읽기 — 파일은 한 번만 열고 쪽도 한 번만 엶. 다 쓰면 close()"""

    def __init__(self):
        self._docs = {}

    def read(self, path, page, fit, turn=0, text=True):
        """→ (그림 RGB, 글자 줄 [(글자, x, y, 높이)], 쪽 크기 pt). fit = (폭, 높이) px 안에 맞춤"""
        from PIL import Image
        with LOCK:
            if path not in self._docs:
                self._docs[path] = _doc(path)
            pg = self._docs[path][page]
            try:
                W, H = pg.get_size()
                w, h = (H, W) if turn % 180 else (W, H)
                k = min(fit[0] / w, fit[1] / h)
                big = 3 if max(fit) < 300 else 1         # 작은 그림은 크게 그려 줄이기 (가는 선이 까맣게 뭉치지 않게)
                bm = pg.render(scale=k * big, rotation=turn % 360, fill_color=(255, 255, 255, 255))
                img = bm.to_pil().convert("RGB")
                bm.close()
                lines = page_lines(pg) if text else []
            finally:
                pg.close()
        if big > 1:
            img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        return img, lines, (W, H)

    def close(self):
        with LOCK:
            for d in self._docs.values():
                d.close()
            self._docs = {}


def pdf_texts(path, page, img_h_px, mm_px):
    """PDF 안의 글자 → photo_plan.ocr_texts 와 같은 형식 [(text, cx, cy, ang, h_px, 1.0)] (그림 px 좌표).
    회전된 페이지나 글자가 없는 PDF 는 []."""
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTChar, LAParams
    except ImportError:
        return []
    k = PT_MM / mm_px                              # px per pt
    out = []
    try:
        for lp in (extract_pages(path, page_numbers=[page], laparams=LAParams(detect_vertical=True, boxes_flow=None))):     # boxes_flow=None: 글상자 읽는 순서 계산을 뺌 (순서는 안 쓰는데 글자가 많으면 수십 초)
            if getattr(lp, "rotate", 0) % 360:
                return []
            x0b, y0b = lp.bbox[0], lp.bbox[1]

            def walk(o):
                for c in getattr(o, "_objs", []):
                    if type(c).__name__ in ("LTTextLineHorizontal", "LTTextLineVertical"):
                        add(c)
                    elif hasattr(c, "_objs") and not isinstance(c, LTChar):
                        walk(c)

            def add(line):
                t = line.get_text().strip()
                if not t:
                    return
                chars = [c for c in line if isinstance(c, LTChar)]
                ang = 0.0
                if chars:
                    m = chars[0].matrix
                    ang = math.degrees(math.atan2(m[1], m[0]))
                x0, y0, x1, y1 = line.bbox
                cx, cy = ((x0 + x1) / 2 - x0b) * k, img_h_px - ((y0 + y1) / 2 - y0b) * k
                hh = (min(x1 - x0, y1 - y0) if abs(ang) > 45 else (y1 - y0)) * k
                out.append((t, cx, cy, ang, hh, 1.0))
            walk(lp)
    except Exception:          # noqa: BLE001 — 깨진 PDF 등은 OCR 로
        return []
    return out


def pdf_words(path, page=0):
    """PDF 글자를 낱말 단위로 → ([(낱말, cx, cy, 글자높이)] pt · 아래가 0, (쪽 폭, 쪽 높이) pt).
    한 줄로 읽힌 '2G1   2G2   2G3' 도 칸마다 따로 (일람표 부재 이름 찾기용). 회전된 쪽·글자 없는 PDF = ([], None)"""
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTChar, LAParams
    except ImportError:
        return [], None
    out, size = [], None
    try:
        for lp in extract_pages(path, page_numbers=[page], laparams=LAParams(detect_vertical=False, boxes_flow=None)):
            if getattr(lp, "rotate", 0) % 360:
                return [], None
            x0b, y0b, x1b, y1b = lp.bbox
            size = (x1b - x0b, y1b - y0b)

            def flush(cs):
                t = "".join(c.get_text() for c in cs).strip()
                if t:
                    x0 = min(c.x0 for c in cs)
                    x1 = max(c.x1 for c in cs)
                    y0 = min(c.y0 for c in cs)
                    y1 = max(c.y1 for c in cs)
                    out.append((t, (x0 + x1) / 2 - x0b, (y0 + y1) / 2 - y0b, y1 - y0))

            def walk(o):
                for c in getattr(o, "_objs", []):
                    if type(c).__name__ == "LTTextLineHorizontal":
                        cs, last = [], None
                        for ch in c:
                            if not isinstance(ch, LTChar) or not ch.get_text().strip():     # 공백 (LTAnno · 공백 글자)
                                if cs and ch.get_text().strip() == "":
                                    flush(cs)
                                    cs, last = [], None
                                continue
                            h = max(ch.y1 - ch.y0, 0.5)
                            if last is not None and ch.x0 - last.x1 > h * 0.8:
                                flush(cs)
                                cs = []
                            cs.append(ch)
                            last = ch
                        if cs:
                            flush(cs)
                    elif hasattr(c, "_objs") and not isinstance(c, LTChar):
                        walk(c)
            walk(lp)
    except Exception:          # noqa: BLE001
        return [], None
    return out, size


def recognize_pdf(path, page=0, scale=100.0, use_ocr=True, log=print):
    """PDF 한 페이지 → (그림 BGR, AnalysisResult, mm/px(실제), texts)."""
    from cad_analysis.recog import photo_plan as PP
    import cv2
    import numpy as np
    pil, mm_px = render(path, page, 5000)
    k_mm = mm_px * float(scale)
    flat = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    h, w = flat.shape[:2]
    log(f"PDF {page + 1}쪽 {w}×{h}px · 1px = {k_mm:.1f}mm (축척 1/{scale:g})")
    texts = pdf_texts(path, page, h, mm_px)
    if len(texts) >= 3:
        log(f"  PDF 글자 {len(texts)}개 사용 (OCR 생략)")
    elif use_ocr and PP.ocr_available():
        texts = PP.ocr_texts(flat, log=log)
    else:
        texts = []
        if use_ocr:
            log(PP.ocr_missing_text())
    res = PP.recognize_image(flat, k_mm, texts, log=log)
    drop_frame(res, w * k_mm, h * k_mm, log)
    return flat, res, k_mm, texts


def drop_frame(res, W, H, log=print, edge=0.06):
    """용지 테두리(도곽선)를 보·벽으로 잡은 것 지우기 — 용지 가장자리를 따라 길게 놓인 선."""
    mx, my = W * edge, H * edge
    keep, n = [], 0
    for m in res.members:
        if m.kind != "column":
            (x1, y1), (x2, y2) = m.p1, m.p2
            horiz = abs(y1 - y2) < my * 0.2 and (y1 < my or y1 > H - my) and abs(x2 - x1) > W * 0.4
            vert = abs(x1 - x2) < mx * 0.2 and (x1 < mx or x1 > W - mx) and abs(y2 - y1) > H * 0.4
            if horiz or vert:
                n += 1
                continue
        keep.append(m)
    if n:
        res.members = keep
        log(f"  도곽선 {n}개 제외")
