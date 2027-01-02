"""전차(이전) 정밀안전진단 보고서 분석 — 외관조사망도(손상위치도 + 손상현황표) · 현장조사 사진첩

· 손상위치도 쪽 : 빨간 번호 동그라미(①…) + 빨간 점(손상 위치) + 지시선 → 번호별 위치(쪽 pt)
· 손상현황표 쪽 : 표(구분·부재·손상내용·손상규모·개소·손상물량·전차비교·보수방안·발생요인·표본단위·사진번호) → 항목
· 사진첩 : 한 쪽에 사진 6장, 사진 아래 'No.n | 위치' 또는 '위 치 | …' + '내 용 | …' → 사진 + 설명
    No.n 사진은 손상현황표 '사진번호 No. n' 항목에 연결, '위 치' 사진은 외관사진(전경·장비조사 …)
    번호가 층마다 1부터 다시 시작하면 사진 옆 위치 글('지하2층 - 바닥')과 현황표 제목('지하2층바닥')이 같은 것끼리만 연결

글자는 PDF 안의 글자(pdfminer)로 읽음 — 스캔 PDF 는 안 됨.
"""
from __future__ import annotations

import os
import re
import uuid
from collections import Counter

from cad_analysis.recog import pdf_plan as PD

PT_MM = 25.4 / 72.0
HEAD = ("구분", "부재", "손상내용", "손상규모", "개소", "손상물량", "전차비교", "보수방안", "발생요인", "표본단위", "사진번호")
KEYS = ("no", "member", "content", "size", "ea_txt", "qty", "cmp", "repair", "cause", "part", "photo_txt")

HEAD_ALIAS = {"전차대비": "전차비교"}             # 보고서마다 다른 머리글
PHOTO_NO = re.compile(r"No\s*\.?\s*(\d+)", re.I)      # No. 1 · NO.01

# 손상 내용 → 어플 손상종류 (먼저 나오는 말 기준) — 번호 = 'O' + 코드 + 순번 (ORB1 …)
CTYPE_KW = (("철근노출", "철근노출"), ("균열", "균열"), ("누수", "누수"), ("백태", "백화"), ("백화", "백화"),
            ("박락", "박리/박락"), ("박리", "박리/박락"), ("들뜸", "박리/박락"), ("이격", "이질재이격"),
            ("열화", "열화"), ("도장", "열화"), ("부식", "열화"), ("뿜칠", "열화"), ("녹", "열화"))
MEMBER_MAP = {"벽체": "내력벽", "벽": "내력벽"}


def ctype_of(content):
    s = content or ""
    best = None
    for kw, t in CTYPE_KW:
        i = s.find(kw)
        if i >= 0 and (best is None or i < best[0]):
            best = (i, t)
    return best[1] if best else "기타"


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def parse_size(txt):
    """'A= 0.2 m × 0.3 m' → B 200, D 300 (mm) · 'cw= 0.1~0.2 mm / 1.2 m' → B 0.2(균열폭 큰값), D 1200 · 'L= 10 m' → D 10000"""
    t = re.sub(r"\s+", " ", txt or "").strip()
    m = re.search(r"A\s*=\s*([\d.]+)\s*m\s*[×xX*]\s*([\d.]+)\s*m", t)
    if m:
        a, b = _num(m.group(1)), _num(m.group(2))
        return {"kind": "A", "b": _fmt(a * 1000) if a is not None else "", "d": _fmt(b * 1000) if b is not None else ""}
    m = re.search(r"cw\s*=\s*([\d.]+)(?:\s*~\s*([\d.]+))?\s*mm\s*/\s*([\d.]+)\s*m", t)
    if m:
        w = _num(m.group(2) or m.group(1))
        ln = _num(m.group(3))
        return {"kind": "cw", "b": _fmt(w) if w is not None else "", "d": _fmt(ln * 1000) if ln is not None else "",
                "cw": (m.group(1) + ("~" + m.group(2) if m.group(2) else ""))}
    m = re.search(r"L\s*=\s*([\d.]+)\s*m", t)
    if m:
        ln = _num(m.group(1))
        return {"kind": "L", "b": "", "d": _fmt(ln * 1000) if ln is not None else ""}
    return {"kind": "", "b": "", "d": ""}


def _fmt(v):
    if v is None:
        return ""
    v = round(v, 3)
    return str(int(v)) if float(v).is_integer() else str(v)


# ---------------------------------------------------------------------------- PDF 읽기 (pdfminer)
def _layout(path, page, laparams=True):
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams
    lp = LAParams(char_margin=1.0, line_margin=0.2, boxes_flow=None) if laparams else None
    for pl in extract_pages(path, page_numbers=[page], laparams=lp):
        return pl
    return None


def _walk(o):
    from pdfminer.layout import LTFigure, LTTextBox, LTTextLine
    for c in o:
        yield c
        if isinstance(c, (LTFigure, LTTextBox, LTTextLine)):
            yield from _walk(c)


def text_lines(path, page):
    """[(x0, y0, x1, y1, text)] — 한 줄씩"""
    from pdfminer.layout import LTTextLine
    pl = _layout(path, page)
    out = []
    for c in _walk(pl):
        if isinstance(c, LTTextLine):
            t = c.get_text().strip()
            if t:
                out.append((*c.bbox, t))
    return out, (pl.bbox if pl is not None else (0, 0, 0, 0))


def page_count(path):
    return PD.page_count(path)


@PD.locked
def page_texts(path):
    """쪽마다 글자 전체 (빠름 — pdfium)"""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    out = []
    try:
        for i in range(len(doc)):
            try:
                tp = doc[i].get_textpage()
                out.append(tp.get_text_range() or "")
            except Exception:       # noqa: BLE001
                out.append("")
    finally:
        doc.close()
    return out


def page_kinds(path, texts=None):
    """쪽마다 ('dwg' 손상위치도 | 'table' 손상현황표 | 'photo' 사진첩 | '', 제목)"""
    out = []
    for txt in (texts if texts is not None else page_texts(path)):
        flat = re.sub(r"\s+", "", txt)
        if "손상현황표" in flat and "손상내용" in flat:
            m = re.search(r"◈?\s*(\S+?)\s*손상현황표", txt)
            out.append(("table", (m.group(1).replace("◈", "") if m else "")))
        elif "위치도" in flat:
            m = re.search(r"(\S+)\s*손상\s*위치도", txt)
            out.append(("dwg", m.group(1) if m else ""))
        elif "내용" in flat and (PHOTO_NO.search(txt) or "위치" in flat):
            out.append(("photo", ""))
        else:
            out.append(("", ""))
    return _drawing_kinds(path, out) if path else out


