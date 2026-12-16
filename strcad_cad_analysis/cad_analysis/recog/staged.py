"""단계 인식 (구조도면 분석)

1단계  수직재 : 기둥 · 벽 · 조적벽을 먼저 찾는다.  (수평재로 잡힌 것은 회색 후보로 같이 보여 줌)
         영역 재인식 — 드래그한 영역 안의 선만으로 기둥/벽/조적을 다시 찾는다 (종류 여러 개 선택 가능).
2단계  수평재 : 확정한 수직재를 지점으로 거더 · 보를 다시 찾고, 보·벽으로 둘러싸인 칸을 슬래브로 만든다.
3단계  최종   : 수직재 + 수평재 → 절점(노드) 공유 · 중심선, WallGirder 정리, 이름 추정.

인식 스타일 (원본 종류별):
  dxf : 레이어·벡터 좌표가 정확 → 좁은 허용오차
  pdf : CAD에서 내보낸 PDF 벡터 선(색/굵기 = 레이어) → 중간 허용오차
  jpg : 사진·스캔 그림을 선으로 바꾼 것 → 넓은 허용오차
"""
from __future__ import annotations

import copy
import math
import re
from collections import defaultdict

from cad_analysis.recog.analyzer import analyze, read_labels, match_names, _infer_linear, _infer_columns, MEMBER_KINDS
from cad_analysis.recog.classifier import parse_label, MASONRY_KEYS
from cad_analysis.recog.geometry import Params, DEG, extract_columns, pair_edges, pair_arcs, group_pieces, _supports_for, split_group, _drop_inside_columns, _find_rects, classify_auto_groups, point_in_poly, _poly_area_centroid, dist_point_seg, split_beam_pieces
from cad_analysis.common.model import Member, AnalysisResult, VERT_KINDS, HORZ_KINDS, KIND_KO, SRC_DEFAULT, role_parts
from cad_analysis.recog.region import crop
from cad_analysis.recog.topology import build_topology, split_all, cols_on_walls, straighten_runs
from cad_analysis.recog.axes import read_axes, snap_members, dedupe_linear
from cad_analysis.recog.postprocess import remove_wall_girders

STYLES = {
    "dxf": {"label": "DXF (벡터·레이어)", "params": {}},
    "pdf": {"label": "PDF (벡터 선·색상)",
            "params": {"ang_tol": 1.5 * DEG, "group_ang_tol": 1.0 * DEG, "group_off_tol": 50.0, "group_w_tol": 40.0,
                       "small_gap": 120.0, "support_tol": 100.0, "col_snap": 15.0, "min_overlap": 80.0}},
    "jpg": {"label": "사진·스캔 (래스터)",
            "params": {"ang_tol": 2.5 * DEG, "group_ang_tol": 1.5 * DEG, "group_off_tol": 120.0, "group_w_tol": 90.0,
                       "small_gap": 300.0, "support_tol": 200.0, "col_snap": 60.0, "min_overlap": 150.0,
                       "min_span": 300.0}},
}
STYLE_KO = {k: v["label"] for k, v in STYLES.items()}
TEXT_ROLES = ("member_text",)
SKIP_ROLES = ("grid", "ignore")


def params_for(style: str) -> Params:
    p = Params()
    for k, v in STYLES.get(style, STYLES["dxf"])["params"].items():
        setattr(p, k, v)
    return p


def style_of_path(path: str) -> str:
    e = (path or "").lower().rsplit(".", 1)[-1]
    if e in ("dxf", "dwg"):
        return "dxf"
    if e == "pdf":
        return "pdf"
    return "jpg"


# ============================================================================
#  helpers
# ============================================================================
def mid(m: Member):
    if m.kind == "column":
        return m.center
    return ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)


def outline(m: Member):
    """부재 외곽 (도면 좌표 다각형) — 기둥은 단면, 선부재는 폭만큼 띠."""
    if m.kind == "column":
        return list(m.polygon) if m.polygon else _rect(m.center, m.b, m.h, m.angle)
    if m.curved and m.arc:
        a = m.arc
        n = 16
        ro, ri = a["r"] + m.width / 2, a["r"] - m.width / 2
        out = [(a["cx"] + ro * math.cos(a["a0"] + (a["a1"] - a["a0"]) * i / n),
                a["cy"] + ro * math.sin(a["a0"] + (a["a1"] - a["a0"]) * i / n)) for i in range(n + 1)]
        out += [(a["cx"] + ri * math.cos(a["a1"] - (a["a1"] - a["a0"]) * i / n),
                 a["cy"] + ri * math.sin(a["a1"] - (a["a1"] - a["a0"]) * i / n)) for i in range(n + 1)]
        return out
    (x1, y1), (x2, y2) = m.p1, m.p2
    L = math.hypot(x2 - x1, y2 - y1) or 1.0
    nx, ny = -(y2 - y1) / L * m.width / 2, (x2 - x1) / L * m.width / 2
    return [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]


