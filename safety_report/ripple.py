# -*- coding: utf-8 -*-
"""한 장을 고쳐 보낸 뒤, 다른 장에도 반영할 것을 찾음 → share.py 의 asks

spread(B, k, 예전 파일)     바뀐 말 · 값 · 번호를 다른 장에서 찾아 그 장의 '반영할 것'에 남김 → 남긴 장의 수
take(E, fix)               장 편집(Edit)에 그 제안을 반영 → 고친 수
찾는 법: 고치기 전후의 문단을 짝지어 바뀐 낱말을 뽑고, 고친 장에 예전 말이 더 남아 있지 않은 것만 씀 (남아 있으면 앞뒤 낱말까지 넓힘)
"""
import difflib
import os
import re
from functools import lru_cache

from . import toc
from .check import load
from .hwpx_tpl import HP
from .outline import CH, H1, LINE, flat, heads, retext, text, tops
from .plan import refs, renum, swap

MOST = 12                                                             # 한 번에 한 장에 남길 수
HEAD = re.compile(r"^\s*(?:(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\.?\s+|[<\[]\s*(표|그림|사진)\s*(\d+\.\d+)\s*[>\]]\s*)(\S.*)")
TAIL = re.compile(r"(?<=[가-힣A-Za-z0-9)%㎡㎥㎜㎝])(?:으로는|에서는|으로|에서|에게|까지|부터|이며|이고|이다|입니다|은|는|이|가|을|를|의|에|로|와|과|도|로서)?[.,]?$")


def paras(path):
    """파일의 글 (표 안까지.  빈 줄은 뺌)"""
    if path.lower().endswith(".pdf"):
        return [s for _, s in load(path).rows() if s.strip()]
    return _paras(path, os.stat(path).st_mtime_ns)


@lru_cache(maxsize=64)
def _paras(path, _at):
    return [s for p in load(path).doc_paras() if p.find(f".//{HP}tbl") is None and (s := text(p)).strip()]


def _pat(s):
    """띄어쓰기가 달라도 찾는 꼴.   앞뒤가 숫자나 영문으로 이어지면 다른 값"""
    w = [re.escape(x) for x in s.split()]
    a = r"(?<![\d.,])" if s[:1].isdigit() else r"(?<![A-Za-z])" if re.match(r"[A-Za-z]", s) else r"(?<![가-힣])" if len(flat(s)) < 5 else ""
    b = r"(?!\d|[.,]\d)" if s[-1:].isdigit() else r"(?![A-Za-z])" if re.search(r"[A-Za-z]$", s) else ""
    return re.compile(a + r"\s*".join(w) + b) if w else None


def _whole(s, o):
    """문단이 통째로 그 글인가 (앞의 번호는 빼고) → 글이 시작하는 자리 또는 None"""
    if flat(s) == flat(o):
        return len(s) - len(s.lstrip())
    for m, g in ((HEAD.match(s), 4), (CH.match(s), 2)):
        if m and flat(m[g]) == flat(o):
            return m.start(g)
    return None


def _cut(s):
    """낱말 끝의 토씨를 뗌"""
    t = TAIL.sub("", s)
    return t if len(t) > 1 else s


def _good(s):
    """다른 장에서 찾아도 될 만큼 뚜렷한 말"""
    f = flat(s)
    if re.fullmatch(r"[\d.,%/~()-]*", f):
        return len(re.sub(r"\D", "", f)) >= 5
    if re.match(r"[\d.,]+[^\d]{1,4}$", f):                            # 30년 · 0.3mm : 수와 단위만으로는 모자람
        return len(re.sub(r"\D", "", f)) >= 5
    return len(f) >= 4


