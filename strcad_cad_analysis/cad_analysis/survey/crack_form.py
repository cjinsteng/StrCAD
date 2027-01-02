"""PC 검측 입력창 — 어플과 같은 균열·손상 입력 (손상종류 · 부재 버튼 · 종류별 크기 · 개소 ＋/－ · 형태 · 진행성 · 흔적)
전차보고서 손상 다시 조사(ORB1 …)는 (OLD)내용 · B/D(mm) · 개소 · 전차비교 · 전차사진/현재사진.
추가사항(어플에서 타이핑 · 스케치 · 촬영본 스케치한 것) 보기 — notes_view.
"""
from __future__ import annotations

import base64
import io
import tkinter as tk
from tkinter import simpledialog

from cad_analysis import theme as TH
from cad_analysis.common import settings as S
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey import survey as SV

CRACK_TYPES = [("균열", "CR", ["crack_w", "crack_l"]), ("누수", "LK", ["leak_w", "leak_l"]), ("백화", "EF", ["ar_b", "ar_l"]),
               ("철근노출", "RB", ["rb_b", "rb_d"]), ("박리/박락", "SP", ["dmg_b", "dmg_d"]), ("열화", "DT", ["ar_b", "ar_l"]),
               ("이질재이격", "SG", ["gap_w", "gap_l"])]
LEGACY = {"기타": [], "보 미장균열": ["crack_w", "crack_l"], "기둥 미장균열": ["crack_w", "crack_l"], "벽 미장균열": ["crack_w", "crack_l"],
          "파손": ["dmg_b", "dmg_d"]}
FIELDS_OF = {k: f for k, _c, f in CRACK_TYPES}
FIELDS_OF.update(LEGACY)
MEMBERS = ["기둥", "큰보", "작은보", "슬래브", "바닥", "내력벽", "조적벽", "직접입력"]
LABEL = {"crack_w": ("균열폭", "mm"), "crack_l": ("균열길이", "m"), "leak_w": ("누수 폭", "m"), "leak_l": ("누수 길이", "m"),
         "ar_b": ("범위 가로", "m"), "ar_l": ("범위 세로", "m"), "rb_b": ("B(노출폭)", "m"), "rb_d": ("D(노출길이)", "m"), "dmg_b": ("B", "mm"),
         "dmg_d": ("D", "mm"), "gap_w": ("이격 폭", "mm"), "gap_l": ("이격 길이", "m"), "cx_b": ("B", "mm"), "cx_d": ("D", "mm"),
         "cm_b": ("B", "m"), "cm_d": ("D", "m")}
CHIPS = {"crack_w": [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 2.0], "crack_l": [0.2, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0],
         "leak_w": [0.1, 0.2, 0.3, 0.5, 1.0], "leak_l": [0.3, 0.5, 1.0, 2.0, 3.0], "dmg_b": [50, 100, 150, 200, 300, 500],
         "dmg_d": [20, 30, 50, 100, 150], "ar_b": [0.3, 0.5, 1.0, 2.0, 3.0], "ar_l": [0.3, 0.5, 1.0, 2.0, 3.0],
         "gap_w": [1, 2, 3, 5, 10], "gap_l": [0.5, 1.0, 2.0, 3.0, 5.0], "rb_b": [0.05, 0.1, 0.2, 0.3, 0.5, 1.0], "rb_d": [0.1, 0.2, 0.3, 0.5, 1.0, 2.0],
         "cx_b": [100, 200, 300, 400, 500, 1000, 1500, 2000], "cx_d": [100, 200, 300, 400, 500, 1000, 1500, 2000],
         "cm_b": [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1, 2], "cm_d": [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1, 2]}
PREV_CHIPS_CW = {"cx_b": [0.1, 0.2, 0.3, 0.5, 1.0, 2.0], "cx_d": [300, 500, 1000, 1500, 2000, 3000]}
SHAPES = ["수직", "수평", "경사", "망상", "기타"]
PROGRESS = ["없음", "있음", "관찰필요"]
TRACE_TYPES = ("균열", "누수")
CMP0 = ["변화없음", "범위확대", "보수완료"]
ON, OFF = (TH.SEL_BG, TH.SEL_INK), (TH.PANEL, TH.INK)    # 고른 칸 = 연파랑 · 편집 중 = 흰 칸
OFF_V = (TH.SOFT, TH.MUTED)                                # 보기 모드
SV_BG = TH.PANEL                                           # 입력창 바탕 (ui/app.py SV_BG 와 같게)


