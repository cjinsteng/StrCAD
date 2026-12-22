"""현장조사 → 손상물량표(엑셀) · 현황조사 사진첩(한글)

엑셀: 양식(손상물량표_양식.xlsx 또는 회사 양식)의 첫 시트를 도면마다 복사해
      D~K 조사 내용 · O열부터 사진 이름(사진 수만큼) · L 손상물량 = 식 · G 단위 = 식 · M·N 보수방안·발생요인(손상 종류별 분류)
      + '물량집계' 탭: 보수방안별 구조체 / 비구조체 / 합계 × 부위(도면) — 손상물량 · 소계.
사진첩: 한 쪽에 6칸(2열×3행) — 칸마다 사진 · 위치 · 내용. 6개가 넘으면 같은 틀로 쪽 추가.
       Word(.docx)로 만들고, 한글이 설치된 PC면 한글 자동화로 .hwp 로 저장 (없으면 .docx — 한글에서 열어 저장).
"""
from __future__ import annotations

import io
import os
import re
import zipfile

from cad_analysis.survey import survey as SV

CRACKISH = ("보 미장균열", "기둥 미장균열", "벽 미장균열", "균열")
MEMBER_FROM_TYPE = {"보 미장균열": "보", "기둥 미장균열": "기둥", "벽 미장균열": "벽체"}
# 보수방안 · 발생요인 (손상 종류별) — 균열은 폭·구조체 여부로 나눔
REPAIR = {
    "누수": ("도장보수", "노후화, 우수유입"),
    "백화": ("미장", "염화"),
    "철근노출": ("녹제거/피복보수", "하중"),
    "박리/박락": ("방청 후 도장보수", "노후화, 외기노출"),
    "열화": ("도장보수", "노후화"),
    "이질재이격": ("충전공법", "노후화"),
    "도장박리": ("내화피복 보수", "노후화"),
    "파손": ("단면복구", "노후화"),
}
CRACK_CAUSE = "재료수축팽창"
# 구조체 부재 (나머지 = 비구조체: 바닥 마감·조적벽·미장 …)
STRUCT_MEMBERS = ("기둥", "큰보", "작은보", "보", "거더", "슬래브", "내력벽", "벽체", "기초", "계단", "옹벽", "전이보", "지붕",
                  "램프", "캔틸레버", "지하외벽", "코어벽")


def is_struct(member):
    m = str(member or "").replace(" ", "")
    return bool(m) and any(k in m for k in STRUCT_MEMBERS) and "조적" not in m and "미장" not in m


def classify(ct, member, width=None, kinds=""):
    """손상 → (보수방안, 발생요인) — 균열: 0.3mm 미만 표면처리, 이상 주입(구조체)·충전(비구조체)"""
    st = is_struct(member)
    if ct in CRACKISH:
        w = width if isinstance(width, (int, float)) else None
        if w is not None and w >= 0.3:
            return ("건식주입공법" if st else "충전공법"), CRACK_CAUSE
        return ("표면처리공법(구)" if st else "표면처리공법(비)"), CRACK_CAUSE
    if ct in REPAIR:
        return REPAIR[ct]
    for k, v in REPAIR.items():                          # 직접 추가한 종류: 이름에 들어 있으면 (예: '도장박리 및 박락')
        if k and k in str(ct or ""):
            return v
    return (f"{ct} 보수" if ct else ""), ""                  # 직접 추가한 종류 (고정불량 …) — 엑셀에서 고쳐 쓰기


def shape_text(shape):
    """'수직,수평' → '수직 및 수평'"""
    sh = [x.strip() for x in re.split(r"[,·/]", str(shape or "")) if x.strip()]
    return " 및 ".join(sh)


PREV_PURPOSE = "전차검토"          # 어플 '전차비교' 로 다시 조사한 전차보고서 손상 (균열검토 기록 중 prev_key 있는 것) — 따로 고름
TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "templates", "손상물량표_양식.xlsx")


def _num(v):
    try:
        f = float(str(v).strip())
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return (str(v).strip() or None) if v not in (None, "") else None


def _mm2m(v):
    n = _num(v)
    return round(n / 1000, 3) if isinstance(n, (int, float)) else n


