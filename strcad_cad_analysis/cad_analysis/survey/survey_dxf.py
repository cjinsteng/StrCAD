"""검측점 · 스케치 → DXF (AutoCAD 2010, UTF-8 — 한글 그대로). 휴대폰 앱 '📐 DXF로 내보내기'와 같은 레이어.

  검측  SV-SEC · SV-CRACK-<종류(CR, PW …)> · SV-LOAD · SV-ETC · (추가 용도 SV-U1 …)   + 각 -TXT (내용 글자)
  스케치 SK-<종류>-<색>  (SK-BEAM-BLUE, SK-COLUMN-RED, SK-WALL-…, SK-AXIS-… , SK-FREE-…, SK-DIM-…, SK-TEXT-…)
        SK-AXIS-GAP(축 간격) · SK-SIGN(작성자)
  바탕  BASE-GRID · BASE-LINE · BASE-COLUMN · BASE-GIRDER · BASE-BEAM · BASE-WALL · BASE-NAME
"""
from __future__ import annotations

import math
import os

from cad_analysis.survey import survey as SV

COLOR_NAME = {"#e11d48": "RED", "#f28c28": "ORANGE", "#eab308": "YELLOW", "#16a34a": "GREEN", "#2563eb": "BLUE",
              "#7c3aed": "PURPLE", "#111827": "BLACK", "#ec4899": "PINK"}
COLOR_ACI = {"RED": 1, "ORANGE": 30, "YELLOW": 2, "GREEN": 3, "BLUE": 5, "PURPLE": 190, "BLACK": 7, "PINK": 221}
# 휴대폰 해치 무늬 → DXF 표준 무늬 (이름, 글자 높이 배수, 각도)
HATCH_PAT = {"diag": ("ANSI31", 0.06, 0), "rdiag": ("ANSI31", 0.06, 90), "cross": ("ANSI37", 0.06, 0),
             "horiz": ("LINE", 0.06, 0), "vert": ("LINE", 0.06, 90), "dots": ("DOTS", 0.06, 0)}
SK_KIND = {"beam": "BEAM", "column": "COLUMN", "wall": "WALL", "axis": "AXIS", "free": "FREE", "dim": "DIM", "text": "TEXT"}
SV_CODE = {"부재검측": "SEC", "균열검토": "CRACK", "하중조사": "LOAD", "기울기": "TILT", "부동침하": "SETTLE", "기타": "ETC"}


def _rgb(hexs):
    h = (hexs or "").lstrip("#")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _aci(hexs):
    from ezdxf import colors
    c = _rgb(hexs)
    if not c:
        return 7
    if max(c) < 60:
        return 7
    try:
        return min(range(1, 256), key=lambda i: sum((a - b) ** 2 for a, b in zip(colors.aci2rgb(i), c)))
    except Exception:  # noqa: BLE001
        return 7


def _true(hexs):
    """(v2.115) 화면 색 그대로의 RGB (r, g, b) — 색이 없거나 아주 어두우면 None (캐드 색 번호만 씀)"""
    c = _rgb(hexs)
    return c if c and max(c) >= 60 else None


def _tcol(col, rgb):
    """글자에 직접 주는 색: 색 번호 + RGB"""
    return {"color": col, "true_color": (rgb[0] << 16) | (rgb[1] << 8) | rgb[2]} if rgb else {"color": col}


def _cname(hexs):
    return COLOR_NAME.get((hexs or "").lower()) or ("C" + (hexs or "COLOR").lstrip("#").upper())


def _up(ang):
    return ang + 180 if ang > 90 or ang < -90 else ang


def axis_gaps(sketches, off):
    """평행한 축 사이 간격 [(p1, p2, d)] (휴대폰 화면 표시와 같은 방식)."""
    groups = []
    for a in sketches:
        if a.get("kind") != "axis" or len(a.get("pts") or []) < 4:
            continue
        p = a["pts"]
        L = math.hypot(p[2] - p[0], p[3] - p[1])
        if L < 1:
            continue
        ux, uy = (p[2] - p[0]) / L, (p[3] - p[1]) / L
        if ux < -1e-9 or (abs(ux) < 1e-9 and uy < 0):
            ux, uy = -ux, -uy
        g = next((G for G in groups if abs(G["ux"] * uy - G["uy"] * ux) < 0.02), None)
        if not g:
            g = {"ux": ux, "uy": uy, "items": []}
            groups.append(g)
        g["items"].append(p)
    out = []
    for g in groups:
        if len(g["items"]) < 2:
            continue
        nx, ny = -g["uy"], g["ux"]
        rows = sorted(((p[0] * nx + p[1] * ny, max(p[0] * g["ux"] + p[1] * g["uy"], p[2] * g["ux"] + p[3] * g["uy"]))
                       for p in g["items"]), key=lambda r: r[0])
        top = max(r[1] for r in rows) + off
        for a, b in zip(rows, rows[1:]):
            out.append(((g["ux"] * top + nx * a[0], g["uy"] * top + ny * a[0]),
                        (g["ux"] * top + nx * b[0], g["uy"] * top + ny * b[0]), b[0] - a[0]))
    return out


def _natkey(s):
    import re
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(s))]


