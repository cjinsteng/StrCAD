# -*- coding: utf-8 -*-
"""정기점검 최종보고서 → 한글(.hwpx) · 워드(.docx).  한글 · 워드 프로그램이 없어도 만들어짐

어플 mobile/modules/insp/out.js 를 옮긴 것 (한쪽을 고치면 다른 쪽도 — tests/test_same_as_app.py 가 확인).
docx(M, path) · hwpx(M, path)      M = report.build() 결과.  내용 · 글자 크기 · 여백은 report.py 에서 고침
"""
import io
import math
import re
import zipfile

from PIL import Image, ImageOps

from .report import HEAD, LINE, PAGE, SET, ST, downs, gaps, high, paper, rows_of, runs, size, spans

SOFT = "#F3F5F8"                                              # 사진 넣는 자리 바탕
KEYS = list(ST)
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _r(x):
    return math.floor(x + 0.5)


def esc(s):
    s = re.sub("[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]", "", "" if s is None else str(s))
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _lines(s):
    return re.split(r"\r?\n", "" if s is None else str(s))


def fit_pic(p, w, h):
    """칸 안에 비율대로 (mm)"""
    k = min(w / p["w"], h / p["h"])
    return p["w"] * k, p["h"] * k


def back(c):
    """칸 바탕색"""
    if str(c.get("bg")).startswith("#"):
        return c["bg"]
    return "" if not c.get("bg") else SOFT if c.get("s") == "ph" else HEAD


def jpeg(p):
    """보고서에 넣을 크기로 줄인 JPEG → (바이트, w, h).  앱과 같은 크기: 가로 사진 1280, 세로 1600 px"""
    with Image.open(p["path"]) as im:
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im).convert("RGB")
        side = 1600 if im.height > im.width * 1.15 else 1280
        im.thumbnail((side, side), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85, icc_profile=icc)
        return b.getvalue(), im.width, im.height