def _rect(c, b, h, ang_deg):
    cx, cy = c
    r = math.radians(ang_deg)
    ux, uy, vx, vy = math.cos(r), math.sin(r), -math.sin(r), math.cos(r)
    return [(cx + ux * b / 2 * i + vx * h / 2 * j, cy + uy * b / 2 * i + vy * h / 2 * j)
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def support_dict(m: Member):
    """수직재 → geometry 지점 형식(기둥 dict). 벽도 띠 사각형 기둥처럼 지점이 된다."""
    if m.kind == "column":
        return dict(center=m.center, b=max(m.b, m.h), h=min(m.b, m.h), angle=m.angle, shape=m.shape or "rect",
                    polygon=list(m.polygon) or _rect(m.center, m.b, m.h, m.angle), diameter=m.diameter,
                    layer=m.layer)
    poly = outline(m)
    return dict(center=mid(m), b=max(m.length_cc, m.width), h=min(m.length_cc, m.width), angle=m.angle,
                shape="rect", polygon=poly, diameter=0.0, layer=m.layer)


def convert(m: Member, new_kind: str) -> Member:
    """단계 화면에서 종류 바꾸기 (절점 없음). 기둥 ↔ 선부재는 형상도 바꾼다."""
    if new_kind == m.kind:
        return m
    note = f"{KIND_KO.get(m.kind, m.kind)}→{KIND_KO.get(new_kind, new_kind)} (단계 확인에서 변경)"
    if m.kind != "column" and new_kind != "column":
        m.kind = new_kind
        m.notes.append(note)
        m.user = True
        m.auto = False
        return m
    if m.kind == "column":        # 기둥 → 선부재 : 긴 변 방향 중심선, 폭 = 짧은 변
        cx, cy = m.center
        b, h = max(m.b, m.h), min(m.b, m.h)
        r = math.radians(m.angle)
        ux, uy = math.cos(r), math.sin(r)
        p1, p2 = (cx - ux * b / 2, cy - uy * b / 2), (cx + ux * b / 2, cy + uy * b / 2)
        nm = Member(m.id, new_kind, name="", layer=m.layer, p1=p1, p2=p2, c1=p1, c2=p2, length_cc=b,
                    length_clear=b, width=round(h, 1), angle=m.angle % 180, notes=m.notes + [note], user=True)
        return nm
    # 선부재 → 기둥 : 중점에 L × 폭 사각형
    cx, cy = mid(m)
    L = m.length_cc or math.dist(m.p1, m.p2)
    b, h = max(L, m.width), min(L, m.width)
    ang = m.angle if L >= m.width else m.angle + 90
    return Member(m.id, "column", name="", layer=m.layer, center=(cx, cy), b=b, h=h, angle=ang % 180,
                  shape="rect", polygon=_rect((cx, cy), b, h, ang), notes=m.notes + [note], user=True)


def in_area(m: Member, area):
    x, y = mid(m)
    return area[0] <= x <= area[2] and area[1] <= y <= area[3]


def _is_masonry_layer(name: str, roles) -> bool:
    u = (name or "").upper()
    return "masonry" in role_parts(roles.get(name)) or any(k in u for k in MASONRY_KEYS)


# ============================================================================
#  1단계 — 수직재
# ============================================================================
def straighten(members, tol_deg=0.6):
    """가로·세로에서 0.6° 안쪽으로 살짝 기운 선부재 → 똑바로 (선 쌍 조각 평균으로 생긴 미세한 기울기)."""
    n = 0
    for m in members:
        if m.kind == "column" or m.curved or m.p1 is None or m.p2 is None:
            continue
        a = m.angle % 90.0
        d = min(a, 90.0 - a)
        if d < 1e-3 or d > tol_deg:
            continue
        horiz = abs(math.cos(math.radians(m.angle))) > 0.7
        k = 1 if horiz else 0                  # 맞출 좌표 (가로 = y, 세로 = x)
        v = (m.p1[k] + m.p2[k]) / 2
        fix = lambda q: None if q is None else ((q[0], v) if horiz else (v, q[1]))
        m.p1, m.p2, m.c1, m.c2 = fix(m.p1), fix(m.p2), fix(m.c1), fix(m.c2)
        m.angle = 0.0 if horiz else 90.0
        n += 1
    return n


def tidy(members, axes, snap=True, log=print):
    """축선에 맞춤 + 겹친 부재 합침 (단계마다, 최종에서 한 번 더)."""
    straighten(members)
    if snap:
        snap_members(members, axes, log=log)
    dedupe_linear(members, log=log)
    return members


def size_filter(members, min_wall=400.0, min_col=300.0, log=print):
    """벽(조적 포함) 길이 min_wall mm 이하, 기둥 작은 변 min_col mm 미만은 인식에서 뺌 (옵션으로 조정)."""
    out, nw, nc = [], 0, 0
    for m in members:
        if m.kind in ("wall", "masonry") and min_wall and (m.length_cc or 0) <= min_wall:
            nw += 1
            continue
        if m.kind == "column" and min_col:
            sz = m.diameter if (m.shape == "round" and m.diameter) else min(m.b, m.h)
            if sz < min_col:
                nc += 1
                continue
        out.append(m)
    if nw or nc:
        log(f"크기 기준으로 뺌: 벽 {nw}개 (길이 ≤ {min_wall:.0f}mm), 기둥 {nc}개 (< {min_col:.0f}mm)")
    members[:] = out
    return members


def _walls_on_beams(members, log=print):
    """형상으로만 벽이라 본 것(자동 레이어)이 보 레이어의 보와 같은 선에 겹치면 → 그 보의 선으로 봄 (벽 아님)."""
    beams = [m for m in members if m.kind in HORZ_KINDS and not m.auto and not m.curved]
    n = 0
    for w in members:
        if w.kind not in ("wall", "masonry") or not w.auto or w.curved:
            continue
        ang = math.radians(w.angle)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        ow = nx * w.p1[0] + ny * w.p1[1]
        tw = sorted((ux * w.p1[0] + uy * w.p1[1], ux * w.p2[0] + uy * w.p2[1]))
        cover = 0.0
        for b in beams:
            if abs(math.sin(math.radians(b.angle - w.angle))) > math.sin(3 * DEG):
                continue
            bx, by = mid(b)
            if abs(nx * bx + ny * by - ow) > 40 or abs(w.width - b.width) > 60:
                continue                       # 보 외곽과 같은 띠일 때만 (보 밑 벽·보 밖으로 나온 벽은 벽으로 남김)
            tb = sorted((ux * b.p1[0] + uy * b.p1[1], ux * b.p2[0] + uy * b.p2[1]))
            cover += max(0.0, min(tw[1], tb[1]) - max(tw[0], tb[0]))
        if cover >= 0.5 * (tw[1] - tw[0]):
            w.kind = "girder" if w.width >= 400 else "beam"
            w.notes.append("보 레이어의 보와 같은 선 → 벽 아님 (보로 봄)")
            n += 1
    if n:
        log(f"보 레이어 보와 겹친 '형상 벽' {n}개 → 보로 봄")
    return n


def walls_to_columns(members, log=print):
    """기둥에 붙은 벽 = 기둥 중심선에 그림 (보에서 벗어나 그려진 벽이라도 기둥 중심으로)."""
    cols = [m for m in members if m.kind == "column"]
    n = 0
    for w in members:
        if w.kind not in ("wall", "masonry") or w.curved or w.p1 is None:
            continue
        ang = math.radians(w.angle)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        ow = nx * w.p1[0] + ny * w.p1[1]
        shifts = []
        for e in (w.p1, w.p2):
            best = None
            for c in cols:
                half = max(c.b, c.h) / 2
                if math.dist(e, c.center) > half + 150:
                    continue
                d = nx * c.center[0] + ny * c.center[1] - ow       # 벽 선과 기둥 중심 사이 (옆 방향)
                if abs(d) <= min(c.b, c.h) / 2 + 50 and (best is None or abs(d) < abs(best)):
                    best = d
            if best is not None:
                shifts.append(best)
        if not shifts:
            continue
        d = sum(shifts) / len(shifts)
        if abs(d) < 5:
            continue
        mv = lambda q: (q[0] + nx * d, q[1] + ny * d) if q is not None else q
        if not hasattr(w, "_src_poly"):
            w._src_poly = outline(w)          # 원래 그려진 자리 (수평재 인식 때 이 선 쌍은 보로 안 봄)
        w.p1, w.p2, w.c1, w.c2 = mv(w.p1), mv(w.p2), mv(w.c1), mv(w.c2)
        w.notes.append(f"기둥에 붙은 벽 → 기둥 중심선으로 ({abs(d):.0f} 이동)")
        n += 1
    if n:
        log(f"기둥에 붙은 벽 {n}개 → 기둥 중심선에 맞춤")
    return n


def fit_walls_to_beams(walls, horz, log=print):
    """보·거더를 먼저 정한 뒤, 보 중심선 가까이에서 끝나는 벽 끝을 그 보 중심선 위 점으로 옮김
    (벽 끝이 보 선과 살짝 달라 보가 꺾여 그려지던 것)."""
    cols = [m for m in walls if m.kind == "column"]
    hs = [h for h in horz if h.kind in HORZ_KINDS and not h.curved and h.p1 is not None]
    n = 0
    for w in walls:
        if w.kind not in ("wall", "masonry") or w.curved or w.p1 is None:
            continue
        a = math.radians(w.angle)
        wu = (math.cos(a), math.sin(a))
        for k, e in ((1, w.p1), (2, w.p2)):
            if any(math.dist(e, c.center) <= max(c.b, c.h) / 2 + 50 for c in cols):
                continue
            best = None
            for h in hs:
                b = math.radians(h.angle)
                if abs(math.sin(b - a)) < math.sin(20 * DEG):
                    continue
                hu = (math.cos(b), math.sin(b))
                hn = (-hu[1], hu[0])
                den = hn[0] * wu[0] + hn[1] * wu[1]
                t = (hn[0] * (h.p1[0] - e[0]) + hn[1] * (h.p1[1] - e[1])) / den   # 벽 선 따라 e → 보 중심선
                x = (e[0] + wu[0] * t, e[1] + wu[1] * t)
                if abs(t) > max(h.width / 2 + 150, 250):
                    continue
                d, tt = dist_point_seg(x[0], x[1], *h.p1, *h.p2)
                if d > 60 or not (-0.01 <= tt <= 1.01):
                    continue
                if best is None or abs(t) < abs(best[0]):
                    best = (t, x)
            if best and abs(best[0]) > 2:
                if k == 1:
                    w.p1 = best[1]
                else:
                    w.p2 = best[1]
                w.length_cc = math.dist(w.p1, w.p2)
                w.notes.append(f"벽 끝을 보 중심선에 맞춤 ({abs(best[0]):.0f} 이동)")
                n += 1
    if n:
        log(f"보 중심선 가까이 끝나는 벽 끝 {n}곳 → 보 중심선에 맞춤 (보 먼저)")
    return n


def vertical(dd, roles: dict, style="dxf", client=None, infer=True, log=print, snap=True, min_wall=400.0,
             min_col=300.0):
    """→ (res(배경·그리드·축·범위), verts[Member], others[Member 보·거더(어둡게)], items(부재표기))"""
    p = params_for(style)
    items = read_labels(dd, roles, client, log=log)
    res = analyze(dd, roles, client=client, params=p, infer_names=infer, build_nodes=False, wall_girder=False,
                  log=log, items=items)
    res.axes = read_axes(dd, roles, log=log)
    _walls_on_beams(res.members, log)
    verts = tidy(size_filter([m for m in res.members if m.kind in VERT_KINDS], min_wall, min_col, log),
                 res.axes, snap, log)
    if walls_to_columns(verts, log):
        dedupe_linear(verts, log=log)
    others = tidy([m for m in res.members if m.kind not in VERT_KINDS], res.axes, snap, log)
    res.members = []
    n = {k: sum(1 for m in verts if m.kind == k) for k in VERT_KINDS}
    log(f"[1단계 수직재] 기둥 {n['column']} · 벽 {n['wall']} · 조적 {n['masonry']}  (회색 = 수평재 후보 {len(others)}개)")
    return res, verts, others, items


def _area_geometry(dd, roles, area, all_layers=False):
    """영역 안 형상 선. 기본은 무시·그리드·글자 레이어를 빼고, 아무것도 없으면 무시 레이어까지 포함."""
    sub = crop(dd, area)
    for use_all in ((True,) if all_layers else (False, True)):
        g = {"segs": [], "lines": [], "polys": [], "circles": [], "arcs": []}
        for name, ld in sub.layers.items():
            parts = role_parts(roles.get(name, "ignore"))
            if all(r == "grid" or r.endswith("_name") or r in TEXT_ROLES for r in parts):
                continue
            if parts == ["ignore"] and not use_all:
                continue
            g["segs"] += ld.segments
            g["lines"] += ld.line_segments
            g["polys"] += [(pts, name) for pts in ld.polygons] + [(pts, name) for pts in ld.hatches]
            g["circles"] += [(cx, cy, r, name) for cx, cy, r in ld.circles]
            g["arcs"] += ld.arcs
        if g["segs"] or g["polys"]:
            return g
    return g


def rerecognize(dd, roles: dict, area, kinds, style="dxf", all_layers=False, log=print, start_id=1,
                horizontal_ctx=None, min_wall=400.0, min_col=300.0):
    """영역 안의 선만으로 kinds(기둥/벽/조적 또는 거더/보) 를 다시 찾는다 → [Member]."""
    p = params_for(style)
    g = _area_geometry(dd, roles, area, all_layers)
    if not g["segs"] and not g["polys"]:
        log("영역 안에 선이 없습니다.")
        return []
    out = []
    nid = start_id
    cols = []
    if "column" in kinds:
        cand = extract_columns(g["polys"], g["lines"] or g["segs"], g["circles"], p)
        lay = g["segs"][0].layer if g["segs"] else ""
        cand += extract_columns([(r, lay) for r in _find_rects(g["segs"], p)], [], [], p)
        for c in cand:
            if c["shape"] != "round" and not (150 <= c["h"] and c["b"] <= 2500 and c["b"] / max(c["h"], 1) <= 4.0):
                continue
            if any(math.dist(c["center"], o["center"]) < 60 for o in cols):
                continue
            cols.append(c)
        for c in cols:
            m = Member(nid, "column", layer=c["layer"], center=c["center"], b=c["b"], h=c["h"], angle=c["angle"],
                       shape=c["shape"], polygon=c["polygon"], diameter=c["diameter"], user=True,
                       notes=["영역 재인식 (기둥)"])
            out.append(m); nid += 1
    want_w = [k for k in ("wall", "masonry") if k in kinds]
    if want_w:
        wmin = 50.0 if "masonry" in want_w else 80.0
        wmax = 600.0 if want_w == ["masonry"] else 1500.0
        pcs = _drop_inside_columns(pair_edges(g["segs"], wmin, wmax, p), cols)
        groups = group_pieces(pcs, "wall", p)
        strips = [(x, 1) for x in groups]
        for gr in groups:
            if len(want_w) == 2:
                k = "masonry" if (_is_masonry_layer(gr.layer, roles) or gr.width < 200) else "wall"
            else:
                k = want_w[0]
            sup = _supports_for(gr, cols, strips, ext=max(1500.0, gr.width * 3))
            for (c0, c1, l0, l1) in split_group(gr, sup, split_at_supports=False, p=p):
                if l1 - l0 < max(p.min_span, gr.width * 0.9):
                    continue
                if "column" in kinds and l1 - l0 < 2.0 * gr.width and gr.width >= 300:
                    continue
                m = Member(nid, k, layer=gr.layer, width=round(gr.width, 1), p1=gr.pt(c0), p2=gr.pt(c1),
                           c1=gr.pt(l0), c2=gr.pt(l1), length_cc=abs(c1 - c0), length_clear=abs(l1 - l0),
                           angle=gr.ang / DEG, user=True, notes=[f"영역 재인식 ({KIND_KO[k]})"])
                out.append(m); nid += 1
        for a in pair_arcs(g["arcs"], wmin, wmax, p):
            k = want_w[0] if len(want_w) == 1 else ("masonry" if a["width"] < 200 else "wall")
            out.append(_arc_member(nid, k, a, "영역 재인식")); nid += 1
    want_h = [k for k in HORZ_KINDS if k in kinds]
    if want_h:
        verts = (horizontal_ctx or {}).get("verts", [])
        sups = [support_dict(v) for v in verts if v.kind in ("column", "wall")]
        pcs = _drop_inside_columns(pair_edges(g["segs"], 100.0, 2500.0, p), sups)
        groups = group_pieces(pcs, "beam", p)
        hor = (horizontal_ctx or {}).get("horz", [])
        gird_strips = [(x, 1) for x in groups]
        for gr in groups:
            if len(want_h) == 2:
                k = "girder" if gr.width >= 400 else "beam"
            else:
                k = want_h[0]
            sup = _supports_for(gr, sups, gird_strips, ext=max(1500.0, gr.width * 3))
            sup += _supports_from_members(gr, hor)
            sup.sort(key=lambda s: s.a)
            for (c0, c1, l0, l1) in split_group(gr, sup, split_at_supports=True, p=p):
                m = Member(nid, k, layer=gr.layer, width=round(gr.width, 1), p1=gr.pt(c0), p2=gr.pt(c1),
                           c1=gr.pt(l0), c2=gr.pt(l1), length_cc=abs(c1 - c0), length_clear=abs(l1 - l0),
                           angle=gr.ang / DEG, user=True, notes=[f"영역 재인식 ({KIND_KO[k]})"])
                out.append(m); nid += 1
    size_filter(out, min_wall, min_col, log)
    hnew = [m for m in out if m.kind in HORZ_KINDS]
    if hnew and len(want_h) == 2:          # 큰보·작은보 둘 다 고르면 기둥-기둥 규칙으로
        ctx = horizontal_ctx or {}
        kind_by_columns(list(ctx.get("horz", [])) + hnew, ctx.get("verts", []), log=log, only=hnew)
    cnt = defaultdict(int)
    for m in out:
        cnt[m.kind] += 1
    log("영역 재인식: " + (", ".join(f"{KIND_KO[k]} {v}" for k, v in cnt.items()) or "찾은 부재 없음"))
    return out


def _on_wall(m, walls):
    """보가 벽과 같은 선 위(나란하고 중심선이 벽 두께 안)에 있는지."""
    mx, my = mid(m)
    for w in walls:
        if abs(math.sin(math.radians(w.angle - m.angle))) > math.sin(5 * DEG):
            continue
        d, t = dist_point_seg(mx, my, *w.p1, *w.p2)
        if d <= max(w.width, m.width) / 2 + 50 and -0.05 <= t <= 1.05:
            return True
    return False


def _supports_from_members(gr, members):
    """이미 있는 수평재(다른 방향)를 지점으로 (영역 재인식용)."""
    from cad_analysis.recog.geometry import _Support
    out = []
    for h in members:
        if h.kind not in HORZ_KINDS or h.curved:
            continue
        ang = math.radians(h.angle)
        if abs(math.sin(ang - gr.ang)) < math.sin(10 * DEG):
            continue
        ux, uy = math.cos(ang), math.sin(ang)
        hnx, hny = -uy, ux
        hoff = hnx * h.p1[0] + hny * h.p1[1]
        den = hnx * gr.ux + hny * gr.uy
        if abs(den) < 1e-9:
            continue
        t = (hoff - (hnx * gr.nx + hny * gr.ny) * gr.off) / den
        x, y = gr.pt(t)
        d, tt = dist_point_seg(x, y, *h.p1, *h.p2)
        if d > h.width / 2 + 60 or not (-0.02 <= tt <= 1.02):
            continue
        half = h.width / 2 / max(abs(math.sin(ang - gr.ang)), 0.2)
        out.append(_Support(t - half, t + half, t, 1))
    return out


def _arc_member(nid, kind, a, why):
    m = Member(nid, kind, layer=a["layer"], width=round(a["width"], 1), curved=True,
               arc={k: a[k] for k in ("cx", "cy", "r", "a0", "a1")}, user=True)
    r = a["r"]
    m.p1 = m.c1 = (a["cx"] + r * math.cos(a["a0"]), a["cy"] + r * math.sin(a["a0"]))
    m.p2 = m.c2 = (a["cx"] + r * math.cos(a["a1"]), a["cy"] + r * math.sin(a["a1"]))
    m.length_cc = m.length_clear = r * (a["a1"] - a["a0"])
    m.notes.append(f"{why} 곡선 R={r:.0f}")
    return m


# ============================================================================
#  2단계 — 수평재 (수직재 기준)
# ============================================================================
def horizontal(dd, roles: dict, verts, style="dxf", items=(), infer=True, log=print, start_id=1, axes=(), snap=True):
    """확정한 수직재를 지점으로 수평재 인식 → (horz[Member], [])

    1) 보·거더·자동 레이어 선을 한데 모아 평행선 쌍 찾기 (한쪽 선만 보 레이어인 도면도 짝이 됨)
    2) 기둥 + 엇갈리는 벽을 지점으로 스팬 나누기 (나란한 벽 = 벽 위 보 → 같은 선에 함께)
    3) 같은 선에 겹친 거더·보는 하나로 (표기 이름 있는 쪽 우선) — 거더와 보는 같은 선에 있을 수 없음
    4) 종류: 기둥에서 기둥까지 이어지는 선 = 거더, 기둥에 이어지지 않은 부재 = 보
    5) 부재명 붙이기 (G 표기는 거더에서, B 표기는 보에서 먼저 찾음)"""
    p = params_for(style)
    col_sups = [support_dict(v) for v in verts if v.kind == "column"]
    walls = [v for v in verts if v.kind == "wall" and not v.curved]
    wall_sups = [(support_dict(v), math.radians(v.angle)) for v in walls]
    bsegs, osegs, arcs_pool, beam_layers = [], [], [], set()
    for name, ld in dd.layers.items():
        parts = role_parts(roles.get(name, "ignore"))
        if any(r in ("girder", "beam", "auto") for r in parts):
            arcs_pool += ld.arcs
            if any(r in ("girder", "beam") for r in parts):
                beam_layers.add(name)
                bsegs += ld.segments
            else:
                osegs += ld.segments
    # 보 레이어 선끼리 짝 = 보 / 한쪽만 보 레이어 = 보 (반대쪽 선이 다른 레이어) / 그 밖 = 자동 레이어 보
    # 보 폭 안에 든 다른 선 쌍(보 외곽을 다시 그린 선·보 밑 벽)은 따로 보로 보지 않음
    pure, mixed, other, _idx = split_beam_pieces(bsegs, osegs, beam_layers, p)
    on_beam = _drop_inside_columns(pure + mixed, col_sups)
    wall_src = [s for s, _a in wall_sups] + [dict(support_dict(w), polygon=w._src_poly) for w in walls
                                             if getattr(w, "_src_poly", None)]
    other = _drop_inside_columns(_drop_inside_columns(other, col_sups), wall_src)
    pcs = on_beam + other
    groups = group_pieces(pcs, "beam", p)
    strips = [(g, 1) for g in groups]

    def sups_for(g):
        """기둥 + 이 보와 엇갈리는 벽 (나란한 벽 = 벽 위 보 → 지점 아님)."""
        return col_sups + [s for s, a in wall_sups if abs(math.sin(a - g.ang)) > math.sin(20 * DEG)]

    horz = []
    nid = start_id
    for g in groups:
        sup = _supports_for(g, sups_for(g), strips, ext=max(1500.0, g.width * 3))
        for (c0, c1, l0, l1) in split_group(g, sup, split_at_supports=True, p=p):
            if l1 - l0 < p.min_span:
                continue
            m = Member(nid, "beam", layer=g.layer, width=round(g.width, 1), p1=g.pt(c0), p2=g.pt(c1),
                       c1=g.pt(l0), c2=g.pt(l1), length_cc=abs(c1 - c0), length_clear=abs(l1 - l0),
                       angle=g.ang / DEG)
            if _on_wall(m, walls):
                m.notes.append("벽 위 보 — 벽과 같은 선에 함께 표시")
            m._axis = (g.ux, g.uy, g.nx, g.ny, g.off, c0, c1)
            m._gid = id(g)
            horz.append(m); nid += 1
    for a in pair_arcs(arcs_pool, 150.0, 2000.0, p):
        m = _arc_member(nid, "beam", a, "곡선부재")
        m.user = False
        horz.append(m); nid += 1
    hitems = [it for it in items if it[1] in ("girder", "beam")]
    # 겹친 것 정리 전에 이름을 한 번 붙여 봄 → 겹치면 이름 있는 쪽을 남김
    for m in horz:
        m.auto = False
        m._n0 = len(m.notes)
    if hitems:
        match_names(horz, hitems, log=lambda *_: None)
    tidy(horz, axes, snap, log)
    kind_by_columns(horz, verts, log=log)
    # 종류를 정한 뒤 이름을 다시 붙임 (G 표기는 거더에서, B 표기는 보에서 먼저)
    for m in horz:
        n0 = getattr(m, "_n0", len(m.notes))
        keep_notes = [n for n in m.notes[n0:] if n.startswith(("겹친", "축 "))]
        m.notes = m.notes[:n0] + keep_notes
        m.name, m.labels, m.name_source = "", [], SRC_DEFAULT
        if hasattr(m, "_n0"):
            del m._n0
    if hitems:
        match_names(horz, hitems, log=log)
    n_mis = name_first(horz)
    if infer:
        n = _infer_linear(horz)
        if n:
            log(f"같은 축선의 이웃 스팬에서 이름 추정 {n}개")
    for m in horz:
        for a in ("_axis", "_gid"):
            if hasattr(m, a):
                delattr(m, a)
        if not m.name:
            m.name_source = SRC_DEFAULT
    cnt = {k: sum(1 for m in horz if m.kind == k) for k in HORZ_KINDS}
    log(f"[2단계 수평재] 거더 {cnt['girder']} · 보 {cnt['beam']}  (수직재 {len(verts)}개 기준"
        + (f", 이름으로 종류를 정한 것 {n_mis}개" if n_mis else "") + ")")
    return horz, []


def name_first(horz):
    """거더/보 종류: 표기 이름(G…=거더, B…=보)이 있으면 이름대로, 없으면 형상(기둥-기둥 = 거더) 그대로."""
    n = 0
    for m in horz:
        if not m.name or m.kind not in HORZ_KINDS:
            continue
        info = parse_label(m.name)
        t = info.get("type") if info else None
        if t in HORZ_KINDS and t != m.kind:
            m.notes.append(f"표기 '{m.name}' 이름 우선 → {KIND_KO[t]} (형상으로는 {KIND_KO[m.kind]})")
            m.kind = t
            n += 1
    return n


def kind_by_columns(horz, verts, log=print, only=None):
    """기둥에서 기둥까지 끊김 없이 이어지는 선 위의 부재 = 거더, 나머지 = 보.
    같은 방향·같은 선(폭/2+50mm)의 수평재를 한 줄로 묶고, 그 줄 위 기둥 사이 구간에 들어가는지 봄.
    only = 종류를 바꿀 부재 (영역 재인식 때 새 부재만)."""
    cols = [v for v in verts if v.kind == "column"]
    lin = [m for m in horz if not m.curved and m.p1 is not None]
    chains = []
    for m in sorted(lin, key=lambda m: -m.length_cc):
        mx, my = mid(m)
        for ch in chains:
            if abs(math.sin(math.radians(m.angle - ch["ang"]))) > math.sin(2 * DEG):
                continue
            if abs(ch["nx"] * mx + ch["ny"] * my - ch["off"]) <= max(m.width, ch["w"]) / 2 + 50:
                ch["ms"].append(m)
                break
        else:
            ang = math.radians(m.angle)
            ux, uy = math.cos(ang), math.sin(ang)
            chains.append({"ang": m.angle, "ux": ux, "uy": uy, "nx": -uy, "ny": ux,
                           "off": -uy * mx + ux * my, "w": m.width, "ms": [m]})
    n_g = n_all = 0
    for ch in chains:
        ux, uy, nx, ny, off = ch["ux"], ch["uy"], ch["nx"], ch["ny"], ch["off"]
        iv = sorted(((min(ux * m.p1[0] + uy * m.p1[1], ux * m.p2[0] + uy * m.p2[1]),
                      max(ux * m.p1[0] + uy * m.p1[1], ux * m.p2[0] + uy * m.p2[1]), m) for m in ch["ms"]),
                    key=lambda r: r[0])
        blocks = []                                # 끊김 없이 이어진 구간들
        for t0, t1, _m in iv:
            if blocks and t0 <= blocks[-1][1] + 300:
                blocks[-1][1] = max(blocks[-1][1], t1)
            else:
                blocks.append([t0, t1])
        cts = []
        for c in cols:
            half = max(c.b, c.h) / 2
            if abs(nx * c.center[0] + ny * c.center[1] - off) <= half + 50:
                cts.append((ux * c.center[0] + uy * c.center[1], half))
        for t0, t1, m in iv:
            if only is not None and not any(m is o for o in only):
                continue
            left = [t for t, h in cts if t <= t0 + h + 100]
            right = [t for t, h in cts if t >= t1 - h - 100]
            girder = False
            if left and right:
                a, b = max(left), min(right)
                girder = b > a and any(bl[0] <= a + 600 and bl[1] >= b - 600 for bl in blocks)
            m.kind = "girder" if girder else "beam"
            n_g += girder
            n_all += 1
    log(f"종류 판별: 기둥-기둥 선 위 = 거더 {n_g}개, 나머지 = 보 {n_all - n_g}개")
    return n_g


# ============================================================================
#  슬래브 — 보·벽 중심선으로 둘러싸인 칸
# ============================================================================
SLAB_T_RE = re.compile(r"[Tt]\s*=?\s*(\d{2,3})")


def find_slabs(verts, horz, dd=None, area=None, log=print, min_m2=1.0, max_m2=3000.0):
    """수직재+수평재로 임시 절점망을 만들어 슬래브 칸 찾기 (영역 재인식용)."""
    mem = copy.deepcopy([m for m in verts] + list(horz))
    if not mem:
        return []
    tmp = AnalysisResult(members=mem)
    build_topology(tmp, log=lambda *_: None)
    return slabs_from_result(tmp, dd, area=area, log=log, min_m2=min_m2, max_m2=max_m2)


def slabs_from_result(res, dd=None, area=None, log=print, min_m2=1.0, max_m2=3000.0, keep=None):
    """노드·중심선 생성 후: 기둥·보·벽 중심선으로 둘러싸인 닫힌 칸 → 슬래브 [{id, name, polygon, center, area, t}].
    조적벽은 슬래브를 나누지 않음. keep = 기존 슬래브(이름 이어받기)."""
    nodes = res.nodes
    adj = defaultdict(set)
    for m in res.members:
        if m.kind in ("column", "masonry") or m.n1 is None or m.n2 is None or m.curved:
            continue
        seq = [m.n1] + [i[0] for i in sorted(m.inner, key=lambda i: i[1])] + [m.n2]
        for a, b in zip(seq, seq[1:]):
            if a != b and a in nodes and b in nodes:
                adj[a].add(b); adj[b].add(a)
    order = {}
    for v, nb in adj.items():
        vx, vy = nodes[v].xy
        order[v] = sorted(nb, key=lambda u: math.atan2(nodes[u].y - vy, nodes[u].x - vx))
    seen = set()
    faces = []
    for u in adj:
        for v in adj[u]:
            if (u, v) in seen:
                continue
            face = []
            a, b = u, v
            ok = True
            for _ in range(400):
                seen.add((a, b))
                face.append(a)
                lst = order[b]
                i = lst.index(a)
                c = lst[(i - 1) % len(lst)]
                a, b = b, c
                if (a, b) == (u, v):
                    break
            else:
                ok = False
            if ok and len(face) >= 3:
                faces.append(face)
    labels = []
    if dd is not None:
        for ld in dd.layers.values():
            for t in ld.texts:
                info = parse_label(t.text)
                if info and info["type"] == "slab":
                    tm = SLAB_T_RE.search(t.text)
                    labels.append((t, info["name"], int(tm.group(1)) if tm else None))
    out = []
    for f in faces:
        f = _clean_face(f)
        if len(f) < 3:
            continue
        pts = [nodes[i].xy for i in f]
        ar, cen = _poly_area_centroid(pts)
        if ar <= 0:
            continue
        a_m2 = ar / 1e6
        if not (min_m2 <= a_m2 <= max_m2):
            continue
        per = sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
        if per <= 0 or 4 * math.pi * ar / (per * per) < 0.08:       # 보 사이 가는 틈(조각) 은 슬래브 아님
            continue
        if area and not (area[0] <= cen[0] <= area[2] and area[1] <= cen[1] <= area[3]):
            continue
        if not point_in_poly(cen[0], cen[1], pts):
            cen = _inner_point(pts) or cen
        name, t, src = "", None, "auto"
        hits = [(lb, math.dist((lb[0].x, lb[0].y), cen)) for lb in labels if point_in_poly(lb[0].x, lb[0].y, pts)]
        if hits:
            lb = min(hits, key=lambda h: h[1])[0]
            name, t, src = lb[1], lb[2], "label"
        for old in keep or ():
            if old.get("src") == "user" and point_in_poly(cen[0], cen[1], old["polygon"]):
                name, t, src = old.get("name", ""), old.get("t", t), "user"
                break
        out.append({"id": 0, "name": name, "polygon": [(round(float(x), 1), round(float(y), 1)) for x, y in pts],
                    "center": (round(float(cen[0]), 1), round(float(cen[1]), 1)), "area": round(float(a_m2), 2),
                    "t": t, "src": src})
    for i, s in enumerate(sorted(out, key=lambda s: (-round(s["center"][1] / 1000), s["center"][0])), 1):
        s["id"] = i
    log(f"슬래브 칸 {len(out)}개 (이름 표기 {sum(1 for s in out if s['name'])}개) — 기둥·보·벽 중심선 기준")
    return out


def _clean_face(f):
    """매달린 선(a→b→a)으로 생긴 되돌아가는 꼭짓점 제거."""
    f = list(f)
    changed = True
    while changed and len(f) >= 3:
        changed = False
        n = len(f)
        for i in range(n):
            if f[(i - 1) % n] == f[(i + 1) % n]:
                del f[i]
                del f[i % len(f)]
                changed = True
                break
    out = []
    for v in f:
        if not out or out[-1] != v:
            out.append(v)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _inner_point(pts):
    ys = [p[1] for p in pts]
    y = (min(ys) + max(ys)) / 2
    cuts = []
    n = len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            cuts.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    cuts.sort()
    if len(cuts) >= 2:
        return ((cuts[0] + cuts[1]) / 2, y)
    return None


def slab_at(slabs, x, y):
    best = None
    for s in slabs:
        if point_in_poly(x, y, s["polygon"]) and (best is None or s["area"] < best["area"]):
            best = s
    return best


# ============================================================================
#  3단계 — 최종 절점·중심선
# ============================================================================
def finalize(base: AnalysisResult, verts, horz, slabs=None, wall_girder=False, infer=True, log=print,
             dd=None, snap=True, split=True) -> AnalysisResult:
    """수직재+수평재 → 절점 공유·중심선 → 슬래브(기둥·보·벽 중심선 칸).
    wall_girder=False 가 기본: 벽 위에 그려진 보도 벽과 같은 선에 함께 남김."""
    res = base
    res.members = tidy(copy.deepcopy(list(verts) + list(horz)), getattr(res, "axes", []), snap, log)
    fit_walls_to_beams(res.members, [m for m in res.members if m.kind in HORZ_KINDS], log)
    if infer:
        n = _infer_columns(res.members)
        if n:
            log(f"동일 단면 기둥에서 이름 추정 {n}개")
    order = {k: i for i, k in enumerate(MEMBER_KINDS)}
    res.members.sort(key=lambda m: (order.get(m.kind, 9), -round(mid(m)[1] / 500), round(mid(m)[0] / 500)))
    for i, m in enumerate(res.members, 1):
        m.id = i
    build_topology(res, log=log)
    if wall_girder:
        remove_wall_girders(res, log=log)
    if split:
        cols_on_walls(res, log=log)            # 기둥을 기준으로 벽도 나눔
        split_all(res, log=log)
    straighten_runs(res, log=log)              # 한 줄인데 꺾인 벽·보 → 일자로
    res.slabs = list(slabs or [])          # 슬래브는 후처리 › ▦ 슬래브 인식에서 따로
    cnt = defaultdict(int)
    for m in res.members:
        cnt[m.kind] += 1
    log("[3단계 최종] 절점 {} · ".format(len(res.nodes)) + ", ".join(f"{KIND_KO[k]} {cnt.get(k, 0)}" for k in MEMBER_KINDS)
        + f", 슬래브 {len(res.slabs)}")
    return res
