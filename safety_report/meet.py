# -*- coding: utf-8 -*-
"""새로 넣거나 처음 여는 장을, 이미 입력하고 고친 다른 장들과 견줘 먼저 고칠 것을 찾음 → share.py 의 asks

meet(B, [장])          그 장들의 '먼저 고칠 것'을 남김 → 새로 남긴 장들.   이미 고치기 시작한 장과, 지난번과 달라진 것이 없는 장은 건너뜀
facts(문서)            '연면적 : 12,345㎡' 처럼 이름이 붙은 값 [(이름, 값, 문단, 시작, 끝)].  이름의 목록은 FACTS
put_fact(문단들, fix)   그 값을 바꿈 (ripple.take 가 부름)
견주는 것: ① 용역명 · 위치 · 연면적 · 준공일 같은 값이 다른 장과 다름   ② 다른 장에서 고친 예전 말이 이 장에 그대로 있음 (ripple.pairs)
"""
import re
from collections import Counter

from .check import load
from .hwpx_tpl import HP
from .outline import flat, retext, text
from .parts import APP
from .ripple import MOST, _good, _pat, _s, found, pairs, paras
from .toc import ID as TOC

DID = ("고쳐서 보냄", "다른 장에 맞춰 고침", "검사 제안대로 고침")            # 사람이 고친 판 (파일 넣기 · 번호만 바뀐 것은 아님)


# ------------------------------------------------------------------ 이름이 붙은 값
def _near(a, b):
    return abs(a - b) < (1 if a == int(a) or b == int(b) else .05)     # 35,254㎡ 와 35,254.2㎡ 는 같은 값


def _in(a, b):
    return a in b or b in a


def _day(m):
    return tuple(int(x) for x in m.groups() if x)


DAY = r"((?:19|20)\d\d)\s*[년.\-/]\s*(\d{1,2})(?:\s*[월.\-/]\s*(\d{1,2})\s*(?:일|\.)?|\s*월)"
ALL = r"\S[^()\n]{1,38}[^()\s]"
#       이름      쓰는 말                                          값의 모양 · 견줄 꼴 · 같은가
FACTS = (
    ("용역명", "용역명 과업명", r"20\d\d년.{2,60}용역", lambda m: flat(m[0]), lambda a, b: a == b),
    ("시설물명", "시설물명 시설명 건물명 건축물명", ALL, lambda m: flat(m[0]), _in),
    ("위치", "위치 소재지 시설물위치 대지위치", r"\S*(?:시|도|군|구)\s.*?(?:동|로|길|읍|면|리|가)\s*(?:산\s*)?\d+(?:-\d+)?(?:번지)?", lambda m: flat(m[0]), _in),
    ("관리주체", "관리주체 관리주체명", ALL, lambda m: flat(m[0]), _in),
    *((n, n, r"\d[\d,]*(?:\.\d+)?(?=\s*(?:㎡|m2|m²|$))", lambda m: float(m[0].replace(",", "")), _near) for n in ("연면적", "건축면적", "대지면적")),
    ("층수", "층수 규모 시설물규모 건물규모", r"지하\s*\d+\s*층\s*[,/~ㆍ·]?\s*지상\s*\d+\s*층", lambda m: tuple(re.findall(r"\d+", m[0])), lambda a, b: a == b),
    ("준공일", "준공일 준공일자 준공년도 준공연도 준공년월일 준공연월일 사용승인일", DAY, _day, lambda a, b: all(x == y for x, y in zip(a, b))),
    ("구조형식", "구조형식", ALL, lambda m: re.sub(r"(구조|조)$", "", flat(m[0])), _in),
    ("주용도", "주용도", ALL, lambda m: flat(m[0]), _in),
    ("종별", "종별 시설물종별", r"[123]\s*종", lambda m: m[0][0], lambda a, b: a == b),
    ("진단기간", "진단기간", DAY + r"\s*[~∼～-]\s*" + DAY, _day, lambda a, b: a == b),
    ("과업기간", "과업기간 과업수행기간 용역기간", DAY + r"\s*[~∼～-]\s*" + DAY, _day, lambda a, b: a == b),
    ("설계자", "설계자", ALL, lambda m: flat(m[0]), _in),
    ("시공자", "시공자", ALL, lambda m: flat(m[0]), _in),
    *((n, f"{n} {n}결과", r"\d\.\d\d\s*\(\s*[A-E]\s*등급\s*\)", lambda m: flat(m[0]), lambda a, b: a == b) for n in ("상태평가", "안전성평가", "종합평가")),
)
KEY = {w: f for f in FACTS for w in f[1].split()}
BY = {f[0]: f for f in FACTS}
LABEL = re.compile(r"^\s*(?:[^\w\s(<\[]|\d{1,2}\)|\(\d{1,2}\)|[가-하]\.)?\s*([가-힣][가-힣 ]{1,14}?)\s*(?:\([^)]*\))?\s*[:：]\s*(?=\S)")
TASK = re.compile(r"\s*(20\d\d년.{2,60}용역)\s*$")


