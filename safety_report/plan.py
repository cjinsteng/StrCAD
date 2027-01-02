# -*- coding: utf-8 -*-
"""장을 넣고 뺌: 목록(list.json) · 번호가 밀리는 장들의 파일 · 편 표지의 목록 · 목차(02-2)

add(B, 묶음, 앞의 장, 이름, blank)   drop(B, k)   restore(B, k)   rename(B, k, 이름)      → 알릴 말      B = Book
renum(문단들, 바꿀 번호, 자기 장)     글 속의 번호를 한 번에 바꿈.   바꿀 번호 = {"ch": {"7": 8}, "app": {"6": 7}, "sec": {"7.3": "7.4"}, "cap": {"표 7.3": "표 7.4"}}
"""
import contextlib
import copy
import os
import re
import secrets
import tempfile

from . import toc
from .check import load
from .hwpx_tpl import HP, Hwpx, _int
from .outline import CH, H1, LINE, cut_chap, flat, heads, put_chap, renumber, retext, row, span, text, tops
from .parts import APP, MAIN, Part
from .share import BookError

AP = re.compile(r"^(\s*부록\s*)(\d+)(\.?\s*)(.*)")                        # 목차의 부록 한 줄


# ------------------------------------------------------------------ 번호
def _key(no):
    return tuple(int(x) for x in re.findall(r"\d+", no))


def numbered(L):
    """목록의 번호를 차례대로.   no 가 "" = 새로 넣은 것, "+" = 앞의 것과 같은 묶음에 넣은 것"""
    out, n = [], 0
    main = [p for p in L if p.kind == MAIN]
    sub = {}
    for i, p in enumerate(main):
        if p.part == "Ⅱ":
            n += 1
            name = re.sub(r"^제2편\s*\d+장\.?\s*", "", p.name)
            out.append(p._replace(no=f"{3 + n:02d}", name=f"제2편 {n}장. {name}"))
        elif p.part:
            out.append(p)
        else:
            g = (main[i - 1].no if not p.no or p.no == "+" else p.no).split("-")[0] if i else "00"
            sub[g] = sub.get(g, 0) + 1
            p = p._replace(no=f"{g}-{sub[g]}")
            main[i] = p
            out.append(p)
    A = [p for p in L if p.kind == APP]
    top, was, cnt, pre = -1 if A and _key(A[0].no) == (0,) else 0, object(), {}, ()
    for p in A:
        k = _key(p.no)
        if p.no == "+":
            k = pre[:-1] + (None,)                                  # 바로 앞의 것과 같은 묶음
        g = k[0] if k else object()
        if g != was:
            top, was, cnt = top + 1, g, {}
        new, old = (top,), ()
        for d, x in enumerate(k[1:]):                                # 묶음 안의 번호도 차례대로
            old = k[:d + 2] if x is not None else (*k[:d + 1], p.id)
            if old not in cnt:
                cnt[old] = cnt[len(old), new] = cnt.get((len(old), new), 0) + 1
            new += (cnt[old],)
        pre = k or (g,)
        out.append(p._replace(no="부록 " + "-".join(map(str, new))))
    return out


def chapters(L):
    """{id: 제2편의 몇 장}"""
    return {p.id: i for i, p in enumerate((p for p in L if p.part == "Ⅱ"), 1)}


def apps(L):
    """{id: 부록 번호의 첫 숫자}"""
    return {p.id: _key(p.no)[0] for p in L if p.kind == APP and _key(p.no)}


def moved(a, b):
    """두 목록에서 번호가 달라진 것 {"7": 8}"""
    return {str(n): b[k] for k, n in a.items() if k in b and b[k] != n}


