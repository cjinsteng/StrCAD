"""층별 일괄 분석 창 — 층마다 도면(DXF 평면 영역)을 정하고, 수직재 → 수평재 → 노드·중심선을 한 번에 → 층별 연속성 검토.

· 층 고르고 ① 지금 열린 DXF 의 평면 목록에서 고르거나 ② 도면 화면에서 평면(파란 박스)을 클릭 → 그 층의 도면
· 여러 DXF 파일이면 파일을 바꿔 열고 같은 방법으로 (지정은 프로젝트에 저장됨)
· 이미 저장된 층 도면은 '저장된 도면도 다시 분석' 을 켜면 원래 DXF·영역으로 다시 분석
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

from cad_analysis import theme as TH


class BatchDialog(tk.Toplevel):
    COLS = (("story", "층", 70), ("level", "레벨(m)", 70), ("src", "분석할 도면", 420), ("state", "상태", 160))

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title("층별 일괄 분석 — 수직재 · 수평재 · 노드를 모든 층 한 번에 (상하부 연속성)")
        self.transient(master)
        self.geometry("900x520")
        info = app._pinfo()
        self.stories = sorted(info.get("stories", []), key=lambda r: -float(r.get("level") or 0))
        self.assign = dict(info.get("plan_assign", {}))
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, font=TH.FONT_B, text=f"프로젝트 [{app.project}]").pack(side="left")
        ttk.Label(top, text="   층을 고르고 → 평면을 지정 (아래 목록 또는 도면 화면에서 파란 박스 클릭)",
                  foreground=TH.MUTED).pack(side="left")
        frm = ttk.Frame(self, padding=(10, 0))
        frm.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(frm, columns=[c[0] for c in self.COLS], show="headings", selectmode="browse", height=10)
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k == "src" else "center")
        self.tv.tag_configure("set", foreground="#166534")
        self.tv.tag_configure("old", foreground="#475569")
        self.tv.tag_configure("none", foreground="#b91c1c")
        self.tv.pack(fill="both", expand=True)
        pf = ttk.Frame(self, padding=(10, 6))
        pf.pack(fill="x")
        ttk.Label(pf, text="지금 열린 DXF 의 평면:").pack(side="left")
        self.plan = tk.StringVar()
        self.plan_cb = ttk.Combobox(pf, textvariable=self.plan, state="readonly", width=46)
        self.plan_cb.pack(side="left", padx=4)
        ttk.Button(pf, text="← 이 층에 지정", command=self.assign_pick).pack(side="left")
        ttk.Button(pf, text="지정 해제", command=self.unassign).pack(side="left", padx=4)
        of = ttk.Frame(self, padding=(10, 0))
        of.pack(fill="x")
        self.redo = tk.BooleanVar(value=False)
        ttk.Checkbutton(of, text="저장된 층 도면도 원래 DXF·영역으로 다시 분석", variable=self.redo,
                        command=self.refresh).pack(side="left")
        self.match = tk.BooleanVar(value=True)
        ttk.Checkbutton(of, text="일람표 매칭 (_Listcheck)", variable=self.match).pack(side="left", padx=10)
        ttk.Label(of, text="옵션(미표기 이름 추정 · 벽/기둥 최소 크기)은 리본 '⚙ 분석 설정' 값 그대로",
                  foreground=TH.MUTED).pack(side="left", padx=6)
        bot = ttk.Frame(self, padding=10)
        bot.pack(fill="x")
        ttk.Button(bot, text="🏢 층 정보 (Story)…", command=self._story).pack(side="left")
        ttk.Button(bot, text="▶ 층별 일괄 분석 + 연속성 검토", command=self.run).pack(side="right")
        ttk.Button(bot, text="닫기", command=self.close).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._plans()
        self.refresh()
        if self.stories:
            self.tv.selection_set("0")

    # ------------------------------------------------------------------
    def _plans(self):
        a = self.app
        self.plan_items = []
        if a.dd is not None:
            for i, p in enumerate(a.plans or [], 1):
                self.plan_items.append((f"평면 {i}  ({(p[2] - p[0]) / 1000:,.0f} × {(p[3] - p[1]) / 1000:,.0f} m)", tuple(p),
                                        f"평면 {i}"))
            if a.region and not any(tuple(a.region) == it[1] for it in self.plan_items):
                self.plan_items.append(("지금 선택한 영역", tuple(a.region), a.region_name or "지정 영역"))
            self.plan_items.append(("도면 전체", tuple(a.dd.extents), "도면 전체"))
        self.plan_cb.config(values=[t for t, _r, _l in self.plan_items] or ["(DXF 를 먼저 여세요)"])
        if self.plan_items:
            self.plan_cb.current(0)

    def refresh(self):
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        for k, r in enumerate(self.stories):
            n = r.get("name", "")
            a = self.assign.get(n)
            if a:
                pg = f" · {a['page'] + 1}쪽" if a.get("page") is not None else ""
                src, tag, state = f"{os.path.basename(a['file'])}{pg} · {a.get('label', '')}", "set", "분석 예정"
            elif r.get("drawing") is not None:
                src = f"저장된 도면: {r.get('drawing_name', '')}"
                tag, state = "old", ("다시 분석" if self.redo.get() else "그대로 사용")
            else:
                src, tag, state = "(없음 — 평면을 지정하세요)", "none", "건너뜀"
            self.tv.insert("", "end", iid=str(k), tags=(tag,), values=(n, f"{float(r.get('level') or 0):+.2f}", src, state))
        if sel and self.tv.exists(sel[0]):
            self.tv.selection_set(sel[0])

    def _cur_story(self):
        sel = self.tv.selection()
        return self.stories[int(sel[0])].get("name") if sel else None

    def _set(self, rect, label):
        n = self._cur_story()
        if not n:
            messagebox.showinfo("층별 일괄 분석", "층을 먼저 고르세요.", parent=self)
            return False
        path = getattr(self.app.dd, "path", "") or ""
        self.assign[n] = {"file": path, "rect": [float(v) for v in rect], "label": label}
        self._save()
        self.refresh()
        self.app.log(f"층 {n} ← {os.path.basename(path)} · {label}")
        nxt = int(self.tv.selection()[0]) + 1
        if nxt < len(self.stories):                 # 다음 층으로
            self.tv.selection_set(str(nxt))
        self.app.redraw()
        return True

    def assign_pick(self):
        i = self.plan_cb.current()
        if i < 0 or i >= len(self.plan_items):
            return
        _t, rect, label = self.plan_items[i]
        self._set(rect, label)

    def assign_from_region(self, rect, label):
        """도면 화면에서 평면을 클릭했을 때 (app.select_region 에서 부름)"""
        return self._set(rect, label)

    def unassign(self):
        n = self._cur_story()
        if n and n in self.assign:
            del self.assign[n]
            self._save()
            self.refresh()
            self.app.redraw()

    def _save(self):
        info = self.app._pinfo()
        info["plan_assign"] = self.assign
        self.app._pinfo_save(info)

    def _story(self):
        self.close()
        self.app.open_story()

    def close(self):
        self.app._batch_dlg = None
        self.destroy()
        if self.app.mode == "preview":
            self.app.redraw()

    def run(self):
        jobs = []
        for r in self.stories:
            n = r.get("name", "")
            a = self.assign.get(n)
            if a:
                jobs.append({"story": n, "file": a["file"], "rect": tuple(a["rect"]) if a.get("rect") else None,
                             "page": a.get("page"), "scale": a.get("scale"), "label": a.get("label", ""),
                             "sheet": r.get("drawing"), "sheet_name": r.get("drawing_name", "")})
            elif self.redo.get() and r.get("drawing") is not None:
                jobs.append({"story": n, "file": None, "rect": None, "label": "", "sheet": r.get("drawing"),
                             "sheet_name": r.get("drawing_name", "")})
        if not jobs:
            messagebox.showinfo("층별 일괄 분석", "분석할 층이 없습니다 — 층마다 평면을 지정하세요.", parent=self)
            return
        self.close()
        self.app.batch_analyze(jobs, match=self.match.get())
