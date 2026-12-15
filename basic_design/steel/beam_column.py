"""
basic_design/steel/beam_column.py
Steel — 철골보 / 기둥 : 부재 검토 창 (단면 종류별 시트, 스타일은 Basic Design 공통)

  · Type: H형강 · 각형강관 · 원형강관 · ㄷ형강 · ㄱ형강
  · 단면: DB(강재 목록에서 선택, ▶ 로 철골부재 LIST 열기) / User(치수 직접 입력)
  · 재료: 강종(판두께에 따라 Fy 자동), E
  · 비지지길이 Lx · Ly · Lb,  계수 Kx · Ky · Cb
  · 단면력: Pu(압축 +, 인장 −) · Mux · Muy · Vuy · Vux,  '복수 입력' → 하중조합 10개
  (부재 목록 · 저장 · A4 출력은 공통 틀 member_app.MemberWindow)
"""
import tkinter as tk

from .. import theme as T
from ..member_app import MemberWindow
from . import member_calc as M
from . import sections as S

N_LC = 10
LC_KEYS = ["p", "mx", "my", "vy", "vx"]
LC_HEAD = ["Pu (kN)", "Mux (kN·m)", "Muy (kN·m)", "Vuy (kN)", "Vux (kN)"]
DIM_LABEL = {"H": "H", "B": "B", "t1": "t1 (웨브)", "t2": "t2 (플랜지)", "r": "r", "t": "t", "D": "D", "A": "A"}
USER_DEF = {"H": {"H": "300", "B": "150", "t1": "6.5", "t2": "9", "r": "13"}, "BOX": {"H": "200", "B": "200", "t": "9"},
            "PIPE": {"D": "216.3", "t": "8.2"}, "C": {"H": "200", "B": "80", "t1": "7.5", "t2": "11", "r": "12"},
            "L": {"A": "100", "B": "100", "t": "10", "r": "10"}}
DB_DEF = {"H": "H-300×150×6.5×9", "BOX": "□-200×200×9", "PIPE": "P-216.3×8.2", "C": "C-200×80×7.5×11",
          "L": "L-100×100×10"}
DEFAULTS = {"name": "SB1", "type": M.TYPE_NAMES[0], "src": "DB", "mat": "SS275", "E": "210000",
            "Lx": "6", "Ly": "6", "Lb": "6", "Kx": "1", "Ky": "1", "Cb": "1", "multi": "0"}
for _f, _n in DB_DEF.items():
    DEFAULTS[f"db_{_f}"] = _n
    for _k, _v in USER_DEF[_f].items():
        DEFAULTS[f"u_{_f}_{_k}"] = _v
for _i in range(1, N_LC + 1):
    for _k in LC_KEYS:
        DEFAULTS[f"lc{_i}_{_k}"] = "0"
DEFAULTS.update({"lc1_mx": "154.9", "lc1_my": "65.6"})
LABELS = {"E": "E", "Lx": "Lx", "Ly": "Ly", "Lb": "Lb", "Kx": "Kx", "Ky": "Ky", "Cb": "Cb"}


def _num(vals, key, label=None):
    s = str(vals.get(key, "")).strip().replace(",", "")
    if s == "":
        s = "0"
    try:
        return float(s)
    except ValueError:
        raise M.SteelInputError(f"'{label or LABELS.get(key, key)}' 값이 숫자가 아닙니다: \"{s}\"") from None


def fam_of(vals):
    return M.FAM_OF.get(vals.get("type"), "H")


def section_of(vals):
    fam = fam_of(vals)
    if vals.get("src") == "User":
        dims = {k: _num(vals, f"u_{fam}_{k}", DIM_LABEL[k]) for k in M.USER_DIMS[fam]}
        for k, v in dims.items():
            if v <= 0 and k != "r":
                raise M.SteelInputError(f"단면 치수 '{DIM_LABEL[k]}' 는 0 보다 커야 합니다.")
        if fam in ("H", "C") and 2 * dims["t2"] + 2 * dims["r"] >= dims["H"]:
            raise M.SteelInputError("H 가 플랜지 두께 · 필릿에 비해 너무 작습니다.")
        if fam in ("BOX",) and 2 * dims["t"] >= min(dims["H"], dims["B"]):
            raise M.SteelInputError("두께 t 가 너무 큽니다.")
        if fam == "PIPE" and 2 * dims["t"] >= dims["D"]:
            raise M.SteelInputError("두께 t 가 너무 큽니다.")
        try:
            return S.make(fam, dims)
        except (ValueError, ZeroDivisionError):
            raise M.SteelInputError("단면 치수를 확인하세요.") from None
    e = S.find(fam, vals.get(f"db_{fam}", ""))
    if e is None:
        raise M.SteelInputError("DB 에서 단면을 고르세요.")
    return e


