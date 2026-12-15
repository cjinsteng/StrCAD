"""
basic_design/rc/column_lite.py
RC Column — Lite : 사각 기둥 단면 검토 창 (P-M 상관도 · 2축 휨 · 세장효과 · 전단)

  · 입력: 기둥치수(Cx, Cy, KLu) · 재료강도 · 주근(개수 EA - Row - 직경) · Hoop · 순피복 · 단면력
  · Cm, βd 입력: 방향별 M1/M2 와 βdns (작은 창)
  · 단면력 '복수 입력' 체크 → 하중조합 10개 표, 지배 조합을 상세 검토
  · 결과: 계산서(Design Conditions / Force and Moment / Flexure / Shear / Rebar Detail) + P-M · Mx-My 그림
  (부재 목록 · 저장 · A4 출력은 공통 틀 member_app.MemberWindow)
"""
import tkinter as tk
from tkinter import ttk

from .. import theme as T
from ..member_app import MemberWindow
from . import beam_calc as B
from . import column_calc as C

TYPE_RECT = "사각기둥"
TYPE_CIRC = "원형기둥"
LC_KEYS = ["p", "mx", "my", "vy", "vx"]
LC_HEAD = ["Pu (kN)", "Mux (kN·m)", "Muy (kN·m)", "Vuy (kN)", "Vux (kN)"]
DEFAULTS = {"name": "C1", "type": TYPE_RECT, "cx": "400", "cy": "500", "klu": "4.5", "fck": "24", "fy": "400",
            "fys": "400", "n": "8", "rows": "3", "bar": "D22", "tie": "D10", "ts": "250",
            "shear_opt": C.SHEAR_OPTS[0], "cc": "40", "multi": "0", "m1m2_x": "1.0", "m1m2_y": "1.0", "beta_d": "0.75",
            "dia": "500", "hoop_type": C.HOOP_TYPES[0], "two": "0", "n2": "8", "rows2": "3", "bar2": "D22",
            "same_dia": "1", "s12": "75", "ec_code": C.EC_CODES[0]}
for _i in range(1, C.N_LC + 1):
    for _k in LC_KEYS:
        DEFAULTS[f"lc{_i}_{_k}"] = "0"
DEFAULTS.update({"lc1_p": "1050", "lc1_mx": "100", "lc1_my": "50", "lc1_vy": "50", "lc1_vx": "10"})
LABELS = {"cx": "Cx", "cy": "Cy", "klu": "KLu", "fck": "fck", "fy": "fy", "fys": "fys", "n": "주근 개수",
          "rows": "Row", "ts": "Hoop 간격", "cc": "순피복", "m1m2_x": "M1/M2 (x)", "m1m2_y": "M1/M2 (y)",
          "beta_d": "βdns", "dia": "D", "n2": "2단 주근 개수", "rows2": "2단 Row", "s12": "1·2단 간격"}


def _num(vals, key, label=None):
    s = str(vals.get(key, "")).strip().replace(",", "")
    if s == "":
        s = "0"
    try:
        return float(s)
    except ValueError:
        raise C.ColumnInputError(f"'{label or LABELS.get(key, key)}' 값이 숫자가 아닙니다: \"{s}\"") from None