def _fmt(v):
    try:
        f = float(v)
        return str(int(f)) if f.is_integer() else str(f)
    except (TypeError, ValueError):
        return str(v)


def _btn(parent, text, on, cmd, editing, w=None):
    bg, fg = ON if on else (OFF if editing else OFF_V)
    b = tk.Label(parent, text=text, bg=bg, fg=fg, font=(TH.FAM, 10, "bold" if on else "normal"), padx=4, pady=6,
                 cursor="hand2", wraplength=86, width=w or 0, highlightthickness=1,
                 highlightbackground=TH.SEL_LINE if on else TH.LINE)
    b.bind("<Button-1>", lambda e: cmd())
    return b


def _sec(f, r, text):
    tk.Label(f, text=text, bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), anchor="w").grid(
        row=r, column=0, columnspan=4, sticky="w", pady=(8, 1))
    return r + 1


def _grid(f, r, items, cur, cmd, editing, cols=4):
    g = tk.Frame(f, bg=SV_BG)
    g.grid(row=r, column=0, columnspan=4, sticky="ew")
    for c in range(cols):
        g.columnconfigure(c, weight=1, uniform="cg")
    for i, t in enumerate(items):
        on = t == cur if not isinstance(cur, (set, list, tuple)) else t in cur
        _btn(g, t, on, lambda t=t: cmd(t), editing).grid(row=i // cols, column=i % cols, sticky="nsew", padx=1, pady=1)
    return r + 1


def _num_row(f, r, lab, val, chips, editing, setv, hi=None, app=None, uid=None):
    """숫자 칸 + 버튼 — setv(값, 다시 그리기). 칠 때마다 바로 들어감(다시 그리지 않고), 버튼은 한 번에
    hi = (값, 바꾸기): 균열폭 '~ 최대'(선택). 아래 버튼은 파란 테두리 칸에 들어가고, 최대 칸은 같은 값을 다시 누르면 비움 (어플 v2.122)"""
    from cad_analysis.survey.sheet_dlg import entry
    txt = lambda v: _fmt(v) if v not in (None, "") else ""      # noqa: E731
    row = tk.Frame(f, bg=SV_BG)
    row.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(4, 0))
    tk.Label(row, text=lab, bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 10, "bold"), width=11, anchor="w").pack(side="left")
    e = entry(row, txt(val), lambda t: setv(t, False), width=8)
    e.pack(side="left", padx=4)
    e.bind("<Return>", lambda ev: setv(e.var.get().strip(), True))
    he = None
    if hi is not None:
        tk.Label(row, text="~", bg=SV_BG, fg=TH.INK, font=(TH.FAM, 11, "bold")).pack(side="left")
        he = entry(row, txt(hi[0]), lambda t: hi[1](t, False), width=8)
        he.pack(side="left", padx=4)
        he.bind("<Return>", lambda ev: hi[1](he.var.get().strip(), True))
        tk.Label(row, text="최대", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
    cr = tk.Frame(f, bg=SV_BG)
    cr.grid(row=r + 1, column=0, columnspan=4, sticky="w")
    is_hi = lambda: bool(he is not None and uid and getattr(app, "_cw_max", None) == uid)      # noqa: E731

    def press(c):
        cur = (he if is_hi() else e).var.get().strip()
        if is_hi():
            hi[1]("" if _fmt(cur) == _fmt(c) else _fmt(c), True)
        else:
            setv(_fmt(c), True)
    bs = []
    for c in chips:
        b = tk.Label(cr, text=_fmt(c), highlightthickness=1, padx=6, pady=2, cursor="hand2")
        b.pack(side="left", padx=1, pady=1)
        b.bind("<Button-1>", lambda ev, c=c: press(c))
        bs.append((c, b))

    def paint(*_a):
        if not e.winfo_exists():
            return
        cur = (he if is_hi() else e).var.get().strip()
        for c, b in bs:
            on = cur != "" and _fmt(c) == _fmt(cur)
            b.configure(bg=TH.SEL_BG if on else TH.PANEL, fg=TH.SEL_INK if on else TH.INK, highlightbackground=TH.SEL_LINE if on else TH.LINE,
                        font=(TH.FAM, 9, "bold" if on else "normal"))
        if he is not None:                                # 버튼이 들어갈 칸 = 파란 테두리
            e.configure(highlightbackground=TH.LINE2 if is_hi() else TH.ACCENT)
            he.configure(highlightbackground=TH.ACCENT if is_hi() else TH.LINE2)
    e.var.trace_add("write", paint)
    if he is not None:
        he.var.trace_add("write", paint)
        e.bind("<FocusIn>", lambda ev: (setattr(app, "_cw_max", None), paint()))
        he.bind("<FocusIn>", lambda ev: (setattr(app, "_cw_max", uid), paint()))
    paint()
    return r + 2


def type_names(cfg):
    """손상종류 전부 (기본 7 + 직접 추가한 것 + 예전 것)"""
    return [k for k, _c, _f in CRACK_TYPES] + [t["k"] for t in PR.custom_types(cfg)] + list(LEGACY)


def size_keys(fl):
    """종류마다 크기 칸 (직접 추가한 종류: v2.105 부터 B · D = m, 예전에 mm 로 적은 기록은 mm 그대로)"""
    if fl.get("prev_key"):
        return ["cx_b", "cx_d"]
    ct = fl.get("ctype") or ""
    if ct in FIELDS_OF:
        return FIELDS_OF[ct]
    has = lambda *k: any(fl.get(x) not in (None, "") for x in k)      # noqa: E731
    if has("cx_b", "cx_d") and not has("cm_b", "cm_d"):
        return ["cx_b", "cx_d"]
    return ["cm_b", "cm_d"] if ct or has("cm_b", "cm_d") else []


def mem_grid(app, f, r, cm, setf, editing):
    """부재 8칸 — '직접입력' 은 이름을 적음 (적은 이름이 그 칸에 보임)"""
    from cad_analysis.survey.sheet_dlg import ask_text
    cm = cm or ""
    own = cm and cm not in MEMBERS

    def pick_mem(t):
        if t == "직접입력" or (own and t == cm):
            ask_text(app, "부재 — 직접입력", lambda v: setf("cmem", v), value=cm if own else "", hint="부재 명칭 (예: 캔틸레버보, 옹벽)")
            return
        setf("cmem", "" if cm == t else t)
    return _grid(f, _sec(f, r, "부재"), MEMBERS[:-1] + [cm] if own else MEMBERS, cm, pick_mem, editing)


def size_rows(app, f, r, fl, setf, editing, uid=None):
    """종류마다 다른 크기 칸"""
    prev = fl.get("prev_key")
    cw = prev and fl.get("prev_skind") == "cw"
    for k in size_keys(fl):
        lab, unit = LABEL.get(k, (k, ""))
        if prev:
            lab = ("B (mm) 폭" if k == "cx_b" else "D (mm) 길이") if cw else f"{lab} (mm)"
        else:
            lab = f"{lab} ({unit})" if unit else lab
        r = _num_row(f, r, lab, fl.get(k), (PREV_CHIPS_CW if cw else CHIPS).get(k, CHIPS.get(k, [])), editing, lambda v, rf, k=k: setf(k, v, rf),
                     hi=(fl.get("crack_w2"), lambda v, rf: setf("crack_w2", v, rf)) if k == "crack_w" else None, app=app, uid=uid)
    if not prev and fl.get("ctype") not in FIELDS_OF and size_keys(fl) == ["cx_b", "cx_d"]:      # 예전에 mm 로 적은 직접 추가 종류
        box = tk.Frame(f, bg="#ecfdf5", padx=8, pady=6)
        box.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 2))
        tk.Label(box, text="예전에 mm 로 적은 값입니다. m 로 바꾸려면 맞는 쪽을 누르고 저장하세요.", bg="#ecfdf5", fg="#0f766e", font=TH.FONT, wraplength=330,
                 justify="left").pack(anchor="w")

        def m(d):
            out = {}
            for a, b in (("cx_b", "cm_b"), ("cx_d", "cm_d")):
                try:
                    out[b] = _fmt(round(float(fl.get(a)) / d, 4))
                except (TypeError, ValueError):
                    out[b] = ""
            return out
        for t, d in (("숫자 그대로", 1), ("1000 으로 나누기", 1000)):
            v = m(d)
            tk.Button(box, text=f"{t} → {v['cm_b'] or '?'} × {v['cm_d'] or '?'} m", font=TH.FONT, relief="flat", bg="white", cursor="hand2",
                      command=lambda v=v: [setf(k, x, False) for k, x in {**v, "cx_b": "", "cx_d": ""}.items()] and setf("cx_b", "")).pack(side="left", padx=2, pady=(4, 0))
        r += 1
    return r


