"""현장조사 — 번호 검측위치 + 용도별 입력 (부재검측 / 균열검토 / 사용자 추가 용도).

A record is a plain dict in AnalysisResult.surveys (saved with the analysis in the DB):
  id, no (1,2,3…), purpose ("부재검측"), member (id|None), t0, t1 (position along a linear
  member, 0..1; t1=None for a point), x, y (placed position), dx, dy (offset inside a column),
  bx, by (number-bubble offset from the point, mm), name (부재명), size_b, size_h (mm), length (m),
  rebar {"상부근|I단": "4-HD22", …}, exist ("존재"/"없음"/"상이"), fields {…}, photos [...], memo, date
"""
from __future__ import annotations

import csv
import os
import uuid
from datetime import datetime
import subprocess
import sys
import tkinter as tk
from datetime import date
from tkinter import ttk, filedialog, messagebox

from cad_analysis.common.model import KIND_KO
from cad_analysis import theme as TH

FONT = (TH.FAM, 9)

# --------------------------------------------------------------------------- purposes
# name: {color, size, length, rebar, exist, fields: [(key, label, unit, choices)]}
DEFAULT_PURPOSES = {
    # 전경사진 = 위치 · 사진 · 추가사항 · 조사일만 (어플 v2.70 과 같음)
    "전경사진": {"color": "#7c3aed", "photo_only": True, "size": False, "length": False, "rebar": False, "exist": False, "fields": [
        ["loc", "위치", "", ["전경", "정면", "배면", "좌측면", "우측면", "주출입구", "옥상", "주변"]],
        ["side", "구분", "", ["외부", "내부"]], ["room", "실 용도", "", None]]},      # (v2.114) 외부 = 위치, 내부 = 실 용도
    # 부재검측 비파괴: 슈미트(타격 횟수) · 탄산화(피복 · 중성화 깊이) — 어플은 철근 아래 ＋/－ · 두 칸
    "부재검측": {"color": "#d62828", "size": True, "length": True, "rebar": True, "exist": True, "fields": [
        ["schmidt", "슈미트 (타격 횟수)", "회", None], ["carb_cover", "탄산화 피복", "mm", None], ["carb_depth", "탄산화 깊이", "mm", None]]},
    # 균열·손상: 종류별 번호(CR1, LK1 …) — 휴대폰 '＋ 균열 추가'에서 종류 → 크기 → 사진(crack_번호_00)
    "균열검토": {"color": "#dc2626", "crack": True, "size": False, "length": False, "rebar": False, "exist": False, "fields": [
        ["ctype", "손상종류", "", ["균열", "누수", "백화", "철근노출", "박리/박락", "열화", "이질재이격", "기타"]],
        ["cmem", "부재", "", ["기둥", "큰보", "작은보", "슬래브", "바닥", "내력벽", "조적벽", "기타"]],
        ["crack_w", "균열폭", "mm", None],
        ["crack_w2", "균열폭 최대", "mm", None],                          # (v2.122) 선택 — 적으면 0.1~0.3
        ["crack_l", "균열길이", "m", None],
        ["leak_w", "누수폭", "m", None], ["leak_l", "누수길이", "m", None],
        ["ar_b", "범위 가로", "m", None], ["ar_l", "범위 세로", "m", None],
        ["dmg_b", "범위 B", "mm", None], ["dmg_d", "범위 D", "mm", None],
        ["gap_w", "이격폭", "mm", None], ["gap_l", "이격길이", "m", None],
        ["rebar_l", "노출길이", "mm", None],                              # 예전 철근노출 기록 (v2.114 부터 아래 B · D m)
        ["rb_b", "B(노출폭)", "m", None], ["rb_d", "D(노출길이)", "m", None],
        ["cm_b", "B", "m", None], ["cm_d", "D", "m", None],            # 휴대폰에서 직접 추가한 종류 (고정불량 …) — v2.105 부터 m
        ["cx_b", "B", "mm", None], ["cx_d", "D", "mm", None],          # 〃 예전 기록 · 전차비교 (mm)
        ["ea", "개소", "EA", None],                                     # 한 위치에 여러 개 (빈칸 = 1)
        ["shape", "균열형태", "", ["수직", "수평", "경사", "망상", "기타"]],     # 여러 개 = '수직,수평'
        ["ckind", "종류", "", None],                                    # 미장 · 개구부 주변 · 이격 … (여러 개 = 쉼표)
        ["progress", "진행성", "", ["없음", "있음", "관찰필요"]],
        ["trace", "흔적", "", ["있음", "없음"]]]},
    # (v2.75) 장비조사 — 시험마다 번호 · 값 · 사진 (어플 입력표). fields.eq = {코드: {no, v: {…}, ph: [사진 uid]}}
    "장비조사": {"color": "#2563eb", "equip": True, "size": False, "length": False, "rebar": False, "exist": False, "fields": []},
    # 영역(사각형) 조사 — 실 용도 · 마감 · 천장 → 하중 참고값
    "하중조사": {"color": "#0f766e", "area": True, "size": False, "length": False, "rebar": False, "exist": False,
             "fields": [
                 ["use", "실 용도", "", None], ["fin", "바닥 마감", "", None], ["fin_t", "마감 두께", "mm", None],
                 ["ceil", "천장", "", None], ["ceil_h", "천장고", "m", None],
                 ["part", "칸막이", "", ["없음", "가동 경량칸막이", "조적·고정벽"]],
                 ["equip", "설비·장비", "", ["없음", "있음(경량)", "있음(중량)"]]]},
    # (v2.125) 기울기 · 부동침하 — 어플에서 도면에 선(line)으로 그린 조사. 계산은 어플(tiltsettle.js)이 하고 PC 는 결과를 보여 줌
    "기울기": {"color": "#be185d", "line": True, "size": False, "length": False, "rebar": False, "exist": False, "fields": [
        ["way", "검측법", "", None], ["L", "수평거리 L", "m", None],
        ["hH", "높이 H", "m", None], ["hH2", "높이 H₂", "m", None], ["hD", "변위 δ", "mm", None], ["thH", "θH", "°", None], ["thL", "θL", "°", None], ["thd", "θd", "°", None],
        ["slope", "기울기", "", None], ["grade", "등급", "", None]]},
    "부동침하": {"color": "#0e7490", "line": True, "size": False, "length": False, "rebar": False, "exist": False, "fields": [
        ["npt", "측정점", "개", None], ["diff", "높이차(최대−최소)", "mm", None], ["slope", "최대 기울기", "", None], ["grade", "등급", "", None]]},
    "기타": {"color": "#64748b", "size": False, "length": False, "rebar": False, "exist": False, "fields": [
        ["item", "구분", "", ["외관", "마감", "설비", "누수흔적", "변형", "기타"]], ["desc", "내용", "", None]]},
}
CRACK_CODE = {"균열": "CR", "누수": "LK", "백화": "EF", "철근노출": "RB", "박리/박락": "SP", "열화": "DT", "이질재이격": "SG",
              "기타": "ET",
              # 예전 종류 (v2.25 이전 기록)
              "보 미장균열": "PB", "기둥 미장균열": "PC", "벽 미장균열": "PW", "파손": "DM"}


def rebar_old(fl):
    """예전 철근노출 기록의 노출길이(mm) → D(m) 글자. 새로 적은 기록이면 None (어플 rebarNew 와 같게)"""
    if (fl or {}).get("ctype") != "철근노출" or fl.get("rb_d") not in (None, ""):
        return None
    try:
        return f"{float(fl.get('rebar_l')) / 1000:.4f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return None


def width_range(a, b=None):
    """균열폭 처음 · 최대(선택) → (글자, 큰 값): ('0.1', '0.3') → ('0.1~0.3', 0.3). 최대가 없으면 처음 값만 (어플 crackW 와 같게)"""
    vs = []
    for v in (a, b):
        t = str(v if v is not None else "").strip()
        if not t:
            continue
        try:
            vs.append((float(t), t))
        except ValueError:
            vs.append((None, t))
    if not vs:
        return "", None
    nums = sorted((x for x in vs if x[0] is not None), key=lambda x: x[0])
    if not nums:
        return vs[0][1], None
    lo, hi = nums[0], nums[-1]
    return (lo[1] if lo[0] == hi[0] else f"{lo[1]}~{hi[1]}"), hi[0]


def crack_width(fl):
    return width_range((fl or {}).get("crack_w"), (fl or {}).get("crack_w2"))


