"""
viewer.py — 일람표 도면 보기 · 인식 영역 지정 · 부재별 다시 인식

영역 모드 (가져오기 → 도면에서 인식)
  1) 위 [보] [기둥] [벽] [슬래브] 중 고르고 도면에서 왼쪽 드래그 → 그 종류의 인식 영역 (여러 개 가능)
  2) [인식 시작] → 영역마다 그 종류로만 인식, 인식한 부재 칸을 도면에 표시 (오른쪽 목록 클릭 = 그 자리로)
  3) [표에 넣기] → 일람표에 추가 (행마다 인식한 자리 기억)
부재 모드 (행의 [분석])
  · 인식했던 자리(없으면 도면에서 부호 글자를 찾아) 화면을 띄움 → 드래그한 영역으로 그 부재만 다시 인식 → [적용]
조작: 왼쪽 드래그 = 영역 · 오른쪽/가운데 드래그 = 이동 · 휠 = 확대/축소 · F = 전체 · Delete = 고른 영역 지우기
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import model as M
from . import theme as T

TYPE_COLOR = {"beam": "#F28C28", "column": "#22C55E", "wall": "#A855F7", "slab": "#38BDF8"}
RESULT_COLOR = "#FACC15"


class DrawingViewer(tk.Toplevel):
    def __init__(self, master, drawing, mode="regions", mtype="beam", regions=None, target=None,
                 on_apply=None, on_regions=None, title=None):
        super().__init__(master)
        self.dr = drawing
        self.mode = mode
        self.mtype = mtype
        self.regions = [dict(r) for r in (regions or [])]
        self.target = target or {}
        self.on_apply = on_apply or (lambda *a: True)
        self.on_regions = on_regions or (lambda regs: None)
        self.results = {}                       # mtype → rows
        self.warn = []
        self.sel_region = None
        self.sel_box = None                     # 강조할 부재 칸 (x0,y0,x1,y1)
        self.one_row = None                     # 부재 모드 결과
        self.x0, self.y1, self.s = 0.0, 1.0, 1.0
        self._ph = None
        self._rq = None
        self._drag = None
        self.title(title or f"도면 인식 — {drawing.name}")
        self.geometry("1500x900")
        self.minsize(900, 560)
        self.configure(bg=T.SURFACE)
        T.set_icon(self)
        self.tool = tk.StringVar(value=mtype if mode == "regions" else "pick")
        self._build()
        self.after(60, self._first_view)
        self.bind("<Key-f>", lambda e: self.fit())
        self.bind("<Key-F>", lambda e: self.fit())
        self.bind("<Delete>", lambda e: self.delete_region())
        self.bind("<Escape>", lambda e: self._cancel_drag())

    # ═════════════════════════════════════════════════════════════
    #  화면
    # ═════════════════════════════════════════════════════════════
    def _build(self):
        bar = tk.Frame(self, bg=T.NAVY, height=44)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        head = "도면에서 인식" if self.mode == "regions" else f"'{self.target.get('name', '')}' 다시 인식"
        tk.Label(bar, text=head, font=T.F_TITLE, bg=T.NAVY, fg="white").pack(side="left", padx=(14, 8))
        tk.Label(bar, text=self.dr.name, font=T.F_UI, bg=T.NAVY, fg="#B9C4DA").pack(side="left", padx=6)

        tb = tk.Frame(self, bg=T.PANEL)
        tb.pack(fill="x")
        tk.Frame(self, bg=T.LINE, height=1).pack(fill="x")

        def tool_btn(text, val, color=None):
            b = tk.Radiobutton(tb, text=text, value=val, variable=self.tool, indicatoron=False, font=T.F_UI_B,
                               padx=12, pady=4, relief="flat", bd=0, cursor="hand2", selectcolor=color or T.NAVY_3,
                               bg=T.SURFACE, fg=T.INK, activebackground=T.ORANGE_L, command=self._tool_changed)
            b.pack(side="left", padx=2, pady=6)
            return b

        tool_btn("✋ 이동", "pan")
        if self.mode == "regions":
            tk.Label(tb, text="  인식 영역:", font=T.F_UI_B, bg=T.PANEL, fg=T.MUTED).pack(side="left")
            for t in M.TYPES:
                tool_btn(f"■ {M.TYPES[t]['title']}", t, TYPE_COLOR[t])
        else:
            tool_btn(f"▭ 영역 고르기 ({M.TYPES[self.mtype]['title']})", "pick", TYPE_COLOR[self.mtype])
        tk.Frame(tb, bg=T.LINE, width=1, height=24).pack(side="left", padx=8)
        for txt, cmd in (("전체 보기 (F)", self.fit), ("＋", lambda: self.zoom_center(1.4)), ("－", lambda: self.zoom_center(1 / 1.4))):
            tk.Button(tb, text=txt, command=cmd, font=T.F_UI_B, relief="flat", bg=T.SURFACE, padx=10,
                      cursor="hand2").pack(side="left", padx=2, pady=6)
        self.zoom_lbl = tk.Label(tb, text="", font=T.F_SMALL, bg=T.PANEL, fg=T.MUTED)
        self.zoom_lbl.pack(side="left", padx=8)

        body = tk.Frame(self, bg=T.SURFACE)
        body.pack(fill="both", expand=True)
        side = tk.Frame(body, bg=T.PANEL, width=330)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        tk.Frame(body, bg=T.LINE, width=1).pack(side="right", fill="y")
        self.cv = tk.Canvas(body, bg="#0C0E14" if self.dr.dark else "#FFFFFF", highlightthickness=0, cursor="crosshair")
        self.cv.pack(side="left", fill="both", expand=True)
        self.img_id = self.cv.create_image(0, 0, anchor="nw")
        self.cv.bind("<Configure>", lambda e: self._request())
        self.cv.bind("<ButtonPress-1>", self._b1)
        self.cv.bind("<B1-Motion>", self._b1_move)
        self.cv.bind("<ButtonRelease-1>", self._b1_up)
        for b in ("2", "3"):
            self.cv.bind(f"<ButtonPress-{b}>", self._pan_start)
            self.cv.bind(f"<B{b}-Motion>", self._pan_move)
            self.cv.bind(f"<ButtonRelease-{b}>", lambda e: self._request())
        self.cv.bind("<MouseWheel>", lambda e: self.zoom_at(e.x, e.y, 1.25 if e.delta > 0 else 1 / 1.25))
        self.cv.bind("<Button-4>", lambda e: self.zoom_at(e.x, e.y, 1.25))
        self.cv.bind("<Button-5>", lambda e: self.zoom_at(e.x, e.y, 1 / 1.25))
        self.cv.bind("<Motion>", self._motion)

        if self.mode == "regions":
            self._side_regions(side)
        else:
            self._side_member(side)

        sb = tk.Frame(self, bg=T.HDR, height=26)
        sb.pack(fill="x", side="bottom")
        sb.pack_propagate(False)
        self.st = tk.Label(sb, text="", font=T.F_SMALL, bg=T.HDR, fg=T.INK, anchor="w")
        self.st.pack(side="left", fill="x", expand=True, padx=10)
        self.pos_lbl = tk.Label(sb, text="", font=T.F_SMALL, bg=T.HDR, fg=T.MUTED)
        self.pos_lbl.pack(side="right", padx=10)
        tk.Label(sb, text="왼쪽 드래그: 영역 · 오른쪽/가운데 드래그: 이동 · 휠: 확대/축소 · F: 전체 · Delete: 영역 지우기",
                 font=T.F_SMALL, bg=T.HDR, fg=T.MUTED).pack(side="right", padx=10)

    def _btn(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=T.F_UI_B, relief="flat", cursor="hand2", padx=12, pady=5,
                         bg=T.ORANGE if primary else T.NAVY_2, fg="white", activebackground=T.ORANGE_D,
                         activeforeground="white", disabledforeground="#C9CED8")

    def _side_regions(self, side):
        tk.Label(side, text="① 인식 영역", font=T.F_UI_B, bg=T.PANEL, fg=T.NAVY).pack(anchor="w", padx=12, pady=(12, 2))
        tk.Label(side, text="위에서 종류를 고르고 도면을 드래그하세요.\n종류마다 여러 영역을 지정할 수 있습니다.",
                 font=T.F_SMALL, bg=T.PANEL, fg=T.MUTED, justify="left").pack(anchor="w", padx=12)
        self.reg_lb = tk.Listbox(side, height=7, font=T.F_UI, activestyle="none", exportselection=False,
                                 selectbackground=T.ORANGE_L, selectforeground=T.INK, relief="flat",
                                 highlightthickness=1, highlightbackground=T.LINE)
        self.reg_lb.pack(fill="x", padx=12, pady=6)
        self.reg_lb.bind("<<ListboxSelect>>", self._reg_selected)
        f = tk.Frame(side, bg=T.PANEL)
        f.pack(fill="x", padx=12)
        tk.Button(f, text="고른 영역 지우기", command=self.delete_region, font=T.F_SMALL, relief="flat", bg=T.SURFACE,
                  cursor="hand2").pack(side="left")
        tk.Button(f, text="모두 지우기", command=self.clear_regions, font=T.F_SMALL, relief="flat", bg=T.SURFACE,
                  cursor="hand2").pack(side="left", padx=6)
        self.b_run = self._btn(side, "② 인식 시작", self.run, True)
        self.b_run.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(side, text="③ 인식 결과 (클릭하면 그 자리로)", font=T.F_UI_B, bg=T.PANEL, fg=T.NAVY).pack(anchor="w", padx=12, pady=(8, 2))
        tf = tk.Frame(side, bg=T.PANEL)
        tf.pack(fill="both", expand=True, padx=12)
        self.tv = ttk.Treeview(tf, columns=("t", "n", "f", "v"), show="headings", height=12)
        for c, t, w in (("t", "종류", 44), ("n", "부호", 74), ("f", "층", 56), ("v", "값", 130)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="w" if c == "v" else "center", stretch=c == "v")
        ys = ttk.Scrollbar(tf, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", self._res_selected)
        self.tv.tag_configure("ng", foreground=T.NG)
        self.warn_lbl = tk.Label(side, text="", font=T.F_SMALL, bg=T.PANEL, fg=T.ORANGE_D, justify="left",
                                 wraplength=300, anchor="w")
        self.warn_lbl.pack(fill="x", padx=12, pady=4)
        self.b_put = self._btn(side, "④ 표에 넣기", self.put, True)
        self.b_put.pack(fill="x", padx=12, pady=(4, 12))
        self.b_put.config(state="disabled")
        self._refresh_regions()

    def _side_member(self, side):
        name = self.target.get("name", "")
        tk.Label(side, text=f"{M.TYPES[self.mtype]['title']}  {name}", font=T.F_TITLE, bg=T.PANEL, fg=T.NAVY).pack(
            anchor="w", padx=12, pady=(14, 4))
        tk.Label(side, text="이 부재 칸(부호 · 단면 · 값)을 드래그하면\n그 영역만으로 다시 인식합니다.\n\n"
                            "주황 점선 = 지난번 인식한 자리",
                 font=T.F_SMALL, bg=T.PANEL, fg=T.MUTED, justify="left").pack(anchor="w", padx=12)
        self.res_txt = tk.Text(side, height=16, font=(T.FAM, 9), bg="#FBFCFE", relief="flat", padx=8, pady=6,
                               highlightthickness=1, highlightbackground=T.LINE)
        self.res_txt.pack(fill="both", expand=True, padx=12, pady=10)
        self._show_one(None, [])
        f = tk.Frame(side, bg=T.PANEL)
        f.pack(fill="x", padx=12, pady=(0, 12))
        self.b_apply = self._btn(f, "적용", self.apply_one, True)
        self.b_apply.pack(side="left", fill="x", expand=True)
        self.b_apply.config(state="disabled")
        self._btn(f, "닫기", self.destroy).pack(side="left", padx=(6, 0))

    def status(self, s):
        self.st.config(text=s or "")

    # ═════════════════════════════════════════════════════════════
    #  보기 (좌표 · 그리기)
    # ═════════════════════════════════════════════════════════════
    def W2S(self, x, y):
        return (x - self.x0) * self.s, (self.y1 - y) * self.s

    def S2W(self, X, Y):
        return self.x0 + X / self.s, self.y1 - Y / self.s

    def _first_view(self):
        b = self.target.get("bbox")
        if self.mode == "member":
            if b:
                self.sel_box = b
                self.fit(_grow(b, 0.8))
                self.status("지난번 인식한 자리를 띄웠습니다. 다시 인식하려면 부재 칸을 드래그하세요.")
                return
            hits = self.dr.find_text(self.target.get("name", ""))
            if hits:
                t = hits[0]
                w = max(60 * t.h, 1.0)
                self.fit((t.x - w * 0.6, t.y - w * 0.9, t.x + w * 0.6, t.y + w * 0.25))
                self.status(f"도면에서 '{self.target.get('name')}' 글자를 찾았습니다 ({len(hits)}곳). 부재 칸을 드래그하세요.")
                self._mark = (t.x, t.y)
                return
            self.status(f"도면에서 '{self.target.get('name')}' 글자를 찾지 못했습니다 — 직접 찾아 드래그하세요.")
        self.fit()

    def fit(self, box=None):
        x0, y0, x1, y1 = box or self.dr.bounds
        W, H = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        s = min(W / max(x1 - x0, 1e-9), H / max(y1 - y0, 1e-9)) * 0.96
        self.s = s
        self.x0 = (x0 + x1) / 2 - W / 2 / s
        self.y1 = (y0 + y1) / 2 + H / 2 / s
        self._render()

    def zoom_at(self, X, Y, f):
        wx, wy = self.S2W(X, Y)
        self.s *= f
        self.x0 = wx - X / self.s
        self.y1 = wy + Y / self.s
        self.cv.scale("all", X, Y, f, f)
        self._request()

    def zoom_center(self, f):
        self.zoom_at(self.cv.winfo_width() / 2, self.cv.winfo_height() / 2, f)

    def _request(self):
        if self._rq:
            self.after_cancel(self._rq)
        self._rq = self.after(40, self._render)

    def _render(self):
        self._rq = None
        W, H = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        try:
            from PIL import ImageTk
            im = self.dr.render(self.x0, self.y1, self.s, W, H)
            self._ph = ImageTk.PhotoImage(im)
        except Exception as e:                # noqa: BLE001
            self.status(f"그리기 오류: {e}")
            return
        self.cv.delete("all")
        self.img_id = self.cv.create_image(0, 0, anchor="nw", image=self._ph)
        self._overlays()
        b = self.dr.bounds
        fit = min(W / max(b[2] - b[0], 1e-9), H / max(b[3] - b[1], 1e-9)) * 0.96
        self.zoom_lbl.config(text=f"확대 ×{self.s / fit:.1f}")

    def _overlays(self):
        cv = self.cv
        for i, r in enumerate(self.regions):
            c = TYPE_COLOR.get(r["type"], "#FFFFFF")
            X0, Y0 = self.W2S(r["bbox"][0], r["bbox"][3])
            X1, Y1 = self.W2S(r["bbox"][2], r["bbox"][1])
            cv.create_rectangle(X0, Y0, X1, Y1, outline=c, width=4 if i == self.sel_region else 2, tags="ov")
            lab = f" {M.TYPES[r['type']]['title']} {self._reg_no(i)} "
            cv.create_rectangle(X0, Y0, X0 + 9 * len(lab) + 8, Y0 + 20, fill=c, outline="", tags="ov")
            cv.create_text(X0 + 4, Y0 + 10, text=lab, anchor="w", fill="white", font=T.F_UI_B, tags="ov")
        for t, rows in self.results.items():
            for r in rows:
                b = _src_box(r)
                if not b:
                    continue
                X0, Y0 = self.W2S(b[0], b[3])
                X1, Y1 = self.W2S(b[2], b[1])
                ng = bool(M.drawn_issues(r, t))
                cv.create_rectangle(X0, Y0, X1, Y1, outline="#EF4444" if ng else RESULT_COLOR, dash=(4, 3), tags="ov")
                if X1 - X0 > 30:
                    cv.create_text(X0 + 3, Y0 + 2, text=r.get("name", "") + (f" {r.get('floor')}" if t == "column" and r.get("floor") else ""),
                                   anchor="nw", fill="#EF4444" if ng else RESULT_COLOR, font=T.F_SMALL, tags="ov")
        if self.sel_box:
            b = self.sel_box
            X0, Y0 = self.W2S(b[0], b[3])
            X1, Y1 = self.W2S(b[2], b[1])
            cv.create_rectangle(X0, Y0, X1, Y1, outline=T.ORANGE, width=3, dash=(8, 4), tags="ov")
        if self.one_row:
            b = _src_box(self.one_row)
            if b:
                X0, Y0 = self.W2S(b[0], b[3])
                X1, Y1 = self.W2S(b[2], b[1])
                cv.create_rectangle(X0, Y0, X1, Y1, outline="#22C55E", width=3, tags="ov")
        mk = getattr(self, "_mark", None)
        if mk:
            X, Y = self.W2S(*mk)
            cv.create_oval(X - 26, Y - 16, X + 26, Y + 16, outline=T.ORANGE, width=2, tags="ov")

    def _reg_no(self, i):
        t = self.regions[i]["type"]
        return sum(1 for r in self.regions[:i + 1] if r["type"] == t)

    # ═════════════════════════════════════════════════════════════
    #  마우스
    # ═════════════════════════════════════════════════════════════
    def _tool_changed(self):
        self.cv.config(cursor="fleur" if self.tool.get() == "pan" else "crosshair")

    def _motion(self, e):
        x, y = self.S2W(e.x, e.y)
        self.pos_lbl.config(text=f"x {x:,.0f}  y {y:,.0f}")

    def _pan_start(self, e):
        self._pan = (e.x, e.y)

    def _pan_move(self, e):
        px, py = self._pan
        dx, dy = e.x - px, e.y - py
        self._pan = (e.x, e.y)
        self.x0 -= dx / self.s
        self.y1 += dy / self.s
        self.cv.move("all", dx, dy)

    def _b1(self, e):
        if self.tool.get() == "pan":
            self._pan_start(e)
            self._drag = "pan"
            return
        self._drag = (e.x, e.y)
        self.cv.delete("rb")

    def _b1_move(self, e):
        if self._drag == "pan":
            self._pan_move(e)
            return
        if not self._drag:
            return
        x0, y0 = self._drag
        self.cv.delete("rb")
        c = TYPE_COLOR.get(self.tool.get() if self.mode == "regions" else self.mtype, "#FFFFFF")
        self.cv.create_rectangle(x0, y0, e.x, e.y, outline=c, width=2, dash=(6, 3), tags="rb")

    def _b1_up(self, e):
        d = self._drag
        self._drag = None
        self.cv.delete("rb")
        if d == "pan":
            self._request()
            return
        if not d:
            return
        x0, y0 = d
        if abs(e.x - x0) < 6 or abs(e.y - y0) < 6:
            self._click(e.x, e.y)
            return
        wx0, wy1 = self.S2W(min(x0, e.x), min(y0, e.y))
        wx1, wy0 = self.S2W(max(x0, e.x), max(y0, e.y))
        box = (wx0, wy0, wx1, wy1)
        if self.mode == "regions":
            self.regions.append({"type": self.tool.get(), "bbox": [round(v, 3) for v in box]})
            self.sel_region = len(self.regions) - 1
            self._regions_changed()
            self.status(f"{M.TYPES[self.tool.get()]['title']} 영역을 추가했습니다. 더 지정하거나 [② 인식 시작].")
        else:
            self.run_one(box)

    def _cancel_drag(self):
        self._drag = None
        self.cv.delete("rb")

    def _click(self, X, Y):
        """작은 클릭: 영역 / 결과 칸 고르기"""
        x, y = self.S2W(X, Y)
        if self.mode != "regions":
            return
        for t, rows in self.results.items():
            for k, r in enumerate(rows):
                b = _src_box(r)
                if b and b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                    iid = f"{t}:{k}"
                    if self.tv.exists(iid):
                        self.tv.selection_set(iid)
                        self.tv.see(iid)
                    return
        for i in range(len(self.regions) - 1, -1, -1):
            b = self.regions[i]["bbox"]
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                self.sel_region = i
                self.reg_lb.selection_clear(0, "end")
                self.reg_lb.selection_set(i)
                self._overlays_refresh()
                return

    def _overlays_refresh(self):
        self.cv.delete("ov")
        self._overlays()

    # ═════════════════════════════════════════════════════════════
    #  영역
    # ═════════════════════════════════════════════════════════════
    def _refresh_regions(self):
        if not hasattr(self, "reg_lb"):
            return
        self.reg_lb.delete(0, "end")
        for i, r in enumerate(self.regions):
            b = r["bbox"]
            self.reg_lb.insert("end", f"  ■ {M.TYPES[r['type']]['title']} {self._reg_no(i)}    {b[2] - b[0]:,.0f} × {b[3] - b[1]:,.0f}")
            self.reg_lb.itemconfig(i, fg=TYPE_COLOR.get(r["type"], T.INK))
        if self.sel_region is not None and self.sel_region < len(self.regions):
            self.reg_lb.selection_set(self.sel_region)

    def _regions_changed(self):
        self._refresh_regions()
        self._overlays_refresh()
        try:
            self.on_regions([dict(r) for r in self.regions])
        except Exception:                     # noqa: BLE001
            pass

    def _reg_selected(self, e=None):
        sel = self.reg_lb.curselection()
        if not sel:
            return
        self.sel_region = sel[0]
        self.fit(_grow(self.regions[sel[0]]["bbox"], 0.1))

    def delete_region(self):
        if self.mode != "regions" or self.sel_region is None or self.sel_region >= len(self.regions):
            return
        del self.regions[self.sel_region]
        self.sel_region = None
        self._regions_changed()

    def clear_regions(self):
        if self.regions and messagebox.askyesno("영역", "인식 영역을 모두 지울까요?", parent=self):
            self.regions.clear()
            self.sel_region = None
            self._regions_changed()

    # ═════════════════════════════════════════════════════════════
    #  인식
    # ═════════════════════════════════════════════════════════════
    def run(self):
        if not self.regions:
            messagebox.showinfo("인식", "먼저 위에서 종류(보·기둥…)를 고르고 도면을 드래그해 영역을 지정하세요.", parent=self)
            return
        from . import dialogs as D
        from .recognize import recognize
        regs = [dict(r) for r in self.regions]

        def work(log):
            res, warn = {}, []
            for i, r in enumerate(regs):
                log(f"{M.TYPES[r['type']]['title']} 영역 {i + 1}/{len(regs)} 인식 중…")
                rows, w = recognize(self.dr, r["type"], tuple(r["bbox"]), log)
                res.setdefault(r["type"], []).extend(rows)
                warn += w
            for t in list(res):                   # 겹친 영역에서 두 번 읽은 부재 정리
                seen, out = set(), []
                for r in res[t]:
                    k = (r.get("name"), r.get("floor"), r.get("src"))
                    if k not in seen:
                        seen.add(k)
                        out.append(r)
                res[t] = out
            return res, warn
        try:
            self.results, self.warn = D.run_task(self, "영역 인식 중…", work)
        except Exception as e:                # noqa: BLE001
            messagebox.showerror("인식", f"인식하지 못했습니다.\n{e}", parent=self)
            return
        self._fill_results()
        n = sum(len(v) for v in self.results.values())
        self.b_put.config(state="normal" if n else "disabled")
        self.status(f"인식한 부재 {n}개 — 노란 점선 = 인식한 칸, 빨강 = 그림과 글자가 다름. 확인 후 [④ 표에 넣기].")
        self._overlays_refresh()

    def _fill_results(self):
        self.tv.delete(*self.tv.get_children())
        for t, rows in self.results.items():
            for k, r in enumerate(rows):
                self.tv.insert("", "end", iid=f"{t}:{k}", values=(M.TYPES[t]["title"], r.get("name", ""), r.get("floor", ""),
                                                                  _summary(t, r)),
                               tags=("ng",) if M.drawn_issues(r, t) else ())
        nw = len(self.warn)
        self.warn_lbl.config(text=("확인할 점 " + str(nw) + "개: " + " / ".join(self.warn[:4]) + (" …" if nw > 4 else "")) if nw else "")

    def _res_selected(self, e=None):
        sel = self.tv.selection()
        if not sel:
            return
        t, k = sel[0].split(":")
        r = self.results[t][int(k)]
        b = _src_box(r)
        if b:
            self.sel_box = b
            self.fit(_grow(b, 0.5))

    def put(self):
        if not any(self.results.values()):
            return
        try:
            ok = self.on_apply(self.results, self.warn)
        except Exception as e:                # noqa: BLE001
            messagebox.showerror("표에 넣기", str(e), parent=self)
            return
        if ok:
            self.destroy()

    # ── 부재 모드 ─────────────────────────────────────────────────
    def run_one(self, box):
        from . import dialogs as D
        from .recognize import recognize_one
        try:
            row, warn = D.run_task(self, "영역 인식 중…",
                                   lambda log: recognize_one(self.dr, self.mtype, box, self.target.get("name", ""), log))
        except Exception as e:                # noqa: BLE001
            messagebox.showerror("인식", f"인식하지 못했습니다.\n{e}", parent=self)
            return
        self.one_row = row
        self._show_one(row, warn)
        self.b_apply.config(state="normal" if row else "disabled")
        self._overlays_refresh()

    def _show_one(self, row, warn):
        t = self.res_txt
        t.config(state="normal")
        t.delete("1.0", "end")
        if row is None:
            t.insert("end", "아직 인식하지 않았습니다.\n" + ("\n".join("· " + w for w in warn) if warn else ""))
        else:
            for c in M.data_cols(self.mtype):
                if M.disabled(self.mtype, row, c.key):
                    continue
                v = row.get(c.key, "")
                if v:
                    t.insert("end", f"{c.full_title:<14} {v}\n")
            chk = M.drawn_label(row, self.mtype)
            if chk:
                t.insert("end", f"\n그림 대조: {chk}\n")
            if warn:
                t.insert("end", "\n" + "\n".join("· " + w for w in warn))
            want = self.target.get("name", "")
            if want and row.get("name") != want:
                t.insert("end", f"\n※ 인식한 부호 '{row.get('name')}' 가 행 부호 '{want}' 와 다릅니다.")
        t.config(state="disabled")

    def apply_one(self):
        if not self.one_row:
            return
        try:
            ok = self.on_apply(self.one_row, [])
        except Exception as e:                # noqa: BLE001
            messagebox.showerror("적용", str(e), parent=self)
            return
        if ok is not False:
            self.destroy()


def _grow(b, f):
    x0, y0, x1, y1 = b
    w, h = x1 - x0, y1 - y0
    return (x0 - w * f, y0 - h * f, x1 + w * f, y1 + h * f)


def _src_box(r):
    from .dxf_read import parse_src
    s = parse_src(r.get("src", ""))
    return s[2] if s else None


def _summary(t, r):
    if t == "beam":
        z = [r.get(p + k, "") for p in ("e_", "m_") for k in ("top", "bot")]
        return f"{r.get('b', '')}×{r.get('h', '')}  " + " / ".join(v for v in z if v)
    if t == "column":
        return f"{r.get('b', '')}×{r.get('h', '')}  {r.get('main', '')}  {r.get('hoop_m', '')}"
    if t == "wall":
        return f"t{r.get('t', '')}  {r.get('vert', '')} / {r.get('horz', '')}"
    return f"t{r.get('t', '')}  {r.get('x_te', '')}"
