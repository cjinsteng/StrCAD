# -*- coding: utf-8 -*-
"""한글(.hwpx) 틀 채우기

doc = Hwpx("틀.hwpx")
doc.put({"시설물": "○○주차장", "유지관리": ["글 1", "글 2"]})   {{시설물}} → 글.  목록이면 그 문단이 개수만큼 늘어남 ({{#}} = 1, 2, 3 …)
doc.fill("<표 7.1>", rows, merge=(0, 1), tail=[])                  제목이 "<표 7.1>" 로 시작하는 표의 줄을 새로 만듦. 쪽이 넘치면 "(계속)" 표로 나눔
doc.save("결과.hwpx")                                              안 채운 {{이름}} 목록을 돌려줌

표의 선 · 글자 모양 · 칸 너비는 틀에 있던 줄을 본떠 만듦.
표나 글을 채우면 줄 배치(linesegarray)를 모두 지움 → 한글이 열 때 다시 계산함. 남겨 두면 글이 겹쳐 보임
길이 단위 HWPUNIT = 1/7200 인치
"""
import contextlib
import copy
import hashlib
import json
import os
import re
import unicodedata
import zipfile
from collections import Counter

from lxml import etree

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"
MARK = re.compile(r"\{\{([^{}]+)\}\}")
XML = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'


class TplError(Exception):
    """틀에 있어야 할 것이 없을 때 (화면에 그대로 보여 줄 글)"""


def _parse(b):
    return etree.fromstring(b, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))


def _int(e, k, d=0):
    return int(e.get(k, d)) if e is not None else d


# ------------------------------------------------------------------ 글
def own_text(p):
    """문단의 글 (안에 든 표 · 머리말의 글은 빼고)"""
    out = []
    for t in p.iterfind(f"{HP}run/{HP}t"):
        out.append(t.text or "")
        for x in t:
            out.append({"lineBreak": "\n", "tab": "\t", "nbSpace": " ", "fwSpace": " "}.get(etree.QName(x).localname, "") + (x.tail or ""))
    return "".join(out)


def set_text(p, s):
    """문단의 글 바꾸기. 글자 모양은 첫 글의 것"""
    ts = p.findall(f"{HP}run/{HP}t")
    if ts:
        t = ts[0]
        for x in ts[1:]:
            x.getparent().remove(x)
        for x in list(t):
            t.remove(x)
    else:
        run = p.find(f"{HP}run")
        if run is None:
            raise TplError("틀의 빈 칸에 글자 모양이 없습니다")
        t = etree.SubElement(run, f"{HP}t")
    t.text = s


def swap_text(p, old, new, last=False):
    """문단 안의 old → new (글자 모양 · 탭은 그대로).  last = 맨 뒤의 것만.  → 바꾼 수"""
    spots = []
    for t in p.iterfind(f"{HP}run/{HP}t"):
        spots += [(t, "text")] + [(x, "tail") for x in t]
    n = 0
    for e, k in reversed(spots):
        s = getattr(e, k) or ""
        if old in s:
            n += 1 if last else s.count(old)
            setattr(e, k, new.join(s.rsplit(old, 1)) if last else s.replace(old, new))
            if last:
                break
    if n and len(old) != len(new):
        for e in p.findall(f"{HP}linesegarray"):
            p.remove(e)
    return n


def cell_text(tc):
    return "\n".join(own_text(p) for p in tc.iterfind(f"{HP}subList/{HP}p"))


def set_cell(tc, s):
    """칸의 글 바꾸기. 줄 바꿈마다 문단 하나"""
    sub = tc.find(f"{HP}subList")
    ps = sub.findall(f"{HP}p")
    first = ps[0]
    for p in ps[1:]:
        sub.remove(p)
    for r in first.findall(f"{HP}run")[1:]:
        first.remove(r)
    for i, line in enumerate(str(s).split("\n")):
        p = first if not i else copy.deepcopy(first)
        if i:
            p.set("id", "0")
            sub.append(p)
        set_text(p, line)


