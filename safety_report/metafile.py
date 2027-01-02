# -*- coding: utf-8 -*-
"""브라우저가 못 보는 그림을 PNG 로: 윈도우 메타파일(WMF · EMF)과 한글에 넣은 개체(OLE: 캐드 도면 · 그림판 …)

png(바이트) → PNG 바이트 (그릴 수 없으면 ValueError)
개체 안에는 그 프로그램이 마지막에 그려 둔 모습(메타파일이나 BMP)이 같이 들어 있어, 캐드 같은 프로그램이 없어도 보임
메타파일은 그리는 명령을 적은 것이므로 하나씩 따라 그림.   윈도우 함수를 쓰지 않아 어느 컴퓨터에서나 같음
"""
import io
import math
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFont

LONG = 2200                                                           # 만드는 그림의 긴 쪽(픽셀)
SS = 2                                                                # 두 배로 그려 줄임 (선을 매끄럽게)
OLE2 = b"\xd0\xcf\x11\xe0"
ALT = ("malgun.ttf", "gulim.ttc", "batang.ttc", "nanumgothic.ttf", "nanumbarungothic.ttf", "dejavusans.ttf", "arial.ttf")


def png(b):
    b = inside(b)
    try:
        im = Wmf(b).im() if is_wmf(b) else Emf(b).im() if is_emf(b) else Image.open(io.BytesIO(b))
        o = io.BytesIO()
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(o, "PNG")
        return o.getvalue()
    except (struct.error, IndexError, KeyError, OSError, ZeroDivisionError, OverflowError, MemoryError, Image.DecompressionBombError) as e:
        raise ValueError(f"그릴 수 없는 그림 ({type(e).__name__})") from e


def is_wmf(b):
    return b[:4] == b"\xd7\xcd\xc6\x9a" or b[:4] in (b"\x01\x00\x09\x00", b"\x02\x00\x09\x00")


def is_emf(b):
    return b[:4] == b"\x01\0\0\0" and b[40:44] == b" EMF"


def inside(b):
    """개체이면 그 안의 그림"""
    i = b.find(OLE2, 0, 64)
    if i < 0:
        return b
    import olefile
    try:
        o = olefile.OleFileIO(io.BytesIO(b[i:]))
    except OSError as e:
        raise ValueError("열 수 없는 개체") from e
    with o:
        names = ["/".join(x) for x in o.listdir()]
        S = sorted((n for n in names if n.split("/")[-1].startswith("\x02OlePres")), key=lambda n: n.count("/"))
        for n in S + [n for n in names if n.split("/")[-1].upper() in ("CONTENTS", "\x01OLE10NATIVE", "PACKAGE")]:
            d = o.openstream(n).read()
            for k in (0, 4, 22, *range(24, 100, 2)):                  # 앞에 붙은 설명의 길이는 만든 프로그램마다 다름
                x = d[k:]
                if is_wmf(x) or is_emf(x) or k < 40 and (x[:2] == b"BM" and len(x) > 54 or x[:8] == b"\x89PNG\r\n\x1a\n" or x[:3] == b"\xff\xd8\xff"):
                    return x
            if "OlePres" in n and len(d) > 80 and struct.unpack_from("<I", d, 40)[0] == 40:
                return dib(d[40:])
    raise ValueError("모습이 들어 있지 않은 개체")


def dib(b):
    """메타파일 속의 그림(DIB) → BMP"""
    n, _, _, _, bit, comp = struct.unpack_from("<IiiHHI", b)
    if n == 12:
        w, h, _, bit = struct.unpack_from("<HHHH", b, 4)
        used, comp, one = 0, 0, 3
    else:
        used, one = struct.unpack_from("<I", b, 32)[0], 4
    if bit <= 8:
        used = used or 1 << bit
    at = 14 + n + used * one + (12 if comp == 3 and n == 40 else 0)
    return b"BM" + struct.pack("<IHHI", 14 + len(b), 0, 0, at) + b


def font_at(face, size, bold):
    from .layout import _files, font_file
    L = [font_file(face)] if face else []
    L += [(p, 0) for p in (_files().get(n) for n in (("malgunbd.ttf",) if bold else ()) + ALT) if p]
    for at in L:
        if at:
            try:
                return ImageFont.truetype(at[0], max(1, round(size)), index=at[1])
            except OSError:
                pass
    return ImageFont.load_default(max(1, round(size)))


