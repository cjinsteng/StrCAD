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
        StoryDialog(self.root, self.project, info, sheets, save)

    def current_story(self):
        from .story_ui import story_of_sheet
        return story_of_sheet(self._pinfo(), self.db_id, self.db_name)

    # ---------------------------------------------------------------- 일람표
    def open_schedule_dxf(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="일람표 DXF (보·거더·기둥 리스트) — 여러 개 선택 가능",
                                            filetypes=[("DXF", "*.dxf"), ("모든 파일", "*.*")],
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
            out = {}
            for p in paths:
                out[os.path.basename(p)] = SL.parse_dxf(p, log=logs.append)
            return out

        def done(out):
            for m in logs:
                self.log(m)
            info = self._pinfo()
            info.setdefault("schedule", {}).update({k: v for k, v in out.items() if v})
            self._pinfo_save(info)
            n = sum(len(v) for v in out.values())
            self.log(f"일람표 {len(out)}개 파일 → 부재 {n}개를 프로젝트 [{self.project}] 에 넣었습니다 "
                     "(같은 이름 파일은 바꿔 넣음)")
            self.show_schedule_list()
        self._run_bg(work, done, "일람표 읽는 중…")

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

    def match_schedule(self):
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
        rows = SL.match(self.res, es, story, log=self.log)
        self._after_edit(push=False)
        MatchWindow(self.root, self, rows, SL.unused(es, rows, story), story, self.db_name)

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
