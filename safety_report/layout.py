# -*- coding: utf-8 -*-
"""한글이 글자 · 줄 · 쪽을 놓는 자리를 그대로 계산

L = Layout(글자 모양 {번호: charPr}, 문단 모양 {번호: paraPr}, 글꼴 이름 {언어: {번호: 이름}}, {탭 번호: tabPr})
L.para(p, 너비) → [Line]        줄마다 어느 글자부터 어디까지, 높이 · 줄 사이 · 왼쪽 자리.  한글이 저장한 줄 배치(linesegarray)가 있으면 그것을 그대로, 없으면(고친 문단) 아래 규칙으로
L.rows(tbl) → 표의 줄 높이        L.flow([(문단, 구역, 새 쪽인가, 그대로인가)], {구역: (너비, 높이)}) → 문단마다 Spot (몇 쪽 어디에)

규칙은 한글이 저장한 문단 24,000 개와 맞춰 봐서 얻은 것 (여러 줄인 문단의 98% 가 글자 하나까지 같음):
  글자 너비 = 글자 크기 × 글꼴에 적힌 너비 × 장평 × (1 + 자간), 글자마다 반올림.  한글 = 1, 빈칸 = 1/2.  굵은 글자도 보통 글자의 너비
  줄 바꿈   = "글자" 단위(breakNonLatinWord=KEEP_WORD) 또는 "어절" 단위(BREAK_WORD). 이름과 뜻이 거꾸로임.  영어 낱말은 안 나눔.  줄 끝의 빈칸은 넘쳐도 됨
  줄 높이   = 그 줄에서 가장 큰 글자(글자처럼 놓은 표 · 그림이면 그 높이 + 바깥 여백), 줄 사이 = 글자 크기 × (줄 간격 − 100%)
  쪽 넘김   = 줄의 아래(줄 사이는 빼고)가 본문을 넘으면 다음 쪽.  빈 문단은 넘쳐도 그 자리에 매달림
아직 안 하는 것: 다단, 글을 옆으로 흐르게 하는 그림 곁의 줄(고쳤을 때), 외톨이 줄 보호 · 다음 문단과 함께, 각주.  손대지 않은 곳은 저장된 자리를 쓰므로 그대로 보임
글꼴 너비는 PC 에 깔린 글꼴 파일에서 읽음 (없으면 맑은 고딕의 값)
길이 1 HWPUNIT = 1/75 px = 0.01 pt
"""
import bisect
import functools
import glob
import itertools
import os
import re
import sys
from typing import NamedTuple

from lxml import etree
from PIL import ImageFont

from .hwpx_tpl import HC, HH, HP, _addr, _int

SPACE = {"lineBreak": "\n", "nbSpace": "\u00a0", "fwSpace": "\u2007"}
SHAPES = ("pic", "container", "rect", "line", "ellipse", "arc", "polygon", "curve", "connectLine")
EPS = 12                                                               # 한글은 이만큼 넘치는 것은 봐줌
NO_START = set(")]}〉》」』】〕’”.,:;!?%°′″℃、。·ㆍ>")                    # 줄 맨 앞에 못 오는 글자
NO_END = set("([{〈《「『【〔‘“<")                                      # 줄 맨 끝에 못 오는 글자
# 맑은 고딕의 너비(1/1000): '!' 부터 '~' 까지, 그 밖의 기호
ASCII = [int(x) for x in "289 394 607 550 837 817 232 304 304 424 700 219 411 217 396 550 550 550 550 550 550 550 550 550 550 219 217 700 702 700 460 979 658 582 634 717 517 498 702 724 270 360 591 480 916 765 774 571 772 609 544 532 703 633 954 600 564 582 304 763 306 700 424 273 520 600 472 603 535 316 603 577 247 246 505 246 880 579 598 601 601 354 432 345 579 486 736 465 492 462 304 238 306 700".split()]
SIGNS = dict(zip("°±³·×Ø÷Δαβ–‘’“”•․‧※℃ℓ∘∙√∞∼≒≤≥⋅「」『』｢｣･", (387, 700, 372, 219, 700, 774, 700, 657, 630, 556, 513, 231, 231, 379, 379, 417, 288, 300, 799, 951, 331, 970, 315, 666, 840, 684, 684, 700, 700, 499, 571, 571, 516, 517, 486, 484, 484)))
FILES = {"맑은 고딕": "malgun.ttf", "굴림": "gulim.ttc:0", "굴림체": "gulim.ttc:1", "돋움": "gulim.ttc:2", "돋움체": "gulim.ttc:3", "바탕": "batang.ttc:0", "바탕체": "batang.ttc:1", "궁서": "batang.ttc:2", "궁서체": "batang.ttc:3",
         "HY헤드라인M": "H2HDRM.TTF", "HY견고딕": "H2GTRE.TTF", "HY견명조": "H2MJRE.TTF", "HY신명조": "H2MJSM.TTF", "HY중고딕": "H2GTRM.TTF", "HY그래픽M": "H2GPRM.TTF", "HY울릉도M": "H2PORM.TTF", "함초롬바탕": "HANBatang.ttf", "함초롬돋움": "HANDotum.ttf", "HCI Poppy": "HCIPOPPY.TTF",
         "Times New Roman": "times.ttf", "Arial": "arial.ttf", "Tahoma": "tahoma.ttf"}
