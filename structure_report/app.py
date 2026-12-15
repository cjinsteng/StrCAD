# -*- coding: utf-8 -*-
"""
Structure Report — 구조계산서 작성 환경 (StrCAD)

화면
  왼쪽  : 보고서 목차 (쪽마다 입력 진행 표시) — 누르면 그 쪽으로 이동
  가운데: A4 보고서 미리보기. 주황 점선 박스 = 아직 입력 안 한 칸, 파란 점선 = 입력한 칸.
          박스를 누르면 입력 창이 열림 (글 · 표 · 그림 · 첨부)
  오른쪽: 구역(주동부 · 포디움 및 지하층 …) 관리, 입력 자료(개요 · 도면 · Midas · 계산근거) 등록

파일: 프로젝트 = .strpt (JSON). [Word 내보내기] = .docx (첨부 PDF 는 쪽 그림으로 들어감)
"""
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

from . import template as T
from . import layout as L
from . import editors
from .project import ReportProject, EXT

APP_VERSION = "0.1.0"
FAM = editors.FAM
NAVY, NAVY2, ORANGE, ORANGE_L = "#1E2A44", "#2B3B5C", "#F28C28", "#FFF4E5"
SURFACE, LINE, MUTED, OKC = "#F4F6FA", "#D6DCE6", "#6B7280", "#16A34A"
GAP = 24
ZOOMS = [60, 75, 90, 100, 115, 130, 150, 175]


class Measure:
    """layout.py 용 글자 폭·줄 높이 (100% 기준)"""
    def __init__(self, root):
        self.f = {k: tkfont.Font(root, family=FAM, size=-px, weight="bold" if b else "normal")
                  for k, (px, b) in L.FONTS.items()}
        self._w = {}
        self._img = {}

    def width(self, text, font):
        k = (text, font)
        v = self._w.get(k)
        if v is None:
            if len(self._w) > 200000:
                self._w.clear()
            v = self._w[k] = self.f[font].measure(text)
        return v

    def line_h(self, font):
        return self.f[font].metrics("linespace")

    def image_size(self, path):
        try:
            st = os.stat(path).st_mtime
            if (path, st) not in self._img:
                from PIL import Image
                with Image.open(path) as im:
                    self._img[(path, st)] = im.size
            return self._img[(path, st)]
        except Exception:  # noqa: BLE001
            return None


