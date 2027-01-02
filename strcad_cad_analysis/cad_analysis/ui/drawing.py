"""도면 화면 공통 — CAD Analysis(도면 분석) 와 BDOI(현장조사) 가 같이 쓰는 바탕

여기 있는 것: 창 틀 · 도면 그리기 · 확대/이동 · 영역 고르기 · DB 열기/저장 · 되돌리기 · 스냅 · 부재 선택과 정보 창 · 축척
없는 것    : 도면 분석 = ui/analysis_ui.py · ui/stage_ui.py · ui/member_edit.py (CAD Analysis 만)
             현장조사 = survey/survey_app.py · survey/mobile_ui.py · survey/damage_ui.py (BDOI 만)
두 프로그램이 다르게 하는 곳은 아래 '프로그램별로 채우는 자리' 의 함수를 각자 다시 정함
"""
from __future__ import annotations

import copy
import math
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from cad_analysis.common import settings as S
from cad_analysis.common import db
from cad_analysis.recog import topology as T
from cad_analysis.recog.arch import classify_arch_layers, ARCH_DEFAULTS
from cad_analysis.recog.classifier import classify_layers, fallback_auto
from cad_analysis.ui.dialogs import CoordDialog, DbDialog, TextWindow, SaveDialog
from cad_analysis.recog.osnap import OSnap, MODES as OS_MODES, MODE_KO, RANK
from cad_analysis.sched import schedule as SC
from cad_analysis.recog.dxf_loader import load_drawing
from cad_analysis.recog.geometry import dist_point_seg, point_in_poly
from cad_analysis.common.model import KIND_KO, SRC_KO, SRC_LABEL, SRC_USER, CoordSystem, role_valid
from cad_analysis.common.ollama_client import OllamaClient, OllamaError
from cad_analysis.recog.region import detect_plans, robust_extents
from cad_analysis import theme as TH
from cad_analysis.survey import sheets as SH
from cad_analysis.ui.source_ui import SourceMixin
from cad_analysis.ui.result_sel import ResultSelMixin
from cad_analysis.ui.works import WorksMixin
from cad_analysis.sched.sched_app import ScheduleMixin

COLORS = {"column": "#d62828", "girder": "#1d4ed8", "beam": "#15803d", "wall": "#374151", "masonry": "#b45309"}
ALL_KINDS = ("column", "girder", "beam", "wall", "masonry")
SEL = TH.DRAW_SEL
BG = "#ffffff"
FONT = TH.FONT
FONT_B = TH.FONT_B
KO2KIND = {v: k for k, v in KIND_KO.items()}

HELP_KEYS = """마우스
  휠                 확대 / 축소
  드래그(선택 도구)   화면 이동
  가운데·오른쪽 드래그  화면 이동
  클릭               부재 선택

키보드
  F3        객체 스냅 켜기/끄기
  Esc       하던 것 취소
  Delete    선택 부재 삭제
  Ctrl+S    저장
  Ctrl+Shift+S  클릭 선택 / 드래그 선택 바꾸기
  Ctrl+Z    되돌리기
  Ctrl+Y    다시실행
"""


def main_gc(root):
    """버려진 것 치우기(gc)를 본 화면 스레드에서만 — 작업 스레드가 버려진 창 변수 · 그림을 치우면 화면이 멈추거나 프로그램이 꺼질 수 있음"""
    import gc
    top = root._root()
    if getattr(top, "_gc_on", False):
        return
    top._gc_on = True
    gc.disable()

    def tick():
        a, b, c = gc.get_count()
        if a > 700:
            gc.collect(2 if c > 10 else 1 if b > 10 else 0)
        top.after(500, tick)
    top.after(500, tick)


