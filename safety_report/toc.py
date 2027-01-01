# -*- coding: utf-8 -*-
"""목차 파일(02-2)을 각 장의 제목 · 쪽에 맞추기

lines(book, 볼 파일들, 장 번호들, 예전 파일) → 고치는 함수 fn(문단 목록) → (새 문단 목록 또는 None, [바꾼 것])
쪽 번호: 한글이 저장한 줄 배치가 다 있으면 정확한 쪽.  이 프로그램에서 고친 뒤라면 어림이므로, 예전 파일과 견주어 밀린 만큼만 더하고 뺌
"""
from .check import load
from .outline import CH, H1, cut_chap, flat, heads, renumber, row, sync, text, tops
from .parts import FIRST

ID = "02-2"


def _where(f):
    """파일 → {(장, 번호 또는 None): 종이에 찍히는 쪽}, {장: Chap}"""
    T = tops(f.doc)
    C = heads([text(p) for p in T])
    first = {id(t[0]): t[1] for t in f.top}
    out = {}
    if f.start is None:
        return out, C
    for n, c in C.items():
        for i, lv, num, title in c.body:
            if lv == 1:
                out[n, num] = f.start + first[id(T[i])] - f.at, title
        cover = [first[id(T[i])] for i, _, _ in c.cover]
        out[n, None] = f.start + (cover[0] if cover else first[id(T[c.at])]) - f.at, ""
    return out, C


def lines(files, old=None, parts=FIRST):
    """files = {번호: 파일 경로}, old = {번호: 예전 파일 경로}, parts = 이 건물의 목록"""
    jobs, BY = [], parts.BY
    for k, path in files.items():
        if not path or not path.lower().endswith(".hwpx") or k not in BY or not BY[k].part:
            continue
        f = load(path)
        at, C = _where(f)
        was, had = _where(load(old[k])) if old and old.get(k) and old[k].lower().endswith(".hwpx") else ({}, None)
        same = {t: v for (_, num), (v, t) in was.items() if num}

        m, gone, had2, was2 = {}, [], had, was
        if had and BY[k].part == "Ⅰ" and [flat(c.title) for c in C.values()] != [flat(c.title) for c in had.values()] and len(C) != len(had):
            new = {flat(c.title): n for n, c in C.items()}                 # 한 파일 안에서 장을 넣거나 지움: 예전 번호 → 지금 번호
            to = {n: new.get(flat(c.title)) for n, c in had.items()}
            gone = [n for n, x in to.items() if x is None]
            m = {str(n): x for n, x in to.items() if x not in (None, n)}
            had2 = {to[n]: c for n, c in had.items() if to[n]}
            was2 = {(to[n], num and f"{to[n]}.{num.split('.')[1]}"): v for (n, num), v in was.items() if to.get(n)}
        off = []                                                       # [(지금 쪽, 목차에 적힌 쪽 - 예전 쪽)]

        def page(n, num, now=None, at=at, f=f, was=was2, same=same, off=off):
            """now = 목차에 적힌 쪽"""
            v, t = at.get((n, num), (None, ""))
            if v is None or not f.guess:
                return v
            if now is None:                                            # 새 줄: 바로 앞 제목에서 어긋난 만큼 더함
                near = [x for x in off if x[0] <= v]
                return v + (max(near, key=lambda x: x[0])[1] if near else 0)
            before = same.get(t) if num else (was.get((n, None)) or (None,))[0]
            return now + v - before if before is not None else None
        jobs.append((BY[k].part, {n: c for n, c in C.items() if c.tidy()}, page, had2, gone, m, (at, was2, same, off)))

    def fn(L):
        did = []
        for part, C, page, had, gone, m, (at, was, same, off) in jobs:
            for n in gone:
                new = cut_chap(L, part, n)
                if new:
                    L = new
                    did.append(f"제{n}장 뺌")
            if m:
                L = renumber(L, part, m)
                did.append("장 번호")
            off.clear()
            by = {flat(t): v for (_, num), (v, t) in at.items() if num}
            for p in L:
                r = row(text(p), part)
                h, c = r and H1.match(r[0]), r and CH.match(r[0])
                a, b = (by.get(flat(h[3])), same.get(h[3].strip())) if h else ((at.get((int(c[1]), None)) or [None])[0], (was.get((int(c[1]), None)) or [None])[0]) if c else (None, None)
                if a is not None and b is not None:
                    off.append((a, r[1] - b))
            new, d = sync(L, part, C, page, had)
            L, did = new or L, did + d
        return (L if did else None), did
    return fn


def fix(doc, fn):
    """목차 파일(Hwpx)을 그 자리에서 고침 → [바꾼 것]"""
    L = tops(doc)
    new, did = fn(L)
    if new:
        sec = L[0].getparent()
        for p in L:
            if p.getparent() is sec:
                sec.remove(p)
        for p in reversed(new):
            sec.insert(0, p)
        doc.moved = True
    return did