def _wrap(t, w, h):
    """글자 폭 w 안에 들어가게 줄 나눔 (SV.text_w 기준)"""
    out, cur = [], ""
    for word in str(t or "").replace("\n", " ").split(" "):
        cand = (cur + " " + word) if cur else word
        if SV.text_w(cand, h) <= w or not cur:
            while SV.text_w(cand, h) > w and len(cand) > 1:          # 한 낱말이 너무 길면 글자 단위로
                k = len(cand)
                while k > 1 and SV.text_w(cand[:k], h) > w:
                    k -= 1
                out.append(cand[:k])
                cand = cand[k:]
            cur = cand
        else:
            out.append(cur)
            cur = word
            while SV.text_w(cur, h) > w and len(cur) > 1:
                k = len(cur)
                while k > 1 and SV.text_w(cur[:k], h) > w:
                    k -= 1
                out.append(cur[:k])
                cur = cur[k:]
    if cur:
        out.append(cur)
    return out or [""]


def _draw_table(msp, lay, text, rows, x, ytop, hmax, th):
    """(v2.77) 검측 조사 목록 표 — 번호 | 부재·위치 | 조사 내용 | 사진, 용도별 묶음 줄. 높이 hmax 넘으면 옆으로 이어서. 돌려줌: 표 오른쪽 x"""
    from ezdxf.enums import TextEntityAlignment as TA
    Lg, Lt, Lh = lay("SV-TABLE", 8), lay("SV-TABLE-TXT", 7), lay("SV-TABLE-HEAD", 7)
    cw = [5.5 * th, 11 * th, 30 * th, 4 * th]                      # 열 폭
    W = sum(cw)
    heads = ("번호", "부재 · 위치", "조사 내용", "사진")
    lh = th * 1.45                                                  # 줄 간격
    pad = th * 0.5
    hmax = max(hmax, th * 40)
    gapx = th * 4

    blocks = []                                                     # [(종류, 높이, 데이터)]
    cur_p = None
    for r in rows:
        if r[0] != cur_p:
            cur_p = r[0]
            blocks.append(("grp", lh + pad * 2, r))
        lines = _wrap(r[3] or "-", cw[2] - pad * 2, th)
        wl = _wrap(r[2] or "", cw[1] - pad * 2, th)
        nl = _wrap(r[1], cw[0] - pad * 2, th)
        n = max(len(lines), len(wl), len(nl), 1)
        blocks.append(("row", n * lh + pad * 2, (r, lines, wl, nl)))
    col_x, y = x, ytop
    title_h = th * 3.2

    def header(cx, cy):
        text(Lh, (cx, cy - th * 1.4), th * 1.5, "검측 조사 목록", align=TA.MIDDLE_LEFT, style="STR_B")
        cy -= title_h
        hh = lh + pad * 2
        msp.add_lwpolyline([(cx, cy), (cx + W, cy), (cx + W, cy - hh), (cx, cy - hh)], close=True, dxfattribs={**Lg, "lineweight": 35})
        xx = cx
        for w, t in zip(cw, heads):
            text(Lh, (xx + w / 2, cy - hh / 2), th, t, style="STR_B")
            if xx > cx:
                msp.add_line((xx, cy), (xx, cy - hh), dxfattribs=Lg)
            xx += w
        return cy - hh

    y = header(col_x, y)
    for kind, h, data in blocks:
        if ytop - y + h > hmax + title_h and y < ytop - title_h - lh * 3:   # 다음 칸으로
            col_x += W + gapx
            y = header(col_x, ytop)
        if kind == "grp":
            r = data
            msp.add_lwpolyline([(col_x, y), (col_x + W, y), (col_x + W, y - h), (col_x, y - h)], close=True, dxfattribs=Lg)
            n = sum(1 for q in rows if q[0] == r[0])
            text({**Lt, **r[5]}, (col_x + pad, y - h / 2), th, f"■ {r[0]}  ({n})", align=TA.MIDDLE_LEFT, style="STR_B")
        else:
            r, lines, wl, nl = data
            msp.add_lwpolyline([(col_x, y), (col_x + W, y), (col_x + W, y - h), (col_x, y - h)], close=True, dxfattribs=Lg)
            xx = col_x
            for w in cw[:-1]:
                xx += w
                msp.add_line((xx, y), (xx, y - h), dxfattribs=Lg)
            for i, t in enumerate(nl):
                text({**Lt, **r[5]}, (col_x + cw[0] / 2, y - pad - lh * (i + 0.5)), th, t, style="STR_B")
            for i, t in enumerate(wl):
                text(Lt, (col_x + cw[0] + pad, y - pad - lh * (i + 0.5)), th, t, align=TA.MIDDLE_LEFT)
            for i, t in enumerate(lines):
                text(Lt, (col_x + cw[0] + cw[1] + pad, y - pad - lh * (i + 0.5)), th, t, align=TA.MIDDLE_LEFT)
            if r[4]:
                text(Lt, (col_x + W - cw[3] / 2, y - pad - lh * 0.5), th, f"{r[4]}장")
        y -= h
    return col_x + W


