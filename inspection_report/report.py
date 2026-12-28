# -*- coding: utf-8 -*-
"""정기점검 최종보고서의 내용과 쪽 나누기 (미리보기 · PDF · 한글 · 워드가 모두 이것을 씀)

어플 strcad_cad_analysis/mobile/modules/insp/report.js 를 그대로 옮긴 것이라 앱 보고서와 모양이 같음.
**한쪽을 고치면 다른 쪽도 고칠 것** — tests/test_same_as_app.py 가 둘이 만든 한글 · 워드 파일이 같은지 확인함.
PC 에만 있는 것: 측정값 표에 적은 값(D["sheet_v"]) · 붙임 자료(D["refs"] · D["atts"]) · 조치 확인서 사진과 날짜(D["act_x"]) · 쪽 여백과 머리말(D["pg"] = paper()) · 기술진마다 자격과 담당 ·
    글의 출처 b(고치면 어느 자료가 바뀌는지, edit.py 가 씀) · 종이 위에서 직접 고친 것(D["edit"] = edit.py 의 overlay)

build(D) → {"title", "pages": [[덩어리, …], …], "imgs": [사진 …], "none": 평가 안 한 항목 수}      D 는 content.data() 가 만듦
덩어리 = {k:"p", s 글자 모양, x 글} · {k:"g", h 빈 자리 mm} · {k:"t", W 칸 너비 mm, rows [{c:[칸], go 누르면 고칠 것}], head 제목 줄, line 테두리}
칸     = {x 글, s 글자 모양, bg 회색 바탕(1) 또는 색("#…"), img 사진, h 높이 mm, span 가로로 합친 칸 수}
글이 있는 문단 · 칸에 더할 수 있는 것: rt 글자마다 다른 모양 [[글, {b 굵게, i 기울임, u 밑줄, c 색, z 크기 pt, f 글꼴}], …] · al 맞춤 · lh 줄 간격 ·
    ind 첫 줄 들여쓰기 mm (빼기 = 내어쓰기: 둘째 줄부터 들어감) · li ri 왼쪽 오른쪽 여백 mm · sb sa 문단 위아래 간격 mm (문단만)
표의 위아래로 합친 칸: 아래 줄에 up = 1 인 빈 칸이 자리를 지킴 → 몇 줄을 합쳤는지는 downs() 가 셈
사진   = {"key", "path", "w", "h"} (같은 사진은 같은 dict)
고칠 곳: 글자 크기 · 색 = ST,  쪽 여백 = PAGE,  사진 칸 높이(가장 작게, 가장 크게) = PH,  글 = build()
"""
import math
import re

PAGE = {"w": 210, "h": 297, "side": 20, "top": 25, "bottom": 23, "head": 12}
TW = PAGE["w"] - PAGE["side"] * 2
FULL = PAGE["h"] - PAGE["top"] - PAGE["bottom"] - 11          # mm. 11 = 글꼴이 달라도 넘치지 않게 남기는 자리
PH = {"wide": (46, 62), "tall": (86, 118), "wide3": (38, 44), "tall3": (68, 80), "view": (88, 108), "act": (44, 62), "toc": (5.6, 8.4)}
SHAPE = ("al", "lh", "ind", "li", "ri", "sb", "sa")          # 문단 모양
# 쪽 모양 (mm): 여백 넷 · head foot 종이 끝에서 머리말 꼬리말까지 · hd 머리말 글(None = 보고서 이름) · ft 꼬리말 글 · no 쪽 번호 모양 · hda fta noa 자리 · n1 표지 다음 쪽의 번호
SET = {"left": 20, "right": 20, "top": 25, "bottom": 23, "head": 12, "foot": 12, "hd": None, "hda": "RIGHT", "ft": "", "fta": "LEFT", "no": "1", "noa": "CENTER", "n1": 2}
NOS = ("1", "- 1 -", "1 / 9", "")                             # "" = 번호 없음
LINE, CELL, PT = 1.6, 2.6, 0.3528                             # 줄 간격 · 칸 위아래 여백 · 1pt = mm
NAVY, RED, GRAY, HEAD, BLANK = "#1F3A5F", "#B42318", "#5B6675", "#EAF0F7", "○○○○"
# 글자 모양: (크기 pt, 굵게, 색, 맞춤, 위 간격 mm, 아래 간격 mm)
ST = {
    "body": (11, 0, "", "LEFT", 0, 2), "list": (11, 0, "", "LEFT", 0, 1), "h1": (18, 1, NAVY, "LEFT", 0, 4), "h2": (13, 1, "", "LEFT", 4, 2),
    "h3": (12, 1, "", "LEFT", 3, 1.5), "title": (28, 1, NAVY, "CENTER", 5, 5), "name": (18, 1, "", "CENTER", 0, 0), "big": (15, 1, "", "CENTER", 0, 0),
    "mid": (13, 0, "", "CENTER", 0, 0), "to": (14, 1, "", "LEFT", 0, 6), "small": (9.5, 0, GRAY, "LEFT", 0, 0), "th": (10, 1, "", "CENTER", 0, 0),
    "td": (10, 0, "", "LEFT", 0, 0), "tc": (10, 0, "", "CENTER", 0, 0), "tb": (10, 1, "", "CENTER", 0, 0), "bad": (10, 1, RED, "CENTER", 0, 0),
    "ph": (10, 0, GRAY, "CENTER", 0, 0), "toc1": (10, 1, "", "LEFT", 0, 0), "toc2": (9.5, 0, "", "LEFT", 0, 0), "tocn": (9.5, 0, "", "RIGHT", 0, 0),
    "gap": (5, 0, "", "LEFT", 0, 0),
}


