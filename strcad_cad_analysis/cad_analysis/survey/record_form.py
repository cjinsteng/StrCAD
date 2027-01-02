"""오른쪽 입력창 — 어플 입력창(app.js renderForm · pick · saveEdit)과 같은 순서 · 같은 방식

순서: 용도 → 번호(균열번호 · 빠진 번호) → 용도별 칸(균열 crack_form.py · 장비조사 equip_in.py · 부재유무 · 부재명 종류/기호/번호 · 치수 [찾기] · 철근 · 슈미트 · 탄산화)
      → 사진(끌어다 놓기 · ✕) → 📌 촬영요청 → 추가사항(＋타이핑 · ＋스케치 · ＋촬영본 스케치) → 조사일 · 검측자 → INPUT
저장: 같은 균열번호가 여러 곳이면 모두 바꿀지 이 위치만 새 번호로 할지 물음 · 이어진 스케치 부재와 크기가 다르면 물음
"""
from __future__ import annotations

import copy
import os
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common import settings as S
from cad_analysis.sched import schedule as SC
from cad_analysis.survey import crack_form as CF
from cad_analysis.survey import find_dlg as FD
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey import survey as SV
from cad_analysis.survey import survey_ui as SU
from cad_analysis.survey.sheet_dlg import Sheet, ask_text, choose, entry, pick

BG = TH.PANEL
TITLES = {"mkind": "부재 종류", "mcode": "부재 기호", "mnum": "부재 번호"}
NDT = ("schmidt", "carb_cover", "carb_depth")