def inputs_from_values(vals):
    inp = {"name": vals.get("name", ""), "shear_opt": vals.get("shear_opt", C.SHEAR_OPTS[0]),
           "shape": "circ" if vals.get("type") == TYPE_CIRC else "rect",
           "hoop_type": vals.get("hoop_type", C.HOOP_TYPES[0]), "ec_code": vals.get("ec_code", C.EC_CODES[0]),
           "two": str(vals.get("two", "0")) == "1", "same_dia": str(vals.get("same_dia", "1")) == "1"}
    for k in ("cx", "cy", "dia", "klu", "fck", "fy", "fys", "ts", "cc", "m1m2_x", "m1m2_y", "beta_d", "s12"):
        inp[k] = _num(vals, k)
    for k in ("n", "rows", "n2", "rows2"):
        v = _num(vals, k)
        if v != int(v):
            raise C.ColumnInputError(f"'{LABELS[k]}' 는 정수로 입력하세요.")
        inp[k] = int(v)
    for k in ("m1m2_x", "m1m2_y"):
        if not -1.0 <= inp[k] <= 1.0:
            raise C.ColumnInputError("M1/M2 는 −1.0 ~ 1.0 범위로 입력하세요 (단곡률 +).")
    if inp["beta_d"] < 0:
        raise C.ColumnInputError("βdns 는 0 이상이어야 합니다.")
    inp["bar"] = vals.get("bar", "D22")
    inp["bar2"] = vals.get("bar2", "D22")
    inp["tie"] = vals.get("tie", "D10")
    if inp["bar"] not in B.BARS or inp["bar2"] not in B.BARS or inp["tie"] not in C.TIE_LIST:
        raise C.ColumnInputError("철근 직경을 목록에서 고르세요.")
    n_lc = C.N_LC if str(vals.get("multi", "0")) == "1" else 1
    cases = []
    for i in range(1, n_lc + 1):
        row = [_num(vals, f"lc{i}_{k}", f"LC{i} {LC_HEAD[j]}") for j, k in enumerate(LC_KEYS)]
        if i > 1 and not any(row):
            continue
        p, mx, my, vy, vx = row
        cases.append((p, mx, my, vx, vy))
    inp["cases"] = cases
    return inp


