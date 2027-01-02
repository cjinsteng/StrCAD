"""장비조사 입력 — 어플 app.js 의 시험 표(equipTable) · 번호 등록(eqNoPick) · 값 입력(eqInput) · 부재 칸(eqMemberPanel) 과 같은 방식

SPEC  : 시험마다 적는 칸 · 측점 줄 · 자동 계산 (어플 EQUIP_TYPES 와 같음 — 이름 · 단위는 survey.py EQUIP_TYPES)
build : 오른쪽 입력창에 시험 표 + 부재 칸 + 시험별 사진
저장 모양: rec.fields.eq[시험] = {"no": "1" 또는 "39,40", "v": {칸: 글자, "memo"}, "ph": [사진]} — 측점 값은 "0.2, 0.3" (빈 칸 = -)
보기 전용 목록 창은 equip_ui.py
"""
from __future__ import annotations

import os
import re
import tkinter as tk
from decimal import ROUND_HALF_UP, Decimal

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.survey import crack_form as CF
from cad_analysis.survey import report_out as RO
from cad_analysis.survey import survey as SV
from cad_analysis.survey import survey_ui as SU
from cad_analysis.survey.sheet_dlg import Sheet, entry, pick

BG = TH.PANEL
GROUPS = [("공통 (RC · 강구조)", ["DS"]), ("RC (콘크리트)", ["RC", "SH", "PH", "UPV", "CL", "CS", "CG", "CO", "CD"]),
          ("강구조", ["MT", "PT", "UT", "VT", "BT", "CT", "FP", "SC", "SDS", "ST", "TM"])]
LEGACY, PANEL = ("SDS", "TM"), ("DS", "RC")
NAMES = {c: (t, {k: (lab, u) for k, lab, u in fs}) for c, t, fs in SV.EQUIP_TYPES}


# ---------------------------------------------------------------------------- 계산 (화면 없음)
def num(x):
    try:
        v = float(str("" if x is None else x).strip())
        return v if v == v and abs(v) != float("inf") else None
    except ValueError:
        return None


