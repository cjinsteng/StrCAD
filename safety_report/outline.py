# -*- coding: utf-8 -*-
"""제목과 차례: 장 · 절 제목 찾기, 번호 다시 매기기, 장 앞의 차례와 목차 파일(02-2) 맞추기

heads(글 목록) → {장 번호: Chap}       글 목록 = 맨 바깥 문단의 글 (차례대로)
본문의 제목 = 본문의 '제 n 장' 아래의 'n.1 제목' · 'n.1.1 제목'.   그 앞쪽의 'n.1 제목' 은 장 표지의 차례
"""
import copy
import re

from .hwpx_tpl import HP, own_text
from .paper import atoms, build, text

CH = re.compile(r"^\s*제\s*(\d+)\s*장\s*(.*)")
H1 = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\.?\s+(\S.*)")
H2 = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\.(\d{1,2})\.?\s+(\S.*)")
LINE = re.compile(r"^\s*(.*?)\s*\t?\s*([ⅠⅡ])\s*-\s*(\d+)\s*$")                 # 목차의 한 줄


class Chap:
    def __init__(self, no, at, title):
        self.no, self.at, self.title = no, at, title                   # at = 본문의 '제 n 장' 이 몇 번째 문단인가
        self.lost = False                                              # 본문에 '제 n 장' 줄이 없음 (at = 본문의 첫 절 제목)
        self.cover, self.body = [], []                                  # [(문단, n.m 의 m, 제목)] · [(문단, 단계, 번호, 제목)]

    def ideal(self):
        """차례대로 다시 매긴 번호"""
        m = k = 0
        out = []
        for _, lv, _, _ in self.body:
            m, k = (m + 1, 0) if lv == 1 else (m, k + 1)
            out.append(f"{self.no}.{m}" if lv == 1 else f"{self.no}.{m}.{k}")
        return out

    def tidy(self):
        return [x[2] for x in self.body] == self.ideal()


def flat(s):
    return re.sub(r"[\s·ㆍ⋅⦁‧•∙]", "", s)


def heads(T):
    at = {}
    for i, s in enumerate(T):
        m = CH.match(s) if s and len(s) < 80 else None
        if m:
            at[int(m[1])] = (i, m[2].strip())
    # 표지에만 있는 '제 n 장' (아래에 그 장의 절이 없는 것) 은 뺌
    got = {}
    for i, s in enumerate(T):
        if not s or len(s) > 90 or LINE.match(s) or re.search(r"[다음함임]\.\s*$", s):
            continue
        m2 = H2.match(s)
        m = m2 or H1.match(s)
        if m and int(m[1]) in at:
            got.setdefault(int(m[1]), []).append((i, 2 if m2 else 1, m2 and f"{int(m[1])}.{int(m[2])}.{int(m[3])}" or f"{int(m[1])}.{int(m[2])}", m[m.lastindex].strip()))
    lost = set()
    for n, L in got.items():                                           # 앞의 목록에만 '제 n 장' 이 있고 본문에는 그 줄이 빠진 장: 마지막 'n.1 제목' 부터가 본문
        end = min([a for a, _ in at.values() if a > at[n][0]], default=len(T))
        far = [i for i, lv, num, _ in L if i > end and num == f"{n}.1"]
        if far and not any(at[n][0] < x[0] < end for x in L):
            at[n] = far[-1], at[n][1]
            lost.add(n)
    out = {}
    for n, L in sorted(got.items(), key=lambda x: at[x[0]][0]):
        i, title = at[n]
        end = min([a for k, (a, _) in at.items() if a > i and k in got], default=len(T))
        c = Chap(n, i, title)
        c.cover = [(j, int(num.split(".")[1]), t) for j, lv, num, t in L if j < i and lv == 1]
        c.lost = n in lost
        c.body = [x for x in L if i - c.lost < x[0] < end]
        if c.body or c.cover:
            out[n] = c
    return out


def retext(p, new):
    """문단의 글을 new 로.  바뀌지 않은 앞뒤의 글자 모양과 그 사이의 것(탭 …)은 그대로"""
    L = []
    for c, x, k in atoms(p):
        L += [(c, ch, "s") for ch in x] if k == "s" else [(c, x, k)]
    old = [x if k == "s" else "\t" if k == "t" else None for _, x, k in L]
    seen = [i for i, s in enumerate(old) if s is not None]              # 글자가 아닌 것은 건너뜀
    a = 0
    while a < min(len(seen), len(new)) and old[seen[a]] == new[a]:
        a += 1
    b = 0
    while b < min(len(seen), len(new)) - a and old[seen[-1 - b]] == new[-1 - b]:
        b += 1
    if a == len(seen) == len(new):
        return
    gone = set(seen[a:len(seen) - b])
    at = seen[a] if a < len(seen) else (seen[-1] + 1 if seen else len(L))
    near = [L[i][0] for i in (seen[a:a + 1] if gone else seen[a - 1:a] if a else seen[:1])]
    c = near[0] if near else L[0][0] if L else p.find(f"{HP}run").get("charPrIDRef", "0") if p.find(f"{HP}run") is not None else "0"
    out = []
    for i in range(len(L) + 1):
        if i == at:
            out += [(c, s, "s") for s in new[a:len(new) - b]]
        if i < len(L) and i not in gone:
            out.append(L[i])
    build(p, join(out))