def _pack(files, path):
    """files = [(이름, 글 또는 바이트)] — 첫 파일(mimetype)과 사진은 압축하지 않음"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            raw = name == "mimetype" or name.endswith(".jpg")
            z.writestr(name, data, zipfile.ZIP_STORED if raw else zipfile.ZIP_DEFLATED)


def _pics(M):
    """사진 → {번호, bytes, w, h} (번호 = 파일 이름)"""
    out = {}
    for i, p in enumerate(M["imgs"]):
        b, w, h = jpeg(p)
        out[id(p)] = {"i": i + 1, "bytes": b, "w": w, "h": h}
    return out


# ------------------------------------------------------------------ 워드 (.docx)
def docx_parts(M, pics):
    pg = M.get("pg") or paper()
    tw, emu = (lambda mm: _r(mm * 56.6929)), (lambda mm: _r(mm * 36000))
    F = '<w:rFonts w:ascii="맑은 고딕" w:hAnsi="맑은 고딕" w:eastAsia="맑은 고딕" w:cs="맑은 고딕"/>'
    n = 0

    def run(t, o):
        z, c, f = o["z"], o["c"], o["f"]
        col = f'<w:color w:val="{c[1:]}"/>' if c else ""
        face = f'<w:rFonts w:ascii="{f}" w:hAnsi="{f}" w:eastAsia="{f}" w:cs="{f}"/>' if f else ""
        return (f'<w:r><w:rPr>{face}{"<w:b/>" if o["b"] else ""}{"<w:i/>" if o["i"] else ""}{col}<w:sz w:val="{int(z * 2)}"/><w:szCs w:val="{int(z * 2)}"/>{"<w:u w:val=" + chr(34) + "single" + chr(34) + "/>" if o["u"] else ""}</w:rPr>'
                f'<w:t xml:space="preserve">{esc(t)}</w:t></w:r>')

    def text(q, k, keep=0, brk=0, cell=0):
        """글 → 문단 (줄 바꿈마다 하나)"""
        L, (z, lh) = rows_of(q, k), size(q, k)
        return "".join(para(k, "".join(run(*x) for x in L[i] or [("", runs({}, k)[0][1])]), keep, brk and not i, cell, q=(q.get("al"), z, lh), mv=q, mid=(i > 0, i < len(L) - 1)) for i in range(len(L)))

    def indent(q):
        a, li, ri = (q.get(x) or 0 for x in ("ind", "li", "ri"))
        return f'<w:ind w:left="{tw(li + max(0, -a))}" w:right="{tw(ri)}" w:{"hanging" if a < 0 else "firstLine"}="{tw(abs(a))}"/>' if a or li or ri else ""

    # 줄 높이를 정해 두어 글꼴이 달라도 쪽이 밀리지 않게 함 (사진이 있는 문단은 빼고)
    def para(k, inner, keep=0, brk=0, cell=0, pic=0, q=(None, None, LINE), mid=(0, 0), mv=None):
        z, _, _, al, pre, post = ST[k]
        if mv and not cell:
            pre, post = gaps(dict(mv, s=k))
        al, z, pre, post = q[0] or al, q[1] or z, 0 if mid[0] else pre, 0 if mid[1] else post
        line = "" if pic else f' w:line="{_r(z * 20 * q[2])}" w:lineRule="exact"'
        lvl = f'<w:outlineLvl w:val="{int(k[1]) - 1}"/>' if k in ("h1", "h2") else ""
        return (f'<w:p><w:pPr>{"<w:keepNext/>" if keep else ""}{"<w:pageBreakBefore/>" if brk else ""}'
                f'<w:spacing w:before="{0 if cell else tw(pre)}" w:after="{0 if cell else tw(post)}"{line}/>{indent(mv or {})}<w:jc w:val="{"both" if al == "JUSTIFY" else al.lower()}"/>{lvl}</w:pPr>{inner}</w:p>')

    def gap(mm, brk=0):
        return (f'<w:p><w:pPr>{"<w:pageBreakBefore/>" if brk else ""}<w:spacing w:before="0" w:after="0" w:line="{max(20, tw(mm))}" w:lineRule="exact"/></w:pPr></w:p>')

    def image(p, w, h):
        nonlocal n
        a, b = (emu(v) for v in fit_pic(p, w, h))
        n += 1
        i = p["i"]
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{a}" cy="{b}"/><wp:docPr id="{n}" name="사진 {n}"/><a:graphic>'
                f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{i}.jpg"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="p{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{a}" cy="{b}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def cell(c, w, keep, down=1):
        k, bg = c.get("s") or "td", back(c)
        shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{bg[1:]}"/>' if bg else ""
        inner = (para("tc", image(pics[id(c["img"])], w - 4, c["h"] - 1), keep, cell=1, pic=1) if c.get("img")
                 else text(c, k, keep, cell=1))
        many = f'<w:gridSpan w:val="{c["span"]}"/>' if c.get("span", 1) > 1 else ""
        many += "<w:vMerge/>" if c.get("up") else '<w:vMerge w:val="restart"/>' if down > 1 else ""
        return f'<w:tc><w:tcPr><w:tcW w:w="{tw(w)}" w:type="dxa"/>{many}{shd}<w:vAlign w:val="center"/></w:tcPr>{inner}</w:tc>'

    def tbl(b):
        W = b["W"]
        bd = "".join(f'<w:{k} w:val="single" w:sz="4" w:space="0" w:color="9AA5B4"/>' for k in ("top", "left", "bottom", "right", "insideH", "insideV"))
        rows, mid = [], '<w:jc w:val="center"/>' if sum(W) < pg["tw"] - 0.5 else ""      # 좁은 표 · 사진은 가운데
        for i, r in enumerate(b["rows"]):
            mm = max(0, *(c.get("h") or 0 for c in r["c"]))
            rule = "exact" if any(c.get("img") for c in r["c"]) else "atLeast"
            hh = f'<w:trHeight w:val="{tw(mm + 2.4)}" w:hRule="{rule}"/>' if mm else ""
            rows.append(f'<w:tr><w:trPr><w:cantSplit/>{hh}{"<w:tblHeader/>" if b.get("head") and not i else ""}</w:trPr>'
                        + "".join(cell(c, w, r.get("with"), downs(b["rows"], i, x)) for c, x, w in spans(r, W)) + "</w:tr>")
        return (f'<w:tbl><w:tblPr><w:tblW w:w="{tw(sum(W))}" w:type="dxa"/>{mid}{f"<w:tblBorders>{bd}</w:tblBorders>" if b.get("line") else ""}<w:tblLayout w:type="fixed"/>'
                '<w:tblCellMar><w:top w:w="68" w:type="dxa"/><w:left w:w="102" w:type="dxa"/><w:bottom w:w="68" w:type="dxa"/><w:right w:w="102" w:type="dxa"/></w:tblCellMar></w:tblPr>'
                f'<w:tblGrid>{"".join(f"""<w:gridCol w:w="{tw(x)}"/>""" for x in W)}</w:tblGrid>{"".join(rows)}</w:tbl>')
    body = []
    for pi, page in enumerate(M["pages"]):
        for i, b in enumerate(page):
            brk, pre = bool(pi and not i), page[i - 1] if i else None
            if b["k"] == "g":
                body.append(gap(b["h"], brk))
            elif b["k"] == "p":
                body.append(text(b, b["s"], b.get("keep"), brk))
            else:
                body.append((gap(0, 1) if brk else gap(0) if pre and pre["k"] == "t" else "") + tbl(b))
    body = "".join(body) + gap(0)
    NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
    RT, RP = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    types = "".join(f'<Override PartName="/word/{k}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{"document.main" if k == "document" else k}+xml"/>'
                    for k in ("document", "styles", "header", "footer"))

    def small(al, inner):
        return f'<w:p><w:pPr><w:jc w:val="{al}"/></w:pPr>{inner}</w:p>'

    def num(t):
        return f'<w:r><w:rPr><w:sz w:val="18"/></w:rPr>{t}</w:r>'
    def field(name, v):
        return (num('<w:fldChar w:fldCharType="begin"/>') + num(f'<w:instrText xml:space="preserve"> {name} </w:instrText>') + num('<w:fldChar w:fldCharType="separate"/>')
                + num(f"<w:t>{v}</w:t>") + num('<w:fldChar w:fldCharType="end"/>'))
    foot, plain = field("PAGE", 1), runs({}, "small")[0][1]
    if pg["no"] == "- 1 -":
        foot = num('<w:t xml:space="preserve">- </w:t>') + foot + num('<w:t xml:space="preserve"> -</w:t>')
    elif pg["no"] == "1 / 9":                                 # 시작 번호를 바꿨으면 전체 쪽 수도 그만큼 달라 글로 적음
        n = len(M["pages"]) + pg["n1"] - 2
        foot += num('<w:t xml:space="preserve"> / </w:t>') + (field("NUMPAGES", n) if pg["n1"] == 2 else num(f"<w:t>{n}</w:t>"))
    elif not pg["no"]:
        foot = ""
    if pg["ft"] and (not foot or pg["fta"] == pg["noa"]):
        foot = small(pg["fta"].lower(), run(pg["ft"], plain) + (num('<w:t xml:space="preserve">   </w:t>') + foot if foot else ""))
    elif pg["ft"]:                                            # 한 줄에 왼쪽 · 가운데 · 오른쪽
        at = {pg["fta"]: run(pg["ft"], plain), pg["noa"]: foot}
        foot = (f'<w:p><w:pPr><w:tabs><w:tab w:val="center" w:pos="{tw(pg["tw"] / 2)}"/><w:tab w:val="right" w:pos="{tw(pg["tw"])}"/></w:tabs></w:pPr>'
                + "<w:r><w:tab/></w:r>".join(at.get(k, "") for k in ("LEFT", "CENTER", "RIGHT")) + "</w:p>")
    else:
        foot = small(pg["noa"].lower(), foot)
    head = M["title"] if pg["hd"] is None else pg["hd"]
    start = f'<w:pgNumType w:start="{pg["n1"] - 1}"/>' if pg["n1"] != 2 else ""
    L = [pics[id(p)] for p in M["imgs"]]
    return [
        ("[Content_Types].xml", XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         f'<Default Extension="xml" ContentType="application/xml"/><Default Extension="jpg" ContentType="image/jpeg"/>{types}</Types>'),
        ("_rels/.rels", XML + RP + f'<Relationship Id="r1" Type="{RT}officeDocument" Target="word/document.xml"/></Relationships>'),
        ("word/_rels/document.xml.rels", XML + RP + "".join(f'<Relationship Id="{k}" Type="{RT}{k}" Target="{k}.xml"/>' for k in ("styles", "header", "footer"))
         + "".join(f'<Relationship Id="p{p["i"]}" Type="{RT}image" Target="media/{p["i"]}.jpg"/>' for p in L) + "</Relationships>"),
        ("word/styles.xml", XML + f'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr>{F}<w:sz w:val="22"/>'
         '<w:lang w:val="ko-KR" w:eastAsia="ko-KR"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="a"><w:name w:val="Normal"/></w:style></w:styles>'),
        ("word/header.xml", XML + f'<w:hdr {NS}>{small(pg["hda"].lower(), run(head, plain))}</w:hdr>'),
        ("word/footer.xml", XML + f'<w:ftr {NS}>{foot}</w:ftr>'),
        ("word/document.xml", XML + f'<w:document {NS}><w:body>{body}<w:sectPr><w:headerReference w:type="default" r:id="header"/><w:footerReference w:type="default" r:id="footer"/>'
         f'<w:pgSz w:w="{tw(PAGE["w"])}" w:h="{tw(PAGE["h"])}"/><w:pgMar w:top="{tw(pg["top"])}" w:right="{tw(pg["right"])}" w:bottom="{tw(pg["bottom"])}" w:left="{tw(pg["left"])}" '
         f'w:header="{tw(pg["head"])}" w:footer="{tw(pg["foot"])}" w:gutter="0"/>{start}<w:titlePg/></w:sectPr></w:body></w:document>'),
        *((f'word/media/{p["i"]}.jpg', p["bytes"]) for p in L)]


# ------------------------------------------------------------------ 한글 (.hwpx = OWPML, KS X 6101).  길이 단위 HWPUNIT = 1/7200 인치
def HU(mm):
    return _r(mm * 283.465)


HN = (" ".join(f'xmlns:{k}="http://www.hancom.co.kr/hwpml/2011/{v}"' for k, v in (("ha", "app"), ("hp", "paragraph"), ("hs", "section"), ("hc", "core"), ("hh", "head")))
      + ' xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf/"')
LANG = ("HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER")


def _header(X):
    """X = 직접 고친 글에만 쓰인 모양 {"ch": [글자], "pa": [문단], "bg": [칸 바탕색], "face": [글꼴]}"""
    def per(v):
        return " ".join(f'{x.lower()}="{v}"' for x in LANG)

    def bd(i, t, face=""):
        side = "".join(f'<hh:{k}Border type="{t}" width="0.12 mm" color="#7A8699"/>' for k in ("left", "right", "top", "bottom"))
        fill = f'<hc:fillBrush><hc:winBrush faceColor="{face}" hatchColor="#999999" alpha="0"/></hc:fillBrush>' if face else ""
        return (f'<hh:borderFill id="{i}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0"><hh:slash type="NONE" Crooked="0" isCounter="0"/>'
                f'<hh:backSlash type="NONE" Crooked="0" isCounter="0"/>{side}<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>{fill}</hh:borderFill>')

    def ch(i, s):
        z, b, c, it, u, f = s
        return (f'<hh:charPr id="{i}" height="{_r(z * 100)}" textColor="{c or "#000000"}" shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="2">'
                f'<hh:fontRef {per(X["face"].index(f) + 1 if f else 0)}/><hh:ratio {per(100)}/><hh:spacing {per(0)}/><hh:relSz {per(100)}/><hh:offset {per(0)}/>{"<hh:italic/>" if it else ""}{"<hh:bold/>" if b else ""}'
                f'<hh:underline type="{"BOTTOM" if u else "NONE"}" shape="SOLID" color="#000000"/><hh:strikeout shape="NONE" color="#000000"/><hh:outline type="NONE"/>'
                '<hh:shadow type="NONE" color="#C0C0C0" offsetX="10" offsetY="10"/></hh:charPr>')

    def pa(i, al, pre, post, keep, lh=LINE, mv=None):
        def gap(k):
            n = [HU(x) * k for x in (mv[0], mv[1], mv[2], pre, post)]
            return ("<hh:margin>" + "".join(f'<hc:{t} value="{v}" unit="HWPUNIT"/>' for t, v in zip(("intent", "left", "right", "prev", "next"), n))
                    + f'</hh:margin><hh:lineSpacing type="PERCENT" value="{_r(lh * 100)}" unit="HWPUNIT"/>')
        if mv:                                                # 한글이 저장하는 모양: 새 판은 case 의 값, 옛 판은 default 의 값(두 배로 적음)을 읽음
            space = f'<hp:switch><hp:case hp:required-namespace="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar">{gap(1)}</hp:case><hp:default>{gap(2)}</hp:default></hp:switch>'
        else:
            space = ('<hh:margin><hc:intent value="0" unit="HWPUNIT"/><hc:left value="0" unit="HWPUNIT"/>'
                     f'<hc:right value="0" unit="HWPUNIT"/><hc:prev value="{HU(pre)}" unit="HWPUNIT"/><hc:next value="{HU(post)}" unit="HWPUNIT"/></hh:margin>'
                     f'<hh:lineSpacing type="PERCENT" value="{_r(lh * 100)}" unit="HWPUNIT"/>')
        return (f'<hh:paraPr id="{i}" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" suppressLineNumbers="0" checked="0"><hh:align horizontal="{al}" vertical="BASELINE"/>'
                f'<hh:heading type="NONE" idRef="0" level="0"/><hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="KEEP_WORD" widowOrphan="0" keepWithNext="{keep}" keepLines="0" '
                'pageBreakBefore="0" lineWrap="BREAK"/><hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
                f'{space}<hh:border borderFillIDRef="2" offsetLeft="0" offsetRight="0" offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/></hh:paraPr>')
    # 문단 모양은 글자 모양마다 둘: 본문용 · 표 안용
    PA = [x for k in KEYS for x in ((ST[k][3], ST[k][4], ST[k][5], 1 if k.startswith("h") else 0), (ST[k][3], 0, 0, 0))] + X["pa"]
    CH = [(*ST[k][:3], 0, 0, "") for k in KEYS] + X["ch"]
    line6 = bd(6, "NONE").replace('<hh:bottomBorder type="NONE" width="0.12 mm" color="#7A8699"/>', '<hh:bottomBorder type="SOLID" width="0.4 mm" color="#111111"/>')
    fonts = "".join(f'<hh:fontface lang="{x}" fontCnt="{1 + len(X["face"])}">{"".join(f"""<hh:font id="{i}" face="{f}" type="TTF" isEmbedded="0"/>""" for i, f in enumerate(["맑은 고딕"] + X["face"]))}</hh:fontface>' for x in LANG)
    return (XML + f'<hh:head {HN} version="1.4" secCnt="1"><hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/><hh:refList><hh:fontfaces itemCnt="7">{fonts}</hh:fontfaces>'
            f'<hh:borderFills itemCnt="{6 + len(X["bg"])}">{bd(1, "NONE")}{bd(2, "NONE", "none")}{bd(3, "SOLID")}{bd(4, "SOLID", HEAD)}{bd(5, "SOLID", SOFT)}{line6}{"".join(bd(7 + i, "SOLID", x) for i, x in enumerate(X["bg"]))}</hh:borderFills>'
            f'<hh:charProperties itemCnt="{len(CH)}">{"".join(ch(i, x) for i, x in enumerate(CH))}</hh:charProperties>'
            '<hh:tabProperties itemCnt="1"><hh:tabPr id="0" autoTabLeft="0" autoTabRight="0"/></hh:tabProperties>'
            f'<hh:paraProperties itemCnt="{len(PA)}">{"".join(pa(i, *x) for i, x in enumerate(PA))}</hh:paraProperties>'
            '<hh:styles itemCnt="1"><hh:style id="0" type="PARA" name="바탕글" engName="Normal" paraPrIDRef="0" charPrIDRef="0" nextStyleIDRef="0" langID="1042" lockForm="0"/></hh:styles></hh:refList>'
            '<hh:compatibleDocument targetProgram="HWP201X"><hh:layoutCompatibility/></hh:compatibleDocument><hh:docOption><hh:linkinfo path="" pageInherit="0" footnoteInherit="0"/></hh:docOption>'
            '<hh:trackchageConfig flags="56"/></hh:head>')


def _zero(k):
    return f'<hp:{k} left="0" right="0" top="0" bottom="0"/>'


def hwpx_parts(M, pics):
    pid, oid, zo, pg = 0, 1000, 0, M.get("pg") or paper()
    X = {"ch": [], "pa": [], "bg": [], "face": []}

    def cid(k):
        return KEYS.index(k)

    def more(k, v, base):
        """직접 고친 글에만 쓰인 모양의 번호 (처음이면 더함)"""
        if v not in X[k]:
            X[k].append(v)
        return base + X[k].index(v)

    def char(k, o):
        if o["f"] and o["f"] not in X["face"]:
            X["face"].append(o["f"])
        v = (o["z"], 1 if o["b"] else 0, o["c"], 1 if o["i"] else 0, 1 if o["u"] else 0, o["f"])
        return cid(k) if v == (*ST[k][:3], 0, 0, "") else more("ch", v, len(KEYS))

    def text(q, k, cell=0, brk=0):
        """글 → 문단 (줄 바꿈마다 하나)"""
        L, out, (_, _, _, al, pre, post), lh = rows_of(q, k), [], ST[k], q.get("lh") or LINE
        mv = tuple(q.get(x) or 0 for x in ("ind", "li", "ri"))
        new = any(mv) or not cell and ("sb" in q or "sa" in q)      # 문단 모양을 직접 정한 글
        if new and not cell:
            pre, post = gaps(dict(q, s=k))
        for i, x in enumerate(L):
            v = (q.get("al") or al, 0 if cell or i else pre, 0 if cell or i < len(L) - 1 else post, 1 if k.startswith("h") and not cell else 0, lh) + ((mv,) if new else ())
            same = v == ((al, 0, 0, 0, LINE) if cell else (al, pre, post, v[3], LINE))
            out.append(P(cid(k) * 2 + (1 if cell else 0) if same else more("pa", v, len(KEYS) * 2),
                         "".join(run(char(k, o), f"<hp:t>{esc(t)}</hp:t>") for t, o in x) or run(cid(k), ""), brk and not i))
        return "".join(out)

    def run(c, inner):
        return f'<hp:run charPrIDRef="{c}">{inner}</hp:run>'

    def P(pa, inner, brk=0):
        nonlocal pid
        s = f'<hp:p id="{pid}" paraPrIDRef="{pa}" styleIDRef="0" pageBreak="{1 if brk else 0}" columnBreak="0" merged="0">{inner}</hp:p>'
        pid += 1
        return s

    def T(t, k, cell=0, brk=0, first=""):
        return "".join(P(cid(k) * 2 + (1 if cell else 0), ("" if i else first) + run(cid(k), f"<hp:t>{esc(x)}</hp:t>" if x else ""), brk and not i) for i, x in enumerate(_lines(t)))

    def image(p, w, h):
        nonlocal oid, zo
        a, b = (HU(v) for v in fit_pic(p, w, h))
        W, H = p["w"] * 75, p["h"] * 75
        oid += 1
        mat = "".join(f'<hc:{k} e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>' for k in ("transMatrix", "scaMatrix", "rotMatrix"))
        s = (f'<hp:pic id="{oid}" zOrder="{zo}" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" instid="{oid + 500000}" reverse="0">'
             f'<hp:offset x="0" y="0"/><hp:orgSz width="{a}" height="{b}"/><hp:curSz width="{a}" height="{b}"/><hp:flip horizontal="0" vertical="0"/>'
             f'<hp:rotationInfo angle="0" centerX="{a >> 1}" centerY="{b >> 1}" rotateimage="1"/><hp:renderingInfo>{mat}</hp:renderingInfo>'
             f'<hc:img binaryItemIDRef="image{p["i"]}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
             f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{a}" y="0"/><hc:pt2 x="{a}" y="{b}"/><hc:pt3 x="0" y="{b}"/></hp:imgRect>'
             f'<hp:imgClip left="0" right="{W}" top="0" bottom="{H}"/>{_zero("inMargin")}<hp:imgDim dimwidth="{W}" dimheight="{H}"/><hp:effects/>'
             f'<hp:sz width="{a}" widthRelTo="ABSOLUTE" height="{b}" heightRelTo="ABSOLUTE" protect="0"/>'
             '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
             f'{_zero("outMargin")}<hp:shapeComment>현장 사진</hp:shapeComment></hp:pic><hp:t/>')
        zo += 1
        return s

    def tbl(b, brk):
        nonlocal oid, zo
        W, rows = b["W"], b["rows"]
        RH = [HU(high({"k": "t", "W": W, "rows": [r]}) - 1) for r in rows]      # 합친 칸이 있는 표는 build() 가 줄 높이를 정해 둠
        tr = []
        for y, r in enumerate(rows):
            tc = []
            for c, x, w in spans(r, W):
                if c.get("up"):
                    continue
                n = downs(rows, y, x)
                bf = 1 if not b.get("line") else 3 if not c.get("bg") else more("bg", c["bg"], 7) if str(c["bg"]).startswith("#") else 5 if c.get("s") == "ph" else 4
                inner = (P(cid("tc") * 2 + 1, run(cid("tc"), image(pics[id(c["img"])], w - 4, c["h"] - 5))) if c.get("img") else text(c, c.get("s") or "td", 1))
                tc.append(f'<hp:tc name="" header="{1 if b.get("head") and not y else 0}" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
                          '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
                          f'{inner}</hp:subList><hp:cellAddr colAddr="{x}" rowAddr="{y}"/><hp:cellSpan colSpan="{c.get("span") or 1}" rowSpan="{n}"/><hp:cellSz width="{HU(w)}" height="{sum(RH[y:y + n])}"/>'
                          '<hp:cellMargin left="510" right="510" top="340" bottom="340"/></hp:tc>')
            tr.append(f'<hp:tr>{"".join(tc)}</hp:tr>')
        oid += 1
        s = (f'<hp:tbl id="{oid}" zOrder="{zo}" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" '
             f'rowCnt="{len(rows)}" colCnt="{len(W)}" cellSpacing="0" borderFillIDRef="{3 if b.get("line") else 1}" noAdjust="0">'
             f'<hp:sz width="{HU(sum(W))}" widthRelTo="ABSOLUTE" height="{sum(RH)}" heightRelTo="ABSOLUTE" protect="0"/>'
             '<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="' + ("CENTER" if sum(W) < pg["tw"] - 0.5 else "LEFT") + '" vertOffset="0" horzOffset="0"/>'
             f'{_zero("outMargin")}<hp:inMargin left="510" right="510" top="340" bottom="340"/>{"".join(tr)}</hp:tbl><hp:t/>')
        zo += 1
        return P(cid("gap") * 2 + 1, run(cid("gap"), s), brk)

    def note(k, s):
        return (f'<hp:{k}><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/><hp:noteLine length="{-1 if s else 14692344}" type="SOLID" width="0.12 mm" color="#000000"/>'
                f'<hp:noteSpacing betweenNotes="{283 if s else 0}" belowLine="567" aboveLine="850"/><hp:numbering type="CONTINUOUS" newNum="1"/>'
                f'<hp:placement place="{"EACH_COLUMN" if s else "END_OF_DOCUMENT"}" beneathText="0"/></hp:{k}>')
    fills = "".join(f'<hp:pageBorderFill type="{t}" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER"><hp:offset left="1417" right="1417" top="1417" bottom="1417"/></hp:pageBorderFill>'
                    for t in ("BOTH", "EVEN", "ODD"))
    # 한글의 위쪽 = 종이 끝에서 머리말까지, 머리말 = 거기서 본문까지
    top, low = (pg[a] - PAGE["head"] if (pg[a], pg[b]) == (SET[a], SET[b]) else pg[b] for a, b in (("top", "head"), ("bottom", "foot")))
    sec = ('<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" tabStopVal="4000" tabStopUnit="HWPUNIT" outlineShapeIDRef="0" memoShapeIDRef="0" textVerticalWidthHead="0" masterPageCnt="0">'
           '<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/><hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
           '<hp:visibility hideFirstHeader="0" hideFirstFooter="0" hideFirstMasterPage="0" border="SHOW_ALL" fill="SHOW_ALL" hideFirstPageNum="0" hideFirstEmptyLine="0" showLineNumber="0"/>'
           '<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/><hp:pagePr landscape="WIDELY" width="59528" height="84186" gutterType="LEFT_ONLY">'
           f'<hp:margin header="{HU(pg["top"] - top)}" footer="{HU(pg["bottom"] - low)}" gutter="0" left="{HU(pg["left"])}" right="{HU(pg["right"])}" top="{HU(top)}" bottom="{HU(low)}"/></hp:pagePr>'
           f'{note("footNotePr", 1)}{note("endNotePr", 0)}{fills}</hp:secPr><hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>')
    # 첫 문단에 쪽 모양 · 쪽 번호(표지에는 숨김)를 함께 넣음
    def auto(kind):
        return f'<hp:ctrl><hp:autoNum num="1" numType="{kind}"><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar="" supscript="0"/></hp:autoNum></hp:ctrl>'

    def edge(kind, lines, up):
        """머리말(header) · 꼬리말(footer).  lines = [(맞춤, 안에 넣을 것)]"""
        inner = "".join(P(more("pa", (al, 0, 0, 0, LINE), len(KEYS) * 2), run(cid("small"), x)) for al, x in lines)
        return (f'<hp:ctrl><hp:{kind} id="{1 if up else 2}" applyPageType="BOTH"><hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{"TOP" if up else "BOTTOM"}" linkListIDRef="0" linkListNextIDRef="0" '
                f'textWidth="{HU(pg["tw"])}" textHeight="{HU(pg["top"] - top if up else pg["bottom"] - low)}" hasTextRef="0" hasNumRef="0">{inner}</hp:subList></hp:{kind}></hp:ctrl>')

    def t_(x):
        return f"<hp:t>{esc(x)}</hp:t>"
    head, ends, number = M["title"] if pg["hd"] is None else pg["hd"], "", ""
    if head and M.get("pg"):                                  # 앱의 한글 파일에는 머리말이 없음 (pg 는 PC 만 넣음)
        ends = edge("header", [(pg["hda"], t_(head))], 1)
    if pg["no"] == "1 / 9" or pg["no"] and pg["ft"] and pg["fta"] == pg["noa"]:      # 번호를 꼬리말 글로
        all_ = auto("TOTAL_PAGE") if pg["n1"] == 2 else t_(len(M["pages"]) + pg["n1"] - 2)
        n = {"1": auto("PAGE"), "- 1 -": t_("- ") + auto("PAGE") + t_(" -"), "1 / 9": auto("PAGE") + t_(" / ") + all_}[pg["no"]]
        ends += edge("footer", [(pg["fta"], t_(pg["ft"] + "   ") + n)] if pg["ft"] and pg["fta"] == pg["noa"] else ([(pg["fta"], t_(pg["ft"]))] if pg["ft"] else []) + [(pg["noa"], n)], 0)
    else:
        if pg["ft"]:
            ends += edge("footer", [(pg["fta"], t_(pg["ft"]))], 0)
        if pg["no"]:
            number = f'<hp:ctrl><hp:pageNum pos="BOTTOM_{pg["noa"]}" formatType="DIGIT" sideChar="{"-" if pg["no"] == "- 1 -" else ""}"/></hp:ctrl>'
    top = run(cid("gap"), sec + ends + number + '<hp:ctrl><hp:pageHiding hideHeader="1" hideFooter="1" hideMasterPage="0" hideBorder="0" hideFill="0" hidePageNum="1"/></hp:ctrl>')
    unit, body = ST["gap"][0] * LINE * 0.3528, [T("", "gap", 1, 0, top)]
    for pi, page in enumerate(M["pages"]):
        for i, x in enumerate(page):
            brk = bool(pi and not i)
            body.append(T("\n" * (max(1, _r(x["h"] / unit)) - 1), "gap", 1, brk) if x["k"] == "g" else text(x, x["s"], 0, brk) if x["k"] == "p" else tbl(x, brk))
            if pi == 1 and not i and pg["n1"] != 2:           # 새 번호로 시작
                body[-1] = body[-1].replace(">", f'><hp:run charPrIDRef="{cid("gap")}"><hp:ctrl><hp:newNum num="{pg["n1"]}" numType="PAGE"/></hp:ctrl></hp:run>', 1)
    L = [pics[id(p)] for p in M["imgs"]]

    def it(i, href, mt, x=""):
        return f'<opf:item id="{i}" href="{href}" media-type="{mt}"{x}/>'
    items = (it("header", "Contents/header.xml", "application/xml") + "".join(it(f'image{p["i"]}', f'BinData/image{p["i"]}.jpg', "image/jpg", ' isEmbeded="1"') for p in L)
             + it("section0", "Contents/section0.xml", "application/xml") + it("settings", "settings.xml", "application/xml"))
    return [
        ("mimetype", "application/hwp+zip"),
        # tagetApplication: 한글 형식에 원래 이 철자로 되어 있음
        ("version.xml", XML + '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="0" buildNumber="1" os="1" xmlVersion="1.4" application="StrCAD" appVersion="1"/>'),
        ("Contents/header.xml", _header(X)), ("Contents/section0.xml", XML + f'<hs:sec {HN}>{"".join(body)}</hs:sec>'),
        *((f'BinData/image{p["i"]}.jpg', p["bytes"]) for p in L),
        ("settings.xml", XML + '<ha:HWPApplicationSetting xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app"><ha:CaretPosition listIDRef="0" paraIDRef="0" pos="0"/></ha:HWPApplicationSetting>'),
        ("META-INF/container.xml", XML + '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf"><ocf:rootfiles><ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/></ocf:rootfiles></ocf:container>'),
        ("META-INF/manifest.xml", XML + '<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>'),
        ("Contents/content.hpf", XML + f'<opf:package {HN} version="" unique-identifier="" id=""><opf:metadata><opf:title>{esc(M["title"])}</opf:title><opf:language>ko</opf:language></opf:metadata>'
         f'<opf:manifest>{items}</opf:manifest><opf:spine><opf:itemref idref="header" linear="yes"/><opf:itemref idref="section0" linear="yes"/></opf:spine></opf:package>')]


def docx(M, path):
    _pack(docx_parts(M, _pics(M)), path)


def hwpx(M, path):
    _pack(hwpx_parts(M, _pics(M)), path)
