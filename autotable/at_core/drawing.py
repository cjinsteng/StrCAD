"""
drawing.py — 일람표 도면(DXF · PDF · 사진) 읽기 · 그리기 · 영역 자료

Drawing.load(path)
  · DXF : 모든 선·호·원·글자 (블록·치수 펼침) → 화면용 폴리라인 + 글자,  인식용 글자·치수·선·철근(dxf_read.collect)
  · PDF : 쪽 그림(픽셀) + PDF 안 글자 (없으면 영역마다 글자 인식)
  · 사진: 그림 + 영역마다 글자 인식
  좌표는 모두 'y 위로 +' (DXF 좌표 / 그림은 픽셀, y = 높이 - py)
render(x0, y1, s, W, H) → PIL 그림   (화면 왼쪽 위 = 도면 (x0, y1), s = 픽셀/도면단위)
region_data(bbox)       → (글자, 치수, 가로선, 철근)  — 영역 안만
DXF 는 한 번 읽으면 임시 폴더에 저장해 두어 다시 열 때 빠름.
"""
from __future__ import annotations

import hashlib
import math
import os
import pickle
import re
import sys
import tempfile

from .parse_layout import TItem

CACHE_VER = 5
FONT_CAND = ("C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/gulim.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
             "/System/Library/Fonts/AppleSDGothicNeo.ttc")
IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp")


def font_path():
    return next((p for p in FONT_CAND if os.path.exists(p)), None)


def _cache_file(path, page):
    st = os.stat(path)
    key = f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}|{page}|{CACHE_VER}"
    d = os.path.join(tempfile.gettempdir(), "strcad_at_cache")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, hashlib.md5(key.encode("utf-8")).hexdigest() + ".pkl")


