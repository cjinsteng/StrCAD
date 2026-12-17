"""중심선 축(그리드) 읽기 — 그리드 레이어의 긴 선 + 축 번호(버블 안 X1, Y1, A, 1 …)

· 같은 방향·같은 위치(30mm 이내)의 끊긴 선(점선 조각)은 하나의 축으로 합침, 3m 미만은 버림
· 축 끝 바깥쪽 버블(원) 안 글자를 축 이름으로 — (v2.74) 버블 없는 선 · 안쪽 보조선은 축 아님, 테두리 버블의 메인 축만 (_border_only)
· 결과 형식 {name, p1, p2, ang, grp} — 휴대폰 현장조사 스케치 축과 같은 방식으로 쓰기 위함
· snap_members: 축 근처(폭/2+100mm, 200~600mm)의 부재를 축선 위로 옮김 (중심선에 맞춰 깔끔하게)
"""
from __future__ import annotations

import math
import re

from cad_analysis.common.model import role_parts

AX_RE = re.compile(r"^(?=.*[A-Z0-9])[A-Z]{0,2}-?\d{0,3}[A-Z]?'?$")


def _label_ok(t):
    s = t.strip().upper().replace(" ", "")
    return 1 <= len(s) <= 5 and bool(AX_RE.match(s)), s


def grid_segments(dd, roles, min_seg=300.0):
    """축(그리드) 역할 레이어의 선분 — 축 읽기 기본 대상"""
    return [s for name, ld in dd.layers.items() if "grid" in role_parts(roles.get(name, "ignore"))
            for s in ld.segments if s.length >= min_seg]


def axis_marks(dd, rect=None, pad=0.08):
    """축 이름처럼 보이는 짧은 글자 [[글자, x, y, 높이], …] (영역 조금 바깥까지 — 버블은 테두리 밖에 있기도 함)
    휴대폰 '축 인식'이 이미지로 넣은 도면에서도 축을 찾도록 같이 보냄"""
    if rect:
        x0, y0, x1, y1 = rect
        mx, my = (x1 - x0) * pad, (y1 - y0) * pad
        x0, y0, x1, y1 = x0 - mx, y0 - my, x1 + mx, y1 + my
    out = []
    for ld in dd.layers.values():
        for t in ld.texts:
            ok, s = _label_ok(t.text)
            if not ok or len(s) > 4:
                continue
            if rect and not (x0 <= t.x <= x1 and y0 <= t.y <= y1):
                continue
            out.append([s, round(t.x), round(t.y), round(max(t.height, 1.0))])
            if len(out) >= 4000:
                return out
    return out


