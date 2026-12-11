# -*- coding: utf-8 -*-
"""Word(.docx) 내보내기 — 화면의 보고서 틀과 같은 순서 (표지 · 목차 · 구역별 1~3장)

· 목차는 Word 목차 필드로 넣음 (Word 에서 열 때 '필드 업데이트' → 쪽 번호 채워짐)
· 첨부(files) 중 PDF 는 쪽마다 그림으로, 그림 파일은 그대로 그 위치에 들어감 (PDF 는 pymupdf 필요)
"""
import os
import tempfile

from . import template as T
from .project import full_key

FONT = "맑은 고딕"


def _need_docx():
    try:
        import docx  # noqa: F401
        return True
    except ImportError:
        return False


def _font(run, size=None, bold=None):
    from docx.oxml.ns import qn
    run.font.name = FONT
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), FONT)
    if size:
        from docx.shared import Pt
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold


def _field(paragraph, instr):
    """Word 필드 (PAGE, TOC …)"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    r = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = instr
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    r._r.append(b); r._r.append(t); r._r.append(s)
    r2 = paragraph.add_run("(Word 에서 F9 로 목차 업데이트)" if instr.startswith("TOC") else "")
    _font(r2, 9)
    r2._r.append(e)


def _shade(cell, color="E5E7EB"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcpr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), color)
    tcpr.append(sh)


def _cell_text(cell, text, bold=False, size=9, center=True):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    cell.text = ""
    lines = str(text).split("\n")
    p = cell.paragraphs[0]
    for i, ln in enumerate(lines):
        if i:
            p = cell.add_paragraph()
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _font(p.add_run(ln), size, bold)


class DocxWriter:
    def __init__(self, project, log=None):
        self.p = project
        self.log = log or (lambda s: None)
        self.tmp = tempfile.mkdtemp(prefix="strpt_")
        self.missing = []

    def write(self, path):
        from docx import Document
        from docx.shared import Mm, Pt
        from docx.oxml.ns import qn
        doc = self.doc = Document()
        st = doc.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(10)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        for lv, sz in ((1, 18), (2, 13), (3, 11)):
            hs = doc.styles[f"Heading {lv}"]
            hs.font.name = FONT
            hs.font.size = Pt(sz)
            hs.font.color.rgb = None
            hs.element.get_or_add_rPr()
            rpr = hs.element.rPr
            rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = rpr.makeelement(qn("w:rFonts"), {})
                rpr.append(rf)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia"):
                rf.set(qn(a), FONT)
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.left_margin = sec.right_margin = Mm(22)
        sec.top_margin, sec.bottom_margin = Mm(25), Mm(22)
        sec.different_first_page_header_footer = True
        self._header_footer(sec)

        for _, blocks in T.FRONT_PAGES:
            for b in blocks:
                self._block(b, "")
        from .outline import stream
        for part in self.p.parts:
            blocks, _ = stream(self.p.part(part["id"]))
            self._page_break()
            self.doc.add_heading(f"※ {part['name']}", level=1)
            for b in blocks:
                if b[0] == "divider":
                    self._page_break()
                    self._divider(b, blocks)
                    self._page_break()
                    continue
                if b[0] == "h" and b[1] <= 3 and b[5]:          # '새 쪽에서 시작' 지정한 절
                    self._page_break()
                self._block(b, part["id"])
        doc.save(path)
        return path

    # ── 머리말·꼬리말 ──
    def _header_footer(self, sec):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _font(hp.add_run(self.p.get("project_name") or ""), 8, True)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _field(fp, "PAGE")
        fp2 = sec.footer.add_paragraph()
        fp2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _font(fp2.add_run(T.COMPANY), 8, True)

    def _page_break(self):
        from docx.enum.text import WD_BREAK
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def _para(self, text, size=10, bold=False, align=None, indent=None):
        from docx.shared import Pt
        p = self.doc.add_paragraph()
        if align is not None:
            p.alignment = align
        if indent:
            p.paragraph_format.left_indent = Pt(indent)
        _font(p.add_run(str(text)), size, bold)
        return p

    # ── 블록 ──
    def _block(self, b, pid):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        k = b[0]
        get = (lambda key: self.p.get(full_key(pid, key)))
        if k == "cover":
            return self._cover()
        if k == "toc":
            self._page_break()
            self._para("목       차", 18, True)
            _field(self.doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u')
            return
        if k == "h":
            if b[1] <= 3 and b[2]:
                self.doc.add_heading(f"{b[2]}  {b[3]}", level=min(3, b[1]))
            else:
                self._para(b[3], 10, True)
            return
        if k == "p":
            return self._para(b[1])
        if k == "field":
            v = get(b[1])
            if str(v).strip():
                for ln in str(v).split("\n"):
                    self._para(ln, indent=4)
            return
        if k == "kv":
            rows = [(lab, get(key), self.p.field(full_key(pid, key))) for lab, key in b[1]]
            t = self.doc.add_table(rows=len(rows), cols=2)
            t.style = "Table Grid"
            for i, (lab, v, f) in enumerate(rows):
                if f.get("type") == "table":
                    v = "\n".join(" · ".join(map(str, r)) for r in v)
                _cell_text(t.cell(i, 0), lab, size=9)
                _shade(t.cell(i, 0))
                _cell_text(t.cell(i, 1), v, size=9, center=False)
            self._widths(t, [0.3, 0.7])
            self.doc.add_paragraph()
            return
        if k == "table":
            f = self.p.field(b[1])
            cols = f.get("columns", [])
            rows = get(b[1]) or []
            if not rows:
                return
            t = self.doc.add_table(rows=1 + len(rows), cols=len(cols))
            t.style = "Table Grid"
            for c, name in enumerate(cols):
                _cell_text(t.cell(0, c), name, bold=True)
                _shade(t.cell(0, c))
            for r, row in enumerate(rows):
                for c in range(len(cols)):
                    _cell_text(t.cell(r + 1, c), row[c] if c < len(row) else "")
            self.doc.add_paragraph()
            return
        if k == "image":
            path = get(b[1])
            if path and os.path.exists(path):
                self._picture(path, 150)
                self._para(f"< {self.p.field(b[1]).get('label', '')} >", 9, False, WD_ALIGN_PARAGRAPH.CENTER)
            return
        if k == "calc":
            val = get
            for ln in T.calc_lines(b[1], val):
                self._para(ln, 9, False, indent=8)
            return
        if k == "files":
            for f in get(b[1]) or []:
                self._attach(f)

    def _divider(self, b, blocks):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        self.doc.add_heading(f"{b[1]}. {b[2]}", level=1)
        inside = False
        for h in blocks:
            if h[0] == "divider":
                inside = h[3] == b[3]
            elif inside and h[0] == "h" and h[1] == 2:
                self._para(f"{h[2]}  {h[3]}", 10, False, WD_ALIGN_PARAGRAPH.RIGHT)

    def _widths(self, t, ratios):
        from docx.shared import Mm
        for row in t.rows:
            for c, r in zip(row.cells, ratios):
                c.width = Mm(166 * r)

    def _picture(self, path, width_mm=166, max_h_mm=None):
        from docx.shared import Mm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            if max_h_mm:
                from PIL import Image
                with Image.open(path) as im:
                    w, h = im.size
                if h / w * width_mm > max_h_mm:
                    width_mm = max_h_mm * w / h
            p.add_run().add_picture(path, width=Mm(width_mm))
        except Exception as e:  # noqa: BLE001
            self.missing.append(f"{os.path.basename(path)} ({e})")

    def _attach(self, f):
        if not os.path.exists(f):
            self.missing.append(f"{os.path.basename(f)} (파일 없음)")
            return
        ext = os.path.splitext(f)[1].lower()
        if ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif"):
            self._page_break()
            return self._picture(f, 166, 235)
        if ext == ".pdf":
            try:
                import fitz  # pymupdf
            except ImportError:
                try:
                    import pymupdf as fitz
                except ImportError:
                    self.missing.append(f"{os.path.basename(f)} (PDF 쪽 넣기는 pymupdf 필요)")
                    return self._para(f"[첨부] {os.path.basename(f)}", 9)
            d = fitz.open(f)
            self.log(f"첨부 PDF {os.path.basename(f)} — {d.page_count}쪽")
            for i in range(d.page_count):
                pg = d[i]
                if pg.rect.width > pg.rect.height:          # 가로 쪽은 세워서
                    pg.set_rotation((pg.rotation + 90) % 360)
                out = os.path.join(self.tmp, f"{abs(hash(f))}_{i}.png")
                pg.get_pixmap(dpi=120).save(out)
                self._page_break()
                self._picture(out, 166, 240)
            return
        self._para(f"[첨부] {os.path.basename(f)}", 9)

    def _cover(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH as A
        C = A.CENTER
        self._para(self.p.get("doc_no"), 9)
        for _ in range(3):
            self.doc.add_paragraph()
        self._para(T.REPORT_TITLE, 28, True, C)
        self._para(T.REPORT_SUB, 10, True, C)
        self._para(self.p.get("project_name"), 18, True, C)
        self.doc.add_paragraph()
        self._para(self.p.get("cover_text"), 9)
        self.doc.add_paragraph()
        cols = T.FIELDS["revisions"]["columns"]
        rows = [r for r in self.p.get("revisions") if any(str(c).strip() for c in r)]
        t = self.doc.add_table(rows=len(rows) + 1, cols=len(cols))
        t.style = "Table Grid"
        for i, r in enumerate(reversed(rows)):
            for c in range(len(cols)):
                _cell_text(t.cell(i, c), r[c] if c < len(r) else "")
        for c, n in enumerate(cols):
            _cell_text(t.cell(len(rows), c), n, bold=True)
            _shade(t.cell(len(rows), c))
        self.doc.add_paragraph()
        self._para(T.COMPANY, 16, True, C)
        t = self.doc.add_table(rows=3, cols=2)
        t.style = "Table Grid"
        for i, (lab, key) in enumerate((("대표이사 / 건축구조기술사", "ceo"), ("등록번호", "reg_no"),
                                        ("사업장주소", "address"))):
            _cell_text(t.cell(i, 0), lab)
            _shade(t.cell(i, 0))
            _cell_text(t.cell(i, 1), self.p.get(key), center=False)
        self._widths(t, [0.3, 0.7])


def export(project, path, log=None):
    if not _need_docx():
        raise RuntimeError("python-docx 가 없습니다.  pip install python-docx")
    w = DocxWriter(project, log)
    w.write(path)
    return w.missing
