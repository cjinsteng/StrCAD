# -*- coding: utf-8 -*-
"""목차 파일(02-2)을 각 장의 제목 · 쪽에 맞추기

lines(book, 볼 파일들, 장 번호들, 예전 파일) → 고치는 함수 fn(문단 목록) → (새 문단 목록 또는 None, [바꾼 것])
쪽 번호: 한글이 저장한 줄 배치가 다 있으면 정확한 쪽.  이 프로그램에서 고친 뒤라면 어림이므로, 예전 파일과 견주어 밀린 만큼만 더하고 뺌
"""
from .check import load
from .outline import sync, tops, text, heads
from .parts import BY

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


def lines(files, old=None):
    """files = {번호: 파일 경로}, old = {번호: 예전 파일 경로}"""
    jobs = []
    for k, path in files.items():
        if not path or not path.lower().endswith(".hwpx") or not BY[k][3]:
            continue
        f = load(path)
        at, C = _where(f)
        was = _where(load(old[k]))[0] if old and old.get(k) and old[k].lower().endswith(".hwpx") else {}
        same = {t: v for (_, num), (v, t) in was.items() if num}

        def page(n, num, now=None, at=at, f=f, was=was, same=same):
            """now = 목차에 적힌 쪽"""
            v, t = at.get((n, num), (None, ""))
            if v is None or not f.guess or now is None:
                return v
            before = same.get(t) if num else (was.get((n, None)) or (None,))[0]
            return now + v - before if before is not None else None
        jobs.append((BY[k][3], {n: c for n, c in C.items() if c.tidy()}, page))

    def fn(L):
        did = []
        for part, C, page in jobs:
            new, d = sync(L, part, C, page)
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