def paper(v=None):
    """쪽 모양의 빠진 값을 채우고 글이 들어가는 너비(tw)와 높이(full)를 셈"""
    p = dict(SET, **{k: x for k, x in (v or {}).items() if k in SET})
    return dict(p, tw=PAGE["w"] - p["left"] - p["right"], full=PAGE["h"] - p["top"] - p["bottom"] - 11)


def page_no(pg, page, total):
    """page 번째 쪽(1 = 표지)에 찍히는 번호 글"""
    n = page + pg["n1"] - 2
    return {"1": f"{n}", "- 1 -": f"- {n} -", "1 / 9": f"{n} / {total + pg['n1'] - 2}"}.get(pg["no"], "") if page > 1 else ""


# ------------------------------------------------------------------ 높이 어림 (mm)
def _em(c):
    if c > "\u2e7f" or c == "○":
        return 1
    if c == " ":
        return 0.36
    return 0.64 if re.match(r"[A-Z0-9mw%]", c) else 0.5


def runs(q, k):
    """문단 · 칸의 글 → [(글, 모양)] 모양을 다 채운 것. k = 글자 모양 이름"""
    z, b, c = ST[k][:3]
    base = {"b": b, "i": 0, "u": 0, "c": c, "z": z, "f": ""}
    return [(t, dict(base, **o)) for t, o in q.get("rt") or [[q.get("x") or "", {}]]]


def size(q, k):
    """문단 · 칸에서 가장 큰 글자(pt), 줄 간격"""
    return max([ST[k][0]] if not q.get("rt") else [o.get("z") or ST[k][0] for _, o in q["rt"]]), q.get("lh") or LINE


def rows_of(q, k):
    """글을 줄 바꿈마다 나눔 → [[(글, 모양), …], …]"""
    out = [[]]
    for t, o in runs(q, k):
        for i, x in enumerate(re.split(r"\r?\n", t)):
            if i:
                out.append([])
            if x:
                out[-1].append((x, o))
    return out


def spans(r, W):
    """한 줄의 칸들 → (칸, 몇 번째 자리, 너비 mm)"""
    x = 0
    for c in r["c"]:
        n = c.get("span") or 1
        yield c, x, sum(W[x:x + n])
        x += n


def ups(b):
    return any(c.get("up") for r in b["rows"] for c in r["c"])


def downs(rows, y, x):
    """줄 y 의 x 번째 자리에서 시작하는 칸이 몇 줄에 걸치나"""
    n = 1
    for r in rows[y + 1:]:
        at = 0
        for c in r["c"]:
            if at >= x:
                break
            at += c.get("span") or 1
        else:
            break
        if at != x or not c.get("up"):
            break
        n += 1
    return n


def heights(b, H):
    """위아래로 합친 칸이 있는 표의 줄 높이.  H(칸, 너비) = 그 칸에 필요한 높이"""
    rows, out, tall = b["rows"], [], []
    for y, r in enumerate(rows):
        L = [0]
        for c, x, w in spans(r, b["W"]):
            n = 1 if c.get("up") else downs(rows, y, x)
            if n > 1:
                tall.append((y, n, H(c, w)))
            elif not c.get("up"):
                L.append(H(c, w))
        out.append(max(L) or ST["td"][0] * PT * LINE + CELL)
    for y, n, h in tall:                                      # 모자라면 마지막 줄을 키움
        out[y + n - 1] += max(0, h - sum(out[y:y + n]))
    return out


_seen = {}