class Drawing:
    def __init__(self, path, kind, page=0):
        self.path = os.path.abspath(path)
        self.kind = kind                  # dxf | pdf | image
        self.page = page
        self.bounds = (0.0, 0.0, 1.0, 1.0)
        # 화면용 (DXF)
        self.pts = None                   # numpy (M, 2)
        self.offs = None                  # numpy (n+1,)
        self.pcol = None                  # numpy (n,) 색 번호
        self.pbb = None                   # numpy (n, 4)
        self.pw = None                    # numpy (n,) 선 굵기(도면단위, 0 = 가는 선)
        self.palette = [(255, 255, 255)]
        self.dtexts = []                  # [(글자, x, y, h, rot, 색번호)]
        # 인식용
        self.items, self.dims, self.segs, self.bars = [], [], [], []
        self.meta = {}
        # 그림 (PDF·사진)
        self.img = None
        self.ocr_cache = {}

    @property
    def name(self):
        return os.path.basename(self.path) + (f"  ({self.page + 1}쪽)" if self.kind == "pdf" else "")

    @property
    def dark(self):
        return self.kind == "dxf"

    # ═════════════════════════════════════════════════════════════
    #  읽기
    # ═════════════════════════════════════════════════════════════
    @classmethod
    def load(cls, path, page=0, log=print):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".dxf":
            return cls._load_dxf(path, log)
        if ext == ".pdf":
            return cls._load_pdf(path, page, log)
        if ext in IMG_EXT:
            return cls._load_image(path, log)
        raise ValueError("DXF · PDF · 그림(jpg·png) 파일만 열 수 있습니다. DWG 는 CAD 에서 DXF 로 저장하세요.")

    @classmethod
    def _load_dxf(cls, path, log):
        cf = None
        try:
            cf = _cache_file(path, 0)
            if os.path.exists(cf):
                with open(cf, "rb") as f:
                    d = pickle.load(f)
                log("저장해 둔 도면 자료를 불러왔습니다.")
                return d
        except Exception:                     # noqa: BLE001
            pass
        import numpy as np
        from . import dxf_read as DR
        log("DXF 읽는 중…")
        doc = DR.read_dxf(path)
        d = cls(path, "dxf")
        log("인식용 글자·치수 모으는 중…")
        d.items, d.dims, segs, forms, d.bars = DR.collect(doc, log)
        d.segs = segs
        try:
            form = DR.find_form(doc, forms)
            d.meta = DR.read_meta(doc, form, d.items)
            d.meta["form"] = form
        except Exception:                     # noqa: BLE001
            d.meta = {}
        log("화면용 선 만드는 중…")
        polys, texts, pal = _flatten_doc(doc, log)
        pts, offs, cols, widths = [], [0], [], []
        for p, c, w in polys:
            pts.extend(p)
            offs.append(len(pts))
            cols.append(c)
            widths.append(w)
        d.pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
        d.offs = np.asarray(offs, dtype=np.int64)
        d.pcol = np.asarray(cols, dtype=np.int32)
        d.pw = np.asarray(widths, dtype=np.float32)
        n = len(cols)
        bb = np.zeros((n, 4))
        if n:
            idx = np.repeat(np.arange(n), np.diff(d.offs))
            for k, fn, col in ((0, np.minimum, 0), (1, np.minimum, 1), (2, np.maximum, 0), (3, np.maximum, 1)):
                init = np.inf if fn is np.minimum else -np.inf
                arr = np.full(n, init)
                fn.at(arr, idx, d.pts[:, col])
                bb[:, k] = arr
        d.pbb = bb
        d.palette = pal
        d.dtexts = texts
        d.bounds = _robust_bounds(d.pts, [(t[1], t[2]) for t in texts])
        log(f"선 {n:,}개 · 글자 {len(texts):,}개")
        try:
            if cf:
                with open(cf, "wb") as f:
                    pickle.dump(d, f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:                     # noqa: BLE001
            pass
        return d

    @classmethod
    def _load_pdf(cls, path, page, log):
        from .image_io import _cad_analysis
        d = cls(path, "pdf", page)
        _PP, PDF = _cad_analysis()
        log("PDF 쪽 그리는 중…")
        if PDF is not None:
            img, mm_px = PDF.render(path, page, long_px=7000)
            texts = PDF.pdf_texts(path, page, img.size[1], mm_px)
        else:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(path)
            pg = doc[page]
            w, h = pg.get_size()
            img = pg.render(scale=7000 / max(w, h), fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
            doc.close()
            texts = []
        d.img = img.convert("RGB")
        H = d.img.size[1]
        from .image_io import _to_items
        d.items = _to_items(texts, H)
        d.bounds = (0.0, 0.0, float(d.img.size[0]), float(H))
        log(f"PDF 글자 {len(d.items)}개" + ("" if len(d.items) >= 10 else " — 글자가 없는 PDF: 영역마다 글자 인식"))
        return d

    @classmethod
    def _load_image(cls, path, log):
        from .image_io import _cad_analysis, _read_bgr
        d = cls(path, "image")
        PP, _ = _cad_analysis()
        from PIL import Image
        bgr = PP.read_image(path) if PP else _read_bgr(path)
        d.img = Image.fromarray(bgr[:, :, ::-1].copy())
        d.bounds = (0.0, 0.0, float(d.img.size[0]), float(d.img.size[1]))
        return d

    # ═════════════════════════════════════════════════════════════
    #  영역 자료 (인식용)
    # ═════════════════════════════════════════════════════════════
    def region_data(self, bbox, log=print):
        x0, y0, x1, y1 = _norm(bbox)

        def inside(x, y):
            return x0 <= x <= x1 and y0 <= y <= y1
        if self.kind == "dxf":
            items = [i for i in self.items if inside(i.x, i.y)]
            dims = [dd for dd in self.dims if inside(dd.x, dd.y)]
            segs = [g for g in self.segs if g[1] >= x0 and g[0] <= x1 and y0 <= g[2] <= y1]
            bars = [b for b in self.bars if inside(b[0], b[1])]
            return items, dims, segs, bars
        items = [i for i in self.items if inside(i.x, i.y)]
        if len(items) < 3:                        # 글자 없는 PDF·사진 → 영역만 글자 인식
            items = self._ocr_region((x0, y0, x1, y1), log)
        return items, [], [], []

    def _ocr_region(self, bbox, log=print):
        key = tuple(round(v) for v in bbox)
        if key in self.ocr_cache:
            return self.ocr_cache[key]
        import numpy as np
        from .image_io import available, ocr_image
        ok, msg = available()
        if not ok:
            raise RuntimeError(msg)
        x0, y0, x1, y1 = bbox
        H = self.img.size[1]
        box = (max(0, int(x0)), max(0, int(H - y1)), min(self.img.size[0], int(x1) + 1), min(H, int(H - y0) + 1))
        crop = self.img.crop(box)
        k = 1.0
        if max(crop.size) < 1600:                 # 작은 영역은 키워서 인식
            k = 1600 / max(1, max(crop.size))
            crop = crop.resize((max(1, int(crop.size[0] * k)), max(1, int(crop.size[1] * k))))
        log("영역 글자 인식 중…")
        bgr = np.array(crop)[:, :, ::-1].copy()
        texts = ocr_image(bgr, log=lambda *a: None)
        out = []
        for t in texts:
            text, cx, cy, ang, hh = t[0], t[1], t[2], t[3], t[4]
            score = t[5] if len(t) > 5 else 1.0
            if not text or score < 0.45:
                continue
            px, py = box[0] + cx / k, box[1] + cy / k
            out.append(TItem(text.strip(), px, H - py, max(hh / k, 1.0), float(ang)))
        self.ocr_cache[key] = out
        return out

    def find_text(self, name):
        """부호 글자 찾기 (쉼표로 묶인 '1G2,1G3' 안도) → [TItem]"""
        want = re.sub(r"\s", "", (name or "")).upper()
        if not want:
            return []
        out = []
        for i in self.items:
            t = re.sub(r"\s", "", i.text).upper()
            if t == want or want in re.split(r"[,，、·]", t):
                out.append(i)
        return out

    # ═════════════════════════════════════════════════════════════
    #  그리기
    # ═════════════════════════════════════════════════════════════
    def render(self, x0, y1, s, W, H):
        from PIL import Image
        if self.kind != "dxf":
            return self._render_img(x0, y1, s, W, H)
        import numpy as np
        from PIL import ImageDraw
        img = Image.new("RGB", (W, H), (12, 14, 20))
        g = ImageDraw.Draw(img)
        wx1, wy0 = x0 + W / s, y1 - H / s
        if self.pbb is not None and len(self.pbb):
            bb = self.pbb
            vis = np.nonzero((bb[:, 2] >= x0) & (bb[:, 0] <= wx1) & (bb[:, 3] >= wy0) & (bb[:, 1] <= y1))[0]
            if len(vis) > 150_000:                    # 아주 큰 도면을 멀리서 볼 때: 1 픽셀보다 작은 것은 건너뜀
                e0 = np.maximum(bb[vis, 2] - bb[vis, 0], bb[vis, 3] - bb[vis, 1]) * s
                vis = vis[e0 >= 1.0]
            if len(vis):
                X = (self.pts[:, 0] - x0) * s
                Y = (y1 - self.pts[:, 1]) * s
                ext = np.maximum(bb[vis, 2] - bb[vis, 0], bb[vis, 3] - bb[vis, 1]) * s
                offs = self.offs
                pal = self.palette
                for i, e in zip(vis.tolist(), ext.tolist()):
                    a, b = offs[i], offs[i + 1]
                    col = pal[self.pcol[i]]
                    if e < 1.2:
                        g.point((float(X[a]), float(Y[a])), fill=col)
                        continue
                    w = self.pw[i]
                    if w < 0:                             # 도넛(철근) → 채운 원
                        cx, cy = (X[a] + X[b - 1]) / 2, (Y[a] + Y[b - 1]) / 2
                        r = max(1.0, e / 2 + (-w) * s / 2)
                        g.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
                        continue
                    lw = max(1, min(40, int(round(w * s)))) if w > 0 else 1
                    xy = np.column_stack((X[a:b], Y[a:b])).ravel().tolist()
                    g.line(xy, fill=col, width=lw)
        self._draw_texts(img, g, x0, y1, s, W, H)
        return img

    def _draw_texts(self, img, g, x0, y1, s, W, H):
        from PIL import Image, ImageDraw, ImageFont
        fp = font_path()
        if not fp:
            return
        cache = getattr(self, "_fcache", None)
        if cache is None:
            cache = self._fcache = {}
        wx1, wy0 = x0 + W / s, y1 - H / s
        for t, x, y, h, rot, c in self.dtexts:
            px = h * s
            if px < 5 or not (x0 - 50 * h <= x <= wx1 + 50 * h and wy0 - 2 * h <= y <= y1 + 2 * h):
                continue
            px = int(min(px, 260))
            f = cache.get(px)
            if f is None:
                try:
                    f = cache[px] = ImageFont.truetype(fp, px)
                except Exception:             # noqa: BLE001
                    return
            col = self.palette[c]
            X, Y = (x - x0) * s, (y1 - y) * s
            r = rot % 360
            if r > 90.5 and r < 269.5:
                r -= 180
            if abs(r) < 1 or abs(r - 360) < 1:
                g.text((X, Y), t, fill=col, font=f, anchor="mm")
            else:
                tw = int(f.getlength(t)) + 4
                tim = Image.new("L", (tw, px + 8), 0)
                ImageDraw.Draw(tim).text((tw / 2, (px + 8) / 2), t, fill=255, font=f, anchor="mm")
                rim = tim.rotate(r, expand=True, resample=Image.BICUBIC)
                img.paste(col, (int(X - rim.size[0] / 2), int(Y - rim.size[1] / 2)), rim)

    def _render_img(self, x0, y1, s, W, H):
        from PIL import Image
        Hh = self.img.size[1]
        out = Image.new("RGB", (W, H), (255, 255, 255))
        sx0, sy0 = x0, Hh - y1                     # 그림 픽셀 좌표
        sx1, sy1 = sx0 + W / s, sy0 + H / s
        cx0, cy0 = max(0, int(math.floor(sx0))), max(0, int(math.floor(sy0)))
        cx1, cy1 = min(self.img.size[0], int(math.ceil(sx1))), min(Hh, int(math.ceil(sy1)))
        if cx1 <= cx0 or cy1 <= cy0:
            return out
        crop = self.img.crop((cx0, cy0, cx1, cy1))
        tw, th = max(1, int(round((cx1 - cx0) * s))), max(1, int(round((cy1 - cy0) * s)))
        crop = crop.resize((tw, th), Image.BILINEAR if s > 0.5 else Image.LANCZOS if tw * th < 4e6 else Image.BILINEAR)
        out.paste(crop, (int(round((cx0 - sx0) * s)), int(round((cy0 - sy0) * s))))
        return out


def _norm(b):
    x0, y0, x1, y1 = b
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _robust_bounds(pts, extra=()):
    import numpy as np
    xs = list(pts[:, 0]) if pts is not None and len(pts) else []
    ys = list(pts[:, 1]) if pts is not None and len(pts) else []
    xs += [p[0] for p in extra]
    ys += [p[1] for p in extra]
    if not xs:
        return (0.0, 0.0, 1000.0, 1000.0)
    ax, ay = np.asarray(xs), np.asarray(ys)
    out = []
    for a in (ax, ay):                            # 멀리 떨어진 몇 개(떠돌이 객체)만 빼고
        lo, hi = np.percentile(a, [0.5, 99.5])
        r = max(hi - lo, 1.0)
        out.append((max(a.min(), lo - 0.25 * r), min(a.max(), hi + 0.25 * r)))
    (lx, hx), (ly, hy) = out
    w, h = max(hx - lx, 1.0), max(hy - ly, 1.0)
    return (float(lx - 0.02 * w), float(ly - 0.02 * h), float(hx + 0.02 * w), float(hy + 0.02 * h))


# ═══════════════════════════════════════════════════════════════════
#  DXF → 화면용 폴리라인 · 글자 (블록·치수 펼침)
# ═══════════════════════════════════════════════════════════════════
def _flatten_doc(doc, log=print, max_items=1_500_000):
    from ezdxf import colors as C
    from ezdxf import path as EP
    from . import dxf_read as DR
    pal_idx = {}
    pal = []

    def pc(rgb):
        k = pal_idx.get(rgb)
        if k is None:
            k = pal_idx[rgb] = len(pal)
            pal.append(rgb)
        return k

    lay = {}
    hidden = set()
    for L in doc.layers:
        try:
            c = L.dxf.get("color", 7)
            if c < 0 or L.is_frozen():
                hidden.add(L.dxf.name)
            tc = L.dxf.get("true_color", None)
            lay[L.dxf.name] = C.int2rgb(tc) if tc else _aci(abs(c) or 7)
        except Exception:                     # noqa: BLE001
            pass
    polys, texts = [], []

    def color_of(e, parent):
        try:
            tc = e.dxf.get("true_color", None)
            if tc:
                return C.int2rgb(tc)
            c = e.dxf.get("color", 256)
        except Exception:                     # noqa: BLE001
            c = 256
        if c == 256:
            ln = e.dxf.get("layer", "0")
            if ln == "0" and parent is not None:
                return parent
            return lay.get(ln, (255, 255, 255))
        if c == 0:
            return parent or (255, 255, 255)
        return _aci(c)

    def add_path(p, col, w=0.0):
        try:
            cv = list(p.control_vertices())
            if not cv:
                return
            xs = [v.x for v in cv]
            ys = [v.y for v in cv]
            diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            pts = [(v.x, v.y) for v in p.flattening(distance=max(diag * 0.004, 1e-6))]
        except Exception:                     # noqa: BLE001
            return
        if len(pts) >= 2:
            polys.append((pts, pc(col), w))

    def walk(ents, depth, parent):
        for e in ents:
            if len(polys) > max_items:
                return
            try:
                t = e.dxftype()
                if e.dxf.get("layer", "0") in hidden:
                    continue
                col = color_of(e, parent)
                if t == "LINE":
                    polys.append(([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)], pc(col), 0.0))
                elif t == "LWPOLYLINE":
                    w = float(e.dxf.get("const_width", 0) or 0)
                    if len(e) == 2 and e.closed and w > 0:          # 도넛(철근) → 채운 원 (굵기 음수로 표시)
                        (ax, ay, _s1, _e1, b0), (bx, by, _s2, _e2, _b1) = e.get_points("xyseb")
                        if abs(abs(b0) - 1) < 0.05:
                            cx, cy = (ax + bx) / 2, (ay + by) / 2
                            r = math.hypot(bx - ax, by - ay) / 2
                            polys.append(([(cx - r, cy - r), (cx + r, cy + r)], pc(col), -w))
                            continue
                    add_path(EP.make_path(e), col, w)
                elif t in ("POLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE"):
                    add_path(EP.make_path(e), col)
                elif t in ("TEXT", "ATTRIB", "MTEXT"):
                    if t == "MTEXT":
                        txt = DR._plain(e.text)
                        h = float(e.dxf.get("char_height", 1.0) or 1.0)
                        lines = [ln for ln in txt.split("\n") if ln.strip()]
                        ap = int(e.dxf.get("attachment_point", 1) or 1)
                        x, y = e.dxf.insert.x, e.dxf.insert.y
                        rot = float(e.dxf.get("rotation", 0.0) or 0.0)
                        for k2, ln in enumerate(lines):
                            w = 0.8 * h * DR._vis_len(ln)
                            dx = {1: 0.5, 4: 0.5, 7: 0.5, 3: -0.5, 6: -0.5, 9: -0.5}.get(ap, 0.0) * w
                            dy = {1: -0.5, 2: -0.5, 3: -0.5, 7: 0.5, 8: 0.5, 9: 0.5}.get(ap, 0.0) * h - k2 * 1.6 * h
                            texts.append((ln.strip(), x + dx, y + dy, h, rot, pc(col)))
                    else:
                        x, y, h, rot = DR._text_center(e)
                        txt = DR._plain(e.dxf.get("text", ""))
                        if txt:
                            texts.append((txt, x, y, h, rot, pc(col)))
                elif t == "INSERT":
                    for a in e.attribs:
                        walk([a], depth + 1, col)
                    if depth < 6:
                        walk(e.virtual_entities(), depth + 1, col)
                elif t in ("DIMENSION", "LEADER", "MLEADER", "MULTILEADER", "ARC_DIMENSION"):
                    if depth < 6:
                        walk(e.virtual_entities(), depth + 1, col)
                elif t in ("SOLID", "TRACE", "3DFACE"):
                    vs = [(v.x, v.y) for v in e.wcs_vertices()] if hasattr(e, "wcs_vertices") else []
                    if len(vs) >= 3:
                        if t != "3DFACE" and len(vs) == 4:
                            vs = [vs[0], vs[1], vs[3], vs[2]]
                        polys.append((vs + [vs[0]], pc(col), 0.0))
                elif t == "HATCH":
                    for p in EP.from_hatch(e):
                        add_path(p, col)
            except Exception:                 # noqa: BLE001
                continue

    walk(doc.modelspace(), 0, None)
    return polys, texts, pal


def _aci(c):
    from ezdxf import colors as C
    try:
        r, g, b = C.aci2rgb(int(c))
    except Exception:                         # noqa: BLE001
        return (255, 255, 255)
    if r < 40 and g < 40 and b < 40:          # 검은 바탕에서 안 보이는 색
        return (200, 200, 200)
    return (r, g, b)


# 실행 파일(PyInstaller) 에서도 pickle 이 이 모듈을 찾도록
sys.modules.setdefault("at_core.drawing", sys.modules[__name__])