# --------------------------------------------------------------------------- 축 기준 위치 (스케치 축)
def axis_loc(res, x, y, tol=400.0):
    """스케치로 그린 축(X1, Y2 …)으로 위치 글자: 'X1~X2, Y1' (축 위면 그 축 이름만)."""
    vs, hs = [], []
    for sk in getattr(res, "sketches", []) or []:
        p = sk.get("pts") or []
        if sk.get("kind") != "axis" or len(p) < 4 or not sk.get("text"):
            continue
        if abs(p[2] - p[0]) < abs(p[3] - p[1]):
            vs.append(((p[0] + p[2]) / 2, sk["text"]))
        else:
            hs.append(((p[1] + p[3]) / 2, sk["text"]))

    def between(lst, v):
        if not lst:
            return ""
        lst = sorted(lst)
        near = min(lst, key=lambda a: abs(a[0] - v))
        if abs(near[0] - v) <= tol:
            return near[1]
        lo = [a for a in lst if a[0] < v]
        hi = [a for a in lst if a[0] > v]
        if lo and hi:
            return f"{lo[-1][1]}~{hi[0][1]}"
        return near[1]
    return ", ".join(x for x in (between(vs, x), between(hs, y)) if x)


def rec_point(rec, byid):
    g = SV.geometry(rec, byid)
    if g[0] == "area":
        r = g[1]
        return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    if g[0] == "span":
        return ((g[1][0] + g[2][0]) / 2, (g[1][1] + g[2][1]) / 2)
    return g[1]


