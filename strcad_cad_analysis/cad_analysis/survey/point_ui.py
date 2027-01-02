"""도면에서 검측점 다루기 — 어플과 같은 입력 방식 (어플 app.js 의 검측점 부분 + pointops.js)

놓기    : 점을 누른 채 끌어서 번호 자리에 놓기 → 지시선 모양 → 어떤 조사인가요? → 입력창 (균열은 crack_add.py)
번호    : 누르기 = 선택, 끌기 = 번호(지시선) 옮기기, 길게 누르기 · 오른쪽 클릭 = 이동 · 복사 · 다중복사 · 수정 · 삭제
도구    : 영역선택(이동 · 복사 · 지우기), 지우기, 직교. 되돌리기 · 앞으로는 ui/drawing.py undo · redo
하중조사 : 끌어서 사각형, 또는 다각형(꼭짓점을 차례로)
계산 규칙은 point_rules.py, 오른쪽 입력창은 survey_app.py · record_form.py
"""
from __future__ import annotations

import copy
import math
import os
import tkinter as tk
import uuid
from tkinter import messagebox, ttk

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common import settings as S
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey import survey as SV
from cad_analysis.survey.sheet_dlg import Sheet, cells, choose

MARKS = (("dot", "●", "점"), ("arrow", "➤", "화살표"), ("none", "①", "지시선없음"))
SUB = {"전경사진": "위치 · 사진", "부재검측": "치수 · 철근 · 슈미트", "균열검토": "균열 · 손상", "장비조사": "부재검측 · 철근탐사 · 반발경도 …", "기타": "외관 · 마감 …"}
HOW = "검측점: 점을 누른 채 끌어서 번호(지시선) 위치에 놓으세요"
SELBOX = TH.DRAW_SEL
LONG = 500                                        # 길게 누르기 (ms)


