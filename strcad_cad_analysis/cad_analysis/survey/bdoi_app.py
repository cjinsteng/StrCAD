"""BDOI Manager — 프로젝트 현장조사 화면 (현장조사 전용)

어플(휴대폰)로 하는 현장조사의 도면 준비 · 자료 주고받기 · 검측 정리 · 내보내기만 다룸. 도면에서 부재를 찾는 분석은 CAD Analysis (ui/app.py) 에만 있음.
리본: 도면 종류(구조평면도·건축평면도·일람표 + 층) · 도면(새 조사 도면 DXF·PDF·JPG/PNG, 불러오기, 축척, 부재리스트)
      · 축(축 읽기 · 축 편집) · 전차보고서 · 현장조사 현황(작업자별 분야 상태·진행률)
      · 수정(검측별 부재검측·균열검토·하중조사 / 스케치 부재·자유선·메모 / 직교·되돌리기·스냅·삭제 — 휴대폰 앱과 같은 방식)
      · 내보내기(조사표 CSV · 검측·스케치 DXF · 손상물량표·사진첩) · 도움말
왼쪽 Works 탭: 도면보기(어플 도면 LIST 와 같은 분류 · 검측/스케치 개수) | 단면보기(부재 · 단면 · 일람표 인식) | 현장조사(지금 도면의 검측 · 스케치)
코드: 이 파일 = 리본 · 층/종류 · 도면 넣기 · 축 · 스케치 · Works / survey_app.py = 검측위치 · 입력창 / mobile_ui.py = 휴대폰 파일
      damage_ui.py = 손상물량표 / ui/drawing.py = 도면 화면 공통(CAD Analysis 와 같이 씀)
"""
from __future__ import annotations

import math
import uuid
import os
import tkinter as tk
from datetime import datetime, timezone
from tkinter import ttk, messagebox, simpledialog, filedialog

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common import sheet_types as ST
from cad_analysis.survey import survey as SV
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey.damage_ui import DamageMixin
from cad_analysis.survey.mobile_ui import MobileMixin
from cad_analysis.survey.survey_app import SurveyMixin
from cad_analysis.ui.drawing import DrawingApp
from cad_analysis.common.model import KIND_KO

SK_PREFIX = {"beam": "G", "column": "C", "wall": "W"}
SK_KO = {"beam": "보", "column": "기둥", "wall": "벽체"}
SWATCH = TH.ACCENT                 # Works 목록 도면 점 색
TAB_FG = "#C4CCDD"                 # 남색 탭 줄의 글자
SK_COLOR = "#2563eb"