ZONE = re.compile(r"([가-힣A-Za-z]+\s*-\s*\d+)\s+(?:\S+\s+){0,3}?\S*\s*외관\s*조사\s*망도")      # '계단실-3 지하 1층 외관조사망도'
DWG_OBJS = 500                                         # 선 · 도형이 이만큼 있으면 도면 (표 쪽은 150개쯤)


@PD.locked
def _drawing_kinds(path, kinds):
    """글자로 종류를 못 찾은 쪽 가운데 도면(선이 아주 많은 쪽) → 'dwg' — 제목이 글자가 아니라 선으로 그려진 손상위치도.
    현황표가 있는 PDF 에서는 바로 쓰고, 없는 PDF 에서는 쪽에 '망도' 라고 적힌 것만"""
    todo = [i for i, (k, _t) in enumerate(kinds) if not k]
    if not todo:
        return kinds
    has_table = any(k == "table" for k, _t in kinds)
    import pypdfium2 as pdfium
    out = list(kinds)
    doc = pdfium.PdfDocument(path)
    try:
        for i in todo:
            pg = doc[i]
            txt = pg.get_textpage().get_text_range() or ""
            if not has_table and "망도" not in re.sub(r"\s+", "", txt):
                continue
            if sum(1 for _o in pg.get_objects(max_depth=3)) < DWG_OBJS:
                continue
            names = []
            for m in ZONE.finditer(txt):
                nm = re.sub(r"\s+", "", m.group(1))
                if nm not in names:
                    names.append(nm)
            if not names:
                m = re.search(r"(\S+)\s*외관\s*조사\s*망도", txt)
                names = [m.group(1)] if m else []
            out[i] = ("dwg", "·".join(names))
    except Exception:       # noqa: BLE001
        return kinds
    finally:
        doc.close()
    return out


class Book:
    """PDF 여러 개를 한 권처럼 — 쪽 번호는 앞 PDF 뒤에 이어짐 (kinds 도 같은 순서)
    손상위치도와 손상현황표가 따로 된 PDF 를 같이 열 때"""

    def __init__(self, paths=()):
        self.files, self.kinds = [], []                # [(경로, 첫 쪽, 쪽 수)]
        for p in paths:
            self.add(p)

    def __len__(self):
        return len(self.kinds)

    @property
    def paths(self):
        return [f[0] for f in self.files]

    def add(self, path):
        """→ True 넣음 · False 이미 있는 PDF. 못 여는 PDF 는 오류 (앞에 넣은 것은 그대로)"""
        key = os.path.normcase(os.path.abspath(path))
        if any(os.path.normcase(os.path.abspath(p)) == key for p in self.paths):
            return False
        texts = page_texts(path)
        kinds = name_kinds(path, texts, page_kinds(path, texts))
        self.files.append((path, len(self.kinds), len(kinds)))
        self.kinds += kinds
        return True

    def locate(self, page):
        """이어진 쪽 번호 → (PDF 경로, 그 PDF 안의 쪽)"""
        for path, start, n in self.files:
            if start <= page < start + n:
                return path, page - start
        raise IndexError(page)

    def pairs(self):
        return match_pairs(self.kinds, [start for _p, start, _n in self.files] or [0])

    def left(self, pairs):
        """짝에 안 들어간 위치도 쪽"""
        used = {p for dw, _tb in pairs for p in dw}
        return [i for i, (k, _t) in enumerate(self.kinds) if k == "dwg" and i not in used]


def pair_by_numbers(tables, drawings):
    """이름으로 짝을 못 찾은 현황표 ↔ 위치도를 번호로 맞춤 (v2.130)
    tables = {표: {번호}}, drawings = {쪽: {번호}} → {표: 쪽}. 번호가 90% 이상 서로 같고, 그런 짝이 하나뿐일 때만"""
    def same(t, d):
        return len(t) >= 5 and len(t & d) >= .9 * max(len(t), len(d))
    hits = [(t, p) for t, a in tables.items() for p, b in drawings.items() if same(a, b)]
    return {t: p for t, p in hits if sum(h[0] == t for h in hits) == 1 and sum(h[1] == p for h in hits) == 1}


def name_kinds(path, texts, kinds):
    """쪽 글자로 종류를 하나도 못 찾은 PDF → 파일 이름으로 (…현황표.pdf · …위치도.pdf)"""
    if any(k for k, _t in kinds):
        return kinds
    nm = re.sub(r"\s+", "", os.path.splitext(os.path.basename(path))[0])
    kind = "table" if re.search(r"현황표|물량표", nm) else "dwg" if re.search(r"위치도|망도|야장", nm) else ""
    if not kind:
        return kinds
    out = []
    for txt in texts:
        m = re.search(r"(\S+)\s*(?:외관\s*조사\s*망도|평면도|현황표|물량표)", txt)
        out.append((kind, m.group(1) if m else ""))
    return out


def story_key(s):
    """층 이름 비교용: '지하1층' · 'B1F' → 'B1' / '지붕층' · '옥상' → 'RF' / '1층' · '지상1층' → '1F' / 그 밖은 그대로"""
    s = re.sub(r"[\s◈]", "", s or "")
    m = re.search(r"지하(\d*)층?", s)
    if m:
        return "B" + (m.group(1) or "1")
    m = re.match(r"B(\d+)F?", s, re.I)
    if m:
        return "B" + m.group(1)
    if re.search(r"지붕|옥상|^RF|Roof|PH", s, re.I):
        return "RF"
    m = re.search(r"(\d+)층", s) or re.match(r"(\d+)F", s, re.I)
    return (m.group(1) + "F") if m else s


def pair_key(s):
    """짝 비교용 이름: 층 부분만 같은 모양으로, 나머지는 그대로 — '지하2층수직' → 'B2수직' · '지상1층' → '1F' · '계단실-3' → '계단실3'"""
    s = re.sub(r"[\s◈-]", "", s or "").upper()
    s = re.sub(r"지하(\d*)층|B(\d+)F?", lambda m: "B" + (m.group(1) or m.group(2) or "1"), s)
    s = re.sub(r"(?:지상)?(\d+)(?:층|F)", r"\1F", s)
    return re.sub(r"지붕층?|옥상층?|^RF$|^ROOF$", "RF", s)