def swap(s, m):
    """글 속에서 번호를 가리키는 말을 바꿈 (제 7 장 · 표 7.1 · 7.2절 · 부록 6)"""
    ch, app, sec, cap = (m.get(k) or {} for k in ("ch", "app", "sec", "cap"))

    def c(x):
        return f"{x[1]}{ch[x[2]]}{x[3]}" if x[2] in ch else x[0]

    def t(x):
        k = f"{x[1]} {x[3]}.{x[4]}"
        if k in cap:
            return x[1] + x[2] + cap[k].split(" ")[1]
        return f"{x[1]}{x[2]}{ch[x[3]]}.{x[4]}" if x[3] in ch else x[0]

    def h(x):
        if x[0] in sec:
            return sec[x[0]]
        a, b = x[0].split(".", 1)
        return f"{ch[a]}.{b}" if a in ch else x[0]
    if ch:
        s = re.sub(r"(제\s*)(\d+)(\s*장)", c, s)
    if ch or cap:
        s = re.sub(r"(표|그림|사진)(\s*)(\d+)\.(\d+)", t, s)
    if ch or sec:
        s = re.sub(r"(?<![\d.])\d{1,2}\.\d{1,2}(?:\.\d{1,2})?(?=\s*(?:절|항)(?![가-힣]{2}))", h, s)
    if app:
        s = re.sub(r"(부록\s*)(\d+)", lambda x: x[1] + str(app.get(x[2], x[2])), s)
    return s


def lead(s, m):
    """제목의 앞 번호도"""
    ch, sec = m.get("ch") or {}, m.get("sec") or {}

    def f(x):
        if x[2] in sec:
            return x[1] + sec[x[2]]
        a, b = x[2].split(".", 1)
        return f"{x[1]}{ch[a]}.{b}" if a in ch else x[0]
    return re.sub(r"^(\s*)(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)(?=\.?\s)", f, s)


def renum(L, m, own=True):
    """문단들(표 · 머리말 안까지)의 번호를 바꿈 → 바꾼 수.   own = 그 장의 파일이라 제목의 번호도 바꿈"""
    n, H = 0, set()
    if own:
        H = {i for c in heads([text(p) for p in L]).values() for x in c.body + c.cover for i in x[:1]}
    for i, top in enumerate(L):
        for p in top.iter(f"{HP}p"):
            s = text(p)
            if not s.strip():
                continue
            new = swap(s, m)
            if p is top and i in H:
                new = lead(new, m)
            if new != s:
                retext(p, new)
                n += 1
    return n


def refs(T, m):
    """글들 가운데 바꿀 번호를 가리키는 것"""
    return [s for s in T if swap(s, m) != s]


# ------------------------------------------------------------------ 새 장
def _start(d):
    return next((e for s in reversed(d.secs.values()) for e in reversed(list(s.iter(f"{HP}newNum"))) if e.get("numType") == "PAGE"), None)


def _hwpx(B, k):
    p = B.path(k)
    return p if p and p.lower().endswith(".hwpx") else None


def blank(B, n, title, secs=()):
    """이 보고서의 다른 장을 본떠 제목만 있는 장 → Hwpx (본뜰 장이 없으면 None)"""
    L = [k for k, c in chapters(B.parts.L).items() if c > 1 and _hwpx(B, k)]
    for k in sorted(L, key=lambda k: os.path.getsize(B.path(k))):
        d = Hwpx(B.path(k))
        T = tops(d)
        S = [text(p) for p in T]
        C = heads(S)
        c = C.get(B.parts.chap(k))
        if len(C) != 1 or not c or c.lost or not any(x[1] == 1 for x in c.body) or len(d.secs) != 1:
            continue
        sec = T[0].getparent()
        head = T[next(x[0] for x in c.body if x[1] == 1)]
        used = {x[0] for x in c.body}
        plain = next((p for i, p in enumerate(T) if i > c.at and i not in used and len(S[i].strip()) > 12 and not re.match(r"\s*[<\[(①-⑳•∙\-]", S[i]) and p.find(f".//{HP}tbl") is None and p.find(f".//{HP}ctrl") is None), head)
        for p in T[c.at + 1:]:
            sec.remove(p)
        names = list(secs) or ["개 요"]

        def like(p, s):
            q = copy.deepcopy(p)
            q.set("pageBreak", "0")
            for x in list(q.iter(f"{HP}ctrl")):
                x.getparent().remove(x)
            retext(q, s)
            return q
        at = list(sec).index(T[c.at])
        for i, s in enumerate(names, 1):
            sec.insert(at + 1, like(head, f"{n}.{i} {s}"))
            sec.insert(at + 2, like(plain, "내용을 적어 주세요."))
            at += 2
        cover = [T[i] for i, _, _ in c.cover]
        for i, s in enumerate(names, 1):
            if i <= len(cover):
                retext(cover[i - 1], f"{n}.{i} {s}")
            elif cover:
                cover[-1].addnext(like(cover[-1], f"{n}.{i} {s}"))
                cover.append(cover[-1].getnext())
        for p in cover[len(names):]:
            sec.remove(p)
        for top in T[:c.at + 1]:
            for p in top.iter(f"{HP}p"):
                m = re.match(r"(\s*제\s*)\d+(\s*장\s*)", text(p))
                if m:
                    retext(p, f"{m[1]}{n}{m[2]}{title}")
        d.moved = True
        return d
    return None


