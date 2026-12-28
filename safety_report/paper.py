# -*- coding: utf-8 -*-
"""한글(.hwpx) 문단 → 화면(HTML)

Look(files, head).css()        글자 · 문단 모양을 CSS 로 (.c번호 = 글자 모양, .q번호 = 문단 모양)
Look.block(p, 번호)            맨 바깥 문단 하나의 HTML.  고칠 수 있는 글은 <div class="e" data-p="번호/몇 번째 문단">
atoms(p) · build(p, 조각)      문단의 글 ↔ 조각 목록.  조각 = (글자 모양, 글 또는 요소, 종류)      종류: "s" 글 · "t" 글 속의 것(탭 …) · "o" 그림 · 수식 … · "b" 표처럼 따로 놓이는 것 · "h" 안 보이는 것(쪽 번호 설정 …)
길이 1 HWPUNIT = 1/75 px = 0.01 pt
"""
import copy
import html
import re

from lxml import etree

from .hwpx_tpl import HC, HH, HP, _addr, _int

esc = html.escape
SPACE = {"lineBreak": "\n", "nbSpace": "\u00a0", "fwSpace": "\u2007"}
BACK = {v: k for k, v in SPACE.items()}
SHAPES = ("pic", "container", "rect", "line", "ellipse", "arc", "polygon", "curve", "connectLine")
FONTS = {"batang": "'함초롬바탕','HCR Batang','바탕',Batang,'NanumMyeongjo',serif", "gothic": "'Malgun Gothic','맑은 고딕','NanumGothic',sans-serif"}


def name(e):
    return etree.QName(e).localname


def _float(e, k, d=0.0):
    try:
        return float(e.get(k, d))
    except ValueError:
        return d


# ------------------------------------------------------------------ 글 조각
def floats(o):
    """글자처럼 놓이지 않고 따로 놓인 것인가"""
    pos = o.find(f"{HP}pos")
    return pos is not None and pos.get("treatAsChar") != "1"


def atoms(p):
    out = []
    for run in p.findall(f"{HP}run"):
        c = run.get("charPrIDRef", "0")
        for x in run:
            k = name(x)
            if k == "t":
                if x.text:
                    out.append((c, x.text, "s"))
                for y in x:
                    n = name(y)
                    if n in SPACE:
                        out.append((c, SPACE[n], "s"))
                    else:
                        out.append((c, y, "t" if n == "tab" else "h"))
                    if y.tail:
                        out.append((c, y.tail, "s"))
            elif k == "tbl" or k in SHAPES + ("ole", "equation", "textart", "video", "chart"):
                out.append((c, x, "b" if k == "tbl" or floats(x) else "o"))
            else:
                out.append((c, x, "h"))
    return out


IN_T = ("tab", "markpenBegin", "markpenEnd", "titleMark", "insertBegin", "insertEnd", "deleteBegin", "deleteEnd", "hyphen")


def build(p, L):
    """조각들로 문단을 다시 만듦 (줄 배치는 지움)"""
    old = p.findall(f"{HP}run")
    first = old[0].get("charPrIDRef", "0") if old else "0"
    for e in old + p.findall(f"{HP}linesegarray"):
        p.remove(e)
    run = t = None
    at = 0
    for c, x, k in L:
        if run is None or run.get("charPrIDRef") != c:
            run, t = etree.Element(f"{HP}run", charPrIDRef=c), None
            p.insert(at, run)
            at += 1
        in_t = k == "s" or name(x) in IN_T and (x.getparent() is None or name(x.getparent()) == "t" or k == "t")
        if not in_t:
            t = None
            run.append(_free(x))
            continue
        if t is None:
            t = etree.SubElement(run, f"{HP}t")
        if k != "s":
            t.append(_free(x))
            continue
        for s in re.split(r"([\n\u00a0\u2007])", x):
            if s in BACK:
                etree.SubElement(t, HP + BACK[s])
            elif len(t):
                t[-1].tail = (t[-1].tail or "") + s
            else:
                t.text = (t.text or "") + s
    if run is None:
        run = etree.Element(f"{HP}run", charPrIDRef=first)
        etree.SubElement(run, f"{HP}t")
        p.insert(0, run)


def _free(x):
    """제자리에 두고 하나 더 (꼬리 글은 빼고)"""
    y = copy.deepcopy(x)
    y.tail = None
    return y


def text(p, mark=None):
    """문단의 글.  mark(요소) = 그림 · 수식 자리에 넣을 글 (없으면 뺌)"""
    return "".join(x if k == "s" else "\t" if k == "t" else (mark(x) if mark and k == "o" else "") for _, x, k in atoms(p))


