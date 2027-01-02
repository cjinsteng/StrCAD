"""현장조사 화면 — 검측점 그리기 · 구간 · 조사표/DXF 내보내기. BDOI Manager 만 씀 (survey/bdoi_app.py)

검측점 놓기 · 옮기기는 survey/point_ui.py, 오른쪽 입력창은 survey/record_form.py.
도면 그리기·확대·저장 같은 바탕은 ui/drawing.py, 휴대폰 파일(.strsv)은 survey/mobile_ui.py, 손상물량표는 survey/damage_ui.py
"""
from __future__ import annotations

import math
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from cad_analysis import theme as TH
from cad_analysis.building.detail_ui import DetailDialog
from cad_analysis.common import db
from cad_analysis.common import settings as S
from cad_analysis.recog.geometry import dist_point_seg, point_in_poly
from cad_analysis.sched import schedule as SC
from cad_analysis.sched.schedule_ui import SchedulePanel
from cad_analysis.survey import survey as SV

FONT = TH.FONT
SEL = TH.DRAW_SEL
SV_BG = TH.PANEL          # 오른쪽 입력창 바탕 (흰 카드)
SV_BLUE = TH.ACCENT       # 주요 버튼 (편집 · 저장)
SV_BLUE_D = TH.ACCENT_D

SV_HELP = {
    "area": "끌어서 네모로 검측점을 고르면 한꺼번에 옮기거나 복사 · 지울 수 있습니다",
    "select": "번호 원을 클릭 = 선택(오른쪽에 조사 내용) · 번호 원을 끌면 표시 위치 이동 · 다른 곳 클릭 = 부재 선택",
    "point": "점을 누른 채 끌어서 번호 자리에 놓으면 지시선 모양과 조사를 고릅니다 (point_ui.py)",
    "span": "보·거더·벽 위에서 구간 시작점 클릭 → 끝점 클릭 (같은 부재 위로 고정, Esc 취소)",
    "delete": "삭제할 검측위치(번호 원)를 클릭 (Ctrl+Z로 되돌리기)",
}