# ------------------------------------------------------------------ 표
def _addr(tc):
    a, s = tc.find(f"{HP}cellAddr"), tc.find(f"{HP}cellSpan")
    return _int(a, "rowAddr"), _int(a, "colAddr"), _int(s, "rowSpan", 1), _int(s, "colSpan", 1)


class Part:
    """한 쪽에 놓인 표 하나 (제목 문단 cap, 표 문단 p, 표 tbl)"""

    def __init__(self, cap, p, tbl, head=1):
        self.cap, self.p, self.tbl = cap, p, tbl
        self.rows = tbl.findall(f"{HP}tr")
        n = head
        while n < len(self.rows) and not any(c == 0 and cs > 1 for _, c, _, cs in map(_addr, self.rows[n])):
            n += 1                                                 # 맨 앞 칸이 옆으로 합쳐진 줄부터는 합계 · 설명 줄
        self.head, self.data, self.foot = self.rows[:head], self.rows[head:n], self.rows[n:]
        self.first = head

    def grid(self):
        """자료 줄의 글 (합친 칸은 모든 줄에 같은 글)"""
        out = [[""] * _int(self.tbl, "colCnt") for _ in self.data]
        for tr in self.data:
            for tc in tr:
                r, c, rs, cs = _addr(tc)
                for i in range(r - self.first, min(r - self.first + rs, len(out))):
                    for j in range(c, c + cs):
                        out[i][j] = cell_text(tc)
        return out


def _high(tr):
    """줄 높이 (세로로 합친 칸은 빼고)"""
    return max([_int(tc.find(f"{HP}cellSz"), "height") for tc in tr if _addr(tc)[2] == 1] or [0])


# ------------------------------------------------------------------ 파일
LINES = ".lines"


def mend(path):
    """줄 배치를 일부에만 남겨 저장하던 때의 파일(한글이 열다가 멈춘 일이 있음, 2026-12-29)이면 고쳐 둠 → 고쳤는가"""
    if not path.lower().endswith(".hwpx"):
        return False
    try:
        H = Hwpx(path)
        if not H.torn():
            return False
        H.bare(path)
    except (TplError, OSError):
        return False
    return True