def match_pairs(kinds, starts=(0,)):
    """위치도 ↔ 현황표 짝 (PDF 하나든 여러 개든). 위치도 바로 뒤에 현황표가 한 가지만 이어지면 그대로, 나머지는 이름으로 맞춤.
    starts = PDF 마다 첫 쪽. 위치도를 못 찾은 현황표는 ([], 쪽들) · 한 위치도에 여러 곳(계단실 1~2)이 있으면 짝마다 같은 쪽을 씀"""
    ends = list(starts[1:]) + [len(kinds)]
    pairs, one, dws, tbs = [], [], [], {}                       # dws = [[이름들, 쪽들]] · tbs = {이름: 쪽들}
    for a, b in zip(starts, ends):
        runs, title = [([], [])], {"dwg": "", "table": ""}
        names = {}
        for p in range(a, b):
            k, t = kinds[p]
            if k not in title:
                continue
            t = re.sub(r"[\s◈]", "", t)
            names[p] = t
            if k == "table":                           # 제목이 없는 표 = 앞 쪽에 이어지는 것
                names[p] = title[k] = t or title[k]
            if k == "dwg" and runs[-1][1]:
                runs.append(([], []))
                title["table"] = ""
            runs[-1][0 if k == "dwg" else 1].append(p)
        for dw, tb in runs:
            grp = {}
            for p in tb:
                grp.setdefault(names[p], []).append(p)
            dk = [{pair_key(x) for x in names[p].split("·") if x} for p in dw]
            tk = {pair_key(x) for x in grp if x}
            if dw and len(grp) == 1 and all(not d or not tk or d & tk for d in dk):
                pairs += [(dw, t) for t in grp.values()]
                continue
            if len(dw) == 1 and not dk[0] and len(grp) > 1:
                one.append((dw[0], list(grp)))         # 이름 없는 위치도 한 장 + 현황표 여러 가지
            for p in dw:                               # 이름 없는 쪽은 앞 위치도에 이어지는 것
                if dws and dws[-1][1][-1] == p - 1 and p != dw[0] and (not names[p] or [names[p]] == ["·".join(dws[-1][0])]):
                    dws[-1][1].append(p)
                else:
                    dws.append([[x for x in names[p].split("·") if x], [p]])
            for t, ps in grp.items():
                tbs.setdefault(t, []).extend(ps)
    used = set()
    for same in (lambda x: x, pair_key):               # ① 같은 이름 → ② 같은 층 (지하1층 = B1F)
        for t in [t for t in tbs if t]:
            hit = [i for i, (ns, _ps) in enumerate(dws) if any(same(n) == same(t) for n in ns)]
            if len(hit) == 1 and (hit[0] not in used or len(dws[hit[0]][0]) > 1):
                used.add(hit[0])
                pairs.append((dws[hit[0]][1], tbs.pop(t)))
    for p, ts in one:                                  # ③ 이름으로 못 찾은 표는 바로 앞에 있던 위치도 한 장에
        i = next(i for i, d in enumerate(dws) if p in d[1])
        for t in [t for t in ts if t in tbs]:
            used.add(i)
            pairs.append((dws[i][1], tbs.pop(t)))
    rest = [d for i, d in enumerate(dws) if i not in used]
    if len(rest) == len(tbs) == 1 and (not rest[0][0] or "" in tbs):    # ④ 하나씩 남았고 이름이 안 적힌 것
        pairs.append((rest[0][1], tbs.pop(next(iter(tbs)))))
    pairs += [([], tb) for tb in tbs.values()]
    return sorted(((list(d), list(t)) for d, t in pairs), key=lambda x: x[1][0])


def table_title(lines):
    for *_r, t in lines:
        m = re.search(r"◈?\s*(.+?)\s*손상현황표", t)
        if m and "부록" not in t:
            return m.group(1).replace("◈", "").strip()
    return ""


def drawing_title(lines):
    for *_r, t in lines:
        m = re.search(r"(\S+)\s*손상\s*위치도", t)
        if m:
            return m.group(1).strip()
    return ""


def story_name(t):
    """'지하층' · '1층' · '지붕층' · '외부' → 그대로 (층 이름)"""
    return (t or "").strip() or "미정"


# ---------------------------------------------------------------------------- 손상현황표
def _split_line(ln, vs):
    """한 줄로 붙어 읽힌 옆 칸 글자('손상물량 전차대비')를 세로선에서 나눔 → [(x0, y0, x1, y1, 글)]"""
    from pdfminer.layout import LTChar
    cy = (ln.y0 + ln.y1) / 2
    cut = sorted({round(x, 1) for x, y0, y1 in vs if ln.x0 < x < ln.x1 and y0 <= cy <= y1})
    if not cut:
        t = ln.get_text().strip()
        return [(*ln.bbox, t)] if t else []
    parts, last, gap = [[]], None, False
    for c in ln:
        if not isinstance(c, LTChar) or not c.get_text().strip():
            gap = True
            if parts[-1]:
                parts[-1].append(c)
            continue
        if last is not None and gap and any(last.x1 - 1 <= x <= c.x0 + 1 for x in cut):
            parts.append([])
        parts[-1].append(c)
        last, gap = c, False
    out = []
    for p in parts:
        cs = [c for c in p if isinstance(c, LTChar) and c.get_text().strip()]
        if cs:
            out.append((min(c.x0 for c in cs), min(c.y0 for c in cs), max(c.x1 for c in cs), max(c.y1 for c in cs),
                        "".join(c.get_text() for c in p).strip()))
    return out