def crack_size(fl):
    fl = fl or {}
    t = fl.get("ctype")
    v = lambda k: fl.get(k) if fl.get(k) not in (None, "") else "?"      # noqa: E731
    if t in ("보 미장균열", "기둥 미장균열", "벽 미장균열", "균열"):
        return f"{crack_width(fl)[0] or '?'}mm × {v('crack_l')}m"
    if t == "누수":
        return f"{v('leak_w')}m × {v('leak_l')}m"
    if t in ("백화", "열화"):
        return f"{v('ar_b')}m × {v('ar_l')}m"
    if t == "이질재이격":
        return f"{v('gap_w')}mm × {v('gap_l')}m"
    if t in ("파손", "박리/박락"):
        return f"{v('dmg_b')} × {v('dmg_d')}mm"
    if t == "철근노출":
        if fl.get("rb_b") in (None, "") and (fl.get("rb_d") not in (None, "") or fl.get("rebar_l") not in (None, "")):
            return f"L={fl['rb_d']}m" if fl.get("rb_d") not in (None, "") else f"L={fl['rebar_l']}mm"
        return f"{v('rb_b')}m × {v('rb_d')}m"
    if fl.get("cm_b") not in (None, "") or fl.get("cm_d") not in (None, ""):     # 직접 추가한 종류 (v2.105 부터 m)
        return f"{v('cm_b')} × {v('cm_d')}m"
    if fl.get("cx_b") not in (None, "") or fl.get("cx_d") not in (None, ""):     # 〃 예전 기록 (mm)
        return f"{v('cx_b')} × {v('cx_d')}mm"
    return ""


def is_placed(rec):
    """휴대폰 균열 목록에서 만들고 아직 도면에 놓지 않은 기록은 False."""
    return not (rec.get("x") is None and not rec.get("area") and not rec.get("poly") and rec.get("member") is None)

# KDS 41 12 00 표 3.2-1 기본등분포활하중 (kN/m²) — 대표 용도
LL_KDS = {
    "주거(거실)": 2.0, "주거(발코니)": 3.0, "공동주택 공용실": 5.0,
    "일반 사무실": 2.5, "특수용도 사무실": 5.0, "문서보관실": 5.0, "사무실 복도·로비": 5.0,
    "회의실·고정석 집회": 4.0, "이동석 집회·강당": 5.0, "학교 교실": 3.0, "학교 복도": 4.0,
    "병원 병실": 2.0, "병원 수술실·실험실": 3.0, "판매(1층)": 5.0, "판매(2층 이상)": 4.0,
    "음식점·식당": 5.0, "체육시설": 5.0, "도서관 열람실": 3.0, "도서관 서고": 7.5,
    "경량품 창고": 6.0, "중량품 창고": 12.0, "경공업 공장": 6.0, "중공업 공장": 12.0,
    "주차장(승용차)": 3.0, "기계실·전기실·공조실": 5.0, "계단(주거)": 2.0, "계단(기타)": 4.0,
    "지붕(점유 안 함)": 1.0, "지붕(산책로·정원)": 3.0, "옥상정원": 5.0,
}
# 바닥 마감 단위중량 (kN/m³) — 0 은 얇은 마감(0.1 kN/m² 로 봄)
FIN_GAMMA = {
    "시멘트 모르타르": 20.0, "타일+모르타르": 21.0, "석재(대리석·화강석)": 26.0, "무근콘크리트(누름)": 23.0,
    "경량기포콘크리트": 5.0, "온돌(기포+모르타르)": 13.0, "목재 마루": 8.0, "아스팔트방수+보호콘크리트": 22.0,
    "에폭시·도장": 0.0, "데코타일·장판": 0.0, "카펫": 0.0, "없음(노출)": 0.0,
}
# 천장 (kN/m², 설비 매달림 제외)
CEIL_KN = {"석고보드(경량철골)": 0.2, "텍스(T-bar)": 0.15, "금속 천장": 0.15, "목재 천장": 0.2, "노출 천장": 0.0, "기타": 0.0}
AREA_NAMES = ["사무실", "회의실", "복도", "화장실", "계단실", "기계실", "창고", "주거", "옥상"]
FIELD_CHOICES = {"use": list(LL_KDS), "fin": list(FIN_GAMMA), "ceil": list(CEIL_KN)}


def load_calc(fl):
    """→ dict(fin, ceil, dl, ll, part_add) — kN/m². ll=None 이면 용도 미지정/표에 없음."""
    fl = fl or {}
    g = FIN_GAMMA.get(fl.get("fin"))
    try:
        t = float(fl.get("fin_t") or 0)
    except ValueError:
        t = 0.0
    fin = (g * t / 1000 if g else (0.1 if fl.get("fin") and fl.get("fin") != "없음(노출)" else 0.0)) if g is not None else 0.0
    ceil = CEIL_KN.get(fl.get("ceil"), 0.0)
    ll = LL_KDS.get(fl.get("use"))
    part = 1.0 if fl.get("part") == "가동 경량칸막이" and ll is not None and ll < 4.0 else 0.0
    return {"fin": fin, "ceil": ceil, "dl": fin + ceil, "ll": None if ll is None else ll + part, "part_add": part}


def load_text(fl):
    c = load_calc(fl)
    parts = []
    if c["dl"]:
        parts.append(f"마감·천장 DL {c['dl']:.2f}")
    if c["ll"] is not None:
        parts.append(f"LL {c['ll']:.1f}" + ("(칸막이+1.0)" if c["part_add"] else ""))
    return " · ".join(parts) + " kN/m²" if parts else ""


def poly_pts(rec):
    p = rec.get("poly") or []
    return [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)] if len(p) >= 6 else None


def area_rect(rec):
    pl = poly_pts(rec)
    if pl:
        xs, ys = [q[0] for q in pl], [q[1] for q in pl]
        return (min(xs), min(ys), max(xs), max(ys))
    a = rec.get("area")
    if not a or len(a) != 4:
        return None
    return (min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3]))


def line_pts(rec):
    """(v2.125) 기울기 화살표 · 부동침하 측정점 [(x, y) …] — 없으면 None"""
    p = rec.get("line") or []
    return [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)] if len(p) >= 4 else None


def _fnum(v):
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


TILT_ONLY = {"도분초법": ("thH", "thL", "thd"), "높이변위법": ("hH", "hH2", "hD")}      # 기울기 검측법마다 다른 값 (way 가 없으면 도분초법)


def tilt_way(rec):
    return "높이변위법" if (rec.get("fields") or {}).get("way") == "높이변위법" else "도분초법"


TILT_GRADES = (("A", 750), ("B", 500), ("C", 250), ("D", 150), ("E", 0))      # 1/n 의 n 이 이 값 이상 (어플 tiltsettle.js GRADES 와 같게)


def slope_of(dist, dh):
    """(v2.125) 높이차 / 거리 → ("1/500", "B") — 어플 tiltsettle.js ratio() 와 같은 규칙"""
    if not dh:
        return "0", "A"
    g = lambda v: next(k for k, m in TILT_GRADES if v >= m)      # noqa: E731
    v = dist / dh
    n = int(v + 0.5)
    if g(n) != g(v):                                  # 반올림 때문에 글자와 등급이 어긋나지 않게
        n = int(v)
    return f"1/{n}", g(v)


def line_labels(rec):
    """→ (점마다 높이 글자, 점 사이마다 (거리 글자, 기울기 "1/500"), 화살표 옆 글자). 거리를 고치지 않았으면 도면에서 잰 값 (어플과 같게)"""
    pts, fl = line_pts(rec) or [], rec.get("fields") or {}
    if rec.get("purpose") == "기울기":
        return [], [], f"{fl['slope']} ({fl.get('grade', '')})" if fl.get("slope") else ""
    vs = fl.get("pts") or []
    hs = [_fnum(vs[i].get("h")) if i < len(vs) else None for i in range(len(pts))]
    seg = []
    for i in range(1, len(pts)):
        d = _fnum(vs[i].get("d")) if i < len(vs) else None
        if d is None:
            d = ((pts[i][0] - pts[i - 1][0]) ** 2 + (pts[i][1] - pts[i - 1][1]) ** 2) ** 0.5
        dh = None if hs[i] is None or hs[i - 1] is None else round(abs(hs[i] - hs[i - 1]), 2)
        seg.append((f"{d:,.0f}", "" if dh is None or not d > 0 else slope_of(d, dh)[0]))
    return ["" if h is None else f"{h:g}" for h in hs], seg, ""


def area_m2(rec):
    pl = poly_pts(rec)
    if pl:
        n = len(pl)
        return abs(sum(pl[i][0] * pl[(i + 1) % n][1] - pl[(i + 1) % n][0] * pl[i][1] for i in range(n))) / 2 / 1e6
    r = area_rect(rec)
    return (r[2] - r[0]) * (r[3] - r[1]) / 1e6 if r else 0.0
