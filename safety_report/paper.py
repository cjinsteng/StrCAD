# -*- coding: utf-8 -*-
"""한글(.hwpx) 문단 → 화면(HTML).  줄마다 어디에 놓일지는 layout.py 가 정하고 여기서는 그 자리에 그림

Look(files, head).css()        글자 · 문단 모양을 CSS 로 (.c번호 = 글자 모양, .q번호 = 문단 모양 - 치고 있는 동안(.loose)에만 씀)
Look.block(p, 번호, 너비, 자리)  맨 바깥 문단 하나의 HTML.  고칠 수 있는 글은 <div class="e" data-p="번호/몇 번째 문단">, 그 안의 한 줄은 <span class="ln">
atoms(p) · build(p, 조각)      문단의 글 ↔ 조각 목록.  조각 = (글자 모양, 글 또는 요소, 종류)      종류: "s" 글 · "t" 글 속의 것(탭 …) · "o" 그림 · 수식 … · "b" 표처럼 따로 놓이는 것 · "h" 안 보이는 것(쪽 번호 설정 …)
길이 1 HWPUNIT = 1/75 px = 0.01 pt
"""
import copy
import html
import re
from urllib.parse import quote

from lxml import etree

from .eqn import mathml
from .hwpx_tpl import HC, HH, HP, _addr, _int
from .layout import FILES, SHAPES, SPACE, Layout, atoms, floats, font_file, installed, name

esc = html.escape
BACK = {v: k for k, v in SPACE.items()}
FONTS = {"batang": "'함초롬바탕','HCR Batang','바탕',Batang,'NanumMyeongjo',serif", "gothic": "'Malgun Gothic','맑은 고딕','NanumGothic',sans-serif"}