def ea_row(f, r, cur, on):
    """개소 － 숫자 ＋ (빈칸 = 1) — on(글자, 다시 그리기)"""
    from cad_analysis.survey.sheet_dlg import entry
    row = tk.Frame(f, bg=SV_BG)
    row.grid(row=r, column=0, columnspan=4, sticky="w", pady=(6, 0))
    tk.Label(row, text="개소 (EA)", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 10, "bold"), width=11, anchor="w").pack(side="left")

    def num(t):
        d = "".join(c for c in str(t or "") if c.isdigit())
        return max(1, int(d)) if d else 1
    typed = lambda t: on("" if num(t) == 1 else str(num(t)), False)      # noqa: E731
    e = entry(row, cur if str(cur or "1") != "1" else "", typed, width=5)

    def step(d):
        n = max(1, num(e.var.get()) + d)
        on("" if n == 1 else str(n), True)
    tk.Button(row, text="－", width=3, command=lambda: step(-1)).pack(side="left")
    e.pack(side="left", padx=2, ipady=2)
    tk.Button(row, text="＋", width=3, command=lambda: step(1)).pack(side="left")
    tk.Label(row, text="  빈칸 = 1", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
    return r + 1


def shape_row(f, r, cur, setf, editing):
    return _grid(f, _sec(f, r, "형태 (여러 개)"), SHAPES, set(PR.list_of(cur)), lambda t: setf("shape", PR.toggle_in(cur, t)), editing, cols=5)


def trace_row(f, r, cur, setf, editing):
    return _grid(f, _sec(f, r, "흔적"), ["있음", "없음"], cur, lambda t: setf("trace", "" if cur == t else t), editing, cols=2)


def kind_row(app, f, r, cur, setf, editing):
    """종류 칩 (미장 · 개구부 주변 …) — 여러 개, ＋ 추가, 오른쪽 클릭 = 순서 바꾸기 · 목록에서 삭제"""
    from cad_analysis.survey.sheet_dlg import ask_text
    sel, lst = PR.list_of(cur), PR.crack_kinds(app.cfg)

    def keep(a):
        app.cfg["crack_kinds"] = list(dict.fromkeys(x for x in a if x))
        S.save(app.cfg)

    def add(v):
        v = v.replace(",", " ").strip()
        if v:
            keep(lst + [v])
            setf("ckind", cur if v in sel else ",".join(sel + [v]))

    def menu(e, t):
        mn = tk.Menu(f, tearoff=0)
        i = lst.index(t) if t in lst else -1

        def move(d):
            a = list(lst)
            a.insert(i + d, a.pop(i))
            keep(a)
            app_redraw()
        mn.add_command(label="◀ 앞으로", state="normal" if i > 0 else "disabled", command=lambda: move(-1))
        mn.add_command(label="뒤로 ▶", state="normal" if 0 <= i < len(lst) - 1 else "disabled", command=lambda: move(1))
        mn.add_command(label="목록에서 삭제", state="normal" if i >= 0 else "disabled",
                       command=lambda: (keep([x for x in lst if x != t]), setf("ckind", ",".join(x for x in sel if x != t))))
        mn.tk_popup(e.x_root, e.y_root)

    def app_redraw():
        setf("ckind", cur)
    r = _sec(f, r, "종류 (여러 개 · 오른쪽 클릭 = 순서 · 삭제)")
    g = tk.Frame(f, bg=SV_BG)
    g.grid(row=r, column=0, columnspan=4, sticky="ew")
    for c in range(4):
        g.columnconfigure(c, weight=1, uniform="kg")
    names = lst + [x for x in sel if x not in lst]
    for i, t in enumerate(names + ["＋ 추가"]):
        cmd = (lambda: ask_text(app, "종류 추가", add, hint="종류 이름 (예: 조인트부, 단부)")) if i == len(names) else \
            (lambda t=t: setf("ckind", PR.toggle_in(cur, t)))
        b = _btn(g, t, t in sel and i < len(names), cmd, editing)
        b.grid(row=i // 4, column=i % 4, sticky="nsew", padx=1, pady=1)
        if i < len(names):
            b.bind("<Button-3>", lambda e, t=t: menu(e, t))
    return r + 1


def type_grid(app, f, r, cur, on_type, editing):
    """손상종류 7칸 + '다음 ›' (직접 추가한 종류)"""
    names = [k for k, _c, _f in CRACK_TYPES]
    own = cur and cur not in names
    last = cur if own else "다음 ›"

    def go(t):
        if t == last:
            from cad_analysis.survey.crack_add import pick_custom
            pick_custom(app, on_type)
        else:
            on_type(t)
    return _grid(f, _sec(f, r, "손상종류"), names + [last], cur, go, editing)


def build(app, f, rec, editing, r):
    """균열검토 입력 (어플과 같은 순서) → 다음 줄 번호"""
    fl = rec.get("fields") or {}
    prev = fl.get("prev_key")
    if not prev and SV.rebar_old(fl) is not None:      # (v2.114) 예전 철근노출(노출길이 mm) → D(m)
        fl["rb_d"] = SV.rebar_old(fl)
        fl.pop("rebar_l")

    def setf(k, v, refill=True):
        app._sv_set_field(k, v)
        if refill:
            app._sv_fill_form()
    uid = rec.get("uid")
    if prev:                                      # 전차보고서 손상 다시 조사
        try:
            it = next((x for x in (app._pinfo().get("prev_report") or {}).get("items", []) if x.get("key") == prev), None)
        except Exception:       # noqa: BLE001
            it = None
        tk.Label(f, text=f"(OLD){(it or {}).get('content') or fl.get('prev_txt') or ''}", bg=SV_BG, fg=TH.INK,
                 font=(TH.FAM, 11, "bold"), anchor="w", wraplength=340, justify="left").grid(row=r, column=0, columnspan=4, sticky="w", pady=(6, 0))
        r += 1
        if it:
            tk.Label(f, text=f"전차 {it.get('story')} {it.get('no')}번 · {it.get('member', '')} · {it.get('size') or '규모 없음'}"
                             + (f" · {it['ea']}개소" if it.get("ea") else "") + (f" · {it['cmp']}" if it.get("cmp") else ""),
                     bg=TH.SOFT, fg=TH.MUTED, font=(TH.FAM, 9), anchor="w", wraplength=340, justify="left").grid(
                row=r, column=0, columnspan=4, sticky="ew")
            r += 1
        r = mem_grid(app, f, r, fl.get("cmem"), setf, editing)
        r = size_rows(app, f, r, fl, setf, editing, uid)
        r = ea_row(f, r, fl.get("ea"), lambda v, rf: setf("ea", v, rf))
        opts = list(CMP0)
        if fl.get("prev_cmp") and fl["prev_cmp"] not in opts:
            opts.append(fl["prev_cmp"])

        def pick_cmp(t):
            if t == "+추가":
                v = simpledialog.askstring("전차비교", "추가할 내용 (예: 일부 보수)", parent=app.root)
                if v:
                    setf("prev_cmp", v.strip())
                return
            setf("prev_cmp", "" if fl.get("prev_cmp") == t else t)
        r = _grid(f, _sec(f, r, "전차비교"), opts + ["+추가"], fl.get("prev_cmp"), pick_cmp, editing)
        return prev_photos(app, f, r, it, rec)
    ct = fl.get("ctype") or ""
    if app._sv_type_open != uid and ct:              # 종류는 놓을 때 정함 → 머리에만 (바꿀 때만 8칸)
        hd = tk.Frame(f, bg=TH.SEL_BG, padx=8, pady=6)
        hd.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 2))
        tk.Label(hd, text=rec.get("label") or "?", bg=TH.ACCENT, fg="white", font=(TH.FAM, 12, "bold"), padx=9, pady=3).pack(side="left")
        tk.Label(hd, text=ct, bg=TH.SEL_BG, fg=TH.INK, font=(TH.FAM, 12, "bold")).pack(side="left", padx=8)
        tk.Button(hd, text="종류 바꾸기", font=TH.FONT, relief="flat", bg="white", fg=TH.SEL_INK, cursor="hand2",
                  command=lambda: (setattr(app, "_sv_type_open", uid), app._sv_fill_form())).pack(side="right")
        r += 1
    else:
        def on_type(t):
            app._sv_type_open = None
            app._sv_set_field("ctype", t)
            if not app._sv_edit.get("label"):
                app._sv_new_label(app._sv_edit)
            app._sv_fill_form()
            app.redraw()
        r = type_grid(app, f, r, ct, on_type, editing)
    r = mem_grid(app, f, r, fl.get("cmem"), setf, editing)
    r = size_rows(app, f, r, fl, setf, editing, uid)
    if size_keys(fl)[:1] == ["crack_w"] or fl.get("progress"):
        r = _grid(f, _sec(f, r, "진행성"), PROGRESS, fl.get("progress"), lambda t: setf("progress", "" if fl.get("progress") == t else t), editing, cols=3)
    r = ea_row(f, r, fl.get("ea"), lambda v, rf: setf("ea", v, rf))
    if size_keys(fl)[:1] == ["crack_w"]:
        r = shape_row(f, r, fl.get("shape"), setf, editing)
    r = kind_row(app, f, r, fl.get("ckind"), setf, editing)
    r = same_box(app, f, r, rec)
    if ct in TRACE_TYPES:
        r = trace_row(f, r, fl.get("trace"), setf, editing)
    return r


