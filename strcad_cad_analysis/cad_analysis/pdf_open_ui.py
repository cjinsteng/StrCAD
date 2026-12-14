"""BDOI 새 조사 도면 › PDF 열기 창 — 단일장 / 여러장 · 선택 장 미리보기(쪽 그림) · 도면 종류·층

· 단일장 : 쪽 번호 (미리보기에서 클릭해도 됨) + 도면 종류 + 층/종류
· 여러장 : 쪽 '1-6,8' (미리보기에서 Ctrl·Shift 로 여러 장) + 도면 종류 — 층/종류는 Works 에 '[미정] n쪽' 으로 등록
글자·선 분석 없이 원본 그대로(쪽 그림) 넣음 → 축·부재 분석은 나중에.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

from . import theme as TH

SCALES = ("50", "100", "150", "200", "250", "300", "400", "500", "600")


def parse_pages(text, n):
    """'1-6,8' → [0,1,2,3,4,5,7] (0부터, 겹침 없이, 순서대로) · 범위 밖은 버림"""
    out = set()
    for part in str(text or "").replace(" ", "").replace("~", "-").split(","):
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                a, b = int(a or 1), int(b or n)
                if a > b:
                    a, b = b, a
                out.update(range(a, b + 1))
            else:
                out.add(int(part))
        except ValueError:
            continue
    return [p - 1 for p in sorted(out) if 1 <= p <= n]


def format_pages(pages):
    """[0,1,2,3,4,5,7] → '1-6,8'"""
    ps = sorted({p + 1 for p in pages})
    out, i = [], 0
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1] == ps[j] + 1:
            j += 1
        out.append(str(ps[i]) if i == j else f"{ps[i]}-{ps[j]}")
        i = j + 1
    return ",".join(out)


class PdfOpenDialog(tk.Toplevel):
    TW, TH_, GAP, COLS = 104, 78, 10, 3                 # 미리보기 칸 (그림 가로·세로, 간격, 열 수)

    def __init__(self, master, path, sizes, on_ok, types, levels, add_type=None, add_story=None,
                 cur_type="", cur_story="", scale="100"):
        super().__init__(master)
        self.title("PDF 도면 열기")
        self.transient(master)
        self.resizable(False, False)
        self.configure(bg=TH.SURFACE)
        self.path, self.sizes, self.n, self.on_ok = path, sizes, len(sizes), on_ok
        self.levels, self.add_type_cb, self.add_story_cb = levels, add_type, add_story
        self.sel = [0]                                 # 고른 쪽 (0부터)
        self.anchor = 0
        self.thumbs = {}                               # 쪽 → PhotoImage
        self._doc = None
        self._job = None
        self.pv_on = False

        f = ttk.Frame(self, padding=16)
        f.grid(row=0, column=0, sticky="n")
        self.form = f
        ttk.Label(f, text=os.path.basename(path), font=TH.FONT_B).grid(row=0, column=0, columnspan=4, sticky="w")
        # 단일장 · 여러장
        self.mode = tk.StringVar(value="one")
        mf = ttk.Frame(f)
        mf.grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 6))
        for v, t in (("one", "단일장"), ("multi", "여러장")):
            ttk.Radiobutton(mf, text=t, value=v, variable=self.mode, style="Toolbutton", width=10,
                            command=self._mode).pack(side="left", padx=(0, 2))
        # 쪽
        ttk.Label(f, text="쪽").grid(row=2, column=0, sticky="w", pady=4)
        self.page = tk.IntVar(value=1)
        self.pages = tk.StringVar(value="1")
        self.sp = ttk.Spinbox(f, from_=1, to=max(1, self.n), textvariable=self.page, width=8, command=self._spin)
        self.sp.bind("<KeyRelease>", lambda e: self._spin())
        self.ent = ttk.Entry(f, textvariable=self.pages, width=12)
        self.ent.bind("<KeyRelease>", lambda e: self._typed())
        self.sp.grid(row=2, column=1, sticky="w")
        ttk.Label(f, text=f"/ {self.n} 쪽", foreground=TH.MUTED).grid(row=2, column=2, sticky="w", padx=6)
        self.paper_lbl = ttk.Label(f, text="", foreground=TH.MUTED)
        self.paper_lbl.grid(row=2, column=3, sticky="w")
        # 축척
        ttk.Label(f, text="축척 1/").grid(row=3, column=0, sticky="w", pady=4)
        self.scale = tk.StringVar(value=str(scale))
        ttk.Combobox(f, textvariable=self.scale, values=SCALES, width=7).grid(row=3, column=1, sticky="w")
        ttk.Label(f, text="(도면에 적힌 축척)", foreground=TH.MUTED).grid(row=3, column=2, columnspan=2, sticky="w", padx=6)
        self.pv_btn = ttk.Button(f, text="선택 장 미리보기 ▸", command=self.toggle_preview)
        self.pv_btn.grid(row=4, column=1, columnspan=3, sticky="ew", pady=(6, 2))
        ttk.Label(f, text="글자·선 분석 없이 원본 그대로 넣습니다 (축·부재 분석은 나중에)",
                  foreground=TH.MUTED, font=TH.FONT_S).grid(row=5, column=0, columnspan=4, sticky="w", pady=(2, 8))
        # 어디에 넣을까요
        ttk.Label(f, text="이 도면을 어디에 넣을까요?", font=TH.FONT_B).grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 4))
        self.tv, self.sv = tk.StringVar(value=cur_type or (types[0] if types else "")), tk.StringVar(value=cur_story)
        ttk.Label(f, text="도면 종류 :").grid(row=7, column=0, sticky="w")
        self.cbt = ttk.Combobox(f, textvariable=self.tv, state="readonly", width=16, values=list(types))
        self.cbt.grid(row=7, column=1, columnspan=2, sticky="w", padx=(0, 4), pady=3)
        self.cbt.bind("<<ComboboxSelected>>", lambda e: self._fill_lv())
        ttk.Button(f, text="추가", width=5, command=self._add_type).grid(row=7, column=3, sticky="w")
        self.lv_lbl = ttk.Label(f, text="층 / 종류 :")
        self.cbs = ttk.Combobox(f, textvariable=self.sv, state="readonly", width=16)
        self.lv_btn = ttk.Button(f, text="추가", width=5, command=self._add_lv)
        self.multi_note = ttk.Label(f, text="층/종류는 Works › Story 에 '[미정] n쪽' 으로 등록됩니다.\n"
                                            "Works 에서 [미정] 을 더블클릭하면 이름을 바꿀 수 있습니다.",
                                    foreground=TH.MUTED, font=TH.FONT_S, justify="left")
        b = ttk.Frame(f)
        b.grid(row=10, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(b, text="취소", command=self.close).pack(side="right")
        ttk.Button(b, text="열기", style="Accent.TButton", width=10, command=self._ok).pack(side="right", padx=6)
        # 미리보기 (오른쪽 — 처음엔 숨김)
        pv = ttk.Frame(self, padding=(0, 16, 16, 16))
        self.pv = pv
        hd = ttk.Frame(pv)
        hd.pack(fill="x")
        tk.Label(hd, text="페이지", fg="#E0452B", bg=TH.SURFACE, font=TH.FONT_B).pack(side="left")
        self.pv_hint = ttk.Label(hd, text="", foreground=TH.MUTED, font=TH.FONT_S)
        self.pv_hint.pack(side="left", padx=8)
        cw = self.COLS * (self.TW + self.GAP) + self.GAP
        box = tk.Frame(pv, bg="white", highlightthickness=1, highlightbackground=TH.LINE)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.cv = tk.Canvas(box, width=cw, height=470, bg="white", highlightthickness=0)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=ys.set)
        self.cv.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.cv.bind("<Button-4>", lambda e: self.cv.yview_scroll(-1, "units"))
        self.cv.bind("<Button-5>", lambda e: self.cv.yview_scroll(1, "units"))
        self._fill_lv(keep=True)
        self._mode()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.close())
        try:
            self.geometry(f"+{master.winfo_rootx() + 220}+{master.winfo_rooty() + 120}")
        except Exception:       # noqa: BLE001
            pass
        self.grab_set()

    # ------------------------------------------------------------------ 단일장 · 여러장
    def _mode(self):
        multi = self.mode.get() == "multi"
        if multi:
            self.sp.grid_remove()
            self.ent.grid(row=2, column=1, sticky="w")
            self.pages.set(format_pages(self.sel) or "1")
            for w in (self.lv_lbl, self.cbs, self.lv_btn):
                w.grid_remove()
            self.multi_note.grid(row=8, column=0, columnspan=4, sticky="w", pady=(4, 0))
        else:
            self.ent.grid_remove()
            self.sp.grid(row=2, column=1, sticky="w")
            self.sel = [self.sel[0] if self.sel else 0]
            self.page.set(self.sel[0] + 1)
            self.multi_note.grid_remove()
            self.lv_lbl.grid(row=8, column=0, sticky="w")
            self.cbs.grid(row=8, column=1, columnspan=2, sticky="w", padx=(0, 4), pady=3)
            self.lv_btn.grid(row=8, column=3, sticky="w")
        self._paper()
        self._draw_sel()
        self.pv_hint.config(text="Ctrl·Shift + 클릭 = 여러 장" if multi else "클릭 = 그 쪽 고르기")

    def _spin(self):
        try:
            p = int(self.page.get()) - 1
        except (ValueError, tk.TclError):
            return
        if 0 <= p < self.n:
            self.sel = [p]
            self._paper()
            self._draw_sel(scroll=True)

    def _typed(self):
        self.sel = parse_pages(self.pages.get(), self.n)
        self._paper()
        self._draw_sel()

    def _paper(self):
        if not self.sel:
            self.paper_lbl.config(text="")
            return
        try:
            from .pdf_plan import paper_name
            w, h = self.sizes[self.sel[0]]
            t = f"용지 {paper_name(w, h)} ({w:.0f}×{h:.0f}mm)"
            if self.mode.get() == "multi":
                t = f"{len(self.sel)}장 · " + t
            self.paper_lbl.config(text=t)
        except Exception:       # noqa: BLE001
            pass

    # ------------------------------------------------------------------ 도면 종류 · 층
    def _fill_lv(self, keep=False):
        lv = list(self.levels(self.tv.get()) or [])
        self.cbs.config(values=lv)
        if self.sv.get() not in lv:
            self.sv.set(lv[-1] if lv else "")              # 비워 두면 '[미정] n쪽' 으로

    def _add_type(self):
        if not self.add_type_cb:
            return
        r = self.add_type_cb(self)
        if r:
            vals, cur = r
            self.cbt.config(values=list(vals))
            self.tv.set(cur)
            self._fill_lv()

    def _add_lv(self):
        if not self.add_story_cb:
            return
        nm = self.add_story_cb(self.tv.get(), self)
        if nm:
            self._fill_lv()
            self.sv.set(nm)

    # ------------------------------------------------------------------ 미리보기
    def toggle_preview(self):
        self.pv_on = not self.pv_on
        if self.pv_on:
            self.pv.grid(row=0, column=1, sticky="ns")
            self.pv_btn.config(text="◂ 미리보기 닫기")
            self._layout()
            if self._job is None and len(self.thumbs) < self.n:
                self._job = self.after(30, self._render_next)
        else:
            self.pv.grid_remove()
            self.pv_btn.config(text="선택 장 미리보기 ▸")

    def _cell(self, i):
        r, c = divmod(i, self.COLS)
        x = self.GAP + c * (self.TW + self.GAP)
        y = self.GAP + r * (self.TH_ + 30)
        return x, y

    def _layout(self):
        self.cv.delete("all")
        for i in range(self.n):
            x, y = self._cell(i)
            self.cv.create_rectangle(x, y, x + self.TW, y + self.TH_, outline="#C9D0DC", fill="#F3F5F9", tags=("cell", f"c{i}"))
            if i in self.thumbs:
                self.cv.create_image(x + self.TW / 2, y + self.TH_ / 2, image=self.thumbs[i], tags=("img",))
            self.cv.create_text(x + self.TW / 2, y + self.TH_ + 11, text=str(i + 1), fill=TH.MUTED, font=TH.FONT, tags=("num", f"n{i}"))
        rows = (self.n + self.COLS - 1) // self.COLS
        self.cv.configure(scrollregion=(0, 0, self.COLS * (self.TW + self.GAP) + self.GAP, self.GAP + rows * (self.TH_ + 30)))
        self._draw_sel()

    def _render_next(self):
        self._job = None
        if not self.winfo_exists():
            return
        todo = [i for i in range(self.n) if i not in self.thumbs]
        if not todo:
            self._close_doc()
            return
        i = todo[0]
        try:
            from PIL import ImageTk
            from . import pdf_plan as PD
            if self._doc is None:
                self._doc = PD._doc(self.path)
            pg = self._doc[i]
            w, h = pg.get_size()
            k = min((self.TW - 6) / w, (self.TH_ - 6) / h)
            img = pg.render(scale=k, fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
            self.thumbs[i] = ImageTk.PhotoImage(img, master=self)
            x, y = self._cell(i)
            self.cv.create_image(x + self.TW / 2, y + self.TH_ / 2, image=self.thumbs[i], tags=("img",))
            self.cv.tag_raise("sel")
        except Exception:       # noqa: BLE001
            self.thumbs[i] = None
        self._job = self.after(10, self._render_next)

    def _draw_sel(self, scroll=False):
        if not self.pv_on:
            return
        self.cv.delete("sel")
        for i in range(self.n):
            self.cv.itemconfigure(f"n{i}", fill=TH.MUTED, font=TH.FONT)
        for i in self.sel:
            x, y = self._cell(i)
            self.cv.create_rectangle(x - 3, y - 3, x + self.TW + 3, y + self.TH_ + 3, outline="#E0452B", width=2, tags=("sel",))
            cx = x + self.TW / 2
            self.cv.create_rectangle(cx - 9, y + self.TH_ + 3, cx + 9, y + self.TH_ + 19, fill="#E0452B", outline="", tags=("sel",))
            self.cv.itemconfigure(f"n{i}", fill="white", font=TH.FONT_B)
            self.cv.tag_raise(f"n{i}")
        if scroll and self.sel:
            rows = max(1, (self.n + self.COLS - 1) // self.COLS)
            r = self.sel[0] // self.COLS
            self.cv.yview_moveto(max(0.0, (r - 1) / rows))

    def _click(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        c = int((x - self.GAP / 2) // (self.TW + self.GAP))
        r = int((y - self.GAP / 2) // (self.TH_ + 30))
        if not (0 <= c < self.COLS) or r < 0:
            return
        i = r * self.COLS + c
        if i >= self.n:
            return
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        if self.mode.get() == "multi" and shift:
            a, b = sorted((self.anchor, i))
            rng = set(range(a, b + 1))
            self.sel = sorted(rng | set(self.sel)) if ctrl else sorted(rng)
        elif self.mode.get() == "multi" and ctrl:
            self.sel = sorted(set(self.sel) ^ {i}) or [i]
            self.anchor = i
        else:
            self.sel, self.anchor = [i], i
        if self.mode.get() == "multi":
            self.pages.set(format_pages(self.sel))
        else:
            self.page.set(i + 1)
        self._paper()
        self._draw_sel()

    # ------------------------------------------------------------------ 열기 · 닫기
    def _ok(self):
        try:
            sc = float(self.scale.get())
        except ValueError:
            messagebox.showerror("PDF 도면 열기", "축척에 숫자를 넣으세요.", parent=self)
            return
        multi = self.mode.get() == "multi"
        if multi:
            self.sel = parse_pages(self.pages.get(), self.n)
        else:
            self._spin()
        if not self.sel:
            messagebox.showinfo("PDF 도면 열기", "넣을 쪽을 고르세요 (예: 1-6,8).", parent=self)
            return
        if not self.tv.get():
            messagebox.showinfo("PDF 도면 열기", "도면 종류를 고르세요.", parent=self)
            return
        o = {"path": self.path, "pages": list(self.sel), "scale": sc, "type": self.tv.get(),
             "story": "" if multi else self.sv.get(), "multi": multi}
        self.close()
        self.on_ok(o)

    def _close_doc(self):
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:       # noqa: BLE001
                pass
            self._doc = None

    def close(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:       # noqa: BLE001
                pass
            self._job = None
        self._close_doc()
        try:
            self.grab_release()
        except Exception:       # noqa: BLE001
            pass
        self.destroy()
