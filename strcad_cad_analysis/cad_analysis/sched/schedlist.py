"""구조 일람표(보·거더·기둥 리스트) DXF 읽기 + 구조도면 분석 부재와 매칭.

일람표는 보통 모든 층이 한 장(또는 몇 장)에 묶여 있다. 부호 앞의 층 표시로 층을 나눈다:
    -1G1 / B1G1 = 지하1층 G1,   1G1 / 1FG1 = 1층 G1,   RG1 = 지붕층 G1,   G1 = 층 표시 없음(모든 층 공통)

표 읽기 (글자·치수선 위치만 사용 — 한글이 깨진 파일도 읽힘):
    · 부호 글자(-1G1, RB3, -2C1 …) = 부재 칸의 머리. 같은 줄 이웃 부호와의 가운데까지가 그 부재 칸
    · 부호 바로 아래 줄 글자 = 위치 머리(외단부/중앙부/내단부/양단부 …) → 위치 칸
    · 위치 칸 안의 치수선: 가로 = b, 세로 = h
    · 값 글자: '4-D22' = 철근 (보: 위 줄 = 상부근, 다음 줄 = 하부근 / 기둥: 주근), 'D10@200' = 늑근(보)·대근(기둥),
      '-' = 없음, '500x700' = 단면 크기
entry = {"code": "-1G1", "story": "-1", "name": "G1", "kind": "girder", "b": 350, "h": 650,
         "pos": [{"pos": "단부", "b", "h", "top", "bot", "stir"}, …]   (기둥: "main", "hoop"),
         "file": "…", "sheet": 1}
"""
from __future__ import annotations

import math
import os
import re
from collections import Counter, defaultdict

PREFIX = r"(?P<st>-\s?\d{1,2}|B\d{1,2}F?|\d{1,2}F?|PH\d?|R)"
CODE = r"(?P<code>(?P<letters>[A-Z]{1,3})(?P<num>\d{1,3})[A-Za-z]?(?:-\d)?)"
NAME_RE = re.compile(rf"^{PREFIX}?{CODE}$")
BAR_RE = re.compile(r"^\d+(?:/\d+)?\s*-\s*[A-Z]{0,4}D\d{2}(?:\s*\+\s*\d+\s*-\s*[A-Z]{0,4}D\d{2})*$")
STIR_RE = re.compile(r"^(?:\d+\s*-\s*)?[A-Z]{0,4}D\d{2}\s*@\s*\d{2,4}(?:\s*\(.*\))?$")
SIZE_RE = re.compile(r"^\(?\s*(\d{3,4})\s*[xX×*]\s*(\d{3,4})\s*\)?$")
DASH = ("-", "—", "–", "/")
KIND_OF = {"C": "column", "G": "girder", "B": "beam", "W": "wall", "S": "slab", "F": "footing"}
HORZ = ("girder", "beam")


# ---------------------------------------------------------------------------- 이름 · 층
def parse_code(text):
    """'-1G1' → ('-1', 'G1', 'girder');  'RB3' → ('R', 'B3', 'beam');  'G1' → ('', 'G1', 'girder')"""
    t = re.sub(r"\s+", "", (text or "").strip().upper())
    m = NAME_RE.match(t)
    if not m:
        return None
    st = (m.group("st") or "").replace(" ", "")
    code = m.group("code")
    letters = m.group("letters")
    kind = KIND_OF.get(letters[-1])
    if kind is None:
        return None
    return st, code, kind


def story_key(s):
    """층 이름 → 비교용 키.  B1 / -1 / 지하1층 / B1F → 'B1',  1 / 1F / 1층 / 지상1층 → '1',
    R / RF / ROOF / 지붕 / 옥상 → 'R',  PH1 → 'PH1'.  모르면 대문자 원문."""
    if s is None:
        return ""
    t = str(s).strip().upper().replace(" ", "")
    if not t:
        return ""
    if t in ("R", "RF", "ROOF", "지붕", "지붕층", "옥상", "옥탑") or t.startswith("ROOF"):
        return "R"
    m = re.match(r"^PH(\d*)", t)
    if m:
        return "PH" + (m.group(1) or "1")
    m = re.match(r"^(?:-|B|지하)(\d{1,2})(?:F|층)?", t)
    if m:
        return "B" + str(int(m.group(1)))
    m = re.match(r"^(?:지상)?(\d{1,2})(?:F|층)?$", t)
    if m:
        return str(int(m.group(1)))
    m = re.search(r"(?:^|[^A-Z0-9])(B\d{1,2}|-\d{1,2}|\d{1,2}F|PH\d?|RF?)(?:[^A-Z0-9]|$)", t)
    if m:
        return story_key(m.group(1))
    return t


