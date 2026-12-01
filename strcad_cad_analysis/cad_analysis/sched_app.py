"""층(Story) · 일람표 분석 — CadAnalysisApp Mixin.

· 프로젝트 단위로 DB(project_info)에 저장: 층 목록(레벨·층고·도면 연결) + 일람표(파일별 부재 목록)
· 일람표는 모든 층이 한 파일에 묶여 있는 경우가 많아 프로젝트에 한 번 넣고, 층별 도면(분석)마다 매칭
· 영역 이름 = 저장되는 도면(층) 이름 → Story 의 Tracing Drawing 에서 고름
"""
from __future__ import annotations

import os
from tkinter import filedialog, messagebox, simpledialog

from . import db
from . import schedlist as SL
from .model import KIND_KO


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
        from .story_ui import StoryDialog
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
            self._pinfo_save(info)
            st = [f"{r['name']}({r['level']:+.2f})" for r in rows]
            self.log(f"층 정보 저장 [{self.project}]: " + (", ".join(st) or "(없음)"))
        StoryDialog(self.root, self.project, info, sheets, save,
                    actions={"check": self.story_check, "3d": self.view_3d})

    def current_story(self):
        from .story_ui import story_of_sheet
        return story_of_sheet(self._pinfo(), self.db_id, self.db_name)

    # ---------------------------------------------------------------- 일람표
    def open_schedule_dxf(self):
        self.import_schedule()

    def import_schedule(self):
        """일람표 가져오기 (Auto Table 로 읽음) → 프로젝트에 넣고, 지금 도면이 있으면 매칭 + 안 맞는 부재 '_Listcheck'"""
        paths = filedialog.askopenfilenames(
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
            from . import at_bridge as AB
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
        from . import at_bridge as AB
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
        from . import at_bridge as AB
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
        from .sched_edit import SchedEditDialog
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
        from .sched_edit import draw_design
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
        from .story_ui import ScheduleWindow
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
        from .story_ui import MatchWindow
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
    def _stories_bg(self, then, msg):
        """층별 도면을 불러와(백그라운드) then(stories) 호출"""
        from . import building as BD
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
        cur = (self.db_id, self.res) if self.res is not None and self.mode == "result" else None
        logs = []

        def work():
            return BD.load_stories(self.project, info, current=cur, log=logs.append)

        def done(stories):
            for m in logs:
                self.log(m)
            then(stories)
        self._run_bg(work, done, msg)

    def story_check(self):
        from . import building as BD
        from .building_ui import StoryCheckWindow

        def then(stories):
            if not any(s["res"] is not None for s in stories):
                messagebox.showinfo("층별 부재검토", "층에 연결된 도면이 없습니다 — Story 의 Tracing Drawing 을 고르세요.",
                                    parent=self.root)
                return
            rows, _ax = BD.check(stories, up=self.cfg.get("story_up", True), log=self.log)
            StoryCheckWindow(self.root, self, rows, stories, self.story_check)
        self._stories_bg(then, "층별 도면 불러오는 중…")

    def _build3d(self, stories, opts):
        from . import building as BD
        ax = BD.align(stories, log=self.log)
        return BD.build(stories, ax, self.sched_entries(), up=opts.get("up", True), copy_down=opts.get("copy_down", True),
                        log=self.log)

    def view_3d(self):
        from .building_ui import View3D

        def then(stories):
            opts = {"up": self.cfg.get("story_up", True), "copy_down": self.cfg.get("story_copy_down", True)}

            def rebuild(o):
                self.cfg["story_up"], self.cfg["story_copy_down"] = o["up"], o["copy_down"]
                self._save_cfg()
                return self._build3d(stories, o)
            md = self._build3d(stories, opts)
            View3D(self.root, self, md, stories, rebuild, lambda m: self._save_gen(m, stories), opts)
        self._stories_bg(then, "층별 도면 불러오는 중 (3D)…")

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
        from . import building as BD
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
