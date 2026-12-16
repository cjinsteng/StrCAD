"""Analysis pipeline: drawing + layer roles → members with names."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from cad_analysis.recog.classifier import classify_labels
from cad_analysis.recog.dxf_loader import DrawingData
from cad_analysis.recog.geometry import Params, extract_members, extract_columns, auto_columns, dist_point_seg, point_in_poly, split_wall_like, columns_in_wall_network, pair_edges, _edges
from cad_analysis.recog.topology import build_topology
from cad_analysis.recog.postprocess import remove_wall_girders
from cad_analysis.common.model import KIND_KO, AnalysisResult, Member, TextItem, SRC_LABEL, SRC_INFERRED, SRC_DEFAULT, role_parts

MEMBER_KINDS = ("column", "girder", "beam", "wall", "masonry")


def _ang_diff_deg(a, b):
    d = abs(a - b) % 180
    return min(d, 180 - d)


def _collect_role(role, name, ld, geo, auto, res):
    if role == "column":
        geo["column"]["polygons"] += [(pts, name) for pts in ld.polygons]
        geo["column"]["lines"] += ld.line_segments
        geo["column"]["circles"] += [(cx, cy, r, name) for cx, cy, r in ld.circles]
    elif role in ("girder", "beam", "wall", "masonry"):
        geo[role]["segments"] += ld.segments
        geo[role]["arcs"] += ld.arcs
    elif role == "grid":
        res.grid += ld.segments
    elif role == "auto":
        auto["segments"] += ld.segments
        auto["arcs"] += ld.arcs
        auto["polygons"] += [(pts, name) for pts in ld.polygons]
        auto["lines"] += ld.line_segments
        auto["circles"] += [(cx, cy, r, name) for cx, cy, r in ld.circles]


def analyze(dd: DrawingData, roles: dict, client=None, params: Params | None = None,
            infer_names: bool = True, build_nodes: bool = True,
            wall_girder: bool = True, log=print, items=None) -> AnalysisResult:
    """roles: {layer: role}"""
    params = params or Params()
    res = AnalysisResult(layer_roles=dict(roles), source_file=dd.path)
    L = log

    # ---- 1. collect geometry per role ------------------------------------
    geo = {"column": {"polygons": [], "lines": [], "circles": []},
           "girder": {"segments": [], "arcs": []},
           "beam": {"segments": [], "arcs": []},
           "wall": {"segments": [], "arcs": []},
           "masonry": {"segments": [], "arcs": []}}
    auto = {"segments": [], "arcs": [], "polygons": [], "lines": [], "circles": []}
    xs, ys = [], []
    col_cands = []          # closed outlines on wall/girder/beam layers (possible columns)
    for name, ld in dd.layers.items():
        parts = role_parts(roles.get(name, "ignore"))
        if any(r in ("wall", "girder", "beam", "masonry") for r in parts) and "column" not in parts:
            col_cands += [(pts, name) for pts in ld.polygons]
        if any(r in MEMBER_KINDS or r == "auto" for r in parts):
            res.background += ld.segments
            for s in ld.segments:
                xs += [s.x1, s.x2]; ys += [s.y1, s.y2]
        for role in parts:
            _collect_role(role, name, ld, geo, auto, res)
    if xs:
        res.extents = (min(xs), min(ys), max(xs), max(ys))
    else:
        res.extents = dd.extents
    L(f"형상 수집: 기둥선 {len(geo['column']['lines'])}, 거더선 {len(geo['girder']['segments'])}, "
      f"보선 {len(geo['beam']['segments'])}, 벽선 {len(geo['wall']['segments'])}")

    # ---- 1b. labels (read first: column marks help find columns) ----------------------------------------------------------
    if items is None:
        items = read_labels(dd, roles, client, log=L)
    res.texts = [it[0] for it in items]

    # ---- 2. columns on column layers; promote marked outlines on other layers
    rejected = []
    cols = extract_columns(geo["column"]["polygons"], geo["column"]["lines"], geo["column"]["circles"], params,
                           rejected=rejected)
    # shape first: wall-shaped outlines on a column layer are walls (thickness), compact ones columns (size)
    col_marks = [(t.x, t.y) for t, kind, *_ in items if kind == "column"]
    cols, wsegs, nconv = split_wall_like(cols, params, col_marks)
    # 기둥 선이 긴 보·벽 선과 이어져 그려져 닫힌 고리가 안 되는 기둥 → 선으로 둘러싸인 사각형도 기둥 (v2.36)
    if geo["column"]["lines"]:
        extra = auto_columns({"polygons": [], "lines": geo["column"]["lines"], "circles": []}, cols, params)
        for c in extra:
            c["auto"] = False
            c["note"] = "기둥 레이어 선으로 둘러싸인 사각형"
        if extra:
            cols += extra
            L(f"기둥 레이어 선으로 둘러싸인 사각형 기둥 {len(extra)}개 추가")
    loose = [sg for sg in rejected if sg.length >= 300]
    if nconv or loose:
        geo["wall"]["segments"] += wsegs + loose
        L(f"기둥 레이어의 벽 형상 {nconv}개(길쭉·꺾임) + 단독 선 {len(loose)}개 → 벽으로 판단 (형상 우선)")
    promoted = []
    if col_cands:
        cand_cols = extract_columns(col_cands, [], [], params)
        cand_cols = [c for c in cand_cols if c["b"] <= 2000 and c["h"] >= 250 and c["b"] / c["h"] <= 3.0]
        for t, kind, name, w, d in items:
            if kind != "column":
                continue
            if any(math.hypot(t.x - c["center"][0], t.y - c["center"][1]) <= max(1500.0, c["b"] * 1.5 + 4 * t.height)
                   for c in cols):
                continue
            best = None
            for c in cand_cols:
                dist = math.hypot(t.x - c["center"][0], t.y - c["center"][1])
                if dist <= max(1500.0, c["b"] * 1.5 + 4 * t.height) and (best is None or dist < best[0]):
                    best = (dist, c)
            if best:
                c = best[1]
                cand_cols.remove(c)
                c["note"] = f"'{c['layer']}' 레이어에 그려진 기둥 (인접 기둥표기로 판정)"
                promoted.append(c)
        if promoted:
            L(f"타 레이어에 그려진 기둥 {len(promoted)}개 발견 (기둥 표기 근거)")
    # columns drawn into the wall line network without a mark (shape: clearly thicker than the walls)
    wl = [sg for name, ld in dd.layers.items() if "wall" in role_parts(roles.get(name)) for sg in ld.line_segments]
    wl += [sg for name, ld in dd.layers.items() if "wall" in role_parts(roles.get(name)) for q in ld.polygons
           for sg in _edges(q, name)]
    if wl:
        ws = sorted(pc.width for pc in pair_edges(wl, 80.0, 800.0, params))
        wt = ws[len(ws) // 2] if ws else 200.0
        net = columns_in_wall_network(wl, params, wt, cols + promoted)
        if net:
            promoted += net
            L(f"벽선 사이에 그려진 기둥 {len(net)}개 (벽 두께 {wt:.0f}보다 두꺼운 사각형)")
    geo["column"]["precomputed"] = cols + promoted
    geo["pure_wall"] = {n for n in dd.layers if role_parts(roles.get(n, "ignore")) in (["wall"], ["masonry"])}
    if auto["segments"] or auto["polygons"] or auto["circles"]:
        auto["marks"] = col_marks
        geo["auto"] = auto

    # ---- 3. geometry → members -------------------------------------------
    members = extract_members(geo, params, log=L)
    if promoted:
        def inside(m):
            if m.kind == "column" or m.curved:
                return False
            mx, my = (m.c1[0] + m.c2[0]) / 2, (m.c1[1] + m.c2[1]) / 2
            return any(point_in_poly(mx, my, c["polygon"]) for c in promoted)
        drop = [m for m in members if inside(m)]
        for m in drop:
            members.remove(m)
        if drop:
            L(f"기둥 내부의 허위 선부재 {len(drop)}개 제거")
    # short, thick "walls" made of column-layer lines are open column outlines
    col_layers = {n for n, r in roles.items() if r == "column"}
    nfix = 0
    cols_now = [m for m in members if m.kind == "column"]
    drop = []
    for m in members:
        if m.kind != "wall" or m.curved:
            continue
        on_col = m.layer in col_layers and m.width >= 300 and m.length_cc <= 2.5 * m.width
        stubby = m.width >= 400 and m.length_cc <= 2.0 * m.width       # 600-thick, 700-long: not a wall
        if not (on_col or stubby):
            continue
        cx0, cy0 = (m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2
        if any(math.hypot(cx0 - c.center[0], cy0 - c.center[1]) <= max(300.0, c.b / 2) or
               (c.polygon and point_in_poly(cx0, cy0, c.polygon)) for c in cols_now):
            drop.append(m)
            continue
        if True:
            cx, cy = (m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2
            b, h = max(m.length_cc, m.width), min(m.length_cc, m.width)
            ang = m.angle if m.length_cc >= m.width else m.angle + 90
            r = math.radians(ang)
            ux, uy, vx, vy = math.cos(r), math.sin(r), -math.sin(r), math.cos(r)
            m.kind, m.center, m.b, m.h, m.angle, m.shape = "column", (cx, cy), b, h, ang % 180, "rect"
            m.polygon = [(cx + ux * b / 2 * i + vx * h / 2 * j, cy + uy * b / 2 * i + vy * h / 2 * j)
                         for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            m.width = 0.0
            m.notes = ["짧고 두꺼운 벽 조각(폭 {:.0f} · 길이 {:.0f}) → 기둥 형상".format(h, b) if not on_col
                       else "기둥 레이어의 열린 외곽선(평행 두 선) → 기둥"]
            m.auto = True
            nfix += 1
    for m in drop:
        members.remove(m)
    if nfix or drop:
        L(f"짧고 두꺼운 벽 조각 → 기둥 {nfix}개, 기존 기둥과 겹쳐 제거 {len(drop)}개")
    res.members = members

    # ---- 4. match labels to members ------------------------------------------
    match_names(members, items, log=L)

    # ---- 5. inference ---------------------------------------------------------
    if infer_names:
        n_inf = _infer_linear(members) + _infer_columns(members)
        L(f"인접/동일규격 부재로부터 이름 추정: {n_inf}개")

    # cleanup helper attrs
    for m in members:
        for a in ("_axis", "_gid"):
            if hasattr(m, a):
                delattr(m, a)
        if not m.name:
            m.name_source = SRC_DEFAULT
    # stable numbering: sort by kind then position
    order = {k: i for i, k in enumerate(MEMBER_KINDS)}
    members.sort(key=lambda m: (order[m.kind], -round(_ref_pt(m)[1] / 500), round(_ref_pt(m)[0] / 500)))
    for i, m in enumerate(members, 1):
        m.id = i
    if build_nodes:
        build_topology(res, log=L)
        if wall_girder:
            remove_wall_girders(res, log=L)
    cnt = Counter(m.kind for m in res.members)
    L("완료: " + ", ".join(f"{k} {cnt.get(k, 0)}" for k in MEMBER_KINDS))
    return res


def read_labels(dd: DrawingData, roles: dict, client=None, log=print):
    """부재명 텍스트 → [(TextItem, kind, name, w, d)] (이름 레이어 / 혼합 레이어)."""
    texts: list[TextItem] = []
    text_role = {}
    for name, ld in dd.layers.items():
        role = roles.get(name, "ignore")
        if role.endswith("_name") or role == "member_text":
            texts += ld.texts
            text_role[name] = role
    uniq = list(dict.fromkeys(t.text for t in texts))
    log(f"부재명 텍스트 {len(texts)}개 ({len(uniq)}종) 해석 중…")
    lab = classify_labels(uniq, client, log=log)
    items = []
    for t in texts:
        role = text_role[t.layer]
        info = lab.get(t.text)
        if role == "member_text":
            if not info or info["type"] not in MEMBER_KINDS:
                continue
            kind = info["type"]
        else:
            kind = role[:-5]
        if info:
            name, w, d = info["name"], info.get("width"), info.get("depth")
        else:
            st = t.text.strip()
            if len(st) > 12:
                continue
            name, w, d = st, None, None
        items.append((t, kind, name, w, d))
    return items


def match_names(members, items, log=print, kinds=None):
    """표기 텍스트를 가장 가까운 부재에 붙임 (kinds 를 주면 그 종류 부재만)."""
    by_kind = defaultdict(list)
    for m in members:
        by_kind[m.kind].append(m)
    assigned = defaultdict(list)    # member id -> [(name, w, d, dist)]
    unmatched = 0
    for t, kind, name, w, d in items:
        if kinds and kind not in kinds:
            continue
        best = _match(t, kind, by_kind)
        cross = False
        if kind in ("girder", "beam") and (best is None or (best[0].auto and best[0].kind != kind)):
            # 형상으로만 정한 다른 종류(벽 등)보다 그려진 보·거더를 먼저 (거더 표기 ↔ 보 레이어 보)
            other = "beam" if kind == "girder" else "girder"
            alt = _match(t, other, {other: [x for x in by_kind.get(other, []) if not x.auto]})
            if alt is not None:
                best, cross = alt, True
        if best is None and kind == "wall":
            best = _match(t, "masonry", by_kind)
        if best is None:
            unmatched += 1
            continue
        m, dist = best
        if cross:
            m.notes.append(f"'{t.text}' 표기가 {'보' if kind == 'beam' else '거더'} 이름 레이어에 있으나 "
                           f"형상은 {'거더' if kind == 'beam' else '보'} 레이어")
        assigned[id(m)].append((name, w, d, dist, t.text, kind))
    for m in members:
        got = assigned.get(id(m))
        if not got:
            continue
        names = Counter(g[0] for g in got)
        m.name = names.most_common(1)[0][0]
        m.name_source = SRC_LABEL
        m.labels = [g[4] for g in got]
        lk = Counter(g[5] for g in got if g[0] == m.name).most_common(1)[0][0]
        if m.auto and lk != m.kind and m.kind != "column" and lk != "column" and lk in MEMBER_KINDS:
            m.notes.append(f"표기 '{m.name}'에 따라 {KIND_KO[m.kind]}→{KIND_KO[lk]}로 변경")
            m.kind = lk
        if len(names) > 1:
            m.notes.append("부재명 충돌: " + ", ".join(names))
        for g in got:
            if g[0] == m.name and (g[1] or g[2]):
                if g[2]:
                    m.depth = float(g[2])
                if g[1] and m.kind != "column" and abs(g[1] - m.width) > 20:
                    m.notes.append(f"표기폭 {g[1]} ≠ 도면폭 {m.width:.0f}")
                break
    log(f"부재명 매칭: {sum(1 for m in members if m.name)}개 부재 표기 확인, 미매칭 텍스트 {unmatched}개")
    return unmatched


def _ref_pt(m: Member):
    if m.kind == "column":
        return m.center
    return ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)


def _match(t: TextItem, kind: str, by_kind):
    best = None
    if kind == "column":
        for m in by_kind.get("column", []):
            cx, cy = m.center
            d = math.hypot(t.x - cx, t.y - cy)
            if m.polygon and point_in_poly(t.x, t.y, m.polygon):
                d = 0.0
            lim = max(1500.0, m.b * 1.5 + 4 * t.height)
            if m.auto and d > 0:
                d += 1000.0          # a column found by shape yields the mark to a drawn column nearby
            if d <= lim and (best is None or d < best[1]):
                best = (m, d)
        return best
    cands = list(by_kind.get(kind, []))
    for k in ("girder", "beam", "wall", "masonry"):      # shape-recognised members: label may fix the type
        if k != kind:
            cands += [x for x in by_kind.get(k, []) if x.auto and not getattr(x, "_under", False)]
    for m in cands:
        if m.curved:
            a = m.arc
            rr = math.hypot(t.x - a["cx"], t.y - a["cy"])
            ang = math.atan2(t.y - a["cy"], t.x - a["cx"])
            while ang < a["a0"]:
                ang += 2 * math.pi
            if ang > a["a1"] + 0.05:
                continue
            d = abs(rr - a["r"])
        else:
            d, tt = dist_point_seg(t.x, t.y, *m.c1, *m.c2)
            L = max(math.dist(m.c1, m.c2), 1.0)
            slack = max(0.05, 2.0 * (t.height or 0) / L)     # 표기가 T접합 바로 위에 있어도 (글자 높이 2배까지)
            if tt < -slack or tt > 1 + slack:
                continue
            if _ang_diff_deg(t.rot, m.angle) > 10:
                d += 800.0     # labels are normally written along the member
        lim = max(1500.0, m.width + 4 * t.height)
        if d <= lim and (best is None or d < best[1]):
            best = (m, d)
    return best


def _infer_linear(members):
    """Unlabeled span takes the name of the nearest labeled span on the same
    continuous line (same axis & width, sharing supports)."""
    groups = defaultdict(list)
    for m in members:
        if m.kind in ("girder", "beam") and hasattr(m, "_gid"):
            groups[m._gid].append(m)
    n = 0
    for g in groups.values():
        g.sort(key=lambda m: m._axis[5])
        # split into continuous chains (spans sharing a support centre)
        chains, cur = [], [g[0]]
        for a, b in zip(g, g[1:]):
            if abs(b._axis[5] - a._axis[6]) < 5.0:
                cur.append(b)
            else:
                chains.append(cur); cur = [b]
        chains.append(cur)
        for ch in chains:
            labeled = [i for i, m in enumerate(ch) if m.name_source == SRC_LABEL]
            if not labeled:
                continue
            for i, m in enumerate(ch):
                if m.name:
                    continue
                j = min(labeled, key=lambda k: abs(k - i))
                m.name = ch[j].name
                m.depth = m.depth or ch[j].depth
                m.name_source = SRC_INFERRED
                m.notes.append(f"인접 스팬({ch[j].name})에서 이름 추정")
                n += 1
    return n


def _infer_columns(members):
    cols = [m for m in members if m.kind == "column"]
    by_size = defaultdict(set)
    for c in cols:
        if c.name_source == SRC_LABEL:
            by_size[(round(c.b / 10), round(c.h / 10), c.shape)].add(c.name)
    n = 0
    for c in cols:
        if c.name:
            continue
        names = by_size.get((round(c.b / 10), round(c.h / 10), c.shape))
        if names and len(names) == 1:
            c.name = next(iter(names))
            c.name_source = SRC_INFERRED
            c.notes.append("동일 단면 기둥의 표기에서 추정")
            n += 1
    return n
