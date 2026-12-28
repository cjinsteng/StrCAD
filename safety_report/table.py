# -*- coding: utf-8 -*-
"""한글 표의 줄 · 칸 넣기, 빼기, 합치기, 나누기.  모두 <hp:tbl> 요소를 그 자리에서 바꿈

표의 칸은 (줄, 열, 세로 칸 수, 가로 칸 수) 를 적어 둠 = hwpx_tpl._addr
"""
import copy

from lxml import etree

from .hwpx_tpl import HP, _addr, _int
from .paper import build, text, widths


class TableError(Exception):
    """화면에 그대로 보여 줄 글"""


def cells(tb):
    return [tc for tr in tb.findall(f"{HP}tr") for tc in tr.findall(f"{HP}tc")]


def loosen(x):
    """x 와 x 가 든 문단들의 줄 배치를 지움 → 다시 놓음"""
    while x is not None:
        if x.tag == f"{HP}p":
            for e in x.findall(f"{HP}linesegarray"):
                x.remove(e)
        x = x.getparent()


def put(tc, **kw):
    """r · c · rs · cs · w · h 바꾸기.  너비가 달라지면 안의 글도 다시 놓음"""
    if kw.get("w", 0) and int(kw["w"]) != _int(tc.find(f"{HP}cellSz"), "width"):
        for e in tc.findall(f"{HP}subList/{HP}p/{HP}linesegarray"):
            e.getparent().remove(e)
    for k, (e, a) in {"r": ("cellAddr", "rowAddr"), "c": ("cellAddr", "colAddr"), "rs": ("cellSpan", "rowSpan"), "cs": ("cellSpan", "colSpan"), "w": ("cellSz", "width"), "h": ("cellSz", "height")}.items():
        if k in kw:
            tc.find(HP + e).set(a, str(int(kw[k])))


def heights(tb, need=None):
    """줄 높이.  need(칸) = 그 칸의 글에 필요한 높이 (모르면 0)"""
    n = len(tb.findall(f"{HP}tr"))
    H, many = [0] * n, []
    for tc in cells(tb):
        r, _, rs, _ = _addr(tc)
        h = max(_int(tc.find(f"{HP}cellSz"), "height"), need(tc) if need else 0)
        if rs == 1 and r < n:
            H[r] = max(H[r], h)
        else:
            many.append((rs, r, h))
    for rs, r, h in sorted(many):
        lack = h - sum(H[r:r + rs])
        if lack > 0:
            empty = [i for i in range(r, min(n, r + rs)) if not H[i]] or [min(n, r + rs) - 1]
            for i in empty:
                H[i] += lack // len(empty)
    return H


def resize(tb, W=None, H=None):
    """열 너비 · 줄 높이를 모든 칸과 표에 적음"""
    for tc in cells(tb):
        r, c, rs, cs = _addr(tc)
        if W:
            put(tc, w=sum(W[c:c + cs]))
        if H:
            put(tc, h=sum(H[r:r + rs]))
    sz = tb.find(f"{HP}sz")
    if W:
        sz.set("width", str(int(sum(W))))
    if H:
        sz.set("height", str(int(sum(H))))


def blank(tc):
    """모양만 같은 빈 칸"""
    x = copy.deepcopy(tc)
    sub = x.find(f"{HP}subList")
    ps = sub.findall(f"{HP}p")
    for p in ps[1:]:
        sub.remove(p)
    build(ps[0], [])
    ps[0].set("id", "0")
    return x


def _add(tb, r, tc):
    """r 번째 줄의 제자리(열 차례)에 칸을 넣음"""
    tr = tb.findall(f"{HP}tr")[r]
    c = _addr(tc)[1]
    after = [x for x in tr.findall(f"{HP}tc") if _addr(x)[1] < c]
    if after:
        after[-1].addnext(tc)
    else:
        tr.insert(0, tc)


def _count(tb, W=None):
    tb.set("rowCnt", str(len(tb.findall(f"{HP}tr"))))
    if W:
        tb.set("colCnt", str(len(W)))


