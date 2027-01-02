"""BDOI 도면 등록 창 — 도면을 처음 넣을 때 한꺼번에, 나중에 더 넣거나 뺄 때도 이 창에서

┌ 왼쪽: Story 설정 ───────────────┬ 오른쪽: 페이지 (PDF 쪽 · DXF 도곽 · 사진) ────────────┐
│ [DXF 열기] [PDF 열기] [사진 열기] │ 작은 그림 + 제목 글자(도면명 칸) · Ctrl+휠/막대 = 크기 │
│ 도면 설정: 구조평면도 건축평면도 … │ 클릭 = 고르기 · Ctrl·Shift = 여러 장                  │
│ 이름 · 레벨 · 층고 · 넣은 도면 · 🔍 │ 끌어서 왼쪽 줄에 놓기 = 등록 (여러 장 = 아래 빈 줄로)   │
│ (🔍 에 마우스 = 오른쪽에 크게)      │ 더블클릭 = 크게 보기                                   │
├──────────────────────────────────┴───────────────────────────────────────────────────┤
│ DXF 도곽 등록 (DXF 를 열면): 도곽 자동 인식 · 편집(새 영역 · 모서리 · 삭제) · 스냅 · [등록] │
│ 인식 안 된 부분 = 아래 작은 그림 (눌러서 넣기)                                           │
└────────────────────────────────────────────────────────────────────────────────────┘
"""
from __future__ import annotations

import os
import threading
import traceback
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.survey import sheet_reg as R

COLS = ("name", "level", "height", "sheet", "view")
HEADS = {"name": "이름", "level": "레벨(m)", "height": "층고(m)", "sheet": "넣은 도면", "view": "도면보기"}
WIDTHS = {"name": 130, "level": 66, "height": 66, "sheet": 150, "view": 92}
DROP_HINT = "← 오른쪽 그림을 끌어다 놓기"


def _pil():
    from PIL import Image, ImageTk
    return Image, ImageTk


class SheetRegWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title(f"도면 등록 — {app.bd_task['name']} / {app.bd_proj['name']}")
        TH.set_icon(self)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W, H = min(1560, sw - 60), min(960, sh - 80)
        self.geometry(f"{W}x{H}+{max(0, (sw - W) // 2)}+{max(0, (sh - H) // 3)}")
        self.minsize(980, 600)
        self.configure(bg=TH.SURFACE)
        self.pool = []                     # 페이지: {src, path, page|rect, title, guess, img(PIL), done:(종류, 층, id)}
        self.sel, self.anchor = set(), None
        self.tsize = int(app.cfg.get("reg_thumb", 160))
        self.pv = None                     # 오른쪽 크게 보기: ("sheet", id, 이름) · ("item", i)
        self._pv_img = {}
        self._tk = []
        self._jobs, self._job_on = [], False
        self._drag = None
        self._reading = None               # PDF 를 읽는 중이면 그만두게 하는 신호
        self.dxf = None
        types = list(app.bd_type_cb.cget("values"))
        self.typ = tk.StringVar(value=app.bd_type.get() if app.bd_type.get() in types else types[0])
        sc = app.cfg.get("pdf_scale", 100)
        self.scale = tk.StringVar(value=str(int(sc)) if float(sc).is_integer() else str(sc))
        self.hide_done = tk.BooleanVar(value=False)
        self._build()
        self.refresh_rows()
        self.after(50, self.draw_pool)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<FocusIn>", lambda e: e.widget is self and self.refresh_rows())
        self.bind("<Escape>", lambda e: self._pv_off())

    # ================================================================== 화면 만들기
    def _build(self):
        self.vp = ttk.PanedWindow(self, orient="vertical")
        self.vp.pack(fill="both", expand=True)
        self.hp = ttk.PanedWindow(self.vp, orient="horizontal")
        self.vp.add(self.hp, weight=3)
        left = ttk.Frame(self.hp, padding=(14, 12, 8, 10))
        right = ttk.Frame(self.hp, padding=(8, 12, 14, 10))
        self.hp.add(left, weight=2)
        self.hp.add(right, weight=3)
        # ---- 왼쪽: Story 설정
        ttk.Label(left, text="Story 설정", font=TH.FONT_L).pack(anchor="w")
        b = ttk.Frame(left)
        b.pack(fill="x", pady=(6, 10))
        for t, c in (("DXF 열기", self.open_dxf), ("PDF 열기", self.open_pdf), ("사진 열기", self.open_photo)):
            ttk.Button(b, text=t, style="Accent.TButton", width=10, command=c).pack(side="left", padx=(0, 6))
        ttk.Label(b, text="축척 1:", foreground=TH.MUTED).pack(side="left", padx=(8, 0))
        ttk.Entry(b, textvariable=self.scale, width=6).pack(side="left")
        ttk.Label(left, text="도면 설정", font=TH.FONT_L).pack(anchor="w")
        self.tabs = ttk.Frame(left)
        self.tabs.pack(fill="x", pady=(6, 8))
        self._paint_tabs()
        st = ttk.Style(self)
        st.configure("Reg.Treeview", rowheight=32, font=TH.FONT_M)
        st.configure("Reg.Treeview.Heading", font=TH.FONT)
        tf = ttk.Frame(left)
        tf.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(tf, columns=COLS, show="headings", style="Reg.Treeview", selectmode="extended")
        for c in COLS:
            self.tv.heading(c, text=HEADS[c])
            self.tv.column(c, width=WIDTHS[c], minwidth=40, anchor="w" if c in ("name", "sheet") else "center",
                           stretch=c == "sheet")
        self.tv.tag_configure("has", foreground=TH.INK, background=TH.OK_BG)        # 도면 있음 = 초록
        self.tv.tag_configure("empty", foreground=TH.WARN, background=TH.NOTE_BG)  # 도면 없음 = 노랑
        self.tv.tag_configure("drop", background=TH.SEL_BG)
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Motion>", self._tv_motion)
        self.tv.bind("<Leave>", lambda e: self._pv_off("sheet"))
        self.tv.bind("<Button-1>", self._tv_click, add="+")
        self.tv.bind("<Double-1>", self._tv_dbl)
        self.tv.bind("<Button-3>", self._tv_menu)
        self.tv.bind("<Delete>", lambda e: self.remove_sheet())
        self.tv.bind("<Alt-Up>", lambda e: self.move_rows(-1) or "break")
        self.tv.bind("<Alt-Down>", lambda e: self.move_rows(1) or "break")
        ttk.Label(left, text="그림을 줄에 끌어다 놓기 = 등록 · 이름·레벨 더블클릭 = 고치기 · 🔍 에 마우스 = 크게 · 오른쪽 클릭 = 메뉴",
                  foreground=TH.MUTED, font=TH.FONT_S, wraplength=520, justify="left").pack(anchor="w", pady=(6, 0))
        bb = ttk.Frame(left)
        bb.pack(fill="x", pady=(8, 0))
        ttk.Button(bb, text="닫기", style="Accent.TButton", width=6, command=self.close).pack(side="right")     # 먼저 놓아 좁아도 안 잘리게
        ttk.Button(bb, text="＋ 층/종류 추가", command=self.add_row).pack(side="left")
        ttk.Button(bb, text="수정", command=self.rename_row).pack(side="left", padx=4)
        ttk.Button(bb, text="도면 빼기", command=self.remove_sheet).pack(side="left")
        ttk.Button(bb, text="줄 삭제", command=self.delete_row).pack(side="left", padx=4)
        ttk.Button(bb, text="▲", width=3, command=lambda: self.move_rows(-1)).pack(side="left", padx=(8, 0))
        ttk.Button(bb, text="▼", width=3, command=lambda: self.move_rows(1)).pack(side="left", padx=2)
        # ---- 오른쪽: 페이지
        hd = ttk.Frame(right)
        hd.pack(fill="x")
        ttk.Label(hd, text="페이지", font=TH.FONT_L, foreground=TH.ACCENT).pack(side="left")
        ttk.Label(hd, text="클릭 = 그 쪽 · Ctrl·Shift = 여러 장 · 끌어서 왼쪽 줄에 놓기 · 더블클릭 = 크게",
                  foreground=TH.MUTED, font=TH.FONT_S).pack(side="left", padx=8)
        hd2 = ttk.Frame(right)
        hd2.pack(fill="x", pady=(4, 4))
        ttk.Label(hd2, text="그림 크기", foreground=TH.MUTED).pack(side="left")
        self.size_sc = ttk.Scale(hd2, from_=90, to=420, value=self.tsize, length=150,
                                 command=lambda v: self._set_size(float(v)))
        self.size_sc.pack(side="left", padx=4)
        ttk.Checkbutton(hd2, text="넣은 것 숨기기", variable=self.hide_done, command=self.draw_pool).pack(side="left", padx=8)
        for t, d in (("180°", 180), ("⟳ 90°", 90), ("⟲ 90°", 270)):                # 고른 쪽 돌리기 (PDF · 사진)
            ttk.Button(hd2, text=t, width=6, command=lambda d=d: self.turn_sel(d)).pack(side="right", padx=(4, 0))
        ttk.Label(hd2, text="돌리기", foreground=TH.MUTED).pack(side="right")
        hd3 = ttk.Frame(right)                           # 버튼이 많아 좁은 화면에서 잘리던 것 → 두 줄로
        hd3.pack(fill="x", pady=(0, 6))
        ttk.Button(hd3, text="제목으로 자동 넣기", style="Accent.TButton", command=self.auto_assign).pack(side="left")
        ttk.Button(hd3, text="모두 선택", command=self.select_all).pack(side="left", padx=4)
        ttk.Button(hd3, text="목록 비우기", command=self.clear_pool).pack(side="left")
        pf = ttk.Frame(right)
        pf.pack(fill="both", expand=True)
        self.pc = tk.Canvas(pf, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE)
        psb = ttk.Scrollbar(pf, orient="vertical", command=self.pc.yview)
        self.pc.configure(yscrollcommand=psb.set)
        self.pc.pack(side="left", fill="both", expand=True)
        psb.pack(side="left", fill="y")
        self.pc.bind("<Configure>", lambda e: self.draw_pool())
        self.pc.bind("<ButtonPress-1>", self._p_press)
        self.pc.bind("<B1-Motion>", self._p_drag)
        self.pc.bind("<ButtonRelease-1>", self._p_release)
        self.pc.bind("<Double-1>", self._p_dbl)
        self.pc.bind("<Button-3>", self._p_menu)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.pc.bind(ev, self._p_wheel)
        self.msg = ttk.Label(right, text="", foreground=TH.NAVY_3)
        self.msg.pack(anchor="w", pady=(4, 0))
        # ---- 아래: DXF 도곽 등록 (DXF 를 열면 나옴)
        self.dp = ttk.Frame(self.vp, padding=(14, 6, 14, 10))
        self._build_dxf_panel(self.dp)

    def _paint_tabs(self):
        for c in self.tabs.winfo_children():
            c.destroy()
        self._tab_btn = {}
        for t in self.app.bd_type_cb.cget("values"):
            b = ttk.Radiobutton(self.tabs, text=t, value=t, variable=self.typ, style="Toolbutton", command=self.refresh_rows)
            b.pack(side="left", padx=(0, 4), ipadx=6, ipady=3)
            self._tab_btn[t] = b
        ttk.Button(self.tabs, text="+추가", width=6, command=self.add_type).pack(side="left", padx=(6, 0))

    def status(self, t):
        try:
            self.msg.config(text=t)
        except tk.TclError:
            pass

    def _bg(self, work, done, msg=""):
        """작업 스레드 → 끝나면 done (창 안에서만 — 본 화면은 그대로 쓸 수 있게)"""
        self.status("⏳ " + msg if msg else "")
        box = {}

        def run():
            try:
                box["v"] = work()
            except Exception as e:      # noqa: BLE001
                box["e"], box["tb"] = e, traceback.format_exc()
        th = threading.Thread(target=run, daemon=True)
        th.start()

        def poll():
            if not self.winfo_exists():
                return
            if th.is_alive():
                self.after(80, poll)
                return
            if "e" in box:
                self.app.log(box["tb"])
                self.status("")
                messagebox.showerror("도면 등록", str(box["e"]), parent=self)
                if self._job_on:
                    self._job_on = False
                    self._next_job()
                return
            done(box["v"])
        self.after(80, poll)

    # ================================================================== 왼쪽: 층/종류 목록
    def _info(self):
        return self.app._pinfo()

    def refresh_rows(self):
        if not self.winfo_exists():
            return
        t = self.typ.get()
        info = self._info()
        names = self.app._bd_levels(t, info)
        if t in ("구조평면도", "건축평면도") and not (info.get("bdoi_order") or {}).get(t):   # 정한 순서 없으면 위층부터
            names = sorted(names, key=lambda n: (R.story_rank(n) is None, -(R.story_rank(n) or 0)))
        sts = {r.get("name"): r for r in info.get("stories", [])} if t == "구조평면도" else {}
        lv = sorted(((float(r.get("level") or 0), n) for n, r in sts.items()), reverse=True)
        above = {}
        for k, (l, n) in enumerate(lv):
            if k > 0:
                above[n] = lv[k - 1][0] - l
        sel = set(self.tv.selection())
        self.tv.delete(*self.tv.get_children())
        self.rows = []
        for k, nm in enumerate(names):
            aid = self.app._bd_sheet_of(t, nm, info)
            sname = ""
            if aid is not None:
                try:
                    m = db.meta(aid)
                    sname = (m[0] if m else "") or ""
                except Exception:       # noqa: BLE001
                    sname = ""
                sname = sname or f"{nm} {t}"
            r = sts.get(nm)
            lvl = f"{float(r.get('level') or 0):.2f}" if r else "-"
            hgt = f"{above[nm]:.2f}" if nm in above else ("-" if not r else "")
            iid = f"r{k}"
            self.rows.append((iid, nm, aid))
            self.tv.insert("", "end", iid=iid, values=(nm, lvl, hgt, f"✓ {sname}" if aid is not None else DROP_HINT,
                                                       "🔍 도면보기" if aid is not None else ""),
                           tags=("has",) if aid is not None else ("empty",))
        self.tv["displaycolumns"] = COLS if t == "구조평면도" else ("name", "sheet", "view")
        for tt, b in getattr(self, "_tab_btn", {}).items():     # 탭 = 넣은 도면 수 / 줄 수
            try:
                ns = self.app._bd_levels(tt, info)
                nh = sum(1 for n in ns if self.app._bd_sheet_of(tt, n, info) is not None)
                b.config(text=f"{tt}  {nh}/{len(ns)}" if ns else tt)
            except tk.TclError:
                pass
        for c in COLS:                                      # 탭을 바꿀 때 넓어진 칸이 남아 '도면보기' 가 밀리지 않게
            self.tv.column(c, width=WIDTHS[c])
        keep = [i for i in sel if self.tv.exists(i)]
        if keep:
            self.tv.selection_set(keep)

    def _row(self, iid):
        return next((r for r in self.rows if r[0] == iid), None)

    def _col(self, x):
        c = self.tv.identify_column(x)
        dc = self.tv["displaycolumns"]
        dc = COLS if not dc or dc[0] == "#all" else dc
        try:
            return dc[int(c[1:]) - 1]
        except (ValueError, IndexError):
            return None

    def _tv_motion(self, e):
        if self._drag:
            return
        iid, col = self.tv.identify_row(e.y), self._col(e.x)
        r = self._row(iid) if iid else None
        if r and r[2] is not None and col == "view":
            self.tv.configure(cursor="hand2")
            self.show_sheet(r[2], f"{r[1]} · {self.typ.get()}")
        else:
            self.tv.configure(cursor="")
            self._pv_off("sheet")

    def _tv_click(self, e):
        iid, col = self.tv.identify_row(e.y), self._col(e.x)
        r = self._row(iid) if iid else None
        if r and r[2] is not None and col == "view":
            self.open_sheet(r[2])
            return "break"
        return None

    def _tv_dbl(self, e):
        iid, col = self.tv.identify_row(e.y), self._col(e.x)
        r = self._row(iid) if iid else None
        if not r:
            return "break"
        if col == "level" and self.typ.get() == "구조평면도":
            self._edit_level(iid, r[1])
        elif col in ("name", "height", "level"):
            self.rename_row(r[1])
        elif col == "sheet" and r[2] is not None:
            self.open_sheet(r[2])
        return "break"

    def _tv_menu(self, e):
        iid = self.tv.identify_row(e.y)
        if not iid:
            return
        if iid not in self.tv.selection():
            self.tv.selection_set(iid)
        r = self._row(iid)
        m = tk.Menu(self, tearoff=0)
        if r[2] is not None:
            m.add_command(label="📂  본 화면에서 열기", command=lambda: self.open_sheet(r[2]))
        m.add_command(label="✎  이름 바꾸기", command=lambda: self.rename_row(r[1]))
        if self.typ.get() == "구조평면도":
            m.add_command(label="↕  레벨 고치기", command=lambda: self._edit_level(iid, r[1]))
        m.add_separator()
        if r[2] is not None:
            m.add_command(label="🗑  도면 빼기 (이 줄의 도면 지우기)", command=self.remove_sheet)
        m.add_command(label="－  줄 삭제 (도면이 없는 층/종류)", command=self.delete_row)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _sel_rows(self):
        return [self._row(i) for i in self.tv.selection() if self._row(i)]

    def add_type(self):
        self.app.bd_add_type(master=self)
        self._paint_tabs()
        if self.app.bd_type.get() in self.app.bd_type_cb.cget("values"):
            self.typ.set(self.app.bd_type.get())
        self.refresh_rows()

    def add_row(self):
        nm = self.app.bd_add_story(self.typ.get(), master=self)
        self.refresh_rows()
        if nm:
            r = next((x for x in self.rows if x[1] == nm), None)
            if r:
                self.tv.selection_set(r[0])
                self.tv.see(r[0])

    def rename_row(self, old=None):
        if old is None:
            rs = self._sel_rows()
            if not rs:
                messagebox.showinfo("수정", "고칠 줄을 고르세요.", parent=self)
                return
            old = rs[0][1]
        w = self.app.bd_rename_story(self.typ.get(), old)
        if w is not None:
            try:
                w.transient(self)
                w.geometry(f"+{self.winfo_rootx() + 120}+{self.winfo_rooty() + 160}")
                w.lift()
                self.wait_window(w)
            except tk.TclError:
                pass
        self.refresh_rows()

    def _edit_level(self, iid, name):
        bb = self.tv.bbox(iid, "level")
        if not bb:
            return
        info = self._info()
        r = next((x for x in info.get("stories", []) if x.get("name") == name), None)
        v = tk.StringVar(value=f"{float(r.get('level') or 0):g}" if r else "0")
        ent = tk.Entry(self.tv, textvariable=v, font=TH.FONT_M, justify="center", relief="solid", bd=1)
        ent.place(x=bb[0], y=bb[1], width=bb[2], height=bb[3])
        ent.focus_set()
        ent.select_range(0, "end")
        done = {"v": False}

        def fin(save):
            if done["v"]:
                return
            done["v"] = True
            ent.destroy()
            if not save:
                return
            try:
                lv = float(v.get())
            except ValueError:
                return
            info = self._info()
            sts = info.setdefault("stories", [])
            st = next((x for x in sts if x.get("name") == name), None)
            if st is None:                              # 추가한 층(레벨 없음) → Story 층으로
                own = (info.get("bdoi_levels") or {}).get("구조평면도", [])
                if name in own:
                    own.remove(name)
                aid = self.app._bd_sheet_of("구조평면도", name, info)
                st = {"name": name, "level": lv, "diaphragm": True, "drawing": aid, "drawing_name": "", "grid": False}
                sts.append(st)
            st["level"] = lv
            self.app._pinfo_save(info)
            self.app._bd_fill_stories()
            self.app._works_fill()
            self.refresh_rows()
        ent.bind("<Return>", lambda e: fin(True))
        ent.bind("<Escape>", lambda e: fin(False))
        ent.bind("<FocusOut>", lambda e: fin(True))

    def move_rows(self, d):
        """고른 줄을 위(-1)/아래(+1)로 — 순서는 프로젝트에 기억 (본 화면 층 목록 · 작업 트리도 이 순서)"""
        rs = self._sel_rows()
        if not rs:
            return
        names = [r[1] for r in self.rows]
        pick = [r[1] for r in rs]
        idx = sorted(names.index(n) for n in pick)
        if (d < 0 and idx[0] == 0) or (d > 0 and idx[-1] == len(names) - 1):
            return
        for k in (idx if d < 0 else reversed(idx)):
            names[k], names[k + d] = names[k + d], names[k]
        info = self._info()
        info.setdefault("bdoi_order", {})[self.typ.get()] = names
        self.app._pinfo_save(info)
        self.app._bd_fill_stories()
        self.app._works_fill()
        self.refresh_rows()
        sel = [r[0] for r in self.rows if r[1] in pick]
        self.tv.selection_set(sel)
        self.tv.see(sel[0])

    def delete_row(self):
        rs = self._sel_rows()
        if not rs:
            messagebox.showinfo("줄 삭제", "지울 줄을 고르세요.", parent=self)
            return
        has = [r for r in rs if r[2] is not None]
        if has:
            messagebox.showinfo("줄 삭제", "도면이 있는 줄은 먼저 '도면 빼기' 를 하세요.\n" + ", ".join(r[1] for r in has), parent=self)
            return
        if not messagebox.askyesno("줄 삭제", f"{len(rs)}줄을 목록에서 지울까요?\n" + ", ".join(r[1] for r in rs), parent=self):
            return
        t = self.typ.get()
        info = self._info()
        names = {r[1] for r in rs}
        own = (info.get("bdoi_levels") or {}).get(t, [])
        own[:] = [x for x in own if x not in names]
        if t == "구조평면도":
            info["stories"] = [x for x in info.get("stories", []) if x.get("name") not in names]
        self.app._pinfo_save(info)
        self.app._bd_fill_stories()
        self.app._works_fill()
        self.refresh_rows()

    def remove_sheet(self, aids=None, quiet=False):
        """도면 빼기 — 이 프로젝트에서 그 도면(검측·스케치 포함)을 지움. 줄(층/종류)은 남음"""
        if aids is None:
            aids = [(r[2], r[1]) for r in self._sel_rows() if r[2] is not None]
            if not aids:
                messagebox.showinfo("도면 빼기", "도면이 있는 줄을 고르세요.", parent=self)
                return False
        if not quiet:
            n = 0
            for aid, _nm in aids:
                try:
                    n += len(db.load(aid)[1].surveys or [])
                except Exception:       # noqa: BLE001
                    pass
            warn = f"\n\n⚠ 검측 기록 {n}개도 같이 지워집니다." if n else ""
            if not messagebox.askyesno("도면 빼기", "이 도면을 프로젝트에서 지울까요?\n" + ", ".join(nm for _a, nm in aids) + warn,
                                       parent=self):
                return False
        app = self.app
        info = self._info()
        for aid, _nm in aids:
            if aid == app.db_id:                       # 본 화면에 열린 도면 → 빈 화면으로
                app.dirty = False
                app.res, app.dd, app.sub = None, None, None
                app.db_id, app.db_name = None, ""
                app.mode = None
                app.sel, app.sel_sv = None, None
                app.redraw()
            try:
                db.delete(aid)
            except Exception as e:      # noqa: BLE001
                app.log(f"도면 빼기 실패: {e}")
            info.get("bdoi_sheets", {}).pop(str(aid), None)
            for r in info.get("stories", []):
                if r.get("drawing") == aid:
                    r["drawing"], r["drawing_name"] = None, ""
            for it in self.pool:
                if it.get("done") and it["done"][2] == aid:
                    it["done"] = None
            app.log(f"도면 빼기: {_nm} (id {aid})")
        app._pinfo_save(info)
        app._works_fill()
        self.refresh_rows()
        self.draw_pool()
        return True

    def open_sheet(self, aid):
        app = self.app
        if not app._confirm_discard():
            return
        app._open_db_id(aid)
        self.status(f"본 화면에 열었습니다 (id {aid})")

    # ================================================================== 오른쪽: 페이지 목록
    def _set_size(self, v):
        v = int(round(v / 10) * 10)
        if v != self.tsize:
            self.tsize = v
            self.app.cfg["reg_thumb"] = v
            self.draw_pool()

    def _thumb(self, it, ts):
        Image, ImageTk = _pil()
        k = ("t", ts)
        c = it.setdefault("_tk", {})
        if k not in c:
            im = it["img"].copy()
            im.thumbnail((ts, ts - 4))
            c.clear()
            c[k] = ImageTk.PhotoImage(im)
        return c[k]

    def _visible(self):
        return [i for i, it in enumerate(self.pool) if not (self.hide_done.get() and it.get("done"))]

    def draw_pool(self):
        if not self.winfo_exists():
            return
        cv = self.pc
        cv.delete("all")
        W, H = max(cv.winfo_width(), 200), max(cv.winfo_height(), 200)
        if self.pv:
            return self._draw_pv(W, H)
        vis = self._visible()
        if not vis:
            cv.create_text(W / 2, H / 2, fill=TH.MUTED, font=TH.FONT_M, justify="center",
                           text="DXF · PDF · 사진을 열면 쪽(도곽)이 여기에 나옵니다\n→ 왼쪽 층/종류 줄에 끌어다 놓으면 등록" if not self.pool
                           else "모두 넣었습니다 ('넣은 것 숨기기' 를 끄면 보입니다)")
            cv.configure(scrollregion=(0, 0, W, H))
            self._lay = None
            return
        ts = self.tsize
        cw, ch = ts + 18, ts + 46
        ncol = max(1, (W - 8) // cw)
        self._lay = (ncol, cw, ch, vis)
        maxc = max(6, ts // 9)
        for n, i in enumerate(vis):
            it = self.pool[i]
            r, c = divmod(n, ncol)
            x, y = 6 + c * cw, 6 + r * ch
            on = i in self.sel
            done = bool(it.get("done"))
            cv.create_rectangle(x + 2, y + 2, x + cw - 4, y + ts + 4, fill=TH.OK_BG if done else TH.SOFT,
                                outline=TH.NG if on else (TH.OK if done else TH.LINE), width=3 if (on or done) else 1)
            cv.create_image(x + cw / 2 - 1, y + ts / 2 + 3, image=self._thumb(it, ts))
            if done:
                cv.create_oval(x + 6, y + 6, x + 28, y + 28, fill=TH.OK, outline="white", width=2)
                cv.create_text(x + 17, y + 17, text="✓", fill="white", font=(TH.FAM, 11, "bold"))
            if on:
                cv.create_rectangle(x + 2, y + ts - 10, x + 16, y + ts + 4, fill=TH.NG, outline="")
            ti = it.get("title") or it.get("label") or ""
            cv.create_text(x + 8, y + ts + 10, anchor="nw", fill=TH.INK, font=TH.FONT_S, text=f"{n + 1}")
            cv.create_text(x + 28, y + ts + 10, anchor="nw", fill=TH.ACCENT, font=TH.FONT_S,
                           text=(ti[:maxc] + "…") if len(ti) > maxc else ti)
            d = it.get("done")
            sub = f"✓ {d[1]} · {d[0]}" if d else it.get("src_name", "")
            cv.create_text(x + 8, y + ts + 27, anchor="nw", fill=TH.OK if d else TH.FAINT, font=TH.FONT_S,
                           text=(sub[:maxc + 3] + "…") if len(sub) > maxc + 3 else sub)
        rows = (len(vis) + ncol - 1) // ncol
        cv.configure(scrollregion=(0, 0, W, max(H, rows * ch + 12)))

    def _hit(self, e):
        if not self._lay or self.pv:
            return None
        ncol, cw, ch, vis = self._lay
        x, y = self.pc.canvasx(e.x) - 6, self.pc.canvasy(e.y) - 6
        if x < 0 or y < 0:
            return None
        c, r = int(x // cw), int(y // ch)
        if c >= ncol:
            return None
        n = r * ncol + c
        return vis[n] if 0 <= n < len(vis) else None

    def _p_press(self, e):
        if self.pv:
            self._pv_off()
            return
        i = self._hit(e)
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        self._press = (i, e.x_root, e.y_root, ctrl or shift)
        if i is None:
            if not (ctrl or shift):
                self.sel.clear()
                self.draw_pool()
            return
        if ctrl:
            self.sel ^= {i}
            self.anchor = i
        elif shift and self.anchor is not None:
            vis = self._visible()
            a, b = sorted((vis.index(self.anchor) if self.anchor in vis else 0, vis.index(i)))
            self.sel = set(vis[a:b + 1])
        elif i not in self.sel:
            self.sel = {i}
            self.anchor = i
        self.draw_pool()

    def _p_drag(self, e):
        p = getattr(self, "_press", None)
        if not p or p[0] is None:
            return
        if not self._drag:
            if abs(e.x_root - p[1]) + abs(e.y_root - p[2]) < 8:
                return
            if p[0] not in self.sel:
                self.sel = {p[0]}
            idx = [i for i in self._visible() if i in self.sel]
            g = tk.Toplevel(self)
            g.overrideredirect(True)
            try:
                g.attributes("-topmost", True)
            except tk.TclError:
                pass
            tk.Label(g, text=f"📄 {len(idx)}장 → 왼쪽 줄에 놓기", bg=TH.ACCENT, fg="white", font=TH.FONT_B,
                     padx=10, pady=4).pack()
            self._drag = {"idx": idx, "ghost": g, "row": None}
        d = self._drag
        d["ghost"].geometry(f"+{e.x_root + 14}+{e.y_root + 10}")
        row = self._row_under(e.x_root, e.y_root)
        if row != d["row"]:
            if d["row"] and self.tv.exists(d["row"]):
                self.tv.item(d["row"], tags=tuple(t for t in self.tv.item(d["row"], "tags") if t != "drop"))
            if row:
                self.tv.item(row, tags=tuple(self.tv.item(row, "tags")) + ("drop",))
            d["row"] = row

    def _row_under(self, xr, yr):
        w = self.winfo_containing(xr, yr)
        if w is not self.tv:
            return None
        return self.tv.identify_row(yr - self.tv.winfo_rooty()) or ""

    def _p_release(self, e):
        d, self._drag = self._drag, None
        p, self._press = getattr(self, "_press", None), None
        if d:
            d["ghost"].destroy()
            row = d["row"]
            if row and self.tv.exists(row):
                self.tv.item(row, tags=tuple(t for t in self.tv.item(row, "tags") if t != "drop"))
            if row is not None:                         # "" = 목록 빈 곳 (새 줄)
                self.drop(d["idx"], row or None)
            return
        if p and p[0] is not None and not p[3]:
            self.sel = {p[0]}
            self.anchor = p[0]
            self.draw_pool()

    def _p_dbl(self, e):
        i = self._hit(e)
        if i is not None:
            self.show_item(i)

    def _p_wheel(self, e):
        up = getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4
        if e.state & 0x4:                                # Ctrl + 휠 = 그림 크기
            self._set_size(min(420, max(90, self.tsize + (20 if up else -20))))
            self.size_sc.set(self.tsize)
            return "break"
        self.pc.yview_scroll(-2 if up else 2, "units")
        return "break"

    def _p_menu(self, e):
        i = self._hit(e)
        if i is None:
            return
        if i not in self.sel:
            self.sel = {i}
            self.draw_pool()
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="🔍  크게 보기", command=lambda: self.show_item(i))
        m.add_command(label="✎  제목 고치기", command=lambda: self._edit_title(i))
        if self.pool[i]["src"] != "dxf":
            m.add_separator()
            for t, d in (("⟳  오른쪽으로 90° 돌리기", 90), ("⟲  왼쪽으로 90° 돌리기", 270), ("↕  180° 돌리기", 180)):
                m.add_command(label=t, command=lambda d=d: self.turn_sel(d))
            m.add_separator()
        m.add_command(label="✕  목록에서 빼기", command=self.drop_from_pool)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _edit_title(self, i):
        it = self.pool[i]
        v = simpledialog.askstring("제목", "이 쪽의 제목 (예: 지하2층 구조평면도)", initialvalue=it.get("title") or "", parent=self)
        if v is not None:
            it["title"] = v.strip()
            it["guess"] = R.guess(it["title"], list(self.app.bd_type_cb.cget("values")))
            self.draw_pool()

    def turn_sel(self, deg):
        """고른 쪽(PDF · 사진)을 시계 방향으로 돌림 → 넣을 때 그 방향으로. 이미 넣은 도면은 Works › 오른쪽 클릭 › 돌리기"""
        if not self.sel:
            self.status("돌릴 쪽을 먼저 고르세요")
            return
        ok = [it for k, it in enumerate(self.pool) if k in self.sel and it["src"] != "dxf" and not it.get("done") and not any(j[0] is it for j in self._jobs)]
        for it in ok:
            it["rot"] = (it.get("rot", 0) + deg) % 360
            it["img"] = it["img"].rotate(-deg, expand=True)
            it.pop("_tk", None)
            self._pv_img.pop(("i", id(it)), None)
        n = len(self.sel) - len(ok)
        self.status(f"{len(ok)}장 돌림" + (f" · {n}장은 그대로 (이미 넣은 도면은 본 화면에서, CAD 도곽은 돌릴 수 없음)" if n else ""))
        self.draw_pool()

    def select_all(self):
        self.sel = set(self._visible())
        self.draw_pool()

    def drop_from_pool(self):
        self.pool = [it for k, it in enumerate(self.pool) if k not in self.sel]
        self.sel.clear()
        self.draw_pool()

    def clear_pool(self):
        if self.pool and messagebox.askyesno("목록 비우기", "페이지 목록을 비울까요? (등록한 도면은 그대로)", parent=self):
            self._new_file()

    # ---- 크게 보기 (등록한 도면에 마우스 · 페이지 더블클릭)
    def show_sheet(self, aid, name):
        if self.pv and self.pv[0] == "sheet" and self.pv[1] == aid:
            return
        im = self._pv_img.get(("s", aid))
        if im is None:
            Image, _ = _pil()
            im = False
            try:
                _n, res, _cs = db.load(aid)
                p = getattr(res, "bg_image", None)
                if p and os.path.isfile(p):
                    im = Image.open(p)
                    im.thumbnail((1800, 1800))
                    im = im.convert("RGB")
            except Exception:       # noqa: BLE001
                im = False
            self._pv_img[("s", aid)] = im
        self.pv = ("sheet", aid, name)
        self.draw_pool()

    def show_item(self, i):
        it = self.pool[i]
        key = ("i", id(it))
        self.pv = ("item", i, it.get("title") or it.get("label") or "")
        if key in self._pv_img:
            self.draw_pool()
            return
        self._pv_img[key] = it["img"]                   # 우선 작은 그림 → 큰 그림이 되면 바꿈
        self.draw_pool()

        def work():
            return self._render(it, 1800)

        def done(im):
            self._pv_img[key] = im
            self.status("")
            if self.pv and self.pv[0] == "item" and self.pv[1] == i:
                self.draw_pool()
        self._bg(work, done, "크게 그리는 중…")

    def _pv_off(self, kind=None):
        if self.pv and (kind is None or self.pv[0] == kind):
            self.pv = None
            self.draw_pool()

    def _draw_pv(self, W, H):
        Image, ImageTk = _pil()
        cv = self.pc
        kind = self.pv[0]
        im = self._pv_img.get(("s", self.pv[1])) if kind == "sheet" else self._pv_img.get(("i", id(self.pool[self.pv[1]])))
        cv.create_rectangle(0, 0, W, 30, fill=TH.NAVY_2, outline="")
        cv.create_text(10, 15, anchor="w", fill="white", font=TH.FONT_B,
                       text=(f"도면보기 — {self.pv[2]}" if kind == "sheet" else f"크게 보기 — {self.pv[2]}   (누르거나 Esc = 돌아가기)"))
        if not im:
            cv.create_text(W / 2, H / 2, fill=TH.MUTED, font=TH.FONT_M, text="미리보기 그림이 없는 도면입니다 (선으로 분석한 도면)")
        else:
            c = im.copy()
            c.thumbnail((W - 16, H - 44))
            self._tk = [ImageTk.PhotoImage(c)]
            cv.create_image(W / 2, 30 + (H - 30) / 2, image=self._tk[0])
        cv.configure(scrollregion=(0, 0, W, H))
        cv.yview_moveto(0)

    # ================================================================== 파일 열기 → 페이지
    def _scale(self):
        try:
            return max(1.0, float(self.scale.get()))
        except ValueError:
            return 100.0

    def _new_file(self):
        """(v2.75) 다른 파일을 열면 페이지 목록 = 새로 연 파일만 (등록한 도면은 왼쪽 줄에 그대로)"""
        if self._reading is not None:
            self._reading.set()
        self.pool, self.sel, self.anchor = [], set(), None
        self.pv = None
        self.draw_pool()

    def _add_items(self, items):
        types = list(self.app.bd_type_cb.cget("values"))
        for it in items:
            it.setdefault("title", "")
            it["guess"] = R.guess(it["title"], types)
            it["done"] = None
            self.pool.append(it)
        self.draw_pool()

    def open_pdf(self):
        from cad_analysis.recog import pdf_plan as PD
        ok, why = PD.available()
        if not ok:
            messagebox.showwarning("PDF", why, parent=self)
            return
        paths = filedialog.askopenfilenames(parent=self, title="PDF 도면 열기", initialdir=self.app.cfg.get("last_dir") or None,
                                            filetypes=[("PDF 도면", "*.pdf"), ("모든 파일", "*.*")])
        if not paths:
            return
        self.app.cfg["last_dir"] = os.path.dirname(paths[0])
        self.load_pdfs(list(paths))

    def load_pdfs(self, paths):
        from cad_analysis.recog import pdf_plan as PD
        self._new_file()
        out, prog, box = [], {"n": 0, "N": 0}, max(480, int(self.tsize))
        stop = self._reading = threading.Event()         # 창을 닫거나 다른 파일을 열면 그만 읽음

        def work():
            jobs = []
            for p in paths:
                try:
                    jobs += [(p, k) for k in range(PD.page_count(p))]
                except Exception as e:      # noqa: BLE001
                    self.app.log(f"PDF 열기 실패: {p} — {e}")
            prog["N"] = len(jobs)
            rd = PD.Pages()
            try:
                for p, k in jobs:
                    if stop.is_set():
                        break
                    img, lines, size = rd.read(p, k, (box, box))
                    out.append({"src": "pdf", "path": p, "page": k, "img": img, "title": R.lines_title(lines, size),
                                "label": f"{k + 1}쪽", "src_name": f"{os.path.basename(p)} · {k + 1}쪽"})
                    prog["n"] += 1
            finally:
                rd.close()
            return True
        shown = {"n": 0}

        def tick():                                      # 그리는 대로 하나씩 보이게
            if not self.winfo_exists():
                return
            if prog.get("end") or stop.is_set():
                return
            n = len(out)
            if n > shown["n"]:
                self._add_items(out[shown["n"]:n])
                shown["n"] = n
                self.status(f"⏳ PDF 쪽 그리는 중… {prog['n']}/{prog['N']}")
            self.after(250, tick)

        def done(_v):
            prog["end"] = True
            if stop.is_set():
                return
            if len(out) > shown["n"]:
                self._add_items(out[shown["n"]:])
                shown["n"] = len(out)
            self.status(f"PDF {len(out)}쪽 — 오른쪽 그림을 왼쪽 층/종류 줄에 끌어다 놓으세요 (제목이 읽히면 '제목으로 자동 넣기')")
        self.after(250, tick)
        self._bg(work, done, "PDF 쪽 그리는 중…")

    def open_photo(self):
        paths = filedialog.askopenfilenames(parent=self, title="사진 · 스캔 도면 열기", initialdir=self.app.cfg.get("last_dir") or None,
                                            filetypes=[("그림", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"), ("모든 파일", "*.*")])
        if not paths:
            return
        self.app.cfg["last_dir"] = os.path.dirname(paths[0])

        def work():
            Image, _ = _pil()
            from PIL import ImageOps
            out = []
            for p in paths:
                im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
                im.thumbnail((480, 480))
                nm = os.path.splitext(os.path.basename(p))[0]
                out.append({"src": "photo", "path": p, "img": im, "title": nm if R._kw_score(nm) else "", "label": nm,
                            "src_name": os.path.basename(p)})
            return out

        def done(out):
            self._new_file()
            self._add_items(out)
            self.status(f"사진 {len(out)}장 — 왼쪽 줄에 끌어다 놓으세요")
        self._bg(work, done, "사진 읽는 중…")

    # ================================================================== 등록 (그림 → 층/종류)
    def drop(self, idx, row_iid=None):
        """페이지들 → 놓은 줄부터 (여러 장이면 그 아래 빈 줄 → 모자라면 새 줄)"""
        t = self.typ.get()
        todo = [i for i in idx if not self.pool[i].get("done")]
        if len(todo) < len(idx):
            self.status(f"이미 넣은 {len(idx) - len(todo)}장은 건너뜀")
        if not todo:
            return
        cands, replace = [], None
        if row_iid:
            r = self._row(row_iid)
            k = self.rows.index(r)
            cands = [r[1]] + [x[1] for x in self.rows[k + 1:] if x[2] is None]
            if r[2] is not None:
                if messagebox.askyesno("도면 바꾸기", f"'{r[1]}' 에는 이미 도면이 있습니다.\n새 그림으로 바꿀까요? (원래 도면과 그 검측 기록은 지워집니다)",
                                       parent=self):
                    replace = r[2]
                else:
                    cands = cands[1:]
        plan, new = [], []
        for n, i in enumerate(todo):
            if n < len(cands):
                plan.append((i, t, cands[n], replace if n == 0 else None))
            else:
                nm = self._new_name(t, self.pool[i], [p[2] for p in plan])
                new.append(nm)
                plan.append((i, t, nm, None))
        if new:
            self._add_levels(t, new)
        for p in plan:
            self._jobs.append((self.pool[p[0]],) + tuple(p[1:]))
        self.refresh_rows()
        self._next_job()

    def _new_name(self, t, it, taken):
        g_t, g_s = it.get("guess") or (None, "")
        have = set(self.app._bd_levels(t)) | set(taken)
        if g_s and t in ("구조평면도", "건축평면도"):
            if not any(R.norm_story(x) == R.norm_story(g_s) for x in have):
                return g_s
        if t not in ("구조평면도", "건축평면도") and it.get("title"):
            nm = it["title"].replace(t, "").strip() or it["title"]
            if nm not in have:
                return nm
        return self.app._bd_undecided(t, it.get("page", len(have)), taken)

    def _add_levels(self, t, names):
        info = self._info()
        lv = info.setdefault("bdoi_levels", {}).setdefault(t, [])
        cur = set(self.app._bd_levels(t, info))
        lv += [x for x in names if x not in cur]
        self.app._pinfo_save(info)
        self.app._bd_fill_stories()

    def auto_assign(self):
        """제목에서 읽은 (도면 종류, 층) → 맞는 줄에 넣기 (도면 없는 줄만 · 없는 층은 새로)"""
        types = list(self.app.bd_type_cb.cget("values"))
        plan, taken = [], {}
        cur_t = self.typ.get()
        for i, it in enumerate(self.pool):
            if it.get("done"):
                continue
            g_t, g_s = it.get("guess") or (None, "")
            t = g_t if g_t in types else None
            if t is None or (t in ("구조평면도", "건축평면도") and not g_s):
                continue
            names = self.app._bd_levels(t)
            if g_s:
                hit = next((x for x in names if R.norm_story(x) == R.norm_story(g_s)), None)
            else:
                nm = (it.get("title") or "").replace(t, "").strip() or it.get("title")
                hit = nm if nm in names else None
                g_s = nm
            nm = hit or g_s
            if not nm or self.app._bd_sheet_of(t, nm) is not None or (t, nm) in taken:
                continue
            taken[(t, nm)] = i
            plan.append((i, t, nm, None, hit is None))
        if not plan:
            messagebox.showinfo("제목으로 자동 넣기",
                                "제목에서 도면 종류·층을 읽은 그림 중 넣을 곳(도면이 없는 줄)이 있는 것이 없습니다.\n"
                                "그림을 끌어다 직접 놓으세요. (그림 오른쪽 클릭 › 제목 고치기 로 제목을 바로잡아도 됩니다)", parent=self)
            return
        lines = [f"· {self.pool[i].get('title') or self.pool[i].get('label')}  →  {t} › {nm}{' (새 줄)' if newrow else ''}"
                 for i, t, nm, _r, newrow in plan]
        if not messagebox.askyesno("제목으로 자동 넣기", f"{len(plan)}장을 이렇게 넣을까요?\n\n" + "\n".join(lines[:18])
                                   + (f"\n… 외 {len(lines) - 18}장" if len(lines) > 18 else ""), parent=self):
            return
        by_t = {}
        for i, t, nm, _r, newrow in plan:
            if newrow:
                by_t.setdefault(t, []).append(nm)
        for t, names in by_t.items():
            self._add_levels(t, names)
        for i, t, nm, _r, _n in plan:
            self._jobs.append((self.pool[i], t, nm, None))
        if cur_t not in {p[1] for p in plan}:
            self.typ.set(plan[0][1])
        self.refresh_rows()
        self._next_job()

    def _next_job(self):
        if self._job_on or not self._jobs:
            if not self._jobs and not self._job_on:
                self.app._works_fill()
            return
        it, t, story, replace = self._jobs.pop(0)          # (페이지 목록이 바뀌어도 되게 그림 자체를 들고 감)
        self._job_on = True
        name = story if t and t in story else f"{story} {t}".strip()
        scale = self._scale()

        def work():
            return self._make_result(it, t, scale)

        def done(res):
            self._job_on = False
            if replace is not None:
                self.remove_sheet([(replace, story)], quiet=True)
            aid = self.app._bd_save_new(res, name, t, story)
            if aid is not None:
                it["done"] = (t, story, aid)
                self.app.log(f"도면 등록: {name} ← {it.get('src_name') or it.get('path')}")
            self.sel = {k for k in self.sel if k < len(self.pool) and self.pool[k] is not it}
            self.refresh_rows()
            self.draw_pool()
            left = len(self._jobs)
            self.status(f"등록: {name}" + (f" · 남은 {left}장" if left else " — 끝"))
            self._next_job()
        self._bg(work, done, f"등록 중: {name}… (남은 {len(self._jobs) + 1}장)")

    def _make_result(self, it, t, scale):
        """작업 스레드: 페이지 → AnalysisResult (원본 그림 그대로, 분석 없음) — 리본 '새 조사 도면' 과 같은 결과"""
        from cad_analysis.common.model import AnalysisResult
        from cad_analysis.survey import sheets as SH
        kind = "arch" if t == "건축평면도" else "struct"
        os.makedirs(SH.SHEET_DIR, exist_ok=True)
        if it["src"] == "pdf":
            rot = it.get("rot", 0)
            uid, fp, isz, mm_px = SH.add_pdf_page(it["path"], it["page"], rot)
            rect = (0.0, 0.0, isz[0] * mm_px * scale, isz[1] * mm_px * scale)
            res = AnalysisResult(extents=rect, source_file=it["path"], kind=kind)
            res.region, res.axes, res.layer_roles = rect, [], {}
            res.bg_image, res.bg_rect, res.sheet_uid = fp, rect, uid
            res.pdf_page, res.pdf_scale, res.turn = it["page"], scale, rot
            return res
        if it["src"] == "photo":
            from cad_analysis.recog import photo_plan as PP
            uid = SH.new_uid()
            fp, w, h = SH.store_image(it["path"], uid=uid, img=self._photo(it))
            k = PP.mm_per_px(w, self.app.cfg.get("photo_paper") or "A3", scale, w >= h)
            rect = (0.0, 0.0, w * k, h * k)
            res = AnalysisResult(extents=rect, source_file=it["path"], kind=kind)
            res.region, res.axes, res.layer_roles = rect, [], {}
            res.bg_image, res.bg_rect, res.sheet_uid, res.turn = fp, rect, uid, it.get("rot", 0)
            return res
        # DXF 도곽
        from cad_analysis.recog.region import crop
        from cad_analysis.recog import orig_dwg
        dd, rect = it["dd"], tuple(it["rect"])
        sub = crop(dd, rect)
        uid = SH.new_uid()
        img, brect = orig_dwg.rasterize(sub, rect, ())
        fp = os.path.join(SH.SHEET_DIR, f"{uid}.png")
        img.save(fp, optimize=True)
        try:
            from cad_analysis.recog.axes import axis_marks
            marks = axis_marks(dd, rect)
        except Exception:       # noqa: BLE001
            marks = []
        res = AnalysisResult(extents=rect, source_file=getattr(dd, "path", "") or "", kind=kind)
        res.region, res.axes, res.layer_roles = rect, [], {}
        res.bg_image, res.bg_rect, res.sheet_uid = fp, tuple(brect), uid
        if marks:
            res.orig = {"ax": marks}
        return res

    @staticmethod
    def _photo(it):
        Image, _ = _pil()
        from PIL import ImageOps
        im = ImageOps.exif_transpose(Image.open(it["path"])).convert("RGB")
        return im.rotate(-it["rot"], expand=True) if it.get("rot") else im

    def _render(self, it, px):
        if it["src"] == "pdf":
            from cad_analysis.recog import pdf_plan as PD
            return PD.render(it["path"], it["page"], px, turn=it.get("rot", 0))[0]
        if it["src"] == "photo":
            im = self._photo(it)
            im.thumbnail((px, px))
            return im
        return R.raster(it["o"], it["rect"], px)[0]

    # ================================================================== DXF 도곽 등록
    def _build_dxf_panel(self, p):
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 6))
        self.d_name = ttk.Label(bar, text="DXF 도곽 등록", font=TH.FONT_B)
        self.d_name.pack(side="left")
        self.d_edit = tk.BooleanVar(value=False)
        self.d_snap = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="편집", variable=self.d_edit, style="Toolbutton",
                        command=self._d_draw).pack(side="left", padx=(14, 4), ipadx=10)
        ttk.Checkbutton(bar, text="스냅 ON", variable=self.d_snap, style="Toolbutton").pack(side="left", ipadx=6)
        ttk.Button(bar, text="전체 보기", command=self._d_fit).pack(side="left", padx=4)
        ttk.Button(bar, text="모두 넣기", command=lambda: self._d_all(True)).pack(side="left")
        ttk.Button(bar, text="모두 빼기", command=lambda: self._d_all(False)).pack(side="left", padx=4)
        self.d_hint = ttk.Label(bar, text="", foreground=TH.MUTED, font=TH.FONT_S)
        self.d_hint.pack(side="left", padx=8)
        ttk.Button(bar, text="✕", width=3, command=self._d_close).pack(side="right")
        ttk.Button(bar, text="등록", style="Accent.TButton", width=10, command=self._d_register).pack(side="right", padx=6)
        body = ttk.Frame(p)
        body.pack(fill="both", expand=True)
        self.dc = tk.Canvas(body, bg="white", highlightthickness=1, highlightbackground=TH.LINE, height=300)
        self.dc.pack(side="top", fill="both", expand=True)
        lf = ttk.Frame(body)
        lf.pack(side="top", fill="x", pady=(6, 0))
        ttk.Label(lf, text="인식 안 된 부분", foreground=TH.WARN, font=TH.FONT_S).pack(side="left", anchor="n")
        self.d_left = tk.Canvas(lf, bg=TH.SURFACE, height=74, highlightthickness=0)
        self.d_left.pack(side="left", fill="x", expand=True, padx=6)
        self.d_left.bind("<Button-1>", self._d_left_click)
        c = self.dc
        c.bind("<Configure>", lambda e: self._d_draw())
        c.bind("<ButtonPress-1>", self._d_press)
        c.bind("<B1-Motion>", self._d_move)
        c.bind("<ButtonRelease-1>", self._d_release)
        c.bind("<Double-1>", self._d_dbl)
        c.bind("<Motion>", self._d_hover)
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            c.bind(b, lambda e: setattr(self, "_d_pan", (e.x, e.y, self.dv["ox"], self.dv["oy"])))
        for b in ("<B2-Motion>", "<B3-Motion>"):
            c.bind(b, self._d_panmove)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            c.bind(ev, self._d_wheel)
        c.bind("<Delete>", lambda e: self._d_delete())
        c.bind("<Enter>", lambda e: c.focus_set())

    def open_dxf(self):
        path = filedialog.askopenfilename(parent=self, title="DXF 도면 열기", initialdir=self.app.cfg.get("last_dir") or None,
                                          filetypes=[("DXF 도면", "*.dxf"), ("모든 파일", "*.*")])
        if not path:
            return
        self.app.cfg["last_dir"] = os.path.dirname(path)
        self.load_dxf(path)

    def load_dxf(self, path):
        def work():
            from cad_analysis.recog.dxf_loader import load_drawing
            from cad_analysis.recog.orig_dwg import capture
            dd = load_drawing(path)
            fr, left, view = R.dxf_frames(dd)
            o = capture(dd)
            tx = R.dxf_texts(dd)
            base, k = R.raster(o, view, 4000)
            span = max(view[2] - view[0], view[3] - view[1], 1.0)
            cell = span / 300.0
            g = R.endpoints(o, cell)
            frames = [{"rect": tuple(r), "title": R.dxf_title(tx, r), "on": True, "left": False} for r in fr]
            frames += [{"rect": tuple(r), "title": R.dxf_title(tx, r), "on": False, "left": True} for r in left]
            return {"path": path, "dd": dd, "o": o, "tx": tx, "view": view, "base": base, "k": k, "grid": g, "cell": cell,
                    "frames": frames, "sel": None}

        def done(d):
            self._new_file()
            self.dxf = d
            self.dv = {"s": 1.0, "ox": d["view"][0], "oy": d["view"][3]}
            self._d_detail = None
            if str(self.dp) not in [str(x) for x in self.vp.panes()]:
                self.vp.add(self.dp, weight=2)
                self.after(60, lambda: self.vp.sashpos(0, int(self.winfo_height() * 0.5)))
            self.d_name.config(text=f"DXF 도곽 등록 — {os.path.basename(path)}")
            nf = sum(1 for f in d["frames"] if not f["left"])
            nl = len(d["frames"]) - nf
            self.status(f"DXF: 도곽 {nf}개 인식" + (f" · 인식 안 된 부분 {nl}곳 (아래 작은 그림 — 눌러서 넣기)" if nl else "")
                        + " — 확인·편집한 뒤 [등록]")
            self.after(120, self._d_fit)
            self._d_paint_left()
        self._bg(work, done, "DXF 읽는 중… (도곽 찾기)")

    # ---- 보기 변환
    def _w2s(self, x, y):
        v = self.dv
        return (x - v["ox"]) * v["s"], (v["oy"] - y) * v["s"]

    def _s2w(self, sx, sy):
        v = self.dv
        return v["ox"] + sx / v["s"], v["oy"] - sy / v["s"]

    def _d_fit(self):
        if not self.dxf:
            return
        x0, y0, x1, y1 = self.dxf["view"]
        W, H = max(self.dc.winfo_width(), 100), max(self.dc.winfo_height(), 60)
        s = min((W - 20) / max(x1 - x0, 1), (H - 20) / max(y1 - y0, 1))
        self.dv = {"s": s, "ox": x0 - (W / s - (x1 - x0)) / 2, "oy": y1 + (H / s - (y1 - y0)) / 2}
        self._d_draw()

    def _d_wheel(self, e):
        if not self.dxf:
            return "break"
        up = getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4
        f = 1.25 if up else 0.8
        wx, wy = self._s2w(e.x, e.y)
        self.dv["s"] *= f
        self.dv["ox"], self.dv["oy"] = wx - e.x / self.dv["s"], wy + e.y / self.dv["s"]
        self._d_draw()
        return "break"

    def _d_panmove(self, e):
        p = getattr(self, "_d_pan", None)
        if not p:
            return
        self.dv["ox"] = p[2] - (e.x - p[0]) / self.dv["s"]
        self.dv["oy"] = p[3] + (e.y - p[1]) / self.dv["s"]
        self._d_draw()

    # ---- 그리기
    def _d_draw(self):
        if not self.dxf or not self.winfo_exists():
            return
        Image, ImageTk = _pil()
        c, d = self.dc, self.dxf
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 10 or H < 10:
            return
        v, k0 = self.dv, d["k"]
        bx0, by0, bx1, by1 = d["view"]
        wx0, wy1 = self._s2w(0, 0)
        wx1, wy0 = self._s2w(W, H)
        ix0, iy0, ix1, iy1 = max(wx0, bx0), max(wy0, by0), min(wx1, bx1), min(wy1, by1)
        det = self._d_detail
        if det and det[0] == (round(v["s"], 9), round(v["ox"], 3), round(v["oy"], 3), W, H):
            self._d_tk = ImageTk.PhotoImage(det[1])
            c.create_image(0, 0, anchor="nw", image=self._d_tk)
        elif ix1 > ix0 and iy1 > iy0:
            box = ((ix0 - bx0) * k0, (by1 - iy1) * k0, (ix1 - bx0) * k0, (by1 - iy0) * k0)
            sx0, sy0 = self._w2s(ix0, iy1)
            sx1, sy1 = self._w2s(ix1, iy0)
            tw, th = max(1, int(sx1 - sx0)), max(1, int(sy1 - sy0))
            if tw * th < 25_000_000:
                im = d["base"].crop(tuple(int(round(b)) for b in box)).resize((tw, th))
                self._d_tk = ImageTk.PhotoImage(im)
                c.create_image(sx0, sy0, anchor="nw", image=self._d_tk)
            if v["s"] > k0 * 1.3:                           # 확대 → 보이는 부분만 선명하게 다시 그림
                self._d_want_detail(W, H)
        ed = self.d_edit.get()
        nf = 0
        for n, f in enumerate(d["frames"]):
            x0, y0, x1, y1 = f["rect"]
            a, b = self._w2s(x0, y1), self._w2s(x1, y0)
            sel = d["sel"] == n
            if f["left"] and not f["on"]:
                col, dash, wd = TH.WARN, (6, 4), 2
            elif f["on"]:
                col, dash, wd = TH.ACCENT, (), 2
            else:
                col, dash, wd = TH.FAINT, (4, 4), 1
            if sel:
                col, wd = TH.DRAW_SEL, 3
            c.create_rectangle(*a, *b, outline=col, width=wd + (1 if f["on"] else 0), dash=dash)
            if not f["left"] or f["on"]:
                nf += 1
            lab = (f"평면 {n + 1}" if not f["left"] else f"추가 {n + 1}") + (f"  {f['title']}" if f.get("title") else "") + ("" if f["on"] else "  (뺌)")
            c.create_text(a[0] + 6, a[1] + 4, anchor="nw", text=lab, fill=col, font=TH.FONT_B)
            if sel and ed:
                for hx, hy in (a, b, (a[0], b[1]), (b[0], a[1])):
                    c.create_rectangle(hx - 5, hy - 5, hx + 5, hy + 5, fill="white", outline=TH.DRAW_SEL, width=2)
        nr = getattr(self, "_d_new", None)
        if nr:
            a, b = self._w2s(nr[0], nr[1]), self._w2s(nr[2], nr[3])
            c.create_rectangle(*a, *b, outline=TH.DRAW_SEL, width=2, dash=(5, 3))
        sp = getattr(self, "_d_snapmark", None)
        if sp:
            x, y = self._w2s(*sp)
            c.create_rectangle(x - 6, y - 6, x + 6, y + 6, outline="#16a34a", width=2)
        n_on = sum(1 for f in d["frames"] if f["on"])
        self.d_hint.config(text=(f"넣을 영역 {n_on}개 · " + (
            "편집: 빈 곳 드래그 = 새 영역 · 모서리 끌기 = 크기 · Delete = 지우기 · 더블클릭 = 제목"
            if ed else "영역 클릭 = 넣기/빼기 · 휠 = 확대 · 오른쪽 드래그 = 이동 · 더블클릭 = 제목")))

    def _d_want_detail(self, W, H):
        key = (round(self.dv["s"], 9), round(self.dv["ox"], 3), round(self.dv["oy"], 3), W, H)
        if getattr(self, "_d_det_key", None) == key:
            return
        self._d_det_key = key
        if getattr(self, "_d_det_job", None):
            self.after_cancel(self._d_det_job)
        o = self.dxf["o"]

        def go():
            self._d_det_job = None
            if self._d_det_key != key:
                return
            wx0, wy1 = self._s2w(0, 0)
            wx1, wy0 = self._s2w(W, H)
            box = {}

            def run():
                box["im"] = R.raster(o, (wx0, wy0, wx1, wy1), out_px=(W, H))[0]
            th = threading.Thread(target=run, daemon=True)
            th.start()

            def poll():
                if not self.winfo_exists():
                    return
                if th.is_alive():
                    self.after(60, poll)
                    return
                if self._d_det_key == key and "im" in box:
                    self._d_detail = (key, box["im"])
                    self._d_draw()
            self.after(60, poll)
        self._d_det_job = self.after(220, go)

    def _d_paint_left(self):
        Image, ImageTk = _pil()
        c = self.d_left
        c.delete("all")
        self._d_left_tk, self._d_left_hit = [], []
        if not self.dxf:
            return
        x = 4
        for n, f in enumerate(self.dxf["frames"]):
            if not f["left"]:
                continue
            k0, bx0, by1 = self.dxf["k"], self.dxf["view"][0], self.dxf["view"][3]
            r = f["rect"]
            im = self.dxf["base"].crop((int((r[0] - bx0) * k0), int((by1 - r[3]) * k0), int((r[2] - bx0) * k0) + 1,
                                        int((by1 - r[1]) * k0) + 1))
            im.thumbnail((110, 60))
            tkim = ImageTk.PhotoImage(im)
            self._d_left_tk.append(tkim)
            w = max(im.size[0], 60)
            c.create_rectangle(x, 2, x + w + 8, 70, fill=TH.SEL_BG if f["on"] else TH.PANEL,
                               outline=TH.ACCENT if f["on"] else TH.WARN, width=2)
            c.create_image(x + 4 + w / 2, 33, image=tkim)
            c.create_text(x + 6, 66, anchor="sw", text=("✓ 넣음" if f["on"] else "＋ 넣기"), fill=TH.ACCENT if f["on"] else TH.WARN,
                          font=TH.FONT_S)
            self._d_left_hit.append((x, x + w + 8, n))
            x += w + 16
        if x == 4:
            c.create_text(6, 36, anchor="w", fill=TH.FAINT, font=TH.FONT_S,
                          text="없음 — 빠진 부분이 있으면 [편집] 을 켜고 도면에서 드래그해 영역을 더하세요")

    def _d_left_click(self, e):
        for a, b, n in getattr(self, "_d_left_hit", []):
            if a <= e.x <= b:
                f = self.dxf["frames"][n]
                f["on"] = not f["on"]
                self.dxf["sel"] = n
                r = f["rect"]                              # 그곳으로 화면 이동
                W, H = self.dc.winfo_width(), self.dc.winfo_height()
                s = min(self.dv["s"], (W - 40) / max(r[2] - r[0], 1), (H - 40) / max(r[3] - r[1], 1))
                self.dv = {"s": s, "ox": (r[0] + r[2]) / 2 - W / 2 / s, "oy": (r[1] + r[3]) / 2 + H / 2 / s}
                self._d_paint_left()
                self._d_draw()
                return

    # ---- 마우스
    def _d_frame_at(self, sx, sy):
        x, y = self._s2w(sx, sy)
        hit = [(abs((f["rect"][2] - f["rect"][0]) * (f["rect"][3] - f["rect"][1])), n) for n, f in enumerate(self.dxf["frames"])
               if f["rect"][0] <= x <= f["rect"][2] and f["rect"][1] <= y <= f["rect"][3]]
        return min(hit)[1] if hit else None

    def _d_handle_at(self, sx, sy):
        d = self.dxf
        n = d["sel"]
        if n is None or n >= len(d["frames"]):
            return None
        x0, y0, x1, y1 = d["frames"][n]["rect"]
        for hx, hy, cx, cy in ((x0, y1, 0, 3), (x1, y0, 2, 1), (x0, y0, 0, 1), (x1, y1, 2, 3)):
            px, py = self._w2s(hx, hy)
            if abs(px - sx) <= 8 and abs(py - sy) <= 8:
                return (n, cx, cy)
        return None

    def _d_pt(self, sx, sy):
        x, y = self._s2w(sx, sy)
        if self.d_snap.get() and self.dxf:
            p = R.snap(self.dxf["grid"], self.dxf["cell"], x, y, 12 / self.dv["s"])
            if p:
                return p
        return x, y

    def _d_hover(self, e):
        if not self.dxf:
            return
        old = getattr(self, "_d_snapmark", None)
        new = None
        if self.d_edit.get() and self.d_snap.get():
            x, y = self._s2w(e.x, e.y)
            new = R.snap(self.dxf["grid"], self.dxf["cell"], x, y, 12 / self.dv["s"])
        if new != old:
            self._d_snapmark = new
            self._d_draw()

    def _d_press(self, e):
        if not self.dxf:
            return
        self.dc.focus_set()
        d = self.dxf
        self._d_op = None
        if self.d_edit.get():
            h = self._d_handle_at(e.x, e.y)
            if h:
                self._d_op = ("resize",) + h
                return
            n = self._d_frame_at(e.x, e.y)
            if n is not None and n == d["sel"]:
                self._d_op = ("pan", e.x, e.y, self.dv["ox"], self.dv["oy"])
                return
            p = self._d_pt(e.x, e.y)
            self._d_op = ("new", p, e.x, e.y, n)
            return
        self._d_op = ("click", e.x, e.y, self.dv["ox"], self.dv["oy"])

    def _d_move(self, e):
        op = getattr(self, "_d_op", None)
        if not op:
            return
        d = self.dxf
        if op[0] in ("click", "pan"):
            if abs(e.x - op[1]) + abs(e.y - op[2]) > 4:
                self._d_op = ("pan", op[1], op[2], op[3], op[4])
                self.dv["ox"] = op[3] - (e.x - op[1]) / self.dv["s"]
                self.dv["oy"] = op[4] + (e.y - op[2]) / self.dv["s"]
                self._d_draw()
        elif op[0] == "resize":
            _k, n, cx, cy = op
            x, y = self._d_pt(e.x, e.y)
            r = list(d["frames"][n]["rect"])
            r[cx], r[cy] = x, y
            d["frames"][n]["rect"] = (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
            self._d_draw()
        elif op[0] == "new":
            if abs(e.x - op[2]) + abs(e.y - op[3]) > 6:
                x, y = self._d_pt(e.x, e.y)
                p = op[1]
                self._d_new = (min(p[0], x), min(p[1], y), max(p[0], x), max(p[1], y))
                self._d_draw()

    def _d_release(self, e):
        op, self._d_op = getattr(self, "_d_op", None), None
        if not op or not self.dxf:
            return
        d = self.dxf
        if op[0] == "click":
            n = self._d_frame_at(e.x, e.y)
            if n is not None:
                d["frames"][n]["on"] = not d["frames"][n]["on"]
                d["sel"] = n
                self._d_paint_left()
                self._d_draw()
        elif op[0] == "resize":
            f = d["frames"][op[1]]
            f["title"] = R.dxf_title(d["tx"], f["rect"]) or f.get("title", "")
            self._d_draw()
        elif op[0] == "new":
            nr, self._d_new = getattr(self, "_d_new", None), None
            if nr and (nr[2] - nr[0]) * self.dv["s"] > 12 and (nr[3] - nr[1]) * self.dv["s"] > 12:
                d["frames"].append({"rect": nr, "title": R.dxf_title(d["tx"], nr), "on": True, "left": False, "user": True})
                d["sel"] = len(d["frames"]) - 1
            else:
                d["sel"] = op[4]
            self._d_draw()

    def _d_dbl(self, e):
        if not self.dxf:
            return
        n = self._d_frame_at(e.x, e.y)
        if n is None:
            return
        f = self.dxf["frames"][n]
        v = simpledialog.askstring("영역 제목", "이 영역의 제목 (예: 지하2층 구조평면도)", initialvalue=f.get("title") or "", parent=self)
        if v is not None:
            f["title"] = v.strip()
            self._d_draw()

    def _d_delete(self):
        d = self.dxf
        if not d or d["sel"] is None or not self.d_edit.get():
            return
        del d["frames"][d["sel"]]
        d["sel"] = None
        self._d_paint_left()
        self._d_draw()

    def _d_all(self, on):
        if self.dxf:
            for f in self.dxf["frames"]:
                if not f["left"] or not on:
                    f["on"] = on
            self._d_paint_left()
            self._d_draw()

    def _d_close(self):
        if str(self.dp) in [str(x) for x in self.vp.panes()]:
            self.vp.forget(self.dp)

    def _d_register(self):
        """고른 영역(도곽) → 오른쪽 페이지 목록 (PDF 쪽처럼) — 끌어다 층에 놓으면 등록"""
        d = self.dxf
        if not d:
            return
        fr = [f for f in d["frames"] if f["on"]]
        if not fr:
            messagebox.showinfo("등록", "넣을 영역이 없습니다. 영역을 눌러 넣거나 [편집] 으로 영역을 그리세요.", parent=self)
            return
        have = {(it.get("path"), tuple(round(v) for v in it.get("rect", ()))) for it in self.pool if it["src"] == "dxf"}
        todo = [f for f in fr if (d["path"], tuple(round(v) for v in f["rect"])) not in have]
        o, dd, path = d["o"], d["dd"], d["path"]

        def work():
            out = []
            for k, f in enumerate(todo):
                im = R.raster(o, f["rect"], 480)[0].convert("RGB")
                out.append({"src": "dxf", "path": path, "rect": tuple(f["rect"]), "dd": dd, "o": o, "img": im,
                            "title": f.get("title") or "", "label": f"평면 {d['frames'].index(f) + 1}",
                            "src_name": f"{os.path.basename(path)} · 평면 {d['frames'].index(f) + 1}"})
            return out

        def done(out):
            self._add_items(out)
            self._d_close()
            skip = len(fr) - len(todo)
            self.status(f"DXF 영역 {len(out)}개를 페이지 목록에 넣었습니다" + (f" (이미 있는 {skip}개 제외)" if skip else "")
                        + " — 왼쪽 층/종류 줄에 끌어다 놓거나 '제목으로 자동 넣기'")
        self._bg(work, done, "영역 그림 만드는 중…")

    # ==================================================================
    def close(self):
        if self._jobs or self._job_on:
            if not messagebox.askyesno("닫기", "등록 중입니다. 남은 것을 멈추고 닫을까요?", parent=self):
                return
            self._jobs = []
        try:
            self.app._save_cfg()
        except Exception:       # noqa: BLE001
            pass
        if self._reading is not None:
            self._reading.set()                        # 읽던 PDF 는 그만
        self.app._works_fill()
        self.app._reg_win = None
        self.destroy()