EXTRA_COLORS = ("#2563eb", "#7c3aed", "#0f766e", "#ca8a04", "#db2777", "#0891b2", "#4d7c0f", "#6b7280")
EXIST = ("존재", "없음", "상이(도면과 다름)")


def purposes(cfg) -> dict:
    """Default purposes + user-added ones (settings)."""
    out = {k: dict(v) for k, v in DEFAULT_PURPOSES.items()}
    for name, p in (cfg.get("survey_purposes") or {}).items():
        out[name] = p
    return out


def add_purpose(cfg, name, field_labels, size=False, length=False, rebar=False, exist=False):
    cur = cfg.setdefault("survey_purposes", {})
    n = len(cur)
    fields = []
    for i, lab in enumerate([f.strip() for f in field_labels if f.strip()]):
        unit = ""
        if "(" in lab and lab.endswith(")"):
            lab, unit = lab[:lab.index("(")].strip(), lab[lab.index("(") + 1:-1]
        fields.append([f"f{i + 1}", lab, unit, None])
    cur[name] = {"color": EXTRA_COLORS[n % len(EXTRA_COLORS)], "size": size, "length": length,
                 "rebar": rebar, "exist": exist, "fields": fields}
    return cur[name]


# --------------------------------------------------------------------------- rebar grid
def is_slab(rec):
    """부재명 종류가 슬래브 · 바닥인 기록 (철근 = 단변 · 장변 칸)"""
    return str(rec.get("mkind") or rec.get("name") or "").startswith(("슬래브", "바닥"))


def rebar_layout(kind):
    if kind == "column":
        return ["주근", "띠철근", "주근배치"], ["단부", "중앙"]
    if kind == "wall":
        return ["배근"], ["수직근", "수평근"]
    if kind == "slab":                                    # (v2.105) 어플 rebarLayout("s") 와 같게
        return ["단변상부근", "단변하부근", "장변상부근", "장변하부근"], ["단부", "중앙"]
    return ["상부근", "상부근2", "하부근", "하부근2", "스터럽"], ["I단", "중앙", "J단"]


# --------------------------------------------------------------------------- records
def no_group(purpose, P=None):
    """번호 묶음 — (v2.75) 조사(용도)마다 따로 1번부터 (부재검측 · 균열검토 · 하중조사 · 전경사진 · 장비조사 …)"""
    return purpose or "기타"


def next_no(surveys, purpose=None, P=None):
    """다음 번호 — purpose 를 주면 같은 번호 묶음(no_group) 안에서만 셈"""
    if purpose is not None:
        g = no_group(purpose, P)
        surveys = [s for s in surveys if no_group(s.get("purpose"), P) == g]
    return max((int(s.get("no") or 0) for s in surveys), default=0) + 1


def member_name(m):
    if m is None:
        return ""
    return f"{KIND_KO[m.kind]} {m.name}".strip() if m.name else KIND_KO[m.kind]


def new_record(surveys, purpose, member, t0, t1, x, y, bubble=(0.0, 0.0)):
    sid = max((s["id"] for s in surveys), default=0) + 1
    return {"id": sid, "uid": uuid.uuid4().hex, "updated": now_iso(), "no": next_no(surveys, purpose), "purpose": purpose,
            "member": member.id if member else None, "t0": t0, "t1": t1, "x": x, "y": y,
            "bx": bubble[0], "by": bubble[1], "name": member_name(member),
            "size_b": "", "size_h": "", "length": "", "rebar": {}, "exist": "존재" if member else "",
            "fields": {}, "photos": [], "memo": "", "date": date.today().isoformat()}


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def migrate(rec):
    """v2.3 records (type/label/data) → v2.4 format, in place. Also stamps uid/updated."""
    rec.setdefault("uid", uuid.uuid4().hex)
    rec.setdefault("updated", rec.get("date") or now_iso())
    if "purpose" in rec:
        return rec
    t = rec.get("type")
    d = rec.get("data", {})
    rec["purpose"] = {"size": "부재검측", "rebar": "부재검측", "damage": "균열검토"}.get(t, "부재검측")
    rec.setdefault("no", rec.get("id"))
    rec.setdefault("bx", 0.0)
    rec.setdefault("by", 0.0)
    rec.setdefault("name", "")
    rec["size_b"], rec["size_h"] = d.get("b", ""), d.get("h", "")
    rec.setdefault("length", "")
    rec["rebar"] = {}
    if t == "rebar":
        rec["rebar"] = {"상부근|중앙": d.get("main", ""), "스터럽|중앙": d.get("tie", "")}
    rec.setdefault("exist", "존재")
    rec["fields"] = {"crack_w": d.get("crack_w", ""), "crack_l": d.get("crack_l", "")} if t == "damage" else {}
    old = rec.get("memo", "")
    if t not in ("size", "rebar", "damage") and d:
        old = (old + "\n" if old else "") + ", ".join(f"{k}={v}" for k, v in d.items())
    rec["memo"] = old
    return rec


def _lin_pt(m, t):
    return (m.p1[0] + (m.p2[0] - m.p1[0]) * t, m.p1[1] + (m.p2[1] - m.p1[1]) * t)


def geometry(rec, byid):
    """("point", p) / ("span", a, b) / ("area", (x0, y0, x1, y1)) — follows the member when it is edited."""
    r = area_rect(rec)
    if r:
        return ("area", r)
    m = byid.get(rec.get("member"))
    if m is not None and m.kind != "column" and not m.curved and rec.get("t0") is not None:
        a = _lin_pt(m, rec["t0"])
        if rec.get("t1") is not None:
            return ("span", a, _lin_pt(m, rec["t1"]))
        return ("point", a)
    if m is not None and m.kind == "column" and rec.get("dx") is not None:
        return ("point", (m.center[0] + rec["dx"], m.center[1] + rec["dy"]))
    if rec.get("x") is None:
        return ("point", (0.0, 0.0))
    return ("point", (rec["x"], rec["y"]))


def anchor(rec, byid):
    g = geometry(rec, byid)
    if g[0] == "span":
        return ((g[1][0] + g[2][0]) / 2, (g[1][1] + g[2][1]) / 2)
    if g[0] == "area":
        pl = poly_pts(rec)
        if pl:
            return max(pl, key=lambda q: q[1] - q[0])      # 왼쪽 위 꼭짓점
        return (g[1][0], g[1][3])          # 왼쪽 위 모서리
    return g[1]


def bubble(rec, byid):
    ax, ay = anchor(rec, byid)
    return ax + rec.get("bx", 0.0), ay + rec.get("by", 0.0)


def position_text(rec, byid):
    if line_pts(rec):
        return rec.get("purpose") or ""
    if rec.get("poly"):
        return f"다각형 영역 · 꼭짓점 {len(rec['poly']) // 2}개 · {area_m2(rec):.1f} m²"
    if not is_placed(rec):
        return "아직 도면에 배치하지 않음 (휴대폰 균열 목록)"
    r = area_rect(rec)
    if r:
        return f"영역 {(r[2] - r[0]) / 1000:.2f} × {(r[3] - r[1]) / 1000:.2f} m · {area_m2(rec):.1f} m²"
    m = byid.get(rec.get("member"))
    if m is None:
        return "부재 미지정" if rec.get("member") is None else "(부재 삭제됨)"
    s = f"{KIND_KO[m.kind]} {m.display_name()} #{m.id}"
    if m.kind != "column" and rec.get("t0") is not None:
        a = rec["t0"] * m.length_cc
        if rec.get("t1") is not None:
            b = rec["t1"] * m.length_cc
            s += f" · i단 {min(a, b):,.0f}~{max(a, b):,.0f} mm"
        else:
            s += f" · i단에서 {a:,.0f} mm"
    return s


def drawing_text(rec, byid):
    m = byid.get(rec.get("member"))
    if m is None:
        return ""
    s = f"도면: {m.size_text()}"
    if m.kind != "column":
        s += f", L={m.length_cc / 1000:.2f} m"
    return s


def rebar_filled(rec):
    return any(v for v in rec.get("rebar", {}).values())


def view_side(rec):
    """전경사진 구분 — '외부' | '내부' (구분이 없던 예전 기록 = 외부)"""
    return "내부" if ((rec or {}).get("fields") or {}).get("side") == "내부" else "외부"


def view_place(rec):
    """전경사진 위치 — 외부 = 정면 · 배면 …, 내부 = 실 용도"""
    fl = (rec or {}).get("fields") or {}
    return str(fl.get("room" if view_side(rec) == "내부" else "loc") or "")


