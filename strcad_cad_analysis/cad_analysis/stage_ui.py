"""구조도면 분석 — 단계 인식 화면 (CadAnalysisApp 에 섞어 쓰는 Mixin)

  ① 수직재  기둥·벽·조적 확인 → 회색(수평재 후보) 클릭 = 수직재로 변경, 드래그 = 재인식 영역 (영역마다 종류 선택)
  ② 수평재  확정한 수직재 기준으로 거더·보·슬래브 재인식 → 같은 방법으로 확인
  ③ 다음    노드(절점)·중심선 생성 → 일반 결과 화면

파일 열기 (구조도면 분석 › 도면): 빈 도면 / DXF / PDF(벡터 우선, 스캔은 그림) / 사진
"""
from __future__ import annotations

import copy
import math
import os
import types
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from . import staged as ST
from . import theme as TH
from . import sheets as SH
from .geometry import point_in_poly, dist_point_seg
from .model import KIND_KO, VERT_KINDS, HORZ_KINDS, CoordSystem
from .region import detect_plans

FAM = TH.FAM
ST_COL = {"column": "#d62828", "wall": "#374151", "masonry": "#b45309", "girder": "#1d4ed8", "beam": "#15803d"}
ST_FILL = {"column": "#f8b4b4", "wall": "#9ca3af", "masonry": "#f3c58f", "girder": "#bfd3fb", "beam": "#bbe5c8"}
GRAY, GRAY_F = "#a3a8b0", "#e5e7eb"
AREA_KINDS = {"vert": (("column", "기둥"), ("wall", "벽"), ("masonry", "조적")),
              "horz": (("girder", "큰보"), ("beam", "작은보"), ("slab", "슬래브"))}
STAGE_HELP = {
    "vert": "색 = 수직재(기둥 빨강·벽 회색·조적 갈색), 연회색 = 수평재로 인식된 것. 부재 클릭 = 종류 변경/삭제\n"
            "드래그 = 재인식 영역 → 영역마다 기둥/벽/조적 체크(여러 개) → 🔄 재인식 · 이동 = 가운데/오른쪽 드래그",
    "horz": "거더(파랑)·보(초록)·슬래브(노랑 칸), 연회색 = 수직재(지점). 클릭 = 종류 변경 · 칸 클릭 = 슬래브 이름\n"
            "드래그 = 재인식 영역(큰보/작은보/슬래브) → 🔄 재인식 · 다 맞으면 [다음 ▶] = 노드·중심선",
}