def _add_image(doc, msp, png, rect, dxf_path, layer, tag, T=None, clear=False):
    """그림(PNG)을 DXF 옆에 복사하고 IMAGE 로 넣음 (DXF 와 같은 폴더 — 상대 경로)
    T = (a, b) 복소수: 다른 도면의 그림을 이 도면 좌표로 (크기 · 회전 · 이동) · clear = 흰 바탕을 투명하게 (여러 장이 서로 가리지 않게)"""
    import cmath
    import shutil
    from PIL import Image
    if not png or not os.path.exists(png) or not rect:
        return False
    stem = os.path.splitext(dxf_path)[0]
    dst = f"{stem}_{tag}{'.png' if clear else os.path.splitext(png)[1] or '.png'}"
    if clear:
        import numpy as np
        with Image.open(png) as im:
            px = np.asarray(im.convert("RGB"))
        Image.fromarray(np.dstack([px, np.where(px.min(axis=2) >= 250, 0, 255).astype(np.uint8)]), "RGBA").save(dst)
    elif os.path.abspath(dst) != os.path.abspath(png):
        shutil.copyfile(png, dst)
    with Image.open(dst) as im:
        w, h = im.size
        alpha = im.mode in ("RGBA", "LA")
    x0, y0, x1, y1 = rect
    a, b = T or (1, 0)
    p = a * complex(x0, y0) + b
    idef = doc.add_image_def(filename=os.path.basename(dst), size_in_pixel=(w, h))
    e = msp.add_image(idef, insert=(p.real, p.imag), size_in_units=((x1 - x0) * abs(a), (y1 - y0) * abs(a)),
                      rotation=math.degrees(cmath.phase(a)), dxfattribs={"layer": layer})
    if alpha:
        e.dxf.flags |= 8                                    # 투명 켜기 — 안 켜면 캐드에서 밑의 도면을 가림
    return True


def _moved_rec(rec, dx, dy):
    """검측점을 (dx, dy) 만큼 옮긴 사본 (번호 자리 bx · by 는 점 기준이라 그대로)"""
    r = dict(rec)
    if r.get("x") is not None and r.get("y") is not None:
        r["x"], r["y"] = r["x"] + dx, r["y"] + dy
    for k in ("area", "poly", "line"):
        if r.get(k):
            r[k] = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(r[k])]
    return r