# --------------------------------------------------------------------------- 조사 → 항목
def items(res, P, purposes=("균열검토", "기타"), sheet="", with_unplaced=False, group=True):
    """검측위치 → 손상 항목 목록.
    group=True: 같은 균열번호(같은 검토자)는 한 줄로 묶고 개소 = 위치 수.
    group=False: 위치마다 한 줄 (개소 1, 사진·위치도 그 위치 것).
    항목마다 key(고르기 기억용)·uids(묶인 검측위치) 포함."""
    out, groups = [], {}
    byid = res.by_id()
    def eff(r):                                            # 실제 고르는 용도 (전차검토 = 균열검토 중 전차보고서 손상)
        fl = r.get("fields") or {}
        return PREV_PURPOSE if fl.get("prev_key") and (P.get(r.get("purpose"), {}) or {}).get("crack") else r.get("purpose")
    for r in sorted(res.surveys, key=lambda r: int(r.get("no") or 0)):
        if eff(r) not in purposes:
            continue
        if not with_unplaced and not SV.is_placed(r):
            continue
        key = (r.get("owner") or "", r["label"]) if (group and r.get("label")) else r["uid"]
        groups.setdefault(key, []).append(r)
    for gkey, lst in groups.items():                           # (gkey = 묶음 키 — 앞 반복의 key 를 쓰면 모두 같은 key 가 됨)
        r = lst[0]
        fl = r.get("fields") or {}
        p = P.get(r.get("purpose"), {})
        ct = fl.get("ctype") if p.get("crack") else None
        def _ea(x):                                       # 개소(EA): 위치마다 (한 곳에 같은 균열 여러 개, 빈칸 = 1)
            try:
                return max(1, int(float((x.get("fields") or {}).get("ea") or 1)))
            except (TypeError, ValueError):
                return 1
        pl_ = [x for x in lst if SV.is_placed(x)]
        ea = _ea(r)
        it = {"no": r.get("label") or SV.no_text(r), "seq": 0, "member": "", "desc": "", "E": None, "F": None, "H": None, "I": None,
              "J": "m", "count": sum(_ea(x) for x in pl_) if pl_ else ea, "ea": ea, "kind": "", "photos": [], "memo": r.get("memo", ""),
              "sheet": sheet, "inspector": r.get("inspector", ""), "purpose": eff(r), "cmp": "",
              "uids": [x["uid"] for x in lst], "key": f"{sheet}|" + "|".join(str(v) for v in (gkey if isinstance(gkey, tuple) else (gkey,)))}
        m = byid.get(r.get("member"))
        placed = next((x for x in lst if SV.is_placed(x)), None)
        it["axis"] = axis_loc(res, *rec_point(placed, byid)) if placed else ""
        it["member"] = (fl.get("cmem") if ct else "") or r.get("name") or (m.name if m is not None and getattr(m, "name", "") else "") or MEMBER_FROM_TYPE.get(ct, "")
        if ct and fl.get("prev_key"):                      # 전차보고서 손상 다시 조사 (어플 '전차비교' — ORB1 …) : B·D(mm)
            sk = fl.get("prev_skind")
            it["desc"] = fl.get("prev_txt") or ct
            if sk == "cw":
                it.update(E="cw=", F=_num(fl.get("cx_b")), H="/", I=_mm2m(fl.get("cx_d")), kind="crack")
            elif sk == "L":
                it.update(E="L=", F=_mm2m(fl.get("cx_d")), H=None, I=None, J=None, kind="length")
            elif fl.get("cx_b") not in (None, "") or fl.get("cx_d") not in (None, ""):
                it.update(E="A=", F=_mm2m(fl.get("cx_b")), H="x", I=_mm2m(fl.get("cx_d")), kind="area")
            else:
                it.update(J=None, kind="etc")
            it["cmp"] = fl.get("prev_cmp") or ""                # 전차비교 칸 (손상내용에는 안 넣음)
            it["repair"], it["cause"] = classify(ct, it["member"], _num(fl.get("cx_b")) if sk == "cw" else None, "")
        elif ct:
            it["cmp"] = "신규"                                  # 전차보고서에 없던 손상
            shape = shape_text(fl.get("shape"))
            kinds = " ".join(x.strip() for x in str(fl.get("ckind") or "").split(",") if x.strip())     # 종류: 미장 · 개구부 주변 · 이격 …
            if ct == "균열":                                   # '수직 및 수평 균열' (형태 여러 개)
                it["desc"] = " ".join(x for x in (kinds, f"{shape} 균열" if shape else "균열") if x)
            else:
                it["desc"] = " ".join(x for x in (kinds, ct, f"({shape})" if shape else "") if x)
            if ct in CRACKISH:
                it.update(E="cw=", F=_num(fl.get("crack_w")), H="/", I=_num(fl.get("crack_l")), kind="crack")
            elif ct == "이질재이격":
                it.update(E="cw=", F=_num(fl.get("gap_w")), H="/", I=_num(fl.get("gap_l")), kind="crack")
            elif ct == "누수":
                it.update(E="A=", F=_num(fl.get("leak_w")), H="x", I=_num(fl.get("leak_l")), kind="area")
            elif ct in ("백화", "열화"):
                it.update(E="A=", F=_num(fl.get("ar_b")), H="x", I=_num(fl.get("ar_l")), kind="area")
            elif ct in ("파손", "박리/박락"):
                it.update(E="A=", F=_mm2m(fl.get("dmg_b")), H="x", I=_mm2m(fl.get("dmg_d")), kind="area")
            elif ct == "철근노출":
                it.update(E="L=", F=_mm2m(fl.get("rebar_l")), H=None, I=None, J=None, kind="length")
            elif fl.get("cm_b") not in (None, "") or fl.get("cm_d") not in (None, ""):      # 직접 추가한 종류 (B × D m, v2.105)
                it.update(E="A=", F=_num(fl.get("cm_b")), H="x", I=_num(fl.get("cm_d")), kind="area")
            elif fl.get("cx_b") not in (None, "") or fl.get("cx_d") not in (None, ""):      # 〃 예전 기록 (B × D mm)
                mm = lambda v: (round(_num(v) / 1000, 6) if isinstance(_num(v), (int, float)) else _num(v))   # noqa: E731  작은 값도 0 이 안 되게
                it.update(E="A=", F=mm(fl.get("cx_b")), H="x", I=mm(fl.get("cx_d")), kind="area")
            else:
                it.update(J=None, kind="etc")
            it["repair"], it["cause"] = classify(ct, it["member"], _num(fl.get("crack_w")), kinds)
            if fl.get("progress") and fl["progress"] != "없음":
                it["desc"] += f" 진행성 {fl['progress']}"
        elif p.get("size"):                                # 부재검측: '사이즈, 철근조사완료' (철근 없으면 사이즈만)
            sz = SV.mem_size_txt(r)
            rb = "철근조사완료" if p.get("rebar") and SV.rebar_filled(r) else ""
            it["desc"] = ", ".join(x for x in (sz, rb) if x) or " ".join(x for x in (fl.get("item"), fl.get("desc")) if x) or r.get("purpose", "")
            it.update(J=None, kind="etc")
        else:
            it["desc"] = " ".join(x for x in (fl.get("item"), fl.get("desc")) if x) or SV.summary(r, P) or r.get("purpose", "")
            it.update(J=None, kind="etc")
        seen, ph_loc = [], {}
        for x in lst:
            ax = None
            for ph in x.get("photos") or []:
                if ph not in seen:
                    seen.append(ph)
                    if len(lst) > 1 and SV.is_placed(x):      # 위치마다 찍은 사진 → 그 위치의 축
                        if ax is None:
                            ax = axis_loc(res, *rec_point(x, byid))
                        ph_loc[ph] = ax
        it["photos"] = seen
        it["photo_axis"] = ph_loc
        it.setdefault("repair", "")
        it.setdefault("cause", "")
        it["struct"] = is_struct(it["member"])
        it["qty"] = qty_of(it)
        out.append(it)
    for k, it in enumerate(out, 1):
        it["seq"] = k
    return out