class DrawingApp(SourceMixin, ResultSelMixin, WorksMixin, ScheduleMixin):
    def __init__(self, root: tk.Misc):
        self.root = root
        self.cfg = S.load()
        self.dd = None            # full drawing (preview)
        self.plans = []
        self.region = None
        self.sub = None           # cropped drawing used for the analysis
        self._roles = {}
        self.res = None
        self.members = []
        self.sel = None
        self.cs = CoordSystem()
        self.mode = None          # None / "preview" / "result"
        self.region_label = ""
        self.region_name, self._region_named = "", False
        self.analysis_kind = "struct"   # struct 구조도면 / arch 건축도면
        self.db_id = None
        self.db_name = ""
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self.q = queue.Queue()
        self.busy = False
        self.pick_origin = False
        self.grid_pts = []
        # view
        self.s, self.ox, self.oy = 1.0, 0.0, 0.0
        self._press = None        # (sx, sy, last_sx, last_sy, moved)
        self._mv = None           # move-tool drag state
        self._line_start = None   # 스냅 표시: 선부재의 시작점 (ui/member_edit.py)
        self._axpick = None       # 축으로 읽을 선 고르기 (axes_ui.AxisPicker)
        self._fit_view = None     # 마지막 '전체보기' 때의 (배율, x, y) — 창 크기가 바뀌면 다시 맞춤
        self._region_drag = None
        self._snap = None
        self.osnap = None
        self.project = ""         # 프로젝트(건물) — groups drawings for the ‹ n/N › pager

        root.title(self.WIN_TITLE)
        try:
            root.geometry("1440x880")
            root.minsize(1100, 680)
        except tk.TclError:
            pass
        TH.apply(root)
        TH.set_icon(root)
        main_gc(root)
        self._source_init()
        self._rs_init()
        self._works_init()
        self._init_vars()
        self._build()
        self._poll()
        self.root.after(200, self._refresh_models)
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.protocol("WM_DELETE_WINDOW", self._on_close)
        for seq, fn in (("<Escape>", self._esc), ("<Delete>", lambda e: self.delete_selected()),
                        ("<Control-z>", lambda e: self.undo()), ("<Control-y>", lambda e: self.redo()),
                        ("<F3>", self._toggle_osnap),
                        ("<Control-s>", self._ctrl_s), ("<Control-S>", self._ctrl_s),
                        ("<Control-Shift-s>", self.toggle_drag_select),     # 클릭 ↔ 드래그 선택
                        ("<Control-Shift-S>", self.toggle_drag_select)):
            root.bind(seq, fn)

    # ================================================================== 프로그램별로 채우는 자리
    # CAD Analysis (ui/app.py) 와 BDOI (survey/bdoi_app.py) 는 서로를 모름 — 다른 점은 아래 함수·글만 바꿔 씀
    WIN_TITLE = TH.APP_NAME
    OPEN_HINT = "영역(파란 박스)을 클릭해서 고르세요."             # DXF 를 연 뒤 로그
    REGION_HINT = ""                                          # 영역을 고른 뒤 상태줄 끝에 붙는 글
    BG_HELP = "도면 그림 파일을 원래 자리에 돌려놓거나 원본 도면을 다시 여세요."      # 바탕 그림이 없을 때
    NEW_SHEET = {}                                            # NewSheetDialog 에 넘기는 옵션
    INFO_MORE = ()                                            # 부재 정보(Property) 에 더 보일 줄
    KEYS_TEXT = HELP_KEYS

    def _build_ribbon(self):
        """머리줄 아래 메뉴"""

    def _build_side(self, right, left):
        """오른쪽 목록 자리에 바꿔 띄우는 창들"""

    def _view_items(self):
        """보기 ▾ 에 더 넣을 켜기/끄기 → ((글, 변수), …)"""
        return ()

    def _ai_options(self, f):
        """AI 설정 창 위쪽에 더 넣을 것"""

    def _cfg_extra(self):
        """설정 파일에 같이 저장할 값"""
        return {}

    def _tab_key(self):
        """지금 메뉴 탭 이름"""
        return None

    def _goto_tab(self, key):
        """그 메뉴 탭으로"""

    def _tab_changed(self, _e=None):
        if not hasattr(self, "status"):             # 화면을 만드는 중
            return
        self._line_start = None
        self._snap = None
        self._tool_changed()
        self.redraw_soon()

    def _survey_tab(self):
        """검측위치를 찍는 화면인가 (BDOI)"""
        return False

    def _edit_tab(self):
        """부재 편집 도구가 켜져 있나 (CAD Analysis › 🧱 Member)"""
        return False

    def _active_tool(self):
        return "select"

    def _tool_changed(self):
        self._line_start = None
        self.cv.config(cursor="crosshair")

    def _tool_down(self, e):
        """왼쪽 버튼 누름 (선택 말고 다른 도구)"""

    def _tool_click(self, x, y):
        """도면 클릭 → 도구가 처리했으면 True"""
        return False

    def _tool_motion(self, x, y, e):
        """마우스 이동 → 처리했으면 True"""
        return False

    def _work_closed(self):
        """다른 도면을 열기 전 — 하던 작업 화면 닫기 (단계 인식 등)"""

    def _preview_opened(self):
        """DXF·PDF 를 열어 영역 고르기 화면이 됨"""

    def _result_opened(self):
        """도면(self.res)이 바뀜"""

    def _ns_opened(self, o):
        """새 도면(빈 도면·사진)을 만들어 저장한 뒤"""

    def _data_changed(self):
        """부재·검측·부재리스트가 바뀜 (편집 · 되돌리기)"""

    def _draw_extra(self):
        """부재 위에 더 그릴 것"""

    def _draw_sel_extra(self):
        """선택 표시를 더 그릴 것"""

    def _info_more(self, m):
        """부재 정보(Property)의 INFO_MORE 줄 채우기"""


    # ------------------------------------------------------------------ 화면 만들기
    def _init_vars(self):
        """화면에서 쓰는 켜기/끄기 값 — 프로그램별로 더 필요한 것은 그쪽 _init_vars 에서 덧붙임"""
        self.show = {k: tk.BooleanVar(value=True) for k in ALL_KINDS}
        self.show_slab = tk.BooleanVar(value=True)
        self.show_bg = tk.BooleanVar(value=True)
        self.show_grid = tk.BooleanVar(value=True)
        self.show_names = tk.BooleanVar(value=True)
        self.show_outline = tk.BooleanVar(value=True)
        self.show_nodes = tk.BooleanVar(value=False)
        self.show_photo = tk.BooleanVar(value=True)
        self.model_cbs, self.ai_states = [], []                 # AI 모델 목록 · 연결 표시 (있는 화면에서만 채움)
        self._bgimg = SH.BgImage()
        self._bgimg.on_ready = lambda: self.redraw()            # PDF 도면: 확대한 곳을 선명하게 다시 그린 뒤
        self._calib = None
        self.use_ai = tk.BooleanVar(value=self.cfg["use_ollama"])
        self.host = tk.StringVar(value=self.cfg["ollama_host"])
        self.model = tk.StringVar(value=self.cfg["ollama_model"])
        osc = self.cfg.get("osnap", {})
        self.os_on = tk.BooleanVar(value=osc.get("on", True))
        self.os_modes = {k: tk.BooleanVar(value=osc.get(k, d)) for k, d in
                         (("node", True), ("end", True), ("mid", True), ("int", True), ("per", True),
                          ("nea", False), ("grid", True), ("member", True))}
        self.snap_px = tk.IntVar(value=osc.get("px", 10))

    def _build(self):
        self._build_header()
        self._build_ribbon()

        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True)
        self.pw = pw
        self.left_dock = ttk.Frame(pw, width=320)          # 목록 '양쪽' 일 때 왼쪽 Works (Tree Menu 2)
        left = ttk.Frame(pw)
        right = ttk.Frame(pw, width=430)
        pw.add(left, weight=4)
        pw.add(right, weight=1)

        self._build_view_tabs(left)                         # 📐 2D 도면 | 🧊 3D 모델 탭
        self.cv = tk.Canvas(left, bg=BG, highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        bar = ttk.Frame(left)
        bar.pack(fill="x")
        self._build_view_menu(bar)
        self.coord_lbl = ttk.Label(bar, text="", anchor="w", font=("Consolas", 9))
        self.coord_lbl.pack(side="left", fill="x", expand=True)
        self.os_lbl = ttk.Label(bar, text="", anchor="e", font=FONT)
        self.os_lbl.pack(side="right", padx=6)
        self._os_status()
        cv = self.cv
        cv.bind("<ButtonPress-1>", self._b1_down)
        cv.bind("<B1-Motion>", self._b1_move)
        cv.bind("<ButtonRelease-1>", self._b1_up)
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            cv.bind(b, self._pan_start)
        for b in ("<B2-Motion>", "<B3-Motion>"):
            cv.bind(b, self._pan_move)
        for b in ("<ButtonRelease-2>", "<ButtonRelease-3>"):
            cv.bind(b, lambda e: self.redraw())
        cv.bind("<Double-Button-1>", self._dbl)
        cv.bind("<MouseWheel>", self._wheel)
        cv.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, 1.2))
        cv.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, 1 / 1.2))
        cv.bind("<Motion>", self._motion)
        cv.bind("<Configure>", self._cv_resized)

        self.info_box = ttk.Frame(right)
        self.info_box.pack(fill="both", expand=True)
        self._build_works(self.info_box, "Works (목록)")          # 오른쪽 목록 = 메인
        self._build_works(self.left_dock, "Works 2")             # 왼쪽 목록 (보기 ▾ › 목록 양쪽)
        self._build_prop()                                       # 부재 정보 = 목록 오른쪽 클릭 › Property
        if self.list_dock.get() == "both":
            pw.insert(0, self.left_dock, weight=1)
        self._build_side(right, left)                            # 프로그램별 오른쪽 창 (단계 인식 · 부재리스트 / 검측 입력)

        lf = tk.Frame(self.root, bg=TH.LINE)
        lf.pack(fill="x", side="bottom", before=pw)       # 로그·상태줄은 창이 작아도 항상 보이게 (아래부터 자리 확보)
        self.log_txt = tk.Text(lf, height=3, font=TH.FONT_MONO, bg=TH.PANEL, fg=TH.MUTED, relief="flat",
                               padx=10, pady=4, highlightthickness=0)
        self.log_txt.pack(fill="x", side="left", expand=True, pady=(1, 0))
        sbar = tk.Frame(self.root, bg=TH.LINE)
        sbar.pack(fill="x", side="bottom", before=lf)
        self.prog = ttk.Progressbar(sbar, mode="indeterminate", length=220)
        self.prog_lbl = ttk.Label(sbar, text="", style="Status.TLabel", foreground=TH.TOP_HI)
        self.status = ttk.Label(sbar, text="도면을 열거나 DB에서 불러오세요.", anchor="w",
                                style="Status.TLabel")
        self.status.pack(side="left", fill="x", expand=True)

    def _build_header(self):
        from cad_analysis import __version__
        hd = self._hd_logo(TH.APP_SUB)
        self.hd_doc = tk.Label(hd, text="도면을 열거나 DB에서 불러오세요", bg=TH.NAVY, fg=TH.TOP_SUB, font=TH.FONT_M)
        self.hd_doc.pack(side="left")
        tk.Label(hd, text=f"v{__version__}", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT_MONO).pack(side="right", padx=(6, 16))
        self.hd_ai = tk.Label(hd, text="● AI 확인 중", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT)
        self.hd_ai.pack(side="right", padx=6)
        self.hd_lic = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT, cursor="hand2")
        self.hd_lic.pack(side="right", padx=10)
        self.hd_lic.bind("<Button-1>", lambda e: self.help_license())
        self.root.after(200, self._show_license)

    def _hd_logo(self, sub):
        """머리줄 왼쪽: 파란 사각 로고 + StrCAD + 부제(연파랑) + 구분선 — CAD Analysis · BDOI 같이 씀"""
        return TH.header(self.root, sub)

    @staticmethod
    def _grp(parent, title):
        """리본 묶음 — 제목만 있고 테두리 없음, 묶음 사이는 세로 구분선 (theme: Grp.TLabelframe)"""
        if parent.winfo_children():
            tk.Frame(parent, bg=TH.LINE, width=1).pack(side="left", fill="y", padx=(4, 4), pady=(6, 4))
        g = ttk.LabelFrame(parent, text=title, padding=(4, 2, 4, 4), style="Grp.TLabelframe")
        g.pack(side="left", fill="y", padx=2)
        return g

    @staticmethod
    def _big(parent, text, cmd, w=9, accent=False):
        """리본 큰 버튼 — 글자 첫 줄의 그림 문자(📂 …)는 선 아이콘으로 바뀜 (theme.EMOJI_ICON)"""
        key, rest = TH.split_icon(text)
        im = TH.icon(key, white=accent) if key else None
        b = ttk.Button(parent, text=rest if im is not None else text, command=cmd, width=w,
                       style="RibbonAccent.TButton" if accent else "Ribbon.TButton")
        if im is not None:
            b.configure(image=im, compound="top")
            b._icon = im
        b.pack(side="left", padx=2, pady=2, fill="y")
        return b

    def _build_view_menu(self, bar):
        """보기 (부재 표시·원도면선·화면) — 화면 아래 줄의 👁 보기 ▾ 에서 언제든."""
        mb = ttk.Menubutton(bar, text="👁 보기 ▾", direction="above")
        mn = tk.Menu(mb, tearoff=0)
        mb["menu"] = mn
        for k in ALL_KINDS:
            mn.add_checkbutton(label=KIND_KO[k], variable=self.show[k], command=self.redraw)
        mn.add_checkbutton(label="슬래브", variable=self.show_slab, command=self.redraw)
        mn.add_separator()
        for t, v in (("캐드 도면(원도면선)", self.show_bg), ("그리드", self.show_grid), ("기둥외곽", self.show_outline),
                     ("부재명", self.show_names), ("절점", self.show_nodes),
                     ("배경 사진", self.show_photo), *self._view_items()):
            mn.add_checkbutton(label=t, variable=v, command=self.redraw)
        mn.add_separator()
        mn.add_command(label="🗺 캐드 도면 켜기/끄기", command=self.toggle_cad)
        mn.add_radiobutton(label="목록: 오른쪽만", value="right", variable=self.list_dock, command=self.set_dock)
        mn.add_radiobutton(label="목록: 양쪽 (왼쪽+오른쪽)", value="both", variable=self.list_dock, command=self.set_dock)
        mn.add_command(label="⛶ 전체보기", command=self.fit)
        mn.add_command(label="＋ 확대", command=lambda: self._zoom_at(self.cv.winfo_width() / 2,
                                                                    self.cv.winfo_height() / 2, 1.5))
        mn.add_command(label="－ 축소", command=lambda: self._zoom_at(self.cv.winfo_width() / 2,
                                                                    self.cv.winfo_height() / 2, 1 / 1.5))
        mn.add_command(label="📐 좌표계…", command=self.coord_dialog)
        mn.add_separator()
        mn.add_command(label="범례: 실선 = 도면 표기 이름 · 점선 = 추정/미표기 · ◆ = 형상판별", state="disabled")
        mb.pack(side="left", padx=(4, 2))
        # 원본(캐드 도면선 · PDF/사진 배경)만 바로 켜고 끄는 버튼 — 보기 메뉴와 따로 (수시로 껐다 켰다)
        self.show_orig = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="📄 원본", variable=self.show_orig, style="Toolbutton",
                        command=self.toggle_original).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="⛶", width=3, command=self.fit).pack(side="left")
        self.sel_mode_lbl = tk.Label(bar, text="☝ 클릭 선택 (Ctrl+Shift+S)", fg="#1d4ed8", bg=TH.PANEL, cursor="hand2",
                                     font=(TH.FAM, 9, "bold"))
        self.sel_mode_lbl.pack(side="left", padx=8)
        self.sel_mode_lbl.bind("<Button-1>", lambda e: self.toggle_drag_select())

    def _popup(self, attr, title):
        """설정 팝업 (한 번 만들고 닫으면 숨김) → (창, 새로 만들었는지)"""
        w = getattr(self, attr, None)
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            return w, False
        w = tk.Toplevel(self.root)
        w.title(title)
        w.transient(self.root)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", lambda: (self._save_cfg(), w.withdraw()))
        w.bind("<Escape>", lambda e: (self._save_cfg(), w.withdraw()))
        setattr(self, attr, w)
        return w, True

    def _place_popup(self, w):
        w.update_idletasks()
        x = self.root.winfo_pointerx() - 40
        y = self.root.winfo_pointery() + 20
        w.geometry(f"+{max(0, x)}+{max(0, y)}")

    def ai_settings(self):
        """⚙ AI 설정 — Ollama 주소 · 모델 (CAD Analysis 는 위에 AI 검토 항목도)"""
        w, new = self._popup("_ai_win", "AI 설정")
        if new:
            f = ttk.Frame(w, padding=12)
            f.pack(fill="both")
            self._ai_options(f)
            ttk.Label(f, text="Ollama (AI 모델)", font=TH.FONT_B).pack(anchor="w", pady=(10, 2))
            of = ttk.Frame(f)
            of.pack(anchor="w")
            self._ollama_fields(of)
            ttk.Button(f, text="닫기", command=lambda: (self._save_cfg(), w.withdraw())).pack(anchor="e", pady=(12, 0))
            self._refresh_models()
        self._place_popup(w)

    def _ollama_fields(self, g):
        f = ttk.Frame(g)
        f.pack(side="left", padx=2)
        ttk.Checkbutton(f, text="Ollama", variable=self.use_ai, command=self._save_cfg).grid(row=0, column=0, sticky="w")
        st = ttk.Label(f, text="●", foreground="#999")
        st.grid(row=0, column=1, sticky="w")
        self.ai_states.append(st)
        ttk.Entry(f, textvariable=self.host, width=22).grid(row=0, column=2, columnspan=2, sticky="w")
        ttk.Label(f, text="모델").grid(row=1, column=0, sticky="w")
        cb = ttk.Combobox(f, textvariable=self.model, width=18)
        cb.grid(row=1, column=1, columnspan=2, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda e: self._save_cfg())
        self.model_cbs.append(cb)
        ttk.Button(f, text="⟳", width=3, command=self._refresh_models).grid(row=1, column=3, sticky="w")

    def _build_info(self, parent):
        info = ttk.LabelFrame(parent, text="부재 정보", padding=8)
        info.pack(fill="x", padx=2, pady=(4, 2))
        nm = ttk.Frame(info)
        nm.pack(fill="x")
        self.name_var = tk.StringVar(value="-")
        self.name_lbl = ttk.Label(nm, textvariable=self.name_var, font=(TH.FAM, 14, "bold"))
        self.name_lbl.pack(side="left")
        self.edit_btn = ttk.Button(nm, text="✎", width=3, command=self._edit_name)
        self.edit_btn.pack(side="left", padx=6)
        self.name_edit = ttk.Frame(nm)
        self.name_entry = ttk.Entry(self.name_edit, width=12, font=FONT_B)
        self.name_entry.pack(side="left")
        ttk.Button(self.name_edit, text="✔", width=3, command=self._edit_ok).pack(side="left", padx=2)
        ttk.Button(self.name_edit, text="✖", width=3, command=self._edit_cancel).pack(side="left")
        self.name_entry.bind("<Return>", lambda e: self._edit_ok())
        self.name_entry.bind("<Escape>", lambda e: self._edit_cancel())

        kf = ttk.Frame(info)
        kf.pack(fill="x", pady=(6, 0))
        ttk.Label(kf, text="종류", foreground="#555", font=FONT, width=11).pack(side="left")
        self.kind_var = tk.StringVar()
        self.kind_cb = ttk.Combobox(kf, textvariable=self.kind_var, state="disabled", width=8,
                                    values=[KIND_KO[k] for k in ALL_KINDS])
        self.kind_cb.pack(side="left")
        self.kind_cb.bind("<<ComboboxSelected>>", self._kind_changed)
        self.kind_note = ttk.Label(kf, text="", foreground="#888", font=FONT)
        self.kind_note.pack(side="left", padx=6)

        self.info_rows = {}
        grid = ttk.Frame(info)
        grid.pack(fill="x", pady=(4, 0))
        for r, key in enumerate(("크기", "길이 L(중심)", "순경간 ln", "시점", "종점", "중심", "각도", "절점",
                                 "레이어", "이름 근거", "도면 표기", "일람표", *self.INFO_MORE, "비고")):
            ttk.Label(grid, text=key, foreground="#555", font=FONT, width=11).grid(row=r, column=0, sticky="nw")
            v = tk.StringVar(value="")
            ttk.Label(grid, textvariable=v, font=FONT, wraplength=300, justify="left").grid(
                row=r, column=1, sticky="w")
            self.info_rows[key] = v

        sf = ttk.Frame(info)
        sf.pack(fill="x", pady=(6, 0))
        self.sel_lbl = ttk.Label(sf, text="")      # kept for compatibility (not shown)
        ttk.Label(sf, text="폭/b", font=FONT).pack(side="left")
        self.ed_w = tk.StringVar()
        ttk.Entry(sf, textvariable=self.ed_w, width=6).pack(side="left", padx=2)
        ttk.Label(sf, text="춤/h", font=FONT).pack(side="left")
        self.ed_d = tk.StringVar()
        ttk.Entry(sf, textvariable=self.ed_d, width=6).pack(side="left", padx=2)
        ttk.Button(sf, text="크기 적용", command=self.apply_size).pack(side="left", padx=2)
        ttk.Button(sf, text="i분리", width=5, command=lambda: self.detach_end(1)).pack(side="left")
        ttk.Button(sf, text="j분리", width=5, command=lambda: self.detach_end(2)).pack(side="left", padx=2)
        ttk.Button(sf, text="삭제", width=5, command=self.delete_selected).pack(side="left")

        df = ttk.LabelFrame(parent, text="일람표 단면 (Auto Table 그림)", padding=4)
        df.pack(fill="x", padx=2, pady=(2, 2))
        self.design_cv = tk.Canvas(df, height=190, bg=TH.SOFT, highlightthickness=1, highlightbackground=TH.LINE)
        self.design_cv.pack(fill="x")
        self.design_cv.bind("<Configure>", lambda e: self._draw_design())
        dbf = ttk.Frame(df)
        dbf.pack(fill="x", pady=(4, 0))
        ttk.Button(dbf, text="✎ 일람표 고치기", command=self.edit_design).pack(side="left")
        ttk.Button(dbf, text="Auto Table 에서 열기", command=self.edit_in_autotable).pack(side="left", padx=4)
        ttk.Label(parent, text="목록에서 부재를 오른쪽 클릭 › Property 로 이 창을 엽니다. 도면에서 부재를 고르면 여기 내용이 바뀝니다.",
                  font=(TH.FAM, 8), foreground="#6B7280", wraplength=360).pack(fill="x", padx=6, pady=4)

    # ------------------------------------------------------------------ 기본 동작
    def log(self, msg):
        self.q.put(("log", str(msg)))

    def _poll(self):
        """뒤에서 하던 일의 결과를 화면에 반영 — 하나가 실패해도 멈추지 않음
        (예전에는 오류가 한 번 나면 그 뒤로 불러온 도면이 화면에 안 떴음)"""
        if not self.root.winfo_exists():
            return
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log_txt.insert("end", payload + "\n")
                    self.log_txt.see("end")
                    self.status.config(text=("⏳ " if self.busy else "") + payload)
                elif kind == "call":
                    payload()
                    if not self.root.winfo_exists():        # 결과 처리 중에 창이 닫힘
                        return
        except queue.Empty:
            pass
        except Exception as e:      # noqa: BLE001 — 오류를 알리고 다음 일은 계속
            self.root.after(80, self._poll)
            self.log(f"⚠ 처리하지 못한 오류: {type(e).__name__}: {e}")
            self.root._root().report_callback_exception(*sys.exc_info())
            return
        self.root.after(80, self._poll)

    def _run_bg(self, fn, done=None, busy_msg="처리 중…"):
        if self.busy:
            return
        import gc
        gc.collect()          # 버려진 Tk 변수는 메인 스레드에서 정리 (작업 스레드에서 정리되면 경고)
        self.busy = True
        self.status.config(text=busy_msg)
        self.root.config(cursor="watch")
        self._busy_msg = busy_msg
        self.prog_lbl.config(text="⏳ " + busy_msg)
        self.prog.pack(side="right", padx=8, pady=2)
        self.prog_lbl.pack(side="right")
        self.prog.start(12)

        def work():
            try:
                r, err = fn(), None
            except Exception as e:      # noqa: BLE001 — show any failure to the user
                import traceback
                r, err = None, e
                self.log(traceback.format_exc())

            def fin():
                self.busy = False
                self.root.config(cursor="")
                self.prog.stop()
                self.prog.pack_forget()
                self.prog_lbl.pack_forget()
                if err:
                    messagebox.showerror("오류", str(err), parent=self.root)
                elif done:
                    done(r)
            self.q.put(("call", fin))
        threading.Thread(target=work, daemon=True).start()

    def _save_cfg(self):
        self.cfg.update(ollama_host=self.host.get().strip(), ollama_model=self.model.get().strip(),
                        use_ollama=self.use_ai.get(), **self._cfg_extra())
        S.save(self.cfg)

    def _client(self):
        if not self.use_ai.get() or not self.model.get().strip():
            return None
        return OllamaClient(self.host.get().strip(), self.model.get().strip())

    def _refresh_models(self):
        host = self.host.get().strip()

        def work():
            try:
                ms = OllamaClient(host).list_models()
            except OllamaError as e:
                ms = e

            def fin():
                # 확인 도중 닫힌 AI 설정 창의 글자·목록은 빼고 (닫힌 창을 고치려다 오류 나지 않게)
                self.ai_states = [w for w in self.ai_states if w.winfo_exists()]
                self.model_cbs = [c for c in self.model_cbs if c.winfo_exists()]
                if isinstance(ms, Exception):
                    for w in self.ai_states:
                        w.config(foreground=TH.NG)
                    self.hd_ai.config(text="● AI 꺼짐 (규칙 사용)", fg=TH.TOP_SUB)
                    self.log(f"Ollama 미연결 — 규칙 기반으로 동작합니다. ({host})")
                    return
                for cb in self.model_cbs:
                    cb["values"] = ms
                if ms and self.model.get() not in ms:
                    self.model.set(ms[0])
                for w in self.ai_states:
                    w.config(foreground=TH.OK if ms else TH.AMBER)
                self.hd_ai.config(text=f"● AI {self.model.get() or '모델 없음'}", fg="#7EE0A1" if ms else TH.AMBER)
                self.log(f"Ollama 연결됨: 모델 {len(ms)}개" + ("" if ms else " (ollama pull 로 모델 설치 필요)"))
                self._save_cfg()
            self.q.put(("call", fin))
        threading.Thread(target=work, daemon=True).start()

    def _set_dirty(self, v=True):
        self.dirty = v
        base = self.WIN_TITLE
        name = self.db_name or (os.path.basename(self.res.source_file) if self.res else "")
        self.root.title(f"{base} — {name}{' *' if v else ''}" if name else base)
        if hasattr(self, "hd_doc"):
            kind = {"arch": "건축도면", "struct": "구조도면"}.get(getattr(self.res, "kind", ""), "") if self.res else ""
            parts = [p for p in (self.project, name, kind) if p]
            self.hd_doc.config(text=("  ·  ".join(parts) + ("   ● 저장 안 됨" if v else "")) if parts
                               else "도면을 열거나 DB에서 불러오세요")

    def _confirm_discard(self):
        if not self.dirty:
            return True
        r = messagebox.askyesnocancel("저장", "지금 도면의 바뀐 내용이 저장되지 않았습니다. 저장할까요?",
                                      parent=self.root)
        if r is None:
            return False
        if r:
            return self.save_db()
        return True

    def _on_close(self):
        if self._confirm_discard():
            self.root.destroy()

    # ------------------------------------------------------------------ 도면 열기 · 영역
    def load_path(self, path):
        self._ensure_2d()
        self.log_txt.delete("1.0", "end")
        self.log(f"열기: {path}")

        def work():
            dd = load_drawing(path, progress=self.log)
            plans = detect_plans(dd)
            return dd, plans

        def done(r):
            self._work_closed()
            self._pre_bg = None
            self.set_style("dxf")
            self.dd, self.plans = r
            self._roles, self._roles_ok = {}, False
            self.res, self.members, self.sel = None, [], None
            self.db_id, self.db_name = None, ""
            self.region, self.region_label, self.sub = None, "", None
            self.undo_stack.clear(); self.redo_stack.clear()
            self._set_dirty(False)
            self._fill_tree(); self._show_info(None)
            self.mode = "preview"
            self._pv_osnap_build()
            n = len(self.plans)
            if n == 1:
                self.select_region(self.plans[0], "평면 1", quiet=True)
            self.fit()
            self.log(f"평면 후보 {n}개 — {self.OPEN_HINT} (드래그 = 영역 지정, 빈 곳 더블클릭 = 전체)")
            self._preview_opened()
        self._run_bg(work, done, "도면 읽는 중…")

    def select_region(self, rect, label="", quiet=False, ask=False):
        """영역 고르기 (고르기만 하고 분석은 하지 않음).
        ask=True (도면을 클릭·드래그해서 고를 때) → 영역 이름을 받음 = 저장되는 도면(층) 이름 · Story 의 Tracing Drawing"""
        x0, y0, x1, y1 = rect
        self.region = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        w, h = (self.region[2] - self.region[0]) / 1000, (self.region[3] - self.region[1]) / 1000
        self.region_name, self._region_named = label or "지정 영역", False
        if ask:
            if self.mode == "preview":
                self.redraw()
            self.region_name, self._region_named = self._ask_region_name(self.region, label or "지정 영역"), True
            label = self.region_name
        self.region_label = f"{label or '지정 영역'} ({w:,.1f} × {h:,.1f} m)"
        self.sub = None
        if self.mode == "preview":
            self.redraw()
        msg = f"선택: {self.region_label}{self.REGION_HINT}"
        self.status.config(text=msg)
        if not quiet:
            self.log(msg)

    def _mem_key(self, kind=None):
        return "layer_memory_arch" if (kind or self.analysis_kind) == "arch" else "layer_memory"

    def _roles_ctx(self, kind="struct"):
        """Tk 값은 메인 스레드에서 미리 읽어 둠 (백그라운드 스레드에서 Tk 변수를 읽으면 오류)."""
        return {"client": self._client(), "style": self.style_key(), "part": dict(ARCH_DEFAULTS, **self.cfg.get("arch", {}))["include_partitions"],
                "mem": dict(self.cfg.get(self._mem_key(kind), {}))}

    def _classify_roles(self, dd, kind="struct", ctx=None):
        """레이어 역할 자동 정리 (백그라운드에서 호출, ctx 는 _roles_ctx()) → {layer: (role, 근거)}."""
        ctx = ctx or {}
        client, style, part, mem = ctx.get("client"), ctx.get("style", "dxf"), ctx.get("part", False), ctx.get("mem", {})
        sums = dd.layer_summaries()
        if kind == "struct" and style in ("pdf", "jpg"):
            from cad_analysis.recog import pdf_vector as PV
            roles = PV.raster_roles(dd) if any(n.startswith("사진_") for n in dd.layers) else PV.guess_roles(dd)
        elif kind == "arch":
            roles = classify_arch_layers(sums, client, part, log=self.log)
        else:
            roles = fallback_auto(sums, classify_layers(sums, client, log=self.log))
        for k in roles:
            if k in mem and role_valid(mem[k]):
                roles[k] = (mem[k], "저장됨")
        return roles

    def _set_result(self, res, keep_cs=False):
        self._ensure_2d()
        self._work_closed()
        if not getattr(res, "orig", None) and self.sub is not None and str(res.source_file or "").lower().endswith((".dxf", ".dwg")):
            try:                                   # 원본 DXF (영역 안 모든 선·글자) — 다시 열거나 휴대폰에서도 '원본'으로
                from cad_analysis.recog import orig_dwg
                res.orig = orig_dwg.capture(self.sub, getattr(self, "hidden_layers", ()))
            except Exception as ex:     # noqa: BLE001
                self.log(f"원본 도면 담기 실패: {ex}")
        self.res = res
        self.analysis_kind = getattr(res, "kind", "struct") or "struct"
        if not getattr(res, "schedule", None):
            res.schedule = []
            SC.merge_estimate(res.schedule, res)
        self.members = res.members
        self.sel = None
        self.mode = "result"
        self.undo_stack.clear(); self.redo_stack.clear()
        self._grid_intersections()
        self.osnap = OSnap(res.background + res.grid)
        self._result_opened()
        self._fill_tree()
        self.fit()
        self._show_info(None)

    def _grid_intersections(self):
        pts = []
        g = self.res.grid if self.res else []
        for i in range(len(g)):
            a = g[i]
            for j in range(i + 1, len(g)):
                b = g[j]
                d1x, d1y = a.x2 - a.x1, a.y2 - a.y1
                d2x, d2y = b.x2 - b.x1, b.y2 - b.y1
                den = d1x * d2y - d1y * d2x
                if abs(den) < 1e-9 * (a.length * b.length + 1):
                    continue
                t = ((b.x1 - a.x1) * d2y - (b.y1 - a.y1) * d2x) / den
                u = ((b.x1 - a.x1) * d1y - (b.y1 - a.y1) * d1x) / den
                if -0.02 <= t <= 1.02 and -0.02 <= u <= 1.02:
                    pts.append((a.x1 + d1x * t, a.y1 + d1y * t))
        self.grid_pts = pts

    # ------------------------------------------------------------------ 빈 도면 · 사진 도면 · 축척
    def new_field_sheet(self, path="", mode="blank", confirmed=False, struct=False):
        """빈 도면 / 사진·PDF 배경 / 종이 도면 사진 인식으로 도면 만들기."""
        self._ns_struct = struct
        if self.busy or (not confirmed and not self._confirm_discard()):
            return
        if confirmed and not self._confirm_discard():
            return
        from cad_analysis.ui.dialogs import NewSheetDialog
        NewSheetDialog(self.root, self.project, self._ns_go, mode=mode, path=path, **self.NEW_SHEET)

    def _ns_go(self, o):
        if o["mode"] == "blank":
            res = SH.new_blank(o["w"], o["h"])
            self._ns_finish(res, o, f"빈 도면 {o['w']:g}×{o['h']:g} m")
            return
        if o.get("pdf"):
            self._ns_pdf(o)
            return
        from cad_analysis.recog import photo_plan as PP
        ok, why = PP.available()
        if not ok and (o["mode"] == "recognize" or o.get("warp")):
            if o["mode"] == "recognize":
                messagebox.showerror("도면 사진 인식", why + "\n\n터미널에서:  pip install -r requirements.txt\n"
                                     f"(지금 파이썬: {sys.executable})", parent=self.root)
                return
            o["warp"] = False
        corners = None
        if o.get("warp") and ok:
            try:
                img = PP.read_image(o["path"])
                corners = PP.detect_corners(img)
                o["k_mm"] = PP.paper_k(corners, o["paper"], o["scale"])    # 용지 기준 축척 (영역을 잘라도 유지)
                from PIL import Image
                import cv2
                pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("사진 열기", str(e), parent=self.root)
                return
            from cad_analysis.ui.dialogs import CornerDialog
            CornerDialog(self.root, pil, corners, lambda pts: self._ns_photo(o, pts))
            return
        self._ns_photo(o, None)

    def _ns_pdf(self, o):
        """PDF 도면 — 용지 크기를 PDF에서 읽으므로 축척(1/N)만으로 실제 치수가 정해짐."""
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import photo_plan as PP
        ok, why = PD.available()
        if not ok:
            messagebox.showerror("PDF 도면", why, parent=self.root)
            return
        src, page, scale = o["path"], o.get("page", 0), float(o["scale"])
        if o["mode"] == "recognize":
            ok2, why2 = PP.available()
            if not ok2:
                messagebox.showerror("PDF 부재 인식", why2 + "\n\n터미널에서:  pip install -r requirements.txt", parent=self.root)
                return
        if o["mode"] == "recognize" and o.get("warp"):
            # 영역 지정: 그림으로 바꿔 사진과 같은 순서로 (축척은 PDF 용지 기준으로 고정)
            def prep():
                pil, mm_px = PD.render(src, page, 5000)
                import os as _os
                _os.makedirs(SH.SHEET_DIR, exist_ok=True)
                png = _os.path.join(SH.SHEET_DIR, f"pdf_{SH.new_uid()}.png")
                pil.save(png)
                return pil, png, mm_px

            def ready(r):
                pil, png, mm_px = r
                o2 = dict(o, path=png, k_mm=mm_px * scale, pdf_src=src)
                W, H = pil.size
                from cad_analysis.ui.dialogs import CornerDialog
                CornerDialog(self.root, pil, [(0, 0), (W, 0), (W, H), (0, H)], lambda pts: self._ns_photo(o2, pts))
            self._run_bg(prep, ready, "PDF 그리는 중…")
            return

        def work():
            if o["mode"] == "recognize":
                flat, res, _k, _t = PD.recognize_pdf(src, page, scale, log=self.log)
                import cv2
                from PIL import Image
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                p, _iw, _ih = SH.store_image(None, img=pil)
                res.bg_image, res.bg_rect, res.sheet_uid = p, tuple(res.extents), SH.new_uid()
                res.source_file = src
                return res
            pil, mm_px = PD.render(src, page, SH.MAX_SIDE)
            res = SH.new_image(src, mm_per_px=mm_px * scale, img=pil)
            return res

        def done(res):
            self._ns_finish(res, o, f"PDF {page + 1}쪽 " + ("부재 인식" if o["mode"] == "recognize" else "배경")
                            + f" (1/{scale:g})")
        self._run_bg(work, done, "PDF 도면 인식 중…" if o["mode"] == "recognize" else "PDF 그리는 중…")

    def _ns_photo(self, o, corners):
        from cad_analysis.recog import photo_plan as PP
        path = o["path"]

        def work():
            if o["mode"] == "recognize":
                flat, res, k, _t = PP.recognize_photo(path, corners=corners, k_mm=o.get("k_mm"), paper=o["paper"],
                                                      scale=o["scale"], log=self.log)
                import cv2
                from PIL import Image
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                p, _iw, _ih = SH.store_image(None, img=pil)
                res.bg_image, res.bg_rect, res.sheet_uid = p, tuple(res.extents), SH.new_uid()   # 펴진 사진 전체 = 도면 범위
                res.source_file = o.get("pdf_src") or path
                return res
            if corners:
                import cv2
                from PIL import Image
                flat = PP.warp(PP.read_image(path), corners)
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                w = pil.size[0]
            else:
                from PIL import Image, ImageOps
                pil = ImageOps.exif_transpose(Image.open(path))
                w = pil.size[0]
            k = o.get("k_mm") or PP.mm_per_px(w, o["paper"], o["scale"], pil.size[0] >= pil.size[1])
            return SH.new_image(path, mm_per_px=k, img=pil)

        def done(res):
            what = "종이 도면 사진 인식" if o["mode"] == "recognize" else "사진 배경"
            self._ns_finish(res, o, what)
        self._run_bg(work, done, "도면 사진 처리 중…" if o["mode"] == "recognize" else "사진 준비 중…")

    def _ns_finish(self, res, o, what):
        self.dd, self.sub, self.plans = None, None, []
        self.region, self.region_label = None, ""
        self.cs = CoordSystem()
        self.analysis_kind = "struct"
        self._set_result(res)
        self.db_id, self.db_name, self.project = None, o["name"], o["project"]
        try:
            self.db_id = db.save(res, None, o["name"], None, project=o["project"])
            self._set_dirty(False)
        except Exception as e:      # noqa: BLE001
            self._set_dirty(True)
            self.log(f"DB 저장 실패: {e}")
        self.log(f"새 도면: [{o['project'] or '-'}] '{o['name']}' — {what}")
        if o["mode"] != "blank":
            self.log("축척이 다르면 📏 축척 맞추기로 아는 길이 두 점을 찍어 맞추세요.")
        self._ns_opened(o)

    def _after_rescale(self, f, ox, oy):
        """축척 맞추기 뒤 (BDOI 에서 씀)"""
        return None

    def calibrate_scale(self):
        if not self.res:
            messagebox.showinfo("축척 맞추기", "먼저 도면을 여세요.", parent=self.root)
            return
        if getattr(self.res, "kind", "") not in ("photo", "blank"):
            if not messagebox.askyesno("축척 맞추기", "DXF에서 분석한 도면은 이미 실제 치수입니다.\n그래도 축척을 바꿀까요?",
                                       parent=self.root):
                return
        self._calib = []
        self.status.config(text="📏 축척 맞추기: 길이를 아는 두 점(예: 그리드 간격·기둥 중심)을 차례로 클릭하세요. (Esc 취소)")
        self.log("축척 맞추기: 두 점을 클릭하세요.")

    def _calib_click(self, x, y):
        self._calib.append((x, y))
        r = 6
        sx, sy = self.w2s(x, y)
        self.cv.create_oval(sx - r, sy - r, sx + r, sy + r, outline=TH.DRAW_SEL, width=3, tags="calib")
        if len(self._calib) < 2:
            return
        (ax, ay), (bx, by) = self._calib
        self._calib = None
        self.cv.create_line(*self.w2s(ax, ay), *self.w2s(bx, by), fill=TH.DRAW_SEL, width=3, tags="calib")
        cur = math.hypot(bx - ax, by - ay)
        if cur < 1e-6:
            self.redraw()
            return
        v = simpledialog.askfloat("축척 맞추기", f"두 점 사이 실제 길이 (m)\n(지금 도면상 {cur / 1000:.3f} m)",
                                  parent=self.root, minvalue=0.001)
        if not v:
            self.redraw()
            self.status.config(text="축척 맞추기 취소")
            return
        f = v * 1000 / cur
        SH.rescale(self.res, f, ax, ay)
        self._after_rescale(f, ax, ay)                   # (BDOI: 전차보고서 인식 위치도 같이)
        self.osnap = OSnap(self.res.background + self.res.grid)
        self._grid_intersections()
        self._set_dirty(True)
        self.s /= f
        self.ox, self.oy = ax - (ax - self.ox) * f, ay - (ay - self.oy) * f
        self.redraw()
        self.undo_stack.clear(); self.redo_stack.clear()
        self.log(f"축척 맞춤: ×{f:.4f} (두 점 = {v:g} m). 저장하려면 Ctrl+S · 되돌리려면 다시 축척 맞추기")
        self.status.config(text=f"축척을 맞췄습니다 (×{f:.3f}).")

    # ------------------------------------------------------------------ DB
    def _ctrl_s(self, event=None, as_new=False):
        """Ctrl+S — DB에 저장."""
        if self.busy:
            return "break"
        if self.res is None:
            self.status.config(text="저장할 도면이 없습니다.")
            return "break"
        if self.save_db(as_new=as_new):
            self._flash_saved()
        return "break"

    def _flash_saved(self):
        try:
            self.hd_doc.config(text="✔ 저장했습니다  (Ctrl+S)", fg=TH.TOP_HI)
            self.root.after(1500, lambda: (self.hd_doc.config(fg=TH.TOP_SUB), self._set_dirty(False)))
        except (tk.TclError, AttributeError):
            pass

    def save_db(self, as_new=False):
        if not self.res:
            messagebox.showinfo("저장", "저장할 도면이 없습니다.", parent=self.root)
            return False
        aid = None if as_new else self.db_id
        project, name = self.project, self.db_name
        if aid is None:
            base = os.path.splitext(os.path.basename(self.res.source_file or "분석"))[0]
            out = {}
            dlg = SaveDialog(self.root, project, self.db_name or base,
                             lambda p, n: out.update(p=p, n=n))
            self.root.wait_window(dlg)
            if not out:
                return False
            project, name = out["p"], out["n"]
            try:
                same = [i for i, n in db.project_sheets(project) if n == name]
            except Exception:       # noqa: BLE001
                same = []
            if same and messagebox.askyesno("저장", f"프로젝트 [{project or '-'}] 에 '{name}' 도면이 이미 있습니다.\n"
                                            "덮어쓸까요? (아니오 = 같은 이름으로 하나 더)", parent=self.root):
                aid = same[0]
        cs = None if self.cs.is_identity() else self.cs
        try:
            self.db_id = db.save(self.res, cs, name, aid, project=project)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("DB 저장", str(e), parent=self.root)
            return False
        self.project, self.db_name = project, name
        self._set_dirty(False)
        self.log(f"DB 저장: [{project or '-'}] '{name}' (id {self.db_id}) → {db.DB_PATH}")
        return True

    def open_db(self):
        if self.busy or not self._confirm_discard():
            return
        DbDialog(self.root, self._open_db_id)

    def _open_db_id(self, aid):
        """DB 도면 열기 → 열었으면 True. 도면 번호·이름을 먼저 정해 두고 그림 (겹친 그림·목록이 앞 도면 것으로 남지 않게)"""
        self._ensure_2d()
        try:
            name, res, cs = db.load(aid)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("불러오기", f"도면을 열 수 없습니다 (id {aid}): {e}", parent=self.root)
            return False
        self.dd, self.sub, self.region = None, None, res.region
        self.cs = cs
        mt = db.meta(aid)
        self.db_id, self.db_name, self.project = aid, name, (mt[1] or "") if mt else ""
        self._set_result(res)
        self._set_dirty(False)
        self.log(f"DB 불러오기: [{self.project or '-'}] '{name}' — 부재 {len(res.members)}개, "
                 f"절점 {len(res.nodes)}개, 검측위치 {len(res.surveys)}개")
        return True

    # ------------------------------------------------------------------ 그리기
    def w2s(self, x, y):
        return (x - self.ox) * self.s, (self.oy - y) * self.s

    def s2w(self, sx, sy):
        return sx / self.s + self.ox, self.oy - sy / self.s

    def _fit_extents(self):
        """전체보기 범위 (없으면 None)"""
        if self.mode == "preview" and self.dd:
            if self.plans:
                xs = [p[0] for p in self.plans] + [p[2] for p in self.plans]
                ys = [p[1] for p in self.plans] + [p[3] for p in self.plans]
                return min(xs), min(ys), max(xs), max(ys)
            return robust_extents(self.dd)
        return self.res.extents if self.res else None

    def fit(self):
        ext = self._fit_extents()
        if ext is None:
            return
        x0, y0, x1, y1 = ext
        w = max(self.cv.winfo_width(), 200)
        h = max(self.cv.winfo_height(), 200)
        self.s = 0.92 * min(w / max(x1 - x0, 1), h / max(y1 - y0, 1))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox = cx - w / 2 / self.s
        self.oy = cy + h / 2 / self.s
        self._fit_view = (self.s, self.ox, self.oy)
        self.redraw()

    def _cv_resized(self, _e=None):
        """창(도면) 크기가 바뀜 — 전체보기 뒤 화면을 움직이지 않았으면 새 크기에 다시 맞춤
        (창이 다 뜨기 전에 연 도면이 구석에 아주 작게 그려져 안 보이던 것)"""
        if self.mode and self._fit_view == (self.s, self.ox, self.oy):
            self.root.after_idle(self._refit)
        else:
            self.redraw_soon()                  # 크기 변화가 여러 번 와도 한 번만 그림

    def _refit(self):
        if self.mode and self._fit_view == (self.s, self.ox, self.oy):
            self.fit()

    def _view_box(self):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        x0, y1 = self.s2w(0, 0)
        x1, y0 = self.s2w(W, H)
        return x0, y0, x1, y1

    def redraw_soon(self):
        """곧(쉬는 틈에) 한 번만 다시 그림 — 마우스 이동 같은 잦은 호출을 모아서"""
        if not getattr(self, "_rd_pending", False):
            self._rd_pending = True
            self.root.after_idle(self._redraw_now)

    def _redraw_now(self):
        self._rd_pending = False
        self.redraw()

    def redraw(self):
        self.cv.delete("all")
        if self.mode is None:
            self._draw_welcome()
            return
        if self.cv.cget("bg") != BG:
            self.cv.configure(bg=BG)
        self._draw_scene()
        if self._axpick:
            try:
                self._axpick.draw()
            except Exception:       # noqa: BLE001
                pass

    def _draw_scene(self):
        if self.mode == "preview" and self.dd is not None:
            self._draw_preview()
        elif self.mode == "result" and self.res:
            self._draw_result()

    def _preview_hint(self):
        """영역 고르기 화면 맨 위 안내 글"""
        return "평면(파란 박스)을 클릭하거나 드래그해서 영역을 고르세요 · 빈 곳 더블클릭 = 도면 전체"

    def _draw_preview(self):
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        minlen = 1.0 / self.s
        if self._pre_bg:
            import types as _ty
            self._bgimg.draw(cv, _ty.SimpleNamespace(bg_image=self._pre_bg[0], bg_rect=self._pre_bg[1]), self.w2s,
                             (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())
        if self.show_bg.get():
            self._draw_cad_layers(self.dd, "#9aa1a9", minlen=minlen)
        for i, p in enumerate(self.plans, 1):
            a = self.w2s(p[0], p[3])
            b = self.w2s(p[2], p[1])
            if self.region and all(abs(u - v) < 1e-6 for u, v in zip(p, self.region)):
                continue
            cv.create_rectangle(*a, *b, outline="#2563eb", dash=(6, 4), width=2, tags=("plan", f"plan{i}"))
            bw = abs(b[0] - a[0])                       # 작은 박스(합본 DXF 의 시트 여러 장)는 글자도 작게
            if bw >= 24:
                cv.create_text(a[0] + 4, a[1] + 4, anchor="nw", text=f"평면 {i}" if bw >= 70 else str(i), fill="#2563eb",
                               font=(TH.FAM, int(max(7, min(12, bw / 9))), "bold"))
        W = self.cv.winfo_width()
        if self.region:
            a = self.w2s(self.region[0], self.region[3])
            b = self.w2s(self.region[2], self.region[1])
            cv.create_rectangle(*a, *b, outline="", fill="#f59e0b", stipple="gray12")
            cv.create_rectangle(*a, *b, outline="#f59e0b", width=4)
            tx, ty = max(a[0], 8), max(a[1], 34)
            cv.create_text(tx + 8, ty + 8, anchor="nw", text="✔ 선택됨: " + self.region_label, fill="#b45309",
                           font=(TH.FAM, 12, "bold"))
        self._draw_plan_assign()
        cv.create_rectangle(0, 0, W, 28, fill=TH.NOTE_BG, outline="")
        cv.create_text(10, 14, anchor="w", fill="#111", font=(TH.FAM, 10, "bold"), text=self._preview_hint())

    def _draw_cad_layers(self, dd, color, minlen=None):
        """캐드 원도면 (레이어 창에서 끈 레이어는 빼고)."""
        if dd is None:
            return
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        minlen = (1.2 / self.s) if minlen is None else minlen
        hid = self.hidden_layers
        tcol = "#9ca3af" if color in ("#d4d4d4", "#dcdcdc") else "#6b7280"
        for name, ld in dd.layers.items():
            if name in hid:
                continue
            for g in ld.segments:
                if max(g.x1, g.x2) < x0 or min(g.x1, g.x2) > x1 or max(g.y1, g.y2) < y0 or min(g.y1, g.y2) > y1:
                    continue
                if abs(g.x2 - g.x1) + abs(g.y2 - g.y1) < minlen:
                    continue
                cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill=color)
            for a in ld.arcs:                          # 곡선(호)
                r = a.r if hasattr(a, "r") else a[2]
                cx, cy = (a.cx, a.cy) if hasattr(a, "cx") else (a[0], a[1])
                if cx + r < x0 or cx - r > x1 or cy + r < y0 or cy - r > y1 or r * self.s < 0.8:
                    continue
                a0, a1 = (a.a0, a.a1) if hasattr(a, "a0") else (a[3], a[4])
                (sx0, sy0), (sx1, sy1) = self.w2s(cx - r, cy + r), self.w2s(cx + r, cy - r)
                cv.create_arc(sx0, sy0, sx1, sy1, start=math.degrees(a0), extent=math.degrees(a1 - a0),
                              style="arc", outline=color)
            for cx, cy, r in ld.circles:               # 원
                if cx + r < x0 or cx - r > x1 or cy + r < y0 or cy - r > y1 or r * self.s < 0.8:
                    continue
                (sx0, sy0), (sx1, sy1) = self.w2s(cx - r, cy + r), self.w2s(cx + r, cy - r)
                cv.create_oval(sx0, sy0, sx1, sy1, outline=color)
            if self.s * 250 >= 4:                      # 글씨 (화면에서 읽힐 만큼 커졌을 때)
                for t in ld.texts:
                    if not (x0 <= t.x <= x1 and y0 <= t.y <= y1):
                        continue
                    px = t.height * self.s
                    if px < 4:
                        continue
                    sx, sy = self.w2s(t.x, t.y)
                    rot = t.rot if t.rot <= 90 or t.rot >= 270 else t.rot - 180
                    try:
                        cv.create_text(sx, sy, text=t.text, fill=tcol, font=(TH.FAM, max(5, min(int(px * 0.75), 40))),
                                       angle=rot)
                    except tk.TclError:
                        cv.create_text(sx, sy, text=t.text, fill=tcol, font=(TH.FAM, max(5, min(int(px * 0.75), 40))))

    def _draw_axes(self, axes):
        """중심선 축 + 양 끝 버블(축 이름)."""
        cv = self.cv
        hl = getattr(self, "_hl_axis", None)
        r = 11
        for a in axes:
            (x1, y1), (x2, y2) = self.w2s(*a["p1"]), self.w2s(*a["p2"])
            on = hl is a
            cv.create_line(x1, y1, x2, y2, fill="#e11d48" if on else "#f9a8b8", width=2 if on else 1, dash=(10, 3, 2, 3))
            L = math.hypot(x2 - x1, y2 - y1) or 1
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            for (px, py, sg) in ((x1, y1, -1), (x2, y2, 1)):
                bx, by = px + ux * r * sg, py + uy * r * sg
                cv.create_oval(bx - r, by - r, bx + r, by + r, outline="#e11d48", fill="white", width=1.5 if on else 1)
                cv.create_text(bx, by, text=a["name"], fill="#be123c", font=(TH.FAM, 8, "bold"))
        try:                                       # 나란한 이웃 축 간격 (mm)
            from cad_analysis.ui import axes_ui
            axes_ui.draw_spacing(self, axes, r)
        except Exception:       # noqa: BLE001
            pass

    def toggle_original(self, on=None):
        """원본 도면(DXF 선 · PDF/사진 배경) 켜기/끄기 — 분석 부재·검측·스케치는 그대로"""
        on = self.show_orig.get() if on is None else on
        self.show_orig.set(on)
        self.show_bg.set(on)
        self.show_photo.set(on)
        self.status.config(text="원본 도면 " + ("켬" if on else "끔 (분석 부재·검측·스케치만)"))
        self.redraw()

    def toggle_cad(self):
        self.show_bg.set(not self.show_bg.get())
        self.status.config(text="캐드 도면 " + ("켬" if self.show_bg.get() else "끔"))
        self.redraw()

    def _node_degree(self):
        deg = {}
        for m in self.members:
            for nid in (m.node, m.n1, m.n2):
                if nid is not None:
                    deg[nid] = deg.get(nid, 0) + 1
            for i in m.inner:
                deg[i[0]] = deg.get(i[0], 0) + 1
        return deg

    def _draw_bg_error(self):
        """바탕 그림을 못 읽음 → 빈 화면 대신 이유와 해결 방법을 도면 위에 보여 줌"""
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.cv.create_text(W / 2, H / 2, width=max(W - 80, 200), justify="center", fill="#b91c1c", font=TH.FONT_M, tags="bgerr",
                            text=f"{self._bgimg.error}\n{getattr(self.res, 'bg_image', '')}\n\n{self.BG_HELP}")

    def _bg_res(self):
        """바탕 그림을 그릴 도면 (BDOI: '색 표시 숨기기' 면 흑백 그림)"""
        return self.res

    def _draw_result(self):
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        if getattr(self.res, "bg_image", "") and self.show_photo.get():
            self._bgimg.draw(cv, self._bg_res(), self.w2s, (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())
            if self._bgimg.error:
                self._draw_bg_error()

        def vis(xa, ya, xb, yb):
            return not (max(xa, xb) < x0 or min(xa, xb) > x1 or max(ya, yb) < y0 or min(ya, yb) > y1)

        if self.show_grid.get() and not getattr(self.res, "axes", None):
            for g in self.res.grid:
                if vis(g.x1, g.y1, g.x2, g.y2):
                    cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#a5d8e6", dash=(6, 3))
        if self.show_bg.get():
            if self.sub is not None and self.res.source_file in (getattr(self.sub, "path", None),
                                                                 getattr(self.dd, "path", None)):
                self._draw_cad_layers(self.sub, "#dcdcdc")      # 방금 분석한 도면 = 캐드 레이어 전부
            elif getattr(self.res, "orig", None):               # DB 에서 연 도면 = 담아 둔 원본 DXF
                from cad_analysis.recog import orig_dwg
                orig_dwg.draw(self, self.res.orig, "#dcdcdc")
            else:
                for g in self.res.background:
                    if vis(g.x1, g.y1, g.x2, g.y2):
                        cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#dcdcdc")
        if self.show_grid.get() and getattr(self.res, "axes", None):
            self._draw_axes(self.res.axes)
        name_ok = self.show_names.get() and self.s * 300 > 5
        if self.show_slab.get() and getattr(self.res, "slabs", None):
            for sl in self.res.slabs:
                xs = [q[0] for q in sl["polygon"]]; ys = [q[1] for q in sl["polygon"]]
                if not vis(min(xs), min(ys), max(xs), max(ys)):
                    continue
                pts = [c for q in sl["polygon"] for c in self.w2s(*q)]
                cv.create_polygon(*pts, fill="#fef3c7", outline="#f5c26b", tags=(f"sl{sl['id']}",))
                if name_ok:
                    cx, cy = self.w2s(*sl["center"])
                    cv.create_text(cx, cy, text=sl.get("name") or "S?", fill="#b45309", font=(TH.FAM, 8),
                                   tags=(f"sl{sl['id']}",))
        for kind in ("wall", "masonry", "girder", "beam", "column"):
            if not self.show[kind].get():
                continue
            col = COLORS[kind]
            for m in self.members:
                if m.kind != kind:
                    continue
                tag = f"m{m.id}"
                dash = () if m.name_source in (SRC_LABEL, SRC_USER) else (5, 3)
                if kind == "column":
                    cx, cy = m.center
                    if not vis(cx, cy, cx, cy):
                        continue
                    if self.show_outline.get() and m.polygon and self.s * m.b > 4:
                        pts = [c for p in m.polygon for c in self.w2s(*p)]
                        cv.create_polygon(*pts, outline="#f4a3a3", fill="", tags=(tag,))
                    sx, sy = self.w2s(cx, cy)
                    r = 4
                    if m.auto:
                        cv.create_polygon(sx, sy - 6, sx + 6, sy, sx, sy + 6, sx - 6, sy, outline=col,
                                          fill=BG if dash else col, width=2, tags=(tag,))
                    else:
                        cv.create_oval(sx - r, sy - r, sx + r, sy + r, fill=col if not dash else BG,
                                       outline=col, width=2, tags=(tag,))
                    if name_ok and (m.name or m.layer != "사진"):        # 사진 인식의 이름 없는 부재는 글자 생략
                        cv.create_text(sx + 7, sy - 6, text=m.display_name(), anchor="sw",
                                       fill=col, font=(TH.FAM, 8), tags=(tag,))
                    continue
                pts = m.polyline()
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                if not vis(min(xs), min(ys), max(xs), max(ys)):
                    continue
                flat = [c for p in pts for c in self.w2s(*p)]
                cv.create_line(*flat, fill=col, width=3 if kind in ("wall", "masonry") else 2, dash=dash, tags=(tag,))
                if name_ok and m.length_cc * self.s > 40 and (m.name or m.layer != "사진"):
                    if m.curved:
                        mx, my = self.w2s(*pts[len(pts) // 2]); ang = 0
                    else:
                        mx, my = self.w2s((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
                        ang = m.angle if m.angle <= 90 else m.angle - 180
                    txt = m.display_name() if kind not in ("wall", "masonry") else (
                        m.name or f"{'W' if kind == 'wall' else 'MW'}{m.width:.0f}")
                    if m.auto:
                        txt = "◆" + txt
                    try:
                        cv.create_text(mx, my - 7, text=txt, angle=ang, fill=col, font=(TH.FAM, 8),
                                       tags=(tag,))
                    except tk.TclError:
                        cv.create_text(mx, my - 7, text=txt, fill=col, font=(TH.FAM, 8), tags=(tag,))
        # nodes
        if self.show_nodes.get() or self._edit_tab():
            deg = self._node_degree()
            hosts = {i[0] for m in self.members for i in m.inner}
            for n in self.res.nodes.values():
                if not vis(n.x, n.y, n.x, n.y):
                    continue
                sx, sy = self.w2s(n.x, n.y)
                d = deg.get(n.id, 0)
                if n.id in hosts:
                    cv.create_polygon(sx, sy - 4, sx + 4, sy, sx, sy + 4, sx - 4, sy, fill="#7c3aed",
                                      outline="", tags=("node",))
                elif d >= 2:
                    cv.create_rectangle(sx - 3, sy - 3, sx + 3, sy + 3, fill="#7c3aed", outline="", tags=("node",))
                else:
                    cv.create_rectangle(sx - 3, sy - 3, sx + 3, sy + 3, outline="#f97316", width=1.5,
                                        tags=("node",))
        self._draw_extra()                                  # 현장조사: 검측위치 · 스케치
        # origin marker
        if not self.cs.is_identity():
            sx, sy = self.w2s(self.cs.x0, self.cs.y0)
            r = math.radians(self.cs.rot)
            cv.create_line(sx, sy, sx + 40 * math.cos(r), sy - 40 * math.sin(r), fill="#e11d48", width=2,
                           arrow="last")
            cv.create_line(sx, sy, sx - 40 * math.sin(r), sy - 40 * math.cos(r), fill="#16a34a", width=2,
                           arrow="last")
            cv.create_text(sx + 46 * math.cos(r), sy - 46 * math.sin(r), text="X", fill="#e11d48")
            cv.create_text(sx - 46 * math.sin(r), sy - 46 * math.cos(r), text="Y", fill="#16a34a")
        self._draw_check_marks()
        self._draw_ref_point()
        self._draw_selection()
        self._draw_snap()

    def _draw_selection(self):
        self.cv.delete("sel")
        self._draw_msel_grips()
        self._draw_sel_extra()
        m = self.sel
        if not m or self.mode != "result":
            self.cv.tag_raise("survey")
            return
        if m.kind == "column":
            sx, sy = self.w2s(*m.center)
            self.cv.create_oval(sx - 9, sy - 9, sx + 9, sy + 9, outline=SEL, width=3, tags="sel")
            if m.polygon:
                pts = [c for p in m.polygon for c in self.w2s(*p)]
                self.cv.create_polygon(*pts, outline=SEL, fill="", width=2, tags="sel")
        else:
            flat = [c for p in m.polyline() for c in self.w2s(*p)]
            self.cv.create_line(*flat, fill=SEL, width=6, capstyle="round", tags="sel")
            for p in (m.p1, m.p2):
                sx, sy = self.w2s(*p)
                self.cv.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, fill=SEL, outline="", tags="sel")
            if m.c1 and m.c2 and not m.curved:
                for p in (m.c1, m.c2):
                    sx, sy = self.w2s(*p)
                    self.cv.create_line(sx - 5, sy - 5, sx + 5, sy + 5, fill="#000", tags="sel")
                    self.cv.create_line(sx - 5, sy + 5, sx + 5, sy - 5, fill="#000", tags="sel")
            sx, sy = self.w2s(*m.p1)
            self.cv.create_text(sx, sy - 12, text="i", fill="#000", font=FONT_B, tags="sel")
            sx, sy = self.w2s(*m.p2)
            self.cv.create_text(sx, sy - 12, text="j", fill="#000", font=FONT_B, tags="sel")
        self.cv.tag_raise("sel")
        self.cv.tag_raise("survey")

    def _draw_snap(self):
        self.cv.delete("snap")
        sn = self._snap
        C = "#e11d48"
        if self._line_start:
            a = self.w2s(*self._line_start[2])
            if sn:
                b = self.w2s(*sn[2])
                self.cv.create_line(*a, *b, fill=C, dash=(4, 3), width=2, tags="snap")
        if not sn or sn[0] == "free":
            return
        x, y = self.w2s(*sn[2])
        k = sn[0]
        cv = self.cv
        if k == "node":
            cv.create_oval(x - 7, y - 7, x + 7, y + 7, outline=C, width=2, tags="snap")
            cv.create_line(x - 5, y - 5, x + 5, y + 5, fill=C, width=2, tags="snap")
            cv.create_line(x - 5, y + 5, x + 5, y - 5, fill=C, width=2, tags="snap")
        elif k == "end":
            cv.create_rectangle(x - 6, y - 6, x + 6, y + 6, outline=C, width=2, tags="snap")
        elif k == "mid":
            cv.create_polygon(x, y - 7, x + 7, y + 5, x - 7, y + 5, outline=C, fill="", width=2, tags="snap")
        elif k == "int":
            cv.create_line(x - 7, y - 7, x + 7, y + 7, fill=C, width=2, tags="snap")
            cv.create_line(x - 7, y + 7, x + 7, y - 7, fill=C, width=2, tags="snap")
        elif k == "per":
            cv.create_line(x - 7, y + 6, x + 7, y + 6, fill=C, width=2, tags="snap")
            cv.create_line(x, y + 6, x, y - 7, fill=C, width=2, tags="snap")
        elif k == "nea":
            cv.create_polygon(x - 6, y - 6, x + 6, y - 6, x - 6, y + 6, x + 6, y + 6, outline=C, fill="",
                              width=2, tags="snap")
        elif k == "grid":
            cv.create_line(x - 8, y, x + 8, y, fill=C, width=2, tags="snap")
            cv.create_line(x, y - 8, x, y + 8, fill=C, width=2, tags="snap")
        elif k == "member":
            cv.create_polygon(x, y - 7, x + 7, y, x, y + 7, x - 7, y, outline=C, fill="", width=2, tags="snap")
        cv.create_text(x + 10, y + 10, text=MODE_KO.get(k, ""), anchor="nw", fill=C,
                       font=(TH.FAM, 8, "bold"), tags="snap")

    def _draw_welcome(self):
        """도면을 열기 전 화면 (프로그램마다 다시 정함)"""
        self.cv.configure(bg=TH.SURFACE)

    # ------------------------------------------------------------------ 마우스 · 스냅
    def _tol(self):
        return max(3, int(self.snap_px.get() or 10)) / self.s

    def _b1_down(self, e):
        if self._axpick:                 # 축 읽기 — 대상 선 고르기 (axes_ui.AxisPicker)
            self._axpick.down(e)
            return
        self._press = [e.x, e.y, e.x, e.y, False]
        if self.mode == "preview":
            sx, sy = self._pv_snap_xy(e.x, e.y)             # 범위 지정도 도면 선에 스냅 (끝점·교차점·중간점)
            self._press = [sx, sy, e.x, e.y, False]
            self._region_drag = (sx, sy)
            return
        if self.mode != "result":
            return
        if getattr(self, "_pick_ref", False):              # ⊕ 기준점 찍기
            self._press = None
            self._ref_swallow = True
            self._ref_click(e)
            return
        if self._active_tool() == "select" and not self._survey_tab():
            nid = None if e.state & 0x1 else self._grip_hit(e.x, e.y)   # 끝점(□) 잡기 = 노드 이동 (Shift = 상자 빼기)
            if nid is not None:
                if T.locked_node(self.res, nid):
                    self.status.config(text="곡선부재의 절점은 이동할 수 없습니다.")
                else:
                    self._mv = {"type": "node", "nid": nid, "pushed": False}
                return
            if self.drag_select.get():
                self._box = (e.x, e.y)
                return
        self._tool_down(e)

    def _b1_move(self, e):
        if self._axpick:
            self._axpick.move(e)
            return
        p = self._press
        if not p:
            return
        if not p[4] and abs(e.x - p[0]) + abs(e.y - p[1]) < 5:
            return
        p[4] = True
        if self._box:
            self.cv.delete("rubber")
            self.cv.create_rectangle(*self._box, e.x, e.y, outline="#2563eb", width=2, dash=(4, 2), tags="rubber")
            return
        if self.mode == "preview":
            ex, ey = self._pv_snap_xy(e.x, e.y, mark=True)
            self.cv.delete("rubber")
            self.cv.create_rectangle(p[0], p[1], ex, ey, outline="#f59e0b", width=2, dash=(4, 2), tags="rubber")
            return
        if self._mv:
            x, y = self.s2w(e.x, e.y)
            if not self._mv["pushed"]:
                self._push_undo()
                self._mv["pushed"] = True
            if self._mv["type"] == "node":
                nid = self._mv["nid"]
                sn = self._snap_point(x, y, exclude_nodes={nid}, members=False)
                self._snap = sn if sn[0] not in ("free", "member") else None
                h, _ = T.host_of(self.res, nid)
                if h is not None:
                    d, _t = dist_point_seg(*sn[2], *h.p1, *h.p2)
                    if d > 3 * self._tol():          # pulled away from the host → free node
                        T.detach_node(self.res, nid)
                        self.status.config(text=f"T접합 해제 ({h.display_name()} #{h.id})")
                T.move_node(self.res, nid, *sn[2])
            else:
                lx, ly = self._mv["last"]
                T.translate_member(self.res, self._mv["m"], x - lx, y - ly)
                self._mv["last"] = (x, y)
            self.redraw_soon()
            return
        # pan
        self.cv.move("all", e.x - p[2], e.y - p[3])
        self.ox -= (e.x - p[2]) / self.s
        self.oy += (e.y - p[3]) / self.s
        p[2], p[3] = e.x, e.y

    def _b1_up(self, e):
        if self._axpick:
            self._axpick.up(e)
            return
        p = self._press
        self._press = None
        if getattr(self, "_ref_swallow", False):            # 기준점 찍은 클릭은 선택으로 안 넘김
            self._ref_swallow = False
            return
        if self._box:
            if self._res_box_finish(e):
                return
        if self.mode == "preview":
            self.cv.delete("rubber")
            self.cv.delete("snap")
            if p and p[4]:
                ex, ey = self._pv_snap_xy(e.x, e.y)
                a = self.s2w(p[0], p[1])
                b = self.s2w(ex, ey)
                if abs(ex - p[0]) > 10 and abs(ey - p[1]) > 10:
                    self.select_region((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])),
                                       "드래그 영역", ask=True)
                else:
                    self.redraw()
            else:
                x, y = self.s2w(e.x, e.y)
                hits = [r for r in self.plans if r[0] <= x <= r[2] and r[1] <= y <= r[3]]
                if hits:
                    r = min(hits, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
                    self.select_region(r, f"평면 {self.plans.index(r) + 1}", ask=True)
            return
        if self._mv:
            mv, self._mv = self._mv, None
            if mv["type"] == "node" and mv["pushed"]:
                self._finish_node_drop(mv["nid"])
            if mv["pushed"]:
                self._after_edit()
            return
        if p and p[4]:
            self.redraw()
            return
        if self.mode == "result" and not self._survey_tab() and self._active_tool() == "select":
            if e.state & 0x4:                       # Ctrl+클릭 = 여러 개 선택에 더하기/빼기
                m = self._hit(*self.s2w(e.x, e.y))
                if m is not None:
                    base = self.msel or ([self.sel] if self.sel else [])
                    self.msel = [x for x in base if x is not m] if m in base else base + [m]
                    self.sel = self.msel[0] if len(self.msel) == 1 else None
                    self._draw_selection()
                    self._show_info(self.sel)
                return
            self.msel = []
        self._click(e.x, e.y)

    def _dbl(self, e):
        if self._axpick:
            return
        if self.mode == "result" and self._survey_tab():
            return
        if self.mode != "preview" or not self.dd:
            return
        x, y = self.s2w(e.x, e.y)
        if not any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in self.plans):
            self.select_region(self.dd.extents, "도면 전체", ask=True)

    def _finish_node_drop(self, nid):
        res = self.res
        n = res.nodes.get(nid)
        if n is None:
            return
        tgt = T.find_node(res, n.x, n.y, self._tol(), exclude={nid})
        if tgt is not None:
            src_col = any(m.kind == "column" and m.node == nid for m in res.members)
            dst_col = any(m.kind == "column" and m.node == tgt for m in res.members)
            if src_col and dst_col:
                self.log("기둥 두 개를 한 절점에 합칠 수 없습니다.")
                return
            if src_col:
                tx, ty = res.nodes[tgt].xy
                T.merge_nodes(res, tgt, nid)
                T.move_node(res, nid, tx, ty)
            else:
                T.merge_nodes(res, nid, tgt)
            self.log("절점 합침 (부재 공유)")
            return
        own = {m.id for m in T.members_at(res, nid)}
        h, t = T.find_member_body(res, n.x, n.y, self._tol(), exclude=own)
        if h is not None:
            T.attach_node_to_member(res, nid, h, t)
            self.log(f"T접합: {h.display_name()} #{h.id} 위에 연결")

    def _pan_start(self, e):
        self._pan = (e.x, e.y)

    def _pan_move(self, e):
        lx, ly = self._pan
        self.cv.move("all", e.x - lx, e.y - ly)
        self.ox -= (e.x - lx) / self.s
        self.oy += (e.y - ly) / self.s
        self._pan = (e.x, e.y)

    def _wheel(self, e):
        self._zoom_at(e.x, e.y, 1.2 if e.delta > 0 else 1 / 1.2)

    def _zoom_at(self, sx, sy, f):
        wx, wy = self.s2w(sx, sy)
        self.s *= f
        self.ox = wx - sx / self.s
        self.oy = wy + sy / self.s
        self.redraw()

    def _motion(self, e):
        if not self.mode:
            return
        x, y = self.s2w(e.x, e.y)
        txt = f"X={x:,.1f}  Y={y:,.1f}"
        if not self.cs.is_identity():
            lx, ly = self.cs.to_local(x, y)
            txt += f"    (국부) x={lx:,.1f}  y={ly:,.1f}"
        self.coord_lbl.config(text=txt)
        if self.mode == "preview":
            self._pv_snap_xy(e.x, e.y, mark=True)
            return
        if self.mode == "result":
            self._tool_motion(x, y, e)

    # ---- 미리보기(범위 지정)에서도 도면 선 스냅
    def _pv_osnap_build(self):
        """DXF 를 띄우면 모든 선으로 스냅 색인을 만듦 (뒤에서 — 화면은 바로 씀)"""
        import threading
        self._pv_osnap, dd = None, self.dd
        if dd is None:
            return

        def work():
            try:
                segs = [g for ld in dd.layers.values() for g in ld.segments]
                os_ = OSnap(segs)
            except Exception:       # noqa: BLE001
                return
            if self.dd is dd:
                self._pv_osnap = os_
        threading.Thread(target=work, daemon=True).start()

    def _pv_snap_xy(self, sx, sy, mark=False):
        """화면 좌표 → 가까운 도면 끝점·교차점·중간점에 붙인 화면 좌표 (스냅 꺼짐·색인 없음이면 그대로)"""
        os_ = getattr(self, "_pv_osnap", None)
        if os_ is None or not self.os_on.get():
            if mark:
                self.cv.delete("snap")
            return sx, sy
        x, y = self.s2w(sx, sy)
        md = {k: v.get() for k, v in self.os_modes.items()}
        modes = {k for k in ("end", "int", "mid", "per") if md.get(k)}
        hits = os_.query(x, y, self._tol(), modes) if modes else []
        if not hits:
            if mark:
                self._snap = None
                self._draw_snap()
            return sx, sy
        rk, d, k, p = hits[0]
        if mark:
            self._snap = (k, None, p)
            self._draw_snap()
        return self.w2s(*p)

    def _ortho(self, sn):
        x0, y0 = self._line_start[2]
        x, y = sn[2]
        r = math.radians(self.cs.rot)
        ux, uy = math.cos(r), math.sin(r)
        a = (x - x0) * ux + (y - y0) * uy
        b = -(x - x0) * uy + (y - y0) * ux
        if abs(a) >= abs(b):
            p = (x0 + ux * a, y0 + uy * a)
        else:
            p = (x0 - uy * b, y0 + ux * b)
        return ("free", None, p)

    def _snap_point(self, x, y, exclude_nodes=(), members=True, ref=None):
        """→ (kind, ref, (x, y)); kind = node / end / mid / int / per / nea / grid / member / free.
        Object snap (F3) on: model points, plan-line points and grid points compete;
        the best-ranked one inside the aperture wins (절점·끝점·교차점 > 중간점·그리드 > 수직 > 부재위 > 근접)."""
        if not self.os_on.get() or not self.res:
            return ("free", None, (x, y))
        tol = self._tol()
        md = {k: v.get() for k, v in self.os_modes.items()}
        cands = []
        if md["node"]:
            nid = T.find_node(self.res, x, y, tol, exclude=exclude_nodes)
            if nid is not None:
                n = self.res.nodes[nid]
                cands.append((RANK["node"], math.hypot(n.x - x, n.y - y), "node", nid, n.xy))
        if md["grid"]:
            for p in self.grid_pts:
                d = math.hypot(p[0] - x, p[1] - y)
                if d <= tol:
                    cands.append((RANK["grid"], d, "grid", None, p))
        if self.osnap is not None:
            modes = {k for k in OS_MODES if md.get(k)}
            for rk, d, k, p in self.osnap.query(x, y, tol, modes, ref=ref)[:6]:
                cands.append((rk, d, k, None, p))
        if members and md["member"]:
            h, t = T.find_member_body(self.res, x, y, tol)
            if h is not None:
                p = (h.p1[0] + (h.p2[0] - h.p1[0]) * t, h.p1[1] + (h.p2[1] - h.p1[1]) * t)
                cands.append((RANK["member"], math.hypot(p[0] - x, p[1] - y), "member", (h, t), p))
        if not cands:
            return ("free", None, (x, y))
        rk, d, k, r, p = min(cands, key=lambda c: (c[0], c[1]))
        return (k, r, p)

    def _os_changed(self):
        self.cfg["osnap"] = {"on": self.os_on.get(), "px": int(self.snap_px.get() or 10),
                             **{k: v.get() for k, v in self.os_modes.items()}}
        S.save(self.cfg)
        self._os_status()

    def _os_status(self):
        if not self.os_on.get():
            self.os_lbl.config(text="스냅 OFF (F3)", foreground=TH.FAINT)
            return
        on = [MODE_KO[k] for k, v in self.os_modes.items() if v.get()]
        self.os_lbl.config(text="스냅: " + " ".join(on), foreground=TH.MUTED)

    def _toggle_osnap(self, _e=None):
        self.os_on.set(not self.os_on.get())
        self._os_changed()
        self.status.config(text="객체 스냅 " + ("켜짐" if self.os_on.get() else "꺼짐"))
        if not self.os_on.get():
            self._snap = None
            self._draw_snap()

    def _node_from_snap(self, sn):
        res = self.res
        if sn[0] == "node":
            return sn[1]
        nid = T._new_node(res, *sn[2])
        if sn[0] == "member":
            h, t = sn[1]
        else:   # grid point / free point that happens to lie on a member axis
            h, t = T.find_member_body(res, *sn[2], max(2.0, 1.0 / self.s))
        if h is not None:
            T.attach_node_to_member(res, nid, h, t)
        return nid

    def _hit(self, x, y):
        tol = 8 / self.s
        best, bd = None, tol
        for m in self.members:
            if not self.show[m.kind].get():
                continue
            if m.kind == "column":
                d = math.dist(m.center, (x, y))
                if m.polygon and point_in_poly(x, y, m.polygon):
                    d = min(d, tol * 0.5)
                d *= 0.8
            else:
                pts = m.polyline()
                d = min(dist_point_seg(x, y, *pts[i], *pts[i + 1])[0] for i in range(len(pts) - 1))
            if d < bd:
                best, bd = m, d
        return best

    def _click(self, sx, sy):
        if self.mode != "result":
            return
        x, y = self.s2w(sx, sy)
        if self._calib is not None:
            self._calib_click(x, y)
            return
        if self.pick_origin:
            self.pick_origin = False
            self._tool_changed()
            snap = min((m for m in self.members if m.kind == "column"),
                       key=lambda m: math.dist(m.center, (x, y)), default=None)
            if snap and math.dist(snap.center, (x, y)) < max(30 / self.s, snap.b):
                x, y = snap.center
            self.cs = CoordSystem(x, y, self.cs.rot)
            self.log(f"원점 지정: X={x:,.1f}, Y={y:,.1f}")
            self._set_dirty(True)
            self.redraw()
            self._show_info(self.sel)
            return
        if self._tool_click(x, y):
            return
        self.select(self._hit(x, y))

    def _esc(self, _e=None):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d.select([], [], add=False)
            return
        if self.mode == "result" and not (self._line_start or self._snap or self._calib is not None):
            self._res_esc()
        if self._calib is not None:
            self._calib = None
            self.cv.delete("calib")
            self.status.config(text="축척 맞추기 취소")
        if self._line_start or self._snap:
            self._line_start = None
            self._snap = None
            self._draw_snap()
            self.status.config(text="취소")

    # ------------------------------------------------------------------ 되돌리기 · 고치기
    def _push_undo(self, light=False):
        """light=True — 현장조사 기록·스케치만 바꾸는 동작 (부재·절점 2천 개를 통째로 복사하지 않아 빠름)"""
        if not self.res:
            return
        self.undo_stack.append(self._snapshot(light))
        if len(self.undo_stack) > 60:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _snapshot(self, light=False):
        if light:
            return ("L", copy.deepcopy(self.res.surveys), copy.deepcopy(getattr(self.res, "schedule", []) or []),
                    copy.deepcopy(getattr(self.res, "sketches", []) or []))
        return (copy.deepcopy(self.res.members), copy.deepcopy(self.res.nodes), copy.deepcopy(self.res.surveys),
                copy.deepcopy(getattr(self.res, "schedule", []) or []), copy.deepcopy(getattr(self.res, "slabs", []) or []),
                copy.deepcopy(getattr(self.res, "sketches", []) or []))

    def _restore(self, snap):
        if snap and snap[0] == "L":                  # 현장조사·스케치만
            self.res.surveys, self.res.schedule, self.res.sketches = snap[1], snap[2], snap[3]
            self._data_changed()
            self._works_fill()
            self.redraw()
            return
        sel_id = self.sel.id if self.sel else None
        self.res.members, self.res.nodes, self.res.surveys = snap[:3]
        if len(snap) > 3:
            self.res.schedule = snap[3]
        if len(snap) > 4:
            self.res.slabs = snap[4]
        if len(snap) > 5:
            self.res.sketches = snap[5]
        self.members = self.res.members
        self.sel = next((m for m in self.members if m.id == sel_id), None)
        self._after_edit(select=self.sel, push=False)

    def undo(self):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d_undo()
            return
        if not self.undo_stack or not self.res:
            return
        snap = self.undo_stack.pop()
        self.redo_stack.append(self._snapshot(light=bool(snap) and snap[0] == "L"))
        self._restore(snap)
        self.log("되돌리기")

    def redo(self):
        if not self.redo_stack or not self.res:
            return
        snap = self.redo_stack.pop()
        self.undo_stack.append(self._snapshot(light=bool(snap) and snap[0] == "L"))
        self._restore(snap)
        self.log("다시실행")

    def _after_edit(self, select=None, push=True):
        self.members = self.res.members
        self._data_changed()
        if select is not None:
            self.sel = select
        elif self.sel is not None and self.sel not in self.members:
            self.sel = next((m for m in self.members if m.id == self.sel.id), None)
        self._set_dirty(True)
        self._fill_tree()
        self.redraw()
        self._show_info(self.sel)
        self._works_show_member(self.sel)

    def delete_selected(self):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d_delete()
            return
        if self.msel and self.res and self.mode == "result" and len(self.msel) > 1:
            if not isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                self._res_delete_many(self.msel)
            return
        if self.sel and self.res and self.mode == "result":
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self._push_undo()
            T.delete_member(self.res, self.sel)
            self.sel = None
            self._after_edit()

    def apply_size(self):
        m = self.sel
        if not m:
            return
        try:
            w = float(self.ed_w.get()) if self.ed_w.get().strip() else None
            d = float(self.ed_d.get()) if self.ed_d.get().strip() else None
        except ValueError:
            messagebox.showerror("크기", "숫자를 입력하세요.", parent=self.root)
            return
        self._push_undo()
        if m.kind == "column":
            if w and d:
                cx, cy = m.center
                m.b, m.h = max(w, d), min(w, d)
                m.polygon = T._rect(cx, cy, w, d, m.angle)
                m.shape = "rect"
        else:
            if w:
                m.width = w
            m.depth = d
        m.user = True
        m.notes.append("크기 수정 (사용자)")
        T.sync_all(self.res)
        self._after_edit(select=m)

    def detach_end(self, which):
        m = self.sel
        if not m or m.kind == "column":
            return
        nid = m.n1 if which == 1 else m.n2
        if len(T.members_at(self.res, nid)) <= 1:
            self.status.config(text="이미 다른 부재와 공유되지 않은 절점입니다.")
            return
        self._push_undo()
        new = T._new_node(self.res, *self.res.nodes[nid].xy)
        setattr(m, "n1" if which == 1 else "n2", new)
        T.sync_all(self.res)
        self.log(f"#{m.id} {'i' if which == 1 else 'j'}단 절점 분리 (이동 도구로 원하는 위치로 옮기세요)")
        self._after_edit(select=m)

    def rebuild_nodes(self):
        if not self.res:
            return
        if not messagebox.askyesno("절점 다시 연결", "현재 위치 기준으로 절점 공유를 처음부터 다시 계산합니다.\n"
                                                 "(수동으로 합치거나 분리한 연결은 초기화됩니다)", parent=self.root):
            return
        self._push_undo()
        T.build_topology(self.res, log=self.log)
        self._after_edit()

    def _kind_changed(self, _e=None):
        m = self.sel
        new = KO2KIND.get(self.kind_var.get())
        if not m or not new or new == m.kind:
            return
        self._push_undo()
        nm = T.change_kind(self.res, m, new)
        self.log(f"#{m.id} 종류 변경: {KIND_KO[m.kind]} → {KIND_KO[new]}")
        self._after_edit(select=nm)

    # ------------------------------------------------------------------ 선택 · 부재 정보
    def select(self, m, from_tree=False):
        self.sel = m
        self._edit_cancel()
        self._draw_selection()
        self._show_info(m)
        if m and not from_tree:
            self._works_show_member(m)

    def _pick_member(self, mid):
        m = self.res.by_id().get(mid)
        if not m:
            return
        self.select(m)
        p = m.center if m.kind == "column" else ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.ox, self.oy = p[0] - W / 2 / self.s, p[1] + H / 2 / self.s
        self.redraw()

    def _fmt_pt(self, p):
        s = f"X={p[0]:,.1f}, Y={p[1]:,.1f}"
        if not self.cs.is_identity():
            lx, ly = self.cs.to_local(*p)
            s += f"\n(국부) x={lx:,.1f}, y={ly:,.1f}"
        return s

    def _node_txt(self, nid):
        if nid is None:
            return "-"
        others = [o for o in T.members_at(self.res, nid)]
        h, _ = T.host_of(self.res, nid)
        s = f"N{nid}"
        if h is not None:
            s += f" (T접합: {h.display_name()} #{h.id})"
        s += f" · 공유 {len(others)}"
        return s

    def _show_info(self, m):
        if not self.prop_win.winfo_exists():       # Property 창이 닫혀(파괴돼) 있으면 다시 만듦
            self._build_prop()
        for v in self.info_rows.values():
            v.set("")
        if not m:
            self.name_var.set("-")
            self.kind_var.set("")
            self.kind_cb.config(state="disabled")
            self.kind_note.config(text="")
            self.sel_lbl.config(text="(없음)")
            self.ed_w.set(""); self.ed_d.set("")
            self._draw_design(None)
            return
        self.name_var.set(m.display_name())
        self.kind_var.set(KIND_KO[m.kind])
        self.kind_cb.config(state="readonly")
        self.kind_note.config(text=f"#{m.id}" + ("  ◆형상판별" if m.auto else "") + ("  ✎사용자" if m.user else ""))
        self.sel_lbl.config(text=f"{KIND_KO[m.kind]} {m.display_name()}  #{m.id}  {m.size_text()}")
        R = self.info_rows
        if m.kind == "column":
            if m.shape == "round":
                R["크기"].set(f"원형 Ø{m.diameter:.0f}")
            else:
                R["크기"].set(f"{m.b:.0f} × {m.h:.0f} mm" + ("  (비정형, 외접사각형)" if m.shape == "polygon" else ""))
            R["중심"].set(self._fmt_pt(m.center))
            R["각도"].set(f"{m.angle:.2f}° (긴 변 방향)")
            R["절점"].set(self._node_txt(m.node))
            self.ed_w.set(f"{m.b:.0f}"); self.ed_d.set(f"{m.h:.0f}")
        else:
            if m.kind == "wall":
                R["크기"].set(f"두께 t = {m.width:.0f} mm")
            else:
                R["크기"].set(f"폭 B = {m.width:.0f} mm" + (f",  춤 D = {m.depth:.0f} mm" if m.depth else
                                                             "  (춤: 평면도에 없음)"))
            R["길이 L(중심)"].set(f"{m.length_cc:,.0f} mm  (절점 i–j)")
            R["순경간 ln"].set(f"{m.length_clear:,.0f} mm" + (f"  (지지면 i {m.off1:.0f} / j {m.off2:.0f})"
                                                            if m.off1 or m.off2 else ""))
            R["시점"].set("i: " + self._fmt_pt(m.p1))
            R["종점"].set("j: " + self._fmt_pt(m.p2))
            R["각도"].set(f"{m.angle:.2f}°" if not m.curved else f"곡선 R={m.arc['r']:,.0f}")
            inner = f"  · 중간 T접합 {len(m.inner)}" if m.inner else ""
            R["절점"].set(f"i {self._node_txt(m.n1)}\nj {self._node_txt(m.n2)}{inner}")
            self.ed_w.set(f"{m.width:.0f}"); self.ed_d.set(f"{m.depth:.0f}" if m.depth else "")
        R["레이어"].set(m.layer)
        R["이름 근거"].set(SRC_KO.get(m.name_source, ""))
        R["도면 표기"].set(", ".join(dict.fromkeys(m.labels)) or "-")
        dz = getattr(m, "design", None) or {}
        if dz:
            from cad_analysis.sched import schedlist as SL
            R["일람표"].set(f"{dz.get('code', '')}  {SL.size_text(dz)}\n" +
                           SL.rebar_text({"kind": m.kind, "pos": dz.get("pos", [])}))
        else:
            R["일람표"].set("-")
        self._draw_design(m)
        self._info_more(m)
        R["비고"].set("\n".join(m.notes) or "-")

    def _edit_name(self):
        if not self.sel:
            return
        self.name_lbl.pack_forget()
        self.edit_btn.pack_forget()
        self.name_edit.pack(side="left")
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, self.sel.name)
        self.name_entry.focus_set()
        self.name_entry.select_range(0, "end")

    def _edit_ok(self):
        if self.sel:
            new = self.name_entry.get().strip()
            if new != self.sel.name:
                self._push_undo()
                self.sel.name = new
                self.sel.name_source = SRC_USER
                self.log(f"#{self.sel.id} 이름 변경 → {new or '(미표기)'}")
                self._edit_cancel()
                self._after_edit(select=self.sel)
                return
        self._edit_cancel()

    def _edit_cancel(self):
        if self.name_edit.winfo_ismapped():
            self.name_edit.pack_forget()
            self.name_lbl.pack(side="left")
            self.edit_btn.pack(side="left", padx=6)

    def _fill_tree(self):
        """부재 목록 = Works 트리 (works.py)."""
        self._works_fill()

    # ------------------------------------------------------------------ 좌표계
    def coord_dialog(self):
        CoordDialog(self.root, self.cs, self._set_cs, self._start_pick, self._auto_rot)

    def _set_cs(self, cs):
        self.cs = cs
        self._set_dirty(True)
        self.redraw()
        self._show_info(self.sel)

    def _start_pick(self):
        self.pick_origin = True
        self.cv.config(cursor="target")
        self.status.config(text="원점으로 쓸 기둥(또는 점)을 클릭하세요.")

    def _auto_rot(self):
        hist = {}
        for m in self.members:
            if m.kind in ("girder", "beam") and not m.curved:
                a = round(m.angle % 90, 1)
                hist[a] = hist.get(a, 0) + m.length_cc
        if not hist:
            return 0.0
        a = max(hist, key=hist.get)
        return a if a < 45 else a - 90

    # ------------------------------------------------------------------ 도움말
    def help_keys(self):
        TextWindow(self.root, "단축키", self.KEYS_TEXT, "520x420")

    def help_about(self):
        from cad_analysis.ui.dialogs import AboutDialog
        from cad_analysis.license import licensing as LC
        st = LC.status()
        AboutDialog(self.root, [("라이선스", st.get("message", "")), ("기기 코드", st.get("code", "")),
                                ("DB", db.DB_PATH), ("설정", S.PATH),
                                ("Ollama", f"{self.host.get()}  ·  모델 {self.model.get() or '-'}")])

    def help_license(self):
        from cad_analysis.license.licensing_ui import LicenseDialog
        dlg = LicenseDialog(self.root)
        self.root.wait_window(dlg)
        self._show_license()

    def _show_license(self):
        from cad_analysis.license import licensing as LC
        try:
            st = LC.status()
        except Exception:  # noqa: BLE001
            return
        col = "#7EE0A1" if st.get("state") == "licensed" else TH.TOP_HI if st.get("ok") else "#F3A3A3"
        self.hd_lic.config(text=LC.short_text(st), fg=col)