def wraps(t, w, pt, ind=0):
    """너비 w(mm)에 pt 크기로 쓰면 몇 줄인가 (어림).  ind = 첫 줄 들여쓰기 (빼기면 둘째 줄부터)"""
    key = (w, pt, t, ind) if ind else (w, pt, t)
    n = _seen.get(key)
    if n is not None:
        return n
    n, u, back = 0, pt * PT, max(0, -ind)
    for line in str(t or "").split("\n"):
        x, k = max(0, ind), 1
        for word in re.split(r"(?<= )", line):
            a = 0
            for c in word:
                a += _em(c) * u
            if x + a > w and x > back * (k > 1):
                k += 1
                x = back
            if x + a > w:                                     # 낱말 하나가 한 줄보다 긺
                k += math.floor(a / (w - back))
                x = back + a % (w - back)
            else:
                x += a
        n += k
    if len(_seen) > 20000:
        _seen.clear()
    _seen[key] = n
    return n


def room(q, w):
    """좌우 여백을 뺀 너비"""
    m = (q.get("li") or 0) + (q.get("ri") or 0)
    return max(10, w - m) if m else w


def gaps(b):
    """문단 위 · 아래 간격 (mm)"""
    s = ST[b["s"]]
    return b.get("sb", s[4]), b.get("sa", s[5])


def cell_h(c, w):
    z, lh = size(c, c.get("s") or "td")
    return max(c.get("h") or 0, 0 if c.get("img") else wraps(c.get("x"), room(c, w - 4), z, c.get("ind") or 0) * z * PT * lh) + CELL


def row_h(r, W):
    if not r.get("fx") and "_h" in r:                         # 사진 줄(fx)만 높이가 바뀜
        return r["_h"]
    h = max(cell_h(c, w) for c, _, w in spans(r, W))
    if not r.get("fx"):
        r["_h"] = h
    return h


def high(b, tw=TW):
    if b["k"] == "g":
        return b["h"]
    if b["k"] == "p":
        (pre, post), (z, lh) = gaps(b), size(b, b["s"])
        return wraps(b["x"], room(b, tw), z, b.get("ind") or 0) * z * PT * lh + pre + post
    return sum(row_h(r, b["W"]) for r in b["rows"]) + 1


# ------------------------------------------------------------------ 쪽 나누기
#   brk 1 = 새 쪽부터, 2 = 자리가 넉넉하면(room mm, 보통 80) 이어서 · keep 다음 덩어리와 같은 쪽 · split 줄 사이에서 나눠도 됨 (줄의 with = 다음 줄과 함께)
def _sets(b):
    out, i, rows = [], 1 if b.get("head") else 0, b["rows"]
    while i < len(rows):
        g = [rows[i]]
        while i + 1 < len(rows) and (rows[i].get("with") or any(c.get("up") for c in rows[i + 1]["c"])):
            i += 1
            g.append(rows[i])
        out.append(g)
        i += 1
    return out


def _loose(r):
    """쪽이 바뀌어 윗줄과 떨어진 줄: 합친 칸을 빈 칸으로"""
    return dict(r, c=[{k: v for k, v in c.items() if k != "up"} for c in r["c"]])


def lay(B, tw=TW, FULL=FULL):
    pages, y = [[]], 0

    def put(b, h):
        nonlocal y
        if b["k"] == "g" and not pages[-1] and not b.get("top"):
            return
        pages[-1].append(b)
        b["page"] = len(pages)
        y += h

    def turn():
        nonlocal y
        pages.append([])
        y = 0

    def hs(b, g):
        return sum(row_h(r, b["W"]) for r in g)
    HI = [high(b, tw) for b in B]
    for i, b in enumerate(B):
        if b.get("brk") and pages[-1]:
            if b["brk"] == 1 or y + (b.get("room") or 80) > FULL:
                turn()
            else:
                put({"k": "g", "h": 9}, 9)
        H = HI[i]
        cut = b["k"] == "t" and (b.get("split") or H > FULL)
        h0 = row_h(b["rows"][0], b["W"]) if cut and b.get("head") else 0
        need = 0
        for j in range(i, len(B)):
            c = B[j]
            if c["k"] == "t" and (c.get("split") or HI[j] > FULL):
                S = _sets(c)
                need += (row_h(c["rows"][0], c["W"]) if c.get("head") else 0) + hs(c, S[0] if S else [])
                break
            need += HI[j]
            if not c.get("keep"):
                break
        if y and y + need > FULL:
            turn()
        if not cut:
            put(b, H)
            continue
        part = None
        for g in [x for g in _sets(b) for x in ([[r] for r in g] if ups({"rows": g}) and h0 + 1 + hs(b, g) > FULL else [g])]:
            h = hs(b, g)
            if part is not None and y + h > FULL:
                turn()
                part = None
            if part is None:
                part = dict(b, rows=[b["rows"][0]] if b.get("head") else [])
                put(part, h0 + 1)
                if ups({"rows": g[:1]}) and g[0] is not b["rows"][1 if b.get("head") else 0]:
                    g = [_loose(g[0])] + g[1:]
            part["rows"].extend(g)
            y += h
    return pages


