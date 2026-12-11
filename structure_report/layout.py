# -*- coding: utf-8 -*-
"""
보고서 쪽 배치 (화면 미리보기용) — tkinter 와 무관한 순수 계산

measure 객체가 글자 폭·줄 높이·그림 크기를 알려 주면, A4(595×842 pt) 쪽 단위로
그릴 항목 목록을 만든다. 화면(app.py)은 이 항목을 캔버스에 그리기만 한다.

항목
  ("text", x, y, 글, 글꼴, 색, anchor)      y 는 글 윗변
  ("line", x1, y1, x2, y2, 두께, 색)
  ("rect", x, y, w, h, 채움, 테두리)
  ("box", x, y, w, h, key, filled)          클릭하면 입력 창이 열리는 칸
  ("image", x, y, w, h, 경로)
"""
import os

from . import template as T
from .project import full_key

PAGE_W, PAGE_H = 595, 842
ML, MR = 62, 62
CW = PAGE_W - ML - MR
BODY_TOP, BODY_BOT = 78, 780
INK, MUTED, GRID, HEAD_BG = "#1F2937", "#6B7280", "#9AA5B5", "#E5E7EB"
HINT = "#B45309"

FONTS = {   # 이름 → (크기 px, 굵게)
    "body": (10, False), "small": (8, False), "tbl": (9, False), "tblb": (9, True),
    "h1": (20, True), "h2": (13, True), "h3": (11, True), "h4": (10, True),
    "cover": (28, True), "cover2": (17, True), "coversub": (10, True), "hdr": (8, True),
}


class Page:
    def __init__(self, label, part=None, number=None):
        self.items = []
        self.label = label          # 왼쪽 목차에 보일 이름
        self.part = part            # 구역 id (앞부분은 None)
        self.number = number        # 쪽 번호 (표지·목차는 None)
        self.keys = []              # 이 쪽의 입력 칸 (진행률 표시)


def wrap(m, text, width, font):
    """글을 폭에 맞게 줄 나눔 (한글은 글자 단위, 영문은 가능하면 띄어쓰기에서)"""
    out = []
    width *= 0.95                  # 화면 배율에서 글꼴 크기 반올림으로 넓어지는 만큼 여유
    for para in str(text).split("\n"):
        line = ""
        for ch in para:
            if m.width(line + ch, font) <= width:
                line += ch
                continue
            cut = line.rfind(" ")
            if ch != " " and 0 < cut and len(line) - cut < 12 and line[cut + 1:].isascii():
                out.append(line[:cut])
                line = line[cut + 1:] + ch
            else:
                out.append(line)
                line = ch.lstrip()
        out.append(line)
    return out


def _short(v):
    return os.path.basename(str(v))