def inputs_from_values(vals):
    inp = {"name": vals.get("name", ""), "fam": fam_of(vals), "sec": section_of(vals),
           "mat": vals.get("mat") if vals.get("mat") in M.MATERIALS else "SS275"}
    for k in ("E", "Lx", "Ly", "Lb", "Kx", "Ky", "Cb"):
        inp[k] = _num(vals, k)
    n = N_LC if str(vals.get("multi", "0")) == "1" else 1
    cases = []
    for i in range(1, n + 1):
        row = [_num(vals, f"lc{i}_{k}", f"LC{i} {LC_HEAD[j]}") for j, k in enumerate(LC_KEYS)]
        if i > 1 and not any(row):
            continue
        p, mx, my, vy, vx = row
        cases.append((p, mx, my, vx, vy))
    inp["cases"] = cases
    return inp


class SteelBeamColumnWindow(MemberWindow):
    TITLE = "Steel Beam / Column"
    BADGE = "Lite"
    SUBTITLE = "철골 보 · 기둥 부재 검토 · H형강 · 각형강관 · 원형강관 · ㄷ형강 · ㄱ형강"
    MODULE = "steel_beam_column"
    FILE_EXT = ".sbc"
    FILE_DESC = "Steel Beam/Column 파일"
    DEFAULT_FILE = "steel_member_list"
    PRINT_HEADER = "STEEL BEAM / COLUMN DESIGN"
    FOOTER = "StrCAD  ·  Basic Design  │  Steel Beam/Column"
    DEFAULTS = DEFAULTS
    InputError = M.SteelInputError
    INPUT_WIDTH = 420
    WIN_SIZE = "1640x950"

    def build_inputs(self, p):
        self._after = None
        f = self.top_fields
        self._lbl(f, "Type :").grid(row=1, column=0, sticky="e", pady=2)
        self._cmb(f, "type", M.TYPE_NAMES, 13, "readonly").grid(row=1, column=1, sticky="w", padx=4)
        self.v["type"].trace_add("write", lambda *_: self._on_type())

        g = self._group(p, "단면")
        g.pack(fill="x", padx=10, pady=4)
        r0 = tk.Frame(g, bg=T.SURFACE)
        r0.pack(anchor="w")
        for txt, val in (("DB", "DB"), ("User", "User")):
            tk.Radiobutton(r0, text=txt, value=val, variable=self.v["src"], font=self.f_n, bg=T.SURFACE,
                           command=self._on_src).pack(side="left", padx=(0, 10))
        self.f_db = tk.Frame(g, bg=T.SURFACE)
        self.cmb_db = tk.StringVar(self.win)
        self.db_box = self._cmb(self.f_db, "db_H", [], 24, "readonly")
        self.db_box.pack(side="left")
        tk.Button(self.f_db, text="▶", command=self.open_list, font=self.f_b, bg="white", fg=T.NAVY, relief="groove",
                  cursor="hand2", width=3).pack(side="left", padx=6)
        self.f_user = tk.Frame(g, bg=T.SURFACE)
        self.user_w = {}
        for fam, keys in M.USER_DIMS.items():
            fr = tk.Frame(self.f_user, bg=T.SURFACE)
            for i, k in enumerate(keys):
                self._lbl(fr, DIM_LABEL[k] + " :").grid(row=i // 3, column=(i % 3) * 3, sticky="e", pady=2)
                self._ent(fr, f"u_{fam}_{k}", 6).grid(row=i // 3, column=(i % 3) * 3 + 1, padx=3)
                self._lbl(fr, "mm" if i % 3 == 2 or i == len(keys) - 1 else "").grid(
                    row=i // 3, column=(i % 3) * 3 + 2, sticky="w", padx=(0, 6))
            self.user_w[fam] = fr
        self.lbl_sec = self._lbl(g, "", fg=T.MUTED, justify="left")
        self.lbl_sec.pack(anchor="w", pady=(4, 0), side="bottom")

        row = tk.Frame(p, bg=T.SURFACE)
        row.pack(fill="x", padx=10, pady=4)
        g = self._group(row, "재료강도")
        g.pack(side="left", fill="y")
        self._field(g, 0, "재질 :", "mat", "", widget=self._cmb(g, "mat", M.MAT_LIST, 13, "readonly"))
        self._field(g, 1, "E :", "E", "N/mm²", width=8)
        self.lbl_fy = self._lbl(g, "", fg=T.OK, justify="left")
        self.lbl_fy.grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        g = self._group(row, "비지지길이 · 계수")
        g.pack(side="left", fill="y", padx=(8, 0))
        for i, (l1, k1, l2, k2) in enumerate((("Lx :", "Lx", "Kx :", "Kx"), ("Ly :", "Ly", "Ky :", "Ky"),
                                              ("횡 Lb :", "Lb", "Cb :", "Cb"))):
            self._lbl(g, l1).grid(row=i, column=0, sticky="e", pady=2)
            self._ent(g, k1, 5).grid(row=i, column=1, padx=3)
            self._lbl(g, "m").grid(row=i, column=2, sticky="w", padx=(0, 8))
            self._lbl(g, l2).grid(row=i, column=3, sticky="e")
            self._ent(g, k2, 5).grid(row=i, column=4, padx=3)

        g = self._group(p, "단면력  (Pu: 압축 +, 인장 −)")
        g.pack(fill="x", padx=10, pady=4)
        tk.Checkbutton(g, text="복수 입력 (하중조합 10개)", variable=self.v["multi"], onvalue="1", offvalue="0",
                       font=self.f_b, bg=T.SURFACE, fg=T.NAVY, command=self._on_multi).pack(anchor="w")
        self.f_single = fs = tk.Frame(g, bg=T.SURFACE)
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
        self.f_multi = fm = tk.Frame(g, bg=T.SURFACE)
        self._lbl(fm, "LC", fg=T.MUTED).grid(row=0, column=0)
        for j, h in enumerate(LC_HEAD):
            self._lbl(fm, h, fg=T.MUTED).grid(row=0, column=j + 1, padx=2)
        self._grid_e = []
        for i in range(1, N_LC + 1):
            self._lbl(fm, str(i)).grid(row=i, column=0, padx=(0, 3))
            rr = []
            for j, k in enumerate(LC_KEYS):
                e = self._ent(fm, f"lc{i}_{k}", 9)
                e.grid(row=i, column=j + 1, padx=2, pady=1)
                rr.append(e)
            self._grid_e.append(rr)
        self._bind_nav()
        self._lbl(fm, "모든 값이 0 인 줄은 무시 · 방향키로 칸 이동", fg=T.MUTED).grid(
            row=N_LC + 1, column=0, columnspan=6, sticky="w", pady=(2, 0))

        self.lbl_why = tk.Label(p, text="", font=(T.FAM, 8), bg=T.SURFACE, fg=T.NG, justify="left", anchor="nw",
                                wraplength=380)
        self.lbl_why.pack(anchor="nw", fill="x", padx=12, pady=(2, 6))
        for k in DEFAULTS:
            if k not in ("name", "type", "multi", "src"):
                self.v[k].trace_add("write", lambda *_: self._auto())

    # ── 화면 전환 ────────────────────────────────────────────
    def _on_type(self):
        fam = fam_of(self.current_values())
        self.db_box.config(textvariable=self.v[f"db_{fam}"], values=[e["name"] for e in S.sections(fam)])
        for f_, fr in self.user_w.items():
            if f_ == fam:
                fr.pack(anchor="w")
            else:
                fr.pack_forget()
        if not self._busy:
            self.calc(silent=True)

    def _on_src(self):
        user = self.v["src"].get() == "User"
        (self.f_db.pack_forget if user else self.f_user.pack_forget)()
        (self.f_user if user else self.f_db).pack(anchor="w", pady=(4, 0), before=self.lbl_sec)
        if not self._busy:
            self.calc(silent=True)

    def _on_multi(self):
        multi = self.v["multi"].get() == "1"
        (self.f_single.pack_forget if multi else self.f_multi.pack_forget)()
        (self.f_multi if multi else self.f_single).pack(anchor="w", pady=(4, 0))
        if not self._busy:
            self.calc(silent=True)
            self.win.after(30, self.fit_input)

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

    def open_list(self):
        from .section_list import open_section_list
        w = open_section_list(self.win)
        w.select_family(fam_of(self.current_values()))

    def after_load(self):
        self._busy = True
        try:
            self._on_type()
            self._on_src()
            self._on_multi()
        finally:
            self._busy = False
        self.calc(silent=True)

    # ── 결과 ─────────────────────────────────────────────────
    def on_result(self, res):
        if res is None:
            self.lbl_fy.config(text="")
            self.lbl_sec.config(text="")
            self.lbl_why.config(text="")
            return
        e = res["sec"]
        self.lbl_fy.config(text=f"Fy = {res['fy']:g},  Fu = {res['fu']:g} N/mm²\n(최대 판두께 {M._tmax(e):g} mm)")
        self.lbl_sec.config(text=f"A = {e['A']:.2f} cm²  ·  {e['W']:.1f} kg/m\n"
                                 f"Ix = {e['Ix']:,.0f}  ·  Iy = {e['Iy']:,.0f} cm⁴")
        multi = len(res["cases"]) > 1
        why = [(f"LC{k['no']} : " if multi else "") + w for k in res["cases"] for w in k["why"]]
        self.lbl_why.config(text="\n".join(f"{'①②③④⑤⑥⑦⑧⑨⑩'[i] if i < 10 else '·'} {w}" for i, w in enumerate(why)))

    def kind_text(self, vals):
        return {"H": "H", "BOX": "□", "PIPE": "○", "C": "ㄷ", "L": "ㄱ"}[fam_of(vals)]

    def compute(self, vals):
        res = M.calc_member(inputs_from_values(vals))
        nm = res["name"] or "(이름 없음)"
        c = res["gov"]
        status = (f"{nm}  ·  {res['sec']['name']}  ·  {res['mat']}  ·  조합 {c['ratio']:.3f} · 전단 "
                  f"{max(c['vy_r'], c['vx_r']):.3f}  ─  "
                  + ("설계 결과 O.K." if res["ok"] else "N.G. — 입력창 아래 사유와 계산서의 빨간 항목을 확인하세요."))
        return {"report": M.build_report(res), "sketch": M.sketch(res), "box": M.sketch_box(res), "ok": res["ok"],
                "status": status, "res": res}


def open_beam_column(parent, username=""):
    return SteelBeamColumnWindow(parent, username=username)