# ------------------------------------------------------------------ 편 표지 · 목차
def _cover(d, m, n=None, title="", cut=None):
    """제2편 1장 파일 맨 앞의 '제 n 장' 목록"""
    T = tops(d)
    S = [text(p) for p in T]
    c = heads(S).get(1)
    L = [i for i, s in enumerate(S) if CH.match(s) and (c is None or i < c.at)]
    L = [i for j, i in enumerate(L) if int(CH.match(S[i])[1]) == j + 1]      # 목록 뒤의 1장 표지 제목은 빼고
    if len(L) < 2:
        return 0
    did = 0
    for i in L:
        k = CH.match(S[i])[1]
        if cut and int(k) == cut:
            T[i].getparent().remove(T[i])
            did += 1
        elif k in m:
            retext(T[i], re.sub(r"(제\s*)\d+", lambda x, k=k: x[1] + str(m[k]), S[i], count=1))
            did += 1
    if n:
        near = next((i for i in reversed(L) if int(CH.match(S[i])[1]) < n), None)
        src = T[L[0] if near is None else near]
        q = copy.deepcopy(src)
        retext(q, re.sub(r"^(\s*제\s*)\d+(\s*장\s*).*", lambda x: f"{x[1]}{n}{x[2]}{title}", text(src)))
        (src.addprevious if near is None else src.addnext)(q)
        did += 1
    return did


def _toc_app(L, was, now, old, new):
    """목차의 부록 줄 (묶음 하나에 한 줄).   was · now = 부록 번호들(id → 번호), old · new = Parts"""
    T = [(i, AP.match(text(p))) for i, p in enumerate(L)]
    rows = {int(m[2]): i for i, m in T if m and not LINE.match(text(L[i]))}
    if not rows:
        return L
    a, b = {}, {}
    for x, d in ((was, a), (now, b)):
        for k, n in x.items():
            d.setdefault(n, []).append(k)
    keep = {}                                                      # 지금 번호 → 예전 번호
    for n, ks in b.items():
        o = next((was[k] for k in ks if k in was), None)
        if o is not None:
            keep[n] = o
    out, pos = {}, sorted(rows.values())
    for n in sorted(b):
        if n in keep and keep[n] in rows:
            p = L[rows[keep[n]]]
            if keep[n] != n:
                p = copy.deepcopy(p)
                retext(p, AP.sub(lambda x, n=n: f"{x[1]}{n}{x[3]}{x[4]}", text(p), count=1))
            o, x = old.BY[a[keep[n]][0]], new.BY[b[n][0]]
            if o.id == x.id and o.name != x.name and flat(AP.match(text(p))[4]) == flat(o.name):
                p = copy.deepcopy(p)
                retext(p, text(p).replace(AP.match(text(p))[4].strip(), x.name, 1))
            out[n] = p
        elif n not in keep and n:
            p = copy.deepcopy(L[pos[-1]])
            retext(p, AP.sub(lambda x, n=n, k=b[n][0]: f"{x[1]}{n}{x[3]}{new.BY[k].name}", text(p), count=1))
            out[n] = p
    lost = [L[i] for n, i in rows.items() if n not in a]                # 목록에 없는데 목차에만 있던 줄은 그대로
    at = pos[0]
    mine = set(pos)
    return L[:at] + [out[n] for n in sorted(out)] + lost + [p for i, p in enumerate(L[at:], at) if i not in mine]


