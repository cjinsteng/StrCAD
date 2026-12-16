"""구조도면 분석 — 단계 인식 화면 (CadAnalysisApp 에 섞어 쓰는 Mixin)

  ① 수직재  기둥·벽·조적 확인 → 회색(수평재 후보) 클릭 = 수직재로 변경, 재인식 영역(영역 아래 버튼으로 종류 복수 선택)
  ② 수평재  확정한 수직재(색으로 보임)를 지점으로 거더·보 재인식 → 같은 방법으로 확인
  ③ 다음    노드(절점)·중심선 생성 → 슬래브(기둥·보·벽 중심선 칸) → 일반 결과 화면

부재 목록 (MIDAS Works 트리처럼): 부재(Elements) / 단면(Section)
  · 더블클릭 = 그 부재들을 도면에 표시(선택) · Esc = 해제
  · 목록 줄을 끌어 도면에 놓기 = 선택한 부재(없으면 놓은 자리 부재)를 그 종류/단면으로 바꿈
왼쪽 버튼: 클릭 선택 ↔ 드래그(상자) 선택 = Ctrl+Shift+S, 재인식 영역 = [▭ 영역 지정] 후 드래그 또는 두 점 클릭
"""
from __future__ import annotations

import copy
import itertools
import math
import time
import os
import types
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from cad_analysis.recog import staged as ST
from cad_analysis import theme as TH
from cad_analysis.survey import sheets as SH
from cad_analysis.recog.geometry import point_in_poly, dist_point_seg
from cad_analysis.common.model import KIND_KO, VERT_KINDS, HORZ_KINDS, CoordSystem, SRC_USER
from cad_analysis.recog.region import detect_plans

FAM = TH.FAM
ST_COL = {"column": "#d62828", "wall": "#374151", "masonry": "#b45309", "girder": "#1d4ed8", "beam": "#15803d"}
ST_FILL = {"column": "#f8b4b4", "wall": "#9ca3af", "masonry": "#f3c58f", "girder": "#bfd3fb", "beam": "#bbe5c8"}
GRAY, GRAY_F = "#a3a8b0", "#e5e7eb"
AREA_KINDS = {"vert": (("column", "기둥"), ("wall", "벽"), ("masonry", "조적")),
              "horz": (("girder", "큰보"), ("beam", "작은보"))}
STAGE_HELP = {
    "vert": "색 = 수직재 · 연회색 = 수평재 후보 · 클릭 = 종류 변경 · 목록 줄 끌어 놓기 = 바꾸기",
    "horz": "표기 이름 우선 (G… = 거더 파랑, B… = 보 초록), 이름 없으면 기둥-기둥 선 = 거더 · 겹친 거더·보는 하나로 · [다음 ▶] = 노드·중심선",
}
_aid = itertools.count(1)


def bind_list_drag(app, tv, payload_fn, drop_fn):
    """Treeview 줄을 끌어 도면(캔버스)에 놓기. payload_fn(iid) → dict|None, drop_fn(payload, sx, sy)."""
    st = {"iid": None, "x": 0, "y": 0, "on": False, "prev": None}

    def is3d():
        return getattr(app, "view_mode", "2d") == "3d" and getattr(app, "v3d", None) is not None

    def target():
        return app.v3d.cv if is3d() else app.cv

    def down(e):
        # 줄을 누르면 목록 선택이 그 줄로 바뀌기 전에 지금 선택(도면 부재)을 기억 → 끌기 시작하면 되돌림
        st.update(iid=tv.identify_row(e.y), x=e.x_root, y=e.y_root, on=False,
                  prev=(list(getattr(app, "msel", []) or []), getattr(app, "sel", None),
                        list(getattr(app, "st_msel", []) or []), getattr(app, "st_sel", None), tv.selection()),
                  prev3=(set(app.v3d.sel_e), set(app.v3d.sel_n)) if is3d() else None)

    def restore():
        msel, sel, smsel, ssel, tsel = st["prev"]
        app._wskip_until = time.time() + 0.4          # 아래 selection_set 이 다시 선택을 바꾸지 않게
        try:
            tv.selection_set(tsel)
        except tk.TclError:
            pass
        if is3d() and st.get("prev3") is not None:
            app.v3d.sel_e, app.v3d.sel_n = set(st["prev3"][0]), set(st["prev3"][1])
            app.v3d._sel_changed()
            app.v3d.redraw()
            return len(app.v3d.sel_e)
        if app.mode == "stage":
            app.st_msel, app.st_sel = smsel, ssel
            app.redraw()
        elif app.mode == "result":
            app.msel, app.sel = msel, sel
            app.redraw()
        n = len(smsel if app.mode == "stage" else (msel or ([sel] if sel else [])))
        return n

    def move(e):
        if not st["iid"]:
            return
        if not st["on"] and abs(e.x_root - st["x"]) + abs(e.y_root - st["y"]) > 10:
            if payload_fn(st["iid"]) is None:
                st["iid"] = None
                return
            st["on"] = True
            st["n"] = restore() if st["prev"] is not None else 0
            tv.config(cursor="hand2")
            target().config(cursor="hand2")
        if st["on"]:
            w = app.root.winfo_containing(e.x_root, e.y_root)
            n = st.get("n", 0)
            app.status.config(text=(f"놓으면 선택한 부재 {n}개가 이 단면으로 바뀝니다" if n else
                                    "놓을 곳: 놓은 자리의 부재가 바뀝니다 (먼저 부재를 고르면 고른 부재가 바뀜)") if w is target()
                              else "도면 위로 끌어다 놓으세요")

    def up(e):
        on, iid = st["on"], st["iid"]
        st.update(iid=None, on=False)
        tv.config(cursor="")
        if is3d():
            app.v3d.cv.config(cursor="arrow")
        else:
            app._tool_changed() if hasattr(app, "_tool_changed") else app.cv.config(cursor="")
        if not on or not iid:
            return
        cv = target()
        if app.root.winfo_containing(e.x_root, e.y_root) is not cv:
            app.status.config(text="취소 (도면 밖에 놓음)")
            return
        p = payload_fn(iid)
        if p is not None:
            drop_fn(p, e.x_root - cv.winfo_rootx(), e.y_root - cv.winfo_rooty())
    tv.bind("<ButtonPress-1>", down, add="+")
    tv.bind("<B1-Motion>", move, add="+")
    tv.bind("<ButtonRelease-1>", up, add="+")


def apply_section(m, sec):
    """목록의 단면(이름·크기)을 부재에 입힘."""
    if not sec:
        return
    if sec.get("name"):
        m.name, m.name_source = sec["name"], SRC_USER
    d = sec.get("dims") or {}
    if m.kind == "column":
        if "b" in d:
            m.b, m.h = max(d["b"], d["h"]), min(d["b"], d["h"])
            m.shape = d.get("shape", "rect")
            m.diameter = d.get("dia", 0.0)
            if m.shape != "round":
                m.polygon = ST._rect(m.center, m.b, m.h, m.angle)
    else:
        if "w" in d:
            m.width = d["w"]
        elif "b" in d:
            m.width = min(d["b"], d["h"])
    m.user = True


def dims_of(m):
    if m.kind == "column":
        return {"b": m.b, "h": m.h, "shape": m.shape or "rect", "dia": m.diameter}
    return {"w": m.width}