def view_text(rec):
    return " · ".join(x for x in (view_side(rec), view_place(rec)) if x)


def room_choices(cfg):
    """전경사진 '내부' 목록 = 하중조사 실 용도와 같음 (어플 ROOM_USES) — 하중조사에서 '내 목록' 에 넣은 것도 같이"""
    return list(dict.fromkeys(list(FIELD_CHOICES["use"]) + list((cfg.get("picklists") or {}).get("하중조사.use", []))))


def summary(rec, P):
    p = P.get(rec["purpose"], {})
    parts = []
    fl = rec.get("fields") or {}
    if p.get("equip"):                                    # (v2.75) 장비조사 = 'SH-01 42R · PH-10 12mm'
        return eq_summary(rec) or "시험 등록 전"
    if p.get("photo_only"):
        return view_text(rec)
    if p.get("crack") and fl.get("ctype"):
        parts += [f"{fl.get('cmem', '') + ' ' if fl.get('cmem') else ''}{fl['ctype']} {crack_size(fl)}",
                  " 및 ".join(x for x in str(fl.get("shape") or "").split(",") if x),
                  str(fl.get("ckind") or "").replace(",", "·"), f"{fl['ea']}개소" if str(fl.get("ea") or "1") not in ("", "1") else "",
                  f"흔적 {fl['trace']}" if fl.get("trace") else "", f"진행성 {fl['progress']}" if fl.get("progress") else "",
                  "" if is_placed(rec) else "미배치"]
        return " · ".join(x for x in parts if x)
    if rec.get("area"):
        parts.append(f"{area_m2(rec):.1f}m²")
    if p.get("size") and (rec.get("size_b") or rec.get("size_h")):
        parts.append(mem_size_txt(rec))
    if p.get("length") and rec.get("length"):
        parts.append(f"L={rec['length']}m")
    if p.get("rebar"):
        parts.append("철근 입력" if rebar_filled(rec) else "")
    if p.get("exist") and rec.get("exist") and rec["exist"] != "존재":
        parts.append(rec["exist"])
    for key, lab, unit, _ in p.get("fields", []):
        v = rec.get("fields", {}).get(key)
        if v:
            parts.append(f"{lab} {v}{unit}")
    if rec.get("area"):
        parts.append(load_text(rec.get("fields")))
    calc = (rec.get("calc") or {}).get("result")
    if calc and calc.get("summary"):
        parts.append("검토: " + calc["summary"])
    return " · ".join(x for x in parts if x)


def member_summary(surveys, m, P):
    recs = sorted((s for s in surveys if s.get("member") == m.id), key=lambda s: s["no"])
    if not recs:
        return "-"
    return "\n".join(f"#{s['no']} {s['purpose']}: {summary(s, P) or '-'}" for s in recs[:6]) + \
        (f"\n… 외 {len(recs) - 6}건" if len(recs) > 6 else "")


def size_compare(rec, byid):
    m = byid.get(rec.get("member"))
    try:
        b = float(rec.get("size_b") or 0)
        h = float(rec.get("size_h") or 0)
    except ValueError:
        return ""
    if m is None or not b:
        return ""
    if m.kind == "column":
        return f"{b - m.b:+.0f}/{h - m.h:+.0f}" if h else f"{b - m.b:+.0f}"
    s = f"폭 {b - m.width:+.0f}"
    if h and m.depth:
        s += f", 춤 {h - m.depth:+.0f}"
    return s


def open_file(p):
    try:
        if os.name == "nt":
            os.startfile(p)          # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception as e:           # noqa: BLE001
        messagebox.showerror("열기", str(e))


# ============================================================================
#  popups used by the survey panel
# ============================================================================
class RebarDialog(tk.Toplevel):
    """철근 클릭 시 — I단/중앙/J단 × 상부근/하부근/스터럽 (부재 종류별 배치)."""

    def __init__(self, master, rec, kind, on_save):
        super().__init__(master)
        self.title(f"철근 — #{rec['no']} {rec.get('name', '')}")
        self.transient(master)
        self.resizable(False, False)
        self.configure(bg=TH.SURFACE)
        rows, cols = rebar_layout(kind)
        cur = rec.get("rebar", {})
        f = tk.Frame(self, bg=TH.SURFACE, padx=14, pady=12)
        f.pack()
        tk.Label(f, text="", bg=TH.SURFACE).grid(row=0, column=0)
        for j, c in enumerate(cols):
            tk.Label(f, text=c, bg=TH.NAVY, fg="white", font=(TH.FAM, 11, "bold"), width=10, pady=6).grid(
                row=0, column=j + 1, padx=4, pady=4)
        self.v = {}
        for i, r in enumerate(rows):
            tk.Label(f, text=r, bg=TH.SOFT, fg=TH.MUTED, font=(TH.FAM, 10, "bold"), width=6, pady=8).grid(
                row=i + 1, column=0, padx=4, pady=4)
            for j, c in enumerate(cols):
                var = tk.StringVar(value=cur.get(f"{r}|{c}", ""))
                e = tk.Entry(f, textvariable=var, width=11, font=(TH.FAM, 11), justify="center",
                             bg=TH.PANEL, fg=TH.INK, insertbackground=TH.INK, relief="flat",
                             highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT)
                e.grid(row=i + 1, column=j + 1, padx=4, pady=4, ipady=6)
                self.v[f"{r}|{c}"] = var
        tk.Label(f, text="예) 상·하부근 4-HD22, 스터럽 HD10@200, 띠철근 HD10@300", bg=TH.SURFACE, fg="#555",
                 font=FONT).grid(row=len(rows) + 1, column=0, columnspan=len(cols) + 1, sticky="w", pady=(6, 0))
        b = tk.Frame(f, bg=TH.SURFACE)
        b.grid(row=len(rows) + 2, column=0, columnspan=len(cols) + 1, sticky="e", pady=(8, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(b, text="확인", command=lambda: (on_save({k: v.get().strip() for k, v in self.v.items()
                                                           if v.get().strip()}), self.destroy())).pack(side="left")
        self.grab_set()


class PhotoDialog(tk.Toplevel):
    def __init__(self, master, rec, on_save):
        super().__init__(master)
        self.title(f"사진 — #{rec['no']}")
        self.transient(master)
        self.photos = list(rec.get("photos", []))
        f = ttk.Frame(self, padding=10)
        f.pack()
        self.lb = tk.Listbox(f, width=60, height=8, font=FONT)
        self.lb.grid(row=0, column=0, rowspan=4)
        self.lb.bind("<Double-1>", lambda e: self._open())
        ttk.Button(f, text="추가", command=self._add).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="열기", command=self._open).grid(row=1, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="제거", command=self._del).grid(row=2, column=1, sticky="ew", padx=4)
        ttk.Button(f, text="확인", command=lambda: (on_save(self.photos), self.destroy())).grid(
            row=3, column=1, sticky="sew", padx=4)
        self._fill()
        self.grab_set()

    def _fill(self):
        self.lb.delete(0, "end")
        for p in self.photos:
            self.lb.insert("end", os.path.basename(p))

    def _add(self):
        for p in filedialog.askopenfilenames(parent=self, title="사진 선택",
                                             filetypes=[("이미지", "*.jpg *.jpeg *.png *.bmp *.heic"), ("모든 파일", "*.*")]):
            if p not in self.photos:
                self.photos.append(p)
        self._fill()

    def _sel(self):
        s = self.lb.curselection()
        return self.photos[s[0]] if s else None

    def _open(self):
        p = self._sel()
        if p:
            open_file(p)

    def _del(self):
        p = self._sel()
        if p:
            self.photos.remove(p)
            self._fill()


class MemoDialog(tk.Toplevel):
    def __init__(self, master, rec, on_save):
        super().__init__(master)
        self.title(f"추가사항 — #{rec['no']}")
        self.transient(master)
        f = ttk.Frame(self, padding=10)
        f.pack()
        self.t = tk.Text(f, width=56, height=10, font=(TH.FAM, 10))
        self.t.pack()
        self.t.insert("1.0", rec.get("memo", ""))
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="확인", command=lambda: (on_save(self.t.get("1.0", "end").strip()), self.destroy())).pack(
            side="right")
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right", padx=4)
        self.t.focus_set()
        self.grab_set()