def rnd(x, d=3):
    """어플(toFixed)과 같은 반올림"""
    return None if x is None else float(Decimal(x).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def txt(x):
    return "-" if x is None else str(int(x)) if float(x).is_integer() else str(x)


def _max(a):
    return max(a) if a else None


def _min(a):
    return min(a) if a else None


def _avg(a):
    return rnd(sum(a) / len(a), 1) if a else None


def _diff(a, b):
    return None if a is None or b is None else rnd(a - b)


def _pct(a, b):
    return None if a is None or not b else rnd((a - b) / b * 100, 1)


def _at(a):
    return a[0] if a else None


def _vel(r):
    a, b = num(r.get("L")), num(r.get("T"))
    return a / b if a and b and a > 0 and b > 0 else None


def _upv(_n, rows, v):
    """시설물 안전점검 · 정밀안전진단 세부지침 초음파속도법 (V = 평균 전달속도 km/s → MPa)"""
    a = [x for x in map(_vel, rows) if x is not None]
    if not a:
        return None
    m = sum(a) / len(a)
    f = (102 * m - 117 if v.get("fm") == "일본재료학회" else 215 * m - 620) * 0.098
    return rnd(f, 1) if f > 0 else None


def _area(n, _rows, _v):
    a, b = _at(n("cl")), _at(n("cw"))
    return rnd(a * b / 1e6, 4) if a and b else None


def _loss(n, _rows, _v):
    p = _pct(_min(n("t")), _at(n("t0")))
    return None if p is None else rnd(-p, 1)


_count = lambda _n, rows, _v: len(rows) or None      # noqa: E731
_shape = lambda s: (lambda v: v.get("shape") == s)      # noqa: E731
# rows = (줄 이름, [칸]), cols 옵션: text 글자 · neg 음수 / f = [(칸, {own 고르기+직접, chips, text, neg, when, calc · each(줄마다) 자동 계산, auto 비우면 자동, old, def})]
SPEC = {
    "SH": {"f": [("r", {}), ("ang", {"chips": ["0", "+90", "-90", "+45", "-45"]}), ("fc", {})]},
    "PH": {"f": [("d", {}), ("cover", {})]},
    "UPV": {"rows": ("측점", [("L", {}), ("T", {})]), "note": "일본건축학회 (215V − 620) × 0.098 · 일본재료학회 (102V − 117) × 0.098   (V = 평균 전달속도 km/s, 결과 MPa)",
            "f": [("V", {"each": lambda r: rnd(_vel(r), 2)}), ("fm", {"chips": ["일본건축학회", "일본재료학회"], "def": "일본건축학회"}), ("fc", {"calc": _upv})]},
    "CL": {"f": [("loc", {"text": 1})]},
    "CS": {"f": [("core", {"chips": ["75", "100", "150"], "own": 1}), ("h", {}), ("fc", {"old": 1})]},
    "CG": {"rows": ("측점", [("w", {})]), "f": [("wmax", {"calc": lambda n, r, v: _max(n("w"))}), ("prev", {"lab": "지난번 최대 균열폭 (반복 측정 시)"}),
                                            ("dw", {"calc": lambda n, r, v: _diff(_max(n("w")), _at(n("prev")))}), ("gauge", {"old": 1, "text": 1})]},
    "CO": {"rows": ("측점", [("mv", {"neg": 1})]), "f": [("grade", {"old": 1, "text": 1})]},
    "CD": {"rows": ("측점", [("d", {}), ("gap", {}), ("us", {})]), "rnote": "탐촉자 간격 · 전달시간은 초음파법일 때만 적습니다", "f": [("w", {"old": 1})]},
    "MT": {"rows": ("지시", [("pos", {"text": 1}), ("len", {}), ("wid", {})]), "f": [("n", {"auto": _count})]},
    "PT": {"rows": ("지시", [("pos", {"text": 1}), ("len", {}), ("wid", {}), ("dia", {})]), "rnote": "길이 · 폭 또는 지름 중 맞는 쪽만 적습니다",
           "f": [("n", {"auto": _count}), ("res", {"old": 1, "text": 1})]},
    "UT": {"rows": ("지시", [("bp", {}), ("pos", {}), ("dep", {}), ("len", {}), ("eh", {}), ("db", {"neg": 1})]),
           "rnote": "에코 높이(화면 높이 대비 %) 또는 기준 대비 차이(dB) 중 하나만 적어도 됩니다", "f": []},
    "VT": {"f": [("wl", {}), ("bw", {}), ("rh", {}), ("uc", {}), ("leg", {"lab": "다리길이 (필릿용접 시)"}), ("n", {})]},
    "BT": {"rows": ("볼트", [("tq", {})]), "f": [("avg", {"calc": lambda n, r, v: _avg(n("tq"))}), ("ref", {"lab": "기준 토크 (있는 경우)"}),
                                             ("dt", {"calc": lambda n, r, v: _diff(_avg(n("tq")), _at(n("ref")))}), ("dp", {"calc": lambda n, r, v: _pct(_avg(n("tq")), _at(n("ref")))})]},
    "CT": {"rows": ("측점", [("t1", {}), ("t2", {}), ("t3", {})]), "rnote": "측점마다 3개소를 재면 평균값이 자동으로 나옵니다",
           "f": [("t", {"each": lambda r: _avg([x for x in (num(r.get(k)) for k in ("t1", "t2", "t3")) if x is not None])}), ("req", {"old": 1})]},
    "FP": {"rows": ("측점", [("t", {})]), "f": [("avg", {"calc": lambda n, r, v: _avg(n("t"))}), ("min", {"calc": lambda n, r, v: _min(n("t"))}), ("req", {"old": 1})]},
    "SC": {"rows": ("측점", [("t", {})]), "f": [("cl", {}), ("cw", {}), ("ar", {"auto": _area}), ("t0", {"lab": "원두께 (확인 시)"}),
                                            ("dt", {"lab": "두께 감소량 (최소 잔존 두께 기준)", "calc": lambda n, r, v: _diff(_at(n("t0")), _min(n("t")))}), ("dr", {"calc": _loss})]},
    "SDS": {"f": [("shape", {"chips": ["형강", "강판", "강관"], "def": "형강"}), *((k, {"when": _shape("형강")}) for k in ("H", "B", "tw", "tf")), ("pt", {"when": _shape("강판")}),
                  ("od", {"when": _shape("강관")}), ("pth", {"when": _shape("강관")})]},
    "ST": {"f": [("loc", {"text": 1})]},
    "TM": {"f": [("t", {}), ("nom", {})]},
}


def rows_of(code, v):
    """{'w': '0.2, 0.3'} → [{'w': '0.2'}, {'w': '0.3'}]"""
    cols = [k for k, _o in SPEC[code]["rows"][1]]
    L = [[("" if x == "-" else x) for x in re.split(r"\s*,\s*", str(v[k]))] if v.get(k) not in (None, "") else [] for k in cols]
    return [{k: (L[j][i] if i < len(L[j]) else "") for j, k in enumerate(cols)} for i in range(max(map(len, L), default=0))]


def rows_to(code, rows, v):
    """줄 → v 의 글자 (빈 줄은 뺌) → 남은 줄"""
    cols = [k for k, _o in SPEC[code]["rows"][1]]
    R = [r for r in rows if any(r.get(k) for k in cols)]
    for k in cols:
        if any(r.get(k) for r in R):
            v[k] = ", ".join(r.get(k) or "-" for r in R)
        else:
            v.pop(k, None)
    return R


def compute(code, v, rows, typed=()):
    """자동 계산 칸 채우기 — typed = '비우면 자동' 칸 중 손으로 적은 것"""
    sp = SPEC[code]
    cols = {k for k, _o in sp["rows"][1]} if sp.get("rows") else set()
    n = lambda k: [x for x in map(num, [r.get(k) for r in rows] if k in cols else [v.get(k)]) if x is not None]      # noqa: E731
    for k, o in sp["f"]:
        if "each" in o:
            a = [o["each"](r) for r in rows]
            r = ", ".join(map(txt, a)) if any(x is not None for x in a) else None
        elif "calc" in o:
            r = o["calc"](n, rows, v)
        elif "auto" in o and k not in typed:
            r = o["auto"](n, rows, v)
        else:
            continue
        if r is None:
            v.pop(k, None)
        else:
            v[k] = r if isinstance(r, str) else txt(r)
    return v


def typed_keys(code, v):
    """'비우면 자동' 칸에 자동값과 다른 값이 있으면 손으로 적은 것"""
    a = compute(code, dict(v), rows_of(code, v) if SPEC[code].get("rows") else [])
    return {k for k, o in SPEC[code]["f"] if "auto" in o and v.get(k) and v[k] != a.get(k)}


def finish(code, vals, rows, typed):
    """[확인] → 저장할 값"""
    v = dict(vals)
    compute(code, v, rows_to(code, rows, v) if SPEC[code].get("rows") else [], typed)
    for k, o in SPEC[code]["f"]:
        if "when" in o and not o["when"](v):
            v.pop(k, None)
    v = {k: str(x) for k, x in v.items() if x not in (None, "") and str(x).strip()}
    df = [k for k, o in SPEC[code]["f"] if "def" in o]
    return {} if all(k in df for k in v) else v           # 종류만 있고 값이 없으면 빈 것으로


# ---- 번호 (도면마다 1번부터, 전개도는 평면도 번호를 이어서)
def nos_of(rec, code):
    eq = ((rec or {}).get("fields") or {}).get("eq") or {}
    out = set()
    for c in ("DS", "SDS") if code in ("DS", "SDS") else (code,):          # 부재검측은 예전 '강재규격'도 같은 번호 묶음
        for x in re.split(r"[,\s]+", str((eq.get(c) or {}).get("no") or "")):
            m = re.match(r"\d+", x)
            if m and int(m.group(0)):
                out.add(int(m.group(0)))
    return out


def used_nos(app, code):
    e = app._sv_rec()
    return set().union(*(nos_of(e if e is not None and r.get("uid") == e.get("uid") else r, code) for r in app._sv_group_recs()), nos_of(e, code))


def next_no(app, code):
    return max(used_nos(app, code), default=0) + 1


def missing_nos(app, code):
    u = used_nos(app, code)
    return [n for n in range(1, max(u, default=0)) if n not in u]


def val_texts(code, v, rec):
    """[입력] 칸에 보일 대표 값"""
    if code == "DS":
        mat = v.get("mat")
        return [x for x in (mat, rec.get("name"), SV.mem_size_txt(rec) if mat != "철골" else "", v.get("sec") if mat and mat != "RC" else "",
                            rec.get("exist") if rec.get("exist") != "존재" else "") if x]
    if code == "RC":
        return [x for x in (f"피복 {v['cover']}mm" if v.get("cover") else "", "철근 입력" if any((rec.get("rebar") or {}).values()) else "") if x]
    t = SV.eq_summary({"fields": {"eq": {code: {"no": "1", "v": v}}}})
    return [t.split(" ", 1)[1]] if " " in t else []


# ---------------------------------------------------------------------------- 화면
def _eq(app, code):
    """편집을 시작하고 그 시험 칸 {no, v, ph}"""
    if not app._sv_begin_edit(fill=False):
        return None
    fl = app._sv_edit.setdefault("fields", {})
    if not isinstance(fl.get("eq"), dict):
        fl["eq"] = {}
    return fl["eq"].setdefault(code, {})


def _reg(app, code, x):
    """번호가 없으면 다음 번호로 등록"""
    if not x.get("no"):
        x["no"] = str(next_no(app, code))


def build(app, f, rec, r):
    eq = (rec.get("fields") or {}).get("eq")
    eq = eq if isinstance(eq, dict) else {}
    if getattr(app, "_eq_panel", ("", ""))[0] != rec.get("uid"):
        app._eq_panel = (rec.get("uid"), "")
    hd = tk.Frame(f, bg=BG)
    hd.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(8, 2))
    tk.Label(hd, text="장비조사 — 시험마다 번호 · 값 · 사진", bg=BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold")).pack(side="left")
    tk.Button(hd, text="건물 전체 보기", command=app.equip_view, relief="flat", bg=TH.CHIP, font=(TH.FAM, 8), cursor="hand2").pack(side="right")
    g = tk.Frame(f, bg=BG)
    g.grid(row=r + 1, column=0, columnspan=4, sticky="ew")
    g.columnconfigure(3, weight=1)
    photos, n = by_test(rec), 0
    for name, codes in GROUPS:
        codes = [c for c in codes if c not in LEGACY or c in eq]
        tk.Label(g, text=name, bg=TH.SOFT, fg=TH.MUTED, font=(TH.FAM, 8, "bold"), anchor="w", padx=4).grid(row=n, column=0, columnspan=5, sticky="ew", pady=(4, 1))
        n += 1
        for c in codes:
            _line(app, g, n, rec, c, eq.get(c) or {}, photos.get(c, []))
            n += 1
    r += 2
    code = app._eq_panel[1]
    if code in PANEL:
        r = _panel(app, f, rec, code, (eq.get(code) or {}).get("v") or {}, r)
    for c in [c for _n, cs in GROUPS for c in cs if photos.get(c)] + ([""] if photos.get("") else []):
        r = _strip(app, f, rec, c, eq.get(c) or {}, photos[c], r)
    lost = sum(max(0, len(set(e.get("ph") or [])) - len(photos.get(c, []))) for c, e in eq.items())
    if lost:
        tk.Label(f, text=f"어플 사진 중 {lost}장이 PC 에 없습니다", bg=BG, fg="#b91c1c", font=TH.FONT).grid(row=r, column=0, columnspan=4, sticky="w", pady=4)
        r += 1
    if not photos:
        tk.Label(f, text="사진은 시험마다 [사진] 을 누르거나 그 칸에 끌어다 놓으세요.", bg=BG, fg=TH.MUTED, font=TH.FONT).grid(row=r, column=0, columnspan=4, sticky="w", pady=4)
        r += 1
    return r


def _line(app, g, n, rec, c, e, phs):
    """시험 | 코드 | 번호(등록) | 입력 | 사진"""
    on, vs = bool(e.get("no")), val_texts(c, e.get("v") or {}, rec)
    fnt = (TH.FAM, 9, "bold" if on else "normal")
    tk.Label(g, text=SV.EQUIP_SHORT.get(c, c), bg=BG, fg=TH.INK, font=fnt, anchor="w").grid(row=n, column=0, sticky="w")
    tk.Label(g, text=SV.eq_mark(c), bg=BG, fg="#dc2626" if on else TH.MUTED, font=(TH.FAM, 9, "bold"), width=5).grid(row=n, column=1)

    def b(col, text, cmd, hi, **k):
        w = tk.Button(g, text=text, command=cmd, relief="flat", bd=0, bg=TH.SEL_BG if hi else TH.CHIP, fg=TH.SEL_INK if hi else TH.INK, font=(TH.FAM, 9, "bold" if hi else "normal"),
                      highlightthickness=1, highlightbackground=TH.SEL_LINE if hi else TH.LINE, cursor="hand2", pady=3, **k)
        w.grid(row=n, column=col, sticky="nsew", padx=1, pady=1)
        return w
    b(2, SV.eq_no_txt(e["no"]) if on else "등록", lambda: pick_no(app, c, e.get("no")), on, width=6)
    b(3, " / ".join(vs) or ("메모 있음" if (e.get("v") or {}).get("memo") else "입력"), lambda: open_input(app, c, rec), bool(vs), wraplength=88)
    w = b(4, f"사진 {len(phs)}" if phs else "사진", lambda: add_dialog(app, c), bool(phs), width=6)
    SU.add_drop(w, lambda fs: add_photos(app, c, fs))


def by_test(rec):
    """→ {시험: [사진]} — 시험을 모르는 사진은 ''"""
    of, out = RO.photo_tests(rec), {}
    for p in rec.get("photos") or []:
        out.setdefault(of.get(p, ""), []).append(p)
    return out


def _strip(app, f, rec, c, e, phs, r):
    from cad_analysis.survey.crack_add import thumbs
    box = tk.Frame(f, bg=TH.SOFT, padx=6, pady=5)
    box.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 0))
    t = f"{SV.eq_mark(c)}-{SV.eq_no_txt(e.get('no')) or '?'}   {SV.EQUIP_SHORT.get(c, c)} · {len(phs)}장" if c else f"기타   시험 없는 사진 {len(phs)}장"
    tk.Label(box, text=t, bg=TH.SOFT, fg=TH.INK, font=(TH.FAM, 9, "bold")).pack(anchor="w")
    thumbs(app, box, phs, app._sv_photo_del, cols=3, size=(100, 74)).pack(anchor="w")
    if c:
        SU.add_drop(box, lambda fs: add_photos(app, c, fs))
    return r + 1