# ------------------------------------------------------------------ 글 조각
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
        self.lay = None
        self.scan()

    def scan(self):
        """header.xml 의 표를 읽음 (모양을 더했으면 다시)"""
        h = self.head
        self.fills = {e.get("id"): e for e in h.iter(f"{HH}borderFill")}
        self.fonts = {f.get("lang"): {x.get("id"): x.get("face") for x in f.findall(f"{HH}font")} for f in h.iter(f"{HH}fontface")}
        self.chars = {e.get("id"): e for e in h.iter(f"{HH}charPr")}
        self.pars = {e.get("id"): e for e in h.iter(f"{HH}paraPr")}
        self.bullets = {e.get("id"): e.get("char") for e in h.iter(f"{HH}bullet")}
        if self.lay is None:
            self.lay = Layout(self.chars, self.pars, self.fonts, {e.get("id"): e for e in h.iter(f"{HH}tabPr")})
        self.lay.chars, self.lay.pars = self.chars, self.pars

    def char(self, e):
        """글자 모양 → {b, i, u, c, z(pt)}"""
        u = e.find(f"{HH}underline")
        return {"b": e.find(f"{HH}bold") is not None, "i": e.find(f"{HH}italic") is not None, "u": u is not None and u.get("type") == "BOTTOM", "c": e.get("textColor", "#000000"), "z": _int(e, "height", 1000) / 100}

    def css(self):
        out = []
        for face in {x for d in self.fonts.values() for x in d.values()}:
            if font_file(face) and not installed(face):                # 한글만 쓰는 글꼴은 이 창에도 보내 줌
                out.append(f"@font-face{{font-family:'{_face(face)}';src:url('{esc(self.src.replace('/img?', '/font?'))}{quote(face)}')}}")
        for i, e in self.chars.items():
            o, S = self.char(e), self.lay.shape(i)
            r, s, f = e.find(f"{HH}ratio"), e.find(f"{HH}spacing"), e.find(f"{HH}fontRef")
            face = self.fonts.get("HANGUL", {}).get(f.get("hangul") if f is not None else "", "")
            gap = _int(r, "hangul", 100) / 100 * (1 + _int(s, "hangul") / 100) - 1
            L = [f"font-size:{S.z * S.small / 100:g}pt", f"color:{o['c'] if re.fullmatch('#[0-9A-Fa-f]{6}', o['c']) else '#000'}", f"font-weight:{700 if o['b'] else 400}"]
            L.append(f"font-family:'{_face(face)}'," + FONTS["batang" if re.search("바탕|명조|궁서|신명", face) else "gothic"])
            L.append(f"letter-spacing:calc({gap:.3f}em + var(--ls,0px));word-spacing:calc({S.adv(' ') / (S.z * S.small) - S.natural() - gap:.3f}em + var(--ws,0px))")
            if o["i"]:
                L.append("font-style:italic")
            k = e.find(f"{HH}strikeout")
            dec = (["underline"] if o["u"] else []) + (["line-through"] if k is not None and k.get("shape") not in (None, "NONE", "3D") else [])
            if dec:
                L.append("text-decoration:" + " ".join(dec))
            if re.fullmatch("#[0-9A-Fa-f]{6}", e.get("shadeColor", "")):
                L.append("background:" + e.get("shadeColor"))
            for k, v in (("supscript", ".35em"), ("subscript", "-.2em")):
                if e.find(HH + k) is not None:
                    L.append("vertical-align:" + v)
            out.append(f".c{i}{{{';'.join(L)}}}")
        for i in self.pars:
            o = self.lay.par(i)
            hang, lh = max(0, -o["ind"]), o["lh"] / 100 if o["lt"] == "PERCENT" else 1.6
            out.append(f".loose.q{i}{{text-align:{ {'CENTER': 'center', 'RIGHT': 'right', 'LEFT': 'left'}.get(o['al'], 'justify')};line-height:{lh};padding:0 {o['ri'] / 75:.2f}px 0 {(o['li'] + hang) / 75:.2f}px;"
                       f"text-indent:{o['ind'] / 75:.2f}px;top:{(1 - lh) / 2:.2f}em;word-break:{'keep-all' if o['word'] else 'normal'}}}")
        return "\n".join(out)

    def nofont(self, used):
        """이 PC 에 없는 글꼴 (비슷한 글꼴로 보임).  used = 쓰인 글자 모양들"""
        L = {self.fonts.get("HANGUL", {}).get(e.find(f"{HH}fontRef").get("hangul")) for i, e in self.chars.items() if i in used and e.find(f"{HH}fontRef") is not None}
        return sorted(x for x in L if x and x in FILES and not font_file(x))

    @staticmethod
    def par(e):
        """문단 모양 → {al, lh, lt, li, ri, ind, sb, sa}  (한글 2016 부터의 값이 먼저)"""
        sp, mg, al = e.find(f".//{HH}lineSpacing"), e.find(f".//{HH}margin"), e.find(f"{HH}align")

        def v(k):
            return _int(mg.find(HC + k), "value") if mg is not None else 0
        return {"al": al.get("horizontal", "JUSTIFY") if al is not None else "JUSTIFY", "lh": _int(sp, "value", 160), "lt": sp.get("type", "PERCENT") if sp is not None else "PERCENT",
                "li": v("left"), "ri": v("right"), "ind": v("intent"), "sb": v("prev"), "sa": v("next")}

    def back(self, i):
        """칸의 바탕"""
        e = self.fills.get(i)
        w = e.find(f".//{HC}winBrush") if e is not None else None
        return f"background:{w.get('faceColor')}" if w is not None and re.fullmatch("#[0-9A-Fa-f]{6}", w.get("faceColor", "")) else ""

    def edges(self, i, x, y, X, Y):
        """칸 (x, y)-(X, Y) 의 선들 → [((색, 굵기, 모양), x1, y1, x2, y2)]"""
        e = self.fills.get(i)
        if e is None:
            return
        for k, at in (("left", (x, y, x, Y)), ("right", (X, y, X, Y)), ("top", (x, y, X, y)), ("bottom", (x, Y, X, Y))):
            b = e.find(f"{HH}{k}Border")
            if b is not None and b.get("type", "NONE") != "NONE":
                yield self._pen(b), *at
        for k, at in (("slash", (x, Y, X, y)), ("backSlash", (x, y, X, Y))):
            d, b = e.find(HH + k), e.find(f"{HH}diagonal")
            if d is not None and d.get("type", "NONE") != "NONE":
                yield self._pen(b), *at

    @staticmethod
    def _pen(b):
        if b is None:
            return "#000000", 34, "SOLID"
        return b.get("color", "#000000"), round(float((b.get("width") or "0.1").split()[0]) * 7200 / 25.4), b.get("type", "SOLID")

    @staticmethod
    def lines(L, w, h):
        """선들 → SVG.  같은 선은 한 번만, 굵은 것이 위에"""
        G = {}
        for pen, *at in L:
            G.setdefault(tuple(at), {})[pen] = 1
        P = {}
        for at, pens in G.items():
            P.setdefault(max(pens, key=lambda q: q[1]), []).append(at)
        out = []
        for (c, z, k), S in sorted(P.items(), key=lambda q: q[0][1]):
            z = max(z, 56)                                             # 화면에서 안 보일 만큼 가는 선은 조금 굵게
            path, more = "", ""
            if "SLIM" in k or k == "DOUBLE":
                d, z = max(z, 170) / 2 - 28, 56
                S = [(x + a, y + b, X + a, Y + b) for x, y, X, Y in S for v in (-d, d) for a, b in [(v, 0) if x == X else (0, v)]]
            elif k != "SOLID":
                more = ' stroke-dasharray="{}"'.format({"DOT": "75 110", "DASH_DOT": "450 150 75 150", "DASH_DOT_DOT": "450 150 75 150 75 150", "LONG_DASH": "750 260"}.get(k, "375 190"))
            for x, y, X, Y in S:
                path += f"M{x:g} {y:g}L{X:g} {Y:g}"
            out.append(f'<path d="{path}" stroke="{esc(c)}" stroke-width="{z}"{more}/>')
        return f'<svg class="ls" width="{w / 75:.2f}" height="{h / 75:.2f}" viewBox="0 0 {max(w, 1)} {max(h, 1)}">{"".join(out)}</svg>'

    # ---------------------------------------------- 문단
    def block(self, top, bid, width, at=None, edit=True):
        """맨 바깥 문단 하나.  at = 줄마다의 자리 (쪽을 넘으면 그만큼 떨어짐)"""
        self.no = {p: n for n, p in enumerate(top.iter(f"{HP}p"))}      # 표 안의 문단까지 차례로 매긴 번호
        self.bid, self.edit = bid, edit
        return self.para(top, width, at)

    def stack(self, ps, width, last=True):
        """쪽이 안 나뉘는 곳(칸 · 머리말)의 문단들"""
        return "".join(self.para(p, width, last=last and p is ps[-1]) for p in ps)

    def _line(self, p, L, i, o):
        """줄 하나의 자리 → (왼쪽, 빈칸마다 더할 너비, 글자마다 더할 너비, 글의 너비), 글자마다의 너비"""
        U, ln = self.lay.units(p), L[i]
        A = self.lay.advs(U, ln, o)
        t = ln.b
        while t > ln.a and U[t - 1].z in ("\n", ""):
            t -= 1
        end = i == len(L) - 1 or any(u.z == "\n" for u in U[t:ln.b])
        while not end and t > ln.a and U[t - 1].z == " ":
            t -= 1
        free, x, ws, ls = ln.w - sum(A[:t - ln.a]), ln.x, 0, 0
        n = sum(u.z == " " for u in U[ln.a:t])
        chars = sum(u.k == "s" for u in U[ln.a:t])
        if free < 0 and chars > 1:                                     # 조금 넘치는 줄은 글자 사이를 좁혀 줄 안에
            ls = free / chars
        elif o["al"] == "CENTER":
            x += free / 2
        elif o["al"] == "RIGHT":
            x += free
        elif o["al"] == "DISTRIBUTE" or o["al"] == "JUSTIFY" and not end and not n:
            ls = free / max(1, chars - 1)
        elif o["al"] != "LEFT" and not end and n and not any(u.z == "\t" for u in U[ln.a:t]):
            ws = free / n
        many = sum(u.k == "s" and u.z != "\n" for u in U[ln.a:ln.b])
        return x, ws, ls, sum(A) + ws * sum(u.z == " " for u in U[ln.a:ln.b]) + ls * many, A

    def para(self, p, width, at=None, last=False):
        """문단 하나.  last = 칸의 마지막 문단 (마지막 줄 뒤의 줄 사이를 빼고 셈)"""
        lay, q, me = self.lay, p.get("paraPrIDRef", "0"), f"{self.bid}/{self.no.get(p, 0)}"
        U, L, o = lay.units(p), lay.para(p, width), lay.par(q)
        if at is None:
            at, y = [], 0
            for ln in L:
                at.append(y)
                y += ln.h + ln.gap
        c0 = next((u.c for u in U if u.k != "h"), U[0].c if U else p.find(f"{HP}run").get("charPrIDRef", "0") if p.find(f"{HP}run") is not None else "0")
        head, bul = self.pars.get(q), ""
        if head is not None and head.find(f"{HH}heading") is not None and head.find(f"{HH}heading").get("type") == "BULLET":
            bul = f' data-bul="{esc(self.bullets.get(head.find(f"{HH}heading").get("idRef"), "") or "")}"'
        has_b = any(u.k == "b" for u in U)
        fl, before, after, text, n, end = [], [], [], [], 0, 0          # 떠 있는 것, 글 앞 · 뒤의 표 [(위, 아래, HTML)], 글 줄들
        for i, ln in enumerate(L):
            x, ws, ls, total, A = self._line(p, L, i, o)
            body, run, c, seen, z, num = [], "", None, False, x, False

            def flush():
                nonlocal run
                if run:
                    body.append(f'<span class="c{c}" data-c="{c}">{esc(run)}</span>')
                    run = ""
            for u, w in zip(U[ln.a:ln.b], A):
                if u.k == "s":
                    if u.c != c:
                        flush()
                        c = u.c
                    run += u.z
                    seen = True
                elif u.k == "t":
                    flush()
                    lead = _int(u.x, "leader")
                    body.append(f'<span class="tab{f" l{min(lead, 3)}" if lead else ""}" data-o="{n}" contenteditable="false" data-c="{u.c}" style="width:{w / 75:.2f}px">\t</span>')
                    n, seen = n + 1, True
                elif u.k == "o":
                    flush()
                    W, H = lay.size(u.x)
                    down = H - round(H * _int(u.x, "baseLine", 85) / 100)
                    body.append(f'<span class="ob" data-o="{n}" contenteditable="false" data-c="{u.c}" style="width:{W / 75:.2f}px;height:{H / 75:.2f}px;vertical-align:{-down / 75:.2f}px">{self.obj(u.x)}</span>')
                    n, seen = n + 1, True
                elif u.k == "b" and floats(u.x):
                    fl.append(self.float(u.x, width, o))
                elif u.k == "b":
                    W, H = lay.size(u.x)
                    top = at[i] + ln.base - round(H * .85)
                    (after if text else before).append((top, top + H, f'left:{z / 75:.2f}px;width:{W / 75:.2f}px;height:{H / 75:.2f}px">{self.obj(u.x)}</div>'))
                elif name(u.x) == "ctrl" and u.x.find(f"{HP}autoNum") is not None:
                    flush()
                    a, num = u.x.find(f"{HP}autoNum"), True
                    body.append(f'<span class="c{u.c}">{'<span class="pgno"></span>' if a.get("numType") == "PAGE" else esc(a.get("num", ""))}</span>')
                    seen = True
                z += w + (ws if u.z == " " else 0)
            flush()
            gap = 0 if last and i == len(L) - 1 else ln.gap
            end = at[i] + ln.h + gap
            if has_b and not seen:
                continue
            if not seen:
                body.append(f'<span class="c{c0}" data-c="{c0}"><br></span>')
            up = at[i] - (text[-1][1] if text else at[i])
            st = f"height:{(ln.h + gap) / 75:.3f}px;line-height:{ln.base / 37.5:.2f}px;" + (f"margin-top:{up / 75:.3f}px;" if abs(up) > .5 else "") + (f"--ws:{ws / 75:.3f}px;" if ws else "") + (f"--ls:{ls / 75:.3f}px;" if ls else "")
            if num and o["al"] in ("CENTER", "RIGHT"):                 # 쪽 번호의 자릿수는 여기서 모름
                st += f"margin-left:{ln.x / 75:.2f}px;width:{ln.w / 75:.2f}px;text-align:{o['al'].lower()}"
            else:
                st += f"margin-left:{x / 75:.2f}px"
            text.append((at[i], end, f'<span class="ln"{bul if not i else ""} style="{st}"{"" if num else f" data-w={total / 75:.2f}"}>{"".join(body)}</span>'))
        pad = f"padding:{o['sb'] / 75:.2f}px 0 {0 if last else o['sa'] / 75:.2f}px"
        e = ""
        if text:
            e = f'<div class="e q{q} c{c0}" data-p="{me}" data-c="{c0}" data-q="{q}"{" contenteditable spellcheck=false" if self.edit else ""} style="{{}}">{"".join(x[2] for x in text)}</div>'
        if not has_b:
            return e.replace("{}", pad, 1)
        out, y = [], 0
        for top, bot, h in before + ([(text[0][0], text[-1][1], None)] if text else []) + after:
            up = f"margin-top:{(top - y) / 75:.2f}px"
            out.append(e.replace("{}", up, 1) if h is None else f'<div class="bl" style="{up};{h}')
            y = bot
        return f'<div class="bx" data-w="{me}" style="{pad};min-height:{end / 75:.2f}px">{"".join(out)}{"".join(fl)}{f"<i style=display:block;margin-top:{(end - y) / 75:.2f}px></i>" if abs(end - y) > 1 else ""}</div>'

    # ---------------------------------------------- 표 · 그림
    def obj(self, x):
        """표 · 그림 하나 (바깥 여백 · 캡션까지 든 네모 안에서의 자리)"""
        k, m, sz = name(x), x.find(f"{HP}outMargin"), x.find(f"{HP}sz")
        w, h = _int(sz, "width"), _int(sz, "height")
        if k == "tbl":
            z, h = self.table(x), sum(self.lay.rows(x))
        elif k == "equation":
            z = f'<span class="eq" title="수식은 한글에서 고칩니다" style="width:{w / 75:.2f}px;height:{h / 75:.2f}px;font-size:{_int(x, "baseUnit", 1000) / 100}pt;color:{esc(x.get("textColor", "#000"))}">{mathml(x.findtext(f"{HP}script"))}</span>'
        elif k in SHAPES:
            pics = x.findall(f".//{HC}img")
            pid = f' data-pic="{esc(pics[0].get("binaryItemIDRef", ""))}"' if pics else ""
            z = f'<svg class="sh"{pid} data-z="{x.get("id")}" width="{w / 75:.2f}" height="{h / 75:.2f}" viewBox="0 0 {max(w, 1)} {max(h, 1)}" preserveAspectRatio="none">{self.shape(x)}</svg>'
            z += "".join(self._draw(x, w, h))
        else:
            r = x.get("binaryItemIDRef") or ""
            if k == "ole" and self.bins.get(r):
                z = (f'<svg class="sh" data-pic="{esc(r)}" data-z="{x.get("id")}" width="{w / 75:.2f}" height="{h / 75:.2f}" viewBox="0 0 {max(w, 1)} {max(h, 1)}" preserveAspectRatio="none">'
                     f'<image href="{esc(self.src)}{esc(r)}" width="{w}" height="{h}" preserveAspectRatio="none"/></svg>')
            else:
                z = f'<span class="ole" style="width:{w / 75:.0f}px;height:{h / 75:.0f}px">개체 (한글에서 고침)</span>'
        top, left, cap, c = _int(m, "top"), _int(m, "left"), x.find(f"{HP}caption"), ""
        if cap is not None:
            ps, side, gap = cap.findall(f"{HP}subList/{HP}p"), cap.get("side"), _int(cap, "gap")
            cw = _int(cap, "width") if side in ("LEFT", "RIGHT") else w
            ch = self.lay.stack(ps, cw)[1]
            cx, cy = {"LEFT": (0, 0), "RIGHT": (w + gap, 0), "TOP": (0, 0)}.get(side, (0, h + gap))
            c = f'<div class="ab" style="left:{(left + cx) / 75:.2f}px;top:{(top + cy) / 75:.2f}px;width:{cw / 75:.2f}px">{self.stack(ps, cw)}</div>'
            top, left = top + (ch + gap if side == "TOP" else 0), left + (cw + gap if side == "LEFT" else 0)
        return f'<span class="ab" style="left:{left / 75:.2f}px;top:{top / 75:.2f}px">{z}</span>{c}'

    def _draw(self, x, w, h):
        """도형 안의 글"""
        for d in x.findall(f"{HP}drawText"):
            m, sub = d.find(f".//{HP}textMargin"), d.find(f"{HP}subList")
            l, t, r, b = (_int(m, k) for k in ("left", "top", "right", "bottom"))
            ps = sub.findall(f"{HP}p")
            off = max(0, h - t - b - self.lay.stack(ps, w - l - r)[1]) * {"TOP": 0, "BOTTOM": 1}.get(sub.get("vertAlign"), .5)
            yield f'<span class="ab" style="left:{l / 75:.2f}px;top:{(t + off) / 75:.2f}px;width:{(w - l - r) / 75:.2f}px">{self.stack(ps, w - l - r)}</span>'

    def float(self, x, width, o):
        """글과 따로 놓인 것: 문단(또는 쪽)의 왼쪽 위에서 떨어진 자리.  --y · --x = 이 문단이 쪽의 어디에 있나 (화면이 넣음)"""
        pos, (w, h) = x.find(f"{HP}pos"), self.lay.size(x)
        dx, dy = (v - (1 << 32) if v > 1 << 31 else v for v in (_int(pos, "horzOffset"), _int(pos, "vertOffset")))
        al = pos.get("horzAlign", "LEFT")
        left = {"RIGHT": width - w - dx, "CENTER": (width - w) / 2 + dx}.get(al, dx + (o["li"] if pos.get("horzRelTo") == "PARA" else 0))
        rel = {"PAGE": " - var(--y,0px)", "PAPER": " - var(--y,0px) - var(--top,0px)"}.get(pos.get("vertRelTo"), "")
        xrel = " - var(--left,0px)" if pos.get("horzRelTo") == "PAPER" else ""
        return f'<span class="fl{" bk" if x.get("textWrap") == "BEHIND_TEXT" else ""}" style="left:calc({left / 75:.2f}px{xrel});top:calc({dy / 75:.2f}px{rel});width:{w / 75:.2f}px;height:{h / 75:.2f}px">{self.obj(x)}</span>'

    def shape(self, x):
        """그림 · 도형 → SVG.  묶은 것은 안의 것을 저마다 제 자리로 옮겨 그림"""
        if name(x) == "container":
            return "".join(self.shape(y) for y in x if name(y) in SHAPES + ("ole",))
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
        elif k == "ole":
            g = f'<image href="{esc(self.src)}{esc(x.get("binaryItemIDRef", ""))}" width="{w}" height="{h}" preserveAspectRatio="none"/>'
        elif k == "rect":
            g = f'<rect width="{w}" height="{h}" {line}/>'
        else:
            g = ""
        return f'<g transform="{t.strip()}">{g}</g>' if t.strip() else g

    def table(self, tb):
        """칸마다 제자리에 놓음.  표의 구조(tr · td · rowspan)는 그대로 두고, 선은 표 위에 한 장으로 겹쳐 그림"""
        H, W = self.lay.rows(tb), widths(tb)
        X, Y = [0], [0]
        for w in W:
            X.append(X[-1] + w)
        for h in H:
            Y.append(Y[-1] + h)
        me = f"{self.bid}/{self.no.get(next(tb.iter(f'{HP}p'), None), 0)}"
        out, L = [], []
        for tr in tb.findall(f"{HP}tr"):
            out.append("<tr>")
            for tc in tr.findall(f"{HP}tc"):
                r, c, rs, cs = _addr(tc)
                x, y, x2, y2 = X[min(c, len(W))], Y[min(r, len(H))], X[min(c + cs, len(W))], Y[min(r + rs, len(H))]
                l, t, right, b = self.lay.margin(tb, tc)
                sub = tc.find(f"{HP}subList")
                ps, end = sub.findall(f"{HP}p"), self.lay.inside(tb, tc)[1]
                t += max(0, y2 - y - t - b - end) * {"TOP": 0, "BOTTOM": 1}.get(sub.get("vertAlign", "CENTER"), .5)
                L += self.edges(tc.get("borderFillIDRef"), x, y, x2, y2)
                out.append(f'<td data-k="{self.bid}/{self.no.get(ps[0], 0)}"{f" rowspan={rs}" if rs > 1 else ""}{f" colspan={cs}" if cs > 1 else ""} style="left:{x / 75:.2f}px;top:{y / 75:.2f}px;width:{(x2 - x) / 75:.2f}px;height:{(y2 - y) / 75:.2f}px;'
                           f'padding:{t / 75:.2f}px 0 0 {l / 75:.2f}px;{self.back(tc.get("borderFillIDRef"))}">{self.stack(ps, _int(tc.find(f"{HP}cellSz"), "width") - l - right)}</td>')
            out.append("</tr>")
        return f'<table class="l" data-t="{me}" style="width:{X[-1] / 75:.2f}px;height:{Y[-1] / 75:.2f}px"><tbody>{"".join(out)}</tbody></table>{self.lines(L, X[-1], Y[-1])}'


def _face(s):
    return re.sub(r"[^\w가-힣 .-]", "", s)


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
