"""균열 · 손상 추가 창 — 어플과 같은 순서: 종류 → 번호(새로 · 빠진 번호 · 기존 번호 하나 더) → 크기 · 사진 (어플 app.js crackAdd)"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog

from cad_analysis import theme as TH
from cad_analysis.common import settings as S
from cad_analysis.survey import crack_form as CF
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey import survey as SV
from cad_analysis.survey.sheet_dlg import BG, Sheet, ask_text, cells, pick

IMG_TYPES = [("이미지", "*.jpg *.jpeg *.png *.bmp *.heic *.webp"), ("모든 파일", "*.*")]


def pick_photos(app, parent=None):
    """사진 파일 고르기 (여러 장)"""
    return list(filedialog.askopenfilenames(parent=parent or app.root, title="사진 고르기", filetypes=IMG_TYPES) or ())


def thumbs(app, parent, paths, on_del, cols=4, size=(92, 70)):
    """사진 작게 + ✕ (누르면 크게)"""
    g = tk.Frame(parent, bg=parent["bg"])
    for i, p in enumerate(paths):
        c = tk.Frame(g, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE)
        c.grid(row=i // cols, column=i % cols, padx=2, pady=2, sticky="nsew")
        try:
            im = CF._thumb(p, size)
            lb = tk.Label(c, image=im, bg=TH.PANEL, cursor="hand2")
            lb.image = im
            lb.bind("<Button-1>", lambda e, p=p: CF._big(app, p, os.path.basename(p)))
        except Exception:       # noqa: BLE001 — 지워졌거나 못 여는 사진
            lb = tk.Label(c, text="사진 파일 없음\n" + os.path.basename(str(p)), bg=TH.PRESS, fg=TH.MUTED, font=(TH.FAM, 8), wraplength=size[0] - 8,
                          width=12, height=4)
        lb.pack()
        if on_del:
            x = tk.Label(c, text="✕", bg=TH.NG, fg="white", font=(TH.FAM, 8, "bold"), padx=4, cursor="hand2")
            x.place(relx=1.0, y=0, anchor="ne")
            x.bind("<Button-1>", lambda e, p=p: on_del(p))
    return g


def pick_custom(app, on_type, on_back=None):
    """'다음 ›' 장 — 직접 추가한 종류 (8개까지)"""
    st = {"del": False}

    def draw(s):
        custom_page(s, app, st, lambda t: (s.close(), on_type(t)), on_back)
        s.right("취소", s.cancel)
    return Sheet(app, "손상종류", draw)


def custom_page(s, app, st, on_type, on_back=None):
    lst = PR.custom_types(app.cfg)
    s.head(f"균열·손상 종류 — 직접 추가 ({len(lst)}/{PR.CUSTOM_MAX})")
    if st["del"]:
        s.note("지울 종류를 누르세요. 그 종류로 적은 기록은 남습니다.", warn=True)

    def press(k):
        if not st["del"]:
            on_type(k)
            return
        app.cfg["crack_types"] = [t for t in PR.custom_types(app.cfg) if t["k"] != k]
        S.save(app.cfg)
        st["del"] = bool(app.cfg["crack_types"])
        s.render()
    if lst:
        cells(s.body, [(("✕ " if st["del"] else "") + t["k"], "", lambda k=t["k"]: press(k), {"warn": st["del"]}) for t in lst]).pack(fill="x")
    else:
        s.note("[＋ 추가] 로 종류를 만드세요 (예: 고정불량). 입력 칸은 B · D(m), 개소, 종류입니다.")

    def add():
        ask_text(app, "종류 추가", lambda v: (S.save(app.cfg), s.winfo_exists() and s.render()), hint="종류 이름 (예: 고정불량)",
                 check=lambda v: PR.add_custom(app.cfg, v))
    if on_back:
        s.left("‹ 이전", on_back)
    s.left("＋ 추가", add)
    if lst:
        s.left("삭제 끝" if st["del"] else "－ 삭제", lambda: (st.update({"del": not st["del"]}), s.render()))


def dup_page(s, app, no, rec, on_pick, on_open=None):
    """번호가 다른 손상과 겹칠 때 고르기 (어플 crackDupPage)"""
    dups, pk = app._sv_dups(no, rec), PR.prev_key(rec)
    same = [r for r in dups if pk and PR.prev_key(r) == pk]
    s.head(f"⚠ {no}번이 이미 있습니다", warn=True)
    s.note("이 전차 손상은 이 도면에서 이미 조사했습니다. 어떻게 할까요?" if same else "이 도면에 번호가 같은 다른 손상이 있습니다. 어떤 번호로 조사할까요?")
    for r in dups[:5]:
        fl = r.get("fields") or {}
        what = " · ".join(x for x in (("전차", fl.get("cmem"), fl.get("prev_txt")) if PR.prev_key(r) else ("새로 조사한 손상", fl.get("ctype"), fl.get("cmem"))) if x)
        s.note(f"{r.get('label')}번   {what}")
    here = [r for r in same if any(x is r for x in app.res.surveys)]
    if here and on_open:
        pick(s.body, "조사한 기록 열기", lambda: on_open(here[0]), main=True).pack(fill="x", pady=3)
    nw = str(app._sv_crack_next())
    pick(s.body, f"{no}번 그대로 쓰기", lambda: on_pick(str(no)), sub="같은 손상의 다른 위치" if same else "번호만 같고 기록은 따로",
         main=not (here and on_open)).pack(fill="x", pady=3)
    pick(s.body, f"새 번호 {nw}번으로", lambda: on_pick(nw), sub="겹치지 않는 다음 번호").pack(fill="x", pady=3)


class CrackAdd:
    """lead = {"loc": (부재, t, dxy, 점), "bub": 번호 자리, "mark", "sk"} — 도면에 놓은 자리"""

    def __init__(self, app, lead):
        self.app, self.lead = app, lead
        self.type = self.typed = self.prev = None        # typed = 고른 종류(번호 고르는 중) · type = 입력 중
        self.page, self.cst, self.q = "", {"del": False}, ""
        self.files = []                                  # 고른 사진 (저장할 때 사진 폴더로 복사)
        self.rec = SV.new_record(app.res.surveys, app._sv_crack_purpose(), None, None, None, 0, 0)
        self.rec["inspector"] = app.cfg.get("inspector", "")
        self.sheet = Sheet(app, "균열 · 손상 추가", self.draw, on_cancel=app._pt_cancel_pick, width=500)

    def render(self):
        self.sheet.render()

    # ---- 장
    def draw(self, s):
        if self.page == "dup":
            dup_page(s, self.app, self.rec["label"], self.rec, self._dup_ok, lambda r: (s.cancel(), self.app._sv_select(r["id"], center=True)))
            s.right("취소", s.cancel)
            return
        if self.page == "prev" and not self.prev:
            self._prev_page(s)
            return
        if not self.prev:
            self._steps(s)
        if self.type or self.prev:
            self._values(s)
        elif self.typed:
            self._numbers(s)
        elif self.page == "custom":
            custom_page(s, self.app, self.cst, self._pick_type, lambda: self._go(""))
            s.right("취소", s.cancel)
        else:
            self._types(s)

    def _go(self, page):
        self.page = page
        self.render()

    def _steps(self, s):
        at = 3 if self.type else 2 if self.typed else 1
        bar = tk.Frame(s.body, bg=BG)
        bar.pack(fill="x", pady=(0, 8))
        for i, t in enumerate(("종류", "번호", "크기 · 사진"), 1):
            on = i == at
            tk.Label(bar, text=("✓" if i < at else str(i)), bg=TH.ACCENT if i <= at else TH.PRESS, fg="white" if i <= at else TH.MUTED,
                     font=(TH.FAM, 9, "bold"), width=3, pady=1).pack(side="left")
            tk.Label(bar, text=t, bg=BG, fg=TH.SEL_INK if on else TH.MUTED, font=(TH.FAM, 10, "bold" if on else "normal")).pack(side="left", padx=(4, 14))

    def _old(self, k):
        """이 도면에 있는 그 종류의 번호들 {번호: 기록}"""
        out = {}
        for r in self.app.res.surveys:
            fl = r.get("fields") or {}
            if r.get("label") and (self.app.P.get(r.get("purpose")) or {}).get("crack") and fl.get("ctype") == k and not fl.get("prev_key"):
                out[str(r["label"])] = r
        return out

    def _types(self, s):
        s.head("균열·손상 종류")
        its = []
        for k, _c, _f in CF.CRACK_TYPES:
            n = len(self._old(k))
            its.append((k, f"기존 {n}개" if n else "", lambda k=k: self._pick_type(k), {"size": 12}))
        nc = len(PR.custom_types(self.app.cfg))
        its.append(("다음 ›", f"직접 추가 {nc}개" if nc else "직접 추가", lambda: self._go("custom"), {"size": 12}))
        cells(s.body, its, cols=4).pack(fill="x")
        np = len(self.app._sv_prev_items())
        if np:
            pick(s.body, "전차보고서 내용 ›", lambda: self._go("prev"), sub=f"{np}개").pack(fill="x", padx=3, pady=(6, 0))
        s.right("취소", s.cancel)

    def _pick_type(self, k):
        self.typed, self.page = k, "custom" if any(t["k"] == k for t in PR.custom_types(self.app.cfg)) else ""
        self.render()

    def _numbers(self, s):
        k, app = self.typed, self.app
        s.head(k)
        nx = app._sv_crack_next()
        pick(s.body, f"＋ 새로 만들기   {nx}번", lambda: self._number(nx), main=True, size=12).pack(fill="x", pady=3, ipady=4)
        miss = app._sv_crack_missing()
        if miss:
            s.note(f"빠진 번호로 만들기 ({len(miss)})")
            cells(s.body, [(f"{n}번", "", lambda n=n: self._number(n), {"warn": True}) for n in miss[:30]], cols=6).pack(fill="x")
        old = self._old(k)
        if old:
            s.note(f"기존 {k} — 여기에 같은 번호 하나 더")
            for lab in sorted(old, key=lambda t: (not t.isdigit(), int(t) if t.isdigit() else 0, t)):
                r = old[lab]
                fl = r.get("fields") or {}
                n = sum(1 for x in app._sv_group_recs() if PR.same_crack(x, r) and SV.is_placed(x))
                b = pick(s.body, f"{lab}번    {' '.join(x for x in (fl.get('cmem'), SV.crack_size(fl)) if x)}    {n}곳", lambda r=r: self._again(r), anchor="w")
                b.pack(fill="x", pady=1)
        else:
            s.note(f"아직 {k} 기록이 없습니다.")
        s.left("‹ 종류", lambda: (setattr(self, "typed", None), self.render()))
        s.right("취소", s.cancel)

    def _number(self, n):
        self.type = self.typed
        self.rec["label"], self.rec["no"] = str(n), int(n)
        self.rec["fields"] = {"ctype": self.type}
        self.render()

    def _again(self, r):
        """같은 번호 하나 더 → 이 자리에 위치 추가"""
        self.sheet.close()
        self.app._pt_add_same(r, self.lead)

    def _set(self, k, v, refill=True):
        if v in (None, "") and k in ("crack_w2", "ea"):
            self.rec["fields"].pop(k, None)
        else:
            self.rec["fields"][k] = v
        if refill:
            self.render()

    def _values(self, s):
        rec, app = self.rec, self.app
        fl = rec["fields"]
        s.head(f"{rec['label']}번 · (OLD){self.prev.get('content') or ''}" if self.prev else f"{rec['label']}번 · {self.type}")
        f = tk.Frame(s.body, bg=BG)
        f.pack(fill="x")
        for c in range(4):
            f.columnconfigure(c, weight=1)
        if self.prev:
            it = self.prev
            s.note(f"전차 {it.get('story')} {it.get('no')}번 · {it.get('member') or ''} · {it.get('size') or '규모 없음'}" + (f" · {it['ea']}개소" if it.get("ea") else ""))
        r = CF.mem_grid(app, f, 0, fl.get("cmem"), self._set, True)
        r = CF.size_rows(app, f, r, fl, self._set, True, rec["uid"])
        r = CF.ea_row(f, r, fl.get("ea"), lambda v, rf: self._set("ea", v, rf))
        if self.prev:
            r = CF._grid(f, CF._sec(f, r, "전차비교"), CF.CMP0, fl.get("prev_cmp"), lambda t: self._set("prev_cmp", "" if fl.get("prev_cmp") == t else t), True, cols=3)
        else:
            if CF.size_keys(fl)[:1] == ["crack_w"]:
                r = CF.shape_row(f, r, fl.get("shape"), self._set, True)
            if self.type in CF.TRACE_TYPES:
                r = CF.trace_row(f, r, fl.get("trace"), self._set, True)
            r = CF.kind_row(app, f, r, fl.get("ckind"), self._set, True)
        b = pick(s.body, f"🖼 사진 넣기   ({len(self.files)}장)   ⇩ 끌어다 놓아도 됩니다", lambda: self._photos(pick_photos(app, s)))
        b.pack(fill="x", pady=(10, 2))
        from cad_analysis.survey import survey_ui as SU
        SU.add_drop(b, self._photos)
        if self.files:
            thumbs(app, s.body, self.files, lambda p: (self.files.remove(p), self.render()), cols=5, size=(84, 64)).pack(anchor="w")
        memo = tk.Frame(s.body, bg=BG)
        memo.pack(fill="x", pady=(6, 0))
        tk.Label(memo, text="추가사항", bg=BG, fg=TH.MUTED, font=(TH.FAM, 10, "bold")).pack(side="left")
        from cad_analysis.survey.sheet_dlg import entry
        entry(memo, rec.get("memo"), lambda t: rec.update(memo=t), width=40, justify="left").pack(side="left", fill="x", expand=True, padx=6, ipady=3)
        s.left("‹ 종류", self._back)
        s.right("저장", self.save, main=True)
        s.right("취소", s.cancel)

    def _back(self):
        self.page = "prev" if self.prev else self.page
        self.type = self.typed = self.prev = None
        self.rec.pop("label", None)
        self.rec["fields"] = {}
        self.render()

    def _photos(self, files):
        from cad_analysis.survey import survey_ui as SU
        self.files += [p for p in files if p not in self.files and p.lower().endswith(SU.IMG_EXT) and os.path.isfile(p)]
        self.render()

    # ---- 전차보고서 손상 다시 조사
    def _prev_page(self, s):
        from cad_analysis.survey.sheet_dlg import entry
        app = self.app
        its = app._sv_prev_items()
        s.head(f"전차보고서 내용 ({len(its)})")
        e = entry(s.body, self.q, lambda t: (setattr(self, "q", t), fill()), width=30, justify="left")
        e.pack(fill="x", ipady=4)
        s.note("번호 · 부재 · 내용으로 찾기. 이 도면에 그려진 손상이 먼저 나옵니다. 두 번 누르면 고릅니다.")
        from tkinter import ttk
        tv = ttk.Treeview(s.body, columns=("st", "no", "mem", "txt", "sz"), show="headings", height=14, selectmode="browse")
        for c, t, w in (("st", "층", 60), ("no", "번호", 50), ("mem", "부재", 80), ("txt", "손상 내용", 170), ("sz", "규모", 100)):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="w")
        tv.pack(fill="x")

        def fill():
            tv.delete(*tv.get_children())
            for i, it in enumerate(its):
                row = [str(it.get(k) or "") for k in ("story", "no", "member", "content", "size")]
                if all(w in " ".join(row) for w in self.q.split()):
                    tv.insert("", "end", iid=str(i), values=row)
        fill()

        def ok(_e=None):
            if tv.selection():
                self._pick_prev(its[int(tv.selection()[0])])
        tv.bind("<Double-Button-1>", ok)
        s.left("‹ 이전", lambda: self._go(""))
        s.right("고르기", ok, main=True)
        s.right("취소", s.cancel)

    def _pick_prev(self, it):
        self.prev = it
        PR.prev_init(self.rec, it, self.app._sv_group_recs(), CF.type_names(self.app.cfg))
        self.page = "dup" if self.app._sv_dups(self.rec["label"], self.rec) else "prev"
        self.render()

    def _dup_ok(self, n):
        self.rec["label"] = n
        d = "".join(c for c in n.split(".")[0] if c.isdigit())
        self.rec["no"] = int(d) if d else self.rec["no"]
        self._go("prev")

    def save(self):
        self.sheet.close()
        rec, app = self.rec, self.app
        rec["fields"] = {k: v for k, v in rec["fields"].items() if v not in (None, "")}
        if rec.get("memo"):
            rec["notes"] = [{"t": "text", "text": rec["memo"], "d": rec["date"]}]
        app._pt_put_new(rec, self.lead)
        if self.files:
            rec["photos"] = app._sv_photo_add(self.files, rec)
        app._pt_added(rec, f"{rec['label']}번 {self.type or '전차 손상'} {SV.crack_size(rec['fields'])} 저장" + (f" · 사진 {len(rec['photos'])}장" if rec["photos"] else ""))