def add_dialog(app, c):
    from cad_analysis.survey.crack_add import pick_photos
    fs = pick_photos(app)
    if fs:
        add_photos(app, c, fs)


def add_photos(app, c, files):
    """그 시험의 사진 — 번호가 없으면 같이 등록. 자리 장비조사/SH_반발경도/, 이름 도면_장비조사_SH-01 (어플과 같게)"""
    x = _eq(app, c)
    if x is None:
        return []
    _reg(app, c, x)
    e = app._sv_edit
    folder = os.path.join(SV.purpose_folder(SV.photo_folder(app.cfg, app.project, app.db_name or "미저장"), e.get("purpose")), f"{SV.eq_mark(c)}_{SV.EQUIP_SHORT.get(c, c)}")
    stem = f"{SV.safe_part(app.db_name or '도면')}_장비조사_{SV.eq_mark(c)}-{SV.safe_part(SV.eq_no_txt(x['no']))}"
    new = [p for p in SU.copy_photos(files, folder, namer=lambda _f: stem) if p not in (e.get("photos") or [])]
    e["photos"] = list(e.get("photos") or []) + new
    x["ph"] = list(x.get("ph") or []) + new
    app._sv_fill_form()
    app.status.config(text=f"{SV.eq_mark(c)} 사진 {len(new)}장 — 저장을 누르세요" if new else "추가할 사진(이미지 파일)이 없습니다")
    return new