def _toc_front(L, old, new, rename=None):
    """목차 맨 앞의 편 없는 문서 이름들 (제출문 …)"""
    T = [flat(text(p)) for p in L]
    end = next((i for i, s in enumerate(T) if s.startswith("제Ⅰ편") or LINE.match(text(L[i]))), len(T))
    front = {s: i for i, s in enumerate(T[:end]) if s}
    a, b = ([p for p in P.L if p.kind == MAIN and not p.part] for P in (old, new))
    ids = {p.id for p in b}
    for p in a:
        if p.id not in ids and flat(p.name) in front:
            i = front[flat(p.name)]
            return L[:i] + L[i + 1:]
    for i, p in enumerate(b):
        o = old.BY.get(p.id)
        if o and o.name != p.name and flat(o.name) in front:
            j = front[flat(o.name)]
            q = copy.deepcopy(L[j])
            retext(q, p.name)
            return L[:j] + [q] + L[j + 1:]
        if not o:
            j = next((front[flat(x.name)] for x in reversed(b[:i]) if flat(x.name) in front), None)
            plain = [i for s, i in front.items() if L[i].find(f".//{HP}tbl") is None and L[i].find(f".//{HP}secPr") is None]
            if plain:
                src = L[j if j in plain else plain[0]]
                q = copy.deepcopy(src)
                retext(q, p.name)
                j = plain[0] - 1 if j is None else j
                return L[:j + 1] + [q] + L[j + 1:]
    return L


# ------------------------------------------------------------------ 하는 일
@contextlib.contextmanager
def _hold(B, ks):
    """고칠 장들을 잠깐 잡음.  다른 사람이 수정 중이거나 보내지 않은 것이 있으면 아무것도 바꾸지 않음"""
    had = set(B.held)
    got = []
    try:
        for k in ks:
            if B.mine(k) == "edit":
                raise BookError(f"'{B.parts.label(k)}'에 아직 보내지 않은 내용이 있습니다. 번호를 함께 바꿔야 하므로 먼저 [보내기]를 눌러 주세요")
            d = B.lock(k)
            if d and not d["me"]:
                raise BookError(f"{d['who']} 님이 '{B.parts.label(k)}'을 수정 중입니다. 번호를 함께 바꿔야 하므로 끝난 뒤에 해 주세요")
            B.hold(k)
            got.append(k)
        yield
    finally:
        for k in got:
            if k not in had:
                B.free(k)


def _save(B, k, d, why):
    fd, tmp = tempfile.mkstemp(".hwpx")
    os.close(fd)
    try:
        d.save(tmp)
        L = B.info(k)["files"]
        B.put(k, tmp, L[-1]["name"] if L else B.file_name(k) + ".hwpx", why, keep=True)
    finally:
        os.remove(tmp)


def _pages(f):
    """파일 하나가 차지하는 쪽 수 (다음 장은 홀수 쪽에서 시작)"""
    n = f.pages - f.at + 1
    return n + n % 2