class StageMixin:
    # ================================================================ state
    def _stage_init(self):
        self.stage = None             # None / "vert" / "horz"
        self.st = None                # dict: base, verts, others, horz, hothers, slabs, items, roles, style, areas
        self.st_sel = None            # (list_name, obj)
        self.st_undo = []
        self.st_show_gray = tk.BooleanVar(value=True)
        self.st_show_bg = tk.BooleanVar(value=True)
        self.st_all_layers = tk.BooleanVar(value=False)
        self.src_style = tk.StringVar(value=ST.STYLE_KO["dxf"])
        self._pre_bg = None           # (png, rect) 래스터 원본 그림 (미리보기·결과 배경)
        self._st_press = None
        self._st_last_kinds = {"vert": {"column"}, "horz": {"girder", "beam"}}

    def style_key(self):
        v = self.src_style.get()
        return next((k for k, t in ST.STYLE_KO.items() if t == v), "dxf")

    def set_style(self, key):
        self.src_style.set(ST.STYLE_KO.get(key, ST.STYLE_KO["dxf"]))

    # ================================================================ panel
    def _build_stage_panel(self, parent):
        box = ttk.Frame(parent)
        self.stage_box = box
        hd = tk.Frame(box, bg=TH.NAVY)
        hd.pack(fill="x")
        tk.Label(hd, text="구조도면 단계 인식", bg=TH.NAVY, fg="white", font=(FAM, 12, "bold")).pack(
            side="left", padx=10, pady=6)
        self.st_style_lbl = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.ORANGE, font=(FAM, 9, "bold"))
        self.st_style_lbl.pack(side="right", padx=10)
        nav = ttk.Frame(box, padding=(6, 8))
        nav.pack(fill="x", side="bottom")
        self.st_back_btn = ttk.Button(nav, text="◀ 이전", command=self.stage_back)
        self.st_back_btn.pack(side="left")
        ttk.Button(nav, text="↶ 되돌리기", command=self._stage_undo).pack(side="left", padx=4)
        self.st_next_btn = ttk.Button(nav, text="수평재 인식 ▶", style="Accent.TButton", command=self.stage_next)
        self.st_next_btn.pack(side="right")
        ttk.Separator(box).pack(fill="x", side="bottom")
        steps = tk.Frame(box, bg=TH.PANEL)
        steps.pack(fill="x", pady=(6, 2), padx=6)
        self.st_step_lbls = []
        for i, t in enumerate(("① 수직재", "② 수평재", "③ 노드·중심선")):
            lb = tk.Label(steps, text=t, bg=TH.PANEL, fg=TH.MUTED, font=(FAM, 10, "bold"), padx=8, pady=4)
            lb.pack(side="left", padx=2)
            self.st_step_lbls.append(lb)
            if i < 2:
                tk.Label(steps, text="›", bg=TH.PANEL, fg=TH.MUTED).pack(side="left")
        self.st_help = ttk.Label(box, text="", font=(FAM, 8), foreground="#4B5563", wraplength=410, justify="left")
        self.st_help.pack(fill="x", padx=8, pady=(4, 2))
        cnt = ttk.LabelFrame(box, text="인식 결과", padding=6)
        cnt.pack(fill="x", padx=6, pady=4)
        self.st_cnt = ttk.Label(cnt, text="", font=(FAM, 10, "bold"))
        self.st_cnt.pack(anchor="w")
        opt = ttk.Frame(cnt)
        opt.pack(anchor="w", pady=(4, 0))
        ttk.Checkbutton(opt, text="연회색 후보 표시", variable=self.st_show_gray, command=self.redraw).pack(side="left")
        ttk.Checkbutton(opt, text="원도면선", variable=self.st_show_bg, command=self.redraw).pack(side="left", padx=8)

        ar = ttk.LabelFrame(box, text="영역 재인식 (도면에서 드래그 → 영역 추가)", padding=6)
        ar.pack(fill="x", padx=6, pady=4)
        self.st_area_tv = ttk.Treeview(ar, columns=("k0", "k1", "k2", "size"), show="tree headings", height=3,
                                       selectmode="browse")
        self.st_area_tv.heading("#0", text="영역")
        self.st_area_tv.column("#0", width=70)
        for c in ("k0", "k1", "k2"):
            self.st_area_tv.column(c, width=62, anchor="center")
        self.st_area_tv.heading("size", text="크기(m)")
        self.st_area_tv.column("size", width=96, anchor="center")
        self.st_area_tv.pack(fill="both", expand=True)
        self.st_area_tv.bind("<ButtonRelease-1>", self._st_area_click)
        ttk.Label(ar, text="칸을 눌러 ☑/☐ 전환 (한 영역에 여러 종류 가능)", font=(FAM, 8), foreground=TH.MUTED).pack(anchor="w")
        b = ttk.Frame(ar)
        b.pack(fill="x", pady=(4, 0))
        ttk.Button(b, text="🔄 재인식", style="Accent.TButton", command=self.stage_rerecognize).pack(side="left")
        ttk.Button(b, text="선택 영역 삭제", command=self._st_area_del).pack(side="left", padx=4)
        ttk.Button(b, text="모두 지우기", command=self._st_area_clear).pack(side="left")
        ttk.Checkbutton(ar, text="무시 레이어 선까지 포함 (레이어가 엉망일 때)", variable=self.st_all_layers).pack(anchor="w",
                                                                                                pady=(4, 0))

        sel = ttk.LabelFrame(box, text="선택", padding=6)
        sel.pack(fill="x", padx=6, pady=4)
        self.st_sel_lbl = ttk.Label(sel, text="-", font=(FAM, 9), wraplength=400, justify="left")
        self.st_sel_lbl.pack(anchor="w")

        return box

    def _st_show_panel(self, on=True):
        if on:
            for w in (self.info_box, getattr(self, "sv_box", None), getattr(self, "sched_box", None)):
                if w is not None and w.winfo_ismapped():
                    w.pack_forget()
            if hasattr(self, "sv_strip") and self.sv_strip.winfo_ismapped():
                self.sv_strip.pack_forget()
            if not self.stage_box.winfo_ismapped():
                self.stage_box.pack(fill="both", expand=True)
        else:
            if self.stage_box.winfo_ismapped():
                self.stage_box.pack_forget()
            if not self.info_box.winfo_ismapped():
                self.info_box.pack(fill="both", expand=True)

    def _st_refresh(self):
        if not self.st:
            return
        stg = self.stage
        for i, lb in enumerate(self.st_step_lbls):
            cur = (i == 0 and stg == "vert") or (i == 1 and stg == "horz")
            done = i == 0 and stg == "horz"
            lb.config(bg=TH.ORANGE if cur else (TH.OK if done else TH.PANEL),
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
                                    f" · 슬래브 {len(self.st['slabs'])}    (수직재 {len(v)})")
            self.st_next_btn.config(text="다음 ▶ 노드·중심선 생성")
            self.st_back_btn.config(text="◀ 수직재로")
        kinds = AREA_KINDS[stg]
        for i, (_k, t) in enumerate(kinds):
            self.st_area_tv.heading(f"k{i}", text=t)
        self._st_fill_areas()
        self._st_show_sel()

    def _st_fill_areas(self):
        tv = self.st_area_tv
        sel = tv.selection()
        tv.delete(*tv.get_children())
        kinds = AREA_KINDS[self.stage]
        for i, a in enumerate(self.st["areas"]):
            x0, y0, x1, y1 = a["rect"]
            vals = ["☑" if k in a["kinds"] else "☐" for k, _t in kinds]
            tv.insert("", "end", iid=str(i), text=f"영역 {i + 1}",
                      values=(*vals, f"{(x1 - x0) / 1000:.1f}×{(y1 - y0) / 1000:.1f}"))
        if sel and tv.exists(sel[0]):
            tv.selection_set(sel[0])

    def _st_area_click(self, e):
        tv = self.st_area_tv
        iid = tv.identify_row(e.y)
        col = tv.identify_column(e.x)
        if not iid:
            return
        tv.selection_set(iid)
        a = self.st["areas"][int(iid)]
        if col in ("#1", "#2", "#3"):
            k = AREA_KINDS[self.stage][int(col[1:]) - 1][0]
            a["kinds"] ^= {k}
            self._st_last_kinds[self.stage] = set(a["kinds"])
            self._st_fill_areas()
        self.redraw()

    def _st_area_del(self):
        sel = self.st_area_tv.selection()
        if sel:
            del self.st["areas"][int(sel[0])]
            self._st_fill_areas()
            self.redraw()

    def _st_area_clear(self):
        if self.st:
            self.st["areas"] = []
            self._st_fill_areas()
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

        def work():
            return ST.vertical(sub, roles, ctx["style"], ctx["client"], ctx["infer"], log=self.log)

        def done(r):
            base, verts, others, items = r
            base.region = self.region
            base.source_file = self.dd.path if self.dd else sub.path
            base.kind = "struct"
            base.src_type = ctx["style"]
            self.st = {"base": base, "verts": verts, "others": others, "horz": [], "hothers": [], "slabs": [],
                       "items": items, "roles": dict(roles), "style": ctx["style"], "areas": [],
                       "next": max([m.id for m in verts + others] + [0]) + 1}
            self.st_undo = []
            self.st_sel = None
            self.stage = "vert"
            self.mode = "stage"
            self.res, self.members, self.sel = None, [], None
            self._fill_tree()
            self._st_show_panel(True)
            self._st_refresh()
            self.fit()
            self.log("① 수직재 확인: 잘못 잡힌 부재는 클릭해서 바꾸고, 다시 찾을 곳은 드래그로 영역을 지정해 🔄 재인식."
                     " 다 되면 [수평재 인식 ▶].")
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

        def work():
            horz, hothers = ST.horizontal(sub, st["roles"], verts, st["style"], st["items"], ctx["infer"],
                                          log=self.log, start_id=st["next"])
            slabs = ST.find_slabs(verts, horz, sub, log=self.log)
            return horz, hothers, slabs

        def done(r):
            self._st_push()
            st["horz"], st["hothers"], st["slabs"] = r
            st["next"] = max([m.id for m in st["horz"] + st["hothers"]] + [st["next"]]) + 1
            st["areas"] = []
            self.stage = "horz"
            self.st_sel = None
            self._st_refresh()
            self.redraw()
            self.log("② 수평재 확인: 거더·보·슬래브를 확인하고 [다음 ▶]으로 절점·중심선을 만듭니다.")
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
            self.st["areas"] = []
            self.st_sel = None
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
        wg, infer = self.wg_var.get(), self.infer.get()
        base = copy.deepcopy(st["base"])

        def work():
            return ST.finalize(base, st["verts"], st["horz"], st["slabs"], wall_girder=wg, infer=infer, log=self.log)

        def done(res):
            res.kind, res.src_type = "struct", st["style"]
            if self._pre_bg:
                res.bg_image, res.bg_rect = self._pre_bg[0], tuple(self._pre_bg[1])
            self._st_saved = st
            self._stage_close()
            self._set_result(res, keep_cs=True)
            self.db_id, self.db_name = None, ""
            self._set_dirty(True)
            self.log("③ 노드·중심선 생성 완료 — 부재를 클릭해 확인하고 Ctrl+S로 저장하세요. "
                     "(수정: 후처리 › 🧱 Member, 이름: ✎ 부재네임 수정)")
        self._run_bg(work, done, "절점·중심선 생성 중…")

    def _stage_close(self):
        if self.stage is None and self.st is None:
            return
        self.stage, self.st, self.st_sel = None, None, None
        self.st_undo = []
        self._st_show_panel(False)
        if self.mode == "stage":
            self.mode = None

    # ================================================================ undo
    def _st_push(self):
        st = self.st
        snap = copy.deepcopy({k: st[k] for k in ("verts", "others", "horz", "hothers", "slabs")})
        snap["stage"] = self.stage
        self.st_undo.append(snap)
        if len(self.st_undo) > 40:
            self.st_undo.pop(0)

    def _stage_undo(self):
        if not self.st_undo:
            self.status.config(text="되돌릴 것이 없습니다.")
            return
        snap = self.st_undo.pop()
        self.stage = snap.pop("stage")
        self.st.update(snap)
        self.st_sel = None
        self._st_refresh()
        self.redraw()
        self.log("되돌리기")

    # ================================================================ edits
    def _st_new_id(self):
        n = self.st["next"]
        self.st["next"] += 1
        return n

    def _st_convert(self, src, m, kind):
        """src 목록의 m 을 kind 로 바꾸고 단계에 맞는 목록으로 옮김."""
        self._st_push()
        st = self.st
        st[src].remove(m)
        nm = ST.convert(m, kind)
        if kind in VERT_KINDS:
            dst = "verts"
        elif self.stage == "vert":
            dst = "others"
        else:
            dst = "horz"
        st[dst].append(nm)
        self.st_sel = (dst, nm)
        self._st_refresh()
        self.redraw()
        self.log(f"#{m.id} → {KIND_KO.get(kind, kind)}")

    def _st_delete(self, src, obj):
        self._st_push()
        self.st[src].remove(obj)
        self.st_sel = None
        self._st_refresh()
        self.redraw()

    def _st_to_gray(self, src, m):
        """수직재 단계: 수직재 → 연회색(수평재 후보)으로."""
        self._st_push()
        self.st[src].remove(m)
        nm = ST.convert(m, "beam") if m.kind == "column" else m
        if nm.kind in VERT_KINDS:
            nm.kind = "girder" if nm.width >= 400 else "beam"
        self.st["others"].append(nm)
        self.st_sel = ("others", nm)
        self._st_refresh()
        self.redraw()

    def _st_slab_rename(self, s):
        v = simpledialog.askstring("슬래브 이름", "슬래브 이름 (예: S1, FS2)", initialvalue=s.get("name", ""),
                                   parent=self.root)
        if v is None:
            return
        self._st_push()
        s["name"] = v.strip()
        s["src"] = "user"
        self.redraw()
        self._st_show_sel()

    # ================================================================ re-recognition
    def stage_rerecognize(self):
        st = self.st
        if not st or self.busy:
            return
        areas = [a for a in st["areas"] if a["kinds"]]
        if not areas:
            messagebox.showinfo("재인식", "도면에서 드래그해 영역을 만들고, 영역마다 찾을 종류를 체크하세요.", parent=self.root)
            return
        sub, roles, style, alll = self.sub, st["roles"], st["style"], self.st_all_layers.get()
        stage = self.stage
        verts, horz = list(st["verts"]), list(st["horz"])
        start = st["next"]

        def work():
            out = []
            nid = start
            for a in areas:
                kinds = set(a["kinds"])
                mk = kinds - {"slab"}
                new = []
                if mk:
                    new = ST.rerecognize(sub, roles, a["rect"], mk, style, alll, log=self.log, start_id=nid,
                                         horizontal_ctx={"verts": verts, "horz": horz})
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
                if stage == "vert":
                    st["others"] = [m for m in st["others"] if not (ST.in_area(m, rect) and any(
                        _overlap(m, x) for x in new))]
                n_del += len(old)
                st[lst] += new
                n_add += len(new)
            if stage == "horz" and any("slab" in a["kinds"] for a, _ in out):
                for a, _ in out:
                    if "slab" not in a["kinds"]:
                        continue
                    r0 = a["rect"]
                    st["slabs"] = [s for s in st["slabs"] if not (r0[0] <= s["center"][0] <= r0[2]
                                                                 and r0[1] <= s["center"][1] <= r0[3])]
                    new_s = ST.find_slabs(st["verts"], st["horz"], sub, area=r0, log=self.log)
                    st["slabs"] += new_s
                    n_add += len(new_s)
                for i, s in enumerate(st["slabs"], 1):
                    s["id"] = i
            st["areas"] = []
            self.st_sel = None
            self._st_refresh()
            self.redraw()
            self.log(f"재인식 완료: 영역 {len(out)}개 · 기존 {n_del}개 → 새로 {n_add}개 (↶ 되돌리기 가능)")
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
        if self._pre_bg and self.st_show_bg.get():
            ns = types.SimpleNamespace(bg_image=self._pre_bg[0], bg_rect=self._pre_bg[1])
            self._bgimg.draw(cv, ns, self.w2s, (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())
        for g in base.grid:
            if vis(g.x1, g.y1, g.x2, g.y2):
                cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#a5d8e6", dash=(6, 3))
        if self.st_show_bg.get():
            minlen = 1.5 / self.s
            for g in base.background:
                if vis(g.x1, g.y1, g.x2, g.y2) and abs(g.x2 - g.x1) + abs(g.y2 - g.y1) >= minlen:
                    cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#e3e3e3")
        stg = self.stage
        if stg == "horz":
            for s in st["slabs"]:
                xs = [p[0] for p in s["polygon"]]; ys = [p[1] for p in s["polygon"]]
                if not vis(min(xs), min(ys), max(xs), max(ys)):
                    continue
                self._st_poly(s["polygon"], fill="#fdf0c4", outline="#f5b942")
        gray = st["others"] if stg == "vert" else st["verts"] + st["hothers"]
        main = st["verts"] if stg == "vert" else st["horz"]
        if self.st_show_gray.get():
            for m in gray:
                self._st_draw_member(m, gray=True, vis=vis)
        for m in main:
            self._st_draw_member(m, gray=False, vis=vis)
        if stg == "horz" and self.s * 1000 > 8:
            for s in st["slabs"]:
                cx, cy = s["center"]
                if vis(cx, cy, cx, cy):
                    sx, sy = self.w2s(cx, cy)
                    cv.create_text(sx, sy, text=(s["name"] or "S?") + (f"\n{s['area']:.1f}㎡" if self.s * 1000 > 20 else ""),
                                   fill="#92400e", font=(FAM, 8, "bold"), justify="center")
        # areas
        kinds = dict(AREA_KINDS[stg])
        sel = self.st_area_tv.selection()
        for i, a in enumerate(st["areas"]):
            ax0, ay0, ax1, ay1 = a["rect"]
            p, q = self.w2s(ax0, ay1), self.w2s(ax1, ay0)
            on = sel and sel[0] == str(i)
            cv.create_rectangle(*p, *q, outline="#ea580c", width=3 if on else 2, dash=(6, 3))
            cv.create_rectangle(*p, *q, outline="", fill="#fb923c", stipple="gray12")
            txt = f"영역 {i + 1}: " + ("·".join(kinds[k] for k, _t in AREA_KINDS[stg] if k in a["kinds"]) or "종류 선택")
            cv.create_text(p[0] + 4, p[1] + 4, anchor="nw", text=txt, fill="#c2410c", font=(FAM, 10, "bold"))
        self._st_draw_sel()
        W = cv.winfo_width()
        cv.create_rectangle(0, 0, W, 26, fill="#fff7e6", outline="")
        hint = ("① 수직재 — 클릭: 종류 변경 · 드래그: 재인식 영역 · 다 맞으면 오른쪽 [수평재 인식 ▶]" if stg == "vert" else
                "② 수평재 — 클릭: 종류 변경 · 슬래브 칸 클릭: 이름 · 드래그: 재인식 영역 · [다음 ▶] = 노드·중심선")
        cv.create_text(10, 13, anchor="w", text=hint, fill="#111", font=(FAM, 10, "bold"))

    def _st_draw_member(self, m, gray, vis):
        cv = self.cv
        pts = ST.outline(m)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if not vis(min(xs), min(ys), max(xs), max(ys)):
            return
        if gray:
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
        if not self.st_sel:
            return
        src, o = self.st_sel
        if src == "slabs":
            self._st_poly(o["polygon"], fill="", outline=TH.ORANGE, width=4)
            return
        self._st_poly(ST.outline(o), fill="", outline=TH.ORANGE, width=3)
        if o.kind != "column":
            flat = [c for p in o.polyline() for c in self.w2s(*p)]
            self.cv.create_line(*flat, fill=TH.ORANGE, width=3)

    def _st_show_sel(self):
        if not self.st_sel:
            self.st_sel_lbl.config(text="부재를 클릭하면 종류를 바꿀 수 있습니다.")
            return
        src, o = self.st_sel
        if src == "slabs":
            self.st_sel_lbl.config(text=f"슬래브 {o['name'] or '(이름 없음)'} · 면적 {o['area']:.2f}㎡"
                                        + (f" · t={o['t']}" if o.get("t") else ""))
            return
        where = {"verts": "수직재", "others": "연회색 후보", "horz": "수평재", "hothers": "연회색 후보"}.get(src, src)
        L = "" if o.kind == "column" else f" · L {o.length_cc:,.0f}"
        self.st_sel_lbl.config(text=f"#{o.id} {KIND_KO.get(o.kind, o.kind)} {o.name or '(미표기)'} · {o.size_text()}{L}\n"
                                    f"[{where}] 레이어 {o.layer or '-'}" + (f"\n{o.notes[-1]}" if o.notes else ""))

    # ================================================================ mouse
    def _stage_down(self, e):
        self._st_press = [e.x, e.y, False]

    def _stage_move(self, e):
        p = self._st_press
        if not p:
            return
        if not p[2] and abs(e.x - p[0]) + abs(e.y - p[1]) < 6:
            return
        p[2] = True
        self.cv.delete("rubber")
        self.cv.create_rectangle(p[0], p[1], e.x, e.y, outline="#ea580c", width=2, dash=(4, 2), tags="rubber")

    def _stage_up(self, e):
        p, self._st_press = self._st_press, None
        self.cv.delete("rubber")
        if not p or not self.st:
            return
        if p[2]:
            if abs(e.x - p[0]) > 10 and abs(e.y - p[1]) > 10:
                a, b = self.s2w(p[0], p[1]), self.s2w(e.x, e.y)
                rect = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                self.st["areas"].append({"rect": rect, "kinds": set(self._st_last_kinds[self.stage])})
                self._st_fill_areas()
                self.st_area_tv.selection_set(str(len(self.st["areas"]) - 1))
                self.redraw()
                self.status.config(text="영역 추가 — 오른쪽 목록에서 찾을 종류를 체크하고 🔄 재인식")
            return
        self._stage_click(e)

    def _st_hit(self, x, y):
        st = self.st
        tol = 8 / self.s
        if self.stage == "vert":
            lists = (("verts", st["verts"]),) + ((("others", st["others"]),) if self.st_show_gray.get() else ())
        else:
            lists = (("horz", st["horz"]),) + ((("verts", st["verts"]), ("hothers", st["hothers"]))
                                               if self.st_show_gray.get() else ())
        best, bd = None, tol
        for name, lst in lists:
            for m in lst:
                poly = ST.outline(m)
                if point_in_poly(x, y, poly):
                    d = 0.0
                elif m.kind == "column":
                    d = math.dist(m.center, (x, y)) - max(m.b, m.h) / 2
                else:
                    pts = m.polyline()
                    d = min(dist_point_seg(x, y, *pts[i], *pts[i + 1])[0] for i in range(len(pts) - 1)) - m.width / 2
                if name in ("others", "hothers") or (self.stage == "horz" and name == "verts"):
                    d += 0.25 * tol          # 같은 자리면 현재 단계 부재가 먼저
                if d < bd:
                    best, bd = (name, m), d
        if best is None and self.stage == "horz":
            s = ST.slab_at(st["slabs"], x, y)
            if s:
                return ("slabs", s)
        return best

    def _stage_click(self, e):
        x, y = self.s2w(e.x, e.y)
        hit = self._st_hit(x, y)
        self.st_sel = hit
        self.redraw()
        self._st_show_sel()
        if not hit:
            return
        src, o = hit
        mn = tk.Menu(self.root, tearoff=0)
        if src == "slabs":
            mn.add_command(label=f"슬래브 {o['name'] or '(이름 없음)'}  {o['area']:.1f}㎡", state="disabled")
            mn.add_separator()
            mn.add_command(label="이름 변경…", command=lambda: self._st_slab_rename(o))
            mn.add_command(label="삭제", command=lambda: self._st_delete("slabs", o))
        else:
            mn.add_command(label=f"#{o.id} {KIND_KO.get(o.kind, o.kind)} {o.name or ''}  {o.size_text()}", state="disabled")
            mn.add_separator()
            if self.stage == "vert":
                for k in VERT_KINDS:
                    mn.add_command(label=("수직재로 → " if src == "others" else "종류 → ") + KIND_KO[k],
                                   state="disabled" if (src == "verts" and o.kind == k) else "normal",
                                   command=lambda k=k: self._st_convert(src, o, k))
                if src == "verts":
                    mn.add_command(label="수평재 후보로 (연회색)", command=lambda: self._st_to_gray(src, o))
            else:
                for k in HORZ_KINDS:
                    mn.add_command(label=("수평재로 → " if src != "horz" else "종류 → ") + KIND_KO[k],
                                   state="disabled" if (src == "horz" and o.kind == k) else "normal",
                                   command=lambda k=k: self._st_convert(src, o, k))
                if src == "hothers":
                    for k in ("wall", "masonry"):
                        mn.add_command(label="수직재로 → " + KIND_KO[k], command=lambda k=k: self._st_convert(src, o, k))
            mn.add_separator()
            mn.add_command(label="삭제", command=lambda: self._st_delete(src, o))
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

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
        self.new_field_sheet(mode="blank", struct=True)

    def open_pdf(self):
        if self.busy or not self._confirm_discard():
            return
        from . import pdf_plan as PD
        ok, why = PD.available()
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
        from . import pdf_vector as PV
        path, page, scale, how = o["path"], o["page"], o["scale"], o["how"]

        def work():
            dd = None
            if how in ("auto", "vector"):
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

    def _pdf_raster(self, path, page, scale):
        from . import pdf_plan as PD
        from . import photo_plan as PP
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
        from . import photo_plan as PP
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
        from . import photo_plan as PP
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
            from .dialogs import CornerDialog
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
            from . import pdf_plan as PD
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
        from .model import SRC_USER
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
        from .model import SRC_USER
        for m in targets:
            m.name, m.name_source = m.name.replace(a, b), SRC_USER
        for s in slabs:
            s["name"], s["src"] = s["name"].replace(a, b), "user"
        app.log(f"찾아 바꾸기 '{a}'→'{b}': {len(targets) + len(slabs)}개")
        app._after_edit()
        self._fill()