def row_add(tb, r, at, texts=()):
    """r 번째 줄을 본떠 at 자리에 새 줄.  texts = 새 칸의 글"""
    H = heights(tb)
    L = [(tc, *_addr(tc)) for tc in cells(tb)]
    tr = etree.Element(f"{HP}tr")
    tb.findall(f"{HP}tr")[at - 1].addnext(tr) if at else tb.find(f"{HP}tr").addprevious(tr)
    new = []
    for tc, r0, c0, rs, cs in L:
        if r0 <= r < r0 + rs:
            if r0 < at < r0 + rs:
                put(tc, rs=rs + 1)
            else:
                x = blank(tc)
                put(x, r=at, rs=1)
                new.append((c0, x))
        if r0 >= at:
            put(tc, r=r0 + 1)
    for _, x in sorted(new, key=lambda v: v[0]):
        tr.append(x)
    H.insert(at, H[r])
    _count(tb)
    resize(tb, H=H)
    new = [x for _, x in sorted(new, key=lambda v: v[0])]
    for x, s in zip(new, texts):
        p = x.find(f"{HP}subList/{HP}p")
        build(p, [(p.find(f"{HP}run").get("charPrIDRef"), s, "s")])
    return new


def row_del(tb, r):
    H = heights(tb)
    if len(H) < 2:
        raise TableError("한 줄뿐인 표입니다. 표를 지워 주세요.")
    L = [(tc, *_addr(tc)) for tc in cells(tb)]
    tr = tb.findall(f"{HP}tr")[r]
    move = []
    for tc, r0, _, rs, _ in L:
        if r0 <= r < r0 + rs and rs > 1:
            put(tc, rs=rs - 1)
            if r0 == r:
                move.append(tc)
        elif r0 > r:
            put(tc, r=r0 - 1)
    for tc in move:
        tr.remove(tc)
    tb.remove(tr)
    for tc in move:
        _add(tb, r, tc)
    del H[r]
    _count(tb)
    resize(tb, H=H)


def col_add(tb, c, at, texts=()):
    """c 번째 열을 본떠 at 자리에 새 열 (c 열의 너비를 반씩)"""
    W = widths(tb)
    if W[c] < 900:
        raise TableError("칸이 너무 좁아 더 넣을 수 없습니다.")
    new = []
    for tc, r0, c0, rs, cs in [(tc, *_addr(tc)) for tc in cells(tb)]:
        if c0 <= c < c0 + cs:
            if c0 < at < c0 + cs:
                put(tc, cs=cs + 1)
            else:
                x = blank(tc)
                put(x, c=at, cs=1)
                new.append((r0, x))
        if c0 >= at:
            put(tc, c=c0 + 1)
    for r0, x in new:
        _add(tb, r0, x)
    w = W[c] // 2
    W[c] -= w
    W.insert(at, w)
    _count(tb, W)
    resize(tb, W=W)
    new = [x for _, x in sorted(new, key=lambda v: v[0])]
    for x, s in zip(new, texts):
        p = x.find(f"{HP}subList/{HP}p")
        build(p, [(p.find(f"{HP}run").get("charPrIDRef"), s, "s")])
    return new