def export(path, res, P, bases=None, extra_images=(), devs=()):
    """res: AnalysisResult (surveys · sketches · members), P: 용도 정의. → 저장한 레이어 수
    bases: 바탕 도면 [(도면, 좌표 변환 (a, b) 또는 None, 그림 파일 꼬리말)] · None = 이 도면 · [] = 바탕 없음
        바탕 = 원본 DXF 선·글자(BASE-ORIG) · PDF/사진 그림(BASE-IMAGE, DXF 옆에 PNG) · 분석 부재 · 격자
    extra_images: [(png, (x0,y0,x1,y1), 레이어, 파일 꼬리말, 좌표 변환)] — 예: 겹친 전차도면
    devs: [(dev dict, 전개도 스케치 [..], 도면 이름, 검측점 [..])] — 어플 전개도 → 도면 오른쪽에 캐드 선 · 검측점으로 (검측점은 없어도 됨)"""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as TA
    doc = ezdxf.new("R2004")                                    # (v2.77.1) 보내주신 AutoCAD 도면과 같은 판 (가림막 호환)
    doc.header["$INSUNITS"] = 4
    for name, pat in (("CENTER", [2.0, 1.25, -0.25, 0.25, -0.25]), ("DASHED", [0.6, 0.4, -0.2])):
        if name not in doc.linetypes:
            doc.linetypes.add(name, [x * 1000 for x in pat], description=name)
    msp = doc.modelspace()
    x0, y0, x1, y1 = res.extents
    H = SV.unit_h(res)                                          # 글자·번호 동그라미 = 도면 크기에 맞게 (실제 축척)
    # (v2.77) 한글 글꼴 = 맑은 고딕 (Standard) · 번호 = 맑은 고딕 Bold (STR_B) — 깨진 '?' 글자 없앰
    try:
        doc.styles.get("Standard").dxf.font = "malgun.ttf"
    except Exception:       # noqa: BLE001
        pass
    if "STR_B" not in doc.styles:
        doc.styles.new("STR_B", dxfattribs={"font": "malgunbd.ttf"})
    doc.header["$LWDISPLAY"] = 1                                # 선 굵기 보이기
    try:
        doc.set_wipeout_variables(frame=0)                      # 가림막 테두리는 숨김 (원은 따로 그림)
    except Exception:       # noqa: BLE001
        pass

    def lay(name, color, lt="CONTINUOUS", rgb=None):
        if name not in doc.layers:
            ly = doc.layers.add(name, color=color, linetype=lt)
            if rgb:
                ly.rgb = rgb                                    # (v2.115) 검측점 = 화면 색 RGB 그대로 (색 번호는 RGB 를 모르는 프로그램용)
            if name.startswith(("SV-", "SK-")):
                ly.dxf.lineweight = 30                          # (v2.77) 검측 · 스케치 = 0.30mm
        return {"layer": name}

    def text(L, p, h, t, rot=0.0, align=TA.MIDDLE_CENTER, style="Standard"):
        t = (t or "").replace("📍", "").replace("✍", "").strip()
        if t:
            e = msp.add_text(t, height=h, dxfattribs={**L, "rotation": rot, "style": style})
            e.set_placement(p, align=align)
            # (v2.77.1) 삽입점(10)도 실제 글자 왼쪽 아래로 — 정렬점(11)만 보는 CAD 와 삽입점만 보는 뷰어 모두 같은 자리
            ox = {TA.MIDDLE_CENTER: -0.5, TA.MIDDLE_LEFT: 0.0}.get(align)
            if ox is not None:
                w = SV.text_w(t, h)
                dx, dy = ox * w, -h / 2
                ca, sa = math.cos(math.radians(rot or 0)), math.sin(math.radians(rot or 0))
                e.dxf.insert = (p[0] + dx * ca - dy * sa, p[1] + dx * sa + dy * ca, 0)

    # ---- 바탕
    def draw_base(r, T, tag, clear):
        a, b = T or (1 + 0j, 0j)
        k, rot = abs(a), math.degrees(math.atan2(a.imag, a.real))

        def q(x, y):
            z = a * complex(x, y) + b
            return z.real, z.imag
        org = getattr(r, "orig", None) or {}
        if org.get("l") or org.get("t"):                    # 원본 DXF (담아 둔 선 · 글자)
            Lo = lay("BASE-ORIG", 8)
            ln = org.get("l") or []
            for i in range(0, len(ln) - 3, 4):
                msp.add_line(q(ln[i], ln[i + 1]), q(ln[i + 2], ln[i + 3]), dxfattribs=Lo)
            Lot = lay("BASE-ORIG-TXT", 8)
            for t in org.get("t") or []:
                try:
                    s0, tx, ty, th, tr = t[:5]
                    msp.add_text(str(s0), height=float(th or 100) * k,
                                 dxfattribs={**Lot, "rotation": float(tr or 0) + rot, "insert": q(tx, ty)})
                except Exception:       # noqa: BLE001
                    continue
        if getattr(r, "bg_image", None) and getattr(r, "bg_rect", None):     # PDF · 사진 도면 = 그림 그대로
            lay("BASE-IMAGE", 8)
            _add_image(doc, msp, r.bg_image, tuple(r.bg_rect), path, "BASE-IMAGE", tag, T, clear)
        Lg, Lb = lay("BASE-GRID", 8, "CENTER"), lay("BASE-LINE", 9)
        for s in r.grid:
            msp.add_line(q(s.x1, s.y1), q(s.x2, s.y2), dxfattribs=Lg)
        for s in r.background:
            msp.add_line(q(s.x1, s.y1), q(s.x2, s.y2), dxfattribs=Lb)
        KL = {"column": ("BASE-COLUMN", 1), "girder": ("BASE-GIRDER", 4), "beam": ("BASE-BEAM", 3), "wall": ("BASE-WALL", 8)}
        for m in r.members:
            nm, col = KL.get(m.kind, ("BASE-ETC", 8))
            L = lay(nm, col)
            if m.kind == "column":
                if m.polygon:
                    msp.add_lwpolyline([q(*p[:2]) for p in m.polygon], close=True, dxfattribs=L)
                c = m.center
            else:
                msp.add_line(q(*m.p1[:2]), q(*m.p2[:2]), dxfattribs=L)
                c = ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)
            if m.name and c:
                c = q(*c[:2])
                text(lay("BASE-NAME", 8), (c[0], c[1] + H * 0.7), H * 0.6, m.name)

    bases = [(res, None, "바탕")] if bases is None else bases
    for r, T, tag in bases:
        draw_base(r, T, tag, len(bases) > 1)
    for k, (png, rect, layer, tag, *T) in enumerate(extra_images or ()):
        lay(layer, 1)
        _add_image(doc, msp, png, tuple(rect), path, layer, tag or f"그림{k + 1}", T[0] if T else None)
    # ---- 검측점 (v2.77) — 도면에는 점 · 지시선 · 번호 동그라미만, 내용은 오른쪽 '검측 조사 목록' 표로
    #   번호 = 가림막(WIPEOUT) + 굵은 원 + 맑은 고딕 굵은 글자 / 점 = 채운 원 / 지시선 = 굵은 폴리선 (점과 겹치면 밀어서라도 선을 그림)
    byid = res.by_id()
    custom = {}
    rows = []                                               # 표: (용도, 번호, 부재·위치, 내용, 사진 수, 색)

    def solid_dot(L, c, r):
        msp.add_circle(c, r, dxfattribs=L)
        h = msp.add_hatch(dxfattribs=L)
        h.set_solid_fill(color=256)                            # 색 = 레이어
        h.paths.add_edge_path().add_arc(c, r, 0, 360)

    def _wipe(L, c, w, h, pts):
        """(v2.77.1) 가림막 — AutoCAD 가 만든 것과 같은 꼴 (보내주신 도면 기준): 왼쪽 아래 = 삽입점, u = (0, 높이), v = (폭, 0),
        경계 = -0.5~0.5 정규 좌표, 닫힌 점 목록 (원 = 20각형)"""
        try:
            e = msp.add_wipeout([(c[0] - w / 2, c[1] - h / 2), (c[0] + w / 2, c[1] - h / 2), (c[0] + w / 2, c[1] + h / 2), (c[0] - w / 2, c[1] + h / 2)])
            e.dxf.layer = L["layer"]
            e.dxf.insert = (c[0] - w / 2, c[1] - h / 2, 0)
            e.dxf.u_pixel = (0, h, 0)
            e.dxf.v_pixel = (w, 0, 0)
            e.dxf.image_size = (1, 1)
            e.dxf.flags = 7
            e.dxf.clipping = 1
            e.dxf.clipping_boundary_type = 2
            e.boundary_path = pts
        except Exception:       # noqa: BLE001
            pass

    def wipe_circle(L, c, r):
        _wipe(L, c, 2 * r, 2 * r, [(0.5 * math.cos(math.radians(-90 - 18 * k)), 0.5 * math.sin(math.radians(-90 - 18 * k))) for k in range(21)])

    def wipe_rect(L, c, hw, hh):
        _wipe(L, c, 2 * hw, 2 * hh, [(-0.5, -0.5), (-0.5, 0.5), (0.5, 0.5), (0.5, -0.5), (-0.5, -0.5)])

    def rec_style(rec):
        """검측점 → (용도 설정, 레이어 이름, 색 번호, RGB). 색은 survey.py 의 DEFAULT_PURPOSES."""
        p = P.get(rec.get("purpose"), {})
        code = SV_CODE.get(rec.get("purpose")) or custom.setdefault(rec.get("purpose"), f"U{len(custom) + 1}")
        ct = (rec.get("fields") or {}).get("ctype")
        if p.get("crack") and ct in SV.CRACK_CODE:
            code += "-" + SV.CRACK_CODE[ct]
        return p, "SV-" + code, _aci(p.get("color")), _true(p.get("color"))

    def draw_line(L, rec, H):
        """(v2.125) 기울기 = 굵은 화살표 + '1/1023 (A)' · 부동침하 = 점마다 높이, 점 사이에 거리(선 위) · 기울기 1/n(선 아래)"""
        pts, (hs, seg, res_t) = SV.line_pts(rec), SV.line_labels(rec)
        if rec.get("purpose") == "기울기":
            a, b = pts[0], pts[-1]
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            al = min(H * 1.6, d * 0.6)
            m = (b[0] - ux * al, b[1] - uy * al)
            pl = msp.add_lwpolyline([(*a, H * 0.5, H * 0.5), (*m, H * 1.5, 0), (*b, 0, 0)], format="xyse", dxfattribs=L)
            pl.dxf.lineweight = 35
            if res_t:
                text(L, (b[0], b[1] + (H * 1.3 if uy >= 0 else -H * 1.3)), H, res_t, style="STR_B")
            return
        msp.add_lwpolyline(pts, dxfattribs={**L, "const_width": H * 0.1})
        for i, q in enumerate(pts):
            solid_dot(L, q, H * 0.3)
            if hs[i]:
                text(L, (q[0], q[1] + H * 1.1), H * 0.8, hs[i], style="STR_B")
        for (a, b), (t, dh) in zip(zip(pts, pts[1:]), seg):
            an = _up(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
            nx, ny = -math.sin(math.radians(an)), math.cos(math.radians(an))
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            text(L, (cx + nx * H * 0.65, cy + ny * H * 0.65), H * 0.7, t, an)
            if dh:
                text(L, (cx - nx * H * 0.65, cy - ny * H * 0.65), H * 0.7, dh, an)

    def draw_records(recs, byid, H):
        """검측점 그리기. H = 글자 높이 (평면도 · 전개도마다 다름)"""
        Rb = H * 1.1
        WL = Rb * 0.12                                          # 지시선 굵기 (폴리선 폭)
        for rec in recs:
            if not SV.is_placed(rec):
                continue
            p, name, col, rgb = rec_style(rec)
            L = lay(name, col, rgb=rgb)
            g = SV.geometry(rec, byid)
            eql = SV.eq_labels(rec) if p.get("equip") else []
            hw, hh = SV.bubble_half(rec, P, Rb)
            an, bb = SV.anchor(rec, byid), SV.bubble(rec, byid)
            if SV.line_pts(rec):                               # (v2.125) 기울기 화살표 · 부동침하 측정선
                draw_line(L, rec, H)
                d = math.hypot(bb[0] - an[0], bb[1] - an[1]) or 1.0      # 번호 = 첫 점 옆 (글자 크기에 맞게 떨어뜨림)
                bb = (an[0] + (bb[0] - an[0]) / d * Rb * 2, an[1] + (bb[1] - an[1]) / d * Rb * 2)
            if g[0] == "area":
                pl = SV.poly_pts(rec)
                r = g[1]
                msp.add_lwpolyline(pl or [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], close=True,
                                   dxfattribs={**L, "lineweight": 35})
            elif g[0] == "span":
                msp.add_lwpolyline([g[1], g[2]], dxfattribs={**L, "const_width": WL * 1.8})
                for q in (g[1], g[2]):
                    solid_dot(L, q, Rb * 0.22)
            elif rec.get("mark") not in ("arrow", "none"):
                solid_dot(L, g[1], Rb * 0.32)
            if not SV.leader_free(rec):                        # 지시선 — 번호가 점에 겹쳐도 밀어서 선을 보이게
                d = math.hypot(bb[0] - an[0], bb[1] - an[1])
                need = math.hypot(hw, hh) * 0.75 + Rb * 0.9
                if d < need:
                    ux, uy = ((bb[0] - an[0]) / d, (bb[1] - an[1]) / d) if d > Rb * 0.05 else (math.sqrt(0.5), math.sqrt(0.5))
                    bb = (an[0] + ux * need, an[1] + uy * need)
                    d = need
                ux, uy = (bb[0] - an[0]) / d, (bb[1] - an[1]) / d
                if eql:                                        # 상자 가장자리까지
                    tt = min(hw / abs(ux) if abs(ux) > 1e-9 else 1e18, hh / abs(uy) if abs(uy) > 1e-9 else 1e18)
                else:
                    tt = Rb
                end = (bb[0] - ux * tt, bb[1] - uy * tt)
                st0 = an
                if rec.get("mark") == "arrow":                 # 열린 화살촉 (>) — 끝 = 점
                    al, aw = Rb * 0.85, Rb * 0.42
                    b0 = (an[0] + ux * al, an[1] + uy * al)
                    msp.add_lwpolyline([(b0[0] - uy * aw, b0[1] + ux * aw), an, (b0[0] + uy * aw, b0[1] - ux * aw)],
                                       dxfattribs={**L, "const_width": WL * 1.2})
                elif g[0] == "point":
                    st0 = (an[0] + ux * Rb * 0.2, an[1] + uy * Rb * 0.2)
                msp.add_lwpolyline([st0, end], dxfattribs={**L, "const_width": WL})
            if eql:                                            # 장비조사 = 빨간 상자에 SH-01 / PH-10 …
                th = Rb * 0.62
                wipe_rect(L, bb, hw, hh)
                msp.add_lwpolyline([(bb[0] - hw, bb[1] - hh), (bb[0] + hw, bb[1] - hh), (bb[0] + hw, bb[1] + hh), (bb[0] - hw, bb[1] + hh)],
                                   close=True, dxfattribs={**L, "const_width": WL * 0.7})
                for i, t in enumerate(eql):
                    text(L, (bb[0], bb[1] + hh - Rb * 0.15 - th * 0.75 - i * th * 1.5), th, t, style="STR_B")
            else:
                wipe_circle(L, bb, Rb)
                msp.add_circle(bb, Rb, dxfattribs={**L, "lineweight": 50})
                lab = str(rec.get("label") or rec.get("no", ""))
                text(L, bb, Rb * (0.88 if len(lab) <= 2 else 0.7 if len(lab) == 3 else 0.55), lab, style="STR_B")

    def add_rows(recs, byid, dev=""):
        """검측 조사 목록 표에 넣을 줄. dev = 전개도 이름 (평면도면 "")"""
        for rec in recs:
            if not SV.is_placed(rec):
                continue
            p, _name, col, rgb = rec_style(rec)
            eql = SV.eq_labels(rec) if p.get("equip") else []
            m = byid.get(rec.get("member"))
            where = " ".join(x for x in (rec.get("name") or "", (m.display_name() if m is not None and not rec.get("name") else "")) if x)
            if dev:
                where = f"전개도 {dev}" + (f" · {where}" if where else "")
            cont = SV.summary(rec, P).replace("미배치", "").strip(" ·")
            memo = str(rec.get("memo") or "").strip().replace("\n", " ")
            if memo:
                cont = (cont + " · " if cont else "") + memo
            lab = " / ".join(eql) if eql else str(rec.get("label") or rec.get("no", ""))
            rows.append((rec.get("purpose") or "기타", lab, where, cont, len(rec.get("photos") or []), _tcol(col, rgb), rec.get("no", 0)))

    draw_records(res.surveys, byid, H)
    add_rows(res.surveys, byid)
    for d in devs:                                           # (v2.111) 전개도에 찍은 검측점도 표에 ('전개도 A · …')
        add_rows(d[3] if len(d) > 3 else [], {}, str(d[0].get("label") or ""))
    # ---- 검측 조사 목록 표 (도면 오른쪽 · 길면 여러 줄로)
    table_right = x1
    if rows:
        order = list(P.keys())
        rows.sort(key=lambda r: (order.index(r[0]) if r[0] in order else 999, r[0], _natkey(r[1])))
        table_right = _draw_table(msp, lay, text, rows, x1 + max(x1 - x0, y1 - y0, 1000) * 0.04, y1, y1 - y0, H * 0.7)
    # ---- 스케치
    Ls = lay("SK-SIGN", 8)

    def draw_sketches(sks, H=H):
        sks = [sk for sk in sks if not sk.get("deleted")]          # 지운 스케치 · PC 부재/축으로 등록한 스케치는 빼고
        for sk in sks:
            p = sk.get("pts") or []
            if len(p) < 2:
                continue
            kind = sk.get("kind")
            hexc = SV.dev_color(sk) if kind == "dim" and sk.get("dev") else sk.get("color")
            cn = _cname(hexc)
            col = COLOR_ACI.get(cn) or _aci(hexc)
            L = lay(f"SK-{SK_KIND.get(kind, 'ETC')}-{cn}", col, "CENTER" if kind == "axis" else "CONTINUOUS")
            P0 = (p[0], p[1])
            P1 = (p[2], p[3]) if len(p) >= 4 else P0
            ang = math.degrees(math.atan2(P1[1] - P0[1], P1[0] - P0[0]))
            Lx = math.hypot(P1[0] - P0[0], P1[1] - P0[1]) or 1
            nx, ny = -(P1[1] - P0[1]) / Lx, (P1[0] - P0[0]) / Lx
            mid = ((P0[0] + P1[0]) / 2, (P0[1] + P1[1]) / 2)
            if kind in ("beam", "wall"):
                t = float(sk.get("t") or 200) if kind == "wall" else float(sk.get("w") or 400)
                q = [(P0[0] + nx * t / 2, P0[1] + ny * t / 2), (P1[0] + nx * t / 2, P1[1] + ny * t / 2),
                     (P1[0] - nx * t / 2, P1[1] - ny * t / 2), (P0[0] - nx * t / 2, P0[1] - ny * t / 2)]
                if kind == "wall":
                    msp.add_lwpolyline(q, close=True, dxfattribs=L)
                elif sk.get("dbl"):
                    msp.add_line(q[0], q[1], dxfattribs=L)
                    msp.add_line(q[3], q[2], dxfattribs=L)
                    msp.add_line(P0, P1, dxfattribs=lay(f"SK-BEAM-{cn}-CL", col, "DASHED"))
                else:
                    msp.add_line(P0, P1, dxfattribs=L)
                if sk.get("name"):
                    text(L, (mid[0] + nx * (t / 2 + H * 0.7), mid[1] + ny * (t / 2 + H * 0.7)), H * 0.8, sk["name"], _up(ang))
            elif kind == "column":
                msp.add_lwpolyline([(P0[0], P0[1]), (P1[0], P0[1]), (P1[0], P1[1]), (P0[0], P1[1])], close=True, dxfattribs=L)
                b, h = sk.get("b") or abs(P1[0] - P0[0]), sk.get("h") or abs(P1[1] - P0[1])
                text(L, ((P0[0] + P1[0]) / 2, max(P0[1], P1[1]) + H * 0.7), H * 0.7, (f"{sk['name']} " if sk.get("name") else "") + f"{b:.0f}x{h:.0f}")
            elif kind == "axis":
                ux, uy, R = (P1[0] - P0[0]) / Lx, (P1[1] - P0[1]) / Lx, H * 1.2
                msp.add_line(P0, P1, dxfattribs=L)
                Lb2 = lay(f"SK-AXIS-{cn}-BUBBLE", col)
                for v, sg in ((P0, -1), (P1, 1)):
                    c = (v[0] + ux * R * sg, v[1] + uy * R * sg)
                    msp.add_circle(c, R, dxfattribs=Lb2)
                    text(Lb2, c, H, sk.get("text", ""))
            elif kind == "free":
                pts = [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)]
                msp.add_lwpolyline(pts, dxfattribs=L, close=bool(sk.get("fill")))
                if sk.get("fill") and sk.get("hatch") != "none" and len(pts) >= 3:    # 휴대폰 사각형·다각형·자유형 채움 ('none' = 테두리만) → HATCH (솔리드 / 해치 무늬)
                    try:
                        pat = HATCH_PAT.get(sk.get("hatch") or "", None)
                        hh = msp.add_hatch(dxfattribs=L)
                        hh.paths.add_polyline_path(pts, is_closed=True)
                        if pat:
                            hh.set_pattern_fill(pat[0], scale=max(H * pat[1], 1.0), angle=pat[2])
                        else:
                            hh.set_solid_fill(color=256)
                            try:
                                hh.transparency = 0.7
                            except Exception:       # noqa: BLE001
                                pass
                    except Exception:       # noqa: BLE001
                        pass
            elif kind == "dim" and sk.get("dev"):              # (v2.116) 전개도 구간 = 굵은 선 + 선을 바라보는 삼각형 (첫 점 → 둘째 점의 오른편, 어플 devMark 와 같은 모양)
                ux, uy, t = (P1[0] - P0[0]) / Lx, (P1[1] - P0[1]) / Lx, str(sk["dev"])
                msp.add_lwpolyline([P0, P1], dxfattribs={**L, "const_width": H * 0.5})

                def at(n, u=0.0):                          # n = 선에서 오른편으로 · u = 선 방향으로
                    return mid[0] - nx * n + ux * u, mid[1] - ny * n + uy * u
                msp.add_lwpolyline([at(H * 0.5), at(H * 3, H * 1.5), at(H * 3, -H * 1.5)], close=True, dxfattribs=L)
                text(L, at(H * 2.175), H * (0.55 if len(t) > 2 else 0.75 if len(t) > 1 else 1), t)
            elif kind == "dim":
                msp.add_line(P0, P1, dxfattribs=L)
                ux, uy, k = (P1[0] - P0[0]) / Lx, (P1[1] - P0[1]) / Lx, H * 0.4
                for v in (P0, P1):
                    msp.add_line((v[0] - (ux + nx) * k, v[1] - (uy + ny) * k), (v[0] + (ux + nx) * k, v[1] + (uy + ny) * k), dxfattribs=L)
                    msp.add_line((v[0] + nx * k * 1.5, v[1] + ny * k * 1.5), (v[0] - nx * k * 1.5, v[1] - ny * k * 1.5), dxfattribs=L)
                sg = 1 if _up(ang) == ang else -1
                text(L, (mid[0] + nx * H * 0.7 * sg, mid[1] + ny * H * 0.7 * sg), H * 0.8, f"{float(sk.get('val') or Lx):,.0f}", _up(ang))
            elif kind == "text" and sk.get("dev") and any(d.get("kind") == "dim" and d.get("dev") == sk.get("dev") for d in sks):
                pass                                       # 예전(v2.75) 'A' 글자 — 구간 표시가 대신 그림
            elif kind == "text":
                text(L, P0, float(sk.get("h") or 0) or H, sk.get("text", ""))     # (v2.76) 손글씨 글자 = 쓴 높이(mm)
                if sk.get("dev"):                          # (v2.75) 전개도 이름 'A' = 네모
                    w2, h2 = max(H * 1.4, len(str(sk.get("text", ""))) * H * 0.9 + H * 0.6) / 2, H * 0.9
                    msp.add_lwpolyline([(P0[0] - w2, P0[1] - h2), (P0[0] + w2, P0[1] - h2), (P0[0] + w2, P0[1] + h2), (P0[0] - w2, P0[1] + h2)], close=True, dxfattribs=L)
            if sk.get("inspector") and kind not in ("axis", "dim") and not sk.get("dev"):
                if kind == "column":
                    at = ((P0[0] + P1[0]) / 2, min(P0[1], P1[1]) - H * 0.6)
                elif kind == "text":
                    at = (P0[0], P0[1] - H)
                else:
                    at = (p[-2], p[-1] - H * 0.6)
                text(Ls, at, H * 0.45, f"({sk['inspector']})")
        Lgap = lay("SK-AXIS-GAP", 8)
        for a, b, d in axis_gaps(sks, H * 3.2):
            msp.add_line(a, b, dxfattribs=Lgap)
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            L2 = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
            nx2, ny2 = -(b[1] - a[1]) / L2, (b[0] - a[0]) / L2
            sg = 1 if _up(ang) == ang else -1
            text(Lgap, ((a[0] + b[0]) / 2 + nx2 * H * 0.6 * sg, (a[1] + b[1]) / 2 + ny2 * H * 0.6 * sg), H * 0.7, f"{d:,.0f}", _up(ang))

    draw_sketches(getattr(res, "sketches", []) or [])
    # ---- (v2.75) 어플 전개도 = 도면 오른쪽에 세로로 (캐드 선: 축 · 버블 · 사각형 · 스케치) + 제목
    if devs:
        gap = max(x1 - x0, y1 - y0, 1000) * 0.06
        cx, cy, colw = table_right + gap * 2, y1, 0.0
        Lt = lay("DEV-TITLE", 7)
        for dv, dsks, _dname, *more in devs:
            drecs = [r for r in (more[0] if more else []) if SV.is_placed(r)]
            pts = [v for sk in dsks for v in (sk.get("pts") or [])]
            for r in drecs:                                 # 검측점 · 번호 자리도 전개도 크기에 넣음 (옆 전개도와 겹치지 않게)
                pts += [*SV.anchor(r, {}), *SV.bubble(r, {}), *(r.get("poly") or []), *(r.get("area") or []), *(r.get("line") or [])]
            bx, by = (dv.get("base") or [3000, 3000])[:2]
            X, Y = float(dv.get("X") or 0), float(dv.get("Y") or 0)
            xs = [pts[i] for i in range(0, len(pts) - 1, 2)] + [bx - 2000, bx + X + 2000]
            ys = [pts[i] for i in range(1, len(pts), 2)] + [by - 2000, by + Y + 2000]
            fx0, fx1, fy0, fy1 = min(xs), max(xs), min(ys), max(ys)
            fw, fh = fx1 - fx0, fy1 - fy0 + H * 3.5
            if cy - fh < y0 - (y1 - y0) * 0.5 and colw:     # 아래로 너무 길면 옆 줄로
                cx, cy, colw = cx + colw + gap, y1, 0.0
            dx, dy = cx - fx0, cy - fy1
            moved = []
            for sk in dsks:
                q = dict(sk)
                q["pts"] = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(sk.get("pts") or [])]
                moved.append(q)
            Hd = min(H, max(120.0, max(fw, fh) / 45))      # 전개도 글자 · 버블 = 전개도 크기에 맞게
            draw_sketches(moved, Hd)
            draw_records([_moved_rec(r, dx, dy) for r in drecs], {}, Hd)      # (v2.111) 전개도에 찍은 검측점
            ttl = f"{dv.get('label', '')} 전개도" + (f"  ({X:,.0f} × {Y:,.0f})" if X and Y else "")
            text(Lt, (cx + fw / 2, cy - (fy1 - fy0) - Hd * 3.6), Hd * 1.6, ttl)
            cy -= fh + gap
            colw = max(colw, fw)
    doc.saveas(path)
    return len(doc.layers)