def _name(s):
    return KEY.get(re.sub(r"\(.*?\)|[^가-힣]", "", flat(s))) if len(s) < 30 else None


def _value(f, p, at=0):
    """문단 p 의 at 뒤에 있는 그 값"""
    s = text(p)
    m = re.compile(f[2]).search(s, at)
    if not m or f[2] is ALL and (m.start() > at + len(s[at:]) - len(s[at:].lstrip()) or not re.search(r"[가-힣]{2}", m[0])):
        return None
    return f[0], m[0], p, m.start(), m.end()


def facts(roots):
    """roots = 문단 · 절 들"""
    out = []
    for r in roots:
        for p in r.iter(f"{HP}p"):
            if p.find(f"{HP}run/{HP}tbl") is not None:
                continue
            s = text(p)
            m = LABEL.match(s)
            if m and (f := _name(m[1])):
                out.append(_value(f, p, m.end()))
            elif m := TASK.match(s):                                     # 표지 · 머리말의 용역명
                out.append(("용역명", m[1], p, m.start(1), m.end(1)))
        for tr in r.iter(f"{HP}tr"):
            C = [tc.findall(f"{HP}subList/{HP}p") for tc in tr.findall(f"{HP}tc")]
            W = [" ".join(text(p) for p in c).strip() for c in C]
            for i, w in enumerate(W):
                f = _name(w)
                j = i + 1 + (i + 1 < len(W) and W[i + 1] in (":", "："))
                if not f or j >= len(W) or _name(W[j]) or f[2] is ALL and (len([p for p in C[j] if text(p).strip()]) != 1 or j + 1 < len(W) and re.search(r"대표자|기간|내용", flat(W[j]))):
                    continue
                out.append(next((v for p in C[j] if text(p).strip() and (v := _value(f, p))), None))
    seen = set()
    return [x for x in out if x and not ((id(x[2]), x[3]) in seen or seen.add((id(x[2]), x[3])))]


def key(n, v):
    f = BY[n]
    m = re.search(f[2], v)
    return f[3](m) if m else None


def same(n, a, b):
    a, b = key(n, a), key(n, b)
    return a is not None and b is not None and BY[n][4](a, b)


def _wide(n, v):
    """이름표가 없는 곳에서도 바꿔도 될 만큼 뚜렷한 값"""
    return n not in ("층수", "종별", "구조형식", "주용도", "상태평가", "안전성평가", "종합평가") and _good(v)


def put_fact(L, fix):
    """fix = {"name", "old", "new"} → 고친 문단의 수"""
    n, done = fix["name"], 0
    for _, v, p, a, b in reversed([x for x in facts(L) if x[0] == n and same(n, x[1], fix["old"]) and not same(n, x[1], fix["new"])]):
        s = text(p)
        retext(p, s[:a] + fix["new"] + s[b:])
        done += 1
    if _wide(n, fix["old"]):
        pat = _pat(fix["old"])
        for p in (p for r in L for p in r.iter(f"{HP}p")):
            s = text(p)
            t = pat.sub(lambda _: fix["new"], s) if s.strip() else s
            if t != s and fix["new"] not in s:
                retext(p, t)
                done += 1
    return done


def left(doc, fix):
    """아직 고치지 않은 값이 있는가"""
    return any(x[0] == fix["name"] and same(x[0], x[1], fix["old"]) and not same(x[0], x[1], fix["new"]) for x in facts(doc.secs.values()))


# ------------------------------------------------------------------ 견주기
def _files(B, k):
    """마지막으로 파일을 넣은 뒤의 판들"""
    L = B.info(k)["files"]
    i = max((i for i, f in enumerate(L) if f["why"] == "파일 넣기"), default=0)
    return L[i:]


def edited(B, k):
    """이미 입력하고 고친 장인가"""
    return B.info(k)["state"] == "완료" or any(f["why"].startswith(DID) for f in _files(B, k))


def _hwpx(p):
    return bool(p) and p.lower().endswith(".hwpx")


def _names(B, L):
    L = [B.parts.label(k) for k in L]
    return ", ".join(L[:2]) + (f" 외 {len(L) - 2}개 장" if len(L) > 2 else "")


