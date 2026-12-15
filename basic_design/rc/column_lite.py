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

from .. import theme as T
from ..member_app import MemberWindow
from . import beam_calc as B
from . import column_calc as C

TYPE_RECT = "사각기둥"
LC_KEYS = ["p", "mx", "my", "vy", "vx"]
LC_HEAD = ["Pu (kN)", "Mux (kN·m)", "Muy (kN·m)", "Vuy (kN)", "Vux (kN)"]
DEFAULTS = {"name": "C1", "type": TYPE_RECT, "cx": "400", "cy": "500", "klu": "4.5", "fck": "24", "fy": "400",
            "fys": "400", "n": "8", "rows": "3", "bar": "D22", "tie": "D10", "ts": "250",
            "shear_opt": C.SHEAR_OPTS[0], "cc": "40", "multi": "0", "m1m2_x": "1.0", "m1m2_y": "1.0", "beta_d": "0.6"}
for _i in range(1, C.N_LC + 1):
    for _k in LC_KEYS:
        DEFAULTS[f"lc{_i}_{_k}"] = "0"
DEFAULTS.update({"lc1_p": "1050", "lc1_mx": "100", "lc1_my": "50", "lc1_vy": "50", "lc1_vx": "10"})
LABELS = {"cx": "Cx", "cy": "Cy", "klu": "KLu", "fck": "fck", "fy": "fy", "fys": "fys", "n": "주근 개수",
          "rows": "Row", "ts": "Hoop 간격", "cc": "순피복", "m1m2_x": "M1/M2 (x)", "m1m2_y": "M1/M2 (y)",
          "beta_d": "βdns"}


def _num(vals, key, label=None):
    s = str(vals.get(key, "")).strip().replace(",", "")
    if s == "":
        s = "0"
    try:
        return float(s)
    except ValueError:
        raise C.ColumnInputError(f"'{label or LABELS.get(key, key)}' 값이 숫자가 아닙니다: \"{s}\"") from None