def _now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class BdoiApp(SurveyMixin, MobileMixin, DamageMixin, DrawingApp):
    WIN_TITLE = "StrCAD BDOI Manager"
    BG_HELP = "리본 '불러오기 ▾ › 어플 작성자료 불러오기'로 휴대폰 조사 파일(.strsv)을 다시 불러오면 그림이 채워집니다."

    def __init__(self, root, store, task, proj, user, on_close=None):
        self.bd_store, self.bd_task, self.bd_proj, self.bd_user = store, task, proj, user
        self.bd_project = proj.get("cad_project") or f"[{task['name']}] {proj['name']}"
        self.bd_on_close = on_close
        self.sk_tool = None              # None / member / free / text / erase
        self._sk_start = None
        self._sk_pts = None
        self._sk_hl = set()
        super().__init__(root)
        self.project = self.bd_project
        self.cfg["inspector"] = user                 # 검측자 = 로그인 작업자 (아래 검토자 칸은 BDOI 에서 숨김)
        root.title(f"StrCAD BDOI Manager — {task['name']} / {proj['name']}  ({user})")
        self.status.config(text="새 조사 도면(DXF·PDF·사진)을 만들거나 불러오세요 — 저장하면 위 '도면 종류·층'으로 이 프로젝트에 들어갑니다.")
        self.root.after(150, self._bd_start)
        self.cv.bind("<ButtonPress-3>", lambda e: setattr(self, "_bd_r3", (e.x, e.y)), add="+")
        self.cv.bind("<ButtonRelease-3>", self._bd_rclick, add="+")      # 도면 오른쪽 클릭(끌지 않고) = 메뉴
        if len(self.trees) > 1:                                          # 단면보기 › 인식 단면 Section: Delete 키 = 고른 부재 삭제
            self.trees[1].bind("<Delete>", self._bd_sr_delkey, add="+")

    # ------------------------------------------------------------------ 머리글 · 리본
    def _build_header(self):
        from cad_analysis import __version__
        hd = self._hd_logo("BDOI Manager")
        for t, v in (("과업명", self.bd_task['name']), ("프로젝트", self.bd_proj['name'])):
            tk.Label(hd, text=t, bg=TH.NAVY, fg=TH.TOP_SUB, font=TH.FONT).pack(side="left", padx=(0, 4))
            tk.Label(hd, text=f"[{v}]", bg=TH.NAVY, fg=TH.TOP_INK, font=TH.FONT_B).pack(side="left", padx=(0, 16))
        self.hd_doc = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.TOP_SUB, font=TH.FONT)
        self.hd_doc.pack(side="left", padx=(0, 16))
        tk.Label(hd, text=f"v{__version__}", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT_MONO).pack(side="right", padx=(6, 16))
        self.hd_ai = tk.Label(hd, text="● AI 확인 중", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT)
        self.hd_ai.pack(side="right", padx=6)
        uim = TH.image("icons/user_16.png")
        tk.Label(hd, text=f" {self.bd_user}", image=uim, compound="left", bg=TH.NAVY, fg=TH.TOP_INK,
                 font=TH.FONT_B).pack(side="right", padx=10)
        self.hd_lic = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.TOP_HI, font=TH.FONT, cursor="hand2")
        self.hd_lic.pack(side="right", padx=10)
        self.hd_lic.bind("<Button-1>", lambda e: self.help_license())
        self.root.after(200, self._show_license)

    def _build_ribbon(self):
        self._bd_survey = False              # True = 검측 화면 (오른쪽이 입력창) · False = 오른쪽이 Works 목록
        self.bd_rb = ttk.Frame(self.root, padding=(0, 0, 0, 1), style="Rib.TFrame")
        self.bd_rb.pack(fill="x")
        self._bd_ribbon(self.bd_rb)

    def _build(self):
        super()._build()
        if str(self.left_dock) not in [str(p) for p in self.pw.panes()]:
            self.pw.insert(0, self.left_dock, weight=1)
        self.list_dock.set("both")

    def _tab_key(self):
        return "survey" if self._bd_survey else "file"

    def _goto_tab(self, key):
        """"survey" = 검측 화면 · 그 밖 = 도면 화면"""
        if (key == "survey") != self._bd_survey:
            self._bd_survey = key == "survey"
            self._tab_changed()

    def _preview_opened(self):
        self._goto_tab("file")

    RB_TABS = (("file", "파일"), ("pre", "현장조사 전"), ("on", "현장조사 시"), ("post", "현장조사 후"), ("fn", "기능"))

    def _bd_ribbon(self, p):
        """메뉴 탭 [파일 | 현장조사 전 | 현장조사 시 | 현장조사 후 | 기능] → 누르면 아래에 그 기능들, 같은 탭을 다시 누르면 숨기기"""
        bar = tk.Frame(p, bg=TH.NAVY_2)
        bar.pack(fill="x")
        tk.Frame(bar, bg=TH.NAVY_2, width=10).pack(side="left")
        body = ttk.Frame(p, style="Rib.TFrame")
        self.bd_rb_body = body
        self.bd_tab_btn, self.bd_tab_pg = {}, {}
        for k, t in self.RB_TABS:
            b = tk.Label(bar, text=t, bg=TH.NAVY_2, fg=TAB_FG, font=TH.FONT_B, padx=20, pady=8, cursor="hand2")
            b.pack(side="left", padx=(0, 2), pady=(4, 0))
            b.bind("<Button-1>", lambda e, k=k: self.bd_tab(k))
            b.bind("<Enter>", lambda e, b=b, k=k: b.config(bg=TH.NAVY_3, fg="white") if k != self._bd_tab_cur else None)
            b.bind("<Leave>", lambda e, b=b, k=k: b.config(bg=TH.NAVY_2, fg=TAB_FG) if k != self._bd_tab_cur else None)
            self.bd_tab_btn[k] = b
            self.bd_tab_pg[k] = ttk.Frame(body, style="Rib.TFrame", padding=(6, 4))
        self._bd_quick(bar)
        self._bd_tab_cur = None
        T = self.bd_tab_pg
        self._bd_ribbon_groups(T)
        TH.paint_ribbon(body)                    # 리본 안 글자·체크 = 흰 바탕
        self.bd_tab(self.cfg.get("bdoi_tab") or "file")

    def _bd_quick(self, bar):
        """탭 줄 오른쪽: 어느 탭에서나 보이는 버튼 — 이전 · 다음 도면 | PDF 열기 · 도면 등록 | 저장"""
        box = tk.Frame(bar, bg=TH.NAVY_2)
        box.pack(side="right", padx=(0, 12))
        self.bd_quick = {}
        for k, t, c in (("prev", "◀ 이전 도면", lambda: self.bd_step(-1)), ("next", "다음 도면 ▶", lambda: self.bd_step(1)),
                        ("pdf", "PDF 열기", self.bd_open_pdf), ("reg", "도면 등록", lambda: self.bd_sheet_reg()),
                        ("save", "저장", self._ctrl_s)):
            b = tk.Label(box, text=t, bg=TH.NAVY_3, fg="white", font=TH.FONT, padx=12, pady=5, cursor="hand2")
            b.pack(side="left", padx=(14 if k in ("pdf", "save") else 3, 0), pady=5)
            b.bind("<Button-1>", lambda e, c=c: c())
            b.bind("<Enter>", lambda e, b=b: b.config(bg=TH.ACCENT))
            b.bind("<Leave>", lambda e: self._bd_quick_paint())
            self.bd_quick[k] = b
        for seq, d in (("<Control-Prior>", -1), ("<Control-Next>", 1)):
            self.root.bind(seq, lambda e, d=d: self.bd_step(d) or "break")
        self.root.bind("<Control-o>", lambda e: self.bd_open_pdf() or "break")

    def _bd_quick_paint(self):
        """[저장] = 저장 안 한 것이 있으면 파랗게"""
        for k, b in getattr(self, "bd_quick", {}).items():
            on = k == "save" and getattr(self, "dirty", False)
            b.config(bg=TH.ACCENT if on else TH.NAVY_3, text="저장 ●" if on else "저장" if k == "save" else b.cget("text"))

    def bd_step(self, d):
        """왼쪽 도면보기 목록 순서로 이전(-1) · 다음(1) 도면 열기"""
        if self.busy:
            return
        rows = []
        self._bd_rows_sheet(lambda _p, _i, _t, _c=None, _info="", _n="", data=None: rows.append(data or {}))
        ids = [r["aid"] for r in rows if r.get("aid") is not None]
        if not ids:
            self.status.config(text="아직 넣은 도면이 없습니다 — [PDF 열기] 또는 [도면 등록] 으로 넣으세요")
            return
        k = ids.index(self.db_id) + d if self.db_id in ids else 0 if d > 0 else len(ids) - 1
        if not 0 <= k < len(ids):
            self.status.config(text="마지막 도면입니다" if d > 0 else "첫 도면입니다")
        elif self._confirm_discard():
            self._open_db_id(ids[k])

    def bd_tab(self, k):
        """메뉴 탭 누름 — 같은 탭을 다시 누르면 아래 기능 숨기기 (도면을 넓게)"""
        if k not in self.bd_tab_pg:
            k = "file"
        if k == self._bd_tab_cur:
            self.bd_tab_pg[k].pack_forget()
            self.bd_rb_body.pack_forget()
            self.bd_tab_btn[k].config(bg=TH.NAVY_2, fg=TAB_FG)
            self._bd_tab_cur = None
            return
        for kk, pg in self.bd_tab_pg.items():
            pg.pack_forget()
            self.bd_tab_btn[kk].config(bg=TH.NAVY_2, fg=TAB_FG)
        self.bd_rb_body.pack(fill="x")
        self.bd_tab_pg[k].pack(fill="x", anchor="w")
        self.bd_tab_btn[k].config(bg=TH.PANEL, fg=TH.INK)
        self._bd_tab_cur = k
        if self.cfg.get("bdoi_tab") != k:
            self.cfg["bdoi_tab"] = k
            try:
                self._save_cfg()
            except Exception:       # noqa: BLE001
                pass

    def _bd_ribbon_groups(self, T):
        # ── 파일 : 도면 종류 · 도면
        p = T["file"]
        # ① 도면 종류
        g = self._grp(p, "도면 종류")
        self.bd_type = tk.StringVar(value=ST.SHEET_TYPES[0])
        self.bd_story = tk.StringVar(value="")
        ttk.Label(g, text="도면 종류 :").grid(row=0, column=0, sticky="w")
        self.bd_type_cb = ttk.Combobox(g, textvariable=self.bd_type, state="readonly", width=10,
                                       values=self._bd_types())
        self.bd_type_cb.grid(row=0, column=1, padx=3, pady=2)
        ttk.Button(g, text="추가", width=4, command=self.bd_add_type).grid(row=0, column=2)
        ttk.Label(g, text="층 / 종류 :").grid(row=1, column=0, sticky="w")
        self.bd_story_cb = ttk.Combobox(g, textvariable=self.bd_story, state="readonly", width=10)
        self.bd_story_cb.grid(row=1, column=1, padx=3, pady=2)
        ttk.Button(g, text="추가", width=4, command=self.bd_add_story).grid(row=1, column=2)
        self.bd_type_cb.bind("<<ComboboxSelected>>", lambda e: self._bd_fill_stories())      # 층/종류는 도면 종류별 목록
        ttk.Button(g, text="열기", command=self.bd_goto).grid(row=2, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        # ② 도면
        g = self._grp(p, "도면")
        self._big(g, "🗂\n도면\n등록", self.bd_sheet_reg, 6, accent=True)
        b = self._big(g, "📂\n새 조사\n도면 ▾", None, 6)
        b.config(command=lambda b=b: self._bd_menu(b, (("🗂  도면 등록 창 (DXF·PDF·사진 한꺼번에 · 층별로 끌어다 놓기)", self.bd_sheet_reg),
                                                      ("📐  DXF (구조·건축 도면)", self.open_dxf),
                                                      ("📄  PDF (원본 그대로 · 여러 장)", self.bd_open_pdf),
                                                      ("📷  JPG · PNG (사진·스캔)", lambda: self._bd_pick(lambda: self.new_field_sheet(mode="photo"))),
                                                      ("⬜  빈 도면 (격자)", lambda: self._bd_pick(lambda: self.new_field_sheet(mode="blank"))))))
        b = self._big(g, "📥\n불러\n오기 ▾", None, 6)
        b.config(command=lambda b=b: self._bd_menu(b, (("📱  어플 작성자료 불러오기 (.strsv)", self.mobile_import),
                                                      ("🔍  CAD Analysis 자료 불러오기 (새 도면으로)", lambda: self._bd_pick(self.bd_import_cad)),
                                                      ("🧱  CAD Analysis 부재·축만 지금 도면에 넣기", self.bd_import_members),
                                                      ("📂  이 프로젝트 도면 열기", self.open_db),
                                                      ("📑  PDF 시트 등록", self.register_pdf))))
        self._big(g, "📏\n축척\n맞추기", self.calibrate_scale, 6)
        b = self._big(g, "↻\n도면\n회전 ▾", None, 6)
        b.config(command=lambda b=b: self._bd_menu(b, self._turn_items()))
        b = self._big(g, "📋\n부재\n리스트 ▾", None, 6)
        b.config(command=lambda b=b: self._bd_menu(b, (("📂  불러오기 (Auto Table 에서 저장한 리스트)", self.import_schedule),
                                                      ("✏  새로작성 (Auto Table)", self.edit_in_autotable),
                                                      ("📋  리스트 보기", self.show_schedule_list),
                                                      ("↔  부재일람 ↔ 현장검측 비교", lambda: self.toggle_schedule(True)),
                                                      ("🔎  일람표 인식 (도면보기 › 일람표 도면에서 부재 찾기)", lambda: self.bd_sched_recog(None)))))
        # ── 현장조사 전 : 축 · 전차보고서
        p = T["pre"]
        # ③ 축 (어플의 축 인식 · 축 편집과 같은 기능 — 부재 분석은 CAD Analysis 에서)
        g = self._grp(p, "축")
        self._big(g, "#\n축\n읽기", self.bd_axes_only, 5)
        self._big(g, "✎\n축\n편집", self.bd_axes_edit, 5)
        # ③-2 전차보고서 (이전 정밀안전진단 — 외관조사망도 · 현장조사 사진첩 → 어플 '전차비교')
        g = self._grp(p, "전차보고서")
        self._big(g, "🗺\n외관조사\n망도", self.bd_prev_dmg, 8)
        self._big(g, "🖼\n현장조사\n사진첩", self.bd_prev_photo, 8)
        self._big(g, "📋\n분석\n결과", self.bd_prev_show, 6)
        self._big(g, "🧩\n평면도에\n겹치기", self.bd_prev_overlay, 8)
        self.show_prev_ov = tk.BooleanVar(value=True)
        ttk.Checkbutton(g, text="전차도면\n겹쳐 보기", variable=self.show_prev_ov, command=self.redraw).pack(side="left", padx=(4, 0))
        self.hide_color = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="색 표시\n숨기기", variable=self.hide_color, command=self.bd_hide_color).pack(side="left", padx=(4, 0))
        # ── 현장조사 시 : 현장조사 현황 · 검토자 협업
        p = T["on"]
        # ④ 현장조사 현황 (작업자별)
        g = self._grp(p, f"현장조사 현황 ({self.bd_user})")
        mine = self.bd_store.my_progress(self.bd_proj["id"], self.bd_user)
        self.bd_prog = {}
        for r, c in enumerate(BS.CATS):
            st, pc = mine[c]
            sv, pv = tk.StringVar(value=st), tk.StringVar(value=f"{pc}%")
            ttk.Label(g, text=f"{c} :").grid(row=r, column=0, sticky="w")
            cb1 = ttk.Combobox(g, textvariable=sv, values=list(BS.STATES), state="readonly", width=7)
            cb1.grid(row=r, column=1, padx=2, pady=1)
            cb2 = ttk.Combobox(g, textvariable=pv, values=[f"{k}%" for k in range(0, 101, 10)], width=4)
            cb2.grid(row=r, column=2, padx=2, pady=1)
            for cb in (cb1, cb2):
                cb.bind("<<ComboboxSelected>>", lambda e, c=c: self.bd_set_progress(c))
            cb2.bind("<Return>", lambda e, c=c: self.bd_set_progress(c))
            cb2.bind("<FocusOut>", lambda e, c=c: self.bd_set_progress(c, quiet=True))
            self.bd_prog[c] = (sv, pv)
        # ④-2 검토자 협업 (survey/mobile_ui.py)
        g = self._grp(p, "검토자 협업")
        self._big(g, "👥\n검토자\n협업", self.collab_dialog, 7)
        self._big(g, "📱\n모바일로\n내보내기", self.mobile_export, 9)
        self._big(g, "📥\n어플 자료\n불러오기", self.mobile_import, 9)
        self._big(g, "📷\n원본 사진\n불러오기", self.originals_import, 9)
        self.wifi_btn = self._big(g, "📶\nWi-Fi\n연결", self.mobile_wifi, 7)     # 연결 중 표시도 이 버튼에
        g = self._grp(p, "조사 내용")                         # (v2.119) 어플 장비조사 내용 전부 (survey/equip_ui.py)
        self._big(g, "📋\n장비조사\n보기", self.equip_view, 8)
        # ── 현장조사 후 : 수정 · 내보내기
        p = T["post"]
        # ⑤ 수정 (휴대폰 앱과 같은 방식)
        g = self._grp(p, "수정")
        self.bd_tool = tk.StringVar(value="select")
        self._bd_cur = self._bd_prev = "select"

        def _trk(*_a):                       # 바로 전 값 기억 (같은 버튼을 한 번 더 누르면 취소하려고)
            self._bd_prev, self._bd_cur = self._bd_cur, self.bd_tool.get()
        self.bd_tool.trace_add("write", _trk)
        ttk.Label(g, text="검측별 :").grid(row=0, column=0, sticky="w")
        for k, (v, t) in enumerate((("sv:부재검측", "부재검측"), ("sv:균열검토", "균열검토"), ("sv:하중조사", "하중조사"))):
            ttk.Radiobutton(g, text=t, value=v, variable=self.bd_tool, style="Toolbutton",
                            command=self._bd_tool_click).grid(row=0, column=1 + k, sticky="ew", padx=1, pady=1)
        ttk.Label(g, text="스케치 :").grid(row=1, column=0, sticky="w")
        for k, (v, t) in enumerate((("sk:member", "부재"), ("sk:free", "자유선"), ("sk:text", "메모"))):
            ttk.Radiobutton(g, text=t, value=v, variable=self.bd_tool, style="Toolbutton",
                            command=self._bd_tool_click).grid(row=1, column=1 + k, sticky="ew", padx=1, pady=1)
        self.sk_mem = tk.StringVar(value="보")
        self.sk_size = tk.StringVar(value="400")
        ttk.Label(g, text="부재 :").grid(row=2, column=0, sticky="w")
        cbm = ttk.Combobox(g, textvariable=self.sk_mem, values=["보", "기둥", "벽체"], state="readonly", width=6)
        cbm.grid(row=2, column=1, padx=1)
        cbm.bind("<<ComboboxSelected>>", lambda e: self.sk_size.set({"보": "400", "기둥": "500×500", "벽체": "200"}[self.sk_mem.get()]))
        ttk.Entry(g, textvariable=self.sk_size, width=9).grid(row=2, column=2, padx=1)
        ttk.Label(g, text="mm", foreground=TH.MUTED).grid(row=2, column=3, sticky="w")
        ttk.Separator(g, orient="vertical").grid(row=0, column=4, rowspan=3, sticky="ns", padx=6)
        self.bd_ortho = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="직교켜기", variable=self.bd_ortho, style="Toolbutton").grid(row=0, column=5, sticky="ew", padx=1)
        ttk.Button(g, text="되돌리기", command=self.undo).grid(row=0, column=6, sticky="ew", padx=1)
        ttk.Checkbutton(g, text="스냅켜기", variable=self.os_on, style="Toolbutton",
                        command=self._os_status).grid(row=1, column=5, sticky="ew", padx=1)
        ttk.Radiobutton(g, text="삭제", value="erase", variable=self.bd_tool, style="Toolbutton",
                        command=self._bd_tool_click).grid(row=1, column=6, sticky="ew", padx=1)
        ttk.Radiobutton(g, text="선택", value="select", variable=self.bd_tool, style="Toolbutton",
                        command=self._bd_tool_click).grid(row=2, column=5, columnspan=2, sticky="ew", padx=1)
        # ⑤-2 검측 더보기 — 용도 추가 · 구간 검측 · 용도별로 보이기
        g = self._grp(p, "검측 더보기")
        self.sv_purpose_cb = ttk.Combobox(g, textvariable=self.sv_purpose, values=[k for k, v in self.P.items() if not v.get("line")], state="readonly", width=12)
        self.sv_purpose_cb.grid(row=0, column=0, columnspan=2, sticky="ew", padx=1, pady=1)
        self.sv_purpose_cb.bind("<<ComboboxSelected>>", lambda e: (self.bd_tool.set("sv:" + self.sv_purpose.get()), self.bd_tool_changed()))
        ttk.Button(g, text="＋ 용도 추가", command=self._sv_add_purpose).grid(row=1, column=0, sticky="ew", padx=1, pady=1)
        ttk.Radiobutton(g, text="구간 검측", value="span", variable=self.bd_tool, style="Toolbutton",
                        command=self._bd_tool_click).grid(row=1, column=1, sticky="ew", padx=1, pady=1)
        self.sv_vis_mb = ttk.Menubutton(g, text="👁 표시할 조사 ▾", direction="below")
        self.sv_vis_menu = tk.Menu(self.sv_vis_mb, tearoff=0, postcommand=self._sv_vis_build)
        self.sv_vis_mb["menu"] = self.sv_vis_menu
        self.sv_vis_mb.grid(row=2, column=0, columnspan=2, sticky="ew", padx=1, pady=1)
        # ⑥ 내보내기 (survey/survey_app.py · damage_ui.py)
        g = self._grp(p, "내보내기")
        for i, (t, c) in enumerate((("📤 조사표 CSV", self.survey_export), ("📐 검측·스케치 DXF", self.survey_dxf),
                                    ("📑 손상물량표·사진첩", self.damage_report))):
            ttk.Button(g, text=t, width=17, command=c).grid(row=i, column=0, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="🧹 검측점 정리", width=13, command=self.survey_arrange).grid(row=0, column=1, sticky="ew", padx=1, pady=1)   # (v2.77)
        # ── 기능 : 도움말
        p = T["fn"]
        # ⑦ 도움말
        g = self._grp(p, "도움말")
        ttk.Button(g, text="AI 설정", width=7, command=self.ai_settings).grid(row=0, column=0, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="라이선스", width=7, command=self.help_license).grid(row=0, column=1, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="단축키", width=7, command=self.help_keys).grid(row=1, column=0, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="정보", width=7, command=self.help_about).grid(row=1, column=1, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="모바일로", width=7, command=self.mobile_export).grid(row=2, column=0, sticky="ew", padx=1, pady=1)
        ttk.Button(g, text="저장", width=7, command=lambda: self._ctrl_s()).grid(row=2, column=1, sticky="ew", padx=1, pady=1)

    def equip_view(self):
        """장비조사 보기 — 건물의 모든 도면에서 어플로 적은 시험 · 값 · 메모 · 사진"""
        from cad_analysis.survey import equip_ui as EU
        return EU.open_window(self)

    # ------------------------------------------------------------------ 도면 돌리기 → survey/sheet_turn.py
    def _turn_items(self, aids=None):
        return [(t, lambda d=d: self.bd_turn(d, aids)) for t, d in
                (("⟳  오른쪽으로 90°", 90), ("⟲  왼쪽으로 90°", 270), ("↕  180°", 180))]

    def bd_turn(self, deg, aids=None):
        """도면(없으면 지금 연 도면)을 시계 방향으로 돌려 저장 — 그림 · PDF · 검측점 · 스케치 · 축 · 전차 위치 모두 같이"""
        from cad_analysis.survey import sheet_turn as TN
        if self.busy:
            return
        if aids is None:
            if not self.res or self.mode != "result":
                messagebox.showinfo("도면 회전", "먼저 도면을 여세요.", parent=self.root)
                return
            bad = TN.why(self.res, (self._bd_tags().get(str(self.db_id)) or {}).get("type", ""))
            if bad:
                messagebox.showinfo("도면 회전", bad + ".", parent=self.root)
                return
        if self.res is not None and (aids is None or self.db_id in aids) and (self.dirty or self.db_id is None):
            if not messagebox.askokcancel("도면 회전", "지금 도면의 바뀐 내용을 먼저 저장하고 돌립니다.", parent=self.root) or not self.save_db():
                return
        aids = list(aids) if aids else [self.db_id]
        types = {a: (self._bd_tags().get(str(a)) or {}).get("type", "") for a in aids}

        def work():
            ok, bad = [], []
            for a in aids:
                try:
                    ok.append((a, TN.turn_sheet(a, deg, types[a])))
                except Exception as e:      # noqa: BLE001 — 한 장이 안 돼도 나머지는 돌림
                    bad.append(str(e))
            return ok, bad

        def done(r):
            ok, bad = r
            w = getattr(self, "_reg_win", None)
            for a, _r in ok:
                if w is not None and w.winfo_exists():
                    w._pv_img.pop(("s", a), None)
            if any(a == self.db_id for a, _r in ok):
                self._open_db_id(self.db_id)
            if ok:
                n = sum(x["prev"] for _a, x in ok)
                msg = f"도면 회전: {ok[0][1]['name']}" + (f" 외 {len(ok) - 1}장" if len(ok) > 1 else "") + f" — {TN.NAMES[deg % 360]} 돌려 저장했습니다"
                self.log(msg + (f" · 전차보고서 위치 {n}곳도 같이" if n else ""))
                self.status.config(text=msg)
            if bad:
                messagebox.showwarning("도면 회전", "돌리지 못한 도면이 있습니다.\n" + "\n".join(bad), parent=self.root)
        self._run_bg(work, done, f"도면 {len(aids)}장 돌리는 중…")

    def _bd_menu(self, btn, items):
        mn = tk.Menu(self.root, tearoff=0)
        for t, c in items:
            mn.add_command(label=t, command=c)
        try:
            mn.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            mn.grab_release()

    # ------------------------------------------------------------------ 시작 · 저장 · 층/종류
    def _bd_start(self):
        self._bd_fix_types()
        self._bd_fill_stories()
        try:
            sheets = db.project_sheets(self.bd_project)
        except Exception:       # noqa: BLE001
            sheets = []
        if sheets:
            self._open_db_id(sheets[-1][0])
        else:
            self._works_fill()
            self.root.after(400, self.bd_sheet_reg)          # 처음 = 도면 등록 창부터

    def bd_sheet_reg(self):
        """도면 등록 창 — 처음에 도면을 한꺼번에 넣을 때도, 나중에 더 넣거나 뺄 때도"""
        from cad_analysis.survey.sheet_reg_ui import SheetRegWindow
        w = getattr(self, "_reg_win", None)
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            w.refresh_rows()
            return w
        self._reg_win = SheetRegWindow(self)
        return self._reg_win

    def _bd_tags(self):
        return self._pinfo().get("bdoi_sheets", {})

    def _bd_types(self, extra=()):
        """도면 종류 = 어플 도면 LIST 와 같은 기본 종류 + 추가한 종류"""
        return ST.ordered(self.cfg.get("bdoi_types"), extra)

    def _bd_fix_types(self):
        """프로젝트를 열 때: 목록에서 빠지는 도면이 없게 분류 표시를 바로잡음
        · 어플 분류 이름('평면도(구조)' …) → PC 도면 종류 · 같은 종류·층에 두 장이면 뒤 도면은 '이름 (2)' · 표시가 없으면 '미정'"""
        for aid, _nm in db.project_sheets(self.bd_project):
            info = self._pinfo()
            tag = (info.get("bdoi_sheets") or {}).get(str(aid))
            if tag is None:
                if not any(r.get("drawing") == aid for r in info.get("stories", [])):
                    self.bd_move_type(aid, ST.UNSET)
            elif ST.norm(tag.get("type")) != tag.get("type") or self._bd_sheet_of(tag["type"], tag.get("story"), info) != aid:
                self.bd_move_type(aid, ST.norm(tag.get("type")))

    def _bd_free_level(self, t, nm, aid, info):
        """그 종류에서 다른 도면이 쓰지 않는 층/종류 이름 — 겹치면 'nm (2)' (같은 이름이면 뒤 도면이 목록에서 가려지므로)"""
        out, k = nm, 2
        while self._bd_sheet_of(t, out, info) not in (None, aid):
            out, k = f"{nm} ({k})", k + 1
        return out

    def bd_move_type(self, aid, t):
        """도면의 분류 바꾸기 (어플 도면 LIST ⋯ › 분류 와 같음)"""
        from cad_analysis.survey import sheet_reg as R
        info = self._pinfo()
        tag = (info.get("bdoi_sheets") or {}).get(str(aid)) or {}
        name = (db.meta(aid) or ("",))[0]
        t0 = tag.get("type")
        if t0 is None:                              # Story 에 연결만 된 도면
            t0 = next(("구조평면도" for r in info.get("stories", []) if r.get("drawing") == aid), ST.UNSET)
        nm = tag.get("story") or name
        if t0 == "구조평면도":                       # 예전 자리 비우기
            for r in info.get("stories", []):
                if r.get("drawing") == aid:
                    r["drawing"], r["drawing_name"] = None, ""
        (info.get("bdoi_sheets") or {}).pop(str(aid), None)
        own = (info.get("bdoi_levels") or {}).get(t0, [])
        if nm in own and self._bd_sheet_of(t0, nm, info) is None:
            own.remove(nm)
        if t in ("구조평면도", "건축평면도"):          # 이름에 층이 있고 그 층에 도면이 없으면 그 층으로
            st = R.guess(name)[1]
            hit = next((x for x in self._bd_levels(t, info) if st and R.norm_story(x) == R.norm_story(st)), None)
            if hit and self._bd_sheet_of(t, hit, info) is None:
                nm = hit
        nm = self._bd_free_level(t, nm, aid, info)
        if nm not in self._bd_levels(t, info):
            info.setdefault("bdoi_levels", {}).setdefault(t, []).append(nm)
        self._pinfo_save(info)
        self._bd_tag(aid, name, t, nm)
        if aid == self.db_id:
            self.bd_type.set(t)
            self._bd_fill_stories()
            self.bd_story.set(nm)
        self._bd_cur_shown = None
        self._works_fill()
        self.log(f"도면 분류: {name} → {t} · {nm}")

    def _bd_levels(self, t=None, info=None):
        """도면 종류별 층/종류 목록 — 구조평면도 = Story 층(레벨 순) + 추가한 것, 나머지 = 종류마다 따로"""
        t = t or self.bd_type.get()
        info = info if info is not None else self._pinfo()
        own = list((info.get("bdoi_levels") or {}).get(t, []))
        if t == "구조평면도":
            sts = [r.get("name") for r in sorted(info.get("stories", []), key=lambda r: -float(r.get("level") or 0))]
            base = sts + [x for x in own if x not in sts]
        else:
            base = own
        order = (info.get("bdoi_order") or {}).get(t)          # 도면 등록 창에서 ▲▼ 로 정한 순서
        if order:
            pos = {n: k for k, n in enumerate(order)}
            base = sorted(base, key=lambda n: (n not in pos, pos.get(n, 0)))
        return base

    def _bd_fill_stories(self):
        names = self._bd_levels()
        self.bd_story_cb.config(values=names)
        if self.bd_story.get() not in names:
            self.bd_story.set(names[-1] if names else "")

    def bd_add_type(self, master=None):
        v = simpledialog.askstring("도면 종류 추가", "도면 종류 이름 (예: 입면도, 단면도, 기초평면도)", parent=master or self.root)
        if v and v.strip():
            lst = self.cfg.setdefault("bdoi_types", [])
            if v.strip() not in lst and v.strip() not in ST.SHEET_TYPES:
                lst.append(v.strip())
                self._save_cfg()
            self.bd_type_cb.config(values=self._bd_types())
            self.bd_type.set(v.strip())

    def bd_add_story(self, t=None, master=None):
        """층/종류 추가 — 지금 도면 종류의 목록에 (구조평면도는 Story 층으로, 레벨 포함)"""
        from cad_analysis.survey.bdoi_main import _Form
        t = t or self.bd_type.get()
        fields = [(f"층/종류 이름 — {t} (예: B1F, 1F, 2F, Roof, 북측 입면)", "")]
        if t == "구조평면도":
            fields.append(("층 레벨 (m)", "0"))
        d = _Form(master or self.root, "층/종류 추가", fields)
        if not d.result or not d.result[0].strip():
            return None
        name = d.result[0].strip()
        info = self._pinfo()
        if t == "구조평면도":
            try:
                lv = float(d.result[1] or 0)
            except ValueError:
                lv = 0.0
            sts = info.setdefault("stories", [])
            if not any(r.get("name") == name for r in sts):
                sts.append({"name": name, "level": lv, "diaphragm": True, "drawing": None, "drawing_name": "", "grid": False})
        else:
            lv = info.setdefault("bdoi_levels", {}).setdefault(t, [])
            if name not in lv:
                lv.append(name)
        self._pinfo_save(info)
        if t == self.bd_type.get():
            self._bd_fill_stories()
            self.bd_story.set(name)
        self._works_fill()
        return name

    def _bd_pick(self, then, title="이 도면을 어디에 넣을까요?", note="", then2=None, label1="확인", label2=""):
        """새 조사 도면 · 불러오기 전에(DXF 는 영역을 고른 뒤) — 도면 종류와 층/종류를 고르거나 추가 (저장하면 그 도면/층으로)"""
        w = tk.Toplevel(self.root)
        w.title("도면 종류 · 층/종류")
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack()
        ttk.Label(f, text=title, font=TH.FONT_B).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 2 if note else 8))
        if note:
            ttk.Label(f, text=note, foreground=TH.MUTED, wraplength=320, justify="left").grid(row=10, column=0, columnspan=3, sticky="w", pady=(8, 0))
        tv, sv = tk.StringVar(value=self.bd_type.get()), tk.StringVar(value=self.bd_story.get())
        ttk.Label(f, text="도면 종류 :").grid(row=1, column=0, sticky="w")
        cbt = ttk.Combobox(f, textvariable=tv, state="readonly", width=16, values=list(self.bd_type_cb.cget("values")))
        cbt.grid(row=1, column=1, padx=4, pady=3)
        ttk.Label(f, text="층 / 종류 :").grid(row=2, column=0, sticky="w")
        cbs = ttk.Combobox(f, textvariable=sv, state="readonly", width=16)
        cbs.grid(row=2, column=1, padx=4, pady=3)

        def fill(_e=None):
            lv = self._bd_levels(tv.get())
            cbs.config(values=lv)
            if sv.get() not in lv:
                sv.set(lv[-1] if lv else "")
        cbt.bind("<<ComboboxSelected>>", fill)
        fill()

        def add_type():
            self.bd_add_type()
            cbt.config(values=list(self.bd_type_cb.cget("values")))
            tv.set(self.bd_type.get())
            fill()

        def add_lv():
            nm = self.bd_add_story(tv.get(), master=w)
            if nm:
                fill()
                sv.set(nm)
        ttk.Button(f, text="추가", width=5, command=add_type).grid(row=1, column=2)
        ttk.Button(f, text="추가", width=5, command=add_lv).grid(row=2, column=2)
        b = ttk.Frame(f)
        b.grid(row=3, column=0, columnspan=3, sticky="e", pady=(10, 0))

        def ok(fn=then):
            if not sv.get():
                messagebox.showinfo("층/종류", "층/종류를 고르거나 추가하세요.", parent=w)
                return
            self.bd_type.set(tv.get())
            self._bd_fill_stories()
            self.bd_story.set(sv.get())
            w.destroy()
            self.root.after(10, fn)
        ttk.Button(b, text=label1, command=ok).pack(side="right")
        if then2:
            ttk.Button(b, text=label2, command=lambda: ok(then2)).pack(side="right", padx=(6, 0))
        ttk.Button(b, text="취소", command=w.destroy).pack(side="right", padx=6)
        w.bind("<Return>", lambda e: ok())
        w.geometry(f"+{self.root.winfo_rootx() + 260}+{self.root.winfo_rooty() + 160}")
        w.grab_set()

    # ------------------------------------------------------------------ PDF 원본 그대로 넣기 (단일장 · 여러장)
    def bd_open_pdf(self):
        """새 조사 도면 › PDF — 파일 열기 → PDF 도면 열기 창(단일장/여러장 · 미리보기 · 도면 종류·층) → 쪽 그림 그대로 넣기"""
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.survey.pdf_open_ui import PdfOpenDialog
        ok, why = PD.available()
        if not ok and self._offer_install("pypdfium2", "PDF 쪽 그림 만들기"):
            ok, why = PD.available()
        if not ok:
            messagebox.showwarning("PDF", why, parent=self.root)
            return
        path = filedialog.askopenfilename(parent=self.root, title="PDF 도면 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("PDF 도면", "*.pdf"), ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        try:
            sizes = PD.page_sizes(path)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", str(e), parent=self.root)
            return
        if not sizes:
            messagebox.showinfo("PDF", "쪽이 없는 PDF 입니다.", parent=self.root)
            return

        def add_type(w):
            self.bd_add_type(master=w)
            return list(self.bd_type_cb.cget("values")), self.bd_type.get()
        sc = self.cfg.get("pdf_scale", 100)
        self._bd_pdf_dlg = PdfOpenDialog(self.root, path, sizes, self._bd_pdf_go, list(self.bd_type_cb.cget("values")),
                                         self._bd_levels, add_type=add_type,
                                         add_story=lambda t, w: self.bd_add_story(t, master=w),
                                         cur_type=self.bd_type.get(), cur_story=self.bd_story.get(),
                                         scale=str(int(sc)) if float(sc).is_integer() else str(sc),
                                         suggest=self._bd_story_of)

    def _bd_story_of(self, typ, title, taken=()):
        """도면 제목 → 층/종류 이름 (이 종류에 이미 그 도면이 있거나 제목에서 못 읽으면 '')"""
        from cad_analysis.survey import sheet_reg as R
        _t, st = R.guess(title or "", self._bd_types())
        plan = typ in ("구조평면도", "건축평면도")
        if not st and not plan:
            st = (title or "").replace(typ, "").strip() or (title or "")
        if not st:
            return ""
        info = self._pinfo()
        names = self._bd_levels(typ, info)
        nm = next((x for x in names if x == st or (plan and R.norm_story(x) == R.norm_story(st))), st)
        same = (lambda x: R.norm_story(x) == R.norm_story(nm)) if plan else (lambda x: x == nm)
        return "" if self._bd_sheet_of(typ, nm, info) is not None or any(same(x) for x in taken) else nm

    def _bd_undecided(self, typ, page, taken=()):
        """여러장 · 층 안 고름 → '[미정] n쪽' (겹치면 (2)…)"""
        have = set(self._bd_levels(typ)) | set(taken)
        base = f"[미정] {page + 1}쪽"
        nm, k = base, 2
        while nm in have:
            nm, k = f"{base} ({k})", k + 1
        return nm

    def _bd_pdf_go(self, o):
        """PDF 쪽 → 그림(원본 그대로) → 조사 도면으로 저장 · 글자·선 분석 없음 (축은 나중에 '축 읽기' — PDF 벡터에서)"""
        from concurrent.futures import ThreadPoolExecutor
        from cad_analysis.survey import sheets as SH
        from cad_analysis.survey import sheet_reg as R
        from cad_analysis.common.model import AnalysisResult
        path, pages, scale, typ = o["path"], list(o["pages"]), float(o["scale"]), o["type"]
        rot = o.get("rot") or {}                    # 여는 창에서 돌린 쪽
        self.cfg["pdf_scale"] = scale
        self._save_cfg()
        titles, n = dict(o.get("titles") or {}), [0]

        def one(p):
            uid, fp, isz, mm_px = SH.add_pdf_page(path, p, rot.get(p, 0))
            if p not in titles and not o.get("story"):
                titles[p] = R.pdf_title(path, p)
            n[0] += 1
            if len(pages) > 1:
                self.q.put(("call", lambda k=n[0]: self.prog_lbl.config(text=f"⏳ PDF 넣는 중… {k}/{len(pages)}장")))
            return p, uid, fp, (0.0, 0.0, isz[0] * mm_px * scale, isz[1] * mm_px * scale), isz      # 도면 mm (축척 반영)

        def work():
            with ThreadPoolExecutor(3) as ex:           # 그림 저장은 세 장씩 같이
                return list(ex.map(one, pages))

        def name_them():
            """쪽마다 층/종류: 고른 것 → 제목에서 읽은 것 → '[미정] n쪽'"""
            out, new = [], []
            for p in pages:
                st = o.get("story") if not o.get("multi") else ""
                st = st or self._bd_story_of(typ, titles.get(p, ""), new) or self._bd_undecided(typ, p, new)
                new.append(st)
                out.append(st)
            info = self._pinfo()
            have = set(self._bd_levels(typ, info))
            lv = info.setdefault("bdoi_levels", {}).setdefault(typ, [])
            lv += [x for x in new if x not in have and x not in lv]
            self._pinfo_save(info)
            return out

        def make(p, uid, fp, rect):
            res = AnalysisResult(extents=tuple(rect), source_file=path, kind="arch" if typ == "건축평면도" else "struct")
            res.region, res.axes, res.layer_roles = tuple(rect), [], {}
            res.bg_image, res.bg_rect, res.sheet_uid = fp, tuple(rect), uid
            res.pdf_page, res.pdf_scale, res.turn = p, scale, rot.get(p, 0)
            return res

        def nm_of(story):
            return story if typ and typ in story else f"{story} {typ}".strip()

        def done(out):
            stories = name_them()
            if not o.get("multi"):
                p, uid, fp, rect, isz = out[0]
                res, story = make(p, uid, fp, rect), stories[0]
                self.sub = None
                self._set_result(res)
                self.db_id, self.db_name = None, ""
                self.project = self.bd_project
                self.bd_type.set(typ)
                self._bd_fill_stories()
                self.bd_story.set(story)
                if self.save_db(name=nm_of(story)):
                    self.log(f"PDF 넣기: '{nm_of(story)}' — {os.path.basename(path)} {p + 1}쪽 원본 그대로 ({isz[0]}×{isz[1]}) · "
                             "축은 '축 읽기'로 읽습니다")
                return
            first = None
            for (p, uid, fp, rect, isz), story in zip(out, stories):
                aid = self._bd_save_new(make(p, uid, fp, rect), nm_of(story), typ, story)
                if aid is not None and first is None:
                    first = (aid, story)
            und = sum(1 for s in stories if s.startswith("[미정]"))
            msg = f"PDF 여러 장 넣기: {len(out)}장 → {typ}" + (f" · 제목에서 층/종류를 읽음 {len(out) - und}장" if und < len(out) else "") + (
                f" · [미정] {und}장은 Works › 도면보기 에서 더블클릭해 이름(층)을 바꾸세요" if und else "")
            self.log(msg)
            if first:
                self.dirty = False
                self._open_db_id(first[0])
            self.status.config(text=msg)
        self._run_bg(work, done, f"PDF {len(pages)}장 넣는 중… (원본 그대로)")

    # ------------------------------------------------------------------ 전차보고서 (외관조사망도 · 사진첩)
    PREV_TYPE = "전차도면"

    def _prev_ready(self):
        from cad_analysis.recog import pdf_plan as PD
        ok, why = PD.available()
        if not ok and self._offer_install("pypdfium2", "PDF 쪽 그림 만들기"):
            ok, why = PD.available()
        import importlib.util
        if importlib.util.find_spec("pdfminer") is None and not self._offer_install("pdfminer.six", "PDF 글자 읽기"):
            ok, why = False, "pdfminer.six 가 없습니다."
        if not ok:
            messagebox.showwarning("전차보고서", why, parent=self.root)
        return ok

    def _prev_ask_pdf(self, title):
        path = filedialog.askopenfilename(parent=self.root, title=title, initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("PDF", "*.pdf"), ("모든 파일", "*.*")])
        if path:
            self.cfg["last_dir"] = os.path.dirname(path)
            self._save_cfg()
        return path

    def _prev_ask_pdfs(self, title, parent=None):
        """PDF 여러 개 고르기 → [경로 …]"""
        paths = filedialog.askopenfilenames(parent=parent or self.root, title=title, initialdir=self.cfg.get("last_dir") or None,
                                            filetypes=[("PDF", "*.pdf"), ("모든 파일", "*.*")])
        paths = list(paths or ())
        if paths:
            self.cfg["last_dir"] = os.path.dirname(paths[0])
            self._save_cfg()
        return paths

    def bd_prev_dmg(self):
        """외관조사망도 PDF (여러 개 가능 — 손상위치도 · 손상현황표가 따로인 것) → 야장도면(손상위치도) ↔ 손상물량표 짝 → 분석"""
        if self.busy or not self._prev_ready():
            return
        title = "전차보고서 — 외관조사망도 PDF (Ctrl = 여러 개)"
        paths = self._prev_ask_pdfs(title)
        if not paths:
            return
        from cad_analysis.survey import prev_report as PR
        from cad_analysis.survey.pdf_open_ui import wait_for
        from cad_analysis.survey.prev_ui import PrevOpenDialog
        book = PR.Book()
        for p in paths:
            try:
                wait_for(self.root, lambda p=p: book.add(p), f"{os.path.basename(p)} 읽는 중…")
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("외관조사망도", f"{os.path.basename(p)}\n{e}", parent=self.root)
                return
        sc = self.cfg.get("prev_scale", self.cfg.get("pdf_scale", 100))
        self._prev_dlg = PrevOpenDialog(self.root, book, self._bd_prev_go, ask=lambda w: self._prev_ask_pdfs(title, w),
                                        scale=str(int(sc)) if float(sc).is_integer() else str(sc))

    def _prev_drop_old(self, info):
        """다시 분석 → 예전 전차도면(검측 기록이 없는 것) 지우기"""
        t = self.PREV_TYPE
        tags = info.get("bdoi_sheets", {})
        gone, kept = [], []
        for k, tg in list(tags.items()):
            if tg.get("type") != t:
                continue
            try:
                _n, res, _cs = db.load(int(k))
                has = bool(res.surveys)
            except Exception:       # noqa: BLE001
                has = False
            if has:
                kept.append(tg.get("story"))
                continue
            try:
                db.delete(int(k))
            except Exception:       # noqa: BLE001
                pass
            tags.pop(k, None)
            gone.append(tg.get("story"))
        lv = info.setdefault("bdoi_levels", {}).setdefault(t, [])
        lv[:] = [x for x in lv if x not in gone]
        return gone, kept

    def _bd_prev_go(self, o):
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.survey import prev_report as PR
        from cad_analysis.survey import mono as MN
        from cad_analysis.survey import sheets as SH
        import tempfile
        book, pairs, scale, rot = o["book"], o["pairs"], float(o["scale"]), o.get("rot") or {}
        self.cfg["prev_scale"] = scale
        self._save_cfg()
        info = self._pinfo()
        if (info.get("prev_report") or {}).get("items") and not messagebox.askyesno(
                "외관조사망도", "이미 분석한 전차보고서가 있습니다.\n새로 분석한 내용으로 바꿀까요?\n"
                "(예전 전차도면은 지우고 새로 넣음 · 어플에서 조사한 기록이 있는 도면은 남김)", parent=self.root):
            return

        def work():
            with tempfile.TemporaryDirectory(prefix="strcad_rot_", ignore_cleanup_errors=True) as tmp:
                turned = {}

                def at(p):                              # 여는 창에서 돌린 쪽은 돌린 PDF 로 읽음 (번호 · 표 · 그림 모두 그 방향)
                    path, k = book.locate(p)
                    if not rot.get(p):
                        return path, k
                    if p not in turned:
                        turned[p] = SH.rotated_page(path, k, os.path.join(tmp, f"{p}.pdf"), rot[p])
                    return turned[p], 0
                return read(at)

        def read(at):
            out, pages = [], {}                         # pages = 이미 그린 위치도 쪽 (계단실 1~2 처럼 여러 짝이 같이 쓰는 쪽은 한 번만)
            os.makedirs(SH.SHEET_DIR, exist_ok=True)
            bubs, marks = {}, {}

            def bubbles(p):
                if p not in bubs:
                    bubs[p] = PR.parse_bubbles(*at(p), marks.setdefault(p, []))
                return bubs[p]
            tabs = [[PR.parse_table(*at(p)) for p in tb] for _dw, tb in pairs]
            use = [list(dw) for dw, _tb in pairs]
            spare = [p for p in book.left(pairs) if not book.kinds[p][1]] if o.get("auto") else []
            lone = {i: {it["no"] for _t, its in tabs[i] for it in its} for i, dw in enumerate(use) if not dw}
            if spare and lone:                          # 이름이 안 읽히는 위치도 → 번호가 같은 현황표에
                for i, p in PR.pair_by_numbers(lone, {p: {b["no"] for b in bubbles(p)} for p in spare}).items():
                    use[i] = [p]
            for dw, (_dw, tb), tab in zip(use, pairs, tabs):
                items, st = [], ""
                for t, its in tab:
                    st = st or t
                    items += its
                dws = []
                for p in dw:
                    if p in pages:
                        dws.append(pages[p])
                        continue
                    path, k = at(p)                     # p = 이어진 쪽 번호, k = 그 PDF 안의 쪽
                    src, src_k = book.locate(p)
                    uid, fp, isz, mm_px = SH.add_pdf_page(path, k)
                    rect = (0.0, 0.0, isz[0] * mm_px * scale, isz[1] * mm_px * scale)
                    pages[p] = {"page": p, "src": src, "src_page": src_k, "rot": rot.get(p, 0), "uid": uid, "fp": fp, "rect": rect, "bub": bubbles(p), "gray": MN.gray_of(marks[p])}
                    dws.append(pages[p])
                if not st and dw:
                    try:
                        st = PR.drawing_title(PR.text_lines(*at(dw[0]))[0])
                    except Exception:       # noqa: BLE001
                        st = ""
                PR.place_items(items, [(d["page"], d["bub"]) for d in dws], scale)
                out.append({"story": PR.story_name(st), "dw": dw, "tb": tb, "dws": dws, "items": items})
            return out

        def done(out):
            from cad_analysis.common.model import AnalysisResult
            t = self.PREV_TYPE
            info = self._pinfo()
            gone, kept = self._prev_drop_old(info) if (info.get("prev_report") or {}).get("floors") else ([], [])
            self._pinfo_save(info)
            types = self.cfg.setdefault("bdoi_types", [])
            if t not in types and t not in ST.SHEET_TYPES:
                types.append(t)
                self._save_cfg()
            self.bd_type_cb.config(values=self._bd_types())
            floors, items = [], []
            have = set(self._bd_levels(t))
            aids, users = {}, {}                         # 쪽 → 넣은 전차도면 · 그 쪽을 쓰는 층 이름들
            for pr in out:
                for dd in pr["dws"]:
                    if pr["story"] not in users.setdefault(dd["page"], []):
                        users[dd["page"]].append(pr["story"])
            for k, pr in enumerate(out, 1):
                page_aid = {}
                for j, dd in enumerate(pr["dws"]):
                    if dd["page"] in aids:
                        page_aid[dd["page"]] = aids[dd["page"]]
                        continue
                    story = "·".join(users[dd["page"]]) if len(pr["dws"]) == 1 else pr["story"] if j == 0 else f"{pr['story']}-{j + 1}"
                    nm, n2 = story, 2
                    while nm in have:
                        nm, n2 = f"{story} ({n2})", n2 + 1
                    have.add(nm)
                    inf = self._pinfo()
                    lv = inf.setdefault("bdoi_levels", {}).setdefault(t, [])
                    if nm not in lv:
                        lv.append(nm)
                    self._pinfo_save(inf)
                    res = AnalysisResult(extents=tuple(dd["rect"]), source_file=dd["src"], kind="struct")
                    res.region, res.axes, res.layer_roles = tuple(dd["rect"]), [], {}
                    res.bg_image, res.bg_rect, res.sheet_uid = dd["fp"], tuple(dd["rect"]), dd["uid"]
                    res.pdf_page, res.pdf_scale, res.turn = dd["src_page"], scale, dd["rot"]
                    MN.save_gray(res, dd["gray"])
                    aid = self._bd_save_new(res, f"{nm} {t}", t, nm)
                    if aid is not None:
                        page_aid[dd["page"]] = aids[dd["page"]] = aid
                for i, it in enumerate(pr["items"], 1):
                    it["key"] = f"{k}-{i}"
                    it["story"] = pr["story"]
                    it["pts"] = [[x, y, lx, ly, page_aid.get(pg)] for x, y, lx, ly, pg in it.get("pts", []) if page_aid.get(pg)]
                    it.pop("dwg_page", None)
                floors.append({"story": pr["story"], "sheets": list(page_aid.values()), "dwg": pr["dw"], "table": pr["tb"]})
                items += pr["items"]
            info = self._pinfo()
            old = info.get("prev_report") or {}
            photos = old.get("photos", [])
            PR.link_photos(items, photos)
            live = {int(k) for k in info.get("bdoi_sheets", {})}
            ovs = [o for o in old.get("overlays", []) if o.get("src") in live]       # 지운 전차도면의 겹치기는 버림
            info["prev_report"] = {"src": book.paths[0], "srcs": book.paths, "photo_src": old.get("photo_src", ""), "scale": scale,
                                   "floors": floors, "items": items, "photos": photos, "overlays": ovs}
            self._pinfo_save(info)
            self._works_fill()
            npl = sum(1 for it in items if it.get("pts"))
            self.log(f"외관조사망도 분석: 층 {len(floors)} · 손상 {len(items)}개 (위치 {npl}개) · 전차도면 {len(aids)}장"
                     + (f" · 예전 전차도면 {len(gone)}장 지움" if gone else "") + (f" · 기록이 있어 남김 {len(kept)}장" if kept else ""))
            self.bd_prev_show()
        self._run_bg(work, done, f"외관조사망도 분석 중… ({len(pairs)}개 층)")

    def bd_prev_photo(self):
        """현장조사 사진첩 PDF → 사진(한 쪽 6장) + 'No.n / 위치 · 내용' → No.n = 손상물량표 사진번호에 연결"""
        if self.busy or not self._prev_ready():
            return
        path = self._prev_ask_pdf("전차보고서 — 현장조사 사진첩 PDF")
        if not path:
            return
        from cad_analysis.survey import prev_report as PR
        from cad_analysis.survey import sheets as SH
        out_dir = os.path.join(SH.SHEET_DIR, "prev")

        def work():
            kinds = PR.page_kinds(path)
            pages = [i for i, (k, _t) in enumerate(kinds) if k == "photo"] or list(range(len(kinds)))
            return PR.parse_photos(path, out_dir, pages)

        def done(photos):
            info = self._pinfo()
            d = info.setdefault("prev_report", {})
            for ph in d.get("photos", []):                 # 예전 사진 파일 지우기
                try:
                    if ph.get("file") and os.path.exists(ph["file"]) and ph["file"] not in {p["file"] for p in photos}:
                        os.remove(ph["file"])
                except OSError:
                    pass
            d["photos"], d["photo_src"] = photos, path
            n = PR.link_photos(d.setdefault("items", []), photos)
            self._pinfo_save(info)
            nn = sum(1 for p in photos if p.get("no") is not None)
            miss = sum(1 for it in d["items"] if it.get("photos") and not it.get("ph"))
            self.log(f"현장조사 사진첩: 사진 {len(photos)}장 (번호 No. {nn}장 · 외관사진 {len(photos) - nn}장) · 손상 {n}개에 연결"
                     + (f" · 사진번호는 있는데 맞는 사진이 없는 손상 {miss}개" if miss else ""))
            w = self.bd_prev_show()
            if w is not None:
                try:
                    w.nb.select(1)
                except Exception:       # noqa: BLE001
                    pass
        self._run_bg(work, done, "현장조사 사진첩 읽는 중… (사진·설명)")

    def bd_prev_show(self):
        from cad_analysis.survey.prev_ui import PrevResultWindow
        d = self._pinfo().get("prev_report") or {}
        if not d.get("items") and not d.get("photos"):
            messagebox.showinfo("전차보고서", "아직 분석한 전차보고서가 없습니다.\n'외관조사 망도' · '현장조사 사진첩' 을 먼저 여세요.",
                                parent=self.root)
            return None
        w = getattr(self, "_prev_win", None)
        try:
            if w is not None and w.winfo_exists():
                w.fill()
                w.lift()
                return w
        except tk.TclError:
            pass
        self._prev_win = PrevResultWindow(self)
        return self._prev_win

    # ------------------------------------------------------------------ 축척 맞추기 → 전차보고서 위치도 같이 (저장할 때 반영)
    def _after_rescale(self, f, ox, oy):
        self._pv_rescale = list(getattr(self, "_pv_rescale", [])) + [(self.db_id, f, ox, oy)]

    def _pv_apply_rescale(self, old_id, new_id):
        pend = [p for p in getattr(self, "_pv_rescale", []) if p[0] == old_id and old_id is not None]
        self._pv_rescale = []
        if not pend or new_id != old_id:
            return
        info = self._pinfo()
        pr = info.get("prev_report") or {}
        if not pr:
            return
        n = self._pv_xform(pr, old_id, pend)
        self._pinfo_save(info)
        if n:
            self.log(f"축척 맞추기: 전차보고서 손상 위치 {n}곳도 같이 옮겼습니다")

    @staticmethod
    def _pv_xform(pr, aid, pend):
        """전차보고서 위치를 축척 맞추기와 똑같이 옮김 → survey/prev_report.py xform"""
        from cad_analysis.survey import prev_report as PR
        return PR.xform(pr, aid, pend)

    # ------------------------------------------------------------------ 전차도면 → 구조/건축평면도 겹치기
    def _prev_ovs(self, aid=None):
        pr = self._pinfo().get("prev_report") or {}
        pend = [p for p in getattr(self, "_pv_rescale", []) if p[0] == self.db_id and self.db_id is not None]
        if pend and pr.get("overlays"):                  # 축척 맞추기 후 저장 전에도 겹친 그림이 도면과 같이 움직이게 (화면용 사본)
            import copy
            pr = copy.deepcopy(pr)
            self._pv_xform(pr, self.db_id, pend)
        ovs = pr.get("overlays") or []
        return [o for o in ovs if aid is None or o.get("dst") == aid]

    # ------------------------------------------------------------------ 전차도면의 색 표시(손상 번호 · 균열 …) 숨기기 → survey/mono.py
    def _is_prev_sheet(self):
        return bool(self.res and self.db_id is not None and getattr(self.res, "bg_image", "") and
                    (self._pinfo().get("bdoi_sheets", {}).get(str(self.db_id)) or {}).get("type") == self.PREV_TYPE)

    def bd_hide_color(self):
        if self.hide_color.get() and not self._is_prev_sheet():
            self.log("색 표시 숨기기: 전차도면을 열면 손상 번호 · 균열 같은 색 표시를 빼고 흑백 도면만 보입니다")
        self.redraw()

    def _mono_res(self):
        """'색 표시 숨기기' 가 켜진 전차도면 → 흑백 그림을 쓰는 사본 · 아니면(아직 안 만들었으면) None"""
        from cad_analysis.survey import mono as MN
        if not getattr(self, "hide_color", None) or not self.hide_color.get() or not self._is_prev_sheet():
            return None
        if not MN.ready(self.res):
            return None
        import copy
        r = copy.copy(self.res)
        r.bg_image, r.mono_of = MN.mono_path(self.res), self.res
        return r

    def _bg_res(self):
        r = self._mono_res()
        if r is None and getattr(self, "hide_color", None) and self.hide_color.get() and self._is_prev_sheet():
            if not self.busy and os.path.exists(self.res.bg_image) and not getattr(self, "_mono_wait", False):
                self._mono_wait = True                   # 처음 한 번만 만들고 (몇 초), 그동안은 원래 그림
                self.root.after_idle(self._mono_make)
        return r or self.res

    def _mono_make(self):
        from cad_analysis.survey import mono as MN
        self._mono_wait = False
        if self.busy or not self.hide_color.get() or not self._is_prev_sheet() or MN.ready(self.res):
            return
        res = self.res

        def work():
            try:
                return MN.make(res)
            except Exception as e:      # noqa: BLE001
                return e

        def done(r):
            if isinstance(r, Exception):
                self.hide_color.set(False)               # 다시 그릴 때마다 되풀이하지 않게 끔
                messagebox.showerror("색 표시 숨기기", f"이 도면에서 색 표시를 뺄 수 없습니다.\n{r}", parent=self.root)
            else:
                self.status.config(text="색 표시를 숨겼습니다 — 리본의 '색 표시 숨기기' 를 끄면 다시 보입니다")
            self.redraw()
        self._run_bg(work, done, "색 표시를 빼는 중…")

    def _draw_result(self):
        super()._draw_result()
        if not getattr(self, "show_prev_ov", None) or not self.show_prev_ov.get() or self.db_id is None:
            return
        try:
            ovs = self._prev_ovs(self.db_id)
        except Exception:       # noqa: BLE001
            return
        if not ovs:
            return
        import types as _ty
        from cad_analysis.survey import sheets as SH
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        cache = self.__dict__.setdefault("_pv_ovimg", {})
        for o in ovs:
            if not os.path.exists(o.get("file", "")):
                continue
            bi = cache.get(o["file"])
            if bi is None:
                bi = cache[o["file"]] = SH.BgImage(mode="RGBA", tag="pvov")
            bi.draw(cv, _ty.SimpleNamespace(bg_image=o["file"], bg_rect=tuple(o["rect"])), self.w2s, (x0, y0, x1, y1),
                    cv.winfo_width(), cv.winfo_height())

    # ------------------------------------------------------------------ 검측·스케치 DXF 의 바탕 고르기 → survey/dxf_base_ui.py
    def _dxf_links(self):
        """이 도면과 '평면도에 겹치기' 로 맞춰 둔 것 → [(겹친 자료, 짝 도면 aid, 짝 도면 좌표 → 이 도면 좌표)]"""
        from cad_analysis.survey import prev_overlay as PO
        prev, out = self._is_prev_sheet(), []
        live = {r[0] for r in db.list_analyses()}
        for o in self._prev_ovs() if self.db_id is not None else []:
            s, d = o.get("ref_src") or [], o.get("ref_dst") or []      # 기준점은 돌리기 · 축척 맞추기 때 늘 같이 옮겨짐
            if o.get("src" if prev else "dst") != self.db_id or o.get("dst" if prev else "src") not in live or len(s) < 2 or len(d) < 2:
                continue
            out.append((o, o["dst"], PO.similarity(d[0], d[1], s[0], s[1])) if prev else
                       (o, o["src"], PO.similarity(s[0], s[1], d[0], d[1])))
        return out

    def _dxf_why(self):
        links = self._dxf_links()
        marks = any(os.path.exists(o.get("file", "")) for o, _a, _T in links)
        if self._is_prev_sheet():
            return ({} if links else {"orig": "이 전차도면과 맞춰 둔 평면도가 없습니다. 리본의 [평면도에 겹치기]로 "
                                              "기준점 2개를 맞추면 고를 수 있습니다."}), \
                "mono" if self.hide_color.get() else "prev", marks
        no = "이 도면에 맞춰 둔 전차도면이 없습니다. 리본의 [평면도에 겹치기]로 기준점 2개를 맞추면 고를 수 있습니다."
        return ({} if links else {"prev": no, "mono": no}), "orig", marks

    def _dxf_parts(self, kind, over):
        import copy
        from cad_analysis.survey import mono as MN
        if kind == "none":
            return [], [], []
        prev, links = self._is_prev_sheet(), self._dxf_links()
        if (kind == "orig") != prev:                     # 지금 연 도면이 바탕
            rs = [(self.res, None)]
        else:                                            # 맞춰 둔 짝 도면이 바탕 → 이 도면 좌표로
            rs = [(db.load(a)[1], T) for _o, a, T in (links[:1] if prev else links)]
        extra = []
        if kind == "orig":
            if over:
                use = links[:1] if prev else links
                extra = [(o["file"], o["rect"], "BASE-전차도면", f"전차표시{k + 1}", T if prev else None)
                         for k, (o, _a, T) in enumerate(use) if os.path.exists(o.get("file", ""))]
            return [(r, T, "바탕") for r, T in rs], extra, []
        todo = []
        if kind == "mono":
            todo = [r for r, _T in rs if not MN.ready(r)]
            new = []
            for r, T in rs:
                c = copy.copy(r)
                c.bg_image = MN.mono_path(r)
                new.append((c, T))
            rs = new
        tag = "전차도면_흑백" if kind == "mono" else "전차도면"
        return [(r, T, tag + (str(k + 1) if len(rs) > 1 else "")) for k, (r, T) in enumerate(rs)], extra, todo

    def _prev_targets(self):
        """겹칠 수 있는 평면도 (구조평면도 · 건축평면도 · 그 밖의 평면도) → [(이름, aid)]"""
        info = self._pinfo()
        out = []
        for k, tg in info.get("bdoi_sheets", {}).items():
            t = tg.get("type", "")
            if t == self.PREV_TYPE or "일람표" in t:
                continue
            out.append((f"{t} › {tg.get('story', '')}", int(k), tg.get("story", "")))
        for r in info.get("stories", []):
            if r.get("drawing") and not any(a == r["drawing"] for _n, a, _s in out):
                out.append((f"구조평면도 › {r.get('name')}", int(r["drawing"]), r.get("name", "")))
        out.sort(key=lambda x: (not x[0].startswith("구조평면도"), not x[0].startswith("건축평면도"), x[0]))
        return out

    @staticmethod
    def _norm_story(s):
        from cad_analysis.survey import prev_report as PR
        return PR.story_key(s)

    def bd_prev_overlay(self):
        """전차도면을 구조평면도/건축평면도에 겹치기: ① 전차도면에서 기준점 2개 → ② 평면도에서 같은 점 2개 → 색 있는 부분만 그림으로"""
        if self.busy:
            return
        info = self._pinfo()
        pr = info.get("prev_report") or {}
        srcs = [(f"{tg.get('story')}", int(k)) for k, tg in info.get("bdoi_sheets", {}).items() if tg.get("type") == self.PREV_TYPE]
        if not srcs:
            messagebox.showinfo("겹치기", "전차도면이 없습니다 — '외관조사 망도' 로 먼저 분석하세요.", parent=self.root)
            return
        tg_list = self._prev_targets()
        if not tg_list:
            messagebox.showinfo("겹치기", "겹칠 구조평면도 · 건축평면도가 없습니다.", parent=self.root)
            return
        from tkinter import ttk as _t
        w = tk.Toplevel(self.root)
        w.title("전차도면 → 평면도에 겹치기")
        w.transient(self.root)
        w.resizable(False, False)
        f = _t.Frame(w, padding=14)
        f.pack()
        cur_src = self.db_id if any(a == self.db_id for _n, a in srcs) else srcs[0][1]
        sv = tk.StringVar(value=next(n for n, a in srcs if a == cur_src))
        _t.Label(f, text="전차도면 :").grid(row=0, column=0, sticky="w", pady=3)
        cb1 = _t.Combobox(f, textvariable=sv, values=[n for n, _a in srcs], state="readonly", width=26)
        cb1.grid(row=0, column=1, padx=4)
        dv = tk.StringVar()
        _t.Label(f, text="겹칠 평면도 :").grid(row=1, column=0, sticky="w", pady=3)
        cb2 = _t.Combobox(f, textvariable=dv, values=[n for n, _a, _s in tg_list], state="readonly", width=26)
        cb2.grid(row=1, column=1, padx=4)

        def guess(_e=None):
            st = self._norm_story(sv.get().split(" (")[0].split("-")[0])
            hit = next((n for n, _a, s2 in tg_list if self._norm_story(s2) == st), None)
            dv.set(hit or tg_list[0][0])
        cb1.bind("<<ComboboxSelected>>", guess)
        guess()
        done_n = {o.get("src") for o in pr.get("overlays", [])}
        _t.Label(f, text="① 전차도면에서 기준점 2개 (축 교차점 등) → ② 평면도에서 같은 점 2개 를 클릭합니다.\n"
                         "   전차도면의 회색 도면선은 지우고 색 있는 부분(번호 · 손상 표시)만 평면도 위에 그림으로 올립니다."
                 + ("\n   (이미 겹친 전차도면은 다시 하면 바뀝니다)" if done_n else ""),
                 foreground=TH.MUTED, font=TH.FONT_S, justify="left").grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def go():
            src = next(a for n, a in srcs if n == sv.get())
            dst = next(a for n, a, _s in tg_list if n == dv.get())
            w.destroy()
            self._prev_ov_step1(src, dst)
        b = _t.Frame(f)
        b.grid(row=3, column=0, columnspan=2, sticky="e", pady=(12, 0))
        _t.Button(b, text="기준점 찍기 시작", style="Accent.TButton", command=go).pack(side="right")
        _t.Button(b, text="취소", command=w.destroy).pack(side="right", padx=6)
        w.geometry(f"+{self.root.winfo_rootx() + 240}+{self.root.winfo_rooty() + 150}")
        w.grab_set()
        self._prev_ov_dlg = w
        return w

    def _prev_ov_step1(self, src, dst):
        from cad_analysis.ui.axes_ui import RefPicker
        if self.db_id != src:
            if not self._confirm_discard():
                return
            self._open_db_id(src)
        RefPicker(self, ["기준점 1", "기준점 2"], lambda pts: self._prev_ov_step2(src, dst, pts),
                  title="전차도면 겹치기 — ① 전차도면에서 기준점 2개 (예: 축 교차점)")

    def _prev_ov_step2(self, src, dst, sp):
        from cad_analysis.ui.axes_ui import RefPicker
        if len(sp) < 2:
            messagebox.showinfo("겹치기", "기준점 2개가 필요합니다.", parent=self.root)
            return
        if not self._confirm_discard():
            return
        self._open_db_id(dst)
        RefPicker(self, ["기준점 1", "기준점 2"], lambda pts: self._prev_ov_make(src, dst, sp, pts),
                  title="전차도면 겹치기 — ② 평면도에서 같은 점 2개 (같은 순서로)")

    def _prev_ov_make(self, src, dst, sp, dp):
        from cad_analysis.survey import prev_overlay as PO
        from cad_analysis.survey import sheets as SH
        if len(dp) < 2:
            messagebox.showinfo("겹치기", "기준점 2개가 필요합니다.", parent=self.root)
            return
        try:
            T = PO.similarity(sp[0], sp[1], dp[0], dp[1])
            _n, sres, _cs = db.load(src)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("겹치기", str(e), parent=self.root)
            return
        clip = tuple(self.res.extents) if self.res is not None and getattr(self.res, "extents", None) else None

        def work():
            img, R = PO.build(sres.bg_image, tuple(sres.bg_rect), T, clip=clip)
            os.makedirs(SH.SHEET_DIR, exist_ok=True)
            uid = "ov_" + SH.new_uid()
            fp = os.path.join(SH.SHEET_DIR, uid + ".png")
            img.save(fp)
            return uid, fp, R

        def done(r):
            uid, fp, R = r
            info = self._pinfo()
            pr = info.setdefault("prev_report", {})
            ovs = pr.setdefault("overlays", [])
            for o in [o for o in ovs if o.get("src") == src and o.get("dst") == dst]:
                ovs.remove(o)
                try:
                    os.remove(o.get("file", ""))
                except OSError:
                    pass
            a, b = T
            ovs.append({"uid": uid, "src": src, "dst": dst, "file": fp, "rect": [round(v, 1) for v in R],
                        "T": [a.real, a.imag, b.real, b.imag], "ref_src": [list(p) for p in sp], "ref_dst": [list(p) for p in dp]})
            n = 0
            for it in pr.get("items", []):                  # 손상 위치도 평면도 좌표로 (어플 '현재위치' 가 평면도에서도)
                pts = [q for q in it.get("pts", []) if q[4] != dst]
                add = []
                for q in pts:
                    if q[4] == src:
                        x, y = PO.apply(T, q[0], q[1])
                        lx, ly = PO.apply(T, q[2], q[3])
                        add.append([round(x, 1), round(y, 1), round(lx, 1), round(ly, 1), dst])
                it["pts"] = pts + add
                n += 1 if add else 0
            self._pinfo_save(info)
            self.show_prev_ov.set(True)
            self.redraw()
            sc = abs(a)
            rot = __import__("math").degrees(__import__("cmath").phase(a))
            self.log(f"전차도면 겹치기: 크기 ×{sc:.3f} · 회전 {rot:.1f}° · 손상 {n}개 위치를 이 평면도에도 — "
                     "리본 '전차도면 겹쳐 보기' 로 켜고 끔, 어긋나면 다시 '평면도에 겹치기'")
            messagebox.showinfo("전차도면 겹치기", f"겹쳤습니다 (크기 ×{sc:.3f} · 회전 {rot:.1f}°).\n"
                                "어긋나 보이면 '🧩 평면도에 겹치기' 로 기준점을 다시 찍으세요.\n어플로 내보내면 '전차' 버튼으로 켜고 끕니다.",
                                parent=self.root)
        self._run_bg(work, done, "전차도면 겹치는 중… (색 있는 부분만)")

    def bd_rename_story(self, t, old):
        """Works › 도면보기 층/종류 이름 바꾸기 — 빈 층(도면 없음)을 고르면 그 층으로 옮김, 새 이름이면 이름만 바꿈 (도면 이름도)"""
        from tkinter import ttk as _t
        info = self._pinfo()
        lv = self._bd_levels(t, info)
        aid = self._bd_sheet_of(t, old, info)
        empty = [x for x in lv if x != old and self._bd_sheet_of(t, x, info) is None]
        w = tk.Toplevel(self.root)
        w.title("층/종류 이름 바꾸기")
        w.transient(self.root)
        w.resizable(False, False)
        f = _t.Frame(w, padding=14)
        f.pack()
        _t.Label(f, text=f"{t} › {old}", font=TH.FONT_B).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        _t.Label(f, text="새 이름 :").grid(row=1, column=0, sticky="w")
        v = tk.StringVar(value="" if old.startswith("[미정]") else old)
        cb = _t.Combobox(f, textvariable=v, values=empty, width=22)
        cb.grid(row=1, column=1, padx=4, pady=3)
        _t.Label(f, text="목록 = 도면이 없는 층/종류 (고르면 그 층으로 옮김) · 새 이름을 적어도 됩니다",
                 foreground=TH.MUTED, font=TH.FONT_S).grid(row=2, column=0, columnspan=2, sticky="w")

        def ok(_e=None):
            new = v.get().strip()
            if not new or new == old:
                w.destroy()
                return
            info = self._pinfo()
            other = self._bd_sheet_of(t, new, info)
            if other is not None and other != aid:
                messagebox.showinfo("이름 바꾸기", f"'{new}' 에는 이미 도면이 있습니다.", parent=w)
                return
            own = info.setdefault("bdoi_levels", {}).setdefault(t, [])
            od = (info.get("bdoi_order") or {}).get(t) or []
            if old in od:
                if new in od:
                    od.remove(old)
                else:
                    od[od.index(old)] = new
            sts = info.get("stories", []) if t == "구조평면도" else []
            old_st = next((r for r in sts if r.get("name") == old), None)
            new_st = next((r for r in sts if r.get("name") == new), None)
            exists = new in self._bd_levels(t, info)
            if old in own:
                if exists:
                    own.remove(old)
                else:
                    own[own.index(old)] = new
            elif old_st is not None:
                if exists:
                    old_st["drawing"], old_st["drawing_name"] = None, ""
                else:
                    old_st["name"] = new                   # Story 층 이름 바꾸기
                    new_st = old_st
            for tg in info.get("bdoi_sheets", {}).values():
                if tg.get("type") == t and tg.get("story") == old:
                    tg["story"] = new
            name = new if t and t in new else f"{new} {t}".strip()
            if aid is not None:
                if new_st is not None:
                    new_st["drawing"], new_st["drawing_name"] = aid, name
                try:
                    db.rename(aid, name)
                except Exception:       # noqa: BLE001
                    pass
            self._pinfo_save(info)
            if self.bd_type.get() == t and self.bd_story.get() == old:
                self._bd_fill_stories()
                self.bd_story.set(new)
            else:
                self._bd_fill_stories()
            if aid is not None and aid == self.db_id:
                self.db_name = name
            w.destroy()
            self._works_fill()
            self.log(f"층/종류 이름: {t} › {old} → {new}")
        b = _t.Frame(f)
        b.grid(row=3, column=0, columnspan=2, sticky="e", pady=(10, 0))
        _t.Button(b, text="확인", style="Accent.TButton", command=ok).pack(side="right")
        _t.Button(b, text="취소", command=w.destroy).pack(side="right", padx=6)
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda e: w.destroy())
        w.geometry(f"+{self.root.winfo_rootx() + 260}+{self.root.winfo_rooty() + 160}")
        cb.focus_set()
        w.grab_set()
        return w

    def bd_goto(self):
        """도면 종류 · 층을 고르면 그 도면을 엶 (없으면 안내 — 만들어 저장하면 이 종류·층으로 들어감)"""
        t, st = self.bd_type.get(), self.bd_story.get()
        hit = self._bd_sheet_of(t, st)
        if t == "일람표" and hit is None:
            self.show_schedule_list()
            return
        if hit is None:
            self.bd_blank()
            return
        if hit != self.db_id and self._confirm_discard():
            self._open_db_id(hit)

    def _bd_sheet_of(self, t, st, info=None):
        """도면 종류·층 → 저장된 도면 id (BDOI 표시 → 없으면 구조평면도는 Story 층에 연결된 도면)"""
        info = info if info is not None else self._pinfo()
        tags = info.get("bdoi_sheets", {})
        hit = next((int(k) for k, v in tags.items() if v.get("type") == t and v.get("story") == st), None)
        if hit is None and t == "구조평면도":
            hit = next((r.get("drawing") for r in info.get("stories", []) if r.get("name") == st and r.get("drawing")), None)
        return hit

    def bd_blank(self):
        """그 종류·층에 도면이 없음 → 빈 화면 (새 조사 도면·불러오기로 만들면 이 종류·층으로 들어감)"""
        if not self._confirm_discard():
            return
        self._ensure_2d()
        self.res, self.dd, self.sub = None, None, None
        self.db_id, self.db_name = None, ""
        self.mode = None
        self.sel, self.sel_sv = None, None
        self._set_dirty(False)
        self._works_fill()
        self.redraw()
        self.status.config(text=f"{self.bd_story.get() or '-'} · {self.bd_type.get()}: 도면이 없습니다 — 새 조사 도면 ▾ 또는 불러오기 ▾")

    def _draw_welcome(self):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.cv.configure(bg=TH.SURFACE)
        self.cv.create_text(W / 2, H / 2 - 70, text=f"{self.bd_story.get() or '-'}  ·  {self.bd_type.get()}",
                            font=(TH.FAM, 18, "bold"), fill=TH.NAVY)
        self.cv.create_text(W / 2, H / 2 - 34, font=TH.FONT_M, fill=TH.MUTED, text="아직 도면이 없습니다. 무엇으로 시작할까요?")
        bs = (("PDF 열기", self.bd_open_pdf), ("도면 등록 (여러 파일)", lambda: self.bd_sheet_reg()), ("어플 자료 불러오기", self.mobile_import))
        bw, gap = 176, 12
        x = W / 2 - (len(bs) * bw + (len(bs) - 1) * gap) / 2
        for k, (t, c) in enumerate(bs):
            tg = f"start{k}"
            self.cv.create_rectangle(x, H / 2 - 6, x + bw, H / 2 + 40, fill=TH.ACCENT if k == 0 else TH.PANEL, outline=TH.ACCENT, tags=(tg,))
            self.cv.create_text(x + bw / 2, H / 2 + 17, text=t, font=TH.FONT_B, fill="white" if k == 0 else TH.ACCENT, tags=(tg,))
            self.cv.tag_bind(tg, "<ButtonRelease-1>", lambda e, c=c: self.root.after(10, c))
            self.cv.tag_bind(tg, "<Enter>", lambda e: self.cv.config(cursor="hand2"))
            self.cv.tag_bind(tg, "<Leave>", lambda e: self.cv.config(cursor=""))
            x += bw + gap

    def _open_db_id(self, aid):
        self._pv_rescale = []                              # 저장 안 한 축척 맞추기는 버림
        if not super()._open_db_id(aid):
            return False
        tag = self._bd_tags().get(str(aid))
        if tag:
            if tag.get("type"):
                self.bd_type.set(tag["type"])
            if tag.get("story"):
                self.bd_story.set(tag["story"])
        self._works_fill()
        return True

    def save_db(self, as_new=False, name=None):
        """BDOI: 늘 이 프로젝트에, 위 '도면 종류 · 층' 으로 저장 (name 을 주면 묻지 않음)"""
        if not self.res:
            messagebox.showinfo("저장", "저장할 도면이 없습니다.", parent=self.root)
            return False
        self.project = self.bd_project
        aid = None if as_new else self.db_id
        given, name = name, (name or self.db_name)
        if aid is None and not given:
            name = simpledialog.askstring("저장", f"도면 이름  ({self.bd_story.get() or '-'} · {self.bd_type.get()})",
                                          initialvalue=f"{self.bd_story.get()} {self.bd_type.get()}".strip(), parent=self.root)
            if not name:
                return False
        cs = None if self.cs.is_identity() else self.cs
        try:
            self.db_id = db.save(self.res, cs, name, aid, project=self.bd_project)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("저장", str(e), parent=self.root)
            return False
        self.db_name = name
        self._bd_tag(self.db_id, name, self.bd_type.get(), self.bd_story.get())
        self._pv_apply_rescale(aid, self.db_id)            # 축척 맞추기 → 전차 인식 위치도 같이
        self._set_dirty(False)
        self.log(f"저장: {self.bd_task['name']} / {self.bd_proj['name']} — '{name}' ({self.bd_story.get() or '-'} · {self.bd_type.get()})")
        self._works_fill()
        return True

    def _import_opts(self):
        """어플 자료 불러오기: 다른 PC 에서 만든 파일이어도 지금 연 프로젝트로, 이 PC 에 없던 도면은 만들어서 Works 에 분류"""
        return {"project": self.bd_project, "on_new_sheet": self._bd_pkg_sheet}

    def _bd_pkg_sheet(self, aid, name, cat, lv, existing=False):
        """가져온 파일의 도면 → 도면 종류 · 층/종류 표시 (어플 도면 LIST 분류 그대로).
        existing=True: 이미 있는 도면 — 어플에서 분류를 바꾼 경우만 PC Works 를 따라 바꿈"""
        cat = ST.norm(cat)                       # 어플에서 분류를 안 정했으면 어플처럼 '미정'
        if existing:
            cur = self._bd_tags().get(str(aid)) or {}
            if cur.get("type") == cat and (not lv or cur.get("story") == lv or str(cur.get("story")).startswith(f"{lv} (")):
                return
            self.log(f"도면 '{name}': 어플 도면 LIST 분류 → {cat} · {lv or cur.get('story') or name}")
            lv = lv or cur.get("story") or ""
        info = self._pinfo()
        lv = self._bd_free_level(cat, lv or name, aid, info)
        if lv not in self._bd_levels(cat, info):
            info.setdefault("bdoi_levels", {}).setdefault(cat, []).append(lv)
            self._pinfo_save(info)
        if cat not in self._bd_types() and cat != ST.UNSET:
            self.cfg.setdefault("bdoi_types", []).append(cat)
            self.bd_type_cb.config(values=self._bd_types())
            self._save_cfg()
        self._bd_tag(aid, name, cat, lv)

    def _bd_tag(self, aid, name, typ, story):
        """저장한 도면에 도면 종류·층 표시 (구조평면도면 Story 층 도면으로도)"""
        info = self._pinfo()
        info.setdefault("bdoi_sheets", {})[str(aid)] = {"type": typ, "story": story}
        if typ == "구조평면도" and story:          # 층별 검토·3D 용 층 도면
            for r in info.get("stories", []):
                if r.get("name") == story:
                    r["drawing"], r["drawing_name"] = aid, name
        self._pinfo_save(info)
        self.bd_store.touch(self.bd_proj["id"])

    def _bd_save_new(self, res, name, typ, story):
        """지금 화면과 상관없이 새 도면으로 저장 (여러 영역 넣기)"""
        try:
            aid = db.save(res, None, name, None, project=self.bd_project)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("저장", str(e), parent=self.root)
            return None
        self._bd_tag(aid, name, typ, story)
        self._works_fill()
        return aid

    def _bd_placed_list(self, dd=None):
        """이 DXF 에서 넣은 영역들 [(rect, 이름, id)] — 다른 DXF 를 열면 새로"""
        dd = dd if dd is not None else self.dd
        key = getattr(dd, "path", None)
        cur = getattr(self, "_bd_placed", None)
        if not cur or cur[0] != key:
            cur = self._bd_placed = (key, [])
        return cur[1]

    def _draw_preview(self):
        super()._draw_preview()
        if not hasattr(self, "bd_type") or self.dd is None:
            return
        cv = self.cv
        pl = self._bd_placed_list()
        for rect, name, _aid in pl:                  # 넣은 영역 = 초록
            a, b = self.w2s(rect[0], rect[3]), self.w2s(rect[2], rect[1])
            cv.create_rectangle(*a, *b, outline="", fill="#16a34a", stipple="gray12")
            cv.create_rectangle(*a, *b, outline="#16a34a", width=3)
            cv.create_text(a[0] + 8, a[1] + 30, anchor="nw", text=f"✓ {name}", fill="#15803d", font=(TH.FAM, 12, "bold"))
        W = cv.winfo_width()
        cv.create_rectangle(0, 0, W, 28, fill=TH.OK_BG if pl else TH.NOTE_BG, outline="")
        cv.create_text(10, 14, anchor="w", fill="#111", font=(TH.FAM, 10, "bold"),
                       text=(f"넣은 영역 {len(pl)}개 (초록) — 다음 영역을 클릭·드래그 → 도면 종류·층 → '넣고 계속 지정' · 다 넣었으면 Works › 도면보기 에서 열기"
                             if pl else "영역(파란 박스)을 클릭하거나 드래그 → 도면 종류·층 선택 → 넣기 · 한 DXF 의 평면도·일람표 등을 여러 영역으로 차례로 넣을 수 있습니다"))

    def _set_dirty(self, v=True):
        super()._set_dirty(v)
        self._bd_quick_paint()
        name = self.db_name or (f"{self.bd_story.get()} {self.bd_type.get()}".strip() if hasattr(self, "bd_type") else "")
        self.root.title(f"{self.WIN_TITLE} — {self.bd_task['name']} / {self.bd_proj['name']}"
                        + (f" — {name}{' *' if v else ''}" if name else ""))
        if v and len(getattr(self, "trees", ())) > 1:          # 검측·스케치를 넣고 지울 때마다 목록의 개수도
            self._bd_left_soon()

    def new_field_sheet(self, path="", mode="blank", confirmed=False):
        """빈 도면 · 사진 배경 — 프로젝트와 이름은 리본의 도면 종류·층으로 정해짐"""
        name = self._bd_sheet_name(self.bd_type.get(), self.bd_story.get())
        self.NEW_SHEET = {"recognize": False, "fixed": name or "새 도면"}
        super().new_field_sheet(path, mode, confirmed)

    @staticmethod
    def _bd_sheet_name(typ, story):
        """저장 이름 — '보 일람표' + '일람표' 처럼 겹치지 않게"""
        return story if typ and typ in story else f"{story} {typ}".strip()

    def _ns_opened(self, o):
        """새 도면을 고른 종류·층에 표시 (안 하면 Works › 도면보기 에 안 보임)"""
        if self.db_id is not None:
            self._bd_tag(self.db_id, self.db_name, self.bd_type.get(), self.bd_story.get())
        self._goto_tab("survey")
        self._works_fill()

    def _ns_finish(self, res, o, what):
        super()._ns_finish(res, dict(o, project=self.bd_project), what)

    def bd_import_cad(self):
        """CAD Analysis 에서 분석·저장한 도면을 이 프로젝트로 가져옴 (저장하면 복사본이 이 프로젝트에)"""
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.ui.dialogs import DbDialog

        def go(aid):
            if not self._open_db_id(aid):
                return
            mt = db.meta(aid)
            if mt and (mt[1] or "") != self.bd_project:
                self.db_id = None
                self.project = self.bd_project
                self._set_dirty(True)
                self.log(f"CAD Analysis 자료 가져옴: [{mt[1] or '-'}] {self.db_name} — 저장(Ctrl+S)하면 이 프로젝트 도면으로 들어갑니다")
        DbDialog(self.root, go)

    def bd_import_members(self):
        """CAD Analysis 에서 분석한 부재·절점·슬래브(축이 없으면 축도)를 지금 도면에 넣음 — 검측·스케치·바탕 그림은 그대로.
        같은 원본 도면(DXF·PDF)에서 나온 것이라 좌표가 같음 → 다른 원본이면 자리가 안 맞을 수 있어 물어봄"""
        if self.busy:
            return
        if self.mode != "result" or self.res is None:
            messagebox.showinfo("CAD Analysis 부재 넣기", "부재를 넣을 도면을 먼저 여세요.", parent=self.root)
            return
        from cad_analysis.ui.dialogs import DbDialog

        def base(p):
            return os.path.basename((p or "").replace("\\", "/")).lower()

        def go(aid):
            try:
                name, src, _cs = db.load(aid)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("CAD Analysis 부재 넣기", str(e), parent=self.root)
                return
            res = self.res
            if not src.members:
                messagebox.showinfo("CAD Analysis 부재 넣기", f"'{name}' 에는 분석한 부재가 없습니다.\n"
                                    "CAD Analysis 에서 분석하고 저장한 도면을 고르세요.", parent=self.root)
                return
            a, b = src.extents, res.extents
            apart = a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]
            if (apart or base(src.source_file) != base(res.source_file)) and not messagebox.askyesno(
                    "CAD Analysis 부재 넣기", f"'{name}' 은(는) 지금 도면과 원본 파일이나 자리가 다릅니다.\n"
                    "부재가 엉뚱한 자리에 놓일 수 있습니다. 그래도 넣을까요? (Ctrl+Z 로 되돌리기)", parent=self.root):
                return
            if res.members and not messagebox.askyesno("CAD Analysis 부재 넣기", f"지금 도면의 부재 {len(res.members)}개를 바꿀까요?\n"
                                                       "(검측·스케치·바탕 그림은 그대로)", parent=self.root):
                return
            self._push_undo()
            old = res.by_id()
            res.members, res.nodes, res.slabs = src.members, src.nodes, list(getattr(src, "slabs", None) or [])
            if not getattr(res, "axes", None):
                res.axes = list(getattr(src, "axes", None) or [])
            new = res.by_id()
            for rec in res.surveys:                 # 부재 번호가 새로 매겨짐 → 같은 자리 같은 부재가 아니면 좌표로만 남김
                m0, m1 = old.get(rec.get("member")), new.get(rec.get("member"))
                if m0 is None or (m1 is not None and m0.kind == m1.kind and math.dist(_mid(m0), _mid(m1)) < 50):
                    continue
                x, y = SV.anchor(rec, old)
                rec.update(member=None, t0=None, t1=None, x=round(x, 1), y=round(y, 1))
            self.sel = None
            self._grid_intersections()
            self._after_edit()
            self.log(f"CAD Analysis 부재 {len(res.members)}개를 '{name}' 에서 넣었습니다 — 확인하고 저장(Ctrl+S)하세요")
        DbDialog(self.root, go)

    def _on_close(self):
        if not self._confirm_discard():
            return
        self.root.destroy()
        if self.bd_on_close:
            self.bd_on_close()

    # ------------------------------------------------------------------ 영역 → 도면으로 넣기
    def select_region(self, rect, label="", quiet=False, ask=False):
        """BDOI: 영역을 고르면(클릭·드래그) → 도면 종류·층 고르기 → 조사 도면으로 넣음"""
        super().select_region(rect, label, quiet, ask)
        if ask and self.mode == "preview" and self.dd is not None and not getattr(self, "_bd_placing", False):
            self.root.after(60, lambda: self._bd_pick(
                lambda: self.bd_place(stay=True), title="이 영역을 어디에 넣을까요?",
                note="한 DXF 에 평면도·일람표 등이 같이 있으면 영역을 하나씩 지정해 각각 넣으세요.\n"
                     "· 넣고 계속 지정 = 저장하고 DXF 화면에 남아 다음 영역을 지정 (넣은 영역은 초록)\n"
                     "· 넣고 열기 = 저장하고 그 도면을 바로 엶",
                then2=lambda: self.bd_place(stay=False), label1="넣고 계속 지정", label2="넣고 열기"))

    def _ask_region_name(self, rect, default):
        return default                     # BDOI: 이름은 도면 종류·층으로 (따로 묻지 않음)

    def bd_place(self, stay=False):
        """고른 영역을 분석 없이 조사 도면으로 넣고 저장 (원본 DXF → 이미지만 — 축은 나중에 '축 읽기')
        stay=True → 저장만 하고 DXF 화면에 남음 (한 DXF 의 여러 영역: 평면도·일람표 … 를 차례로)"""
        from cad_analysis.recog.region import crop
        from cad_analysis.common.model import AnalysisResult
        from cad_analysis.survey import sheets as SH
        from cad_analysis.recog import orig_dwg
        if self.dd is None:
            return
        if self.busy:                                 # 앞 영역을 넣는 중이면 끝난 뒤에
            rect0, t0, s0 = self.region, self.bd_type.get(), self.bd_story.get()

            def later():
                self.region = rect0
                self.bd_type.set(t0)
                self.bd_story.set(s0)
                self.bd_place(stay)
            self.root.after(300, later)
            return
        rect = tuple(self.region) if self.region else tuple(self.dd.extents)
        typ, story = self.bd_type.get(), self.bd_story.get()
        dd = self.dd
        self._bd_dd_cache = dd                      # 나중에 '축 읽기' 때 다시 안 읽게
        hidden = tuple(getattr(self, "hidden_layers", ()))

        def work():
            sub = crop(dd, rect)
            roles, axes = {}, []                    # 축은 나중에 '축 읽기' 버튼으로 (넣기는 원본만 — 빠르게)
            uid = SH.new_uid()
            img, brect = orig_dwg.rasterize(sub, rect, hidden)          # DXF → 이미지 (선으로 안 들고 다녀서 가벼움)
            os.makedirs(SH.SHEET_DIR, exist_ok=True)
            path = os.path.join(SH.SHEET_DIR, f"{uid}.png")
            img.save(path, optimize=True)
            from cad_analysis.recog.axes import axis_marks
            try:
                marks = axis_marks(dd, rect)       # 축 이름 글자 위치만 (휴대폰 '축 인식' — 이미지 도면에서도)
            except Exception:       # noqa: BLE001
                marks = []
            return sub, roles, axes, uid, path, brect, img.size, marks

        def done(r):
            sub, roles, axes, uid, path, brect, isz, marks = r
            kind = "arch" if typ == "건축평면도" else "struct"
            res = AnalysisResult(extents=tuple(rect), source_file=getattr(dd, "path", "") or "", kind=kind)
            res.region, res.axes, res.layer_roles = rect, axes, dict(roles)
            res.bg_image, res.bg_rect, res.sheet_uid = path, tuple(brect), uid
            if marks:
                res.orig = {"ax": marks}
            name = self._bd_sheet_name(typ, story)
            if stay:                               # 저장만 하고 DXF 화면 그대로 → 다음 영역
                aid = self._bd_save_new(res, name, typ, story)
                if aid is not None:
                    pl = self._bd_placed_list(dd)
                    pl.append((rect, name, aid))
                    self.region = None
                    self.redraw()
                    msg = (f"넣음: '{name}' — 다음 영역을 클릭·드래그하세요 · "
                           f"이 DXF 에서 넣은 도면 {len(pl)}개 (Works › 도면보기 에서 열기)")
                    self.status.config(text=msg)
                    self.log(msg)
                return
            self.sub = None                        # 원본 선은 담지 않음 (이미지가 원본)
            self._set_result(res)
            self.db_id, self.db_name = None, ""
            self.project = self.bd_project
            self._goto_tab("survey")
            self.bd_type.set(typ)
            self._bd_fill_stories()
            self.bd_story.set(story)
            if self.save_db(name=name):
                self.log(f"도면 넣기: '{name}' — 원본만 넣었습니다 (DXF → 이미지 {isz[0]}×{isz[1]}). "
                         "축은 리본 '축 읽기'로 읽습니다")
        self._run_bg(work, done, "도면 넣는 중…")

    def bd_axes_only(self):
        """축만 읽기 — 도면의 중심축(그리드)만 인식해 조사 도면으로 (부재 분석 없이 검측·스케치)"""
        from cad_analysis.recog.region import crop
        from cad_analysis.recog.axes import read_axes
        from cad_analysis.common.model import AnalysisResult
        from cad_analysis.survey import sheets as SH
        if self.mode == "result" and self.res is not None:          # 넣어 둔 도면 → 원본 DXF 로 축만 읽어 이 도면에 넣기
            self._bd_read_axes_into()
            return
        if self.mode != "preview" or self.dd is None:
            messagebox.showinfo("축 읽기", "도면을 열거나, 새 조사 도면 ▾ › DXF 를 열고 (영역을 고른 뒤) 누르세요.", parent=self.root)
            return
        rect = tuple(self.region) if self.region else tuple(self.dd.extents)
        ctx = self._roles_ctx("struct")

        def work():
            sub = crop(self.dd, rect)
            roles = {k: (v[0] if isinstance(v, (tuple, list)) else v) for k, v in self._classify_roles(sub, "struct", ctx).items()}
            return sub, roles

        def picked(r):                             # 축 읽기 창에서 고른 선으로
            from cad_analysis.ui.axes_ui import AxisPicker
            sub, roles = r
            AxisPicker(self, sub, roles, lambda segs: done((sub, roles, read_axes(sub, roles, log=lambda *a: None, segs=segs))))

        def done(r):
            sub, roles, axes = r
            res = AnalysisResult(extents=tuple(sub.extents), source_file=getattr(self.dd, "path", "") or "", kind="struct")
            res.region, res.axes, res.layer_roles = rect, axes, dict(roles)
            res.sheet_uid = SH.new_uid()
            self.sub = sub
            self._set_result(res)
            self.db_id, self.db_name = None, ""
            self.project = self.bd_project
            self._set_dirty(True)
            self._goto_tab("survey")
            self.log(f"축만 읽기: 축 {len(axes)}개 — 검측·스케치를 한 뒤 저장하세요" + ("" if axes else
                     " (축 레이어를 못 찾았습니다 — 레이어 역할에서 '축(그리드)' 를 지정하세요)"))
        self._run_bg(work, picked, "축 대상 선 찾는 중…")

    def _bd_read_axes_into(self):
        """지금 도면(넣어 둔 도면 포함)의 원본 DXF·PDF 영역에서 축 읽기
        ① 원본을 읽어 축 레이어 선을 빨갛게 띄움 → ② 클릭·드래그로 대상 선을 넣고/빼고 (axes_ui.AxisPicker)
        ③ [▶ 이 선으로 축 분석] → 고른 선으로만 축을 읽어 res.axes (검측·스케치는 그대로)"""
        from cad_analysis.recog.region import crop
        from cad_analysis.survey import sheets as SH
        res = self.res
        path = res.source_file or ""
        low = path.lower()
        if not low.endswith((".dxf", ".dwg", ".pdf")) or not os.path.exists(path):
            messagebox.showinfo("축 읽기", f"원본 DXF·PDF 를 찾을 수 없습니다:\n{path or '(없음)'}", parent=self.root)
            return
        if res.axes and not messagebox.askyesno("축 읽기", f"이미 축이 {len(res.axes)}개 있습니다. 원본에서 다시 읽어 바꿀까요?\n"
                                                "(다음 화면에서 축으로 읽을 선을 고릅니다)", parent=self.root):
            return
        rect = SH.orig_rect(res)                    # 돌린 도면: 원본 좌표로 오려서 같이 돌림
        cache = getattr(self, "_bd_dd_cache", None)
        dd0 = cache if cache is not None and getattr(cache, "path", None) == path else (
            self.dd if self.dd is not None and getattr(self.dd, "path", None) == path else None)
        ctx = self._roles_ctx("struct")

        def work():
            if low.endswith(".pdf"):
                from cad_analysis.recog import pdf_vector as PV
                dd = dd0 or PV.load_pdf_vector(path, getattr(res, "pdf_page", 0) or 0,
                                               float(getattr(res, "pdf_scale", None) or self.cfg.get("pdf_scale", 100.0)),
                                               log=lambda *a: None, min_paths=1)[0]
                if dd is None:
                    raise ValueError("PDF 에서 선을 읽지 못했습니다 (스캔 PDF 는 축 읽기가 안 됩니다)")
                if not getattr(dd, "path", None):
                    try:
                        dd.path = path
                    except Exception:       # noqa: BLE001
                        pass
            else:
                from cad_analysis.recog.dxf_loader import load_drawing
                dd = dd0 or load_drawing(path, progress=self.log)
            sub = SH.turn_drawing(crop(dd, rect) if rect else dd, res)
            roles = {k: (v[0] if isinstance(v, (tuple, list)) else v) for k, v in self._classify_roles(sub, "struct", ctx).items()}
            return dd, sub, roles

        def done(r):
            dd, sub, roles = r
            self._bd_dd_cache = dd
            if self.res is not res:
                return
            from cad_analysis.ui.axes_ui import AxisPicker
            AxisPicker(self, sub, roles, lambda segs: self._bd_axes_from(res, sub, roles, segs))
        self._run_bg(work, done, "원본 도면 읽는 중… (다음 화면에서 축으로 읽을 선 고르기)")

    def _bd_axes_from(self, res, sub, roles, segs):
        """고른 선으로 축 분석 → res.axes · 축 이름 글자(휴대폰 축 인식용)도 같이"""
        from cad_analysis.recog.axes import read_axes, axis_marks
        axes = read_axes(sub, roles, log=lambda *a: None, segs=segs)
        if self.res is not res:
            return
        res.axes = axes
        if not res.layer_roles:
            res.layer_roles = dict(roles)
        try:
            res.orig = dict(res.orig or {})
            res.orig["ax"] = axis_marks(sub, tuple(res.region) if res.region else None)
        except Exception:       # noqa: BLE001
            pass
        self._set_dirty(True)
        self._works_fill()
        self.redraw()
        self.log(f"축 읽기: 고른 선 {len(segs)}개 → 축 {len(axes)}개 — 리본 '축 편집'에서 이름·삭제·간격을 고칠 수 있습니다. 저장을 누르세요" + (
            "" if axes else " (축을 만들지 못했습니다 — 축선을 더 넣어 다시 읽어 보세요)"))
        if axes:
            self.log("  다른 층: 그 층 도면을 열고 도면 오른쪽 클릭 › '⧉ 축 가져오기' → 기준점(축 교차점)을 찍어 이 축을 복사하세요")

    def _bd_rclick(self, e):
        p = getattr(self, "_bd_r3", None)
        self._bd_r3 = None
        if not p or abs(e.x - p[0]) + abs(e.y - p[1]) > 4 or getattr(self, "_axpick", None):
            return
        mn = tk.Menu(self.root, tearoff=0)
        res_ok = self.mode == "result" and self.res is not None
        mn.add_command(label="⧉ 축 가져오기 — 다른 층 축 복사 (기준점 찍기)…", state="normal" if res_ok else "disabled",
                       command=self.bd_axes_import)
        mn.add_command(label="# 축 읽기", command=self.bd_axes_only)
        mn.add_command(label="✎ 축 편집", state="normal" if res_ok else "disabled", command=self.bd_axes_edit)
        sub = tk.Menu(mn, tearoff=0)
        for t, c in self._turn_items():
            sub.add_command(label=t, command=c)
        mn.add_cascade(label="⟳ 도면 회전", menu=sub, state="normal" if res_ok else "disabled")
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

    def _bd_axes_sources(self):
        """축이 있는 다른 도면 → [(aid, 이름, 종류, 층, 축)]"""
        info = self._pinfo()
        out = []
        for k, v in info.get("bdoi_sheets", {}).items():
            if str(k) == str(self.db_id) or v.get("type") == "일람표":
                continue
            try:
                name, res, _cs = db.load(int(k))
            except Exception:       # noqa: BLE001
                continue
            if getattr(res, "axes", None):
                out.append((int(k), name, v.get("type", ""), v.get("story", ""), res.axes))
        return out

    def bd_axes_import(self):
        """지금 도면(다른 층)에 축 가져오기: 축이 있는 층을 고르고 → 기준점 1·2(축 교차점)를 이 도면에서 찍음
        → 이동(+ 두 점이면 회전 — 도면이 틀어져 있어도) → 버블 글자로 조금 다듬음 → 이 도면 축"""
        from cad_analysis.ui.axes_ui import groups as AXG
        if self.mode != "result" or self.res is None:
            messagebox.showinfo("축 가져오기", "축을 넣을 도면을 먼저 여세요.", parent=self.root)
            return
        srcs = self._bd_axes_sources()
        if not srcs:
            messagebox.showinfo("축 가져오기", "축이 있는 다른 도면이 없습니다 — 먼저 한 층에서 '# 축 읽기'를 하세요.", parent=self.root)
            return
        w = tk.Toplevel(self.root)
        w.title("축 가져오기 — 다른 층 축 복사")
        w.transient(self.root)
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=f"'{self.bd_story.get() or self.db_name}' 도면에 다른 층 축을 복사합니다", font=TH.FONT_B).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(f, text="기준점 = 두 축의 교차점. 확인을 누른 뒤 이 도면에서 같은 교차점을 클릭합니다.\n"
                          "기준점 2개를 찍으면 도면이 틀어져(회전) 있어도 맞춥니다.", foreground=TH.MUTED, justify="left").grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(2, 8))
        ttk.Label(f, text="가져올 층").grid(row=2, column=0, sticky="w")
        labels = [f"{st or nm} — {typ} ({len(ax)}축)" for _a, nm, typ, st, ax in srcs]
        sv = tk.StringVar(value=labels[0])
        cb = ttk.Combobox(f, textvariable=sv, values=labels, state="readonly", width=34)
        cb.grid(row=2, column=1, columnspan=3, sticky="w", pady=2)
        a1, b1, a2, b2 = (tk.StringVar() for _ in range(4))
        use2 = tk.BooleanVar(value=True)
        cbs = []
        for r, (lab, va, vb) in enumerate((("기준점 1", a1, b1), ("기준점 2", a2, b2)), start=3):
            ttk.Label(f, text=lab).grid(row=r, column=0, sticky="w")
            ca = ttk.Combobox(f, textvariable=va, state="readonly", width=10)
            ca.grid(row=r, column=1, sticky="w", pady=2)
            ttk.Label(f, text="×").grid(row=r, column=2)
            cbb = ttk.Combobox(f, textvariable=vb, state="readonly", width=10)
            cbb.grid(row=r, column=3, sticky="w", pady=2)
            cbs.append((ca, cbb))
        ttk.Checkbutton(f, text="기준점 2개 (도면이 틀어졌을 때 회전까지 맞춤)", variable=use2).grid(row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))

        def fill(*_a):
            ax = srcs[labels.index(sv.get())][4]
            gs = sorted(AXG(ax), key=lambda g: -len(g[3]))
            names = [a.get("name") or "?" for a in ax]
            for ca, cbb in cbs:
                ca.config(values=names)
                cbb.config(values=names)
            gs = [[g[0], g[1], g[2], [t for t in g[3] if not str(t[1].get("name") or "?").startswith("?")]] for g in gs]
            gs = sorted([g for g in gs if g[3]], key=lambda g: -len(g[3]))       # 이름 있는 축으로 기본값 (?1 … 빼고)
            if len(gs) >= 2:
                g1, g2 = gs[0][3], gs[1][3]
                a1.set(g1[0][1].get("name")), b1.set(g2[0][1].get("name"))
                a2.set(g1[-1][1].get("name")), b2.set(g2[-1][1].get("name"))
        cb.bind("<<ComboboxSelected>>", fill)
        fill()

        def go():
            from cad_analysis.ui.axes_ui import RefPicker, intersect
            ax = srcs[labels.index(sv.get())][4]
            byn = {a.get("name"): a for a in ax}
            refs = []
            for va, vb in ((a1, b1), (a2, b2))[: 2 if use2.get() else 1]:
                aa, bb = byn.get(va.get()), byn.get(vb.get())
                pt = intersect(aa, bb) if aa and bb else None
                if pt is None:
                    messagebox.showwarning("축 가져오기", f"{va.get()} × {vb.get()}: 두 축이 나란하거나 없습니다 — 다른 축을 고르세요.", parent=w)
                    return
                refs.append((f"{va.get()}·{vb.get()}", pt))
            w.destroy()
            if self.res.axes and not messagebox.askyesno("축 가져오기", f"이 도면에 축이 {len(self.res.axes)}개 있습니다. 가져온 축으로 바꿀까요?",
                                                        parent=self.root):
                return
            RefPicker(self, [r[0] for r in refs], lambda pts: self._bd_axes_place(ax, refs, pts))
        bt = ttk.Frame(f)
        bt.grid(row=6, column=0, columnspan=4, sticky="e", pady=(10, 0))
        ttk.Button(bt, text="취소", command=w.destroy).pack(side="right")
        ttk.Button(bt, text="확인 — 도면에서 기준점 찍기", style="Accent.TButton", command=go).pack(side="right", padx=6)
        w.geometry(f"+{self.root.winfo_rootx() + 320}+{self.root.winfo_rooty() + 170}")
        w.grab_set()

    def _bd_axes_place(self, ax, refs, pts):
        from cad_analysis.ui.axes_ui import transform_axes, refine_with_marks, moved_axes
        S1, T1 = refs[0][1], pts[0]
        S2, T2 = (refs[1][1], pts[1]) if len(pts) > 1 and len(refs) > 1 else (None, None)
        new, th = transform_axes(ax, S1, T1, S2, T2)
        how = f"기준점 {len(pts)}개" + (f" · 회전 {th:+.2f}°" if S2 is not None else "")
        d = refine_with_marks(new, (getattr(self.res, "orig", None) or {}).get("ax") or [])
        if d and math.hypot(*d) < 1500:
            new = moved_axes(new, *d)
            how += f" · 버블 글자로 다듬음 ({d[0]:+,.0f}, {d[1]:+,.0f})"
        self.res.axes = new
        self._set_dirty(True)
        self._works_fill()
        self.redraw()
        self.log(f"축 가져오기: 축 {len(new)}개 ({how}) — 틀리면 '축 편집 › 옮기기', 맞으면 저장")

    def _bd_axes_targets(self):
        """축을 복사할 수 있는 다른 도면 (같은 도면 종류, 지금 도면 빼고) → [(aid, 이름, 층, 축 수)]"""
        info = self._pinfo()
        typ = (info.get("bdoi_sheets", {}).get(str(self.db_id)) or {}).get("type") or self.bd_type.get()
        out = []
        for k, v in info.get("bdoi_sheets", {}).items():
            if v.get("type") != typ or str(k) == str(self.db_id):
                continue
            try:
                name, res, _cs = db.load(int(k))
            except Exception:       # noqa: BLE001
                continue
            out.append((int(k), name, v.get("story", ""), len(getattr(res, "axes", None) or [])))
        lv = self._bd_levels(typ, info)
        out.sort(key=lambda t: lv.index(t[2]) if t[2] in lv else 999)
        return out

    def bd_axes_copy(self):
        """인식된 층(지금 도면)의 축 → 다른 층 도면에 복사 (축 이름 글자 위치로 맞춤, 안 되면 영역 기준)"""
        from cad_analysis.ui.axes_ui import copy_offset, moved_axes
        if self.mode != "result" or self.res is None or not self.res.axes:
            messagebox.showinfo("축 복사", "축이 있는 도면에서 사용합니다 (먼저 '# 축 읽기').", parent=self.root)
            return
        tg = self._bd_axes_targets()
        if not tg:
            messagebox.showinfo("축 복사", "같은 도면 종류의 다른 층 도면이 없습니다.", parent=self.root)
            return
        w = tk.Toplevel(self.root)
        w.title("축 복사 — 다른 층")
        w.transient(self.root)
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        cur = self.bd_story.get() or self.db_name
        ttk.Label(f, text=f"'{cur}' 축 {len(self.res.axes)}개를 아래 층 도면에 복사합니다 (다른 층은 따로 읽지 않음)",
                  font=TH.FONT_B).pack(anchor="w")
        ttk.Label(f, text="각 층 도면의 축 이름 글자(버블) 위치로 맞춰 놓고, 못 맞추면 도면 영역 기준으로 놓습니다. 이미 축이 있는 층은 바꿉니다.",
                  foreground=TH.MUTED, wraplength=460, justify="left").pack(anchor="w", pady=(2, 8))
        vs = []
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        for aid, name, st, nax in tg:
            v = tk.BooleanVar(value=nax == 0)
            ttk.Checkbutton(box, variable=v, text=f"{st or name}  —  {name}" + (f"   (축 {nax}개 있음 → 바꿈)" if nax else "")).pack(anchor="w")
            vs.append((v, aid, name, st))
        bt = ttk.Frame(f)
        bt.pack(fill="x", pady=(10, 0))
        ttk.Button(bt, text="모두", command=lambda: [v.set(True) for v, *_ in vs]).pack(side="left")
        ttk.Button(bt, text="모두 빼기", command=lambda: [v.set(False) for v, *_ in vs]).pack(side="left", padx=4)

        def go():
            pick = [(aid, name, st) for v, aid, name, st in vs if v.get()]
            w.destroy()
            src, sreg = self.res.axes, tuple(self.res.region) if self.res.region else None
            logs = []
            for aid, name, st in pick:
                try:
                    nm, res, cs = db.load(aid)
                    marks = (getattr(res, "orig", None) or {}).get("ax") or []
                    dx, dy, how = copy_offset(src, marks, sreg, tuple(res.region) if res.region else None)
                    res.axes = moved_axes(src, dx, dy)
                    db.save(res, cs if (cs is not None and not cs.is_identity()) else None, nm, aid, project=self.bd_project)
                    logs.append(f"{st or nm}: {how} (이동 {dx:,.0f}, {dy:,.0f})")
                except Exception as ex:     # noqa: BLE001
                    logs.append(f"{st or name}: 실패 — {ex}")
            for m in logs:
                self.log("  축 복사 " + m)
            self.log(f"축 복사: {len(pick)}개 층 — 그 층을 열어 확인하고, 틀리면 '축 편집 › 옮기기'로 맞추세요")
            self.bd_store.touch(self.bd_proj["id"])
        ttk.Button(bt, text="취소", command=w.destroy).pack(side="right")
        ttk.Button(bt, text="복사", style="Accent.TButton", command=go).pack(side="right", padx=6)
        w.geometry(f"+{self.root.winfo_rootx() + 300}+{self.root.winfo_rooty() + 180}")
        w.grab_set()

    def bd_axes_edit(self):
        if self.mode != "result" or self.res is None:
            messagebox.showinfo("축 편집", "도면을 먼저 여세요.", parent=self.root)
            return
        from cad_analysis.ui.axes_ui import AxesEditor
        AxesEditor(self)

    # ------------------------------------------------------------------ 현장조사 현황
    def bd_set_progress(self, cat, quiet=False):
        sv, pv = self.bd_prog[cat]
        try:
            pct = int(str(pv.get()).replace("%", "").strip() or 0)
        except ValueError:
            pct = 0
        pct = max(0, min(100, pct))
        st = sv.get()
        if st == "완료":
            pct = 100
        elif st == "작업전" and pct:
            st = "진행중"
            sv.set(st)
        elif st == "진행중" and pct >= 100:
            pct = 90
        pv.set(f"{pct}%")
        self.bd_store.set_progress(self.bd_proj["id"], self.bd_user, cat, st, pct)
        if not quiet:
            self.status.config(text=f"현장조사 현황 저장: {cat} {st} {pct}% ({self.bd_user}) — 메인 화면은 작업자 평균")

    # ------------------------------------------------------------------ 수정 도구
    def _bd_tool_click(self):
        """리본 수정 버튼 — 이미 켜진 도구를 한 번 더 누르면 취소(선택으로)"""
        v = self.bd_tool.get()
        if v != "select" and v == self._bd_prev:
            self.bd_tool.set("select")
        self.bd_tool_changed()

    def bd_tool_changed(self):
        v = self.bd_tool.get()
        self._sk_start, self._sk_pts = None, None
        self.cv.delete("skprev")
        if v == "select":
            self.sk_tool = None
            if self._survey_tab():
                self.sv_tool.set("select")
                self._sv_tool_changed()
            return
        if self.mode != "result" or self.res is None:
            self.status.config(text="도면을 먼저 열거나 만드세요 (새 조사 도면 ▾ / 불러오기 ▾)")
        if self._tab_key() != "survey":
            self._goto_tab("survey")
        if v == "span":
            self.sk_tool = None
            self.sv_tool.set("span")
            self._sv_tool_changed()
        elif v.startswith("sv:"):
            self.sk_tool = None
            self.sv_purpose.set(v[3:])
            self.sv_tool.set("point")
            self._sv_tool_changed()
            self.status.config(text=f"{v[3:]}: 도면에서 위치를 찍으세요 (부재 위 = 그 부재 검측)")
        else:
            self.sk_tool = "erase" if v == "erase" else v[3:]
            self.sv_tool.set("select")
            self._sv_tool_changed()
            self.status.config(text={
                "member": "스케치 부재: 보·벽체 = 두 점, 기둥 = 한 점 (크기는 리본 '부재' 칸) · 스냅·직교 적용",
                "free": "자유선: 누른 채 끌어서 그리기",
                "text": "메모: 글자를 놓을 곳을 누르세요",
                "erase": "삭제: 지울 스케치나 검측위치를 누르세요"}[self.sk_tool])

    def _sk_active(self):
        return bool(self.sk_tool) and self.mode == "result" and self.res is not None and self._survey_tab()

    def _sk_point(self, e, ref=None):
        x, y = self.s2w(e.x, e.y)
        if self.os_on.get():
            sn = self._snap_point(x, y)
            x, y = sn[2]
        if ref is not None and self.bd_ortho.get():
            r = math.radians(self.cs.rot)
            ux, uy = math.cos(r), math.sin(r)
            a = (x - ref[0]) * ux + (y - ref[1]) * uy
            b = -(x - ref[0]) * uy + (y - ref[1]) * ux
            x, y = (ref[0] + ux * a, ref[1] + uy * a) if abs(a) >= abs(b) else (ref[0] - uy * b, ref[1] + ux * b)
        return (round(x), round(y))

    def _sk_kind(self):
        return {"보": "beam", "기둥": "column", "벽체": "wall"}[self.sk_mem.get()]

    def _sk_add(self, sk):
        self._push_undo(light=True)
        sk.setdefault("uid", "pc" + uuid.uuid4().hex[:12])
        sk["updated"] = _now_iso()
        sk.setdefault("color", SK_COLOR)
        sk["inspector"] = self.bd_user
        self.res.sketches = list(getattr(self.res, "sketches", []) or []) + [sk]
        self._set_dirty(True)
        self._works_fill()
        self.redraw()

    def _sk_name(self, kind):
        pre = SK_PREFIX.get(kind, "")
        used = set()
        for o in self.res.sketches:
            n = str(o.get("name") or "")
            if o.get("kind") == kind and n.startswith(pre) and n[len(pre):].isdigit():
                used.add(int(n[len(pre):]))
        k = 1
        while k in used:
            k += 1
        return f"{pre}{k}"

    def _b1_down(self, e):
        if not self._sk_active():
            return super()._b1_down(e)
        self._press = None
        t = self.sk_tool
        if t == "erase":
            self._sk_erase(e)
            return
        if t == "text":
            p = self._sk_point(e)
            v = simpledialog.askstring("메모", "글자", parent=self.root)
            if v:
                self._sk_add({"kind": "text", "pts": [p[0], p[1]], "text": v.strip()})
            return
        if t == "free":
            self._sk_pts = [self._sk_point(e)]
            return
        if t == "member":
            kind = self._sk_kind()
            if kind == "column":
                p = self._sk_point(e)
                sz = str(self.sk_size.get()).lower().replace("x", "×").split("×")
                try:
                    b = float(sz[0])
                    h = float(sz[1]) if len(sz) > 1 else b
                except ValueError:
                    b = h = 500.0
                self._sk_add({"kind": "column", "b": round(b), "h": round(h), "name": self._sk_name("column"),
                              "pts": [round(p[0] - b / 2), round(p[1] - h / 2), round(p[0] + b / 2), round(p[1] + h / 2)]})
                return
            if self._sk_start is None:
                self._sk_start = self._sk_point(e)
                self.status.config(text=f"{SK_KO[kind]}: 끝점을 누르세요 (Esc 취소)")
                return
            p = self._sk_point(e, self._sk_start)
            a, self._sk_start = self._sk_start, None
            self.cv.delete("skprev")
            if math.dist(a, p) < 50:
                return
            try:
                w = float(str(self.sk_size.get()).split("×")[0].split("x")[0])
            except ValueError:
                w = 400.0 if kind == "beam" else 200.0
            sk = {"kind": kind, "pts": [a[0], a[1], p[0], p[1]], "name": self._sk_name(kind)}
            sk["w" if kind == "beam" else "t"] = round(w)
            if kind == "beam":
                sk["dbl"] = False
            self._sk_add(sk)

    def _b1_move(self, e):
        if not self._sk_active():
            return super()._b1_move(e)
        if self.sk_tool == "free" and self._sk_pts:
            p = self._sk_point(e)
            if math.dist(p, self._sk_pts[-1]) * self.s >= 3:
                self._sk_pts.append(p)
                a, b = self.w2s(*self._sk_pts[-2]), self.w2s(*p)
                self.cv.create_line(*a, *b, fill=SK_COLOR, width=2.5, capstyle="round", tags="skprev")

    def _b1_up(self, e):
        if not self._sk_active():
            return super()._b1_up(e)
        if self.sk_tool == "free" and self._sk_pts:
            pts, self._sk_pts = self._sk_pts, None
            self.cv.delete("skprev")
            if len(pts) >= 2:
                self._sk_add({"kind": "free", "pts": [c for q in pts for c in q]})

    def _motion(self, e):
        super()._motion(e)
        if self._sk_active() and self.sk_tool == "member" and self._sk_start is not None:
            p = self._sk_point(e, self._sk_start)
            self.cv.delete("skprev")
            a, b = self.w2s(*self._sk_start), self.w2s(*p)
            self.cv.create_line(*a, *b, fill=SK_COLOR, width=3, dash=(6, 3), tags="skprev")
            self.cv.create_text(b[0] + 8, b[1] - 8, anchor="sw", fill=SK_COLOR, font=TH.FONT_B, tags="skprev",
                                text=f"{math.dist(self._sk_start, p):,.0f}")

    def _esc(self, _e=None):
        if self._sk_start is not None or self._sk_pts:
            self._sk_start, self._sk_pts = None, None
            self.cv.delete("skprev")
            return
        return super()._esc(_e)

    def _sk_hit(self, x, y):
        tol = 10 / max(self.s, 1e-9)
        best = None
        for sk in getattr(self.res, "sketches", []) or []:
            if sk.get("deleted"):
                continue
            p = sk.get("pts") or []
            k = sk.get("kind")
            d = None
            if k == "column" and len(p) >= 4:
                x0, x1 = sorted((p[0], p[2]))
                y0, y1 = sorted((p[1], p[3]))
                d = 0.0 if (x0 <= x <= x1 and y0 <= y <= y1) else min(abs(x - x0), abs(x - x1), abs(y - y0), abs(y - y1)) + tol
            elif k in ("text",) and len(p) >= 2:
                d = math.dist((x, y), (p[0], p[1]))
            elif len(p) >= 4:
                d = min(_dseg(x, y, p[i], p[i + 1], p[i + 2], p[i + 3]) for i in range(0, len(p) - 3, 2))
            if d is not None and d <= tol * 1.5 and (best is None or d < best[0]):
                best = (d, sk)
        return best[1] if best else None

    def _sk_erase(self, e):
        x, y = self.s2w(e.x, e.y)
        sk = self._sk_hit(x, y)
        if sk is not None:
            self._push_undo(light=True)
            sk["deleted"], sk["updated"] = 1, _now_iso()
            self._set_dirty(True)
            self.log(f"스케치 삭제: {SK_KO.get(sk.get('kind'), sk.get('kind'))} {sk.get('name') or sk.get('text') or ''}")
            self._works_fill()
            self.redraw()
            return
        rec = self._sv_hit(x, y)
        if rec is not None:
            if messagebox.askyesno("삭제", f"검측위치 #{rec.get('no')} 를 지울까요?", parent=self.root):
                self._sv_delete(rec)
        else:
            self.status.config(text="그 자리에 지울 스케치·검측위치가 없습니다")

    # ------------------------------------------------------------------ 왼쪽 Works — 도면보기 | 단면보기 | 현장조사
    WTABS = (("sheet", "도면보기"), ("sec", "단면보기"), ("sv", "현장조사"))
    WHEADS = {"sheet": ("도면", "검측", "스케치"), "sec": ("이름", "종류·크기", "개수"), "sv": ("이름", "크기", "개수")}

    def _build_works(self, parent, title="Works"):
        if parent is not self.left_dock:
            return super()._build_works(parent, title)
        self._bd_wtab = self.cfg.get("bdoi_wtab") if self.cfg.get("bdoi_wtab") in self.WHEADS else "sheet"
        self._bd_wopen = {}                    # 탭마다 펼쳐 둔 줄
        bar = tk.Frame(parent, bg=TH.LINE)
        bar.pack(fill="x", padx=2, pady=(2, 0))
        self.bd_wtab_btn = {}
        for k, t in self.WTABS:
            b = tk.Label(bar, text=t, font=TH.FONT_B, pady=7, cursor="hand2")
            b.pack(side="left", fill="x", expand=True, padx=(0, 1), pady=(0, 1))
            b.bind("<Button-1>", lambda e, k=k: self.bd_works_tab(k))
            self.bd_wtab_btn[k] = b
        tv = super()._build_works(parent, "Works")
        tv.tag_configure("work", font=TH.FONT_B, foreground=TH.ACCENT)       # 검측·스케치가 있는 도면
        tv.tag_configure("none", foreground=TH.MUTED)                        # 아직 도면이 없는 층
        self._bd_paint_wtab()
        return tv

    def _bd_paint_wtab(self):
        for k, b in self.bd_wtab_btn.items():
            on = k == self._bd_wtab
            b.config(bg=TH.ACCENT if on else TH.PANEL, fg="white" if on else TH.INK)
        tv = self.trees[-1]
        for c, t, w in zip(("#0", "info", "n"), self.WHEADS[self._bd_wtab],
                           (140, 56, 58) if self._bd_wtab == "sheet" else (120, 100, 46)):
            tv.heading(c, text=t)
            tv.column(c, width=w, minwidth=40, stretch=c == "#0")

    def bd_works_tab(self, k):
        """Works 위 탭 누름"""
        if k == self._bd_wtab:
            return
        self._bd_wopen[self._bd_wtab] = self._bd_open_rows()
        self._bd_wtab = self.cfg["bdoi_wtab"] = k
        self._save_cfg()
        self._bd_paint_wtab()
        tv = self.trees[1]
        self._wsync = True                     # 줄을 비울 때 선택이 풀렸다는 신호는 무시
        tv.delete(*tv.get_children())
        self._wsync = False
        self._bd_fill_left()
        tv.yview_moveto(0)

    def _bd_open_rows(self):
        tv, out = self.trees[1], set()

        def walk(p):
            for i in tv.get_children(p):
                if tv.item(i, "open"):
                    out.add(i)
                walk(i)
        walk("")
        return out

    def _bd_rows(self):
        """왼쪽 Works 의 줄 — 지금 탭 것만 만듦"""
        rows = []

        def add(parent, iid, text, color=None, info="", n="", data=None):
            rows.append(("B2:" + parent if parent else "", "B2:" + iid, text, color, (info, n), data))
        {"sheet": self._bd_rows_sheet, "sec": self._bd_rows_sec, "sv": self._bd_rows_sv}[self._bd_wtab](add)
        return rows

    def _bd_rows_sheet(self, add):
        """도면보기 = 어플 도면 LIST 와 같은 분류 · 순서. 도면 옆에 검측 · 스케치 개수 (더블클릭 = 열기)"""
        info = self._pinfo()
        work = db.sheet_work(self.bd_project)
        if self.res is not None and self.db_id in work:                      # 지금 도면은 저장 전 내용까지
            work[self.db_id] = (work[self.db_id][0], *db.count_work(self.res.surveys, self.res.sketches))
        shown = set()
        tags = info.get("bdoi_sheets") or {}
        for t in self._bd_types([v.get("type") for v in tags.values()]) + [ST.UNSET]:
            lst = []
            for nm in self._bd_levels(t, info):
                aid = self._bd_sheet_of(t, nm, info)
                aid = aid if aid in work and aid not in shown else None
                shown.add(aid)
                lst.append((nm, aid))
            if t == ST.UNSET:                                                # 분류 표시가 없는 도면도 빠뜨리지 않고
                lst += [(w[0], a) for a, w in work.items() if a not in shown]
                if not lst:
                    continue
            a, b = (sum(work[x][k] for _n, x in lst if x is not None) for k in (1, 2))
            add("", f"ST:{t}", f"{t} ({sum(1 for _n, x in lst if x is not None)})", None, *self._bd_marks(a, b), {"work": a + b})
            for nm, aid in lst:
                name, a, b = work.get(aid, ("", 0, 0))
                full = nm if not name or nm in name else f"{nm}  {name}"
                add(f"ST:{t}", f"ST:{t}:{nm}" if aid is None else f"SH:{aid}", ("▶ " if aid is not None and aid == self.db_id else "") + full,
                    SWATCH if aid is not None else None, *(self._bd_marks(a, b) if aid is not None else ("도면 없음", "")),
                    {"bd_open": (t, nm), "aid": aid, "work": a + b})
            if t != ST.UNSET:
                add(f"ST:{t}", f"ST:{t}:+", "＋ 층/종류 추가", None, "", "", {"bd_add": t})

    @staticmethod
    def _bd_marks(n_rec, n_sk):
        return (f"{n_rec}건" if n_rec else "", f"✏ {n_sk}" if n_sk else "")

    def _bd_rows_sec(self, add):
        """단면보기 = 부재 Elements · 단면 Section · 인식 단면 Section(일람표)"""
        res = self.res if self.mode == "result" else None
        info = self._pinfo()
        ms = list(res.members) if res else []
        add("", "E", "부재 Elements", n=len(ms), data={"members": ms})
        by = {}
        for m in ms:
            by.setdefault(m.kind, []).append(m)
        for k in ("girder", "beam", "column", "wall", "masonry"):
            lst = by.get(k, [])
            if k == "masonry" and not lst:
                continue
            add("E", f"E:{k}", KIND_KO[k], SWATCH, "", len(lst), {"kind": k, "members": lst})
        slabs = (getattr(res, "slabs", None) or []) if res else []
        add("E", "E:slab", "슬래브", SWATCH, "", len(slabs))
        # 단면 Section (종류별 묶음)
        from cad_analysis.ui.source_ui import dims_of
        add("", "S", "단면 Section")
        for k in ("girder", "beam", "column", "wall", "masonry"):
            lst = by.get(k, [])
            if not lst:
                continue
            add("S", f"S:{k}", KIND_KO[k], None, "", "")
            g = {}
            for m in lst:
                g.setdefault((m.name or "", m.size_text()), []).append(m)
            for (name, size), mm in sorted(g.items(), key=lambda kv: (kv[0][0] == "", kv[0][0], kv[0][1])):
                add(f"S:{k}", f"S:{k}:{name}:{size}", name or "(미표기)", SWATCH, size, len(mm),
                    {"kind": k, "name": name, "dims": dims_of(mm[0]), "members": mm})
        # 인식 단면 Section — 프로젝트 부재리스트(Auto Table · 일람표 인식) · 일람표 도면 위치 (더블클릭 = 그 칸 확대)
        from cad_analysis.sched import sched_recog as SR
        ses = SR.entries(info)
        nloc = sum(1 for e in ses if e.get("box"))
        add("", "SR", "인식 단면 Section", None, f"위치 {nloc}/{len(ses)}" if ses else "오른쪽 클릭 › 일람표 인식", len(ses),
            {"sr": True})
        byk = {}
        for e in ses:
            byk.setdefault(e.get("kind") or "beam", []).append(e)
        for k in ("girder", "beam", "column", "wall", "slab", "masonry"):
            lst = byk.get(k, [])
            if not lst:
                continue
            add("SR", f"SR:{k}", SR.KO.get(k, k), None, f"위치 {sum(1 for e in lst if e.get('box'))}", len(lst), {"sr": True})
            for i, e in enumerate(sorted(lst, key=lambda e: (SL_nat(e.get("code") or e.get("name") or ""), str(e.get("story") or "")))):
                add(f"SR:{k}", f"SR:{k}:{i}", e.get("code") or e.get("name") or "?", SWATCH if e.get("box") else None,
                    " ".join(x for x in (SR.SL.size_text(e), "🔩" if SR._has_rebar(e) else "",
                                         ("📍" + str(e.get("sheet") or e.get("file") or "")) if e.get("box") else "위치 없음") if x),
                    "", {"sched": e, "sr": True})

    def _bd_rows_sv(self, add):
        """현장조사 = 지금 도면의 검측(용도별) · 스케치"""
        from cad_analysis.survey import equip_ui as EU
        res = self.res if self.mode == "result" else None
        recs = [r for r in (res.surveys if res else []) if not r.get("deleted")]
        byp = {}
        for r in recs:
            byp.setdefault(r.get("purpose") or "기타", []).append(r)
        for pur, lst in byp.items():
            add("", f"R:{pur}", pur, None, "", len(lst), {"svs": [r["id"] for r in lst]})
            if pur == "균열검토":
                byt = {}
                for r in lst:
                    byt.setdefault((r.get("fields") or {}).get("ctype") or "기타", []).append(r)
                for ct, rl in byt.items():
                    add(f"R:{pur}", f"R:{pur}:{ct}", ct, None, "", len(rl), {"svs": [r["id"] for r in rl]})
                    bysz = {}
                    for r in rl:
                        bysz.setdefault(SV.crack_size(r.get("fields") or {}).replace("mm", "").replace("m", "").replace(" ", ""),
                                        []).append(r)
                    code = SV.CRACK_CODE.get(ct, "ET")
                    for i, (sz, sl) in enumerate(sorted(bysz.items()), 1):
                        add(f"R:{pur}:{ct}", f"R:{pur}:{ct}:{sz}", f"{code}{i}", SWATCH, sz.replace("×", " × "), len(sl),
                            {"svs": [r["id"] for r in sl]})
            elif (self.P.get(pur) or {}).get("equip"):          # (v2.119) 장비조사 = 시험별 (한 검측점에 시험이 여럿이면 여러 줄에)
                byt = {}
                for r in lst:
                    for k in [t["code"] for t in EU.tests(r) if t["code"]] or [""]:
                        byt.setdefault(k, []).append(r)
                for c in [c for c, _t, _f in SV.EQUIP_TYPES if c in byt] + [c for c in byt if c not in SV.EQUIP_SHORT]:
                    add(f"R:{pur}", f"R:{pur}:{c}", SV.eq_mark(c) if c else "시험 등록 전", SWATCH, SV.EQUIP_SHORT.get(c, ""), len(byt[c]),
                        {"svs": [r["id"] for r in byt[c]]})
            else:
                byn = {}
                for r in lst:
                    key = (r.get("fields") or {}).get("use") if pur == "하중조사" else (r.get("name") or "(부재 없음)")
                    byn.setdefault(key or "(미기입)", []).append(r)
                for nm, rl in sorted(byn.items(), key=lambda kv: str(kv[0])):
                    add(f"R:{pur}", f"R:{pur}:{nm}", str(nm), SWATCH, "", len(rl), {"svs": [r["id"] for r in rl]})
        # 스케치
        sks = [s for s in ((getattr(res, "sketches", None) or []) if res else []) if not s.get("deleted")]
        if sks:
            add("", "K", "스케치", n=len(sks), data={"sks": [s.get("uid") for s in sks]})
            byk = {}
            for s in sks:
                byk.setdefault(s.get("kind"), []).append(s)
            for k, sl in byk.items():
                nm = {"beam": "보", "column": "기둥", "wall": "벽체", "free": "자유선", "text": "메모", "axis": "축",
                      "dim": "치수"}.get(k, k)
                add("K", f"K:{k}", nm, SK_COLOR, "", len(sl), {"sks": [s.get("uid") for s in sl]})
        if not recs and not sks:
            add("", "R", "이 도면에는 검측 · 스케치가 없습니다" if res else "도면을 열면 검측 · 스케치가 나옵니다")

    def _works_fill(self):
        super()._works_fill()
        if len(self.trees) < 2 or not hasattr(self, "bd_type"):
            return
        self._bd_left_soon()

    def _bd_left_soon(self):
        if not getattr(self, "_bd_wpending", False):           # 쉬는 틈에 한 번만 (빠르게)
            self._bd_wpending = True
            self.root.after_idle(self._bd_fill_left)

    def _bd_fill_left(self):
        self._bd_wpending = False
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        self._bd_wrows = self._bd_rows()
        for i in [i for i in self._wmap if i.startswith("B2:")]:
            del self._wmap[i]
        for r in self._bd_wrows:
            self._wmap[r[1]] = r[5]
        tv = self.trees[1]
        first = not tv.get_children()
        self._works_fill_tv(tv, self._bd_wrows)
        if first:                                              # 탭을 처음 열 때 / 돌아왔을 때 펼칠 줄
            for iid in self._bd_wopen.get(self._bd_wtab, {"B2:E", "B2:S"} | {r[1] for r in self._bd_wrows if r[1].startswith("B2:R:") and not r[0]}):
                if tv.exists(iid):
                    tv.item(iid, open=True)
        cur = f"B2:SH:{self.db_id}"
        if tv.exists(cur) and getattr(self, "_bd_cur_shown", None) != self.db_id:      # 새로 연 도면의 분류는 펼쳐서 보여 줌 (어플처럼)
            tv.item(tv.parent(cur), open=True)
            tv.see(cur)
            self._bd_cur_shown = self.db_id

    def _works_fill_tv(self, tv, rows):
        if len(self.trees) > 1 and tv is self.trees[1] and rows is getattr(self, "_wrows", None):
            rows = getattr(self, "_bd_wrows", None)          # 왼쪽 거르기(검색)도 BDOI 목록으로
            if rows is None:
                return
        super()._works_fill_tv(tv, rows)
        for r in rows:
            d = r[5] or {}
            tag = "work" if d.get("work") else "none" if "aid" in d and d["aid"] is None else ""
            if tag and tv.exists(r[1]):
                tv.item(r[1], tags=(tag,))

    def _works_select(self, tv, focus=False):
        if self._wsync:
            return
        svs, sks = [], []
        for iid in tv.selection():
            d = self._wmap.get(iid) or {}
            svs += d.get("svs", [])
            sks += d.get("sks", [])
        if svs or sks:
            self._sk_hl = set(sks)
            if svs and self.res:
                self.sel_sv = svs[0]
                if self._tab_key() != "survey":
                    self._goto_tab("survey")
                self._sv_fill_form()
                if focus:
                    self._bd_focus_recs(svs)
            self.status.config(text=(f"검측 {len(svs)}건" if svs else "") + (f"  스케치 {len(sks)}개" if sks else ""))
            self.redraw()
            return
        self._sk_hl = set()
        return super()._works_select(tv, focus)

    def _bd_rename_row(self, d):
        t, nm = d["bd_open"]
        if d.get("aid") is not None and str(d["aid"]) not in self._bd_tags():      # 분류 표시가 아직 없는 도면
            self.bd_move_type(d["aid"], t)
            nm = self._bd_tags()[str(d["aid"])]["story"]
        self.bd_rename_story(t, nm)

    def _bd_open_row(self, d):
        """도면보기 줄 → 그 도면 열기 (도면이 없는 층이면 빈 화면)"""
        t, nm = d["bd_open"]
        if d.get("aid") is not None:
            if d["aid"] != self.db_id and self._confirm_discard():
                self._open_db_id(d["aid"])
            return
        self.bd_type.set(t)
        self._bd_fill_stories()
        self.bd_story.set(nm)
        self.bd_goto()

    def _works_dbl(self, tv, e):
        iid = tv.identify_row(e.y)
        d = self._wmap.get(iid) or {}
        if iid and "indicator" in str(tv.identify_element(e.x, e.y)):      # 화살표는 한 번 누를 때 이미 펼쳐짐
            return "break"
        if iid and tv.get_children(iid):           # 아래 목록이 있는 줄 = 글자를 더블클릭해도 펼치기/접기
            tv.item(iid, open=not tv.item(iid, "open"))
            return "break"
        if "bd_open" in d and str(d["bd_open"][1]).startswith("[미정]"):      # [미정] 더블클릭 = 이름(층) 바꾸기
            self._bd_rename_row(d)
            return "break"
        if "bd_open" in d:                         # Story › 층 더블클릭 = 그 도면 열기 (없으면 빈 화면)
            self._bd_open_row(d)
            if d["bd_open"][0] == "일람표":            # 일람표 도면이면 그 도면에서 인식한 부재 목록도 (관련 목록)
                aid = d.get("aid")
                if aid is not None:
                    from cad_analysis.sched.related_ui import RelatedWindow
                    RelatedWindow(self, sheet_aid=aid, title=f"일람표 {d['bd_open'][1]}")
            return "break"
        if "bd_add" in d:
            self.bd_add_story(d["bd_add"])
            return "break"
        if d.get("sched"):                         # 인식 단면 Section › 부재 = 관련 목록 (일람표 칸 확대는 그 창에서 더블클릭)
            from cad_analysis.sched.related_ui import RelatedWindow
            e = d["sched"]
            RelatedWindow(self, e.get("name") or e.get("code"))
            return "break"
        if d.get("svs") or d.get("sks"):
            if iid not in tv.selection():
                tv.selection_set(iid)
            self._works_select(tv, focus=True)
            return "break"
        return super()._works_dbl(tv, e)

    def _works_menu(self, tv, e):
        """BDOI 왼쪽 목록: 도면보기 › 일람표 · 인식 단면 Section 에 '일람표 인식'"""
        iid = tv.identify_row(e.y)
        d = self._wmap.get(iid) or {}
        sched_sheet = iid == "B2:ST:일람표" or (d.get("bd_open") or ("",))[0] == "일람표"
        if len(self.trees) < 2 or tv is not self.trees[1] or not (sched_sheet or d.get("sr") or d.get("bd_open")):
            return super()._works_menu(tv, e)
        if iid not in tv.selection():
            tv.selection_set(iid)
        mn = tk.Menu(self.root, tearoff=0)
        if d.get("bd_open"):                           # Story › 층/종류 : 열기 · 이름 바꾸기
            t_, n_ = d["bd_open"]
            mn.add_command(label=f"📂 열기 — {n_}", command=lambda: self._bd_open_row(d))
            mn.add_command(label="✏ 이름(층) 바꾸기", command=lambda: self._bd_rename_row(d))
            if d.get("aid") is not None:
                sub = tk.Menu(mn, tearoff=0)
                for t2 in self._bd_types():
                    sub.add_command(label=t2, state="disabled" if t2 == t_ else "normal", command=lambda t2=t2: self.bd_move_type(d["aid"], t2))
                mn.add_cascade(label="🗂 분류 바꾸기", menu=sub)
                aids = [x["aid"] for x in (self._wmap.get(i) or {} for i in tv.selection()) if x.get("bd_open") and x.get("aid") is not None]
                sub2 = tk.Menu(mn, tearoff=0)
                for t, c in self._turn_items(aids):
                    sub2.add_command(label=t, command=c)
                mn.add_cascade(label="⟳ 도면 회전" + (f" — {len(aids)}장" if len(aids) > 1 else ""), menu=sub2)
            if not sched_sheet:
                try:
                    mn.tk_popup(e.x_root, e.y_root)
                finally:
                    mn.grab_release()
                return
            mn.add_separator()
        if sched_sheet and d.get("bd_open"):
            aid = d.get("aid")
            mn.add_command(label=f"🔎 일람표 인식 — {d['bd_open'][1]}", state="normal" if aid is not None else "disabled",
                           command=lambda: self.bd_sched_recog([aid]))
        mn.add_command(label="🔎 일람표 인식 — 일람표 도면 전체", command=lambda: self.bd_sched_recog(None))
        if d.get("sched"):
            mn.add_separator()
            mn.add_command(label="📄 일람표 도면에서 보기 (그 칸 확대)", command=lambda: self.bd_sched_show(d["sched"]))
        if d.get("sr"):                                # 인식 단면 Section 지우기
            mn.add_separator()
            sel = [self._wmap.get(i, {}).get("sched") for i in tv.selection()]
            sel = [x for x in sel if x] or ([d["sched"]] if d.get("sched") else [])
            if sel:
                mn.add_command(label=f"📍 위치(일람표 칸)만 지우기 — {len(sel)}개", command=lambda: self.bd_sched_delete(sel, loc_only=True))
                mn.add_command(label=f"🗑 부재 삭제 — {len(sel)}개" + (f" ({sel[0].get('code') or sel[0].get('name')})" if len(sel) == 1 else ""),
                               command=lambda: self.bd_sched_delete(sel))
            elif iid.startswith("B2:SR:"):
                k = iid.split(":")[2]
                mn.add_command(label=f"🗑 {SR_KO(k)} 모두 삭제", command=lambda: self.bd_sched_delete(kind=k))
            else:
                mn.add_command(label="🔩 같은 이름 부재 배근 입히기 (Auto Table → 인식 부재)", command=self.bd_sched_fill)
                mn.add_command(label="🗑 '일람표 인식'으로 추가된 부재 모두 삭제", command=lambda: self.bd_sched_delete(recog_only=True))
                mn.add_command(label="🗑 인식 단면 Section 전체 삭제 (부재리스트 포함)", command=lambda: self.bd_sched_delete(all_=True))
        mn.add_command(label="📋 리스트 보기", command=self.show_schedule_list)
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

    def bd_sched_recog(self, aids=None):
        """도면보기 › 일람표 도면에서 부재 인식 → 부재리스트에 칸 위치 붙이기 / 없는 부재는 추가 → '인식 단면 Section'"""
        from cad_analysis.sched import sched_recog as SR
        info = self._pinfo()
        sheets = SR.sched_sheets(info)
        if aids is None:
            aids = [a for a, _n in sheets]
        aids = [a for a in aids if a is not None]
        if not aids:
            messagebox.showinfo("일람표 인식", "도면보기 › 일람표 에 넣은 도면이 없습니다.\n도면 종류 '일람표' 로 DXF 영역이나 PDF 쪽을 넣은 뒤 사용하세요.",
                                parent=self.root)
            return
        logs = []

        def work():
            inf = self._pinfo()
            rep = SR.recognize(inf, aids, log=logs.append)
            return inf, rep

        def done(r):
            inf, rep = r
            for m in logs:
                self.log(m)
            self._pinfo_save(inf)
            msg = (f"일람표 인식: 도면 {rep['sheets']}장 · 읽은 부재 {rep['found']}개 → 리스트와 맞춤 {rep['matched']}개 · 새로 추가 {rep['added']}개"
                   f" · 위치 있음 {rep['located']}/{rep['total']}" + (f" · 같은 이름 배근 입힘 {rep['filled']}개" if rep.get("filled") else ""))
            self.log(msg + ("" if not rep["skipped"] else "  (건너뜀: " + ", ".join(rep["skipped"]) + ")"))
            self.status.config(text=msg)
            self._works_fill()
            tv = self.trees[1] if len(self.trees) > 1 else None
            if tv is not None:
                self.bd_works_tab("sec")
                self.root.after(300, lambda: tv.exists("B2:SR") and (tv.item("B2:SR", open=True), tv.see("B2:SR")))
            w = getattr(self, "_sched_win", None)
            if w is not None and w.winfo_exists():
                w.refresh()
        self._run_bg(work, done, "일람표 인식 중… (원본 DXF · PDF 글자 읽기)")

    def _bd_sr_delkey(self, _e=None):
        tv = self.trees[1]
        sel = [self._wmap.get(i, {}).get("sched") for i in tv.selection()]
        sel = [x for x in sel if x]
        if sel:
            self.bd_sched_delete(sel)
            return "break"

    def bd_sched_delete(self, ents=None, kind=None, recog_only=False, all_=False, loc_only=False):
        """인식 단면 Section 지우기 — 고른 부재 / 종류 전체 / 인식으로 추가된 것 / 전체 · loc_only = 일람표 칸 위치만"""
        from cad_analysis.sched import sched_recog as SR
        info = self._pinfo()
        sched = info.get("schedule") or {}
        ids = {id(e) for e in ents or []}
        keyset = {(e.get("code"), e.get("name"), e.get("story"), tuple(e.get("box") or ())) for e in ents or []}

        def hit(f, e):
            if all_:
                return True
            if recog_only:
                return f == SR.REC_KEY
            if kind:
                return (e.get("kind") or "beam") == kind
            return id(e) in ids or (e.get("code"), e.get("name"), e.get("story"), tuple(e.get("box") or ())) in keyset
        n = sum(1 for f, es in sched.items() for e in es if hit(f, e))
        if not n:
            return
        what = "위치(일람표 칸)를 지울까요" if loc_only else "삭제할까요"
        if not messagebox.askyesno("인식 단면 Section", f"부재 {n}개를 {what}?" + ("" if loc_only else "\n(프로젝트 부재리스트에서 빠집니다)"),
                                   parent=self.root):
            return
        for f in list(sched):
            if loc_only:
                for e in sched[f]:
                    if hit(f, e):
                        for k in ("path", "box", "rect", "sheet", "aid", "loc"):
                            e.pop(k, None)
            else:
                sched[f] = [e for e in sched[f] if not hit(f, e)]
                if not sched[f]:
                    sched.pop(f)
        info["schedule"] = sched
        self._pinfo_save(info)
        self._works_fill()
        self.log(f"인식 단면 Section: 부재 {n}개 " + ("위치 지움" if loc_only else "삭제"))

    def bd_sched_fill(self):
        from cad_analysis.sched import sched_recog as SR
        info = self._pinfo()
        n = SR.fill_rebar_by_name(info)
        if n:
            self._pinfo_save(info)
            self._works_fill()
        self.log(f"인식 단면 Section: 같은 이름 부재 배근 입힘 {n}개" + ("" if n else " (배근 없는 부재 중 이름 같은 배근 부재가 없음)"))

    def bd_sched_show(self, e):
        from cad_analysis.sched import sched_recog as SR
        from cad_analysis.sched.story_ui import sched_key, sched_sketches
        if not e.get("box"):
            messagebox.showinfo("일람표", f"{e.get('code') or e.get('name')}: 일람표 도면에서 위치를 못 찾았습니다.\n"
                                "Works › 도면보기 › 일람표 (또는 이 목록) 오른쪽 클릭 › 일람표 인식", parent=self.root)
            return
        SR.SchedBoxView(self.root, e, sched_sketches(self).get(sched_key(e)))

    def _bd_focus_recs(self, ids):
        byid = self.res.by_id()
        pts = []
        for r in self.res.surveys:
            if r["id"] in ids and SV.is_placed(r):
                pts.append(SV.bubble(r, byid))
        if not pts:
            return
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        W, H = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        bw, bh = max(x1 - x0, 6000.0), max(y1 - y0, 4000.0)
        self.s = min(W / (bw * 1.3), H / (bh * 1.3))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        self.redraw()

    def _draw_sketches(self):
        super()._draw_sketches()
        if not self._sk_hl:
            return
        for sk in self.res.sketches:
            if sk.get("uid") in self._sk_hl and not sk.get("deleted"):
                p = sk.get("pts") or []
                if len(p) >= 2:
                    xs, ys = p[0::2], p[1::2]
                    a, b = self.w2s(min(xs), max(ys)), self.w2s(max(xs), min(ys))
                    self.cv.create_rectangle(a[0] - 6, a[1] - 6, b[0] + 6, b[1] + 6, outline=TH.DRAW_SEL, width=2,
                                             dash=(4, 2), tags=("sketch",))


def SR_KO(k):
    from cad_analysis.sched.sched_recog import KO
    return KO.get(k, k)


def SL_nat(s):
    import re
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", str(s))]


def _mid(m):
    return m.center if m.kind == "column" else ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)


def _dseg(px, py, x1, y1, x2, y2):
    L2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
    if L2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / L2))
    return math.hypot(px - (x1 + t * (x2 - x1)), py - (y1 + t * (y2 - y1)))


def open_project(master, store, task, proj, user, on_close=None):
    """BDOI 메인 화면 [접속] → 프로젝트 현장조사 화면 (Toplevel)"""
    win = tk.Toplevel(master)
    try:
        app = BdoiApp(win, store, task, proj, user, on_close=on_close)
    except Exception:
        win.destroy()
        raise
    win.minsize(1100, 680)
    win.lift()
    win.focus_force()
    return app