def _change(B, fn, why, new=None, ahead=None):
    """fn(목록, 지운 것) → (새 목록, 지운 것).   new = (id, 이름, 절 제목들) 새로 넣는 장 (파일도 만듦)   ahead = 목차에 먼저 적어 둔 줄의 제목"""
    old = B.parts
    L, gone = fn(list(old.L), list(B.gone))
    L = numbered(L)
    now = type(old)(L)
    a, b = chapters(old.L), chapters(L)
    x, y = apps(old.L), apps(L)
    m = {"ch": moved(a, b), "app": moved(x, y)}
    cut = next((n for k, n in a.items() if k not in b), None)
    put = next((n for k, n in b.items() if k not in a), None)
    push = [k for k in b if k in a and a[k] != b[k] and _hwpx(B, k)]                  # 번호가 밀리는 장
    first = next((k for k, n in a.items() if n == 1 and k in b), None)
    first = first if (cut or put) and first and _hwpx(B, first) else None
    T = _hwpx(B, toc.ID)
    did, skip = [], [now.label(k) for k in b if k in a and a[k] != b[k] and B.path(k) and not _hwpx(B, k)]
    todo = list(dict.fromkeys([*push, *([first] if first else []), *([toc.ID] if T else [])]))
    with _hold(B, todo):
        doc, pg = None, None
        # 새 장 · 밀리는 쪽 수
        nxt = next((k for k in sorted(push, key=b.get) if load(B.path(k)).start is not None), None)
        begin = load(B.path(nxt)).start if nxt else None
        delta = 0
        if new and put:
            doc = blank(B, put, new[1], new[2])
            if begin is None:
                p = next((k for k, n in sorted(a.items(), key=lambda x: -x[1]) if b.get(k, 99) < put and _hwpx(B, k)), None)
                f = load(B.path(p)) if p else None
                begin = f.start + _pages(f) if f and f.start is not None else None
        elif put:
            back = next(k for k in b if k not in a)                     # 지운 것을 되살림
            if _hwpx(B, back):
                doc = Hwpx(B.path(back))
                T0 = tops(doc)
                c = next(iter(heads([text(p) for p in T0]).values()), None)
                if c and c.no != put:
                    renum(T0, {"ch": {str(c.no): put}})
                doc.moved = True
        elif cut:
            k = next(k for k, n in a.items() if n == cut)
            if _hwpx(B, k) and nxt:
                f = load(B.path(k))
                delta = f.start - begin if f.start is not None and begin is not None else 0
        if doc is not None:
            e = _start(doc)
            if e is not None and begin:
                e.set("num", str(begin))
            fd, tmp = tempfile.mkstemp(".hwpx")
            os.close(fd)
            try:
                doc.save(tmp)
                f = load(tmp)
                delta = _pages(f) if nxt else 0
                at, C = toc._where(f)
                pg = {n if num is None else num: v[0] for (n, num), v in at.items()}
            finally:
                os.remove(tmp)
        B.relist(lambda *_: (L, gone))
        if doc is not None:
            _save(B, next(k for k in b if k not in a), doc, why)
            did.append("새 장 파일을 만들었습니다" if new else "")
        for k in push:
            d = Hwpx(B.path(k))
            renum(tops(d), m)
            e = _start(d)
            if e is not None and delta:
                e.set("num", str(_int(e, "num") + delta))
            if k == first:
                _cover(d, m["ch"], put, now.BY[_id(b, put)].name.split(". ", 1)[1] if put else "", cut)
            d.moved = True
            _save(B, k, d, why)
        if first and first not in push:
            d = Hwpx(B.path(first))
            if _cover(d, m["ch"], put, now.BY[_id(b, put)].name.split(". ", 1)[1] if put else "", cut):
                d.moved = True
                _save(B, first, d, why)
        if push:
            did.append(f"뒤의 장 {len(push)}개의 번호를 바꿨습니다")
        if T:
            d = Hwpx(T)

            def go(R):
                was = [text(p) for p in R]
                if ahead:                                               # 목차에 먼저 적은 장: 그 줄을 빼고 제자리에 다시 넣음
                    i = next((i for i, s in enumerate(was) if (r := row(s, "Ⅱ")) and (c := CH.match(r[0])) and flat(c[2]) == flat(ahead)), None)
                    if i is not None:
                        n = CH.match(row(was[i])[0])[1]
                        j = i + 1
                        while j < len(R) and (r := row(was[j], "Ⅱ")) and (h := H1.match(r[0])) and h[1] == n:
                            j += 1
                        R = R[:i] + R[j + (j < len(R) and not was[j].strip()):]
                if cut:
                    R = cut_chap(R, "Ⅱ", cut) or R
                R = renumber(R, "Ⅱ", m["ch"], put or cut or 99, delta)
                if put and not span([text(p) for p in R], "Ⅱ", put):
                    k = _id(b, put)
                    f = _hwpx(B, k)
                    c = heads([text(p) for p in tops(load(f).doc)]).get(put) if f else None
                    secs = [(num, t, (pg or {}).get(num)) for _, lv, num, t in c.body if lv == 1] if c else []
                    R = put_chap(R, "Ⅱ", put, c.title if c and c.title else now.BY[k].name.split(". ", 1)[1], secs, (pg or {}).get(put)) or R
                if x != y or any(k in old.BY and old.BY[k].name != now.BY[k].name for k in y):
                    R = _toc_app(R, x, y, old, now)
                R = _toc_front(R, old, now)
                return (R, ["줄"]) if [text(p) for p in R] != was else (None, [])
            if toc.fix(d, go):
                _save(B, toc.ID, d, why)
                did.append("목차도 맞췄습니다")
    # 다른 장에서 그 번호를 가리키는 글
    lost = []
    for k in now.IDS:
        f = _hwpx(B, k)
        if not f or k == toc.ID or k in push or new and k == new[0] or now.BY[k].part == "Ⅰ":
            continue
        S, M, c = [text(p) for p in load(f).doc_paras()], m, cut
        for o in [o for o in B.asks(k) if o["fix"] and o["fix"]["do"] == "renum" and not o["src"]]:      # 아직 반영하지 않은 번호 바꾸기가 있으면 이어서 한 번에
            x = o["fix"]["map"]
            c = next((int(i) for i, v in x["ch"].items() if v == c), None if str(c) in x["ch"] else c)
            M = merge(x, M)
            B.asked(k, lambda L, i=o["id"]: [y for y in L if y["id"] != i])
        L2 = refs(S, M)
        if k == first:
            L2 = [s for s in L2 if not CH.match(s)]
        if L2:
            lost.append((k, [{"now": L2[0].strip()[:160] + (f" 외 {len(L2) - 1}곳" if len(L2) > 1 else ""), "want": swap(L2[0].strip(), M)[:160], "why": "장이나 부록의 번호가 바뀌었습니다", "fix": {"do": "renum", "map": M}}]))
        if c:
            g = [s for s in S if re.search(rf"제\s*{c}\s*장|(?:표|그림|사진)\s*{c}\.\d", s) and not CH.match(s)]
            if g:
                lost.append((k, [{"now": g[0].strip()[:160], "want": "지운 장을 가리키는 글입니다. 직접 고쳐 주세요", "why": f"제{cut}장을 지웠습니다", "fix": None}]))
    n = sum(B.ask(k, L3) for k, L3 in lost)
    if n:
        did.append(f"다른 장 {len({k for k, _ in lost})}개에 반영할 것을 표시했습니다")
    if skip:
        did.append("한글(.hwpx) 파일이 아니어서 번호를 직접 바꿔야 하는 장: " + ", ".join(skip))
    return ". ".join(s for s in did if s)