class Hwpx:
    def __init__(self, path):
        try:
            with zipfile.ZipFile(path) as z:
                self.files = [(i.filename, z.read(i), i.compress_type) for i in z.infolist()]
                self.native = all(i.create_system == 11 for i in z.infolist())      # 한글이 저장한 파일의 표시
        except (zipfile.BadZipFile, OSError) as e:
            raise TplError(f"한글(.hwpx) 파일을 열 수 없습니다: {e}") from e
        self.secs = {n: _parse(b) for n, b, _ in self.files if re.fullmatch(r"Contents/section\d+\.xml", n)}
        head = next((b for n, b, _ in self.files if n == "Contents/header.xml"), None)
        if not self.secs or head is None:
            raise TplError("한글(.hwpx) 파일이 아닙니다. 한글에서 .hwpx 로 저장해 주세요")
        self.moved = False                                         # 채운 뒤라 줄 배치를 지워야 하는가
        h = _parse(head)
        self.chars = {c.get("id"): c for c in h.iter(f"{HH}charPr")}
        self.pars = {c.get("id"): self._par(c) for c in h.iter(f"{HH}paraPr")}

    @staticmethod
    def _par(e):
        """문단 모양 → (줄 간격 %, 문단 위, 아래, 왼쪽 + 오른쪽 여백).  한글 2016 부터의 값(hp:case)이 먼저"""
        sp, mg = e.find(f".//{HH}lineSpacing"), e.find(f".//{HH}margin")

        def v(k):
            return _int(mg.find(f"{HC}{k}"), "value") if mg is not None else 0
        pct = _int(sp, "value", 160) if sp is not None and sp.get("type") == "PERCENT" else 160
        return pct / 100, v("prev"), v("next"), max(0, v("left")) + max(0, v("right"))

    # ---------------------------------------------- 크기 어림 (쪽 나누기에만 씀. 실제 배치는 한글이 함)
    def _font(self, p):
        c = self.chars.get((p.find(f"{HP}run").get("charPrIDRef")) if p.find(f"{HP}run") is not None else None)
        if c is None:
            return 1000, 1, 0
        return _int(c, "height", 1000), _int(c.find(f"{HH}ratio"), "hangul", 100) / 100, _int(c.find(f"{HH}spacing"), "hangul") / 100

    def lines(self, p, width, text=None):
        """문단이 차지하는 줄 수"""
        z, ratio, gap = self._font(p)
        width -= self.pars.get(p.get("paraPrIDRef"), (1.6, 0, 0, 0))[3]
        n = 0
        for s in (own_text(p) if text is None else text).split("\n"):
            x, n = 0, n + 1
            for ch in s:
                w = z * ((1 if unicodedata.east_asian_width(ch) in "WFA" else 0.5) * ratio + gap)
                if x and x + w > width:
                    x, n = 0, n + 1
                x += w
        return n

    def _para_high(self, p, width):
        ls, pre, post, _ = self.pars.get(p.get("paraPrIDRef"), (1.6, 0, 0, 0))
        z = self._font(p)[0]
        return pre, self.lines(p, width) * z * ls, post

    def _body(self, p):
        """그 문단이 있는 구역의 본문 (너비, 높이)"""
        pg = p.getparent().find(f".//{HP}pagePr")
        m = pg.find(f"{HP}margin")
        w, h = _int(pg, "width"), _int(pg, "height")
        if pg.get("landscape") == "NARROWLY":
            w, h = h, w
        return w - _int(m, "left") - _int(m, "right"), h - sum(_int(m, k) for k in ("top", "bottom", "header", "footer"))

    def _top(self, p):
        """쪽 맨 위에서 그 문단까지의 높이. 앞쪽의 쪽 나눔 문단부터 더함"""
        sec, w = p.getparent(), self._body(p)[0]
        L = sec.findall(f"{HP}p")
        i = j = L.index(p)
        while j and L[j].get("pageBreak") != "1":
            j -= 1
        y = 0
        for q in L[j:i]:
            obj = [_int(t.find(f"{HP}sz"), "height") for t in q.iterfind(f"{HP}run/{HP}tbl")]
            pre, mid, post = self._para_high(q, w)
            y += pre + max(mid, *obj) + post if obj else pre + mid + post
        return y + self._para_high(p, w)[0]

    def _need(self, tc, width):
        """칸에 필요한 높이"""
        m = tc.find(f"{HP}cellMargin")
        w = width - _int(m, "left") - _int(m, "right")
        ps = tc.findall(f"{HP}subList/{HP}p")
        z, ls = self._font(ps[0])[0], self.pars.get(ps[0].get("paraPrIDRef"), (1.6,))[0]
        n = sum(self.lines(p, w) for p in ps)
        return round(z * (1 + (n - 1) * ls)) + _int(m, "top") + _int(m, "bottom")

    # ---------------------------------------------- {{이름}}
    def marks(self):
        return sorted({m for s in self.secs.values() for p in s.iter(f"{HP}p") for m in MARK.findall(own_text(p))})

    def put(self, values):
        """{{이름}} 자리에 글 넣기 (본문 · 표 · 머리말 모두)"""
        self.moved = True
        for sec in self.secs.values():
            for p in list(sec.iter(f"{HP}p")):
                s = own_text(p)
                keys = MARK.findall(s)
                many = next((k for k in keys if isinstance(values.get(k), (list, tuple))), None)
                if many:
                    at = p
                    for i, v in enumerate(values[many]):
                        q = copy.deepcopy(p)
                        if i:
                            q.set("pageBreak", "0")
                        set_text(q, self._swap(s, {**values, many: v, "#": i + 1}))
                        at.addnext(q)
                        at = q
                    p.getparent().remove(p)
                elif any(k in values for k in keys):
                    set_text(p, self._swap(s, values))

    @staticmethod
    def _swap(s, values):
        return MARK.sub(lambda m: str(values[m[1]]) if m[1] in values else m[0], s)

    # ---------------------------------------------- 표 채우기
    def parts(self, cap):
        """제목이 cap 으로 시작하는 표들 (여러 쪽이면 여러 개)"""
        out = []
        for sec in self.secs.values():
            L = sec.findall(f"{HP}p")
            for a, b in zip(L, L[1:]):
                tbl = b.find(f"{HP}run/{HP}tbl")
                if tbl is not None and own_text(a).strip().startswith(cap):
                    out.append(Part(a, b, tbl))
        if not out:
            raise TplError(f"틀에서 {cap} 표를 찾지 못했습니다")
        return out

    def rows(self, cap):
        return [r for x in self.parts(cap) for r in x.grid()]

    def fill(self, cap, rows, merge=(), tail=()):
        """rows = [[칸 글, …]], merge = 위아래로 같은 글이면 합칠 열(왼쪽부터), tail = 마지막 쪽 합계 줄의 글 [[칸 글, …]] (None = 틀의 글 그대로)"""
        P = self.parts(cap)
        self.moved = True
        cols = _int(P[0].tbl, "colCnt")
        if not rows:
            raise TplError(f"{cap} 표에 넣을 줄이 없습니다")
        if any(len(r) != cols for r in rows):
            raise TplError(f"{cap} 표는 {cols}칸인데 자료의 칸 수가 다릅니다")
        if any(_int(x.tbl, "colCnt") != cols for x in P):
            raise TplError(f"{cap} 의 (계속) 표끼리 칸 수가 다릅니다")
        if not all(x.data for x in P) or len(P[-1].foot) < len(tail):
            raise TplError(f"{cap} 표의 틀에 자료 줄이나 합계 줄이 없습니다")
        proto = _Proto(P, merge)
        cells = [[proto.make(c, r[c], False) for c in range(cols)] for r in rows]
        need = [max(self._need(cells[i][c], proto.wide[c]) for c in range(cols) if c not in merge) for i in range(len(rows))]
        base = min(_high(tr) for x in P for tr in x.data)
        need = [max(base, h) for h in need]
        last_foot = P[-1].foot
        mid_foot = P[0].foot if len(P) > 1 else P[0].foot[len(tail):]
        tops = [self._top(x.p) for x in P]
        margin = self._body(P[0].p)[1] - sum(_int(P[0].tbl.find(f"{HP}outMargin"), k) for k in ("top", "bottom"))

        def room(k, foot):
            """k 번째 쪽에서 자료 줄이 쓸 수 있는 높이 (더 만드는 표는 마지막 표와 같음)"""
            k = min(k, len(tops) - 1)
            return margin - tops[k] - sum(map(_high, P[k].head)) - sum(map(_high, foot))
        pages, i = [], 0
        while i < len(rows):
            k = len(pages)
            n = self._fit(rows, need, i, room(k, mid_foot), room(k, last_foot), merge, proto)
            pages.append((i, i + n))
            i += n
        while len(P) < len(pages):                                  # 쪽이 모자라면 마지막 (계속) 표를 더 만듦
            P.append(self._more(P[-1]))
        for x in P[len(pages):]:
            x.cap.getparent().remove(x.cap)
            x.p.getparent().remove(x.p)
        for k, (a, b) in enumerate(pages):
            x, end = P[k], b == len(rows)
            foot = copy.deepcopy(last_foot if end else mid_foot)
            for tr, texts in zip(foot, tail if end else ()):
                for tc, s in zip(tr, texts):
                    if s is not None:
                        set_cell(tc, s)
            H = self._highs(rows, need, a, b, merge, proto)
            tall = [max(h, x.usual) for h in need[a:b]]            # 틀에서 넉넉하던 줄 높이. 들어갈 때만
            tall = self._spread(rows, tall, a, b, merge, proto)
            if sum(tall) <= room(k, last_foot if end else mid_foot):
                H = tall
            self._write(x, rows[a:b], H, foot, merge, proto)
        return len(pages)

    def _highs(self, rows, need, a, b, merge, proto):
        return self._spread(rows, list(need[a:b]), a, b, merge, proto)

    def _spread(self, rows, H, a, b, merge, proto):
        """합친 칸의 글이 더 길면 그 줄들을 고르게 늘림"""
        for c in merge:
            for i, n in groups(rows[a:b], merge, c):
                lack = self._need(proto.make(c, rows[a + i][c], False), proto.wide[c]) - sum(H[i:i + n])
                if lack > 0:
                    for j in range(i, i + n):
                        H[j] += -(-lack // n)
        return H

    def _fit(self, rows, need, i, mid, last, merge, proto):
        """i 번째 줄부터 이 쪽에 넣을 줄 수"""
        left, n = len(rows) - i, 0

        def high(n):
            return sum(self._highs(rows, need, i, i + n, merge, proto))
        if high(left) <= last:
            return left
        while n + 1 < left and high(n + 1) <= mid:                 # 합계 줄은 자료와 같이 있어야 하므로 한 줄은 남김
            n += 1
        if n < 1:
            return 1
        if merge:                                                  # 묶음이 쪽 끝에 한 줄만 걸치지 않게
            g = list(groups(rows[i:], merge, merge[-1]))
            a, m = next((a, m) for a, m in g if a < n <= a + m)
            here, rest = n - a, a + m - n
            if rest and here == 1 and a:
                n -= 1
            elif rest == 1 and here > 2:
                n -= 1
        return n

    def _more(self, x):
        cap, p = copy.deepcopy(x.cap), copy.deepcopy(x.p)
        x.p.addnext(cap)
        cap.addnext(p)
        cap.set("pageBreak", "1")
        if "(계속)" not in own_text(cap):
            set_text(cap, own_text(cap) + "(계속)")
        tbl = p.find(f"{HP}run/{HP}tbl")
        ids = [_int(e, "id") for s in self.secs.values() for e in s.iter(f"{HP}tbl", f"{HP}pic", f"{HP}rect")]
        tbl.set("id", str(max(ids) + 1))
        y = Part(cap, p, tbl)
        y.usual = x.usual
        return y

    @staticmethod
    def _write(x, rows, H, foot, merge, proto):
        for tr in x.data + x.foot:
            x.tbl.remove(tr)
        at, r = x.head[-1], x.first
        G = {c: dict(groups(rows, merge, c)) for c in merge}

        def add(tr):
            nonlocal at
            at.addnext(tr)
            at = tr
        for i, row in enumerate(rows):
            tr = etree.Element(f"{HP}tr")
            for c, s in enumerate(row):
                n = G[c].get(i, 0) if c in merge else 1
                if n:
                    tc = proto.make(c, s, not i)
                    tc.find(f"{HP}cellSpan").set("rowSpan", str(n))
                    tc.find(f"{HP}cellSpan").set("colSpan", "1")
                    tc.find(f"{HP}cellAddr").set("rowAddr", str(r + i))
                    tc.find(f"{HP}cellSz").set("height", str(sum(H[i:i + n])))
                    tr.append(tc)
            add(tr)
        for i, tr in enumerate(foot):
            for tc in tr:
                tc.find(f"{HP}cellAddr").set("rowAddr", str(r + len(rows) + i))
            add(tr)
        x.tbl.set("rowCnt", str(len(x.tbl.findall(f"{HP}tr"))))
        x.tbl.find(f"{HP}sz").set("height", str(sum(H) + sum(map(_high, x.head)) + sum(map(_high, foot))))

    # ---------------------------------------------- 저장
    def torn(self):
        """이 프로그램이 저장했고 줄 배치가 일부에만 있는 파일인가.  한글이 저장한 것은 일부가 비어 있어도 그대로 둠"""
        if self.native:
            return False
        for s in self.secs.values():
            L = [p.find(f"{HP}linesegarray") is not None for p in s.findall(f"{HP}p")]
            if False in L and True in L[L.index(False):]:
                return True
        return False

    def bare(self, path):
        """줄 배치를 모두 빼고 저장 (한글이 열 때 스스로 다시 놓음).  뺀 것은 옆 파일(path + LINES)에 적어 두고, 이 프로그램이 다시 열 때 recall() 로 씀"""
        gone = {n: [b"".join(etree.tostring(x, with_tail=False) for x in p.findall(f"{HP}linesegarray")).decode() for p in s.iter(f"{HP}p")] for n, s in self.secs.items()}
        self.moved, tmp = True, path + ".tmp"
        try:
            self.save(tmp)
            with open(tmp, "rb") as f:
                key = hashlib.sha256(f.read()).hexdigest()
            os.replace(tmp, path)
        except OSError:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise
        with contextlib.suppress(OSError), open(path + LINES, "w", encoding="utf-8") as f:      # 못 적어도 다시 계산하면 됨
            json.dump({"sum": key, "lines": gone}, f)

    def recall(self, path):
        """bare() 가 적어 둔 줄 배치를 제자리에.  그 뒤에 파일이 바뀌었으면 쓰지 않음"""
        try:
            with open(path + LINES, encoding="utf-8") as f:
                v = json.load(f)
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != v["sum"]:
                    return
            for n, s in self.secs.items():
                L = list(s.iter(f"{HP}p"))
                if len(L) == len(v["lines"][n]):
                    for p, x in zip(L, v["lines"][n]):
                        if x and p.find(f"{HP}linesegarray") is None:
                            p.append(_parse(x.encode()))
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def save(self, path):
        if self.moved:
            for sec in self.secs.values():
                for e in list(sec.iter(f"{HP}linesegarray")):
                    e.getparent().remove(e)
        text = "\r\n".join(filter(None, (own_text(p) for s in self.secs.values() for p in s.iter(f"{HP}p"))))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b, how in self.files:                           # 차례와 압축은 원본대로 (mimetype 이 맨 앞, 압축 없음)
                if n in self.secs:
                    b = XML + etree.tostring(self.secs[n], encoding="UTF-8", xml_declaration=False)
                elif n == "Preview/PrvText.txt":
                    b = text[:1000].encode("utf-16-le")
                z.writestr(n, b, how)
        return self.marks()


def groups(rows, merge, c):
    """합칠 열 c 의 묶음 (시작 줄, 줄 수). 왼쪽의 합칠 열이 바뀌어도 끊김"""
    cols = merge[:merge.index(c) + 1]
    a = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or any(rows[i][k] != rows[a][k] for k in cols):
            yield a, i - a
            a = i


class _Proto:
    """열마다 본뜰 칸. 틀에서 가장 많이 쓰인 모양. 합친 열의 첫 줄은 위 선이 굵으므로 따로"""

    def __init__(self, P, merge):
        cols = _int(P[0].tbl, "colCnt")
        self.wide, self.top, self.usually = [0] * cols, {}, {}
        for x in P:
            x.usual = Counter(map(_high, x.data)).most_common(1)[0][0]
        for c in range(cols):
            L = [(r == x.first, tc) for x in P for tr in x.data for tc in tr for r, cc, _, cs in [_addr(tc)] if cc == c and cs == 1]
            if not L:
                raise TplError("표의 틀에 비어 있는 열이 있습니다")
            tops = [tc for t, tc in L if t]
            rest = [tc for t, tc in L if not t] or tops
            n = Counter(map(self._look, rest)).most_common(1)[0][0]
            self.usually[c] = next(tc for tc in rest if self._look(tc) == n)
            self.top[c] = tops[0] if c in merge and tops else self.usually[c]
            self.wide[c] = _int(self.usually[c].find(f"{HP}cellSz"), "width")

    @staticmethod
    def _look(tc):
        p = tc.find(f"{HP}subList/{HP}p")
        r = p.find(f"{HP}run")
        return tc.get("borderFillIDRef"), p.get("paraPrIDRef"), r.get("charPrIDRef") if r is not None else ""

    def make(self, c, s, first):
        tc = copy.deepcopy((self.top if first else self.usually)[c])
        set_cell(tc, s)
        return tc