def pick_no(app, c, cur):
    """번호 등록 — 빠진 번호(주황) · 다음 번호 · 직접(여러 개 = 39,40) · 등록 해제"""
    nx, mk = next_no(app, c), SV.eq_mark(c)
    st = {"v": str(cur or nx)}
    miss = [n for n in missing_nos(app, c) if str(n) != str(cur or "")]

    def draw(s):
        s.head(f"{NAMES[c][0]} ({mk}) 번호")
        if miss:
            s.note(f"빠진 번호 {len(miss)}개 — 주황 버튼을 누르면 그 번호로 채웁니다", warn=True)
        g = tk.Frame(s.body, bg=BG)
        g.pack(anchor="w")
        for i, n in enumerate([*miss[:8], nx, nx + 1]):
            pick(g, f"{mk}-{SV.eq_no_txt(n)}", lambda n=n: (st.update(v=str(n)), s.render()), on=st["v"] == str(n), warn=n in miss).grid(row=i // 5, column=i % 5, padx=2, pady=2)
        e = entry(s.body, st["v"], lambda t: st.update(v=t), width=14, font=13)
        e.pack(anchor="w", pady=8, ipady=4)
        e.bind("<Return>", lambda ev: put(st["v"]))
        s.note("같은 위치에서 여러 번 시험했으면 39,40 처럼 쉼표로")
        if cur:
            s.left("등록 해제", lambda: put(""), danger=True)
        s.right("등록", lambda: put(st["v"]), main=True)
        s.right("취소", s.cancel)
        s.after(60, lambda: e.winfo_exists() and (e.focus_set(), e.select_range(0, "end")))

    def put(v):
        sh.close()
        x = _eq(app, c)
        if x is None:
            return
        v = re.sub(r"[^0-9,A-Za-z-]", "", v)
        if v:
            x["no"] = v
        else:
            x.pop("no", None)
        app._sv_fill_form()
    sh = app._pt_sheet = Sheet(app, "번호 등록", draw, width=440)
    sh.put = put
    return sh


def open_input(app, c, rec):
    """[입력] — 부재검측 · 철근탐사 = 아래에 부재 칸이 열림, 나머지 = 값 입력 창"""
    if c in PANEL:
        if app._eq_panel[1] == c:
            app._eq_panel = (rec.get("uid"), "")
        else:
            x = _eq(app, c)
            if x is None:
                return None
            _reg(app, c, x)
            app._eq_panel = (rec.get("uid"), c)
        app._sv_fill_form()
        if app._eq_panel[1] and getattr(app, "_eq_panel_w", None) is not None:      # 열린 부재 칸이 보이게 굴림
            app.root.update_idletasks()
            h = app.sv_form.winfo_reqheight()
            app.sv_scroll.configure(scrollregion=app.sv_scroll.bbox("all"))
            app.sv_scroll.yview_moveto(app._eq_panel_w.winfo_y() / max(1, h))
        return None
    e = (((rec.get("fields") or {}).get("eq") or {}).get(c) or {})

    def done(v):
        x = _eq(app, c)
        if x is None:
            return
        x["v"] = v
        if v:
            _reg(app, c, x)
        app._sv_fill_form()
    w = app._pt_sheet = Input(app, c, e.get("v") or {}, done)
    return w


class Input:
    """값 입력 창 — 측점 줄 [＋ 추가], 자동 계산, 메모"""

    def __init__(self, app, code, cur, done):
        self.code, self.done, self.sp = code, done, SPEC[code]
        self.vals = dict(cur)
        for k, o in self.sp["f"]:
            if "def" in o and not self.vals.get(k):
                self.vals[k] = o["def"]
        if code == "CT" and self.vals.get("t") and not any(self.vals.get(k) for k in ("t1", "t2", "t3")):      # 예전 도막두께(값 1개) → 1회 칸
            self.vals["t1"] = self.vals["t"]
        self.rows = (rows_of(code, self.vals) or [{}]) if self.sp.get("rows") else []
        self.typed = typed_keys(code, self.vals)
        self.focus = None
        self.sheet = Sheet(app, NAMES[code][0], self.draw, width=520)

    def live(self):
        v = dict(self.vals)
        return compute(self.code, v, rows_to(self.code, self.rows, v) if self.sp.get("rows") else [], self.typed)

    def paint(self):
        v = self.live()
        for f in self.outs:
            f(v)

    def _num(self, parent, get, put, unit, o, width=9):
        """숫자 · 글자 칸 (쉼표는 측점 구분이라 못 씀) + 단위"""
        g = tk.Frame(parent, bg=BG)

        def typed(t):
            put(" ".join(t.replace(",", " ").split()) if o.get("text") else t.replace(",", "."))
            self.paint()
        e = entry(g, get(), typed, width=24 if o.get("text") else width, justify="left" if o.get("text") else "center")
        if o.get("neg"):
            tk.Button(g, text="±", width=2, relief="flat", bg=TH.CHIP, command=lambda: e.var.set(e.var.get()[1:] if e.var.get().startswith("-") else "-" + e.var.get().lstrip("+"))).pack(side="left")
        e.pack(side="left", ipady=2)
        if unit:
            tk.Label(g, text=unit, bg=BG, fg=TH.MUTED, font=TH.FONT).pack(side="left", padx=(3, 0))
        g.entry = e
        return g

    def draw(self, s):
        names = NAMES[self.code][1]
        self.outs, self.cells, self.fields = [], [], {}
        s.head(f"{NAMES[self.code][0]} ({SV.eq_mark(self.code)})")
        if self.sp.get("rows"):
            nm, cols = self.sp["rows"]
            s.note(f"{nm}별 {'측정값' if len(cols) > 1 else names[cols[0][0]][0]}" + (f"  ·  {self.sp['rnote']}" if self.sp.get("rnote") else ""))
            g = tk.Frame(s.body, bg=BG)
            g.pack(anchor="w")
            w = 9 if len(cols) < 4 else 6
            for j, (k, o) in enumerate(cols):
                tk.Label(g, text=names[k][0] + (f" ({names[k][1]})" if names[k][1] else ""), bg=BG, fg=TH.MUTED, font=(TH.FAM, 8)).grid(row=0, column=j + 1, padx=3)
            for i, row in enumerate(self.rows):
                tk.Label(g, text=f"{nm} {i + 1}", bg=BG, font=(TH.FAM, 9, "bold")).grid(row=i + 1, column=0, padx=(0, 6), sticky="w")
                line = []
                for j, (k, o) in enumerate(cols):
                    c = self._num(g, lambda r=row, k=k: r.get(k) or "", lambda t, r=row, k=k: r.update({k: t}), "", o, w)
                    c.grid(row=i + 1, column=j + 1, padx=3, pady=2)
                    c.entry.bind("<Return>", lambda e, i=i: self.add() if i == len(self.rows) - 1 else self.cells[i + 1][0].focus_set())
                    line.append(c.entry)
                self.cells.append(line)
                if len(self.rows) > 1:
                    tk.Button(g, text="✕", relief="flat", bg=BG, fg=TH.NG, cursor="hand2", command=lambda i=i: (self.rows.pop(i), s.render())).grid(row=i + 1, column=len(cols) + 1)
            pick(s.body, f"＋ {nm} 추가", self.add, size=10).pack(anchor="w", pady=(4, 6))
        for k, o in self.sp["f"]:
            if o.get("old") and not self.vals.get(k):
                continue
            self._field(s, k, o, *names[k])
        if self.sp.get("note"):
            s.note(self.sp["note"])
        row = tk.Frame(s.body, bg=BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text="메모", bg=BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), width=16, anchor="w").pack(side="left")
        t = tk.Text(row, height=2, width=36, font=(TH.FAM, 10), relief="flat", highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT)
        t.insert("1.0", self.vals.get("memo") or "")
        t.pack(side="left", fill="x", expand=True)
        t.bind("<KeyRelease>", lambda e: self.vals.update(memo=t.get("1.0", "end").strip()))
        self.memo = t
        s.right("확인", self.ok, main=True)
        s.right("취소", s.cancel)
        self.paint()
        first = self.cells[self.focus if self.focus is not None else 0][0] if self.cells else next(iter(self.fields.values()), None)
        if first is not None:
            s.after(60, lambda: first.winfo_exists() and first.focus_set())

    def _field(self, s, k, o, lab, unit):
        row = tk.Frame(s.body, bg=BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=o.get("lab") or lab, bg=BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), width=16, wraplength=125, justify="left", anchor="w").pack(side="left")
        if "calc" in o or "each" in o:                     # 자동 계산 = 보기만
            out = tk.Label(row, text="-", bg=TH.SOFT, fg=TH.SEL_INK, font=(TH.FAM, 11, "bold"), padx=8, pady=3)
            out.pack(side="left")
            self.outs.append(lambda v: out.configure(text=f"{v[k]} {unit}" if v.get(k) else "-"))
        elif o.get("chips"):
            own = None
            for c in o["chips"]:
                def press(c=c):
                    self.vals[k] = "" if self.vals.get(k) == c and "def" not in o else c
                    s.render()
                pick(row, c, press, on=self.vals.get(k) == c, size=10).pack(side="left", padx=2)
            if o.get("own"):
                own = self._num(row, lambda: self.vals.get(k) or "", lambda t: self.vals.update({k: t}), unit, o, 6)
                own.pack(side="left", padx=6)
                self.fields[k] = own.entry
        else:
            auto = "auto" in o

            def put(t):
                self.vals[k] = t
                if auto:
                    (self.typed.add if t else self.typed.discard)(k)
            c = self._num(row, lambda: "" if auto and k not in self.typed else self.vals.get(k) or "", put, unit, o)
            c.pack(side="left")
            self.fields[k] = c.entry
            c.entry.bind("<Return>", lambda e: self.ok())
            if auto:
                h = tk.Label(row, text="", bg=BG, fg=TH.SEL_INK, font=TH.FONT)
                h.pack(side="left", padx=6)
                self.outs.append(lambda v: h.configure(text=f"자동 {v[k]}" if k not in self.typed and v.get(k) else ""))
        if "when" in o:
            at = row.pack_info()
            self.outs.append(lambda v: row.pack(**{x: at[x] for x in ("fill", "pady")}, before=self._after(s, row)) if o["when"](v) else row.pack_forget())

    @staticmethod
    def _after(s, row):
        """숨겼다 다시 보일 때 제자리 (아래에 보이는 첫 줄 앞)"""
        kids = s.body.winfo_children()
        return next((w for w in kids[kids.index(row) + 1:] if w.winfo_manager()), row)

    def add(self):
        self.rows.append({})
        self.focus = len(self.rows) - 1
        self.sheet.render()

    def ok(self):
        self.vals["memo"] = self.memo.get("1.0", "end").strip()
        v = finish(self.code, self.vals, self.rows, self.typed)
        self.sheet.close()
        self.done(v)