class ColumnLiteWindow(MemberWindow):
    TITLE = "RC Column"
    BADGE = "Lite"
    SUBTITLE = "사각 · 원형 기둥 단면 검토 · P-M 상관도 · 2축 휨 · 세장효과"
    MODULE = "rc_column_lite"
    FILE_EXT = ".col"
    FILE_DESC = "Column Lite 파일"
    DEFAULT_FILE = "column_list"
    PRINT_HEADER = "RC COLUMN DESIGN"
    FOOTER = "StrCAD  ·  Basic Design  │  RC Column Lite"
    DEFAULTS = DEFAULTS
    InputError = C.ColumnInputError
    INPUT_WIDTH = 420
    WIN_SIZE = "1640x950"

    # ── 입력 패널 ────────────────────────────────────────────
    def build_inputs(self, p):
        self._after = None
        f = self.top_fields
        self._lbl(f, "Type :").grid(row=1, column=0, sticky="e", pady=2)
        self._cmb(f, "type", [TYPE_RECT, TYPE_CIRC], 13, "readonly").grid(row=1, column=1, sticky="w", padx=4)
        self.v["type"].trace_add("write", lambda *_: self._on_type())

        row = tk.Frame(p, bg=T.SURFACE)
        row.pack(fill="x", padx=10, pady=4)
        g = self._group(row, "기둥치수")
        g.pack(side="left", fill="y")
        self.dim_rect = [self._lbl(g, "Cx :"), self._ent(g, "cx", 6), self._lbl(g, "mm"),
                         self._lbl(g, "Cy :"), self._ent(g, "cy", 6), self._lbl(g, "mm")]
        self.dim_circ = [self._lbl(g, "D :"), self._ent(g, "dia", 6), self._lbl(g, "mm")]
        self._field(g, 2, "KLu :", "klu", "m", width=6)
        g = self._group(row, "재료강도")
        g.pack(side="left", fill="y", padx=(8, 0))
        self._field(g, 0, "fck :", "fck", "N/mm²", widget=self._cmb(g, "fck", ["21", "24", "27", "30", "35", "40"], 5))
        self._field(g, 1, "fy :", "fy", "N/mm²", widget=self._cmb(g, "fy", ["300", "400", "500", "600"], 5))
        self._field(g, 2, "fys :", "fys", "N/mm²", widget=self._cmb(g, "fys", ["300", "400", "500", "600"], 5))
        bt = tk.Frame(p, bg=T.SURFACE)
        bt.pack(fill="x", padx=10)
        tk.Button(bt, text="Cm, βd 입력", command=self.cm_dialog, font=self.f_b, bg="white", fg=T.NAVY,
                  relief="groove", cursor="hand2", padx=10).pack(side="right")
        self.lbl_cm = self._lbl(bt, "", fg=T.MUTED)
        self.lbl_cm.pack(side="right", padx=8)

        g = self._group(p, "철근")
        g.pack(fill="x", padx=10, pady=4)
        self.rows_w = {}
        for lay, (kn, kr, kb, lab) in enumerate((("n", "rows", "bar", "주근 :"), ("n2", "rows2", "bar2", "2단 :"))):
            r1 = tk.Frame(g if lay == 0 else self.f_two, bg=T.SURFACE)
            self._lbl(r1, lab, width=5, anchor="e").pack(side="left")
            tk.Spinbox(r1, from_=3, to=60, increment=1, textvariable=self.v[kn], width=4, font=self.f_n,
                       fg=T.INPUT_FG, relief="solid", bd=1).pack(side="left", padx=3)
            self._lbl(r1, "EA -").pack(side="left")
            sp = tk.Spinbox(r1, from_=2, to=20, increment=1, textvariable=self.v[kr], width=4, font=self.f_n,
                            fg=T.INPUT_FG, relief="solid", bd=1)
            lr = self._lbl(r1, "Row -")
            self.rows_w[lay] = (sp, lr)
            sp.pack(side="left", padx=3)
            lr.pack(side="left")
            cb = self._cmb(r1, kb, B.BAR_LIST, 5, "readonly")
            cb.pack(side="left", padx=3)
            if lay == 0:
                r1.pack(anchor="w")
                self.btn_two = tk.Button(r1, text="2단 배근", command=self.toggle_two, font=self.f_b, bg="white",
                                         fg=T.NAVY, relief="groove", cursor="hand2", padx=6)
                self.btn_two.pack(side="left", padx=(8, 0))
                self.f_two = tk.Frame(g, bg=T.SURFACE)
                self.f_two.pack(anchor="w")
            else:
                self.cmb_bar2 = cb
        r2b = tk.Frame(self.f_two, bg=T.SURFACE)
        r2b.pack(anchor="w", pady=(2, 0))
        self._lbl(r2b, "", width=5).pack(side="left")
        tk.Checkbutton(r2b, text="1·2단 동일 직경", variable=self.v["same_dia"], onvalue="1", offvalue="0",
                       font=self.f_n, bg=T.SURFACE, command=self._on_same).pack(side="left")
        self._lbl(r2b, "   1·2단 중심 간격").pack(side="left")
        self._ent(r2b, "s12", 5).pack(side="left", padx=3)
        self._lbl(r2b, "mm").pack(side="left")
        self.lbl_bars = self._lbl(g, "", fg=T.MUTED)
        self.lbl_bars.pack(anchor="w", pady=(2, 4))
        r2 = tk.Frame(g, bg=T.SURFACE)
        r2.pack(anchor="w")
        self._lbl(r2, "Hoop :").pack(side="left")
        self._cmb(r2, "tie", C.TIE_LIST, 5, "readonly").pack(side="left", padx=3)
        self._lbl(r2, "@").pack(side="left")
        self._ent(r2, "ts", 6).pack(side="left", padx=3)
        self.cmb_shear = self._cmb(r2, "shear_opt", C.SHEAR_OPTS, 13, "readonly")
        self.cmb_hoop = self._cmb(r2, "hoop_type", C.HOOP_TYPES, 8, "readonly")
        self.cmb_shear.pack(side="left", padx=3)
        r3 = tk.Frame(g, bg=T.SURFACE)
        r3.pack(anchor="w", pady=(4, 0))
        self._lbl(r3, "순피복 두께 (Cc) :").pack(side="left")
        self._ent(r3, "cc", 6).pack(side="left", padx=3)
        self._lbl(r3, "mm  (띠철근 바깥면까지)", fg=T.MUTED).pack(side="left")

        g = self.g_force = self._group(p, "단면력")
        g.pack(fill="x", padx=10, pady=4)
        tk.Checkbutton(g, text="복수 입력 (하중조합 10개)", variable=self.v["multi"], onvalue="1", offvalue="0",
                       font=self.f_b, bg=T.SURFACE, fg=T.NAVY, command=self._on_multi).pack(anchor="w")
        self.f_single = tk.Frame(g, bg=T.SURFACE)
        fs = self.f_single
        for r_, (lab, key, unit, lab2, key2, unit2) in enumerate((("Pu :", "lc1_p", "kN", "", None, ""),
                                                                  ("Mux :", "lc1_mx", "kN·m", "Vuy :", "lc1_vy", "kN"),
                                                                  ("Muy :", "lc1_my", "kN·m", "Vux :", "lc1_vx", "kN"))):
            self._lbl(fs, lab).grid(row=r_, column=0, sticky="e", pady=2)
            self._ent(fs, key, 8).grid(row=r_, column=1, padx=3)
            self._lbl(fs, unit).grid(row=r_, column=2, sticky="w")
            if key2:
                self._lbl(fs, lab2).grid(row=r_, column=3, sticky="e", padx=(12, 0))
                self._ent(fs, key2, 8).grid(row=r_, column=4, padx=3)
                self._lbl(fs, unit2).grid(row=r_, column=5, sticky="w")
        self.f_multi = tk.Frame(g, bg=T.SURFACE)
        fm = self.f_multi
        self._lbl(fm, "LC", fg=T.MUTED).grid(row=0, column=0)
        for j, h in enumerate(LC_HEAD):
            self._lbl(fm, h, fg=T.MUTED).grid(row=0, column=j + 1, padx=2)
        self._grid_e = []
        for i in range(1, C.N_LC + 1):
            self._lbl(fm, str(i)).grid(row=i, column=0, padx=(0, 3))
            rr = []
            for j, k in enumerate(LC_KEYS):
                e = self._ent(fm, f"lc{i}_{k}", 9)
                e.grid(row=i, column=j + 1, padx=2, pady=1)
                rr.append(e)
            self._grid_e.append(rr)
        self._bind_nav()
        self._lbl(fm, "모든 값이 0 인 줄은 무시 · 방향키로 칸 이동", fg=T.MUTED).grid(
            row=C.N_LC + 1, column=0, columnspan=6, sticky="w", pady=(2, 0))

        self.lbl_why = tk.Label(p, text="", font=(T.FAM, 8), bg=T.SURFACE, fg=T.NG, justify="left", anchor="nw",
                                wraplength=380)
        self.lbl_why.pack(anchor="nw", fill="x", padx=12, pady=(2, 6))

        self.v["bar"].trace_add("write", lambda *_: self._on_same() if self.v["same_dia"].get() == "1" else None)
        for k in DEFAULTS:
            if k not in ("name", "type", "multi", "two"):
                self.v[k].trace_add("write", lambda *_: self._auto())

    def _on_type(self):
        circ = self.v["type"].get() == TYPE_CIRC
        for w in self.dim_rect + self.dim_circ:
            w.grid_forget()
        ws = self.dim_circ if circ else self.dim_rect
        for i, w in enumerate(ws):
            w.grid(row=i // 3, column=i % 3, sticky=("e" if i % 3 == 0 else "w"), padx=(4 if i % 3 == 1 else 0), pady=2)
        for sp, lr in self.rows_w.values():
            if circ:
                sp.pack_forget()
                lr.pack_forget()
        if not circ:
            for sp, lr in self.rows_w.values():
                if not sp.winfo_ismapped():
                    sp.pack(side="left", padx=3, after=sp.master.winfo_children()[2])
                    lr.pack(side="left", after=sp)
        (self.cmb_shear.pack_forget if circ else self.cmb_hoop.pack_forget)()
        (self.cmb_hoop if circ else self.cmb_shear).pack(side="left", padx=3)
        if not self._busy:
            self.calc(silent=True)
            self.win.after(30, self.fit_input)

    def toggle_two(self):
        self.v["two"].set("0" if self.v["two"].get() == "1" else "1")
        self._show_two()
        self.calc(silent=True)
        self.win.after(30, self.fit_input)

    def _show_two(self):
        on = self.v["two"].get() == "1"
        for w in self.f_two.winfo_children():
            if on:
                w.pack(anchor="w", pady=(3, 0))
            else:
                w.pack_forget()
        self.f_two.configure(height=1)
        self.btn_two.config(text="2단 배근 ✓" if on else "2단 배근", bg="#FDE7D0" if on else "white")
        self._on_same()

    def _on_same(self):
        same = self.v["same_dia"].get() == "1"
        if same:
            self.v["bar2"].set(self.v["bar"].get())
        self.cmb_bar2.config(state="disabled" if same else "readonly")

    def _bind_nav(self):
        grid = self._grid_e
        for i, row in enumerate(grid):
            for j, e in enumerate(row):
                def mv(di, dj, i=i, j=j):
                    ii, jj = i + di, j + dj
                    if 0 <= ii < len(grid) and 0 <= jj < len(grid[0]):
                        grid[ii][jj].focus_set()
                        return "break"
                e.bind("<Up>", lambda ev, f=mv: f(-1, 0))
                e.bind("<Down>", lambda ev, f=mv: f(1, 0))
                e.bind("<Left>", lambda ev, f=mv, e=e: f(0, -1) if e.index("insert") == 0 else None)
                e.bind("<Right>", lambda ev, f=mv, e=e: f(0, 1) if e.index("insert") == len(e.get()) else None)

    def _on_multi(self):
        multi = self.v["multi"].get() == "1"
        (self.f_single.pack_forget if multi else self.f_multi.pack_forget)()
        (self.f_multi if multi else self.f_single).pack(anchor="w", pady=(4, 0))
        if not self._busy:
            self.calc(silent=True)
            self.win.after(30, self.fit_input)

    def _auto(self):
        if self._busy:
            return
        if self._after is not None:
            try:
                self.win.after_cancel(self._after)
            except tk.TclError:
                pass
        self._after = self.win.after(350, self._auto_run)

    def _auto_run(self):
        self._after = None
        self.calc(silent=True)

    def cm_dialog(self):
        d = tk.Toplevel(self.win)
        d.title("Cm, βd 입력")
        d.configure(bg=T.SURFACE)
        d.transient(self.win)
        d.resizable(False, False)
        T.set_icon(d)
        tmp = {k: tk.StringVar(d, value=self.v[k].get()) for k in ("m1m2_x", "m1m2_y", "beta_d", "ec_code")}
        g = tk.Frame(d, bg=T.SURFACE, padx=14, pady=10)
        g.pack()
        circ = self.v["type"].get() == TYPE_CIRC
        rows = ((("M1/M2 :", "m1m2_x"),) if circ else
                (("M1/M2 (x방향, Mux) :", "m1m2_x"), ("M1/M2 (y방향, Muy) :", "m1m2_y"))) + (("βdns :", "beta_d"),)
        cm_l = {}
        for r_, (lab, k) in enumerate(rows):
            self._lbl(g, lab).grid(row=r_, column=0, sticky="e", pady=3)
            tk.Entry(g, textvariable=tmp[k], width=7, font=self.f_n, fg=T.INPUT_FG, relief="solid", bd=1).grid(
                row=r_, column=1, padx=4)
            cm_l[k] = self._lbl(g, "", fg=T.MUTED)
            cm_l[k].grid(row=r_, column=2, sticky="w")

        def upd(*_):
            for k in [k for k in ("m1m2_x", "m1m2_y") if k in cm_l]:
                try:
                    cm_l[k].config(text=f"Cm = {0.6 + 0.4 * float(tmp[k].get()):.2f}")
                except ValueError:
                    cm_l[k].config(text="")
            cm_l["beta_d"].config(text="EI = 0.4EcIg/(1+βdns)")
        for v in tmp.values():
            v.trace_add("write", upd)
        upd()
        nr = len(rows)
        self._lbl(g, "Ec 산정식 :").grid(row=nr, column=0, sticky="e", pady=3)
        ttk.Combobox(g, textvariable=tmp["ec_code"], values=C.EC_CODES, width=16, state="readonly",
                     font=self.f_n).grid(row=nr, column=1, columnspan=2, sticky="w", padx=4)
        self._lbl(g, "M1/M2: 단곡률 +, 복곡률 − (−1.0 ~ 1.0)   Cm = 0.6 + 0.4·M1/M2\n"
                     "βdns: 계수 고정하중 중 지속하중 비율 (횡구속 골조)\n"
                     "Ec: KDS 2021 = 8500∛(fck+Δf),  KCI 2007 = 8500∛(fck+8)  (BeST 와 비교할 때)",
                  fg=T.MUTED, justify="left").grid(row=nr + 1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def ok():
            for k, v in tmp.items():
                self.v[k].set(v.get())
            d.destroy()
            self.calc()
        bf = tk.Frame(d, bg=T.SURFACE)
        bf.pack(pady=(0, 10))
        tk.Button(bf, text="확인", command=ok, font=self.f_b, bg=T.ORANGE, fg="white", relief="flat", width=8).pack(
            side="left", padx=4)
        tk.Button(bf, text="취소", command=d.destroy, font=self.f_n, width=8).pack(side="left", padx=4)
        d.bind("<Return>", lambda _: ok())
        d.bind("<Escape>", lambda _: d.destroy())
        d.grab_set()
        d.update_idletasks()
        d.geometry(f"+{self.win.winfo_rootx() + 380}+{self.win.winfo_rooty() + 200}")

    # ── 결과 ─────────────────────────────────────────────────
    def after_load(self):
        self._busy = True
        try:
            self._on_multi()
            self._on_type()
            self._show_two()
        finally:
            self._busy = False
        self.calc(silent=True)

    def on_result(self, res):
        try:
            cmx = 0.6 + 0.4 * float(self.v['m1m2_x'].get())
            cmy = 0.6 + 0.4 * float(self.v['m1m2_y'].get())
            cm = f"Cm {cmx:.2f}" if self.v["type"].get() == TYPE_CIRC else f"Cm x {cmx:.2f} · y {cmy:.2f}"
            ec = "" if self.v["ec_code"].get() == C.EC_CODES[0] else " · Ec KCI"
            self.lbl_cm.config(text=f"{cm} · βd {self.v['beta_d'].get()}{ec}")
        except ValueError:
            self.lbl_cm.config(text="")
        if res is None:
            self.lbl_bars.config(text="")
            self.lbl_why.config(text="")
            return
        L1 = res["layers"][0]
        lay = "" if res["circ"] else f"상·하면 {L1['nx']}개 × 좌·우면 {L1['rows']}개  ·  "
        self.lbl_bars.config(text=f"{lay}Ast = {res['sec'].ast:,.0f} mm²  (ρ = {res['rho']:.4f})")
        multi = len(res["cases"]) > 1
        why = [(f"LC{k['no']} : " if multi else "") + w for k in res["cases"] for w in k["why"]] + res["dwhy"]
        self.lbl_why.config(text="\n".join(f"{'①②③④⑤⑥⑦⑧⑨⑩'[i] if i < 10 else '·'} {w}"
                                           for i, w in enumerate(why)))

    def kind_text(self, vals):
        return "원형" if vals.get("type") == TYPE_CIRC else "사각"

    def compute(self, vals):
        res = C.calc_column(inputs_from_values(vals))
        nm = res["name"] or "(이름 없음)"
        c = res["gov"]
        info = f"P {c['p_ratio']:.3f} · 휨 {c['ratio']:.3f}"
        size = f"D{res['cx']:g}" if res["circ"] else f"{res['cx']:g} × {res['cy']:g} mm"
        status = (f"{nm}  ·  {size}  ·  {C.rebar_text(res)}  ·  {info}  ─  "
                  + ("설계 결과 O.K." if res["ok"] else "N.G. — 입력창 아래 사유와 계산서의 빨간 항목을 확인하세요."))
        return {"report": C.build_report(res), "sketch": C.sketch(res), "box": C.sketch_box(res), "ok": res["ok"],
                "status": status, "res": res}


def open_column_lite(parent, username=""):
    return ColumnLiteWindow(parent, username=username)