class PointMixin:
    def _init_vars(self):
        super()._init_vars()
        self._pt = None              # 끄는 중 {"kind": lead · area · box · shift, "a", "b", "s0", "moved"}
        self._pt_act = None          # 하는 중 {"kind": move · copy · mcopy · add · place, "id", "made": [id …]}
        self._pt_pick = None         # 놓은 자리 (지시선 모양 · 조사를 고르는 동안 도면에 보임)
        self._pt_sel = []            # 영역선택으로 고른 기록 id
        self._pt_copy = False        # 영역선택: 다음에 끌면 복사
        self._pt_poly = None         # 다각형 꼭짓점
        self._pt_lp = None           # 길게 누르기 예약
        self._pt_groups = {}         # 도면 → 번호를 같이 쓰는 다른 도면(전개도)의 기록
        self._pt_trash = {}          # 지울 때 옮긴 사진 {원래 자리: 옮긴 자리}
        self._pt_sync = set()        # 저장할 때 전개도의 같은 번호에도 반영할 균열 (uid)
        self._sv_type_open = self._cw_max = None
        self._pt_barw = self._pt_sheet = None
        self.sv_ask = tk.BooleanVar(value=True)      # True = 놓을 때마다 조사를 고름 · False = 리본에서 미리 고른 조사로 바로
        self.area_shape = tk.StringVar(value=self.cfg.get("sv_area_shape") or "rect")

    # ------------------------------------------------------------------ 번호를 같이 쓰는 기록 (이 도면 + 딸린 전개도)
    def _sv_group_recs(self, here=True):
        aid = self.db_id
        if aid not in self._pt_groups:
            rest = []
            if aid and self.project:
                try:
                    par = db.dev_parents(self.project)
                    top = par.get(aid) or aid
                    for a in {top, *(k for k, v in par.items() if v == top)} - {aid}:
                        rest += [(a, r) for r in db.load(a)[1].surveys or []]
                except Exception as e:      # noqa: BLE001
                    self.log(f"전개도 번호 읽기 실패: {e}")
            self._pt_groups[aid] = rest
        return (list(self.res.surveys) if here else []) + [r for _a, r in self._pt_groups[aid]]

    def _sv_prev_items(self):
        """전차보고서 손상 — 이 도면에 그려진 것 먼저"""
        try:
            its = (self._pinfo().get("prev_report") or {}).get("items") or []
        except Exception:       # noqa: BLE001
            return []
        on = lambda it: any(len(p) > 4 and p[4] == self.db_id for p in it.get("pts") or [])      # noqa: E731
        return sorted(its, key=lambda it: not on(it))

    def _sv_prev_nos(self):
        return PR.prev_nos(self._sv_prev_items(), self.db_id) if self.db_id else set()

    def _sv_crack_next(self):
        return PR.crack_next(self._sv_group_recs(), self.P, self._sv_prev_nos())

    def _sv_crack_missing(self):
        return PR.crack_missing(self._sv_group_recs(), self.P, self._sv_prev_nos())

    def _sv_dups(self, no, rec=None):
        return PR.crack_dups(self._sv_group_recs(), self.P, no, rec)

    def _sv_crack_purpose(self):
        return next((k for k, p in self.P.items() if p.get("crack")), "균열검토")

    def _sv_new_label(self, rec):
        rec["label"] = str(self._sv_crack_next())
        rec["no"] = int(rec["label"])

    def _pt_next_no(self, purpose):
        return SV.next_no(self._sv_group_recs(), purpose, self.P)

    # ------------------------------------------------------------------ 도면 상태
    def _pt_ready(self):
        return self.mode == "result" and self.res is not None and self._survey_tab() and not self._axpick and self._calib is None \
            and not self.pick_origin and not getattr(self, "_pick_ref", False)

    def _pt_area(self):
        """하중조사(영역) 도구인가"""
        return self.sv_tool.get() == "point" and bool((self.P.get(self.sv_purpose.get()) or {}).get("area"))

    def _result_opened(self):
        self._pt_reset()
        self._pt_groups.clear()
        self._pt_sync.clear()
        super()._result_opened()

    def _tab_changed(self, _e=None):
        if hasattr(self, "status"):
            self._pt_reset()
        super()._tab_changed(_e)

    def _pt_reset(self):
        self._pt = self._pt_act = self._pt_pick = self._pt_poly = None
        self._pt_sel, self._pt_copy = [], False
        self._pt_lp_off()
        self._pt_bar()

    def _sv_tool_changed(self):
        self._pt_reset()
        super()._sv_tool_changed()
        t = self.sv_tool.get()
        if self._pt_area():
            self.status.config(text="하중조사: 꼭짓점을 차례로 누르고 [✔ 완료]" if self.area_shape.get() == "poly" else "하중조사: 끌어서 영역(사각형)을 그리세요")
        elif t == "point":
            self.status.config(text=HOW)
        elif t == "area":
            self.status.config(text="끌어서 네모로 검측점을 고르세요")
        self._pt_bar()
        self.redraw_soon()

    def _restore(self, snap):
        self._pt_reset()
        super()._restore(snap)
        for r in self.res.surveys:                            # 지울 때 옮긴 사진도 제자리로
            for p in r.get("photos") or []:
                q = self._pt_trash.get(p)
                if q and not os.path.exists(p) and os.path.exists(q):
                    try:
                        os.replace(q, p)
                        self._pt_trash.pop(p)
                    except OSError:
                        pass
        self._pt_bar()

    def _pt_rec(self, rid):
        return next((r for r in self.res.surveys if r["id"] == rid), None)

    def _pt_ortho(self, a, p):
        return PR.ortho(a, p, self.cs.rot) if self.bd_ortho.get() else p

    def _pt_locate(self, x, y):
        """→ {"loc": (부재, t, dxy, 점), "sk": 스케치 부재 정보}"""
        h = PR.sketch_at(getattr(self.res, "sketches", None), x, y, 18 / self.s) if self.show_sketch.get() else None
        if h:
            return {"loc": (None, None, None, h[1]), "sk": PR.sketch_info(h[0])}
        return {"loc": self._sv_locate(x, y), "sk": None}

    # ------------------------------------------------------------------ 마우스
    def _b1_down(self, e):
        self._pt_lp_off()
        if not self._pt_ready():
            return super()._b1_down(e)
        x, y = self.s2w(e.x, e.y)
        act, tool = self._pt_act, self.sv_tool.get()
        p = {"a": (x, y), "b": None, "s0": (e.x, e.y), "moved": False}
        if act or tool in ("area", "delete"):
            p["kind"] = "lead" if act else "erase" if tool == "delete" else self._pt_area_kind(e.x, e.y)
            self._pt = p
            return
        rec = None if self._sv_start or self._pt_poly else self._sv_bubble_hit(x, y)
        if rec is not None:                                    # 번호 길게 누르기 → 이동 · 복사 …
            self._pt_lp = self.root.after(LONG, lambda: self._pt_long(rec, e.x_root, e.y_root))
            return super()._b1_down(e)
        if tool == "point":
            p["kind"] = "poly" if self._pt_area() and self.area_shape.get() == "poly" else "area" if self._pt_area() else "lead"
            self._pt = p
            return
        return super()._b1_down(e)

    def _b1_move(self, e):
        p = self._pt
        if p is None:
            pr = getattr(self, "_press", None)
            if pr and abs(e.x - pr[0]) + abs(e.y - pr[1]) >= 5:
                self._pt_lp_off()
            return super()._b1_move(e)
        if not p["moved"] and math.hypot(e.x - p["s0"][0], e.y - p["s0"][1]) < (10 if p["kind"] == "lead" else 8):
            return
        p["moved"] = True
        q = self.s2w(e.x, e.y)
        p["b"] = self._pt_ortho(p["a"], q) if p["kind"] in ("lead", "shift") else q
        self._pt_draw()

    def _b1_up(self, e):
        self._pt_lp_off()
        p, self._pt = self._pt, None
        if p is None:
            return super()._b1_up(e)
        self.cv.delete("ptdraft")
        b = p["b"] if p["moved"] else None
        k = p["kind"]
        if k == "lead":
            if self._pt_act:
                self._pt_act_at(p["a"], b)
            elif b is None:
                if self.sel_sv is not None and self._sv_edit is None:
                    self._sv_close()
                self.status.config(text=HOW)
            else:
                self._pt_dropped(p["a"], b)
        elif k == "area":
            if b is None:
                self.status.config(text="하중조사: 끌어서 영역(사각형)을 그리세요")
            elif min(abs(b[0] - p["a"][0]), abs(b[1] - p["a"][1])) * self.s >= 12:
                self._pt_new_area((p["a"][0], p["a"][1], b[0], b[1]))
        elif k == "poly":
            self._pt_poly_add(*p["a"])
        elif k == "erase":
            r = self._sv_hit(*self.s2w(e.x, e.y))
            if r is not None:
                self._pt_erase([r])
            elif not self._sk_erase(*p["a"]):
                self.status.config(text="지울 번호나 점을 누르세요")
        elif k == "box":
            self._pt_box(p["a"], b)
        elif k == "shift" and b is not None:
            self._pt_shift(b[0] - p["a"][0], b[1] - p["a"][1])

    def _pt_lp_off(self):
        if self._pt_lp is not None:
            self.root.after_cancel(self._pt_lp)
            self._pt_lp = None

    def _pt_long(self, rec, x, y):
        self._pt_lp = None
        self._sv_drag = self._press = None
        self.rec_actions(rec, (x, y))

    def _motion(self, e):
        super()._motion(e)
        if self._pt_poly:
            self._pt_draw(self.s2w(e.x, e.y))

    def _tool_motion(self, x, y, e):
        if self._survey_tab() and (self._pt_area() or self.sv_tool.get() == "area"):      # 영역은 부재에 붙지 않음
            self._snap = None
            self._draw_snap()
            return True
        return super()._tool_motion(x, y, e)

    def _dbl(self, e):
        if self._pt_poly and len(self._pt_poly) >= 3:
            self._pt_poly_done()
            return None
        if self._pt_ready() and (self._pt_act or self.sv_tool.get() in ("point", "area", "delete")):      # 빠르게 이어서 누른 것 = 보통 누름
            self._b1_down(e)
            return None
        return super()._dbl(e)

    def _esc(self, _e=None):
        if self._pt or self._pt_act or self._pt_poly or self._pt_sel:
            self._pt_done()
            self.status.config(text="취소")
            return None
        return super()._esc(_e)

    def delete_selected(self):
        """Delete 키 — 영역선택한 검측점 · 고른 검측점 지우기"""
        if self.mode == "result" and self._survey_tab():
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox, tk.Text)):
                return
            lst = [r for i in self._pt_sel if (r := self._pt_rec(i))]
            lst = lst or [r for r in [self._sv_current()] if r and self._sv_edit is None]
            if lst:
                self._pt_erase(lst)
                return
        super().delete_selected()

    # ------------------------------------------------------------------ 그리기
    def _draw_sel_extra(self):
        super()._draw_sel_extra()
        if self.mode != "result" or not self.res:
            return
        b = self._pt_sel_box()
        if b:
            self.cv.create_rectangle(*b, outline="#16a34a" if self._pt_copy else SELBOX, width=2, dash=(4, 4), tags="sel")
        self._pt_draw()

    def _pt_draw(self, at=None):
        cv = self.cv
        cv.delete("ptdraft")
        T = "ptdraft"
        lead = self._pt if self._pt and self._pt["kind"] == "lead" else self._pt_pick
        if lead:
            act = self._pt_act
            r = self._pt_rec(act["id"]) if act else None
            col = (self.P.get(r["purpose"] if r else self.sv_purpose.get()) or {}).get("color", "#dc2626")
            ax, ay = self.w2s(*lead["a"])
            mark = lead.get("mark") or (r or {}).get("mark") or self.cfg.get("sv_lead") or "dot"
            if lead.get("b"):
                bx, by = self.w2s(*lead["b"])
                if mark != "none":
                    cv.create_line(bx, by, ax, ay, fill=col, width=2, tags=T, **({"arrow": "last", "arrowshape": (11, 13, 5)} if mark == "arrow" else {}))
                cv.create_oval(bx - 11, by - 11, bx + 11, by + 11, fill="white", outline=col, width=3, tags=T)
                cv.create_text(bx, by, text=str((r or {}).get("label") or (r or {}).get("no") or "?"), fill=col, font=(TH.FAM, 9, "bold"), tags=T)
            if mark == "dot" or not lead.get("b"):
                cv.create_oval(ax - 4, ay - 4, ax + 4, ay + 4, fill=col, outline="white", tags=T)
        p = self._pt
        if p and p["b"] and p["kind"] in ("area", "box"):
            a, b = self.w2s(*p["a"]), self.w2s(*p["b"])
            col = (self.P.get(self.sv_purpose.get()) or {}).get("color", "#0f766e") if p["kind"] == "area" else TH.ACCENT
            cv.create_rectangle(*a, *b, outline=col, width=2, dash=(6, 4), tags=T)
            if p["kind"] == "area":
                w, h = abs(p["b"][0] - p["a"][0]) / 1000, abs(p["b"][1] - p["a"][1]) / 1000
                cv.create_text(min(a[0], b[0]) + 4, min(a[1], b[1]) - 9, anchor="w", fill=col, font=(TH.FAM, 9, "bold"), tags=T,
                               text=f"{w:.2f} × {h:.2f} m · {w * h:.1f} m²")
        if p and p["b"] and p["kind"] == "shift":
            dx, dy = p["b"][0] - p["a"][0], p["b"][1] - p["a"][1]
            byid = self.res.by_id()
            for r in self._pt_movable():
                a, b = SV.anchor(r, byid), SV.bubble(r, byid)
                a, b = self.w2s(a[0] + dx, a[1] + dy), self.w2s(b[0] + dx, b[1] + dy)
                col = (self.P.get(r["purpose"]) or {}).get("color", "#dc2626")
                cv.create_line(*b, *a, fill=col, dash=(3, 3), tags=T)
                cv.create_oval(b[0] - 11, b[1] - 11, b[0] + 11, b[1] + 11, outline=col, width=2, dash=(3, 3), tags=T)
                cv.create_oval(a[0] - 3, a[1] - 3, a[0] + 3, a[1] + 3, fill=col, outline="", tags=T)
            self.status.config(text=f"{'복사' if self._pt_copy else '이동'} {len(self._pt_movable())}개 · {math.hypot(dx, dy):,.0f} mm")
        if self._pt_poly:
            pts = [self.w2s(*q) for q in self._pt_poly + ([at] if at else [])]
            col = (self.P.get(self.sv_purpose.get()) or {}).get("color", "#0f766e")
            if len(pts) > 1:
                cv.create_line(*[c for q in pts for c in q], fill=col, width=2, dash=(6, 4), tags=T)
            for i, q in enumerate(pts[:len(self._pt_poly)]):
                k = 7 if i == 0 and len(self._pt_poly) >= 3 else 4
                cv.create_oval(q[0] - k, q[1] - k, q[0] + k, q[1] + k, fill="white" if k == 7 else col, outline=col, width=2, tags=T)

    def _pt_bar(self):
        """도면 위 안내 막대 — 지금 하는 일 + [✔ 완료] · [✕ 취소]"""
        if self._pt_barw is not None:
            self._pt_barw.destroy()
            self._pt_barw = None
        if not hasattr(self, "cv") or self.mode != "result" or not self.res or not self._survey_tab():
            return
        act, its, txt = self._pt_act, [], ""
        if act:
            r = self._pt_rec(act["id"])
            nm = self._pt_name(r) if r else ""
            txt = {"move": f"✥ {nm} 이동 — 옮길 위치를 누르세요 (끌면 번호 위치도 새로)", "copy": f"⧉ {nm} 복사 — 누르고 끌어서 번호를 놓으세요",
                   "mcopy": f"⧉⧉ {nm} 다중복사 — 복사할 곳을 차례로 누르세요 · {len(act['made'])}곳",
                   "add": f"📍 {nm} 위치 추가 — 점을 누른 채 끌어서 번호 위치에 놓으세요", "place": f"📍 {nm} 위치 — 점을 누른 채 끌어서 번호 위치에 놓으세요"}[act["kind"]]
            its = [("✔ 완료" if act["kind"] == "mcopy" else "✕ 취소", self._pt_done)]
        elif self._pt_area():
            poly = self.area_shape.get() == "poly"
            n = len(self._pt_poly or [])
            txt = (f"꼭짓점 {n}개 — 첫 점을 누르거나 [✔ 완료]" if n >= 3 else "꼭짓점을 차례로 누르세요") if poly else "끌어서 영역을 그리세요"
            its = [("▭ 사각형", lambda: self._pt_shape("rect")), ("⬠ 다각형", lambda: self._pt_shape("poly"))]
            if n:
                its += [("↶ 점 취소", self._pt_poly_back), ("✔ 완료", self._pt_poly_done)]
        elif self._pt_sel:
            txt = "복사: 끌어서 놓을 곳까지 옮기세요" if self._pt_copy else f"고른 검측점 {len(self._pt_sel)}개 — 상자 안을 끌면 이동"
            its = [("⧉ 복사", self._pt_copy_on), (f"⌫ 지우기 ({len(self._pt_sel)})", lambda: self._pt_erase([r for i in self._pt_sel if (r := self._pt_rec(i))])),
                   ("선택 해제", self._pt_done)]
        if not txt:
            return
        f = tk.Frame(self.cv, bg=TH.NAVY, padx=10, pady=6)
        tk.Label(f, text=txt, bg=TH.NAVY, fg="white", font=(TH.FAM, 10, "bold")).pack(side="left", padx=(0, 8))
        on = {"rect": "▭ 사각형", "poly": "⬠ 다각형"}[self.area_shape.get()] if self._pt_area() and not act else None
        for t, c in its:
            hi = t == on or t.startswith("✔")
            tk.Button(f, text=t, command=c, font=(TH.FAM, 10, "bold" if hi else "normal"), relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
                      bg=TH.ACCENT if hi else "white", fg="white" if hi else TH.INK).pack(side="left", padx=2)
        f.place(relx=0.5, y=10, anchor="n")
        self._pt_barw = f

    # ------------------------------------------------------------------ 새로 놓기 : 지시선 모양 → 어떤 조사인가요?
    def _pt_dropped(self, a, b):
        if not self._sv_guard():
            return
        self._pt_pick = {"a": a, "b": b, "mark": self.cfg.get("sv_lead") or "dot"}
        pre = None if self.sv_ask.get() else self.sv_purpose.get()
        st = {"page": 1, "del": False}

        def mark(s, k):
            self._pt_pick["mark"] = self.cfg["sv_lead"] = k
            S.save(self.cfg)
            self._pt_draw()
            if pre:
                go(s, pre)
            else:
                st["page"] = 2
                s.render()

        def go(s, purpose):
            s.close()
            self._pt_create(purpose)

        def page(n, **k):
            st.update(page=n, **k)
            self._pt_sheet.render()

        def draw(s):
            if st["page"] == 1:
                s.head("지시선 모양" + (f" — {pre}" if pre else ""))
                cells(s.body, [(f"{ic}  {t}", "", lambda k=k: mark(s, k), {"on": self._pt_pick["mark"] == k, "size": 13}) for k, ic, t in MARKS]).pack(fill="x")
                s.right("취소", s.cancel)
                return
            pts = [p for p, v in self.P.items() if not v.get("area") and not v.get("line") and p not in PR.HIDDEN]
            user = [p for p in pts if p not in SV.DEFAULT_PURPOSES]
            first = [*(p for p in PR.MAIN if p in pts), *user][:5]
            rest = [p for p in pts if p not in first or p in user]
            col = lambda p: self.P[p].get("color")      # noqa: E731
            if st["page"] == 2:
                s.head("어떤 조사인가요?")
                cells(s.body, [(p, SUB.get(p, "추가한 조사"), lambda p=p: go(s, p), {"color": col(p), "size": 12}) for p in first]
                      + [("추가 ›", f"추가한 조사 {len(rest)}개" if rest else "새 조사 만들기", lambda: page(3), {"size": 12})]).pack(fill="x")
                s.note("하중조사는 위쪽 리본의 [하중조사] 를 눌러 그립니다.")
                s.left("‹ 지시선 모양", lambda: page(1))
            else:
                s.head(f"추가한 조사 ({len(rest)})")
                if st["del"]:
                    s.note("지울 조사를 누르세요. 그 조사로 적은 기록은 남습니다.", warn=True)
                n = lambda p: sum(1 for r in self.res.surveys if r.get("purpose") == p)      # noqa: E731

                def press(p):
                    if not st["del"]:
                        go(s, p)
                    elif p in user:
                        (self.cfg.get("survey_purposes") or {}).pop(p, None)
                        self._sv_purposes_changed()
                        page(3, **{"del": False})
                shown = [p for p in rest if not st["del"] or p in user]
                cells(s.body, [(("✕ " if st["del"] else "") + p, f"기록 {n(p)}개", lambda p=p: press(p), {"color": col(p), "size": 12, "warn": st["del"]}) for p in shown]
                      + ([] if st["del"] else [("＋ 추가", "이름 · 입력 항목", lambda: (s.cancel(), self._sv_add_purpose()), {"size": 12})])).pack(fill="x")
                s.left("‹ 앞으로", lambda: page(2, **{"del": False}))
                if user:
                    s.left("지우기 끝" if st["del"] else "지우기", lambda: page(3, **{"del": not st["del"]}))
            s.right("취소", s.cancel)
        self._pt_draw()
        self._pt_sheet = Sheet(self, "검측점 놓기", draw, on_cancel=self._pt_cancel_pick)

    def _pt_cancel_pick(self):
        self._pt_pick = None
        self.cv.delete("ptdraft")

    def _pt_create(self, purpose):
        pk = self._pt_pick
        if not pk:
            return
        lead = dict(self._pt_locate(*pk["a"]), bub=pk["b"], mark=pk["mark"])
        P = self.P.get(purpose) or {}
        if P.get("crack"):
            from cad_analysis.survey.crack_add import CrackAdd
            self._pt_sheet = CrackAdd(self, lead)
            return
        self._pt_pick = None
        self.cv.delete("ptdraft")
        m = lead["loc"][0]
        rec = SV.new_record(self.res.surveys, purpose, m, None, None, 0, 0)
        rec["exist"] = "존재" if m is not None or P.get("exist") else ""
        self._pt_put_new(rec, lead)
        self._pt_added(rec, f"검측위치 #{rec['no']} 추가 ({purpose})", edit=True)
        if m is None and not lead["sk"] and self.members:
            self.status.config(text="부재가 없는 위치입니다 — 좌표만 기록합니다.")

    def _pt_put_new(self, rec, lead):
        """새 기록을 놓은 자리에 (아직 목록에는 안 넣음)"""
        rec["id"] = max((s["id"] for s in self.res.surveys), default=0) + 1
        if not rec.get("label"):
            rec["no"] = self._pt_next_no(rec["purpose"])
        PR.put_at(rec, lead["loc"])
        rec["name"] = SV.member_name(lead["loc"][0])
        rec["bx"], rec["by"] = 26 / self.s, 30 / self.s
        PR.set_lead(rec, self.res.by_id(), lead.get("bub"), lead.get("mark"))
        rec["inspector"] = self.cfg.get("inspector", "")
        rec["updated"] = SV.now_iso()
        if lead.get("sk"):
            PR.apply_sketch(rec, lead["sk"], self.P)

    def _pt_added(self, rec, msg, edit=False):
        self._pt_pick = None
        self.cv.delete("ptdraft")
        self._push_undo(light=True)
        self.res.surveys.append(rec)
        self._set_dirty(True)
        self.log(msg)
        self.status.config(text=msg)
        self._works_fill()
        self.redraw()
        self._sv_select(rec["id"])
        if edit:
            self._sv_begin_edit()

    # ------------------------------------------------------------------ 하중조사 영역
    def _pt_shape(self, k):
        self.area_shape.set(k)
        self.cfg["sv_area_shape"] = k
        S.save(self.cfg)
        self._pt_poly = None
        self._pt_draw()
        self._pt_bar()

    def _pt_poly_add(self, x, y):
        d = self._pt_poly or []
        if self.os_on.get():
            x, y = self._snap_point(x, y)[2]
        if len(d) >= 3 and math.dist((x, y), d[0]) * self.s < 12:
            self._pt_poly_done()
            return
        if d and math.dist((x, y), d[-1]) * self.s < 3:             # 더블클릭의 두 번째 누름
            return
        self._pt_poly = d + [(x, y)]
        self._pt_draw()
        self._pt_bar()

    def _pt_poly_back(self):
        self._pt_poly = self._pt_poly[:-1] or None
        self._pt_draw()
        self._pt_bar()

    def _pt_poly_done(self):
        d = self._pt_poly or []
        if len(d) < 3:
            self.status.config(text="꼭짓점을 3개 이상 찍으세요")
            return
        self._pt_poly = None
        self.cv.delete("ptdraft")
        self._pt_bar()
        flat = [round(c) for q in d for c in q]
        if SV.area_m2({"poly": flat}) * 1e6 * self.s ** 2 < 150:
            self.status.config(text="영역이 너무 작습니다")
            return
        self._pt_new_area((min(q[0] for q in d), min(q[1] for q in d), max(q[0] for q in d), max(q[1] for q in d)), flat)

    def _pt_new_area(self, r, poly=None):
        if not self._sv_guard():
            return
        purpose = self.sv_purpose.get()
        x0, y0, x1, y1 = min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])
        rec = SV.new_record(self.res.surveys, purpose, None, None, None, (x0 + x1) / 2, (y0 + y1) / 2)
        rec.update(no=self._pt_next_no(purpose), area=[round(v, 1) for v in (x0, y0, x1, y1)], mark="top", inspector=self.cfg.get("inspector", ""))
        if poly:
            rec["poly"] = poly
            rec["x"], rec["y"] = sum(poly[::2]) * 2 / len(poly), sum(poly[1::2]) * 2 / len(poly)
        ax, ay = SV.anchor(rec, {})
        rec["bx"], rec["by"] = (x0 + x1) / 2 - ax, y1 - ay + 18 / self.s       # 번호 = 윗변 가운데 위
        self._pt_added(rec, f"하중조사 영역 #{rec['no']} 추가 — {SV.position_text(rec, {})}", edit=True)
        self._pt_bar()

    # ------------------------------------------------------------------ 번호에서 : 이동 · 복사 · 다중복사 · 수정 · 삭제
    def _pt_name(self, r):
        return f"{r['label']}번" if r.get("label") else f"#{SV.no_text(r)}"

    def rec_actions(self, rec, at=None):
        """번호를 길게 누르거나 오른쪽 클릭 (어플 recActions)"""
        self._sv_select(rec["id"])
        rec = self._sv_current()
        if rec is None or self.sel_sv != rec["id"]:
            return None

        def go(k):
            s.close()
            {"edit": self._sv_begin_edit, "del": lambda: self._pt_erase([self._pt_rec(rec["id"])])}.get(k, lambda: self._pt_start(k))()

        def draw(s):
            s.head(f"{self._pt_name(rec)} {rec['purpose']}" + (f" · {rec['name']}" if rec.get("name") else ""))
            s.note(SV.summary(rec, self.P) or "입력 전")
            cells(s.body, [("✥ 이동", "누른 곳으로 옮김", lambda: go("move"), {}), ("⧉ 복사", "같은 번호·내용 하나 더", lambda: go("copy"), {}),
                           ("⧉⧉ 다중복사", "여러 곳에 이어서", lambda: go("mcopy"), {}), ("✎ 수정", "조사 내용 고치기", lambda: go("edit"), {})], cols=4).pack(fill="x")
            s.left("삭제", lambda: go("del"), danger=True)
            s.right("닫기", s.cancel)
        s = self._pt_sheet = Sheet(self, "검측점", draw, width=560, at=(at[0] + 12, at[1] + 12) if at else None)
        return s

    def _pt_start(self, kind):
        """고른 검측점으로 이동 · 복사 … 시작 → 다음에 도면을 누르면 그 자리에"""
        if not self._sv_guard():
            return
        rec = self._sv_current()
        if rec is None:
            return
        if kind in ("move", "copy", "mcopy") and rec.get("t1") is not None:
            messagebox.showinfo("검측점", "구간 기록은 옮기거나 복사할 수 없습니다. 지우고 다시 그리세요.", parent=self.root)
            return
        self._pt_sel, self._pt_poly = [], None
        self._pt_act = {"kind": kind, "id": rec["id"], "made": [], "force": False}
        self._sv_fill_form()
        self._pt_bar()
        self.redraw_soon()

    def _pt_done(self):
        """하던 일 끝내기 (다중복사 [✔ 완료] · ✕ 취소 · 선택 해제)"""
        act = self._pt_act
        self._pt_reset()
        if act and act["kind"] == "mcopy":
            self.status.config(text=f"다중복사 완료 — {len(act['made'])}곳" if act["made"] else "다중복사를 끝냈습니다")
        self.redraw()

    def _pt_act_at(self, a, b):
        if not self._sv_guard():
            return
        act, rec = self._pt_act, self._pt_rec(self._pt_act["id"])
        if rec is None:
            self._pt_done()
            return
        k = act["kind"]
        if k != "mcopy":
            self._pt_act = None
            self._pt_bar()
        if k in ("move", "place"):
            self._push_undo(light=True)
            self._pt_place(rec, a, b, keep=k == "move")
            self._pt_changed(f"{self._pt_name(rec)} {'이동' if k == 'move' else '위치를 다시 지정했습니다'}", rec["id"])
            return
        if k == "add":
            self._pt_add_same(rec, dict(self._pt_locate(*a), bub=b))
            return
        force = act["force"] or self._pt_kind_ok(rec, a)
        if not force:
            return
        act["force"] = act["force"] or force == "ask"
        self._push_undo(light=True)
        new = self._pt_copy_to(rec, a, b, keep=force == "ask" or act["force"])
        if k == "mcopy":
            act["made"].append(new["id"])
            self._pt_changed(f"{len(act['made'])}곳 복사 — 계속 누르거나 [✔ 완료]")
            self._pt_bar()
        else:
            self._pt_changed(f"{self._pt_name(new)} 복사 — 도면에는 같은 번호 {new.get('label') or new['no']}", new["id"])

    def _pt_changed(self, msg, sid=None):
        self._set_dirty(True)
        self._works_fill()
        self.log(msg)
        self.redraw()
        if sid is not None:
            self._sv_select(sid)
        elif self._sv_edit is None:
            self._sv_fill_form()
        self.status.config(text=msg)

    def _pt_kind_ok(self, rec, a):
        """복사할 곳의 부재 종류가 다르면 물어봄 (예: 기둥을 보 위에) → True · 'ask'(그대로 복사) · False"""
        if not (self.P.get(rec["purpose"]) or {}).get("size"):
            return True
        L = self._pt_locate(*a)
        m, sk = L["loc"][0], L["sk"]
        old = self.res.by_id().get(rec.get("member"))
        if (m is None and not sk) or not (rec.get("skm") or old or PR.name_parts(rec)[0]):
            return True
        k0 = PR.member_kind(rec, old, next((s for s in self.res.sketches or [] if s.get("uid") == rec.get("skm")), None) if rec.get("skm") else None)
        k1 = PR.member_kind({}, m, sk)
        if k0 in ("slab", k1):
            return True
        nm = {"column": "기둥", "beam": "보", "wall": "벽"}
        v = choose(self, "부재 종류가 다릅니다", f"{(sk or {}).get('label') or SV.member_name(m)}({nm[k1]})로 확인되는데 {rec.get('name') or nm[k0]}({nm[k0]}) 내용으로 "
                   "복사할까요?", [("예 — 그대로 복사", "", True)], cancel="아니요")
        return "ask" if v else False

    def _pt_place(self, rec, a, b, keep=True, keep_content=False):
        """점 a(+번호 b) 로 옮기기 (어플 placeAtPoint)"""
        byid = self.res.by_id()
        an, off = SV.anchor(rec, byid) if SV.is_placed(rec) else a, (rec.get("bx", 0.0), rec.get("by", 0.0))
        if SV.area_rect(rec) or SV.line_pts(rec):
            PR.shift(rec, a[0] - an[0], a[1] - an[1])
        else:
            L = self._pt_locate(*a)
            old, m = byid.get(rec.get("member")), L["loc"][0]
            auto = not rec.get("name") or (old is not None and rec["name"] == SV.member_name(old))
            PR.put_at(rec, L["loc"])
            if keep_content:
                rec.pop("skm", None)
            else:
                if auto and m is not None:
                    rec["name"] = SV.member_name(m)
                    PR.clear_name(rec)
                if L["sk"]:
                    PR.apply_sketch(rec, L["sk"], self.P)
                else:
                    rec.pop("skm", None)
        rec["bx"], rec["by"] = off if keep else (26 / self.s, 30 / self.s)
        PR.set_lead(rec, byid, b)
        rec["updated"] = SV.now_iso()

    def _pt_twin(self, src):
        """내용이 같은 새 기록 (사진은 빼고)"""
        rec = copy.deepcopy(src)
        rec.update(id=max((s["id"] for s in self.res.surveys), default=0) + 1, uid=uuid.uuid4().hex, updated=SV.now_iso(), photos=[], date=SV.date.today().isoformat(),
                   inspector=self.cfg.get("inspector", ""))
        for k in ("calc", "editor", "req"):
            rec.pop(k, None)
        for e in ((rec.get("fields") or {}).get("eq") or {}).values():      # 장비조사: 번호 · 값만, 사진은 그 자리에서 새로
            if isinstance(e, dict):
                e.pop("ph", None)
        if isinstance(rec.get("notes"), list):
            rec["notes"] = [n for n in rec["notes"] if n.get("t") != "photo"]
        return rec

    def _pt_copy_to(self, src, a, b, keep=False):
        """균열 = 같은 번호 위치 추가, 그 밖 = 번호-01, -02 … → 새 기록"""
        rec = self._pt_twin(src)
        if (self.P.get(src["purpose"]) or {}).get("crack") and src.get("label"):
            rec["no"] = self._pt_next_no(src["purpose"])
            rec["name"] = ""
            rec["fields"].pop("ea", None)                     # 새 위치 = 1개소부터
        else:
            root = src.get("copyOf") or src["uid"]
            rec.pop("owner", None)
            rec["copyOf"] = root
            rec["sub"] = max((int(x.get("sub") or 0) for x in self.res.surveys if x.get("copyOf") == root), default=0) + 1
        self._pt_place(rec, a, b, keep_content=keep)
        self.res.surveys.append(rec)
        return rec

    def _pt_add_same(self, src, lead):
        """같은 균열번호를 다른 위치에 하나 더"""
        self._pt_pick = None
        self._push_undo(light=True)
        new = self._pt_copy_to(src, lead["loc"][3], lead.get("bub"))
        if lead.get("mark"):
            new["mark"] = lead["mark"]
        n = sum(1 for r in self._sv_group_recs() if PR.same_crack(r, new) and SV.is_placed(r))
        self._pt_changed(f"{new.get('label')}번 위치 추가 — 지금 {n}곳 · 이 위치 사진을 넣으세요", new["id"])

    # ------------------------------------------------------------------ 지우기
    def _pt_erase(self, lst):
        lst = [r for r in lst if r]
        if not lst or (self._sv_edit is not None and self._sv_edit["id"] not in {r["id"] for r in lst} and not self._sv_guard()):
            return False
        ids = {r["id"] for r in lst}
        phs = [p for r in lst for p in r.get("photos", []) if isinstance(p, str) and os.path.isfile(p)]
        nm = self._pt_name(lst[0]) + " 검측점" if len(lst) == 1 else f"검측점 {len(lst)}개"
        if phs and not messagebox.askyesno("지우기", f"{nm} · 사진 {len(phs)}장을 지울까요?\n\n사진은 사진 폴더의 '_삭제사진' 으로 옮깁니다. [되돌리기] 로 사진까지 되살릴 수 있습니다.",
                                           parent=self.root):
            return False
        if self._sv_edit is not None and self._sv_edit["id"] in ids:
            self._sv_edit = None
        self._push_undo(light=True)
        self.res.surveys = [r for r in self.res.surveys if r["id"] not in ids]
        if self.sel_sv in ids:
            self.sel_sv = None
        SV.trash_photos(self.cfg, self.project, phs, [p for r in self.res.surveys for p in r.get("photos", [])], moved=self._pt_trash)
        self._pt_sel, self._pt_copy = [], False
        self._pt_bar()
        self._sv_fill_form()
        self._pt_changed(f"{nm} 지움 — [되돌리기] 가능")
        return True

    # ------------------------------------------------------------------ 영역선택
    def _pt_seen(self, r):
        return SV.is_placed(r) and r.get("purpose") not in self.sv_hidden

    def _pt_sel_box(self):
        byid, pts = self.res.by_id(), []
        for i in self._pt_sel:
            r = self._pt_rec(i)
            if r:
                pts += [self.w2s(*SV.anchor(r, byid)), self.w2s(*SV.bubble(r, byid)), *(self.w2s(*q) for q in SV.line_pts(r) or [])]
        if not pts:
            return None
        return min(p[0] for p in pts) - 24, min(p[1] for p in pts) - 24, max(p[0] for p in pts) + 24, max(p[1] for p in pts) + 24

    def _pt_area_kind(self, sx, sy):
        b = self._pt_sel_box()
        return "shift" if b and (self._pt_copy or (b[0] <= sx <= b[2] and b[1] <= sy <= b[3])) else "box"

    def _pt_box(self, a, b):
        """끌어서 네모 = 그 안의 검측점 · 그냥 누르기 = 하나 더하기/빼기"""
        if b is None:
            r = self._sv_hit(*a)
            if r is None:
                self._pt_sel = []
            elif r["id"] in self._pt_sel:
                self._pt_sel.remove(r["id"])
            else:
                self._pt_sel.append(r["id"])
        else:
            x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
            byid = self.res.by_id()
            self._pt_sel = [r["id"] for r in self.res.surveys if self._pt_seen(r) and any(
                x0 <= q[0] <= x1 and y0 <= q[1] <= y1 for q in (*(() if r.get("mark") == "none" else (SV.anchor(r, byid),)), SV.bubble(r, byid)))]
        self._pt_copy = False
        self._pt_bar()
        self._draw_selection()
        self.status.config(text=f"검측점 {len(self._pt_sel)}개 선택" if self._pt_sel else "끌어서 네모로 검측점을 고르세요")

    def _pt_movable(self):
        return [r for i in self._pt_sel if (r := self._pt_rec(i)) and r.get("t1") is None]

    def _pt_copy_on(self):
        self._pt_copy = True
        self._pt_bar()
        self._draw_selection()

    def _pt_shift(self, dx, dy):
        lst = self._pt_movable()
        if not lst or not self._sv_guard():
            return
        lst = self._pt_movable()                              # 저장하면 기록이 새 것으로 바뀜
        byid = self.res.by_id()
        self._push_undo(light=True)
        made = []
        for r in lst:
            a, b = SV.anchor(r, byid), SV.bubble(r, byid)
            if self._pt_copy:
                made.append(self._pt_copy_to(r, (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy), keep=True)["id"])
            else:
                self._pt_place(r, (a[0] + dx, a[1] + dy), None)
        t = f"{len(lst)}개 {'복사' if made else '이동'} — [되돌리기] 가능"
        if made:
            self._pt_sel = made
        self._pt_copy = False
        self._pt_bar()
        self._pt_changed(t)