def _id(d, n):
    return next(k for k, v in d.items() if v == n)


def _clean(name):
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:80]
    name = re.sub(r"^(?:제\s*2\s*편\s*)?(?:제\s*)?\d+\s*장\.?\s*", "", name)
    if not name:
        raise BookError("이름을 적어 주세요")
    return name


def add(B, kind, after, name, make=True, secs=(), ahead=None, group=False):
    """after 뒤에 넣음 ("" = 제2편 · 부록의 맨 앞).   본보고서는 after 가 편 없는 문서면 편 없는 문서로, 아니면 제2편의 장으로"""
    name, P = _clean(name), B.parts
    q = P.BY.get(after)
    if kind not in (MAIN, APP) or after and not q or q and q.kind != kind:
        raise BookError("넣을 자리를 골라 주세요")
    k = "x" + secrets.token_hex(5)
    part = "Ⅱ" if kind == MAIN and (not q or q.part) else ""
    if part and not P.chap(after) and any(n == 1 and B.path(i) for i, n in chapters(P.L).items()):
        raise BookError("제2편의 표지가 1장 파일 안에 있어 그 앞에는 넣을 수 없습니다. 1장 뒤에 넣어 주세요")
    if group and (kind != APP or not q or len(_key(q.no)) < 2):
        raise BookError("이 부록은 묶음이 아닙니다")

    def fn(L, gone):
        if q is None or q.part == "Ⅰ":
            at = next((i for i, p in enumerate(L) if p.kind == kind and (p.part == "Ⅱ" or kind == APP and _key(p.no) != (0,))), len(L))
        elif kind == APP and not group:                                 # 그 묶음의 끝
            at = 1 + max(i for i, p in enumerate(L) if p.kind == APP and _key(p.no)[:1] == _key(q.no)[:1])
        else:
            at = L.index(q) + 1
        L.insert(at, Part(k, kind, name, part, "+" if group else ""))
        return L, gone
    s = _change(B, fn, f"'{name}' 넣음", (k, name, list(secs)) if make and part else None, ahead)
    return k, s


def drop(B, k):
    if k == toc.ID:
        raise BookError("목차는 지울 수 없습니다. 다른 장의 제목과 쪽을 맞추는 데 씁니다")
    p = B.parts.BY.get(k)
    if not p:
        raise BookError("목록에 없는 장입니다")
    if B.mine(k) == "edit":
        raise BookError("보내지 않은 내용이 있습니다. 먼저 보내거나 버려 주세요")
    B.guard(k)
    if B.parts.chap(k) == 1 and _hwpx(B, k) and _cover(Hwpx(B.path(k)), {}, 1, "x"):
        raise BookError("제2편의 표지가 이 파일 안에 있어 지울 수 없습니다. 이름을 바꾸거나 다른 파일로 바꿔 주세요")

    def fn(L, gone):
        i = L.index(p)
        return L[:i] + L[i + 1:], [*gone, [*p, L[i - 1].id if i else ""]]
    return _change(B, fn, f"'{p.name}' 지움")