class SurveyMixin:
    INFO_MORE = ("현장조사",)

    # ------------------------------------------------------------------ 공통 화면(ui/drawing.py)에 끼워 넣기
    def _init_vars(self):
        super()._init_vars()
        self.show_survey = tk.BooleanVar(value=True)
        self.show_sketch = tk.BooleanVar(value=True)
        self.sv_tool = tk.StringVar(value="point")
        self.P = SV.purposes(self.cfg)
        self.sv_purpose = tk.StringVar(value="부재검측")
        self.sv_hidden = set(self.cfg.get("survey_hidden") or [])      # 도면에 안 그릴 용도
        self.sel_sv = None        # 고른 검측 기록 id
        self._sv_edit = None      # 편집 중인 기록(사본)
        self._sv_drag = None
        self._sv_start = None     # (member, t0, (x, y)) while placing a section
        
    def _build_side(self, right, left):
        super()._build_side(right, left)
        self._build_sv_panel(right)

    def _view_items(self):
        return (("검측위치", self.show_survey), ("스케치", self.show_sketch))

    def _survey_tab(self):
        return self._tab_key() == "survey"

    def _tab_changed(self, _e=None):
        if not hasattr(self, "status"):             # 화면을 만드는 중
            return
        super()._tab_changed(_e)
        self._sv_start = None
        if self._survey_tab():
            self.status.config(text=SV_HELP[self.sv_tool.get()].split("\n")[0])
            self.info_box.pack_forget()
            self._show_sv_right()
            self._sv_fill_form()
        elif self.sv_box.winfo_ismapped() or self.sched_box.winfo_ismapped():
            self._sv_guard()
            self.sv_box.pack_forget()
            self.sched_box.pack_forget()
            self.info_box.pack(fill="both", expand=True)

    def _result_opened(self):
        super()._result_opened()
        for r in self.res.surveys:
            SV.migrate(r)
        self.sel_sv = None
        self._sv_edit = None
        self._sv_start = self._sv_drag = None
        self._sv_fill_form()

    def _data_changed(self):
        super()._data_changed()
        if self.sel_sv is not None and not any(r["id"] == self.sel_sv for r in self.res.surveys):
            self.sel_sv = None
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        if self._survey_tab():
            self._sv_fill_form()

    def _restore(self, snap):
        self._sv_edit = None
        super()._restore(snap)

    def _confirm_discard(self):
        return self._sv_guard() and super()._confirm_discard()

    def _ctrl_s(self, event=None, as_new=False):
        """입력 중인 검측 항목을 먼저 확정하고 저장"""
        if not self.busy and self._sv_edit is not None:
            try:
                if self._sv_save_edit() is False:         # 묻는 창에서 취소 → 저장하지 않음
                    return "break"
            except Exception as e:      # noqa: BLE001
                self.log(f"현장조사 입력 저장 실패: {e}")
        return super()._ctrl_s(event, as_new)

    def _info_more(self, m):
        self.info_rows["현장조사"].set(SV.member_summary(self.res.surveys, m, self.P))

    def _draw_extra(self):
        """현장 스케치(휴대폰에서 그린 보·기둥·벽·자유선·글자) · 검측위치"""
        super()._draw_extra()
        if self.show_sketch.get() and getattr(self.res, "sketches", None):
            self._draw_sketches()
        if self.show_survey.get() and self.res.surveys:
            byid = self.res.by_id()
            for rec in self.res.surveys:
                if rec.get("purpose") not in self.sv_hidden:
                    self._draw_survey(rec, byid)

    def _draw_sel_extra(self):
        super()._draw_sel_extra()
        rec = self._sv_current() if self.mode == "result" else None
        if rec:
            self._draw_survey(rec, self.res.by_id(), hl=True)

    # ------------------------------------------------------------------ 마우스
    def _b1_down(self, e):
        self._sv_drag = None
        if not self._axpick and self.mode == "result" and self._survey_tab() and self.sv_tool.get() != "delete" \
                and not self._sv_start and self._calib is None and not self.pick_origin and not getattr(self, "_pick_ref", False):
            rec = self._sv_bubble_hit(*self.s2w(e.x, e.y))
            if rec:                                     # 번호 동그라미 끌기 = 표시 위치 옮기기
                self._press = [e.x, e.y, e.x, e.y, False]
                self._sv_drag = {"rec": rec, "pushed": False}
                return
        return super()._b1_down(e)

    def _b1_move(self, e):
        if not self._sv_drag:
            return super()._b1_move(e)
        p = self._press
        if not p or (not p[4] and abs(e.x - p[0]) + abs(e.y - p[1]) < 5):
            return
        p[4] = True
        if not self._sv_drag["pushed"]:
            self._push_undo(light=True)
            self._sv_drag["pushed"] = True
        rec = self._sv_drag["rec"]
        rec = next((r for r in self.res.surveys if r["id"] == rec["id"]), rec)
        self._sv_drag["rec"] = rec
        ax, ay = SV.anchor(rec, self.res.by_id())
        x, y = self._pt_ortho((ax, ay), self.s2w(e.x, e.y))
        rec["bx"], rec["by"] = x - ax, y - ay
        if self._sv_edit is not None and self._sv_edit["id"] == rec["id"]:      # 편집 중이면 저장해도 옮긴 자리 그대로
            self._sv_edit["bx"], self._sv_edit["by"] = rec["bx"], rec["by"]
        self.redraw_soon()                   # 끄는 동안 움직임이 쌓이면 한 번만 다시 그림

    def _b1_up(self, e):
        if not self._sv_drag:
            return super()._b1_up(e)
        dr, self._sv_drag, self._press = self._sv_drag, None, None
        if dr["pushed"]:
            self._set_dirty(True)
        self._sv_select(dr["rec"]["id"])

    def _tool_click(self, x, y):
        if super()._tool_click(x, y):
            return True
        if not self._survey_tab():
            return False
        self._survey_click(x, y)
        return True

    def _tool_motion(self, x, y, e):
        if super()._tool_motion(x, y, e):
            return True
        if not self._survey_tab():
            return False
        if self.sv_tool.get() in ("point", "span"):
            p = self._sv_locate(x, y, self._sv_start[0] if self._sv_start else None)
            self._snap = ("member", None, p[3]) if p[0] is not None else None
            self._draw_snap()
            if self._sv_start:
                a = self.w2s(*self._sv_start[2])
                b = self.w2s(*p[3])
                self.cv.create_line(*a, *b, fill=self.P.get(self.sv_purpose.get(), {}).get("color", "#d62828"),
                                    width=7, tags="snap")
            return True
        return False

    def _esc(self, _e=None):
        if self._sv_start:
            self._sv_start = None
            self._snap = None
            self._draw_snap()
            self.status.config(text="취소")
            return None
        return super()._esc(_e)

    # ------------------------------------------------------------------ 그리기
    def _draw_sketches(self):
        """휴대폰 현장 스케치 표시 (절점 연동 없음, 도면 좌표 그대로)."""
        cv = self.cv
        devs = {sk.get("dev") for sk in self.res.sketches if sk.get("kind") == "dim" and sk.get("dev") and not sk.get("deleted")}
        for sk in self.res.sketches:
            if sk.get("deleted"):
                continue
            p = sk.get("pts") or []
            col = sk.get("color") or "#e11d48"
            kind = sk.get("kind")
            tag = ("sketch",)
            try:
                if kind in ("beam", "wall") and len(p) >= 4:
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    thick = float(sk.get("t") or 200) if kind == "wall" else float(sk.get("w") or 400)
                    L = math.hypot(p[2] - p[0], p[3] - p[1]) or 1
                    nx, ny = -(p[3] - p[1]) / L * thick / 2, (p[2] - p[0]) / L * thick / 2
                    band = [self.w2s(p[0] + nx, p[1] + ny), self.w2s(p[2] + nx, p[3] + ny),
                            self.w2s(p[2] - nx, p[3] - ny), self.w2s(p[0] - nx, p[1] - ny)]
                    wpx = thick * self.s
                    if kind == "wall" and wpx >= 5:
                        cv.create_polygon(*[c for q in band for c in q], fill=col, stipple="gray50", outline=col, tags=tag)
                    elif kind == "beam" and sk.get("dbl") and wpx >= 3:          # 복선 보
                        cv.create_line(*band[0], *band[1], fill=col, width=2, tags=tag)
                        cv.create_line(*band[3], *band[2], fill=col, width=2, tags=tag)
                        cv.create_line(*a, *b, fill=col, width=1, dash=(6, 3), tags=tag)
                    else:
                        cv.create_line(*a, *b, fill=col, width=9 if kind == "wall" else 4, capstyle="round",
                                       stipple="gray75" if kind == "wall" else "", tags=tag)
                        if kind == "beam":
                            for q in (a, b):
                                cv.create_oval(q[0] - 3, q[1] - 3, q[0] + 3, q[1] + 3, fill=col, outline="", tags=tag)
                    if sk.get("name") and math.hypot(b[0] - a[0], b[1] - a[1]) > 30:
                        cv.create_text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - max(9, wpx / 2 + 7), text=sk["name"],
                                       fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "column" and len(p) >= 4:
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    cv.create_rectangle(*a, *b, outline=col, width=2, fill=col, stipple="gray25", tags=tag)
                    cv.create_line(*a, *b, fill=col, tags=tag)
                    cv.create_line(a[0], b[1], b[0], a[1], fill=col, tags=tag)
                    w, h = sk.get("b") or abs(p[2] - p[0]), sk.get("h") or abs(p[3] - p[1])
                    if abs(b[0] - a[0]) > 22:
                        cv.create_text((a[0] + b[0]) / 2, min(a[1], b[1]) - 3, anchor="s",
                                       text=(f"{sk['name']} " if sk.get("name") else "") + f"{w:.0f}×{h:.0f}",
                                       fill=col, font=(TH.FAM, 8, "bold"), tags=tag)
                elif kind == "dim" and sk.get("dev") and len(p) >= 4:     # (v2.116) 전개도 구간 = 굵은 선 + 삼각형
                    self._draw_dev_mark(sk["dev"], self.w2s(p[0], p[1]), self.w2s(p[2], p[3]), SV.dev_color(sk), tag)
                elif kind == "dim" and len(p) >= 4:             # 치수 (값은 그릴 때 저장한 mm)
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
                    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                    cv.create_line(*a, *b, fill=col, width=1.5, tags=tag)
                    for q in (a, b):
                        cv.create_line(q[0] - (ux + uy) * 5, q[1] - (uy - ux) * 5, q[0] + (ux + uy) * 5, q[1] + (uy - ux) * 5,
                                       fill=col, width=2, tags=tag)
                        cv.create_line(q[0] + uy * 8, q[1] - ux * 8, q[0] - uy * 8, q[1] + ux * 8, fill=col, tags=tag)
                    ang = -math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                    if ang > 90 or ang < -90:
                        ang += 180
                    val = sk.get("val") or math.hypot(p[2] - p[0], p[3] - p[1])
                    cv.create_text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 9,
                                   text=f"{float(val):,.0f}", angle=ang, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "free" and len(p) >= 6 and sk.get("fill"):     # 휴대폰 사각형·다각형·자유형: 채움 (솔리드 / 해치)
                    spts = [c for i in range(0, len(p) - 1, 2) for c in self.w2s(p[i], p[i + 1])]
                    if sk.get("hatch") == "none":                       # (v2.76) 채움 없음 = 테두리만
                        cv.create_polygon(*spts, fill="", outline=col, width=2, tags=tag)
                    elif sk.get("hatch"):
                        cv.create_polygon(*spts, fill="", outline=col, width=2, tags=tag)
                        for seg in hatch_segments(spts, sk["hatch"]):
                            cv.create_line(*seg, fill=col, width=1, tags=tag)
                    else:
                        cv.create_polygon(*spts, fill=col, stipple="gray25", outline=col, width=2, tags=tag)
                elif kind == "free" and len(p) >= 4:
                    cv.create_line(*[c for i in range(0, len(p) - 1, 2) for c in self.w2s(p[i], p[i + 1])],
                                   fill=col, width=2.5, capstyle="round", joinstyle="round", tags=tag)     # (v2.110) 어플처럼 꺾인 선 그대로 — smooth 면 네모가 둥글어짐
                elif kind == "axis" and len(p) >= 4:          # X·Y 축(그리드) + 양 끝 버블
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    cv.create_line(*a, *b, fill=col, width=1.5, dash=(12, 4, 2, 4), tags=tag)
                    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
                    ux, uy, R = (b[0] - a[0]) / L, (b[1] - a[1]) / L, 12
                    for q, sg in ((a, -1), (b, 1)):
                        cx, cy = q[0] + ux * R * sg, q[1] + uy * R * sg
                        cv.create_oval(cx - R, cy - R, cx + R, cy + R, outline=col, fill="white", width=2, tags=tag)
                        cv.create_text(cx, cy, text=sk.get("text", ""), fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "text" and sk.get("dev") and len(p) >= 2:     # 예전(v2.75) 전개도 이름 글자 — 구간이 있으면 구간 표시가 대신 그림
                    if sk["dev"] not in devs:
                        self._draw_dev_name(sk.get("text") or sk["dev"], *self.w2s(p[0], p[1]), col, tag)
                elif kind == "text" and len(p) >= 2:
                    x, y = self.w2s(p[0], p[1])
                    fpx = -int(max(9, min(300, float(sk.get("h") or 0) * self.s))) if sk.get("h") else 10      # (v2.76) 손글씨 글자 = 높이(mm)
                    cv.create_text(x, y, text=sk.get("text", ""), fill=col, font=(TH.FAM, fpx, "bold"), tags=tag)
                if sk.get("inspector") and kind not in ("axis", "dim") and not sk.get("dev") and len(p) >= 2:        # 작성자 서명
                    ex, ey = self.w2s(p[-2], p[-1]) if kind != "column" else self.w2s((p[0] + p[2]) / 2, min(p[1], p[3]))
                    sx0, sy0 = self.w2s(p[0], p[1])
                    if kind in ("column", "text") or math.hypot(ex - sx0, ey - sy0) > 40:
                        cv.create_text(ex, ey + 11, text="✍ " + sk["inspector"], fill="#64748b", font=(TH.FAM, 7, "italic"), tags=tag)
            except tk.TclError:
                pass

    def _draw_dev_mark(self, name, a, b, col, tag):
        """(v2.116) 전개도 구간: 굵은 선 + 선을 바라보는 삼각형(안에 이름). 삼각형은 첫 점 → 둘째 점 방향의 오른편 (어플 sketch.js devMark 와 같은 모양)."""
        L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2

        def at(n, u=0):                                 # n = 선에서 오른편으로 · u = 선 방향으로 (화면 px, 아래가 +y)
            return mx - uy * n + ux * u, my + ux * n + uy * u
        self.cv.create_line(*a, *b, fill=col, width=7, capstyle="butt", tags=tag)
        self.cv.create_polygon(*at(5.5), *at(26.5, 12.5), *at(26.5, -12.5), fill="", outline=col, width=1.75, joinstyle="miter", tags=tag)
        t = str(name)
        self.cv.create_text(*at(19.6), text=t, fill=col, font=(TH.FAM, -(7 if len(t) > 2 else 9 if len(t) > 1 else 11), "bold"), tags=tag)

    def _draw_dev_name(self, name, x, y, col, tag):
        """(v2.110) 예전(v2.75) 전개도 이름 글자(A, B …) — 흰 바탕 네모 안 글자, 화면 기준 똑바로."""
        w = max(28, len(str(name)) * 13 + 14) / 2
        self.cv.create_rectangle(x - w, y - 14, x + w, y + 14, fill="white", outline=col, width=2, tags=tag)
        self.cv.create_text(x, y, text=str(name), fill=col, font=(TH.FAM, 12, "bold"), tags=tag)

    def _draw_sv_line(self, rec, col, tag, hl):
        """(v2.125) 어플 기울기(굵은 화살표 · 1/n 등급) · 부동침하(점 · 높이 · 거리 · 기울기 1/n)"""
        cv, v, (hs, seg, res_t) = self.cv, [self.w2s(*q) for q in SV.line_pts(rec)], SV.line_labels(rec)
        if rec.get("purpose") == "기울기":
            cv.create_line(*v[0], *v[-1], fill=col, width=10 if hl else 8, arrow="last", arrowshape=(22, 24, 9), tags=tag)
            if res_t:
                cv.create_text(v[-1][0], v[-1][1] + (-16 if v[-1][1] <= v[0][1] else 18), text=res_t, fill=col, font=(TH.FAM, 11, "bold"), tags=tag)
            return
        cv.create_line(*[c for q in v for c in q], fill=col, width=4 if hl else 2, tags=tag)
        for (a, b), (t, dh) in zip(zip(v, v[1:]), seg):
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 62:
                continue
            an = math.degrees(math.atan2(a[1] - b[1], b[0] - a[0]))
            an = an - 180 if an > 90 else an + 180 if an <= -90 else an
            nx, ny = math.sin(math.radians(an)), math.cos(math.radians(an))      # 선 아래쪽 (화면)
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            cv.create_text(cx - nx * 10, cy - ny * 10, text=t, angle=an, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
            if dh:
                cv.create_text(cx + nx * 11, cy + ny * 11, text=dh, angle=an, fill="#b91c1c", font=(TH.FAM, 9, "bold"), tags=tag)
        for i, (x, y) in enumerate(v):
            cv.create_oval(x - 8, y - 8, x + 8, y + 8, fill=col, outline="white", tags=tag)
            cv.create_text(x, y, text=str(i + 1), fill="white", font=(TH.FAM, 8, "bold"), tags=tag)
            if hs[i]:
                cv.create_text(x, y - 18, text=hs[i], fill="#111827", font=(TH.FAM, 10, "bold"), tags=tag)

    def _draw_survey(self, rec, byid, hl=False):
        cv = self.cv
        col = self.P.get(rec.get("purpose"), {}).get("color", "#d62828")
        if not SV.is_placed(rec):
            return
        g = SV.geometry(rec, byid)
        tag = ("survey", f"sv{rec['id']}") + (("sel",) if hl else ())
        if SV.line_pts(rec):
            self._draw_sv_line(rec, col, tag, hl)
        if g[0] == "area":
            x0, y0, x1, y1 = g[1]
            a, b = self.w2s(x0, y1), self.w2s(x1, y0)
            pl = SV.poly_pts(rec)
            if pl:                                  # 다각형 영역
                flat = [c for q in pl for c in self.w2s(*q)]
                cv.create_polygon(*flat, fill=col, stipple="gray25" if hl else "gray12", outline="", tags=tag)
                cv.create_polygon(*flat, fill="", outline=col, width=3 if hl else 2, dash=(10, 5), tags=tag)
            else:
                cv.create_rectangle(*a, *b, fill=col, stipple="gray25" if hl else "gray12", outline="", tags=tag)
                cv.create_rectangle(*a, *b, outline=col, width=3 if hl else 2, dash=(10, 5), tags=tag)
            fl = rec.get("fields") or {}
            w, h = b[0] - a[0], b[1] - a[1]
            if w > 80 and h > 24:
                lines = [x for x in (rec.get("name") or "", fl.get("use"),
                                     " ".join(x for x in (fl.get("fin"), f"{fl['fin_t']}mm" if fl.get("fin_t") else "") if x),
                                     fl.get("ceil"), SV.load_text(fl)) if x]
                lines = lines[:max(1, int(h // 16))]
                cy = (a[1] + b[1]) / 2 - (len(lines) - 1) * 8
                for i, t in enumerate(lines):
                    cv.create_text((a[0] + b[0]) / 2, cy + i * 16, text=t, fill=col, width=w - 8,
                                   font=(TH.FAM, 9, "bold"), tags=tag)
            px, py = self.w2s(*SV.anchor(rec, byid))
        elif g[0] == "span":
            a, b = self.w2s(*g[1]), self.w2s(*g[2])
            cv.create_line(*a, *b, fill=col, width=7 if not hl else 11, capstyle="butt", tags=tag)
            for q in (a, b):
                cv.create_line(q[0] - 1, q[1] - 1, q[0] + 1, q[1] + 1, fill=col, width=12, capstyle="round", tags=tag)
            px, py = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        else:
            px, py = self.w2s(*g[1])
            if rec.get("mark") not in ("arrow", "none"):
                cv.create_oval(px - 3, py - 3, px + 3, py + 3, fill=col, outline=col, tags=tag)
        bx, by = self.w2s(*SV.bubble(rec, byid))
        r = 11 if not hl else 13
        # leader from the bubble edge to the point (휴대폰에서 '화살표'를 고르면 끝이 화살표)
        d = 0 if SV.leader_free(rec) else math.hypot(px - bx, py - by)   # 지시선없음(어플 v2.122) · 하중조사(번호는 영역 위)
        if d > r:
            arr = {"arrow": "last", "arrowshape": (11, 13, 5)} if rec.get("mark") == "arrow" else {}
            cv.create_line(bx + (px - bx) * r / d, by + (py - by) * r / d, px, py, fill=col, width=2, tags=tag, **arr)
        eql = SV.eq_labels(rec) if (self.P.get(rec.get("purpose")) or {}).get("equip") else []
        if eql:                                        # 장비조사(어플 v2.75): 빨간 글자 상자 PH-10 / CO-10 / RC-01
            hw2 = max(len(t) for t in eql) * 3.8 + 6
            hh2 = len(eql) * 7 + 4
            cv.create_rectangle(bx - hw2, by - hh2, bx + hw2, by + hh2, fill="white", outline=col, width=2 if not hl else 3, tags=tag)
            if hl:
                cv.create_rectangle(bx - hw2 - 4, by - hh2 - 4, bx + hw2 + 4, by + hh2 + 4, outline=SEL, width=3, tags=tag)
            for i, t in enumerate(eql):
                cv.create_text(bx, by - hh2 + 4 + 7 + i * 14, text=t, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
            return
        txt = str(rec.get("label") or rec.get("no", ""))
        hw = max(r, len(txt) * 4 + 6)                  # 균열 번호(CR1 …)는 알약 모양
        if hw > r:
            wd = 3 if not hl else 4
            cv.create_rectangle(bx - hw + r, by - r, bx + hw - r, by + r, fill="white", outline="", tags=tag)
            for cx0 in (bx - hw, bx + hw - 2 * r):
                cv.create_oval(cx0, by - r, cx0 + 2 * r, by + r, fill="white", outline="", tags=tag)
            cv.create_arc(bx - hw, by - r, bx - hw + 2 * r, by + r, start=90, extent=180, outline=col, width=wd, style="arc", tags=tag)
            cv.create_arc(bx + hw - 2 * r, by - r, bx + hw, by + r, start=-90, extent=180, outline=col, width=wd, style="arc", tags=tag)
            for yy in (by - r, by + r):
                cv.create_line(bx - hw + r, yy, bx + hw - r, yy, fill=col, width=wd, tags=tag)
        else:
            cv.create_oval(bx - r, by - r, bx + r, by + r, fill="white", outline=col, width=3 if not hl else 4, tags=tag)
        if hl:
            cv.create_oval(bx - hw - 4, by - r - 4, bx + hw + 4, by + r + 4, outline=SEL, width=3, tags=tag)
        cv.create_text(bx, by, text=txt, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)

    # ------------------------------------------------------------------ 검측위치
    def _sv_tool_changed(self):
        self._sv_start = None
        self._snap = None
        self.status.config(text=SV_HELP[self.sv_tool.get()].split("\n")[0])
        self._draw_snap()

    def _sv_current(self):
        if self.sel_sv is None or not self.res:
            return None
        return next((r for r in self.res.surveys if r["id"] == self.sel_sv), None)

    def _sv_hit(self, x, y):
        """Record whose number bubble (or point / section) is under the cursor."""
        if not self.show_survey.get() or not self.res:
            return None
        byid = self.res.by_id()
        best = None
        for rec in self.res.surveys:
            if rec.get("purpose") in self.sv_hidden or not SV.is_placed(rec):
                continue
            bx, by = SV.bubble(rec, byid)
            d = math.hypot(x - bx, y - by) * self.s - 12          # px outside the bubble
            g = SV.geometry(rec, byid)
            if g[0] == "area":                                     # 테두리 근처만 (안쪽은 다른 검측점 찍기)
                x0, y0, x1, y1 = g[1]
                d2 = min(dist_point_seg(x, y, *q)[0] for q in ((x0, y0, x1, y0), (x1, y0, x1, y1),
                                                               (x1, y1, x0, y1), (x0, y1, x0, y0))) * self.s - 5
            elif g[0] == "span":
                d2 = dist_point_seg(x, y, *g[1], *g[2])[0] * self.s - 5
            else:
                d2 = math.hypot(x - g[1][0], y - g[1][1]) * self.s - 5
            d = min(d, d2)
            if d <= 2 and (best is None or d < best[0]):
                best = (d, rec)
        return best[1] if best else None

    def _sv_bubble_hit(self, x, y):
        if not self.show_survey.get() or not self.res:
            return None
        byid = self.res.by_id()
        for rec in reversed(self.res.surveys):
            if rec.get("purpose") in self.sv_hidden or not SV.is_placed(rec):
                continue
            bx, by = SV.bubble(rec, byid)
            if math.hypot(x - bx, y - by) * self.s <= 13:
                return rec
        return None

    def _sv_locate(self, x, y, only=None):
        """Where a click lands: (member, t, (dx, dy) for columns, point on member axis)."""
        tol = 15 / self.s
        if only is not None:                    # 2nd click of a section: project on the same member
            d, t = dist_point_seg(x, y, *only.p1, *only.p2)
            t = min(1.0, max(0.0, t))
            return (only, t, None, (only.p1[0] + (only.p2[0] - only.p1[0]) * t,
                                    only.p1[1] + (only.p2[1] - only.p1[1]) * t))
        best = None          # (distance, member, t)
        for m in self.members:
            if not self.show[m.kind].get():
                continue
            if m.kind == "column":
                if m.polygon and point_in_poly(x, y, m.polygon):
                    return (m, None, (x - m.center[0], y - m.center[1]), (x, y))
                d = math.dist((x, y), m.center)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, m, None)
                continue
            if m.curved:
                continue
            d, t = dist_point_seg(x, y, *m.p1, *m.p2)
            if d <= max(tol, m.width / 2) and (best is None or d < best[0]):
                best = (d, m, min(1.0, max(0.0, t)))
        if best:
            _, m, t = best
            if m.kind == "column":
                return (m, None, (0.0, 0.0), m.center)
            return (m, t, None, (m.p1[0] + (m.p2[0] - m.p1[0]) * t, m.p1[1] + (m.p2[1] - m.p1[1]) * t))
        return (None, None, None, (x, y))

    def _sv_new(self, m, t0, t1, p, dxy=None):
        if not self._sv_guard():
            return
        purpose = self.sv_purpose.get()
        if purpose not in self.P:
            purpose = "부재검측"
        rec = SV.new_record(self.res.surveys, purpose, m, t0, t1, p[0], p[1], bubble=(20 / self.s, 24 / self.s))
        rec["inspector"] = self.cfg.get("inspector", "")
        if dxy:
            rec["dx"], rec["dy"] = dxy
        self._push_undo(light=True)
        self.res.surveys.append(rec)
        self.log(f"검측위치 #{rec['no']} 추가 ({purpose}) — {SV.position_text(rec, self.res.by_id())}")
        if m is None:
            self.status.config(text="부재가 없는 위치입니다 — 좌표만 기록합니다.")
        self._set_dirty(True)
        self._sv_select(rec["id"])
        self._sv_begin_edit()             # new location → straight into editing

    def _sv_vis_build(self):
        """현장조사 후 › 👁 표시할 조사 — 용도별로 도면에 보이기/숨기기 (따로 또는 같이)."""
        mn = self.sv_vis_menu
        mn.delete(0, "end")
        mn._vars = []
        cnt = {}
        for r in (self.res.surveys if self.res else []):
            cnt[r.get("purpose")] = cnt.get(r.get("purpose"), 0) + 1
        for name in self.P:
            v = tk.BooleanVar(value=name not in self.sv_hidden)
            mn.add_checkbutton(label=f"{name}  ({cnt.get(name, 0)}건)", variable=v, onvalue=True, offvalue=False,
                               command=lambda n=name, v=v: self._sv_set_visible(n, v.get()))
            mn._vars.append(v)
        mn.add_separator()
        mn.add_command(label="모두 보기", command=lambda: self._sv_set_visible(None, True))
        for name in self.P:
            mn.add_command(label=f"{name}만 보기", command=lambda n=name: self._sv_only(n))

    def _sv_set_visible(self, name, on):
        if name is None:
            self.sv_hidden.clear()
        elif on:
            self.sv_hidden.discard(name)
        else:
            self.sv_hidden.add(name)
        self.cfg["survey_hidden"] = sorted(self.sv_hidden)
        S.save(self.cfg)
        self.redraw()

    def _sv_only(self, name):
        self.sv_hidden = {n for n in self.P if n != name}
        self._sv_set_visible(name, True)

    def _survey_click(self, x, y):
        """누르기 = 고르기 · 구간 검측 두 점 (새 검측점은 끌어서 — point_ui.py)"""
        tool = self.sv_tool.get()
        hit = self._sv_hit(x, y)
        if hit and not self._sv_start:
            self._sv_select(hit["id"])
            return
        if tool == "select":
            if not self._sv_guard():
                return
            self.sel_sv = None
            self.select(self._hit(x, y))
            self._sv_fill_form()
            return
        if tool != "span" or (self.P.get(self.sv_purpose.get()) or {}).get("area"):
            return
        # section: two clicks on one linear member
        if self._sv_start is None:
            m, t, _dxy, p = self._sv_locate(x, y)
            if m is None or m.kind == "column":
                self.status.config(text="검측구간은 보·거더·벽 위에서 시작하세요.")
                return
            self._sv_start = (m, t, p)
            self.select(m)
            self.status.config(text=f"{m.display_name()} #{m.id} 위에서 구간 끝점을 클릭하세요 (Esc 취소)")
            return
        m, t0, p0 = self._sv_start
        self._sv_start = None
        self._snap = None
        _m, t1, _dxy, p1 = self._sv_locate(x, y, only=m)
        if abs(t1 - t0) * m.length_cc < 50:
            self.status.config(text="구간이 너무 짧습니다.")
            self._draw_snap()
            return
        a, b = sorted((t0, t1))
        self._sv_new(m, a, b, ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2))

    def _sv_select(self, sid, center=False):
        if getattr(self, "_sched_on", False):
            self._sched_on = False
            self._show_sv_right()
        if sid != self.sel_sv and not self._sv_guard():
            return
        self.sel_sv = sid
        rec = self._sv_current()
        if rec is None:
            return
        m = self.res.by_id().get(rec.get("member"))
        self.sel = m
        self._show_info(m)
        if center and SV.is_placed(rec):
            x, y = SV.anchor(rec, self.res.by_id())
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            sx, sy = self.w2s(x, y)
            if not (60 < sx < W - 60 and 60 < sy < H - 60):
                self.ox, self.oy = x - W / 2 / self.s, y + H / 2 / self.s
                self.redraw()
        self._draw_selection()
        self._sv_fill_form()
        if getattr(self, "sv_scroll", None) is not None:
            self.sv_scroll.yview_moveto(0)

    def _sv_delete(self, rec):
        return self._pt_erase([rec])

    # ------------------------------------------------------------------ 오른쪽 입력창
    def _build_sv_panel(self, parent):
        box = tk.Frame(parent, bg=SV_BG)
        self.sv_box = box
        head = tk.Frame(box, bg=SV_BG)
        head.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(head, text="현장조사", bg=SV_BG, font=(TH.FAM, 12, "bold")).pack(side="left")
        self.sv_mode_lbl = tk.Label(head, text="", bg=SV_BG, fg=TH.SEL_INK, font=(TH.FAM, 9, "bold"))
        self.sv_mode_lbl.pack(side="right")
        self.sv_pos_lbl = tk.Label(box, text="", bg=SV_BG, fg=TH.MUTED, font=FONT, justify="left", wraplength=360,
                                   anchor="w")
        self.sv_pos_lbl.pack(fill="x", padx=8)
        # 아래 고정 버튼줄 (위치 삭제 · 편집/저장 · 닫기) — 입력 칸이 길어도 항상 보이게 먼저 아래에 붙임
        self.sv_act = tk.Frame(box, bg=SV_BG)
        self.sv_act.pack(fill="x", side="bottom", padx=8, pady=(4, 8))
        # 입력 칸 — 길어지면 굴려서 (균열·손상 입력 · 추가사항 그림)
        sc = tk.Frame(box, bg=SV_BG)
        sc.pack(fill="both", expand=True, padx=(8, 0), pady=4)
        cvs = tk.Canvas(sc, bg=SV_BG, highlightthickness=0)
        ysb = ttk.Scrollbar(sc, orient="vertical", command=cvs.yview)
        cvs.configure(yscrollcommand=ysb.set)
        ysb.pack(side="right", fill="y")
        cvs.pack(side="left", fill="both", expand=True)
        self.sv_form = tk.Frame(cvs, bg=SV_BG)
        win = cvs.create_window(0, 0, window=self.sv_form, anchor="nw")
        self.sv_form.bind("<Configure>", lambda e: cvs.configure(scrollregion=cvs.bbox("all")))
        cvs.bind("<Configure>", lambda e: cvs.itemconfigure(win, width=e.width - 4))

        def _wheel(e, c=cvs):
            if c.winfo_exists() and c.bbox("all") and c.bbox("all")[3] > c.winfo_height():
                c.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        for w_ in (cvs, self.sv_form):
            w_.bind("<Enter>", lambda e, c=cvs: (c.bind_all("<MouseWheel>", _wheel), c.bind_all("<Button-4>", _wheel), c.bind_all("<Button-5>", _wheel)))
            w_.bind("<Leave>", lambda e, c=cvs: None if e.detail == "NotifyInferior" else      # 안쪽 칸 · 사진 위로 간 것 = 계속 굴림
                    (c.unbind_all("<MouseWheel>"), c.unbind_all("<Button-4>"), c.unbind_all("<Button-5>")))
        self.sv_scroll = cvs
        self._sv_edit = None          # working copy while editing
        self._sv_fill_form()
        self._sched_on = False        # 오른쪽 창을 '부재일람 ↔ 현장검측' 비교표로
        self.sched_box = SchedulePanel(parent, self, on_close=lambda: self.toggle_schedule(False))

    # ---- 부재리스트 (right panel, 현장조사)
    def toggle_schedule(self, on=None):
        on = (not self._sched_on) if on is None else on
        if on and self.res is None:
            messagebox.showinfo("부재리스트", "먼저 도면을 여세요.", parent=self.root)
            return
        if on and not self._sv_guard():
            return
        self._sched_on = on
        if not self._survey_tab():
            self._goto_tab("survey")
        self._show_sv_right()

    def _show_sv_right(self):
        if self._sched_on:
            self.sv_box.pack_forget()
            if not self.sched_box.winfo_ismapped():
                self.sched_box.pack(fill="both", expand=True)
            if self.res is not None and not getattr(self.res, "schedule", None):
                self.res.schedule = []
                a, _u = SC.merge_estimate(self.res.schedule, self.res)
                if a:
                    self.log(f"부재리스트: 도면에서 {a}개 부재 추정")
            self.sched_box.refresh()
        else:
            self.sched_box.pack_forget()
            if not self.sv_box.winfo_ismapped():
                self.sv_box.pack(fill="both", expand=True)

    def _sv_open_record(self, sid):
        self.toggle_schedule(False)
        self._sv_select(sid, center=True)

    def _sched_entry(self, rec):
        sch = getattr(self.res, "schedule", None) or []
        k, n = SC.split_name(rec.get("name", ""))
        return SC.find(sch, k, n) if n else None

    def _sv_detail(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))

        def save(upd):
            if self._sv_edit is not e:
                return
            e.update(upd)
            r = (upd.get("calc") or {}).get("result")
            self.log(f"검측위치 #{e['no']} 상세입력" + (f" — {r['summary']}" if r else "") + " (저장을 누르면 확정)")
            self._sv_fill_form()
        DetailDialog(self.root, e, m, self._sched_entry(e), save)

    def _sv_close(self):
        """입력 창 닫기 — 선택 풀기 (편집 중이면 저장할지 물어봄)"""
        if not self._sv_guard():
            return
        self.sel_sv = None
        self._sv_fill_form()
        self.redraw()

    def _sv_set(self, key, val):
        if self._sv_begin_edit(fill=False):
            self._sv_edit[key] = val

    def _sv_set_field(self, key, val):
        """칸 값 넣기 — 입력창은 다시 그리지 않음 (부르는 쪽에서 _sv_fill_form)"""
        if self._sv_begin_edit(fill=False):
            self._sv_edit.setdefault("fields", {})[key] = val

    def _sv_add_purpose(self):
        def save(name, fields, **flags):
            if name in self.P:
                messagebox.showinfo("용도 추가", "이미 있는 용도입니다.", parent=self.root)
                return
            SV.add_purpose(self.cfg, name, fields, **flags)
            self._sv_purposes_changed()
            self.sv_purpose.set(name)
            self._sv_fill_form()
            self.log(f"용도 추가: {name}")
        SV.PurposeDialog(self.root, save)

    def _sv_purposes_changed(self):
        S.save(self.cfg)
        self.P = SV.purposes(self.cfg)
        self.sv_purpose_cb["values"] = [k for k, v in self.P.items() if not v.get("line")]

    # ------------------------------------------------------------------ 내보내기
    def survey_export(self):
        if not self.res or not self.res.surveys:
            messagebox.showinfo("조사표", "검측위치가 없습니다.", parent=self.root)
            return
        base = (self.db_name or os.path.splitext(os.path.basename(self.res.source_file))[0]) + "_현장조사.csv"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".csv", initialfile=base,
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = SV.export_csv(path, self.res.surveys, self.res.by_id(), self.P, floor=self.db_name)
            self.log(f"조사표 저장: 검측위치 {n}개 → {path}")

    def _dxf_why(self):
        """DXF 바탕마다 지금 못 고르는 까닭 {바탕: 글} + 처음에 골라 둘 바탕 + 겹친 전차 표시가 있나 (BDOI: bdoi_app.py)"""
        return {"prev": "전차도면이 없습니다.", "mono": "전차도면이 없습니다."}, "orig", False

    def _dxf_parts(self, kind, over):
        """고른 바탕 → (바탕 도면 [(도면, 좌표 변환, 파일 꼬리말)], 더 넣을 그림, 먼저 만들 흑백 도면)"""
        return ([] if kind == "none" else [(self.res, None, "바탕")]), [], []

    def survey_arrange(self):
        """(v2.77) 검측점 정리 — 번호 동그라미끼리 · 다른 점과 겹치지 않게 자리 잡기 (DXF 실제 크기 기준, 되돌리기 가능)"""
        if not self.res or not any(SV.is_placed(r) for r in self.res.surveys):
            messagebox.showinfo("검측점 정리", "도면에 놓인 검측점이 없습니다.", parent=self.root)
            return
        a = messagebox.askyesnocancel(
            "검측점 정리", "번호 동그라미가 서로 겹치거나 점을 가리는 것을 옮겨 정리합니다.\n(DXF 로 내보낼 때의 동그라미 크기 기준)\n\n"
            "예 = 겹치거나 지시선이 안 보이는 것만 옮김\n아니오 = 전부 다시 배치\n\n정리 후 '되돌리기'로 되돌릴 수 있습니다.", parent=self.root)
        if a is None:
            return
        self._push_undo(light=True)
        n = SV.arrange_bubbles(self.res, self.P, only_conflicts=bool(a), log=self.log)
        if not n:
            self.status.config(text="검측점 정리: 겹친 검측점이 없습니다.")
        self._after_edit(select=self.sel)

    def _dev_sheets(self):
        """(v2.75) 이 도면의 어플 전개도 → [(dev, 스케치, 이름, 검측점)] (라벨 순)"""
        if not self.db_id:
            return []
        out = []
        try:
            for r in db.list_analyses():
                if r[0] == self.db_id or (self.project and r[8] != self.project):
                    continue
                try:
                    nm, rs, _cs = db.load(r[0])
                except Exception:       # noqa: BLE001
                    continue
                dv = getattr(rs, "dev", None) or {}
                if dv and not dv.get("del") and dv.get("parent_aid") == self.db_id:
                    out.append((dv, list(getattr(rs, "sketches", []) or []), nm, list(rs.surveys or [])))
        except Exception:       # noqa: BLE001
            return []
        return sorted(out, key=lambda t: str(t[0].get("label") or ""))

    def survey_dxf(self):
        """검측점(용도별 레이어) · 스케치(종류·색별 레이어) → DXF (원래 도면 좌표)."""
        devs = self._dev_sheets()
        if not self.res or not (self.res.surveys or getattr(self.res, "sketches", None) or devs):
            messagebox.showinfo("DXF", "검측위치·스케치가 없습니다.", parent=self.root)
            return
        if self.busy:
            return
        from cad_analysis.survey.dxf_base_ui import DxfBaseDlg
        why, first, marks = self._dxf_why()
        self._dxf_dlg = DxfBaseDlg(self, why, first, marks, lambda kind, over: self._survey_dxf_go(kind, over, devs))

    def _survey_dxf_go(self, kind, over, devs):
        """바탕을 고른 뒤: 저장할 곳 → (필요하면 흑백 도면 만들기) → 저장"""
        base = (self.db_name or os.path.splitext(os.path.basename(self.res.source_file or "현장조사"))[0]) + "_검측스케치.dxf"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".dxf", initialfile=base, filetypes=[("DXF", "*.dxf")])
        if not path:
            return
        try:
            bases, extra, todo = self._dxf_parts(kind, over)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("DXF", str(e), parent=self.root)
            return

        def save(_r=None):
            from cad_analysis.survey import survey_dxf
            try:
                n = survey_dxf.export(path, self.res, self.P, bases=bases, extra_images=extra, devs=devs)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("DXF", str(e), parent=self.root)
                return
            self.log(f"검측·스케치 DXF 저장 (레이어 {n}개{f' · 전개도 {len(devs)}장' if devs else ''}) → {path}")
            messagebox.showinfo("DXF", f"저장했습니다 — 레이어 {n}개\n검측: SV-SEC · SV-CRACK-종류 · SV-LOAD · SV-ETC\n스케치: SK-종류-색", parent=self.root)
        if not todo:
            save()
            return
        from cad_analysis.survey import mono as MN
        self._run_bg(lambda: [MN.make(r) for r in todo], save, "색 표시를 빼는 중…")


def hatch_segments(spts, kind, gap=9.0):
    """화면 다각형(x, y, x, y …) 안을 채우는 해치 선분 — diag ／ · rdiag ＼ · cross ✕ · horiz ═ · vert ‖ · dots ·"""
    pts = [(spts[i], spts[i + 1]) for i in range(0, len(spts) - 1, 2)]
    if len(pts) < 3:
        return []
    angs = {"diag": [45], "rdiag": [135], "cross": [45, 135], "horiz": [0], "vert": [90], "dots": [0]}.get(kind, [45])
    out = []
    for ang in angs:
        a = math.radians(ang)
        ux, uy = math.cos(a), -math.sin(a)                 # 화면 y 는 아래로
        nx, ny = -uy, ux
        offs = [nx * x + ny * y for x, y in pts]
        o = min(offs) + gap / 2
        while o < max(offs):
            xs = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                d1, d2 = nx * x1 + ny * y1 - o, nx * x2 + ny * y2 - o
                if (d1 < 0) != (d2 < 0):
                    t = d1 / (d1 - d2)
                    xs.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
            xs.sort(key=lambda q: ux * q[0] + uy * q[1])
            for q1, q2 in zip(xs[0::2], xs[1::2]):
                if kind == "dots":
                    L = math.hypot(q2[0] - q1[0], q2[1] - q1[1])
                    k = gap / 2
                    while k < L:
                        cx, cy = q1[0] + ux * k, q1[1] + uy * k
                        out.append((cx - 0.8, cy, cx + 0.8, cy))
                        k += gap
                else:
                    out.append((q1[0], q1[1], q2[0], q2[1]))
            o += gap
            if len(out) > 4000:
                return out
    return out