def parse_table(path, page):
    """→ (층 이름, [항목 …]) — 항목['tt'] = 그 표의 제목 (사진첩과 맞출 때)"""
    from pdfminer.layout import LTLine, LTRect, LTCurve, LTTextLine
    pl = _layout(path, page)
    if pl is None:
        return "", []
    tls, hs, vs = [], [], []
    for c in _walk(pl):
        if isinstance(c, LTTextLine):
            tls.append(c)
        elif isinstance(c, (LTLine, LTRect, LTCurve)):
            x0, y0, x1, y1 = c.bbox
            if abs(y1 - y0) < 1.5 and x1 - x0 > 5:
                hs.append((y0, x0, x1))
            elif abs(x1 - x0) < 1.5 and y1 - y0 > 5:
                vs.append((x0, y0, y1))
    lines = [t for c in tls for t in _split_line(c, vs)]
    title = table_title(lines)
    # 머리줄 → 칸 (x 범위)
    head = {}
    for x0, y0, x1, y1, t in lines:
        k = t.replace(" ", "")
        k = HEAD_ALIAS.get(k, k)
        if k in HEAD and k not in head:
            head[k] = (x0, y0, x1, y1)
    if "구분" not in head or "손상내용" not in head:
        return title, []
    hy = min(v[1] for v in head.values())               # 머리줄 아래쪽
    order = sorted(head.items(), key=lambda kv: kv[1][0])
    cx = [((v[0] + v[2]) / 2, k) for k, v in order]
    # 칸 경계 = 세로선(머리줄 높이, 또는 머리줄 바로 아래에서 시작하는 것) — 없으면 머리글 사이 가운데
    vx = sorted({round(x, 1) for x, y0, y1 in vs if y0 <= hy + 2 and y1 >= hy - 9})
    bounds = []
    for i, (c, k) in enumerate(cx):
        left = max([x for x in vx if x < c - 3], default=None)
        right = min([x for x in vx if x > c + 3], default=None)
        if left is None:
            left = (cx[i - 1][0] + c) / 2 if i else c - 30
        if right is None:
            right = (cx[i + 1][0] + c) / 2 if i + 1 < len(cx) else c + 30
        bounds.append((left, right, k))
    # '구분' 칸이 둘(지하2층 | 6.1)이면 오른쪽 칸만 번호
    no_x = None
    i = next(i for i, (_c, k) in enumerate(cx) if k == "구분")
    if i + 1 < len(cx):
        inner = [x for x in vx if x < cx[i + 1][0] - 3 and (i == 0 or x > cx[i - 1][0])]
        if len(inner) > 1:
            bounds[i] = (inner[0], inner[-1], "구분")
            sub = [x for x in inner[1:-1] if x - inner[0] > 4 and inner[-1] - x > 4]
            no_x = sub[-1] if sub else None
    # 줄 = '손상내용' 칸을 가로지르는 가로선 사이
    cc = (head["손상내용"][0] + head["손상내용"][2]) / 2
    ys = sorted({round(y, 1) for y, x0, x1 in hs if x0 <= cc <= x1 and y < hy - 1}, reverse=True)
    top = max([round(y, 1) for y, x0, x1 in hs if x0 <= cc <= x1 and y <= hy + 1], default=hy - 1)
    bands = []
    prev = top
    for y in ys:
        if prev - y > 4:
            bands.append((y, prev))
        prev = y
    if not bands:                                      # 가로선이 없으면 글자 높이로
        rows = sorted({round((y0 + y1) / 2) for x0, y0, x1, y1, t in lines if y1 < hy - 1}, reverse=True)
        bands = [(r - 6, r + 6) for r in rows]

    def col_of(x0, x1):
        c = (x0 + x1) / 2
        for left, right, k in bounds:
            if left - 1 <= c <= right + 1:
                return k
        return None
    cells = [{} for _ in bands]
    for x0, y0, x1, y1, t in lines:
        if y1 > hy + 0.5:
            continue
        k = col_of(x0, x1)
        if k is None or (k == "구분" and no_x is not None and (x0 + x1) / 2 < no_x):
            continue
        cy = (y0 + y1) / 2
        hit = [i for i, (b0, b1) in enumerate(bands) if b0 - 0.5 <= cy <= b1 + 0.5]
        near = [i for i, (b0, b1) in enumerate(bands) if min(abs(cy - b0), abs(cy - b1)) < 2.6]
        for i in (near if len(near) > 1 else hit):          # 합친 칸(두 줄 가운데) → 두 줄 모두
            cells[i].setdefault(k, []).append((x0, -cy, t))
    items = []
    for i, c in enumerate(cells):
        val = {k: " ".join(t for _x, _y, t in sorted(v, key=lambda a: (round(a[1]), a[0]))) for k, v in c.items()}
        if not (val.get("손상내용") or val.get("손상규모") or val.get("부재")):
            continue
        no = val.get("구분", "").strip()
        it = {k2: val.get(h, "").strip() for h, k2 in zip(HEAD, KEYS)}
        it["no"] = no
        sz = parse_size(it["size"])
        it["size"] = re.sub(r"\s+", " ", it["size"]).replace("m ×", "m ×")
        it["b"], it["d"], it["skind"] = sz["b"], sz["d"], sz["kind"]
        if sz.get("cw"):
            it["cw"] = sz["cw"]
        m = re.search(r"(\d+)\s*개소", it.pop("ea_txt", ""))
        it["ea"] = m.group(1) if m else ""
        it["photos"] = [int(x) for x in PHOTO_NO.findall(it.pop("photo_txt", ""))]
        it["ctype"] = ctype_of(it["content"])
        it["cmem"] = MEMBER_MAP.get(it["member"], it["member"])
        it["page"], it["tt"] = page, title
        items.append(it)
    return title, items


# ---------------------------------------------------------------------------- 손상위치도 (빨간 번호)
def _red(col):
    if not isinstance(col, (tuple, list)) or len(col) != 3:
        return False
    r, g, b = (float(v) for v in col)
    return r > 0.6 and g < 0.35 and b < 0.35


def _axis(c):
    """막대 모양 → 가운데 줄의 두 끝 · 길이 (화살표 막대 · 머리는 가늘고 긴 채운 네모로 그려짐)"""
    ps = [tuple(p) for p in (getattr(c, "pts", None) or [])]
    if len(ps) < 4:
        return None
    ps = ps[:4]
    e = sorted(((_dist(ps[i], ps[(i + 1) % 4]), i) for i in range(4)))
    mid = [((ps[i][0] + ps[(i + 1) % 4][0]) / 2, (ps[i][1] + ps[(i + 1) % 4][1]) / 2) for _d, i in e[:2]]
    ln = _dist(*mid)
    return (mid[0], mid[1], ln) if ln > 1.8 * max(e[1][0], 0.1) else None