def _facts(B, k, doc, others, did, batch):
    """① 다른 장과 다른 값"""
    V, mine, out = {}, {}, []                                        # {이름: [(장, 값)]}
    for n, v, *_ in facts(doc.secs.values()):
        mine.setdefault(n, []).append(v)
    if not mine:
        return out
    for j in others:
        if _hwpx(B.path(j)):
            for n, v, *_ in facts(load(B.path(j)).doc.secs.values()):
                V.setdefault(n, []).append((j, v))
    for n, _, *_ in FACTS:
        if n not in mine:
            continue
        if n == "용역명" and TASK.match(B.task or ""):
            new, who, src = B.task, [], ""
        else:
            L = V.get(n, [])
            L = [x for x in L if x[0] in did] or L                       # 고친 장의 값을 먼저 믿음
            G = []                                                     # 같은 값끼리 [(값, [장])]
            for j, v in L:
                g = next((g for g in G if same(n, g[0], v)), None)
                if g is None:
                    G.append(g := [v, [], Counter()])
                g[2][v] += 1
                if j not in g[1]:
                    g[1].append(j)
            G.sort(key=lambda g: (-len(g[1]), others.index(g[1][0])))
            if not G or len(G) > 1 and len(G[0][1]) == len(G[1][1]) and any(same(n, v, g[0]) for v in mine[n] for g in G[:2]):
                continue                                              # 다른 장끼리도 갈림: 전체 검사가 알림
            new, who = G[0][2].most_common(1)[0][0], G[0][1]
            if not any(j in did for j in who) and len(who) < 2 and who[0] in batch:
                continue                                              # 함께 넣은 두 장만 서로 다름
            src = who[0]
        bad, u = {}, "㎡" if n.endswith("면적") else ""
        for v in mine[n]:
            if not same(n, v, new):
                bad.setdefault(key(n, v), v)
        for v in bad.values():
            why = f"이 용역의 이름은 '{_s(new)}' 입니다. 다른 용역에서 가져온 파일일 수 있습니다" if n == "용역명" and not who else f"{'이미 고친 ' if any(j in did for j in who) else ''}{_names(B, who)}에는 '{_s(new)}{u}' 입니다"
            out.append((src, {"now": f"{n}: {v}{u}", "want": f"{n}: {new}{u}", "why": why, "fix": {"do": "fact", "name": n, "old": v, "new": new}}))
    return out


def _words(B, k, T, did, have, pdf):
    """② 다른 장에서 고친 예전 말"""
    out, seen = [], set()
    for j in did:
        L = [B.path(j, f["v"]) for f in B.info(j)["files"]]
        L = [p for p in L if _hwpx(p)]
        if len(L) < 2 or j == TOC:
            continue
        a, b = paras(L[0]), paras(L[-1])
        for x, old in found(pairs(a, b), T, k, [s for s in have], not pdf):
            if flat(old) in seen or any(_pat(old).search(h) or flat(h) in flat(old) for h in have):
                continue
            seen.add(flat(old))
            new = x.pop("new")
            out.append((j, dict(x, why=f"{B.parts.label(j)}에서 '{_s(old)}' 을(를) '{_s(new)}'(으)로 이미 고쳤습니다")))
    return out


def meet(B, ks, again=False):
    """→ 먼저 고칠 것이 새로 생긴 장들"""
    out = []
    at = {k: (f[-1]["v"], f[-1]["at"]) for k in B.parts.IDS if (f := B.info(k)["files"])}
    did = sorted((k for k in at if edited(B, k)), key=lambda k: at[k][1], reverse=True)       # 나중에 고친 장부터
    for k in ks:
        p, old = B.path(k), B.met(k)
        pdf = bool(p) and p.lower().endswith(".pdf")
        if k not in at or k == TOC or not (_hwpx(p) or pdf and B.parts.BY[k].kind != APP) or B.mine(k) == "edit" or k in did:
            continue
        sig = {j: at[j][0] for j in at if j == k or j in did}
        if sig == old.get("sig") and not again:
            continue
        others = [j for j in did if j != k] + [j for j in at if j not in did and j != k]
        L = [] if pdf else _facts(B, k, load(p).doc, others, did, ks)
        L += _words(B, k, paras(p), [j for j in did if j != k], [x["fix"]["old"] for _, x in L], pdf)
        no = old.get("no", []) if old.get("v") == at[k][0] else []          # 같은 파일에서 [안 함] 한 것
        L = [(j, x) for j, x in L if (x["fix"] or x["now"]) not in no][:MOST]
        B.met(k, {"sig": sig, "v": at[k][0], "no": no})
        fs = [x["fix"] for _, x in L if x["fix"]]
        B.asked(k, lambda A: [a for a in A if a["fix"] not in fs])      # 예전 파일에서 찾은 같은 것은 지금 글로 다시
        for j, x in L:
            B.ask(k, [x], j)
        if L:
            out.append(k)
    return out
