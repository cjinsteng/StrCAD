# -*- coding: utf-8 -*-
"""보낸 기록의 [비교]: 예전에 보낸 파일과 지금 파일의 다른 곳 (화면은 web/diff.html → web/trial.js)

show(예전 Edit, 지금 Edit) → {"a": 예전 모습, "b": 지금 모습, "edits": [다른 곳마다 바뀐 문단]}    꼴은 trial.py show() 와 같음
문단의 번호는 파일마다 따로 매겨지므로 같은 문단끼리 짝지은 뒤 지금 파일의 번호를 예전 것에 맞춤.  새로 생긴 문단은 n번호
"""
import difflib
import hashlib
import re
from collections import Counter

from lxml import etree

from .hwpx_tpl import HC, HH, HP, _addr
from .outline import H1, H2
from .paper import atoms, name, text
from .trial import _near, _view

LIKE = .4                                                              # 이만큼 비슷하면 고친 문단, 아니면 빠지고 새로 들어간 문단


class Side:
    """파일 하나의 문단마다 글 · 그림 · 모양"""

    def __init__(self, E):
        self.E, self.pic = E, {}
        self.css = dict(re.findall(r"\.([cq]\d+)\{([^}]*)\}", E.look.css()))
        self.box = {}
        for e in E.head.iter(f"{HH}borderFill"):
            self.box[e.get("id")] = re.sub(rb'^(<[^>]*?) id="\d+"', rb"\1", etree.tostring(e, with_tail=False))
        self.ids = [b.id for b in E.blocks]
        self.el = {b.id: b.el for b in E.blocks}
        self.txt = {i: [text(p, self.obj) for p in el.iter(f"{HP}p")] for i, el in self.el.items()}
        self.key = ["\x1f".join(self.txt[i]) + "\x1e" * sum(1 for _ in self.el[i].iter(f"{HP}tbl")) for i in self.ids]
        self.head, h = {}, "장의 앞부분"
        for i in self.ids:
            s = self.txt[i][0].strip()
            if len(s) < 90 and (H1.match(s) or H2.match(s)):
                h = s
            self.head[i] = h

    def obj(self, x):
        if name(x) == "equation":
            return f"⟦수식 {' '.join((x.findtext(f'{HP}script') or '').split())}⟧"
        return "⟦그림 " + ",".join(self.hash(im.get("binaryItemIDRef")) for im in x.iter(f"{HC}img")) + "⟧"

    def hash(self, k):
        if k not in self.pic:
            self.pic[k] = hashlib.md5(self.E.files.get(self.E.look.bins.get(k) or "", b""), usedforsecurity=False).hexdigest()
        return self.pic[k]

    def page(self, i):
        """쪽 번호 · 머리말 감추기 · 종이 여백"""
        return [(name(x), sorted(x.attrib.items()), [sorted(m.attrib.items()) for m in x]) for x in self.el[i].iter(f"{HP}newNum", f"{HP}pageHiding", f"{HP}pageNum", f"{HP}pagePr")]

    def look(self, i):
        """글자 · 문단 · 칸의 모양 (번호가 아니라 내용으로)"""
        out = []
        for p in self.el[i].iter(f"{HP}p"):
            out.append((self.css.get("q" + p.get("paraPrIDRef", "")), p.get("pageBreak")))
            last = None
            for c, _, k in atoms(p):
                s = self.css.get(f"c{c}") if k == "s" else None
                if s and s != last:
                    out.append(s)
                    last = s
        for tc in self.el[i].iter(f"{HP}tc"):
            out.append((_addr(tc), self.box.get(tc.get("borderFillIDRef")), tc.find(f"{HP}cellSz").get("width") if tc.find(f"{HP}cellSz") is not None else ""))
        return out


def _like(a, b):
    """두 글이 비슷한 정도 0 ~ 1 (두 글자씩 끊어 겹치는 만큼)"""
    x, y = (Counter(s[i:i + 2] for i in range(max(1, len(s) - 1))) for s in (a, b))
    return 2 * sum((x & y).values()) / max(1, sum(x.values()) + sum(y.values()))


