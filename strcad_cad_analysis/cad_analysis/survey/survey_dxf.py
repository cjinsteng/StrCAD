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
SV_CODE = {"부재검측": "SEC", "균열검토": "CRACK", "하중조사": "LOAD", "기타": "ETC"}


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


def _add_image(doc, msp, png, rect, dxf_path, layer, tag):
    """그림(PNG)을 DXF 옆에 복사하고 IMAGE 로 넣음 (DXF 와 같은 폴더 — 상대 경로)"""
    import shutil
    from PIL import Image
    if not png or not os.path.exists(png) or not rect:
        return False
    stem = os.path.splitext(dxf_path)[0]
    dst = f"{stem}_{tag}{os.path.splitext(png)[1] or '.png'}"
    if os.path.abspath(dst) != os.path.abspath(png):
        shutil.copyfile(png, dst)
    with Image.open(dst) as im:
        w, h = im.size
    x0, y0, x1, y1 = rect
    idef = doc.add_image_def(filename=os.path.basename(dst), size_in_pixel=(w, h))
    msp.add_image(idef, insert=(x0, y0), size_in_units=(x1 - x0, y1 - y0), dxfattribs={"layer": layer})
    return True


def export(path, res, P, include_base=True, extra_images=(), devs=()):
    """res: AnalysisResult (surveys · sketches · members), P: 용도 정의. → 저장한 레이어 수
    include_base: 바탕 = 원본 DXF 선·글자(BASE-ORIG) · PDF/사진 그림(BASE-IMAGE, DXF 옆에 PNG) · 분석 부재 · 격자
    extra_images: [(png, (x0,y0,x1,y1), 레이어, 파일 꼬리말)] — 예: 겹친 전차도면
    devs: [(dev dict, 전개도 스케치 [..], 도면 이름)] — 어플 전개도 → 도면 오른쪽에 캐드 선으로"""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as TA
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    for name, pat in (("CENTER", [2.0, 1.25, -0.25, 0.25, -0.25]), ("DASHED", [0.6, 0.4, -0.2])):
        if name not in doc.linetypes:
            doc.linetypes.add(name, [x * 1000 for x in pat], description=name)
    msp = doc.modelspace()
    x0, y0, x1, y1 = res.extents
    H = max(120.0, max(x1 - x0, y1 - y0, 1000) / 180)          # 글자·번호 동그라미 = 도면 크기에 맞게 (실제 축척)

    def lay(name, color, lt="CONTINUOUS"):
        if name not in doc.layers:
            doc.layers.add(name, color=color, linetype=lt)
        return {"layer": name}

    def text(L, p, h, t, rot=0.0, align=TA.MIDDLE_CENTER):
        t = (t or "").replace("📍", "").replace("✍", "").strip()
        if t:
            msp.add_text(t, height=h, dxfattribs={**L, "rotation": rot}).set_placement(p, align=align)

    # ---- 바탕
    if include_base:
        org = getattr(res, "orig", None) or {}
        if org.get("l") or org.get("t"):                    # 원본 DXF (담아 둔 선 · 글자)
            Lo = lay("BASE-ORIG", 8)
            ln = org.get("l") or []
            for i in range(0, len(ln) - 3, 4):
                msp.add_line((ln[i], ln[i + 1]), (ln[i + 2], ln[i + 3]), dxfattribs=Lo)
            Lot = lay("BASE-ORIG-TXT", 8)
            for t in org.get("t") or []:
                try:
                    s0, tx, ty, th, tr = t[:5]
                    msp.add_text(str(s0), height=float(th or 100), dxfattribs={**Lot, "rotation": float(tr or 0), "insert": (tx, ty)})
                except Exception:       # noqa: BLE001
                    continue
        if getattr(res, "bg_image", None) and getattr(res, "bg_rect", None):     # PDF · 사진 도면 = 그림 그대로
            lay("BASE-IMAGE", 8)
            _add_image(doc, msp, res.bg_image, tuple(res.bg_rect), path, "BASE-IMAGE", "바탕")
        for k, (png, rect, layer, tag) in enumerate(extra_images or ()):
            lay(layer, 1)
            _add_image(doc, msp, png, tuple(rect), path, layer, tag or f"그림{k + 1}")
        Lg, Lb = lay("BASE-GRID", 8, "CENTER"), lay("BASE-LINE", 9)
        for s in res.grid:
            msp.add_line((s.x1, s.y1), (s.x2, s.y2), dxfattribs=Lg)
        for s in res.background:
            msp.add_line((s.x1, s.y1), (s.x2, s.y2), dxfattribs=Lb)
        KL = {"column": ("BASE-COLUMN", 1), "girder": ("BASE-GIRDER", 4), "beam": ("BASE-BEAM", 3), "wall": ("BASE-WALL", 8)}
        for m in res.members:
            nm, col = KL.get(m.kind, ("BASE-ETC", 8))
            L = lay(nm, col)
            if m.kind == "column":
                if m.polygon:
                    msp.add_lwpolyline(m.polygon, close=True, dxfattribs=L)
                c = m.center
            else:
                msp.add_line(m.p1, m.p2, dxfattribs=L)
                c = ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)
            if m.name and c:
                text(lay("BASE-NAME", 8), (c[0], c[1] + H * 0.7), H * 0.6, m.name)
    # ---- 검측점
    byid = res.by_id()
    custom = {}
    for rec in res.surveys:
        if not SV.is_placed(rec):
            continue
        p = P.get(rec.get("purpose"), {})
        code = SV_CODE.get(rec.get("purpose")) or custom.setdefault(rec.get("purpose"), f"U{len(custom) + 1}")
        ct = (rec.get("fields") or {}).get("ctype")
        if p.get("crack") and ct in SV.CRACK_CODE:
            code += "-" + SV.CRACK_CODE[ct]
        col = _aci(p.get("color"))
        L, Lt = lay("SV-" + code, col), lay("SV-" + code + "-TXT", col)
        g = SV.geometry(rec, byid)
        Rb = H * 1.1
        if g[0] == "area":
            pl = SV.poly_pts(rec)
            r = g[1]
            msp.add_lwpolyline(pl or [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], close=True, dxfattribs=L)
            fl = rec.get("fields") or {}
            lines = [x for x in (rec.get("name"), fl.get("use"), " ".join(x for x in (fl.get("fin"), f"{fl['fin_t']}mm" if fl.get("fin_t") else "") if x),
                                 fl.get("ceil"), f"{SV.area_m2(rec):.1f} m²", SV.load_text(fl)) if x]
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            for i, t in enumerate(lines):
                text(Lt, (cx, cy + (len(lines) / 2 - i - 0.5) * H * 1.4), H * 0.8, t)
        elif g[0] == "span":
            msp.add_line(g[1], g[2], dxfattribs=L)
            for q in (g[1], g[2]):
                msp.add_circle(q, H * 0.25, dxfattribs=L)
        else:
            q = g[1]
            msp.add_circle(q, H * 0.3, dxfattribs=L)
            msp.add_line((q[0] - H * 0.5, q[1]), (q[0] + H * 0.5, q[1]), dxfattribs=L)
            msp.add_line((q[0], q[1] - H * 0.5), (q[0], q[1] + H * 0.5), dxfattribs=L)
        an, bb = SV.anchor(rec, byid), SV.bubble(rec, byid)
        d = math.hypot(bb[0] - an[0], bb[1] - an[1])
        if d > Rb:
            msp.add_line(an, (bb[0] - (bb[0] - an[0]) / d * Rb, bb[1] - (bb[1] - an[1]) / d * Rb), dxfattribs=L)
            if rec.get("mark") == "arrow":            # 화살표 끝 (휴대폰에서 고른 지시선 모양)
                ux, uy = (bb[0] - an[0]) / d, (bb[1] - an[1]) / d
                al, aw = H * 0.9, H * 0.35
                b0 = (an[0] + ux * al, an[1] + uy * al)
                msp.add_solid([an, (b0[0] - uy * aw, b0[1] + ux * aw), (b0[0] + uy * aw, b0[1] - ux * aw)], dxfattribs=L)
        msp.add_circle(bb, Rb, dxfattribs=L)
        lab = str(rec.get("label") or rec.get("no", ""))
        text(L, bb, H * (0.65 if len(lab) > 2 else 0.85), lab)
        sm = SV.summary(rec, P).replace("미배치", "")
        if sm:
            text(Lt, (bb[0] + Rb * 1.3, bb[1]), H * 0.6, sm, align=TA.MIDDLE_LEFT)
        if rec.get("name") and g[0] != "area":
            text(Lt, (bb[0] + Rb * 1.3, bb[1] + H * 0.9), H * 0.6, rec["name"], align=TA.MIDDLE_LEFT)
    # ---- 스케치
    Ls = lay("SK-SIGN", 8)

    def draw_sketches(sks, H=H):
        sks = [sk for sk in sks if not sk.get("deleted")]          # 지운 스케치 · PC 부재/축으로 등록한 스케치는 빼고
        for sk in sks:
            p = sk.get("pts") or []
            if len(p) < 2:
                continue
            kind = sk.get("kind")
            cn = _cname(sk.get("color"))
            col = COLOR_ACI.get(cn) or _aci(sk.get("color"))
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
            elif kind == "dim":
                msp.add_line(P0, P1, dxfattribs=L)
                ux, uy, k = (P1[0] - P0[0]) / Lx, (P1[1] - P0[1]) / Lx, H * 0.4
                for v in (P0, P1):
                    msp.add_line((v[0] - (ux + nx) * k, v[1] - (uy + ny) * k), (v[0] + (ux + nx) * k, v[1] + (uy + ny) * k), dxfattribs=L)
                    msp.add_line((v[0] + nx * k * 1.5, v[1] + ny * k * 1.5), (v[0] - nx * k * 1.5, v[1] - ny * k * 1.5), dxfattribs=L)
                sg = 1 if _up(ang) == ang else -1
                text(L, (mid[0] + nx * H * 0.7 * sg, mid[1] + ny * H * 0.7 * sg), H * 0.8, f"{float(sk.get('val') or Lx):,.0f}", _up(ang))
                if sk.get("dev"):                          # (v2.76) 전개도 이름 'A' = 치수 글자 위 네모
                    c = (mid[0] + nx * H * 2.3 * sg, mid[1] + ny * H * 2.3 * sg)
                    w2, h2 = max(H * 1.4, len(str(sk["dev"])) * H * 0.9 + H * 0.6) / 2, H * 0.9
                    text(L, c, H, str(sk["dev"]))
                    msp.add_lwpolyline([(c[0] - w2, c[1] - h2), (c[0] + w2, c[1] - h2), (c[0] + w2, c[1] + h2), (c[0] - w2, c[1] + h2)], close=True, dxfattribs=L)
            elif kind == "text" and sk.get("dev") and any(d.get("kind") == "dim" and d.get("dev") == sk.get("dev") for d in sks):
                pass                                       # 예전(v2.75) 'A' 글자 — 치수가 대신 그림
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
        cx, cy, colw = x1 + gap * 2, y1, 0.0
        Lt = lay("DEV-TITLE", 7)
        for dv, dsks, dname in devs:
            pts = [v for sk in dsks for v in (sk.get("pts") or [])]
            bx, by = (dv.get("base") or [3000, 3000])[:2]
            X, Y = float(dv.get("X") or 0), float(dv.get("Y") or 0)
            xs = [pts[i] for i in range(0, len(pts) - 1, 2)] + [bx - 2000, bx + X + 2000]
            ys = [pts[i] for i in range(1, len(pts), 2)] + [by - 2000, by + Y + 2000]
            fx0, fx1, fy0, fy1 = min(xs), max(xs), min(ys), max(ys)
            fw, fh = fx1 - fx0, fy1 - fy0 + H * 2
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
            ttl = f"{dv.get('label', '')} 전개도" + (f"  ({X:,.0f} × {Y:,.0f})" if X and Y else "")
            text(Lt, (cx + fw / 2, cy - (fy1 - fy0) - Hd * 2.2), Hd * 1.6, ttl)
            cy -= fh + gap
            colw = max(colw, fw)
    doc.saveas(path)
    return len(doc.layers)