class Draw:
    """펜 · 붓 · 글꼴을 기억하며 그림"""

    def __init__(self, w, h):
        k = LONG / max(w, h, 1e-6)
        self.W, self.H = max(1, round(w * k)) * SS, max(1, round(h * k)) * SS
        if self.W * self.H > 80_000_000:
            raise ValueError("너무 긴 그림")
        self.g = Image.new("RGB", (self.W, self.H), "white")
        self.d = ImageDraw.Draw(self.g)
        self.pen, self.brush, self.font = ("s", 0, (0, 0, 0)), (255, 255, 255), None
        self.ink, self.paper, self.opaque, self.align, self.pos, self.rop, self.odd = (0, 0, 0), (255, 255, 255), True, 0, (0, 0), 13, True
        self.stack, self.objs = [], {}

    KEEP = ("pen", "brush", "font", "ink", "paper", "opaque", "align", "pos", "rop", "odd")

    def im(self):
        return self.g.resize((self.W // SS, self.H // SS), Image.LANCZOS)

    def at(self, x, y):                                                # 이어받은 것이 정함: 자료의 자리 → 그림의 자리
        raise NotImplementedError

    def far(self, v):
        """길이"""
        (a, b), (c, d) = self.at(0, 0), self.at(v, 0)
        return math.hypot(c - a, d - b)

    def save(self):
        self.stack.append({k: getattr(self, k) for k in self.KEEP})

    def back(self, n):
        n = n if n < 0 else n - len(self.stack) - 1
        for _ in range(min(-n, len(self.stack))):
            self.__dict__.update(self.stack.pop())

    def use(self, o):
        if o and o[0] in ("pen", "brush", "font"):
            setattr(self, o[0], o[1])

    def line(self, P):
        if self.pen and self.rop != 11 and P:
            s, w, c = self.pen
            w = max(SS, round(w))
            if len(P) == 1 or len(P) == 2 and P[0] == P[1]:
                x, y = P[0]
                self.d.rectangle([x, y, x + w - 1, y + w - 1], fill=c)
            elif s == "s":
                self.d.line(P, fill=c, width=w, joint="curve" if w > 2 * SS else None)
            else:
                self.dash(P, c, w, {"-": (9, 4), ".": (2, 3), "-.": (9, 3, 2, 3), "-..": (9, 3, 2, 3, 2, 3)}[s])

    def dash(self, P, c, w, L):
        k = max(w, 2 * SS)
        L = [x * k for x in L]
        i, left = 0, L[0]
        for (a, b), (x, y) in zip(P, P[1:]):
            n, t = math.hypot(x - a, y - b), 0
            while n - t > 1e-6:
                s = min(left, n - t)
                if i % 2 == 0:
                    self.d.line([(a + (x - a) * t / n, b + (y - b) * t / n), (a + (x - a) * (t + s) / n, b + (y - b) * (t + s) / n)], fill=c, width=w)
                t, left = t + s, left - s
                if left <= 1e-6:
                    i = (i + 1) % len(L)
                    left = L[i]

    def area(self, Ps, line=True):
        """닫힌 모양들을 한꺼번에 (겹친 곳은 비움)"""
        Ps = [P for P in Ps if len(P) > 1]
        if self.brush is not None and self.rop != 11 and Ps:
            f = self.brush
            if len(Ps) == 1 and isinstance(f[0], int):
                self.d.polygon(Ps[0], fill=f)
            else:
                X, Y = [x for P in Ps for x, _ in P], [y for P in Ps for _, y in P]
                a, b = max(0, math.floor(min(X))), max(0, math.floor(min(Y)))
                c, e = min(self.W, math.ceil(max(X)) + 1), min(self.H, math.ceil(max(Y)) + 1)
                if c > a and e > b:
                    m = Image.new("1", (c - a, e - b))
                    for P in Ps:
                        n = Image.new("1", m.size)
                        ImageDraw.Draw(n).polygon([(x - a, y - b) for x, y in P], fill=1)
                        m = ImageChops.logical_xor(m, n) if self.odd else ImageChops.logical_or(m, n)
                    self.g.paste(self.fill(f, m.size, a, b), (a, b), m)
        if line:
            for P in Ps:
                self.line(P + P[:1])

    def fill(self, f, size, a, b):
        """단색 또는 빗금 ("h", 종류, 색) 의 바탕"""
        if isinstance(f[0], int):
            return Image.new("RGB", size, f)
        g = Image.new("RGB", size, self.paper if self.opaque else "white")
        d, n, (w, h) = ImageDraw.Draw(g), 8 * SS, size
        for i in range(-(h // n + 2), (w + h) // n + 2):
            x = i * n - a % n
            if f[1] in (1, 4):
                d.line([(x, 0), (x, h)], fill=f[2], width=SS)
            if f[1] in (0, 4):
                d.line([(0, i * n - b % n), (w, i * n - b % n)], fill=f[2], width=SS)
            if f[1] in (2, 5):
                d.line([(x, 0), (x + h, h)], fill=f[2], width=SS)
            if f[1] in (3, 5):
                d.line([(x, 0), (x - h, h)], fill=f[2], width=SS)
        return g

    def box(self, a, b, c, d):
        (x, y), (u, v) = self.at(a, b), self.at(c, d)
        return min(x, u), min(y, v), max(x, u), max(y, v)

    def rect(self, a, b, c, d):
        self.area([[self.at(a, b), self.at(c, b), self.at(c, d), self.at(a, d)]])

    def oval(self, a, b, c, d, s=None, e=None, how="arc"):
        """타원 · 호.  s · e = 시작 · 끝 쪽을 가리키는 점 (시계 반대 방향)"""
        x, y, u, v = self.box(a, b, c, d)
        cx, cy, rx, ry = (x + u) / 2, (y + v) / 2, max((u - x) / 2, .5), max((v - y) / 2, .5)
        f, t = 0, 2 * math.pi
        if s:
            f, t = (math.atan2(-(p[1] - cy) / ry, (p[0] - cx) / rx) for p in (self.at(*s), self.at(*e)))
            t += 2 * math.pi if t <= f else 0
        P = [(cx + rx * math.cos(f + (t - f) * i / 90), cy - ry * math.sin(f + (t - f) * i / 90)) for i in range(91)]
        if s and how == "arc":
            self.line(P)
        else:
            self.area([P + ([(cx, cy)] if how == "pie" else [])])

    def bitmap(self, b, x, y, w, h, src=None, rop=0xCC0020):
        """DIB 를 (x, y, w, h) 자리에.   src = 그림에서 쓸 부분"""
        im = Image.open(io.BytesIO(dib(b))).convert("RGB")
        if src and src[2] and src[3]:
            sx, sy, sw, sh = src
            sx, sw = (sx + sw, -sw) if sw < 0 else (sx, sw)
            sy, sh = (sy + sh, -sh) if sh < 0 else (sy, sh)
            if (sx, sy, sw, sh) != (0, 0, *im.size) and sx >= 0 and sy >= 0 and sx + sw <= im.width and sy + sh <= im.height:
                im = im.crop((sx, im.height - sy - sh, sx + sw, im.height - sy) if struct.unpack_from("<i", b, 8)[0] > 0 and self.low else (sx, sy, sx + sw, sy + sh))
        (a, c), (u, v) = self.at(x, y), self.at(x + w, y + h)
        if u < a:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if v < c:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
        a, u, c, v = round(min(a, u)), round(max(a, u)), round(min(c, v)), round(max(c, v))
        if u - a > 4 * self.W or v - c > 4 * self.H:
            raise ValueError("너무 큰 그림")
        im = im.resize((max(1, u - a), max(1, v - c)), Image.BILINEAR)
        if rop in (0x8800C6, 0xEE0086, 0x660046):
            under = self.g.crop((a, c, a + im.width, c + im.height))
            im = {0x8800C6: ImageChops.darker, 0xEE0086: ImageChops.lighter, 0x660046: ImageChops.difference}[rop](under, im)
        self.g.paste(im, (a, c))

    low = False                                                        # src 의 y 를 아래부터 세는가

    def pat(self, x, y, w, h, rop):
        """자리를 한 색으로"""
        c = {0x42: (0, 0, 0), 0xFF0062: (255, 255, 255), 0xF00021: self.brush}.get(rop)
        if c and isinstance(c[0], int):
            self.d.rectangle(self.box(x, y, x + w, y + h), fill=c)

    def text(self, x, y, s, dx=None, rect=None):
        """글.  dx = 글자마다의 너비"""
        h, turn, bold, face, line = self.font or (self.far(12), 0, False, "", False)
        if rect:
            self.d.rectangle(self.box(*rect), fill=self.paper)
        s = s.replace("\0", "")
        if face.lower().startswith("wingdings"):
            s, face = "".join(WING.get(chr(ord(z) & 255), z) for z in s), ""
        if not s.strip() or h < 1 or h > 4000:
            return
        f = font_at(face, h, bold)
        up, down = f.getmetrics()
        adv = [self.far(v) for v in dx[:len(s)]] if dx and len(dx) >= len(s) else None
        w = sum(adv) if adv else f.getlength(s)
        m = Image.new("L", (math.ceil(w + h) + 2, up + down + 2))
        d = ImageDraw.Draw(m)
        if adv:
            at = 0
            for z, v in zip(s, adv):
                d.text((at, 0), z, fill=255, font=f)
                at += v
        else:
            d.text((0, 0), s, fill=255, font=f)
        if line:
            d.line([(0, up + 2), (w, up + 2)], fill=255, width=max(1, round(h / 14)))
        if self.align & 1:
            x, y = self.pos
        px, py = self.at(x, y)
        ox = {2: w, 6: w / 2}.get(self.align & 6, 0)
        oy = {8: up + down, 24: up}.get(self.align & 24, 0)
        a = math.radians(turn)
        if turn % 360:                                                 # 기준점을 가운데 두고 돌림
            R = math.ceil(math.hypot(m.width, m.height)) + 2
            big = Image.new("L", (2 * R, 2 * R))
            big.paste(m, (round(R - ox), round(R - oy)))
            m, px, py = big.rotate(turn, Image.BILINEAR, center=(R, R)), px - R, py - R
        else:
            px, py = px - ox, py - oy
        if self.opaque and not rect and not turn % 360:
            self.d.rectangle([px, py, px + w, py + up + down], fill=self.paper)
        self.g.paste(self.ink, (round(px), round(py)), m)
        if self.align & 1 and adv:
            n = sum(dx[:len(s)])
            self.pos = self.pos[0] + n * math.cos(a), self.pos[1] - n * math.sin(a)


WING = dict(zip("lmnopqrstuvwxz§¨ØÙÚÛÜßàáâèðüûþý", "●❍■□□❑❒⬧⧫◆❖⬥⌧⌘▪□➢➤➤➤➤←→↑↓➔⇨✓✗☑☒"))        # 윙딩 글꼴의 그림 글자


def spell(b, charset):
    return b.decode({129: "cp949", 128: "cp932", 134: "gbk", 136: "big5", 130: "johab", 204: "cp1251"}.get(charset, "cp1252" if charset not in (1, 0) or b.isascii() else "cp949"), "replace")


PEN = {0: "s", 1: "-", 2: ".", 3: "-.", 4: "-..", 6: "s"}


class Wmf(Draw):
    def __init__(self, b):
        k = 22 if b[:4] == b"\xd7\xcd\xc6\x9a" else 0
        b, size = b[k:], struct.unpack_from("<4h", b, 6) if k else None
        R, at = [], 18
        while at + 6 <= len(b):
            n, f = struct.unpack_from("<IH", b, at)
            if n < 3 or not f:
                break
            R.append((f, b[at + 6:at + 2 * n]))
            at += 2 * n
        ext = [struct.unpack_from("<2h", d)[::-1] for f, d in R if f == 0x020C]
        ext = ext[-1] if ext else (size[2] - size[0], size[3] - size[1]) if size else (1000, 1000)
        box = (size[2] - size[0], size[3] - size[1]) if size and size[2] != size[0] and size[3] != size[1] else ext
        self.org, self.ext, self.view, self.pal, self.charset = ((size[0], size[1]) if size else (0, 0)), ext, (0, 0), [], 1
        super().__init__(abs(box[0]), abs(box[1]))
        for f, d in R:
            g = getattr(self, f"r{f:04x}", None)
            if g:
                try:
                    g(d)
                except (struct.error, IndexError):                     # 잘못 적힌 줄 하나는 건너뜀
                    pass

    KEEP = Draw.KEEP + ("org", "ext", "charset")

    def at(self, x, y):
        return (x - self.org[0]) / (self.ext[0] or 1) * self.W, (y - self.org[1]) / (self.ext[1] or 1) * self.H

    def rgb(self, d, i=0):
        r, g, b, k = d[i:i + 4]
        if k == 1:
            n = r | g << 8
            return self.pal[n] if n < len(self.pal) else (0, 0, 0)
        return r, g, b

    def pts(self, d, i, n):
        v = struct.unpack_from(f"<{2 * n}h", d, i)
        return [self.at(x, y) for x, y in zip(v[::2], v[1::2])]

    def put(self, o):
        i = 0
        while i in self.objs:
            i += 1
        self.objs[i] = o

    # 자리 · 상태
    def r020b(self, d): self.org = struct.unpack_from("<2h", d)[::-1]
    def r020c(self, d): self.ext = struct.unpack_from("<2h", d)[::-1]
    def r001e(self, d): self.save()
    def r0127(self, d): self.back(struct.unpack_from("<h", d)[0])
    def r0209(self, d): self.ink = self.rgb(d)
    def r0201(self, d): self.paper = self.rgb(d)
    def r0102(self, d): self.opaque = d[0] == 2
    def r0104(self, d): self.rop = d[0]
    def r0106(self, d): self.odd = d[0] != 2
    def r012e(self, d): self.align = d[0]

    # 펜 · 붓 · 글꼴
    def r02fa(self, d):
        s, w = struct.unpack_from("<Hh", d)
        self.put(("pen", None if s & 15 == 5 else (PEN.get(s & 15, "s"), self.far(abs(w)), self.rgb(d, 6))))

    def r02fc(self, d):
        s, h = struct.unpack_from("<H", d)[0], struct.unpack_from("<H", d, 6)[0]
        self.put(("brush", None if s == 1 else ("h", h, self.rgb(d, 2)) if s == 2 else self.rgb(d, 2)))

    def r02fb(self, d):
        h, _, turn, _, wt = struct.unpack_from("<5h", d)
        face = d[18:50].split(b"\0")[0]
        face = face.decode("cp949", "replace") if not face.isascii() else face.decode()
        (a, b), (c, e) = self.at(0, 0), self.at(0, abs(h) or 12)
        px = math.hypot(c - a, e - b) * (1 if h < 0 else .85)            # + 는 줄 높이, - 는 글자 크기
        self.put(("font", (px, turn / 10, wt > 500, face, bool(d[11])), d[13]))

    def _other(self, d): self.put(None)
    r01f9 = r0142 = r06ff = _other

    def r00f7(self, d):
        n = struct.unpack_from("<H", d, 2)[0]
        self.put(("pal", [tuple(d[4 + 4 * i:7 + 4 * i]) for i in range(n)]))

    def r0234(self, d):
        o = self.objs.get(struct.unpack_from("<H", d)[0])
        if o and o[0] == "pal":
            self.pal = o[1]

    def r012d(self, d):
        o = self.objs.get(struct.unpack_from("<H", d)[0])
        self.use(o)
        if o and o[0] == "font":
            self.charset = o[2]

    def r01f0(self, d): self.objs.pop(struct.unpack_from("<H", d)[0], None)

    # 선 · 면
    def r0214(self, d): self.pos = struct.unpack_from("<2h", d)[::-1]

    def r0213(self, d):
        p = struct.unpack_from("<2h", d)[::-1]
        self.line([self.at(*self.pos), self.at(*p)])
        self.pos = p

    def r0325(self, d): self.line(self.pts(d, 2, struct.unpack_from("<h", d)[0]))
    def r0324(self, d): self.area([self.pts(d, 2, struct.unpack_from("<h", d)[0])])

    def r0538(self, d):
        n = struct.unpack_from("<H", d)[0]
        i, L = 2 + 2 * n, []
        for k in struct.unpack_from(f"<{n}H", d, 2):
            L.append(self.pts(d, i, k))
            i += 4 * k
        self.area(L)

    def r041b(self, d): self.rect(*struct.unpack_from("<4h", d)[::-1])
    def r061c(self, d): self.rect(*struct.unpack_from("<6h", d)[:1:-1])
    def r0418(self, d): self.oval(*struct.unpack_from("<4h", d)[::-1])

    def _arc(self, d, how):
        ye, xe, ys, xs, b, r, t, l = struct.unpack_from("<8h", d)
        self.oval(l, t, r, b, (xs, ys), (xe, ye), how)

    def r0817(self, d): self._arc(d, "arc")
    def r081a(self, d): self._arc(d, "pie")
    def r0830(self, d): self._arc(d, "chord")

    def r041f(self, d):
        y, x = struct.unpack_from("<2h", d, 4)
        a, b = self.at(x, y)
        self.d.rectangle([a, b, a + SS - 1, b + SS - 1], fill=self.rgb(d))

    # 그림
    def r061d(self, d):
        rop, h, w, y, x = struct.unpack_from("<I4h", d)
        self.pat(x, y, w, h, rop)

    def r0b41(self, d):
        rop, sh, sw, sy, sx, h, w, y, x = struct.unpack_from("<I8h", d)
        self.bitmap(d[20:], x, y, w, h, (sx, sy, sw, sh), rop)

    def r0f43(self, d):
        rop, _, sh, sw, sy, sx, h, w, y, x = struct.unpack_from("<IH8h", d)
        self.bitmap(d[22:], x, y, w, h, (sx, sy, sw, sh), rop)

    def r0940(self, d):
        rop, sy, sx, h, w, y, x = struct.unpack_from("<I6h", d)
        if len(d) > 40:
            self.bitmap(d[16:], x, y, w, h, (sx, sy, w, h), rop)
        else:                                                          # 그림 없이 색만
            h, w, y, x = struct.unpack_from("<4h", d, 10)
            self.pat(x, y, w, h, rop)

    # 글
    def r0a32(self, d):
        y, x, n, o = struct.unpack_from("<hhhH", d)
        i, rect = 8, None
        if o & 6:
            rect, i = struct.unpack_from("<4h", d, 8), 16
        s, i = d[i:i + n], i + n + n % 2
        dx = struct.unpack_from(f"<{n}h", d, i) if len(d) >= i + 2 * n else None
        z = spell(s, self.charset)
        if dx and len(z) != n:                                         # 한글은 두 바이트의 너비를 더함
            L, k = [], 0
            for c in z:
                m = len(c.encode("cp949", "replace"))
                L.append(sum(dx[k:k + m]))
                k += m
            dx = L
        self.text(x, y, z, dx, rect if o & 2 else None)

    def r0521(self, d):
        n = struct.unpack_from("<h", d)[0]
        y, x = struct.unpack_from("<2h", d, 2 + n + n % 2)
        self.text(x, y, spell(d[2:2 + n], self.charset))


STOCK = {0: ("brush", (255, 255, 255)), 1: ("brush", (192, 192, 192)), 2: ("brush", (128, 128, 128)), 3: ("brush", (64, 64, 64)), 4: ("brush", (0, 0, 0)), 5: ("brush", None),
         6: ("pen", ("s", 0, (255, 255, 255))), 7: ("pen", ("s", 0, (0, 0, 0))), 8: ("pen", None)}


class Emf(Draw):
    low = True

    def __init__(self, b):
        R, at = [], 0
        while at + 8 <= len(b):
            t, n = struct.unpack_from("<II", b, at)
            if n < 8 or t == 14:
                break
            R.append((t, b[at + 8:at + n]))
            at += n
        h = R[0][1]
        bound, frame = struct.unpack_from("<4i", h), struct.unpack_from("<4i", h, 16)
        dev, mm = struct.unpack_from("<2i", h, 64), struct.unpack_from("<2i", h, 72)
        k = [dev[i] / mm[i] / 100 if mm[i] else 1 for i in (0, 1)]
        box = [frame[i] * k[i % 2] for i in range(4)]
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            box = [*bound[:2], bound[2] + 1, bound[3] + 1]
        self.frame, self.worg, self.wext, self.vorg, self.vext, self.M, self.mode = box, (0, 0), (1, 1), (0, 0), (1, 1), (1, 0, 0, 1, 0, 0), 1
        self.path, self.on = [], False
        super().__init__(box[2] - box[0], box[3] - box[1])
        for t, d in R[1:]:
            g = getattr(self, f"e{t}", None)
            if g:
                try:
                    g(d)
                except (struct.error, IndexError):
                    pass

    KEEP = Draw.KEEP + ("worg", "wext", "vorg", "vext", "M", "mode")

    def at(self, x, y):
        a, b, c, d, e, f = self.M
        x, y = a * x + c * y + e, b * x + d * y + f
        if self.mode in (7, 8):
            x, y = ((v - self.worg[i]) * self.vext[i] / (self.wext[i] or 1) + self.vorg[i] for i, v in enumerate((x, y)))
        l, t, r, u = self.frame
        return (x - l) / (r - l) * self.W, (y - t) / (u - t) * self.H

    @staticmethod
    def rgb(d, i):
        return tuple(d[i:i + 3])

    def pts(self, d, i, n, short):
        v = struct.unpack_from(f"<{2 * n}{'h' if short else 'i'}", d, i)
        return list(zip(v[::2], v[1::2]))

    def go(self, P, new=True, shut=False):
        """선 (경로를 모으는 중이면 모음)"""
        Q = [self.at(*p) for p in P]
        if self.on:
            if new or not self.path:
                self.path.append(Q)
            else:
                self.path[-1] += Q[1:]
        elif shut:
            self.area([Q])
        else:
            self.line(Q)

    @staticmethod
    def curve(P):
        out = P[:1]
        for i in range(0, len(P) - 3, 3):
            a, b, c, d = P[i:i + 4]
            out += [tuple((1 - t) ** 3 * a[j] + 3 * (1 - t) ** 2 * t * b[j] + 3 * (1 - t) * t * t * c[j] + t ** 3 * d[j] for j in (0, 1)) for t in (k / 16 for k in range(1, 17))]
        return out

    # 자리 · 상태
    def e9(self, d): self.wext = struct.unpack_from("<2i", d)
    def e10(self, d): self.worg = struct.unpack_from("<2i", d)
    def e11(self, d): self.vext = struct.unpack_from("<2i", d)
    def e12(self, d): self.vorg = struct.unpack_from("<2i", d)
    def e17(self, d): self.mode = d[0]
    def e18(self, d): self.opaque = d[0] == 2
    def e19(self, d): self.odd = d[0] != 2
    def e20(self, d): self.rop = d[0]
    def e22(self, d): self.align = d[0]
    def e24(self, d): self.ink = self.rgb(d, 0)
    def e25(self, d): self.paper = self.rgb(d, 0)
    def e33(self, d): self.save()
    def e34(self, d): self.back(struct.unpack_from("<i", d)[0])
    def e35(self, d): self.M = struct.unpack_from("<6f", d)

    def e36(self, d):
        N, how = struct.unpack_from("<6f", d), struct.unpack_from("<I", d, 24)[0]
        if how == 1:
            self.M = (1, 0, 0, 1, 0, 0)
        elif how == 4:
            self.M = N
        else:
            a, b = (N, self.M) if how == 2 else (self.M, N)
            self.M = (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
                      a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])

    # 펜 · 붓 · 글꼴
    def e38(self, d):
        i, s, w = struct.unpack_from("<IIi", d)
        self.objs[i] = ("pen", None if s & 15 == 5 else (PEN.get(s & 15, "s"), self.far(w), self.rgb(d, 16)))

    def e95(self, d):
        i, _, _, _, _, s, w, bs = struct.unpack_from("<8I", d)
        self.objs[i] = ("pen", None if s & 15 == 5 or bs == 1 else (PEN.get(s & 15, "s"), self.far(w) if s & 0x10000 else w, self.rgb(d, 32)))

    def e39(self, d):
        i, s = struct.unpack_from("<II", d)
        self.objs[i] = ("brush", None if s == 1 else ("h", struct.unpack_from("<I", d, 12)[0], self.rgb(d, 8)) if s == 2 else self.rgb(d, 8))

    def e82(self, d):
        i, h, _, turn, _, wt = struct.unpack_from("<Iiiiii", d)
        face = d[32:96].decode("utf-16-le", "replace").split("\0")[0]
        (a, b), (c, e) = self.at(0, 0), self.at(0, abs(h) or 12)
        self.objs[i] = ("font", (math.hypot(c - a, e - b) * (1 if h < 0 else .85), turn / 10, wt > 500, face, bool(d[25])))

    def e37(self, d):
        i = struct.unpack_from("<I", d)[0]
        self.use(STOCK.get(i & 0xFFFF) if i >> 31 else self.objs.get(i))

    def e40(self, d): self.objs.pop(struct.unpack_from("<I", d)[0], None)

    # 선 · 면
    def e27(self, d):
        self.pos = struct.unpack_from("<2i", d)
        if self.on:
            self.path.append([self.at(*self.pos)])

    def e54(self, d):
        p = struct.unpack_from("<2i", d)
        self.go([self.pos, p], False)
        self.pos = p

    def _poly(self, d, short, shut=False, to=False, bend=False):
        P = self.pts(d, 20, struct.unpack_from("<I", d, 16)[0], short)
        P = [self.pos] + P if to else P
        self.go(self.curve(P) if bend else P, not to, shut)
        if to:
            self.pos = P[-1]

    def e2(self, d): self._poly(d, False, bend=True)
    def e3(self, d): self._poly(d, False, True)
    def e4(self, d): self._poly(d, False)
    def e5(self, d): self._poly(d, False, to=True, bend=True)
    def e6(self, d): self._poly(d, False, to=True)
    def e85(self, d): self._poly(d, True, bend=True)
    def e86(self, d): self._poly(d, True, True)
    def e87(self, d): self._poly(d, True)
    def e88(self, d): self._poly(d, True, to=True, bend=True)
    def e89(self, d): self._poly(d, True, to=True)

    def _many(self, d, short, shut):
        n = struct.unpack_from("<I", d, 16)[0]
        i, L = 24 + 4 * n, []
        for k in struct.unpack_from(f"<{n}I", d, 24):
            L.append([self.at(*p) for p in self.pts(d, i, k, short)])
            i += k * (4 if short else 8)
        if self.on:
            self.path += L
        elif shut:
            self.area(L)
        else:
            for P in L:
                self.line(P)

    def e7(self, d): self._many(d, False, False)
    def e8(self, d): self._many(d, False, True)
    def e90(self, d): self._many(d, True, False)
    def e91(self, d): self._many(d, True, True)
    def e42(self, d): self.oval(*struct.unpack_from("<4i", d))
    def e43(self, d): self.rect(*struct.unpack_from("<4i", d))
    def e44(self, d): self.rect(*struct.unpack_from("<4i", d))

    def _arc(self, d, how):
        v = struct.unpack_from("<8i", d)
        self.oval(*v[:4], v[4:6], v[6:8], how)

    def e45(self, d): self._arc(d, "arc")
    def e46(self, d): self._arc(d, "chord")
    def e47(self, d): self._arc(d, "pie")
    def e59(self, d): self.path, self.on = [], True
    def e60(self, d): self.on = False

    def e61(self, d):
        if self.path:
            self.path[-1].append(self.path[-1][0])

    def e62(self, d): self._done(True, False)
    def e63(self, d): self._done(True, True)
    def e64(self, d): self._done(False, True)

    def _done(self, fill, line):
        if fill:
            self.area(self.path, False)
        if line:
            for P in self.path:
                self.line(P)
        self.path = []

    # 그림 · 글
    def e76(self, d):
        x, y, w, h, rop, sx, sy = struct.unpack_from("<4iI2i", d, 16)
        at, n = struct.unpack_from("<I", d, 76)[0], struct.unpack_from("<I", d, 80)[0]
        if at and n:
            self._dib(d, at, n, 84, x, y, w, h, (sx, sy, w, h), rop)
        else:
            self.pat(x, y, w, h, rop)

    def e77(self, d):
        x, y, w, h, rop, sx, sy = struct.unpack_from("<4iI2i", d, 16)
        at, n = struct.unpack_from("<I", d, 76)[0], struct.unpack_from("<I", d, 80)[0]
        if at and n:
            self._dib(d, at, n, 84, x, y, w, h, (sx, sy, *struct.unpack_from("<2i", d, 92)), rop)
        else:
            self.pat(x, y, w, h, rop)

    def e81(self, d):
        x, y, sx, sy, sw, sh, at, n = struct.unpack_from("<6i2I", d, 16)
        rop, w, h = struct.unpack_from("<I2i", d, 60)
        self._dib(d, at, n, 48, x, y, w, h, (sx, sy, sw, sh), rop)

    def _dib(self, d, at, n, k, x, y, w, h, src, rop):
        bits, m = struct.unpack_from("<2I", d, k)
        self.bitmap(d[at - 8:at - 8 + n] + d[bits - 8:bits - 8 + m], x, y, w, h, src, rop)

    def e84(self, d):
        x, y, n, at, o = struct.unpack_from("<2i3I", d, 28)
        s = d[at - 8:at - 8 + 2 * n].decode("utf-16-le", "replace")
        rect, k = struct.unpack_from("<4i", d, 48), struct.unpack_from("<I", d, 64)[0]
        dx = struct.unpack_from(f"<{n}I", d, k - 8) if k and len(d) >= k - 8 + 4 * n else None
        self.text(x, y, s, dx, rect if o & 2 else None)
