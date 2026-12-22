"""🧱 Member — 부재 편집 도구 (이동 · 기둥 추가 · 선부재 추가 · 삭제). CAD Analysis 만 씀 (ui/app.py)"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk, messagebox

from cad_analysis import theme as TH
from cad_analysis.common.model import KIND_KO
from cad_analysis.recog import topology as T
from cad_analysis.ui.drawing import KO2KIND

TOOLS = (("select", "선택"), ("move", "이동"), ("add_col", "기둥 추가"), ("add_line", "선부재 추가"),
         ("delete", "삭제"))
TOOL_HELP = {
    "select": "클릭: 부재 선택 · 드래그: 화면 이동 · Delete: 선택 부재 삭제",
    "move": "절점(□)을 끌어 이동 → 다른 절점 위에 놓으면 합쳐짐(공유), 부재 위에 놓으면 T접합.\n"
            "부재 몸통을 끌면 부재 전체 이동(연결 부재는 따라 늘어남). 곡선부재 절점은 고정.",
    "add_col": "클릭한 위치(절점/그리드 교점/부재 위 스냅)에 기둥 추가. 크기는 아래 b×h, 방향은 좌표계 회전각.",
    "add_line": "시점 클릭 → 종점 클릭. 절점·그리드 교점·부재 위에 스냅되어 자동 연결. Shift: 좌표축 방향 고정, Esc: 취소",
    "delete": "클릭한 부재 삭제 (Ctrl+Z로 되돌리기)",
}


class MemberEditMixin:
    def _init_vars(self):
        super()._init_vars()
        self.tool = tk.StringVar(value="select")
        self.member_mode = tk.BooleanVar(value=False)

    def _build_edit_bar(self):
        """🧱 Member 도구줄 — 후처리 › Member 를 누르면 리본 아래에 펼쳐짐"""
        self.edit_bar = tk.Frame(self.root, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.ACCENT)
        hdr = tk.Frame(self.edit_bar, bg=TH.ACCENT)
        hdr.pack(side="left", fill="y")
        tk.Label(hdr, text="🧱\nMember\n편집", bg=TH.ACCENT, fg="white", font=(TH.FAM, 9, "bold")).pack(padx=6, pady=4)
        ttk.Button(hdr, text="✕ 닫기", width=7, command=lambda: self.toggle_member(False)).pack(padx=4, pady=(0, 4))
        eb = ttk.Frame(self.edit_bar, padding=(4, 4), style="Rib.TFrame")
        eb.pack(side="left", fill="x")
        self._rib_edit(eb)
        TH.paint_ribbon(eb)

    def _rib_edit(self, p):
        g = self._grp(p, "도구")
        for i, (k, t) in enumerate(TOOLS):
            ttk.Radiobutton(g, text=t, value=k, variable=self.tool, command=self._tool_changed,
                            style="Toolbutton").grid(row=i // 3, column=i % 3, sticky="ew", padx=1, pady=1)
        g = self._grp(p, "새 부재")
        ttk.Label(g, text="선부재").grid(row=0, column=0, sticky="w")
        self.new_kind = tk.StringVar(value=KIND_KO["girder"])
        ttk.Combobox(g, textvariable=self.new_kind, state="readonly", width=6,
                     values=[KIND_KO[k] for k in ("girder", "beam", "wall", "masonry")]).grid(row=0, column=1, sticky="w")
        ttk.Label(g, text="폭/두께").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.new_w = tk.StringVar(value="400")
        ttk.Entry(g, textvariable=self.new_w, width=6).grid(row=0, column=3, sticky="w")
        ttk.Label(g, text="기둥 b×h").grid(row=1, column=0, sticky="w")
        cf = ttk.Frame(g)
        cf.grid(row=1, column=1, columnspan=2, sticky="w")
        self.new_b = tk.StringVar(value="600")
        self.new_h = tk.StringVar(value="600")
        ttk.Entry(cf, textvariable=self.new_b, width=5).pack(side="left")
        ttk.Label(cf, text="×").pack(side="left")
        ttk.Entry(cf, textvariable=self.new_h, width=5).pack(side="left")
        ttk.Label(g, text="이름").grid(row=1, column=2, sticky="e", padx=(6, 0))
        self.new_name = tk.StringVar(value="")
        ttk.Entry(g, textvariable=self.new_name, width=6).grid(row=1, column=3, sticky="w")

        g = self._grp(p, "객체 스냅 (F3)")
        ttk.Checkbutton(g, text="사용", variable=self.os_on, command=self._os_changed).grid(row=0, column=0, sticky="w")
        labels = (("node", "절점"), ("end", "끝점"), ("mid", "중간점"), ("int", "교차점"),
                  ("per", "수직"), ("nea", "근접"), ("grid", "그리드"), ("member", "부재 위"))
        for i, (k, t) in enumerate(labels):
            ttk.Checkbutton(g, text=t, variable=self.os_modes[k], command=self._os_changed).grid(
                row=i % 2, column=1 + i // 2, sticky="w", padx=2)
        ttk.Label(g, text="감도(px)").grid(row=1, column=0, sticky="w")
        sp = ttk.Spinbox(g, from_=3, to=40, textvariable=self.snap_px, width=4, command=self._os_changed)
        sp.grid(row=1, column=0, sticky="e", padx=(52, 0))

        g = self._grp(p, "실행 취소")
        self._big(g, "↶\n되돌리기", self.undo, 7)
        self._big(g, "↷\n다시실행", self.redo, 7)
        g = self._grp(p, "도움말")
        self.tool_help = ttk.Label(g, text=TOOL_HELP["select"], foreground="#555", wraplength=250,
                                   justify="left", font=(TH.FAM, 8))
        self.tool_help.pack()

    def _edit_tab(self):
        """🧱 Member 편집 도구줄이 열려 있고 결과 화면일 때만 편집 도구가 동작."""
        return bool(self.member_mode.get()) and self.mode == "result" and self._tab_key() in ("struct", "arch")

    def toggle_member(self, on=None):
        self._ensure_2d()
        on = (not self.member_mode.get()) if on is None else on
        if on and self.mode != "result":
            messagebox.showinfo("Member", "분석이 끝난 결과(③ 노드·중심선 생성 후)나 DB에서 불러온 도면에서 편집합니다.",
                                parent=self.root)
            return
        self.member_mode.set(on)
        if on:
            if self._tab_key() not in ("struct", "arch"):
                self._goto_tab("arch" if self.analysis_kind == "arch" else "struct")
            self.edit_bar.pack(fill="x", after=self.rb)
        else:
            self.edit_bar.pack_forget()
            self.tool.set("select")
        self._tool_changed()
        self.redraw()

    def _active_tool(self):
        return self.tool.get() if self._edit_tab() else "select"

    def _tool_changed(self):
        t = self._active_tool()
        self._line_start = None
        self.tool_help.config(text=TOOL_HELP[self.tool.get()])
        self.cv.config(cursor={"select": "crosshair", "move": "fleur", "add_col": "plus", "add_line": "pencil",
                               "delete": "X_cursor"}.get(t, "crosshair"))
        if self._edit_tab():
            self.status.config(text=TOOL_HELP[self.tool.get()].split("\n")[0])

    def _tool_down(self, e):
        if self._active_tool() == "move":
            x, y = self.s2w(e.x, e.y)
            nid = T.find_node(self.res, x, y, self._tol())
            if nid is not None:
                if T.locked_node(self.res, nid):
                    self.status.config(text="곡선부재의 절점은 이동할 수 없습니다.")
                    self._mv = None
                else:
                    self._mv = {"type": "node", "nid": nid, "pushed": False}
                return
            m = self._hit(x, y)
            if m is not None and not m.curved:
                self._mv = {"type": "member", "m": m, "last": (x, y), "pushed": False}
                self.select(m)
                return
            self._mv = None

    def _tool_click(self, x, y):
        if super()._tool_click(x, y):
            return True
        t = self._active_tool()
        if t == "add_col":
            sn = self._snap_point(x, y)
            try:
                b, h = float(self.new_b.get()), float(self.new_h.get())
            except ValueError:
                messagebox.showerror("기둥 추가", "b, h에 숫자를 입력하세요.", parent=self.root)
                return True
            if sn[0] == "node" and any(m.kind == "column" and m.node == sn[1] for m in self.members):
                self.status.config(text="이미 기둥이 있는 절점입니다.")
                return True
            self._push_undo()
            nid = self._node_from_snap(sn)
            m = T.add_column(self.res, *self.res.nodes[nid].xy, b, h, self.cs.rot, 1.0,
                             name=self.new_name.get().strip())
            self._after_edit(select=m)
            return True
        if t == "add_line":
            sn = self._snap_point(x, y, ref=self._line_start[2] if self._line_start else None)
            if self._line_start is None:
                self._line_start = sn
                self.status.config(text="종점을 클릭하세요 (Shift: 축방향, Esc: 취소)")
                return True
            if self._snap and self._snap[0] == "free" and sn[0] == "free":
                sn = self._snap                       # keep ortho-constrained point
            try:
                w = float(self.new_w.get())
            except ValueError:
                messagebox.showerror("선부재 추가", "폭에 숫자를 입력하세요.", parent=self.root)
                return True
            start, self._line_start = self._line_start, None
            if math.dist(start[2], sn[2]) < 1.0:
                return True
            self._push_undo()
            n1 = self._node_from_snap(start)
            n2 = self._node_from_snap(sn)
            m = T.add_linear(self.res, KO2KIND[self.new_kind.get()], n1, n2, w, name=self.new_name.get().strip())
            self._snap = None
            self._after_edit(select=m)
            return True
        if t == "delete":
            m = self._hit(x, y)
            if m:
                self._push_undo()
                T.delete_member(self.res, m)
                self.sel = None
                self._after_edit()
            return True
        return False

    def _tool_motion(self, x, y, e):
        if super()._tool_motion(x, y, e):
            return True
        t = self._active_tool()
        if t in ("add_col", "add_line", "move") and not self._mv:
            ref = self._line_start[2] if (t == "add_line" and self._line_start) else None
            sn = self._snap_point(x, y, members=(t != "move"), ref=ref)
            if t == "add_line" and self._line_start and (e.state & 0x0001):
                sn = self._ortho(sn)
            self._snap = sn if (sn[0] != "free" or t == "add_line") else None
            if t == "move" and sn[0] != "node":
                self._snap = None
            self._draw_snap()
            return True
        return False