# ------------------------------------------------------------------ 모양
class Look:
    def __init__(self, files, head):
        self.files, self.head, self.src = files, head, "/img?f="           # src = 그림 주소의 앞부분
        self.bins = {}                                                 # 그림 번호 → 파일 이름
        hpf = files.get("Contents/content.hpf")
        if hpf:
            for it in etree.fromstring(hpf).iter("{http://www.idpf.org/2007/opf/}item"):
                self.bins[it.get("id")] = it.get("href")
        self.scan()

    def scan(self):
        """header.xml 의 표를 읽음 (모양을 더했으면 다시)"""
        h = self.head
        self.fills = {e.get("id"): e for e in h.iter(f"{HH}borderFill")}
        self.fonts = {f.get("lang"): {x.get("id"): x.get("face") for x in f.findall(f"{HH}font")} for f in h.iter(f"{HH}fontface")}
        self.chars = {e.get("id"): e for e in h.iter(f"{HH}charPr")}
        self.pars = {e.get("id"): e for e in h.iter(f"{HH}paraPr")}
        self.bullets = {e.get("id"): e.get("char") for e in h.iter(f"{HH}bullet")}

    def char(self, e):
        """글자 모양 → {b, i, u, c, z(pt)}"""
        u = e.find(f"{HH}underline")
        return {"b": e.find(f"{HH}bold") is not None, "i": e.find(f"{HH}italic") is not None, "u": u is not None and u.get("type") == "BOTTOM", "c": e.get("textColor", "#000000"), "z": _int(e, "height", 1000) / 100}

    def css(self):
        out = []
        for i, e in self.chars.items():
            o = self.char(e)
            r, s, f = e.find(f"{HH}ratio"), e.find(f"{HH}spacing"), e.find(f"{HH}fontRef")
            face = self.fonts.get("HANGUL", {}).get(f.get("hangul") if f is not None else "", "")
            gap = _int(s, "hangul") / 100 + (_int(r, "hangul", 100) - 100) / 100 * .85
            L = [f"font-size:{o['z']}pt", f"color:{o['c'] if re.fullmatch('#[0-9A-Fa-f]{6}', o['c']) else '#000'}", f"font-weight:{700 if o['b'] else 400}"]
            L.append("font-family:'" + re.sub(r"[^\w가-힣 .-]", "", face) + "'," + FONTS["batang" if re.search("바탕|명조|궁서|신명", face) else "gothic"])
            if gap:
                L.append(f"letter-spacing:{gap:.3f}em")
            if o["i"]:
                L.append("font-style:italic")
            k = e.find(f"{HH}strikeout")
            dec = (["underline"] if o["u"] else []) + (["line-through"] if k is not None and k.get("shape") not in (None, "NONE", "3D") else [])
            if dec:
                L.append("text-decoration:" + " ".join(dec))
            if re.fullmatch("#[0-9A-Fa-f]{6}", e.get("shadeColor", "")):
                L.append("background:" + e.get("shadeColor"))
            for k, v in (("supscript", "super"), ("subscript", "sub")):
                if e.find(HH + k) is not None:
                    L[0] = f"font-size:{o['z'] * .62:.1f}pt"
                    L.append("vertical-align:" + v)
            out.append(f".c{i}{{{';'.join(L)}}}")
        for i, e in self.pars.items():
            o = self.par(e)
            bs = e.find(f"{HH}breakSetting")
            keep = bs is None or bs.get("breakNonLatinWord") == "KEEP_WORD"
            hang = min(0, o["ind"])
            out.append(f".q{i}{{text-align:{ {'CENTER': 'center', 'RIGHT': 'right', 'LEFT': 'left'}.get(o['al'], 'justify')};line-height:{o['lh'] / 100 if o['lt'] == 'PERCENT' else str(o['lh'] / 100) + 'pt'};margin:{o['sb'] / 100}pt {o['ri'] / 100}pt {o['sa'] / 100}pt {(o['li'] - hang) / 100}pt;"
                       f"--h:{(o['lh'] / 100 - 1) / -2 if o['lt'] == 'PERCENT' else 0}em;text-indent:{o['ind'] / 100}pt;word-break:{'keep-all' if keep else 'normal'}}}")
        return "\n".join(out)

    @staticmethod
    def par(e):
        """문단 모양 → {al, lh, lt, li, ri, ind, sb, sa}  (한글 2016 부터의 값이 먼저)"""
        sp, mg, al = e.find(f".//{HH}lineSpacing"), e.find(f".//{HH}margin"), e.find(f"{HH}align")

        def v(k):
            return _int(mg.find(HC + k), "value") if mg is not None else 0
        return {"al": al.get("horizontal", "JUSTIFY") if al is not None else "JUSTIFY", "lh": _int(sp, "value", 160), "lt": sp.get("type", "PERCENT") if sp is not None else "PERCENT",
                "li": v("left"), "ri": v("right"), "ind": v("intent"), "sb": v("prev"), "sa": v("next")}

    def fill(self, i):
        e = self.fills.get(i)
        if e is None:
            return ""
        out = []
        for k in ("left", "right", "top", "bottom"):
            b = e.find(f"{HH}{k}Border")
            if b is not None and b.get("type", "NONE") != "NONE":
                w = float((b.get("width") or "0.1").split()[0]) * 96 / 25.4
                st = {"DASH": "dashed", "DOT": "dotted", "DOUBLE_SLIM": "double", "SLIM_THICK": "double", "THICK_SLIM": "double"}.get(b.get("type"), "solid")
                out.append(f"border-{k}:{max(3 if st == 'double' else 1, round(w))}px {st} {esc(b.get('color', '#000'))}")
        w = e.find(f".//{HC}winBrush")
        if w is not None and re.fullmatch("#[0-9A-Fa-f]{6}", w.get("faceColor", "")):
            out.append("background:" + w.get("faceColor"))
        d = [k for k in ("slash", "backSlash") if e.find(HH + k) is not None and e.find(HH + k).get("type", "NONE") != "NONE"]
        if d:
            out.append("background-image:" + ",".join(f"linear-gradient(to {'top' if k == 'slash' else 'bottom'} right,transparent calc(50% - .5px),#555 50%,transparent calc(50% + .5px))" for k in d))
        return ";".join(out)

    # ---------------------------------------------- 문단 · 표
    def block(self, top, bid, edit=True):
        """맨 바깥 문단 하나"""
        self.no = {p: n for n, p in enumerate(top.iter(f"{HP}p"))}      # 표 안의 문단까지 차례로 매긴 번호
        self.bid, self.edit = bid, edit
        return self.para(top)

    def para(self, p):
        L = atoms(p)
        q, me = p.get("paraPrIDRef", "0"), f"{self.bid}/{self.no.get(p, 0)}"
        c0 = next((c for c, _, k in L if k != "h"), L[0][0] if L else "0")
        before, after, body, n = [], [], [], 0
        for c, x, k in L:
            if k == "b":
                (after if body else before).append(self.obj(x))
            elif k == "s":
                body.append(f'<span class="c{c}" data-c="{c}">{esc(x)}</span>')
            elif k == "t":
                body.append(f'<span class="tab" data-o="{n}" contenteditable="false" data-c="{c}">\t</span>')
                n += 1
            elif k == "o":
                body.append(f'<span class="ob" data-o="{n}" contenteditable="false" data-c="{c}">{self.obj(x)}</span>')
                n += 1
            elif name(x) == "ctrl" and x.find(f"{HP}autoNum") is not None:
                body.append('<span class="pgno"></span>' if x.find(f"{HP}autoNum").get("numType") == "PAGE" else "")
        head = self.pars.get(q)
        bul = ""
        if head is not None and head.find(f"{HH}heading") is not None and head.find(f"{HH}heading").get("type") == "BULLET":
            bul = f' data-bul="{esc(self.bullets.get(head.find(f"{HH}heading").get("idRef"), "") or "")}"'
        s = "".join(body)
        if s.endswith("\n</span>"):
            s += "<br>"
        has_b = before or after
        e = "" if has_b and not s else f'<div class="e q{q} c{c0}" data-p="{me}" data-c="{c0}" data-q="{q}"{bul}{" contenteditable spellcheck=false" if self.edit else ""}>{s}</div>'
        if has_b:
            o = self.par(head) if head is not None else {"al": "LEFT", "sb": 0, "sa": 0}
            al = {"CENTER": "center", "RIGHT": "right"}.get(o["al"], "left")
            return f'<div class="bx" data-w="{me}" style="text-align:{al};margin:{o["sb"] / 100}pt 0 {o["sa"] / 100}pt">{"".join(before)}{e}{"".join(after)}</div>'
        return e

    def obj(self, x):
        k = name(x)
        if k == "tbl":
            return self.table(x)
        sz, z = x.find(f"{HP}sz"), ""
        w, h = _int(sz, "width"), _int(sz, "height")
        if k == "equation":
            return f'<i class="eq" title="수식은 한글에서 고칩니다">{esc(" ".join((x.findtext(f"{HP}script") or "").split()))}</i>'
        if k in SHAPES:
            pics = x.findall(f".//{HC}img")
            pid = f' data-pic="{esc(pics[0].get("binaryItemIDRef", ""))}"' if pics else ""
            z = f'<svg class="sh"{pid} data-z="{x.get("id")}" width="{w / 75:.1f}" height="{h / 75:.1f}" viewBox="0 0 {max(w, 1)} {max(h, 1)}" preserveAspectRatio="none">{self.shape(x)}</svg>'
            z += "".join(self._draw(x, w, h))
        else:
            src = self.bins.get(x.get("binaryItemIDRef"), "")
            z = f'<span class="ole" style="width:{w / 75:.0f}px;height:{h / 75:.0f}px">{"그림 개체" if src else "개체"} (한글에서 고침)</span>'
        return self.place(x, z)

    def _draw(self, x, w, h):
        """도형 안의 글"""
        for d in x.findall(f"{HP}drawText"):
            yield f'<span class="dt" style="width:{w / 75:.0f}px;height:{h / 75:.0f}px">{"".join(self.para(p) for p in d.iterfind(f"{HP}subList/{HP}p"))}</span>'

    @staticmethod
    def place(x, z):
        """따로 놓인 것: 글 앞 · 뒤에 겹치면 그 자리에, 아니면 한 줄을 차지함"""
        pos = x.find(f"{HP}pos")
        if pos is None or pos.get("treatAsChar") == "1":
            return z
        a, dx, dy = pos.get("horzAlign", "LEFT"), _int(pos, "horzOffset"), _int(pos, "vertOffset")
        dx, dy = (v - (1 << 32) if v > 1 << 31 else v for v in (dx, dy))
        if x.get("textWrap") in ("BEHIND_TEXT", "IN_FRONT_OF_TEXT"):
            side = {"RIGHT": f"right:{dx / 75:.0f}px", "CENTER": f"left:50%;transform:translateX(calc(-50% + {dx / 75:.0f}px))"}.get(a, f"left:{dx / 75:.0f}px")
            return f'<span class="fl{" bk" if x.get("textWrap") == "BEHIND_TEXT" else ""}" style="top:{dy / 75:.0f}px;{side}">{z}</span>'
        return f'<div class="bl" style="text-align:{a.lower()};margin:{max(0, dy) / 75:.0f}px 0 0 {max(0, dx) / 75 if a == "LEFT" else 0:.0f}px">{z}</div>'

    def shape(self, x):
        """그림 · 도형 → SVG.  묶은 것은 안의 것을 저마다 제 자리로 옮겨 그림"""
        if name(x) == "container":
            return "".join(self.shape(y) for y in x if name(y) in SHAPES)
        r = x.find(f"{HP}renderingInfo")
        M = [] if r is None else [(name(m), "matrix({})".format(" ".join(m.get(k, "0") for k in ("e1", "e4", "e2", "e5", "e3", "e6")))) for m in r]
        t = " ".join(m for k, m in M if k == "transMatrix")
        two = [m for k, m in M if k != "transMatrix"]
        for a, b in zip(two[::2], two[1::2]):                          # (크기, 돌리기) 짝을 바깥 것부터.  점에는 안쪽 것 · 크기부터 걸림
            t += f" {b} {a}"
        k = name(x)
        L = x.find(f"{HP}lineShape")
        wide = max(20, _int(L, "width")) if L is not None and L.get("style") != "NONE" else 0
        dash = {"DASH": "6 3", "DOT": "1.5 1.5", "DASH_DOT": "6 2 1.5 2", "LONG_DASH": "9 3"}.get(L.get("style") if L is not None else "", "")
        face = x.find(f".//{HC}winBrush")
        face = face.get("faceColor") if face is not None and re.fullmatch("#[0-9A-Fa-f]{6}", face.get("faceColor", "")) else "none"
        line = f'fill="{face}" stroke="{esc(L.get("color", "#000")) if wide else "none"}" stroke-width="{max(1, wide / 75):.1f}" vector-effect="non-scaling-stroke"' + (f' stroke-dasharray="{dash}"' if dash else "")
        w, h = (_int(x.find(f"{HP}orgSz"), a) for a in ("width", "height"))

        def pt(n):
            e = x.find(HC + n)
            return _int(e, "x"), _int(e, "y")
        if k == "pic":
            img, cl, dim, R = x.find(f"{HC}img"), x.find(f"{HP}imgClip"), x.find(f"{HP}imgDim"), x.find(f"{HP}imgRect")
            if R is not None:
                w, h = _int(R.find(f"{HC}pt2"), "x"), _int(R.find(f"{HC}pt2"), "y")
            dw, dh = _int(dim, "dimwidth"), _int(dim, "dimheight")
            a, b, c, d = (_int(cl, s) for s in ("left", "top", "right", "bottom"))
            if not (dw and dh and c > a and d > b):
                a, b, c, d, dw, dh = 0, 0, w, h, w, h
            src = f'<image href="{esc(self.src)}{esc(img.get("binaryItemIDRef", ""))}" width="{dw}" height="{dh}" preserveAspectRatio="none"/>'
            g = f'<svg x="0" y="0" width="{w}" height="{h}" viewBox="{a} {b} {c - a} {d - b}" preserveAspectRatio="none">{src}</svg>'
            if wide:
                g += f'<rect width="{w}" height="{h}" {line.replace(face, "none", 1)}/>'
        elif k in ("polygon", "curve"):
            P = " ".join(f"{e.get('x')},{e.get('y')}" for e in x.findall(f"{HC}pt")) or " ".join(f"{e.get(a)},{e.get(b)}" for e in x.findall(f"{HP}seg") for a, b in (("x1", "y1"), ("x2", "y2")))
            g = f'<polyline points="{P}" {line}/>'
        elif k in ("line", "connectLine"):
            (a, b), (c, d) = pt("startPt"), pt("endPt")
            g = f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" {line}/>'
        elif k == "ellipse":
            g = f'<ellipse cx="{w / 2}" cy="{h / 2}" rx="{w / 2}" ry="{h / 2}" {line}/>'
        elif k == "rect":
            g = f'<rect width="{w}" height="{h}" {line}/>'
        else:
            g = ""
        return f'<g transform="{t.strip()}">{g}</g>' if t.strip() else g

    def table(self, tb):
        n = _int(tb, "colCnt", 1)
        W = widths(tb)
        me = f"{self.bid}/{self.no.get(next(tb.iter(f'{HP}p'), None), 0)}"
        out = [f'<table class="l" data-t="{me}" style="width:{sum(W) / 75:.1f}px"><colgroup>{"".join(f"<col style=width:{w / 75:.1f}px>" for w in W[:n])}</colgroup>']
        for tr in tb.findall(f"{HP}tr"):
            L = [tc for tc in tr.findall(f"{HP}tc")]
            h = min([_int(tc.find(f"{HP}cellSz"), "height") for tc in L if _addr(tc)[2] == 1] or [0])
            out.append(f'<tr style="height:{h / 75:.1f}px">')
            for tc in L:
                _, _, rs, cs = _addr(tc)
                m = tc.find(f"{HP}cellMargin") if tc.get("hasMargin", "1") != "0" or tb.find(f"{HP}inMargin") is None else tb.find(f"{HP}inMargin")
                sub = tc.find(f"{HP}subList")
                va = {"TOP": "top", "BOTTOM": "bottom"}.get(sub.get("vertAlign", "CENTER"), "middle")
                first = self.no.get(sub.find(f"{HP}p"), 0)
                out.append(f'<td data-k="{self.bid}/{first}"{f" rowspan={rs}" if rs > 1 else ""}{f" colspan={cs}" if cs > 1 else ""} style="vertical-align:{va};padding:{" ".join(f"{_int(m, k) / 75:.1f}px" for k in ("top", "right", "bottom", "left"))};{self.fill(tc.get("borderFillIDRef"))}">'
                           + "".join(self.para(p) for p in sub.findall(f"{HP}p")) + "</td>")
            out.append("</tr>")
        return self.place(tb, "".join(out) + "</table>")


def widths(tb):
    """표의 열 너비"""
    n = _int(tb, "colCnt", 1)
    W, wide = [0] * n, []
    for tr in tb.findall(f"{HP}tr"):
        for tc in tr.findall(f"{HP}tc"):
            _, c, _, cs = _addr(tc)
            w = _int(tc.find(f"{HP}cellSz"), "width")
            if c < n and cs == 1:
                W[c] = W[c] or w
            elif c < n:
                wide.append((cs, c, w))
    for cs, c, w in sorted(wide):                                       # 합친 칸으로만 알 수 있는 열
        miss = [i for i in range(c, min(n, c + cs)) if not W[i]]
        rest = w - sum(W[c:c + cs])
        for i in miss:
            W[i] = max(75, rest // len(miss))
    return [w or 75 for w in W]