def col_del(tb, c):
    W = widths(tb)
    if len(W) < 2:
        raise TableError("한 칸뿐인 표입니다. 표를 지워 주세요.")
    all_ = sum(W)
    for tc in cells(tb):
        _, c0, _, cs = _addr(tc)
        if c0 <= c < c0 + cs:
            if cs > 1:
                put(tc, cs=cs - 1)
            else:
                tc.getparent().remove(tc)
        elif c0 > c:
            put(tc, c=c0 - 1)
    if any(not tr.findall(f"{HP}tc") for tr in tb.findall(f"{HP}tr")):
        raise TableError("이 칸을 빼면 빈 줄이 생깁니다. 줄을 먼저 정리해 주세요.")
    del W[c]
    W = [w * all_ // sum(W) for w in W]
    _count(tb, W)
    resize(tb, W=W)


def merge(tb, a, b):
    """두 칸을 모서리로 하는 네모 안의 칸을 하나로 (합친 칸이 걸치면 넓힘) → 남은 칸"""
    L = [(tc, *_addr(tc)) for tc in cells(tb)]
    box = [x for x in L if x[0] in (a, b)]
    while True:
        y, x = min(v[1] for v in box), min(v[2] for v in box)
        Y, X = max(v[1] + v[3] for v in box), max(v[2] + v[4] for v in box)
        more = [v for v in L if v[1] < Y and v[1] + v[3] > y and v[2] < X and v[2] + v[4] > x]
        if len(more) == len(box):
            break
        box = more
    if len(box) < 2:
        raise TableError("합칠 칸을 둘 이상 골라 주세요.")
    W, H = widths(tb), heights(tb)
    keep = next(v[0] for v in box if v[1] == y and v[2] == x)
    sub = keep.find(f"{HP}subList")
    for v in box:
        if v[0] is not keep:
            ps = [p for p in v[0].findall(f"{HP}subList/{HP}p") if text(p).strip() or p.find(f".//{HP}pic") is not None or p.find(f".//{HP}tbl") is not None]
            v[0].getparent().remove(v[0])
            if ps and not any(text(p).strip() for p in sub) and len(sub) == 1 and sub.find(f".//{HP}pic") is None:
                sub.remove(sub[0])                                     # 남는 칸이 비어 있으면 그 자리에
            for p in ps:
                sub.append(p)
    put(keep, rs=Y - y, cs=X - x)
    resize(tb, W, H)
    return keep


def split(tb, tc, rows=1, cols=1):
    """합친 칸은 처음 칸들로, 보통 칸은 줄 · 칸 수만큼 나눔"""
    r, c, rs, cs = _addr(tc)
    W, H = widths(tb), heights(tb)
    if rs > 1 or cs > 1:
        put(tc, rs=1, cs=1)
        for i in range(r, r + rs):
            for j in range(c, c + cs):
                if (i, j) != (r, c):
                    x = blank(tc)
                    put(x, r=i, c=j)
                    _add(tb, i, x)
        return resize(tb, W, H)
    if not 1 <= rows <= 10 or not 1 <= cols <= 6 or rows * cols < 2:
        raise TableError("줄은 10, 칸은 6까지 나눌 수 있습니다.")
    if W[c] // cols < 450:
        raise TableError("칸이 너무 좁아 나눌 수 없습니다.")
    for n in range(cols - 1):                                          # 이 줄의 칸만 나뉘고, 다른 줄의 칸은 두 열에 걸침
        for x in cells(tb):
            r0, c0, _, cs0 = _addr(x)
            if x is not tc and c0 <= c < c0 + cs0:
                put(x, cs=cs0 + 1)
            elif c0 > c:
                put(x, c=c0 + 1)
        new = blank(tc)
        put(new, c=c + 1)
        tc.addnext(new)
    W[c:c + 1] = [W[c] // cols] * (cols - 1) + [W[c] - W[c] // cols * (cols - 1)]
    row = [x for x in cells(tb) if _addr(x)[0] == r and c <= _addr(x)[1] < c + cols] if rows > 1 else []
    for n in range(rows - 1):
        for x in cells(tb):
            r0, c0, rs0, _ = _addr(x)
            if x not in row and r0 <= r < r0 + rs0:
                put(x, rs=rs0 + 1)
            elif r0 > r:
                put(x, r=r0 + 1)
        tr = etree.Element(f"{HP}tr")
        tb.findall(f"{HP}tr")[r].addnext(tr)
        for x in row:
            y = blank(x)
            put(y, r=r + 1)
            tr.append(y)
    H[r:r + 1] = [max(H[r] // rows, 600)] * rows
    _count(tb, W)
    resize(tb, W, H)
    return None


def wider(tb, tc, d):
    """칸의 오른쪽 선을 d(HWPUNIT) 만큼 옮김 (맨 오른쪽 칸이면 왼쪽 선)"""
    W = widths(tb)
    _, c, _, cs = _addr(tc)
    i = c + cs - 1
    j = i + 1 if i + 1 < len(W) else c - 1
    if j < 0:
        raise TableError("한 칸뿐인 줄입니다.")
    if min(W[i] + d, W[j] - d) < 600:
        raise TableError("더 줄일 수 없습니다.")
    W[i] += d
    W[j] -= d
    resize(tb, W=W)