HALF = {"산세리프", "신명 산세리프", "명조", "고딕"}                        # 한글 안에만 있는 옛 글꼴: 영문 · 숫자는 반 칸


def hangul(z):
    return "가" <= z <= "힣" or "ㄱ" <= z <= "ㆎ"


def cjk(z):
    return hangul(z) or ord(z) > 0x2E7F


def name(e):
    return etree.QName(e).localname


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


# ------------------------------------------------------------------ 글꼴
def folders():
    if sys.platform == "win32":
        out = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"), os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\Fonts")]
        for k in ("ProgramFiles", "ProgramFiles(x86)"):                # 한글이 저만 쓰는 글꼴
            if os.environ.get(k):
                out += glob.glob(os.path.join(os.environ[k], "HNC", "**", "Shared", "TTF", "*"), recursive=True) + glob.glob(os.path.join(os.environ[k], "HNC", "**", "Shared", "TTF"), recursive=True)
        return out
    return [os.path.expanduser("~/.fonts"), *glob.glob("/usr/share/fonts/**/", recursive=True)]


@functools.lru_cache(1)
def _files():
    return {f.lower(): os.path.join(d, f) for d in reversed(folders()) if os.path.isdir(d) for f in os.listdir(d) if f.lower().endswith((".ttf", ".ttc", ".otf"))}


@functools.lru_cache(None)
def font_file(face):
    """글꼴 이름 → (파일, 몇 번째) 또는 None"""
    f, _, n = FILES.get(face, "").partition(":")
    p = _files().get(f.lower()) if f else None
    return (p, int(n or 0)) if p else None


def installed(face):
    """브라우저도 이름으로 찾을 수 있는 글꼴인가 (윈도우의 글꼴 폴더에 있음)"""
    p = font_file(face)
    return p is None or not re.search(r"[\\/]Shared[\\/]TTF", p[0])


@functools.lru_cache(None)
def _font(face):
    at = font_file(face)
    try:
        return ImageFont.truetype(at[0], 1000, index=at[1], layout_engine=ImageFont.Layout.BASIC) if at else None
    except OSError:
        return None


@functools.lru_cache(None)
def wide(face, z):
    """글자 너비 (글자 크기 = 1)"""
    if hangul(z) or z in "ᐧ⦁":
        return 1.0
    if z in " \u00a0\u2007":
        return .5
    if face in HALF and " " < z <= "~":
        return .3 if z in '",.:;!`' else .5
    f = _font(face)
    if f is not None:
        try:
            return f.getlength(z) / 1000
        except (OSError, ValueError):
            pass
    if "!" <= z <= "~":
        return ASCII[ord(z) - 33] / 1000
    return SIGNS.get(z, 1000) / 1000


# ------------------------------------------------------------------ 문단
class Unit(NamedTuple):
    z: str                                                             # 글자.  "\n" 줄 바꿈 · "\t" 탭 · "\ufffc" 표나 그림 · "" 안 보이는 것
    c: str                                                             # 글자 모양 번호
    n: int                                                             # 한글이 세는 글자 수
    k: str                                                             # atoms 의 종류
    x: object                                                          # 요소