def inputs_from_values(vals):
    inp = {"name": vals.get("name", ""), "shear_opt": vals.get("shear_opt", C.SHEAR_OPTS[0])}
    for k in ("cx", "cy", "klu", "fck", "fy", "fys", "ts", "cc", "m1m2_x", "m1m2_y", "beta_d"):
        inp[k] = _num(vals, k)
    for k in ("n", "rows"):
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
    inp["tie"] = vals.get("tie", "D10")
    if inp["bar"] not in B.BARS or inp["tie"] not in C.TIE_LIST:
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
    SUBTITLE = "사각 기둥 단면 검토 · P-M 상관도 · 2축 휨 · 세장효과"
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
        self._cmb(f, "type", [TYPE_RECT], 13, "readonly").grid(row=1, column=1, sticky="w", padx=4)

        row = tk.Frame(p, bg=T.SURFACE)
        row.pack(fill="x", padx=10, pady=4)
        g = self._group(row, "기둥치수")
        g.pack(side="left", fill="y")
        self._field(g, 0, "Cx :", "cx", "mm", width=6)
        self._field(g, 1, "Cy :", "cy", "mm", width=6)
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
        r1 = tk.Frame(g, bg=T.SURFACE)
        r1.pack(anchor="w")
        self._lbl(r1, "주근 :").pack(side="left")
        for key, lo, hi in (("n", 4, 60), ("rows", 2, 20)):
            tk.Spinbox(r1, from_=lo, to=hi, increment=1 if key == "rows" else 2, textvariable=self.v[key], width=4,
                       font=self.f_n, fg=T.INPUT_FG, relief="solid", bd=1).pack(side="left", padx=3)
            self._lbl(r1, "EA -" if key == "n" else "Row -").pack(side="left")
        self._cmb(r1, "bar", B.BAR_LIST, 5, "readonly").pack(side="left", padx=3)
        self.lbl_bars = self._lbl(g, "", fg=T.MUTED)
        self.lbl_bars.pack(anchor="w", pady=(2, 4))
        r2 = tk.Frame(g, bg=T.SURFACE)
        r2.pack(anchor="w")
        self._lbl(r2, "Hoop :").pack(side="left")
        self._cmb(r2, "tie", C.TIE_LIST, 5, "readonly").pack(side="left", padx=3)
        self._lbl(r2, "@").pack(side="left")
        self._ent(r2, "ts", 6).pack(side="left", padx=3)
        self._cmb(r2, "shear_opt", C.SHEAR_OPTS, 13, "readonly").pack(side="left", padx=3)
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

        for k in DEFAULTS:
            if k not in ("name", "type", "multi"):
                self.v[k].trace_add("write", lambda *_: self._auto())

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
        tmp = {k: tk.StringVar(d, value=self.v[k].get()) for k in ("m1m2_x", "m1m2_y", "beta_d")}
        g = tk.Frame(d, bg=T.SURFACE, padx=14, pady=10)
        g.pack()
        rows = (("M1/M2 (x방향, Mux) :", "m1m2_x"), ("M1/M2 (y방향, Muy) :", "m1m2_y"), ("βdns :", "beta_d"))
        cm_l = {}
        for r_, (lab, k) in enumerate(rows):
            self._lbl(g, lab).grid(row=r_, column=0, sticky="e", pady=3)
            tk.Entry(g, textvariable=tmp[k], width=7, font=self.f_n, fg=T.INPUT_FG, relief="solid", bd=1).grid(
                row=r_, column=1, padx=4)
            cm_l[k] = self._lbl(g, "", fg=T.MUTED)
            cm_l[k].grid(row=r_, column=2, sticky="w")

        def upd(*_):
            for k in ("m1m2_x", "m1m2_y"):
                try:
                    cm_l[k].config(text=f"Cm = {0.6 + 0.4 * float(tmp[k].get()):.2f}")
                except ValueError:
                    cm_l[k].config(text="")
            cm_l["beta_d"].config(text="EI = 0.4EcIg/(1+βdns)")
        for v in tmp.values():
            v.trace_add("write", upd)
        upd()
        self._lbl(g, "M1/M2: 단곡률 +, 복곡률 − (−1.0 ~ 1.0)   Cm = 0.6 + 0.4·M1/M2\n"
                     "βdns: 계수 고정하중 중 지속하중 비율 (횡구속 골조)", fg=T.MUTED, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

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
        finally:
            self._busy = False
        self.calc(silent=True)

    def on_result(self, res):
        try:
            self.lbl_cm.config(text=f"Cm x {0.6 + 0.4 * float(self.v['m1m2_x'].get()):.2f} · "
                                    f"y {0.6 + 0.4 * float(self.v['m1m2_y'].get()):.2f} · βd {self.v['beta_d'].get()}")
        except ValueError:
            self.lbl_cm.config(text="")
        if res is None:
            self.lbl_bars.config(text="")
            self.lbl_why.config(text="")
            return
        self.lbl_bars.config(text=f"상·하면 {res['nx']}개 × 좌·우면 {res['rows']}개  ·  Ast = {res['sec'].ast:,.0f} mm²"
                                  f"  (ρ = {res['rho']:.4f})")
        multi = len(res["cases"]) > 1
        why = [(f"LC{k['no']} : " if multi else "") + w for k in res["cases"] for w in k["why"]] + res["dwhy"]
        self.lbl_why.config(text="\n".join(f"{'①②③④⑤⑥⑦⑧⑨⑩'[i] if i < 10 else '·'} {w}"
                                           for i, w in enumerate(why)))

    def kind_text(self, vals):
        return "사각"

    def compute(self, vals):
        res = C.calc_column(inputs_from_values(vals))
        nm = res["name"] or "(이름 없음)"
        c = res["gov"]
        info = f"P {c['p_ratio']:.3f} · 휨 {c['ratio']:.3f}"
        status = (f"{nm}  ·  {res['cx']:g} × {res['cy']:g} mm  ·  {res['n']}-{res['bar']}  ·  {info}  ─  "
                  + ("설계 결과 O.K." if res["ok"] else "N.G. — 입력창 아래 사유와 계산서의 빨간 항목을 확인하세요."))
        return {"report": C.build_report(res), "sketch": C.sketch(res), "box": C.sketch_box(res), "ok": res["ok"],
                "status": status, "res": res}


def open_column_lite(parent, username=""):
    return ColumnLiteWindow(parent, username=username)