def restore(B, k):
    g = next((x for x in B.gone if x[0] == k), None)
    if not g:
        raise BookError("지운 장이 아닙니다")

    def fn(L, gone):
        p, prev = Part(*g[:5]), g[5] if len(g) > 5 else ""
        same = [i for i, x in enumerate(L) if x.kind == p.kind and x.part == p.part]
        at = next((i + 1 for i, x in enumerate(L) if x.id == prev and x.kind == p.kind), None)
        if at is None:
            at = same[0] if same else len(L)
        if p.kind == APP:                                              # 같은 번호를 지금 다른 부록이 쓰면 따로
            a = L[at - 1] if at else None
            near = a and len(_key(p.no)) > 1 and _key(a.no)[:1] == _key(p.no)[:1] and len(_key(a.no)) > 1
            p = p._replace(no="+" if near else "")
            if not near and a and a.kind == APP:
                at = 1 + max(i for i, x in enumerate(L) if x.kind == APP and _key(x.no)[:1] == _key(a.no)[:1])
        L.insert(at, p)
        return L, [x for x in gone if x[0] != k]
    return _change(B, fn, f"'{g[2]}' 되살림")


def rename(B, k, name):
    """목록의 이름.   제2편의 장이면 그 파일의 장 제목 · 머리말과 편 표지 · 목차도"""
    p, name = B.parts.BY.get(k), _clean(name)
    if not p:
        raise BookError("목록에 없는 장입니다")
    n, f = B.parts.chap(k), _hwpx(B, k)
    if p.part == "Ⅰ":
        raise BookError("제1편의 장 이름은 편집 창에서 제목을 고치면 됩니다")
    if not n:
        return _change(B, lambda L, g: ([x._replace(name=name) if x.id == k else x for x in L], g), f"'{name}'(으)로 이름 바꿈")
    first = next((i for i, c in chapters(B.parts.L).items() if c == 1 and _hwpx(B, i)), None)
    T = _hwpx(B, toc.ID)
    todo = [x for x in dict.fromkeys((k if f else None, first, toc.ID if T else None)) if x]
    pat = re.compile(rf"^(\s*제\s*{n}\s*장\s*)(\S[^\t]*?)(?=\s*(?:\t|$))")
    was = None
    with _hold(B, todo):
        if f:
            c = heads([text(p) for p in tops(load(f).doc)]).get(n)
            was = c and flat(c.title)
        B.relist(lambda L, g: ([x._replace(name=f"제2편 {n}장. {name}") if x.id == k else x for x in L], g))
        for j in todo:
            d, did = Hwpx(B.path(j)), 0
            for q in (q for s in d.secs.values() for q in s.iter(f"{HP}p")):
                s = text(q)
                m = pat.match(s)
                if m and (j == k or j == toc.ID and row(s, "Ⅱ") or j == first and was and flat(m[2])[:4] == was[:4]):
                    new = pat.sub(lambda x: x[1] + name, s, count=1)
                    if new != s:
                        retext(q, new)
                        did += 1
            if did:
                d.moved = True
                _save(B, j, d, f"'{name}'(으)로 이름 바꿈")
    return "이름을 바꿨습니다" + (". 파일의 장 제목과 목차도 바꿨습니다" if f or T else "")


# ------------------------------------------------------------------ 한 파일 안의 장 (제1편)
def _chunks(L):
    """{장: (시작, '제 n 장' 줄, 끝)}   시작 = 장 표지의 쪽 나눔"""
    S = [text(p) for p in L]
    C, out = heads(S), {}
    for n, c in C.items():
        i = c.cover[0][0] if c.cover else c.at
        while i and L[i].get("pageBreak") != "1":
            i -= 1
        a = i
        if any(re.match(rf"\s*제\s*{n}\s*장", text(q)) for p in L[a:c.at] for q in p.iter(f"{HP}p")) or c.cover:
            out[n] = [a, c.at, len(L), c]
    ns = sorted(out, key=lambda n: out[n][0])
    for n, m in zip(ns, ns[1:]):
        out[n][2] = out[m][0]
    return out


