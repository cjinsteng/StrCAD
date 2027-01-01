"""BDOI 새 조사 도면 › PDF 열기 창 — 단일장 / 여러장 · 선택 장 미리보기(쪽 그림) · 도면 종류·층

· 단일장 : 쪽 번호 (미리보기에서 클릭해도 됨) + 도면 종류 + 층/종류
· 여러장 : 쪽 '1-6,8' (미리보기에서 Ctrl·Shift 로 여러 장) + 도면 종류 — 층/종류는 Works 에 '[미정] n쪽' 으로 등록
글자·선 분석 없이 원본 그대로(쪽 그림) 넣음 → 축·부재 분석은 나중에.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

from cad_analysis import theme as TH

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


class PageGrid(ttk.Frame):
    """PDF 쪽 그림 목록 (3열) — 클릭 = 고르기, multi() 가 참이면 Ctrl = 더하기·빼기, Shift = 범위.
    tags = {쪽: '위치도'} 처럼 번호 옆에 작은 글 · locate = 쪽 → (PDF 경로, 그 PDF 안의 쪽) — PDF 여러 개를 이어 볼 때
    rot = {쪽: 시계 방향 각도} — 아래 [⟲ ⟳ 180°] 로 고른 쪽을 돌린 것 (넣을 때 그 방향으로)"""
    TW, TH_, GAP, COLS = 104, 78, 10, 3

    def __init__(self, master, path, n, on_change=None, multi=lambda: False, height=470, title="페이지", tags=None, locate=None):
        super().__init__(master)
        self.path, self.n, self.on_change, self.multi, self.tags = path, n, on_change, multi, dict(tags or {})
        self.sel, self.anchor, self.thumbs = [0], 0, {}
        self.locate = locate or (lambda i: (self.path, i))
        self.rot = {}
        self._docs, self._job, self.on = {}, None, False
        hd = ttk.Frame(self)
        hd.pack(fill="x")
        tk.Label(hd, text=title, fg="#E0452B", bg=TH.SURFACE, font=TH.FONT_B).pack(side="left")
        self.hint = ttk.Label(hd, text="", foreground=TH.MUTED, font=TH.FONT_S)
        self.hint.pack(side="left", padx=8)
        cw = self.COLS * (self.TW + self.GAP) + self.GAP
        rb = ttk.Frame(self)
        rb.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Label(rb, text="고른 쪽 돌리기", foreground=TH.MUTED).pack(side="left", padx=(0, 6))
        for t, d in (("⟲ 90°", 270), ("⟳ 90°", 90), ("180°", 180)):
            ttk.Button(rb, text=t, width=7, command=lambda d=d: self.turn(d)).pack(side="left", padx=(0, 4))
        box = tk.Frame(self, bg="white", highlightthickness=1, highlightbackground=TH.LINE)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.cv = tk.Canvas(box, width=cw, height=height, bg="white", highlightthickness=0)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=ys.set)
        self.cv.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.cv.bind("<Button-4>", lambda e: self.cv.yview_scroll(-1, "units"))
        self.cv.bind("<Button-5>", lambda e: self.cv.yview_scroll(1, "units"))
        self.bind("<Destroy>", lambda e: self.stop() if e.widget is self else None)

    def start(self):
        self.on = True
        self.layout()
        if self._job is None and len(self.thumbs) < self.n:
            self._job = self.after(30, self._render_next)

    def stop(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:       # noqa: BLE001
                pass
            self._job = None
        for d in self._docs.values():
            try:
                d.close()
            except Exception:       # noqa: BLE001
                pass
        self._docs = {}

    def _cell(self, i):
        r, c = divmod(i, self.COLS)
        return self.GAP + c * (self.TW + self.GAP), self.GAP + r * (self.TH_ + 30)

    def layout(self):
        self.cv.delete("all")
        for i in range(self.n):
            x, y = self._cell(i)
            self.cv.create_rectangle(x, y, x + self.TW, y + self.TH_, outline=TH.LINE2, fill=TH.SOFT)
            if self.thumbs.get(i) is not None:
                self.cv.create_image(x + self.TW / 2, y + self.TH_ / 2, image=self.thumbs[i], tags=("img",))
            self.cv.create_text(x + self.TW / 2, y + self.TH_ + 11, text=str(i + 1), fill=TH.MUTED, font=TH.FONT, tags=(f"n{i}",))
            if self.tags.get(i):
                self.cv.create_text(x + self.TW, y + self.TH_ + 11, anchor="e", text=self.tags[i], fill="#2563EB", font=TH.FONT_S)
        rows = (self.n + self.COLS - 1) // self.COLS
        self.cv.configure(scrollregion=(0, 0, self.COLS * (self.TW + self.GAP) + self.GAP, self.GAP + rows * (self.TH_ + 30)))
        self.draw_sel()

    def set_tags(self, tags):
        self.tags = dict(tags or {})
        if self.on:
            self.layout()

    def extend(self, n, tags):
        """뒤에 쪽이 더 붙음 (PDF 추가) — 이미 그린 쪽 그림은 그대로"""
        self.n, self.tags = n, dict(tags or {})
        self.start()

    def turn(self, deg):
        """고른 쪽을 시계 방향으로 deg 돌림 (그림만 다시 그림 — 실제로 돌리는 것은 넣을 때)"""
        for i in self.sel:
            r = (self.rot.get(i, 0) + deg) % 360
            self.rot.pop(i, None)
            if r:
                self.rot[i] = r
            self.thumbs.pop(i, None)
        self.start()

    def _render_next(self):
        self._job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        todo = [i for i in range(self.n) if i not in self.thumbs]
        if not todo:
            self.stop()
            return
        i = todo[0]
        try:
            from PIL import ImageTk
            from cad_analysis.recog import pdf_plan as PD
            path, p = self.locate(i)
            if path not in self._docs:
                self._docs[path] = PD._doc(path)
            pg = self._docs[path][p]
            w, h = pg.get_size()
            rot = self.rot.get(i, 0)
            if rot % 180:
                w, h = h, w
            k = min((self.TW - 6) / w, (self.TH_ - 6) / h)
            img = pg.render(scale=k * 4, rotation=rot, fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")      # 크게 그려 줄이기 (가는 선이 까맣게 뭉치지 않게)
            from PIL import Image
            img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
            self.thumbs[i] = ImageTk.PhotoImage(img, master=self)
            x, y = self._cell(i)
            self.cv.create_image(x + self.TW / 2, y + self.TH_ / 2, image=self.thumbs[i], tags=("img",))
            self.cv.tag_raise("sel")
            for k in self.sel:                         # 고른 쪽 번호가 빨간 칸에 가려지지 않게
                self.cv.tag_raise(f"n{k}")
        except Exception:       # noqa: BLE001
            self.thumbs[i] = None
        self._job = self.after(10, self._render_next)

    def set_sel(self, sel, scroll=False):
        self.sel = sorted(set(sel))
        if self.sel:
            self.anchor = self.sel[0]
        self.draw_sel(scroll)

    def draw_sel(self, scroll=False):
        if not self.on:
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
            self.cv.yview_moveto(max(0.0, (self.sel[0] // self.COLS - 1) / rows))

    def index_at(self, x, y):
        c = int((x - self.GAP / 2) // (self.TW + self.GAP))
        r = int((y - self.GAP / 2) // (self.TH_ + 30))
        if not (0 <= c < self.COLS) or r < 0:
            return None
        i = r * self.COLS + c
        return i if i < self.n else None

    def _click(self, e):
        i = self.index_at(self.cv.canvasx(e.x), self.cv.canvasy(e.y))
        if i is None:
            return
        self.pick(i, bool(e.state & 0x4), bool(e.state & 0x1))

    def pick(self, i, ctrl=False, shift=False):
        multi = self.multi()
        if multi and shift:
            a, b = sorted((self.anchor, i))
            rng = set(range(a, b + 1))
            self.sel = sorted(rng | set(self.sel)) if ctrl else sorted(rng)
        elif multi and ctrl:
            self.sel = sorted(set(self.sel) ^ {i}) or [i]
            self.anchor = i
        else:
            self.sel, self.anchor = [i], i
        self.draw_sel()
        if self.on_change:
            self.on_change(list(self.sel))


class PdfOpenDialog(tk.Toplevel):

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
        self.pv_btn = ttk.Button(f, text="선택 장 미리보기 · 돌리기 ▸", command=self.toggle_preview)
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
        self.multi_note = ttk.Label(f, text="층/종류는 Works › 도면보기 에 '[미정] n쪽' 으로 등록됩니다.\n"
                                            "Works 에서 [미정] 을 더블클릭하면 이름을 바꿀 수 있습니다.",
                                    foreground=TH.MUTED, font=TH.FONT_S, justify="left")
        b = ttk.Frame(f)
        b.grid(row=10, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(b, text="취소", command=self.close).pack(side="right")
        ttk.Button(b, text="열기", style="Accent.TButton", width=10, command=self._ok).pack(side="right", padx=6)
        # 미리보기 (오른쪽 — 처음엔 숨김)
        self.pv = PageGrid(self, path, self.n, on_change=self._grid_pick, multi=lambda: self.mode.get() == "multi")
        self.pv.configure(padding=(0, 16, 16, 16))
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
        self.pv.hint.config(text="Ctrl·Shift + 클릭 = 여러 장" if multi else "클릭 = 그 쪽 고르기")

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
            from cad_analysis.recog.pdf_plan import paper_name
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
            self.pv.start()
            self.pv.set_sel(self.sel, scroll=True)
        else:
            self.pv.grid_remove()
            self.pv.on = False
            self.pv_btn.config(text="선택 장 미리보기 · 돌리기 ▸")

    def _draw_sel(self, scroll=False):
        if self.pv_on:
            self.pv.set_sel(self.sel, scroll)

    def _cell(self, i):
        return self.pv._cell(i)

    def _click(self, e):                       # (시험용) 미리보기 좌표 클릭
        i = self.pv.index_at(e.x, e.y)
        if i is not None:
            self.pv.pick(i, bool(e.state & 0x4), bool(e.state & 0x1))

    def _grid_pick(self, sel):
        self.sel = list(sel)
        if self.mode.get() == "multi":
            self.pages.set(format_pages(self.sel))
        else:
            self.page.set(self.sel[0] + 1)
        self._paper()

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
             "story": "" if multi else self.sv.get(), "multi": multi, "rot": dict(self.pv.rot)}
        self.close()
        self.on_ok(o)

    def close(self):
        self.pv.stop()
        try:
            self.grab_release()
        except Exception:       # noqa: BLE001
            pass
        self.destroy()