# ---- 부재검측(DS) · 철근탐사(RC) — 부재 칸은 기록 자체에 (부재유무 · 부재명 · 치수 · 철근)
def _panel(app, f, rec, c, v, r):
    app._rf_r = r

    def setv(**k):
        x = _eq(app, c)
        if x is None:
            return
        vv = x.setdefault("v", {})
        for a, b in k.items():
            if b in (None, ""):
                vv.pop(a, None)
            else:
                vv[a] = b
        _reg(app, c, x)
    hd = app._rf_wide(tk.Frame(f, bg=TH.SEL_BG, padx=8, pady=5), (8, 2))
    app._eq_panel_w = hd
    no = (((rec.get("fields") or {}).get("eq") or {}).get(c) or {}).get("no")
    tk.Label(hd, text=f"{SV.eq_mark(c)}{'-' + SV.eq_no_txt(no) if no else ''}   {NAMES[c][0]}", bg=TH.SEL_BG, fg=TH.SEL_INK, font=(TH.FAM, 11, "bold")).pack(side="left")
    tk.Button(hd, text="닫기 ▲", relief="flat", bg="white", font=TH.FONT, cursor="hand2", command=lambda: (setattr(app, "_eq_panel", (rec.get("uid"), "")), app._sv_fill_form())).pack(side="right")
    if c == "DS":
        mat = v.get("mat") or "RC"
        app._rf_cells(app._rf_row("부재유무"), [app._rf_val(rec, "exist")])
        g = app._rf_row("구조")
        for i, m in enumerate(("RC", "철골", "SRC")):
            g.columnconfigure(i, weight=1, uniform="m")
            pick(g, m, lambda m=m: (setv(mat=m), app._sv_fill_form()), on=mat == m).grid(row=0, column=i, sticky="ew", padx=1)
        app._rf_name(rec)
        if mat != "철골":
            app._rf_size(rec)
        app._rf_find()
        if mat != "RC":
            cat = steel_cat(v.get("sec"), v.get("stype"))
            app._rf_cells(app._rf_row("형강"), [(f"{cat}  {v['sec']}".strip() if v.get("sec") else "형강 선택 ›",
                                              lambda: pick_steel(app, v.get("sec") or "", v.get("stype") or "", lambda s, k: (setv(sec=s, stype=k if s else ""), app._sv_fill_form())))])
    else:
        app._rf_name(rec)
        app._rf_find()
        app._rf_cells(app._rf_row("철근"), [("입력됨." if SV.rebar_filled(rec) else "선택", app._sv_rebar)])
        app._rf_r = CF._num_row(f, app._rf_r, "피복두께 (mm)", v.get("cover"), [20, 30, 40, 50, 60, 70], app._sv_edit is not None,
                                lambda t, rf: (setv(cover=t), rf and app._sv_fill_form()))
    return app._rf_r