def story_from_name(sheet_name):
    """도면 이름에서 층 찾기 ('B1 구조평면도' → 'B1', '지하1층' → 'B1', '3F' → '3') — 없으면 ''"""
    t = (sheet_name or "").upper()
    for pat in (r"지하\s*(\d{1,2})\s*층", r"(?<![A-Z0-9])B(\d{1,2})F?(?![0-9])"):
        m = re.search(pat, t)
        if m:
            return "B" + str(int(m.group(1)))
    m = re.search(r"(?<![A-Z0-9])(\d{1,2})\s*(?:F|층)(?![A-Z0-9])", t)
    if m:
        return str(int(m.group(1)))
    if re.search(r"(?<![A-Z])(ROOF|RF|지붕|옥상)", t):
        return "R"
    m = re.search(r"(?<![A-Z])PH(\d?)", t)
    if m:
        return "PH" + (m.group(1) or "1")
    return ""


# ---------------------------------------------------------------------------- DXF 읽기
def _texts(msp):
    out = []
    for e in msp:
        t = e.dxftype()
        try:
            if t == "TEXT":
                p = e.dxf.insert
                if (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) and e.dxf.hasattr("align_point"):
                    p = e.dxf.align_point
                out.append((e.dxf.text.strip(), p.x, p.y, e.dxf.get("height", 100.0)))
            elif t == "MTEXT":
                p = e.dxf.insert
                for k, line in enumerate(e.plain_text().split("\n")):
                    h = e.dxf.get("char_height", 100.0)
                    out.append((line.strip(), p.x, p.y - k * h * 1.6, h))
            elif t == "INSERT":
                for a in e.attribs:
                    p = a.dxf.insert
                    if (a.dxf.get("halign", 0) or a.dxf.get("valign", 0)) and a.dxf.hasattr("align_point"):
                        p = a.dxf.align_point
                    out.append((a.dxf.text.strip(), p.x, p.y, a.dxf.get("height", 100.0)))
        except Exception:       # noqa: BLE001
            continue
    return [t for t in out if t[0]]


def _dims(msp):
    """→ [(x, y, 값, 'h'|'v')]  가로 치수 = 'h' (폭 b), 세로 치수 = 'v' (높이 h)"""
    out = []
    for e in msp.query("DIMENSION"):
        try:
            txt = (e.dxf.get("text", "") or "").strip()
            val = None
            if txt and txt != "<>":
                m = re.search(r"\d+(?:\.\d+)?", txt.replace(",", ""))
                val = float(m.group()) if m else None
            if val is None:
                val = float(e.get_measurement())
                try:
                    f = float(e.override().get("dimlfac", 1.0) or 1.0)
                    val *= f
                except Exception:       # noqa: BLE001
                    pass
            ang = float(e.dxf.get("angle", 0.0) or 0.0) % 180
            p1, p2 = e.dxf.get("defpoint2"), e.dxf.get("defpoint3")
            if p1 is not None and p2 is not None and not e.dxf.hasattr("angle"):
                ang = math.degrees(math.atan2(p2.y - p1.y, p2.x - p1.x)) % 180
            mp = e.dxf.get("text_midpoint") or e.dxf.defpoint
            o = "h" if (ang < 30 or ang > 150) else ("v" if 60 < ang < 120 else "")
            if o and val > 0:
                out.append((mp.x, mp.y, val, o))
        except Exception:       # noqa: BLE001
            continue
    return out


