"""층별 도면 → 건물 (층별 부재검토 · 3D 모델 · MIDAS Gen 텍스트(MGT) 내보내기).

· 층(Story) 마다 연결된 도면(분석 결과)을 불러와 중심축 이름으로 서로 맞춤 (축 '1' 의 x, 축 'A' 의 y 가 같아지게 평행이동)
· 수직재 방향: 그 층 도면의 기둥·벽은 그 층 레벨에서 위층 레벨까지 (MIDAS Story 와 같음, 옵션으로 '아래로')
· 도면이 없는 아래층은 위층 도면의 기둥·벽을 이어 내림 (옵션) — 일람표에 그 층 부호(-2C1 등)가 있으면 그 단면·철근으로
· 검토: 하부 기둥/벽 없음(불연속) · 기둥 크기 상부 > 하부 · 기둥 중심 어긋남 · 지지 안 된 보 끝 · _Listcheck · 이름 없음 · 축 차이
· MGT: *UNIT(KN, M) *NODE *ELEMENT(BEAM·WALL) *MATERIAL *SECTION(DBUSER SB/SR) *THICKNESS *STORY *REBAR-BEAM *REBAR-COLUMN
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from cad_analysis.common import db
from cad_analysis.sched import schedlist as SL

HORZ = ("girder", "beam")
VERT = ("column", "wall", "masonry")


# ============================================================================ 층 · 도면 불러오기
def load_stories(project, info, current=None, log=print):
    """→ [{name, level(m), diaphragm, sheet_id, sheet_name, res}] 레벨 낮은 순.  current=(id, res) 이면 저장 안 된 지금 도면 사용."""
    out = []
    for r in info.get("stories", []):
        st = {"name": r.get("name", ""), "level": float(r.get("level") or 0.0), "diaphragm": r.get("diaphragm", True),
              "sheet_id": r.get("drawing"), "sheet_name": r.get("drawing_name", ""), "res": None,
              "ref_pt": (info.get("ref_points") or {}).get(str(r.get("drawing")))}
        if st["sheet_id"] is not None:
            if current and current[0] == st["sheet_id"] and current[1] is not None:
                st["res"] = current[1]
            else:
                try:
                    _n, res, _cs = db.load(st["sheet_id"])
                    st["res"] = res
                except Exception as e:      # noqa: BLE001
                    log(f"층 {st['name']}: 도면 #{st['sheet_id']} 불러오기 실패 — {e}")
        out.append(st)
    out.sort(key=lambda s: s["level"])
    return out


# ============================================================================ 축으로 맞추기
def _axes_pos(res):
    """→ ({이름: x} 세로축, {이름: y} 가로축)"""
    vx, hy = {}, {}
    for a in getattr(res, "axes", None) or []:
        (x1, y1), (x2, y2) = a["p1"], a["p2"]
        nm = (a.get("name") or "").strip()
        if not nm:
            continue
        if abs(x2 - x1) < abs(y2 - y1):
            vx[nm] = (x1 + x2) / 2
        else:
            hy[nm] = (y1 + y2) / 2
    return vx, hy


def _cloud(st):
    """맞춤용 점 — 기둥 중심 (기둥이 적으면 절점도)"""
    res = st["res"]
    pts = [m.center for m in res.members if m.kind == "column"]
    if len(pts) < 8:
        pts += [n.xy for n in list(res.nodes.values())[:400]]
    return pts


def _score(ref_pts, pts, dx, dy, tol=300.0):
    """평행이동 (dx, dy) 했을 때 기준 점과 맞는 점 수"""
    grid = defaultdict(list)
    for x, y in ref_pts:
        grid[(int(x // 1000), int(y // 1000))].append((x, y))
    n = 0
    for x, y in pts:
        x, y = x + dx, y + dy
        gx, gy = int(x // 1000), int(y // 1000)
        hit = False
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for q in grid.get((gx + i, gy + j), ()):
                    if abs(q[0] - x) <= tol and abs(q[1] - y) <= tol:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        n += hit
    return n


def _vote(ref_pts, pts):
    """점 구름끼리 가장 많이 겹치는 평행이동 (50mm 칸 투표)"""
    if not ref_pts or not pts:
        return None
    import random
    rnd = random.Random(7)
    a = pts if len(pts) <= 120 else rnd.sample(pts, 120)
    b = ref_pts if len(ref_pts) <= 600 else rnd.sample(ref_pts, 600)
    votes = defaultdict(int)
    for x, y in a:
        for qx, qy in b:
            votes[(round((qx - x) / 50), round((qy - y) / 50))] += 1
    (kx, ky), _n = max(votes.items(), key=lambda kv: kv[1])
    return kx * 50.0, ky * 50.0


def align(stories, log=print):
    """층 도면들을 한 좌표로 맞춤 → st["shift"] = (dx, dy), 기준 축 반환.
    후보: ① 사용자가 찍은 기준점 ② 같은 이름 축 ③ 기둥 점 구름 맞추기 ④ 축 범위 왼쪽 아래 — 기둥이 가장 많이 맞는 것 (①은 항상 우선)"""
    have = [s for s in stories if s["res"] is not None]
    if not have:
        return None
    ref = max(have, key=lambda s: (s.get("ref_pt") is not None,
                                   sum(1 for m in s["res"].members if m.kind == "column")))
    rvx, rhy = _axes_pos(ref["res"])
    rpts = _cloud(ref)
    for s in have:
        if s is ref:
            s["shift"] = (0.0, 0.0)
            s["shift_note"] = "기준 도면" + (" (기준점)" if s.get("ref_pt") else "")
            continue
        pts = _cloud(s)
        cands = []
        if s.get("ref_pt") and ref.get("ref_pt"):
            cands.append(("기준점", ref["ref_pt"][0] - s["ref_pt"][0], ref["ref_pt"][1] - s["ref_pt"][1]))
        vx, hy = _axes_pos(s["res"])
        dxs = sorted(rvx[n] - vx[n] for n in vx if n in rvx)
        dys = sorted(rhy[n] - hy[n] for n in hy if n in rhy)
        v = _vote(rpts, pts)
        if dxs or dys:
            cands.append(("같은 이름 축", dxs[len(dxs) // 2] if dxs else (v[0] if v else 0.0),
                          dys[len(dys) // 2] if dys else (v[1] if v else 0.0)))
        if v:
            # 투표 결과를 맞은 점들 평균으로 다듬기
            cands.append(("기둥 위치 맞추기", v[0], v[1]))
        if rvx and rhy and vx and hy:
            cands.append(("축 범위", min(rvx.values()) - min(vx.values()), min(rhy.values()) - min(hy.values())))
        if not cands:
            cands.append(("그대로", 0.0, 0.0))
        scored = [(_score(rpts, pts, dx, dy), how, dx, dy) for how, dx, dy in cands]
        if cands[0][0] == "기준점":
            best = scored[0]
        else:
            best = max(scored, key=lambda t: (t[0], t[1] == "같은 이름 축"))
        n, how, dx, dy = best
        s["shift"] = (dx, dy)
        s["shift_match"] = (n, len(pts))
        last = how[-1]
        ro = "으로" if ("가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 not in (0, 8)) else "로"
        s["shift_note"] = f"{how}{ro} 맞춤 (dx {dx:,.0f}, dy {dy:,.0f}) · 기둥 {n}/{len(pts)}개 겹침"
        if n < 0.3 * max(len(pts), 1) and how != "기준점":
            log(f"층 {s['name']}: 다른 층과 겹치는 기둥이 적습니다 ({n}/{len(pts)}) — '📍 기준점 찍기' 로 층마다 같은 점을 찍어 주세요.")
    return {"ref": ref, "vx": rvx, "hy": rhy}


def T(st, p):
    dx, dy = st.get("shift", (0.0, 0.0))
    return (p[0] + dx, p[1] + dy)


def loc_label(ax, p, tol=1500.0):
    """좌표 → 'L-2' (가로축-세로축), 축에서 벗어나면 (+120,-30)"""
    if not ax:
        return f"({p[0] / 1000:.1f}, {p[1] / 1000:.1f})"
    vx, hy = ax["vx"], ax["hy"]
    bv = min(vx.items(), key=lambda kv: abs(kv[1] - p[0]), default=None)
    bh = min(hy.items(), key=lambda kv: abs(kv[1] - p[1]), default=None)
    parts, off = [], []
    if bh and abs(bh[1] - p[1]) <= tol:
        parts.append(bh[0])
        if abs(bh[1] - p[1]) > 50:
            off.append(f"{p[1] - bh[1]:+.0f}")
    if bv and abs(bv[1] - p[0]) <= tol:
        parts.append(bv[0])
        if abs(bv[1] - p[0]) > 50:
            off.append(f"{p[0] - bv[1]:+.0f}")
    on_h = bool(bh and abs(bh[1] - p[1]) <= tol)
    on_v = bool(bv and abs(bv[1] - p[0]) <= tol)

    def between(d, v):              # 두 축 사이 'a~b'
        lo = max(((n, x) for n, x in d.items() if x <= v), key=lambda kv: kv[1], default=None)
        hi = min(((n, x) for n, x in d.items() if x >= v), key=lambda kv: kv[1], default=None)
        if lo and hi and lo[0] != hi[0]:
            return f"{lo[0]}~{hi[0]}"
        return (lo or hi or ("?",))[0]
    if on_h and not on_v and vx:
        return f"{bh[0]} ({between(vx, p[0])})" + (f" ({', '.join(off)})" if off else "")
    if on_v and not on_h and hy:
        return f"{bv[0]} ({between(hy, p[1])})" + (f" ({', '.join(off)})" if off else "")
    if not parts:
        return f"{between(hy, p[1])}, {between(vx, p[0])}" if vx and hy else f"({p[0] / 1000:.1f}, {p[1] / 1000:.1f})"
    return "-".join(parts) + (f" ({', '.join(off)})" if off else "")


def _sort_key(loc):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", loc)]


# ============================================================================ 층별 부재검토
def check(stories, up=True, log=print):
    """→ (rows, ax).  rows = [{story, loc, kind, level(오류|주의|참고), msg, sheet_id, member_id, xy}]"""
    ax = align(stories, log)
    rows = []

    def add(st, m, lvl, msg, xy=None, kind=""):
        p = xy or (m.center if m is not None and m.kind == "column" else
                   (((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2) if m is not None else (0, 0)))
        pt = T(st, p)
        hz = (m is not None and m.kind in HORZ) or kind in HORZ
        rows.append({"story": st["name"], "loc": loc_label(ax, pt, 400.0 if hz else 1500.0),
                     "kind": SL.KO.get(m.kind, m.kind) if m else SL.KO.get(kind, kind),
                     "level": lvl, "msg": msg, "sheet_id": st["sheet_id"], "member_id": m.id if m else None,
                     "xy": p, "name": (m.name if m else "") or "", "mkind": m.kind if m else kind})

    for s in stories:
        if s["res"] is None:
            rows.append({"story": s["name"], "loc": "-", "kind": "", "level": "참고",
                         "msg": "연결된 도면 없음 (Story › Tracing Drawing)", "sheet_id": None, "member_id": None,
                         "xy": None, "name": ""})
    have = [s for s in stories if s["res"] is not None]
    # ---- 층 안 검토
    for si, s in enumerate(have):
        res = s["res"]
        sj = si - 1 if up else si + 1                 # 이 층 보를 받치는 수직재 = 아래층 도면(MIDAS Story) 의 기둥·벽
        sup = _supports_of(have[sj]) if 0 <= sj < len(have) else ([], [])
        for m in res.members:
            if (m.name or "").endswith(SL.LC):
                why = next((t[len(SL.LC_NOTE):].strip() for t in reversed(m.notes) if t.startswith(SL.LC_NOTE)), "")
                add(s, m, "주의", f"{m.name} — {why or '일람표와 안 맞음'}")
        un = [m for m in res.members if not m.name and m.kind in ("column", "girder", "beam")]
        for m in un:
            add(s, m, "참고", f"이름 없는 {SL.KO.get(m.kind, m.kind)} ({m.size_text()})")
        deg = defaultdict(int)
        for m in res.members:
            if m.kind in HORZ + ("wall", "masonry"):
                deg[m.n1] += 1
                deg[m.n2] += 1
            elif m.kind == "column" and m.node is not None:
                deg[m.node] += 5
        for m in res.members:
            if m.kind not in HORZ:
                continue
            for nid, p in ((m.n1, m.p1), (m.n2, m.p2)):
                if nid is not None and deg.get(nid, 0) <= 1 and not _inner_of_any(res, nid):
                    g = T(s, p)
                    if any(math.dist(g, c) <= max(80.0, h * 0.5) for c, h in sup[0]) or \
                            any(_near_seg(a, b, g, max(80.0, w / 2)) for a, b, w in sup[1]):
                        continue                     # 아래층 기둥·벽 위에 얹힘 = 지지됨
                    add(s, m, "주의", f"{m.name or SL.KO[m.kind]} 끝이 지지되지 않음 (기둥·벽·보 없음)", xy=p)
    # ---- 위·아래 층 비교 (기둥·벽)
    for k in range(1, len(have)):
        s, below = have[k], have[k - 1]           # 위 도면의 기둥·벽 ↔ 바로 아래 도면의 기둥·벽
        cols_b = [(T(below, m.center), m) for m in below["res"].members if m.kind == "column"]
        walls_b = [m for m in below["res"].members if m.kind in ("wall", "masonry")]
        floor = s if up else below                # 위 기둥이 서는 바닥의 보 (위로 = 이 층 바닥, 아래로 = 아래 도면 바닥)
        beams_s = [(floor, m) for m in floor["res"].members if m.kind in HORZ]
        for m in s["res"].members:
            if m.kind == "column":
                c = T(s, m.center)
                best = min(cols_b, key=lambda cm: math.dist(cm[0], c), default=None)
                if best is None or math.dist(best[0], c) > max(300.0, max(m.b, m.h) / 2):
                    on_wall = any(_near_seg(T(below, w.p1), T(below, w.p2), c, w.width / 2 + 100) for w in walls_b)
                    on_beam = next((b for fl, b in beams_s if _near_seg(T(fl, b.p1), T(fl, b.p2), c, b.width / 2 + 100)),
                                   None)
                    if on_wall:
                        add(s, m, "참고", f"{m.name or '기둥'}: 아래층({below['name']}) 기둥 없음 — 벽 위 기둥")
                    elif on_beam is not None:
                        add(s, m, "주의", f"{m.name or '기둥'}: 아래층({below['name']}) 기둥 없음 — 보({on_beam.name or SL.KO.get(on_beam.kind, '보')}) 위 기둥 (전이)")
                    else:
                        add(s, m, "오류", f"{m.name or '기둥'}: 아래층({below['name']}) 기둥·벽 없음 (불연속)")
                    continue
                d = math.dist(best[0], c)
                lo = best[1]
                if d > 50:
                    add(s, m, "주의", f"{m.name or '기둥'}: 아래층 기둥({lo.name or '?'})과 중심이 {d:.0f}mm 어긋남")
                if max(m.b, m.h) > max(lo.b, lo.h) + 1 or min(m.b, m.h) > min(lo.b, lo.h) + 1:
                    add(s, m, "주의", f"{m.name or '기둥'} {max(m.b, m.h):.0f}×{min(m.b, m.h):.0f} 가 아래층 "
                                      f"{lo.name or '기둥'} {max(lo.b, lo.h):.0f}×{min(lo.b, lo.h):.0f} 보다 큼")
            elif m.kind in ("wall", "masonry") and not m.curved:
                a, b = T(s, m.p1), T(s, m.p2)
                cov = _coverage(a, b, [(T(below, w.p1), T(below, w.p2), w) for w in walls_b])
                if cov < 0.5:
                    add(s, m, "주의" if cov < 0.2 else "참고",
                        f"{m.name or '벽'} t{m.width:.0f}: 아래층({below['name']}) 벽이 {cov * 100:.0f}% 만 받침")
    # ---- 위·아래층에는 있는데 이 층에만 없는 기둥 · 보 (인식 누락 의심 — 상하부 연속성)
    for k in range(1, len(have) - 1):
        lo, s, hi = have[k - 1], have[k], have[k + 1]
        cl = [T(lo, m.center) for m in lo["res"].members if m.kind == "column"]
        cs = [T(s, m.center) for m in s["res"].members if m.kind == "column"]
        for m in hi["res"].members:
            if m.kind != "column":
                continue
            c = T(hi, m.center)
            tol = max(300.0, max(m.b, m.h) / 2)
            if any(math.dist(c, q) <= tol for q in cl) and not any(math.dist(c, q) <= tol for q in cs):
                dx, dy = s.get("shift", (0.0, 0.0))
                add(s, None, "오류", f"위층({hi['name']})·아래층({lo['name']})에는 있는 기둥({m.name or '?'})이 이 층에 없음 "
                                    "— 인식 누락 의심", xy=(c[0] - dx, c[1] - dy), kind="column")
        ih = _hz_index(hi)
        il = _hz_index(lo)
        isx = _hz_index(s)
        for key, lst in il.items():
            for (o, off, t0, t1, mb) in lst:
                if not _hz_has(ih, o, off, t0, t1) or _hz_has(isx, o, off, t0, t1):
                    continue
                dx, dy = s.get("shift", (0.0, 0.0))
                mid = (off, (t0 + t1) / 2) if o == "v" else ((t0 + t1) / 2, off)
                add(s, None, "주의", f"위층({hi['name']})·아래층({lo['name']})에는 있는 {SL.KO.get(mb.kind, '보')}"
                                    f"({mb.name or '?'})가 이 층에 없음", xy=(mid[0] - dx, mid[1] - dy), kind=mb.kind)
    # ---- 축 차이
    if ax:
        for s in have:
            if s is ax["ref"]:
                continue
            vx, hy = _axes_pos(s["res"])
            dx, dy = s.get("shift", (0, 0))
            bad = [f"{n}({vx[n] + dx - ax['vx'][n]:+.0f})" for n in vx if n in ax["vx"] and abs(vx[n] + dx - ax["vx"][n]) > 20]
            bad += [f"{n}({hy[n] + dy - ax['hy'][n]:+.0f})" for n in hy if n in ax["hy"] and abs(hy[n] + dy - ax["hy"][n]) > 20]
            miss = [n for n in list(ax["vx"]) + list(ax["hy"]) if n not in vx and n not in hy]
            if bad:
                rows.append({"story": s["name"], "loc": "축", "kind": "축", "level": "주의",
                             "msg": f"기준({ax['ref']['name']})과 축 간격 다름: " + ", ".join(bad[:10]),
                             "sheet_id": s["sheet_id"], "member_id": None, "xy": None, "name": ""})
            if miss and len(miss) < len(ax["vx"]) + len(ax["hy"]):
                rows.append({"story": s["name"], "loc": "축", "kind": "축", "level": "참고",
                             "msg": "이 도면에 없는 축: " + ", ".join(miss[:12]) + (" …" if len(miss) > 12 else ""),
                             "sheet_id": s["sheet_id"], "member_id": None, "xy": None, "name": ""})
    # 같은 층·같은 내용은 한 줄로 (위치 여러 곳)
    merged, idx = [], {}
    for r in rows:
        key = (r["story"], r["level"], r["msg"])
        g = idx.get(key)
        if g is None:
            g = dict(r, locs=[r["loc"]], member_ids=[r["member_id"]] if r["member_id"] is not None else [])
            idx[key] = g
            merged.append(g)
        else:
            g["locs"].append(r["loc"])
            if r["member_id"] is not None:
                g["member_ids"].append(r["member_id"])
    for g in merged:
        g["xys"] = []
    for r in rows:
        g = idx[(r["story"], r["level"], r["msg"])]
        if r.get("xy") is not None:
            g["xys"].append(r["xy"])
    for g in merged:
        locs = sorted(dict.fromkeys(g["locs"]), key=_sort_key)
        g["n"] = len(g["locs"])
        g["loc"] = ", ".join(locs[:4]) + (f" … ({len(locs)}곳)" if len(locs) > 4 else "")
    rows = merged
    order = {s["name"]: -k for k, s in enumerate(stories)}
    lv = {"오류": 0, "주의": 1, "참고": 2}
    rows.sort(key=lambda r: (order.get(r["story"], 0), lv.get(r["level"], 3), _sort_key(r["loc"])))
    log(f"층별 부재검토: 층 {len(stories)}개 (도면 {len(have)}개) — 오류 {sum(r['level'] == '오류' for r in rows)} · "
        f"주의 {sum(r['level'] == '주의' for r in rows)} · 참고 {sum(r['level'] == '참고' for r in rows)}")
    return rows, ax


def _split_member(res, m, pts, note, sync=True):
    """선부재 m 을 점들(pts, 부재 위 좌표)에서 나눔 → 새 조각 수.  T접합(inner)은 조각에 나눠 담음."""
    import copy as _cp
    from cad_analysis.recog import topology as TP
    if m.curved or m.n1 not in res.nodes or m.n2 not in res.nodes:
        return 0
    a, b = res.nodes[m.n1].xy, res.nodes[m.n2].xy
    L = math.dist(a, b)
    if L < 1:
        return 0
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    cuts = []                                  # (t, nid)
    for pt in pts:
        x, y = pt[0], pt[1]
        t = ((x - a[0]) * ux + (y - a[1]) * uy) / L
        if not (0.0 < t < 1.0) or min(t * L, (1 - t) * L) < 150:
            continue
        if any(abs(t - c[0]) * L < 150 for c in cuts):
            continue
        q = (a[0] + ux * t * L, a[1] + uy * t * L)
        old = next((e for e in m.inner if e[0] in res.nodes and math.dist(res.nodes[e[0]].xy, q) <= 60), None)
        if len(pt) > 2 and pt[2] in res.nodes:
            nid = pt[2]
        else:
            nid = old[0] if old else TP.find_node(res, q[0], q[1], 30.0)
            if nid is None:
                nid = TP._new_node(res, q[0], q[1])
        cuts.append((t, nid))
    if not cuts:
        return 0
    cuts.sort()
    cut_ids = {c[1] for c in cuts}
    seq = [(0.0, m.n1)] + cuts + [(1.0, m.n2)]
    rest = [e for e in m.inner if e[0] not in cut_ids]
    pieces = []
    for k, ((t0, p), (t1, q)) in enumerate(zip(seq, seq[1:])):
        pc = m if k == 0 else _cp.copy(m)
        if k:
            pc.id = res.next_member_id()
            pc.labels, pc.design = list(m.labels), dict(m.design)
            res.members.append(pc)
        pc.n1, pc.n2 = p, q
        pc.p1, pc.p2 = res.nodes[p].xy, res.nodes[q].xy
        pc.inner = [[e[0], (e[1] - t0) / (t1 - t0)] for e in rest if t0 < e[1] < t1]
        pc.notes = list(m.notes if k == 0 else pieces[0].notes[:-1]) + [note]
        pieces.append(pc)
    if sync:
        TP.sync_all(res)
    return len(pieces) - 1


def _vert_nodes(st):
    """층의 수직재 절점 → [(전체좌표, nid, 'column'|'wall')]"""
    res = st["res"]
    out, seen = [], set()
    for m in res.members:
        if m.kind == "column" and m.node in res.nodes:
            ids = [(m.node, "column")]
        elif m.kind in ("wall", "masonry"):
            ids = [(n, "wall") for n in [m.n1, m.n2] + [e[0] for e in m.inner] if n in res.nodes]
        else:
            continue
        for nid, kd in ids:
            if (nid, kd) in seen:
                continue
            seen.add((nid, kd))
            out.append((T(st, res.nodes[nid].xy), nid, kd))
    return out


def _grid(pts, cell=500.0):
    g = defaultdict(list)
    for it in pts:
        g[(int(it[0][0] // cell), int(it[0][1] // cell))].append(it)
    return g


def _near(g, p, r, cell=500.0):
    cx, cy = int(p[0] // cell), int(p[1] // cell)
    k = int(r // cell) + 1
    out = []
    for i in range(cx - k, cx + k + 1):
        for j in range(cy - k, cy + k + 1):
            out += g.get((i, j), [])
    return out


def _kinks(res, st, nid, q, tol=30.0):
    """절점 nid 를 전체좌표 q 로 옮기면 거기 붙은 보·거더가 꺾이는지 (보 방향과 수직으로 tol 넘게 움직임)"""
    if nid not in res.nodes:
        return False
    c = T(st, res.nodes[nid].xy)
    for m in res.members:
        if m.kind not in HORZ or nid not in (m.n1, m.n2) or m.n1 not in res.nodes or m.n2 not in res.nodes:
            continue
        o = res.nodes[m.n2 if nid == m.n1 else m.n1].xy
        o = T(st, o)
        L = math.dist(c, o)
        if L < 1:
            continue
        ux, uy = (c[0] - o[0]) / L, (c[1] - o[1]) / L
        if abs((q[0] - c[0]) * uy - (q[1] - c[1]) * ux) > tol:
            return True
    return False


def align_walls_to_beams(sb, sw, log=None):
    """보와 벽이 겹치면(나란하고 두께 안으로 어긋남) 보 중심선이 기준 — 벽을 보 중심선 위로 옮김 (같은 선상).
    sb = 보가 있는 층, sw = 벽이 있는 층 (같은 층이어도 됨).  기둥 절점은 60mm 넘게는 안 옮김.  → 옮긴 벽 수"""
    from cad_analysis.recog import topology as TP
    rb, rw = sb["res"], sw["res"]
    wdx, wdy = sw.get("shift", (0.0, 0.0))
    beams = []
    for m in rb.members:
        if m.kind in HORZ and not m.curved and m.n1 in rb.nodes and m.n2 in rb.nodes:
            a, b = T(sb, rb.nodes[m.n1].xy), T(sb, rb.nodes[m.n2].xy)
            L = math.dist(a, b)
            if L > 300:
                beams.append((a, b, L, (b[0] - a[0]) / L, (b[1] - a[1]) / L, m.width))
    if not beams:
        return 0
    g = defaultdict(list)
    for k, (a, b, L, ux, uy, w) in enumerate(beams):
        for t in range(0, int(L) + 1, 1000):
            p = (a[0] + ux * t, a[1] + uy * t)
            g[(int(p[0] // 2000), int(p[1] // 2000))].append(k)
        g[(int(b[0] // 2000), int(b[1] // 2000))].append(k)
    colnode = {m.node for m in rw.members if m.kind == "column"}
    n = 0
    for wm in [m for m in rw.members if m.kind in ("wall", "masonry") and not m.curved]:
        if wm.n1 not in rw.nodes or wm.n2 not in rw.nodes:
            continue
        p1, p2 = T(sw, rw.nodes[wm.n1].xy), T(sw, rw.nodes[wm.n2].xy)
        Lw = math.dist(p1, p2)
        if Lw < 200:
            continue
        cand = set()
        for t in range(0, int(Lw) + 1, 1000):
            p = (p1[0] + (p2[0] - p1[0]) * t / Lw, p1[1] + (p2[1] - p1[1]) * t / Lw)
            for i in range(-1, 2):
                for j in range(-1, 2):
                    cand.update(g.get((int(p[0] // 2000) + i, int(p[1] // 2000) + j), []))
        wx, wy = (p2[0] - p1[0]) / Lw, (p2[1] - p1[1]) / Lw
        best = None
        for k in cand:
            a, b, L, ux, uy, bw = beams[k]
            if abs(ux * wy - uy * wx) > 0.05:
                continue                                         # 나란한 것만
            o1 = (p1[0] - a[0]) * uy - (p1[1] - a[1]) * ux
            o2 = (p2[0] - a[0]) * uy - (p2[1] - a[1]) * ux
            lim = max(wm.width, bw) / 2 + 50
            if abs(o1) > lim or abs(o2) > lim:
                continue
            t1 = (p1[0] - a[0]) * ux + (p1[1] - a[1]) * uy
            t2 = (p2[0] - a[0]) * ux + (p2[1] - a[1]) * uy
            ov = min(max(t1, t2), L) - max(min(t1, t2), 0.0)
            if ov < min(300.0, 0.5 * Lw):
                continue
            if best is None or ov > best[0]:
                best = (ov, a, ux, uy, max(abs(o1), abs(o2)))
        if best is None or best[4] <= 3.0:
            continue
        _ov, a, ux, uy, _o = best
        moved = False
        for nid in (wm.n1, wm.n2):
            if nid not in rw.nodes or TP.locked_node(rw, nid):
                continue
            c = T(sw, rw.nodes[nid].xy)
            t = (c[0] - a[0]) * ux + (c[1] - a[1]) * uy
            q = (a[0] + ux * t, a[1] + uy * t)
            if math.dist(q, c) <= 2.0:
                continue
            if nid in colnode and math.dist(q, c) > 60.0:
                continue                                         # 기둥 중심은 크게 안 옮김
            try:
                TP.move_node(rw, nid, q[0] - wdx, q[1] - wdy)
                moved = True
            except Exception:       # noqa: BLE001
                pass
        if moved:
            wm.notes.append(f"층별 맞춤: 겹치는 보({sb['name']}) 중심선에 맞춰 벽 위치 보정")
            n += 1
    return n


def split_beams_at_walls(sb, sw):
    """보 위(중심선 30mm 안)에 있는 벽·기둥 절점마다 보도 나눔 (같은 층이면 그 절점에 이어 붙임).  → 나눈 수"""
    rb, rw = sb["res"], sw["res"]
    same = sb is sw
    bdx, bdy = sb.get("shift", (0.0, 0.0))
    pts = _vert_nodes(sw)
    g = _grid(pts, 1000.0)
    n = 0
    for m in [m for m in rb.members if m.kind in HORZ and not m.curved]:
        if m.n1 not in rb.nodes or m.n2 not in rb.nodes:
            continue
        a, b = T(sb, rb.nodes[m.n1].xy), T(sb, rb.nodes[m.n2].xy)
        L = math.dist(a, b)
        if L < 400:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        seen, cuts = set(), []
        for t in range(0, int(L) + 1000, 1000):
            p = (a[0] + ux * min(t, L), a[1] + uy * min(t, L))
            for q, nid, _kd in _near(g, p, 1000.0, 1000.0):
                if (nid, q) in seen:
                    continue
                seen.add((nid, q))
                tt = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                if 150 < tt < L - 150 and abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux) <= 30:
                    if same:
                        cuts.append((q[0] - bdx, q[1] - bdy, nid))
                    else:
                        cuts.append((q[0] - bdx, q[1] - bdy))
        if cuts:
            n += _split_member(rb, m, cuts, f"층별 맞춤: {'' if same else sw['name'] + ' '}벽·기둥 절점에서 분리", sync=False)
    if n:
        from cad_analysis.recog import topology as TP
        TP.sync_all(rb)
    return n


def split_walls_at(lo, up):
    """벽(lo 층)을 만나는 절점마다 나눔 — 절점에서 만나는 구간은 전부 분리.
    · up 층의 절점(보 끝·기둥·벽 끝)이 벽 위(두께 안)에 있으면 그 자리
    · up 층 보·거더가 벽 중심선을 가로지르면 그 교점 (보도 같이 나눔)
    · lo 층 자기 기둥이 벽 두께 안에 있으면 그 자리
    lo 와 up 이 같은 층이면 같은 절점으로 이어 붙임.  → (벽 나눔 수, 보 나눔 수)"""
    from cad_analysis.recog import topology as TP
    rl, ru = lo["res"], up["res"]
    same = lo is up
    ldx, ldy = lo.get("shift", (0.0, 0.0))
    udx, udy = up.get("shift", (0.0, 0.0))
    # up 절점 (전체좌표)
    upts = {}
    for m in ru.members:
        if m.kind == "column":
            ids = [m.node]
        elif m.kind in HORZ + ("wall", "masonry"):
            ids = [m.n1, m.n2] + [e[0] for e in m.inner]
        else:
            continue
        for nid in ids:
            if nid in ru.nodes and nid not in upts:
                upts[nid] = T(up, ru.nodes[nid].xy)
    cols_lo = [(T(lo, m.center), m.node) for m in rl.members if m.kind == "column" and m.node in rl.nodes]
    g = _grid([(q, nid, "") for nid, q in upts.items()], 1000.0)
    segs = []
    for m in ru.members:
        if m.kind in HORZ and not m.curved and m.n1 in ru.nodes and m.n2 in ru.nodes:
            a, b = T(up, ru.nodes[m.n1].xy), T(up, ru.nodes[m.n2].xy)
            segs.append((m, a, b, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])))
    wcut, bcut = defaultdict(list), defaultdict(list)
    xnode = {}                                                    # 같은 층 교점 → 절점 id

    def xnid(q):
        key = (round(q[0]), round(q[1]))
        if key not in xnode:
            loc = (q[0] - ldx, q[1] - ldy)
            nid = TP.find_node(rl, loc[0], loc[1], 30.0)
            xnode[key] = nid if nid is not None else TP._new_node(rl, loc[0], loc[1])
        return xnode[key]
    walls = [m for m in rl.members if m.kind in ("wall", "masonry") and not m.curved
             and m.n1 in rl.nodes and m.n2 in rl.nodes]
    for wm in walls:
        a, b = T(lo, rl.nodes[wm.n1].xy), T(lo, rl.nodes[wm.n2].xy)
        L = math.dist(a, b)
        if L < 400:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        tol = max(30.0, wm.width / 2)
        own = {wm.n1, wm.n2} | {e[0] for e in wm.inner}
        seen = set()
        for t in range(0, int(L) + 1000, 1000):          # ① up 절점이 벽 위에
            p = (a[0] + ux * min(t, L), a[1] + uy * min(t, L))
            for q, nid, _k in _near(g, p, 1000.0, 1000.0):
                if nid in seen or (same and nid in own):
                    continue
                seen.add(nid)
                tt = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                if 150 < tt < L - 150 and abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux) <= tol:
                    pr = (a[0] + ux * tt, a[1] + uy * tt)
                    if same and abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux) <= 30:
                        wcut[id(wm)].append((pr[0] - ldx, pr[1] - ldy, nid))
                    else:
                        wcut[id(wm)].append((pr[0] - ldx, pr[1] - ldy))
        for c, cn in cols_lo:                              # ③ 자기 층 기둥이 벽 두께 안에
            if cn in own:
                continue
            tt = (c[0] - a[0]) * ux + (c[1] - a[1]) * uy
            if 150 < tt < L - 150 and abs((c[0] - a[0]) * uy - (c[1] - a[1]) * ux) <= tol:
                pr = (a[0] + ux * tt, a[1] + uy * tt)
                wcut[id(wm)].append((pr[0] - ldx, pr[1] - ldy))
        x0, x1, y0, y1 = min(a[0], b[0]) - 10, max(a[0], b[0]) + 10, min(a[1], b[1]) - 10, max(a[1], b[1]) + 10
        for m, p1, p2, bx0, bx1, by0, by1 in segs:         # ② 보가 벽을 가로지름
            if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
                continue
            Lb = math.dist(p1, p2)
            if Lb < 400:
                continue
            vx, vy = (p2[0] - p1[0]) / Lb, (p2[1] - p1[1]) / Lb
            den = ux * vy - uy * vx
            if abs(den) < 0.2:
                continue
            tw = ((p1[0] - a[0]) * vy - (p1[1] - a[1]) * vx) / den
            sb = ((p1[0] - a[0]) * uy - (p1[1] - a[1]) * ux) / den
            if not (150 < tw < L - 150 and 150 < sb < Lb - 150):
                continue
            q = (a[0] + ux * tw, a[1] + uy * tw)
            if same:
                nid = xnid(q)
                wcut[id(wm)].append((q[0] - ldx, q[1] - ldy, nid))
                bcut[id(m)].append((q[0] - udx, q[1] - udy, nid))
            else:
                wcut[id(wm)].append((q[0] - ldx, q[1] - ldy))
                bcut[id(m)].append((q[0] - udx, q[1] - udy))
    nw = nb = 0
    note_w = "층별 맞춤: 만나는 절점에서 벽 분리" + ("" if same else f" ({up['name']})")
    for wm in walls:
        if wcut.get(id(wm)):
            nw += _split_member(rl, wm, wcut[id(wm)], note_w, sync=False)
    for m, *_r in segs:
        if bcut.get(id(m)):
            nb += _split_member(ru, m, bcut[id(m)], "층별 맞춤: 벽과 만나는 자리에서 보 분리", sync=False)
    if nw:
        TP.sync_all(rl)
    if nb and not same:
        TP.sync_all(ru)
    elif nb:
        TP.sync_all(ru)
    return nw, nb


def snap_to_lower(up, lo, tol=300.0, col_tol=100.0):
    """위층 도면 절점 → 아래층 기둥·벽 절점에 맞춤 (보 끝·벽 끝·기둥).  가까운 위층 절점이 이미 그 자리에 있으면 합침.
    → (옮긴 수, 합친 수)"""
    from cad_analysis.recog import topology as TP
    res = up["res"]
    dx, dy = up.get("shift", (0.0, 0.0))
    g = _grid(_vert_nodes(lo))
    used = defaultdict(set)
    for m in res.members:
        for nid in ([m.node] if m.kind == "column" else [m.n1, m.n2] + [e[0] for e in m.inner]):
            if nid in res.nodes:
                used[nid].add(m.kind)
    prop = []                                   # (d, nid, target)
    for nid, kinds in used.items():
        if TP.locked_node(res, nid):
            continue
        c = T(up, res.nodes[nid].xy)
        cand = _near(g, c, tol)
        if any(math.dist(q, c) <= 5.0 for q, _i, _k in cand):
            continue                            # 이미 맞음
        best = None
        for q, _i, kd in cand:
            d = math.dist(q, c)
            lim = (col_tol if kd == "column" else 150.0) if "column" in kinds else tol
            if d <= lim and (best is None or d < best[0]):
                if "column" not in kinds and _kinks(res, up, nid, q):
                    continue                    # 보가 꺾이게 되면 안 옮김 (보 중심선 우선 — 벽을 보에 맞춤)
                best = (d, q)
        if best:
            prop.append((best[0], nid, best[1]))
    prop.sort()
    taken, moved, merged = set(), 0, 0
    for d, nid, q in prop:
        key = (round(q[0]), round(q[1]))
        if key in taken or nid not in res.nodes:
            continue
        taken.add(key)
        tx, ty = q[0] - dx, q[1] - dy
        other = TP.find_node(res, tx, ty, 5.0, exclude=(nid,))
        try:
            if other is not None:
                if any(mm.kind == "column" and mm.node == nid for mm in res.members) and \
                        not any(mm.kind == "column" and mm.node == other for mm in res.members):
                    TP.merge_nodes(res, other, nid)
                    TP.move_node(res, nid, tx, ty)
                else:
                    TP.merge_nodes(res, nid, other)
                merged += 1
            else:
                TP.move_node(res, nid, tx, ty)
                moved += 1
        except Exception:       # noqa: BLE001
            continue
    return moved, merged


def split_walls_alike(sa, sb, tol=None):
    """위·아래층 벽 나눔을 같게 — 한 층 벽이 중간에서 나뉘어 있는데 다른 층의 같은 줄 벽은 안 나뉘어 있으면 같은 자리에서 나눔.
    → {sheet_id: 나눈 수}"""
    out = {}
    for s, o in ((sa, sb), (sb, sa)):
        res = s["res"]
        dx, dy = s.get("shift", (0.0, 0.0))
        ow = [m for m in o["res"].members if m.kind in ("wall", "masonry") and not m.curved
              and m.n1 in o["res"].nodes and m.n2 in o["res"].nodes]
        opts = []
        for m in ow:
            for nid in (m.n1, m.n2):
                q = T(o, o["res"].nodes[nid].xy)
                opts.append(((q[0] - dx, q[1] - dy), m))
        n = 0
        for m in [m for m in res.members if m.kind in ("wall", "masonry") and not m.curved]:
            if m.n1 not in res.nodes or m.n2 not in res.nodes:
                continue
            a, b = res.nodes[m.n1].xy, res.nodes[m.n2].xy
            L = math.dist(a, b)
            if L < 400:
                continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            pts = []
            for q, om in opts:
                oa, ob = om.p1, om.p2
                Lo = math.dist(oa, ob)
                if Lo < 1 or abs((ob[0] - oa[0]) / Lo * uy - (ob[1] - oa[1]) / Lo * ux) > 0.04:
                    continue                    # 같은 방향 벽만
                off = abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux)
                if off > max(m.width, om.width, 200.0) / 2 + 50:
                    continue
                t = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                if 150 < t < L - 150:
                    pts.append((a[0] + ux * t, a[1] + uy * t))
            if pts:
                n += _split_member(res, m, pts, f"층별 맞춤: {o['name']} 벽 나눔 위치에 맞춰 분리")
        if n:
            out[s["sheet_id"]] = n
    return out


def split_at_nodes(res):
    """모든 선부재를 절점에서 나눔 — 기둥을 지나는 벽은 기둥 절점에서, 부재 위에 걸린 절점(T접합)마다. 일람표 정보 유지.  → 나눈 수"""
    from cad_analysis.recog import topology as TP
    TP.cols_on_walls(res)
    n = 0
    for m in [m for m in res.members if m.kind in HORZ + ("wall", "masonry") and m.inner and not m.curved]:
        pts = [(res.nodes[i].x, res.nodes[i].y, i) for i, _t in m.inner if i in res.nodes]
        if pts:
            n += _split_member(res, m, pts, "층별 맞춤: 절점에서 분리", sync=False)
    if n:
        TP.sync_all(res)
    return n


def _supports_of(st):
    """층의 수직재 → ([(중심, 반폭)] 기둥, [(a, b, 두께)] 벽) 전체좌표"""
    cols, walls = [], []
    for m in st["res"].members:
        if m.kind == "column":
            cols.append((T(st, m.center), max(m.b, m.h) / 2))
        elif m.kind in ("wall", "masonry") and not m.curved:
            walls.append((T(st, m.p1), T(st, m.p2), m.width))
    return cols, walls


def _free_ends(res):
    """지지 안 된 보 끝 → [(m, nid, 끝점, 반대 끝점)]"""
    deg = defaultdict(int)
    for m in res.members:
        if m.kind in HORZ + ("wall", "masonry"):
            deg[m.n1] += 1
            deg[m.n2] += 1
        elif m.kind == "column" and m.node is not None:
            deg[m.node] += 5
    inner = {i[0] for m in res.members for i in (m.inner or [])}
    out = []
    for m in res.members:
        if m.kind not in HORZ or m.curved or m.n1 not in res.nodes or m.n2 not in res.nodes:
            continue
        for nid, oth in ((m.n1, m.n2), (m.n2, m.n1)):
            if deg.get(nid, 0) <= 1 and nid not in inner:
                out.append((m, nid, res.nodes[nid].xy, res.nodes[oth].xy))
    return out


def join_to_lower(up, lo, ext=1500.0, trim=800.0):
    """위층의 지지 안 된 보 끝 → 아래층 기둥·벽(수직재)을 기준으로 다시 이음: 보 방향으로 늘리거나 줄여
    아래층 벽 중심선(교점) 또는 기둥 중심에 붙임, 아래층 벽은 그 자리에서 나눔.  → (이은 수, 아래층 벽 나눔 수)"""
    from cad_analysis.recog import topology as TP
    res = up["res"]
    udx, udy = up.get("shift", (0.0, 0.0))
    cols, walls = _supports_of(lo)
    cut = defaultdict(list)                     # 아래층 벽 id → [전체좌표]
    lw = [m for m in lo["res"].members if m.kind in ("wall", "masonry") and not m.curved]
    n = 0
    for m, nid, e, o in _free_ends(res):
        if nid not in res.nodes:
            continue
        E, O = T(up, e), T(up, o)
        L = math.dist(E, O)
        if L < 300:
            continue
        ux, uy = (E[0] - O[0]) / L, (E[1] - O[1]) / L
        lim_t = min(trim, 0.4 * L)
        best = None
        for c, half in cols:
            s_ = (c[0] - E[0]) * ux + (c[1] - E[1]) * uy
            perp = abs((c[0] - E[0]) * uy - (c[1] - E[1]) * ux)
            if -lim_t <= s_ <= ext and perp <= half + 50:
                cost = abs(s_) - 100
                if best is None or cost < best[0]:
                    best = (cost, c, None)
        for k, (a, b, w) in enumerate(walls):
            vx, vy = b[0] - a[0], b[1] - a[1]
            Lw = math.hypot(vx, vy)
            if Lw < 1:
                continue
            vx, vy = vx / Lw, vy / Lw
            den = ux * vy - uy * vx
            if abs(den) < 0.3:
                continue                         # 보와 나란한 벽은 아님
            # E + u*s = a + v*t
            s_ = ((a[0] - E[0]) * vy - (a[1] - E[1]) * vx) / den
            t_ = ((a[0] - E[0]) * uy - (a[1] - E[1]) * ux) / den
            if not (-lim_t <= s_ <= ext and -100 <= t_ <= Lw + 100):
                continue
            q = (E[0] + ux * s_, E[1] + uy * s_)
            if best is None or abs(s_) < best[0]:
                best = (abs(s_), q, k)
        if best is None or best[0] < 5:
            continue
        _c, q, k = best
        try:
            TP.move_node(res, nid, q[0] - udx, q[1] - udy)
        except Exception:       # noqa: BLE001
            continue
        m.notes.append(f"층별 맞춤: 아래층({lo['name']}) {'벽' if k is not None else '기둥'}에 맞춰 보 끝 다시 이음")
        n += 1
        if k is not None:
            cut[id(lw[k])].append(q)
    nsplit = 0
    ldx, ldy = lo.get("shift", (0.0, 0.0))
    for wm in lw:
        pts = cut.get(id(wm))
        if pts and wm in lo["res"].members:
            nsplit += _split_member(lo["res"], wm, [(x - ldx, y - ldy) for x, y in pts],
                                    f"층별 맞춤: 위층({up['name']}) 보가 얹히는 자리에서 분리")
    return n, nsplit


def reconcile(stories, ax, load_sub=None, snap_tol=300.0, log=print):
    """층별 맞춤 (층별 검토 전에) — 이미 분석된 층들을 서로 비교해 각 층 도면에 맞춰 추가 분석.
    ① 위층 절점(보 끝·벽 끝·기둥) → 아래층 기둥·벽 절점에 맞춤 (snap_tol 안, 기둥끼리는 100mm) · 그 자리에 절점이 있으면 합침
    ② 위·아래층 벽 나눔을 같게 (한쪽만 중간에서 나뉘어 있으면 다른 쪽도 같은 자리에서 나눔)
    ③ 위·아래층에는 있는데 이 층에 없는 기둥·보 → 이 층 DXF 의 그 자리 선만으로 다시 인식, 찾으면 추가
    load_sub(res) → 그 층 DXF 영역 (DrawingData) 또는 None.
    → {sheet_id: {"snap", "merge", "split", "col", "horz"}}"""
    from cad_analysis.recog import staged as ST
    from cad_analysis.recog import topology as TP
    have = [s for s in stories if s["res"] is not None]          # 레벨 낮은 순
    out = {}

    def cnt_of(s):
        return out.setdefault(s["sheet_id"], {"snap": 0, "merge": 0, "join": 0, "wall": 0, "split": 0, "col": 0, "horz": 0})

    for s in have:                                               # ⓪ 모든 부재를 절점에서 나눔 (기둥 지나는 벽 포함)
        TP.straighten_runs(s["res"])                             #    한 줄인데 꺾인 벽·보 → 일자로
        n = split_at_nodes(s["res"])
        nw = align_walls_to_beams(s, s)                          #    같은 층: 겹치는 벽 → 보 중심선
        n += split_beams_at_walls(s, s)                          #    보 위 벽·기둥 절점에서 보도 나눔
        a_, b_ = split_walls_at(s, s)                            #    벽을 만나는 절점·교점마다 벽 분리
        n += a_ + b_
        if n:
            cnt_of(s)["split"] += n
        if nw:
            cnt_of(s)["wall"] += nw
    for k in range(1, len(have)):                                # 아래층부터 위로: 위층을 아래층에 맞춤
        lo, up = have[k - 1], have[k]
        nw = align_walls_to_beams(up, lo)                        # 아래층 벽 → 위층 보 중심선 (같은 선상)
        if nw:
            cnt_of(lo)["wall"] += nw
        mv, mg = snap_to_lower(up, lo, tol=snap_tol)
        if mv or mg:
            c = cnt_of(up)
            c["snap"] += mv
            c["merge"] += mg
        nj, ns = join_to_lower(up, lo)                           # 아래층 수직재 기준으로 보 끝 다시 이음
        if nj:
            cnt_of(up)["join"] += nj
        if ns:
            cnt_of(lo)["split"] += ns
        nb = split_beams_at_walls(up, lo)                        # 아래층 벽·기둥 절점에서 위층 보 나눔
        if nb:
            cnt_of(up)["split"] += nb
        a_, b_ = split_walls_at(lo, up)                          # 위층 절점·보가 만나는 자리에서 아래층 벽 나눔
        if a_:
            cnt_of(lo)["split"] += a_
        if b_:
            cnt_of(up)["split"] += b_
        for sid, n in split_walls_alike(lo, up).items():
            cnt_of(lo if sid == lo["sheet_id"] else up)["split"] += n
    for k, s in enumerate(have):
        res = s["res"]
        dx, dy = s.get("shift", (0.0, 0.0))
        cnt = cnt_of(s)
        # ③ 위·아래층에는 있는데 이 층에 없는 부재 → 다시 인식
        if 0 < k < len(have) - 1 and load_sub is not None:
            lo, hi = have[k - 1], have[k + 1]
            cl = [T(lo, m.center) for m in lo["res"].members if m.kind == "column"]
            cs = [T(s, m.center) for m in res.members if m.kind == "column"]
            miss_c = []
            for m in hi["res"].members:
                if m.kind != "column":
                    continue
                c = T(hi, m.center)
                tol = max(300.0, max(m.b, m.h) / 2)
                if any(math.dist(c, q) <= tol for q in cl) and not any(math.dist(c, q) <= tol for q in cs):
                    miss_c.append((c, m))
            ih, il, isx = _hz_index(hi), _hz_index(lo), _hz_index(s)
            miss_h = [(o, off, t0, t1, mb) for lst in il.values() for (o, off, t0, t1, mb) in lst
                      if _hz_has(ih, o, off, t0, t1) and not _hz_has(isx, o, off, t0, t1)]
            if miss_c or miss_h:
                sub = load_sub(res)
                if sub is None:
                    log(f"층 {s['name']}: DXF(원본)를 찾지 못해 빠진 부재 다시 찾기를 건너뜀")
                else:
                    roles = dict(getattr(res, "layer_roles", None) or {})
                    style = getattr(res, "src_type", "") or "dxf"
                    quiet = lambda *a: None   # noqa: E731
                    for c, mh in miss_c:
                        x, y = c[0] - dx, c[1] - dy
                        r = max(mh.b, mh.h) / 2 + 500
                        got = ST.rerecognize(sub, roles, (x - r, y - r, x + r, y + r), ["column"], style, log=quiet)
                        got = [g for g in got if g.kind == "column" and math.dist(g.center, (x, y)) <= 400]
                        if not got:
                            continue
                        g = min(got, key=lambda g: math.dist(g.center, (x, y)))
                        nm = TP.add_column(res, g.center[0], g.center[1], g.b, g.h, g.angle, 300.0,
                                           name=(mh.name or "").replace(SL.LC, ""))
                        if nm is not None:
                            nm.notes.append(f"층별 맞춤: 위·아래층({hi['name']}·{lo['name']})에 있는 기둥 자리에서 다시 찾음")
                            cnt["col"] += 1
                    verts = [m for m in res.members if m.kind in VERT]
                    horz = [m for m in res.members if m.kind in HORZ]
                    for (o, off, t0, t1, mb) in miss_h:
                        w = max(mb.width, 300.0)
                        if o == "h":
                            area = (t0 - dx, off - dy - w - 300, t1 - dx, off - dy + w + 300)
                            a, b = (t0 - dx, off - dy), (t1 - dx, off - dy)
                        else:
                            area = (off - dx - w - 300, t0 - dy, off - dx + w + 300, t1 - dy)
                            a, b = (off - dx, t0 - dy), (off - dx, t1 - dy)
                        got = ST.rerecognize(sub, roles, area, ["girder", "beam"], style, log=quiet,
                                             horizontal_ctx={"verts": verts, "horz": horz})
                        L = math.dist(a, b)
                        ok = [g for g in got if g.kind in HORZ and not g.curved and
                              _near_seg(a, b, ((g.p1[0] + g.p2[0]) / 2, (g.p1[1] + g.p2[1]) / 2), w) and
                              g.length_cc >= 0.3 * L]
                        if not ok:
                            continue
                        width = max(ok, key=lambda g: g.length_cc).width
                        n1 = TP.resolve_point(res, a[0], a[1], 300.0)
                        n2 = TP.resolve_point(res, b[0], b[1], 300.0)
                        nm = TP.add_linear(res, mb.kind, n1, n2, width, name=(mb.name or "").replace(SL.LC, ""))
                        if nm is not None:
                            nm.notes.append(f"층별 맞춤: 위·아래층에 있는 {SL.KO.get(mb.kind, '보')} 자리에서 다시 찾음")
                            cnt["horz"] += 1
    for s in have:
        c = out.get(s["sheet_id"])
        if c and any(c.values()):
            log(f"층 {s['name']} 맞춤: 절점 맞춤 {c['snap']} · 합침 {c['merge']} · 보 끝 이음 {c['join']} · "
                f"벽→보 중심선 {c['wall']} · 나눔 {c['split']} · "
                f"다시 찾은 기둥 {c['col']} · 보 {c['horz']}")
    return {k: v for k, v in out.items() if any(v.values())}


def _hz_index(st):
    """수평재(가로·세로 방향) → {(방향, 위치칸): [(방향, 위치, t0, t1, 부재)]}  (축 맞춘 좌표)"""
    out = defaultdict(list)
    for m in st["res"].members:
        if m.kind not in HORZ or m.curved:
            continue
        a, b = T(st, m.p1), T(st, m.p2)
        if abs(a[1] - b[1]) <= 0.02 * max(abs(a[0] - b[0]), 1):
            o, off, t0, t1 = "h", (a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])
        elif abs(a[0] - b[0]) <= 0.02 * max(abs(a[1] - b[1]), 1):
            o, off, t0, t1 = "v", (a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])
        else:
            continue
        if t1 - t0 < 500:
            continue
        out[(o, round(off / 250))].append((o, off, t0, t1, m))
    return out


def _hz_has(idx, o, off, t0, t1, tol=200.0):
    k = round(off / 250)
    need = 0.5 * (t1 - t0)
    for kk in (k - 1, k, k + 1):
        for (_o, of2, a, b, _m) in idx.get((o, kk), []):
            if abs(of2 - off) <= tol and min(b, t1) - max(a, t0) >= need:
                return True
    return False


def _inner_of_any(res, nid):
    for m in res.members:
        if m.kind in HORZ + ("wall", "masonry") and any(i[0] == nid for i in (m.inner or [])):
            return True
    return False


def _near_seg(a, b, p, tol):
    ax_, ay = a
    bx, by = b
    L2 = (bx - ax_) ** 2 + (by - ay) ** 2
    if L2 < 1e-9:
        return math.dist(a, p) <= tol
    t = max(0.0, min(1.0, ((p[0] - ax_) * (bx - ax_) + (p[1] - ay) * (by - ay)) / L2))
    return math.dist((ax_ + t * (bx - ax_), ay + t * (by - ay)), p) <= tol


def _coverage(a, b, segs):
    L = math.dist(a, b)
    if L < 1:
        return 1.0
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    iv = []
    for p, q, w in segs:
        if abs(ux * (q[1] - p[1]) - uy * (q[0] - p[0])) > 0.05 * max(math.dist(p, q), 1):
            continue
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        if abs(-uy * (mid[0] - a[0]) + ux * (mid[1] - a[1])) > w.width / 2 + 100:
            continue
        t0 = ux * (p[0] - a[0]) + uy * (p[1] - a[1])
        t1 = ux * (q[0] - a[0]) + uy * (q[1] - a[1])
        lo, hi = max(0.0, min(t0, t1)), min(L, max(t0, t1))
        if hi > lo:
            iv.append((lo, hi))
    iv.sort()
    cov, cur = 0.0, None
    for lo, hi in iv:
        if cur is None or lo > cur[1]:
            if cur:
                cov += cur[1] - cur[0]
            cur = [lo, hi]
        else:
            cur[1] = max(cur[1], hi)
    if cur:
        cov += cur[1] - cur[0]
    return cov / L


# ============================================================================ 3D 모델
class Model3D:
    def __init__(self):
        self.nodes = []                 # [(x, y, z)] m
        self._grid = defaultdict(list)
        self.elems = []                 # {type: BEAM|WALL, kind, nodes, sec | thk, story, name, member}
        self.secs = {}                  # key → {id, name, kind, b, h, shape, design}
        self.thks = {}                  # t(mm) → id
        self.levels = []
        self.origin = (0.0, 0.0)
        self.shift = {}

    def node(self, x, y, z, tol=0.08):
        key = (round(x / tol), round(y / tol), round(z * 1000))
        for kx in (-1, 0, 1):
            for ky in (-1, 0, 1):
                for i in self._grid.get((key[0] + kx, key[1] + ky, key[2]), []):
                    nx, ny, nz = self.nodes[i]
                    if abs(nx - x) <= tol and abs(ny - y) <= tol and abs(nz - z) < 1e-6:
                        return i
        self.nodes.append((x, y, z))
        self._grid[key].append(len(self.nodes) - 1)
        return len(self.nodes) - 1

    def section(self, m, story, entries, design=None):
        dz = design if design is not None else (getattr(m, "design", None) or {})
        if m.kind == "column":
            b, h = max(m.b, m.h), min(m.b, m.h)
            shape = "SR" if m.shape == "round" else "SB"
        else:
            b, h = m.width, (dz.get("h") or m.depth or 600.0)
            shape = "SB"
        if dz.get("code"):
            name = dz["code"]
            if dz.get("b"):
                b = float(dz["b"])
            if dz.get("h"):
                h = float(dz["h"]) if m.kind != "column" else min(float(dz["b"] or b), float(dz["h"]))
        else:
            base = (m.name or {"column": "C", "girder": "G", "beam": "B"}.get(m.kind, "M"))
            name = f"{_prefix(story)}{base}" if m.name else f"{base}_{b:.0f}x{h:.0f}"
        key = (m.kind if m.kind != "girder" else "beam", name, round(b), round(h), shape)
        s = self.secs.get(key)
        if s is None:
            s = {"id": len(self.secs) + 1, "name": name, "kind": m.kind, "b": b, "h": h, "shape": shape, "design": dz,
                 "mname": m.name or ""}
            self.secs[key] = s
        return s["id"]

    def thickness(self, t):
        t = int(round(t))
        if t not in self.thks:
            self.thks[t] = t
        return self.thks[t]


def _prefix(story):
    k = SL.story_key(story)
    if k.startswith("B"):
        return "-" + k[1:]
    if k == "R":
        return "R"
    return k if k.isdigit() else ""


def build(stories, ax, entries, up=True, copy_down=True, log=print):
    """층별 도면 → Model3D (m 단위, 원점 = 기준 축 가장 왼쪽·아래 교점)"""
    md = Model3D()
    have = [s for s in stories if s["res"] is not None]
    if not have:
        return md
    if ax and ax["vx"] and ax["hy"]:
        ox, oy = min(ax["vx"].values()), min(ax["hy"].values())
    else:
        pts = [T(s, m.center if m.kind == "column" else m.p1) for s in have for m in s["res"].members]
        ox, oy = min(p[0] for p in pts), min(p[1] for p in pts)
    levels = [s["level"] for s in stories]
    md.levels = [(s["name"], s["level"]) for s in stories]
    md.origin = (ox, oy)
    md.shift = {s["name"]: s.get("shift", (0.0, 0.0)) for s in stories}

    def P(s, p):
        q = T(s, p)
        return (q[0] - ox) / 1000.0, (q[1] - oy) / 1000.0

    def add_vert(src, m, z0, z1, story_name, design=None):
        if abs(z1 - z0) < 1e-6:
            return
        if m.kind == "column":
            x, y = P(src, m.center)
            n0, n1 = md.node(x, y, min(z0, z1)), md.node(x, y, max(z0, z1))
            md.elems.append({"type": "BEAM", "kind": "column", "nodes": (n0, n1),
                             "sec": md.section(m, story_name, entries, design), "story": story_name, "name": m.name,
                             "angle": (m.angle or 0.0) % 180.0, "member": m})
        else:
            pts = m.polyline() if m.curved else [m.p1, m.p2]
            for a, b in zip(pts, pts[1:]):
                (x1, y1), (x2, y2) = P(src, a), P(src, b)
                lo, hi = min(z0, z1), max(z0, z1)
                ns = (md.node(x1, y1, lo), md.node(x2, y2, lo), md.node(x2, y2, hi), md.node(x1, y1, hi))
                md.elems.append({"type": "WALL", "kind": m.kind, "nodes": ns, "thk": md.thickness(m.width),
                                 "story": story_name, "name": m.name, "member": m})

    for s in have:
        z = s["level"]
        for m in s["res"].members:
            if m.kind in HORZ:
                pts = m.polyline() if m.curved else [m.p1, m.p2]
                for a, b in zip(pts, pts[1:]):
                    (x1, y1), (x2, y2) = P(s, a), P(s, b)
                    md.elems.append({"type": "BEAM", "kind": m.kind, "nodes": (md.node(x1, y1, z), md.node(x2, y2, z)),
                                     "sec": md.section(m, s["name"], entries), "story": s["name"], "name": m.name,
                                     "angle": 0.0, "member": m})
        i = levels.index(z) if z in levels else None
        if i is None:
            continue
        j = i + 1 if up else i - 1
        if 0 <= j < len(stories):
            for m in s["res"].members:
                if m.kind in VERT:
                    add_vert(s, m, z, stories[j]["level"], s["name"])
    # 도면 없는 아래층: 바로 위 도면의 수직재를 이어 내림 (그 층 부호 일람표가 있으면 그 단면)
    if copy_down:
        for i, s in enumerate(stories):
            if s["res"] is not None or i + 1 >= len(stories):
                continue
            src = next((t for t in stories[i + 1:] if t["res"] is not None), None)
            if src is None:
                continue
            z0, z1 = s["level"], stories[i + 1]["level"]
            if up:
                n = 0
                for m in src["res"].members:
                    if m.kind in VERT:
                        dz = None
                        if m.kind == "column" and m.name:
                            e = SL.pick(entries, m.name.replace(SL.LC, ""), "column", s["name"])
                            if isinstance(e, dict) and SL.story_key(e.get("story")) == SL.story_key(s["name"]):
                                dz = {"code": e["code"], "b": e.get("b"), "h": e.get("h"), "pos": e.get("pos", []),
                                      "at": e.get("at")}
                        add_vert(src, m, z0, z1, s["name"], dz)
                        n += 1
                log(f"층 {s['name']}: 도면이 없어 {src['name']} 도면의 기둥·벽 {n}개를 이어 내림")
    log(f"3D 모델: 절점 {len(md.nodes)}개 · 요소 {len(md.elems)}개 (보·기둥 {sum(e['type'] == 'BEAM' for e in md.elems)}, "
        f"벽 {sum(e['type'] == 'WALL' for e in md.elems)}) · 단면 {len(md.secs)} · 두께 {len(md.thks)}")
    return md


# ============================================================================ MIDAS Gen MGT
DGN_CONC = """*DGN-CONC    ; Concrete Design Code
   CODE=KDS 41 20 : 2022, 0, 0, 0, 1, 0, , , , ,
   NO, 1, 1, 0.85, 0.8, 0.8, 1, 1, , NO, 0, 4.5, 1.2, 0, , 0, NO, 1, 1, YES, 0, NO, 0
   YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, YES, 0