# ---- 형강 고르기 (종류 → 치수)
STEEL = [
    ("H형강", "H-", "H-400×200×8×13", "100×100×6×8 125×125×6.5×9 150×75×5×7 150×150×7×10 175×175×7.5×11 194×150×6×9 200×100×5.5×8 200×200×8×12 248×124×5×8 250×125×6×9 "
     "244×175×7×11 250×250×9×14 298×149×5.5×8 300×150×6.5×9 294×200×8×12 300×300×10×15 346×174×6×9 350×175×7×11 340×250×9×14 350×350×12×19 396×199×7×11 400×200×8×13 "
     "390×300×10×16 400×400×13×21 428×407×20×35 446×199×8×12 450×200×9×14 440×300×11×18 496×199×9×14 500×200×10×16 488×300×11×18 596×199×10×15 600×200×11×17 "
     "588×300×12×20 700×300×13×24 800×300×14×26 900×300×16×28"),
    ("각형강관", "□-", "□-300×300×12", "100×100×6 125×125×6 150×150×6 150×150×9 200×200×9 200×200×12 250×250×9 250×250×12 300×300×9 300×300×12 350×350×12 400×400×12 400×400×16 "
     "450×450×16 500×500×19 150×100×6 200×100×6 250×150×9 300×200×9"),
    ("원형강관", "P-", "P-216.3×6.0", "101.6×4.2 114.3×4.5 139.8×4.5 165.2×5.0 190.7×5.3 216.3×6.0 267.4×6.6 318.5×6.9 355.6×7.9 406.4×9.5 457.2×9.5 508.0×12.0 609.6×12.0"),
    ("강봉", "RB-Ø", "RB-Ø22", "16 19 22 25 28 32 36"),
    ("ㄱ형강", "L-", "L-100×100×10", "50×50×6 65×65×6 75×75×6 75×75×9 90×90×7 90×90×10 100×100×7 100×100×10 120×120×8 130×130×9 150×150×12"),
    ("ㄷ형강", "C-", "C-150×75×6.5×10", "75×40×5×7 100×50×5×7.5 125×65×6×8 150×75×6.5×10 200×80×7.5×11 200×90×8×13.5 250×90×9×13 300×90×9×13 380×100×10.5×16"),
    ("립ㄷ형강", "C-", "C-100×50×20×2.3", "100×50×20×2.3 125×50×20×2.3 150×50×20×2.3 150×65×20×2.3 200×75×20×2.3"),
]