def _pos_label(headers):
    """위치 머리 글자들(왼→오) → 위치 이름. 한글이 깨져도 '앙'(중앙)이 남는 경우가 많아 그것으로 가름."""
    out = []
    n = len(headers)
    for k, h in enumerate(headers):
        t = h.replace(" ", "")
        if "중앙" in t or "앙" in t or "MID" in t.upper() or "CENTER" in t.upper():
            out.append("중앙")
        elif "외단" in t or t.upper() in ("EXT", "END-I", "I"):
            out.append("외단")
        elif "내단" in t or t.upper() in ("INT", "END-J", "J"):
            out.append("내단")
        elif "양단" in t or "단부" in t or "END" in t.upper():
            out.append("단부")
        elif "전" in t or "ALL" in t.upper():
            out.append("전체")
        else:
            out.append("")
    if any(not o for o in out):            # 못 읽은 머리: 개수와 순서로
        guess = {1: ["전체"], 2: ["단부", "중앙"], 3: ["외단", "중앙", "내단"]}.get(n)
        mid = [k for k, o in enumerate(out) if o == "중앙"]
        for k, o in enumerate(out):
            if o:
                continue
            if mid and n == 2:
                out[k] = "단부"
            elif mid and n == 3:
                out[k] = "외단" if k < mid[0] else "내단"
            elif guess:
                out[k] = guess[k]
            else:
                out[k] = f"위치{k + 1}"
    return out


def _cluster_rows(items, tol):
    rows = []
    for it in sorted(items, key=lambda r: -r[2]):
        if rows and abs(rows[-1][0] - it[2]) <= tol:
            rows[-1][1].append(it)
        else:
            rows.append([it[2], [it]])
    return rows


