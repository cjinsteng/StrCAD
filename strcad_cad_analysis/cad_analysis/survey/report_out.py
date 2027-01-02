"""현장조사 → 손상물량표(엑셀) · 현황조사 사진첩(한글)

엑셀: 양식(손상물량표_양식.xlsx 또는 회사 양식)의 첫 시트를 도면마다 복사해
      D~K 조사 내용 · O열부터 사진 이름(사진 수만큼) · L 손상물량 = 식 · G 단위 = 식 · M·N 보수방안·발생요인(손상 종류별 분류)
      + '물량집계' 탭: 보수방안별 구조체 / 비구조체 / 합계 × 부위(도면) — 손상물량 · 소계.
사진첩: 한 쪽에 6칸(2열×3행) — 외부전경 · 내부전경 · 손상현황 · 장비조사 순서로 나눔 (구분이 바뀌면 새 쪽). 6개가 넘으면 같은 틀로 쪽 추가.
       손상현황 사진번호 = 사진첩에 들어가는 순서대로 NO.01 부터, 엑셀 사진 칸에도 같은 번호.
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


# --------------------------------------------------------------------------- 사진첩 구분 (v2.114)
SECTIONS = (("out", "외부전경"), ("in", "내부전경"), ("damage", "손상현황"), ("equip", "장비조사"))     # 순서 · 기본 '구 분' 글자
XL_SKIP = ("전경사진", "장비조사", "기울기", "부동침하")                                 # 사진첩에만 (손상물량표에는 안 넣음)


def section_of(purpose, p):
    """용도 → 사진첩 구분 (전경사진의 외부 · 내부는 기록을 보고 정함)"""
    if p.get("photo_only"):
        return "out"
    if p.get("area"):                                      # 하중조사 = 층 + 실 용도 → 내부전경
        return "in"
    return "equip" if p.get("equip") or p.get("line") or purpose == "부재검측" else "damage"


# --------------------------------------------------------------------------- 조사 → 항목
def floor_text(*names):
    """층 글자 — 먼저 층을 알 수 있는 이름으로: '1F 구조평면도' → '1층', 'B1' → '지하1층', '2~5F' → '2~5층'. 모르면 앞 이름 그대로"""
    from cad_analysis.sched.schedlist import story_from_name
    for nm in names:
        nm = str(nm or "").strip()
        m = re.search(r"(지하\s*|B)?(\d+)\s*(?:F|층)?\s*[~∼]\s*(\d+)\s*(?:F|층)", nm, re.I)
        if m:
            return f"{'지하' if m.group(1) else ''}{m.group(2)}~{m.group(3)}층"
        k = story_from_name(nm)
        if k == "R":
            return "지붕층"
        if k.startswith("PH"):
            return f"옥탑{k[2:]}층"
        if k:
            return f"지하{k[1:]}층" if k.startswith("B") else f"{k}층"
    return next((str(n).strip() for n in names if str(n or "").strip()), "")


def photo_tests(rec):
    """장비조사 기록의 사진 → {사진 파일: 시험 열쇠(SH …)} — 어플 고유값으로 찾고, 없으면 시험별 폴더(SH_반발경도) · 파일 이름(…_SH-01)으로"""
    from cad_analysis.common import db
    eq = (rec.get("fields") or {}).get("eq")
    eq = {c: e for c, e in eq.items() if isinstance(e, dict)} if isinstance(eq, dict) else {}
    by = {u: c for c, e in eq.items() for u in e.get("ph") or []}
    paths = [p for p in rec.get("photos") or []]
    try:
        uids = db.photo_uids(paths) if by else {}
    except Exception:       # noqa: BLE001
        uids = {}
    out = {}
    for p in paths:
        c = by.get(uids.get(p)) or by.get(p)
        if not c:
            d = os.path.basename(os.path.dirname(str(p)))
            m = re.search(r"장비조사_([A-Z]+)-", photo_stem(p))
            c = next((k for k, sh in SV.EQUIP_SHORT.items() if d == f"{SV.eq_mark(k)}_{sh}"), None) or \
                next((k for k in eq if m and SV.eq_mark(k) == m.group(1)), None)
        if not c and len(eq) == 1:
            c = next(iter(eq))
        if c:
            out[p] = c
    return out


def items(res, P, purposes=("균열검토", "기타"), sheet="", with_unplaced=False, group=True, floor=None):
    """검측위치 → 손상 항목 목록.
    group=True: 같은 균열번호(같은 검토자)는 한 줄로 묶고 개소 = 위치 수.
    group=False: 위치마다 한 줄 (개소 1, 사진·위치도 그 위치 것).
    floor = 사진첩에 적을 층 글자 (없으면 도면 이름에서).
    항목마다 key(고르기 기억용)·uids(묶인 검측위치) 포함."""
    floor = floor or floor_text(sheet)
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
        pk = (r.get("fields") or {}).get("prev_key")
        if pk and isinstance(key, tuple) and key[1][:1].isdigit():      # (v2.131) 전차번호 그대로: 번호가 같아도 다른 전차 손상이면 따로
            key += (str(pk),)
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
              "floor": floor, "date": r.get("date") or "", "sec": section_of(eff(r), p),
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
                it.update(E="cw=", F=_num(SV.crack_width(fl)[0]), H="/", I=_num(fl.get("crack_l")), kind="crack")
            elif ct == "이질재이격":
                it.update(E="cw=", F=_num(fl.get("gap_w")), H="/", I=_num(fl.get("gap_l")), kind="crack")
            elif ct == "누수":
                it.update(E="A=", F=_num(fl.get("leak_w")), H="x", I=_num(fl.get("leak_l")), kind="area")
            elif ct in ("백화", "열화"):
                it.update(E="A=", F=_num(fl.get("ar_b")), H="x", I=_num(fl.get("ar_l")), kind="area")
            elif ct in ("파손", "박리/박락"):
                it.update(E="A=", F=_mm2m(fl.get("dmg_b")), H="x", I=_mm2m(fl.get("dmg_d")), kind="area")
            elif ct == "철근노출":
                b, d = _num(fl.get("rb_b")), _num(fl.get("rb_d") or SV.rebar_old(fl))
                if b is None and d is not None:                # 노출폭을 안 적은 기록 (예전 = 길이만)
                    it.update(E="L=", F=d, H=None, I=None, J=None, kind="length")
                else:                                          # (v2.114) B(노출폭) × D(노출길이) m
                    it.update(E="A=", F=b, H="x", I=d, kind="area")
            elif fl.get("cm_b") not in (None, "") or fl.get("cm_d") not in (None, ""):      # 직접 추가한 종류 (B × D m, v2.105)
                it.update(E="A=", F=_num(fl.get("cm_b")), H="x", I=_num(fl.get("cm_d")), kind="area")
            elif fl.get("cx_b") not in (None, "") or fl.get("cx_d") not in (None, ""):      # 〃 예전 기록 (B × D mm)
                mm = lambda v: (round(_num(v) / 1000, 6) if isinstance(_num(v), (int, float)) else _num(v))   # noqa: E731  작은 값도 0 이 안 되게
                it.update(E="A=", F=mm(fl.get("cx_b")), H="x", I=mm(fl.get("cx_d")), kind="area")
            else:
                it.update(J=None, kind="etc")
            it["repair"], it["cause"] = classify(ct, it["member"], SV.crack_width(fl)[1], kinds)      # 균열폭 범위(0.1~0.3)는 최대값으로
            if fl.get("progress") and fl["progress"] != "없음":
                it["desc"] += f" 진행성 {fl['progress']}"
        elif p.get("photo_only"):                          # (v2.114) 전경사진: 외부 = 정면 …, 내부 = 실 용도
            it["sec"] = "in" if SV.view_side(r) == "내부" else "out"
            it.update(member="", desc=SV.view_place(r), J=None, kind="etc")
        elif p.get("area"):                                # 하중조사 = 구역의 실 용도
            it["use"] = fl.get("use") or r.get("name") or ""
            it["desc"] = SV.summary(r, P) or r.get("purpose", "")
            it.update(J=None, kind="etc")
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
        if p.get("equip"):
            it["tests"] = photo_tests(r)
            it["eqno"] = {c: f"{SV.eq_mark(c)}-{SV.eq_no_txt(e.get('no'))}" for c, e in ((fl.get("eq") or {}).items() if isinstance(fl.get("eq"), dict) else ())
                          if isinstance(e, dict) and e.get("no")}
        it["photo_axis"] = ph_loc
        it.setdefault("repair", "")
        it.setdefault("cause", "")
        it["struct"] = is_struct(it["member"])
        it["qty"] = qty_of(it)
        out.append(it)
    for k, it in enumerate(out, 1):
        it["seq"] = k
    return out


def merge_dev(main, dev):
    """전개도 항목을 평면도(메인도면) 항목 뒤에 붙임. 같은 번호 · 같은 내용(어플에서 '같은 번호 위치 추가')이면 한 줄로 묶어 개소 · 사진을 합침"""
    same = ("no", "purpose", "member", "desc", "E", "F", "I")
    for it in dev:
        k = it["key"].split("|", 1)[1]
        m = next((x for x in main if "|" in k and x["key"].split("|", 1)[1] == k and all(x[s] == it[s] for s in same)), None)
        if m is None:
            main.append(it)
            continue
        m["count"] += it["count"]
        m["uids"] = m["uids"] + it["uids"]
        m["photos"] = m["photos"] + [p for p in it["photos"] if p not in m["photos"]]
        m["qty"] = qty_of(m)
    return main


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


def _dec(v):
    """2 → '2.0', 0.25 → '0.25'"""
    return f"{float(v):.1f}" if round(float(v), 1) == round(float(v), 4) else f"{float(v):g}"


def scale_text(it):
    """사진첩 '내용' 의 규모 — 적은 것만: '2.0m X 2.0m' · 'cw=0.3mm, L=1.5m'. 안 적었으면 ''"""
    t = lambda v, u: f"{_dec(v)}{u}" if isinstance(v, (int, float)) else ""        # noqa: E731
    a, b = it.get("F"), it.get("I")
    if it["kind"] == "crack":
        if isinstance(a, str) and "~" in a:                    # 균열폭 범위 '0.1~0.3'
            return ", ".join(x for x in (f"cw={a}mm", t(b, "m") and "L=" + t(b, "m")) if x)
        return ", ".join(x for x in (t(a, "mm") and "cw=" + t(a, "mm"), t(b, "m") and "L=" + t(b, "m")) if x)
    if it["kind"] == "area":
        return " X ".join(x for x in (t(a, "m"), t(b, "m")) if x)
    if it["kind"] == "length":
        return t(a, "m") and "L=" + t(a, "m")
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
            if col == 6 and any(isinstance(it["F"], str) and "~" in it["F"] for it in its):      # 균열폭 범위 '0.1~0.3' 이 잘리지 않게
                wv = max(wv or 0, 8.5)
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
                ws.cell(row=r, column=XL_PH + k).value = (it.get("photo_no") or {}).get(ph) or photo_stem(ph)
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
    """보수방안별 물량집계 — [구조체 | 비구조체 | 합계] × (보수방안 · 부위 · 손상물량 · 소계)
    소계 = 왼쪽 손상물량을 더하는 식, 합계의 손상물량 = 같은 부위의 구조체 · 비구조체 손상물량을 더하는 식 (화면에 보이는 둘째 자리 값끼리 더함)"""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as CL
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
            for i, fl in enumerate(floors):
                ws.cell(row=r + i, column=col + 1, value=fl).alignment = C
                v = vals.get(fl, 0.0)
                v = v if isinstance(v, str) else round(v, 2)       # 글자 = 식
                q = ws.cell(row=r + i, column=col + 2, value=v)
                q.number_format, q.alignment = "0.00", R
                for k in range(4):
                    ws.cell(row=r + i, column=col + k).border = D if k in (1, 2) else B
            ws.merge_cells(start_row=r, start_column=col + 3, end_row=r + n - 1, end_column=col + 3)
            sc = ws.cell(row=r, column=col + 3, value=f"=SUM({CL(col + 2)}{r}:{CL(col + 2)}{r + n - 1})")
            sc.number_format, sc.alignment = "0.00", C
            r += n
        return r

    order = lambda d: sorted(d.items(), key=lambda kv: -sum(kv[1].values()))       # noqa: E731
    st = order(tab["구조체"]) or [("-", {})]
    ns = order(tab["비구조체"]) or [("-", {})]
    e1, e2 = block(1, "구조체", st, yel), block(6, "비구조체", ns, yel)          # 끝 줄 + 1
    allv = {}
    for i, fl in enumerate(floors):
        if n == 1:
            allv[fl] = f"=SUM(C3:C{e1 - 1})+SUM(H3:H{e2 - 1})"
        else:                                                  # 도면이 여럿: 같은 부위 줄만 골라서
            allv[fl] = "=" + "+".join(f"{c}{r}" for c, e in (("C", e1), ("H", e2)) for r in range(3 + i, e, n))
    block(11, "합계", [("구조체\n+비구조체", allv)], blu)
    for col, w in zip("ABCDEFGHIJKLMN", (16, 12, 12, 10, 3, 16, 12, 12, 10, 3, 16, 12, 12, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    ws.page_setup.orientation = "landscape"                    # 인쇄: 가로 한 장 너비
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


# --------------------------------------------------------------------------- 사진첩 (Word → 한글)
def damage_groups(groups):
    """손상물량표에 들어갈 것만 (전경사진 · 장비조사는 사진첩에만). 줄 번호는 다시 1번부터"""
    out = []
    for name, its in groups:
        keep = [it for it in its if it.get("purpose") not in XL_SKIP]
        for k, it in enumerate(keep, 1):
            it["seq"] = k
        if keep:
            out.append((name, keep))
    return out


def number_photos(groups):
    """손상현황 사진번호: 사진첩에 들어가는 순서대로 NO.01, NO.02 … → 항목마다 photo_no = {사진: 번호} (엑셀 · 사진첩이 같이 씀). → 사진 수
    파일이 없는 사진은 사진첩에 못 들어가므로 세지 않음"""
    n = 0
    for _name, its in groups:
        for it in its:
            it["photo_no"] = {}
            for p in it["photos"] if it.get("sec") == "damage" else ():
                if os.path.isfile(str(p)):
                    n += 1
                    it["photo_no"][p] = f"NO.{n:02d}"
    return n


BOARD = (("site", "현 장 명"), ("date", "조사일시"), ("item", "조사항목"), ("place", "위    치"))      # 장비조사 사진 속 표


def building_name(project, task=""):
    """프로젝트 이름에서 과업명을 뺀 건물명: '[과업] 건물' · '과업 건물' → '건물'"""
    p, t = str(project or "").strip(), str(task or "").strip()
    p = re.sub(r"^\[[^\]]*\]\s*(?=\S)", "", p) if not t or not p.startswith(f"[{t}]") else p[len(t) + 2:].strip() or p
    if t and p.startswith(t):
        p = p[len(t):].strip(" -·_/|") or p
    return p


def board_default(it, code, site="", name=""):
    """장비조사 사진 속 표의 처음 값 {site 현장명, date 조사일시, item 조사항목, place 위치}. code = 시험 열쇠 (모르면 '')"""
    t = SV.EQUIP_SHORT.get(code, "부재검측" if it.get("purpose") == "부재검측" else "")
    d = str(it.get("date") or "")
    return {"site": site, "date": d[2:10].replace("-", ".") if re.match(r"\d{4}-\d\d-\d\d", d) else d, "item": f"{t} 조사" if t else "장비조사",
            "place": (it.get("axis") if "axis" in (it.get("_edited") or ()) else "") or it.get("floor") or floor_text(name)}


def board_vals(it, code, site="", name=""):
    """처음 값 + 뽑기 창에서 직접 고친 값 (it['board'] = {시험: {칸: 글자}})"""
    return {**board_default(it, code, site, name), **((it.get("board") or {}).get(code) or {})}


def board_rows(v):
    return [(t, v[k]) for k, t in BOARD]


def album_sections(groups, project="", site="", titles=None, with_nophoto=False):
    """→ [(구분 글자, 칸 목록)] — 외부전경 · 내부전경 · 손상현황 · 장비조사 (빈 구분은 뺌). number_photos 를 먼저 부를 것.
    칸 = {photo, lab(왼쪽 위 글자: '위 치' 또는 사진번호), loc, body, name, board(장비조사 사진 속 표)}
    project = 건물명 (외부 '내용'), site = 과업명 (장비조사 '현장명')"""
    m = re.search(r"\(([^()]+)\)\s*$", project or "")
    part = f"({m.group(1).strip()})" if m else ""              # '동대구역사(최초 신축부)' → 층 뒤에도 '4층(최초 신축부)'
    titles = titles or {}
    sec = {k: [] for k, _t in SECTIONS}
    for name, its in groups:
        for it in its:
            k, ed = it.get("sec") or "damage", it.get("_edited") or ()
            fl = it.get("floor") or floor_text(name)
            own = it.get("axis") if "axis" in ed else ""         # 목록에서 위치를 직접 고쳤으면 그대로
            phs = [p for p in it["photos"] if os.path.isfile(str(p))]
            for p in phs or ([None] if with_nophoto else []):
                c = {"photo": p, "lab": "위 치", "loc": own or fl + part, "body": "", "name": photo_stem(p) if p else ""}
                if k == "out":
                    v = str(it["desc"] or "").strip()
                    v = v if v.endswith("전경") else f"{v} 전경".strip()
                    c.update(loc=own or "외부", body=f"{project} {v}".strip())
                elif k == "in":
                    c.update(loc=own or "내부", body=f"{fl} {it['desc'] if 'use' not in it or 'desc' in ed else it['use']}".strip())
                elif k == "damage":
                    c.update(lab=(it.get("photo_no") or {}).get(p) or "-", body=" ".join(x for x in (it["desc"], scale_text(it)) if x))
                else:
                    code = (it.get("tests") or {}).get(p, "")
                    v, mine = board_vals(it, code, site or project, name), (it.get("board") or {}).get(code) or {}
                    c.update(body=it["desc"] if "desc" in ed else f"{v['item']} 현황".strip(), board=board_rows(v))
                    if mine.get("place"):                      # 표의 위치를 고치면 사진 아래 위치도 같이
                        c["loc"] = mine["place"] + ("" if part and part in mine["place"] else part)
                sec[k].append(c)
    return [(titles.get(k, t), sec[k]) for k, t in SECTIONS if sec[k]]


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


def _wrap(draw, text, font, width):
    """칸 너비에 맞춰 줄 나누기 (띄어쓰기 먼저, 한 낱말이 길면 글자에서)"""
    out, cur = [], ""
    for w in str(text or "").split():
        if cur and draw.textlength(f"{cur} {w}", font=font) <= width:
            cur = f"{cur} {w}"
            continue
        if cur:
            out.append(cur)
        cur = ""
        for ch in w:
            if cur and draw.textlength(cur + ch, font=font) > width:
                out.append(cur)
                cur = ""
            cur += ch
    return out + [cur] if cur or not out else out


def draw_board(im, rows, wmm, log=print):
    """장비조사 사진 왼쪽 아래에 표(현장명 · 조사일시 · 조사항목 · 위치)를 그림. wmm = 종이에서 사진의 너비 (글자 크기를 늘 같게)"""
    from PIL import ImageDraw, ImageFont
    from cad_analysis.recog.orig_dwg import _font_path
    fp = _font_path()
    if not fp:
        log("  한글 글꼴을 찾지 못해 장비조사 사진에 표를 넣지 못했습니다.")
        return im
    mm = im.width / wmm
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(fp, max(8, round(2.7 * mm)))
    pad, lh, lw = 0.8 * mm, 3.3 * mm, max(1, round(0.2 * mm))
    c1 = max(d.textlength(k, font=f) for k, _v in rows) + pad * 2
    W = min(40 * mm, im.width - 2 * mm)
    cells = [(k, _wrap(d, v, f, W - c1 - pad * 2)[:3]) for k, v in rows]
    hs = [max(4.6 * mm, len(v) * lh + 1.2 * mm) for _k, v in cells]
    x, y = 1 * mm, im.height - 1 * mm - sum(hs)
    d.rectangle((x, y, x + W, y + sum(hs)), fill="white", outline="black", width=lw)
    for i, ((k, v), h) in enumerate(zip(cells, hs)):
        if i:
            d.line((x, y, x + W, y), fill="black", width=lw)
        d.text((x + c1 / 2, y + h / 2), k, font=f, fill="black", anchor="mm")
        for j, t in enumerate(v):
            d.text((x + c1 + pad, y + h / 2 + (j - (len(v) - 1) / 2) * lh), t, font=f, fill="black", anchor="lm")
        y += h
    d.line((x + c1, y - sum(hs), x + c1, y), fill="black", width=lw)
    return im


def _fit_image(path, wmm, hmm, board=None, log=print):
    """칸에 맞춘 JPEG (가로세로 비율 유지, 회전 정보 반영) → (BytesIO, w_mm, h_mm). board = 사진 속에 넣을 표"""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    iw, ih = im.size
    k = min(wmm / iw, hmm / ih)
    w, h = iw * k, ih * k
    px = 1400 / max(iw, ih)
    if px < 1 or board:                                    # 표를 넣을 때는 작은 사진도 키워서 글자가 또렷하게
        im = im.resize((max(1, int(iw * px)), max(1, int(ih * px))), Image.LANCZOS)
    if board:
        im = draw_board(im, board, w, log)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    buf.seek(0)
    return buf, w, h


def write_album_docx(path, sections, title="", header="", log=print):
    """sections = album_sections() — 구분마다 새 쪽, 오른쪽 위에 <구분>. → 쪽 수"""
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
    pages = [(sec_t, blocks[i:i + 6]) for sec_t, blocks in sections for i in range(0, len(blocks), 6)] or [("", [])]
    for pi, (section, page) in enumerate(pages):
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
        mar = OxmlElement("w:tblCellMar")                      # 칸 안 여백 0.5mm — 사진이 가운데 오고 'NO.100' 도 한 줄에
        for side_ in ("left", "right"):
            m_ = OxmlElement(f"w:{side_}")
            m_.set(qn("w:w"), "28")
            m_.set(qn("w:type"), "dxa")
            mar.append(m_)
        tblPr.append(mar)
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
                        buf, w, h = _fit_image(blk["photo"], W_LAB + W_VAL - 2, PH_H - 2, blk.get("board"), log)
                        pp.add_run().add_picture(buf, width=Mm(w), height=Mm(h))
                    except Exception as e:  # noqa: BLE001
                        pp.add_run(f"(사진을 열 수 없음: {os.path.basename(str(blk['photo']))})")
                        log(f"  사진 오류: {blk['photo']} — {e}")
                for rr, lab, key in ((lr, (blk or {}).get("lab") or "위 치", "loc"), (cr, "내 용", "body")):
                    lc, vc = rr.cells[side * 2], rr.cells[side * 2 + 1]
                    for c in (lc, vc):
                        _vcenter(c)
                        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    lr_ = lc.paragraphs[0].add_run(lab)
                    lr_.font.size, lr_.bold = Pt(9.5), True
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