def steel_cat(sec, hint=""):
    if any(k == hint for k, *_x in STEEL):
        return hint
    sec = sec or ""
    return next((k for k, p, _e, L in STEEL if sec in [p + x for x in L.split()]), None) or next((k for k, p, _e, _L in STEEL if sec and sec.startswith(p)), "")


def pick_steel(app, cur, hint, done):
    st = {"cat": None, "v": cur}

    def go(v, k):
        if v and not any(v == p for _k, p, _e, _L in STEEL):
            s.close()
            done(v, k)

    def draw(s):
        if st["cat"] is None:
            s.head("형강 종류")
            g = tk.Frame(s.body, bg=BG)
            g.pack(fill="x")
            g.columnconfigure((0, 1), weight=1, uniform="s")
            now = steel_cat(cur, hint)
            for i, (k, p, ex, L) in enumerate([*STEEL, ("직접입력", "", "다른 형강 · 조립", "")]):
                pick(g, k, lambda k=k, p=p: (st.update(cat=k, v=cur if cur and (not p or cur.startswith(p)) else p), s.render()), sub=ex, on=now == k).grid(
                    row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
            if cur:
                s.left("지우기", lambda: (s.close(), done("", "")), danger=True)
        else:
            k, p, ex, L = next((x for x in STEEL if x[0] == st["cat"]), ("직접입력", "", "", ""))
            s.head(f"{k} — 치수")
            g = tk.Frame(s.body, bg=BG)
            g.pack(fill="x")
            for i, x in enumerate(L.split()):
                pick(g, p + x, lambda v=p + x: go(v, k), on=p + x == cur, size=9).grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
            row = tk.Frame(s.body, bg=BG)
            row.pack(fill="x", pady=(8, 0))
            tk.Label(row, text="직접입력", bg=BG, fg=TH.MUTED, font=TH.FONT).pack(side="left")
            e = entry(row, st["v"], lambda t: st.update(v=t), width=24, justify="left")
            e.pack(side="left", padx=6, ipady=3)
            e.bind("<Return>", lambda ev: go(st["v"].strip(), k))
            pick(row, "확인", lambda: go(st["v"].strip(), k), size=10).pack(side="left")
            s.left("‹ 종류", lambda: (st.update(cat=None), s.render()))
        s.right("취소", s.cancel)
    s = app._pt_sheet = Sheet(app, "형강", draw, width=620)
    s.go = go
    return s


def photo_keys(path):
    """사진 하나를 가리키는 글자들 (PC 자리 + 어플 고유값)"""
    try:
        u = db.photo_uids([path]).get(path)
    except Exception:       # noqa: BLE001
        u = None
    return {path, u} - {None}