def _rings(shapes):
    """색 있는 번호 동그라미 → [(cx, cy, r, 색)] — 짧은 선 여러 개로 된 것도, 곡선 하나로 된 것도"""
    out, segs, left = [], {}, []

    def ring(pts, col):
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        c, r = ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0 + y1 - y0) / 4
        if 4 < r < 25 and abs((x1 - x0) - (y1 - y0)) < 0.12 * r and all(abs(_dist(p, c) - r) < 0.12 * r for p in pts):
            out.append((c[0], c[1], r, col))
    for col, c in shapes:
        ps = [tuple(p) for p in (getattr(c, "pts", None) or [])]
        if getattr(c, "fill", False) or len(ps) < 2:
            continue
        if len(ps) == 2:
            if _dist(*ps) < 12:
                segs.setdefault(col, []).append(ps)
        elif len(ps) >= 5:
            ring(ps, col)
    for col, lst in segs.items():                      # 끝이 이어지는 짧은 선끼리 묶기
        near, seen = {}, set()
        k = lambda p: (round(p[0] * 8), round(p[1] * 8))        # noqa: E731
        for i, s in enumerate(lst):
            for p in s:
                near.setdefault(k(p), []).append(i)
        for i in range(len(lst)):
            if i in seen:
                continue
            seen.add(i)
            grp, todo = [], [i]
            while todo:
                j = todo.pop()
                grp.append(j)
                for p in lst[j]:
                    a, b = k(p)
                    for q in ((a + dx, b + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                        for m in near.get(q, ()):
                            if m not in seen:
                                seen.add(m)
                                todo.append(m)
            n = len(out)
            if len(grp) >= 8:
                ring([p for j in grp for p in lst[j]], col)
                if len(out) == n:
                    left.append((col, [lst[j] for j in grp]))
    if out:                                            # 다른 선과 끝이 닿아 한 덩어리가 된 동그라미 — 흔한 반지름으로 가운데를 찾음
        r = Counter(round(g[2], 1) for g in out).most_common(1)[0][0]
        for col, grp in left:
            at = {}
            for (ax, ay), (bx, by) in grp:
                d = _dist((ax, ay), (bx, by))
                if not .1 * r < d < 1.2 * r:
                    continue
                h = (r * r - d * d / 4) ** .5 / d
                for s in (-1, 1):
                    x, y = (ax + bx) / 2 - s * h * (by - ay), (ay + by) / 2 + s * h * (bx - ax)
                    at.setdefault((round(x), round(y)), []).append((x, y, d))
            done = []
            for k in sorted(at, key=lambda k: -len(at[k])):
                v = [q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in at.get((k[0] + i, k[1] + j), ())]
                x, y = sum(q[0] for q in v) / len(v), sum(q[1] for q in v) / len(v)
                v = [q for q in v if _dist(q, (x, y)) < .06 * r]
                if sum(q[2] for q in v) > 5 * r and all(_dist((x, y), q) > r / 2 for q in done):     # 둘레(6.3r)의 80% 이상
                    done.append((x, y))
                    out.append((x, y, r, col))
    return out


def ring_bubbles(pl, nums=None):
    """번호와 같은 색 동그라미 안의 번호 (초록 · 갈색 · 회색 … · 돌려 놓은 글자 · '3.12' 도) → parse_bubbles 와 같은 모양.
    검은 동그라미(축 번호)는 뺌. 화살표가 여러 개면 끝마다 하나씩, 없으면 번호 자리"""
    out = []
    for n in ring_numbers(pl) if nums is None else nums:
        cx, cy = n["c"]
        for x, y in n["tips"] or [(cx, cy)]:
            out.append({"no": n["t"], "x": x, "y": y, "bx": cx, "by": cy, "dot": False, "arrow": bool(n["tips"]), "col": n["col"]})
    return out


def ring_numbers(pl):
    """→ [{'t': 번호, 'c': 동그라미 가운데, 'r': 반지름, 'col': 색, 'tips': [화살표 끝], 'bars': [화살표 막대 범위], 'glyphs': [모양으로 그린 숫자 범위]}]"""
    from pdfminer.layout import LTChar, LTCurve, LTLine, LTRect

    def color(v):
        if not isinstance(v, (tuple, list)) or len(v) != 3:
            return None
        v = tuple(round(float(x), 2) for x in v)
        return v if 0.2 < max(v) and min(v) < 0.95 else None    # 검정 · 흰색 빼고
    chars, shapes = [], []
    for c in _walk(pl):
        if isinstance(c, LTChar):
            t, col = c.get_text(), color(getattr(c.graphicstate, "ncolor", None))
            if col and (t.isdigit() or t == "."):
                chars.append((col, c, (c.bbox[0] + c.bbox[2]) / 2, (c.bbox[1] + c.bbox[3]) / 2))
        elif isinstance(c, (LTLine, LTRect, LTCurve)):
            fill = getattr(c, "fill", False)
            col = color(getattr(c, "non_stroking_color" if fill else "stroking_color", None))
            if col:
                shapes.append((col, c))
    nums = []
    rings = _rings(shapes)

    def put(t, cx, cy, r, col, boxes=()):
        if re.fullmatch(r"\d+(\.\d+)*", t) and not any(_dist((cx, cy), n["c"]) < 2 and n["t"] == t for n in nums):
            nums.append({"t": t, "c": (cx, cy), "r": r, "col": col, "tips": [], "bars": [], "glyphs": list(boxes)})
    inside = {}                                        # 글자 → 가장 가까운 같은 색 동그라미 (겹친 동그라미가 많음)
    for col, c, x, y in chars:
        i = min((i for i, g in enumerate(rings) if g[3] == col), key=lambda i: _dist((x, y), rings[i][:2]), default=None)
        if i is not None and _dist((x, y), rings[i][:2]) < rings[i][2]:
            inside.setdefault(i, []).append((c, x, y))
    for i, (cx, cy, r, col) in enumerate(rings):
        inn = inside.get(i)
        if not inn:
            continue
        a, b = inn[0][0].matrix[0], inn[0][0].matrix[1]        # 글자가 놓인 방향으로 늘어놓기
        t = "".join(c.get_text() for c, x, y in sorted(inn, key=lambda v: v[1] * a + v[2] * b))
        put(t, cx, cy, r, col)
    empty = [g for i, g in enumerate(rings) if i not in inside]       # (v2.130) 글자가 없는 동그라미 = 번호를 모양으로 그린 도면
    if empty:
        from . import ring_read
        for i, (t, boxes) in ring_read.read(empty, shapes).items():
            put(t, *empty[i], boxes)
    bars = {}
    for col, c in shapes:
        ax = _axis(c) if getattr(c, "fill", False) else None
        if ax and ax[2] < 90:
            bars.setdefault(col, []).append((*ax, c.bbox))
    cols = {}
    for n in nums:
        cols.setdefault(n["col"], []).append(n)
    for col, ns in cols.items():
        _arrow_tips(ns, bars.get(col, []))
    return nums


def _arrow_tips(nums, bars):
    """같은 색 번호들과 막대들 → 번호['tips'] = 화살표 끝. 머리 = 길이가 같은 막대 둘이 한 점에서 벌어진 것"""
    heads = []                                         # (끝점, 머리 막대 둘, 자루)
    for i, a in enumerate(bars):
        for j in range(i + 1, len(bars)):
            b = bars[j]
            if not 2.5 < a[2] < 14 or abs(a[2] - b[2]) > 0.2 * a[2] or _dist(a[0], b[0]) > 40:
                continue
            d, p, a2, b2 = min(((_dist(a[u], b[v]), ((a[u][0] + b[v][0]) / 2, (a[u][1] + b[v][1]) / 2), a[1 - u], b[1 - v])
                                for u in (0, 1) for v in (0, 1)), key=lambda q: q[0])
            if d < 1.6 and a[2] < _dist(a2, b2) < 1.75 * a[2]:                  # 벌어진 각 60° ~ 120°
                m = ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2)
                k = _shaft(bars, p, m, (i, j))
                if k is not None:
                    heads.append((p, i, j, k))
    hb = {k for _p, i, j, _s in heads for k in (i, j)}
    for p, i, j, shaft in heads:                       # 자루를 거꾸로 따라가 동그라미에 닿는 번호 (꺾인 자루 · 여러 갈래도)
        seen, todo, hit = {shaft}, [shaft], None
        while todo and hit is None and len(seen) < 12:
            nxt = []
            for k in todo:
                b = bars[k]
                for e in b[:2]:
                    n = min(nums, key=lambda n: abs(_dist(n["c"], e) - n["r"]))
                    if abs(_dist(n["c"], e) - n["r"]) < 2.6 and _dist(e, p) > 2.6:
                        hit = hit or n
                for q, c in enumerate(bars):
                    if q not in seen and q not in hb and (min((_seg_dist(e, c) for e in b[:2] if _dist(e, p) > 2.6), default=9) < 1.2
                                                          or min(_seg_dist(e, b) for e in c[:2]) < 1.2):
                        seen.add(q)
                        nxt.append(q)
            todo = nxt
        if hit is not None:
            hit["bars"] += [bars[k][3] for k in {i, j} | seen]
        if hit is not None and not any(_dist(p, q) < 1.5 for q in hit["tips"]):
            hit["tips"].append(p)


def _shaft(bars, p, m, skip):
    """화살표 끝 p 로 들어오는 자루 막대 (머리 가운데 m 쪽으로 뻗은 것) → 번호 · 없으면 None (화살표가 아니라 꺾인 곳)"""
    best = None
    for k, s in enumerate(bars):
        if k in skip or s[2] <= 2.5:
            continue
        for u in (0, 1):
            far = s[1 - u]
            if _dist(s[u], p) < 3.2:
                q = ((far[0] - p[0]) * (m[0] - p[0]) + (far[1] - p[1]) * (m[1] - p[1])) / max(_dist(far, p) * _dist(m, p), 1e-6)
                if q > 0.9 and (best is None or q > best[0]):
                    best = (q, k)
    return best[1] if best else None


def _seg_dist(p, b):
    """점 ↔ 막대(가운데 줄) 거리"""
    (x0, y0), (x1, y1) = b[0], b[1]
    t = ((p[0] - x0) * (x1 - x0) + (p[1] - y0) * (y1 - y0)) / max(b[2] ** 2, 1e-9)
    t = min(1.0, max(0.0, t))
    return _dist(p, (x0 + t * (x1 - x0), y0 + t * (y1 - y0)))


def parse_bubbles(path, page, marks=None):
    """빨간 번호 → [{'no': '12', 'x': pt, 'y': pt, 'bx': 번호 x, 'by': 번호 y, 'dot': True/False}] (쪽 pt, 아래가 0)
    위치 = ① 지시선 끝 빨간 점  ② 화살표 끝  ③ 바로 옆 빨간 점  ④ 번호 자리"""
    from pdfminer.layout import LTChar, LTCurve, LTLine, LTRect
    pl = _layout(path, page, laparams=False)
    if pl is None:
        return []
    nums = ring_numbers(pl)
    if marks is not None:
        marks += nums                                  # 색 표시 숨기기(mono.py)가 같이 씀 — 두 번 읽지 않게
    many = ring_bubbles(pl, nums)
    if any(not _red(b["col"]) for b in many) or any(n["glyphs"] for n in nums):      # 빨강 말고 다른 색 번호가 있거나, 번호를 모양으로 그린 도면
        return many
    chars, dots, segs = [], [], []
    for c in _walk(pl):
        if isinstance(c, LTChar):
            if c.get_text().isdigit() and _red(getattr(c.graphicstate, "ncolor", None)):
                chars.append(c)
        elif isinstance(c, (LTLine, LTRect, LTCurve)):
            x0, y0, x1, y1 = c.bbox
            red_s, red_f = _red(getattr(c, "stroking_color", None)), _red(getattr(c, "non_stroking_color", None))
            fill = getattr(c, "fill", False)
            if isinstance(c, LTRect) and (red_f or red_s) and fill and 1.2 < (x1 - x0) < 4.5 and 1.2 < (y1 - y0) < 4.5:
                dots.append(((x0 + x1) / 2, (y0 + y1) / 2))          # 손상 위치 점
            elif (red_s and not fill) or (red_f and fill and max(x1 - x0, y1 - y0) < 12):
                pts = list(getattr(c, "pts", []) or [])              # 지시선 · 화살표(채운 막대·머리)
                if len(pts) >= 2 and max(x1 - x0, y1 - y0) > 1.0:
                    segs.append(pts)
    # 숫자 글자 → 번호 (같은 줄, 붙어 있는 것)
    chars.sort(key=lambda c: (-round(c.bbox[1]), c.bbox[0]))
    nums = []
    for c in chars:
        x0, y0, x1, y1 = c.bbox
        if nums:
            n = nums[-1]
            if abs(n["y0"] - y0) < 1.0 and 0 <= x0 - n["x1"] < 1.2:
                n["t"] += c.get_text()
                n["x1"] = x1
                continue
        nums.append({"t": c.get_text(), "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    dd = []
    for p in dots:
        if not any(abs(p[0] - q[0]) < 0.8 and abs(p[1] - q[1]) < 0.8 for q in dd):
            dd.append(p)
    cen = [(((n["x0"] + n["x1"]) / 2, (n["y0"] + n["y1"]) / 2), (n["y1"] - n["y0"]) * 0.85) for n in nums]

    def ring_part(pts):                                    # 번호 동그라미 테두리 조각
        return any(all(abs(_dist(q, cc) - rr) < 1.8 for q in pts) for cc, rr in cen)
    segs = [pts for pts in segs if not ring_part(pts)]
    cand, arrow = [], {}
    for i, n in enumerate(nums):
        c = ((n["x0"] + n["x1"]) / 2, (n["y0"] + n["y1"]) / 2)
        r = (n["y1"] - n["y0"]) * 0.85                     # 동그라미 반지름 쯤
        ring = []                                          # 동그라미에서 나가는 선·화살표 → 먼 끝 (붙어 있는 조각까지)
        grp = [pts for pts in segs if abs(min(_dist(q, c) for q in pts) - r) < 2.6 and max(_dist(q, c) for q in pts) > r + 2.5]
        if grp:
            for _k in range(3):
                more = [pts for pts in segs if pts not in grp and min(_dist(q, c) for q in pts) > r - 0.5
                        and all(min(_dist(q, cc) for q in pts) > rr + 1.0 for k2, (cc, rr) in enumerate(cen) if k2 != i)
                        and any(_dist(q, g) < 1.2 for q in pts for gp in grp for g in gp)]
                if not more:
                    break
                grp += more
            ring = [max((q for gp in grp for q in gp), key=lambda q: _dist(q, c))]
        for j, d in enumerate(dd):
            dist = _dist(d, c)
            if dist > 45:
                continue
            if any(_dist(t, d) < 1.8 for t in ring):
                cand.append((0, dist, i, j))               # 지시선 끝 점
            elif dist < r + 7:
                cand.append((2, dist, i, j))               # 바로 옆 점
        if ring:
            tip = max(ring, key=lambda q: _dist(q, c))
            if _dist(tip, c) < 45 and not any(_dist(tip, d) < 1.8 for d in dd):
                arrow[i] = tip
    cand.sort()
    got, used = {}, set()
    for pr, _d, i, j in cand:
        if i in got or j in used or (pr == 2 and i in arrow):
            continue
        got[i] = j
        used.add(j)
    out = []
    for i, n in enumerate(nums):
        cx, cy = (n["x0"] + n["x1"]) / 2, (n["y0"] + n["y1"]) / 2
        j = got.get(i)
        if j is not None:
            x, y = dd[j]
        elif i in arrow:
            x, y = arrow[i]
        else:
            x, y = cx, cy
        out.append({"no": n["t"], "x": x, "y": y, "bx": cx, "by": cy, "dot": j is not None, "arrow": j is None and i in arrow})
    return out


def _dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def place_items(items, bubbles_by_page, scale):
    """항목 번호 = 위치도 번호 → 위치 (도면 mm). 같은 번호가 여러 곳이면 모두 (개소가 여러 곳)."""
    pool = {}
    for page, bs in bubbles_by_page:
        for b in bs:
            pool.setdefault(b["no"], []).append((page, b))
    k = PT_MM * scale
    for it in items:
        m = re.search(r"(?<![\d.])\d+(?:\.\d+)*(?![\d.]|\s*층)", it["no"])       # '1 기둥+벽체' · '지하 6.2 2층' 처럼 옆 칸 글자가 섞여도 번호만
        lst = pool.get(it["no"]) or (pool.get(m.group()) if m else None) or []
        it["pts"] = [[round(b["x"] * k, 1), round(b["y"] * k, 1), round(b["bx"] * k, 1), round(b["by"] * k, 1), page] for page, b in lst]
        if lst:
            it["dwg_page"] = lst[0][0]
    return items


# ---------------------------------------------------------------------------- 사진첩
def _join_strips(boxes):
    """한글이 큰 사진을 가로 띠 여러 장으로 나눠 넣은 것 → 한 장. 너비가 같고 위아래로 맞붙은 것끼리."""
    out = []
    for x0, y0, x1, y1 in sorted(boxes, key=lambda b: (-b[3], b[0])):
        for i, (a0, b0, a1, b1) in enumerate(out):
            if abs(a0 - x0) < 1.5 and abs(a1 - x1) < 1.5 and y0 < b0 and -1.5 < b0 - y1 < 1.5:
                out[i] = (min(a0, x0), y0, max(a1, x1), b1)
                break
        else:
            out.append((x0, y0, x1, y1))
    return out


def parse_photo_page(path, page):
    """→ [{'bbox': (x0,y0,x1,y1) pt, 'no': 3 | None, 'loc': '지하층(1차 증축부)', 'content': '…'}]"""
    from pdfminer.layout import LTImage, LTTextLine
    pl = _layout(path, page)
    if pl is None:
        return []
    imgs, lines = [], []
    for c in _walk(pl):
        if isinstance(c, LTImage):
            x0, y0, x1, y1 = c.bbox
            if x1 - x0 > 60 and y1 - y0 > 1 and not any(abs(x0 - a[0]) < 1 and abs(y0 - a[1]) < 1 for a in imgs):
                imgs.append((x0, y0, x1, y1))
        elif isinstance(c, LTTextLine):
            t = c.get_text().strip()
            if t:
                lines.append((*c.bbox, t))
    imgs = [b for b in _join_strips(imgs) if b[3] - b[1] > 40]
    out = []
    for (x0, y0, x1, y1) in sorted(imgs, key=lambda b: (-round(b[3]), b[0])):
        # 사진 아래 ~ 바로 아랫줄 사진 위까지 (사진이 칸보다 조금 작거나 옆으로 밀려 있어도)
        lo = max([b[3] for b in imgs if b[3] < y0 and b[0] < x1 and b[2] > x0], default=0)
        below = [ln for ln in lines if ln[3] <= y0 + 1 and ln[1] >= max(y0 - 64, lo - 1) and ln[0] >= x0 - 8 and ln[2] <= x1 + 8]
        lab = [ln for ln in below if ln[0] < x0 + 38]
        val = [ln for ln in below if ln[0] >= x0 + 38]
        lab.sort(key=lambda ln: -ln[1])
        no, loc, content = None, "", ""
        if lab:
            l1 = lab[0]
            l2 = next((ln for ln in lab[1:] if re.sub(r"\s", "", ln[4]) == "내용"), lab[1] if len(lab) > 1 else None)
            m = PHOTO_NO.match(l1[4])
            if m:
                no = int(m.group(1))
            split = (l1[1] + l2[3]) / 2 if l2 else l1[1] - 2
            v1 = sorted([v for v in val if (v[1] + v[3]) / 2 >= split], key=lambda v: (-round(v[1]), v[0]))
            v2 = sorted([v for v in val if (v[1] + v[3]) / 2 < split], key=lambda v: (-round(v[1]), v[0]))
            loc = " ".join(_clean(v[4]) for v in v1)
            content = " ".join(_clean(v[4]) for v in v2)
        out.append({"bbox": (x0, y0, x1, y1), "no": no, "loc": loc, "content": content, "page": page})
    return out


def _clean(t):
    return re.sub(r"\s{2,}", " ", t).strip()


def parse_photos(path, out_dir, pages=None, progress=None, long_px=900):
    """사진첩 → 사진 파일(jpg) + 설명. pages=None 이면 전체."""
    import pypdfium2 as pdfium
    os.makedirs(out_dir, exist_ok=True)
    n = page_count(path)
    pages = list(range(n)) if pages is None else list(pages)
    with PD.LOCK:
        doc = pdfium.PdfDocument(path)
    out = []
    try:
        for k, p in enumerate(pages):
            if progress:
                progress(k, len(pages))
            cells = parse_photo_page(path, p)
            if not cells:
                continue
            wmax = max(c["bbox"][2] - c["bbox"][0] for c in cells)
            sc = max(1.0, long_px / max(wmax, 1))
            with PD.LOCK:
                pg = doc[p]
                pw, ph = pg.get_size()
                img = pg.render(scale=sc).to_pil().convert("RGB")
            for c in cells:
                x0, y0, x1, y1 = c["bbox"]
                box = (int(x0 * sc) + 1, int((ph - y1) * sc) + 1, int(x1 * sc) - 1, int((ph - y0) * sc) - 1)
                u = "pv_" + uuid.uuid4().hex[:14]
                fp = os.path.join(out_dir, u + ".jpg")
                img.crop(box).save(fp, "JPEG", quality=85)
                out.append({"uid": u, "file": fp, "no": c["no"], "loc": c["loc"], "content": c["content"], "page": p})
    finally:
        with PD.LOCK:
            doc.close()
    return out


def _sec_key(s):
    """위치 글 비교용: '지하2층 - 수직부재' · 'B2F 수직' → '지하2층수직' / '1층' → '지상1층'"""
    s = re.sub(r"(?<![0-9A-Za-z])B(\d+)F?(?![0-9A-Za-z])", r"지하\1층", s or "", flags=re.I)
    s = re.sub(r"지하\s+(?=\d)", "지하", s)
    s = re.sub(r"(?<![\d하])(?:지상\s*)?(\d+)\s*층", r"지상\1층", s)        # 띄어쓰기를 없애기 전에 ('계단실1 2층')
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s).replace("부재", "")


def _sec_hit(key, loc):
    """loc 글이 key 로 시작 → 2 · 가운데 있음 → 1 · 없음 → 0 (계단실1 과 계단실10 은 다른 것)"""
    m = re.search(re.escape(key) + (r"(?!\d)" if key[-1:].isdigit() else ""), loc) if key else None
    return 0 if m is None else 1 if m.start() else 2


def renumbered(photos):
    """사진 번호가 층마다 1부터 다시 시작하나 (No.1 이 떨어진 곳, 또는 위치가 다른 곳에 두 번 이상)"""
    nos = [(ph["no"], _sec_key(ph.get("loc"))) for ph in photos if ph.get("no") is not None]
    return sum(1 for i, a in enumerate(nos) if a[0] == 1 and (i == 0 or nos[i - 1] != a)) > 1


def link_photos(items, photos):
    """항목 사진번호(No. n) ↔ 사진첩 No.n → 항목['ph'] = [사진 uid]
    번호가 층마다 다시 시작하는 사진첩은 층(현황표 제목)도 같아야 연결 — 맞는 층이 없으면 비워 둠"""
    multi = renumbered(photos)
    secs = {_sec_key(it.get("tt") or it.get("story")) for it in items} - {""}
    where = {}                                         # 사진 위치 글 → 현황표 (가장 잘 맞는 것 하나)
    by_no = {}
    for ph in photos:
        if ph.get("no") is None:
            continue
        sec = ""
        if multi:
            loc = ph.get("loc", "")
            if loc not in where:
                k = _sec_key(loc)
                where[loc] = max(((_sec_hit(s, k), len(s), s) for s in secs if _sec_hit(s, k)), default=(0, 0, None))[2]
            sec = where[loc]
        if sec is not None:
            by_no.setdefault((sec, ph["no"]), []).append(ph["uid"])
    n = 0
    for it in items:
        sec = _sec_key(it.get("tt") or it.get("story")) if multi else ""
        it["ph"] = [u for k in it.get("photos", []) for u in by_no.get((sec, k), [])]
        n += 1 if it["ph"] else 0
    return n


# --------------------------------------------------------------------------- 축척 맞추기 → 전차 위치도 같이
def turn(pr, aid, deg, extents):
    """(v2.111) 도면을 돌리면(시계 방향 deg) 전차보고서 위치도 똑같이. extents = 돌리기 전 도면 범위 → 돌린 손상 점 수"""
    from cad_analysis.survey import sheets as SH
    F = SH.turn_fn(extents, deg)[0]
    P = lambda x, y: tuple(round(v, 1) for v in F(x, y))        # noqa: E731
    R = {90: -1j, 180: -1 + 0j, 270: 1j}[deg]                   # 시계 방향 회전 (복소수)
    S = complex(*F(0, 0))                                       # F(z) = R·z + S
    n = 0
    for it in pr.get("items", []):
        for q in it.get("pts", []):
            if q[4] == aid:
                q[0], q[1] = P(q[0], q[1])
                q[2], q[3] = P(q[2], q[3])
                n += 1
    for ph in pr.get("photos", []):
        pos = ph.get("pos")
        if pos and len(pos) >= 3 and pos[2] == aid:
            pos[0], pos[1] = P(pos[0], pos[1])
            if len(pos) >= 5:
                pos[3], pos[4] = P(pos[3], pos[4])
    for o in pr.get("overlays", []):
        T = [complex(*o["T"][:2]), complex(*o["T"][2:4])] if o.get("T") else None
        if o.get("dst") == aid and o.get("rect"):               # 이 평면도에 겹친 그림 → 그림도 돌림
            if SH.image_ok(o.get("file")):
                o["file"] = SH._turn_png(o["file"], deg)
            (ax, ay), (bx, by) = P(*o["rect"][:2]), P(*o["rect"][2:4])
            o["rect"] = [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]
            o["ref_dst"] = [list(P(*p)) for p in o.get("ref_dst", [])]
            if T:
                T = [R * T[0], R * T[1] + S]
        if o.get("src") == aid and T:                           # 이 전차도면을 겹친 것 → 변환식만
            T = [T[0] / R, T[1] - T[0] * S / R]
            o["ref_src"] = [list(P(*p)) for p in o.get("ref_src", [])]
        if T:
            o["T"] = [T[0].real, T[0].imag, T[1].real, T[1].imag]
    return n


def xform(pr, aid, pend):
    """전차보고서 위치(손상 점 · 외관사진 · 겹친 그림)를 축척 맞추기와 똑같이 옮김 → 옮긴 손상 점 수"""
    n = 0
    for _a, f, ox, oy in pend:
        P = lambda x, y: (round(ox + (x - ox) * f, 1), round(oy + (y - oy) * f, 1))     # noqa: E731
        for it in pr.get("items", []):
            for q in it.get("pts", []):
                if q[4] == aid:
                    q[0], q[1] = P(q[0], q[1])
                    q[2], q[3] = P(q[2], q[3])
                    n += 1
        for ph in pr.get("photos", []):
            pos = ph.get("pos")
            if pos and len(pos) >= 3 and pos[2] == aid:
                pos[0], pos[1] = P(pos[0], pos[1])
                if len(pos) >= 5:
                    pos[3], pos[4] = P(pos[3], pos[4])
        for o in pr.get("overlays", []):
            if o.get("dst") == aid and o.get("rect"):           # 이 평면도에 겹친 그림 → 범위도 같이
                r = o["rect"]
                o["rect"] = [*P(r[0], r[1]), *P(r[2], r[3])]
                o["ref_dst"] = [list(P(*p)) for p in o.get("ref_dst", [])]
            if o.get("src") == aid and o.get("T"):              # 이 전차도면을 겹친 것 → 변환식만 고침 (그림은 그대로)
                a = complex(o["T"][0], o["T"][1])
                b = complex(o["T"][2], o["T"][3])
                zo = complex(ox, oy)
                a2, b2 = a / f, a * zo - a * zo / f + b
                o["T"] = [a2.real, a2.imag, b2.real, b2.imag]
                o["ref_src"] = [list(P(*p)) for p in o.get("ref_src", [])]
    return n
