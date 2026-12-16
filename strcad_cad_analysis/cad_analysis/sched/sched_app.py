"""층(Story) · 일람표 분석 — CadAnalysisApp Mixin.

· 프로젝트 단위로 DB(project_info)에 저장: 층 목록(레벨·층고·도면 연결) + 일람표(파일별 부재 목록)
· 일람표는 모든 층이 한 파일에 묶여 있는 경우가 많아 프로젝트에 한 번 넣고, 층별 도면(분석)마다 매칭
· 영역 이름 = 저장되는 도면(층) 이름 → Story 의 Tracing Drawing 에서 고름
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from cad_analysis.common import db
from cad_analysis.sched import schedlist as SL
from cad_analysis.common.model import KIND_KO
from cad_analysis.theme import FAM as TH_FAM
from cad_analysis import theme as TH


class ScheduleMixin:
    # ---------------------------------------------------------------- 프로젝트 정보
    def _pinfo(self):
        try:
            return db.project_info(self.project)
        except Exception as e:      # noqa: BLE001
            self.log(f"프로젝트 정보 읽기 실패: {e}")
            return {"ground": 0.0, "stories": [], "schedule": {}}

    def _pinfo_save(self, info):
        try:
            db.save_project_info(self.project, info)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("저장", f"프로젝트 정보 저장 실패: {e}", parent=self.root)

    def sched_entries(self):
        info = self._pinfo()
        return [e for es in info.get("schedule", {}).values() for e in es]

    def sched_files(self):
        return list(self._pinfo().get("schedule", {}))

    # ---------------------------------------------------------------- Story
    def open_story(self):
        from cad_analysis.sched.story_ui import StoryDialog
        if not self.project:
            name = simpledialog.askstring("층 정보 (Story)", "프로젝트(건물·과업) 이름 — 층 정보는 프로젝트에 저장됩니다",
                                          parent=self.root)
            if not name:
                return
            self.project = name.strip()
        info = self._pinfo()
        try:
            sheets = db.project_sheets(self.project)
        except Exception:       # noqa: BLE001
            sheets = []
        if self.res is not None and self.db_id is None:
            self.log("지금 도면은 아직 저장 전이라 Tracing Drawing 목록에 없습니다 — Ctrl+S 로 저장하면 나타납니다.")

        def save(ground, rows):
            info["ground"], info["stories"] = ground, rows
            pa = info.setdefault("plan_assign", {})          # PDF 시트를 고른 층 → 층별 일괄 분석에 지정
            byk = {d["key"]: d for d in info.get("pdf_sheets", [])}
            for r in rows:
                d = byk.get(r.get("pdf_sheet"))
                if d:
                    pa[r["name"]] = {"file": d["file"], "page": d["page"], "rect": None, "label": d["name"],
                                     "scale": d.get("scale")}
                elif (pa.get(r.get("name")) or {}).get("page") is not None and not r.get("pdf_sheet"):
                    pa.pop(r["name"], None)
            self._pinfo_save(info)
            self._works_fill()
            st = [f"{r['name']}({r['level']:+.2f})" for r in rows]
            self.log(f"층 정보 저장 [{self.project}]: " + (", ".join(st) or "(없음)"))
        StoryDialog(self.root, self.project, info, sheets, save,
                    actions={"batch": self.open_batch, "check": self.story_check, "3d": self.view_3d})

    def current_story(self):
        from cad_analysis.sched.story_ui import story_of_sheet
        return story_of_sheet(self._pinfo(), self.db_id, self.db_name)

    # ---------------------------------------------------------------- 일람표
    def open_schedule_dxf(self):
        self.import_schedule()

    def import_schedule(self, paths=None):
        """일람표 가져오기 (Auto Table 로 읽음) → 프로젝트에 넣고, 지금 도면이 있으면 매칭 + 안 맞는 부재 '_Listcheck'"""
        paths = paths or filedialog.askopenfilenames(
            parent=self.root, title="일람표 가져오기 (Auto Table 작업파일 · CAD DXF · 엑셀 · TXT · MIDAS) — 여러 개 가능",
            filetypes=[("일람표", "*.atbl *.dxf *.xlsx *.xlsm *.txt *.csv *.mgt *.pdf"), ("Auto Table 작업파일", "*.atbl"),
                       ("DXF", "*.dxf"), ("엑셀", "*.xlsx *.xlsm"), ("MIDAS·TXT", "*.mgt *.txt *.csv"), ("모든 파일", "*.*")],
            initialdir=self.cfg.get("last_dir") or os.path.expanduser("~"))
        if not paths:
            return
        if not self.project:
            name = simpledialog.askstring("일람표", "프로젝트(건물·과업) 이름 — 일람표는 프로젝트에 한 번 넣고 층마다 매칭합니다",
                                          parent=self.root)
            if not name:
                return
            self.project = name.strip()
        logs = []

        def work():
            from cad_analysis.sched import at_bridge as AB
            out, warns = {}, []
            for p in paths:
                es, w = AB.import_file(p, log=logs.append)
                out[os.path.basename(p)] = es
                warns += [f"{os.path.basename(p)}: {x}" for x in w]
            return out, warns

        def done(r):
            out, warns = r
            for m in logs:
                self.log(m)
            for w in warns[:8]:
                self.log("  ⚠ " + w)
            info = self._pinfo()
            info.setdefault("schedule", {}).update({k: v for k, v in out.items() if v})
            self._pinfo_save(info)
            n = sum(len(v) for v in out.values())
            self.log(f"일람표 {len(out)}개 파일 → 부재 {n}개를 프로젝트 [{self.project}] 에 넣었습니다 "
                     "(같은 이름 파일은 바꿔 넣음)")
            if self.res is not None and self.mode == "result":
                self.match_schedule(listcheck=True)
            else:
                self.show_schedule_list()
        self._run_bg(work, done, "일람표 읽는 중 (Auto Table)…")

    def edit_in_autotable(self):
        """프로젝트 일람표를 Auto Table 창에서 고치고 [⇦ StrCAD로 보내기] 로 돌려받음"""
        from cad_analysis.sched import at_bridge as AB
        es = self.sched_entries()

        def back(new):
            info = self._pinfo()
            info["schedule"] = {"Auto Table": new}
            self._pinfo_save(info)
            self.log(f"Auto Table 에서 일람표 {len(new)}개를 받았습니다 (프로젝트 일람표를 바꿈)")
            if self.res is not None and self.mode == "result":
                self.match_schedule(listcheck=True)
            w = getattr(self, "_sched_win", None)
            if w is not None and w.winfo_exists():
                w.refresh()
        try:
            AB.open_auto_table(self.root, es, back, username=getattr(self, "username", "") or "")
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("Auto Table", str(e), parent=self.root)

    def export_atbl(self):
        from cad_analysis.sched import at_bridge as AB
        es = self.sched_entries()
        if not es:
            messagebox.showinfo("일람표", "프로젝트에 일람표가 없습니다.", parent=self.root)
            return
        p = filedialog.asksaveasfilename(parent=self.root, title="Auto Table 작업파일로 저장", defaultextension=".atbl",
                                         filetypes=[("Auto Table", "*.atbl")], initialfile=f"{self.project or '일람표'}.atbl")
        if p:
            AB.save_atbl(p, es)
            self.log(f"일람표 {len(es)}개 → {p}")

    def edit_design(self):
        """Property 의 일람표 단면 고치기 (선택 부재에 연결된 항목)"""
        from cad_analysis.sched.sched_edit import SchedEditDialog
        m = self.sel or (self.msel[0] if self.msel else None)
        dz = (getattr(m, "design", None) or {}) if m else {}
        e = self._find_entry(dz.get("code")) if dz else None
        if e is None:
            messagebox.showinfo("일람표 고치기", "선택한 부재에 연결된 일람표가 없습니다 — 일람표 가져오기 후 사용하세요.",
                                parent=self.prop_win if self.prop_win.winfo_exists() else self.root)
            return
        SchedEditDialog(self.prop_win if self.prop_win.winfo_exists() else self.root, e, self.save_entry)

    def _find_entry(self, code):
        if not code:
            return None
        for es in self._pinfo().get("schedule", {}).values():
            for e in es:
                if e.get("code") == code:
                    return e
        return None

    def save_entry(self, old_code, new):
        info = self._pinfo()
        hit = False
        for f, es in info.get("schedule", {}).items():
            for k, e in enumerate(es):
                if e.get("code") == old_code:
                    new["file"] = e.get("file", f)
                    es[k] = new
                    hit = True
                    break
            if hit:
                break
        if not hit:
            info.setdefault("schedule", {}).setdefault("직접 입력", []).append(new)
        self._pinfo_save(info)
        self.log(f"일람표 {old_code} → {new['code']} {SL.size_text(new)} · {SL.rebar_text(new)} (프로젝트에 저장)")
        if self.res is not None and self.mode == "result":
            self.match_schedule(listcheck=True, show=False)
        w = getattr(self, "_sched_win", None)
        if w is not None and w.winfo_exists():
            w.refresh()

    def _draw_design(self, m=None):
        from cad_analysis.sched.sched_edit import draw_design
        cv = getattr(self, "design_cv", None)
        if cv is None or not cv.winfo_exists():
            return
        if m is None:
            m = self.sel
        try:
            draw_design(cv, (getattr(m, "design", None) or {}) if m else {}, m.kind if m else "")
        except Exception as e:      # noqa: BLE001
            cv.delete("all")
            cv.create_text(10, 10, anchor="nw", text=f"그림 오류: {e}", fill="#b91c1c")

    def show_schedule_list(self):
        from cad_analysis.sched.story_ui import ScheduleWindow
        w = getattr(self, "_sched_win", None)
        if w is not None and w.winfo_exists():
            w.refresh()
            w.lift()
            return
        self._sched_win = ScheduleWindow(self.root, self)

    def remove_schedule_files(self, files):
        info = self._pinfo()
        for f in files:
            info.get("schedule", {}).pop(f, None)
        self._pinfo_save(info)
        self.log("일람표에서 뺌: " + ", ".join(files))

    def match_schedule(self, listcheck=True, show=True):
        from cad_analysis.sched.story_ui import MatchWindow
        if self.res is None or self.mode != "result":
            messagebox.showinfo("일람표 매칭", "구조도면 분석 결과(③ 노드·중심선 뒤)에서 사용합니다.", parent=self.root)
            return
        es = self.sched_entries()
        if not es:
            if messagebox.askyesno("일람표 매칭", "프로젝트에 일람표가 없습니다. 일람표 DXF를 열까요?", parent=self.root):
                self.open_schedule_dxf()
            return
        story = self.current_story()
        if not story:
            sts = sorted({SL.story_ko(e["story"]) for e in es if e["story"]})
            if sts:
                story = simpledialog.askstring(
                    "일람표 매칭", "이 도면은 몇 층인가요? (Story 의 Tracing Drawing 으로 정해 두면 다음부터 묻지 않음)\n"
                    f"일람표에 있는 층: {', '.join(sts)}", initialvalue=sts[0], parent=self.root)
                if story is None:
                    return
        self._push_undo()
        rows = SL.match(self.res, es, story, log=self.log, listcheck=listcheck)
        self._after_edit(push=False)
        self._draw_design()
        if show:
            MatchWindow(self.root, self, rows, SL.unused(es, rows, story), story, self.db_name)

    # ---------------------------------------------------------------- 층별 부재검토 · 3D · GEN
    def _stories_bg(self, then, msg, extra=None):
        """층별 도면을 불러와(백그라운드) then(stories) 호출 — extra(stories) 가 있으면 백그라운드에서 이어서 실행"""
        from cad_analysis.building import building as BD
        if not self.project:
            messagebox.showinfo("층별", "프로젝트와 층 정보(Story)가 필요합니다 — 🏢 층 정보에서 층과 Tracing Drawing 을 정하세요.",
                                parent=self.root)
            return
        info = self._pinfo()
        if not info.get("stories"):
            messagebox.showinfo("층별", "층 정보(Story)가 없습니다 — 🏢 층 정보에서 층을 만드세요.", parent=self.root)
            self.open_story()
            return
        if self.res is not None and self.db_id is None and self.mode == "result":
            self.log("지금 도면은 저장 전이라 층별 검토에 들어가지 않습니다 (Ctrl+S 후 Story 에서 연결).")
        import copy as _copy
        cur = (self.db_id, _copy.deepcopy(self.res)) if self.res is not None and self.mode == "result" else None
        logs = []

        def work():
            st = BD.load_stories(self.project, info, current=cur, log=logs.append)
            if extra is not None:
                extra(st, logs.append)
            return st

        def done(stories):
            for m in logs:
                self.log(m)
            then(stories)
        self._run_bg(work, done, msg)

    def _sub_loader(self):
        """층 도면의 원본 DXF 영역 불러오기 (층별 맞춤에서 빠진 부재 다시 찾기용, 파일별 캐시)"""
        from cad_analysis.recog.dxf_loader import load_drawing
        from cad_analysis.recog.region import crop
        cache = {}
        cur_path = getattr(self.dd, "path", None) if self.dd is not None else None
        cur_dd = self.dd

        def load(res):
            path, rect = getattr(res, "source_file", None), getattr(res, "region", None)
            if not path or not rect or not os.path.exists(path):
                return None
            try:
                if path.lower().endswith(".pdf"):
                    from cad_analysis.recog import pdf_vector as PV
                    key = (path, getattr(res, "pdf_page", 0) or 0)
                    if key not in cache:
                        cache[key] = PV.load_pdf_vector(path, key[1], float(getattr(res, "pdf_scale", None) or self.cfg.get("pdf_scale", 100.0)),
                                                        log=lambda *a: None)[0]
                    return crop(cache[key], tuple(rect)) if cache[key] is not None else None
                if not path.lower().endswith(".dxf"):
                    return None
                if path == cur_path and cur_dd is not None:
                    dd = cur_dd
                else:
                    if path not in cache:
                        cache[path] = load_drawing(path, progress=lambda *a: None)
                    dd = cache[path]
                return crop(dd, tuple(rect))
            except Exception:       # noqa: BLE001
                return None
        return load

    def story_check(self, fix=None):
        """층별 부재검토 — 먼저 층별 맞춤(위·아래층과 비교해 각 층 도면에 맞춰 추가 분석) → 맞춘 층은 저장 → 검토"""
        from cad_analysis.building import building as BD
        from cad_analysis.building.building_ui import StoryCheckWindow
        if fix is None:
            fix = self.cfg.get("story_fix", True)
        loader = self._sub_loader()
        fixed = {}

        def extra(stories, log):
            ax = BD.align(stories, log=log)
            if fix:
                fixed.update(BD.reconcile(stories, ax, load_sub=loader, log=log))

        def then(stories):
            if not any(s["res"] is not None for s in stories):
                messagebox.showinfo("층별 부재검토", "층에 연결된 도면이 없습니다 — Story 의 Tracing Drawing 을 고르세요.",
                                    parent=self.root)
                return
            for st in stories:                     # 맞춘 층 도면 저장
                if st["res"] is not None and st["sheet_id"] in fixed:
                    db.save(st["res"], None, st["sheet_name"] or f"{st['name']} 구조평면도", st["sheet_id"],
                            project=self.project)
                    if st["sheet_id"] == self.db_id and self.mode == "result":
                        self._set_result(st["res"])
                        self._set_dirty(False)
            if fixed:
                tot = {k: sum(v.get(k, 0) for v in fixed.values()) for k in ("snap", "merge", "join", "wall", "split", "col", "horz")}
                self.log(f"층별 맞춤 저장: 층 {len(fixed)}개 — 절점 맞춤 {tot['snap']} · 합침 {tot['merge']} · "
                         f"보 끝 이음 {tot['join']} · 벽→보 중심선 {tot['wall']} · 나눔 {tot['split']} · 다시 찾은 기둥 {tot['col']} · 보 {tot['horz']}")
            rows, _ax = BD.check(stories, up=self.cfg.get("story_up", True), log=self.log)
            self.check_rows, self.check_cur = rows, None
            if self.mode == "result":
                self.redraw()
            StoryCheckWindow(self.root, self, rows, stories, self.story_check, fixed=fixed)
        self._stories_bg(then, "층별 맞춤 + 부재검토 중…", extra=extra)

    def _build3d(self, stories, opts):
        from cad_analysis.building import building as BD
        ax = BD.align(stories, log=self.log)
        return BD.build(stories, ax, self.sched_entries(), up=opts.get("up", True), copy_down=opts.get("copy_down", True),
                        log=self.log)

    # ---------------------------------------------------------------- 2D / 3D 작업환경 탭 (MIDAS Gen NX 처럼)
    def _build_view_tabs(self, parent):
        """도면 화면 위 탭: 📐 2D 도면 | 🧊 3D 모델"""
        self.view_mode = "2d"
        self.v3d = None
        self._v2d_slaves = None
        bar = tk.Frame(parent, bg=TH.PRESS, height=26)
        bar.pack(fill="x", side="top")
        self.view_tabbar = bar
        self._vtabs = {}
        for key, txt, cmd in (("2d", "  📐 2D 도면  ", self.show_2d), ("3d", "  🧊 3D 모델  ", self.show_3d)):
            lb = tk.Label(bar, text=txt, bg=TH.PRESS, fg=TH.MUTED, font=(TH_FAM, 9, "bold"), cursor="hand2",
                          padx=6, pady=3)
            lb.pack(side="left", padx=(4 if key == "2d" else 0, 0), pady=(3, 0))
            lb.bind("<Button-1>", lambda e, c=cmd: c())
            self._vtabs[key] = lb
        self._paint_tabs()

    def _paint_tabs(self):
        for k, lb in getattr(self, "_vtabs", {}).items():
            on = k == self.view_mode
            lb.config(bg="white" if on else TH.PRESS, fg=TH.INK if on else TH.MUTED)

    def _ensure_2d(self):
        """2D 작업(도면 열기·분석·편집)을 시작하면 2D 탭으로"""
        if getattr(self, "view_mode", "2d") == "3d":
            self.show_2d()

    def show_2d(self):
        if getattr(self, "view_mode", "2d") == "2d":
            return
        left = self.view_tabbar.master
        if self.v3d is not None:
            self.v3d.pack_forget()
        for w, info in self._v2d_slaves or []:
            try:
                info = {k: v for k, v in info.items() if k != "in"}
                w.pack(in_=left, **info)
            except tk.TclError:
                pass
        self.view_mode = "2d"
        self._paint_tabs()
        if getattr(self, "_reload_2d", False) and self.db_id is not None:     # 3D 에서 지금 도면을 고쳤으면 다시 읽기
            self._reload_2d = False
            self._open_db_id(self.db_id)
        self._works_fill()
        self.redraw()

    def show_3d(self, build=True):
        if self.v3d is None:
            if build:
                self.view_3d()
            return
        if self.view_mode == "3d":
            return
        left = self.view_tabbar.master
        self._v2d_slaves = [(w, w.pack_info()) for w in left.pack_slaves() if w is not self.view_tabbar and w is not self.v3d]
        for w, _i in self._v2d_slaves:
            w.pack_forget()
        self.v3d.pack(in_=left, fill="both", expand=True)
        self.view_mode = "3d"
        self._paint_tabs()
        self._works_fill()

    def view_3d(self, issues=None):
        """🧊 3D 모델 — 층별 도면으로 3D 를 만들어 '3D 모델' 탭에 보여줌"""
        from cad_analysis.building.building_ui import View3D
        if issues is None:
            issues = getattr(self, "check_rows", None) or []

        def then(stories):
            opts = {"up": self.cfg.get("story_up", True), "copy_down": self.cfg.get("story_copy_down", True)}

            def rebuild(o):
                self.cfg["story_up"], self.cfg["story_copy_down"] = o["up"], o["copy_down"]
                self._save_cfg()
                return self._build3d(stories, o)
            md = self._build3d(stories, opts)
            if self.v3d is None:
                self.v3d = View3D(self.view_tabbar.master, self, md, stories, rebuild,
                                  lambda m: self._save_gen(m, stories), opts, issues=issues)
            else:
                self.v3d.rebuild = rebuild
                self.v3d.export = lambda m: self._save_gen(m, stories)
                self.v3d.set_model(md, stories, issues)
            self.v3d_stories = stories
            if self.view_mode == "3d":
                self._works_fill()
            else:
                self.show_3d(build=False)
        self._stories_bg(then, "층별 도면 불러오는 중 (3D)…")

    def _v3d_selected(self, v):
        """3D 에서 선택이 바뀜 → 상태줄"""
        try:
            self.status.config(text=f"3D 선택: 요소 {len(v.sel_e)} · 절점 {len(v.sel_n)}")
        except Exception:       # noqa: BLE001
            pass

    # ---------------------------------------------------------------- 일자로 펴기 · PDF 시트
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

    def register_pdf(self, path=None):
        """📑 PDF 시트 등록 — 쪽마다 구조도면·일람표·건축도면 지정 → Works › Sheets › 미지정 Sheet"""
        from cad_analysis.sched.story_ui import PdfSheetsDialog
        from cad_analysis.recog import pdf_plan as PD
        if not self.project:
            name = simpledialog.askstring("PDF 시트 등록", "프로젝트(건물·과업) 이름 — 시트는 프로젝트에 등록됩니다", parent=self.root)
            if not name:
                return
            self.project = name.strip()
        if path is None:
            path = filedialog.askopenfilename(parent=self.root, title="PDF 시트 등록", filetypes=[("PDF", "*.pdf")],
                                              initialdir=self.cfg.get("last_dir") or None)
        if not path:
            return
        try:
            n = len(PD.page_sizes(path))
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", f"쪽 수를 읽지 못했습니다: {e}", parent=self.root)
            return
        PdfSheetsDialog(self.root, self, path, n)

    def _pdf_sheets(self):
        try:
            return self._pinfo().get("pdf_sheets", []) if self.project else []
        except Exception:       # noqa: BLE001
            return []

    def _pdf_story(self, d, pa=None):
        pa = pa if pa is not None else self._pinfo().get("plan_assign", {})
        for st, a in pa.items():
            if a.get("file") == d["file"] and a.get("page") == d["page"]:
                return st
        return None

    def _works_sheets_2d(self, add):
        """Works › Sheets — 등록한 PDF 쪽 (층 없는 것 = 미지정 Sheet)"""
        sh = self._pdf_sheets()
        if not sh:
            return
        from cad_analysis.sched.story_ui import TYPE_KO
        pa = self._pinfo().get("plan_assign", {})
        free = [d for d in sh if not self._pdf_story(d, pa)]
        add("W", "W:sheets", "Sheets", n=len(sh))
        add("W:sheets", "W:sh_free", "미지정 Sheet", n=len(free))
        for d in free:
            add("W:sh_free", f"PDF:{d['key']}", f"📄 {d['name']}", None, TYPE_KO.get(d["type"], d["type"]), "", {"pdf": d})
        done = [d for d in sh if d not in free]
        if done:
            add("W:sheets", "W:sh_set", "층 지정됨", n=len(done))
            for d in done:
                add("W:sh_set", f"PDF:{d['key']}", f"📄 {d['name']}", None,
                    f"{TYPE_KO.get(d['type'], d['type'])} · 층 {self._pdf_story(d, pa)}", "", {"pdf": d})

    def open_pdf_sheet(self, d):
        """시트 더블클릭 — 구조·건축 = 그 쪽을 도면으로 열기, 일람표 = 일람표로 가져오기"""
        if not os.path.exists(d["file"]):
            messagebox.showwarning("PDF 시트", f"파일이 없습니다:\n{d['file']}", parent=self.root)
            return
        if d["type"] == "sched":
            self.import_schedule(paths=[d["file"]])
            return
        if not self._confirm_discard():
            return
        self._ensure_2d()
        self.analysis_kind = "arch" if d["type"] == "arch" else "struct"
        self._open_pdf_go({"path": d["file"], "page": d["page"], "scale": float(d.get("scale") or self.cfg.get("pdf_scale", 100.0)),
                           "how": "auto"})

    def assign_pdf_sheet(self, d, story):
        """시트 → 층 (층별 일괄 분석에 지정 · Story 의 Tracing Drawing 에도 보임)"""
        info = self._pinfo()
        pa = info.setdefault("plan_assign", {})
        for st in [k for k, a in pa.items() if a.get("file") == d["file"] and a.get("page") == d["page"]]:
            pa.pop(st, None)
        for r in info.get("stories", []):
            if r.get("pdf_sheet") == d["key"]:
                r.pop("pdf_sheet", None)
        if story:
            pa[story] = {"file": d["file"], "page": d["page"], "rect": None, "label": d["name"], "scale": d.get("scale")}
            for r in info.get("stories", []):
                if r.get("name") == story:
                    r["pdf_sheet"] = d["key"]
        self._pinfo_save(info)
        self.log(f"PDF 시트 '{d['name']}' → " + (f"층 {story}" if story else "미지정"))
        self._works_fill()

    def _works_pdf_menu(self, mn, d):
        stories = [r.get("name") for r in sorted(self._pinfo().get("stories", []), key=lambda r: -float(r.get("level") or 0))]
        mn.add_command(label="📄 열기", command=lambda: self.open_pdf_sheet(d))
        sub = tk.Menu(mn, tearoff=0)
        for st in stories:
            sub.add_command(label=st, command=lambda st=st: self.assign_pdf_sheet(d, st))
        if not stories:
            sub.add_command(label="(층 없음 — Story 에서 층을 먼저 만드세요)", state="disabled")
        mn.add_cascade(label="층에 지정", menu=sub)
        mn.add_command(label="지정 해제 (미지정으로)", command=lambda: self.assign_pdf_sheet(d, None))
        mn.add_command(label="목록에서 빼기", command=lambda: self._pdf_remove(d))
        mn.add_separator()

    def _pdf_remove(self, d):
        self.assign_pdf_sheet(d, None)
        info = self._pinfo()
        info["pdf_sheets"] = [x for x in info.get("pdf_sheets", []) if x["key"] != d["key"]]
        self._pinfo_save(info)
        self._works_fill()

    # ---------------------------------------------------------------- 3D 에서 고치기 (삭제 · 종류 · 단면 · 크기 · 되돌리기)
    def _v3d_targets(self, elems=None):
        """선택한 3D 요소 → [(층 dict, 부재)] (부재가 들어 있는 층 도면 기준, 중복 없이)"""
        v = self.v3d
        es = sorted(v.sel_e) if elems is None else elems
        sts = [s for s in (getattr(self, "v3d_stories", None) or []) if s.get("res") is not None]
        out, seen = [], set()
        for k in es:
            m = v.md.elems[k].get("member")
            if m is None or id(m) in seen:
                continue
            seen.add(id(m))
            st = next((s for s in sts if any(x is m for x in s["res"].members)), None)
            if st is not None:
                out.append((st, m))
        return out

    def _v3d_begin(self, targets):
        """고치기 전 — 되돌리기용으로 그 층 도면 복사"""
        import copy as _copy
        snap = {}
        for st, _m in targets:
            if st["sheet_id"] not in snap:
                snap[st["sheet_id"]] = _copy.deepcopy(st["res"])
        self._v3d_undo_stack = (getattr(self, "_v3d_undo_stack", None) or [])[-19:] + [snap]

    def _v3d_commit(self, sts, keep=(), msg=""):
        """고친 층 도면 저장 → 3D 다시 만들기 → 같은 부재 다시 선택"""
        from cad_analysis.recog import topology as TP
        v = self.v3d
        for st in sts:
            TP.sync_all(st["res"])
            if st.get("sheet_id") is not None:
                db.save(st["res"], None, st.get("sheet_name") or f"{st['name']} 구조평면도", st["sheet_id"], project=self.project)
                if st["sheet_id"] == self.db_id:
                    self._reload_2d = True
        opts = {"up": v.up.get(), "copy_down": v.copy.get()}
        md = self._build3d(self.v3d_stories, opts)
        v.set_model(md, self.v3d_stories, v.issues)
        keep = set(keep)
        if keep:
            v.select([k for k, e in enumerate(md.elems) if id(e.get("member")) in keep], [], add=False)
        self._works_fill()
        if msg:
            self.log(msg)
            self.status.config(text=msg + " — 저장됨 (Ctrl+Z 되돌리기)")

    def v3d_delete(self):
        from cad_analysis.recog import topology as TP
        tg = self._v3d_targets()
        if not tg:
            self.status.config(text="3D: 지울 부재를 먼저 고르세요")
            return
        if not messagebox.askyesno("3D 삭제", f"선택한 부재 {len(tg)}개를 지울까요?\n(그 층 도면에서 지워지고 저장됩니다 · Ctrl+Z 로 되돌리기)",
                                   parent=self.root):
            return
        self._v3d_begin(tg)
        sts = []
        for st, m in tg:
            if m in st["res"].members:
                TP.delete_member(st["res"], m)
            if st not in sts:
                sts.append(st)
        self._v3d_commit(sts, msg=f"3D: 부재 {len(tg)}개 삭제")

    def v3d_kind(self, kind):
        from cad_analysis.recog import topology as TP
        tg = self._v3d_targets()
        if not tg:
            return
        self._v3d_begin(tg)
        sts, keep, n = [], [], 0
        for st, m in tg:
            if m.kind == kind or (kind == "column") != (m.kind == "column"):
                continue                    # 기둥 ↔ 선부재는 3D 에서 안 바꿈 (모양이 달라서)
            TP.change_kind(st["res"], m, kind)
            m.notes.append(f"3D에서 종류 변경 → {KIND_KO.get(kind, kind)}")
            n += 1
            keep.append(id(m))
            if st not in sts:
                sts.append(st)
        if n:
            self._v3d_commit(sts, keep, f"3D: {n}개 → {KIND_KO.get(kind, kind)}")

    def v3d_section(self, payload, sx=None, sy=None):
        """Works 의 Section / Thickness 줄을 3D 에 끌어 놓음 → 선택한 부재(없으면 놓은 자리 부재)가 그 단면으로"""
        from cad_analysis.ui.stage_ui import ST as _ST
        v = self.v3d
        elems = sorted(v.sel_e)
        if not elems and sx is not None:
            hit = v._hit(sx, sy)
            if hit and hit[0] == "e":
                elems = [hit[1]]
        tg = self._v3d_targets(elems)
        if not tg:
            self.status.config(text="3D: 바꿀 부재를 먼저 고르세요 (또는 부재 위에 놓기)")
            return
        self._v3d_begin(tg)
        sts, keep, n = [], [], 0
        sec, thk = payload.get("sec3"), payload.get("thk3")
        for st, m in tg:
            if thk is not None:
                if m.kind not in ("wall", "masonry"):
                    continue
                m.width = float(thk)
            elif sec is not None:
                is_col = sec.get("kind") == "column"
                if is_col != (m.kind == "column") or m.kind in ("wall", "masonry"):
                    continue                # 기둥 단면은 기둥에만, 보 단면은 보·거더에만
                if sec.get("mname"):
                    m.name = sec["mname"]
                    m.name_source = "user"
                if m.kind == "column":
                    m.b, m.h = max(sec["b"], sec["h"]), min(sec["b"], sec["h"])
                    m.shape = "round" if sec.get("shape") == "SR" else "rect"
                    if m.shape == "round":
                        m.diameter = m.b
                    else:
                        m.polygon = _ST._rect(m.center, m.b, m.h, m.angle)
                else:
                    m.width, m.depth = float(sec["b"]), float(sec["h"])
                    if sec.get("kind") in ("girder", "beam") and m.kind in ("girder", "beam") and m.kind != sec["kind"]:
                        m.kind = sec["kind"]            # 거더 단면 → 거더, 보 단면 → 보 (2D 끌어 놓기와 같게)
                if sec.get("design"):
                    m.design = dict(sec["design"])
            else:
                continue
            m.user = True
            m.notes.append("3D에서 단면 변경 → " + (f"두께 {thk}" if thk is not None else sec.get("name", "")))
            n += 1
            keep.append(id(m))
            if st not in sts:
                sts.append(st)
        if n:
            self._v3d_commit(sts, keep, f"3D: {n}개 → " + (f"두께 {thk} mm" if thk is not None else f"단면 {sec.get('name')}"))
        else:
            self.status.config(text="3D: 바뀐 부재 없음 (기둥 단면은 기둥에, 보 단면은 보·거더에, 두께는 벽에)")

    def v3d_edit(self):
        """선택한 부재 이름·크기 고치기"""
        tg = self._v3d_targets()
        if not tg:
            self.status.config(text="3D: 고칠 부재를 먼저 고르세요")
            return
        m0 = tg[0][1]
        w = tk.Toplevel(self.root)
        w.title(f"부재 수정 — {len(tg)}개")
        w.transient(self.root)
        w.geometry(f"+{self.root.winfo_pointerx() + 10}+{self.root.winfo_pointery() + 10}")
        w.resizable(False, False)
        f = tk.Frame(w, padx=12, pady=10)
        f.pack()
        is_col = m0.kind == "column"
        fields = [("이름", "name", m0.name or "")]
        if is_col:
            fields += [("b (mm)", "b", f"{m0.b:.0f}"), ("h (mm)", "h", f"{m0.h:.0f}")]
        elif m0.kind in ("wall", "masonry"):
            fields += [("두께 (mm)", "width", f"{m0.width:.0f}")]
        else:
            fields += [("폭 b (mm)", "width", f"{m0.width:.0f}"), ("춤 h (mm)", "depth", f"{(m0.depth or 0):.0f}")]
        vars_ = {}
        for r, (t, k, val) in enumerate(fields):
            tk.Label(f, text=t).grid(row=r, column=0, sticky="w", pady=2)
            vars_[k] = tk.StringVar(value=val)
            tk.Entry(f, textvariable=vars_[k], width=16).grid(row=r, column=1, pady=2)
        tk.Label(f, text="빈 칸은 그대로 · 같은 종류만 바뀜", fg="#64748b").grid(row=len(fields), column=0, columnspan=2, sticky="w")

        def ok():
            from cad_analysis.ui.stage_ui import ST as _ST
            self._v3d_begin(tg)
            sts, keep = [], []
            for st, m in tg:
                if (m.kind == "column") != is_col:
                    continue
                nm = vars_["name"].get().strip()
                if nm:
                    m.name, m.name_source = nm, "user"
                for k in ("b", "h", "width", "depth"):
                    if k in vars_:
                        try:
                            setattr(m, k, float(vars_[k].get()))
                        except ValueError:
                            pass
                if is_col:
                    m.b, m.h = max(m.b, m.h), min(m.b, m.h)
                    if m.shape != "round":
                        m.polygon = _ST._rect(m.center, m.b, m.h, m.angle)
                m.user = True
                m.notes.append("3D에서 수정")
                keep.append(id(m))
                if st not in sts:
                    sts.append(st)
            w.destroy()
            if keep:
                self._v3d_commit(sts, keep, f"3D: {len(keep)}개 수정")
        b = tk.Frame(w, pady=6)
        b.pack()
        tk.Button(b, text="적용", width=10, command=ok).pack(side="left", padx=4)
        tk.Button(b, text="취소", width=10, command=w.destroy).pack(side="left")
        w.bind("<Return>", lambda e: ok())

    def v3d_undo(self):
        stack = getattr(self, "_v3d_undo_stack", None) or []
        if not stack:
            self.status.config(text="3D: 되돌릴 것이 없습니다")
            return
        snap = stack.pop()
        sts = []
        for st in self.v3d_stories:
            if st.get("sheet_id") in snap:
                st["res"] = snap[st["sheet_id"]]
                sts.append(st)
        self._v3d_commit(sts, msg="3D: 되돌리기")

    def _works_rows_3d(self, add):
        """3D 탭일 때 Works 목록 (MIDAS Gen 처럼 Stories · Nodes · Elements · Properties)"""
        md = self.v3d.md
        alle = list(range(len(md.elems)))
        add("", "W", "Works", info="3D 모델", data={"elems": alle})
        add("W", "W3:st", "Stories", n=len(md.levels))
        sid = {s["name"]: s.get("sheet_id") for s in getattr(self, "v3d_stories", []) or []}
        by_st = {}
        for k, e in enumerate(md.elems):
            by_st.setdefault(e["story"], []).append(k)
        for name, lv in reversed(md.levels):
            add("W3:st", f"ST3:{name}", f"Base:{name}", None, f"{lv:+.2f} m", len(by_st.get(name, [])),
                {"elems": by_st.get(name, []), "story": name, "sheet_id": sid.get(name)})
        add("W", "W3:node", "Nodes", n=len(md.nodes), data={"nodes": list(range(len(md.nodes)))})
        add("W", "W3:elem", "Elements", n=len(md.elems), data={"elems": alle})
        groups = (("Beam (거더·보)", "#2563eb", lambda e: e["type"] == "BEAM" and e["kind"] != "column"),
                  ("Column (기둥)", "#dc2626", lambda e: e["kind"] == "column"),
                  ("Wall (벽)", "#6b7280", lambda e: e["type"] == "WALL"))
        for k, (t, c, f) in enumerate(groups):
            es = [i for i, e in enumerate(md.elems) if f(e)]
            if es:
                add("W3:elem", f"EL3:{k}", t, c, n=len(es), data={"elems": es})
        add("W", "W3:prop", "Properties")
        add("W3:prop", "W3:sec", "Section", n=len(md.secs))
        by_sec, by_thk = {}, {}
        for i, e in enumerate(md.elems):
            if e["type"] == "BEAM":
                by_sec.setdefault(e["sec"], []).append(i)
            else:
                by_thk.setdefault(e["thk"], []).append(i)
        for sc in sorted(md.secs.values(), key=lambda s: s["id"]):
            add("W3:sec", f"SEC3:{sc['id']}", f"{sc['id']} : {sc['name']}", "#16a34a",
                f"{sc['b']:.0f}×{sc['h']:.0f}", len(by_sec.get(sc["id"], [])), {"elems": by_sec.get(sc["id"], []), "sec3": sc})
        if md.thks:
            add("W3:prop", "W3:thk", "Thickness", n=len(md.thks))
            for t in sorted(md.thks):
                add("W3:thk", f"THK3:{t}", f"{t} : {t} mm", "#6b7280", "", len(by_thk.get(t, [])),
                    {"elems": by_thk.get(t, []), "thk3": t})

    def _works_stories_2d(self, add, parent="W"):
        """2D Works 의 Stories — 더블클릭 = 그 층 도면 열기"""
        try:
            sts = self._pinfo().get("stories", []) if self.project else []
        except Exception:       # noqa: BLE001
            sts = []
        if not sts:
            return
        add(parent, "W:story", "Stories", n=len(sts))
        pa = self._pinfo().get("plan_assign", {})
        byk = {d["key"]: d for d in self._pdf_sheets()}
        for r in sorted(sts, key=lambda r: -float(r.get("level") or 0)):
            cur = r.get("drawing") is not None and r.get("drawing") == self.db_id
            add("W:story", f"ST:{r.get('name')}", ("▶ " if cur else "") + f"Base:{r.get('name')}", None,
                f"{float(r.get('level') or 0):+.2f} m" + ("" if r.get("drawing") is not None else " · 도면 없음"), "",
                {"story": r.get("name"), "sheet_id": r.get("drawing")})
            a = pa.get(r.get("name")) or {}
            d = next((x for x in byk.values() if x["file"] == a.get("file") and x["page"] == a.get("page")), None)
            if d:
                add(f"ST:{r.get('name')}", f"STP:{r.get('name')}", f"📄 {d['name']}", None,
                    "PDF 시트" + (" (분석됨 — 다시 하려면 층별 일괄)" if r.get("drawing") is not None else " (층별 일괄 분석 예정)"),
                    "", {"pdf": d})

    def export_gen(self):
        """파일 › 내보내기 › GEN(txt): 층별 도면 → 3D → MIDAS Gen 텍스트"""
        if not self.project or not self._pinfo().get("stories"):
            messagebox.showinfo("GEN (txt)", "GEN 은 층 정보(Story)의 층별 도면으로 3D 모델을 만들어 내보냅니다.\n"
                                "🏢 층 정보에서 층·레벨·Tracing Drawing 을 먼저 정하세요.", parent=self.root)
            return

        def then(stories):
            md = self._build3d(stories, {"up": self.cfg.get("story_up", True),
                                         "copy_down": self.cfg.get("story_copy_down", True)})
            self._save_gen(md, stories)
        self._stories_bg(then, "층별 도면 불러오는 중 (GEN)…")

    def _save_gen(self, md, stories):
        from cad_analysis.building import building as BD
        if not md or not md.nodes:
            messagebox.showinfo("GEN (txt)", "내보낼 부재가 없습니다.", parent=self.root)
            return
        p = filedialog.asksaveasfilename(parent=self.root, title="MIDAS Gen 텍스트 (MGT) 저장", defaultextension=".mgt",
                                         filetypes=[("MIDAS Gen MGT", "*.mgt"), ("텍스트", "*.txt")],
                                         initialfile=f"{self.project or 'StrCAD'}.mgt")
        if not p:
            return
        try:
            BD.export_mgt(p, md, stories, self.project, log=self.log)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("GEN (txt)", str(e), parent=self.root)

    def goto_story_member(self, sheet_id, member_ids):
        if sheet_id is None:
            return
        if getattr(self, "view_mode", "2d") == "3d":
            self.show_2d()
        if sheet_id != self.db_id:
            if not self._confirm_discard():
                return
            self._open_db_id(sheet_id)
        if self.res is None:
            return
        ids = set(member_ids or [])
        ms = [m for m in self.res.members if m.id in ids]
        if ms:
            self.select_members(ms)
        self._works_fill()

    # ---------------------------------------------------------------- 층별 일괄 분석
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

    def _draw_plan_assign(self):
        """미리보기: 이 DXF 평면 중 층이 지정된 것에 층 이름 표시"""
        if self.dd is None or not self.project:
            return
        try:
            asg = self._pinfo().get("plan_assign", {})
        except Exception:       # noqa: BLE001
            return
        path = getattr(self.dd, "path", "")
        cv = self.cv
        for st, a in asg.items():
            if a.get("file") != path:
                continue
            x0, y0, x1, y1 = a["rect"]
            p, q = self.w2s(x0, y1), self.w2s(x1, y0)
            cv.create_rectangle(*p, *q, outline="#16a34a", width=3)
            cv.create_rectangle(p[0], p[1], p[0] + 16 + 11 * len(st) + 40, p[1] + 26, fill="#16a34a", outline="")
            cv.create_text(p[0] + 8, p[1] + 13, anchor="w", text=f"🏢 {st}", fill="white", font=(TH_FAM, 11, "bold"))

    # ---------------------------------------------------------------- 층별 검토 오류 — 도면(2D) 위 표시
    # ------------------------------------------------------------------ 층 기준점
    def pick_ref_point(self):
        """⊕ 기준점 찍기 — 지금 층 도면에서 층마다 같은 자리(예: X1-Y1 기둥 중심)를 찍으면 3D·층별 검토에서 그 점끼리 맞춤"""
        if self.mode != "result" or self.res is None:
            messagebox.showinfo("기준점", "층 도면(분석 결과)을 먼저 여세요.", parent=self.root)
            return
        if self.db_id is None:
            messagebox.showinfo("기준점", "도면을 먼저 저장(Ctrl+S)한 뒤 기준점을 찍으세요.", parent=self.root)
            return
        self._pick_ref = True
        self.cv.config(cursor="crosshair")
        self.status.config(text="⊕ 기준점: 층마다 같은 자리(예: X1-Y1 교차 기둥)를 클릭 — 가까운 절점에 붙음 · Esc 취소")
        self.root.bind("<Escape>", lambda e: self._ref_done(), add="+")

    def _ref_done(self):
        self._pick_ref = False
        try:
            self.cv.config(cursor="")
        except tk.TclError:
            pass

    def _ref_click(self, e):
        """_b1_down 에서 부름 — 클릭 자리(가까운 절점) → project_info['ref_points'][sheet_id]"""
        from cad_analysis.recog import topology as TP
        x, y = self.s2w(e.x, e.y)
        tol = 25.0 / max(self.s, 1e-9)
        nid = TP.find_node(self.res, x, y, max(tol, 50.0))
        if nid is not None:
            n = self.res.nodes[nid]
            x, y = n.x, n.y
        self._ref_done()
        self._ref_cache = {}
        info = self._pinfo()
        info.setdefault("ref_points", {})[str(self.db_id)] = [round(x, 1), round(y, 1)]
        self._pinfo_save(info)
        nm = self._story_name_of(self.db_id)
        self.log(f"⊕ 기준점 저장: {nm or self.db_name} ({x:,.0f}, {y:,.0f}) — 다른 층에서도 같은 자리를 찍으세요")
        self.status.config(text=f"기준점 저장 ({x:,.0f}, {y:,.0f}) — 층마다 같은 자리를 찍으면 3D·층별 검토가 그 점으로 맞춰짐")
        self.redraw()

    def clear_ref_point(self):
        if self.db_id is None:
            return
        info = self._pinfo()
        if (info.get("ref_points") or {}).pop(str(self.db_id), None) is not None:
            self._pinfo_save(info)
            self._ref_cache = {}
            self.log("기준점 지움")
            self.redraw()

    def _story_name_of(self, sheet_id):
        try:
            for r in self._pinfo().get("stories", []):
                if r.get("drawing") == sheet_id:
                    return r.get("name")
        except Exception:       # noqa: BLE001
            pass
        return None

    def _draw_ref_point(self):
        if self.db_id is None or self.mode != "result":
            return
        pt = (getattr(self, "_ref_cache", {}) or {}).get(self.db_id, "?")
        if pt == "?":
            pt = (self._pinfo().get("ref_points") or {}).get(str(self.db_id))
            self._ref_cache = {self.db_id: pt}
        if not pt:
            return
        sx, sy = self.w2s(pt[0], pt[1])
        cv, c = self.cv, "#db2777"
        cv.create_line(sx - 22, sy, sx + 22, sy, fill=c, width=2, tags=("ref",))
        cv.create_line(sx, sy - 22, sx, sy + 22, fill=c, width=2, tags=("ref",))
        cv.create_oval(sx - 9, sy - 9, sx + 9, sy + 9, outline=c, width=2, tags=("ref",))
        cv.create_text(sx + 12, sy - 14, text="⊕ 기준점", anchor="w", fill=c, font=(TH_FAM, 9, "bold"), tags=("ref",))

    def _draw_check_marks(self):
        """지금 도면(층)의 층별 검토 오류를 도면 위에 동그라미로 (빨강 = 오류, 주황 = 주의, 회색 = 참고)"""
        rows = getattr(self, "check_rows", None)
        if not rows or not self.cfg.get("show_check", True) or self.db_id is None:
            return
        from cad_analysis.building.building_ui import LV_COL
        cv = self.cv
        cur = getattr(self, "check_cur", None)
        for r in rows:
            if r.get("sheet_id") != self.db_id or not r.get("xys"):
                continue
            if r["level"] == "참고" and r is not cur:
                continue
            big = r is cur
            col = "#ca8a04" if big else LV_COL.get(r["level"], "#dc2626")
            rr = 16 if big else 10
            for k, (x, y) in enumerate(r["xys"][:200]):
                sx, sy = self.w2s(x, y)
                cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, outline=col, width=3 if big else 2, tags=("chk",))
                cv.create_text(sx, sy, text="!", fill=col, font=(TH_FAM, 9, "bold"), tags=("chk",))
                if big and k == 0:
                    cv.create_rectangle(sx + rr + 2, sy - 10, sx + rr + 8 + 7 * min(len(r["msg"]), 70), sy + 10,
                                        fill="#fffbeb", outline=col, tags=("chk",))
                    cv.create_text(sx + rr + 6, sy, text=r["msg"][:70], anchor="w", fill="#7c2d12",
                                   font=(TH_FAM, 9, "bold"), tags=("chk",))

    def show_check_row(self, r):
        """층별 검토 창에서 고른 오류 → 지금 도면이면 그 자리로 확대 (다른 층이면 도면을 열지 묻지 않고 안내)"""
        self.check_cur = r
        if r.get("sheet_id") != self.db_id or not r.get("xys") or self.mode != "result":
            self.redraw() if self.mode == "result" else None
            if r.get("sheet_id") != self.db_id:
                self.status.config(text=f"{r['story']} 층 도면의 오류입니다 — 더블클릭하면 그 도면을 엽니다.")
            return
        xs = [p[0] for p in r["xys"]]
        ys = [p[1] for p in r["xys"]]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        span = max(max(xs) - min(xs), max(ys) - min(ys), 6000.0) * 1.6
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.s = min(W, H) / span
        self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        self.redraw()
        self.status.config(text=f"[{r['level']}] {r['story']} · {r['loc']} — {r['msg']}")

    # ---------------------------------------------------------------- 도면에서 선택
    def select_members(self, ms):
        if self.mode != "result" or not self.res:
            return
        ms = [m for m in ms if m in self.res.members]
        if not ms:
            return
        if len(ms) == 1:
            self.msel = []
            self.select(ms[0])
        else:
            self.msel, self.sel = ms, None
            self._draw_selection()
            self._show_info(None)
        self._focus_members(ms)
        self.status.config(text=f"{len(ms)}개 선택 ({', '.join(sorted({m.name for m in ms})[:6])}) · Esc = 해제")

    def select_by_names(self, names, kinds=None):
        if self.mode != "result" or not self.res:
            self.status.config(text="결과 화면에서 도면 부재를 고를 수 있습니다.")
            return
        names = set(names)
        horz = {"girder", "beam"}
        ms = [m for m in self.res.members if m.name in names and
              (not kinds or m.kind in kinds or (m.kind in horz and kinds & horz))]
        if not ms:
            self.status.config(text="지금 도면에 " + ", ".join(sorted(names)) + " 부재가 없습니다.")
            return
        self.select_members(ms)

    # ---------------------------------------------------------------- 영역 이름
    def _region_key(self, rect):
        src = os.path.basename(getattr(self.dd, "path", "") or (self.res.source_file if self.res else "") or "")
        return f"{src}|" + ",".join(str(int(round(v / 1000.0))) for v in rect)

    def _ask_region_name(self, rect, default):
        """영역 지정 때 이름 받기 → 저장되는 도면(층) 이름 · Story 의 Tracing Drawing."""
        names = self.cfg.setdefault("region_names", {})
        key = self._region_key(rect)
        guess = names.get(key) or self._guess_region_name(rect) or default
        nm = simpledialog.askstring(
            "영역 이름", "이 영역(도면)의 이름 — 저장 이름이 되고, 층 정보(Story)의 Tracing Drawing 에서 고릅니다.\n"
            "예) B1 구조평면도, 지하1층, 3F", initialvalue=guess, parent=self.root)
        if nm is None:
            return guess
        nm = nm.strip() or guess
        names[key] = nm
        if len(names) > 300:
            for k in list(names)[:-300]:
                names.pop(k, None)
        self._save_cfg()
        return nm

    def _guess_region_name(self, rect):
        """영역 안 글자에서 '…층 … 평면도' 같은 도면 제목 찾기"""
        if self.dd is None:
            return ""
        x0, y0, x1, y1 = rect
        best = None
        for ld in self.dd.layers.values():
            for t in ld.texts:
                if not (x0 <= t.x <= x1 and y0 <= t.y <= y1):
                    continue
                s = t.text.strip()
                if ("평면도" in s or "PLAN" in s.upper()) and len(s) <= 30 and "�" not in s and "占" not in s:
                    if best is None or t.height > best[1]:
                        best = (s, t.height)
        return best[0] if best else ""


def kind_ko(k):
    return KIND_KO.get(k, k)
