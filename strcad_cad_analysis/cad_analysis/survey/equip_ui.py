"""장비조사 보기 — 어플에서 적은 시험별 번호 · 측정값 · 메모 · 철근 · 사진을 PC 에서 빠짐없이 (v2.119). BDOI Manager 만 씀

tests()   : 기록 하나 → 시험별 내용 (화면 없음, 조사표 CSV 도 씀)
detail()  : 그 내용을 그리기 — 오른쪽 입력창(survey_app._sv_equip_view)과 아래 창이 같이 씀
EquipWindow : 건물의 장비조사 전체 목록 (도면 · 시험으로 거르기, 줄을 고르면 오른쪽에 내용)
값 이름 · 단위는 survey.py EQUIP_TYPES. 읽기만 함 — 입력 · 촬영은 어플에서
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.survey import crack_form as CF
from cad_analysis.survey import report_out as RO
from cad_analysis.survey import survey as SV

RED, RED_BG, OK_BG = "#b91c1c", "#fef2f2", "#dcfce7"
# 여러 번 재는 시험: 줄 이름, 줄마다 있는 칸 (어플 EQUIP_TYPES 의 rows + 줄마다 계산하는 칸)
ROWS = {"UPV": ("측점", ("L", "T", "V")), "CG": ("측점", ("w",)), "CO": ("측점", ("mv",)), "CD": ("측점", ("d", "gap", "us")),
        "MT": ("지시", ("pos", "len", "wid")), "PT": ("지시", ("pos", "len", "wid", "dia")),
        "UT": ("지시", ("bp", "pos", "dep", "len", "eh", "db")), "BT": ("볼트", ("tq",)), "CT": ("측점", ("t1", "t2", "t3", "t")),
        "FP": ("측점", ("t",)), "SC": ("측점", ("t",))}
SHOWN = {"DS": ("mat", "sec", "stype"), "RC": ("cover",)}        # 부재 칸에서 따로 보여 주는 값
REBAR_R = ("상부근", "상부근2", "하부근", "하부근2", "스터럽", "주근", "주근배치", "띠철근", "배근", "단변상부근", "단변하부근", "장변상부근", "장변하부근")
REBAR_C = ("I단", "단부", "중앙", "J단", "수직근", "수평근")


# ---------------------------------------------------------------------------- 내용 모으기 (화면 없음)
def _split(v):
    return [("" if x.strip() == "-" else x.strip()) for x in str(v).split(",")]


def _rebar(rec):
    """→ (칸 이름, [(줄 이름, [(값, 확인함)])]) — 적은 줄 · 칸만"""
    rb = {k: v for k, v in (rec.get("rebar") or {}).items() if v and "|" in k}
    ok = rec.get("rebar_ok") or {}
    at = lambda L: (lambda x: L.index(x) if x in L else len(L))       # noqa: E731
    rows = sorted({k.split("|")[0] for k in rb}, key=at(REBAR_R))
    cols = sorted({k.split("|")[1] for k in rb}, key=at(REBAR_C))
    return cols, [(r, [(str(rb.get(f"{r}|{c}") or ""), bool(ok.get(f"{r}|{c}"))) for c in cols]) for r in rows]


def tests(rec):
    """장비조사 기록 → 시험별 내용 [{code, lab 'SH-01', name, vals [(이름, 값)], head · rows (측점 표), memo, rebar, photos [파일], lost}]
    번호를 등록하지 않았어도 값 · 사진이 있으면 넣음. 시험 없이 찍은 사진은 code '' 로 맨 뒤에. lost = 어플에는 있는데 PC 에 없는 사진 수"""
    eq = (rec.get("fields") or {}).get("eq")
    eq = {c: e for c, e in eq.items() if isinstance(e, dict)} if isinstance(eq, dict) else {}
    known = {c: (t, fs) for c, t, fs in SV.EQUIP_TYPES}
    of = RO.photo_tests(rec)
    paths = [p for p in rec.get("photos") or [] if isinstance(p, str)]
    out = []
    for c in [c for c in known if c in eq] + [c for c in eq if c not in known]:       # 모르는 시험(더 새 어플)도 있는 대로
        e, (name, fs) = eq[c], known.get(c, (c, []))
        v = {k: x for k, x in (e.get("v") or {}).items() if x not in (None, "")}
        photos = [p for p in paths if of.get(p) == c]
        if not (e.get("no") or v or e.get("ph") or photos):
            continue
        t = {"code": c, "lab": f"{SV.eq_mark(c)}-{SV.eq_no_txt(e['no'])}" if e.get("no") else f"{SV.eq_mark(c)} (번호 없음)", "name": name,
             "vals": [], "head": [], "rows": [], "memo": str(v.pop("memo", "")), "rebar": ([], []), "photos": photos,
             "lost": max(0, len(set(e.get("ph") or [])) - len(photos))}
        fd = {k: (lab, u) for k, lab, u in fs}
        if c == "DS":
            mat = v.get("mat") or "RC"
            t["vals"] = [("부재유무", rec.get("exist")), ("구조", mat), ("부재명", rec.get("name")), ("치수", SV.mem_size_txt(rec) if mat != "철골" else ""),
                         ("형강", " ".join(x for x in (v.get("stype"), v.get("sec")) if x))]
        elif c == "RC":
            t["vals"] = [("부재명", rec.get("name")), ("피복 두께", f"{v['cover']} mm" if v.get("cover") else "")]
            t["rebar"] = _rebar(rec)
        done = set(SHOWN.get(c, ()))
        if c in ROWS:
            nm, ks = ROWS[c]
            ks = [k for k in ks if k in v]
            cols = [_split(v[k]) for k in ks]
            if cols:
                t["head"] = [nm] + [fd[k][0] + (f"({fd[k][1]})" if fd[k][1] else "") for k in ks]
                t["rows"] = [[str(i + 1)] + [(x[i] if i < len(x) else "") or "-" for x in cols] for i in range(max(map(len, cols)))]
                done |= set(ks)
        for k in [k for k in fd if k in v] + [k for k in v if k not in fd]:
            if k not in done:
                lab, u = fd.get(k, (k, ""))
                t["vals"].append((lab, f"{v[k]} {u}".strip()))
        t["vals"] = [(a, str(b)) for a, b in t["vals"] if b not in (None, "")]
        out.append(t)
    if not {"DS", "RC"} & {t["code"] for t in out}:                     # 시험은 뺐지만 기록에 남은 부재 · 철근
        rb = _rebar(rec)
        vals = [(a, str(b)) for a, b in (("부재명", rec.get("name")), ("치수", SV.mem_size_txt(rec))) if b]
        if vals or rb[1]:
            out.append(_other("부재", vals=vals, rebar=rb))
    rest = [p for p in paths if p not in of or of[p] not in eq]
    if rest:
        out.append(_other("시험 없는 사진", photos=rest))
    return out


def _other(name, vals=(), rebar=((), ()), photos=()):
    return {"code": "", "lab": "기타", "name": name, "vals": list(vals), "head": [], "rows": [], "memo": "", "rebar": rebar, "photos": list(photos), "lost": 0}


def test_text(t):
    """시험 하나 → 한 줄 글 (사진 빼고 전부)"""
    a = [f"{k} {v}" for k, v in t["vals"]]
    a += [f"{t['head'][0]}{r[0]}: " + " / ".join(f"{h} {x}" for h, x in zip(t["head"][1:], r[1:]) if x != "-") for r in t["rows"]]
    cols, rows = t["rebar"]
    a += [f"{r} {c} {x[0]}" for r, vs in rows for c, x in zip(cols, vs) if x[0]]
    if t["memo"]:
        a.append("메모: " + " ".join(t["memo"].split()))
    return ", ".join(a)


def record_text(rec):
    """기록 하나 → 조사표 CSV 한 칸 글"""
    return "\n".join(f"{t['lab']} {t['name']}: {test_text(t) or '-'}" for t in tests(rec) if t["code"] or t["vals"] or t["rebar"][1])


# ---------------------------------------------------------------------------- 그리기
def _grid(parent, head, rows, width):
    """작은 표. rows = [[글자 또는 (글자, 초록 바탕)]]"""
    g = tk.Frame(parent, bg=TH.LINE)
    n = len(head)
    wl = max(36, (width - 50) // max(1, n - 1) - 8)
    for r, row in enumerate([head] + rows):
        for c, x in enumerate(row):
            x, ok = x if isinstance(x, tuple) else (x, False)
            tk.Label(g, text=x, bg=TH.SOFT if r == 0 or c == 0 else OK_BG if ok else "white", fg=TH.MUTED if r == 0 or c == 0 else TH.INK,
                     font=(TH.FAM, 8 if r == 0 else 9), wraplength=wl, padx=3, pady=2).grid(row=r, column=c, sticky="nsew", padx=(0, 1), pady=(0, 1))
    for c in range(1, n):
        g.columnconfigure(c, weight=1)
    return g


def photos(app, parent, paths, cols, size=(104, 78)):
    """사진 작게 전부 (누르면 크게). 파일이 없으면 이름만"""
    g = tk.Frame(parent, bg=parent["bg"])
    for i, p in enumerate(paths):
        try:
            im = CF._thumb(p, size)
            lb = tk.Label(g, image=im, bg="white", highlightthickness=1, highlightbackground=TH.LINE, cursor="hand2")
            lb.image = im
            lb.bind("<Button-1>", lambda e, p=p: CF._big(app, p, os.path.basename(p)))
        except Exception:       # noqa: BLE001 — 지워졌거나 못 여는 사진
            lb = tk.Label(g, text="사진 파일 없음\n" + os.path.basename(p), bg=TH.PRESS, fg=TH.MUTED, font=(TH.FAM, 8), wraplength=size[0] - 8, width=14, height=4)
        lb.grid(row=i // cols, column=i % cols, padx=2, pady=2, sticky="nsew")
    return g


def detail(app, parent, rec, width=330):
    """시험별 내용 전부를 parent 에 그림 → tests() 목록 (box = 그 시험 칸)"""
    ts = tests(rec)
    for t in ts:
        box = tk.Frame(parent, bg=RED_BG, padx=6, pady=5)
        box.pack(fill="x", pady=(0, 6))
        t["box"] = box
        hd = tk.Frame(box, bg=RED_BG)
        hd.pack(fill="x")
        tk.Label(hd, text=t["lab"], bg=RED_BG, fg="#dc2626", font=(TH.FAM, 11, "bold")).pack(side="left")
        tk.Label(hd, text=t["name"], bg=RED_BG, fg=TH.INK, font=(TH.FAM, 9, "bold")).pack(side="left", padx=6)
        tk.Label(hd, text=f"사진 {len(t['photos'])}", bg=RED_BG, fg=TH.MUTED, font=TH.FONT).pack(side="right")
        if t["vals"]:
            g = tk.Frame(box, bg=RED_BG)
            g.pack(fill="x", pady=(3, 0))
            g.columnconfigure(1, weight=1)
            for i, (lab, v) in enumerate(t["vals"]):
                tk.Label(g, text=lab, bg=RED_BG, fg=TH.MUTED, font=TH.FONT, anchor="nw").grid(row=i, column=0, sticky="nw", padx=(0, 10))
                tk.Label(g, text=v, bg=RED_BG, fg=TH.INK, font=(TH.FAM, 10, "bold"), anchor="w", justify="left", wraplength=width - 130).grid(row=i, column=1, sticky="w")
        if t["rows"]:
            _grid(box, t["head"], t["rows"], width).pack(fill="x", pady=(4, 0))
        cols, rows = t["rebar"]
        if rows:
            _grid(box, ["철근"] + list(cols), [[r] + vs for r, vs in rows], width).pack(fill="x", pady=(4, 0))
        if t["memo"]:
            tk.Label(box, text="메모  " + t["memo"], bg="white", fg=TH.INK, font=TH.FONT, anchor="w", justify="left", wraplength=width - 24,
                     padx=6, pady=3).pack(fill="x", pady=(4, 0))
        if not (t["vals"] or t["rows"] or rows or t["memo"]) and t["code"]:
            tk.Label(box, text="입력한 값이 없습니다", bg=RED_BG, fg=TH.MUTED, font=TH.FONT).pack(anchor="w")
        if t["photos"]:
            photos(app, box, t["photos"], max(1, (width - 10) // 112)).pack(anchor="w", pady=(4, 0))
        if t["lost"]:
            tk.Label(box, text=f"어플 사진 중 {t['lost']}장이 PC 에 없습니다", bg=RED_BG, fg=RED, font=(TH.FAM, 8)).pack(anchor="w")
    if not ts:
        tk.Label(parent, text="등록한 시험이 없습니다", bg=RED_BG, fg=TH.MUTED, font=TH.FONT, pady=6).pack(fill="x")
    return ts


# ---------------------------------------------------------------------------- 건물 전체 목록 창
class EquipWindow(tk.Toplevel):
    ALL = "전체"
    COLS = (("sheet", "도면", 110), ("lab", "번호", 80), ("name", "시험", 125), ("no", "검측점", 55), ("mem", "부재명", 85),
            ("vals", "측정값", 190), ("memo", "메모", 90), ("ph", "사진", 45), ("who", "검토자", 65), ("date", "조사일", 85))

    def __init__(self, app):
        super().__init__(app.root)
        self.app, self.rows, self.shown = app, [], {}
        self.title("장비조사 보기")
        self.geometry("1360x800")
        self.minsize(980, 520)
        self.transient(app.root)
        top = ttk.Frame(self, padding=(12, 10, 12, 6))
        top.pack(fill="x")
        self.sheet, self.kind = tk.StringVar(value=self.ALL), tk.StringVar(value=self.ALL)
        ttk.Label(top, text="도면").pack(side="left")
        self.sheet_cb = ttk.Combobox(top, textvariable=self.sheet, state="readonly", width=26)
        self.sheet_cb.pack(side="left", padx=(4, 12))
        ttk.Label(top, text="시험").pack(side="left")
        self.kind_cb = ttk.Combobox(top, textvariable=self.kind, state="readonly", width=26)
        self.kind_cb.pack(side="left", padx=4)
        for cb in (self.sheet_cb, self.kind_cb):
            cb.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.count = ttk.Label(top, text="")
        self.count.pack(side="left", padx=12)
        ttk.Button(top, text="닫기", command=self.destroy).pack(side="right")
        ttk.Button(top, text="새로 읽기", command=self.load).pack(side="right", padx=6)
        ttk.Button(top, text="도면에서 보기", style="Accent.TButton", command=self.goto).pack(side="right")
        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        lf, rf = ttk.Frame(pw), tk.Frame(pw, bg=TH.PANEL)
        pw.add(lf, weight=3)
        pw.add(rf, weight=1)
        self.tv = ttk.Treeview(lf, columns=[c[0] for c in self.COLS], show="headings", selectmode="browse")
        for k, t, wd in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=wd, minwidth=40, stretch=k in ("vals", "memo"), anchor="center" if k in ("lab", "no", "ph", "date") else "w")
        ys, xs = ttk.Scrollbar(lf, orient="vertical", command=self.tv.yview), ttk.Scrollbar(lf, orient="horizontal", command=self.tv.xview)
        self.tv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.show())
        self.tv.bind("<Double-1>", lambda e: self.goto() if self.tv.identify_row(e.y) else None)
        self.cv = tk.Canvas(rf, bg=TH.PANEL, highlightthickness=0, width=390)
        sb = ttk.Scrollbar(rf, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.body = tk.Frame(self.cv, bg=TH.PANEL)
        win = self.cv.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(win, width=e.width - 4))
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(ev, self._wheel)
        self.bind("<Escape>", lambda e: self.destroy())
        self.load()

    def _wheel(self, e):
        if str(e.widget).startswith(str(self.cv)) and self.body.winfo_height() > self.cv.winfo_height():
            self.cv.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")

    def load(self):
        """건물의 모든 도면에서 장비조사를 모음 (지금 연 도면은 저장 전 내용까지)"""
        app, self.rows, bad = self.app, [], []
        sheets = list(db.project_sheets(app.project)) if app.project else []
        if app.res is not None and not any(a == app.db_id for a, _n in sheets):
            sheets.insert(0, (app.db_id, app.db_name or "도면"))
        names = {}
        for aid, nm in sheets:
            names[nm] = names.get(nm, 0) + 1
            nm = nm if names[nm] == 1 else f"{nm}({names[nm]})"              # 이름이 같은 도면 = 1F, 1F(2)
            try:
                res = app.res if app.res is not None and aid == app.db_id else db.load(aid)[1]
            except Exception as ex:       # noqa: BLE001 — 한 장이 잘못돼도 나머지는 보임
                bad.append(f"{nm}: {ex}")
                continue
            for r in res.surveys:
                if r.get("deleted") or not (app.P.get(r.get("purpose")) or {}).get("equip"):
                    continue
                for t in tests(r) or [_other("시험 등록 전")]:
                    self.rows.append({"aid": aid, "sheet": nm, "rec": r, "t": t})
        order = {c: i for i, (c, _t, _f) in enumerate(SV.EQUIP_TYPES)}
        self.kinds = {}
        for x in sorted(self.rows, key=lambda x: order.get(x["t"]["code"], 99)):
            k = f"{SV.eq_mark(x['t']['code'])} {x['t']['name']}" if x["t"]["code"] else x["t"]["name"]
            x["kind"] = k
            self.kinds[k] = self.kinds.get(k, 0) + 1
        self.sheet_cb["values"] = [self.ALL] + list(dict.fromkeys(x["sheet"] for x in self.rows))
        self.kind_cb["values"] = [self.ALL] + list(self.kinds)
        for var, cb in ((self.sheet, self.sheet_cb), (self.kind, self.kind_cb)):
            if var.get() not in cb["values"]:
                var.set(self.ALL)
        self.fill()
        if bad:
            messagebox.showwarning("장비조사 보기", "읽지 못한 도면이 있습니다.\n\n" + "\n".join(bad), parent=self)

    def fill(self):
        self.tv.delete(*self.tv.get_children())
        self.shown = {}
        for x in self.rows:
            if self.sheet.get() not in (self.ALL, x["sheet"]) or self.kind.get() not in (self.ALL, x["kind"]):
                continue
            r, t = x["rec"], x["t"]
            iid = self.tv.insert("", "end", values=(x["sheet"], t["lab"], t["name"], SV.no_text(r), r.get("name") or "", test_text(dict(t, memo="")),
                                                    " ".join(t["memo"].split()), len(t["photos"]) or "", r.get("inspector") or "", r.get("date") or ""))
            self.shown[iid] = x
        n = len({(x["aid"], x["rec"].get("uid") or x["rec"].get("id")) for x in self.shown.values()})
        self.count.config(text=f"시험 {sum(1 for x in self.shown.values() if x['t']['code'])}건 · 검측점 {n}곳 · 사진 {sum(len(x['t']['photos']) for x in self.shown.values())}장")
        first = next(iter(self.shown), None)
        if first:
            self.tv.selection_set(first)
        self.show()

    def current(self):
        s = self.tv.selection()
        return self.shown.get(s[0]) if s else None

    def show(self):
        for c in self.body.winfo_children():
            c.destroy()
        self.cv.yview_moveto(0)
        x = self.current()
        if not x:
            tk.Label(self.body, text="장비조사 기록이 없습니다.\n어플 자료(.strsv)를 불러오면 여기에 나옵니다.", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT_M, justify="left").pack(anchor="w", pady=20)
            return
        r = x["rec"]
        tk.Label(self.body, text=f"{x['sheet']}  ·  검측점 {SV.no_text(r)}", bg=TH.PANEL, fg=TH.INK, font=TH.FONT_L).pack(anchor="w")
        tk.Label(self.body, text=f"검토자 {r.get('inspector') or '-'}  ·  조사일 {r.get('date') or '-'}  ·  이 검측점의 시험 모두", bg=TH.PANEL, fg=TH.MUTED,
                 font=TH.FONT).pack(anchor="w", pady=(0, 6))
        ts = detail(self.app, self.body, r, width=360)
        nf = tk.Frame(self.body, bg=TH.PANEL)
        nf.pack(fill="x")
        if CF.notes_view(self.app, nf, r, 1) > 1:                           # 추가사항 — 글 · 스케치 · 촬영본 스케치
            tk.Label(nf, text="추가사항", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT_B).grid(row=0, column=0, sticky="w")
        box = next((t["box"] for t in ts if t["lab"] == x["t"]["lab"] and t["name"] == x["t"]["name"]), None)
        if box is not None and box is not ts[0]["box"]:                     # 고른 시험이 보이게 굴림
            self.body.update_idletasks()
            self.cv.configure(scrollregion=self.cv.bbox("all"))
            self.cv.yview_moveto(box.winfo_y() / max(1, self.body.winfo_reqheight()))

    def goto(self):
        """고른 검측점의 도면을 열고 그 자리로 (오른쪽 입력창에도 같은 내용)"""
        x, app = self.current(), self.app
        if not x:
            return
        key = x["rec"].get("uid"), x["rec"].get("id")
        if x["aid"] != app.db_id and not (app._confirm_discard() and app._open_db_id(x["aid"])):
            return
        rec = next((r for r in app.res.surveys if (r.get("uid"), r.get("id")) == key), None)
        if rec is None:
            messagebox.showinfo("장비조사 보기", "이 기록은 지워졌거나 바뀌었습니다. [새로 읽기] 를 누르세요.", parent=self)
            return
        if not app._survey_tab():
            app._goto_tab("survey")
        app._sv_select(rec["id"], center=True)
        app.root.lift()
        self.lift()


def open_window(app):
    if app.res is None and not (app.project and db.project_sheets(app.project)):
        messagebox.showinfo("장비조사 보기", "먼저 도면을 열거나 어플 자료(.strsv)를 불러오세요.", parent=app.root)
        return None
    old = getattr(app, "_equip_win", None)
    if old is not None and old.winfo_exists():
        old.load()
        old.lift()
        return old
    app._equip_win = EquipWindow(app)
    return app._equip_win