def apply_pick(groups, off_uids=(), photo_off=()):
    """목록에서 고른 것만: off_uids(뺀 검측위치) · photo_off(뺀 사진) 반영한 새 groups."""
    off_uids, photo_off = set(off_uids), set(photo_off)
    out = []
    for name, its in groups:
        keep = []
        for it in its:
            uids = it.get("uids") or []
            on = [u for u in uids if u not in off_uids]
            if uids and not on:
                continue
            n = dict(it)
            if uids and len(on) < len(uids) and "count" not in (it.get("_edited") or ()):    # (개소를 직접 고쳤으면 그 값)
                n["count"] = max(1, len(on) * int(it.get("ea") or 1))       # (위치별 EA 는 고른 위치 수 기준)
            n["photos"] = [p for p in it["photos"] if p not in photo_off]
            n["qty"] = qty_of(n)
            keep.append(n)
        for k, it in enumerate(keep, 1):
            it["seq"] = k
        if keep:
            out.append((name, keep))
    return out


def qty_of(it):
    """손상물량 (엑셀 L열 식과 같게): 균열 = 길이×개소, 면적 = F×I×개소, 길이 = F×개소"""
    n = lambda v: v if isinstance(v, (int, float)) else 0.0        # noqa: E731
    c = it.get("count") or 1
    if it["kind"] == "crack":
        return n(it["I"]) * c
    if it["kind"] == "area":
        return n(it["F"]) * n(it["I"]) * c
    if it["kind"] == "length":
        return n(it["F"]) * c
    return 0.0


def size_text(it):
    if it["kind"] == "crack":
        return f"cw={it['F'] if it['F'] is not None else '?'}mm, L={it['I'] if it['I'] is not None else '?'}m"
    if it["kind"] == "area":
        return f"{it['F'] if it['F'] is not None else '?'}m×{it['I'] if it['I'] is not None else '?'}m"
    if it["kind"] == "length":
        return f"L={it['F'] if it['F'] is not None else '?'}m"
    return ""


def photo_stem(p):
    return os.path.splitext(os.path.basename(str(p)))[0]


# --------------------------------------------------------------------------- 엑셀
def _load_wb(path):
    """회사 양식 그대로 — 사용자 정의 문서 속성 때문에 안 열리는 파일도 열리게."""
    import openpyxl
    try:
        return openpyxl.load_workbook(path)
    except TypeError:
        zin = zipfile.ZipFile(path)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
            for it in zin.infolist():
                if it.filename == "docProps/custom.xml":
                    continue
                d = zin.read(it.filename)
                if it.filename == "[Content_Types].xml":
                    d = re.sub(rb'<Override PartName="/docProps/custom.xml"[^>]*/>', b"", d)
                if it.filename == "_rels/.rels":
                    d = re.sub(rb'<Relationship[^>]*custom.xml"[^>]*/>', b"", d)
                zout.writestr(it, d)
        buf.seek(0)
        return openpyxl.load_workbook(buf)


def _safe_title(t, used):
    t = re.sub(r"[\[\]:*?/\\]", "_", t or "도면")[:28] or "도면"
    base, k = t, 2
    while t in used:
        t = f"{base[:25]}_{k}"
        k += 1
    used.add(t)
    return t