def _pair(A, B):
    """바뀐 구간의 문단 글 A, B → 짝 [(i, j)] (차례를 지키며 비슷한 것끼리)"""
    n, m = len(A), len(B)
    if n * m > 4000:
        return [(i, i) for i in range(min(n, m)) if _like(A[i], B[i]) >= LIKE]
    L = [[_like(a, b) if a.strip() and b.strip() else 0 for b in B] for a in A]
    T = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            T[i][j] = max(T[i + 1][j], T[i][j + 1], T[i + 1][j + 1] + L[i][j] if L[i][j] >= LIKE else 0)
    out, i, j = [], 0, 0
    while i < n and j < m:
        if L[i][j] >= LIKE and T[i][j] == T[i + 1][j + 1] + L[i][j]:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif T[i][j] == T[i + 1][j]:
            i += 1
        else:
            j += 1
    return out


def rows(A, B):
    """→ [(예전 문단 또는 None, 지금 문단 또는 None, 글이 바뀌었나)] 차례대로"""
    out = []
    for op, i, j, x, y in difflib.SequenceMatcher(None, A.key, B.key, autojunk=False).get_opcodes():
        if op == "equal":
            out += [(a, b, False) for a, b in zip(A.ids[i:j], B.ids[x:y])]
            continue
        p, q = i, x
        for k, l in _pair(A.key[i:j], B.key[x:y]) + [(j - i, y - x)]:
            out += [(a, None, True) for a in A.ids[p:i + k]] + [(None, b, True) for b in B.ids[q:x + l]]
            if i + k < j:
                out.append((A.ids[i + k], B.ids[x + l], True))
            p, q = i + k + 1, x + l + 1
    return out


def _say(L):
    s = re.sub(r"\s+", " ", re.sub("⟦그림.*?⟧", "(그림)", " ".join(x for x in L if x.strip()))).strip()
    return s[:60] + ("…" if len(s) > 60 else "") if s else "빈 줄"


def _what(s, t):
    """고친 문단 · 표에서 달라진 글만"""
    new, gone = ([u for u in a if u.strip() and u not in b] for a, b in ((t, s), (s, t)))
    return _say(new) if new else f"뺀 글: {_say(gone)}" if gone else "줄이나 칸의 수가 달라졌습니다"


def show(old, now):
    A, B = Side(old), Side(now)
    R = rows(A, B)
    to = {b: a if a else f"n{b}" for a, b, _ in R if b}
    a, b = _view(old), _view(now)
    b["pages"] = [[to[i] for i in L] for L in b["pages"]]
    b["down"], b["html"] = ({to[i]: v for i, v in b[k].items()} for k in ("down", "html"))
    left, right, seq = A.ids, [to[i] for i in B.ids], [x or to[y] for x, y, _ in R]
    ls, rs, out = set(left), set(right), []

    def add(what, where, why, new=(), gone=(), chg=()):
        k = (*gone, *new, *chg)[0]
        out.append({"n": len(out), "what": what, "where": where, "why": why, "late": "", "bad": "", "new": list(new), "gone": list(gone), "chg": list(chg), "go": [[k if k in ls else _near(seq, ls, k), k if k in rs else _near(seq, rs, k)]]})
    i = 0
    while i < len(R):
        x, y, diff = R[i]
        if x and y:
            if diff:
                s, t = A.txt[x], B.txt[y]
                pic = [re.sub("⟦그림.*?⟧", "", u) for u in s] == [re.sub("⟦그림.*?⟧", "", u) for u in t]
                add("그림 바뀜" if pic else "표 고침" if A.el[x].find(f".//{HP}tbl") is not None else "글 고침", B.head[y], _what(s, t), chg=[x])
            elif A.page(x) != B.page(y):
                add("쪽 설정 바뀜", B.head[y], "쪽 번호나 여백이 다릅니다", chg=[x])
            elif A.look(x) != B.look(y):
                add("모양 바뀜", B.head[y], _say(B.txt[y]), chg=[x])
            i += 1
            continue
        j = i
        while j < len(R) and not (R[j][0] and R[j][1]):
            j += 1
        gone, new = [r[0] for r in R[i:j] if r[0]], [r[1] for r in R[i:j] if r[1]]
        add("빠지고 들어감" if gone and new else "들어감" if new else "빠짐", B.head[new[0]] if new else A.head[gone[0]], _say([t for k in new for t in B.txt[k]] if new else [t for k in gone for t in A.txt[k]]), [to[k] for k in new], gone)
        i = j
    flat = [sorted(re.sub("<[^>]*>", "", h) for h in v["sides"].values()) for v in (a, b)]
    if flat[0] != flat[1]:
        add("머리말 바뀜", "머리말 · 꼬리말", "종이 위아래에 찍히는 글이 다릅니다", chg=[next((k for k in seq if k in ls and k in rs), seq[0])])
    return {"a": a, "b": b, "edits": out}