class PurposeDialog(tk.Toplevel):
    """용도 추가 — 이름, 입력 항목, 공통 항목 포함 여부."""

    def __init__(self, master, on_save):
        super().__init__(master)
        self.title("용도 추가")
        self.transient(master)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=12)
        f.pack()
        ttk.Label(f, text="용도 이름").grid(row=0, column=0, sticky="w")
        self.name = tk.StringVar()
        ttk.Entry(f, textvariable=self.name, width=30).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Label(f, text="입력 항목").grid(row=1, column=0, sticky="w")
        self.fields = tk.StringVar()
        ttk.Entry(f, textvariable=self.fields, width=44).grid(row=1, column=1, sticky="w", pady=2)
        ttk.Label(f, text="쉼표로 구분, 단위는 괄호 — 예) 반발도 평균, 추정강도(MPa), 타격방향", foreground="#666",
                  font=FONT).grid(row=2, column=1, sticky="w")
        self.flags = {k: tk.BooleanVar(value=False) for k in ("size", "length", "rebar", "exist")}
        cf = ttk.Frame(f)
        cf.grid(row=3, column=1, sticky="w", pady=4)
        for k, t in (("size", "치수"), ("length", "길이"), ("rebar", "철근"), ("exist", "부재유무")):
            ttk.Checkbutton(cf, text=t, variable=self.flags[k]).pack(side="left", padx=2)
        ttk.Label(f, text="공통 항목").grid(row=3, column=0, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=4, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(b, text="추가", command=self._ok).pack(side="left")
        self.on_save = on_save
        self.grab_set()

    def _ok(self):
        n = self.name.get().strip()
        if not n:
            return
        self.destroy()
        self.on_save(n, self.fields.get().split(","), **{k: v.get() for k, v in self.flags.items()})


BLUE = TH.NAVY_3
BLUE_D = TH.NAVY


# ============================================================================
def export_csv(path, surveys, byid, P, floor=""):
    from cad_analysis.survey import equip_ui as EU
    extra = []
    for name, p in P.items():
        for key, lab, unit, _ in p.get("fields", []):
            col = f"{name}:{lab}" + (f"({unit})" if unit else "")
            extra.append((name, key, col))
    rebar_cols = []
    for kind in ("girder", "column", "wall", "slab"):
        rows, cols = rebar_layout(kind)
        for r in rows:
            for c in cols:
                if f"철근 {r}|{c}" not in rebar_cols:
                    rebar_cols.append(f"철근 {r}|{c}")
    out = []
    for s in sorted(surveys, key=lambda s: s["no"]):
        m = byid.get(s.get("member"))
        x, y = anchor(s, byid)
        row = {"층/도면": floor, "번호": no_text(s), "용도": s["purpose"], "부재명": s.get("name", ""),
               "부재ID": m.id if m else "", "도면크기": m.size_text() if m else "",
               "도면길이(m)": round(m.length_cc / 1000, 2) if m and m.kind != "column" else "",
               "위치": position_text(s, byid), "X": round(x, 1), "Y": round(y, 1),
               "실측 b(mm)": s.get("size_b", ""), "실측 h(mm)": s.get("size_h", ""), "도면대비": size_compare(s, byid),
               "실측 길이(m)": s.get("length", ""), "부재유무": s.get("exist", "")}
        if any(p.get("area") for p in P.values()):
            lc = load_calc(s.get("fields")) if s.get("area") else None
            row.update({"면적(m²)": round(area_m2(s), 2) if s.get("area") else "",
                        "마감+천장 DL(kN/m²)": round(lc["dl"], 2) if lc else "",
                        "활하중 LL(kN/m²)": lc["ll"] if lc and lc["ll"] is not None else ""})
        for col in rebar_cols:
            row[col] = s.get("rebar", {}).get(col[3:], "")
        for name, key, col in extra:
            row[col] = s.get("fields", {}).get(key, "") if s["purpose"] == name else ""
        row["장비조사"] = EU.record_text(s) if (P.get(s["purpose"]) or {}).get("equip") else ""      # (v2.119) 시험별 값 · 메모 전부
        row.update({"사진수": len(s.get("photos", [])), "사진": " | ".join(s.get("photos", [])),
                    "추가사항": s.get("memo", ""), "검토자": s.get("inspector", ""), "조사일": s.get("date", "")})
        out.append(row)
    if not out:
        return 0
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    return len(out)


# ============================================================================
#  option lists for the pick dialogs
# ============================================================================
NAME_KINDS = ["보", "거더", "기둥", "벽체", "슬래브", "계단", "기초", "기타"]
PICK_DEFAULT = {
    "size_b": ["150", "200", "250", "300", "350", "400", "450", "500", "550", "600", "700", "800", "900", "1000",
               "1200"],
    "size_h": ["150", "200", "250", "300", "400", "450", "500", "550", "600", "650", "700", "750", "800", "900",
               "1000", "1200", "1500"],
    "length": ["0.5", "1", "1.5", "2", "2.5", "3", "4", "5", "6", "7", "8", "9", "10", "12"],
    "exist": list(EXIST),
    "crack_w": ["0.1", "0.2", "0.3", "0.4", "0.5", "0.7", "1.0", "2.0"],
    "crack_l": ["0.2", "0.5", "1.0", "1.5", "2.0", "3.0", "5.0"],
}
FIELD_LABEL = {"inspector": "검토자", "no": "번호", "name": "부재명", "purpose": "용도", "size_b": "치수 b(폭)", "size_h": "치수 h(춤)",
               "length": "길이", "exist": "부재유무", "date": "조사일"}
FIELD_UNIT = {"size_b": "mm", "size_h": "mm", "length": "m"}


def _fmt(v):
    return f"{v:.0f}" if abs(v - round(v)) < 1e-6 else f"{v:.2f}".rstrip("0").rstrip(".")


def drawing_values(key, m):
    if m is None:
        return []
    if key == "name":
        out = [KIND_KO[m.kind]]
        if m.name:
            out = [f"{KIND_KO[m.kind]} {m.name}", m.name] + out
        return out
    if key == "size_b":
        return [_fmt(m.b if m.kind == "column" else m.width)]
    if key == "size_h":
        if m.kind == "column":
            return [_fmt(m.h)]
        return [_fmt(m.depth)] if m.depth else []
    if key == "length" and m.kind != "column":
        return list(dict.fromkeys([_fmt(round(m.length_cc / 1000, 2)), _fmt(round(m.length_clear / 1000, 2))]))
    return []


def recent_values(surveys, key, field=False, limit=10):
    vals = []
    for r in sorted(surveys, key=lambda r: r.get("updated", ""), reverse=True):
        v = (r.get("fields", {}) if field else r).get(key)
        if v not in (None, "") and str(v) not in vals:
            vals.append(str(v))
        if len(vals) >= limit:
            break
    return vals


def pick_groups(key, m, surveys, cfg, choices=None, field=False):
    """→ [(title, [values], removable)] for PickDialog."""
    mine = list((cfg.get("picklists") or {}).get(key, []))
    groups = []
    dv = drawing_values(key, m)
    if dv:
        groups.append(("도면값", dv, False))
    if key == "no":
        used = {int(r.get("no") or 0) for r in surveys}
        nxt = next_no(surveys)
        gaps = [str(i) for i in range(1, nxt) if i not in used][:15]
        groups.append(("다음 번호", [str(nxt)], False))
        if gaps:
            groups.append(("빈 번호", gaps, False))
        return groups
    rec = recent_values(surveys, key, field)
    if rec:
        groups.append(("최근 입력", rec, False))
    base = list(choices) if choices else (FIELD_CHOICES[key] if field and key in FIELD_CHOICES else
                                          NAME_KINDS if key == "name" else PICK_DEFAULT.get(key, []))
    if base:
        groups.append(("기본 목록", [b for b in base if b], False))
    groups.append(("내 목록", mine, True))
    return groups


def add_pick(cfg, key, val):
    lst = cfg.setdefault("picklists", {}).setdefault(key, [])
    if val not in lst:
        lst.append(val)


def remove_pick(cfg, key, val):
    lst = cfg.setdefault("picklists", {}).setdefault(key, [])
    if val in lst:
        lst.remove(val)


# 사진 파일 이름: 프로젝트_도면_찍은날짜_검측번호_용도코드_순번  (예: 현장A_2F_20261030_003_sec_01.jpg)
PURPOSE_CODE = {"부재검측": "sec", "균열검토": "cra", "하중조사": "load", "기울기": "tilt", "부동침하": "settle"}


def purpose_code(purpose, P=None):
    p = (P or {}).get(purpose) or {}
    return p.get("code") or PURPOSE_CODE.get(purpose) or safe_part(purpose or "etc")


def safe_part(t):
    t = "".join("_" if c in '\\/:*?"<>|\r\n\t' else c for c in str(t or "")).strip()
    return "-".join(t.split()) or "미지정"


def photo_date(path):
    """찍은 날짜 YYYYMMDD — 사진 EXIF(DateTimeOriginal) → 없으면 파일 수정일."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            ex = im.getexif()
            v = (ex.get_ifd(0x8769) or {}).get(36867) or ex.get(306)
            if v and len(str(v)) >= 10:
                return str(v)[:10].replace(":", "").replace("-", "")
    except Exception:          # noqa: BLE001
        pass
    try:
        return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y%m%d")
    except OSError:
        return date.today().strftime("%Y%m%d")


def photo_base(project, sheet, ymd, no, code):
    return f"{safe_part(project)}_{safe_part(sheet)}_{ymd}_{int(no or 0):03d}_{code}"


def photo_folder(cfg, project, floor):
    base = cfg.get("photo_dir") or os.path.join(os.path.expanduser("~"), ".strcad", "photos")
    safe = lambda t: "".join(c if c not in '\\/:*?"<>|' else "_" for c in (t or "미지정")).strip() or "미지정"
    return os.path.join(base, safe(project), safe(floor))


def trash_photos(cfg, project, paths, keep=()):
    """(v2.76) 검측 삭제 → 그 사진 파일을 프로젝트 사진 폴더의 '_삭제사진' 으로 옮김 (사진 폴더 밖 파일 · 다른 기록이 쓰는 사진은 그대로)
    돌려줌: 옮긴 개수"""
    import shutil
    base = os.path.normcase(os.path.abspath(os.path.dirname(photo_folder(cfg, project, "x"))))
    keep = {os.path.normcase(os.path.abspath(k)) for k in keep or ()}
    trash = os.path.join(os.path.dirname(photo_folder(cfg, project, "x")), "_삭제사진")
    n = 0
    for p in paths or ():
        try:
            ap = os.path.normcase(os.path.abspath(p))
            if ap in keep or not os.path.isfile(p) or not ap.startswith(base + os.sep) or "_삭제사진" in ap:
                continue
            os.makedirs(trash, exist_ok=True)
            dst = os.path.join(trash, os.path.basename(p))
            k = 2
            while os.path.exists(dst):
                stem, ext = os.path.splitext(os.path.basename(p))
                dst = os.path.join(trash, f"{stem}~{k}{ext}")
                k += 1
            shutil.move(p, dst)
            n += 1
        except OSError:
            pass
    return n


def equip_photo_folder(folder, rec, photo):
    """(v2.76) 장비조사 사진 → 시험별 하위 폴더 (…/장비조사/SH_반발경도/) — 그 시험의 ph 목록으로 찾음"""
    eq = ((rec or {}).get("fields") or {}).get("eq") or {}
    for c, _t, _f in EQUIP_TYPES:
        e = eq.get(c) if isinstance(eq, dict) else None
        if isinstance(e, dict) and photo in (e.get("ph") or []):
            return os.path.join(folder, f"{eq_mark(c)}_{EQUIP_SHORT.get(c, c)}")
    return folder


def purpose_folder(folder, purpose):
    """사진 폴더 안에서 검측 용도별로 나눔: …/도면/균열검토/, …/하중조사/ (용도 없으면 그 폴더 그대로)"""
    if not purpose:
        return folder
    nm = "".join(c if c not in '\\/:*?"<>|' else "_" for c in str(purpose)).strip()
    return os.path.join(folder, nm) if nm else folder


# ============================================================================
#  조사 목록 columns — change with the selected 용도
# ============================================================================
def rebar_text(rec):
    rb = rec.get("rebar", {})
    if not rb:
        return ""
    order_c = ["I단", "단부", "중앙", "J단", "수직근", "수평근"]
    order_r = ["상부근", "상부근2", "하부근", "하부근2", "스터럽", "주근", "주근배치", "띠철근", "배근",
               "단변상부근", "단변하부근", "장변상부근", "장변하부근"]
    short = {"상부근": "상", "상부근2": "상2", "하부근": "하", "하부근2": "하2", "스터럽": "스", "주근배치": "배치",
             "단변상부근": "단상", "단변하부근": "단하", "장변상부근": "장상", "장변하부근": "장하"}
    cols = sorted({k.split("|")[1] for k in rb}, key=lambda c: order_c.index(c) if c in order_c else 99)
    parts = []
    for c in cols:
        ks = sorted((k for k in rb if k.endswith("|" + c) and rb[k]),
                    key=lambda k: order_r.index(k.split("|")[0]) if k.split("|")[0] in order_r else 99)
        vals = [f"{short.get(k.split('|')[0], k.split('|')[0][:1])}:{rb[k]}" for k in ks]
        if vals:
            parts.append(f"[{c}] " + " ".join(vals))
    return "  ".join(parts)


def list_columns(purpose, P):
    if purpose == "전체" or purpose not in P:
        return [("no", "번호", 50), ("purpose", "용도", 80), ("name", "부재명", 110), ("summary", "내용", 360),
                ("inspector", "검토자", 70), ("ph", "사진", 45)]
    p = P[purpose]
    if p.get("crack"):
        return [("label", "번호", 55), ("f:ctype", "종류", 90), ("csize", "크기", 110), ("name", "부재", 100),
                ("f:shape", "형태", 60), ("f:progress", "진행성", 60), ("placed", "위치", 55), ("inspector", "검토자", 70),
                ("ph", "사진", 45), ("date", "조사일", 85)]
    cols = [("no", "번호", 50), ("name", "구역명" if p.get("area") else "부재명", 110)]
    if p.get("area"):
        cols.append(("area_m2", "면적(m²)", 70))
    if p.get("size"):
        cols.append(("size", "치수", 90))
    if p.get("length"):
        cols.append(("length", "길이(m)", 60))
    if p.get("rebar"):
        cols.append(("rebar", "철근", 300))
    if p.get("exist"):
        cols.append(("exist", "부재유무", 70))
    for key, lab, unit, _ in p.get("fields", []):
        cols.append(("f:" + key, lab + (f"({unit})" if unit else ""), 80))
    if p.get("area"):
        cols += [("dl", "마감+천장 DL", 85), ("ll", "활하중 LL", 75)]
    cols += [("inspector", "검토자", 70), ("ph", "사진", 45), ("date", "조사일", 85)]
    return cols


def no_text(r):
    """목록 번호: 휴대폰에서 복사한 검측점은 번호-01, -02 … (도면에는 같은 번호)."""
    if r.get("copyOf"):
        return f"{r.get('no', '')}-{int(r.get('sub') or 1):02d}"
    return r.get("no", "")


def list_value(r, key):
    if key == "no":
        return no_text(r)
    if key == "label":
        return r.get("label") or no_text(r)
    if key == "csize":
        return crack_size(r.get("fields"))
    if key == "placed":
        return "배치" if is_placed(r) else "미배치"
    if key == "summary":
        return summary(r, P_CACHE)
    if key == "ph":
        return len(r.get("photos", [])) or ""
    if key == "size":
        return mem_size_txt(r)
    if key == "rebar":
        return rebar_text(r)
    if key == "area_m2":
        return f"{area_m2(r):.1f}" if r.get("area") else ""
    if key in ("dl", "ll"):
        if not r.get("area"):
            return ""
        v = load_calc(r.get("fields"))[key]
        return "" if v is None else f"{v:.2f}"
    if key.startswith("f:"):
        return r.get("fields", {}).get(key[2:], "")
    return r.get(key, "")


P_CACHE = dict(DEFAULT_PURPOSES)


# ---- 장비조사 시험 목록 (어플 app.js EQUIP_TYPES 와 같음, v2.97 '장비조사 목록.pdf' 순서) — 저장 열쇠, 이름, 항목 [(키, 이름, 단위)]
#   저장 열쇠는 예전 기록을 그대로 읽으려고 바꾸지 않음. 화면 · 도면 글자는 eq_mark() (예: 열쇠 CS → CT 코어, 열쇠 CT → DFT 도막두께)
#   여러 번 잰 값은 어플이 '0.2, 0.3' 처럼 이어서 보냄 (빈 칸 = -)
EQUIP_TYPES = [
    ("DS", "부재검측", [("mat", "구조", ""), ("sec", "형강", "")]),          # 부재유무 · 부재명 · 치수 = 기록 자체(exist · name · size_b/h)
    ("RC", "철근탐사 시험", [("cover", "피복 두께", "mm")]),                 # 철근 = 기록 자체(rebar)
    ("SH", "반발경도 시험", [("r", "평균 반발경도", "R"), ("ang", "타격 각도", "°"), ("fc", "추정 강도", "MPa")]),
    ("PH", "중성화 시험", [("d", "중성화 깊이", "mm"), ("cover", "피복 두께", "mm")]),
    ("UPV", "초음파 전달속도시험", [("L", "전달거리", "mm"), ("T", "전달시간", "μs"), ("V", "전달속도", "km/s"), ("fm", "추정식", ""), ("fc", "추정 강도", "MPa")]),
    ("CL", "염화물 함유량", [("loc", "시료 위치", "")]),
    ("CS", "코어 압축강도시험", [("core", "코어 직경", "mm"), ("h", "코어 높이", "mm"), ("fc", "압축강도", "MPa")]),
    ("CG", "균열폭 측정", [("w", "균열폭", "mm"), ("wmax", "최대 균열폭", "mm"), ("prev", "지난번 최대 균열폭", "mm"), ("dw", "균열폭 변화량", "mm"),
                       ("gauge", "계측기", "")]),
    ("CO", "철근 부식도 시험", [("mv", "측정값", "mV"), ("grade", "부식 등급", "")]),
    ("CD", "균열깊이 조사", [("d", "균열깊이", "mm"), ("gap", "탐촉자 간격", "mm"), ("us", "전달시간", "μs"), ("w", "균열 폭", "mm")]),
    ("MT", "용접부 자분탐상", [("pos", "위치", ""), ("len", "길이", "mm"), ("wid", "폭", "mm"), ("n", "지시 수", "개")]),
    ("PT", "용접부 침투탐상", [("pos", "위치", ""), ("len", "길이", "mm"), ("wid", "폭", "mm"), ("dia", "지름", "mm"), ("n", "지시 수", "개"),
                        ("res", "결과", "")]),
    ("UT", "용접부 초음파탐상", [("bp", "빔 진행거리", "mm"), ("pos", "지시 위치", "mm"), ("dep", "깊이", "mm"), ("len", "지시길이", "mm"),
                         ("eh", "에코 높이", "%"), ("db", "기준 대비 차이", "dB")]),
    ("VT", "용접부 육안검사", [("wl", "용접길이", "mm"), ("bw", "비드 폭", "mm"), ("rh", "덧살 높이", "mm"), ("uc", "언더컷 깊이", "mm"),
                        ("leg", "다리길이", "mm"), ("n", "관찰된 결함 수", "개")]),
    ("BT", "볼트 토크검사", [("tq", "검사 토크", "N·m"), ("avg", "평균 검사 토크", "N·m"), ("ref", "기준 토크", "N·m"), ("dt", "기준과 차이", "N·m"),
                       ("dp", "편차율", "%")]),
    ("CT", "도막두께 측정", [("t1", "1회", "㎛"), ("t2", "2회", "㎛"), ("t3", "3회", "㎛"), ("t", "측점 평균", "㎛"), ("req", "기준 두께", "㎛")]),
    ("FP", "내화피복 두께 측정", [("t", "피복 두께", "mm"), ("avg", "평균 두께", "mm"), ("min", "최소 두께", "mm"), ("req", "기준 두께", "mm")]),
    ("SC", "강재 부식 조사", [("t", "잔존 두께", "mm"), ("cl", "부식 범위 길이", "mm"), ("cw", "부식 범위 폭", "mm"), ("ar", "부식 면적", "m²"),
                       ("t0", "원두께", "mm"), ("dt", "두께 감소량", "mm"), ("dr", "감소율", "%")]),
    ("SDS", "강재 규격 조사", [("shape", "종류", ""), ("H", "높이", "mm"), ("B", "폭", "mm"), ("tw", "웨브 두께", "mm"), ("tf", "플랜지 두께", "mm"),
                        ("pt", "강판 두께", "mm"), ("od", "강관 외경", "mm"), ("pth", "강관 두께", "mm")]),
    ("ST", "강재 강도시험", [("loc", "시료 위치", "")]),
    ("TM", "판두께 측정", [("t", "측정 두께", "mm"), ("nom", "공칭 두께", "mm")]),          # 목록에서 뺀 시험 — 예전 기록 표시용
]

EQUIP_SHORT = {"DS": "부재검측", "RC": "철근탐사", "SH": "반발경도", "PH": "중성화", "UPV": "초음파속도", "CL": "염화물", "CS": "코어강도", "CG": "균열폭", "CO": "철근부식도",
               "CD": "균열깊이", "MT": "자분탐상", "PT": "침투탐상", "UT": "초음파탐상", "VT": "용접육안", "BT": "볼트토크", "CT": "도막두께",
               "FP": "내화피복", "SC": "강재부식", "SDS": "강재규격", "ST": "강재강도", "TM": "판두께"}   # 어플 EQUIP_TYPES.k 와 같게 (사진 폴더 이름)
# 도면 · 사진 이름에 쓰는 글자가 저장 열쇠와 다른 시험 (어플 eqMark)
EQUIP_MARK = {"CS": "CT", "CG": "CW", "CO": "HCP", "CD": "CRD", "CT": "DFT", "FP": "FPT", "SDS": "DS"}
# 목록에 보일 대표 값 (키, 앞글자) — 어플 EQUIP_TYPES 의 s · sum 과 같게. 없으면 있는 값 모두
EQUIP_SUM = {"UPV": [("fc", "추정 ")], "CL": [("loc", "")], "CS": [("core", "Ø"), ("h", "H")], "CG": [("wmax", "최대 "), ("dw", "변화 ")], "CO": [("mv", "")], "CD": [("d", "")], "MT": [("n", "지시 ")],
             "PT": [("n", "지시 ")], "UT": [("len", ""), ("eh", ""), ("db", "")], "VT": [("wl", "용접 "), ("n", "결함 ")],
             "BT": [("avg", "평균 "), ("dp", "편차 ")], "CT": [("t", "평균 ")], "FP": [("avg", "평균 "), ("min", "최소 ")],
             "SC": [("ar", "부식 "), ("dr", "감소 ")], "ST": [("loc", "")]}
EQUIP_OLD = {"CS": ("fc",), "CG": ("gauge",), "CO": ("grade",), "CD": ("w",), "PT": ("res",), "CT": ("req",), "FP": ("req",)}   # 예전 기록에만 있는 칸


def eq_mark(code):
    """저장 열쇠 → 도면 표시 글자 (CS → CT, CT → DFT, CD → CRD …) — (v2.111) 부재검측은 구조와 상관없이 DS"""
    return EQUIP_MARK.get(code, code)


def eq_no_txt(no):
    """'1' → '01', '39,40' 그대로"""
    return ",".join(("0" + x if len(x) == 1 and x.isdigit() else x) for x in str(no or "").replace(" ", ",").split(",") if x)


def eq_labels(rec):
    """장비조사 기록 → 도면 표시 글자 ['PH-10', 'CO-10' …] (등록한 시험만)"""
    eq = ((rec or {}).get("fields") or {}).get("eq") or {}
    if not isinstance(eq, dict):
        return []
    return [f"{eq_mark(c)}-{eq_no_txt(eq[c].get('no'))}" for c, _t, _f in EQUIP_TYPES if isinstance(eq.get(c), dict) and eq[c].get("no")]


# (v2.79) 부재 치수 글자: 슬래브 · 바닥 · 내력벽 · 벽체 = 두께만 (THK200), 조적벽 = 0.5B THK90, 나머지 = B×H
THK_KINDS = ("슬래브", "바닥", "내력벽", "벽체")


def mem_size_txt(rec):
    rec = rec or {}
    k = rec.get("mkind")
    if k is None:
        k = str(rec.get("name") or "").split(" ")[0]
    b, h = rec.get("size_b"), rec.get("size_h")
    if k == "조적벽":
        return " ".join(x for x in (((rec.get("fields") or {}).get("mw") or ""), f"THK{b}" if b else "") if x)
    if k in THK_KINDS:
        return f"THK{b}" if b else ""
    return f"{b or '?'}×{h or '?'}" if (b or h) else ""


def eq_summary(rec):
    """장비조사 기록 → 'SH-01 42R/35MPa · PH-10 12mm' (목록 · 보고서용)"""
    eq = ((rec or {}).get("fields") or {}).get("eq") or {}
    out = []
    for c, _t, fs in EQUIP_TYPES:
        e = eq.get(c) if isinstance(eq, dict) else None
        if not isinstance(e, dict) or not e.get("no"):
            continue
        v = e.get("v") or {}
        pre = dict(EQUIP_SUM.get(c, []))              # (v2.97) 대표 값만 (하나도 없으면 있는 값 모두)
        if any(v.get(k) not in (None, "") for k in pre):
            fs = [x for x in fs if x[0] in pre or x[0] in EQUIP_OLD.get(c, ())]
        vs = [f"{pre.get(k, '')}{v[k]}{u if u and not (len(u) == 1 and u.isupper()) else ''}" for k, _lab, u in fs if v.get(k) not in (None, "")]
        if c == "SDS":                                # 강재 규격 = '형강 400×200×8×13' · '강판 12mm' · '강관 216.3×6'
            ks = {"강판": ("pt",), "강관": ("od", "pth")}.get(v.get("shape"), ("H", "B", "tw", "tf"))
            vs = [f"{v.get('shape') or '형강'} " + "×".join(str(v.get(k) or "?") for k in ks) + ("mm" if len(ks) == 1 else "")] if any(v.get(k) for k in ks) else []
        if c == "DS":                                 # (v2.78) 부재검측 = 구조 · 부재명 · 치수/형강 · 부재유무
            sz = mem_size_txt(rec)
            vs = [x for x in (v.get("mat"), rec.get("name"), sz if v.get("mat") != "철골" else "", v.get("sec") if v.get("mat") in ("철골", "SRC") else "",
                              rec.get("exist") if rec.get("exist") and rec.get("exist") != "존재" else "") if x]
        elif c == "RC":
            vs = ([f"피복 {v['cover']}mm"] if v.get("cover") else []) + (["철근 입력"] if rebar_filled(rec) else [])
        out.append(f"{eq_mark(c)}-{eq_no_txt(e['no'])}" + (" " + ("/" if c not in ("DS", "RC") else " ").join(vs) if vs else ""))
    return " · ".join(out)


# ---- (v2.77) 검측점 번호 동그라미 크기 · 자동 정리 (DXF 와 같은 실제 크기 기준)
def dev_color(sk):
    """(v2.116) 평면도의 전개도 표시 색 = 초록. 예전에 빨강으로 저장된 것도 초록 (어플 sketch.js DEV_COL 과 같음)"""
    c = (sk.get("color") or "").lower()
    return "#16a34a" if c in ("", "#dc2626") else c


def unit_h(res):
    """DXF 글자 · 번호 동그라미 기준 높이 (도면 크기 / 180, 최소 120mm)"""
    x0, y0, x1, y1 = res.extents
    return max(120.0, max(x1 - x0, y1 - y0, 1000) / 180)


def text_w(t, h):
    """글자 폭 대략 — CAD 맑은 고딕 기준 (보내주신 도면 실측: 숫자 0.81h → 한글 ≈ 1.45h, 대문자 0.9h, 빈칸 0.45h)"""
    def cw(ch):
        if ord(ch) > 0x2E80:
            return 1.45
        if ch == " ":
            return 0.45
        if ch.isupper():
            return 0.9
        return 0.81 if ch.isdigit() else 0.72
    return sum(cw(ch) * h for ch in str(t or ""))


def bubble_half(rec, P, R):
    """번호 표시의 반폭 · 반높이 — 동그라미(R) 또는 장비조사 상자"""
    if (P.get(rec.get("purpose")) or {}).get("equip"):
        lab = eq_labels(rec)
        if lab:
            th = R * 0.62
            return max(R, max(text_w(t, th) for t in lab) / 2 + R * 0.35), len(lab) * th * 0.75 + R * 0.3
    return R, R


def leader_free(rec):
    """지시선 없는 번호 — 정리 · 밀어내기 대상 아님: '지시선없음'(어플 v2.122, mark none) · 하중조사 '위 번호'(mark top)"""
    return rec.get("mark") == "none" or (area_rect(rec) is not None and rec.get("mark") == "top")


def arrange_bubbles(res, P, recs=None, only_conflicts=True, log=None):
    """검측점 번호(동그라미)끼리 · 다른 점과 겹치지 않게 자리 잡기 → rec['bx'], rec['by'] 고침. 돌려줌: 옮긴 개수
    only_conflicts: 이미 잘 놓인 것(겹침 없음 · 지시선 보임)은 그대로 두고 문제 있는 것만 옮김"""
    import math
    byid = res.by_id()
    R = unit_h(res) * 1.1
    items = []
    for rec in (recs if recs is not None else res.surveys):
        if not is_placed(rec):
            continue
        a = anchor(rec, byid)
        b = bubble(rec, byid)
        hw, hh = bubble_half(rec, P, R)
        items.append({"rec": rec, "a": a, "b": b, "hw": hw, "hh": hh, "fix": leader_free(rec)})
    if not items:
        return 0
    gap = R * 0.25                                     # 동그라미 사이 여유

    def box_hit(p, it, q, jt):                          # 두 번호 표시(상자 근사)가 겹치나
        return abs(p[0] - q[0]) < it["hw"] + jt["hw"] + gap and abs(p[1] - q[1]) < it["hh"] + jt["hh"] + gap

    def seg_box(a, b, c, hw, hh):                       # 선분 a-b 가 c 중심 상자를 지나나 (끝점 근처 제외)
        n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (R * 0.5)))
        for k in range(1, n):
            t = k / n
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            if abs(x - c[0]) < hw and abs(y - c[1]) < hh:
                return True
        return False

    def cross(p1, p2, p3, p4):                          # 두 지시선이 엇갈리나
        def o(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (o(p1, p2, p3) * o(p1, p2, p4) < 0) and (o(p3, p4, p1) * o(p3, p4, p2) < 0)

    dot = R * 0.45                                      # 점(앵커) 둘레 비움

    def problems(it, b, placed, strict=True):
        cost = 0.0
        lim = 14 * R
        for jt in placed:
            q = jt["b"]
            if abs(q[0] - b[0]) > lim or abs(q[1] - b[1]) > lim:
                continue
            if box_hit(b, it, q, jt):
                cost += 1000
            if not jt["fix"] and cross(it["a"], b, jt["a"], q):
                cost += 30
            if seg_box(it["a"], b, q, jt["hw"], jt["hh"]):
                cost += 200
        for jt in items:                                # 다른 점(앵커) 위에 번호가 올라가거나 지시선이 지나가면
            if jt is it:
                continue
            c = jt["a"]
            if abs(c[0] - b[0]) > lim or abs(c[1] - b[1]) > lim:
                continue
            if abs(c[0] - b[0]) < it["hw"] + dot and abs(c[1] - b[1]) < it["hh"] + dot:
                cost += 400
            if math.hypot(c[0] - it["a"][0], c[1] - it["a"][1]) > dot and seg_box(it["a"], b, c, dot * 0.6, dot * 0.6):
                cost += 40
        return cost

    def need_len(it):
        return math.hypot(it["hw"], it["hh"]) * 0.75 + R * 0.9      # 지시선이 보일 만큼 떨어짐

    moved = 0
    placed = [it for it in items if it["fix"]]
    todo = [it for it in items if not it["fix"]]
    if only_conflicts:                                  # 먼저 지금 자리 그대로 괜찮은 것은 고정
        ok, bad = [], []
        for it in todo:
            d = math.hypot(it["b"][0] - it["a"][0], it["b"][1] - it["a"][1])
            others = [jt for jt in items if jt is not it and (jt["fix"] or jt in todo)]
            c = problems(it, it["b"], others)
            (ok if d >= need_len(it) and c < 30 else bad).append(it)
        placed += ok
        todo = bad
    # 붐비는 곳부터
    def crowd(it):
        return sum(1 for jt in items if abs(jt["a"][0] - it["a"][0]) < 6 * R and abs(jt["a"][1] - it["a"][1]) < 6 * R)
    todo.sort(key=crowd, reverse=True)
    for it in todo:
        a, b0 = it["a"], it["b"]
        d0 = math.hypot(b0[0] - a[0], b0[1] - a[1])
        ang0 = math.atan2(b0[1] - a[1], b0[0] - a[0]) if d0 > R * 0.3 else math.radians(45)
        base = need_len(it)
        best, bc = None, None
        for dist in (base, base * 1.35, base * 1.75, base * 2.3, base * 3.0, base * 4.0, base * 5.5):
            for k in range(24):
                da = (k + 1) // 2 * (1 if k % 2 else -1) * math.radians(15)
                an = ang0 + da
                p = (a[0] + math.cos(an) * dist, a[1] + math.sin(an) * dist)
                c = problems(it, p, placed) + dist / R * 2.0 + abs(da) * 1.5
                if bc is None or c < bc:
                    best, bc = p, c
            if bc is not None and bc < 150:              # 겹침 없는 자리면 더 멀리 안 감
                break
        it["b"] = best
        placed.append(it)
        rec = it["rec"]
        rec["bx"], rec["by"] = round(best[0] - a[0], 1), round(best[1] - a[1], 1)
        moved += 1
    if log:
        log(f"검측점 정리: {moved}개 옮김 (전체 {len(items)}개, 동그라미 반지름 {R:,.0f}mm)")
    return moved