"""


def _bar(spec):
    """'4/2-D22' → (4, 2, 'D22', 'D22');  '6-D25/2-D22' → (6, 2, 'D25', 'D22');  '' → (0, 0, '', '')"""
    s = (spec or "").replace(" ", "").upper()
    if not s or s in ("-",):
        return 0, 0, "", ""
    m = re.match(r"^(\d+)-[A-Z]*D(\d+)/(\d+)-[A-Z]*D(\d+)$", s)
    if m:
        return int(m.group(1)), int(m.group(3)), f"D{m.group(2)}", f"D{m.group(4)}"
    m = re.match(r"^(\d+)(?:/(\d+))?-[A-Z]*D(\d+)", s)
    if m:
        d = f"D{m.group(3)}"
        return int(m.group(1)), int(m.group(2) or 0), d, d
    return 0, 0, "", ""


def _stir(spec):
    """'D10@200' → ('D10', 0.2, 2);  '3-D10@150' → ('D10', 0.15, 3)"""
    s = (spec or "").replace(" ", "").upper()
    m = re.match(r"^(?:(\d+)-)?[A-Z]*D(\d+)@(\d+)", s)
    if not m:
        return "", 0.0, 2
    return f"D{m.group(2)}", int(m.group(3)) / 1000.0, int(m.group(1) or 2)


def _zones(design):
    ps = {p.get("pos"): p for p in (design.get("pos") or [])}
    lst = design.get("pos") or []
    if not lst:
        return None
    end_i = ps.get("외단") or ps.get("단부") or ps.get("전체") or lst[0]
    mid = ps.get("중앙") or ps.get("전체") or end_i
    end_j = ps.get("내단") or ps.get("단부") or end_i
    return end_i, mid, end_j


def export_mgt(path, md, stories, project="", log=print):
    L = []
    w = L.append
    w(";---------------------------------------------------------------------------")
    w(";  MIDAS GEN NX Text(MGT) File — StrCAD CAD Analysis 에서 만듦")
    w(";---------------------------------------------------------------------------")
    w("")
    w("*UNIT    ; Unit System")
    w("; FORCE, LENGTH, HEAT, TEMPER")
    w("   KN   , M, KCAL, C")
    w("")
    w("*PROJINFO    ; Project Information")
    w(f"   PROJECT={project}")
    w("")
    w("*STRUCTYPE    ; Structure Type")
    w("; iSTYP, iMASS, iSMAS, bMASSOFFSET, bSELFWEIGHT, GRAV, TEMPER, bALIGNBEAM, bALIGNSLAB, bROTRIGID")
    w("     0, 1, 2, YES, YES, 9.806, 0, YES, NO, NO")
    w("")
    w("*REBAR-MATL-CODE    ; Rebar Material Code")
    w("; CONC_CODE, CONC_MDB, SRC_CODE, SRC_MDB")
    w(" KS19(RC), SD400, KS19(RC), SD400")
    w("")
    w("*NODE    ; Nodes")
    w("; iNO, X, Y, Z")
    for i, (x, y, z) in enumerate(md.nodes):
        w(f"  {i + 1:5d}, {x:.4g}, {y:.4g}, {z:.4g}")
    w("")
    w("*ELEMENT    ; Elements")
    w("; iEL, TYPE, iMAT, iPRO, iN1, iN2, ANGLE, iSUB,                     ; Frame  Element")
    w("; iEL, TYPE, iMAT, iPRO, iN1, iN2, iN3, iN4, iSUB, iWID , LCAXIS    ; Planar Element")
    wid = 0
    for k, e in enumerate(md.elems):
        n = [i + 1 for i in e["nodes"]]
        if e["type"] == "BEAM":
            w(f"  {k + 1:5d}, BEAM  ,    1, {e['sec']:5d}, {n[0]:5d}, {n[1]:5d}, {e.get('angle', 0):g},     0")
        else:
            wid += 1
            w(f"  {k + 1:5d}, WALL  ,    1, {e['thk']:5d}, {n[0]:5d}, {n[1]:5d}, {n[2]:5d}, {n[3]:5d},     1, {wid:5d},     1,     1")
    w("")
    w("*MATERIAL    ; Material")
    w("; iMAT, TYPE, MNAME, SPHEAT, HEATCO, PLAST, TUNIT, bMASS, DAMPRATIO, [DATA1]")
    w("    1, CONC , C240              , 0, 0, , C, NO, 0.05, 1, KS(RC)     ,            , C240          , NO, 2.2628e+07")
    w("")
    w("*SECTION    ; Section")
    w("; iSEC, TYPE, SNAME, [OFFSET], bSD, bWE, SHAPE, [DATA1], [DATA2]                    ; 1st line - DB/USER")
    for s in sorted(md.secs.values(), key=lambda s: s["id"]):
        if s["shape"] == "SR":
            dims = f"SR , 2, {s['b'] / 1000:g}, 0, 0, 0, 0, 0, 0, 0, 0, 0"
        else:
            dims = f"SB , 2, {s['h'] / 1000:g}, {s['b'] / 1000:g}, 0, 0, 0, 0, 0, 0, 0, 0"
        w(f"  {s['id']:4d}, DBUSER    , {s['name']:<18s}, CC, 0, 0, 0, 0, 0, 0, YES, NO, {dims}")
    w("")
    if md.thks:
        w("*THICKNESS    ; Thickness")
        w("; iTHK, NAME, TYPE, bSAME, THIK-IN, THIK-OUT, bOFFSET, OFFTYPE, VALUE ; TYPE=VALUE")
        for t in sorted(md.thks):
            w(f"  {t:4d}, VALUE, {t}, YES, {t / 1000:g}, 0,  NO, 0, 0")
        w("")
    w("*STLDCASE    ; Static Load Cases")
    w("; LCNAME, LCTYPE, DESC")
    w("   DL   , D , ")
    w("   LL   , L , ")
    w("")
    xs = [p[0] for p in md.nodes] or [0]
    ys = [p[1] for p in md.nodes] or [0]
    lx, ly = max(xs) - min(xs), max(ys) - min(ys)
    w("*STORY    ; Story")
    w(";  NAME=NAME, LEVEL, bFLDIAP, WINDWX, WINDWY, WINDCX, WINDCY, ECCX, ECCY, IECCX, IECCY, TAFX, TAFY, WTAFX, WTAFY, AreaPosNum")
    for s in stories:
        w(f"   NAME={s['name']}, {s['level']:g}, {'YES' if s.get('diaphragm', True) else 'NO '}, {lx:.4g}, {ly:.4g}, "
          f"{lx / 2:.4g}, {ly / 2:.4g}, {0.05 * lx:.4g}, {0.05 * ly:.4g}, 0, 0, 1, 1, {0.15 * lx:.4g}, {0.15 * ly:.4g}, 0")
    w("")
    w(DGN_CONC)
    rb = [s for s in sorted(md.secs.values(), key=lambda s: s["id"]) if s["kind"] in HORZ and s["design"].get("pos")]
    if rb:
        w("*REBAR-BEAM    ; Modify Beam Rebar Data")
        w("; iSEC, iSUBSEC, SBARNAME, DT, DB, CRACK, iDEFLEC, SIDEBAR, iSIDENUM, STIRNAME, SKINNAME, bSAMETOPBOT, bSAMEIMJ, bSAMELAYER ; line 1")
        w("; iTIARR, iTIRB1, iTIRB2, TINAME1, TINAME2, iBIARR, iBIRB1, iBIRB2, BINAME1, BINAME2, ISPACE, iISRBN, nISkin ; line 2")
        w("; iTMARR, iTMRB1, iTMRB2, TMNAME1, TMNAME2, iBMARR, iBMRB1, iBMRB2, BMNAME1, BMNAME2, MSPACE, iMSRBN, nMSkin ; line 3")
        w("; iTJARR, iTJRB1, iTJRB2, TJNAME1, TJNAME2, iBJARR, iBJRB1, iBJRB2, BJNAME1, BJNAME2, JSPACE, iJSRBN, nJSkin ; line 4")
        for s in rb:
            z = _zones(s["design"])
            sname = next((_stir(p.get("stir"))[0] for p in z if _stir(p.get("stir"))[0]), "") or "D10"
            dt = 0.04 + int(sname[1:] or 10) / 1000.0 + 0.0115
            w(f"  {s['id']:4d},    0, {sname}, {dt:.4g}, {dt:.4g}, 0, 0, , 0, , , YES, YES, YES")
            for p in z:
                t1, t2, td1, td2 = _bar(p.get("top"))
                b1, b2, bd1, bd2 = _bar(p.get("bot"))
                _sn, sp, legs = _stir(p.get("stir"))
                td1, td2 = td1 or td2 or "D22", td2 or td1 or "D22"
                bd1, bd2 = bd1 or bd2 or "D22", bd2 or bd1 or "D22"
                w(f"       0, {t1}, {t2}, {td1}, {td2},   0, {b1}, {b2}, {bd1}, {bd2},   {sp:g}, {legs}, 0")
        w("")
    rc = [s for s in sorted(md.secs.values(), key=lambda s: s["id"]) if s["kind"] == "column" and s["design"].get("pos")]
    if rc:
        w("*REBAR-COLUMN    ; Modify Column Rebar Data")
        w("; iSEC, iSUBSEC, HOOP, RBNAME, bUseCornerRB, CornerRBNAME, iNQRB, iNROW, DO, SRBNAME, SPACE, iSRBN1, iSRBN2, iBHJRN, SRBNAME_C, SPACE_C, iSRBN1_C, iSRBN2_C, bSameRebar, iHookType")
        for s in rc:
            p = s["design"]["pos"][0]
            n1, _n2, dname, _d2 = _bar(p.get("main"))
            hn, hs, legs = _stir(p.get("hoop"))
            if not n1:
                continue
            dname = dname or "D22"
            hn = hn or "D10"
            hs = hs or 0.3
            nrow = max(2, n1 // 4 + 1)
            do = 0.04 + int(hn[1:]) / 1000.0 + int(dname[1:]) / 2000.0
            w(f"  {s['id']:4d},    0, {'SPIRAL' if s['shape'] == 'SR' else 'TIED'}, {dname}, NO, {dname}, {n1}, {nrow}, "
              f"{do:.4g}, {hn}, {hs:g}, {legs}, {legs}, 0, {hn}, {hs:g}, {legs}, {legs}, YES, 1")
        w("")
    w("*SELFWEIGHT    ; Self Weight")
    w("; X, Y, Z, GROUP")
    w("0, 0, -1, ")
    w("")
    w("*ENDDATA")
    with open(path, "w", encoding="cp949", errors="replace", newline="\r\n") as f:
        f.write("\n".join(L) + "\n")
    log(f"MIDAS Gen 텍스트 저장: {path} (절점 {len(md.nodes)} · 요소 {len(md.elems)} · 단면 {len(md.secs)} · "
        f"보 배근 {len(rb)} · 기둥 배근 {len(rc)})")
