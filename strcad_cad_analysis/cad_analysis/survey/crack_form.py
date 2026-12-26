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


def _num_row(f, r, lab, val, chips, editing, setv, hi=None):
    row = tk.Frame(f, bg=SV_BG)
    row.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(4, 0))
    tk.Label(row, text=lab, bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 10, "bold"), width=11, anchor="w").pack(side="left")
    v = tk.StringVar(value=_fmt(val) if val not in (None, "") else "")
    e = tk.Entry(row, textvariable=v, width=8, font=(TH.FAM, 11), justify="center", relief="flat", bg=TH.PANEL,
                 fg=TH.INK, highlightthickness=1, highlightbackground=TH.LINE, highlightcolor=TH.ACCENT)
    e.pack(side="left", padx=4)
    e.bind("<Return>", lambda ev: setv(v.get().strip(), True))
    e.bind("<FocusOut>", lambda ev: setv(v.get().strip(), False) if v.get().strip() != (_fmt(val) if val not in (None, "") else "") else None)
    if hi is not None:                                    # (v2.122) 균열폭 '~ 최대' (선택) — hi = (값, 바꾸기)
        hval, hset = (_fmt(hi[0]) if hi[0] not in (None, "") else ""), hi[1]
        hv = tk.StringVar(value=hval)
        tk.Label(row, text="~", bg=SV_BG, fg=TH.INK, font=(TH.FAM, 11, "bold")).pack(side="left")
        he = tk.Entry(row, textvariable=hv, width=8, font=(TH.FAM, 11), justify="center", relief="flat", bg=TH.PANEL,
                      fg=TH.INK, highlightthickness=1, highlightbackground=TH.LINE, highlightcolor=TH.ACCENT)
        he.pack(side="left", padx=4)
        he.bind("<Return>", lambda ev: hset(hv.get().strip(), True))
        he.bind("<FocusOut>", lambda ev: hset(hv.get().strip(), False) if hv.get().strip() != hval else None)
        tk.Label(row, text="최대 (선택)", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
    cr = tk.Frame(f, bg=SV_BG)
    cr.grid(row=r + 1, column=0, columnspan=4, sticky="w")
    for c in chips:
        on = val not in (None, "") and _fmt(c) == _fmt(val)
        b = tk.Label(cr, text=_fmt(c), bg=TH.SEL_BG if on else TH.PANEL, fg=TH.SEL_INK if on else TH.INK,
                     highlightthickness=1, highlightbackground=TH.SEL_LINE if on else TH.LINE,
                     font=(TH.FAM, 9, "bold" if on else "normal"), padx=6, pady=2, cursor="hand2")
        b.pack(side="left", padx=1, pady=1)
        b.bind("<Button-1>", lambda ev, c=c: setv(_fmt(c), True))
    return r + 2


def build(app, f, rec, editing, r):
    """균열검토 입력 (어플과 같게) → 다음 줄 번호"""
    fl = rec.get("fields") or {}
    prev = fl.get("prev_key")
    if not prev and SV.rebar_old(fl) is not None:      # (v2.114) 예전 철근노출(노출길이 mm) → D(m)
        fl["rb_d"] = SV.rebar_old(fl)
        fl.pop("rebar_l")

    def setf(k, v, refill=True):
        app._sv_set_field(k, v)
        if refill:
            app._sv_fill_form()

    it = None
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
    else:
        r = _sec(f, r, "손상종류")
        types = [k for k, _c, _f in CRACK_TYPES]
        if fl.get("ctype") and fl["ctype"] not in types:
            types.append(fl["ctype"])                  # 어플에서 직접 추가한 종류 / 예전 종류
        r = _grid(f, r, types, fl.get("ctype"), lambda t: setf("ctype", t), editing)
    # 부재
    r = _sec(f, r, "부재")
    cm = fl.get("cmem") or ""
    mem = MEMBERS if cm in MEMBERS or not cm else MEMBERS[:-1] + [cm]

    def pick_mem(t):
        if t == "직접입력":
            v = simpledialog.askstring("부재", "부재 이름", initialvalue=cm, parent=app.root)
            if v:
                setf("cmem", v.strip())
            return
        setf("cmem", t)
    r = _grid(f, r, mem, cm, pick_mem, editing)
    # 크기
    ct = fl.get("ctype") or ""
    old_mm = (fl.get("cx_b") or fl.get("cx_d")) and not (fl.get("cm_b") or fl.get("cm_d"))      # 직접 추가한 종류: v2.105 부터 m, 예전 기록은 mm 그대로
    keys = ["cx_b", "cx_d"] if prev else FIELDS_OF.get(ct, ["cx_b", "cx_d"] if old_mm else ["cm_b", "cm_d"] if (ct or fl.get("cm_b") or fl.get("cm_d")) else [])
    cw = prev and fl.get("prev_skind") == "cw"
    for k in keys:
        lab, unit = LABEL.get(k, (k, ""))
        if prev:
            lab = ("B (mm) 폭" if k == "cx_b" else "D (mm) 길이") if cw else f"{lab} (mm)"
        else:
            lab = f"{lab} ({unit})" if unit else lab
        chips = (PREV_CHIPS_CW if cw else CHIPS).get(k, CHIPS.get(k, []))
        r = _num_row(f, r, lab, fl.get(k), chips, editing, lambda v, rf, k=k: setf(k, v, rf),
                     hi=(fl.get("crack_w2"), lambda v, rf: setf("crack_w2", v, rf)) if k == "crack_w" else None)
    # 개소 (EA)
    row = tk.Frame(f, bg=SV_BG)
    row.grid(row=r, column=0, columnspan=4, sticky="w", pady=(6, 0))
    tk.Label(row, text="개소 (EA)", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 10, "bold"), width=11, anchor="w").pack(side="left")
    try:
        ea = int(float(fl.get("ea") or 1))
    except (TypeError, ValueError):
        ea = 1

    def step(d):
        n = max(1, ea + d)
        setf("ea", "" if n == 1 else str(n))
    tk.Button(row, text="－", width=3, command=lambda: step(-1)).pack(side="left")
    tk.Label(row, text=str(ea), width=4, bg="white", font=(TH.FAM, 11, "bold")).pack(side="left", padx=2)
    tk.Button(row, text="＋", width=3, command=lambda: step(1)).pack(side="left")
    tk.Label(row, text="  빈칸 = 1", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
    r += 1
    if prev:                                      # 전차비교
        r = _sec(f, r, "전차비교")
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
        r = _grid(f, r, opts + ["+추가"], fl.get("prev_cmp"), pick_cmp, editing)
        r = prev_photos(app, f, r, it, rec)
    else:
        if ct == "균열" or ct.endswith("미장균열"):
            r = _sec(f, r, "균열 형태 (여러 개)")
            cur = [x for x in str(fl.get("shape") or "").split(",") if x]

            def flip(t):
                s = [x for x in SHAPES if (x in cur) != (x == t)]
                setf("shape", ",".join(s))
            r = _grid(f, r, SHAPES, set(cur), flip, editing, cols=5)
        r = _sec(f, r, "진행성")
        r = _grid(f, r, PROGRESS, fl.get("progress"), lambda t: setf("progress", "" if fl.get("progress") == t else t), editing, cols=3)
        if ct in TRACE_TYPES:
            r = _sec(f, r, "흔적")
            r = _grid(f, r, ["있음", "없음"], fl.get("trace"), lambda t: setf("trace", "" if fl.get("trace") == t else t), editing, cols=2)
        row = tk.Frame(f, bg=SV_BG)
        row.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        tk.Label(row, text="종류 (미장·개구부…)", bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold")).pack(side="left")
        kv = tk.StringVar(value=fl.get("ckind") or "")
        ke = tk.Entry(row, textvariable=kv, font=(TH.FAM, 10))
        ke.pack(side="left", fill="x", expand=True, padx=4)
        ke.bind("<Return>", lambda e: setf("ckind", kv.get().strip()))
        ke.bind("<FocusOut>", lambda e: setf("ckind", kv.get().strip(), False) if kv.get().strip() != (fl.get("ckind") or "") else None)
        r += 1
    return r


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


def photos_view(app, f, rec, r, size=(104, 78), cols=3):
    """이 기록의 사진 — 작게 여러 장 (누르면 크게). 부재검측 · 전경사진 · 하중조사 … (전차검측은 prev_photos)"""
    import os
    paths = [p for p in rec.get("photos", []) if os.path.exists(str(p))]
    if not paths:
        return r
    box = tk.Frame(f, bg=SV_BG)
    box.grid(row=r, column=0, columnspan=4, sticky="w", pady=(2, 4))
    for i, p in enumerate(paths[:12]):
        try:
            im = _thumb(p, size)
        except Exception:       # noqa: BLE001
            continue
        _IMGS[("ph", id(f), i)] = im
        lb = tk.Label(box, image=im, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE, cursor="hand2")
        lb.grid(row=i // cols, column=i % cols, padx=2, pady=2)
        lb.bind("<Button-1>", lambda e, p=p: _big(app, p, os.path.basename(p)))
    if len(paths) > 12:
        tk.Label(box, text=f"+{len(paths) - 12}장", bg=SV_BG, fg=TH.MUTED, font=TH.FONT).grid(row=4, column=0, sticky="w")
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