def read_axes(dd, roles, log=print, min_len=3000.0, segs=None):
    """segs: 축 대상 선 (None = 축 역할 레이어 전부 — 축 읽기 창에서 고른 선을 넘기면 그 선만)"""
    if segs is None:
        segs = grid_segments(dd, roles)
    else:
        min_len = min(min_len, 1000.0)              # 직접 고른 선은 짧아도 축 (점선 조각은 아래에서 합침)
    if not segs:
        return []
    lines = []
    for s in sorted(segs, key=lambda s: -s.length):
        ang = math.atan2(s.y2 - s.y1, s.x2 - s.x1) % math.pi
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        off = nx * s.x1 + ny * s.y1
        t0, t1 = sorted((ux * s.x1 + uy * s.y1, ux * s.x2 + uy * s.y2))
        for L in lines:
            da = abs(L["ang"] - ang)
            da = min(da, math.pi - da)
            if da < math.radians(0.5) and abs((L["nx"] * s.x1 + L["ny"] * s.y1) - L["off"]) < 30:
                tt = sorted((L["ux"] * s.x1 + L["uy"] * s.y1, L["ux"] * s.x2 + L["uy"] * s.y2))
                L["t0"], L["t1"] = min(L["t0"], tt[0]), max(L["t1"], tt[1])
                break
        else:
            lines.append({"ang": ang, "ux": ux, "uy": uy, "nx": nx, "ny": ny, "off": off, "t0": t0, "t1": t1})
    strict = segs_given = segs is not None and min_len <= 1000.0
    longest = max((L["t1"] - L["t0"] for L in lines), default=0)
    if strict:                                       # 고른 선 = 그대로 축 (같은 자리 조각만 합침, 아주 짧은 표시선만 뺌)
        lines = [L for L in lines if L["t1"] - L["t0"] >= 1000.0]
    else:
        lines = [L for L in lines if L["t1"] - L["t0"] >= max(min_len, 0.1 * longest)]   # 짧은 보조 중심선은 축 아님
    if not lines:
        return []
    from cad_analysis.recog.classifier import parse_label
    circles = [(cx, cy, r) for ld in dd.layers.values() for cx, cy, r in ld.circles if 150 <= r <= 2500]
    texts = []
    for name, ld in dd.layers.items():
        u = name.upper()
        axis_layer = "grid" in role_parts(roles.get(name, "ignore")) or any(
            k in u for k in ("CEN", "GRID", "AXIS", "축", "BUB", "SYM"))
        for t in ld.texts:
            ok, s = _label_ok(t.text)
            if not ok:
                continue
            bub = any(math.dist((cx, cy), (t.x, t.y)) <= r * 1.1 for cx, cy, r in circles)
            info = parse_label(t.text)
            if not (axis_layer or bub) or (info and info.get("type") in ("column", "girder", "beam", "wall")
                                           and not bub):
                continue                       # 부재 표기(C1, G1 …)는 버블 안이 아니면 축 이름 아님
            texts.append((t.x, t.y, s, max(t.height, 100.0), bub))
    out = []
    for L in lines:
        name, best, bpos = "", 1e18, None
        for t_end, sgn in ((L["t0"], -1), (L["t1"], 1)):
            ex = L["ux"] * t_end + L["nx"] * L["off"]
            ey = L["uy"] * t_end + L["ny"] * L["off"]
            for (tx, ty, s, h, bub) in texts:
                along = (tx - ex) * L["ux"] * sgn + (ty - ey) * L["uy"] * sgn      # 끝에서 바깥쪽으로
                across = abs((tx - ex) * L["nx"] + (ty - ey) * L["ny"])
                if not bub:                              # (v2.74) 축 이름 = 버블(원) 안 글자만 — 버블 없는 선은 축 아님
                    continue
                if strict:                               # 고른 선: 그 선의 연장선 위 버블 (멀어도 — 축선이 조각으로 끊겨 있음)
                    if along >= -max(2 * h, 600) and across <= max(1.0 * h, 700):
                        sc = across + abs(along) * 0.02 - 500
                        if sc < best:
                            best, name, bpos = sc, s, (tx, ty)
                    continue
                far = max(25 * h, 20000) if bub else max(8 * h, 4000)            # 버블은 치수선 너머 멀리 있기도 함
                if -max(2 * h, 600) <= along <= far and across <= max(2 * h, 700):
                    sc = across + abs(along) * 0.3 - (500 if bub else 0)
                    if sc < best:
                        best, name, bpos = sc, s, (tx, ty)
        p1 = (L["ux"] * L["t0"] + L["nx"] * L["off"], L["uy"] * L["t0"] + L["ny"] * L["off"])
        p2 = (L["ux"] * L["t1"] + L["nx"] * L["off"], L["uy"] * L["t1"] + L["ny"] * L["off"])
        out.append({"name": name, "p1": (round(p1[0], 1), round(p1[1], 1)), "p2": (round(p2[0], 1), round(p2[1], 1)),
                    "ang": round(math.degrees(L["ang"]), 3), "off": L["off"], "_sc": best, "_b": bpos, "_u": (L["ux"], L["uy"])})
    out = _border_only(out, log)                     # (v2.74) 테두리 버블에 이어진 메인 축만 (안쪽 작은 선 · 버블 없는 선 버림)
    if not out:
        return []
    # 방향 묶음: 가장 긴 축과 나란한 것 = A, 나머지 = B
    main = max(out, key=lambda a: math.dist(a["p1"], a["p2"]))["ang"]
    for a in out:
        d = abs(a["ang"] - main) % 180
        a["grp"] = "A" if min(d, 180 - d) < 45 else "B"
    if segs_given:                                   # 고른 선 하나하나가 축 — 빠뜨리지 않음
        best_of = {}
        for a in out:                                # 같은 이름이 둘이면 이름 글자에 더 가까운 쪽만 그 이름
            if a["name"] and (a["name"] not in best_of or a["_sc"] < best_of[a["name"]]["_sc"]):
                best_of[a["name"]] = a
        out = [a for a in out if not a["name"] or best_of.get(a["name"]) is a]     # 같은 이름 둘 = 한 축 (버블에 더 가까운 선만)
        used = {a["name"] for a in out if a["name"]}
        k = 0
        for a in sorted([a for a in out if not a["name"]], key=lambda a: (a["grp"], a["off"])):
            k += 1                                   # 이름(버블)을 못 찾은 선 = ?1, ?2 … (진짜 이름과 안 겹치게 — 축 편집에서 이름 고치기)
            while f"?{k}" in used:
                k += 1
            a["name"] = f"?{k}"
            used.add(a["name"])
        for a in out:
            a.pop("off", None)
            a.pop("_sc", None)
            a.pop("_b", None)
            a.pop("_u", None)
        out.sort(key=lambda a: (a["grp"], _natkey(a["name"])))
        log(f"중심선 축 {len(out)}개 — 고른 선으로만 (" + ", ".join(a["name"] for a in out[:12]) + (" …" if len(out) > 12 else "") + ")")
        return out
    # 이름 없는 축: 같은 묶음의 이름 형식을 따라 자동 (X1… / Y1…)
    for g, auto in (("A", "X"), ("B", "Y")):
        grp = sorted([a for a in out if a["grp"] == g], key=lambda a: a["off"])
        named = [a for a in grp if a["name"]]
        if len(named) < max(1, len(grp) // 2):      # 이름이 절반도 안 읽히면 방향별 자동 이름
            for i, a in enumerate(grp, 1):
                a["name"] = f"{auto}{i}"
        else:
            for a in grp:
                if not a["name"]:
                    a["name"] = "?"
    seen = {}
    for a in sorted(out, key=lambda a: -math.dist(a["p1"], a["p2"])):
        if a["name"] != "?" and a["name"] in seen:
            continue
        seen.setdefault(a["name"] + ("" if a["name"] != "?" else str(len(seen))), a)
    out = list(seen.values())
    for a in out:
        a.pop("off", None)
        a.pop("_sc", None)
    out.sort(key=lambda a: (a["grp"], _natkey(a["name"])))
    log(f"중심선 축 {len(out)}개 (" + ", ".join(a["name"] for a in out[:12]) + (" …" if len(out) > 12 else "") + ")")
    return out


def _border_only(out, log=print):
    """(v2.74) 자동 축 읽기: 도면 테두리 쪽 버블에 이어진 메인 축만 — 버블 없는 선 · 안쪽 버블(보조 중심선)은 버림.
    방향별로 버블 위치를 축 방향으로 재어, 가장 바깥 줄(양 끝 12% 안)에 있는 버블만 테두리 버블."""
    named = [a for a in out if a["name"] and a.get("_b")]
    best = {}                                         # 버블 하나 = 축 하나 (그 버블에 가장 잘 맞는 선만 — 다른 방향 선이 우연히 겹쳐도)
    for a in named:
        k = (round(a["_b"][0]), round(a["_b"][1]))
        if k not in best or a["_sc"] < best[k]["_sc"]:
            best[k] = a
    named = [a for a in named if best[(round(a["_b"][0]), round(a["_b"][1]))] is a]
    drop = len(out) - len(named)
    keep = []
    groups = []
    for a in named:                                   # 방향 묶음 (5° 안)
        for g in groups:
            d = abs(g[0]["ang"] - a["ang"]) % 180
            if min(d, 180 - d) < 5:
                g.append(a)
                break
        else:
            groups.append([a])
    for g in groups:
        ux, uy = g[0]["_u"]
        pr = [a["_b"][0] * ux + a["_b"][1] * uy for a in g]
        lo, hi = min(pr), max(pr)
        span = hi - lo
        for a, v in zip(g, pr):
            if span < 1000 or v <= lo + 0.12 * span or v >= hi - 0.12 * span:
                keep.append(a)
            else:
                drop += 1
    for a in keep:
        a.pop("_b", None)
        a.pop("_u", None)
    if drop:
        log(f"축 읽기: 테두리 버블이 없는 선 {drop}개는 뺌 (버블 = 원 안 축 이름)")
    return keep


def _natkey(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", s)]


def _axis_frame(a):
    ang = math.radians(a["ang"])
    ux, uy = math.cos(ang), math.sin(ang)
    nx, ny = -uy, ux
    return ux, uy, nx, ny, nx * a["p1"][0] + ny * a["p1"][1]


def snap_members(members, axes, log=print):
    """축 근처 부재를 축선 위로 (선부재: 나란한 축으로 평행이동, 기둥: 두 방향 축 교점 쪽으로)."""
    if not axes:
        return 0
    frames = [(a, *_axis_frame(a)) for a in axes]
    n = 0
    for m in members:
        if m.kind == "column":
            tol = min(max(0.5 * min(m.b, m.h) + 100, 200), 600)
            dx = dy = 0.0
            used = []
            for a, ux, uy, nx, ny, off in frames:
                d = nx * m.center[0] + ny * m.center[1] - off
                if abs(d) <= tol and not any(abs(nx * u[0] + ny * u[1]) > 0.9 for u in used):
                    if abs(d) > 1:
                        dx -= nx * d
                        dy -= ny * d
                    used.append((nx, ny))
            if dx or dy:
                m.center = (m.center[0] + dx, m.center[1] + dy)
                m.polygon = [(x + dx, y + dy) for x, y in m.polygon]
                m.notes.append(f"축선에 맞춤 (이동 {math.hypot(dx, dy):.0f})")
                n += 1
            continue
        if m.curved or m.p1 is None:
            continue
        tol = min(max(0.5 * m.width + 100, 200), 600)
        mx, my = (m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2
        best = None
        for a, ux, uy, nx, ny, off in frames:
            if abs(math.sin(math.radians(m.angle - a["ang"]))) > math.sin(math.radians(2)):
                continue
            d = nx * mx + ny * my - off
            if abs(d) <= tol and (best is None or abs(d) < abs(best[0])):
                best = (d, nx, ny, a)
        if best and abs(best[0]) > 1:
            d, nx, ny, a = best
            sx, sy = -nx * d, -ny * d
            m.p1 = (m.p1[0] + sx, m.p1[1] + sy)
            m.p2 = (m.p2[0] + sx, m.p2[1] + sy)
            if m.c1:
                m.c1 = (m.c1[0] + sx, m.c1[1] + sy)
            if m.c2:
                m.c2 = (m.c2[0] + sx, m.c2[1] + sy)
            m.notes.append(f"축 {a['name']} 선에 맞춤 ({abs(d):.0f} 이동)")
            n += 1
    if n:
        log(f"축선에 맞춤: {n}개 부재")
    return n


def dedupe_linear(members, log=print):
    """같은 자리에 겹쳐 그려진 선부재 하나로 합침 — 길이는 합집합, 폭은 큰 쪽.
    벽·조적은 서로, 거더·보는 서로 같은 묶음 (거더와 보는 같은 선에 있을 수 없음). 이름 있는 쪽 우선."""
    def fam(k):
        return "W" if k in ("wall", "masonry") else ("H" if k in ("girder", "beam") else k)
    lin = [m for m in members if m.kind != "column" and not m.curved and m.p1 is not None]
    lin.sort(key=lambda m: -math.dist(m.p1, m.p2))
    drop = set()
    for i, a in enumerate(lin):
        if id(a) in drop:
            continue
        ang = math.radians(a.angle)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        ta = sorted((ux * a.p1[0] + uy * a.p1[1], ux * a.p2[0] + uy * a.p2[1]))
        oa = nx * a.p1[0] + ny * a.p1[1]
        for b in lin[i + 1:]:
            if id(b) in drop or fam(b.kind) != fam(a.kind):
                continue
            if abs(math.sin(math.radians(b.angle - a.angle))) > math.sin(math.radians(3)):
                continue
            ob = nx * (b.p1[0] + b.p2[0]) / 2 + ny * (b.p1[1] + b.p2[1]) / 2
            if abs(ob - oa) > max(a.width, b.width) / 2:
                continue
            tb = sorted((ux * b.p1[0] + uy * b.p1[1], ux * b.p2[0] + uy * b.p2[1]))
            ov = min(ta[1], tb[1]) - max(ta[0], tb[0])
            if ov < 0.5 * (tb[1] - tb[0]):
                continue
            t0, t1 = min(ta[0], tb[0]), max(ta[1], tb[1])
            if (t0, t1) != tuple(ta):
                rev = (ux * a.p1[0] + uy * a.p1[1]) > (ux * a.p2[0] + uy * a.p2[1])
                q0 = (ux * t0 + nx * oa, uy * t0 + ny * oa)
                q1 = (ux * t1 + nx * oa, uy * t1 + ny * oa)
                a.p1, a.p2 = (q1, q0) if rev else (q0, q1)
                a.c1, a.c2 = a.p1, a.p2
                a.length_cc = a.length_clear = t1 - t0
                ta = [t0, t1]
            if b.width > a.width:
                a.width = b.width
            if not a.name and b.name:                  # 이름 있는 쪽의 이름·종류를 남김
                a.name, a.name_source, a.labels = b.name, b.name_source, list(b.labels)
                if fam(a.kind) == "H":
                    a.kind = b.kind
            a.notes.append(f"겹친 {b.kind} #{b.id} 합침")
            drop.add(id(b))
    if drop:
        members[:] = [m for m in members if id(m) not in drop]
        log(f"겹쳐 그려진 부재 {len(drop)}개 합침")
    return len(drop)