class StageMixin:
    # ================================================================ state
    def _stage_init(self):
        self.stage = None             # None / "vert" / "horz"
        self.st = None                # dict: base, verts, others, horz, hothers, items, roles, style, areas
        self.st_sel = None            # (list_name, obj) — 정보 표시용 하나
        self.st_msel = []             # [(list_name, obj)] — 여러 개 선택
        self.st_undo = []
        self.st_show_gray = tk.BooleanVar(value=True)
        self.st_pick_gray = tk.BooleanVar(value=True)     # 수직재 단계: 보·거더(어둡게)도 클릭·드래그로 선택되게
        self.snap_axes = tk.BooleanVar(value=True)        # 축선(중심선) 근처 부재를 축 위로
        self.min_wall_len = tk.IntVar(value=int(self.cfg.get("min_wall_len", 400)))   # 이 길이 이하 벽은 인식 안 함
        self.min_col_size = tk.IntVar(value=int(self.cfg.get("min_col_size", 300)))   # 이 크기 미만 기둥은 인식 안 함
        for v, k in ((self.min_wall_len, "min_wall_len"), (self.min_col_size, "min_col_size")):
            v.trace_add("write", lambda *_a, v=v, k=k: self._save_size_opt(v, k))
        self.cad_sel = []                                 # 캐드선 편집: [(layer, Segment)]
        self._cad_line0 = None
        self._cad_grip = None
        self._hl_axis = None
        self.st_all_layers = tk.BooleanVar(value=False)
        self.drag_select = tk.BooleanVar(value=False)    # Ctrl+Shift+S : 클릭 ↔ 드래그 선택
        self.st_tool = "select"                          # select / area
        self._st_area0 = None
        self._area_w = {}
        self.hidden_layers = set()                       # 레이어 창에서 끈 캐드 레이어
        self._roles_ok = False
        self.src_style = tk.StringVar(value=ST.STYLE_KO["dxf"])
        self._pre_bg = None           # (png, rect) 래스터 원본 그림 (미리보기·결과 배경)
        self._st_press = None
        self._st_lmap = {}
        self._swatch_img = {}
        self._st_last_kinds = {"vert": {"column"}, "horz": {"girder", "beam"}}

    def _save_size_opt(self, var, key):
        try:
            self.cfg[key] = int(var.get())
            self._save_cfg()
        except (tk.TclError, ValueError):
            pass

    def size_opts(self):
        """(벽 최소 길이, 기둥 최소 크기) mm — 메인 스레드에서 읽기."""
        def g(v, d):
            try:
                return float(v.get())
            except (tk.TclError, ValueError):
                return d
        return g(self.min_wall_len, 400.0), g(self.min_col_size, 300.0)

    def size_fields(self, parent):
        """'벽 ≤ [400] · 기둥 < [300] mm 제외' 입력칸 (리본·단계 패널 공통)."""
        f = ttk.Frame(parent)
        ttk.Label(f, text="벽 ≤").pack(side="left")
        ttk.Spinbox(f, from_=0, to=5000, increment=50, width=5, textvariable=self.min_wall_len).pack(side="left")
        ttk.Label(f, text="기둥 <").pack(side="left", padx=(4, 0))
        ttk.Spinbox(f, from_=0, to=2000, increment=50, width=5, textvariable=self.min_col_size).pack(side="left")
        ttk.Label(f, text="mm 제외").pack(side="left")
        return f

    def style_key(self):
        v = self.src_style.get()
        return next((k for k, t in ST.STYLE_KO.items() if t == v), "dxf")

    def set_style(self, key):
        self.src_style.set(ST.STYLE_KO.get(key, ST.STYLE_KO["dxf"]))

    def swatch(self, color):
        im = self._swatch_img.get(color)
        if im is None:
            im = tk.PhotoImage(width=14, height=10)          # 목록 앞 작은 색 네모 (나머지는 투명)
            im.put(color, to=(3, 1, 11, 9))
            self._swatch_img[color] = im
        return im

    # ================================================================ panel
    def _build_stage_bar(self, parent):
        """도면 위 단계 도구줄: 재인식 영역 / 캐드선 편집 (단계 인식 중에만 보임)."""
        bar = tk.Frame(parent, bg=TH.NOTE_BG, highlightthickness=1, highlightbackground=TH.NOTE_LINE)
        self.stage_bar = bar
        r1 = tk.Frame(bar, bg=TH.NOTE_BG)
        r1.pack(fill="x", padx=4, pady=(3, 1))
        tk.Label(r1, text="재인식 영역", bg=TH.NOTE_BG, fg=TH.NOTE_INK, font=(FAM, 9, "bold"), width=10,
                 anchor="w").pack(side="left")
        self.st_area_btn = ttk.Button(r1, text="▭ 영역 지정", command=self.stage_area_tool)
        self.st_area_btn.pack(side="left")
        ttk.Button(r1, text="🔄 모두 재인식", style="Accent.TButton", command=self.stage_rerecognize).pack(side="left", padx=3)
        ttk.Button(r1, text="영역 지우기", command=self._st_area_clear).pack(side="left")
        ttk.Checkbutton(r1, text="무시 레이어 선까지 포함", variable=self.st_all_layers).pack(side="left", padx=8)
        r2 = tk.Frame(bar, bg=TH.NOTE_BG)
        r2.pack(fill="x", padx=4, pady=(1, 3))
        tk.Label(r2, text="캐드선 편집", bg=TH.NOTE_BG, fg="#be185d", font=(FAM, 9, "bold"), width=10,
                 anchor="w").pack(side="left")
        self.cad_btn = ttk.Button(r2, text="✏ 캐드선 선택", command=lambda: self.stage_cad_tool("cad"))
        self.cad_btn.pack(side="left")
        ttk.Button(r2, text="🗑 삭제", command=self.cad_delete).pack(side="left", padx=2)
        ttk.Button(r2, text="레이어 변경…", command=self.cad_relayer).pack(side="left", padx=2)
        ttk.Button(r2, text="➕ 선", command=lambda: self.stage_cad_tool("cadline")).pack(side="left", padx=2)
        ttk.Button(r2, text="🗂 레이어 역할", command=self.stage_layer_roles).pack(side="left", padx=(8, 2))
        ttk.Button(r2, text="🔄 이 단계 다시 인식", style="Accent.TButton", command=self.stage_redo).pack(side="left", padx=2)
        return bar

    def _build_stage_panel(self, parent, bar_parent=None):
        if bar_parent is not None:
            self._build_stage_bar(bar_parent)
        box = ttk.Frame(parent)
        self.stage_box = box
        hd = tk.Frame(box, bg=TH.NAVY)
        hd.pack(fill="x")
        tk.Label(hd, text="구조도면 단계 인식", bg=TH.NAVY, fg="white", font=(FAM, 12, "bold")).pack(
            side="left", padx=10, pady=6)
        self.st_style_lbl = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.TOP_HI, font=(FAM, 9, "bold"))
        self.st_style_lbl.pack(side="right", padx=10)
        nav = ttk.Frame(box, padding=(6, 8))
        nav.pack(fill="x", side="bottom")
        self.st_back_btn = ttk.Button(nav, text="◀ 이전", command=self.stage_back)
        self.st_back_btn.pack(side="left")
        ttk.Button(nav, text="↶ 되돌리기", command=self._stage_undo).pack(side="left", padx=4)
        self.st_next_btn = ttk.Button(nav, text="수평재 인식 ▶", style="Accent.TButton", command=self.stage_next)
        self.st_next_btn.pack(side="right")
        ttk.Separator(box).pack(fill="x", side="bottom")
        sel = ttk.LabelFrame(box, text="선택", padding=4)
        sel.pack(fill="x", padx=6, pady=2, side="bottom")
        self.st_sel_lbl = ttk.Label(sel, text="-", font=(FAM, 9), wraplength=400, justify="left")
        self.st_sel_lbl.pack(anchor="w")
        steps = tk.Frame(box, bg=TH.PANEL)
        steps.pack(fill="x", pady=(4, 0), padx=6)
        self.st_step_lbls = []
        for i, t in enumerate(("① 수직재", "② 수평재", "③ 노드·중심선")):
            lb = tk.Label(steps, text=t, bg=TH.PANEL, fg=TH.MUTED, font=(FAM, 10, "bold"), padx=8, pady=2)
            lb.pack(side="left", padx=2)
            self.st_step_lbls.append(lb)
            if i < 2:
                tk.Label(steps, text="›", bg=TH.PANEL, fg=TH.MUTED).pack(side="left")
        self.st_help = ttk.Label(box, text="", font=(FAM, 8), foreground="#4B5563", wraplength=410, justify="left")
        self.st_help.pack(fill="x", padx=8, pady=(2, 2))
        cnt = ttk.Frame(box, padding=(6, 0))
        cnt.pack(fill="x")
        self.st_cnt = ttk.Label(cnt, text="", font=(FAM, 10, "bold"))
        self.st_cnt.pack(anchor="w")
        opt = ttk.Frame(cnt)
        opt.pack(fill="x", pady=(2, 0))
        self.st_gray_chk = ttk.Checkbutton(opt, text="보·거더 표시", variable=self.st_show_gray, command=self.redraw)
        self.st_gray_chk.pack(side="left")
        ttk.Checkbutton(opt, text="선택 가능", variable=self.st_pick_gray).pack(side="left", padx=(2, 6))
        ttk.Checkbutton(opt, text="캐드 도면", variable=self.show_bg, command=self.redraw).pack(side="left")
        opt2 = ttk.Frame(cnt)
        opt2.pack(fill="x")
        ttk.Checkbutton(opt2, text="축선(중심선)에 맞춤", variable=self.snap_axes).pack(side="left")
        self.size_fields(opt2).pack(side="left", padx=8)
        self.st_mode_btn = ttk.Button(opt, text="", command=self.toggle_drag_select)
        self.st_mode_btn.pack(side="right")

        return box

    def _st_show_panel(self, on=True):
        if on:
            for w in (self.info_box, getattr(self, "sv_box", None), getattr(self, "sched_box", None)):
                if w is not None and w.winfo_ismapped():
                    w.pack_forget()
            if hasattr(self, "sv_strip") and self.sv_strip.winfo_ismapped():
                self.sv_strip.pack_forget()
            if not self.stage_box.winfo_ismapped():
                self.stage_box.pack(fill="x", side="top", before=self.info_box) if self.info_box.winfo_ismapped() \
                    else self.stage_box.pack(fill="x", side="top")
            if not self.info_box.winfo_ismapped():
                self.info_box.pack(fill="both", expand=True)
            if hasattr(self, "stage_bar") and not self.stage_bar.winfo_ismapped():
                self.stage_bar.pack(fill="x", side="top", before=self.cv)
        else:
            if hasattr(self, "stage_bar") and self.stage_bar.winfo_ismapped():
                self.stage_bar.pack_forget()
            if self.stage_box.winfo_ismapped():
                self.stage_box.pack_forget()
            if not self.info_box.winfo_ismapped():
                self.info_box.pack(fill="both", expand=True)

    def _st_mode_text(self):
        if self.st_tool == "area":
            return "▭ 영역 지정 중 (Esc = 끝)"
        return "선택: 드래그(상자) ⇄" if self.drag_select.get() else "선택: 클릭 ⇄"

    def _st_refresh(self):
        if not self.st:
            return
        stg = self.stage
        for i, lb in enumerate(self.st_step_lbls):
            cur = (i == 0 and stg == "vert") or (i == 1 and stg == "horz")
            done = i == 0 and stg == "horz"
            lb.config(bg=TH.ACCENT if cur else (TH.OK if done else TH.PANEL),
                      fg="white" if cur or done else TH.MUTED)
        self.st_style_lbl.config(text=ST.STYLE_KO.get(self.st["style"], ""))
        self.st_help.config(text=STAGE_HELP[stg])
        v = self.st["verts"]
        n = {k: sum(1 for m in v if m.kind == k) for k in VERT_KINDS}
        if stg == "vert":
            self.st_cnt.config(text=f"기둥 {n['column']} · 벽 {n['wall']} · 조적 {n['masonry']}"
                                    f"    (연회색 {len(self.st['others'])})")
            self.st_next_btn.config(text="수평재 인식 ▶")
            self.st_back_btn.config(text="◀ 영역 선택")
        else:
            h = self.st["horz"]
            self.st_cnt.config(text=f"거더 {sum(m.kind == 'girder' for m in h)} · 보 {sum(m.kind == 'beam' for m in h)}"
                                    f"    (수직재 {len(v)})")
            self.st_next_btn.config(text="다음 ▶ 노드·중심선 생성")
            self.st_back_btn.config(text="◀ 수직재로")
        self.st_mode_btn.config(text=self._st_mode_text())
        self.st_area_btn.config(text="▭ 영역 지정 끝" if self.st_tool == "area" else "▭ 영역 지정")
        self.st_gray_chk.config(text="보·거더 표시" if stg == "vert" else "연회색 후보 표시")
        self.cad_btn.config(text="✏ 캐드선 선택 끝" if self.st_tool == "cad" else "✏ 캐드선 선택")
        self._works_fill()
        self._st_show_sel()

    # ---------------------------------------------------------------- 부재 목록 (Elements / Section)
    def _st_pickable(self):
        """클릭·드래그로 고를 수 있는 묶음."""
        return [(src, g) for src, g in self._st_pools()
                if not g or (self.st_show_gray.get() and self.st_pick_gray.get())]

    def _st_pools(self):
        """(목록 이름, 회색 여부) — 현재 단계에서 보이는 부재 묶음."""
        if self.stage == "vert":
            return (("verts", False), ("others", True))
        return (("horz", False), ("verts", False), ("hothers", True))

    def _st_locate(self, m):
        for src, _g in self._st_pools():
            if any(x is m for x in self.st[src]):
                return (src, m)
        return None

    def _st_focus(self, items):
        """선택한 부재가 화면 밖이면 그쪽으로 옮김."""
        if not items:
            self.redraw()
            return
        pts = [ST.mid(m) for _s, m in items]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        x0, y0, x1, y1 = self._view_box()
        if not (x0 <= cx <= x1 and y0 <= cy <= y1):
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        self.redraw()

    def _st_drop(self, payload, sx, sy):
        if not self.st:
            return
        targets = list(self.st_msel)
        if not targets:
            hit = self._st_hit(*self.s2w(sx, sy))
            targets = [hit] if hit else []
        if not targets:
            self.status.config(text="바꿀 부재가 없습니다 — 도면에서 부재를 선택(클릭/드래그/더블클릭)하거나 부재 위에 놓으세요.")
            return
        kind = payload.get("kind")
        if kind is None:
            return
        sec = payload if "dims" in payload else None
        self._st_apply(targets, kind, sec)

    # ---------------------------------------------------------------- areas (canvas buttons)
    def stage_area_tool(self, on=None):
        if not self.st:
            return
        on = (self.st_tool != "area") if on is None else on
        self.st_tool = "area" if on else "select"
        self._st_area0 = None
        self.cv.config(cursor="tcross" if on else "")
        self._st_refresh()
        self.redraw()
        if on:
            self.status.config(text="재인식 영역: 도면에서 드래그하거나 두 모서리를 차례로 클릭 · Esc = 끝")

    def _st_add_area(self, rect):
        a = {"id": next(_aid), "rect": rect, "kinds": set(self._st_last_kinds[self.stage])}
        self.st["areas"].append(a)
        self.redraw()
        self.status.config(text="영역 추가 — 영역 아래 버튼으로 찾을 종류를 고르고(여러 개 가능) 🔄")

    def _st_area_widget(self, a):
        f = self._area_w.get(a["id"])
        if f is not None:
            return f
        f = tk.Frame(self.cv, bg=TH.NOTE_BG, highlightthickness=1, highlightbackground=TH.NOTE_LINE)
        n = self.st["areas"].index(a) + 1
        tk.Label(f, text=f"영역 {n}", bg=TH.NOTE_BG, fg=TH.NOTE_INK, font=(FAM, 9, "bold")).pack(side="left", padx=(4, 2))
        btns = {}

        def paint():
            for k, bt in btns.items():
                on = k in a["kinds"]
                bt.config(bg=TH.NOTE_LINE if on else "white", fg="white" if on else "#7c2d12",
                          relief="sunken" if on else "raised")

        def tog(k):
            a["kinds"] ^= {k}
            self._st_last_kinds[self.stage] = set(a["kinds"])
            paint()
        for k, t in AREA_KINDS[self.stage]:
            bt = tk.Button(f, text=t, font=(FAM, 9, "bold"), bd=1, padx=6, pady=0, cursor="hand2",
                           command=lambda k=k: tog(k))
            bt.pack(side="left", padx=1, pady=2)
            btns[k] = bt
        tk.Button(f, text="🔄", font=(FAM, 9), bd=1, padx=4, pady=0, bg="#fed7aa", cursor="hand2",
                  command=lambda: self.stage_rerecognize([a])).pack(side="left", padx=(4, 1), pady=2)
        tk.Button(f, text="✕", font=(FAM, 9), bd=1, padx=4, pady=0, bg="white", cursor="hand2",
                  command=lambda: self._st_area_del(a)).pack(side="left", padx=(1, 3), pady=2)
        paint()
        self._area_w[a["id"]] = f
        return f

    def _st_area_del(self, a):
        if self.st and a in self.st["areas"]:
            self.st["areas"].remove(a)
        w = self._area_w.pop(a["id"], None)
        if w is not None:
            w.destroy()
        self.redraw()

    def _st_area_clear(self):
        for w in self._area_w.values():
            w.destroy()
        self._area_w = {}
        if self.st:
            self.st["areas"] = []
        self._st_area0 = None
        self.redraw()

    # ================================================================ flow
    def _st_ctx(self):
        return dict(client=self._client(), infer=self.infer.get(), style=self.style_key())

    def stage_start(self, roles):
        """레이어 역할 확정 → ① 수직재 인식."""
        sub = self.sub
        if sub is None:
            return
        ctx = self._st_ctx()
        self.log(f"[단계 인식] {ST.STYLE_KO[ctx['style']]} · {self.region_label}")

        snap = self.snap_axes.get()
        mw, mc = self.size_opts()

        def work():
            return ST.vertical(sub, roles, ctx["style"], ctx["client"], ctx["infer"], log=self.log, snap=snap,
                               min_wall=mw, min_col=mc)

        def done(r):
            base, verts, others, items = r
            base.region = self.region
            base.source_file = self.dd.path if self.dd else sub.path
            if str(base.source_file or "").lower().endswith(".pdf"):
                base.pdf_page = getattr(self, "_pdf_page", None)
                base.pdf_scale = getattr(self, "_pdf_scale", None)
            base.kind = "struct"
            base.src_type = ctx["style"]
            self._st_area_clear()
            self.st = {"base": base, "verts": verts, "others": others, "horz": [], "hothers": [],
                       "items": items, "roles": dict(roles), "style": ctx["style"], "areas": [],
                       "next": max([m.id for m in verts + others] + [0]) + 1}
            self.st_undo = []
            self.st_sel, self.st_msel, self.st_tool = None, [], "select"
            self.stage = "vert"
            self.mode = "stage"
            self.res, self.members, self.sel = None, [], None
            self._fill_tree()
            self._st_show_panel(True)
            self._st_refresh()
            self.fit()
            self.log("① 수직재 확인: 잘못 잡힌 부재는 클릭(또는 Ctrl+Shift+S 드래그 선택)해서 바꾸고, 다시 찾을 곳은 "
                     "▭ 영역 지정 → 🔄 재인식. 다 되면 [수평재 인식 ▶].")
        self._run_bg(work, done, "1단계 수직재 인식 중…")

    def stage_next(self):
        if not self.st or self.busy:
            return
        if self.stage == "vert":
            self._stage_horizontal()
        else:
            self.stage_finish()

    def _stage_horizontal(self):
        st, sub = self.st, self.sub
        verts = list(st["verts"])
        ctx = self._st_ctx()

        snap = self.snap_axes.get()

        def work():
            return ST.horizontal(sub, st["roles"], verts, st["style"], st["items"], ctx["infer"],
                                 log=self.log, start_id=st["next"], axes=getattr(st["base"], "axes", []), snap=snap)

        def done(r):
            self._st_push()
            st["horz"], st["hothers"] = r
            st["next"] = max([m.id for m in st["horz"] + st["hothers"]] + [st["next"]]) + 1
            self._st_area_clear()
            self.stage = "horz"
            self.st_sel, self.st_msel = None, []
            self._st_refresh()
            self.redraw()
            self.log("② 수평재 확인: 기둥에서 기둥까지 이어진 선 = 거더, 나머지 = 보. 확인 후 [다음 ▶]으로 노드·중심선을 만듭니다.")
        self._run_bg(work, done, "2단계 수평재 인식 중 (수직재 기준)…")

    def stage_back(self):
        if not self.st:
            return
        if self.stage == "horz":
            if not messagebox.askyesno("이전 단계", "① 수직재 단계로 돌아갈까요?\n(수평재 인식 결과는 다시 인식할 때 새로 만듭니다)",
                                       parent=self.root):
                return
            self._st_push()
            self.stage = "vert"
            self._st_area_clear()
            self.st_sel, self.st_msel = None, []
            self._st_refresh()
            self.redraw()
            return
        if messagebox.askyesno("영역 선택", "단계 인식을 끝내고 영역 선택 화면으로 돌아갈까요?", parent=self.root):
            self._stage_close()
            self.mode = "preview" if self.dd else None
            self.fit() if self.dd else self.redraw()

    def stage_finish(self):
        st = self.st
        if not st:
            return
        infer = self.infer.get()
        base = copy.deepcopy(st["base"])
        sub = self.sub

        snap = self.snap_axes.get()

        def work():
            return ST.finalize(base, st["verts"], st["horz"], None, wall_girder=False, infer=infer, log=self.log,
                               dd=sub, snap=snap, split=True)

        def done(res):
            res.kind, res.src_type = "struct", st["style"]
            res.layer_roles = dict(st["roles"])
            if self._pre_bg:
                res.bg_image, res.bg_rect = self._pre_bg[0], tuple(self._pre_bg[1])
            self._st_saved = st
            self._stage_close()
            self._set_result(res, keep_cs=True)
            # 영역 이름 = 저장할 도면(층) 이름 (Ctrl+S 때 그대로, 같은 이름이 있으면 덮어쓸지 물음)
            self.db_id, self.db_name = None, (self.region_name if getattr(self, "_region_named", False) else "")
            self._set_dirty(True)
            self.log("③ 노드·중심선 생성 완료 — 슬래브는 후처리 › ▦ 슬래브 인식. 부재를 클릭하면 끝점(□)을 끌어 노드 이동. "
                     "Ctrl+S로 저장.")
        self._run_bg(work, done, "절점·중심선 생성 중…")

    def _stage_close(self):
        if self.stage is None and self.st is None:
            return
        self._st_area_clear()
        self.stage, self.st, self.st_sel, self.st_msel = None, None, None, []
        self.st_tool, self._st_area0 = "select", None
        self.st_undo = []
        self._st_show_panel(False)
        if self.mode == "stage":
            self.mode = None

    # ================================================================ undo
    def _st_push(self, cad=None):
        st = self.st
        snap = copy.deepcopy({k: st[k] for k in ("verts", "others", "horz", "hothers")})
        snap["stage"] = self.stage
        if cad:
            snap["cad"] = cad
        self.st_undo.append(snap)
        if len(self.st_undo) > 40:
            self.st_undo.pop(0)

    def _stage_undo(self):
        if not self.st_undo:
            self.status.config(text="되돌릴 것이 없습니다.")
            return
        snap = self.st_undo.pop()
        stg = snap.pop("stage")
        cad = snap.pop("cad", None)
        if cad and self.sub is not None:
            for name, (sg, ls, pg, ht) in cad.items():
                ld = self.sub.layers.get(name)
                if ld is not None:
                    ld.segments, ld.line_segments, ld.polygons, ld.hatches = sg, ls, pg, ht
            self.cad_sel = []
        if stg != self.stage:
            self._st_area_clear()
        self.stage = stg
        self.st.update(snap)
        self.st_sel, self.st_msel = None, []
        self._st_refresh()
        self.redraw()
        self.log("되돌리기")

    # ================================================================ edits
    def _st_dest(self, kind):
        if kind in VERT_KINDS:
            return "verts"
        return "others" if self.stage == "vert" else "horz"

    def _st_apply(self, targets, kind, sec=None):
        """targets [(src, m)] 를 kind(+단면) 로 바꿈. kind '__gray__' = 수평재 후보(연회색)로."""
        st = self.st
        self._st_push()
        out = []
        for src, m in targets:
            if src not in st or not any(x is m for x in st[src]):
                continue
            st[src].remove(m)
            k = kind
            if k == "__gray__":
                w = min(m.b, m.h) if m.kind == "column" else m.width
                k = m.kind if m.kind in HORZ_KINDS else ("girder" if w >= 400 else "beam")
            nm = ST.convert(m, k) if k != m.kind else m
            apply_section(nm, sec)
            dst = self._st_dest(k)
            st[dst].append(nm)
            out.append((dst, nm))
        self.st_msel = out
        self.st_sel = out[0] if len(out) == 1 else None
        self._st_refresh()
        self.redraw()
        what = "연회색 후보" if kind == "__gray__" else KIND_KO.get(kind, kind)
        self.log(f"{len(out)}개 → {what}" + (f" · 단면 {sec.get('name') or '(미표기)'}" if sec else ""))

    def _st_convert(self, src, m, kind):
        self._st_apply([(src, m)], kind)

    def _st_delete_many(self, targets):
        self._st_push()
        n = 0
        for src, o in targets:
            if src in self.st and any(x is o for x in self.st[src]):
                self.st[src].remove(o)
                n += 1
        self.st_sel, self.st_msel = None, []
        self._st_refresh()
        self.redraw()
        self.log(f"{n}개 삭제")

    def _st_delete(self, src, obj):
        self._st_delete_many([(src, obj)])

    # ================================================================ re-recognition
    def stage_rerecognize(self, areas=None):
        st = self.st
        if not st or self.busy:
            return
        areas = [a for a in (areas if areas is not None else st["areas"]) if a["kinds"]]
        if not areas:
            messagebox.showinfo("재인식", "▭ 영역 지정으로 영역을 만들고, 영역 아래 버튼으로 찾을 종류를 고르세요.",
                                parent=self.root)
            return
        sub, roles, style, alll = self.sub, st["roles"], st["style"], self.st_all_layers.get()
        stage = self.stage
        verts, horz = list(st["verts"]), list(st["horz"])
        start = st["next"]
        mw, mc = self.size_opts()

        def work():
            out = []
            nid = start
            for a in areas:
                new = ST.rerecognize(sub, roles, a["rect"], set(a["kinds"]), style, alll, log=self.log, start_id=nid,
                                     horizontal_ctx={"verts": verts, "horz": horz}, min_wall=mw, min_col=mc)
                nid += len(new) + 1
                out.append((a, new))
            return out, nid

        def done(r):
            out, nid = r
            self._st_push()
            st["next"] = nid + 1
            n_add = n_del = 0
            for a, new in out:
                rect, kinds = a["rect"], a["kinds"]
                lst = "verts" if stage == "vert" else "horz"
                old = [m for m in st[lst] if m.kind in kinds and ST.in_area(m, rect)]
                for m in old:
                    st[lst].remove(m)
                gl = "others" if stage == "vert" else "hothers"
                st[gl] = [m for m in st[gl] if not (ST.in_area(m, rect) and any(_overlap(m, x) for x in new))]
                n_del += len(old)
                st[lst] += new
                n_add += len(new)
                self._st_area_del(a)
            self.st_sel, self.st_msel = None, [(("verts" if stage == "vert" else "horz"), m) for _a, nw in out
                                               for m in nw]
            self._st_refresh()
            self.redraw()
            self.log(f"재인식 완료: 영역 {len(out)}개 · 기존 {n_del}개 → 새로 {n_add}개 (주황 = 새로 찾은 것, ↶ 되돌리기 가능)")
        self._run_bg(work, done, "영역 재인식 중…")

    # ================================================================ drawing
    def _st_poly(self, pts, **kw):
        flat = [c for p in pts for c in self.w2s(*p)]
        if len(flat) >= 6:
            self.cv.create_polygon(*flat, **kw)

    def _stage_draw(self):
        st = self.st
        if not st:
            return
        cv = self.cv
        base = st["base"]
        x0, y0, x1, y1 = self._view_box()

        def vis(xa, ya, xb, yb):
            return not (max(xa, xb) < x0 or min(xa, xb) > x1 or max(ya, yb) < y0 or min(ya, yb) > y1)
        if self._pre_bg and self.show_bg.get():
            ns = types.SimpleNamespace(bg_image=self._pre_bg[0], bg_rect=self._pre_bg[1])
            self._bgimg.draw(cv, ns, self.w2s, (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())
        if self.show_bg.get():
            self._draw_cad_layers(self.sub, "#d4d4d4")
        if self.show_grid.get():
            if getattr(base, "axes", None):
                self._draw_axes(base.axes)
            else:
                for g in base.grid:
                    if vis(g.x1, g.y1, g.x2, g.y2):
                        cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#a5d8e6", dash=(6, 3))
        stg = self.stage
        if self.st_show_gray.get():
            for m in (st["others"] if stg == "vert" else st["hothers"]):
                self._st_draw_member(m, gray=True, vis=vis)
        for m in st["verts"]:
            self._st_draw_member(m, gray=False, vis=vis)
        if stg == "horz":
            for m in st["horz"]:
                self._st_draw_member(m, gray=False, vis=vis)
        # areas + buttons under each area
        W, H = cv.winfo_width(), cv.winfo_height()
        kinds = dict(AREA_KINDS[stg])
        for i, a in enumerate(st["areas"]):
            ax0, ay0, ax1, ay1 = a["rect"]
            p, q = self.w2s(ax0, ay1), self.w2s(ax1, ay0)
            cv.create_rectangle(*p, *q, outline="#ea580c", width=2, dash=(6, 3))
            cv.create_rectangle(*p, *q, outline="", fill="#fb923c", stipple="gray12")
            txt = f"영역 {i + 1}: " + ("·".join(kinds[k] for k, _t in AREA_KINDS[stg] if k in a["kinds"]) or "종류 선택")
            cv.create_text(p[0] + 4, p[1] + 4, anchor="nw", text=txt, fill="#c2410c", font=(FAM, 10, "bold"))
            wx = min(max(p[0], 4), max(W - 260, 4))
            wy = min(max(q[1] + 4, 30), max(H - 30, 30))
            cv.create_window(wx, wy, anchor="nw", window=self._st_area_widget(a))
        if self._st_area0:
            sx, sy = self.w2s(*self._st_area0)
            cv.create_line(sx - 10, sy, sx + 10, sy, fill="#ea580c", width=2)
            cv.create_line(sx, sy - 10, sx, sy + 10, fill="#ea580c", width=2)
            cv.create_text(sx + 8, sy + 8, anchor="nw", text="두 번째 모서리를 클릭", fill="#c2410c",
                           font=(FAM, 9, "bold"))
        self._st_draw_sel()
        self._cad_draw_sel()
        cv.create_rectangle(0, 0, W, 26, fill=TH.NOTE_BG, outline="")
        mode = {"area": "영역 지정: 드래그 또는 두 점 클릭 (Esc 끝)",
                "cad": "캐드선 선택: 클릭·드래그(Shift=빼기) · 끝점 □ 끌기 · Delete = 삭제",
                "cadline": "캐드선 그리기: 두 점 클릭 (Esc 끝)"}.get(self.st_tool) or (
            "선택: 드래그 상자" if self.drag_select.get() else "선택: 클릭") + " · Ctrl+Shift+S 전환"
        hint = ("① 수직재 — " if stg == "vert" else "② 수평재 — ") + mode + \
            " · 목록 줄 끌어 놓기 = 바꾸기 · 이동 = 휠 버튼/오른쪽 드래그"
        cv.create_text(10, 13, anchor="w", text=hint, fill="#111", font=(FAM, 10, "bold"))

    def _st_draw_member(self, m, gray, vis):
        cv = self.cv
        pts = ST.outline(m)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if not vis(min(xs), min(ys), max(xs), max(ys)):
            return
        if gray:
            if self.stage == "vert" and m.kind in HORZ_KINDS:          # 보·거더: 같은 어두운 색
                self._st_poly(pts, fill="#64748b", outline="#1e293b", width=1, stipple="gray50")
                if m.kind != "column" and self.s * m.width < 3:
                    flat = [c for p in m.polyline() for c in self.w2s(*p)]
                    self.cv.create_line(*flat, fill="#334155", width=2)
            else:
                self._st_poly(pts, fill=GRAY_F, outline=GRAY, width=1)
            return
        col, fill = ST_COL.get(m.kind, "#111"), ST_FILL.get(m.kind, "#ddd")
        if m.kind == "column":
            self._st_poly(pts, fill=fill, outline=col, width=2)
            if self.s * 1000 > 8 and m.name:
                sx, sy = self.w2s(*m.center)
                cv.create_text(sx + 6, sy - 6, text=m.name, anchor="sw", fill=col, font=(FAM, 8))
            return
        thin = self.s * m.width < 3
        if thin:
            flat = [c for p in m.polyline() for c in self.w2s(*p)]
            cv.create_line(*flat, fill=col, width=3 if m.kind in VERT_KINDS else 2)
        else:
            self._st_poly(pts, fill=fill, outline=col, width=1.5, stipple="" if m.kind != "masonry" else "gray50")
            if m.kind in HORZ_KINDS:
                flat = [c for p in m.polyline() for c in self.w2s(*p)]
                cv.create_line(*flat, fill=col, width=1, dash=(4, 2))
        if self.s * 1000 > 8 and m.name and m.length_cc * self.s > 50:
            mx, my = self.w2s(*ST.mid(m))
            ang = m.angle if m.angle <= 90 else m.angle - 180
            try:
                cv.create_text(mx, my - 8, text=m.name, angle=ang, fill=col, font=(FAM, 8))
            except tk.TclError:
                cv.create_text(mx, my - 8, text=m.name, fill=col, font=(FAM, 8))

    def _st_draw_sel(self):
        sel = list(self.st_msel)
        if self.st_sel and not any(o is self.st_sel[1] for _s, o in sel):
            sel.append(self.st_sel)
        for _src, o in sel[:3000]:
            self._st_poly(ST.outline(o), fill="", outline=TH.DRAW_SEL, width=3)
            if o.kind != "column":
                flat = [c for p in o.polyline() for c in self.w2s(*p)]
                self.cv.create_line(*flat, fill=TH.DRAW_SEL, width=3)

    def _st_show_sel(self):
        if len(self.st_msel) > 1:
            cnt = {}
            for _s, o in self.st_msel:
                cnt[o.kind] = cnt.get(o.kind, 0) + 1
            self.st_sel_lbl.config(text=f"{len(self.st_msel)}개 선택: " + ", ".join(f"{KIND_KO[k]} {v}" for k, v in cnt.items())
                                   + "\n목록 줄을 끌어 도면에 놓으면 모두 바뀝니다 · Esc = 해제")
            return
        if not self.st_sel:
            self.st_sel_lbl.config(text="부재를 클릭하면 종류를 바꿀 수 있습니다. (Ctrl+클릭 = 여러 개)")
            return
        src, o = self.st_sel
        where = {"verts": "수직재", "others": "연회색 후보", "horz": "수평재", "hothers": "연회색 후보"}.get(src, src)
        L = "" if o.kind == "column" else f" · L {o.length_cc:,.0f}"
        self.st_sel_lbl.config(text=f"#{o.id} {KIND_KO.get(o.kind, o.kind)} {o.name or '(미표기)'} · {o.size_text()}{L}\n"
                                    f"[{where}] 레이어 {o.layer or '-'}" + (f"\n{o.notes[-1]}" if o.notes else ""))

    # ================================================================ mouse
    def toggle_drag_select(self, _e=None):
        self.drag_select.set(not self.drag_select.get())
        on = self.drag_select.get()
        if self.mode == "stage" and self.st_tool == "area":
            self.stage_area_tool(False)
        self.status.config(text="왼쪽 버튼: 드래그(상자)로 여러 부재 선택" if on else "왼쪽 버튼: 클릭 선택 (드래그 = 화면 이동)")
        if hasattr(self, "sel_mode_lbl"):
            self.sel_mode_lbl.config(text=("▣ 드래그 선택" if on else "☝ 클릭 선택") + " (Ctrl+Shift+S)")
        if self.mode == "stage":
            self._st_refresh()
        self.redraw()
        return "break"

    def _stage_esc(self):
        if self._cad_line0:
            self._cad_line0 = None
            self.redraw()
            return
        if self.st_tool in ("cad", "cadline"):
            if self.cad_sel:
                self.cad_sel = []
                self.redraw()
                return
            self.stage_cad_tool(None)
            return
        if self._st_area0:
            self._st_area0 = None
        elif self.st_tool == "area":
            self.stage_area_tool(False)
            return
        self.st_sel, self.st_msel = None, []
        self._st_show_sel()
        self.redraw()
        self.status.config(text="선택 해제")

    def _stage_down(self, e):
        self._st_press = [e.x, e.y, e.x, e.y, False]
        if self.st_tool == "cad":
            self._cad_grip = self._cad_grip_hit(e.x, e.y)

    def _stage_move(self, e):
        p = self._st_press
        if not p:
            return
        if not p[4] and abs(e.x - p[0]) + abs(e.y - p[1]) < 6:
            return
        p[4] = True
        if self.st_tool == "cad" and self._cad_grip:
            self._cad_grip_move(e)
            return
        if self.st_tool in ("area", "cad") or self.drag_select.get():
            self.cv.delete("rubber")
            col = "#ea580c" if self.st_tool == "area" else "#2563eb"
            self.cv.create_rectangle(p[0], p[1], e.x, e.y, outline=col, width=2, dash=(4, 2), tags="rubber")
            return
        self.cv.move("all", e.x - p[2], e.y - p[3])
        self.ox -= (e.x - p[2]) / self.s
        self.oy += (e.y - p[3]) / self.s
        p[2], p[3] = e.x, e.y

    def _stage_up(self, e):
        p, self._st_press = self._st_press, None
        self.cv.delete("rubber")
        if not p or not self.st:
            return
        big = abs(e.x - p[0]) > 10 and abs(e.y - p[1]) > 10
        if self.st_tool in ("cad", "cadline"):
            self._cad_up(e, p, big)
            return
        if self.st_tool == "area":
            if p[4]:
                if big:
                    a, b = self.s2w(p[0], p[1]), self.s2w(e.x, e.y)
                    self._st_area0 = None
                    self._st_add_area((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
                return
            q = self.s2w(e.x, e.y)
            if self._st_area0 is None:
                self._st_area0 = q
                self.redraw()
                self.status.config(text="두 번째 모서리를 클릭하세요 (Esc = 취소)")
            else:
                a, self._st_area0 = self._st_area0, None
                if abs(a[0] - q[0]) * self.s > 10 and abs(a[1] - q[1]) * self.s > 10:
                    self._st_add_area((min(a[0], q[0]), min(a[1], q[1]), max(a[0], q[0]), max(a[1], q[1])))
                else:
                    self.redraw()
            return
        if p[4]:
            if self.drag_select.get() and big:
                a, b = self.s2w(p[0], p[1]), self.s2w(e.x, e.y)
                box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                got = [(src, m) for src, g in self._st_pickable() for m in self.st[src] if fully_inside(m, box)]
                if e.state & 0x1:                      # Shift+드래그 = 상자 안 부재 선택 취소
                    self.st_msel = [t for t in self.st_msel if not any(t[1] is o for _s, o in got)]
                else:                                  # 드래그 = 상자 안에 다 들어온 부재를 선택에 더함
                    self.st_msel = self.st_msel + [t for t in got if not any(t[1] is o for _s, o in self.st_msel)]
                self.st_sel = self.st_msel[0] if len(self.st_msel) == 1 else None
                self.redraw()
                self._st_show_sel()
                self.status.config(text=f"{len(self.st_msel)}개 선택 (드래그 = 더하기 · Shift+드래그 = 빼기 · Esc = 해제)"
                                        " — 목록 줄을 끌어 놓거나 오른쪽 클릭 메뉴로 바꾸세요")
                return
            self.redraw()
            return
        self._stage_click(e)

    def _st_hit(self, x, y):
        st = self.st
        tol = 8 / self.s
        lists = [(src, st[src], g) for src, g in self._st_pickable()]
        best, bd = None, tol
        for name, lst, g in lists:
            for m in lst:
                poly = ST.outline(m)
                if point_in_poly(x, y, poly):
                    d = 0.0
                elif m.kind == "column":
                    d = math.dist(m.center, (x, y)) - max(m.b, m.h) / 2
                else:
                    pts = m.polyline()
                    d = min(dist_point_seg(x, y, *pts[i], *pts[i + 1])[0] for i in range(len(pts) - 1)) - m.width / 2
                if g or (self.stage == "horz" and name == "verts" and m.kind != "column"):
                    d += 0.25 * tol          # 같은 자리면 현재 단계 부재가 먼저
                if d < bd:
                    best, bd = (name, m), d
        return best

    def _stage_click(self, e):
        x, y = self.s2w(e.x, e.y)
        hit = self._st_hit(x, y)
        if e.state & 0x4:                      # Ctrl+클릭 = 여러 개 선택에 더하기/빼기
            if hit:
                if any(o is hit[1] for _s, o in self.st_msel):
                    self.st_msel = [t for t in self.st_msel if t[1] is not hit[1]]
                else:
                    self.st_msel = self.st_msel + [hit]
            self.st_sel = self.st_msel[0] if len(self.st_msel) == 1 else None
            self.redraw()
            self._st_show_sel()
            return
        self.st_sel = hit
        self.st_msel = [hit] if hit else []
        self.redraw()
        self._st_show_sel()
        if hit:
            self._st_menu([hit], e)

    def _st_menu(self, targets, e):
        mn = tk.Menu(self.root, tearoff=0)
        if len(targets) == 1:
            src, o = targets[0]
            mn.add_command(label=f"#{o.id} {KIND_KO.get(o.kind, o.kind)} {o.name or ''}  {o.size_text()}", state="disabled")
        else:
            src, o = None, None
            mn.add_command(label=f"선택 {len(targets)}개", state="disabled")
        mn.add_separator()
        one = o.kind if o is not None and src not in ("others", "hothers") else None
        for k in VERT_KINDS:
            mn.add_command(label="→ " + KIND_KO[k], state="disabled" if one == k else "normal",
                           command=lambda k=k: self._st_apply(targets, k))
        if self.stage == "vert":
            mn.add_command(label="→ 수평재 후보 (연회색)", state="disabled" if src == "others" else "normal",
                           command=lambda: self._st_apply(targets, "__gray__"))
        else:
            for k in HORZ_KINDS:
                mn.add_command(label="→ " + KIND_KO[k], state="disabled" if one == k else "normal",
                               command=lambda k=k: self._st_apply(targets, k))
        mn.add_separator()
        mn.add_command(label="삭제", command=lambda: self._st_delete_many(targets))
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()


    # ================================================================ 캐드선 편집 (레이어가 잘못된 선 고치기)
    def stage_cad_tool(self, tool):
        if not self.st:
            return
        tool = None if (tool is None or self.st_tool == tool) else tool
        self.st_tool = tool or "select"
        self._cad_line0 = self._st_area0 = None
        if tool == "cadline" and not getattr(self, "_cad_layer", None):
            self._cad_layer = self.cad_sel[0][0] if self.cad_sel else self._ask_layer("새 선을 넣을 레이어")
            if not self._cad_layer:
                self.st_tool = "select"
        if self.st_tool != "cad":
            self.cad_sel = [] if self.st_tool == "select" else self.cad_sel
        self.cv.config(cursor="tcross" if self.st_tool in ("cad", "cadline") else "")
        self._st_refresh()
        self.redraw()
        if self.st_tool == "cad":
            self.status.config(text="캐드선 선택: 클릭(Ctrl=더하기) · 드래그 상자(Shift=빼기) · 선 하나면 끝점 □ 끌어 수정 · "
                                    "Delete/🗑 = 삭제 · 레이어 변경… · Esc = 끝")
        elif self.st_tool == "cadline":
            self.status.config(text=f"캐드선 그리기 (레이어 {self._cad_layer}): 두 점 클릭 · 끝점에 붙음 · Esc = 끝")

    def _cad_snapshot(self, names):
        out = {}
        for n in names:
            ld = self.sub.layers.get(n)
            if ld is not None:
                out[n] = (list(ld.segments), list(ld.line_segments), list(ld.polygons), list(ld.hatches))
        return out

    def _cad_visible(self):
        x0, y0, x1, y1 = self._view_box()
        for name, ld in self.sub.layers.items():
            if name in self.hidden_layers:
                continue
            for g in ld.segments:
                if max(g.x1, g.x2) < x0 or min(g.x1, g.x2) > x1 or max(g.y1, g.y2) < y0 or min(g.y1, g.y2) > y1:
                    continue
                yield name, g

    def _cad_hit(self, sx, sy):
        x, y = self.s2w(sx, sy)
        tol = 6 / self.s
        best, bd = None, tol
        for name, g in self._cad_visible():
            d, _t = dist_point_seg(x, y, g.x1, g.y1, g.x2, g.y2)
            if d < bd:
                best, bd = (name, g), d
        return best

    def _cad_snap(self, sx, sy, skip=None):
        """화면점 → 도면점, 8px 안의 캐드선 끝점에 붙임."""
        x, y = self.s2w(sx, sy)
        tol = 8 / self.s
        best, bd = (x, y), tol
        for _n, g in self._cad_visible():
            if g is skip:
                continue
            for q in ((g.x1, g.y1), (g.x2, g.y2)):
                d = math.dist(q, (x, y))
                if d < bd:
                    best, bd = q, d
        return best

    @staticmethod
    def _edge_keys(polys):
        keys = set()
        for q in polys:
            n = len(q)
            for i in range(n):
                a = (round(q[i][0], 1), round(q[i][1], 1))
                b = (round(q[(i + 1) % n][0], 1), round(q[(i + 1) % n][1], 1))
                keys.add((a, b)); keys.add((b, a))
        return keys

    @staticmethod
    def _seg_key(g):
        return ((round(g.x1, 1), round(g.y1, 1)), (round(g.x2, 1), round(g.y2, 1)))

    def _cad_take(self, name, segs):
        """레이어에서 segs(+그 선을 변으로 가진 닫힌 도형 전체)를 빼고 (뺀 선, 뺀 도형) 돌려줌."""
        ld = self.sub.layers[name]
        keys = {self._seg_key(g) for g in segs}
        polys = [q for q in ld.polygons + ld.hatches if keys & self._edge_keys([q])]
        ids = {id(g) for g in segs}
        if polys:
            ek = self._edge_keys(polys)
            ids |= {id(g) for g in ld.segments if self._seg_key(g) in ek}
        taken = [g for g in ld.segments if id(g) in ids]
        ld.segments = [g for g in ld.segments if id(g) not in ids]
        ld.line_segments = [g for g in ld.line_segments if id(g) not in ids]
        pid = {id(q) for q in polys}
        hat = [q for q in ld.hatches if id(q) in pid]
        ld.polygons = [q for q in ld.polygons if id(q) not in pid]
        ld.hatches = [q for q in ld.hatches if id(q) not in pid]
        return taken, [q for q in polys if not any(q is h for h in hat)], hat

    def cad_delete(self):
        if not self.st or not self.cad_sel:
            self.status.config(text="지울 캐드선을 먼저 고르세요 (✏ 캐드선 선택).")
            return
        names = {n for n, _g in self.cad_sel}
        self._st_push(cad=self._cad_snapshot(names))
        n = 0
        for name in names:
            taken, _p, _h = self._cad_take(name, [g for nm, g in self.cad_sel if nm == name])
            n += len(taken)
        self.cad_sel = []
        self.redraw()
        self.log(f"캐드선 {n}개 삭제 — 🔄 이 단계 다시 인식 또는 영역 재인식으로 반영 (↶ 되돌리기 가능)")

    def _ask_layer(self, title, cur=None):
        names = sorted(self.sub.layers)
        roles = (self.st or {}).get("roles", {})
        vals = [f"{n}   [{ST_ROLE(roles.get(n, 'ignore'))}]" for n in names]
        w = tk.Toplevel(self.root)
        w.title(title)
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=12)
        f.pack()
        ttk.Label(f, text="레이어 (오른쪽 [ ] = 역할)").pack(anchor="w")
        v = tk.StringVar(value=vals[names.index(cur)] if cur in names else (vals[0] if vals else ""))
        cb = ttk.Combobox(f, textvariable=v, values=vals, width=48, state="readonly")
        cb.pack(pady=4)
        out = {"r": None}

        def ok():
            out["r"] = names[vals.index(v.get())] if v.get() in vals else None
            w.destroy()
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="취소", command=w.destroy).pack(side="right")
        ttk.Button(b, text="확인", style="Accent.TButton", command=ok).pack(side="right", padx=6)
        w.grab_set()
        self.root.wait_window(w)
        return out["r"]

    def cad_relayer(self):
        if not self.st or not self.cad_sel:
            self.status.config(text="레이어를 바꿀 캐드선을 먼저 고르세요 (✏ 캐드선 선택).")
            return
        tgt = self._ask_layer(f"캐드선 {len(self.cad_sel)}개 → 레이어 변경", self.cad_sel[0][0])
        if not tgt:
            return
        from cad_analysis.common.model import Segment
        names = {n for n, _g in self.cad_sel} | {tgt}
        self._st_push(cad=self._cad_snapshot(names))
        dst = self.sub.layers[tgt]
        moved = []
        for name in {n for n, _g in self.cad_sel}:
            if name == tgt:
                continue
            taken, polys, hats = self._cad_take(name, [g for nm, g in self.cad_sel if nm == name])
            for g in taken:
                ng = Segment(g.x1, g.y1, g.x2, g.y2, tgt)
                dst.segments.append(ng)
                dst.line_segments.append(ng)
                moved.append((tgt, ng))
            dst.polygons += polys
            dst.hatches += hats
        self.cad_sel = moved
        self._cad_layer = tgt
        self.redraw()
        role = ST_ROLE(self.st["roles"].get(tgt, "ignore"))
        self.log(f"캐드선 {len(moved)}개 → 레이어 {tgt} [{role}] — 🔄 이 단계 다시 인식으로 반영")

    def _cad_add(self, p, q):
        from cad_analysis.common.model import Segment
        name = self._cad_layer
        if not name or math.dist(p, q) < 1:
            return
        self._st_push(cad=self._cad_snapshot({name}))
        g = Segment(p[0], p[1], q[0], q[1], name)
        ld = self.sub.layers[name]
        ld.segments.append(g)
        ld.line_segments.append(g)
        self.cad_sel = [(name, g)]
        self.redraw()
        self.log(f"캐드선 추가 (레이어 {name}, 길이 {math.dist(p, q):,.0f})")

    def _cad_grip_hit(self, sx, sy):
        if len(self.cad_sel) != 1:
            return None
        name, g = self.cad_sel[0]
        for k, q in ((1, (g.x1, g.y1)), (2, (g.x2, g.y2))):
            gx, gy = self.w2s(*q)
            if max(abs(gx - sx), abs(gy - sy)) <= 7:
                return {"name": name, "seg": g, "end": k, "pushed": False}
        return None

    def _cad_grip_move(self, e):
        gp = self._cad_grip
        if not gp["pushed"]:
            self._st_push(cad=self._cad_snapshot({gp["name"]}))
            gp["pushed"] = True
        q = self._cad_snap(e.x, e.y, skip=gp["seg"])
        gp["to"] = q
        self.cv.delete("cadrub")
        g = gp["seg"]
        a = (g.x2, g.y2) if gp["end"] == 1 else (g.x1, g.y1)
        self.cv.create_line(*self.w2s(*a), *self.w2s(*q), fill="#db2777", width=3, dash=(4, 2), tags="cadrub")

    def _cad_grip_commit(self):
        from cad_analysis.common.model import Segment
        gp, self._cad_grip = self._cad_grip, None
        self.cv.delete("cadrub")
        if not gp or "to" not in gp:
            return
        g, ld = gp["seg"], self.sub.layers[gp["name"]]
        old = ((g.x1, g.y1), (g.x2, g.y2))
        new = (gp["to"], old[1]) if gp["end"] == 1 else (old[0], gp["to"])
        ng = Segment(new[0][0], new[0][1], new[1][0], new[1][1], g.layer)
        ld.segments = [ng if x is g else x for x in ld.segments]
        ld.line_segments = [ng if x is g else x for x in ld.line_segments]
        moved_pt = old[0] if gp["end"] == 1 else old[1]
        for lst in ("polygons", "hatches"):         # 닫힌 도형의 같은 꼭짓점도 함께 이동
            out = []
            for q in getattr(ld, lst):
                if any(math.dist(v, moved_pt) < 0.5 for v in q):
                    q = [gp["to"] if math.dist(v, moved_pt) < 0.5 else v for v in q]
                out.append(q)
            setattr(ld, lst, out)
        self.cad_sel = [(gp["name"], ng)]
        self.redraw()
        self.log("캐드선 끝점 이동 — 🔄 다시 인식으로 반영")

    def _cad_up(self, e, p, big):
        if self.st_tool == "cadline":
            if p[4]:
                self.redraw()
                return
            q = self._cad_snap(e.x, e.y)
            if self._cad_line0 is None:
                self._cad_line0 = q
                self.redraw()
            else:
                a, self._cad_line0 = self._cad_line0, None
                self._cad_add(a, q)
            return
        if self._cad_grip:
            self._cad_grip_commit()
            return
        if p[4] and big:
            a, b = self.s2w(p[0], p[1]), self.s2w(e.x, e.y)
            bx = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            got = [(n, g) for n, g in self._cad_visible()
                   if bx[0] <= min(g.x1, g.x2) and max(g.x1, g.x2) <= bx[2]
                   and bx[1] <= min(g.y1, g.y2) and max(g.y1, g.y2) <= bx[3]]
            if e.state & 0x1:
                gone = {id(g) for _n, g in got}
                self.cad_sel = [t for t in self.cad_sel if id(t[1]) not in gone]
            else:
                have = {id(g) for _n, g in self.cad_sel}
                self.cad_sel += [t for t in got if id(t[1]) not in have]
            self.redraw()
            self.status.config(text=f"캐드선 {len(self.cad_sel)}개 선택 — 🗑 삭제 / 레이어 변경… / Esc")
            return
        if p[4]:
            self.redraw()
            return
        hit = self._cad_hit(e.x, e.y)
        if e.state & 0x4:
            if hit:
                if any(t[1] is hit[1] for t in self.cad_sel):
                    self.cad_sel = [t for t in self.cad_sel if t[1] is not hit[1]]
                else:
                    self.cad_sel.append(hit)
        else:
            self.cad_sel = [hit] if hit else []
        self.redraw()
        if hit:
            g = hit[1]
            self.status.config(text=f"캐드선: 레이어 {hit[0]} [{ST_ROLE(self.st['roles'].get(hit[0], 'ignore'))}] · "
                                    f"길이 {g.length:,.0f} — 선택 {len(self.cad_sel)}개")

    def _cad_draw_sel(self):
        cv = self.cv
        for _n, g in self.cad_sel[:5000]:
            cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#db2777", width=3)
        if len(self.cad_sel) == 1 and self.st_tool == "cad":
            g = self.cad_sel[0][1]
            for q in ((g.x1, g.y1), (g.x2, g.y2)):
                x, y = self.w2s(*q)
                cv.create_rectangle(x - 5, y - 5, x + 5, y + 5, fill="#db2777", outline="white")
        if self._cad_line0:
            x, y = self.w2s(*self._cad_line0)
            cv.create_oval(x - 5, y - 5, x + 5, y + 5, outline="#db2777", width=2)
            cv.create_text(x + 8, y + 8, anchor="nw", text="두 번째 점 클릭", fill="#db2777", font=(FAM, 9, "bold"))

    def stage_layer_roles(self):
        """단계 중에 레이어 역할 고치기 → 🔄 다시 인식."""
        if not self.st:
            return
        from cad_analysis.ui.dialogs import LayerDialog
        roles = {k: (v, "저장됨") for k, v in self.st["roles"].items()}
        sub = self.sub

        def ok(new, edited):
            self.st["roles"] = dict(new)
            self._roles = {k: (v, "수정" if k in edited else "저장됨") for k, v in new.items()}
            self._roles_ok = True
            if edited:
                self.cfg.setdefault(self._mem_key("struct"), {}).update(edited)
                self._save_cfg()
            self.log("레이어 역할 변경 — 🔄 이 단계 다시 인식으로 반영")
        LayerDialog(self.root, sub.layer_summaries(), roles, ok, ok_text="✔ 역할 저장",
                    on_analyze=lambda dlg: self._layer_analyze(sub, dlg, "struct"), hidden=self.hidden_layers,
                    on_vis=lambda _h: self.redraw(), title="레이어 역할 (단계 인식 중)")

    def stage_redo(self):
        """고친 캐드선·레이어 역할로 지금 단계를 다시 인식."""
        if not self.st or self.busy:
            return
        if self.stage == "vert":
            if not messagebox.askyesno("다시 인식", "① 수직재를 고친 캐드선·레이어 역할로 다시 인식합니다.\n"
                                                    "(이 단계에서 손으로 바꾼 부재는 새로 인식한 것으로 바뀝니다)",
                                       parent=self.root):
                return
            self.stage_start(dict(self.st["roles"]))
        else:
            self._stage_horizontal()

    # ================================================================ opening drawings (구조도면 분석 › 도면)
    def open_dxf(self):
        if self.busy or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self.root, title="구조평면도 DXF 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("DXF / DWG", "*.dxf *.dwg"), ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        self._pre_bg = None
        self.set_style("dxf")
        self.load_path(path)

    def open_blank(self):
        self._ensure_2d()
        self.new_field_sheet(mode="blank", struct=True)

    def open_pdf(self):
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import pdf_vector as PV
        if not PV.available() and not self._offer_install("pdfminer.six", "PDF 벡터 선 읽기"):
            pass                                      # 설치 안 하면 그림(스캔)으로만 인식
        ok, why = PD.available()
        if not ok and not self._offer_install("pypdfium2", "PDF 쪽 그림 만들기"):
            messagebox.showwarning("PDF", why, parent=self.root)
        path = filedialog.askopenfilename(parent=self.root, title="구조평면도 PDF 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("PDF 도면", "*.pdf"), ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        try:
            sizes = PD.page_sizes(path) if ok else []
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", str(e), parent=self.root)
            return
        SourceDialog(self.root, "PDF 도면 열기", self._open_pdf_go, pdf_sizes=sizes, path=path)

    def _open_pdf_go(self, o):
        from cad_analysis.recog import pdf_vector as PV
        path, page, scale, how = o["path"], o["page"], o["scale"], o["how"]
        self._pdf_page, self._pdf_scale = page, scale
        if how in ("auto", "vector") and not PV.available():
            if how == "vector":
                messagebox.showwarning("PDF", PV.MISSING_MSG, parent=self.root)
                return
            self.log("PDF 벡터 읽기 모듈(pdfminer.six)이 없어 그림으로 인식합니다 — " + PV.MISSING_HINT)

        def work():
            dd = None
            if how in ("auto", "vector") and PV.available():
                dd, info = PV.load_pdf_vector(path, page, scale, log=self.log,
                                              min_paths=1 if how == "vector" else 200)
                if dd is not None:
                    return dd, None, "pdf"
                self.log("벡터 선이 거의 없는 PDF(스캔본) → 그림으로 인식합니다.")
            return self._pdf_raster(path, page, scale)

        def done(r):
            dd, bg, style = r
            self._after_source(dd, bg, style)
        self._run_bg(work, done, "PDF 읽는 중…")

    def _offer_install(self, pkg, what):
        """모듈이 없을 때 — 소스로 실행 중이면 지금 pip 설치를 제안 (설치 파일 버전엔 들어 있음) → 설치됐으면 True"""
        import sys
        import importlib
        if getattr(sys, "frozen", False):
            messagebox.showwarning("PDF", f"{what} 모듈({pkg})이 이 설치본에 없습니다 — 최신 설치 파일로 다시 설치하세요.",
                                   parent=self.root)
            return False
        if not messagebox.askyesno("PDF", f"{what}에 필요한 모듈 '{pkg}' 이(가) 설치되어 있지 않습니다.\n"
                                          f"지금 설치할까요? (pip install {pkg})", parent=self.root):
            return False
        import subprocess
        self.status.config(text=f"{pkg} 설치 중… (잠시 기다리세요)")
        self.root.update_idletasks()
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", pkg], capture_output=True, text=True, timeout=600)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", f"설치 실패: {e}\n명령 프롬프트에서: pip install {pkg}", parent=self.root)
            return False
        if r.returncode != 0:
            self.log((r.stdout or "")[-800:] + (r.stderr or "")[-800:])
            messagebox.showerror("PDF", f"설치 실패 — 명령 프롬프트에서 직접: pip install {pkg}", parent=self.root)
            return False
        importlib.invalidate_caches()
        self.log(f"{pkg} 설치 완료")
        self.status.config(text=f"{pkg} 설치 완료")
        return True

    def _pdf_raster(self, path, page, scale):
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import photo_plan as PP
        import cv2
        import numpy as np
        ok, why = PP.available()
        if not ok:
            raise RuntimeError(why)
        pil, mm_px = PD.render(path, page, 5000)
        k = mm_px * float(scale)
        flat = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        h, w = flat.shape[:2]
        texts = PD.pdf_texts(path, page, h, mm_px)
        if len(texts) < 3 and PP.ocr_available():
            texts = PP.ocr_texts(flat, log=self.log)
        layers, ext = PP.vectorize(flat, k, texts, log=self.log)
        dd = PP.to_drawing(layers, ext, path)
        png, _w, _h = SH.store_image(None, img=pil)
        return dd, (png, ext), "jpg"

    def open_photo(self):
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.recog import photo_plan as PP
        ok, why = PP.available()
        if not ok:
            messagebox.showerror("사진 열기", why + "\n\n터미널에서:  pip install -r requirements.txt", parent=self.root)
            return
        path = filedialog.askopenfilename(parent=self.root, title="도면 사진·스캔 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("도면 사진·이미지", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                                                     ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        SourceDialog(self.root, "도면 사진 열기", lambda o: self._open_photo_go(path, o), photo=True, path=path)

    def _open_photo_go(self, path, o):
        from cad_analysis.recog import photo_plan as PP
        try:
            img = PP.read_image(path)
            corners = PP.detect_corners(img) if o.get("warp") else None
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("사진 열기", str(e), parent=self.root)
            return

        def go(pts):
            def work():
                import cv2
                from PIL import Image
                if pts:
                    flat = PP.warp(img, pts)
                    k = PP.paper_k(pts, o["paper"], o["scale"])
                else:
                    flat = img
                    k = PP.mm_per_px(flat.shape[1], o["paper"], o["scale"], flat.shape[1] >= flat.shape[0])
                texts = PP.ocr_texts(flat, log=self.log) if PP.ocr_available() else []
                layers, ext = PP.vectorize(flat, k, texts, log=self.log)
                dd = PP.to_drawing(layers, ext, path)
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                png, _w, _h = SH.store_image(None, img=pil)
                return dd, (png, ext), "jpg"

            def done(r):
                self._after_source(*r)
            self._run_bg(work, done, "사진 도면 선 찾는 중…")
        if corners is not None:
            from PIL import Image
            import cv2
            pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            from cad_analysis.ui.dialogs import CornerDialog
            CornerDialog(self.root, pil, corners, go)
        else:
            go(None)

    def _after_source(self, dd, bg, style):
        """PDF/사진 → DrawingData 준비 완료 → 미리보기(영역 선택)."""
        self._stage_close()
        self._pre_bg = bg
        self.set_style(style)
        self.dd, self.plans = dd, detect_plans(dd) if style != "jpg" else []
        self.res, self.members, self.sel = None, [], None
        self.db_id, self.db_name = None, ""
        self.region, self.region_label, self.sub = None, "", None
        self.undo_stack.clear(); self.redo_stack.clear()
        self._set_dirty(False)
        self._fill_tree(); self._show_info(None)
        self.mode = "preview"
        if len(self.plans) <= 1:
            self.select_region(self.plans[0] if self.plans else dd.extents, "평면 1" if self.plans else "도면 전체",
                               quiet=True)
        self.fit()
        self.rb.select(self.tabs["struct"])
        self.log(f"{ST.STYLE_KO[style]} 준비 — 평면 {max(1, len(self.plans))}개. 영역 확인 후 ▶ 분석 시작 "
                 "(레이어 파악 → ① 수직재 → ② 수평재 → ③ 노드·중심선)")

    # ================================================================ 부재네임 수정
    def name_editor(self):
        if not self.res:
            messagebox.showinfo("부재네임 수정", "먼저 분석을 끝내세요 (③ 노드·중심선 생성 후).", parent=self.root)
            return
        NameDialog(self.root, self)


def ST_ROLE(r):
    from cad_analysis.common.model import role_ko
    return role_ko(r)


def fully_inside(m, box):
    """부재 외곽이 상자 안에 다 들어왔는지 (드래그 선택)."""
    return all(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in ST.outline(m))


def _overlap(a, b):
    """두 부재가 거의 같은 자리인지 (영역 재인식 때 연회색 후보 정리용)."""
    pa, pb = ST.outline(a), ST.outline(b)
    ca, cb = ST.mid(a), ST.mid(b)
    return point_in_poly(ca[0], ca[1], pb) or point_in_poly(cb[0], cb[1], pa)


# ============================================================================
class SourceDialog(tk.Toplevel):
    """PDF(쪽·축척·방식) / 사진(용지·축척·모서리 맞춤) 열기 옵션."""
    SCALES = ("50", "100", "150", "200", "250", "300", "400", "500", "600")
    PAPERS = ("A0", "A1", "A2", "A3", "A4")

    def __init__(self, master, title, on_ok, pdf_sizes=None, photo=False, path=""):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.on_ok, self.path, self.photo = on_ok, path, photo
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both")
        ttk.Label(f, text=os.path.basename(path), font=TH.FONT_B).grid(row=0, column=0, columnspan=3, sticky="w")
        r = 1
        self.page = tk.IntVar(value=1)
        if pdf_sizes:
            from cad_analysis.recog import pdf_plan as PD
            ttk.Label(f, text="쪽").grid(row=r, column=0, sticky="w", pady=4)
            ttk.Spinbox(f, from_=1, to=max(1, len(pdf_sizes)), textvariable=self.page, width=6,
                        command=self._paper).grid(row=r, column=1, sticky="w")
            self.paper_lbl = ttk.Label(f, text="", foreground=TH.MUTED)
            self.paper_lbl.grid(row=r, column=2, sticky="w", padx=6)
            self.sizes = pdf_sizes
            self._pdname = PD.paper_name
            r += 1
        self.paper = tk.StringVar(value="A3")
        if photo:
            ttk.Label(f, text="용지").grid(row=r, column=0, sticky="w", pady=4)
            ttk.Combobox(f, textvariable=self.paper, values=self.PAPERS, width=6, state="readonly").grid(
                row=r, column=1, sticky="w")
            r += 1
        ttk.Label(f, text="축척 1/").grid(row=r, column=0, sticky="w", pady=4)
        self.scale = tk.StringVar(value="200" if photo else "100")
        ttk.Combobox(f, textvariable=self.scale, values=self.SCALES, width=6).grid(row=r, column=1, sticky="w")
        ttk.Label(f, text="(도면에 적힌 축척)", foreground=TH.MUTED).grid(row=r, column=2, sticky="w", padx=6)
        r += 1
        self.how = tk.StringVar(value="auto")
        self.warp = tk.BooleanVar(value=True)
        if pdf_sizes is not None and not photo:
            ttk.Label(f, text="인식 방식").grid(row=r, column=0, sticky="nw", pady=4)
            hf = ttk.Frame(f)
            hf.grid(row=r, column=1, columnspan=2, sticky="w")
            for v, t in (("auto", "자동 (CAD PDF는 벡터 선, 스캔본은 그림)"), ("vector", "벡터 선만"),
                         ("raster", "그림(래스터)으로 — 사진처럼")):
                ttk.Radiobutton(hf, text=t, value=v, variable=self.how).pack(anchor="w")
            r += 1
        if photo:
            ttk.Checkbutton(f, text="네 모서리 맞추기 (비스듬히 찍은 사진)", variable=self.warp).grid(
                row=r, column=0, columnspan=3, sticky="w", pady=4)
            r += 1
        b = ttk.Frame(f)
        b.grid(row=r, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right")
        ttk.Button(b, text="열기", style="Accent.TButton", command=self._ok).pack(side="right", padx=6)
        if pdf_sizes:
            self._paper()
        self.grab_set()

    def _paper(self):
        try:
            w, h = self.sizes[max(0, int(self.page.get()) - 1)]
            self.paper_lbl.config(text=f"용지 {self._pdname(w, h)} ({w:.0f}×{h:.0f}mm)")
        except (ValueError, IndexError, tk.TclError, AttributeError):
            pass

    def _ok(self):
        try:
            sc = float(self.scale.get())
            pg = max(0, int(self.page.get()) - 1)
        except (ValueError, tk.TclError):
            messagebox.showerror("열기", "축척/쪽에 숫자를 넣으세요.", parent=self)
            return
        o = {"path": self.path, "page": pg, "scale": sc, "how": self.how.get(), "paper": self.paper.get(),
             "warp": self.warp.get()}
        self.destroy()
        self.on_ok(o)


# ============================================================================
class NameDialog(tk.Toplevel):
    """부재네임 수정 — 같은 이름·크기 묶음 단위로 이름 바꾸기, 찾아 바꾸기, 슬래브 이름."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title("부재네임 수정")
        self.geometry("620x560")
        self.transient(master)
        f = ttk.Frame(self, padding=8)
        f.pack(fill="both", expand=True)
        fr = ttk.LabelFrame(f, text="찾아 바꾸기 (부재명 일부)", padding=6)
        fr.pack(fill="x")
        self.find = tk.StringVar()
        self.repl = tk.StringVar()
        ttk.Label(fr, text="찾기").pack(side="left")
        ttk.Entry(fr, textvariable=self.find, width=10).pack(side="left", padx=4)
        ttk.Label(fr, text="→ 바꾸기").pack(side="left")
        ttk.Entry(fr, textvariable=self.repl, width=10).pack(side="left", padx=4)
        ttk.Button(fr, text="모두 바꾸기", command=self._replace).pack(side="left", padx=6)
        self.tv = ttk.Treeview(f, columns=("name", "size", "n"), show="tree headings", selectmode="extended")
        for c, t, w in (("#0", "종류", 110), ("name", "부재명", 160), ("size", "크기", 140), ("n", "개수", 60)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="w" if c in ("#0", "name") else "center")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="top", fill="both", expand=True, pady=6)
        bot = ttk.Frame(f)
        bot.pack(fill="x")
        ttk.Label(bot, text="새 이름").pack(side="left")
        self.new = tk.StringVar()
        e = ttk.Entry(bot, textvariable=self.new, width=14)
        e.pack(side="left", padx=4)
        e.bind("<Return>", lambda _e: self._apply())
        ttk.Button(bot, text="✔ 선택 묶음에 적용", style="Accent.TButton", command=self._apply).pack(side="left")
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="right")
        ttk.Label(f, text="같은 종류·이름·크기 부재가 한 줄로 묶여 있습니다. 여러 줄 선택(Ctrl/Shift) 후 새 이름 → 적용. "
                          "Ctrl+Z 로 되돌리기.", font=(FAM, 8), foreground=TH.MUTED, wraplength=590).pack(anchor="w", pady=(6, 0))
        self.tv.bind("<<TreeviewSelect>>", self._pick)
        self._fill()

    def _groups(self):
        g = {}
        for m in self.app.res.members:
            g.setdefault((m.kind, m.name, m.size_text()), []).append(m)
        return g

    def _fill(self):
        tv = self.tv
        tv.delete(*tv.get_children())
        self._map = {}
        order = {k: i for i, k in enumerate(("column", "girder", "beam", "wall", "masonry"))}
        for i, ((kind, name, size), ms) in enumerate(sorted(self._groups().items(),
                                                            key=lambda kv: (order.get(kv[0][0], 9), kv[0][1] == "",
                                                                            kv[0][1], kv[0][2]))):
            iid = f"g{i}"
            self._map[iid] = ms
            tv.insert("", "end", iid=iid, text=KIND_KO.get(kind, kind), values=(name or "(미표기)", size, len(ms)))
        sl = getattr(self.app.res, "slabs", []) or []
        sg = {}
        for s in sl:
            sg.setdefault(s.get("name", ""), []).append(s)
        for i, (name, ss) in enumerate(sorted(sg.items(), key=lambda kv: (kv[0] == "", kv[0]))):
            iid = f"s{i}"
            self._map[iid] = ss
            tv.insert("", "end", iid=iid, text="슬래브", values=(name or "(미표기)", f"{sum(s['area'] for s in ss):.1f}㎡",
                                                             len(ss)))

    def _pick(self, _e=None):
        sel = self.tv.selection()
        if len(sel) == 1:
            v = self.tv.item(sel[0], "values")[0]
            self.new.set("" if v == "(미표기)" else v)

    def _apply(self):
        sel = self.tv.selection()
        nm = self.new.get().strip()
        if not sel:
            return
        app = self.app
        app._push_undo()
        n = 0
        from cad_analysis.common.model import SRC_USER
        for iid in sel:
            for o in self._map.get(iid, []):
                if isinstance(o, dict):
                    o["name"], o["src"] = nm, "user"
                else:
                    o.name, o.name_source = nm, SRC_USER
                    if not nm:
                        o.notes.append("이름 지움 (사용자)")
                n += 1
        app.log(f"부재네임 수정: {n}개 → '{nm or '(미표기)'}'")
        app._after_edit()
        self._fill()

    def _replace(self):
        a, b = self.find.get(), self.repl.get()
        if not a:
            return
        app = self.app
        targets = [m for m in app.res.members if a in (m.name or "")]
        slabs = [s for s in (getattr(app.res, "slabs", []) or []) if a in (s.get("name") or "")]
        if not targets and not slabs:
            messagebox.showinfo("찾아 바꾸기", f"'{a}' 가 들어간 부재명이 없습니다.", parent=self)
            return
        app._push_undo()
        from cad_analysis.common.model import SRC_USER
        for m in targets:
            m.name, m.name_source = m.name.replace(a, b), SRC_USER
        for s in slabs:
            s["name"], s["src"] = s["name"].replace(a, b), "user"
        app.log(f"찾아 바꾸기 '{a}'→'{b}': {len(targets) + len(slabs)}개")
        app._after_edit()
        self._fill()