def same_box(app, f, r, rec):
    """같은 번호의 위치들 — 위치마다 개소 ＋/－ · [보기], 아래에 위치 추가 · 다시 지정"""
    if rec.get("label") and SV.is_placed(rec):
        here = sorted((x for x in app.res.surveys if PR.same_crack(x, rec) and SV.is_placed(x)), key=lambda x: x.get("id") or 0)
        now = lambda x: rec if x["id"] == rec["id"] else x      # noqa: E731
        more = sum(1 for x in app._sv_group_recs(False) if PR.same_crack(x, rec) and SV.is_placed(x))
        box = tk.Frame(f, bg=TH.SOFT, padx=8, pady=6, highlightthickness=1, highlightbackground=TH.LINE)
        box.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(10, 2))
        box.columnconfigure(1, weight=1)
        tk.Label(box, text=f"{rec['label']}번 — 같은 번호 {len(here) + more}곳 · 이 도면 합계 {sum(PR.ea_of(now(x)) for x in here)}개소", bg=TH.SOFT,
                 fg=TH.INK, font=(TH.FAM, 10, "bold")).grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 3))
        for i, x in enumerate(here, 1):
            me = x["id"] == rec["id"]
            tk.Label(box, text=f"{rec['label']}-{i}", bg=TH.SOFT, fg=TH.SEL_INK if me else TH.INK, font=(TH.FAM, 10, "bold")).grid(row=i, column=0, sticky="w")
            tk.Label(box, text="이 위치" if me else x.get("name") or (x.get("fields") or {}).get("cmem") or "", bg=TH.SOFT, fg=TH.MUTED, font=TH.FONT).grid(
                row=i, column=1, sticky="w", padx=6)
            tk.Button(box, text="－", width=2, command=lambda x=x: app._sv_ea_step(x["id"], -1)).grid(row=i, column=2)
            tk.Label(box, text=str(PR.ea_of(now(x))), bg="white", width=3, font=(TH.FAM, 10, "bold")).grid(row=i, column=3, padx=2)
            tk.Button(box, text="＋", width=2, command=lambda x=x: app._sv_ea_step(x["id"], 1)).grid(row=i, column=4)
            if not me:
                tk.Button(box, text="보기", font=TH.FONT, relief="flat", bg="white", cursor="hand2",
                          command=lambda x=x: app._sv_select(x["id"], center=True)).grid(row=i, column=5, padx=(6, 0))
        tk.Label(box, text="크기 · 형태는 같은 번호 모두 공통, 개소와 사진은 위치마다", bg=TH.SOFT, fg=TH.MUTED, font=(TH.FAM, 8)).grid(
            row=len(here) + 1, column=0, columnspan=6, sticky="w", pady=(3, 0))
        r += 1
    row = tk.Frame(f, bg=SV_BG)
    row.grid(row=r, column=0, columnspan=4, sticky="ew", pady=3)
    row.columnconfigure((0, 1), weight=1, uniform="pl")
    acts = [("📍＋ 같은 번호 위치 추가", "add"), ("↻ 이 위치 다시 지정", "place")] if SV.is_placed(rec) else [("📍 도면에 배치", "place")]
    for i, (t, k) in enumerate(acts):
        tk.Button(row, text=t, font=(TH.FAM, 10), relief="flat", bg=TH.CHIP, fg=TH.INK, highlightthickness=1, highlightbackground=TH.LINE2, cursor="hand2",
                  pady=6, command=lambda k=k: app._pt_start(k)).grid(row=0, column=i, columnspan=3 - len(acts), sticky="ew", padx=1)
    return r + 1


