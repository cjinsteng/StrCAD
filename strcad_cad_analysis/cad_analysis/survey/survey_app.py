"""현장조사 화면 — 검측위치 찍기 · 입력창 · 사진 · 조사표/DXF 내보내기. BDOI Manager 만 씀 (survey/bdoi_app.py)

도면 그리기·확대·저장 같은 바탕은 ui/drawing.py, 휴대폰 파일(.strsv)은 survey/mobile_ui.py, 손상물량표는 survey/damage_ui.py
"""
from __future__ import annotations

import copy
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
from cad_analysis.survey import survey_ui as SU

FONT = TH.FONT
SEL = TH.DRAW_SEL
SV_BG = TH.PANEL          # 오른쪽 입력창 바탕 (흰 카드)
SV_BLUE = TH.ACCENT       # 주요 버튼 (편집 · 저장)
SV_BLUE_D = TH.ACCENT_D

SV_HELP = {
    "select": "번호 원을 클릭 = 선택(오른쪽에 조사 내용) · 번호 원을 끌면 표시 위치 이동 · 다른 곳 클릭 = 부재 선택",
    "point": "검측위치를 클릭하면 번호가 붙고 오른쪽 입력란에 조사 내용을 적습니다.\n"
             "보·벽은 축선 위로, 기둥은 단면 안 위치로 붙습니다. 번호 원은 끌어서 옮길 수 있습니다.\n"
             "용도가 '하중조사'면 두 모서리를 클릭해 영역(사각형)을 그립니다.",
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
        self._sv_area0 = None     # (x, y) — 하중조사 영역 첫 모서리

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
        self._sv_area0 = None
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
        self._sv_start = self._sv_area0 = self._sv_drag = None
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
                self._sv_save_edit()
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
        x, y = self.s2w(e.x, e.y)
        rec["bx"], rec["by"] = x - ax, y - ay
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
        if self.sv_tool.get() in ("point", "span") and \
                self.P.get(self.sv_purpose.get(), {}).get("area"):
            self._snap = None
            self._draw_snap()
            if self._sv_area0:
                a, b = self.w2s(*self._sv_area0), self.w2s(x, y)
                col = self.P[self.sv_purpose.get()].get("color", "#0f766e")
                self.cv.create_rectangle(*a, *b, outline=col, width=2, dash=(6, 4), tags="snap")
                w, h = abs(x - self._sv_area0[0]) / 1000, abs(y - self._sv_area0[1]) / 1000
                self.cv.create_text(min(a[0], b[0]) + 4, min(a[1], b[1]) - 8, anchor="w", fill=col,
                                    font=(TH.FAM, 9, "bold"), text=f"{w:.2f} × {h:.2f} m · {w * h:.1f} m²", tags="snap")
            return True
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
        if self._sv_start or self._sv_area0:
            self._sv_start = None
            self._sv_area0 = None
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
        self._sv_area0 = None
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

    def _sv_new_area(self, r):
        if not self._sv_guard():
            return
        purpose = self.sv_purpose.get()
        rec = SV.new_record(self.res.surveys, purpose, None, None, None, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2,
                            bubble=(-14 / self.s, 14 / self.s))
        rec["area"] = [round(v, 1) for v in r]
        rec["inspector"] = self.cfg.get("inspector", "")
        self._push_undo(light=True)
        self.res.surveys.append(rec)
        self.log(f"하중조사 영역 #{rec['no']} 추가 — {SV.position_text(rec, {})}")
        self._set_dirty(True)
        self._sv_select(rec["id"])
        self._sv_begin_edit()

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
        tool = self.sv_tool.get()
        hit = self._sv_hit(x, y)
        if tool == "delete":
            if hit:
                self._sv_delete(hit)
            return
        if hit and not self._sv_start and not self._sv_area0:
            self._sv_select(hit["id"])
            return
        if tool == "select":
            self.sel_sv = None
            self.select(self._hit(x, y))
            self._sv_fill_form()
            return
        if tool in ("point", "span") and self.P.get(self.sv_purpose.get(), {}).get("area"):
            if self._sv_area0 is None:
                self._sv_area0 = (x, y)
                self.status.config(text="영역의 반대쪽 모서리를 클릭하세요 (Esc 취소)")
                return
            (x0, y0), self._sv_area0 = self._sv_area0, None
            self._snap = None
            self._draw_snap()
            if abs(x - x0) * self.s < 8 or abs(y - y0) * self.s < 8:
                self.status.config(text="영역이 너무 작습니다.")
                return
            self._sv_new_area((min(x0, x), min(y0, y), max(x0, x), max(y0, y)))
            return
        if tool == "point":
            m, t, dxy, p = self._sv_locate(x, y)
            self._sv_new(m, t, None, p, dxy)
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
        if rec is None:
            return
        if self._sv_edit is not None and self._sv_edit.get("id") == rec["id"]:
            self._sv_edit = None
        phs = [p for p in rec.get("photos", []) if isinstance(p, str) and os.path.isfile(p)]
        trash = False
        if phs:                                           # (v2.76) 찍은 사진도 같이 삭제 ('_삭제사진' 폴더로)
            a = messagebox.askyesnocancel("검측위치 삭제", f"#{rec.get('no')} 검측위치를 삭제합니다.\n\n사진 {len(phs)}장도 같이 삭제할까요?\n"
                                          "(예 = 사진도 삭제 → 사진 폴더의 '_삭제사진' 으로 옮김 · 아니오 = 기록만)", parent=self.root)
            if a is None:
                return
            trash = bool(a)
        self._push_undo(light=True)
        self.res.surveys = [s for s in self.res.surveys if s["id"] != rec["id"]]
        if self.sel_sv == rec["id"]:
            self.sel_sv = None
        nt = SV.trash_photos(self.cfg, self.project, phs, [p for s in self.res.surveys for p in s.get("photos", [])]) if trash else 0
        self.log(f"검측위치 #{rec['no']} 삭제" + (f" · 사진 {nt}장 → _삭제사진" if nt else ""))
        self._after_edit(select=self.sel)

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

    def _pill(self, parent, text, r, cmd=None):
        lb = tk.Label(parent, text=text, bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), width=6, anchor="w",
                      height=2, wraplength=48, cursor="hand2" if cmd else "")
        lb.grid(row=r, column=0, sticky="nsew", padx=(0, 4), pady=3)
        if cmd:
            lb.bind("<Button-1>", lambda e: cmd())
        return lb

    def _sv_button(self, parent, text, cmd, dim=False):
        if dim:   # 보기 모드: 연한 칸 + 글자 (누르면 편집 시작)
            return tk.Button(parent, text=text, command=cmd, bg=TH.SOFT, fg=TH.INK, relief="flat",
                             activebackground=TH.SEL_BG, activeforeground=TH.SEL_INK, highlightthickness=1,
                             highlightbackground=TH.LINE, bd=0, font=(TH.FAM, 12), cursor="hand2")
        # 편집 중: 흰 칸 + 파랑 테두리 (값을 누르면 고르기 창)
        return tk.Button(parent, text=text, command=cmd, bg=TH.PANEL, fg=TH.SEL_INK, relief="flat",
                         activebackground=TH.SEL_BG, activeforeground=TH.SEL_INK, highlightthickness=1,
                         highlightbackground=TH.SEL_LINE, bd=0, font=(TH.FAM, 12), cursor="hand2")

    def _sv_rec(self):
        """Record shown in the form: the edit buffer while editing, else the stored record."""
        return self._sv_edit if self._sv_edit is not None else self._sv_current()

    def _sv_equip_view(self, f, rec, r):
        """장비조사 기록 보기 (PC): 시험별 번호 · 측정값 전부 · 메모 · 철근 · 사진 (v2.119, equip_ui.py) — 입력 · 촬영은 어플에서"""
        from cad_analysis.survey import equip_ui as EU
        hd = tk.Frame(f, bg=SV_BG)
        hd.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 2))
        tk.Label(hd, text="장비조사 (입력 · 촬영은 어플에서)", bg=SV_BG, fg=EU.RED, font=(TH.FAM, 9, "bold")).pack(side="left")
        ttk.Button(hd, text="건물 전체 보기", command=lambda: EU.open_window(self)).pack(side="right")
        box = tk.Frame(f, bg=SV_BG)
        box.grid(row=r + 1, column=0, columnspan=4, sticky="ew")
        EU.detail(self, box, rec)
        return r + 2

    def _sv_fill_form(self):
        f = getattr(self, "sv_form", None)
        if f is None:
            return
        for w in f.winfo_children():
            w.destroy()
        act = getattr(self, "sv_act", None)
        if act is not None:
            for w in act.winfo_children():
                w.destroy()
        rec = self._sv_rec()
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=1)
        editing = self._sv_edit is not None
        self.sv_mode_lbl.config(text="✎ 편집 중 — 저장을 누르세요" if editing else "")
        if rec is None:
            self.sv_pos_lbl.config(text="")
            tk.Label(f, bg=SV_BG, fg="#555", font=(TH.FAM, 10), justify="left",
                     text="도면에서 검측위치를 클릭하면\n여기에 조사 내용을 입력합니다.\n\n"
                          "· 검측점: 부재 위 한 번 클릭\n· 검측구간: 같은 부재 위 두 번 클릭\n"
                          "· 번호 원을 클릭하면 선택, 끌면 위치 이동\n"
                          "· 항목(번호·부재명·치수…)을 누르면 선택 목록이 열립니다").grid(row=0, column=0, sticky="w",
                                                                         pady=20)
            return
        byid = self.res.by_id()
        m = byid.get(rec.get("member"))
        P = self.P.get(rec["purpose"], SV.DEFAULT_PURPOSES["부재검측"])
        ent = self._sched_entry(rec)
        self.sv_pos_lbl.config(text=SV.position_text(rec, byid) + ("\n" + SV.drawing_text(rec, byid)
                                                                   if SV.drawing_text(rec, byid) else "")
                               + (f"\n부재일람 {SC.full_name(ent)}: {SC.design_text(ent)}" if ent else ""))
        r = 0

        def val_btn(key, row, col=1, span=3, field=False, choices=None):
            v = (rec.get("fields", {}) if field else rec).get(key, "")
            unit = SV.FIELD_UNIT.get(key, "")
            txt = f"{v}{unit if v and unit else ''}" if str(v) else "선택"
            b = self._sv_button(f, txt, lambda: self._sv_pick(key, field, choices), dim=not editing)
            b.grid(row=row, column=col, columnspan=span, sticky="nsew", pady=3)
            return b

        self._pill(f, "번호", r, lambda: self._sv_pick("no"))
        val_btn("no", r)
        r += 1
        area = bool(P.get("area"))
        nch = SV.AREA_NAMES if area else None
        if P.get("exist") and not area and not P.get("crack"):          # 부재유무는 부재명 위 (어플과 같게)
            self._pill(f, "부재\n유무", r, lambda: self._sv_pick("exist"))
            val_btn("exist", r)
            r += 1
        ln = bool(P.get("line"))                              # (v2.125) 기울기 · 부동침하 = 어플에서 계산한 값 보기만
        if not P.get("photo_only") and not P.get("equip") and not ln:      # 전경사진 · 장비조사는 부재명 없음
            self._pill(f, "구역명" if area else "부재명", r, lambda: self._sv_pick("name", choices=nch))
            val_btn("name", r, choices=nch)
            r += 1
        if ln:
            self._pill(f, "용도", r)
            tk.Label(f, text=rec["purpose"], bg=SV_BG, font=(TH.FAM, 12, "bold")).grid(row=r, column=1, columnspan=3, sticky="w", pady=3)
        else:
            pus = [k for k, v in self.P.items() if not v.get("line")]
            self._pill(f, "용도", r, lambda: self._sv_pick("purpose", choices=pus))
            val_btn("purpose", r, choices=pus)
        r += 1
        insp = [self.cfg["inspector"]] if self.cfg.get("inspector") else []
        self._pill(f, "검토자", r, lambda: self._sv_pick("inspector", choices=insp))
        val_btn("inspector", r, choices=insp)
        r += 1
        calc = (rec.get("calc") or {}).get("result")
        it = "INPUT" + (f"\n{'✔' if calc.get('ok') else '✘'} {calc.get('summary', '')}" if calc else
                        "\n상세 입력 · 휨/전단 검토")
        ib = tk.Button(f, text=it, bg="white", fg=("#16a34a" if calc and calc.get("ok") else
                                                  "#dc2626" if calc else "#111"),
                       font=(TH.FAM, 13 if not calc else 11, "bold"), relief="flat", height=2,
                       cursor="hand2", command=self._sv_detail)
        if not area and not P.get("crack") and not P.get("photo_only") and not P.get("equip") and not ln:
            ib.grid(row=r, column=0, columnspan=4, sticky="nsew", pady=4)
            r += 1
        if P.get("size"):
            self._pill(f, "치수", r, lambda: self._sv_pick("size_b"))
            val_btn("size_b", r, 1, 1)
            tk.Label(f, text="X", bg=SV_BG, font=(TH.FAM, 12)).grid(row=r, column=2, padx=4)
            val_btn("size_h", r, 3, 1)
            r += 1
        if P.get("length"):
            self._pill(f, "길이", r, lambda: self._sv_pick("length"))
            val_btn("length", r)
            r += 1
        if P.get("rebar"):
            self._pill(f, "철근", r, self._sv_rebar)
            self._sv_button(f, "입력됨." if SV.rebar_filled(rec) else "선택", self._sv_rebar, dim=not editing).grid(
                row=r, column=1, columnspan=3, sticky="nsew", pady=3)
            r += 1
        if P.get("exist") and (area or P.get("crack")):
            self._pill(f, "부재\n유무", r, lambda: self._sv_pick("exist"))
            val_btn("exist", r)
            r += 1
        if P.get("crack"):                                   # 균열·손상 = 어플과 같은 입력 (crack_form.py)
            from cad_analysis.survey import crack_form as CF
            r = CF.build(self, f, rec, editing, r)
        if P.get("equip"):                                   # (v2.75) 장비조사 — 어플에서 입력한 시험 · 번호 · 값 · 사진 수
            r = self._sv_equip_view(f, rec, r)
        fields = [] if P.get("crack") else P.get("fields", [])
        if P.get("photo_only"):                              # (v2.114) 전경사진 — 구분(외부 / 내부) → 위치 (어플과 같게)
            side = SV.view_side(rec)
            self._pill(f, "구분", r)
            for col, t in ((1, "외부"), (3, "내부")):
                on = t == side
                tk.Button(f, text=t, relief="flat", cursor="hand2", font=(TH.FAM, 11, "bold" if on else "normal"),
                          bg=SV_BLUE if on else "white", fg="white" if on else "#374151",
                          command=lambda v=t: self._sv_side(v)).grid(row=r, column=col, sticky="nsew", pady=3)
            r += 1
            fields = [("room", "위치", "", SV.room_choices(self.cfg)) if side == "내부" else next(x for x in SV.DEFAULT_PURPOSES["전경사진"]["fields"] if x[0] == "loc")]
        if ln:
            way = SV.tilt_way(rec)
            other = [k for w, ks in SV.TILT_ONLY.items() if w != way for k in ks]       # 다른 검측법의 값은 안 보임
            for key, lab, unit, _c in fields:
                if key in other:
                    continue
                v = way if key == "way" else (rec.get("fields") or {}).get(key) or ""
                self._pill(f, lab, r)
                tk.Label(f, text=f"{v}{unit}" if v else "-", bg=SV_BG, font=(TH.FAM, 12)).grid(row=r, column=1, columnspan=3, sticky="w", pady=3)
                r += 1
            hs, seg, _t = SV.line_labels(rec)
            for i, h in enumerate(hs):                       # 점마다 높이 · 앞 점과의 거리 · 기울기
                t = f"높이 {h or '-'} mm" + (f"   (앞 점과 {seg[i - 1][0]} mm{', 기울기 ' + seg[i - 1][1] if seg[i - 1][1] else ''})" if i else "")
                self._pill(f, f"점 {i + 1}", r)
                tk.Label(f, text=t, bg=SV_BG, font=(TH.FAM, 10), justify="left", wraplength=300).grid(row=r, column=1, columnspan=3, sticky="w", pady=3)
                r += 1
            fields = []
        for key, lab, unit, choices in fields:
            self._pill(f, lab, r, lambda k=key, c=choices: self._sv_pick(k, True, c))
            v = rec.get("fields", {}).get(key, "")
            b = self._sv_button(f, f"{v}{unit if v and unit else ''}" if v else "선택",
                                lambda k=key, c=choices: self._sv_pick(k, True, c), dim=not editing)
            b.grid(row=r, column=1, columnspan=3, sticky="nsew", pady=3)
            r += 1
        if area:
            lt = SV.load_text(rec.get("fields")) or "용도·마감·천장을 고르면 하중 참고값이 나옵니다"
            tk.Label(f, text=f"하중 참고  ·  면적 {SV.area_m2(rec):.1f} m²\n{lt}\n"
                             "활하중 = KDS 41 12 00 표 3.2-1 · 마감·천장 = 일반 단위중량 참고값",
                     bg="#ecfdf5", fg="#0f766e", font=(TH.FAM, 9, "bold"), justify="left", anchor="w",
                     padx=8, pady=6, wraplength=360).grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 2))
            r += 1
        n_ph = len(rec.get("photos", []))
        pb = self._sv_button(f, (f"사진등록 ({n_ph})" if n_ph else "사진등록") + "   ⇩ 끌어다 놓기", self._sv_photos)
        pb.grid(row=r, column=0, columnspan=4, sticky="nsew", pady=(8, 3))
        SU.add_drop(pb, self._sv_drop_photos)
        r += 1
        from cad_analysis.survey import crack_form as CF
        if not P.get("equip") and not (P.get("crack") and (rec.get("fields") or {}).get("prev_key")):      # (장비조사는 위에서 시험별로)
            r = CF.photos_view(self, f, rec, r)               # 사진 작게 (누르면 크게) — 전차검측처럼 입력창에서 바로 보기
        memo = rec.get("memo", "")
        nn = len(rec["notes"]) if isinstance(rec.get("notes"), list) else (1 if memo else 0)
        self._sv_button(f, "추가사항" + (f" ({nn})" if nn else ""), self._sv_memo).grid(
            row=r, column=0, columnspan=4, sticky="nsew", pady=3)
        r += 1
        from cad_analysis.survey import crack_form as CF
        r = CF.notes_view(self, f, rec, r)                  # 어플에서 타이핑 · 스케치한 것
        dr = tk.Frame(f, bg=SV_BG)
        dr.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        tk.Label(dr, text="조사일", bg=SV_BG, font=FONT).pack(side="left")
        tk.Button(dr, text=rec.get("date", "") or "-", relief="flat", bg="white",
                  command=lambda: self._sv_pick("date", choices=[SV.date.today().isoformat()])).pack(side="left", padx=4)
        r += 1
        if act is not None:
            bf = act
        else:
            bf = tk.Frame(f, bg=SV_BG)
            bf.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        ttk.Button(bf, text="위치 삭제", style="Danger.TButton", command=lambda: self._sv_delete(self._sv_current())).pack(side="left")
        ttk.Button(bf, text="닫기", command=self._sv_close).pack(side="right", padx=(6, 0))
        if editing:
            tk.Button(bf, text="💾 저장", bg=TH.ACCENT, fg="white", activebackground=TH.ACCENT_D, activeforeground="white", relief="flat", font=(TH.FAM, 11, "bold"),
                      padx=14, command=self._sv_save_edit).pack(side="right")
            ttk.Button(bf, text="취소", command=self._sv_cancel_edit).pack(side="right", padx=6)
        else:
            tk.Button(bf, text="✎ 편집", bg=SV_BLUE, fg="white", activebackground=SV_BLUE_D, activeforeground="white", relief="flat", font=(TH.FAM, 11, "bold"),
                      padx=14, command=self._sv_begin_edit).pack(side="right")

    # ------------------------------------------------------------------ 입력 · 편집
    # ---- edit buffer
    def _sv_begin_edit(self):
        rec = self._sv_current()
        if rec is None:
            return False
        if self._sv_edit is None or self._sv_edit.get("id") != rec["id"]:
            self._sv_edit = copy.deepcopy(rec)
        self._sv_fill_form()
        return True

    def _sv_save_edit(self):
        e = self._sv_edit
        if e is None:
            return
        self._push_undo(light=True)
        e["updated"] = SV.now_iso()
        if not e.get("inspector"):
            e["inspector"] = self.cfg.get("inspector", "")
        for i, s in enumerate(self.res.surveys):
            if s["id"] == e["id"]:
                self.res.surveys[i] = e
        self._sv_edit = None
        self._set_dirty(True)
        self.log(f"검측위치 #{e['no']} 저장 — {SV.summary(e, self.P) or '-'}")
        if not hasattr(self.res, "schedule") or self.res.schedule is None:
            self.res.schedule = []
        ne = SC.ensure_from_record(self.res.schedule, e)
        if ne:
            self.log(f"부재리스트에 {SC.full_name(ne)} 추가 (검측 부재명)")
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        self.redraw()
        self._sv_fill_form()
        self._show_info(self.sel)

    def _sv_close(self):
        """입력 창 닫기 — 선택 풀기 (편집 중이면 저장할지 물어봄)"""
        if not self._sv_guard():
            return
        self.sel_sv = None
        self._sv_fill_form()
        self.redraw()

    def _sv_cancel_edit(self):
        self._sv_edit = None
        self._sv_fill_form()

    def _sv_guard(self):
        """Unsaved edit buffer → ask before leaving it. Returns False if the user cancels."""
        if self._sv_edit is None:
            return True
        cur = self._sv_current()
        if cur is not None and cur == self._sv_edit:
            self._sv_edit = None
            return True
        r = messagebox.askyesnocancel("현장조사", f"#{self._sv_edit['no']} 편집 내용을 저장할까요?", parent=self.root)
        if r is None:
            return False
        if r:
            self._sv_save_edit()
        else:
            self._sv_edit = None
        return True

    def _sv_side(self, side):
        """전경사진 구분 바꾸기 — 외부 · 내부에 적은 위치는 따로 기억"""
        if not self._sv_begin_edit():
            return
        self._sv_edit.setdefault("fields", {})["side"] = side
        self._sv_fill_form()

    def _sv_pick(self, key, field=False, choices=None):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))
        P = self.P.get(e["purpose"], {})
        unit = SV.FIELD_UNIT.get(key, "")
        title = SV.FIELD_LABEL.get(key, key)
        if field:
            for k, lab, u, ch in P.get("fields", []):
                if k == key:
                    title, unit, choices = lab, u, choices or ch
        others = [s for s in self.res.surveys if s["id"] != e["id"]]
        groups = SV.pick_groups(key, m, others, self.cfg, choices, field)
        if key == "name" and getattr(self.res, "schedule", None):
            names = SC.names_for_pick(self.res.schedule, m.kind if m is not None else None)
            groups.insert(1 if groups and groups[0][0] == "도면값" else 0, ("부재리스트", names[:60], False))
        cur = str((e.get("fields", {}) if field else e).get(key, ""))
        pkey = f"{e['purpose']}.{key}" if field else key

        def done(v):
            if key == "no":
                if not v.strip().isdigit():
                    return
                v = int(v)
            if field:
                e.setdefault("fields", {})[key] = v
            else:
                e[key] = v
            self._sv_fill_form()
            if key == "size_b" and P.get("size") and not e.get("size_h"):
                self.root.after(50, lambda: self._sv_pick("size_h"))

        def add(v):
            SV.add_pick(self.cfg, pkey, v)
            S.save(self.cfg)

        def rem(v):
            SV.remove_pick(self.cfg, pkey, v)
            S.save(self.cfg)
        if key in ("purpose",):
            add = rem = None
        groups = SV.pick_groups(pkey if field else key, m, others, self.cfg, choices, field) if field else groups
        if field:     # recent values for custom fields are stored under the plain key
            rec_vals = SV.recent_values([s for s in others if s["purpose"] == e["purpose"]], key, True)
            groups = [g for g in groups if g[0] != "최근 입력"]
            if rec_vals:
                groups.insert(0, ("최근 입력", rec_vals, False))
        SU.PickDialog(self.root, title, groups, cur, done, add, rem, unit=unit)

    def _sv_rebar(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))
        rows, cols = SV.rebar_layout("slab" if SV.is_slab(e) else m.kind if m else "beam")

        def save(d):
            e["rebar"] = d
            self._sv_fill_form()
        SU.RebarDialog(self.root, f"#{e['no']} {e.get('name', '')}", rows, cols, e.get("rebar", {}), save)

    def _sv_photo_add(self, files):
        e = self._sv_rec()
        folder = SV.photo_folder(self.cfg, self.project, self.db_name or "미저장")
        if not e:
            return SU.copy_photos(files, folder)
        folder = SV.purpose_folder(folder, e.get("purpose"))          # 검측 용도별 폴더
        code = SV.purpose_code(e.get("purpose"), self.P)
        if e.get("label") and self.P.get(e.get("purpose"), {}).get("crack"):       # crack_CR1_01
            return SU.copy_photos(files, folder, namer=lambda f: "crack_" + SV.safe_part(e["label"]))
        return SU.copy_photos(files, folder, namer=lambda f: SV.photo_base(
            self.project or "프로젝트", self.db_name or "도면", SV.photo_date(f), e.get("no"), code))

    def _sv_drop_photos(self, files):
        if not self._sv_begin_edit():
            return
        new = self._sv_photo_add(files)
        added = 0
        for p in new:
            if p not in self._sv_edit["photos"]:
                self._sv_edit["photos"].append(p)
                added += 1
        self.status.config(text=f"사진 {added}장 추가 — 저장을 누르세요" if added else "추가할 사진(이미지 파일)이 없습니다")
        self._sv_fill_form()

    def _sv_photos(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit

        def save(ps):
            e["photos"] = ps
            self._sv_fill_form()
        SU.PhotoDialog(self.root, f"사진 — #{e['no']} {e.get('name', '')}", e.get("photos", []), save,
                       self._sv_photo_add)

    def _sv_memo(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit

        def save(t):
            e["memo"] = t
            if isinstance(e.get("notes"), list):            # 어플 추가사항(글·스케치·촬영본) — 글만 바꾸고 그림은 그대로
                e["notes"] = [n for n in e["notes"] if n.get("t") in ("sketch", "photo")] + ([{"t": "text", "text": t}] if t.strip() else [])
            self._sv_fill_form()
        SV.MemoDialog(self.root, e, save)

    # kept for compatibility with older calls
    def _sv_set(self, key, val):
        if self._sv_begin_edit():
            self._sv_edit[key] = val

    def _sv_set_field(self, key, val):
        if self._sv_begin_edit():
            self._sv_edit.setdefault("fields", {})[key] = val

    def _sv_add_purpose(self):
        def save(name, fields, **flags):
            if name in self.P:
                messagebox.showinfo("용도 추가", "이미 있는 용도입니다.", parent=self.root)
                return
            SV.add_purpose(self.cfg, name, fields, **flags)
            S.save(self.cfg)
            self.P = SV.purposes(self.cfg)
            self.sv_purpose_cb["values"] = [k for k, v in self.P.items() if not v.get("line")]
            self.sv_purpose.set(name)
            self._sv_fill_form()
            self.log(f"용도 추가: {name}")
        SV.PurposeDialog(self.root, save)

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