def _list(L, end, n=None, title="", cut=None):
    """편 표지의 '제 n 장' 목록 (문단 목록 L 의 end 앞)에 n 장을 넣거나 cut 장을 뺌"""
    at = [i for i, p in enumerate(L[:end]) if CH.match(text(p))]
    if len(at) < 2:
        return L
    new = []
    for i, p in enumerate(L):
        k = int(CH.match(text(p))[1]) if i in at else None
        if k and k == cut:
            continue
        new.append(p)
        if k and n and k == n - 1:
            src = copy.deepcopy(p)
            retext(src, re.sub(r"^(\s*제\s*)\d+(\s*장\s*).*", lambda x: f"{x[1]}{n}{x[2]}{title}", text(src)))
            new.append(src)
    return new


def chap_add(L, i, title):
    """문단 i 가 든 장 뒤에 새 장 → (새 문단 목록, 새 장의 제목 문단)"""
    K = _chunks(L)
    if len(K) < 2:
        raise BookError("이 파일은 장이 하나입니다. 장은 보고서 창의 목록에서 [장 넣기]로 넣어 주세요")
    n = max((k for k, x in K.items() if x[0] <= i), default=min(K))
    k = n if not K[n][3].lost else next((k for k, x in K.items() if not x[3].lost), None)
    if k is None:
        raise BookError("본뜰 장이 없습니다")
    a, at, _, c = K[k]
    new = [copy.deepcopy(p) for p in L[a:at + 1]]
    h = next(x[0] for x in c.body if x[1] == 1)
    used = {x[0] for x in c.body}
    plain = next((p for j, p in enumerate(L) if at < j < K[k][2] and j not in used and len(text(p).strip()) > 12 and not re.match(r"\s*[<\[(①-⑳•∙\-]", text(p)) and not any(p.iter(f"{HP}tbl", f"{HP}ctrl"))), L[h])
    m = {str(x): x + 1 for x in K if x > n}
    spot = K[n][2]
    renum(L, {"ch": m})
    cover = [new[x[0] - a] for x in c.cover]
    for p in cover[1:]:
        new.remove(p)
    for p in cover[:1]:
        retext(p, f"{n + 1}.1 개 요")
    for top in new:
        for p in top.iter(f"{HP}p"):
            x = re.match(r"(\s*제\s*)\d+(\s*장\s*)", text(p))
            if x:
                retext(p, f"{x[1]}{n + 1}{x[2]}{title}")
    head = new[-1]
    for src, s in ((L[h], f"{n + 1}.1 개 요"), (plain, "내용을 적어 주세요.")):
        q = copy.deepcopy(src)
        q.set("pageBreak", "0")
        for x in list(q.iter(f"{HP}ctrl")):
            x.getparent().remove(x)
        retext(q, s)
        new.append(q)
    L = L[:spot] + new + L[spot:]
    return _list(L, min(x[0] for x in K.values()), n + 1, title), head


def chap_drop(L, i):
    """문단 i 가 든 장을 지움"""
    K = _chunks(L)
    if len(K) < 2:
        raise BookError("이 파일은 장이 하나입니다. 장은 보고서 창의 목록에서 지워 주세요")
    n = next((k for k, x in K.items() if x[0] <= i < x[2]), None)
    if n is None:
        raise BookError("지울 장의 글을 먼저 눌러 주세요")
    a, _, b, _ = K[n]
    if any(p.find(f".//{HP}secPr") is not None for p in L[a:b]):
        raise BookError("쪽 설정이 든 장이라 지울 수 없습니다")
    top = min(x[0] for x in K.values())
    L = _list(L[:a] + L[b:], top, cut=n)
    renum(L, {"ch": {str(x): x - 1 for x in K if x > n}})
    return L


def merge(a, b):
    """앞의 번호 바꾸기 a 뒤에 b 를 이어 한 번에"""
    out = {}
    for k in set(a) | set(b):
        x, y = a.get(k) or {}, b.get(k) or {}
        d = {i: y.get(str(v), v) for i, v in x.items()} | {i: v for i, v in y.items() if i not in x and i not in {str(v) for v in x.values()}}
        out[k] = {i: v for i, v in d.items() if str(v) != i}
    return out