def join(L):
    """이어진 같은 모양의 글을 한 조각으로"""
    out = []
    for c, x, k in L:
        if k == "s" and out and out[-1][2] == "s" and out[-1][0] == c:
            out[-1] = (c, out[-1][1] + x, k)
        else:
            out.append((c, x, k))
    return out


def renum(s, new):
    """제목 글의 앞 번호만 바꿈"""
    return re.sub(r"^(\s*)\d+(?:\.\d+)+", lambda m: m[1] + new, s, count=1)


# ------------------------------------------------------------------ 목차 파일
def sync(tops, part, chaps, page, old=None):
    """목차의 문단들(tops)을 본문에 맞춤 → 새 문단 목록 (바뀐 것이 없으면 None), [무엇을 바꿨나]

    chaps = {장: Chap}   page(장, 번호 또는 None = 장 표지, 지금 적힌 쪽 또는 None) → 쪽 또는 None(모름: 있던 줄의 쪽은 그대로 둠)      part = "Ⅰ" | "Ⅱ"
    같은 제목의 줄은 번호와 쪽만, 번호만 같은 줄은 제목을 바꿈. 없는 절은 줄을 넣고, 본문에 없는 절은 줄을 뺌"""
    L, did = list(tops), []
    T = [text(p) for p in L]

    def line(i):
        m = LINE.match(T[i])
        return m if m and m[2] == part else None
    for n, c in chaps.items():
        at = next((i for i in range(len(L)) if line(i) and CH.match(line(i)[1]) and int(CH.match(line(i)[1])[1]) == n), None)
        if at is None:
            continue
        want = [(num, t) for _, lv, num, t in c.body if lv == 1]
        end = at + 1
        while end < len(L) and line(end) and H1.match(line(end)[1]) and int(H1.match(line(end)[1])[1]) == n:
            end += 1
        have = [(i, H1.match(line(i)[1])) for i in range(at + 1, end)]
        if not want:
            continue

        def like(a, b):
            a, b = flat(a), flat(b)
            return a == b or min(len(a), len(b)) > 3 and (a.startswith(b) or b.startswith(a))
        pair, left = {}, list(have)
        for w in want:                                                 # 제목이 같은 줄 먼저, 다음은 번호가 같은 줄
            h = next((x for x in left if like(x[1][3], w[1])), None)
            if h:
                pair[w[0]] = h
                left.remove(h)
        for w in want:
            h = next((x for x in left if w[0] not in pair and f"{int(x[1][1])}.{int(x[1][2])}" == w[0]), None)
            if h:
                pair[w[0]] = h
                left.remove(h)
        new = []
        for num, t in want:
            if num in pair:
                i, m = pair[num]
                was = LINE.match(T[i])
                pg = page(n, num, int(was[3]))
                s = renum(T[i], num)
                if not like(m[3], t):
                    s = s.replace(m[3].strip(), t, 1)
                    did.append(f"{num} 제목")
                if pg is not None and pg != int(was[3]):
                    s = re.sub(r"\d+(\s*)$", lambda x, pg=pg: str(pg) + x[1], s)
                    did.append(f"{num} 쪽 번호")
                if s != T[i] and renum(T[i], num) != T[i]:
                    did.append(f"{num} 번호")
                p = L[i]
                if s != T[i]:
                    p = copy.deepcopy(p)
                    retext(p, s)
                new.append(p)
            else:
                src = L[have[min(len(new), len(have) - 1)][0]] if have else next((L[i] for i in range(len(L)) if line(i) and H1.match(line(i)[1])), None)
                if src is None:
                    continue
                p, s = copy.deepcopy(src), text(src)
                p.set("pageBreak", "0")
                m = LINE.match(s)
                s = s.replace(m[1], f"{num} {t}", 1)
                s = re.sub(r"\d+(\s*)$", lambda x, v=page(n, num, None) or int(line(at)[3]): str(v) + x[1], s)
                retext(p, s)
                new.append(p)
                did.append(f"{num} 줄 넣음")
        did += [f"{x[1][1]}.{x[1][2]} {x[1][3].strip()} 줄 뺌" for x in left]
        m = line(at)
        pg = page(n, None, int(m[3]))
        if pg is not None and pg != int(m[3]):
            p = copy.deepcopy(L[at])
            retext(p, re.sub(r"\d+(\s*)$", lambda x, pg=pg: str(pg) + x[1], T[at]))
            L[at] = p
            did.append(f"제{n}장 쪽 번호")
        L[at + 1:end] = new
        T = [text(p) for p in L]
    return (L if did else None), did


def tops(doc):
    return [p for s in doc.secs.values() for p in s.findall(f"{HP}p")]


def titles(doc):
    """파일 하나의 제목들"""
    return heads([own_text(p) for p in tops(doc)])