def pairs(a, b):
    """고치기 전후의 글 → [(예전 말, 새 말)]"""
    out = []
    left = "\n".join(b)
    for op, i, j, x, y in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        A, B = a[i:j], b[x:y]
        if len(A) != len(B):                                          # 줄 수가 다르면 비슷한 것끼리
            C = []
            for s in A:
                t = max(B, key=lambda t: difflib.SequenceMatcher(None, s, t).quick_ratio(), default=None)
                if t is not None:
                    C.append((s, t))
        else:
            C = list(zip(A, B))
        for s, t in C:
            m, n = CH.match(s), CH.match(t)
            if m and n:
                s, t = m[2].strip(), n[2].strip()
            m, n = HEAD.match(s), HEAD.match(t)
            if m and n:
                s, t = m[4], n[4]                                      # 번호만 바뀐 것은 numbers() 가 봄
            s, t = LINE.sub(r"\1", s).strip(), LINE.sub(r"\1", t).strip()
            if s == t or len(s) > 20 and difflib.SequenceMatcher(None, s, t).ratio() < .5:
                continue
            out.append((s, t, True))
            u, v = s.split(), t.split()
            ops = difflib.SequenceMatcher(None, u, v, autojunk=False).get_opcodes()
            ops += [(op2, p + n, p + n + 1, c + n, c + n + 1) for op2, p, q, c, d in ops if op2 == "replace" and q - p == d - c > 1 for n in range(q - p) if u[p + n] != v[c + n] and _good(_cut(u[p + n]))]      # 나란한 두 낱말을 고쳤어도 하나씩
            for op2, p, q, c, d in ops:
                if op2 != "replace" or q - p > 6 or d - c > 8:
                    continue
                for w in range(4):                                      # 뚜렷해질 때까지 앞(그다음 뒤) 낱말을 더함
                    l = min(w, p)
                    r = min(w - l, len(u) - q)
                    o, z = u[p - l:q + r], v[c - l:d + r]
                    if o[:l] != z[:l] or (r and o[-r:] != z[-r:]):
                        break
                    o1, z1 = " ".join(o), " ".join(z)
                    if not r:
                        e, g = TAIL.search(o1), TAIL.search(z1)
                        if e and g and len(_cut(o1)) > 1:
                            o1, z1 = _cut(o1), _cut(z1)
                    if o1 != z1 and _good(o1) and not _pat(o1).search(left):
                        out.append((o1, z1, False))
                        break
    return list(dict.fromkeys(x for x in out if x[0] and x[1]))


def gist(was, now):
    """고친 것을 한 줄로 (알림에 씀)"""
    if not all((p or "").lower().endswith(".hwpx") for p in (was, now)):
        return "새 파일로 바꿨습니다"
    a, b = paras(was), paras(now)
    L = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if x[0] != "equal"]
    if not L:
        return "그림이나 모양을 고쳤습니다"
    n = sum(max(j - i, y - x) for _, i, j, x, y in L)
    s = next((b[x] for _, _, _, x, y in L if y > x), "").strip()
    return f"{n}군데를 고쳤습니다" + (f": {_s(re.sub(r'[ 	]+', ' ', s))}" if s else "")


def numbers(a, b):
    """번호가 바뀐 절 · 표 · 그림 → renum 에 줄 것"""
    def table(L):
        T = {}
        for s in L:
            m = HEAD.match(s)
            if m and not LINE.match(s):
                T.setdefault((m[2] or "", flat(m[4])), set()).add(m[1] or m[3])
        return T
    A, B, out = table(a), table(b), {"sec": {}, "cap": {}}
    for k, v in A.items():
        w = B.get(k)
        if w and len(v) == len(w) == 1 and v != w:
            x, y = next(iter(v)), next(iter(w))
            out["cap" if k[0] else "sec"][f"{k[0]} {x}".strip()] = f"{k[0]} {y}".strip()
    return out


def rows(T):
    """목차의 장 · 절 줄 {(편, 장): (제목, [절 제목])}"""
    out, now = {}, None
    for s in T:
        m = LINE.match(s)
        if not m:
            continue
        c, h = CH.match(m[1]), H1.match(m[1])
        if c:
            now = (m[2], int(c[1]), c[2].strip())
            out[now] = []
        elif h and now and now[0] == m[2] and int(h[1]) == now[1]:
            out[now].append(h[3].strip())
    return out