class Line(NamedTuple):
    a: int                                                             # units 의 몇 번째부터
    b: int
    h: int                                                             # 줄 높이
    base: int                                                          # 줄 위에서 글자 밑줄까지
    gap: int                                                           # 다음 줄까지의 사이
    x: int                                                             # 왼쪽 자리 (칸 · 본문의 왼쪽부터)
    w: int                                                             # 쓸 수 있는 너비
    y: object = None                                                   # 한글이 저장한 세로 자리


def units(p):
    out = []
    for c, x, k in atoms(p):
        if k == "s":
            out += [Unit(z, c, 2 if z > "\uffff" else 1, k, None) for z in x]
        elif k == "t":
            out.append(Unit("\t", c, 8, k, x))
        elif k in "ob":
            out.append(Unit("\ufffc", c, 8, k, x))
        else:
            out.append(Unit("", c, 0 if name(x).startswith(("markpen", "insert", "delete")) else 8, k, x))
    return out


class Shape:
    """글자 모양에서 너비 · 높이에 드는 것"""

    def __init__(self, e, fonts):
        def of(tag, d):
            x = e.find(HH + tag)
            return [_int(x, k, d) / 100 for k in ("hangul", "latin")]
        self.z, f = _int(e, "height", 1000), e.find(f"{HH}fontRef")
        self.face = [fonts.get(k.upper(), {}).get(f.get(k) if f is not None else "", "") for k in ("hangul", "latin")]
        self.k = [r * (1 + s) * q for r, s, q in zip(of("ratio", 100), of("spacing", 0), of("relSz", 100))]
        self.small = .62 if e.find(f"{HH}supscript") is not None or e.find(f"{HH}subscript") is not None else 1
        self.space = e.get("useFontSpace") == "1"
        self.had = {}

    def adv(self, z):
        if z not in self.had:
            i = 0 if cjk(z) else 1
            w = self.natural() if z == " " and self.space else wide(self.face[i], z)
            self.had[z] = round(self.z * self.small * w * self.k[i])
        return self.had[z]

    def natural(self):
        """글꼴에 적힌 빈칸 너비 (한글은 안 쓰지만 브라우저는 씀)"""
        f = _font(self.face[1])
        return f.getlength(" ") / 1000 if f is not None else .351


class Spot(NamedTuple):
    """맨 바깥 문단 하나가 놓인 자리"""
    lines: list                                                        # 문단의 Line 들
    at: list                                                           # 줄마다 (쪽, 본문 위에서부터의 자리).  쪽은 1 부터
    loose: bool                                                        # 한글이 저장한 자리와 달라졌는가 (줄 배치를 지워야 하는가)


