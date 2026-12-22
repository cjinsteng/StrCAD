"""결과 화면 — 여러 부재 선택 · 목록 끌어 놓기로 바꾸기 · 캐드처럼 끝점(□) 잡고 노드 이동 (CadAnalysisApp Mixin)

· 부재 목록(오른쪽 트리) 더블클릭 = 그 부재들 도면 표시(선택), Esc = 해제
· 목록 줄을 끌어 도면에 놓기 = 선택한 부재(없으면 놓은 자리 부재)를 그 종류/단면으로
· Ctrl+Shift+S = 왼쪽 버튼 클릭 선택 ↔ 드래그(상자) 선택, Ctrl+클릭 = 선택에 더하기/빼기
· 선택한 부재의 끝점(□)을 끌면 노드 이동 — 다른 노드에 놓으면 합쳐지고, 부재 위에 놓으면 T접합
"""
from __future__ import annotations

import math
import tkinter as tk

from cad_analysis.recog import topology as T
from cad_analysis.common.model import KIND_KO
from cad_analysis.ui.source_ui import apply_section, dims_of, fully_inside

GRIP = "#2563eb"
MSEL = "#f97316"


class ResultSelMixin:
    def _rs_init(self):
        self.msel = []            # 여러 개 선택 (결과 화면)
        self._box = None          # 상자 선택 시작점 (화면 좌표)
        self._tree_map = {}

    # ---------------------------------------------------------------- 목록 끌어 놓기 (works.py 에서 호출)
    def _res_drop(self, payload, sx, sy):
        if self.mode != "result" or not self.res:
            return
        targets = [m for m in self.msel if m in self.res.members]
        if not targets and self.sel in self.res.members:
            targets = [self.sel]
        if not targets:
            m = self._hit(*self.s2w(sx, sy))
            targets = [m] if m else []
        if not targets:
            self.status.config(text="바꿀 부재가 없습니다 — 부재를 선택하거나 부재 위에 놓으세요.")
            return
        sec = payload if "dims" in payload else None
        self._res_apply(targets, payload["kind"], sec)

    def _res_apply(self, targets, kind, sec=None):
        self._push_undo()
        out = []
        for m in targets:
            if m not in self.res.members:
                continue
            if m.curved and kind == "column":
                continue
            nm = T.change_kind(self.res, m, kind) if kind != m.kind else m
            apply_section(nm, sec)
            out.append(nm)
        T.sync_all(self.res)
        self.msel = out if len(out) > 1 else []
        self._after_edit(select=out[0] if len(out) == 1 else None)
        if len(out) > 1:
            self.sel = None
            self.redraw()
        self.log(f"{len(out)}개 → {KIND_KO.get(kind, kind)}" + (f" · 단면 {sec.get('name') or '(미표기)'}" if sec else ""))

    def _res_delete_many(self, targets):
        self._push_undo()
        n = 0
        for m in list(targets):
            if m in self.res.members:
                T.delete_member(self.res, m)
                n += 1
        self.msel, self.sel = [], None
        self._after_edit()
        self.log(f"{n}개 삭제")

    def _res_menu(self, targets, e):
        mn = tk.Menu(self.root, tearoff=0)
        mn.add_command(label=f"선택 {len(targets)}개", state="disabled")
        mn.add_separator()
        for k in ("column", "girder", "beam", "wall", "masonry"):
            mn.add_command(label="→ " + KIND_KO[k], command=lambda k=k: self._res_apply(targets, k))
        mn.add_separator()
        mn.add_command(label="삭제", command=lambda: self._res_delete_many(targets))
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

    def _res_box_finish(self, e):
        """드래그 상자: 외곽이 상자 안에 다 들어온 부재만 선택에 더함, Shift+드래그 = 선택 취소. (메뉴 없음)"""
        x0, y0 = self._box
        self._box = None
        self.cv.delete("rubber")
        if abs(e.x - x0) < 10 or abs(e.y - y0) < 10:
            return False
        a, b = self.s2w(x0, y0), self.s2w(e.x, e.y)
        bx = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        got = [m for m in self.members if self.show[m.kind].get() and fully_inside(m, bx)]
        base = self.msel or ([self.sel] if self.sel else [])
        if e.state & 0x1:
            sel = [m for m in base if m not in got]
        else:
            sel = base + [m for m in got if m not in base]
        self.msel = sel
        self.sel = sel[0] if len(sel) == 1 else None
        self.redraw()
        self._show_info(self.sel)
        self.status.config(text=f"{len(sel)}개 선택 (드래그 = 더하기 · Shift+드래그 = 빼기 · Esc = 해제)"
                                " — 목록 줄을 끌어 놓거나 목록 오른쪽 클릭으로 바꾸세요")
        return True

    # ---------------------------------------------------------------- grips (끝점 □)
    def _grip_members(self):
        if len(self.msel) > 30:                     # 많이 고른 상태에선 끝점 □ 안 보임 (상자 선택과 안 겹치게)
            return []
        ms = list(self.msel)
        if self.sel is not None and self.sel not in ms:
            ms.append(self.sel)
        return [m for m in ms if m in self.res.members]

    def _grip_nodes(self):
        out = []
        for m in self._grip_members():
            for nid in ((m.node,) if m.kind == "column" else (m.n1, m.n2)):
                if nid is not None and nid in self.res.nodes and nid not in out:
                    out.append(nid)
        return out

    def _grip_hit(self, sx, sy):
        if self.mode != "result" or not self.res or self._survey_tab():
            return None
        best, bd = None, 9.0
        for nid in self._grip_nodes():
            gx, gy = self.w2s(*self.res.nodes[nid].xy)
            d = max(abs(gx - sx), abs(gy - sy))
            if d <= bd:
                best, bd = nid, d
        return best

    def _draw_msel_grips(self):
        if self.mode != "result" or not self.res:
            return
        cv = self.cv
        for m in self.msel[:3000]:
            if m not in self.res.members:
                continue
            if m.kind == "column":
                sx, sy = self.w2s(*m.center)
                cv.create_oval(sx - 8, sy - 8, sx + 8, sy + 8, outline=MSEL, width=3, tags="sel")
            else:
                flat = [c for p in m.polyline() for c in self.w2s(*p)]
                cv.create_line(*flat, fill=MSEL, width=4, tags="sel")
        if self._survey_tab():
            return
        for nid in self._grip_nodes():
            gx, gy = self.w2s(*self.res.nodes[nid].xy)
            cv.create_rectangle(gx - 5, gy - 5, gx + 5, gy + 5, fill=GRIP, outline="white", width=1, tags="sel")

    def _res_esc(self):
        if self.msel or self.sel:
            self.msel, self.sel = [], None
            self._draw_selection()
            self._show_info(None)
            self.status.config(text="선택 해제")
            return True
        return False


