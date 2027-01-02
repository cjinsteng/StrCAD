# -*- coding: utf-8 -*-
"""장 하나를 화면에서 고치기

E = Edit(파일, 그림 주소의 앞부분)
E.do({"op": …}) → 새로 놓을 커서 자리 등        E.view(rev) → 화면에 보낼 것 (rev 뒤에 바뀐 문단만)        E.save()
문단 번호 "12/5" = 맨 바깥 문단(Block) 12 안의 5번째 문단 (0 = 그 문단, 1부터 = 표의 칸 안)
Block 은 바꾸지 않고 새것으로 갈아 끼움 → 되돌리기는 예전 목록(blocks)으로 돌아가기만 하면 됨
새 일을 더하려면 op_이름(self, q) 를 만들면 됨 (맨 앞에 _ 가 없는 것만 화면에서 부를 수 있음)

줄과 쪽(layout.py): 손대지 않은 곳은 한글이 저장한 자리 그대로, 고친 문단과 그 때문에 밀린 곳(self.stale)은 한글의 규칙으로 다시 계산.  저장할 때 그곳의 줄 배치는 지움 → 한글이 열 때 다시 계산
"""
import copy
import io
import os
import re
import threading
import time
from typing import NamedTuple

from inspection_report.draft import DraftError
from lxml import etree
from PIL import Image

from . import table as TB
from . import metafile
from .hwpx_tpl import HC, HH, HP, Hwpx, TplError, _addr, _int, _parse, mend
from .outline import CH, H1, LINE, heads, join, renum, retext
from .paper import Look, atoms, build, name, text

KEEPERS = ("secPr", "ctrl")
XML = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
OBJ = "\ufffc"
GAP = 14                                                               # 화면에서 종이와 종이 사이(px) = web/edit.css 의 .sheet margin
SHOW = {"image/jpeg", "image/png", "image/gif", "image/bmp"}


class EditError(DraftError):
    """화면에 그대로 보여 줄 글"""


class Block(NamedTuple):
    id: int
    sec: str
    el: object
    orig: object = None                                                # 파일에 있던 문단 (새로 넣은 것이면 None)
    seq: int = -1                                                      # 파일에서 몇 번째였나