class Layout:
    def __init__(self, chars, pars, fonts, tabs=None):
        self.chars, self.pars, self.fonts, self.tabs = chars, pars, fonts, tabs or {}
        self._shape, self._par, self._line, self._unit, self._cell = {}, {}, {}, {}, {}

    @classmethod
    def of(cls, head):
        """header.xml 에서"""
        return cls({e.get("id"): e for e in head.iter(f"{HH}charPr")}, {e.get("id"): e for e in head.iter(f"{HH}paraPr")},
                   {f.get("lang"): {x.get("id"): x.get("face") for x in f.findall(f"{HH}font")} for f in head.iter(f"{HH}fontface")}, {e.get("id"): e for e in head.iter(f"{HH}tabPr")})

    def sure(self, p):
        """이 문단의 글꼴 너비를 모두 아는가"""
        return all(not f or f == "맑은 고딕" or f in HALF or font_file(f) for r in p.iter(f"{HP}run") for f in self.shape(r.get("charPrIDRef", "0")).face)

    # ---------------------------------------------- 모양
    def shape(self, c):
        if c not in self._shape:
            self._shape[c] = Shape(self.chars[c], self.fonts)
        return self._shape[c]

    def par(self, i):
        """문단 모양 → {al, lh, lt, li, ri, ind, sb, sa, word(어절 단위), cond, tab}"""
        if i not in self._par:
            from .paper import Look
            e = self.pars.get(i)
            if e is None:
                e = next(iter(self.pars.values()))
            b = e.find(f"{HH}breakSetting")
            self._par[i] = dict(Look.par(e), word=b is not None and b.get("breakNonLatinWord") == "BREAK_WORD", letter=b is not None and b.get("breakLatinWord") == "BREAK_WORD", cond=_int(e, "condense") / 100, tab=e.get("tabPrIDRef"))
        return self._par[i]

    def units(self, p):
        if p not in self._unit:
            self._unit[p] = units(p)
        return self._unit[p]

    def size(self, x):
        """표 · 그림의 (너비, 높이), 바깥 여백까지"""
        sz, m = x.find(f"{HP}sz"), x.find(f"{HP}outMargin")
        h = sum(self.rows(x)) if name(x) == "tbl" else _int(sz, "height")
        w = _int(sz, "width")
        cap = x.find(f"{HP}caption")
        if cap is not None:
            if cap.get("side") in ("LEFT", "RIGHT"):
                w += _int(cap, "width") + _int(cap, "gap")
            else:
                h += self.stack(cap.findall(f"{HP}subList/{HP}p"), w)[1] + _int(cap, "gap")
        return w + _int(m, "left") + _int(m, "right"), h + _int(m, "top") + _int(m, "bottom")

    # ---------------------------------------------- 줄
    def para(self, p, width):
        k = (p, width)
        if k not in self._line:
            seg = p.findall(f"{HP}linesegarray/{HP}lineseg")
            self._line[k] = self._saved(p, seg, width) if seg else self._break(p, width)
        return self._line[k]

    def _saved(self, p, seg, width):
        U, o = self.units(p), self.par(p.get("paraPrIDRef"))
        N = [0, *itertools.accumulate(u.n for u in U)]                  # 한글이 세는 글자 자리
        S = [bisect.bisect_left(N, _int(s, "textpos"), 0, len(U)) for s in seg]
        out = []
        for i, s in enumerate(seg):
            d = max(0, o["ind"]) if not i else max(0, -o["ind"])
            hz = _int(s, "horzsize") or width - o["li"] - o["ri"]
            h = _int(s, "vertsize")
            out.append(Line(S[i], S[i + 1] if i + 1 < len(S) else len(U), h, _int(s, "baseline") or round(h * .85), _int(s, "spacing"), _int(s, "horzpos") + d, hz - d, _int(s, "vertpos")))
        return out

    def gap(self, o, z):
        v = o["lh"]
        if o["lt"] == "PERCENT":
            d = z * (v - 100) / 400
            return int(d + (.5 if d > 0 else -.5)) * 4
        return {"FIXED": v - z, "BETWEEN_LINES": v, "AT_LEAST": max(0, v - z)}.get(o["lt"], 0)

    def _adv(self, U, a, b, x=0, w=0, o=None):
        """units 의 a 부터 b 앞까지 글자들의 너비 목록.  x = 줄의 왼쪽에서 a 까지, w = 줄의 너비 (탭에 씀)"""
        out = []
        for i in range(a, b):
            u = U[i]
            if u.k == "s":
                d = 0 if u.z == "\n" else self.shape(u.c).adv(u.z)
            elif u.k == "t":
                d = self.tab(U, i, x, w, o)
            elif u.k == "o" or u.k == "b" and not floats(u.x):
                d = self.size(u.x)[0]
            else:
                d = 0
            out.append(d)
            x += d
        return out

    def advs(self, U, ln, o):
        """줄 하나의 글자 너비들.  한글이 저장한 줄이면 탭도 저장된 너비로"""
        A = self._adv(U, ln.a, ln.b, ln.x - o["li"], ln.w, o)
        if ln.y is not None:
            A = [_int(u.x, "width") if u.k == "t" else a for u, a in zip(U[ln.a:ln.b], A)]
        return A

    def stretch(self, p, width):
        """문단의 탭에 적힌 너비를 지금 글에 맞춤 (한글이 저장하는 값과 같게)"""
        U, o = self.units(p), self.par(p.get("paraPrIDRef"))
        for ln in self._break(p, width):
            for u, a in zip(U[ln.a:ln.b], self._adv(U, ln.a, ln.b, ln.x - o["li"], ln.w, o)):
                if u.k == "t":
                    u.x.set("width", str(int(a)))

    def tab(self, U, i, x, w, o):
        """탭의 너비: 다음 탭 자리까지.  오른쪽 탭이면 뒤의 글이 그 자리에서 끝나게"""
        T = self.tabs.get((o or {}).get("tab"))
        stops, right = [], False
        if T is not None:
            for y in (T.find(f".//{HP}case") if T.find(f".//{HP}case") is not None else T).iter(f"{HH}tabItem"):
                stops.append((_int(y, "pos"), y.get("type", "LEFT")))
            right = T.get("autoTabRight") == "1"
        x0 = x + (o or {}).get("li", 0)
        at, kind = next(((q, k) for q, k in sorted(stops) if q > x0), (None, "LEFT"))
        if at is None and right:
            at, kind = 1 << 30, "RIGHT"
        if at is None:
            return (int(x0) // 4000 + 1) * 4000 - x0
        at, rest = min(at, w + (o or {}).get("li", 0)), 0
        if kind != "LEFT":
            for u in U[i + 1:]:
                if u.z in ("\n", "\t"):
                    break
                rest += self.shape(u.c).adv(u.z) if u.k == "s" else self.size(u.x)[0] if u.k == "o" else 0
        return max(0, at - x0 - (rest / 2 if kind == "CENTER" else rest))

    def _break(self, p, width):
        U, o = self.units(p), self.par(p.get("paraPrIDRef"))
        full = width - o["li"] - o["ri"]
        out, s, n = [], 0, len(U)

        def can(i):
            """i 번째 글자 앞에서 나눌 수 있나"""
            a, b = U[i - 1], U[i]
            if b.z == " ":
                return False
            if a.z in " \t" or "\ufffc" in (a.z, b.z):
                return bool(a.z)
            if not a.z or not b.z or b.z in NO_START or a.z in NO_END:
                return False
            return o["letter"] or not o["word"] and (cjk(a.z) or cjk(b.z))
        while True:
            d = max(0, o["ind"]) if not out else max(0, -o["ind"])
            lim, x, e, best, sp = full - d + EPS, 0, s, None, 0
            while e < n:
                u = U[e]
                w = self._adv(U, e, e + 1, x, full - d, o)[0]
                if u.k == "s" and u.z == "\n":
                    e = best = e + 1
                    break
                if x + w - sp * o["cond"] > lim and u.z != " " and w and x:
                    break
                x += w
                sp += w if u.z == " " else 0
                e += 1
                if e < n and can(e):
                    best = e
            else:
                best = n
            if best is None or best <= s:
                best = min(n, max(e, s + 1))
            out.append(self._line_of(U, s, best, o, o["li"] + d, full - d, p))
            s = best
            if s >= n and not (n and U[-1].z == "\n" and U[-1].k == "s" and out[-1].a < n):
                return out

    def _line_of(self, U, a, b, o, x, w, p):
        z = max([self.shape(u.c).z for u in U[a:b] if u.k in "sto"] or [self.shape(U[min(a, len(U) - 1)].c if U else p.find(f"{HP}run").get("charPrIDRef", "0")).z])
        h, base = z, round(z * .85)
        for u in U[a:b]:
            if u.k in "ob" and not floats(u.x):
                v = self.size(u.x)[1]
                h, base = max(h, v), max(base, round(v * _int(u.x, "baseLine", 85) / 100))
        return Line(a, b, h, base, self.gap(o, z), x, w // 4 * 4)

    # ---------------------------------------------- 표
    @staticmethod
    def margin(tb, tc):
        """칸 안의 여백 (왼쪽, 위, 오른쪽, 아래)"""
        m = tb.find(f"{HP}inMargin") if tc.get("hasMargin", "1") == "0" else None
        m = tc.find(f"{HP}cellMargin") if m is None else m
        return tuple(_int(m, k) for k in ("left", "top", "right", "bottom"))

    def inside(self, tb, tc):
        """칸 안의 문단들 → [(문단, 위에서부터의 자리, 줄들)], 내용의 높이"""
        l, _, r, _ = self.margin(tb, tc)
        return self.stack(tc.findall(f"{HP}subList/{HP}p"), _int(tc.find(f"{HP}cellSz"), "width") - l - r)

    def stack(self, ps, width):
        """쪽이 안 나뉘는 곳(칸 · 머리말)의 문단들"""
        out, y, end = [], 0, 0
        for p in ps:
            o, L = self.par(p.get("paraPrIDRef")), self.para(p, width)
            y += o["sb"]
            out.append((p, y, L))
            for ln in L:
                end = y + ln.h
                y = end + ln.gap
                for u in self.units(p)[ln.a:ln.b]:
                    if u.k == "b" and floats(u.x) and u.x.get("textWrap") == "TOP_AND_BOTTOM":        # 따로 놓인 그림은 문단 위에서부터
                        end = max(end, out[-1][1] + _int(u.x.find(f"{HP}pos"), "vertOffset") % (1 << 31) + self.size(u.x)[1])
            y += o["sa"]
        return out, end

    def need(self, tb, tc):
        _, t, _, b = self.margin(tb, tc)
        return self.inside(tb, tc)[1] + t + b

    def rows(self, tb):
        """줄 높이: 적힌 높이와 글에 필요한 높이 가운데 큰 것"""
        if tb not in self._cell:
            from .table import heights
            self._cell[tb] = heights(tb, lambda tc: self.need(tb, tc))
        return self._cell[tb]

    # ---------------------------------------------- 쪽
    def flow(self, L, body):
        """L = [(문단, 구역, 새 쪽에서 시작하는가, 그대로인가)], body = {구역: (너비, 높이)} → [Spot]

        그대로인가 = 0 고쳤음 · 1 그대로 · 2 글은 그대로인데 바로 앞 문단이 빠지거나 옮겨졌음
        그대로인 문단은 한글이 저장한 자리에.  앞에서 무엇이 바뀌어 자리가 밀리면 loose 이고, 밀리다가 저장한 자리와 다시 같아지면 거기부터는 도로 그대로"""
        out, pg, y, last, sec, loose, hung = [], 1, 0, -1, None, False, False
        for p, s, cut, same in L:
            W, H = body[s]
            if s != sec:
                pg += sec is not None
                y, last, loose, sec = 0, -1, False, s
            elif cut:
                pg, y, last, loose = pg + 1, 0, -1, False
            loose = loose or same == 2
            o, lines = self.par(p.get("paraPrIDRef")), self.para(p, W)
            saved = same and lines[0].y is not None
            at = self._place(lines, o, pg, y, H, self._empty(p))
            if saved and (not loose or all(q == ln.y for (_, q), ln in zip(at, lines)) and (at[0][0] == pg or at[0][1] == o["sb"])):
                loose, at = False, []
                for ln in lines:
                    if ln.y < last or ln.y == last and not hung:       # 같은 자리에 또 놓였으면 다음 쪽 (매달린 빈 문단만 겹침)
                        pg += 1
                    last, hung = ln.y, ln.y + ln.h > H and ln.gap >= 0 and self._empty(p)
                    at.append((pg, ln.y))
            elif not saved and not (same and not loose):               # 고친 문단.  줄 배치가 없던 문단은 뒤의 저장된 자리를 믿음
                loose = True
            pg, last = at[-1]
            y = last + lines[-1].h + lines[-1].gap + o["sa"]
            hung = self._empty(p) and last + lines[-1].h > H and lines[-1].gap >= 0
            if hung:
                y = last - o["sb"]
            out.append(Spot(lines, at, loose))
        return out

    def _empty(self, p):
        return all(u.k == "h" or u.k == "b" and floats(u.x) for u in self.units(p))

    @staticmethod
    def _place(lines, o, pg, y, H, empty):
        y += o["sb"]
        at, fresh = [], y <= o["sb"]
        for i, ln in enumerate(lines):
            if y + ln.h > H and not fresh and not (empty and ln.gap >= 0):
                pg, y = pg + 1, 0 if i else o["sb"]
            at.append((pg, y))
            y, fresh = y + ln.h + ln.gap, False
        return at