def fit(B, tw=TW, FULL=FULL):
    """사진 칸 높이를 바꿔 가며 쪽을 나눠 보고 빈 자리가 가장 적은 것을 고름. 쪽마다 남은 자리는 그 쪽의 사진 칸을 키워 채움"""
    FX = [r for b in B if b["k"] == "t" for r in b["rows"] if r.get("fx")]

    def grow(r, h):
        for c in r["c"]:
            c["h"] = h

    def run(a, b):
        for r in FX:
            lo, hi = PH[r["fx"]]
            grow(r, lo + (hi - lo) * (a if r["fx"].startswith("wide") else b if r["fx"].startswith("tall") else 0))
        pages, bad = lay(B, tw, FULL), 0
        for i, P in enumerate(pages):
            left = FULL - sum(high(x, tw) for x in P)
            L = [r for x in P if x["k"] == "t" for r in x["rows"] if r.get("fx")]
            while left > 0.5 and L:
                add = left / len(L)
                for r in L:
                    h = min(PH[r["fx"]][1], r["c"][0]["h"] + add)
                    left -= h - r["c"][0]["h"]
                    grow(r, h)
                L = [r for r in L if r["c"][0]["h"] < PH[r["fx"]][1] - 0.01]
            if i and i < len(pages) - 1:
                bad += left * left
        return pages, bad
    best, S = None, (0, 0.2, 0.4, 0.6, 0.8, 1)
    for a in S:
        for b in S:
            bad = run(a, b)[1]
            if best is None or bad < best[0] - 1:
                best = (bad, a, b)
    return run(best[1], best[2])[0]


# ------------------------------------------------------------------ 덩어리 만들기
class Src(str):
    """글 + 어느 자료에서 왔는지(b).  고칠 수 있는 자료의 목록은 edit.py 의 put()"""
    def __new__(cls, x, b):
        s = super().__new__(cls, "" if x is None else x)
        s.b = b
        return s


def _b(x):
    return {"b": x.b} if isinstance(x, Src) else {}


def P(x, s="body", **o):
    return dict({"k": "p", "s": s, "x": str(x)}, **_b(x), **o)


def G(h=4, **o):
    return dict({"k": "g", "h": h}, **o)


def table(W, head, rows, S=None, **o):
    """rows 의 한 줄 = 칸 목록 또는 {"c": 칸 목록, "go": …}.  칸 = 글 또는 dict.  S = 칸마다 글자 모양"""
    tot, S, out = sum(W), S or (), []
    if head:
        out.append({"c": [{"x": x, "s": "th", "bg": 1} for x in head]})
    for r in rows:
        R = dict(r) if isinstance(r, dict) else {"c": r}
        R["c"] = [c if isinstance(c, dict) else dict({"x": "" if c is None else str(c), "s": S[i] if i < len(S) else "td"}, **_b(c)) for i, c in enumerate(R["c"])]
        out.append(R)
    return dict({"k": "t", "W": [w * TW / tot for w in W], "line": 1, "head": 1 if head else 0, "rows": out}, **o)


def kv(rows, W=(32, 48, 32, 48), go=None, **o):
    return table(W, None, [{"go": go, "c": [x if i % 2 else {"x": x, "s": "th", "bg": 1} for i, x in enumerate(r)]} for r in rows], None, **o)


def is_tall(q):
    return bool(q) and q["h"] > q["w"] * 1.15


def photos(L, empty=""):
    """사진 칸: 두 장씩, 홀수면 마지막 줄만 석 장(빈칸이 남지 않게). 세로로 긴 사진(서류)이 있는 줄은 칸도 세로로 길게 → 표 여러 개"""
    n = len(L)
    two = 0 if n == 1 else n - 3 if n % 2 else n

    def grid(Q, m):
        rows = []
        for i in range(0, len(Q), m):
            q = Q[i:i + m]
            fx = ("tall" if any(is_tall(x["img"]) if x.get("img") else x.get("tall") for x in q) else "wide") + ("3" if m == 3 else "")
            rows.append({"with": 1, "fx": fx, "c": [{"img": x.get("img"), "x": "" if x.get("img") else x.get("empty") or empty, "s": "ph",
                                                       "h": PH[fx][0], "bg": 0 if x.get("img") else 1, "go": x.get("go"), "at": x.get("at")} for x in q]})
            rows.append({"c": [{"x": x["cap"].replace(" (양호)", "", 1) if m == 3 else x["cap"], "s": "bad" if x.get("bad") else "tb", "go": x.get("go"), **_b(x["cap"])} for x in q]})
        return table([1] * m, None, rows, None, split=1)
    return ([grid(L[:two], 2)] if two else []) + ([G(2)] if two and two < n else []) + ([grid(L[two:], n - two)] if two < n else [])