# 손상물량표 열 (A 구분 · B 야장넘버 · … · L 손상물량 · M 전차비교 · N 보수방안 · O 발생요인 · P~ 사진)
XL_HEAD = {1: "구분", 2: "야장넘버", 3: "부재", 4: "손 상 내 용", 5: "손  상  규  모", 11: "개소", 12: "손상물량", 13: "전차비교",
           14: "보수방안", 15: "발생요인", 16: "사진\n번호"}
XL_PH = 16                                                     # 첫 사진 열 (P)
_XL_SRC = {1: 2, 2: 2, 13: 12, 14: 13, 15: 14}                   # 새 열 ← 양식(옛 배치)의 서식 열


def _src_col(c):
    if c in _XL_SRC:
        return _XL_SRC[c]
    return c - 1 if c >= XL_PH else c


def write_excel(path, groups, template=None, log=print):
    """groups: [(도면명, items)] → 시트마다 한 도면. 반환: 줄 수 합계
    열: A 구분 · B 야장넘버 · C 부재 · D 손상내용 · E~J 손상규모 · K 개소 · L 손상물량 · M 전차비교 · N 보수방안 · O 발생요인 · P~ 사진
    머리줄 = 굵은 테두리, 기입한 칸 = 모두 실선"""
    from copy import copy
    from openpyxl.styles import Border, Side, Alignment
    from openpyxl.utils import get_column_letter as CL
    wb = _load_wb(template or TEMPLATE)
    base = next((w for w in wb.worksheets if w.sheet_state == "visible"), wb.worksheets[0])
    originals = list(wb.worksheets)
    style = {c.column: c for c in base[2]}                     # 2행 서식 (옛 배치)
    hstyle = {c.column: c for c in base[1]}
    from openpyxl.utils import column_index_from_string as CI
    widths = {}                                                # 양식의 열 너비 (A:B 처럼 묶인 범위도 펼침)
    for key, cd in base.column_dimensions.items():
        if cd.width:
            lo = cd.min or CI(key)
            hi = cd.max or lo
            for col in range(lo, min(hi, 60) + 1):
                widths[col] = cd.width
    h1, h2 = base.row_dimensions[1].height, base.row_dimensions[2].height
    med, thin = Side(style="medium", color="000000"), Side(style="thin", color="000000")
    HB = Border(left=med, right=med, top=med, bottom=med)
    used, total = set(), 0
    for name, its in groups:
        ws = wb.create_sheet(_safe_title(name, used))
        try:                                                    # 인쇄 설정 = 양식 그대로
            ws.page_margins = copy(base.page_margins)
            for k in ("orientation", "paperSize", "fitToWidth", "fitToHeight", "scale"):
                setattr(ws.page_setup, k, getattr(base.page_setup, k))
            ws.sheet_properties.pageSetUpPr = copy(base.sheet_properties.pageSetUpPr)
        except Exception:       # noqa: BLE001
            pass
        maxph = max([len(it["photos"]) for it in its] + [1])
        last = XL_PH + maxph - 1
        # 열 너비 (새 배치 ← 양식)
        for col in range(1, max(20, last + 1)):
            wv = widths.get(_src_col(col)) or widths.get(_src_col(min(col, XL_PH)))
            if col == 13:
                wv = max(wv or 0, 10)
            if wv:
                ws.column_dimensions[CL(col)].width = wv
        # 머리줄
        if h1:
            ws.row_dimensions[1].height = h1
        hs = hstyle.get(12) or hstyle.get(2)
        for col in range(1, last + 1):
            c = ws.cell(row=1, column=col)
            src = hstyle.get(_src_col(col)) or hs
            if src is not None and src.has_style:
                c.font, c.fill, c.number_format = copy(src.font), copy(src.fill), src.number_format
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.value = XL_HEAD.get(col) or (f"사진{col - XL_PH + 1}" if col > XL_PH else None)
        ws.merge_cells(start_row=1, start_column=5, end_row=1, end_column=10)
        for col in range(1, last + 1):
            ws.cell(row=1, column=col).border = HB
        for i, it in enumerate(its):
            r = 2 + i
            for col in range(1, last + 1):
                c = ws.cell(row=r, column=col)
                src = style.get(_src_col(col))
                if src is not None and src.has_style:
                    c._style = copy(src._style)
                inner = 5 <= col <= 10                          # 손상규모 칸 안쪽은 세로줄 없이
                c.border = Border(left=thin if (not inner or col == 5) else None, right=thin if (not inner or col == 10) else None,
                                  top=thin, bottom=thin)
            if h2:
                ws.row_dimensions[r].height = h2
            vals = {1: it["seq"], 2: it["no"], 3: it["member"], 4: it["desc"], 5: it["E"], 6: it["F"],
                    7: f'=IF(LEFT(E{r},1)="c","mm","m")' if it["E"] else None, 8: it["H"], 9: it["I"], 10: it["J"],
                    11: it["count"] if it["count"] > 1 else None, 13: it.get("cmp") or None,
                    14: it.get("repair") or None, 15: it.get("cause") or None}     # 전차비교 · 보수방안 · 발생요인
            if it["kind"] == "crack":                       # 균열: 길이 × 개소 (양식과 같음)
                vals[12] = f"=I{r}*IF(K{r}>0,K{r},1)"
            elif it["kind"] == "area":                      # 면적: F × I × 개소
                vals[12] = f"=F{r}*I{r}*IF(K{r}>0,K{r},1)"
            elif it["kind"] == "length":
                vals[12] = f"=F{r}*IF(K{r}>0,K{r},1)"
            for col, v in vals.items():
                ws.cell(row=r, column=col).value = v
            for k, ph in enumerate(it["photos"]):
                ws.cell(row=r, column=XL_PH + k).value = photo_stem(ph)
        ws.print_area = f"A1:{CL(last)}{max(2, len(its) + 1)}"
        ws.freeze_panes = "A2"
        total += len(its)
        log(f"  엑셀 '{ws.title}': {len(its)}줄")
    try:
        write_summary(wb, groups)                                  # '물량집계' 탭
    except Exception as ex:     # noqa: BLE001
        log(f"  물량집계 만들기 실패: {ex}")
    for w in originals:
        wb.remove(w)
    wb.active = 0
    for v in wb.views:                                         # 양식의 숨긴 첫 시트 흔적 → 엑셀 '손상됨' 경고 방지
        v.firstSheet = 0
        v.activeTab = 0
    for i, w in enumerate(wb.worksheets):
        for sv in w.views.sheetView:
            sv.tabSelected = i == 0
    wb.save(path)
    return total