class Builder:
    def __init__(self, project, measure):
        self.p = project
        self.m = measure
        self.pages = []
        self.heading_pages = {}       # (part, no, title) → 쪽 번호
        self.toc_numbers = {}

    # ── 쪽 관리 ──
    def _new_page(self, label, part=None, numbered=True):
        n = None
        if numbered:
            n = 1 + sum(1 for pg in self.pages if pg.number is not None)
        pg = Page(label, part, n)
        self.pages.append(pg)
        self.y = BODY_TOP
        self._decorate(pg)
        return pg

    def _decorate(self, pg):
        it = pg.items
        name = self.p.get("project_name") or "공사명"
        if pg.number is None and pg.label == "표지":
            return
        it.append(("text", PAGE_W - MR, 36, name, "hdr", INK, "ne"))
        it.append(("line", ML, 52, PAGE_W - MR - 150, 52, 3, INK))
        it.append(("line", PAGE_W - MR - 145, 52, PAGE_W - MR, 52, 1, INK))
        it.append(("line", ML, 800, PAGE_W - MR - 150, 800, 3, INK))
        it.append(("text", PAGE_W - MR, 794, T.COMPANY, "hdr", INK, "ne"))
        if pg.number is not None:
            it.append(("text", PAGE_W / 2, 812, str(pg.number), "small", INK, "n"))

    def lh(self, font, extra=3):
        """줄 높이 — 쪽에 맞추려고 줄일 때(sp < 1) 글자가 겹치지 않는 선까지만 줄임"""
        return self.m.line_h(font) * max(0.9, self.sp) + extra * self.sp

    def _place(self, chunks, label, part):
        """chunks: [(높이, draw(x, y, page) )] — 자리가 모자라면 다음 쪽"""
        real = [h for h, _ in chunks if h > 12]
        if (len(real) > 2 and self.y > BODY_TOP + 1 and self.y + real[0] <= BODY_BOT
                and self.y + real[0] + real[1] > BODY_BOT):
            # 첫 줄만 쪽 끝에 남는 표·글은 통째로 다음 쪽에서 시작
            self._new_page(label.split(" (계속)")[0] + " (계속)", part, numbered=self.pages[-1].number is not None)
        for h, draw in chunks:
            if self.y + h > BODY_BOT and self.y > BODY_TOP + 1:
                self._new_page(label.split(" (계속)")[0] + " (계속)", part,
                               numbered=self.pages[-1].number is not None)
            draw(ML, self.y, self.pages[-1])
            self.y += h

    # ── 쪽 맞춤: 조금 넘치면 간격을 줄여 쪽 수를 줄임 ──
    SP_STEPS = (1.0, 0.92, 0.84)          # 글자 크기는 그대로, 줄·칸 간격만 최대 16% 줄임

    def _fit(self, run, steps=None):
        """run() 을 간격 1.0 부터 줄여 가며 해 보고, 쪽 수가 가장 적은 것 중 간격이 가장 넓은 것을 씀"""
        n0, keep = len(self.pages), (self.y, dict(self.heading_pages), dict(self.heading_pos),
                                     {k: list(v) for k, v in self.heading_keys.items()})
        best = None
        for sp in steps or self.SP_STEPS:
            del self.pages[n0:]
            self.y, hp, hpos, hk = keep
            self.heading_pages, self.heading_pos = dict(hp), dict(hpos)
            self.heading_keys = {k: list(v) for k, v in hk.items()}
            self.sp = sp
            run()
            used = len(self.pages) - n0
            if best is None or used < best[1]:
                best = (sp, used)
            if sp == 1.0 and used <= 1:
                break                                   # 한 쪽에 들어가면 그대로
        if self.sp != best[0]:
            del self.pages[n0:]
            self.y, hp, hpos, hk = keep
            self.heading_pages, self.heading_pos = dict(hp), dict(hpos)
            self.heading_keys = {k: list(v) for k, v in hk.items()}
            self.sp = best[0]
            run()
        self.sp = 1.0

    # ── 전체 ──
    def build(self):
        from .outline import stream, chapters
        self.streams = {p["id"]: stream(self.p.part(p["id"])) for p in self.p.parts}
        for _pass in (1, 2):                      # 1회차로 제목 쪽 번호를 얻고 2회차에 목차에 넣음
            self.pages, self.heading_pages, self.heading_pos, self.heading_keys = [], {}, {}, {}
            self.sp = 1.0
            for label, blocks in T.FRONT_PAGES:
                if blocks[0][0] == "toc":
                    # 목차는 줄 사이 여백만 있으므로 더 줄일 수 있음
                    self._fit(lambda label=label, blocks=blocks: self._page(label, blocks, None, numbered=False),
                              steps=(1.0, 0.9, 0.8, 0.7, 0.6))
                else:
                    self._page(label, blocks, None, numbered=False)
            for part in self.p.parts:
                blocks, _ = self.streams[part["id"]]
                self._part_cover(part, blocks)
                for div, body in chapters(blocks):
                    if div is not None:
                        pg = self._new_page(f"{div[1]}. {div[2]}", part["id"])
                        self._block(div, part, pg.label)
                    if body:
                        self._fit(lambda body=body, part=part: self._flow(body, part))
            self.toc_numbers = dict(self.heading_pages)
        return self.pages

    def _page(self, label, blocks, part, numbered=True):
        pid = part["id"] if part else ""
        pg = self._new_page(label, pid or None, numbered)
        pg.keys = self.p.keys_of_page(pid, blocks)
        for b in blocks:
            self._block(b, part, label)

    def _flow(self, blocks, part):
        """장 안의 절을 이어서 배치 (절마다 새 쪽 X). '새 쪽에서 시작' 절만 쪽을 넘김"""
        pid = part["id"]
        self._new_page(blocks[0][3] if blocks[0][0] == "h" else "", pid)
        stack = []                                   # 지금 열려 있는 절 (진행률 집계)
        for b in blocks:
            if b[0] == "h" and b[1] <= 3:
                if b[5] and self.y > BODY_TOP + 1:
                    self._new_page(b[3], pid)
                stack = [h for h in stack if h[1] < b[1]] + [(b[4], b[1])]
                self.heading_keys.setdefault((pid, b[4]), [])
            keys = [full_key(pid, k) for k in T.blocks_keys(b)]
            for hid, _ in stack:
                self.heading_keys[(pid, hid)] += keys
            self.pages[-1].keys += keys
            self._block(b, part, self.pages[-1].label)

    def _part_cover(self, part, blocks):
        pg = self._new_page(f"※ {part['name']}", part["id"])
        it = pg.items
        it.append(("text", PAGE_W - MR - 20, 300, f"※ {part['name']}", "h2", INK, "ne"))
        y = 360
        for b in blocks:
            if b[0] == "divider":
                it.append(("text", PAGE_W - MR - 20, y, f"{b[1]}. {b[2]}", "h4", INK, "ne"))
                y += 32

    # ── 블록 ──
    def _block(self, b, part, label):
        pid = part["id"] if part else ""
        kind = b[0]
        fk = (lambda k: full_key(pid, k))
        if kind == "cover":
            return self._cover()
        if kind == "toc":
            return self._place(self._toc_chunks(), label, pid or None)
        if kind == "divider":
            return self._divider(b, part)
        if kind == "h":
            lv, no, title = b[1], b[2], b[3]
            font = {2: "h2", 3: "h3"}.get(lv, "h4")
            txt = f"{no}  {title}" if no else title
            lh = self.m.line_h(font)
            top = (12 if lv == 2 else 6) * self.sp
            if self.y <= BODY_TOP + 1:
                top = 0
            hid = b[4] if len(b) > 4 else None

            def draw(x, y, pg, txt=txt, font=font, top=top):
                pg.items.append(("text", x + (0 if lv <= 2 else 4), y + top, txt, font, INK, "nw"))
                if hid:
                    self.heading_pages[(pid, hid)] = pg.number
                    self.heading_pos[(pid, hid)] = (len(self.pages) - 1, y)
            # 제목만 쪽 끝에 남지 않게 다음 블록 높이 일부를 함께 확보
            self._place([(top + lh + 8 * self.sp + 60, draw)], label, pid or None)
            self.y -= 60
            return
        makers = {
            "p": lambda: self._text_chunks(b[1], "body", indent=6),
            "field": lambda: self._memo_chunks(fk(b[1])),
            "kv": lambda: [self._kv_row(lab, fk(k)) for lab, k in b[1]] + [(10 * self.sp, lambda *a: None)],
            "table": lambda: self._table_chunks(fk(b[1])),
            "image": lambda: [self._image_chunk(fk(b[1]))],
            "files": lambda: [self._files_chunk(fk(b[1]))],
            "calc": lambda: self._calc_chunks(T.calc_lines(b[1], lambda k: self.p.get(full_key(pid, k)))),
        }
        if kind in makers:
            return self._place(self._fit_block(makers[kind]), label, pid or None)

    def _fit_block(self, make):
        """블록이 이 쪽에 조금 모자라면 그 블록의 줄·칸 간격만 줄여 이 쪽에 넣음 (글자 크기는 그대로)"""
        chunks = make()
        room = BODY_BOT - self.y
        total = sum(h for h, _ in chunks)
        if total <= room or self.y <= BODY_TOP + 1 or total > room * 1.35:
            return chunks
        keep = self.sp
        try:
            for s in self.SP_STEPS:
                if s >= keep:
                    continue
                self.sp = s
                c2 = make()
                if sum(h for h, _ in c2) <= room:
                    return c2
        finally:
            self.sp = keep
        return chunks

    # 문단
    def _text_chunks(self, text, font, indent=0, color=INK):
        lh = self.lh(font)
        lines = wrap(self.m, text, CW - indent, font)
        out = []
        for ln in lines:
            out.append((lh, lambda x, y, pg, ln=ln: pg.items.append(("text", x + indent, y, ln, font, color, "nw"))))
        out.append((6 * self.sp, lambda *a: None))
        return out

    def _label(self, key):
        return self.p.field(key).get("label", key)

    def _placeholder(self, key):
        f = self.p.field(key)
        h = f.get("hint")
        return f"[ {f.get('label', key)} ]  클릭하여 입력" + (f"  ·  {h}" if h else "")

    # 여러 줄 글 박스 (긴 글은 여러 쪽으로 나뉘어도 각 조각이 같은 칸)
    def _memo_chunks(self, key):
        filled = self.p.filled(key)
        txt = self.p.get(key) if filled else self._placeholder(key)
        font = "body" if filled else "tbl"
        lh = self.lh(font)
        lines = wrap(self.m, txt, CW - 16, font)
        out = []
        pad = 7 * self.sp
        n = len(lines)
        for i, ln in enumerate(lines):          # 한 줄씩 (쪽이 바뀌어도 줄 단위로 이어짐)
            top = pad if i == 0 else 0
            h = lh + top + (pad if i == n - 1 else 0)
            edges = ("t" if i == 0 else "") + ("b" if i == n - 1 else "")

            def draw(x, y, pg, ln=ln, h=h, top=top, edges=edges):
                pg.items.append(("box", x, y, CW, h, key, filled, edges))
                pg.items.append(("text", x + 8, y + top, ln, font, INK if filled else HINT, "nw"))
            out.append((h, draw))
        out.append((10 * self.sp, lambda *a: None))
        return out

    # 2열 표 한 줄
    def _kv_row(self, label, key):
        LW = 150
        filled = self.p.filled(key)
        t = self.p.field(key).get("type")
        if t in ("table", "files"):
            v = self.p.get(key)
            txt = "\n".join(" · ".join(map(str, r)) for r in v) if t == "table" else "\n".join(map(_short, v))
        else:
            txt = self.p.get(key)
        if not filled:
            txt = "클릭하여 입력" + (f" · {self.p.field(key).get('hint')}" if self.p.field(key).get("hint") else "")
        font = "tbl"
        lh = self.lh(font)
        lines = wrap(self.m, txt, CW - LW - 16, font)
        llines = wrap(self.m, label, LW - 12, "tbl")
        h = max(len(lines), len(llines)) * lh + 14 * self.sp

        def draw(x, y, pg):
            pg.items.append(("rect", x, y, LW, h, HEAD_BG, ""))
            pg.items.append(("line", x, y, x + CW, y, 1, GRID))
            pg.items.append(("line", x, y + h, x + CW, y + h, 1, GRID))
            yy = y + (h - len(llines) * lh) / 2
            for ln in llines:
                pg.items.append(("text", x + LW / 2, yy, ln, "tbl", INK, "n"))
                yy += lh
            pg.items.append(("box", x + LW + 2, y + 2, CW - LW - 4, h - 4, key, filled))
            yy = y + (h - len(lines) * lh) / 2
            for ln in lines:
                pg.items.append(("text", x + LW + 10, yy, ln, font, INK if filled else HINT, "nw"))
                yy += lh
        return (h, draw)

    # 표 박스
    def _table_chunks(self, key):
        f = self.p.field(key)
        cols = f.get("columns", [])
        rows = self.p.get(key) or []
        filled = self.p.filled(key)
        n = max(1, len(cols))
        # 글 길이에 맞춘 열 폭
        need = [max([self.m.width(c, "tblb")] + [self.m.width(str(r[i]) if i < len(r) else "", "tbl")
                                                   for r in rows]) + 14 for i, c in enumerate(cols)]
        tot = sum(need) or 1
        ws = [CW * w / tot for w in need]
        if tot < CW:
            ws = [w + (CW - tot) / n for w in need]
        ws = [max(w, 40) for w in ws]
        sc = CW / sum(ws)
        ws = [w * sc for w in ws]
        lh = self.lh("tbl")

        def row_chunk(cells, head=False, hint=None):
            fnt = "tblb" if head else "tbl"
            wrapped = [wrap(self.m, str(c), w - 8, fnt) for c, w in zip(cells, ws)]
            if hint:
                wrapped = [wrap(self.m, hint, CW - 16, "tbl")]
            h = max(len(w) for w in wrapped) * lh + 10 * self.sp

            def draw(x, y, pg):
                if head:
                    pg.items.append(("rect", x, y, CW, h, HEAD_BG, ""))
                pg.items.append(("line", x, y, x + CW, y, 1.5 if head else 1, GRID))
                pg.items.append(("line", x, y + h, x + CW, y + h, 1, GRID))
                if not head:
                    pg.items.append(("box", x + 1, y + 1, CW - 2, h - 2, key, filled))
                if hint:
                    pg.items.append(("text", x + 8, y + 5, wrapped[0][0], "tbl", HINT, "nw"))
                    return
                xx = x
                for i, (lines, w) in enumerate(zip(wrapped, ws)):
                    if i:
                        pg.items.append(("line", xx, y, xx, y + h, 1, GRID))
                    yy = y + (h - len(lines) * lh) / 2
                    for ln in lines:
                        pg.items.append(("text", xx + w / 2, yy, ln, fnt, INK, "n"))
                        yy += lh
                    xx += w
            return (h, draw)

        head = row_chunk(cols, head=True)
        if filled:
            body = [row_chunk(list(r) + [""] * (n - len(r))) for r in rows]
        else:
            body = [row_chunk([""] * n, hint=self._placeholder(key))]
        # 제목 줄만 쪽 끝에 남지 않게 첫 행과 묶음
        (h1, d1), (h2, d2) = head, body[0]
        out = [(h1 + h2, lambda x, y, pg, d1=d1, d2=d2, h1=h1: (d1(x, y, pg), d2(x, y + h1, pg)))] + body[1:]
        out.append((12 * self.sp, lambda *a: None))
        return out

    def _image_chunk(self, key):
        path = self.p.get(key)
        size = self.m.image_size(path) if path and os.path.exists(str(path)) else None
        if size:
            w, h = size
            sc = min(CW / w, 330 / h, 1.5)
            w, h = w * sc, h * sc

            def draw(x, y, pg):
                pg.items.append(("image", x + (CW - w) / 2, y + 4, w, h, path))
                pg.items.append(("box", x + (CW - w) / 2, y + 4, w, h, key, True))
                pg.items.append(("text", x + CW / 2, y + h + 8, f"< {self._label(key)} >", "tbl", INK, "n"))
            return (h + 30, draw)

        def draw(x, y, pg):
            pg.items.append(("box", x + 60, y + 4, CW - 120, 110, key, False))
            pg.items.append(("text", x + CW / 2, y + 50, f"[ 그림: {self._label(key)} ]  클릭하여 그림 넣기",
                             "tbl", HINT, "n"))
        return (124, draw)

    def _files_chunk(self, key):
        files = self.p.get(key) or []
        lh = self.lh("tbl")
        filled = bool(files)
        lines = ([f"📎 {self._label(key)} — 첨부 {len(files)}개 (보고서 출력 시 이 위치에 들어감)"]
                 + [f"    {i + 1}. {_short(f)}" for i, f in enumerate(files)]) if filled else \
            [f"[ 첨부: {self._label(key)} ]  클릭하여 파일 첨부 (PDF · 그림 — 출력 시 이 위치에 들어감)"]
        h = len(lines) * lh + 14 * self.sp
        # 첨부 그림은 미리보기로 (Word 에서도 이 위치에 들어감)
        thumbs = []
        for f in files:
            if str(f).lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif")) and os.path.exists(f):
                sz = self.m.image_size(f)
                if sz:
                    sc = min((CW - 20) / sz[0], 220 / sz[1])
                    thumbs.append((f, sz[0] * sc, sz[1] * sc))
        th = sum(t[2] + 8 for t in thumbs)

        def draw(x, y, pg):
            pg.items.append(("box", x, y, CW, h + th, key, filled))
            yy = y + 7
            for ln in lines:
                pg.items.append(("text", x + 10, yy, ln, "tbl", INK if filled else HINT, "nw"))
                yy += lh
            yy = y + h
            for f, w, hh in thumbs:
                pg.items.append(("image", x + (CW - w) / 2, yy, w, hh, f))
                yy += hh + 8
        return (h + th + 10 * self.sp, draw)

    def _calc_chunks(self, lines):
        lh = self.lh("tbl")
        wl = []
        for ln in lines:
            wl += wrap(self.m, ln, CW - 24, "tbl")
        h = len(wl) * lh + 12 * self.sp

        def draw(x, y, pg):
            pg.items.append(("rect", x, y, CW, h, "#EEF4FF", "#B9CCF0"))
            yy = y + 6
            for ln in wl:
                pg.items.append(("text", x + 12, yy, ln, "tbl", "#1E3A8A", "nw"))
                yy += lh
        return [(h + 10 * self.sp, draw)]

    # 표지
    def _cover(self):
        pg = self.pages[-1]
        it = pg.items
        X0, X1 = 70, PAGE_W - 70
        W = X1 - X0
        it.append(("rect", X0 - 8, 40, W + 16, 770, "", "#888888"))
        it.append(("box", X0, 48, 120, 20, "doc_no", self.p.filled("doc_no")))
        it.append(("text", X0 + 6, 51, self.p.get("doc_no") or "도서번호", "tbl",
                   INK if self.p.filled("doc_no") else HINT, "nw"))
        it.append(("line", X0 - 8, 70, X1 + 8, 70, 1, "#888888"))
        it.append(("text", PAGE_W / 2, 140, T.REPORT_TITLE, "cover", INK, "n"))
        it.append(("text", PAGE_W / 2, 186, T.REPORT_SUB, "coversub", INK, "n"))
        pn = self.p.get("project_name")
        it.append(("box", X0 + 30, 218, W - 60, 36, "project_name", bool(pn)))
        it.append(("text", PAGE_W / 2, 225, pn or "[ 공사명 ] 클릭하여 입력", "cover2", INK if pn else HINT, "n"))
        # 표지 문구
        lh = self.m.line_h("tbl") + 4
        lines = wrap(self.m, self.p.get("cover_text"), W - 16, "tbl")
        y = 290
        h = len(lines) * lh + 10
        it.append(("box", X0, y, W, h, "cover_text", self.p.filled("cover_text")))
        for ln in lines:
            it.append(("text", X0 + 8, y + 5, ln, "tbl", INK, "nw"))
            y += lh
        # 설계 단계 이력 (아래에서 위로 쌓이는 표)
        cols = T.FIELDS["revisions"]["columns"]
        rows = [r for r in self.p.get("revisions") if any(str(c).strip() for c in r)]
        ws = [0.09, 0.14, 0.27, 0.2, 0.15, 0.15]
        rh = 20
        nrows = max(len(rows), 5) + 1
        ty = 590 - nrows * rh
        it.append(("box", X0, ty, W, nrows * rh, "revisions", bool(rows)))
        disp = [[""] * 6] * (nrows - 1 - len(rows)) + list(reversed(rows)) + [cols]
        for ri, r in enumerate(disp):
            yy = ty + ri * rh
            it.append(("line", X0, yy, X1, yy, 1, GRID))
            xx = X0
            for ci, w in enumerate(ws):
                cw = W * w
                if ci:
                    it.append(("line", xx, yy, xx, yy + rh, 1, GRID))
                txt = str(r[ci]) if ci < len(r) else ""
                it.append(("text", xx + cw / 2, yy + 5, txt, "tblb" if ri == nrows - 1 else "tbl", INK, "n"))
                xx += cw
        it.append(("line", X0, 590, X1, 590, 1.5, INK))
        # 회사
        y = 612
        it.append(("text", PAGE_W / 2, y, T.COMPANY, "cover2", INK, "n"))
        it.append(("text", PAGE_W / 2, y + 26, T.COMPANY_EN, "tbl", MUTED, "n"))
        y = 670
        LW = 120
        for lab, key, hgt in (("대 표 이 사\n건축구조기술사", "ceo", 40), ("등 록 번 호", "reg_no", 24),
                              ("사업장주소", "address", 54)):
            it.append(("rect", X0, y, LW, hgt, HEAD_BG, GRID))
            ll = lab.split("\n")
            for i, ln in enumerate(ll):
                it.append(("text", X0 + LW / 2, y + hgt / 2 - len(ll) * 7 + i * 14, ln, "tbl", INK, "n"))
            f = self.p.filled(key)
            it.append(("box", X0 + LW + 2, y + 1, W - LW - 3, hgt - 2, key, f))
            vl = wrap(self.m, self.p.get(key) if f else self._placeholder(key), W - LW - 16, "tbl")[:3]
            for i, ln in enumerate(vl):
                it.append(("text", X0 + LW + 10, y + hgt / 2 - len(vl) * 7 + i * 14, ln, "tbl",
                           INK if f else HINT, "nw"))
            y += hgt

    # 목차
    def _toc_chunks(self):
        out = []
        lh = self.lh("body", 9)

        def line(txt, x_ind, font, num=None):
            def draw(x, y, pg):
                pg.items.append(("text", x + x_ind, y, txt, font, INK, "nw"))
                if num is not None:
                    tw = self.m.width(txt, font)
                    dots = x + x_ind + tw + 12
                    while dots < x + CW - 40:
                        pg.items.append(("text", dots, y, "·", "body", MUTED, "nw"))
                        dots += 7
                    pg.items.append(("text", x + CW, y, str(num), font, INK, "ne"))
            return (lh, draw)

        out.append((44 * max(0.8, self.sp), lambda x, y, pg: pg.items.append(("text", x, y, "목       차", "h1", INK, "nw"))))
        for part in self.p.parts:
            pid = part["id"]
            out.append(line(f"※ {part['name']}", 0, "h4"))
            for b in self.streams[pid][0]:
                if b[0] == "divider":
                    out.append((6 * self.sp, lambda *a: None))
                    out.append(line(f"{b[1]}. {b[2]}", 0, "h4"))
                elif b[0] == "h" and b[1] <= 3:
                    num = self.toc_numbers.get((pid, b[4]), "")
                    ind = 14 if b[1] == 2 else 30
                    out.append(line(f"{b[2]}  {b[3]}", ind, "body", num))
            out.append((22 * self.sp, lambda *a: None))
        return out

    def _divider(self, b, part):
        pg = self.pages[-1]
        pid = part["id"]
        self.heading_pages[(pid, b[3])] = pg.number
        self.heading_pos[(pid, b[3])] = (len(self.pages) - 1, BODY_TOP)
        it = pg.items
        it.append(("text", PAGE_W - MR - 20, 300, f"{b[1]}. {b[2]}", "h1", INK, "ne"))
        y = 360
        inside = False
        for h in self.streams[pid][0]:
            if h[0] == "divider":
                inside = h[3] == b[3]
            elif inside and h[0] == "h" and h[1] <= 3:
                it.append(("text", PAGE_W - MR - 20, y, f"{h[2]}  {h[3]}",
                           "h4" if h[1] == 2 else "small", INK, "ne"))
                y += 26 if h[1] == 2 else 20