def ymd(d):
    return f"{int(d[:4])}. {int(d[5:7])}. {int(d[8:10])}." if d else BLANK


def kor(d):
    return f"{int(d[:4])}년 {int(d[5:7])}월 {int(d[8:10])}일" if d else f"{BLANK}년 ○월 ○일"


def build(D):
    B, TOC, inf, F, C, pg = [], [], D["inf"], D["F"], D["checks"], D.get("pg") or paper()
    site, con, obj, org = D["site"] or BLANK, D["con"] or BLANK, D["obj"], D["org"] or BLANK

    def V(k):
        return Src(str(inf.get(k) or "").strip() or BLANK, "i:" + k)
    # 표에 들어가는 글 (고치면 자료가 바뀜)
    Site, Con, Obj, Org, Lead, Act, Date = (Src(x, b) for x, b in ((site, "r:site"), (con, "r:con"), (obj, "r:obj"), (org, "r:org"), (D["lead"] or BLANK, "r:lead"), (ymd(D["act"]), "r:act"), (ymd(inf.get("date")), "i:date")))

    def add(*a):
        B.extend(a)

    def H(x, lv, **o):
        b = P(x, f"h{lv}", **dict({"keep": 1}, **o))
        TOC.append((x, lv, b))
        return b
    chap = {"n": 0}

    def H2(n, x, **o):
        chap["n"] += 1
        return H(f"{n}.{chap['n']} {x}", 2, **o)

    def one(img, empty, go):
        return table([TW], None, [{"fx": "view", "c": [{"img": img, "x": "" if img else empty, "s": "ph", "h": PH["view"][0], "bg": 0 if img else 1, "go": go, "at": (go, 0)}]}])

    def grade(x):
        return {"x": x["rate"], "s": "bad" if x["rate"] == "보완" else "tc", "v": x["id"]}
    bad, none, out = [x for x in C if x["rate"] == "보완"], [x for x in C if not x["rate"]], inf.get("date") or ""

    # 표지 · 제출문 · 기술진
    add(G(45, top=1), P(Site, "name", go="i:info"), G(12), table([TW], None, [[{"x": "정기안전점검 보고서", "s": "title", "bg": 1, "h": 26}]]), G(12),
        P("  ".join(x for x in (obj, D["r"] and D["r"] + " 점검") if x), "big", go="i:info"), G(70),
        P(re.sub(r" \d+일$", "", kor(out)) if out else f"{BLANK}년 ○월", "mid", go="i:info"), G(16), P(Org, "name", go="i:org"))
    add(H("제출문", 1, brk=1), G(8), P(f"{con} 대표이사 귀하", "to", go="i:info"),
        P(f"귀사와 계약한 「{site} 정기안전점검 용역」 가운데 {' '.join(x for x in (obj, D['r']) if x)} 정기안전점검을 마치고, 그 결과를 이 보고서로 제출합니다."),
        P("이 점검은 「건설기술 진흥법」 제62조와 같은 법 시행령 제100조, 「건설공사 안전관리 업무수행 지침」에 따라 실시했습니다."), G(28), P(kor(out), "mid", go="i:info"), G(24),
        kv([["점검기관", Org], ["등록번호", V("orgNo")], ["주소", V("orgAddr")], ["대표자", Src(f"{V('ceo')}      (직인)", "i:ceo")]], [46, 114], go="i:org"))
    men = [{"n": m} if isinstance(m, str) else m for m in D["men"]]
    add(H("참여기술진 명단", 1, brk=2, room=30), table([30, 28, 46, 28, 28], ["구분", "성명", "자격", "담당", "서명"],
        [{"go": "i:men", "c": [{"x": "책임기술자", "h": 11}, Lead, V("licLead"), "총괄 · 검토", ""]}] +
        [{"go": "i:men", "c": [{"x": "참여기술자", "h": 11}, Src(m["n"] or BLANK, f"m:{i}:n"), Src(m.get("lic") or (BLANK if i else V("licAu")), f"m:{i}:lic"),
                                Src(m.get("work") or ("현장조사" if i else "현장조사 · 작성"), f"m:{i}:work"), ""]} for i, m in enumerate(men)], ["tc"] * 5))
    # 목차 (쪽 번호는 쪽을 나눈 뒤에 채움)
    toc = {"k": "t", "W": [TW - 16, 16], "line": 0, "rows": [], "toc": 1}
    add(P("목차", "h1", brk=1, keep=1), toc)
    add(H("점검대상물 위치도", 1, brk=1), one(D["map"], "위치도 넣는 자리", "x-map"), G(6), H("점검대상물 전경사진", 1), one(D["view"], "전경사진 넣는 자리", "x-view"))

    # 요약문
    def cnt(L):
        return [str(sum(x["rate"] == r for x in L)) for r in ("양호", "보완", "해당 없음")]
    add(H("정기안전점검 실시결과 요약문", 1, brk=1), P(Src(D["con_"]("all").split("\n")[0], "c:all:0"), go="c:all"),
        kv([["공사명", Site, "시공자", Con], ["점검대상", Obj, "점검일", Act], ["점검 시기", Src(D["when"] or D["r"] or BLANK, "r:when"), "점검기관", Org]], go="i:info"),
        P("분야별 결과", "h3", keep=1),
        table([60, 25, 25, 25, 25], ["분야", "항목 수", "양호", "보완", "해당 없음"],
              [[s["n"], str(len(s["items"]))] + cnt(s["items"]) for s in D["secs"]] + [[{"x": x, "s": "tb"} for x in ["합계", str(len(C))] + cnt(C)]], ["td", "tc", "tc", "tc", "tc"]))
    if bad:
        add(P("보완이 필요한 사항", "h3", keep=1), table([11, 53, 55, 51], ["번호", "항목", "확인된 상태", "조치 방법"],
            [{"go": x["id"], "c": [str(x["no"]), x["n"], Src(x["text"], "t:" + x["id"]), Src(x["fix"], "f:" + x["id"])]} for x in bad], ["tc"]))
    # 1장
    MS = [m for m in F["meas"] if str(inf.get(m[0]) or "").strip()]
    sp = [[m[1], V(m[0])] for m in F["spec"]]
    pr = [sp[i] + (sp[i + 1] if i + 1 < len(sp) else ["", ""]) for i in range(0, len(sp), 2)]
    names = [m["n"] for m in men]
    add(H("제1장 정기안전점검의 개요", 1, brk=2), H2(1, "점검대상물 개요"),
        kv([["공사명", Site, "공사 위치", V("addr")], ["발주자", V("client"), "시공자", Con], ["공사 기간", V("term"), "점검대상", Obj]] + pr, go="i:info"),
        H2(1, "점검 목적과 근거"), P(F["why"] + (f" 이번 점검 시기는 {D['when']}입니다." if D["when"] else "")),
        P("· 「건설기술 진흥법」 제62조, 같은 법 시행령 제98조와 제100조", "list"), P("· 「건설공사 안전관리 업무수행 지침」 제21조, 제23조와 별표 1, 별표 4", "list"),
        H2(1, "점검 범위"), table([40, 120], ["구분", "점검 내용"], [[{"x": s["n"], "s": "th", "bg": 1}, ", ".join(x["n"] for x in s["items"])] for s in D["secs"]]),
        H2(1, "사용장비"), table([53, 54, 53], ["장비", "용도", "비고"], [{"go": "i:info", "c": r} for r in [["카메라", "외관 상태 기록", ""]] + [[m[3], m[4], ""] for m in MS]]),
        H2(1, "점검 수행 일정"), table([53, 54, 53], ["단계", "날짜", "담당"], [{"go": "i:info", "c": r} for r in [
            ["현장조사", Act, ", ".join(n for n in names if n)], ["보고서 작성", f"~ {ymd(out)}", (names[0] if names else "") or BLANK], ["검토와 제출", Date, Lead]]]))
    # 2장: 표 → 결론 → 항목마다 대표사진
    chap["n"], caps = 0, D.get("caps") or {}

    def cap(t, q):
        """사진 설명 (직접 고친 것이 있으면 그것)"""
        return Src(caps.get(q["key"], t), "p:" + q["key"]) if q else t

    def shot(x):
        return {"img": x["ph"][0] if x["ph"] else None, "tall": x["sec"] == "doc", "go": x["id"], "bad": x["rate"] == "보완",
                "cap": cap(f"사진 {x['no']}. {x['n']}" + (f" ({x['rate']})" if x["rate"] else ""), x["ph"][0] if x["ph"] else None), "at": (x["id"], 0)}
    more = [{"img": q, "go": x["id"], "bad": x["rate"] == "보완", "cap": cap(f"사진 {x['no']}-{i + 1}. {x['n']}", q), "at": (x["id"], i + 1)} for x in C for i, q in enumerate(x["ph"][1:])]
    add(H("제2장 점검대상물의 평가", 1, brk=2), P("평가는 현장에서 확인한 상태에 따라 양호, 보완, 해당 없음으로 나누었습니다. 표 아래에는 결론과 점검 항목마다 대표사진을 한 장씩 실었고, 사진 번호는 항목 번호와 같습니다."))
    # 지난 회차에 보완이던 항목: 조치 결과 표 → 지난 사진과 이번 사진을 나란히
    if D.get("prev"):
        O = D["prev"]["list"]
        done, left = sum(x["fix"] == "조치됨" for x in O), sum(x["fix"] == "아직" for x in O)

        def res(x):
            return {"x": "조치됨", "s": "tc"} if x["fix"] == "조치됨" else {"x": "조치 안 됨", "s": "bad"} if x["fix"] else {"x": "", "s": "tc"}
        tail = ". ".join(x for x in (f"{done}개는 조치되었습니다" if done else "", f"{left}개는 조치가 더 필요합니다" if left else "") if x)
        when = f"({ymd(D['prev']['act'])})" if D["prev"]["act"] else ""
        add(H2(2, "이전 점검 지적사항 조치 결과", keep=1),
            P(f"{D['prev']['r']} 점검{when}에서 보완이 필요했던 {len(O)}개 항목을 다시 확인했습니다. {tail}{'.' if tail else ''}".strip(), "body", keep=1),
            table([11, 49, 82, 28], ["번호", "점검 항목", "지난 점검 지적 내용", "조치 결과"], [{"go": x["id"], "c": [str(i + 1), Src(x["n"], f"o:{i}:n"), Src(x["was"], f"o:{i}:was"), res(x)]} for i, x in enumerate(O)], ["tc"]), G(3),
            *photos([y for i, x in enumerate(O) for y in ({"img": x["before"], "go": x["id"], "cap": f"{i + 1}. {x['n']} (지난)", "at": (x["id"], "before"), "empty": "지난 사진 넣는 자리"},
                                                          {"img": x["after"], "go": x["id"], "cap": f"{i + 1}. {x['n']} (이번)", "at": (x["id"], 0)})], "이번 사진 넣는 자리"))
    for i, s in enumerate(D["secs"]):
        if i == len(D["secs"]) - 1:
            T = [next((x for x in C if x["id"] == k), None) for k in F["temp"]]
            add(H2(2, "임시시설과 가설공법의 안전성"), table([11, 54, 85, 20], ["번호", "점검 항목", "조사 결과", "평가"],
                [{"go": x["id"], "c": [str(x["no"]), x["n"], Src(x["text"], "t:" + x["id"]), grade(x)]} for x in T if x], ["tc"]))
        add(H2(2, s["h"]), table([11, 54, 74, 20, 11], ["번호", "점검 항목", "조사 결과", "평가", "사진"],
            [{"go": x["id"], "c": [str(x["no"]), x["n"], Src(x["text"], "t:" + x["id"]), grade(x), str(x["no"]) if x["ph"] else "-"]} for x in s["items"]], ["tc", "td", "td", "tc", "tc"], keep=1),
            G(3, keep=1), table([20, 150], None, [{"go": "c:" + s["id"], "c": [{"x": "결론", "s": "th", "bg": 1}, Src(D["con_"](s["id"]), "c:" + s["id"])]}]), G(3),
            *photos([shot(x) for x in s["items"] if x["rate"] != "해당 없음"], "대표사진 넣는 자리"))
    add(H2(2, "기본조사 결과"), P(" ".join([f"{m[2]} 측정값은 {str(inf[m[0]]).strip()}입니다." for m in MS] + [F["basic"]]), go="i:info"))
    for sid, x, n in F["sheets"]:
        val = (D.get("sheet_v") or {}).get(x) or []
        rows = [[str(i + 1)] + [Src(val[i][j] if i < len(val) and j < len(val[i]) else "", f"s:{x}:{i}:{j}") for j in range(4)] for i in range(max(n, len(val)))]
        add(P(x, "h3", keep=1), P("이번 점검에 해당하지 않습니다.") if any(c["id"] == sid and c["rate"] == "해당 없음" for c in C)
            else table([14, 56, 34, 34, 32], ["번호", "측정 위치", "설계값", "측정값", "판정"], [{"go": "i:sheet", "c": r} for r in rows], ["tc"]))
    # 3장
    chap["n"] = 0
    add(H("제3장 종합결론", 1, brk=2), H2(3, "점검 결과 종합결론"), *[P(Src(x, f"c:all:{i}"), "body", go="c:all") for i, x in enumerate(D["con_"]("all").split("\n"))],
        H2(3, "시공할 때 특별히 관리할 사항"), *[P(Src("· " + x, f"c:care:{i}"), "list", go="c:care") for i, x in enumerate(D["con_"]("care").split("\n")) if x or D.get("edit")])
    if bad:
        add(H2(3, "그 밖에 필요한 사항"), P("시공자는 보완 사항을 조치한 뒤 부록의 조치 확인서에 사진을 붙여 보관하고, 점검기관에 결과를 알려 주시기 바랍니다."))
    # 부록
    ap_n = {"n": 0}

    def ap(x, **o):
        ap_n["n"] += 1
        return H(f"부록 {ap_n['n']} {x}", 1, **dict({"brk": 2}, **o))
    if more:
        add(ap("현장 상세사진"), *photos(more, ""))
    if bad:
        add(ap("보완사항 조치 확인서"))
        for x in bad:
            A, go = (D.get("act_x") or {}).get(x["id"]) or {}, "a:" + x["id"]
            pic = [{"img": A.get(k), "x": "" if A.get(k) else y, "s": "ph", "bg": 0 if A.get(k) else 1, "h": PH["act"][0], "go": go, "at": (go, k)} for k, y in (("before", "조치 전 사진"), ("after", "조치 후 사진"))]
            add(kv([["항목", f"{x['no']}. {x['n']}", "조치할 내용", Src(x["fix"], "f:" + x["id"])], ["조치한 날", Src(ymd(A["day"]) if A.get("day") else "", go + ":day"), "확인한 사람", Src(A.get("who"), go + ":who")]], [22, 62, 26, 60], go=go, keep=1),
                G(2, keep=1), table([1, 1], None, [{"fx": "act", "c": pic}]), G(6))
    refs = D.get("refs") or [{"n": x} for x in F["refs"]]
    add(ap("참고자료 목록", room=30), table([16, 94, 50], ["번호", "자료", "붙임 여부"], [{"go": "i:refs", "c": [str(i + 1), Src(x["n"], f"ref:{i}") if D.get("refs") else x["n"], x.get("mark") or ""]} for i, x in enumerate(refs)], ["tc", "td", "tc"]))
    # 붙임 자료: 서류 한 쪽 = 보고서 한 쪽
    for name, imgs in D.get("atts") or []:
        for i, q in enumerate(imgs):
            t = f"{name} ({i + 1}/{len(imgs)})" if len(imgs) > 1 else name
            b = P(t, "h1", brk=1, keep=1)
            if not i:
                TOC.append((name, 1, b))
            add(b, table([TW], None, [{"c": [{"img": q, "x": "", "s": "ph", "h": min(215, pg["full"] - 23), "bg": 0, "go": "i:refs"}]}]))

    if D.get("edit"):                                         # 종이 위에서 직접 고친 것
        B = D["edit"](B, TOC)
    # 목차는 한 쪽에: 줄이 많으면 제3장의 작은 제목은 뺌
    if len(TOC) > 27:
        c3 = next((i for i, x in enumerate(TOC) if x[0].startswith("제3장")), len(TOC))
        TOC = [x for i, x in enumerate(TOC) if i <= c3 or x[1] < 2 or x[2].get("toc") or any(y[1] < 2 for y in TOC[c3 + 1:i])]
    toc["rows"] = [{"fx": "toc", "c": [{"x": ("    " if lv > 1 else "") + x, "s": "toc2" if lv > 1 else "toc1"}, {"x": "00", "s": "tocn"}]} for x, lv, _ in TOC]
    if pg["tw"] != TW:                                        # 표의 너비는 여백이 20mm 일 때의 값으로 만들고 저장함
        for b in B:
            if b["k"] == "t":
                b["W"] = [w * pg["tw"] / TW for w in b["W"]]
    for b in B:
        if b["k"] == "t" and ups(b):
            for r, h in zip(b["rows"], heights(b, cell_h)):
                r["_h"] = h
    if pg["full"] < FULL:                                     # 여백을 넓히면 표지의 빈 자리를 줄여 한 쪽에
        L = B[:next((i for i, b in enumerate(B) if i and b.get("brk")), len(B))]
        gap, over = sum(b["h"] for b in L if b["k"] == "g"), sum(high(b, pg["tw"]) for b in L) - pg["full"]
        for b in L:
            if b["k"] == "g" and over > 0:
                b["h"] *= max(0.1, 1 - (over + 1) / gap)
    pages = fit(B, pg["tw"], pg["full"])
    at = {}
    for i, P_ in enumerate(pages):
        for b in P_:
            at.setdefault(b.get("id"), i + 1)
    for r, (_, _, b) in zip(toc["rows"], TOC):
        r["page"] = at.get(b["toc"], 0) if b.get("toc") else b["page"]
        r["c"][1]["x"] = str(r["page"] + pg["n1"] - 2) if r["page"] else ""
    if D.get("toc"):                                          # 목차에서 직접 고친 글과 번호
        D["toc"](toc["rows"], TOC)
    imgs, had = [], set()
    for page in pages:
        for b in page:
            for r in b.get("rows", ()):
                for c in r["c"]:
                    q = c.get("img")
                    if q and id(q) not in had:
                        had.add(id(q))
                        imgs.append(q)
    return {"title": f"{D['site'] or ''} 정기안전점검 보고서".strip(), "pages": pages, "imgs": imgs, "none": len(none), "pg": pg,
            "toc": [(x, lv, r["page"]) for r, (x, lv, _) in zip(toc["rows"], TOC) if r["page"]]}