_IMGS = {}


def _thumb(path_or_bytes, size):
    from PIL import Image, ImageTk
    im = Image.open(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes)
    im.draft("RGB", size)                                   # 큰 JPG 는 작게 읽어서 빠르게
    im = im.convert("RGB")
    im.thumbnail(size)
    return ImageTk.PhotoImage(im)


def _big(app, src, title):
    try:
        from PIL import Image, ImageTk
        im = Image.open(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src).convert("RGB")
    except Exception:       # noqa: BLE001
        return
    w = tk.Toplevel(app.root)
    w.title(title)
    sw, sh = app.root.winfo_screenwidth() * 0.8, app.root.winfo_screenheight() * 0.8
    k = min(1.0, sw / im.width, sh / im.height)
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
    ph = ImageTk.PhotoImage(im, master=w)
    lb = tk.Label(w, image=ph, bg="black")
    lb.image = ph
    lb.pack()
    lb.bind("<Button-1>", lambda e: w.destroy())
    w.bind("<Escape>", lambda e: w.destroy())


def prev_photos(app, f, r, it, rec):
    """전차사진 (사진첩) | 현재사진 — 누르면 크게"""
    import os
    row = tk.Frame(f, bg=TH.SOFT)
    row.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(8, 0))
    tk.Label(row, text="전차\n사진", bg=TH.SEL_BG, fg=TH.SEL_INK, font=(TH.FAM, 9, "bold"), padx=6).pack(side="left", fill="y")
    old = None
    try:
        phs = (app._pinfo().get("prev_report") or {}).get("photos", [])
        old = next((p for u in (it or {}).get("ph", []) for p in phs if p.get("uid") == u and os.path.exists(p.get("file", ""))), None)
    except Exception:       # noqa: BLE001
        old = None
    if old:
        try:
            im = _thumb(old["file"], (120, 90))
            _IMGS[("old", id(f))] = im
            lb = tk.Label(row, image=im, bg=TH.SOFT, cursor="hand2")
            lb.pack(side="left", padx=4, pady=4)
            lb.bind("<Button-1>", lambda e: _big(app, old["file"], f"전차사진 — {old.get('content', '')}"))
        except Exception:       # noqa: BLE001
            old = None
    if not old:
        tk.Label(row, text="사진없음", bg=TH.PRESS, fg=TH.FAINT, width=12, height=4).pack(side="left", padx=4, pady=4)
    tk.Label(row, text="현재\n사진", bg=TH.SEL_BG, fg=TH.SEL_INK, font=(TH.FAM, 9, "bold"), padx=6).pack(side="left", fill="y", padx=(6, 0))
    cur = next((p for p in rec.get("photos", []) if os.path.exists(str(p))), None)
    if cur:
        try:
            im2 = _thumb(cur, (120, 90))
            _IMGS[("cur", id(f))] = im2
            lb2 = tk.Label(row, image=im2, bg=TH.SOFT, cursor="hand2")
            lb2.pack(side="left", padx=4, pady=4)
            lb2.bind("<Button-1>", lambda e: _big(app, cur, os.path.basename(cur)))
        except Exception:       # noqa: BLE001
            cur = None
    if not cur:
        tk.Label(row, text="아직 없음", bg=TH.PRESS, fg=TH.FAINT, width=12, height=4).pack(side="left", padx=4, pady=4)
    return r + 1