def summary_table(groups):
    """→ (부위 목록, {구분: {보수방안: {부위: 물량}}})  구분 = '구조체' | '비구조체'"""
    floors = [name for name, _its in groups]
    tab = {"구조체": {}, "비구조체": {}}
    for name, its in groups:
        for it in its:
            rp = it.get("repair") or ""
            if not rp:
                continue
            cat = "구조체" if it.get("struct") else "비구조체"
            d = tab[cat].setdefault(rp, {})
            d[name] = d.get(name, 0.0) + float(qty_of(it) or 0.0)
    return floors, tab


def write_summary(wb, groups, title="물량집계"):
    """보수방안별 물량집계 — [구조체 | 비구조체 | 합계] × (보수방안 · 부위 · 손상물량 · 소계)"""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    floors, tab = summary_table(groups)
    if not floors:
        return None
    ws = wb.create_sheet(title)
    thin, dot = Side(style="thin", color="000000"), Side(style="dotted", color="808080")
    B = Border(left=thin, right=thin, top=thin, bottom=thin)
    D = Border(left=dot, right=thin, top=dot, bottom=dot)
    C = Alignment(horizontal="center", vertical="center", wrap_text=True)
    R = Alignment(horizontal="right", vertical="center")
    yel, blu = PatternFill("solid", fgColor="FFFF00"), PatternFill("solid", fgColor="00B0F0")
    n = len(floors)

    def block(col, cat_title, methods, fill):
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + 3)
        h = ws.cell(row=1, column=col, value=cat_title)
        h.font, h.alignment = Font(bold=True, size=16), C
        for k, t in enumerate(("보수방안", "부위", "손상물량", "소계")):
            c = ws.cell(row=2, column=col + k, value=t)
            c.font, c.alignment, c.border = Font(bold=True), C, B
        r = 3
        for m, vals in methods:
            ws.merge_cells(start_row=r, start_column=col, end_row=r + n - 1, end_column=col)
            mc = ws.cell(row=r, column=col, value=m)
            mc.fill, mc.alignment, mc.font = fill, C, Font(bold=True)
            tot = 0.0
            for i, fl in enumerate(floors):
                ws.cell(row=r + i, column=col + 1, value=fl).alignment = C
                v = round(vals.get(fl, 0.0), 2)
                q = ws.cell(row=r + i, column=col + 2, value=v)
                q.number_format, q.alignment = "0.00", R
                tot += v
                for k in range(4):
                    ws.cell(row=r + i, column=col + k).border = D if k in (1, 2) else B
            ws.merge_cells(start_row=r, start_column=col + 3, end_row=r + n - 1, end_column=col + 3)
            sc = ws.cell(row=r, column=col + 3, value=round(tot, 2))
            sc.number_format, sc.alignment = "0.00", C
            r += n
        return r

    order = lambda d: sorted(d.items(), key=lambda kv: -sum(kv[1].values()))       # noqa: E731
    st = order(tab["구조체"]) or [("-", {})]
    ns = order(tab["비구조체"]) or [("-", {})]
    block(1, "구조체", st, yel)
    block(6, "비구조체", ns, yel)
    allv = {}
    for cat in tab.values():
        for vals in cat.values():
            for fl, v in vals.items():
                allv[fl] = allv.get(fl, 0.0) + v
    block(11, "합계", [("구조체\n+비구조체", allv)], blu)
    for col, w in zip("ABCDEFGHIJKLMN", (16, 12, 12, 10, 3, 16, 12, 12, 10, 3, 16, 12, 12, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    ws.page_setup.orientation = "landscape"                    # 인쇄: 가로 한 장 너비
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


# --------------------------------------------------------------------------- 사진첩 (Word → 한글)
def album_blocks(groups, with_nophoto=False):
    """칸 목록: 사진마다 한 칸 (같은 항목 사진이 여러 장이면 내용 뒤에 -1, -2)."""
    out = []
    for name, its in groups:
        for it in its:
            body = " ".join(x for x in (f"[{it['no']}]", it["member"], it["desc"], size_text(it),
                                        f"({it['count']}개소)" if it["count"] > 1 else "") if x)
            loc = " ".join(x for x in (name, it.get("axis"), it["member"]) if x)
            phs = [p for p in it["photos"] if os.path.isfile(str(p))]
            if not phs:
                if with_nophoto:
                    out.append({"photo": None, "loc": loc, "body": body, "name": ""})
                continue
            pax = it.get("photo_axis") or {}
            for k, p in enumerate(phs):
                if p in pax:
                    loc = " ".join(x for x in (name, pax[p] or it.get("axis"), it["member"]) if x)
                out.append({"photo": p, "loc": loc, "body": body + (f"-{k + 1}" if len(phs) > 1 else ""), "name": photo_stem(p)})
    return out


def _cell_border(cell, sz=4):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = cell._tc.get_or_add_tcPr()
    b = tcPr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders")
        tcPr.append(b)
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:color"), "000000")
        b.append(e)


def _vcenter(cell):
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _fit_image(path, wmm, hmm):
    """칸에 맞춘 JPEG (가로세로 비율 유지, 회전 정보 반영) → (BytesIO, w_mm, h_mm)"""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    iw, ih = im.size
    k = min(wmm / iw, hmm / ih)
    w, h = iw * k, ih * k
    px = 1400 / max(iw, ih)
    if px < 1:
        im = im.resize((max(1, int(iw * px)), max(1, int(ih * px))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    buf.seek(0)
    return buf, w, h


def write_album_docx(path, blocks, title="", header="", section="", log=print):
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ROW_HEIGHT_RULE
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(20)
    sec.top_margin, sec.bottom_margin = Mm(18), Mm(15)
    sec.header_distance = Mm(10)
    st = doc.styles["Normal"]
    st.font.name = "맑은 고딕"
    st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.space_before = Pt(0)
    if header:
        hp = sec.header.paragraphs[0]
        hp.text = header
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for r in hp.runs:
            r.font.size = Pt(9)
    W_LAB, W_VAL = 14.0, 71.0            # 칸 하나 = 85 mm (위치·내용 머리 14 + 값 71)
    PH_H = 62.0
    pages = [blocks[i:i + 6] for i in range(0, len(blocks), 6)] or [[]]
    body = doc.element.body
    for pi, page in enumerate(pages):
        p = doc.add_paragraph() if pi else doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
        if pi:
            p.paragraph_format.page_break_before = True
        tab = p.paragraph_format.tab_stops
        tab.add_tab_stop(Mm(170), alignment=2)          # 오른쪽 탭
        r1 = p.add_run(f"●{title}" if title else "●현황조사 사진첩")
        r1.bold = True
        r1.font.size = Pt(11)
        if section:
            r2 = p.add_run(f"\t<{section}>")
            r2.font.size = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        t = doc.add_table(rows=9, cols=4)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tblPr = t._tbl.tblPr
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblPr.append(lay)
        widths = [W_LAB, W_VAL, W_LAB, W_VAL]
        for row in t.rows:
            for ci, c in enumerate(row.cells):
                c.width = Mm(widths[ci])
        grid = t._tbl.tblGrid
        for ci, gc in enumerate(grid.findall(qn("w:gridCol"))):
            gc.set(qn("w:w"), str(int(widths[ci] * 56.7)))
        for b in range(3):
            pr, lr, cr = t.rows[b * 3], t.rows[b * 3 + 1], t.rows[b * 3 + 2]
            pr.height, pr.height_rule = Mm(PH_H), WD_ROW_HEIGHT_RULE.EXACTLY
            for rr in (lr, cr):
                rr.height, rr.height_rule = Mm(7.5), WD_ROW_HEIGHT_RULE.EXACTLY
            for side in range(2):
                k = b * 2 + side
                blk = page[k] if k < len(page) else None
                pc = pr.cells[side * 2].merge(pr.cells[side * 2 + 1])
                _vcenter(pc)
                pp = pc.paragraphs[0]
                pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if blk and blk.get("photo"):
                    try:
                        buf, w, h = _fit_image(blk["photo"], W_LAB + W_VAL - 2, PH_H - 2)
                        pp.add_run().add_picture(buf, width=Mm(w), height=Mm(h))
                    except Exception as e:  # noqa: BLE001
                        pp.add_run(f"(사진을 열 수 없음: {os.path.basename(str(blk['photo']))})")
                        log(f"  사진 오류: {blk['photo']} — {e}")
                for rr, lab, key in ((lr, "위 치", "loc"), (cr, "내 용", "body")):
                    lc, vc = rr.cells[side * 2], rr.cells[side * 2 + 1]
                    for c in (lc, vc):
                        _vcenter(c)
                        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    lc.paragraphs[0].add_run(lab).font.size = Pt(9.5)
                    v = (blk or {}).get(key) or ("-" if blk is None else "")
                    run = vc.paragraphs[0].add_run(v)
                    run.font.size = Pt(9 if len(v) < 34 else 8)
        for row in t.rows:
            for c in row.cells:
                _cell_border(c, 6)
    doc.save(path)
    return len(pages)


def docx_to_hwp(docx_path, hwp_path, log=print):
    """한글 자동화(한글 설치 PC)로 .docx → .hwp. 성공하면 True — 여는 방법은 cad_analysis/common/hwp.py (새 PC 대비)"""
    from cad_analysis.common.hwp import open_hwp, close_hwp
    h = None
    try:
        try:
            h, _sec = open_hwp(log=log)
        except RuntimeError as e:
            log(f"  {e}")
            return False
        opened = False
        for fmt in ("OOXML", "DOCX", "MSWORD", ""):
            try:
                if h.Open(os.path.abspath(docx_path), fmt, "forceopen:true"):
                    opened = True
                    break
            except Exception:  # noqa: BLE001
                continue
        if not opened:
            log("  한글에서 Word 파일을 열지 못했습니다 (한글 보안 확인 창에서 [모두 허용]을 눌렀는지 확인).")
            return False
        try:
            if os.path.exists(hwp_path):
                os.remove(hwp_path)
        except OSError:
            pass
        ok = h.SaveAs(os.path.abspath(hwp_path), "HWP", "")
        return bool(ok) and os.path.exists(hwp_path)
    except Exception as e:  # noqa: BLE001
        log(f"  한글 변환 실패: {e}")
        return False
    finally:
        close_hwp(h)