def parse_dxf(path, log=print, rect=None, cache=None):
    """일람표 DXF → entries (보·거더·기둥).
    rect: (x0, y0, x1, y1) 이 범위의 글자만 (합본 DXF 에서 일람표 도면 영역만 — 평면도 부재 표기를 일람표로 읽지 않게)
    cache: {} 를 넘기면 같은 파일을 여러 영역으로 읽을 때 한 번만 읽음"""
    key = os.path.abspath(path)
    if cache is not None and key in cache:
        texts, dims = cache[key]
    else:
        from cad_analysis.recog.dxf_loader import read_doc
        doc = read_doc(path)                 # 못 읽는 DXF(이름 없는 표 항목 등)도 고쳐서 읽음
        msp = doc.modelspace()
        texts = _texts(msp)
        dims = _dims(msp)
        if cache is not None:
            cache[key] = (texts, dims)
    if rect:
        x0, y0, x1, y1 = rect
        texts = [t for t in texts if x0 <= t[1] <= x1 and y0 <= t[2] <= y1]
        dims = [d for d in dims if x0 <= d[0] <= x1 and y0 <= d[1] <= y1]
    fname = os.path.basename(path)
    heads = []
    for s, x, y, h in texts:
        pc = parse_code(s)
        if pc and pc[2] in ("girder", "beam", "column", "wall", "slab"):
            heads.append({"text": s, "x": x, "y": y, "h": h, "st": pc[0], "code": pc[1], "kind": pc[2]})
    if not heads:
        log(f"일람표 {fname}: 부호(G1, -1C1 …)를 찾지 못했습니다.")
        return []
    # 머리 글자 높이가 고른 것만 (본문 속 우연한 글자 제외)
    hs = sorted(h["h"] for h in heads)
    hmed = hs[len(hs) // 2]
    heads = [h for h in heads if 0.6 * hmed <= h["h"] <= 1.6 * hmed]
    # 같은 줄(행) 묶기
    rows = _cluster_rows([(h, h["x"], h["y"]) for h in heads], tol=hmed * 0.8)
    row_y = [r[0] for r in rows]
    gaps_y = [a - b for a, b in zip(row_y, row_y[1:]) if a - b > hmed * 5]
    entries = []
    for ri, (yrow, items) in enumerate(rows):
        hs_ = sorted([it[0] for it in items], key=lambda h: h["x"])
        xs = [h["x"] for h in hs_]
        gx = [b - a for a, b in zip(xs, xs[1:])]
        typ_dx = sorted(gx)[len(gx) // 2] if gx else None
        # 아래 경계 = 아래쪽 다음 부호 줄 (x 범위가 겹치는 줄) — 없으면 줄 간격 중앙값
        below = [r for r in rows if r[0] < yrow - hmed * 3]
        for k, hd in enumerate(hs_):
            dx_l = (xs[k] - xs[k - 1]) if k > 0 else (typ_dx or None)
            dx_r = (xs[k + 1] - xs[k]) if k + 1 < len(xs) else (typ_dx or None)
            if dx_l is None and dx_r is None:
                dx_l = dx_r = hmed * 25
            dx_l = dx_l or dx_r
            dx_r = dx_r or dx_l
            # 같은 장의 다른 표로 넘어가는 큰 틈은 끊음
            if dx_l > 2.2 * (typ_dx or dx_l):
                dx_l = typ_dx or dx_l
            if dx_r > 2.2 * (typ_dx or dx_r):
                dx_r = typ_dx or dx_r
            x0, x1 = hd["x"] - dx_l / 2, hd["x"] + dx_r / 2
            yb = None
            for r in below:
                if any(x0 - hmed < it[0]["x"] < x1 + hmed for it in r[1]):
                    yb = r[0]
                    break
            if yb is None:          # 맨 아래 줄: 같은 열 위쪽 줄과의 간격만큼
                above = [r for r in rows if r[0] > yrow + hmed * 3
                         and any(x0 - hmed < it[0]["x"] < x1 + hmed for it in r[1])]
                if above:
                    yb = yrow - (min(r[0] for r in above) - yrow)
                else:
                    yb = yrow - (max(gaps_y) if gaps_y else hmed * 40)
            y_top = yrow + hmed
            cell = [t for t in texts if x0 <= t[1] <= x1 and yb + hmed * 0.1 < t[2] < y_top and t[0] != hd["text"]]
            ent = _read_cell(hd, cell, [d for d in dims if x0 <= d[0] <= x1 and yb < d[1] < y_top], x0, x1, hmed)
            ent["file"] = fname
            ent["path"] = os.path.abspath(path)
            ent["box"] = [round(x0), round(yb + hmed * 1.2), round(x1), round(y_top)]   # 이 부재 칸 범위 (아래 줄 부호 글자는 빼고, 휴대폰 '일람표 도면 보기')
            entries.append(ent)
    nk = defaultdict(int)
    for e in entries:
        nk[e["kind"]] += 1
    log(f"일람표 {fname}: 부재 {len(entries)}개 (" + ", ".join(f"{KO.get(k, k)} {v}" for k, v in nk.items()) + ")")
    return entries


KO = {"column": "기둥", "girder": "거더", "beam": "보", "wall": "벽", "slab": "슬래브"}


def _read_cell(hd, cell, dims, x0, x1, hmed):
    kind = hd["kind"]
    # 위치 머리 = 부호 바로 아래 (글자 높이 4배 안쪽)의 값 아닌 글자
    hdr = [t for t in cell if hd["y"] - hmed * 5 < t[2] < hd["y"] - hmed * 0.5
           and not (BAR_RE.match(t[0]) or STIR_RE.match(t[0]) or SIZE_RE.match(t[0]) or t[0] in DASH
                    or parse_code(t[0]) or re.fullmatch(r"\d+", t[0]))]
    hdr = sorted(hdr, key=lambda t: t[1])
    # 같은 자리 겹친 머리 하나로
    hx = []
    for t in hdr:
        if not hx or t[1] - hx[-1][1] > hmed * 3:
            hx.append(t)
    cols = [t[1] for t in hx] or [hd["x"]]
    labels = _pos_label([t[0] for t in hx]) if hx else ["전체"]
    bounds = [x0] + [(a + b) / 2 for a, b in zip(cols, cols[1:])] + [x1]

    reach = max((x1 - x0) / 5.0, hmed * 4)          # 위치 칸 가운데에서 이만큼 안쪽 글자만 (옆 표·도곽 글자 제외)

    def col_of(x):
        for k in range(len(cols)):
            if bounds[k] <= x <= bounds[k + 1] and abs(x - cols[k]) <= reach:
                return k
        return None

    vals = [t for t in cell if (BAR_RE.match(t[0]) or STIR_RE.match(t[0]) or t[0] in DASH or SIZE_RE.match(t[0]))
            and col_of(t[1]) is not None]
    pos = [{"pos": labels[k]} for k in range(len(cols))]
    rows = _cluster_rows([(t, t[1], t[2]) for t in vals], tol=hmed * 0.6)
    bar_rows = []
    for _y, its in rows:
        txts = [it[0][0] for it in its]
        if any(STIR_RE.match(s) for s in txts):
            key = "hoop" if kind == "column" else "stir"
            for it in its:
                k = col_of(it[0][1])
                if k is not None and STIR_RE.match(it[0][0]):
                    pos[k][key] = it[0][0].replace(" ", "")
            continue
        if any(SIZE_RE.match(s) for s in txts):
            for it in its:
                m = SIZE_RE.match(it[0][0])
                k = col_of(it[0][1])
                if m and k is not None:
                    pos[k]["b"], pos[k]["h"] = float(m.group(1)), float(m.group(2))
            continue
        if any(BAR_RE.match(s) for s in txts) or all(s in DASH for s in txts):
            bar_rows.append(its)
    keys = ("main",) if kind == "column" else ("top", "bot")
    for ri, its in enumerate(bar_rows):
        key = keys[ri] if ri < len(keys) else f"bar{ri + 1}"
        for it in its:
            k = col_of(it[0][1])
            if k is None:
                continue
            s = it[0][0].replace(" ", "")
            pos[k][key] = "" if s in DASH else s
    for d in dims:
        k = col_of(d[0])
        if k is None:
            continue
        kk = "b" if d[3] == "h" else "h"
        if kk not in pos[k] or d[2] > pos[k][kk]:
            pos[k][kk] = round(d[2])
    # 한 위치만 치수가 있으면 나머지도 같은 단면으로
    bs = [p.get("b") for p in pos if p.get("b")]
    hs = [p.get("h") for p in pos if p.get("h")]
    for p in pos:
        if not p.get("b") and bs:
            p["b"] = bs[0]
        if not p.get("h") and hs:
            p["h"] = max(hs)
    for p in pos:                                      # 기둥의 '-'뿐인 줄(콘크리트 강도 등)
        for k in [k for k in p if k.startswith("bar") and not p[k]]:
            del p[k]
    pos = [p for p in pos if len(p) > 1] or pos
    b = max((p.get("b") or 0 for p in pos), default=0)
    h = max((p.get("h") or 0 for p in pos), default=0)
    if kind == "column" and b and h and h > b:
        b, h = h, b
    return {"code": hd["text"].replace(" ", ""), "story": hd["st"], "name": hd["code"], "kind": kind,
            "b": b or None, "h": h or None, "pos": pos}


# ---------------------------------------------------------------------------- 보기용 글자
def size_text(e):
    if e.get("b") and e.get("h"):
        return f"{e['b']:.0f}×{e['h']:.0f}"
    return "~"


def rebar_text(e):
    """한 줄 요약: 보 = 상부/하부/늑근 (위치별 '/'), 기둥 = 주근 · 대근"""
    ps = e.get("pos") or []
    if e["kind"] == "column":
        return " · ".join(x for x in (
            "/".join(sorted({p.get("main", "") for p in ps if p.get("main")})),
            "/".join(sorted({p.get("hoop", "") for p in ps if p.get("hoop")}))) if x)

    def j(key):
        v = [p.get(key) or "-" for p in ps]
        return "/".join(v) if any(x != "-" for x in v) else ""
    parts = []
    for key, ko in (("top", "상"), ("bot", "하"), ("stir", "늑")):
        s = j(key)
        if s:
            parts.append(f"{ko} {s}")
    return " · ".join(parts)


def story_ko(st):
    k = story_key(st)
    return k or "공통"


# ---------------------------------------------------------------------------- 매칭
def candidates(entries, name, kind=None):
    pc = parse_code(name)
    code = pc[1] if pc else (name or "").upper()
    out = [e for e in entries if e["name"] == code]
    if kind in HORZ:
        out = [e for e in out if e["kind"] in HORZ] or out
    elif kind:
        out = [e for e in out if e["kind"] == kind] or out
    return out, (pc[0] if pc else "")


def pick(entries, name, kind, story):
    """부재 이름 + 도면 층 → 일람표 항목 (없으면 None, 여러 층 중 못 고르면 'ambiguous')"""
    cands, own = candidates(entries, name, kind)
    if not cands:
        return None
    want = story_key(own) if own else story_key(story)
    if want:
        same = [e for e in cands if story_key(e["story"]) == want]
        if same:
            return same[0]
    common = [e for e in cands if not e["story"]]
    if common:
        return common[0]
    if len({story_key(e["story"]) for e in cands}) == 1 and not want:
        return cands[0]
    return "ambiguous" if not want else None


LC = "_Listcheck"
LC_NOTE = "일람표 확인:"


def strip_listcheck(res):
    """앞선 일람표 가져오기의 '_Listcheck' 표시와 비고를 지움 (다시 가져올 때)."""
    n = 0
    for m in res.members:
        if m.name and m.name.endswith(LC):
            m.name = m.name[:-len(LC)]
            n += 1
        if m.notes:
            m.notes = [t for t in m.notes if not t.startswith(LC_NOTE)]
    return n


def _mark(m, why):
    if not m.name.endswith(LC):
        m.name = m.name + LC
    m.notes.append(f"{LC_NOTE} {why}")


def _why(m, e):
    if m.kind == "column":
        return (f"도면 {max(m.b, m.h):.0f}×{min(m.b, m.h):.0f} ↔ 일람표 {e['code']} {size_text(e)}")
    return f"도면 폭 {m.width:.0f} ↔ 일람표 {e['code']} b {e['b']:.0f}" + (f"×{e['h']:.0f}" if e.get("h") else "")


def match(res, entries, story="", log=print, apply=True, listcheck=False):
    """분석 결과(한 층 도면)의 부재 ↔ 일람표.  → rows [{name, kind, n, entry, status, note, members}]
    listcheck=True: 안 맞는 부재 이름 뒤에 '_Listcheck' + 비고에 이유 (일람표 가져오기)"""
    if listcheck:
        strip_listcheck(res)
    groups = defaultdict(list)
    for m in res.members:
        if m.name and m.kind in ("column", "girder", "beam", "wall"):
            groups[(m.name, m.kind if m.kind not in HORZ else "H")].append(m)
    rows = []
    for (name, kk), ms in sorted(groups.items(), key=lambda kv: (kv[0][1], _nat(kv[0][0]))):
        kind = ms[0].kind
        e = pick(entries, name, kind, story)
        row = {"name": name, "kind": kind, "n": len(ms), "entry": None, "status": "", "note": "", "members": ms}
        if e is None:
            row["status"] = "일람표 없음"
        elif e == "ambiguous":
            cands, _ = candidates(entries, name, kind)
            row["status"] = "층 선택 필요"
            row["note"] = "일람표에 " + ", ".join(sorted({story_ko(c["story"]) for c in cands})) + \
                          " 층 것이 있음 — Story에서 이 도면의 층을 정하세요"
        else:
            row["entry"] = e
            row["status"], row["note"] = _compare(ms, e)
            row["off"] = [m for m in ms if _off(m, e)]
            if row["status"] in ("크기 다름", "일부 다름"):            # 다른 층 일람표 단면과 같으면 알려 줌 (도면 기둥이 아래층 것일 때 등)
                alts = [c for c in candidates(entries, name, kind)[0] if c is not e and _compare(ms, c)[0] == "일치"]
                if alts:
                    row["note"] += " (" + ", ".join(f"{c['code']} {size_text(c)}" for c in alts[:2]) + " 과 같음)"
            if apply:
                for m in ms:
                    _apply(m, e)
        rows.append(row)
    if apply:
        _apply_schedule(res, rows)
    if listcheck:
        nmk = 0
        for r in rows:
            e = r["entry"]
            if r["status"] == "일람표 없음":
                for m in r["members"]:
                    _mark(m, f"일람표에 '{r['name']}' 없음 (층 {story_key(story) or '미정'})")
                    nmk += 1
            elif r["status"] == "층 선택 필요":
                for m in r["members"]:
                    _mark(m, r["note"])
                    nmk += 1
            elif e:
                for m in r.get("off") or []:
                    _mark(m, _why(m, e))
                    nmk += 1
        log(f"일람표와 안 맞는 부재 {nmk}개 → 이름 뒤 '{LC}', 이유는 부재 정보 비고에")
    n_ok = sum(1 for r in rows if r["entry"])
    log(f"일람표 매칭 ({story_key(story) or '층 미정'}): 부재명 {len(rows)}종 중 {n_ok}종 연결 · "
        f"없음 {sum(r['status'] == '일람표 없음' for r in rows)} · "
        f"층 선택 필요 {sum(r['status'] == '층 선택 필요' for r in rows)}")
    return rows


def unused(entries, rows, story=""):
    """이 층 도면에 없는 일람표 부재 (같은 층 또는 공통)"""
    used = {id(r["entry"]) for r in rows if r["entry"]}
    want = story_key(story)
    return [e for e in entries if id(e) not in used and (not e["story"] or not want or story_key(e["story"]) == want)]


def _off(m, e):
    if m.kind == "column":
        if m.shape == "round" or not (e.get("b") and e.get("h")):
            return False
        return abs(max(m.b, m.h) - e["b"]) > 20 or abs(min(m.b, m.h) - e["h"]) > 20
    return bool(e.get("b") and m.width and abs(m.width - e["b"]) > 20)


def _compare(ms, e):
    notes = []
    n_off = 0
    if e["kind"] == "column":
        cnt = Counter((round(max(m.b, m.h)), round(min(m.b, m.h))) for m in ms if m.shape != "round")
        if e.get("b") and e.get("h") and cnt:
            off = [(d, n) for d, n in cnt.most_common() if abs(d[0] - e["b"]) > 20 or abs(d[1] - e["h"]) > 20]
            if off:
                n_off += sum(n for _d, n in off)
                notes.append("도면 " + ", ".join(f"{a}×{b}" + (f" {n}개" if len(ms) > 1 else "") for (a, b), n in off[:3])
                             + f" ↔ 일람표 {size_text(e)}" + (f" (전체 {len(ms)}개)" if len(ms) > 1 else ""))
    else:
        cnt = Counter(round(m.width) for m in ms if m.width)
        if e.get("b") and cnt:
            off = [(w, n) for w, n in cnt.most_common() if abs(w - e["b"]) > 20]
            if off:
                n_off += sum(n for _w, n in off)
                notes.append("도면 폭 " + ", ".join(f"{w}" + (f" {n}개" if len(ms) > 1 else "") for w, n in off[:3])
                             + f" ↔ 일람표 b {e['b']:.0f}" + (f" (전체 {len(ms)}개)" if len(ms) > 1 else ""))
        if (e["kind"] in HORZ) != (ms[0].kind in HORZ):
            notes.append(f"종류 다름 (도면 {KO.get(ms[0].kind)} · 일람표 {KO.get(e['kind'])})")
    if not notes:
        return "일치", ""
    if n_off and n_off * 2 < len(ms):
        return "일부 다름", " · ".join(notes)
    return "크기 다름", " · ".join(notes)


def _apply(m, e):
    d = {"code": e["code"], "story": e["story"], "b": e.get("b"), "h": e.get("h"),
         "pos": [dict(p) for p in e.get("pos", [])], "src": e.get("file", "")}
    if e.get("at"):
        d["at"] = {"type": e["at"].get("type"), "row": dict(e["at"].get("row") or {})}
    m.design = d
    if m.kind in HORZ and e.get("h"):
        m.depth = float(e["h"])


def _apply_schedule(res, rows):
    """부재리스트(res.schedule)에 일람표 단면 채우기 (사용자가 고친 항목은 그대로)"""
    from cad_analysis.sched import schedule as SC
    if getattr(res, "schedule", None) is None:
        res.schedule = []
    for r in rows:
        e = r["entry"]
        if not e:
            continue
        kind = r["kind"] if r["kind"] in SC.KINDS else "other"
        se = SC.find(res.schedule, kind, r["name"])
        b = f"{e['b']:.0f}" if e.get("b") else ""
        h = f"{e['h']:.0f}" if e.get("h") else ""
        if se is None:
            res.schedule.append({"id": SC.next_id(res.schedule), "kind": kind, "name": r["name"], "b": b, "h": h,
                                 "src": "일람표", "meas_b": "", "meas_h": "", "status": "", "note": e["code"],
                                 "rebar": rebar_text(e)})
        elif se.get("src") != "사용자":
            se["b"], se["h"], se["src"] = b or se.get("b", ""), h or se.get("h", ""), "일람표"
            se["rebar"] = rebar_text(e)
            se["note"] = se.get("note") or e["code"]


def _nat(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s or "")]