class Edit:
    def __init__(self, path, src="/img?f="):
        self.path, self.lock, self.src = path, threading.RLock(), src
        self.load()

    # ---------------------------------------------- 파일
    def load(self):
        mend(self.path)
        try:
            self.H = H = Hwpx(self.path)
            H.recall(self.path)
        except TplError as e:
            raise EditError(str(e)) from None
        self.files = {n: b for n, b, _ in H.files}
        self.head = _parse(self.files["Contents/header.xml"])
        self.look = Look(self.files, self.head)
        self.look.src = self.src
        self.blocks, self.nid, self.body = [], 0, {}
        for s, root in H.secs.items():
            L = root.findall(f"{HP}p")
            self.body[s] = H._body(L[0])
            for p in L:
                self.nid += 1
                self.blocks.append(Block(self.nid, s, p, p, self.nid))
        self.past, self.next, self.rev, self.sent, self.css_rev = [], [], 1, {}, 1
        self.hidden = {b.id for b in self.blocks}
        self._txt, self._html, self._var, self.thumbs, self._pages = {}, {}, {}, {}, (None,)
        self._was = {}
        self.tx, self.dirty, self.saved, self.back = None, False, time.strftime("%Y-%m-%d %H:%M"), set()
        self.stat = self._stat()

    def _stat(self):
        st = os.stat(self.path)
        return st.st_size, st.st_mtime_ns

    def outside(self):
        """한글 같은 다른 프로그램이 이 파일을 바꿨는가"""
        try:
            return self._stat() != self.stat
        except OSError:
            return False

    def root(self, s, el=None):
        """구역 하나를 다시 짬.  어림한 곳의 줄 배치는 지우고, 글이 늘어난 칸의 높이를 맞춤"""
        old = self.H.secs[s]
        new = etree.Element(old.tag, old.attrib, nsmap=old.nsmap)
        for b in self.blocks:
            if b.sec != s:
                continue
            p = copy.deepcopy(b.el)
            p.tail = None
            if b.el is not b.orig:
                for tb, was in zip(p.iter(f"{HP}tbl"), b.el.iter(f"{HP}tbl")):
                    TB.resize(tb, H=self.look.lay.rows(was))
            if b.id in self.stale:
                for x in p.findall(f"{HP}linesegarray"):
                    p.remove(x)
            new.append(p)
        for x in old:
            if x.tag != f"{HP}p":
                new.append(copy.deepcopy(x))
        return new

    def doc(self):
        """지금 내용의 Hwpx (검사 · 저장에 씀)"""
        self.pages()
        H = copy.copy(self.H)
        H.moved = False
        H.secs = {s: self.root(s) for s in self.H.secs}
        self.files["Contents/header.xml"] = XML + etree.tostring(self.head, encoding="UTF-8", xml_declaration=False) if self._var else self.files["Contents/header.xml"]
        had = {n for n, _, _ in self.H.files}
        H.files = [(n, self.files[n], how) for n, _, how in self.H.files] + [(n, b, 8) for n, b in self.files.items() if n not in had]
        return H

    def save(self):
        """고친 것을 파일에.  한글이 열어 놓고 있으면 EditError"""
        with self.lock:
            if not self.dirty:
                return
            if self.outside():
                raise EditError("이 파일이 한글에서도 바뀌었습니다. 이 창에서 고친 것은 아직 저장되지 않았습니다.")
            try:
                self.doc().bare(self.path)
            except OSError:
                raise EditError("파일을 저장하지 못했습니다. 한글에서 이 파일을 열어 두었으면 닫아 주세요.") from None
            self.dirty, self.stat, self.saved = False, self._stat(), time.strftime("%Y-%m-%d %H:%M")

    # ---------------------------------------------- 문단 찾기
    def at(self, bid):
        i = next((i for i, b in enumerate(self.blocks) if b.id == bid), None)
        if i is None:
            raise EditError("그 자리가 없어졌습니다. 다시 눌러 주세요.")
        return i

    @staticmethod
    def pid(p):
        try:
            a, b = str(p).split("/")
            return int(a), int(b)
        except ValueError:
            raise EditError("먼저 종이의 글을 눌러 주세요.") from None

    def el(self, bid):
        """고칠 문단 (이번 일에서 처음이면 하나 떠서)"""
        if bid not in self.tx:
            self.tx[bid] = copy.deepcopy(self.blocks[self.at(bid)].el)
        return self.tx[bid]

    def p(self, pid, write=True):
        bid, n = self.pid(pid)
        top = self.el(bid) if write else (self.tx or {}).get(bid, None)
        top = self.blocks[self.at(bid)].el if top is None else top
        L = list(top.iter(f"{HP}p"))
        if n >= len(L):
            raise EditError("그 자리가 없어졌습니다. 다시 눌러 주세요.")
        return L[n]

    def where(self, bid, p):
        return f"{bid}/{list(self.el(bid).iter(f'{HP}p')).index(p)}"

    def text(self, b):
        """맨 바깥 문단의 글 (표는 뺌)"""
        if b.el not in self._txt:
            self._txt[b.el] = text(b.el)
        return self._txt[b.el]

    def heads(self):
        return heads([self.text(b) for b in self.blocks])

    # ---------------------------------------------- 하기 · 되돌리기
    def do(self, q):
        op = str(q.get("op") or "")
        fn = getattr(self, "op_" + op, None)
        if fn is None:
            raise EditError("모르는 명령입니다.")
        return self.run(lambda: fn(q), f"{op}:{q['c']}" if q.get("c") else None, typed=op == "text" and len(q.get("paras") or []) == 1)

    def run(self, fn, key=None, typed=False):
        """fn 을 하고 바뀐 것을 되돌리기에 쌓음.  key 가 앞의 것과 같으면 되돌리기 한 번으로 묶음"""
        with self.lock:
            old, self.tx, self._plain = self.blocks, {}, False
            self.blocks = list(old)
            try:
                got = fn()
                self._close()
                if not self._plain:
                    self._titles(old, typed)
                self._close()
                self._dots(old)
                self._close()
            except TB.TableError as e:
                self.blocks = old
                raise EditError(str(e)) from None
            except BaseException:
                self.blocks = old
                raise
            finally:
                self.tx = None
            if len(old) == len(self.blocks) and all(a.id == b.id and a.el is b.el for a, b in zip(old, self.blocks)):
                self.blocks = old
                return got
            if not (key and self.past and self.past[-1][1] == key):
                self.past.append((old, key))
                del self.past[:-200]
            self.next = []
            self._mark(old)
            return got

    def _close(self):
        for bid, el in self.tx.items():
            for p in el.iter(f"{HP}p"):                                # 안의 글이 바뀌었으면 그것이 든 표 · 도형의 문단도 다시 놓음
                if p.find(f"{HP}linesegarray") is None:
                    TB.loosen(p.getparent())
            i = next((i for i, b in enumerate(self.blocks) if b.id == bid), None)
            if i is not None:
                if el.find(f"{HP}run/{HP}t/{HP}tab") is not None and el.find(f"{HP}linesegarray") is None:
                    self.look.lay.stretch(el, self.body[self.blocks[i].sec][0])
                self.blocks[i] = self.blocks[i]._replace(el=el)
        self.tx = {}

    def _mark(self, old):
        was = {b.id: b.el for b in old}
        self.rev += 1
        for b in self.blocks:
            if was.get(b.id) is not b.el:
                self.sent[b.id] = self.rev
        self.dirty = True

    def step(self, undo):
        with self.lock:
            a, b = (self.past, self.next) if undo else (self.next, self.past)
            if not a:
                return
            L, key = a.pop()
            b.append((self.blocks, key))
            old, self.blocks = self.blocks, L
            if self.past:
                self.past[-1] = (self.past[-1][0], None)               # 되돌린 뒤에 친 글은 따로
            self._mark(old)

    # ---------------------------------------------- 쪽 나눔
    def pages(self):
        """→ [(문단, 첫 쪽, 끝 쪽)].  자리는 self.spots, 한글이 저장한 자리와 달라진 문단은 self.stale"""
        if self._pages[0] is not self.blocks:
            L = [(b.el, b.sec, b.el.get("pageBreak") == "1" or b.el.get("columnBreak") == "1", b.el is b.orig and (1 if a is None and b.seq == 1 or a and a.seq == b.seq - 1 else 2)) for a, b in zip([None] + self.blocks, self.blocks)]
            self.spots = self.look.lay.flow(L, self.body)
            self.stale = {b.id for b, s in zip(self.blocks, self.spots) if s.loose}
            self._pages = self.blocks, [(b, s.at[0][0], s.at[-1][0]) for b, s in zip(self.blocks, self.spots)]
        return self._pages[1]

    # ---------------------------------------------- 화면
    def html(self, b, spot):
        """문단의 HTML.  쪽을 넘는 문단은 줄마다의 자리도 (종이와 종이 사이만큼 더 떨어짐)"""
        at = None
        if spot.at[-1][0] != spot.at[0][0]:
            pg0, y0 = spot.at[0]
            at = tuple((pg - pg0) * self.pitch + y - y0 for pg, y in spot.at)
        k = (b.el, b.id, at)
        if k not in self._html:
            self._html[k] = self.look.block(b.el, b.id, self.body[b.sec][0], at)
        return self._html[k]

    @property
    def pitch(self):
        """앞 종이의 맨 위에서 다음 종이의 맨 위까지"""
        return round((self.paper()["h"] + GAP) * 75)

    def _sides(self, P):
        """머리말 · 꼬리말 · 쪽 번호 → (쪽 정보 목록, 머리말 HTML 들)"""
        n = max(x[2] for x in P)
        hd, no, hide, parts = {}, {}, {}, {}
        for b, a, _ in P:
            for x in b.el.iterfind(f"{HP}run/{HP}ctrl/*"):
                k = name(x)
                if k in ("header", "footer"):
                    key = f"{k[0]}{b.id}"
                    if key not in parts:
                        self.look.no, self.look.bid, self.look.edit = {}, 0, False
                        sub = x.find(f"{HP}subList")
                        ps, lay, w, page = sub.findall(f"{HP}p"), self.look.lay, self.body[b.sec][0], self.paper()
                        room = page["header" if k == "header" else "footer"] * 75 - lay.stack(ps, w)[1]
                        up = max(0, room) * {"CENTER": .5, "BOTTOM": 1}.get(sub.get("vertAlign"), 0) / 75
                        parts[key] = f'<div style="padding-top:{up:.2f}px">{self.look.stack(ps, w)}</div>'
                    hd.setdefault(a, {})[k] = key
                elif k == "newNum" and x.get("numType") == "PAGE":
                    no[a] = _int(x, "num")
                elif k == "pageHiding":
                    hide.setdefault(a, set()).update(z for z in ("hideHeader", "hideFooter", "hidePageNum") if x.get(z) == "1")
        out, now, num = [], {}, 0
        for i in range(1, n + 1):
            now.update(hd.get(i, {}))
            num = no.get(i, num + 1)
            h = hide.get(i, ())
            out.append({"no": num, "h": "" if "hideHeader" in h else now.get("header", ""), "f": "" if "hideFooter" in h or "hidePageNum" in h else now.get("footer", "")})
        return out, parts

    def paper(self):
        """종이 크기 · 여백 (px)"""
        pg = next(self.blocks[0].el.iter(f"{HP}pagePr"), None)
        m = pg.find(f"{HP}margin")
        w, h = _int(pg, "width"), _int(pg, "height")
        w, h = (h, w) if pg.get("landscape") == "NARROWLY" else (w, h)
        return {"w": w / 75, "h": h / 75, **{k: _int(m, k) / 75 for k in ("top", "bottom", "left", "right", "header", "footer")}}

    def view(self, rev=0):
        """rev 뒤에 바뀐 것 (쪽이 밀려 줄의 자리가 달라진 문단도)"""
        with self.lock:
            P = self.pages()
            info, parts = self._sides(P)
            pages, down, end, show = [[] for _ in info], {}, 0, {}
            for (b, a, z), s in zip(P, self.spots):
                pages[a - 1].append(b.id)
                o, L = self.look.lay.par(b.el.get("paraPrIDRef")), s.lines
                top = s.at[0][1] - o["sb"]
                down[b.id] = [round((top - (end if len(pages[a - 1]) > 1 else 0)) / 75, 3), round(top / 75, 2)]                 # 앞 문단의 아래에서, 본문의 맨 위에서
                end = (z - a) * self.pitch + s.at[-1][1] + L[-1].h + L[-1].gap + o["sa"]
                show[b.id] = self.html(b, s)
            hs, at = [], {b.id: a for b, a, _ in P}
            for c in self.heads().values():
                b = self.blocks[c.at]
                hs.append({"b": b.id, "lv": 0, "t": f"제 {c.no} 장  {c.title}" if c.lost else self.text(b).strip(), "pg": info[at[b.id] - 1]["no"]})
                hs += [{"b": self.blocks[i].id, "lv": lv, "t": f"{num} {t}", "pg": info[at[self.blocks[i].id] - 1]["no"]} for i, lv, num, t in c.body]
            out = {"rev": self.rev, "pages": pages, "info": info, "sides": parts, "heads": hs, "down": down, "over": sorted({a - 1 for _, a, z in P if z > a}), "undo": len(self.past), "redo": len(self.next), "saved": self.saved, "dirty": self.dirty,
                   "html": {i: h for i, h in show.items() if not rev or self.sent.get(i, 1) > rev or self._was.get(i) != h}, "cssn": self.css_rev}
            self._was = show
            if not rev:
                out.update(paper=self.paper(), css=self.look.css(), nofont=self.look.nofont({r.get("charPrIDRef") for b in self.blocks for r in b.el.iter(f"{HP}run")}))
            elif self.css_rev > rev:
                out["css"] = self.look.css()
            return out

    def img(self, k):
        """그림 → (바이트, 종류).  브라우저가 못 보는 것은 PNG 로"""
        f = self.look.bins.get(k)
        b = self.files.get(f or "")
        if b is None:
            raise EditError("없는 그림")
        if k not in self.thumbs:
            try:
                if metafile.is_wmf(b) or metafile.is_emf(b) or metafile.OLE2 in b[:64]:         # 윈도우 메타파일 · 캐드 같은 개체
                    self.thumbs[k] = metafile.png(b), "image/png"
                    return self.thumbs[k]
                with Image.open(io.BytesIO(b)) as im:
                    kind = Image.MIME.get(im.format, "")
                    if kind not in SHOW:
                        o = io.BytesIO()
                        im.convert("RGB").save(o, "PNG")
                        b, kind = o.getvalue(), "image/png"
            except (OSError, ValueError):
                raise EditError("볼 수 없는 그림") from None
            self.thumbs[k] = kind if b is self.files[f] else (b, kind)
        t = self.thumbs[k]
        return t if isinstance(t, tuple) else (b, t)

    # ---------------------------------------------- 제목 · 차례
    def _row(self, b):
        """목차의 줄(제목 ┈┈ Ⅰ-3)이면 그 가운데의 점선 탭"""
        t = next((x for _, x, k in atoms(b.el) if k == "t" and x.get("leader", "0") != "0"), None)
        return t if t is not None and LINE.match(self.text(b)) else None

    def _dots(self, old):
        """목차 옆에 '2.3 제목 I-21' 처럼 친 줄: 옆의 줄과 같은 모양으로 하고 쪽 앞에 점선 탭을 넣음"""
        was = {b.id: b.el for b in old}
        for i, b in enumerate(self.blocks):
            if was.get(b.id) is b.el or any(k in "tob" for _, _, k in atoms(b.el)):
                continue
            m = re.fullmatch(r"\s*(\S.*?)\s*(?:(Ⅰ|I)|(Ⅱ|II))\s*-\s*(\d+)\s*", self.text(b))
            if not m:
                continue
            L = [x for x in self.blocks[max(0, i - 6):i][::-1] + self.blocks[i + 1:i + 7] if x.sec == b.sec and self._row(x) is not None]
            if not L:
                continue
            kind = bool(CH.match(m[1])), bool(H1.match(m[1]))
            q = next((x for x in L if (bool(CH.match(self.text(x))), bool(H1.match(self.text(x)))) == kind), L[0])
            p, t = self.el(b.id), copy.deepcopy(self._row(q))
            c = next(c for c, x, k in atoms(q.el) if k == "s" and x.strip())
            t.tail = None
            for k in ("paraPrIDRef", "styleIDRef"):
                p.set(k, q.el.get(k, "0"))
            build(p, [x for x in atoms(p) if x[2] == "h"] + [(c, m[1], "s"), (c, t, "t"), (c, f"{'Ⅰ' if m[2] else 'Ⅱ'}-{m[4]}", "s")])

    def _titles(self, old, typed):
        """제목을 넣고 빼고 옮기고 고쳤으면: 뒤의 번호를 다시 매기고, 장 표지의 차례를 맞춤"""
        def table(blocks):
            return {n: (c, [(blocks[i].id, lv, num, t) for i, lv, num, t in c.body], [(blocks[i].id, m, t) for i, m, t in c.cover]) for n, c in heads([self.text(b) for b in blocks]).items()}
        A, B = table(old), table(self.blocks)
        for n, (c, body, _) in B.items():
            a = A.get(n)
            if a and not typed and a[0].tidy() and not c.tidy() and [x[:2] for x in a[1]] != [x[:2] for x in body]:
                for (bid, _, num, _), good in zip(body, c.ideal()):
                    if num != good:
                        p = self.el(bid)
                        retext(p, renum(text(p), good))
        self._close()
        B = table(self.blocks)
        for n, (_, was, cover) in A.items():
            now = B[n][1] if n in B else []
            if not cover or [x for x in was if x[1] == 1] == [x for x in now if x[1] == 1]:
                continue
            mine = {f"{n}.{m}": bid for bid, m, _ in cover}
            had = {bid: (num, t) for bid, lv, num, t in was if lv == 1}
            ids, model = {b.id for b in self.blocks}, cover[0][0]
            line = []
            for bid, lv, num, t in now:
                if lv != 1:
                    continue
                num0, t0 = had.get(bid, ("", ""))
                cid = mine.pop(num0, None)
                if cid in ids:
                    if num != num0 or t != t0:
                        p = self.el(cid)
                        s = renum(text(p), num)
                        retext(p, s if t == t0 else f"{H1.match(s)[0][:H1.match(s).start(3)]}{t}")
                    line.append(self.tx_block(cid))
                elif not cid:
                    b = self.blocks[self.at(model)] if model in ids else next(x for x in old if x.id == model)
                    line.append(self.new(b.sec, self.like(b.el, f"{num} {t}")))
            gone = {mine[num] for num, _ in had.values() if num in mine}
            self._close()
            put = {b.id for b in line}
            spot = next((i for i, b in enumerate(self.blocks) if b.id in put | gone), None)
            if spot is None:                                           # 차례의 첫 줄을 넣는 때
                spot = next((i + 1 for i, b in enumerate(self.blocks) if b.id == model), None)
                if spot is None:
                    continue
            keep = {b.id: b for b in self.blocks}
            left = [b for b in self.blocks if b.id in gone and self._keepers(b.el)]               # 쪽 설정이 든 줄은 비우기만
            line = [keep.get(b.id, b) for b in line] + [b._replace(el=self.like(b.el, "", True)) for b in left]
            before = [b for b in self.blocks[:spot] if b.id not in put | gone]
            self.blocks = before + line + [b for b in self.blocks[spot:] if b.id not in put | gone]

    def tx_block(self, bid):
        self._close()
        return self.blocks[self.at(bid)]

    @staticmethod
    def _keepers(p):
        return [x for x in atoms(p) if x[2] == "h" and name(x[1]) in KEEPERS]

    def new(self, sec, el):
        self.nid += 1
        return Block(self.nid, sec, el)

    @staticmethod
    def like(p, s, keep=False):
        """p 와 모양이 같은 새 문단"""
        L = atoms(p)
        c = next((c for c, x, k in L if k == "s" and x.strip()), L[0][0] if L else "0")
        q = etree.Element(p.tag, p.attrib)
        q.set("id", "0")
        q.set("pageBreak", p.get("pageBreak", "0") if keep else "0")
        etree.SubElement(q, f"{HP}run", charPrIDRef=c)
        build(q, ([x for x in L if x[2] == "h" and name(x[1]) in KEEPERS] if keep else []) + ([(c, s, "s")] if s else []))
        return q

    def drop(self, ids):
        """문단들을 뺌.  쪽 설정 · 머리말이 든 것은 빈 문단으로 남김"""
        out = []
        for b in self.blocks:
            if b.id not in ids:
                out.append(b)
            elif self._keepers(b.el):
                out.append(b._replace(el=self.like(b.el, "", True)))
        if not out:
            raise EditError("모두 지울 수는 없습니다.")
        self.blocks = out

    # ---------------------------------------------- 글
    def runs(self, p, paras):
        """화면에서 온 [[글, 모양] | {"o": 몇 번째 것}] 들 → 문단마다의 조각 목록.  안 보이는 것(쪽 번호 설정 …)은 제자리에 둠"""
        L = atoms(p)
        see = [x for x in L if x[2] in "to"]
        c0, old, hid = L[0][0] if L else "0", "", []
        for a in L:
            if a[2] in "hb":
                hid.append((len(old), a))
            else:
                old += a[1] if a[2] == "s" else OBJ
        new, cuts, S, used = [], [], "", set()
        for n, R in enumerate(paras):
            if n:
                cuts.append(len(S))
            for r in R:
                if isinstance(r, dict):
                    i = r.get("o")
                    if isinstance(i, int) and 0 <= i < len(see) and i not in used:
                        used.add(i)
                        new.append((len(S), see[i]))
                        S += OBJ
                    elif r.get("tab"):
                        new.append((len(S), (str(r.get("c") or c0), etree.Element(f"{HP}tab", width="4000", leader="0", type="1"), "t")))
                        S += OBJ
                else:
                    s = re.sub("[\x00-\x08\x0b-\x1f\ufffc\ufffe\uffff\u200b]", "", str(r[0]).replace("\r", "").replace("\t", " "))
                    c = str(r[1]) if len(r) > 1 and str(r[1]) in self.look.chars else c0
                    if s:
                        new.append((len(S), (c, s, "s")))
                        S += s
        a = 0
        while a < min(len(old), len(S)) and old[a] == S[a]:
            a += 1
        b = 0
        while b < min(len(old), len(S)) - a and old[-1 - b] == S[-1 - b]:
            b += 1

        def spot(i):
            return len(S) if i == len(old) and i else i if i <= a else i + len(S) - len(old) if i >= len(old) - b else a
        stops = sorted({spot(i) for i, _ in hid} | set(cuts))
        flat = []
        for at, (c, x, k) in new:
            if k != "s":
                flat.append((at, (c, x, k)))
                continue
            for z in [i for i in stops if at < i < at + len(x)] + [at + len(x)]:
                flat.append((at, (c, x[:z - at], k)))
                x, at = x[z - at:], z
        out, edge = [], [0] + cuts + [len(S) + 1]
        for n in range(len(paras)):
            lo, hi = edge[n], edge[n + 1]
            H = [(spot(i), 0, j, x) for j, (i, x) in enumerate(hid) if lo <= spot(i) < hi]
            T = [(i, 1, j, x) for j, (i, x) in enumerate(flat) if lo <= i < hi]
            out.append(join([x for *_, x in sorted(H + T, key=lambda v: v[:3])]))
        return out

    def op_text(self, q):
        """글 바꾸기.  paras 가 둘 이상이면 그 자리에서 문단을 나눔 → 마지막 문단의 번호"""
        bid, _ = self.pid(q.get("p"))
        p = self.p(q["p"])
        paras = q.get("paras")
        if not isinstance(paras, list) or not paras or len(paras) > 2000:
            raise EditError("글을 읽지 못했습니다.")
        L = self.runs(p, paras)
        shell = etree.Element(p.tag, p.attrib)
        c0 = (atoms(p) or [("0",)])[-1][0]
        if len(L) == 1 and [(c, x) for c, x, _ in L[0]] == [(c, x) for c, x, _ in join(atoms(p))]:
            return None
        build(p, L[0])
        at, top, i = p, p.getparent() is None, self.at(bid)
        new = []
        for R in L[1:]:
            e = copy.copy(shell)
            e.set("id", "0")
            e.set("pageBreak", "0")
            etree.SubElement(e, f"{HP}run", charPrIDRef=R[0][0] if R else c0)
            build(e, R)
            if top:
                b = self.new(self.blocks[i].sec, e)
                i += 1
                self.blocks.insert(i, b)
                new.append(f"{b.id}/0")
            else:
                at.addnext(e)
                at = e
        if len(L) > 1:
            return {"focus": new[-1] if top else self.where(bid, at), "end": len(L) > 2}
        return None

    def op_join(self, q):
        """문단 앞에서 지우기 = 앞 문단에 붙임"""
        bid, _ = self.pid(q.get("p"))
        p = self.p(q["p"])
        L = atoms(p)
        if p.getparent() is None:
            i = self.at(bid)
            if not i or self.blocks[i - 1].sec != self.blocks[i].sec or any(x[2] == "b" for x in L):
                return None
            prev = self.blocks[i - 1]
            empty = not any(x[2] in "sto" for x in L)
            if any(x[2] == "b" for x in atoms(prev.el)):
                if empty:
                    self.drop({bid})
                return None
            a = self.el(prev.id)
            pid = f"{prev.id}/0"
        else:
            sib = p.getprevious()
            if sib is None or any(x[2] == "b" for x in atoms(sib) + L):
                return None
            a, pid = sib, self.where(bid, sib)
        M = atoms(a)
        n = sum(len(x) if k == "s" else 1 for _, x, k in M if k in "sto")
        if not n and any(x[2] in "sto" for x in L):                    # 앞이 빈 문단이면 이 문단의 모양을 따름
            a.set("paraPrIDRef", p.get("paraPrIDRef", "0"))
            a.set("styleIDRef", p.get("styleIDRef", "0"))
        build(a, join(M + L))
        if p.getparent() is None:
            self.tx.pop(bid, None)
            self.blocks = [b for b in self.blocks if b.id != bid]
        else:
            p.getparent().remove(p)
        return {"focus": pid, "pos": n}

    def op_replace(self, q):
        """찾아 바꾸기 (제목 · 본문 · 표 모두) → 바꾼 곳의 수"""
        a, b = str(q.get("a") or ""), str(q.get("b") or "")
        if not a:
            raise EditError("찾을 글을 넣어 주세요.")
        n = 0
        for x in list(self.blocks):
            if any(a in text(p) for p in x.el.iter(f"{HP}p")):
                for p in self.el(x.id).iter(f"{HP}p"):
                    s = text(p)
                    if a in s:
                        n += s.count(a)
                        retext(p, s.replace(a, b))
        return {"say": f"{n}곳을 바꿨습니다." if n else "그 글이 없습니다."}

    # ---------------------------------------------- 모양
    def _variant(self, kind, i, key, fn):
        """글자 · 문단 모양 i 를 fn 으로 고친 새 모양의 번호 (있던 것이면 그것)"""
        k = (kind, i, key)
        if k not in self._var:
            src = (self.look.chars if kind == "charPr" else self.look.pars if kind == "paraPr" else self.look.fills)[i]
            e, box = copy.deepcopy(src), src.getparent()
            fn(e)
            e.set("id", "")
            same = next((x for x in box if etree.tostring(x, with_tail=False).replace(b' id="%s"' % x.get("id", "").encode(), b' id=""', 1) == etree.tostring(e, with_tail=False)), None)
            if same is None:
                e.set("id", str(max(int(x.get("id")) for x in box) + 1))
                e.tail = None
                box.append(e)
                box.set("itemCnt", str(len(box)))
                same = e
                self.look.scan()
                self.css_rev = self.rev + 1
            self._var[k] = same.get("id")
        return self._var[k]

    def char(self, i, **kw):
        """글자 모양 i 에서 b · i · u(참 거짓) · z(pt) · c(#색) 를 바꾼 모양"""
        def fn(e):
            for k, tag in (("i", "italic"), ("b", "bold")):
                if k in kw:
                    for x in e.findall(HH + tag):
                        e.remove(x)
                    if kw[k]:
                        spot = e.find(f"{HH}italic") if k == "b" else None
                        (spot if spot is not None else e.find(f"{HH}offset")).addnext(etree.Element(HH + tag))
            if "u" in kw:
                e.find(f"{HH}underline").set("type", "BOTTOM" if kw["u"] else "NONE")
            if "z" in kw:
                e.set("height", str(int(round(kw["z"] * 100))))
            if "c" in kw:
                e.set("textColor", kw["c"])
        return self._variant("charPr", i, tuple(sorted(kw.items())), fn)

    def par(self, i, **kw):
        """문단 모양 i 에서 al(맞춤) · lh(줄 간격 %) · li · ri · ind · sb · sa(HWPUNIT) 를 바꾼 모양"""
        def fn(e):
            if "al" in kw:
                e.find(f"{HH}align").set("horizontal", kw["al"])
            for sp in e.iter(f"{HH}lineSpacing"):
                if "lh" in kw:
                    sp.set("type", "PERCENT")
                    sp.set("value", str(int(kw["lh"])))
            for m in e.iter(f"{HH}margin"):
                two = 2 if name(m.getparent()) == "default" else 1     # 예전 한글이 읽는 값은 두 배로 적음
                for k, t in (("li", "left"), ("ri", "right"), ("ind", "intent"), ("sb", "prev"), ("sa", "next")):
                    if k in kw:
                        m.find(HC + t).set("value", str(int(kw[k]) * two))
        return self._variant("paraPr", i, tuple(sorted(kw.items())), fn)

    def _ps(self, q):
        L = q.get("ps")
        if not isinstance(L, list) or not L or len(L) > 5000:
            raise EditError("먼저 종이의 글을 눌러 주세요.")
        return [self.p(x) for x in L]

    def op_style(self, q):
        """글자 모양.  ps 하나에 a · b 가 있으면 그 글자들만, 없으면 문단 전체.  set = {b, i, u: 1|0|"t"(뒤집기), z, dz, c}"""
        S, ps = q.get("set") or {}, self._ps(q)
        a, b = (q["a"], q["b"]) if len(ps) == 1 and isinstance(q.get("a"), int) and isinstance(q.get("b"), int) and q["a"] < q["b"] else (0, 1 << 30)
        if "c" in S and not re.fullmatch("#[0-9A-Fa-f]{6}", str(S["c"])):
            raise EditError("모르는 색입니다.")
        parts = []
        for p in ps:
            n, L = 0, []
            for c, x, k in atoms(p):
                w = 0 if k in "hb" else len(x) if k == "s" else 1
                lo, hi = max(0, min(w, a - n)), max(0, min(w, b - n))
                L += [(c, x[:lo], k, 0), (c, x[lo:hi], k, 1), (c, x[hi:], k, 0)] if k == "s" else [(c, x, k, int(lo < hi))]
                n += w
            parts.append((p, [x for x in L if x[2] != "s" or x[1]] or [(p.find(f"{HP}run").get("charPrIDRef"), "", "s", 1)]))
        on = [self.look.char(self.look.chars[c]) for _, L in parts for c, _, k, y in L if y and k == "s"]
        for p, L in parts:
            out = []
            for c, x, k, y in L:
                if y and k in "sto":
                    o, kw = self.look.char(self.look.chars[c]), {}
                    for z in "biu":
                        if z in S:
                            kw[z] = not all(v[z] for v in on) if S[z] == "t" else bool(S[z])
                    if "c" in S:
                        kw["c"] = S["c"].upper()
                    if "z" in S or "dz" in S:
                        kw["z"] = max(4, min(72, float(S["z"]) if "z" in S else o["z"] + float(S["dz"])))
                    c = self.char(c, **kw)
                out.append((c, x, k))
            if len(out) == 1 and out[0][1] == "":
                p.find(f"{HP}run").set("charPrIDRef", out[0][0])
                TB.loosen(p)
            else:
                build(p, join(out))

    def op_para(self, q):
        """문단 모양.  set = {al, lh, dlh, li, ri, ind, sb, sa}  (길이는 mm)"""
        S = q.get("set") or {}
        if "al" in S and S["al"] not in ("LEFT", "CENTER", "RIGHT", "JUSTIFY"):
            raise EditError("모르는 맞춤입니다.")
        for p in self._ps(q):
            i = p.get("paraPrIDRef", "0")
            o = self.look.par(self.look.pars[i])
            kw = {k: int(round(float(S[k]) * 7200 / 25.4)) for k in ("li", "ri", "ind", "sb", "sa") if k in S}
            if "al" in S:
                kw["al"] = S["al"]
            if "lh" in S or "dlh" in S:
                kw["lh"] = max(80, min(400, int(S["lh"]) if "lh" in S else (o["lh"] if o["lt"] == "PERCENT" else 160) + int(S["dlh"])))
            p.set("paraPrIDRef", self.par(i, **kw))
            TB.loosen(p)

    # ---------------------------------------------- 문단 · 제목 넣기, 빼기, 옮기기
    def _near(self, i, ok):
        """i 에서 가까운 것부터 ok 인 문단"""
        for j in sorted(range(len(self.blocks)), key=lambda j: (abs(j - i), j > i)):
            if ok(self.blocks[j]):
                return self.blocks[j]
        return None

    def op_add(self, q):
        """bid 뒤에 넣기.  v = body 문단 · h1 절 제목(n.1) · h2 작은 제목(n.1.1) · table 표 · pic 그림(file).  end = 제목을 그 자리가 아니라 지금 절의 맨 뒤에"""
        i, v = self.at(int(q.get("b") or 0)), q.get("v")
        b, T = self.blocks[i], self.heads()
        n, c = next(((n, c) for n, c in sorted(T.items(), key=lambda x: -x[1].at) if c.at <= i), (None, None))
        if v in ("h1", "h2"):
            if c is None:
                raise EditError("'제 1 장' 같은 장 제목 아래에서만 절을 넣을 수 있습니다. 본문을 먼저 눌러 주세요.")
            lv = 1 if v == "h1" else 2
            at = next((x[0] for x in reversed(c.body) if x[0] <= i and x[1] <= lv), None)
            if q.get("end") and at is not None:
                i += len(self.section(self.blocks[at].id)) - (i - at) - 1
                b = self.blocks[i]
            L = [self.blocks[x[0]] for x in c.body if x[1] == lv] or [self.blocks[x[0]] for k in T.values() for x in k.body if x[1] == lv] or [self.blocks[x[0]] for x in c.body]
            if not L:
                raise EditError("이 장에 본뜰 제목이 없습니다.")
            near = min(L, key=lambda x: abs(self.at(x.id) - i))
            if lv == 2 and not any(x[1] == 1 and x[0] <= i for x in c.body):
                raise EditError("작은 제목은 절 제목 아래에서 넣어 주세요.")
            ahead = [x for x in c.body if x[0] <= i]
            m = sum(x[1] == 1 for x in ahead)
            last = max((k for k, x in enumerate(ahead) if x[1] == 1), default=-1)
            num = f"{n}.{m + 1}" if lv == 1 else f"{n}.{m}.{sum(x[1] == 2 for x in ahead[last + 1:]) + 1}"
            el = self.like(near.el, f"{num} {str(q.get('text') or '').strip() or '새 제목'}")
        elif v == "table":
            el = self._table(q.get("rows") or [["", "", ""]] * 3, b)
        elif v == "pic":
            el = self._pic(q["file"], b)
        else:
            m = self._near(i, lambda x: len(self.text(x)) > 12 and x.sec == b.sec and all(a[2] in "sh" for a in atoms(x.el)) and not H1.match(self.text(x)) and not CH.match(self.text(x)))
            same = self.text(b).strip() and all(a[2] in "sh" for a in atoms(b.el)) and not any(x[0] == i for k in T.values() for x in k.body + k.cover)
            el = self.like((b if same or self._row(b) is not None else m or b).el, str(q.get("text") or ""))
        new = self.new(b.sec, el)
        self.blocks.insert(i + 1, new)
        first = next((k for k, p in enumerate(el.iter(f"{HP}p")) if k or v != "table"), 0)
        return {"focus": f"{new.id}/{first}", "b": new.id, "all": v in ("h1", "h2")}

    def op_chap(self, q):
        """제1편처럼 장이 여럿인 파일: v = add 누른 장 뒤에 새 장 (text = 이름) · del 누른 장 지우기.  뒤의 장 번호와 편 표지의 목록도 함께"""
        from .plan import chap_add, chap_drop
        from .share import BookError
        i, got = self.at(int(q.get("b") or 0)), []

        def fn(_H, L):
            try:
                if q.get("v") == "del":
                    return chap_drop(L, i)
                new, head = chap_add(L, i, str(q.get("text") or "").strip()[:60] or "새 장")
            except BookError as e:
                raise EditError(f"{e}.") from None
            got.append(head)
            return new
        self.op_whole({"fn": fn})
        self._plain = True
        b = next((b for b in self.blocks if got and b.el is got[0]), None)
        return {"focus": f"{b.id}/0", "b": b.id, "all": True} if b else None

    def _table(self, rows, b):
        """새 표: 본문 너비, 가는 선"""
        rows = [[str(x) for x in r] for r in rows]
        n = max(map(len, rows))
        if not 0 < len(rows) <= 200 or not 0 < n <= 20:
            raise EditError("표는 200줄, 20칸까지 넣을 수 있습니다.")
        W = self.body[b.sec][0]
        w = [W // n] * n
        cell = next((tc for x in sorted(self.blocks, key=lambda x: abs(x.id - b.id))[:400] for tc in x.el.iter(f"{HP}tc") if text(tc.find(f"{HP}subList/{HP}p")).strip()), None)
        q = cell.find(f"{HP}subList/{HP}p") if cell is not None else None
        plain = self._near(self.at(b.id), lambda x: self.text(x).strip()) or b
        c = q.find(f"{HP}run").get("charPrIDRef") if q is not None else atoms(plain.el)[0][0]
        c = self.char(c, b=False, c="#000000")
        par = self.par(q.get("paraPrIDRef") if q is not None else plain.el.get("paraPrIDRef"), al="CENTER", li=0, ri=0, ind=0, sb=0, sa=0)
        line, top = self.border(), self.border("#E8EDF3")
        h = 1984
        ids = [_int(e, "id") for x in self.blocks for e in x.el.iter(f"{HP}tbl", f"{HP}pic")]
        out = []
        for r, row in enumerate(rows):
            t = ""
            for k in range(n):
                s = "".join(f'<hp:p id="0" paraPrIDRef="{par}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="{c if r else self.char(c, b=True)}"><hp:t>{_x(z)}</hp:t></hp:run></hp:p>' for z in (row[k] if k < len(row) else "").split("\n"))
                t += (f'<hp:tc name="" header="0" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="{line if r else top}"><hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">{s}</hp:subList>'
                      f'<hp:cellAddr colAddr="{k}" rowAddr="{r}"/><hp:cellSpan colSpan="1" rowSpan="1"/><hp:cellSz width="{w[k]}" height="{h}"/><hp:cellMargin left="510" right="510" top="141" bottom="141"/></hp:tc>')
            out.append(f"<hp:tr>{t}</hp:tr>")
        tb = (f'<hp:tbl id="{max(ids, default=1000) + 1}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{len(rows)}" colCnt="{n}" cellSpacing="0" borderFillIDRef="{line}" noAdjust="0">'
              f'<hp:sz width="{sum(w)}" widthRelTo="ABSOLUTE" height="{h * len(rows)}" heightRelTo="ABSOLUTE" protect="0"/><hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
              f'<hp:outMargin left="0" right="0" top="0" bottom="283"/><hp:inMargin left="510" right="510" top="141" bottom="141"/>{"".join(out)}</hp:tbl>')
        return self._shell(plain.el, tb, c)

    def _shell(self, like, inner, c, al="CENTER"):
        ns = " ".join(f'xmlns:{k}="{v[1:-1]}"' for k, v in (("hp", HP), ("hc", HC)))
        par = self.par(like.get("paraPrIDRef"), al=al, li=0, ri=0, ind=0, sb=283, sa=283)
        return _parse(f'<hp:p {ns} id="0" paraPrIDRef="{par}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="{c}">{inner}<hp:t/></hp:run></hp:p>'.encode())

    def border(self, bg="", base=None):
        """가는 선이 있는 칸 모양 (base 가 있으면 그 모양에서 바탕색만 바꿈)"""
        i = base or next(iter(self.look.fills))

        def fn(e):
            if not base:
                for k in ("left", "right", "top", "bottom"):
                    x = e.find(f"{HH}{k}Border")
                    x.set("type", "SOLID")
                    x.set("width", "0.12 mm")
                    x.set("color", "#000000")
            for x in e.findall(f"{HC}fillBrush"):
                e.remove(x)
            if bg:
                f = etree.SubElement(e, f"{HC}fillBrush")
                etree.SubElement(f, f"{HC}winBrush", faceColor=bg, hatchColor="#FF000000", alpha="0")
        return self._variant("borderFill", i, ("line" if not base else "bg", bg), fn)

    def op_del(self, q):
        """맨 바깥 문단(표 · 그림 줄 포함) 지우기.  v = section 이면 제목과 그 아래 내용 모두"""
        ids = {int(x) for x in q.get("bs") or [q.get("b") or 0]}
        if q.get("v") == "section":
            ids = set(self.section(next(iter(ids))))
        for b in ids:
            self.at(b)
        self.drop(ids)

    def section(self, bid):
        """제목 bid 와 다음 같은 단계 제목 앞까지의 문단들"""
        i = self.at(bid)
        for c in self.heads().values():
            L = ([] if c.lost else [(c.at, 0)]) + [x[:2] for x in c.body]
            me = next((x for x in L if x[0] == i), None)
            if me:
                end = min([x[0] for x in L if x[0] > i and x[1] <= me[1]] + [d.at for d in self.heads().values() if d.at > i], default=len(self.blocks))
                return [b.id for b in self.blocks[i:end]]
        raise EditError("제목을 눌러 주세요. '7.1 보수 방안'처럼 번호가 붙은 글이 제목입니다.")

    def op_move(self, q):
        """v = -1 · 1 한 칸 위 · 아래로 (제목이면 그 아래 내용까지, 앞뒤의 같은 단계와 바꿈), 또는 to = 그 문단 뒤로"""
        bid = int(q.get("b") or 0)
        try:
            ids = self.section(bid)
        except EditError:
            ids = [bid]
        L, i = self.blocks, self.at(bid)
        move = L[i:i + len(ids)]
        if any(self._keepers(b.el) for b in move):
            raise EditError("쪽 번호나 머리말 설정이 들어 있는 줄이라 옮길 수 없습니다.")
        if q.get("to"):
            to = int(q["to"])
            if to in ids:
                raise EditError("옮길 내용 안으로는 옮길 수 없습니다.")
            rest = [b for b in L if b.id not in ids]
            j = next(k for k, b in enumerate(rest) if b.id == to) + 1
        elif len(ids) > 1 or any(x[0] == i for c in self.heads().values() for x in c.body):
            c = next(c for c in self.heads().values() if any(x[0] == i for x in c.body))
            lv = next(x[1] for x in c.body if x[0] == i)
            same = [x[0] for x in c.body if x[1] == lv or x[1] < lv]
            k = same.index(i)
            if q.get("v") == -1:
                if not k or next(x[1] for x in c.body if x[0] == same[k - 1]) < lv:
                    raise EditError("맨 앞입니다.")
                j = same[k - 1]
            else:
                if k + 1 >= len(same) or next(x[1] for x in c.body if x[0] == same[k + 1]) < lv:
                    raise EditError("맨 뒤입니다.")
                j = i + len(self.section(L[same[k + 1]].id))
            rest = [b for b in L if b.id not in ids]
        else:
            j = i + (-1 if q.get("v") == -1 else 1)
            if not 0 <= j < len(L) or L[j].sec != L[i].sec:
                raise EditError("더 옮길 수 없습니다.")
            rest = [b for b in L if b.id not in ids]
        self.blocks = rest[:j] + move + rest[j:]

    def op_break(self, q):
        """v = 1 이 문단을 다음 쪽 맨 위에서 시작 · 0 쪽 나눔 없애기"""
        b = self.blocks[self.at(int(q.get("b") or 0))]
        on = "1" if q.get("v") else "0"
        i = self.at(b.id)
        if on == "1" and i and self.blocks[i - 1].el.get("pageBreak") != "1":                 # 바로 위의 표 제목 · 절 제목도 함께
            s = self.text(self.blocks[i - 1]).strip()
            if re.match(r"[<\[【]\s*(표|그림|사진)", s) or H1.match(s) and len(s) < 60 or re.match(r"\d+\.\d+\.\d+\s", s):
                b = self.blocks[i - 1]
        if (b.el.get("pageBreak") or "0") == on:
            raise EditError("이미 쪽을 나눈 곳입니다." if q.get("v") else "쪽을 나눈 곳이 아닙니다. 앞쪽에 자리가 없어 넘어온 것입니다.")
        self.el(b.id).set("pageBreak", on)

    # ---------------------------------------------- 표
    def _tc(self, pid):
        p = self.p(pid)
        tc = next(p.iterancestors(f"{HP}tc"), None)
        if tc is None:
            raise EditError("먼저 종이의 표 안을 눌러 주세요.")
        return next(tc.iterancestors(f"{HP}tbl")), tc

    def op_table(self, q):
        """p = 칸의 문단.  v = up · down(줄 넣기) · rd(줄 빼기) · left · right(칸 넣기) · cd(칸 빼기) · mr(합치기, to 까지) · sp(나누기, rows · cols) · bg(바탕 bg, ps) · wide(너비 d mm)"""
        bid, _ = self.pid(q.get("p"))
        v = q.get("v")
        if v == "bg":
            bg = str(q.get("bg") or "")
            if bg and not re.fullmatch("#[0-9A-Fa-f]{6}", bg):
                raise EditError("모르는 색입니다.")
            for x in q.get("ps") or [q["p"]]:
                _, tc = self._tc(x)
                tc.set("borderFillIDRef", self.border(bg.upper(), tc.get("borderFillIDRef")))
            return None
        tb, tc = self._tc(q["p"])
        TB.loosen(tb)
        r, c, rs, cs = _addr(tc)
        new = None
        if v in ("up", "down"):
            new = TB.row_add(tb, r if v == "up" else r + rs - 1, r if v == "up" else r + rs, q.get("texts") or ())
        elif v in ("left", "right"):
            new = TB.col_add(tb, c if v == "left" else c + cs - 1, c if v == "left" else c + cs, q.get("texts") or ())
        elif v == "rd":
            for _ in range(rs):
                TB.row_del(tb, r)
        elif v == "cd":
            for _ in range(cs):
                TB.col_del(tb, c)
        elif v == "mr":
            tb2, to = self._tc(q.get("to") or q["p"])
            if tb2 is not tb:
                raise EditError("같은 표의 칸만 합칠 수 있습니다.")
            tc = TB.merge(tb, tc, to)
        elif v == "sp":
            TB.split(tb, tc, int(q.get("rows") or 1), int(q.get("cols") or 1))
        elif v == "wide":
            TB.wider(tb, tc, int(float(q.get("d") or 0) * 7200 / 25.4))
        else:
            raise EditError("모르는 명령입니다.")
        if v in ("mr", "sp"):
            return {"focus": self.where(bid, tc.find(f"{HP}subList/{HP}p"))}
        return {"focus": self.where(bid, new[0].find(f"{HP}subList/{HP}p"))} if new else None

    def cell_put(self, tc, s):
        """칸의 글을 s 로.  줄마다 한 문단이고 있던 문단의 모양을 그대로 씀"""
        sub = tc.find(f"{HP}subList")
        ps, L = sub.findall(f"{HP}p"), s.split("\n")
        for i, x in enumerate(L):
            if i < len(ps):
                retext(ps[i], x)
            else:
                sub.append(self.like(ps[-1], x))
        for p in ps[len(L):]:
            if any(k in "ob" for *_, k in atoms(p)):
                retext(p, "")
            else:
                sub.remove(p)

    # ---------------------------------------------- 그림
    def _bin(self, path):
        """그림 파일을 넣음 → (번호, 너비, 높이 px)"""
        try:
            with Image.open(path) as im:
                from PIL import ImageOps
                im = ImageOps.exif_transpose(im)
                w, h = im.size
                if max(w, h) > 2400:
                    im.thumbnail((2400, 2400))
                b = io.BytesIO()
                im.convert("RGB").save(b, "JPEG", quality=88)
        except (OSError, ValueError):
            raise EditError("열 수 없는 그림입니다. JPG 나 PNG 를 넣어 주세요.") from None
        n = max([int(m[1]) for k in self.look.bins if (m := re.fullmatch(r"image(\d+)", k or ""))] or [0]) + 1
        k, f = f"image{n}", f"BinData/image{n}.jpg"
        while f in self.files:
            f = f.replace(".jpg", "_.jpg")
        self.files[f] = b.getvalue()
        hpf = _parse(self.files["Contents/content.hpf"])
        O = "{http://www.idpf.org/2007/opf/}"
        man = hpf.find(f"{O}manifest")
        last = [x for x in man if (x.get("id") or "").startswith("image")] or list(man)[:1]
        last[-1].addnext(etree.Element(f"{O}item", {"id": k, "href": f, "media-type": "image/jpg", "isEmbeded": "1"}))
        self.files["Contents/content.hpf"] = XML + etree.tostring(hpf, encoding="UTF-8", xml_declaration=False)
        self.look.bins[k] = f
        return k, w, h

    def _pic(self, path, b):
        k, w, h = self._bin(path)
        W, Hh = w * 75, h * 75
        big = self.body[b.sec][0] * .7
        cw, ch = (int(big), int(big * h / w)) if h <= w * 1.2 else (int(big * .75 * w / h), int(big * .75))
        ids = [_int(e, "id") for x in self.blocks for e in x.el.iter(f"{HP}tbl", f"{HP}pic")]
        x = (f'<hp:pic id="{max(ids, default=1000) + 1}" zOrder="0" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" instid="0" reverse="0"><hp:offset x="0" y="0"/><hp:orgSz width="{W}" height="{Hh}"/><hp:curSz width="{cw}" height="{ch}"/>'
             f'<hp:flip horizontal="0" vertical="0"/><hp:rotationInfo angle="0" centerX="{cw // 2}" centerY="{ch // 2}" rotateimage="1"/><hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/><hc:scaMatrix e1="{cw / W:.6f}" e2="0" e3="0" e4="0" e5="{ch / Hh:.6f}" e6="0"/><hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
             f'<hc:img binaryItemIDRef="{k}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/><hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{W}" y="0"/><hc:pt2 x="{W}" y="{Hh}"/><hc:pt3 x="0" y="{Hh}"/></hp:imgRect><hp:imgClip left="0" right="{W}" top="0" bottom="{Hh}"/><hp:inMargin left="0" right="0" top="0" bottom="0"/><hp:imgDim dimwidth="{W}" dimheight="{Hh}"/><hp:effects/>'
             f'<hp:sz width="{cw}" widthRelTo="ABSOLUTE" height="{ch}" heightRelTo="ABSOLUTE" protect="0"/><hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/><hp:outMargin left="0" right="0" top="0" bottom="0"/></hp:pic>')
        plain = self._near(self.at(b.id), lambda x: self.text(x).strip()) or b
        return self._shell(plain.el, x, atoms(plain.el)[0][0])

    def _obj(self, q):
        """z = 그림의 id, b = 그 그림이 든 문단"""
        for x in self.el(int(q.get("b") or 0)).iter(f"{HP}pic", f"{HP}container", f"{HP}ole"):
            if x.get("id") == str(q.get("z")) and x.find(f"{HP}pos") is not None:
                return x
        raise EditError("먼저 그림을 눌러 주세요.")

    def op_pic(self, q):
        """v = file 다른 그림으로 바꾸기(자리와 크기는 그대로, 남는 쪽은 잘림) · size 크기(배) · del 빼기"""
        x, v = self._obj(q), q.get("v")
        if v == "del":
            for p in x.iterancestors(f"{HP}p"):
                build(p, [a for a in atoms(p) if a[1] is not x])
                return
        sz, cur = x.find(f"{HP}sz"), x.find(f"{HP}curSz")
        w, h = _int(sz, "width"), _int(sz, "height")
        if v == "size":
            TB.loosen(x)
            k = max(.1, min(5, float(q.get("k") or 1)))
            full = self.body[self.blocks[self.at(int(q["b"]))].sec][0]
            tc = next(x.iterancestors(f"{HP}tc"), None)
            k = min(k, (_int(tc.find(f"{HP}cellSz"), "width") if tc is not None else full) / w)
            for e in (sz, cur):
                if _int(e, "width"):
                    e.set("width", str(int(_int(e, "width") * k)))
                    e.set("height", str(int(_int(e, "height") * k)))
            if x.tag in (f"{HP}pic", f"{HP}ole"):
                m = x.find(f"{HP}renderingInfo/{HC}scaMatrix")
                for a in ("e1", "e5"):
                    m.set(a, f"{float(m.get(a)) * k:.6f}")
            else:
                raise EditError("도형과 묶인 그림의 크기는 한글에서 바꿔 주세요.")
            for p in x.iterancestors(f"{HP}p"):
                for s in p.findall(f"{HP}linesegarray"):
                    p.remove(s)
                break
        elif v == "file" and x.tag == f"{HP}ole":                      # 캐드 같은 개체 → 보통 그림으로
            b = self.blocks[self.at(int(q["b"]))]
            p = self._pic(q["file"], b).find(f".//{HP}pic")
            W, Hh = (_int(p.find(f"{HP}imgDim"), a) for a in ("dimwidth", "dimheight"))
            cw, ch = (W, int(W * h / w)) if W * h < Hh * w else (int(Hh * w / h), Hh)
            a, c = (W - cw) // 2, (Hh - ch) // 2
            for s, n in zip(("left", "right", "top", "bottom"), (a, a + cw, c, c + ch)):
                p.find(f"{HP}imgClip").set(s, str(n))
            for s, (i, j) in (("orgSz", (cw, ch)), ("curSz", (w, h)), ("sz", (w, h))):
                p.find(HP + s).set("width", str(i))
                p.find(HP + s).set("height", str(j))
            for s, i, j in (("pt1", cw, 0), ("pt2", cw, ch), ("pt3", 0, ch)):
                p.find(f"{HP}imgRect/{HC}{s}").set("x", str(i))
                p.find(f"{HP}imgRect/{HC}{s}").set("y", str(j))
            m, r = p.find(f"{HP}renderingInfo/{HC}scaMatrix"), p.find(f"{HP}rotationInfo")
            m.set("e1", f"{w / cw:.6f}")
            m.set("e5", f"{h / ch:.6f}")
            r.set("centerX", str(w // 2))
            r.set("centerY", str(h // 2))
            for s in ("id", "zOrder", "numberingType", "textWrap", "textFlow", "instid"):
                if x.get(s):
                    p.set(s, x.get(s))
            for s in ("pos", "outMargin"):
                p.replace(p.find(HP + s), copy.deepcopy(x.find(HP + s)))
            p.extend(copy.deepcopy(y) for y in x if y.tag in (f"{HP}caption", f"{HP}shapeComment"))
            x.getparent().replace(x, p)
        elif v == "file":
            if x.tag != f"{HP}pic":
                raise EditError("도형과 묶인 그림입니다. 표시한 선이 사진과 어긋날 수 있어 한글에서 바꿔 주세요.")
            k, pw, ph = self._bin(q["file"])
            W, Hh = pw * 75, ph * 75
            box = w / h
            cw, ch = (W, int(W / box)) if W / Hh < box else (int(Hh * box), Hh)
            a, b = (W - cw) // 2, (Hh - ch) // 2
            x.find(f"{HC}img").set("binaryItemIDRef", k)
            for s, n in zip(("left", "right", "top", "bottom"), (a, a + cw, b, b + ch)):
                x.find(f"{HP}imgClip").set(s, str(n))
            x.find(f"{HP}imgDim").set("dimwidth", str(W))
            x.find(f"{HP}imgDim").set("dimheight", str(Hh))
        else:
            raise EditError("모르는 명령입니다.")

    # ---------------------------------------------- 검사 제안 · 목차
    def op_whole(self, q):
        """파일 전체를 다루는 일(검사의 [고치기] · 목차 맞추기).  fn(문단 목록) → 새 문단 목록 또는 None(그 자리에서 고침)"""
        L = [copy.deepcopy(b.el) for b in self.blocks]
        secs = {s: [] for s in self.H.secs}
        H = copy.copy(self.H)
        for b, p in zip(self.blocks, L):
            secs[b.sec].append(p)
        H.secs = {}
        for s, ps in secs.items():
            H.secs[s] = r = etree.Element("r")
            r.extend(ps)
        got = q["fn"](H, L)
        new = got if got is not None else L
        old, mine = {id(p): b for p, b in zip(L, self.blocks)}, []
        for p in new:
            b = old.get(id(p))
            if b is None:
                b = self.new(mine[-1].sec if mine else self.blocks[0].sec, p)
            elif etree.tostring(p, with_tail=False, method="c14n") != etree.tostring(b.el, with_tail=False, method="c14n"):
                b = b._replace(el=p)
            mine.append(b)
        for p in L:
            if p.getparent() is not None:
                p.getparent().remove(p)
        self.blocks = mine


def _x(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