class StructureReportApp:
    def __init__(self, root, username="", embedded=False):
        self.root = root
        self.username = username
        self.embedded = embedded
        self.proj = ReportProject()
        self.zoom = 1.15
        self.pages = []
        self.page_tops = []
        self.hits = []
        self._fonts = {}
        self._photos = {}
        self._hover = None
        root.title("StrCAD - Structure Report")
        root.geometry("1500x940")
        root.minsize(1100, 700)
        root.configure(bg=SURFACE)
        try:
            from cad_analysis import theme as _TH
            _TH.set_icon(root)
        except Exception:  # noqa: BLE001
            pass
        self.m = Measure(root)
        self._style()
        self._build()
        self.rebuild()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ── 화면 구성 ──────────────────────────────────────────
    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("SR.Treeview", font=(FAM, 9), rowheight=24, background="white", fieldbackground="white")
        st.configure("SR.Treeview.Heading", font=(FAM, 9, "bold"))
        st.map("SR.Treeview", background=[("selected", "#FDEBD8")], foreground=[("selected", NAVY)])
        st.configure("SR.TNotebook.Tab", font=(FAM, 9, "bold"), padding=(12, 4))

    def _btn(self, parent, text, cmd, accent=False, **kw):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", cursor="hand2", font=(FAM, 9, "bold"),
                      bg=ORANGE if accent else NAVY2, fg="white", activebackground="#D9741A" if accent else NAVY,
                      activeforeground="white", padx=10, pady=4, **kw)
        return b

    def _build(self):
        r = self.root
        top = tk.Frame(r, bg=NAVY, height=54)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="Structure Report", font=(FAM, 15, "bold"), bg=NAVY, fg="white").pack(side="left", padx=(16, 4))
        tk.Label(top, text=f"구조계산서 작성 · {T.COMPANY}", font=(FAM, 9), bg=NAVY, fg="#C9D3E3").pack(side="left", padx=6)
        bar = tk.Frame(top, bg=NAVY)
        bar.pack(side="right", padx=10)
        for txt, cmd, acc in (("새로 만들기", self.new, False), ("열기", self.open, False), ("저장", self.save, False),
                              ("다른 이름으로", self.save_as, False), ("다음 빈 칸 ▶", self.next_empty, False),
                              ("Word 내보내기", self.export_docx, True)):
            self._btn(bar, txt, cmd, acc).pack(side="left", padx=3, pady=10)
        tk.Label(bar, text="  배율", bg=NAVY, fg="#C9D3E3", font=(FAM, 9)).pack(side="left")
        self.zvar = tk.StringVar(value=f"{round(self.zoom * 100)}%")
        zc = ttk.Combobox(bar, textvariable=self.zvar, values=[f"{z}%" for z in ZOOMS], width=6, state="readonly")
        zc.pack(side="left", padx=4)
        zc.bind("<<ComboboxSelected>>", lambda e: self.set_zoom(int(self.zvar.get().rstrip("%")) / 100))

        status = tk.Frame(r, bg="white", height=26)
        status.pack(fill="x", side="bottom")
        self.st_prog = tk.Label(status, text="", bg="white", fg=NAVY, font=(FAM, 9, "bold"))
        self.st_prog.pack(side="left", padx=12)
        self.st_msg = tk.Label(status, text="", bg="white", fg=MUTED, font=(FAM, 9))
        self.st_msg.pack(side="left", padx=12)
        self.st_file = tk.Label(status, text="", bg="white", fg=MUTED, font=(FAM, 9))
        self.st_file.pack(side="right", padx=12)

        body = tk.Frame(r, bg=LINE)
        body.pack(fill="both", expand=True)
        # 왼쪽: 목차
        left = tk.Frame(body, bg="white", width=320)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Label(left, text="보고서 목차", font=(FAM, 10, "bold"), bg="white", fg=NAVY, anchor="w",
                 padx=10, pady=6).pack(fill="x")
        self.tree = ttk.Treeview(left, style="SR.Treeview", columns=("st",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="쪽")
        self.tree.heading("st", text="입력")
        self.tree.column("#0", width=230)
        self.tree.column("st", width=56, anchor="center")
        self.tree.tag_configure("done", foreground=OKC)
        self.tree.tag_configure("todo", foreground="#B45309")
        self.tree.tag_configure("hidden", foreground="#A0A7B4")
        tb = tk.Frame(left, bg="white")
        tb.pack(fill="x", padx=4, pady=(0, 4))
        for txt, cmd in (("+ 절 추가", lambda: self.toc_add(None)), ("빼기/넣기", self.toc_hide),
                         ("제목", self.toc_rename), ("새 쪽", self.toc_newpage), ("삭제", self.toc_delete)):
            tk.Button(tb, text=txt, relief="flat", bg=SURFACE, font=(FAM, 8), padx=3,
                      command=cmd).pack(side="left", padx=1)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._tree_sel)
        self.tree.bind("<Button-3>", self._tree_menu)
        # 오른쪽: 구역 · 입력 자료
        right = tk.Frame(body, bg=SURFACE, width=300)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        # 가운데: 미리보기
        mid = tk.Frame(body, bg="#8A94A6")
        mid.pack(side="left", fill="both", expand=True, padx=1)
        self.cv = tk.Canvas(mid, bg="#8A94A6", highlightthickness=0)
        vs = ttk.Scrollbar(mid, orient="vertical", command=self.cv.yview)
        hs = ttk.Scrollbar(mid, orient="horizontal", command=self.cv.xview)
        self.cv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.redraw(keep=True))
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<MouseWheel>", self._wheel)
        self.cv.bind("<Button-4>", lambda e: self.cv.yview_scroll(-3, "units"))
        self.cv.bind("<Button-5>", lambda e: self.cv.yview_scroll(3, "units"))
        nb = ttk.Notebook(right, style="SR.TNotebook")
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        nb.add(self._parts_panel(nb), text="구역")
        nb.add(self._sources_panel(nb), text="입력 자료")
        nb.add(self._basis_panel(nb), text="작성 근거")
        nb.add(self._help_panel(nb), text="사용법")

        for seq, fn in (("<Control-s>", self.save), ("<Control-o>", self.open), ("<Control-n>", self.new),
                        ("<F3>", self.next_empty)):
            r.bind(seq, lambda e, fn=fn: fn())

    def _parts_panel(self, nb):
        fr = tk.Frame(nb, bg="white")
        tk.Label(fr, text="보고서를 구역별로 나눠 1~3장을 반복합니다.\n예: 주동부 / 포디움 및 지하층",
                 justify="left", bg="white", fg=MUTED, font=(FAM, 9)).pack(anchor="w", padx=8, pady=6)
        self.parts_lb = tk.Listbox(fr, font=(FAM, 10), height=6, relief="solid", bd=1, activestyle="none")
        self.parts_lb.pack(fill="x", padx=8)
        b = tk.Frame(fr, bg="white")
        b.pack(fill="x", padx=8, pady=6)
        for txt, cmd in (("추가", self.part_add), ("이름 변경", self.part_rename), ("삭제", self.part_del),
                         ("▲", lambda: self.part_move(-1)), ("▼", lambda: self.part_move(1))):
            tk.Button(b, text=txt, relief="flat", bg=SURFACE, font=(FAM, 9), padx=4,
                      command=cmd).pack(side="left", padx=1)
        return fr

    def _sources_panel(self, nb):
        fr = tk.Frame(nb, bg="white")
        # 자료 폴더
        ff = tk.LabelFrame(fr, text=" 자료 폴더 ", font=(FAM, 9, "bold"), bg="white", fg=NAVY)
        ff.pack(fill="x", padx=8, pady=(8, 2))
        self.folder_lbl = tk.Label(ff, text="", bg="white", fg=MUTED, font=(FAM, 8), anchor="w", justify="left",
                                   wraplength=250)
        self.folder_lbl.pack(fill="x", padx=4)
        fb = tk.Frame(ff, bg="white")
        fb.pack(fill="x", padx=4, pady=2)
        tk.Button(fb, text="만들기·고르기", relief="flat", bg=SURFACE, font=(FAM, 8),
                  command=self.folder_pick).pack(side="left")
        tk.Button(fb, text="폴더 열기", relief="flat", bg=SURFACE, font=(FAM, 8),
                  command=lambda: self.proj.folder and editors.open_path(self.proj.folder)).pack(side="left", padx=3)
        tk.Button(ff, text="폴더로 보고서 만들기 ▶", command=self.folder_build, relief="flat", cursor="hand2",
                  bg=NAVY, fg="white", font=(FAM, 9, "bold"), pady=3).pack(fill="x", padx=4, pady=(0, 4))
        tk.Button(fr, text="보고서에 입히기 ▶", command=self.apply_sources, relief="flat", cursor="hand2",
                  bg=ORANGE, fg="white", font=(FAM, 10, "bold"), pady=4).pack(fill="x", padx=8, pady=(4, 0))
        mb = tk.Frame(fr, bg="white")
        mb.pack(fill="x", padx=8, pady=(3, 0))
        tk.Button(mb, text="Midas API 설정", relief="flat", bg=SURFACE, font=(FAM, 8),
                  command=self.midas_settings).pack(side="left")
        tk.Button(mb, text="Midas 열린 모델 읽기", relief="flat", bg=SURFACE, font=(FAM, 8),
                  command=self.midas_read).pack(side="left", padx=3)
        tk.Button(fr, text="Midas 해석 → 보고서 ▶", command=self.midas_run, relief="flat", cursor="hand2",
                  bg=NAVY, fg="white", font=(FAM, 9, "bold"), pady=3).pack(fill="x", padx=8, pady=(3, 0))
        self.src_lb = {}
        for k, name, desc in T.SOURCES:
            lf = tk.LabelFrame(fr, text=f" {name} ", font=(FAM, 9, "bold"), bg="white", fg=NAVY)
            lf.pack(fill="x", padx=8, pady=2)
            row = tk.Frame(lf, bg="white")
            row.pack(fill="x", padx=4)
            lb = tk.Listbox(lf, height=2, font=(FAM, 8), relief="solid", bd=1, activestyle="none")
            lb.pack(fill="x", padx=4, pady=(0, 3))
            lb.bind("<Double-Button-1>", lambda e, k=k: self.src_open(k))
            tk.Button(row, text="추가", relief="flat", bg=SURFACE, font=(FAM, 8),
                      command=lambda k=k: self.src_add(k)).pack(side="left")
            tk.Button(row, text="삭제", relief="flat", bg=SURFACE, font=(FAM, 8),
                      command=lambda k=k: self.src_del(k)).pack(side="left", padx=3)
            tk.Label(row, text=desc, bg="white", fg=MUTED, font=(FAM, 7), anchor="w").pack(side="left", fill="x")
            self.src_lb[k] = lb
        return fr

    def _basis_panel(self, nb):
        fr = tk.Frame(nb, bg="white")
        tk.Label(fr, text="자동으로 넣은 칸과 그 근거입니다.\n줄을 두 번 누르면 그 칸으로 갑니다.", justify="left",
                 bg="white", fg=MUTED, font=(FAM, 9)).pack(anchor="w", padx=8, pady=(8, 4))
        self.basis_tv = ttk.Treeview(fr, columns=("src",), show="tree headings", selectmode="browse", height=14)
        self.basis_tv.heading("#0", text="칸")
        self.basis_tv.heading("src", text="자료")
        self.basis_tv.column("#0", width=150)
        self.basis_tv.column("src", width=110)
        self.basis_tv.tag_configure("edited", foreground="#B45309")
        self.basis_tv.pack(fill="both", expand=True, padx=6)
        self.basis_tv.bind("<<TreeviewSelect>>", self._basis_sel)
        self.basis_tv.bind("<Double-Button-1>", self._basis_go)
        self.basis_txt = tk.Text(fr, height=8, font=(FAM, 8), wrap="word", relief="flat", bg="#FFF7E0", fg="#5B4A12",
                                 padx=6, pady=4)
        self.basis_txt.pack(fill="x", padx=6, pady=4)
        tk.Button(fr, text="근거 목록 저장 (엑셀 CSV)", relief="flat", bg=SURFACE, font=(FAM, 9),
                  command=self.basis_export).pack(fill="x", padx=6, pady=(0, 8))
        return fr

    def _fill_basis(self):
        tv = self.basis_tv
        tv.delete(*tv.get_children())
        names = {p["id"]: p["name"] for p in self.proj.parts}
        order = {k: i for i, k in enumerate(self.proj.all_keys())}
        for k in sorted(self.proj.basis, key=lambda k: order.get(k, 9999)):
            b = self.proj.basis[k]
            pid = k.split("/")[0] if "/" in k else ""
            lab = self.proj.field(k).get("label", k) + (f" ({names[pid]})" if pid in names and len(names) > 1 else "")
            tv.insert("", "end", iid=k, text=("✎ " if b.get("edited") else "") + lab, values=(b["src"],),
                      tags=("edited",) if b.get("edited") else ())

    def _basis_sel(self, _e=None):
        s = self.basis_tv.selection()
        self.basis_txt.delete("1.0", "end")
        if s:
            self.basis_txt.insert("1.0", self.proj.basis_text(s[0]))

    def _basis_go(self, _e=None):
        s = self.basis_tv.selection()
        if not s:
            return
        key = s[0]
        for pi, pg in enumerate(self.pages):
            for it in pg.items:
                if it[0] == "box" and it[5] == key:
                    self.goto_page(pi, it[2] * self.zoom - 80)
                    return

    def basis_export(self):
        from . import folders
        init = os.path.join(self.proj.folder, folders.OUT_DIR) if self.proj.folder else ""
        p = filedialog.asksaveasfilename(parent=self.root, title="작성 근거 목록", defaultextension=".csv",
                                         initialdir=init or None, initialfile="작성근거.csv",
                                         filetypes=[("CSV (엑셀)", "*.csv")])
        if p:
            folders.write_basis_csv(self.proj, p)
            self.st_msg.config(text=f"저장했습니다: {p}")

    # ── 자료 폴더 · Midas API ──
    def folder_pick(self):
        from . import folders
        d = filedialog.askdirectory(parent=self.root, title="자료 폴더 (없으면 새로 만들 곳)")
        if not d:
            return
        folders.create(d)
        self.proj.folder = d
        self.proj.dirty = True
        self.rebuild()
        if messagebox.askyesno("자료 폴더", f"{d}\n\n1_개요 · 2_도면 · 3_Midas · 4_계산근거 · 5_참고계산서 폴더를 만들었습니다.\n"
                               "자료를 넣은 뒤 [폴더로 보고서 만들기]를 누르세요.\n\n지금 폴더를 열까요?", parent=self.root):
            editors.open_path(d)

    def folder_build(self):
        from . import folders
        if not self.proj.folder:
            self.folder_pick()
            if not self.proj.folder:
                return
        found = folders.scan(self.proj.folder)
        if not any(found.values()):
            return messagebox.showinfo("폴더로 보고서 만들기", "폴더에 자료가 없습니다.\n하위 폴더(1_개요 … 5_참고계산서)에 파일을 넣어 주세요.",
                                       parent=self.root)
        for k, lst in found.items():
            cur = self.proj.sources.setdefault(k, [])
            cur += [f for f in lst if f not in cur]
        if not self.proj.path:
            nm = "구조계산서"
            self.proj.save(os.path.join(self.proj.folder, folders.OUT_DIR, f"{nm}.strpt"))
        self.proj.dirty = True
        self.apply_sources()

    def midas_settings(self):
        editors.MidasSettingsDialog(self.root)

    def midas_read(self):
        from . import midas_api
        self.root.config(cursor="watch")
        self.root.update()
        try:
            props, msgs = midas_api.analyze()
        finally:
            self.root.config(cursor="")
        if not props:
            return messagebox.showinfo("Midas API", "\n".join(msgs) or "먼저 [Midas API 설정]에서 MAPI-Key 를 넣어 주세요.",
                                       parent=self.root)
        dlg = editors.ApplyDialog(self.root, self.proj, props, msgs)
        self.root.wait_window(dlg)
        if dlg.result:
            self.rebuild()

    def midas_run(self):
        """Midas API 로 모델 열기 · 해석 · 결과 값 · 그림 → 보고서에 입히기"""
        from . import folders, midas_auto as MX
        if self.proj.folder:
            out = os.path.join(self.proj.folder, folders.OUT_DIR)
        elif self.proj.path:
            out = os.path.dirname(self.proj.path)
        else:
            if not messagebox.askyesno("Midas 해석", "Midas 그림을 보관하려면 프로젝트를 먼저 저장해야 합니다.\n지금 저장할까요?",
                                       parent=self.root):
                return
            self.save_as()
            if not self.proj.path:
                return
            out = os.path.dirname(self.proj.path)
        pid = self.proj.parts[0]["id"]
        model = folders.find_model(self.proj.folder) if self.proj.folder else None
        lim = MX._num(self.proj.get(f"{pid}/sdrift_limit")) or 0.015
        dlg = editors.MidasRunDialog(self.root, out, model, MX.cd_ie_from(self.proj, pid), lim)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        props, msgs = dlg.result
        if not props:
            return messagebox.showinfo("Midas 해석", "\n".join(msgs) or "넣을 값이 없습니다.", parent=self.root)
        ad = editors.ApplyDialog(self.root, self.proj, props, msgs)
        self.root.wait_window(ad)
        if ad.result:
            self.rebuild()

    def _help_panel(self, nb):
        fr = tk.Frame(nb, bg="white")
        txt = ("1. 가운데 보고서에서 주황 점선 박스를 누르면 입력 창이 열립니다.\n\n"
               "2. 표는 엑셀에서 범위를 복사한 뒤 [엑셀에서 붙여넣기]로 한 번에 넣을 수 있습니다.\n\n"
               "3. 그림 칸은 파일을 고르거나 캡처한 그림을 붙여넣습니다.\n\n"
               "4. 첨부 칸에 Midas 출력 PDF·계산근거를 넣으면 Word 내보내기 때 그 위치에 쪽 그림으로 들어갑니다.\n\n"
               "5. 파란 상자는 입력값으로 자동 계산한 줄입니다 (설하중 Sf, 내진능력, 보정계수 Cm, 변위·층간변위 판정).\n\n"
               "6. [다음 빈 칸 ▶] (F3) 으로 아직 안 채운 칸을 차례로 엽니다.\n\n"
               "7. 목차 편집: 왼쪽 목차에서 절을 고르고 위 버튼이나 오른쪽 클릭으로 절 추가 · 빼기 · 제목 바꾸기 · "
               "새 쪽에서 시작을 지정합니다. 번호는 자동으로 다시 매겨집니다.\n\n"
               "8. 절은 장 안에서 이어서 배치되고, 조금 넘치는 쪽은 줄 간격을 줄여 한 쪽에 맞춥니다.\n\n"
               "9. 저장: Ctrl+S (.strpt). 캡처 그림은 프로젝트 옆 '_자료' 폴더에 보관됩니다.")
        tk.Label(fr, text=txt, justify="left", wraplength=260, bg="white", fg="#1F2937",
                 font=(FAM, 9)).pack(anchor="nw", padx=10, pady=10)
        return fr

    # ── 배치·그리기 ────────────────────────────────────────
    def rebuild(self, keep=True):
        self.builder = L.Builder(self.proj, self.m)
        self.pages = self.builder.build()
        self._fill_tree()
        self._fill_side()
        self.redraw(keep=keep)
        a, b = self.proj.progress()
        self.st_prog.config(text=f"입력 {a} / {b} 칸  ({a * 100 // max(1, b)}%)")
        name = os.path.basename(self.proj.path) if self.proj.path else "새 보고서"
        self.st_file.config(text=(self.proj.path or "저장 안 됨") + ("  ●수정됨" if self.proj.dirty else ""))
        if True:
            self.root.title(f"StrCAD - Structure Report  ─  {name}{' *' if self.proj.dirty else ''}"
                            + (f"  ─  {self.username}" if self.username else ""))

    def _font(self, key):
        z = self.zoom
        k = (key, z)
        if k not in self._fonts:
            px, b = L.FONTS[key]
            self._fonts[k] = tkfont.Font(self.root, family=FAM, size=-max(5, round(px * z)),
                                         weight="bold" if b else "normal")
        return self._fonts[k]

    def _photo(self, path, w, h):
        try:
            st = os.stat(path).st_mtime
        except OSError:
            return None
        k = (path, st, w, h)
        if k not in self._photos:
            try:
                from PIL import Image
                with Image.open(path) as im:
                    im = im.convert("RGB").resize((max(1, w), max(1, h)))
                try:
                    from PIL import ImageTk
                    self._photos[k] = ImageTk.PhotoImage(im)
                except ImportError:                 # ImageTk 없는 Pillow → PNG 데이터로 Tk 에 직접
                    import base64
                    import io
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    self._photos[k] = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
            except Exception:  # noqa: BLE001
                self._photos[k] = None
        return self._photos[k]

    def redraw(self, keep=True):
        cv = self.cv
        y0 = cv.yview()[0] if keep else 0
        cv.delete("all")
        self.hits = []
        z = self.zoom
        pw, ph = L.PAGE_W * z, L.PAGE_H * z
        cw = max(cv.winfo_width(), pw + 2 * GAP)
        ox = (cw - pw) / 2
        self.page_tops = []
        y = GAP
        for pg in self.pages:
            self.page_tops.append(y)
            cv.create_rectangle(ox + 3, y + 3, ox + pw + 3, y + ph + 3, fill="#6B7383", outline="")
            cv.create_rectangle(ox, y, ox + pw, y + ph, fill="white", outline="#555")
            for it in pg.items:
                self._draw_item(it, ox, y, z)
            y += ph + GAP
        cv.configure(scrollregion=(0, 0, cw, y))
        if keep:
            cv.yview_moveto(y0)
        self._hover = None

    def _draw_item(self, it, ox, oy, z):
        cv = self.cv
        k = it[0]
        X = lambda v: ox + v * z  # noqa: E731
        Y = lambda v: oy + v * z  # noqa: E731
        if k == "text":
            _, x, y, txt, font, color, anchor = it
            cv.create_text(X(x), Y(y), text=txt, font=self._font(font), fill=color, anchor=anchor)
        elif k == "line":
            _, x1, y1, x2, y2, w, color = it
            cv.create_line(X(x1), Y(y1), X(x2), Y(y2), width=max(1, w * z * 0.8), fill=color)
        elif k == "rect":
            _, x, y, w, h, fill, outline = it
            cv.create_rectangle(X(x), Y(y), X(x + w), Y(y + h), fill=fill, outline=outline)
        elif k == "box":
            x, y, w, h, key, filled = it[1:7]
            edges = it[7] if len(it) > 7 else None          # 여러 줄 글: 줄마다 조각 (t=윗변, b=아랫변)
            col, dash = ("#9DB7E8", (2, 3)) if filled else (ORANGE, (4, 2))
            if edges is None:
                cv.create_rectangle(X(x), Y(y), X(x + w), Y(y + h), fill="" if filled else ORANGE_L,
                                    outline=col, dash=dash)
            else:
                if not filled:
                    cv.create_rectangle(X(x), Y(y), X(x + w), Y(y + h), fill=ORANGE_L, outline="")
                cv.create_line(X(x), Y(y), X(x), Y(y + h), fill=col, dash=dash)
                cv.create_line(X(x + w), Y(y), X(x + w), Y(y + h), fill=col, dash=dash)
                if "t" in edges:
                    cv.create_line(X(x), Y(y), X(x + w), Y(y), fill=col, dash=dash)
                if "b" in edges:
                    cv.create_line(X(x), Y(y + h), X(x + w), Y(y + h), fill=col, dash=dash)
            self.hits.append((X(x), Y(y), X(x + w), Y(y + h), key))
        elif k == "image":
            _, x, y, w, h, path = it
            ph = self._photo(path, round(w * z), round(h * z))
            if ph:
                cv.create_image(X(x), Y(y), image=ph, anchor="nw")

    def set_zoom(self, z):
        self.zoom = z
        self.zvar.set(f"{round(z * 100)}%")
        self.redraw(keep=True)

    # ── 목차 · 옆 패널 ─────────────────────────────────────
    def _fill_tree(self):
        """왼쪽 목차 = 보고서 제목 목록 (뺀 절은 회색, 진행률은 그 절 아래 칸 기준)"""
        tr = self.tree
        sel = tr.selection()
        tr.delete(*tr.get_children())
        b = self.builder
        tr.insert("", "end", iid="pg:0", text="표지", values=self._st(self.pages[0].keys))
        tr.insert("", "end", iid="pg:1", text="목차", values=("",))
        for part in self.proj.parts:
            pid = part["id"]
            pnode = tr.insert("", "end", iid=f"part:{pid}", text=f"※ {part['name']}", open=True, values=("",))
            parents = {0: pnode}
            for h in b.streams[pid][1]:
                lv = h["level"]
                parent = parents.get(lv - 1, pnode)
                if h["hidden"] or h["parent_hidden"]:
                    text = f"{h['title']}   (뺌)"
                    tags = ("hidden",)
                    vals = ("",)
                else:
                    text = f"{h['no']}{'.' if lv == 1 else ''}  {h['title']}"
                    keys = b.heading_keys.get((pid, h["id"]), [])
                    vals = self._st(keys)
                    tags = (("done" if vals[0] == "✓" else "todo") if keys else "",)
                if h["newpage"]:
                    text += "   ⤓새 쪽"
                iid = f"h:{pid}:{h['id']}"
                tr.insert(parent, "end", iid=iid, text=text, values=vals, tags=tags, open=lv < 3)
                parents[lv] = iid
                for k in range(lv + 1, 4):
                    parents.pop(k, None)
        if sel and tr.exists(sel[0]):
            tr.selection_set(sel[0])
            tr.see(sel[0])

    def _st(self, keys):
        if not keys:
            return ("",)
        done = sum(1 for k in keys if self.proj.filled(k))
        return ("✓" if done == len(keys) else f"{done}/{len(keys)}",)

    def _sel_heading(self):
        """선택한 목차 줄 → (구역 id, 절 id, 절 정보) 또는 None"""
        s = self.tree.selection()
        if not s or not s[0].startswith("h:"):
            return None
        _, pid, hid = s[0].split(":", 2)
        h = next((x for x in self.builder.streams[pid][1] if x["id"] == hid), None)
        return (pid, hid, h) if h else None

    def _tree_sel(self, _e=None):
        s = self.tree.selection()
        if not s:
            return
        iid = s[0]
        if iid.startswith("pg:"):
            self.goto_page(int(iid[3:]))
        elif iid.startswith("part:"):
            pid = iid[5:]
            for i, pg in enumerate(self.pages):
                if pg.part == pid:
                    return self.goto_page(i)
        elif iid.startswith("h:"):
            _, pid, hid = iid.split(":", 2)
            pos = self.builder.heading_pos.get((pid, hid))
            if pos:
                self.goto_page(pos[0], pos[1] * self.zoom)

    def _tree_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        sh = self._sel_heading()
        if not sh:
            return
        pid, hid, h = sh
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="제목 바꾸기…", command=self.toc_rename)
        m.add_command(label="이 절 다시 넣기" if h["hidden"] else "이 절 빼기 (하위 절 포함)", command=self.toc_hide,
                      state="disabled" if h["parent_hidden"] else "normal")
        m.add_separator()
        m.add_command(label="아래에 같은 수준 절 추가…", command=lambda: self.toc_add(False))
        if h["level"] < 3:
            m.add_command(label="이 절의 하위 절 추가…", command=lambda: self.toc_add(True))
        if h["custom"]:
            m.add_command(label="추가한 절 삭제", command=self.toc_delete)
        m.add_separator()
        m.add_command(label=("새 쪽에서 시작 해제" if h["newpage"] else "새 쪽에서 시작"), command=self.toc_newpage,
                      state="disabled" if h["level"] == 1 else "normal")
        m.tk_popup(e.x_root, e.y_root)

    # ── 목차 편집 ─────────────────────────────────────────
    def _need_heading(self):
        sh = self._sel_heading()
        if not sh:
            messagebox.showinfo("목차 편집", "왼쪽 목차에서 절을 먼저 고르세요.", parent=self.root)
        return sh

    def toc_rename(self):
        sh = self._need_heading()
        if not sh:
            return
        pid, hid, h = sh
        t = simpledialog.askstring("제목 바꾸기", "절 제목", initialvalue=h["title"], parent=self.root)
        if t and t.strip():
            self.proj.rename_heading(pid, hid, t.strip())
            self.rebuild()

    def toc_hide(self):
        sh = self._need_heading()
        if not sh or sh[2]["parent_hidden"]:
            return
        pid, hid, h = sh
        if not h["hidden"] and not messagebox.askyesno(
                "절 빼기", f"'{h['title']}' 절을 보고서에서 뺄까요?\n(입력한 값은 지우지 않고, 다시 넣으면 그대로 나옵니다)",
                parent=self.root):
            return
        self.proj.toggle(pid, "hidden", hid)
        self.rebuild()

    def toc_add(self, child=None):
        sh = self._need_heading()
        if not sh:
            return
        pid, hid, h = sh
        if child is None:
            child = h["level"] == 1
        lv = min(3, h["level"] + 1) if child else max(2, h["level"])
        t = simpledialog.askstring("절 추가", f"새 절 제목 ({'하위 절' if child else '같은 수준'}, 번호는 자동)",
                                   parent=self.root)
        if not t or not t.strip():
            return
        cid = self.proj.add_custom(pid, hid, t.strip(), lv)
        self.rebuild()
        if self.tree.exists(f"h:{pid}:{cid}"):
            self.tree.selection_set(f"h:{pid}:{cid}")

    def toc_delete(self):
        sh = self._need_heading()
        if not sh:
            return
        pid, hid, h = sh
        if not h["custom"]:
            return messagebox.showinfo("목차 편집", "처음 틀에 있던 절은 삭제 대신 [빼기]를 쓰세요.", parent=self.root)
        if messagebox.askyesno("절 삭제", f"추가한 절 '{h['title']}' 과 그 안의 입력값을 지울까요?", parent=self.root):
            self.proj.remove_custom(pid, hid)
            self.rebuild()

    def toc_newpage(self):
        sh = self._need_heading()
        if not sh or sh[2]["level"] == 1:
            return
        self.proj.toggle(sh[0], "newpage", sh[1])
        self.rebuild()

    def goto_page(self, i, y_in_page=0):
        if not self.page_tops:
            return
        total = self.cv.bbox("all")
        if not total:
            return
        h = self.cv.cget("scrollregion").split()
        H = float(h[3]) if len(h) == 4 else total[3]
        self.cv.yview_moveto(max(0, (self.page_tops[i] + y_in_page - 10) / H))

    def _fill_side(self):
        self.parts_lb.delete(0, "end")
        for p in self.proj.parts:
            self.parts_lb.insert("end", p["name"])
        for k, lb in self.src_lb.items():
            lb.delete(0, "end")
            for f in self.proj.sources.get(k, []):
                lb.insert("end", os.path.basename(f))
        self.folder_lbl.config(text=self.proj.folder or "아직 없음 — [만들기·고르기]로 폴더를 정하면 하위 폴더가 생깁니다")
        self._fill_basis()

    # ── 마우스 ────────────────────────────────────────────
    def _hit(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for x0, y0, x1, y1, key in reversed(self.hits):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return (x0, y0, x1, y1, key)
        return None

    def _motion(self, e):
        h = self._hit(e)
        if h == self._hover:
            return
        self.cv.delete("hover")
        self._hover = h
        if h:
            self.cv.create_rectangle(h[0] - 1, h[1] - 1, h[2] + 1, h[3] + 1, outline=ORANGE, width=2, tags="hover")
            self.cv.config(cursor="hand2")
            f = self.proj.field(h[4])
            b = self.proj.basis.get(h[4])
            self.st_msg.config(text=f"{f.get('label', h[4])} — 클릭하여 입력"
                               + (f"   📌 근거: {b['src']} · {b['how'][:80]}" if b else ""))
        else:
            self.cv.config(cursor="")
            self.st_msg.config(text="")

    def _click(self, e):
        h = self._hit(e)
        if h:
            self.edit_key(h[4])

    def _wheel(self, e):
        if e.state & 0x4:     # Ctrl + 휠 = 배율
            i = min(range(len(ZOOMS)), key=lambda j: abs(ZOOMS[j] - self.zoom * 100))
            i = max(0, min(len(ZOOMS) - 1, i + (1 if e.delta > 0 else -1)))
            return self.set_zoom(ZOOMS[i] / 100)
        self.cv.yview_scroll(int(-e.delta / 40) or (-1 if e.delta > 0 else 1), "units")

    # ── 입력 ──────────────────────────────────────────────
    def asset_dir(self):
        if self.proj.folder:
            from . import folders
            return folders.asset_dir(self.proj.folder)
        if not self.proj.path:
            return None
        return os.path.splitext(self.proj.path)[0] + "_자료"

    def edit_key(self, key):
        f = self.proj.field(key)
        title_part = ""
        if "/" in key:
            pid = key.split("/")[0]
            title_part = next((p["name"] for p in self.proj.parts if p["id"] == pid), "")
        if title_part:
            f = dict(f, label=f"{f.get('label', key)}  ({title_part})")
        if key in self.proj.basis:
            f = dict(f, _basis=self.proj.basis_text(key))
        v = editors.edit(self.root, key, f, self.proj.get(key), self.asset_dir())
        if v is None:
            return
        if v != self.proj.get(key):
            self.proj.mark_edited(key)
        self.proj.set(key, v)
        self.rebuild(keep=True)

    def next_empty(self):
        """지금 보이는 곳 다음의 빈 칸으로 이동해 입력 창을 연다"""
        if not self.hits:
            return
        cur = self.cv.canvasy(0) + 5
        empty = []
        seen = set()
        for pi, pg in enumerate(self.pages):
            for it in pg.items:
                if it[0] == "box" and not it[6] and it[5] not in seen:
                    seen.add(it[5])
                    empty.append((self.page_tops[pi] + it[2] * self.zoom, pi, it[2], it[5]))
        if not empty:
            return messagebox.showinfo("다음 빈 칸", "모든 칸을 입력했습니다.", parent=self.root)
        nxt = next((e for e in empty if e[0] > cur + 20), empty[0])
        self.goto_page(nxt[1], nxt[2] * self.zoom - 80)
        self.root.after(50, lambda: self.edit_key(nxt[3]))

    # ── 구역 ──────────────────────────────────────────────
    def _part_idx(self):
        s = self.parts_lb.curselection()
        return s[0] if s else None

    def part_add(self):
        n = simpledialog.askstring("구역 추가", "구역 이름 (예: 포디움 및 지하층)", parent=self.root)
        if n and n.strip():
            self.proj.add_part(n.strip())
            self.rebuild()

    def part_rename(self):
        i = self._part_idx()
        if i is None:
            return
        p = self.proj.parts[i]
        n = simpledialog.askstring("이름 변경", "구역 이름", initialvalue=p["name"], parent=self.root)
        if n and n.strip():
            p["name"] = n.strip()
            self.proj.dirty = True
            self.rebuild()

    def part_del(self):
        i = self._part_idx()
        if i is None:
            return
        if len(self.proj.parts) == 1:
            return messagebox.showinfo("구역", "구역은 하나 이상 있어야 합니다.", parent=self.root)
        p = self.proj.parts[i]
        if messagebox.askyesno("구역 삭제", f"'{p['name']}' 구역과 그 안의 입력값을 모두 지울까요?", parent=self.root):
            self.proj.remove_part(p["id"])
            self.rebuild()

    def part_move(self, d):
        i = self._part_idx()
        ps = self.proj.parts
        if i is None or not (0 <= i + d < len(ps)):
            return
        ps[i], ps[i + d] = ps[i + d], ps[i]
        self.proj.dirty = True
        self.rebuild()
        self.parts_lb.selection_set(i + d)

    # ── 입력 자료 ─────────────────────────────────────────
    def src_add(self, k):
        ps = filedialog.askopenfilenames(parent=self.root, title=dict((a, b) for a, b, _ in T.SOURCES)[k])
        lst = self.proj.sources.setdefault(k, [])
        new = [p for p in ps if p not in lst]
        if new:
            lst += new
            self.proj.dirty = True
            self.rebuild()

    def apply_sources(self):
        """입력 자료 분석 → 결과 확인 창 → 고른 항목을 칸에 넣기"""
        from . import sources as SRC
        if not any(self.proj.sources.values()):
            return messagebox.showinfo("보고서에 입히기", "먼저 '입력 자료'에 파일을 추가하세요.", parent=self.root)
        folder = self.asset_dir()
        if not folder:
            if not messagebox.askyesno("보고서에 입히기", "Midas 그림을 보관하려면 프로젝트를 먼저 저장해야 합니다.\n지금 저장할까요?",
                                       parent=self.root) or not self.save_as():
                return
            folder = self.asset_dir()
        self.root.config(cursor="watch")
        try:
            props, msgs = SRC.analyze(self.proj.sources, folder,
                                      log=lambda s: (self.st_msg.config(text=s), self.root.update()))
        finally:
            self.root.config(cursor="")
            self.st_msg.config(text="")
        if not props:
            return messagebox.showinfo("보고서에 입히기", "넣을 수 있는 값을 찾지 못했습니다.\n\n" + "\n".join(msgs),
                                       parent=self.root)
        dlg = editors.ApplyDialog(self.root, self.proj, props, msgs)
        self.root.wait_window(dlg)
        if dlg.result:
            self.rebuild()
            self.st_msg.config(text=f"{dlg.result}개 칸에 넣었습니다.")

    def src_del(self, k):
        s = self.src_lb[k].curselection()
        if s:
            del self.proj.sources[k][s[0]]
            self.proj.dirty = True
            self.rebuild()

    def src_open(self, k):
        s = self.src_lb[k].curselection()
        if s:
            editors.open_path(self.proj.sources[k][s[0]])

    # ── 파일 ──────────────────────────────────────────────
    def _ask_save(self):
        if not self.proj.dirty:
            return True
        r = messagebox.askyesnocancel("저장", "수정한 내용을 저장할까요?", parent=self.root)
        if r is None:
            return False
        return self.save() if r else True

    def new(self):
        if self._ask_save():
            self.proj = ReportProject()
            self.rebuild(keep=False)

    def open(self, path=None):
        if not self._ask_save():
            return
        path = path or filedialog.askopenfilename(parent=self.root, title="구조계산서 열기",
                                                  filetypes=[("Structure Report", f"*{EXT}"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            self.proj = ReportProject.load(path)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("열기", f"파일을 열지 못했습니다.\n{e}", parent=self.root)
        self.rebuild(keep=False)

    def save(self):
        if not self.proj.path:
            return self.save_as()
        try:
            self.proj.save()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("저장", f"저장하지 못했습니다.\n{e}", parent=self.root)
            return False
        self.st_msg.config(text="저장했습니다.")
        self.rebuild()
        return True

    def save_as(self):
        nm = (self.proj.get("project_name") or "구조계산서").replace("/", "_")
        p = filedialog.asksaveasfilename(parent=self.root, title="다른 이름으로 저장", defaultextension=EXT,
                                         initialfile=f"{nm} 구조계산서{EXT}",
                                         filetypes=[("Structure Report", f"*{EXT}")])
        if not p:
            return False
        self.proj.path = p
        return self.save()

    def export_docx(self):
        from . import export_docx as X
        nm = (self.proj.get("project_name") or "구조계산서").replace("/", "_")
        p = filedialog.asksaveasfilename(parent=self.root, title="Word 내보내기", defaultextension=".docx",
                                         initialfile=f"{nm} 구조계산서.docx", filetypes=[("Word", "*.docx")])
        if not p:
            return
        self.root.config(cursor="watch")
        self.st_msg.config(text="Word 파일을 만드는 중…")
        self.root.update()
        try:
            missing = X.export(self.proj, p, log=lambda s: (self.st_msg.config(text=s), self.root.update()))
        except Exception as e:  # noqa: BLE001
            import traceback
            return messagebox.showerror("Word 내보내기", f"{e}\n\n{traceback.format_exc()[-1200:]}", parent=self.root)
        finally:
            self.root.config(cursor="")
        msg = f"저장했습니다.\n{p}\n\nWord 에서 열고 목차에서 F9(필드 업데이트)를 누르면 쪽 번호가 채워집니다."
        if missing:
            msg += "\n\n넣지 못한 첨부:\n- " + "\n- ".join(missing[:10])
        if messagebox.askyesno("Word 내보내기", msg + "\n\n지금 열까요?", parent=self.root):
            editors.open_path(p)
        self.st_msg.config(text="")

    def close(self):
        if self._ask_save():
            self.root.destroy()


def open_structure_report(parent=None, username=""):
    """StrCAD 런처에서 창으로 열기 → App"""
    win = tk.Toplevel(parent) if parent is not None else tk.Tk()
    app = StructureReportApp(win, username=username, embedded=parent is not None)
    try:
        win.lift()
        win.focus_force()
    except Exception:  # noqa: BLE001
        pass
    return app


def main():
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    app = StructureReportApp(root)
    files = [f for f in sys.argv[1:] if f.lower().endswith(EXT)]
    if files:
        root.after(100, lambda: app.open(files[0]))
    root.mainloop()