def notes_view(app, f, rec, r):
    """추가사항 — 어플에서 타이핑한 글 · 스케치(그림) 보기 (그림은 누르면 크게)"""
    notes = rec.get("notes") if isinstance(rec.get("notes"), list) else ([{"t": "text", "text": rec["memo"]}] if rec.get("memo") else [])
    if not notes:
        return r
    texts = [n for n in notes if n.get("t") not in ("sketch", "photo") and n.get("text")]
    sks = [n for n in notes if n.get("t") == "sketch" and n.get("img")]
    pss = [n for n in notes if n.get("t") == "photo"]
    for n in texts:
        tk.Label(f, text="✍ " + n["text"], bg=TH.INPUT, fg=TH.INK, font=(TH.FAM, 10), wraplength=340, justify="left",
                 anchor="w", padx=6, pady=3).grid(row=r, column=0, columnspan=4, sticky="ew", pady=1)
        r += 1
    if sks:
        row = tk.Frame(f, bg=SV_BG)
        row.grid(row=r, column=0, columnspan=4, sticky="w", pady=(2, 0))
        for k, n in enumerate(sks):
            try:
                data = base64.b64decode(n["img"].split(",", 1)[1])
                im = _thumb(data, (100, 75))
            except Exception:       # noqa: BLE001
                continue
            _IMGS[("sk", id(f), k)] = im
            lb = tk.Label(row, image=im, bg="white", relief="solid", bd=1, cursor="hand2")
            lb.pack(side="left", padx=2)
            lb.bind("<Button-1>", lambda e, d=data: _big(app, d, "추가사항 스케치"))
        r += 1
    if pss:                                                  # 촬영본 스케치 — 스케치 사진 (누르면 크게 · 원본/스케치 전환)
        row = tk.Frame(f, bg=SV_BG)
        row.grid(row=r, column=0, columnspan=4, sticky="w", pady=(2, 0))
        for k, n in enumerate(pss):
            sk, ph = photo_of(rec, n, "sk"), photo_of(rec, n, "ph")
            src = sk or ph
            cell = tk.Frame(row, bg=SV_BG)
            cell.pack(side="left", padx=2)
            try:
                im = _thumb(src, (100, 75)) if src else None
            except Exception:       # noqa: BLE001
                im = None
            if im is not None:
                _IMGS[("ps", id(f), k)] = im
                lb = tk.Label(cell, image=im, bg="white", relief="solid", bd=1, cursor="hand2")
            else:
                lb = tk.Label(cell, text="사진 없음", bg=TH.PRESS, fg=TH.FAINT, width=12, height=4)
            lb.pack()
            tk.Label(cell, text="📷 촬영본 스케치", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack()
            if src:
                lb.bind("<Button-1>", lambda e, a=sk, b=ph: big_pair(app, a, b))
        r += 1
    return r


def photo_of(rec, n, key):
    """촬영본 스케치 note → 이 기록 사진 중 원본(ph) / 스케치(sk) 파일 경로 (어플 uid 가 PC 에서 바뀌므로 이름으로)"""
    import os
    paths = [p for p in rec.get("photos", []) if isinstance(p, str)]
    u = n.get(key)
    if u in paths and os.path.exists(u):
        return u
    stem = os.path.splitext(os.path.basename(n.get("pn" if key == "ph" else "sn") or ""))[0]
    if not stem:
        return None
    for p in paths:
        if os.path.splitext(os.path.basename(p))[0].endswith(stem) and os.path.exists(p):
            return p
    return None


def big_pair(app, sk, ph):
    """촬영본 스케치 크게 — [✎ 스케치] [📷 원본] 전환 (원본 사진 불러오기를 했으면 원본 화질)"""
    try:
        from PIL import Image, ImageTk
    except Exception:       # noqa: BLE001
        return
    w = tk.Toplevel(app.root)
    w.title("촬영본 스케치")
    bar = tk.Frame(w)
    bar.pack(fill="x")
    lb = tk.Label(w, bg="black")
    lb.pack()
    sw, sh = app.root.winfo_screenwidth() * 0.8, app.root.winfo_screenheight() * 0.75
    btns = {}

    def show(which):
        p = sk if which == "sk" else ph
        if not p:
            return
        try:
            im = Image.open(p).convert("RGB")
        except Exception:       # noqa: BLE001
            return
        k = min(1.0, sw / im.width, sh / im.height)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))))
        lb.image = ImageTk.PhotoImage(im, master=w)
        lb.configure(image=lb.image)
        for key, b in btns.items():
            b.configure(relief="sunken" if key == which else "raised", bg=TH.NAVY if key == which else TH.CHIP,
                        fg="white" if key == which else TH.INK)
        w.title("촬영본 스케치 — " + ("스케치" if which == "sk" else "원본") + "  ·  " + __import__("os").path.basename(p))

    for key, txt, p in (("sk", "✎ 스케치", sk), ("ph", "📷 원본", ph)):
        b = tk.Button(bar, text=txt, font=(TH.FAM, 10), padx=10, state="normal" if p else "disabled", command=lambda k=key: show(k))
        b.pack(side="left", padx=2, pady=2)
        btns[key] = b
    tk.Button(bar, text="닫기", font=(TH.FAM, 10), command=w.destroy).pack(side="right", padx=2)
    w.bind("<Escape>", lambda e: w.destroy())
    show("sk" if sk else "ph")