class RecordMixin:
    # ------------------------------------------------------------------ 칸 만들기
    def _rf_row(self, label, cmd=None):
        """왼쪽 이름표 + 오른쪽 틀 → (틀)"""
        f = self.sv_form
        lb = tk.Label(f, text=label, bg=BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), width=7, anchor="w", justify="left", wraplength=58,
                      cursor="hand2" if cmd else "")
        lb.grid(row=self._rf_r, column=0, sticky="nsew", padx=(0, 4), pady=2)
        if cmd:
            lb.bind("<Button-1>", lambda e: cmd())
        g = tk.Frame(f, bg=BG)
        g.grid(row=self._rf_r, column=1, columnspan=3, sticky="ew", pady=2)
        self._rf_r += 1
        return g

    def _rf_cells(self, g, items):
        """[(글자, 명령)] 을 같은 폭으로 — 글자만 있으면 사이 표시(X · /)"""
        c = 0
        for t, cmd in items:
            if cmd is None:
                tk.Label(g, text=t, bg=BG, font=(TH.FAM, 11)).grid(row=0, column=c, padx=3)
            else:
                g.columnconfigure(c, weight=1, uniform="v")
                self._sv_button(g, t, cmd, dim=self._sv_edit is None).grid(row=0, column=c, sticky="nsew", ipady=1)
            c += 1

    def _rf_wide(self, w, pady=3):
        w.grid(row=self._rf_r, column=0, columnspan=4, sticky="ew", pady=pady)
        self._rf_r += 1
        return w

    def _rf_val(self, rec, key, field=False, choices=None, unit=None, title=None, pre=""):
        v = ((rec.get("fields") or {}) if field else rec).get(key)
        u = SV.FIELD_UNIT.get(key, "") if unit is None else unit
        t = f"{pre}{v}{u}" if v not in (None, "") else pre.strip() or "선택"
        return t, lambda: self._sv_pick(key, field, choices, title, unit)

    def _sv_button(self, parent, text, cmd, dim=False):
        """값 칸 — 누르면 고르기 창 (보기 상태는 연한 칸, 눌러도 바로 편집 시작)"""
        return tk.Button(parent, text=text, command=cmd, bg=TH.SOFT if dim else TH.PANEL, fg=TH.INK if dim else TH.SEL_INK, relief="flat",
                         activebackground=TH.SEL_BG, activeforeground=TH.SEL_INK, highlightthickness=1, highlightbackground=TH.LINE if dim else TH.SEL_LINE,
                         bd=0, font=(TH.FAM, 11), cursor="hand2")

    def _sv_rec(self):
        """입력창에 보이는 기록 — 편집 중이면 그 사본"""
        return self._sv_edit if self._sv_edit is not None else self._sv_current()

    # ------------------------------------------------------------------ 입력창
    def _sv_fill_form(self):
        f = getattr(self, "sv_form", None)
        if f is None:
            return
        for w in f.winfo_children():
            w.destroy()
        rec = self._sv_rec()
        self._sv_fill_act()
        self._rf_r = 0
        f.columnconfigure((1, 2, 3), weight=1)
        if rec is None:
            self.sv_pos_lbl.config(text="")
            self._rf_wide(tk.Label(f, bg=BG, fg=TH.MUTED, font=(TH.FAM, 10), justify="left", anchor="w", wraplength=340, text=(
                "도면에서 점을 누른 채 끌어서 번호 자리에 놓으면 새 검측점이 됩니다.\n\n"
                "· 번호를 누르면 여기에 조사 내용이 나옵니다\n· 번호를 끌면 번호 자리가 바뀝니다\n"
                "· 번호를 길게 누르거나 오른쪽 클릭하면 이동 · 복사 · 다중복사 · 수정 · 삭제\n"
                "· 영역선택: 네모로 여러 개를 골라 한꺼번에 이동 · 복사 · 지우기")), 20)
            return
        byid = self.res.by_id()
        P = self.P.get(rec["purpose"], SV.DEFAULT_PURPOSES["부재검측"])
        ent = self._sched_entry(rec)
        self.sv_pos_lbl.config(text=SV.position_text(rec, byid) + ("\n" + SV.drawing_text(rec, byid) if SV.drawing_text(rec, byid) else "")
                               + (f"\n부재일람 {SC.full_name(ent)}: {SC.design_text(ent)}" if ent else ""))
        line, prev = bool(P.get("line")), bool(P.get("crack") and PR.prev_key(rec))
        if line:
            tk.Label(self._rf_row("용도"), text=rec["purpose"], bg=BG, font=(TH.FAM, 12, "bold")).pack(anchor="w")
        else:
            self._rf_cells(self._rf_row("용도"), [self._rf_val(rec, "purpose", choices=[k for k, v in self.P.items() if not v.get("line")])])
        if P.get("crack") and rec.get("label"):
            self._rf_crack_no(rec)
        else:
            self._rf_cells(self._rf_row("번호"), [self._rf_val(rec, "no")])
        if P.get("crack"):
            self._rf_r = CF.build(self, f, rec, self._sv_edit is not None, self._rf_r)
        elif P.get("area"):
            self._rf_cells(self._rf_row("구역명"), [self._rf_val(rec, "name", choices=SV.AREA_NAMES)])
        elif P.get("photo_only"):
            self._rf_view(rec)
        elif P.get("equip"):
            from cad_analysis.survey import equip_in as EI
            self._rf_r = EI.build(self, f, rec, self._rf_r)
        elif line:
            self._rf_line(rec, P)
        else:
            self._rf_member(rec, P)
        if P.get("size") and (P.get("crack") or P.get("area")):
            self._rf_cells(self._rf_row("치수"), [self._rf_val(rec, "size_b"), ("X", None), self._rf_val(rec, "size_h")])
        if P.get("length") and rec["purpose"] != "부재검측":                # 부재검측 길이는 어플에서 뺌 (적어 둔 값은 남음)
            self._rf_cells(self._rf_row("길이"), [self._rf_val(rec, "length")])
        if P.get("rebar"):
            self._rf_cells(self._rf_row("철근"), [("입력됨." if SV.rebar_filled(rec) else "선택", self._sv_rebar)])
        fields = [] if P.get("crack") or P.get("photo_only") or line else P.get("fields") or []
        if any(x[0] == "schmidt" for x in fields):
            self._rf_ndt(rec)
        if rec.get("design"):
            self._rf_design(rec["design"])
        if P.get("exist") and (P.get("crack") or P.get("area")):
            self._rf_cells(self._rf_row("부재유무"), [self._rf_val(rec, "exist")])
        for key, lab, unit, ch in fields:
            if key not in NDT:
                self._rf_cells(self._rf_row(lab), [self._rf_val(rec, key, True, ch, unit)])
        if P.get("area"):
            self._rf_wide(tk.Label(f, text=f"하중 참고  ·  면적 {SV.area_m2(rec):.1f} m²\n{SV.load_text(rec.get('fields')) or '용도 · 마감 · 천장을 고르면 계산됩니다'}\n"
                                           "활하중 = KDS 41 12 00 표 3.2-1 · 마감 · 천장 = 일반 단위중량 참고값", bg="#ecfdf5", fg="#0f766e", font=(TH.FAM, 9, "bold"),
                                   justify="left", anchor="w", padx=8, pady=6, wraplength=340), (6, 2))
        if not P.get("equip"):                                        # 장비조사 사진은 시험마다 (equip_in.py)
            self._rf_photos(rec, prev)
        if not prev:
            self._rf_req(rec)
        self._rf_notes(rec)
        self._rf_cells(self._rf_row("조사일"), [self._rf_val(rec, "date", choices=[SV.date.today().isoformat()])])
        names = list(dict.fromkeys(x for x in (self.cfg.get("inspector"), rec.get("inspector")) if x))
        self._rf_cells(self._rf_row("검측자"), [self._rf_val(rec, "inspector", choices=names, title="검측자")])
        if rec.get("editor") and rec["editor"] != rec.get("inspector"):
            tk.Label(self._rf_row("고친 사람"), text=f"{rec['editor']} · {str(rec.get('updated') or '')[:16].replace('T', ' ')}", bg=BG, font=(TH.FAM, 10)).pack(anchor="w")
        if P.get("size") and not P.get("area"):
            c = (rec.get("calc") or {}).get("result")
            self._rf_wide(tk.Button(f, text="INPUT" + (f"\n{'✔' if c.get('ok') else '✘'} {c.get('summary', '')}" if c else "\n상세 입력 · 휨/전단 검토"), bg=TH.PANEL,
                                    fg=(TH.OK if c.get("ok") else TH.NG) if c else TH.INK, font=(TH.FAM, 11, "bold"), relief="flat", highlightthickness=1,
                                    highlightbackground=TH.LINE2, cursor="hand2", pady=4, command=self._sv_detail), (8, 4))

    def _sv_fill_act(self):
        """맨 아래 버튼줄 · 위의 '편집 중' 표시 (입력 칸은 그대로 두고 이것만 바꿀 수 있게)"""
        act, rec = self.sv_act, self._sv_rec()
        for w in act.winfo_children():
            w.destroy()
        self.sv_mode_lbl.config(text="✎ 편집 중 — 저장을 누르세요" if self._sv_edit is not None else "")
        if rec is None:
            return
        ttk.Button(act, text="위치 삭제", width=8, style="Danger.TButton", command=lambda: self._sv_delete(self._sv_current())).pack(side="left")
        ttk.Button(act, text="닫기", width=5, command=self._sv_close).pack(side="right", padx=(6, 0))
        on = self._sv_edit is not None
        tk.Button(act, text="💾 저장" if on else "✎ 편집", bg=TH.ACCENT, fg="white", activebackground=TH.ACCENT_D, activeforeground="white", relief="flat",
                  font=(TH.FAM, 11, "bold"), padx=14, command=self._sv_save_edit if on else self._sv_begin_edit).pack(side="right")
        if on:
            ttk.Button(act, text="취소", width=5, command=self._sv_cancel_edit).pack(side="right", padx=6)

    # ---- 용도별 칸
    def _rf_crack_no(self, rec):
        """균열번호 — 숫자 고치기 · 빠진 번호 채우기 · 전차번호로 되돌리기"""
        pk, cur = PR.prev_key(rec), str(rec.get("label") or "")
        g = self._rf_row("균열번호")
        st = {"v": cur}
        e = entry(g, cur, lambda t: st.update(v=t), width=7, font=13)
        e.pack(side="left", ipady=3)
        tk.Label(g, text="번", bg=BG, font=(TH.FAM, 10)).pack(side="left", padx=(4, 8))
        put = lambda _e=None: str(st["v"]) != str((self._sv_rec() or {}).get("label") or "") and self._sv_set_no(st["v"])      # noqa: E731
        e.bind("<Return>", put)
        e.bind("<FocusOut>", lambda ev: e.winfo_exists() and self._sv_rec() is not None and put())
        self._rf_no = (e, put)
        if pk:
            no = PR.prev_no(next((i for i in self._sv_prev_items() if i.get("key") == pk), None))
            chips, lab = [no] if no and no != cur else [], "전차번호 "
        else:
            chips, lab = [str(n) for n in self._sv_crack_missing()[:12]], ""
        if chips:
            if not lab:
                tk.Label(g, text="빠진 번호", bg=BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
            h = tk.Frame(g, bg=BG)
            h.pack(side="left")
            for i, n in enumerate(chips):
                pick(h, lab + n, lambda n=n: self._sv_set_no(n), warn=True, size=9).grid(row=i // 5, column=i % 5, padx=1, pady=1)

    def _sv_set_no(self, v):
        """균열번호 바꾸기 — 다른 손상과 겹치면 고르기 창"""
        import re
        e0 = self._sv_rec()
        if e0 is None:
            return
        m = re.search(r"\d+(\.\d+)*" if PR.prev_key(e0) else r"\d+", str(v))
        if not m or not self._sv_begin_edit(fill=False):
            self._sv_fill_form()
            return
        v, e = m.group(0), self._sv_edit
        dups = self._sv_dups(v, e)

        def put(n):
            e["label"], e["no"] = n, int(re.match(r"\d+", n).group(0))
            e["_split_ok"] = True
            self._sv_fill_form()
            self.status.config(text=f"{n}번은 이미 있습니다 — 같은 번호(같은 균열의 다른 위치)로 묶입니다" if dups and n == v else f"균열번호 {n}번 — 저장을 누르세요")
        if any(PR.prev_key(r) != PR.prev_key(e) for r in dups) and str(e.get("label")) != v:
            from cad_analysis.survey.crack_add import dup_page
            s = Sheet(self, "균열번호", lambda s: (dup_page(s, self, v, e, lambda n: (s.close(), put(n))), s.right("취소", s.cancel)),
                      on_cancel=self._sv_fill_form)
            self._pt_sheet = s
            return
        put(v)

    def _rf_view(self, rec):
        """전경사진 — 구분(외부 / 내부) → 위치"""
        side, g = SV.view_side(rec), self._rf_row("구분")
        g.columnconfigure((0, 1), weight=1, uniform="v")
        for i, t in enumerate(("외부", "내부")):
            pick(g, t, lambda v=t: self._sv_side(v), on=t == side).grid(row=0, column=i, sticky="ew", padx=1)
        if side == "내부":
            self._rf_cells(self._rf_row("위치"), [self._rf_val(rec, "room", True, SV.room_choices(self.cfg), title="위치")])
        else:
            x = next(x for x in SV.DEFAULT_PURPOSES["전경사진"]["fields"] if x[0] == "loc")
            self._rf_cells(self._rf_row("위치"), [self._rf_val(rec, "loc", True, x[3])])

    def _rf_line(self, rec, P):
        """기울기 · 부동침하 — 어플에서 계산한 값 보기만 (v2.125)"""
        way = SV.tilt_way(rec)
        other = [k for w, ks in SV.TILT_ONLY.items() if w != way for k in ks]
        rows = [(lab, way if key == "way" else (rec.get("fields") or {}).get(key) or "", unit) for key, lab, unit, _c in P.get("fields") or [] if key not in other]
        hs, seg, _t = SV.line_labels(rec)
        rows = [(a, f"{b}{u}" if b else "-") for a, b, u in rows]
        for i, h in enumerate(hs):
            rows.append((f"점 {i + 1}", f"높이 {h or '-'} mm" + (f"   (앞 점과 {seg[i - 1][0]} mm{', 기울기 ' + seg[i - 1][1] if seg[i - 1][1] else ''})" if i else "")))
        for a, b in rows:
            tk.Label(self._rf_row(a), text=b, bg=BG, font=(TH.FAM, 11), justify="left", wraplength=270).pack(anchor="w")
        self._rf_wide(tk.Label(self.sv_form, text="기울기 · 부동침하 측정값은 어플에서 입력합니다.", bg=BG, fg=TH.MUTED, font=TH.FONT, anchor="w"))

    def _rf_name(self, rec):
        k, c, n = PR.name_parts3(rec)
        self._rf_cells(self._rf_row("부재명"), [(k or "종류", lambda: self._sv_pick("mkind", choices=PR.MEMBER_KINDS)),
                                             (c or "기호", lambda: self._sv_pick("mcode", choices=PR.CODES)),
                                             (n or "번호", lambda: self._sv_pick("mnum", choices=[str(i) for i in range(1, 13)]))])

    def _rf_size(self, rec):
        """슬래브 · 바닥 · 벽 = 두께, 조적벽 = 쌓기 / 두께, 나머지 = B × H"""
        sk, k = PR.size_kind(rec), PR.name_parts3(rec)[0]
        if sk == "thk":
            self._rf_cells(self._rf_row("두께"), [self._rf_val(rec, "size_b", choices=[str(v) for v in PR.THK[k]], title=f"{k} 두께")])
        elif sk == "mw":
            self._rf_cells(self._rf_row("두께"), [self._rf_val(rec, "mw", True, list(PR.MW_BRICK), "", "조적벽 (벽돌 쌓기)"), ("/", None),
                                                self._rf_val(rec, "size_b", choices=list(PR.MW_BRICK.values()), title="조적벽 두께")])
        else:
            self._rf_cells(self._rf_row("치수"), [self._rf_val(rec, "size_b"), ("X", None), self._rf_val(rec, "size_h")])

    def _rf_find(self):
        pick(self._rf_row("일람표"), "🔎 찾기 (부재명 · 치수 · 배근)", self._sv_find, size=10).pack(fill="x")

    def _rf_member(self, rec, P):
        if P.get("exist"):
            self._rf_cells(self._rf_row("부재유무"), [self._rf_val(rec, "exist")])
        self._rf_name(rec)
        if P.get("size"):
            self._rf_size(rec)
            self._rf_find()

    def _rf_ndt(self, rec):
        """슈미트 －/＋ · 탄산화 피복 · 깊이"""
        fl = rec.get("fields") or {}
        try:
            n = int(float(fl.get("schmidt") or 0))
        except ValueError:
            n = 0
        g = self._rf_row("슈미트")

        def step(d):
            self._sv_set_field("schmidt", str(n + d) if n + d > 0 else "")
            self._sv_fill_form()
        tk.Button(g, text="－", width=3, command=lambda: step(-1)).pack(side="left")
        tk.Label(g, text=f"{n}회" if n else "-", bg=BG, font=(TH.FAM, 12, "bold"), width=6).pack(side="left")
        tk.Button(g, text="＋", width=3, command=lambda: step(1)).pack(side="left")
        tk.Label(g, text="  친 횟수", bg=BG, fg=TH.MUTED, font=(TH.FAM, 8)).pack(side="left")
        self._rf_cells(self._rf_row("탄산화"), [self._rf_val(rec, "carb_cover", True, ["20", "30", "40", "50", "60", "70"], "mm", pre="피복 "), ("·", None),
                                             self._rf_val(rec, "carb_depth", True, ["0", "5", "10", "15", "20", "25", "30", "40"], "mm", pre="깊이 ")])

    def _rf_design(self, d):
        from cad_analysis.sched import schedlist as SL
        try:
            bar = " / ".join(x for x in (SL.rebar_text(p) for p in d.get("pos") or []) if x) if hasattr(SL, "rebar_text") else ""
        except Exception:       # noqa: BLE001
            bar = ""
        bar = bar or " ".join(f"{k.split('|')[0]} {v}" for k, v in list(PR.sched_rebar(d.get("pos"), d.get("kind")).items())[:4])
        tk.Label(self._rf_row("설계\n(일람표)"), text=f"{d.get('code') or ''}  {PR.sched_size(d)}\n{bar}".strip(), bg=TH.SOFT, font=TH.FONT, justify="left", anchor="w",
                 padx=6, pady=4, wraplength=270).pack(fill="x")

    # ---- 사진 · 촬영요청 · 추가사항
    def _rf_photos(self, rec, prev):
        from cad_analysis.survey.crack_add import pick_photos, thumbs
        b = self._rf_wide(self._sv_button(self.sv_form, f"🖼 사진 넣기{' (' + str(len(rec.get('photos') or [])) + ')' if rec.get('photos') else ''}   ⇩ 여기에 끌어다 놓기",
                                          lambda: (fs := pick_photos(self)) and self._sv_drop_photos(fs)), (8, 3))
        SU.add_drop(b, self._sv_drop_photos)
        if rec.get("photos") and not prev:
            g = tk.Frame(self.sv_form, bg=BG)
            thumbs(self, g, rec["photos"], self._sv_photo_del, cols=3, size=(104, 78)).pack(anchor="w")
            self._rf_wide(g, (2, 4))

    def _sv_photo_del(self, path):
        """이 기록에서 사진 빼기 (파일은 사진 폴더에 남음)"""
        if not self._sv_begin_edit(fill=False):
            return
        e = self._sv_edit
        e["photos"] = [p for p in e.get("photos") or [] if p != path]
        eq = (e.get("fields") or {}).get("eq")
        if isinstance(eq, dict):                            # 장비조사 시험의 사진 목록에서도 (어플에서 온 것은 고유값으로 적혀 있음)
            from cad_analysis.survey.equip_in import photo_keys
            ks = photo_keys(path)
            for x in eq.values():
                if isinstance(x, dict) and x.get("ph"):
                    x["ph"] = [p for p in x["ph"] if p not in ks]
        if isinstance(e.get("notes"), list):                # 촬영본 스케치 사진을 지우면 그 기록도
            e["notes"] = [n for n in e["notes"] if not (n.get("t") == "photo" and (n.get("sk") == path or n.get("sn") == os.path.basename(path)))]
        self._sv_fill_form()

    def _rf_req(self, rec):
        rq, g = rec.get("req"), self._rf_row("📌 촬영\n요청")

        def put(v):
            if self._sv_begin_edit(fill=False):
                self._sv_edit.pop("req", None)
                if v is not None:
                    self._sv_edit["req"] = {"note": v or "추가 촬영", "by": self.cfg.get("inspector", ""), "t": SV.now_iso()}
                self._sv_fill_form()
        if rq:
            tk.Label(g, text=rq.get("note") or "촬영 요청", bg="#fff7ed", fg="#c2410c", font=(TH.FAM, 10, "bold"), anchor="w", padx=6, pady=5, wraplength=190,
                     justify="left").pack(side="left", fill="x", expand=True)
            tk.Button(g, text="✓ 완료", command=lambda: put(None), relief="flat", bg=TH.CHIP, cursor="hand2").pack(side="right", padx=(4, 0), fill="y")
        else:
            self._rf_cells(g, [("요청하기", lambda: ask_text(self, "추가 촬영 요청", put, hint="휴대폰 촬영 목록에 보일 글 (예: 균열 끝부분 근접, 반대면)"))])

    def _sv_notes(self, rec):
        return rec["notes"] if isinstance(rec.get("notes"), list) else ([{"t": "text", "text": rec["memo"]}] if rec.get("memo") else [])

    def _sv_note_put(self, i, note):
        """추가사항 i 번째를 note 로 (i = None 새로 · note = None 지우기) — 글은 memo 에도 모아 둠"""
        if not self._sv_begin_edit(fill=False):
            return
        e = self._sv_edit
        ns = list(self._sv_notes(e))
        if i is None:
            ns.append(note)
        elif note is None:
            ns.pop(i)
        else:
            ns[i] = note
        e["notes"] = ns
        e["memo"] = "\n".join(n["text"] for n in ns if n.get("t") == "text" and n.get("text"))
        self._sv_fill_form()

    def _rf_notes(self, rec):
        from cad_analysis.survey import sketch_pad as SP
        f, ns = self.sv_form, self._sv_notes(rec)
        today = SV.date.today().isoformat()
        hd = self._rf_wide(tk.Frame(f, bg=BG), (8, 2))
        own = [n for n in ns if not (n.get("t") == "photo" and CF.photo_of(rec, n, "sk"))]           # 촬영본 스케치는 위 사진에 보임
        tk.Label(hd, text=f"추가사항 {len(own) or ''}", bg=BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold")).pack(side="left")
        text = lambda i=None, v="": SP.type_note(self, lambda t: (t or i is not None) and self._sv_note_put(i, {"t": "text", "text": t, "d": today} if t else None), v)      # noqa: E731
        for t, c in (("＋촬영본 스케치", self._sv_photo_sketch), ("＋스케치", lambda: SP.paper(self, lambda n: self._sv_note_put(None, n))), ("＋타이핑", text)):
            tk.Button(hd, text=t, command=c, relief="flat", bg=TH.CHIP, font=TH.FONT, cursor="hand2", padx=6, pady=3).pack(side="right", padx=1)
        pics = tk.Frame(f, bg=BG)
        for i, n in enumerate(ns):
            if n.get("t") == "sketch":
                self._rf_note_pic(pics, n, i, lambda i=i, n=n: SP.paper(self, lambda x: self._sv_note_put(i, x), n))
            elif n.get("t") == "photo":
                self._rf_note_pic(pics, n, i, lambda i=i, n=n: self._sv_photo_sketch(i, n), rec)
            elif n.get("text"):
                r = self._rf_wide(tk.Frame(f, bg=TH.INPUT), 1)
                tk.Label(r, text="✕", bg=TH.INPUT, fg=TH.NG, font=(TH.FAM, 9, "bold"), padx=8, cursor="hand2").pack(side="right")
                r.winfo_children()[0].bind("<Button-1>", lambda e, i=i: self._sv_note_put(i, None))
                lb = tk.Label(r, text="✍ " + n["text"], bg=TH.INPUT, fg=TH.INK, font=(TH.FAM, 10), wraplength=300, justify="left", anchor="w", padx=6, pady=4, cursor="hand2")
                lb.pack(side="left", fill="x", expand=True)
                lb.bind("<Button-1>", lambda e, i=i, n=n: text(i, n["text"]))
        if pics.winfo_children():
            self._rf_wide(pics)

    def _rf_note_pic(self, box, n, i, edit, rec=None):
        """스케치 작게 — 누르면 크게, 아래 [수정] · [✕]"""
        import base64
        src = (CF.photo_of(rec, n, "sk") or CF.photo_of(rec, n, "ph")) if rec is not None else None
        if rec is None:
            try:
                src = base64.b64decode(n["img"].split(",", 1)[1])
            except Exception:       # noqa: BLE001
                src = None
        c = tk.Frame(box, bg=BG, highlightthickness=1, highlightbackground=TH.LINE)
        k = len(box.winfo_children()) - 1
        c.grid(row=k // 3, column=k % 3, padx=2, pady=2)
        try:
            im = CF._thumb(src, (104, 72))
            lb = tk.Label(c, image=im, bg="white", cursor="hand2")
            lb.image = im
        except Exception:       # noqa: BLE001
            lb = tk.Label(c, text="그림 없음", bg=TH.PRESS, fg=TH.FAINT, width=12, height=4)
        lb.pack()
        lb.bind("<Button-1>", lambda e: src and (CF.big_pair(self, CF.photo_of(rec, n, "sk"), CF.photo_of(rec, n, "ph")) if rec is not None else CF._big(self, src, "추가사항 스케치")))
        b = tk.Frame(c, bg=BG)
        b.pack(fill="x")
        tk.Button(b, text="✎ 수정", command=edit, relief="flat", font=(TH.FAM, 8), bg=TH.CHIP, cursor="hand2").pack(side="left", fill="x", expand=True)
        tk.Button(b, text="✕", command=lambda: self._sv_note_put(i, None), relief="flat", font=(TH.FAM, 8), fg=TH.NG, bg=TH.CHIP, cursor="hand2").pack(side="right")

    def _sv_photo_sketch(self, i=None, old=None, add=None, photos=None):
        """촬영본 스케치 — 사진을 고르고 그 위에 그림 → 원본 · 스케치 사진을 따로 (add = 사진 넣을 때 더 할 일: 장비조사 시험)"""
        from cad_analysis.survey import sketch_pad as SP
        from cad_analysis.survey.crack_add import pick_photos, thumbs
        rec = self._sv_rec()

        def done(n):
            if not self._sv_begin_edit(fill=False):
                return
            e = self._sv_edit
            ph, o = list(e.get("photos") or []), CF.photo_of(e, old, "sk") if old else None
            if o in ph:
                ph[ph.index(o)] = n["sk"]
            else:
                ph.insert(ph.index(n["ph"]) + 1 if n["ph"] in ph else len(ph), n["sk"])
            e["photos"] = ph
            for x in ((e.get("fields") or {}).get("eq") or {}).values():      # 장비조사 = 원본 사진의 시험에 같이
                lst = x.get("ph") if isinstance(x, dict) else None
                if lst and (o in lst or n["ph"] in lst):
                    x["ph"] = [n["sk"] if p == o else p for p in lst] if o in lst else [q for p in lst for q in ([p, n["sk"]] if p == n["ph"] else [p])]
            self._sv_note_put(i, n)
        if old:
            ph = CF.photo_of(rec, old, "ph")
            if ph:
                SP.on_photo(self, ph, done, old)
            else:
                messagebox.showinfo("촬영본 스케치", "원본 사진이 없어 고칠 수 없습니다.", parent=self.root)
            return
        sks = {CF.photo_of(rec, n, "sk") for n in self._sv_notes(rec) if n.get("t") == "photo"}
        have = [p for p in (rec.get("photos") or [] if photos is None else photos) if p not in sks and os.path.isfile(str(p))]

        def new():
            fs = pick_photos(self)[:1]
            if fs:
                s.close()
                got = (add or self._sv_drop_photos)(fs)
                if got:
                    SP.on_photo(self, got[0], done)

        def draw(s):
            s.head("촬영본 스케치")
            s.note("사진을 고르면 그 위에 그립니다. 원본 사진과 스케치 사진은 따로 저장됩니다.")
            pick(s.body, "🖼 사진 파일 고르기", new, main=True).pack(fill="x", pady=(0, 6))
            if have:
                s.note("또는 이 기록의 사진에 그리기")
                g = thumbs(self, s.body, have, None)
                g.pack(anchor="w")
                for c, p in zip(g.winfo_children(), have):
                    c.winfo_children()[0].bind("<Button-1>", lambda e, p=p: (s.close(), SP.on_photo(self, p, done)))
            s.right("취소", s.cancel)
        s = self._pt_sheet = Sheet(self, "촬영본 스케치", draw)

    # ------------------------------------------------------------------ 편집 시작 · 저장
    def _sv_begin_edit(self, fill=True):
        """fill=False = 입력 칸은 그대로 두고 편집만 시작 (글자를 치는 중에 칸이 사라지지 않게)"""
        rec = self._sv_current()
        if rec is None:
            return False
        if self._sv_edit is None or self._sv_edit.get("id") != rec["id"]:
            self._sv_edit = copy.deepcopy(rec)
            if not fill:
                self._sv_fill_act()
        if fill:
            self._sv_fill_form()
        return True

    def _sv_save_edit(self):
        """→ False = 묻는 창에서 취소 (편집 계속)"""
        no = getattr(self, "_rf_no", None)
        if no and no[0].winfo_exists() and self._sv_edit is not None:          # 번호를 치고 Enter 없이 바로 저장
            no[1]()
        e = self._sv_edit
        if e is None:
            return True
        old = self._sv_current() or {}
        split = e.pop("_split_ok", False)
        if not self._sv_ask_size(e) or not self._sv_ask_same(old, e, split):
            return False
        self._push_undo(light=True)
        e["updated"] = SV.now_iso()
        me = self.cfg.get("inspector", "")
        if not e.get("inspector"):
            e["inspector"] = me
        if me and e["inspector"] != me:
            e["editor"] = me
        n = 0
        for i, s in enumerate(self.res.surveys):
            if s["id"] == e["id"]:
                self.res.surveys[i] = e
            elif (self.P.get(e["purpose"]) or {}).get("crack") and PR.same_crack(e, s):
                PR.crack_sync(e, s)
                n += 1
        if e.get("label") and any(PR.same_crack(e, r) for r in self._sv_group_recs(False)):
            self._pt_sync.add(e.get("uid"))                          # 전개도 쪽은 도면을 저장할 때
        self._sv_edit = self._sv_type_open = None
        self._set_dirty(True)
        t = f"{self._pt_name(e)} 저장 — {SV.summary(e, self.P) or '-'}" + (f" (같은 번호 {n + 1}곳)" if n else "")
        self.log(t)
        self.status.config(text=t)
        if getattr(self.res, "schedule", None) is None:
            self.res.schedule = []
        ne = SC.ensure_from_record(self.res.schedule, e)
        if ne:
            self.log(f"부재리스트에 {SC.full_name(ne)} 추가 (검측 부재명)")
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        self._works_fill()
        self.redraw()
        self._sv_fill_form()
        self._show_info(self.sel)
        return True

    def _sv_ask_same(self, old, e, split):
        """같은 번호가 여러 곳인 균열의 내용을 바꿈 → 모두 · 이 위치만 새 번호"""
        if not (self.P.get(e["purpose"]) or {}).get("crack") or not e.get("label") or split or not PR.crack_changed(old, e):
            return True
        n = sum(1 for r in self._sv_group_recs() if r.get("uid") != e.get("uid") and PR.same_crack(r, e)) + 1
        if n < 2:
            return True
        nw = str(self._sv_crack_next())
        v = choose(self, f"{e['label']}번 내용이 바뀌었습니다", f"{e['label']}번은 {n}곳에 같은 번호로 표시되어 있습니다. 같은 번호는 같은 내용이어야 합니다.",
                   [(f"같은 번호 전체 내용 변경 ({n}곳)", "", "all"), (f"이 위치만 — 번호를 {nw}번으로", "", "one")])
        if v == "one":
            e["label"], e["no"] = nw, int(nw)
        return v is not None

    def _sv_ask_size(self, e):
        """검측 크기 ≠ 이어진 스케치 부재 크기 → 스케치에 반영"""
        mm = PR.sketch_mismatch(e, getattr(self.res, "sketches", None), self.P)
        if not mm:
            return True
        sk, info = mm
        txt = lambda b, h: f"{b or '?'}×{h or '?'}" if info["kind"] == "column" else f"{b or '?'}"      # noqa: E731
        same = [s for s in self.res.sketches if not s.get("deleted") and s.get("kind") == sk["kind"] and s.get("name") == sk.get("name")] if sk.get("name") else [sk]
        v = "all" if len(same) < 2 else choose(
            self, "스케치 부재와 크기가 다릅니다", f"{info['label']}: 스케치 {txt(info['b'], info['h'])} → 입력 {txt(e.get('size_b'), e.get('size_h'))} mm",
            [(f"같은 이름 {info['label']} 전체 반영 ({len(same)}개)", "", "all"), ("이 부재만 바꾸기", "이름도 바꿔야 함", "one")], cancel="취소 (되돌리기)")
        if v is None:
            e["size_b"] = info["b"]
            if info["kind"] == "column":
                e["size_h"] = info["h"]
            self._sv_fill_form()
            return False
        name = sk.get("name")
        if v == "one":
            name = simpledialog.askstring("이 부재만 바꾸기", f"새 이름 (지금 {name})", initialvalue=f"{name}A", parent=self.root)
            if not name:
                return False
            same = [sk]
        now = SV.now_iso()
        for s in same:
            PR.set_sketch_size(s, e.get("size_b"), e.get("size_h"))
            s["name"], s["updated"] = name, now
        if v == "one":
            e["name"] = PR.sketch_info(sk)["label"]
            PR.clear_name(e)
        return True

    def _sv_sync_sheets(self):
        """저장한 도면의 같은 균열번호를 딸린 전개도(또는 평면도)에도 똑같이"""
        want = {r.get("uid"): r for r in self.res.surveys if r.get("uid") in self._pt_sync}
        self._pt_sync.clear()
        todo = {}
        for aid, r in self._pt_groups.get(self.db_id) or []:
            e = next((w for w in want.values() if PR.same_crack(w, r)), None)
            if e is not None:
                todo.setdefault(aid, []).append((r.get("uid"), e))
        for aid, lst in todo.items():
            try:
                name, res, cs = db.load(aid)[:3]
                for u, e in lst:
                    for r in res.surveys:
                        if r.get("uid") == u:
                            PR.crack_sync(e, r)
                db.save(res, cs, name, aid, project=self.project)
                self.log(f"'{name}' 의 같은 번호 균열 {len(lst)}곳도 같은 내용으로 바꿈")
            except Exception as x:      # noqa: BLE001
                self.log(f"전개도 균열 반영 실패: {x}")

    def _sv_cancel_edit(self):
        self._sv_edit = self._sv_type_open = None
        self._sv_fill_form()

    def _sv_guard(self):
        """편집 중인데 다른 일을 하려 할 때 → 저장할지 물음 (False = 취소)"""
        if self._sv_edit is None:
            return True
        cur = self._sv_current()
        if cur is not None and cur == {k: v for k, v in self._sv_edit.items() if k != "_split_ok"}:
            self._sv_edit = None
            self._sv_fill_form()
            return True
        r = messagebox.askyesnocancel("현장조사", f"{self._pt_name(self._sv_edit)} 편집 내용을 저장할까요?", parent=self.root)
        if r is None:
            return False
        if r:
            return self._sv_save_edit()
        self._sv_edit = None
        return True

    def _sv_ea_step(self, rid, d):
        """같은 번호 표의 개소 －/＋"""
        if self.sel_sv == rid:
            if self._sv_begin_edit(fill=False):
                PR.set_ea(self._sv_edit, max(1, PR.ea_of(self._sv_edit) + d))
                self._sv_fill_form()
            return
        if not self._sv_guard():
            return
        r = self._pt_rec(rid)
        if r is None:
            return
        self._push_undo(light=True)
        PR.set_ea(r, max(1, PR.ea_of(r) + d))
        r["updated"] = SV.now_iso()
        self._set_dirty(True)
        self._sv_fill_form()

    def _sv_side(self, side):
        """전경사진 구분 — 외부 · 내부에 적은 위치는 따로 기억"""
        self._sv_set_field("side", side)
        self._sv_fill_form()

    # ------------------------------------------------------------------ 고르기 창
    def _sv_pick(self, key, field=False, choices=None, title=None, unit=None):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))
        P = self.P.get(e["purpose"], {})
        title0, unit0 = TITLES.get(key) or SV.FIELD_LABEL.get(key, key), SV.FIELD_UNIT.get(key, "")
        for k, lab, u, ch in P.get("fields") or [] if field else ():
            if k == key:
                title0, unit0, choices = lab, u, choices or ch
        title, unit = title or title0, unit0 if unit is None else unit
        part = {"mkind": 0, "mcode": 1, "mnum": 2}.get(key)
        cur = PR.name_parts3(e)[part] if part is not None else str(((e.get("fields") or {}) if field else e).get(key) or "")
        pkey = f"{e['purpose']}.{key}" if field else key
        if part is not None:
            groups = self._sv_name_groups(key, e, m, choices)
        else:
            others = [s for s in (self._sv_group_recs() if key == "no" else self.res.surveys) if s.get("uid") != e.get("uid")]
            if key == "no":
                g = SV.no_group(e["purpose"], self.P)
                others = [s for s in others if SV.no_group(s.get("purpose"), self.P) == g]
            elif field:
                others = [s for s in others if s["purpose"] == e["purpose"]]
            groups = SV.pick_groups(pkey if field else key, m, others, self.cfg, choices, field)
            if field:                                      # 최근 값은 칸 이름 그대로 저장되어 있음
                groups = [g for g in groups if g[0] != "최근 입력"]
                rv = SV.recent_values(others, key, True)
                if rv:
                    groups.insert(0, ("최근 입력", rv, False))

        def done(v):
            v = str(v).strip()
            if key == "no":
                if not v.isdigit():
                    return
                e["no"] = int(v)
            elif part is not None:
                PR.set_name_part(e, key, v)
            elif field:
                e.setdefault("fields", {})[key] = v
            else:
                e[key] = v
            if key == "name":
                PR.clear_name(e)
            if key == "mw" and v in PR.MW_BRICK and (not e.get("size_b") or str(e["size_b"]) in PR.MW_BRICK.values()):
                e["size_b"] = PR.MW_BRICK[v]
            if key == "purpose" and (self.P.get(v) or {}).get("crack") and not e.get("label"):
                self._sv_new_label(e)
            self._sv_fill_form()
            if key == "size_b" and P.get("size") and not e.get("size_h") and not PR.size_kind(e):
                self.root.after(50, lambda: self._sv_edit is e and self._sv_pick("size_h"))

        def keep(fn):
            return None if key in ("purpose", "no") else lambda v: (fn(self.cfg, pkey, v), S.save(self.cfg))
        SU.PickDialog(self.root, title, groups, cur, done, keep(SV.add_pick), keep(SV.remove_pick), unit=unit)

    def _sv_name_groups(self, key, e, m, choices):
        """부재 종류 · 기호 · 번호 고르기 목록 — 도면값(스케치 부재), 다음 번호, 일람표 번호, 검측 완료 번호"""
        info = PR.sketch_info(next((s for s in getattr(self.res, "sketches", None) or [] if s.get("uid") == e.get("skm")), None)) if e.get("skm") else None
        src = {"name": info["label"]} if info else {"name": SV.member_name(m)} if m is not None else {}
        i = {"mkind": 0, "mcode": 1, "mnum": 2}[key]
        dv = PR.name_parts3(src)[i]
        out = [("스케치 부재" if info else "도면값", [dv], False)] if dv else []
        if key == "mnum":
            code = PR.name_parts3(e)[1]
            has = lambda r: (self.P.get(r.get("purpose")) or {}).get("size") or (self.P.get(r.get("purpose")) or {}).get("equip")      # noqa: E731
            done = sorted({n for r in self.res.surveys if r["id"] != e["id"] and has(r) for _k, c, n in [PR.name_parts3(r)] if c == code and n}, key=FD.natural)
            lead = lambda v: int("".join(x for x in v[:len(v) - len(v.lstrip("0123456789"))]) or 0)      # noqa: E731
            used, sch = {lead(v) for v in done} - {0}, FD.numbers(self, code) if code else []
            if sch:                                       # 일람표에 없는 새 부재 = 일람표 끝 번호 다음 백 단위부터 (1~38 → 101)
                n = max(lead(v) for v in sch) // 100 * 100 + 101
                while n in used or str(n) in sch:
                    n += 1
                out.append(("일람표에 없는 번호", [str(n)], False))
            out.append((f"{code} 다음 번호".strip(), [str(max([0, *(v for v in used if not sch or v < 100)]) + 1)], False))
            out.append(("기본 목록 (일람표)" if sch else "기본 목록", sch or choices, False))
            if done:
                out.append(("검측 완료 번호", done, False))
        else:
            out.append(("기본 목록", [c for c in choices if c != "직접입력"], False))
        out.append(("내 목록", list((self.cfg.get("picklists") or {}).get(key, [])), True))
        return out

    def _sv_find(self):
        """[찾기] — 일람표 부재를 이 기록에"""
        if not self._sv_begin_edit():
            return
        e = self._sv_edit

        def put(x):
            if self._sv_edit is not e:
                return
            sk = next((s for s in getattr(self.res, "sketches", None) or [] if e.get("skm") and s.get("uid") == e["skm"]), None)
            k = PR.KIND_TO_MEM.get(x.get("kind"))
            n = PR.apply_sched(e, x, PR.member_kind({"mkind": k, "mname": ""}, None if k else self.res.by_id().get(e.get("member")), sk))
            self._sv_fill_form()
            self.status.config(text=f"{e['name']} {SV.mem_size_txt(e)}" + (f" · 철근 {n}칸" if n else "") + " — 저장을 누르세요")
        self._pt_sheet = FD.open_find(self, put)

    def _sv_rebar(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        sk = next((s for s in getattr(self.res, "sketches", None) or [] if e.get("skm") and s.get("uid") == e["skm"]), None)
        rows, cols = SV.rebar_layout(PR.member_kind(e, self.res.by_id().get(e.get("member")), sk))

        def save(d):
            e["rebar"] = d
            self._sv_fill_form()
        SU.RebarDialog(self.root, f"{self._pt_name(e)} {e.get('name', '')}", rows, cols, e.get("rebar", {}), save)

    # ------------------------------------------------------------------ 사진 넣기
    def _sv_photo_add(self, files, rec=None):
        """사진을 프로젝트 사진 폴더로 복사 → 새 자리들 (이름은 어플과 같은 규칙)"""
        e = rec or self._sv_rec()
        folder = SV.photo_folder(self.cfg, self.project, self.db_name or "미저장")
        if not e:
            return SU.copy_photos(files, folder)
        folder = SV.purpose_folder(folder, e.get("purpose"))          # 검측 용도별 폴더
        code = SV.purpose_code(e.get("purpose"), self.P)
        if e.get("label") and (self.P.get(e.get("purpose")) or {}).get("crack"):       # crack_CR1_01
            return SU.copy_photos(files, folder, namer=lambda f: "crack_" + SV.safe_part(e["label"]))
        return SU.copy_photos(files, folder, namer=lambda f: SV.photo_base(
            self.project or "프로젝트", self.db_name or "도면", SV.photo_date(f), e.get("no"), code))

    def _sv_drop_photos(self, files):
        if not self._sv_begin_edit(fill=False):
            return []
        e = self._sv_edit
        new = [p for p in self._sv_photo_add(files) if p not in (e.get("photos") or [])]
        e["photos"] = list(e.get("photos") or []) + new
        self.status.config(text=f"사진 {len(new)}장 추가 — 저장을 누르세요" if new else "추가할 사진(이미지 파일)이 없습니다")
        self._sv_fill_form()
        return new