def _from_toc(B, a, b):
    """목차에 새로 넣은 절 · 장 → {장 번호: [제안]}"""
    A, N, out = rows(a), rows(b), {}
    old = {(p, flat(t)) for (p, _, t) in A}
    had = {(p, flat(t)): {flat(x) for x in L} for (p, _, t), L in A.items()}
    for (part, n, title), L in N.items():
        if (part, flat(title)) not in old:
            same = next((t for (p, m, t) in A if p == part and m == n), None)
            if same and not any(p == part and flat(t) == flat(same) for (p, _, t) in N):
                continue                                              # 장 제목만 고침 → pairs() 가 봄
            if part == "Ⅱ" and not any(flat(x.name).endswith(flat(title)) for x in B.parts.L):
                prev = [t for (p, m, t) in N if p == part]
                i = prev.index(title)
                out.setdefault(toc.ID, []).append({"now": f"목차에 넣은 '제 {n} 장 {title}'", "want": "목록에도 이 장을 넣고 빈 파일 만들기", "why": "목차에만 있고 장 목록에는 없습니다",
                                                   "fix": {"do": "part", "title": title, "after": prev[i - 1] if i else "", "secs": L}})
            continue
        k = next((p.id for p in B.parts.L if p.part == part and (part == "Ⅰ" or B.parts.chap(p.id) == n)), None)
        f = k and B.path(k)
        if not f or not f.lower().endswith(".hwpx"):
            continue
        c = heads([text(p) for p in tops(load(f).doc)]).get(n)
        have = {flat(t) for _, lv, _, t in c.body if lv == 1} if c else set()
        gone = {x for x in had.get((part, flat(title)), ()) if x not in {flat(t) for t in L}}
        for i, t in enumerate(L):
            if flat(t) in had.get((part, flat(title)), ()) or flat(t) in have or len(gone) >= len([x for x in L if flat(x) not in had.get((part, flat(title)), ())]):
                continue
            out.setdefault(k, []).append({"now": f"목차에 넣은 '{t}' 절이 이 장에는 없음", "want": f"제{n}장에 '{t}' 절 넣기" + (f" ('{L[i - 1]}' 뒤)" if i else " (맨 앞)"), "why": "목차와 본문의 절이 다릅니다",
                                          "fix": {"do": "sec", "ch": n, "title": t, "after": L[i - 1] if i else ""}})
    return out


def found(P, T, j, done, fixable=True):
    """바뀐 말 P = pairs() 가운데 장 j 의 글 T 에 예전 말이 있는 것 → (제안 + "new", 예전 말).   done = 이미 제안한 글"""
    done, got = list(done), []
    for o, z, whole in P:
        if whole:
            hit = [s for s in T if _whole(s, o) is not None] if len(flat(o)) >= 8 else []
        else:
            pat = _pat(o)
            if any(pat.search(x) for x in done):                      # 줄째로 이미 제안한 것
                continue
            hit = [s for s in T if pat.search(s) and not any(o in w and s in h for w, h in got)]
            got.append((o, hit))
        if j == toc.ID and whole and hit:                              # 목차의 제목 · 쪽은 toc.py 가 맞춤
            hit = [s for s in hit if not LINE.match(s)]
        if not hit or whole and any(_whole(s, z) is not None for s in hit):
            continue
        if whole:
            done += hit
        m = re.search(r"\S", hit[0])
        w = hit[0][:_whole(hit[0], o)] + z if whole else _pat(o).sub(lambda _, z=z: z, hit[0]).strip()
        yield {"now": _short(hit[0][m.start():], o) + (f"  (모두 {len(hit)}곳)" if len(hit) > 1 else ""), "want": _short(w, z), "why": f"'{_s(o)}' 을(를) '{_s(z)}'(으)로 고쳤습니다", "new": z,
               "fix": {"do": "swap", "old": o, "new": z, "whole": whole} if fixable else None}, o


