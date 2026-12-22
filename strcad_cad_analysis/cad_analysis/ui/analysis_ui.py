"""도면 분석 — 레이어 파악 · 구조/건축도면 분석 · AI 2차 검토 · 슬래브 · 층별 일괄 분석. CAD Analysis 만 씀 (ui/app.py)

구조도면의 단계 인식(① 수직재 ② 수평재 ③ 노드) 화면은 ui/stage_ui.py
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common.model import LAYER_ROLE_KO, role_ko, role_valid
from cad_analysis.recog import review as RV
from cad_analysis.recog import topology as T
from cad_analysis.recog.analyzer import analyze
from cad_analysis.recog.arch import classify_arch_layers, analyze_arch, ARCH_DEFAULTS
from cad_analysis.recog.classifier import classify_layers, fallback_auto
from cad_analysis.recog.region import crop
from cad_analysis.recog.staged import STYLE_KO
from cad_analysis.sched import schedlist as SL
from cad_analysis.ui.dialogs import LayerDialog, ReviewDialog


def keep_survey(new, old):
    """같은 도면을 다시 분석해 덮어쓸 때 — 현장조사(BDOI)에서 쌓은 것은 옛 도면에서 그대로 옮김"""
    if not new.surveys:
        new.surveys = list(old.surveys)
    if not getattr(new, "sketches", None):
        new.sketches = list(getattr(old, "sketches", None) or [])
    if not getattr(new, "sheet_uid", ""):
        new.sheet_uid = getattr(old, "sheet_uid", "")
    if not getattr(new, "bg_image", "") and getattr(old, "bg_image", ""):
        new.bg_image, new.bg_rect = old.bg_image, old.bg_rect


class AnalysisMixin:
    def _init_vars(self):
        super()._init_vars()
        self._review_next = None        # stages of the review to run after the next analysis
        self.infer = tk.BooleanVar(value=self.cfg["infer_names"])
        self.wg_var = tk.BooleanVar(value=self.cfg.get("wall_girder", True))
        self.auto_review = tk.BooleanVar(value=self.cfg.get("auto_review", True))
        self.rv_layers = tk.BooleanVar(value=self.cfg.get("review_layers", True))
        self.rv_cols = tk.BooleanVar(value=self.cfg.get("review_columns", True))
        ao = dict(ARCH_DEFAULTS, **self.cfg.get("arch", {}))
        self.ar_part = tk.BooleanVar(value=ao["include_partitions"])
        self.ar_minw = tk.IntVar(value=int(ao["min_wall"]))
        self.ar_grid = tk.BooleanVar(value=ao["grid_names"])
        self.ar_girder = tk.BooleanVar(value=ao["infer_girders"])
        self.ar_gw = tk.IntVar(value=int(ao["girder_width"]))

    def _cfg_extra(self):
        return dict(super()._cfg_extra(), infer_names=self.infer.get(), wall_girder=self.wg_var.get(),
                    auto_review=self.auto_review.get(), review_layers=self.rv_layers.get(), review_columns=self.rv_cols.get(),
                    analysis_kind=self.analysis_kind, arch=self._arch_opts())

    def _ai_options(self, f):
        ttk.Label(f, text="AI 검토 항목", font=TH.FONT_B).pack(anchor="w")
        ttk.Checkbutton(f, text="레이어 역할 검증", variable=self.rv_layers, command=self._save_cfg).pack(anchor="w")
        ttk.Checkbutton(f, text="거더 끝 기둥 추정", variable=self.rv_cols, command=self._save_cfg).pack(anchor="w")

    def _roles_ctx(self, kind="struct"):
        return dict(super()._roles_ctx(kind), part=self.ar_part.get())

    def _batch_open(self):
        """층별 일괄 분석 창 (열려 있을 때만)"""
        bd = getattr(self, "_batch_dlg", None)
        return bd if bd is not None and bd.winfo_exists() else None

    def select_region(self, rect, label="", quiet=False, ask=False):
        bd = self._batch_open() if ask else None
        if bd is None:
            return super().select_region(rect, label, quiet, ask)
        super().select_region(rect, label, True, False)          # 일괄 분석 창에서 고른 층에 지정
        bd.assign_from_region(self.region, label or "지정 영역")

    def _preview_hint(self):
        if self._batch_open() is not None:
            return "층별 일괄 분석: 창에서 층을 고른 뒤 평면(파란 박스)을 클릭하면 그 층의 도면으로 지정됩니다"
        if self.region:
            return "선택한 영역을 확인하고 리본의 ▶ 분석 시작을 누르세요 · 다른 평면 클릭 = 선택 변경 · 드래그 = 영역 직접 지정"
        return "① 분석할 평면(파란 박스)을 클릭  ② 또는 드래그로 영역 지정  ③ 빈 곳 더블클릭 = 도면 전체 선택"

    # ------------------------------------------------------------------ 레이어 · 분석
    def analysis_settings(self):
        """⚙ 분석 설정 — 인식 스타일 · 미표기 이름 추정 · 벽/기둥 최소 크기"""
        w, new = self._popup("_an_win", "분석 설정")
        if new:
            f = ttk.Frame(w, padding=12)
            f.pack(fill="both")
            ttk.Label(f, text="종류 (인식 스타일)", font=TH.FONT_B).pack(anchor="w")
            ttk.Combobox(f, textvariable=self.src_style, state="readonly", width=22,
                         values=list(STYLE_KO.values())).pack(anchor="w", pady=(2, 8))
            ttk.Checkbutton(f, text="미표기 이름 추정", variable=self.infer, command=self._save_cfg).pack(anchor="w")
            ttk.Label(f, text="작은 부재 제외", font=TH.FONT_B).pack(anchor="w", pady=(10, 2))
            self.size_fields(f).pack(anchor="w")
            ttk.Button(f, text="닫기", command=lambda: (self._save_cfg(), w.withdraw())).pack(anchor="e", pady=(12, 0))
        self._place_popup(w)

    def _arch_opts(self):
        def iv(v, d):
            try:
                return int(v.get())
            except (tk.TclError, ValueError):
                return d
        return {"include_partitions": self.ar_part.get(), "min_wall": iv(self.ar_minw, 150),
                "grid_names": self.ar_grid.get(), "infer_girders": self.ar_girder.get(),
                "girder_width": iv(self.ar_gw, 400)}

    def back_to_preview(self):
        self._ensure_2d()
        if self.mode == "preview":
            return
        if self.mode == "stage":
            self.stage_back() if self.stage == "vert" else (
                messagebox.askyesno("영역 선택", "단계 인식을 끝내고 영역 선택으로 돌아갈까요?", parent=self.root)
                and (self._stage_close(), setattr(self, "mode", "preview"), self.fit()))
            return
        if self.dd is None:
            path = self.res.source_file if self.res else ""
            if path and os.path.exists(path):
                if self._confirm_discard():
                    self.load_path(path)
            else:
                messagebox.showinfo("영역 선택", "원본 DXF를 먼저 여세요.", parent=self.root)
            return
        if not self._confirm_discard():
            return
        self.mode = "preview"
        self.sel = None
        self.fit()
        self.log("분석할 평면을 클릭(또는 드래그)해서 선택한 뒤 ▶ 분석 시작을 누르세요."
                 + (f" 현재 선택: {self.region_label}" if self.region else ""))

    def start_analysis(self, kind):
        self._ensure_2d()
        if self.busy:
            return
        if self.dd is None:
            path = self.res.source_file if self.res else ""
            if path and os.path.exists(path):
                messagebox.showinfo("분석 시작", "원본 DXF를 다시 읽은 뒤 영역을 선택하고 ▶ 분석 시작을 누르세요.",
                                    parent=self.root)
                if self._confirm_discard():
                    self.load_path(path)
            else:
                messagebox.showinfo("분석 시작", "먼저 파일 › DXF 열기로 도면을 여세요.", parent=self.root)
            return
        if self.region is None:
            if len(self.plans) == 1:
                self.select_region(self.plans[0], "평면 1", quiet=True)
            elif messagebox.askyesno("분석 시작", "분석할 평면이 선택되지 않았습니다.\n도면 전체를 분석할까요?\n"
                                     "(아니오 → 평면을 클릭해서 선택한 뒤 다시 누르세요)", parent=self.root):
                self.select_region(self.dd.extents, "도면 전체", quiet=True)
            else:
                if self.mode != "preview":
                    self.back_to_preview()
                return
        if self.res is not None and self.dirty and self.undo_stack and not messagebox.askyesno(
                "분석 시작", "현재 분석의 편집 내용이 사라집니다. 계속할까요?", parent=self.root):
            return
        if getattr(self, "_region_named", False) and self.region_name and self.region_name != self.db_name:
            # 이름 붙인 새 영역 = 프로젝트의 새 도면(층) — 저장하면 앞 도면을 덮지 않고 새로 쌓임
            self.db_id, self.db_name = None, self.region_name
        self.analysis_kind = kind
        self._review_next = None
        self._save_cfg()
        self._goto_tab(kind)
        self.sub = crop(self.dd, self.region)
        n = sum(len(l.segments) for l in self.sub.layers.values())
        ko = "건축도면" if kind == "arch" else "구조도면"
        self.log(f"[{ko} 분석] {self.region_label}: 선 {n:,}개 · 레이어 {len(self.sub.layers)}개")
        client = self._client()
        sub = self.sub
        part = self.ar_part.get()
        mem = self.cfg.get(self._mem_key(kind), {})
        style = self.style_key()
        if kind == "struct" and getattr(self, "_roles_ok", False) and all(k in self._roles for k in sub.layers):
            self.log("레이어 역할: 🗂 레이어 파악에서 확인한 매핑 사용 → ① 수직재 인식")
            self.stage_start({k: v[0] for k, v in self._roles.items()})
            return

        rctx = self._roles_ctx(kind)
        if kind == "struct" and self._roles:          # 이미 정리한 역할이 있으면 분석 없이 창만 (빠진 레이어는 규칙)
            missing = [k for k in sub.layers if k not in self._roles]
            if not missing:
                self.show_layers()
                return

        def work():
            self.log(f"{'Ollama(' + client.model + ')' if client else '규칙'}로 레이어 분류 중…")
            sums = sub.layer_summaries()
            if kind == "struct" and self._roles:
                r = self._classify_roles(sub, "struct", rctx)
                r.update({k: v for k, v in self._roles.items() if k in r})
                return r
            if kind == "struct" and style in ("pdf", "jpg"):
                from cad_analysis.recog import pdf_vector as PV
                roles = PV.raster_roles(sub) if any(n.startswith("사진_") for n in sub.layers) else PV.guess_roles(sub)
                for k in roles:
                    if k in mem and role_valid(mem[k]):
                        roles[k] = (mem[k], "저장됨")
                return roles
            if kind == "arch":
                roles = classify_arch_layers(sums, client, part, log=self.log)
            else:
                roles = classify_layers(sums, client, log=self.log)
            for k in roles:
                if k in mem and role_valid(mem[k]):
                    roles[k] = (mem[k], "저장됨")
            if kind == "arch":
                return roles
            roles2 = fallback_auto(sums, roles)
            if roles2 != roles:
                self.log("구조 레이어를 찾지 못해 선 레이어를 '형상 자동판별'로 지정했습니다.")
            return roles2

        def done(roles):
            self._roles = roles
            self.show_layers()
        self._run_bg(work, done, "레이어 분류 중…")

    def show_layers(self, dd=None, on_ok=None, ok_text=None):
        dd = dd or self.sub
        if not dd:
            messagebox.showinfo("레이어 매핑", "도면을 열고 영역을 선택하세요.", parent=self.root)
            return
        if ok_text is None:
            ok_text = "확인 후 ① 수직재 인식 ▶" if self.analysis_kind == "struct" else "확인 후 분석 ▶"
        LayerDialog(self.root, dd.layer_summaries(), self._roles, on_ok or self._layers_ok,
                    on_reclassify=self._reclassify if self._client() else None, ok_text=ok_text,
                    on_analyze=lambda dlg: self._layer_analyze(dd, dlg, self.analysis_kind),
                    hidden=self.hidden_layers, on_vis=lambda _h: self.redraw())

    def _layer_analyze(self, dd, dlg, kind="struct"):
        """레이어 창의 🔍 분석 → 역할 정리 후 창에 채움."""
        def done(roles):
            self._roles = roles
            if dlg.winfo_exists():
                dlg.set_roles(roles)
        ctx = self._roles_ctx(kind)
        self._run_bg(lambda: self._classify_roles(dd, kind, ctx), done, "레이어 역할 분석 중…")

    def _layer_dd(self):
        if self.dd is None:
            return None
        return self.sub if (self.sub is not None and self.mode in ("stage", "result")) else (
            crop(self.dd, self.region) if self.region else self.dd)

    def open_layers(self, analyze=False):
        """구조도면 분석 › 🗂 레이어 파악 — 캐드 레이어 목록(켜기/끄기). 저장된 역할이 있으면 분석 없이 바로 보여줌.
        🔍 레이어 분석(analyze=True) = 창을 열면서 역할 정리."""
        if self.busy:
            return
        dd = self._layer_dd()
        if dd is None:
            roles = getattr(self.res, "layer_roles", None) if self.res else None
            if roles:
                if not self._roles:
                    self._roles = {k: (v, "저장됨") for k, v in roles.items()}
                LayerDialog(self.root, [], self._roles, lambda r, e: self._layers_saved(r, e), ok_text="✔ 역할 저장",
                            hidden=self.hidden_layers, on_vis=lambda _h: self.redraw(), title="레이어 (저장된 역할)")
                return
            messagebox.showinfo("레이어", "먼저 구조도면 분석 › 도면에서 DXF / PDF / 사진을 여세요.", parent=self.root)
            return
        if self.analysis_kind not in ("struct", "arch"):
            self.analysis_kind = "struct"
        kind = "arch" if self._tab_key() == "arch" else "struct"
        LayerDialog(self.root, dd.layer_summaries(), self._roles if self._roles_ok or self._roles else {},
                    self._layers_saved, ok_text="✔ 역할 저장 (분석은 ▶ 분석 시작)",
                    on_analyze=lambda dlg: self._layer_analyze(dd, dlg, kind), hidden=self.hidden_layers,
                    on_vis=lambda _h: self.redraw(), analyze_now=analyze,
                    title="레이어 파악" if not analyze else "레이어 분석")

    def _layers_saved(self, roles, edited):
        self._roles = {k: (v, "저장됨" if k in edited else self._roles.get(k, (v, "규칙"))[1]) for k, v in roles.items()}
        self._roles_ok = True
        if edited:
            self.cfg.setdefault(self._mem_key("struct"), {}).update(edited)
            self._save_cfg()
        n = {}
        for r, _src in self._roles.values():
            n[r] = n.get(r, 0) + 1
        self.log("레이어 역할 저장: " + ", ".join(f"{role_ko(k)} {v}" for k, v in n.items() if k != "ignore")
                 + " → 다시 볼 때는 🗂 레이어 파악 (분석 없이 바로) · 영역을 확인하고 ▶ 분석 시작")

    def _reclassify(self):
        client, sub = self._client(), self.sub

        def work():
            return classify_layers(sub.layer_summaries(), client, log=self.log)

        def done(roles):
            self._roles = roles
            self.show_layers()
        self._run_bg(work, done, "Ollama 레이어 재분류 중…")

    def _layers_ok(self, roles, edited):
        self._roles = {k: (v, "저장됨" if k in edited else self._roles.get(k, (v, "규칙"))[1])
                       for k, v in roles.items()}
        if edited:
            self.cfg.setdefault(self._mem_key(), {}).update(edited)
            self._save_cfg()
        if self.analysis_kind == "struct":
            self._roles_ok = True
            self.stage_start(roles)
            return
        self._run_analysis(roles)

    def reanalyze(self):
        if not self.sub:
            messagebox.showinfo("다시 분석", "원본 DXF를 열고 영역을 선택해야 합니다.", parent=self.root)
            return
        if self.dirty and self.undo_stack and not messagebox.askyesno(
                "다시 분석", "편집 내용이 사라집니다. 계속할까요?", parent=self.root):
            return
        self._run_analysis({k: v[0] for k, v in self._roles.items()})

    def _run_analysis(self, roles, review=("layer", "member")):
        client, sub, infer, wg = self._client(), self.sub, self.infer.get(), self.wg_var.get()
        kind, aopts = self.analysis_kind, self._arch_opts()
        from_review = self._review_next is not None
        keep = (self.db_id, self.db_name) if from_review else (None, "")

        def work():
            if kind == "arch":
                return analyze_arch(sub, roles, client=client, opts=aopts, log=self.log)
            return analyze(sub, roles, client=client, infer_names=infer, wall_girder=wg, log=self.log)

        def done(res):
            res.region = self.region
            res.source_file = self.dd.path if self.dd else sub.path
            res.kind = kind
            self._set_result(res, keep_cs=True)
            self.db_id, self.db_name = keep
            self._set_dirty(True)
            stages, self._review_next = (self._review_next or review), None
            if (self.auto_review.get() or from_review) and stages:
                self.log("1차 분석 완료 → 2차 AI 검토를 시작합니다.")
                self.root.after(50, lambda: self.ai_review(stages=stages, auto=True))
        self._run_bg(work, done, ("건축도면" if kind == "arch" else "구조도면") + " 1차 분석 중…")

    # ------------------------------------------------------------------ AI 2차 검토
    def ai_review(self, stages=("layer", "member"), auto=False):
        """2차 검토: 1차 분석 결과를 다시 보고 오류 후보를 찾는다 (레이어 역할 · 거더 끝 기둥 · 절점 · 기둥/벽)."""
        if not self.res or self.busy:
            if not self.res and not auto:
                messagebox.showinfo("AI 검토", "먼저 도면을 분석하세요.", parent=self.root)
            return
        client, res, sub = self._client(), self.res, self.sub
        roles = {k: v[0] for k, v in self._roles.items()} if sub is not None else {}
        do_layers = "layer" in stages and sub is not None and self.rv_layers.get()
        do_cols = "member" in stages and self.rv_cols.get() and getattr(res, "kind", "struct") == "struct"
        do_members = "member" in stages

        def work():
            labels = RV.collect_labels(sub) if sub is not None else []
            cands = []
            if do_layers:
                cands += RV.find_layer_candidates(sub, roles, res, labels, log=self.log)
            if do_members:
                cands += RV.find_candidates(res)
            if do_cols:
                cands += RV.find_missing_columns(res, sub, labels)
            n = {t: sum(c["type"] == t for c in cands) for t in RV.TYPE_KO}
            self.log("2차 검토 대상: " + ", ".join(f"{RV.TYPE_KO[t]} {v}" for t, v in n.items() if v)
                     + (f" · Ollama({client.model}) 판단 중…" if client else " · Ollama 꺼짐 → 규칙 판단"))
            return RV.decide(cands, client, log=self.log)

        def done(cands):
            todo = [c for c in cands if c["action"] != "keep"]
            if not todo:
                self.log("2차 검토: 수정할 항목이 없습니다.")
                if not auto:
                    messagebox.showinfo("AI 2차 검토", "수정할 항목이 없습니다.", parent=self.root)
                return
            n = {RV.TYPE_KO[t]: sum(c["type"] == t for c in todo) for t in RV.TYPE_KO}
            self.log("2차 검토 제안: " + ", ".join(f"{k} {v}" for k, v in n.items() if v))
            ReviewDialog(self.root, cands, self._review_apply, self._review_focus)
        self._run_bg(work, done, "AI 2차 검토 중…")

    def _review_focus(self, c):
        self._review_mark = c
        (x0, y0), (x1, y1) = c["where"], c["to"]
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        if c["type"] == "layer":
            self.s = 0.9 * min(W / max(x1 - x0, 1000), H / max(y1 - y0, 1000))
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
            self.redraw()
            ld = self.sub.layers.get(c["layer"]) if self.sub is not None else None
            if ld is not None:
                for g in ld.segments[:8000]:
                    self.cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#db2777", width=2,
                                        tags="rv")
                for t in ld.texts[:2000]:
                    self.cv.create_text(*self.w2s(t.x, t.y), text=t.text, fill="#db2777", tags="rv",
                                        font=(TH.FAM, 8, "bold"))
            self.status.config(text=f"분홍색 = 레이어 '{c['layer']}'의 선/글자")
            return
        span = max(abs(x1 - x0), abs(y1 - y0), 3000)
        self.s = min(W, H) / (span * 3)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        m = self.res.by_id().get(c["member"])
        if m:
            self.select(m)
        self.redraw()
        a, b = self.w2s(x0, y0), self.w2s(x1, y1)
        self.cv.create_oval(a[0] - 14, a[1] - 14, a[0] + 14, a[1] + 14, outline="#db2777", width=3, tags="rv")
        if c["type"] == "joint":
            self.cv.create_line(*a, *b, fill="#db2777", width=2, dash=(4, 2), arrow="last", tags="rv")
        if c["type"] == "add_col":
            pl = c["place"]
            if pl.get("polygon"):
                pts = [v for q in pl["polygon"] for v in self.w2s(*q)]
            else:
                pts = [v for q in T._rect(pl["x"], pl["y"], pl["b"], pl["h"], pl["angle"]) for v in self.w2s(*q)]
            self.cv.create_polygon(*pts, outline="#db2777", fill="", width=3, dash=(4, 2), tags="rv")

    def _review_apply(self, sel):
        lay = [c for c in sel if c["type"] == "layer" and c.get("new_role")]
        if lay:
            # layer roles changed → the first pass must run again; member suggestions are re-checked afterwards
            mem = self.cfg.setdefault(self._mem_key(), {})
            for c in lay:
                self._roles[c["layer"]] = (c["new_role"], "검토")
                mem[c["layer"]] = c["new_role"]
                self.log(f"레이어 '{c['layer']}': {LAYER_ROLE_KO.get(c['features']['current_role'])} → "
                         f"{LAYER_ROLE_KO.get(c['new_role'])}")
            self._save_cfg()
            if self.sub is None:
                return
            other = len(sel) - len(lay)
            self.log(f"레이어 {len(lay)}개 역할 변경 → 다시 분석합니다."
                     + (f" (나머지 {other}건은 새 결과로 다시 검토)" if other else ""))
            if self.analysis_kind == "struct":
                self.stage_start({k: v[0] for k, v in self._roles.items()})
                return
            self._review_next = ("member",)
            self._run_analysis({k: v[0] for k, v in self._roles.items()})
            return
        self._push_undo()
        done = []
        for c in sel:
            try:
                r = RV.apply(self.res, c)
            except Exception as e:     # noqa: BLE001
                r = None
                self.log(f"{c['id']} 적용 실패: {e}")
            if r:
                done.append(r)
        self.log(f"AI 검토 적용 {len(done)}/{len(sel)}건 (Ctrl+Z로 한 번에 되돌리기)")
        self._after_edit()

    # ------------------------------------------------------------------ 후처리
    def recognize_slabs(self):
        """후처리 › ▦ 슬래브 인식 — 지금의 기둥·보·벽 중심선(노드)으로 슬래브 칸을 다시 나눔 (직접 고친 이름은 유지)."""
        if not self.res or self.mode != "result":
            messagebox.showinfo("슬래브 인식", "노드·중심선 생성(③) 뒤에 사용합니다.", parent=self.root)
            return
        from cad_analysis.recog import staged as ST
        self._push_undo()
        T.sync_all(self.res)
        self.res.slabs = ST.slabs_from_result(self.res, self.sub, log=self.log, keep=getattr(self.res, "slabs", None))
        self._after_edit()
        self.redraw()

    def straighten_now(self):
        """⟷ 일자로 펴기 — 한 줄인데 꺾인 벽·보를 지금 도면에서 바로 폄 (Ctrl+Z)"""
        from cad_analysis.recog import topology as TP
        if self.mode != "result" or self.res is None:
            return
        self._push_undo()
        n = TP.straighten_runs(self.res, log=self.log)
        if n:
            self._after_edit()
        else:
            self.status.config(text="꺾인 벽·보가 없습니다")

    # ------------------------------------------------------------------ 층별 일괄 분석
    def open_batch(self):
        from cad_analysis.building.batch_ui import BatchDialog
        if not self.project or not self._pinfo().get("stories"):
            messagebox.showinfo("층별 일괄 분석", "먼저 🏢 층 정보(Story)에서 층과 레벨을 만드세요.", parent=self.root)
            self.open_story()
            return
        w = getattr(self, "_batch_dlg", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        self._batch_dlg = BatchDialog(self.root, self)

    def batch_analyze(self, jobs, match=True):
        """층마다 (DXF·영역) → 수직재 → 수평재 → 노드·중심선 → 저장 · Story 연결 → 일람표 매칭 → 층별 연속성 검토"""
        from cad_analysis.recog import staged as ST
        from cad_analysis.recog.dxf_loader import load_drawing
        from cad_analysis.recog.region import crop
        ctx = self._roles_ctx("struct")
        stc = self._st_ctx()
        snap = self.snap_axes.get()
        mw, mc = self.size_opts()
        cur_path = getattr(self.dd, "path", None) if self.dd is not None else None
        cur_dd = self.dd
        cur_roles = dict(self._roles) if getattr(self, "_roles", None) and getattr(self, "_roles_ok", False) else None
        logs = self.log
        cache = {}

        def get_dd(path, page=None, scale=None):
            if path.lower().endswith(".pdf"):                   # PDF 시트 (벡터 PDF 한 쪽)
                key = (path, page or 0)
                if key not in cache:
                    from cad_analysis.recog import pdf_vector as PV
                    dd, _info = PV.load_pdf_vector(path, page or 0, float(scale or self.cfg.get("pdf_scale", 100.0)),
                                                   log=lambda *a: None)
                    if dd is None:
                        raise RuntimeError("벡터 선이 거의 없는 PDF(스캔본) — 일괄 분석은 벡터 PDF 만 (그 쪽을 열어 따로 분석하세요)")
                    cache[key] = dd
                return cache[key]
            if path == cur_path and cur_dd is not None:
                return cur_dd
            if path not in cache:
                cache[path] = load_drawing(path, progress=lambda *a: None)
            return cache[path]

        def work():
            out = []
            for k, j in enumerate(jobs, 1):
                try:
                    path, rect = j["file"], j["rect"]
                    if path is None:                      # 저장된 도면 다시 분석 → 원래 DXF·영역
                        _n, old, _cs = db.load(j["sheet"])
                        path, rect = old.source_file, old.region
                        j["page"] = getattr(old, "pdf_page", None)
                        j["scale"] = getattr(old, "pdf_scale", None)
                        if not path or not os.path.exists(path) or not rect:
                            out.append((j, None, "원래 DXF 파일·영역을 찾지 못함"))
                            continue
                    if not os.path.exists(path):
                        out.append((j, None, f"파일 없음: {path}"))
                        continue
                    logs(f"[일괄 {k}/{len(jobs)}] 층 {j['story']} — {os.path.basename(path)} {j.get('label', '')}")
                    page = j.get("page")
                    if page is None and path is not None and path.lower().endswith(".pdf"):
                        page = 0
                    dd = get_dd(path, page, j.get("scale"))
                    if rect is None:
                        rect = tuple(dd.extents)
                    sub = crop(dd, rect)
                    style = "pdf" if path.lower().endswith(".pdf") else stc["style"]
                    if cur_roles and path == cur_path:
                        roles = {n: (v[0] if isinstance(v, tuple) else v) for n, v in cur_roles.items()}
                    else:
                        roles = {n: v[0] for n, v in self._classify_roles(sub, "struct", ctx).items()}
                    base, verts, _others, items = ST.vertical(sub, roles, style, stc["client"], stc["infer"],
                                                              log=lambda *a: None, snap=snap, min_wall=mw, min_col=mc)
                    nxt = max([m.id for m in verts] + [0]) + 1000
                    horz, _ = ST.horizontal(sub, roles, verts, style, items, stc["infer"], log=lambda *a: None,
                                            start_id=nxt, axes=getattr(base, "axes", []), snap=snap)
                    res = ST.finalize(base, verts, horz, None, wall_girder=False, infer=stc["infer"], log=lambda *a: None,
                                      dd=sub, snap=snap, split=True)
                    res.kind, res.src_type = "struct", style
                    res.layer_roles = dict(roles)
                    res.region, res.source_file = tuple(rect), path
                    if page is not None:
                        res.pdf_page = page
                        res.pdf_scale = j.get("scale")
                    cnt = {}
                    for m in res.members:
                        cnt[m.kind] = cnt.get(m.kind, 0) + 1
                    logs(f"   → 기둥 {cnt.get('column', 0)} · 거더 {cnt.get('girder', 0)} · 보 {cnt.get('beam', 0)} · "
                         f"벽 {cnt.get('wall', 0)} · 절점 {len(res.nodes)}")
                    out.append((j, res, ""))
                except Exception as e:      # noqa: BLE001
                    import traceback
                    traceback.print_exc()
                    out.append((j, None, str(e)))
            return out

        def done(out):
            info = self._pinfo()
            es = [e for v in info.get("schedule", {}).values() for e in v] if match else []
            ok = 0
            for j, res, err in out:
                if res is None:
                    self.log(f"층 {j['story']}: 분석 실패 — {err}")
                    continue
                if es:
                    SL.match(res, es, j["story"], log=lambda *a: None, listcheck=True)
                name = j.get("sheet_name") or f"{j['story']} 구조평면도"
                aid = j.get("sheet")
                if aid is None:
                    same = [i for i, n in db.project_sheets(self.project) if n == name]
                    aid = same[0] if same else None
                if aid is not None:                       # 이미 있는 도면에 덮어씀 → 현장조사 기록·바탕 그림은 남김
                    try:
                        keep_survey(res, db.load(aid)[1])
                    except Exception as e:      # noqa: BLE001
                        self.log(f"층 {j['story']}: 앞 도면의 현장조사 기록을 읽지 못해 새 도면으로 저장합니다 — {e}")
                        aid = None
                aid = db.save(res, None, name, aid, project=self.project)
                for r in info.get("stories", []):
                    if r.get("name") == j["story"]:
                        r["drawing"], r["drawing_name"] = aid, name
                ok += 1
                if aid == self.db_id and self.mode == "result":
                    self._set_result(res)
                    self._set_dirty(False)
            self._pinfo_save(info)
            self.log(f"층별 일괄 분석: {ok}/{len(out)}개 층 저장 · Story 연결 → 층별 연속성 검토")
            if ok:
                self.story_check()
        self._run_bg(work, done, f"층별 일괄 분석 중 ({len(jobs)}개 층)…")