def spread(B, k, was):
    """장 k 의 예전 파일 was 와 지금 파일을 견줌 → 반영할 것을 남긴 장들"""
    path = B.path(k)
    if not path or not path.lower().endswith(".hwpx"):
        return []
    b = paras(path)
    _clean(B, k, b)
    if not was or was == path or not was.lower().endswith(".hwpx"):
        return []
    a = paras(was)
    if a == b:
        return []
    new = _from_toc(B, a, b) if k == toc.ID else {}
    P, num = pairs(a, b), numbers(a, b) if k != toc.ID else {}
    out = []
    for j in B.parts.IDS:
        f = B.path(j)
        if j == k or not f or not f.lower().endswith((".hwpx", ".pdf")):
            continue
        L = list(new.get(j, []))
        T = [] if f.lower().endswith(".pdf") and B.parts.BY[j].kind == "부록" else paras(f)
        fixable = f.lower().endswith(".hwpx")
        for x, _ in found(P, T, j, [], fixable):
            if len(L) >= MOST:
                break
            x.pop("new")
            L.append(x)
        if num and (num["sec"] or num["cap"]) and fixable and j != toc.ID and B.parts.BY[k].part == "Ⅱ" and B.parts.BY[j].part != "Ⅰ":
            R = refs(T, num)
            if R:
                L.append({"now": R[0].strip()[:160] + (f"  (모두 {len(R)}곳)" if len(R) > 1 else ""), "want": swap(R[0].strip(), num)[:160], "why": "그 장의 절이나 표, 그림의 번호가 바뀌었습니다", "fix": {"do": "renum", "map": num}})
        if L and B.ask(j, L, k):
            out.append(j)
    if new.get(k):                                                    # 목차에 적은 새 장
        B.ask(k, new[k], k)
        out.append(k)
    return out


def _s(s):
    return s if len(s) < 40 else s[:38] + "…"


def _short(s, w):
    """긴 문단은 그 말의 앞뒤만"""
    i = s.find(w[:12])
    return s if len(s) <= 150 else ("…" if i > 60 else "") + s[max(0, i - 60):max(0, i - 60) + 150] + "…"


def _clean(B, k, now):
    """장 k 를 새로 보낸 뒤: 이 장에 남은 제안 가운데 이미 고쳐진 것, 이 장에서 나온 제안 가운데 되돌린 것을 지움"""

    def live(x):
        f = x["fix"]
        if not f:
            return True
        if f["do"] == "swap":
            return any(_whole(s, f["old"]) is not None for s in now) if f.get("whole") else any(_pat(f["old"]).search(s) for s in now)
        if f["do"] == "fact":
            from .meet import left
            return left(load(B.path(k)).doc, f)
        if f["do"] == "sec":
            return not any((m := H1.match(s)) and flat(m[3]) == flat(f["title"]) for s in now)
        return bool(refs(now, f["map"])) if f["do"] == "renum" else True

    def back(x):
        f = x["fix"]
        return not (x.get("src") == k and f and f["do"] == "swap" and not (any(flat(f["new"]) in flat(s) for s in now)))
    B.asked(k, lambda L: [x for x in L if live(x)])
    for j in B.parts.IDS:
        if j != k:
            B.asked(j, lambda L: [x for x in L if back(x)])


# ------------------------------------------------------------------ 반영하기
def take(E, fix):
    """Edit 에 반영 (되돌리기 한 번).  → 고친 수"""
    n = [0]
    if fix["do"] == "sec":
        c = E.heads().get(int(fix["ch"]))
        if c is None:
            return 0
        if any(lv == 1 and flat(t) == flat(fix["title"]) for _, lv, _, t in c.body):
            return 1
        at = next((i for i, lv, _, t in c.body if lv == 1 and flat(t) == flat(fix["after"])), None) if fix["after"] else None
        if at is None and fix["after"]:
            at = next((i for i, lv, _, _ in reversed(c.body) if lv == 1), None)
        b = E.blocks[c.at if at is None else at].id
        E.do({"op": "add", "b": b, "v": "h1", "text": fix["title"], "end": at is not None})
        return 1

    def go(_H, L):
        if fix["do"] == "renum":
            n[0] = renum(L, fix["map"], own=False)
            return
        if fix["do"] == "fact":
            from .meet import put_fact
            n[0] = put_fact(L, fix)
            return
        pat = _pat(fix["old"])
        for p in (p for t in L for p in t.iter(f"{HP}p")):
            s = text(p)
            if not s.strip():
                continue
            if fix.get("whole"):
                i = _whole(s, fix["old"])
                new = s if i is None else s[:i] + fix["new"]
            else:
                new = pat.sub(lambda _: fix["new"], s)
            if new != s:
                retext(p, new)
                n[0] += 1
    E.run(lambda: E.op_whole({"fn": go}))
    return n[0]
