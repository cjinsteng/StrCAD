"""일람표 '관련 목록' 창 — PC 일람표 목록에서 더블클릭하면 그 부재와 관련된 목록을 한 번에.

- 부재 하나 (예: G1): ① 일람표 (모든 층의 같은 부호 · 단면 · 배근)  ② 도면 부재 (이 프로젝트 도면마다 같은 이름 부재 수)
                     ③ 현장 검측 (같은 부재명의 검측 기록)
- 일람표 도면 하나 (Story › 일람표 › 층): 그 도면에서 인식한 부재 목록 → 줄 더블클릭 = 그 부재의 관련 목록
줄 더블클릭: 일람표 = 그 칸 확대 · 도면 부재 = 그 도면 열고 같은 이름 부재 선택 · 검측 = 그 도면 열고 그 기록 선택
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH
from cad_analysis.common import db

KIND_KO = {"girder": "거더", "beam": "보", "column": "기둥", "wall": "벽체", "slab": "슬래브", "masonry": "조적벽"}


def _code(e):
    return str(e.get("code") or e.get("name") or "").strip()


def _name(e):
    return str(e.get("name") or e.get("code") or "").strip()


def _rebar(e):
    ps = e.get("pos") or []
    if not ps:
        return ""
    if e.get("kind") == "column":
        return " · ".join(f"{p.get('main', '')} / {p.get('hoop', '')}".strip(" /") for p in ps[:1])
    return " | ".join(f"{p.get('pos', '')} 상{p.get('top', '-')} 하{p.get('bot', '-')} {p.get('stir', '')}".strip() for p in ps)


def _size(e):
    b, h = e.get("b") or 0, e.get("h") or 0
    if e.get("kind") in ("wall", "slab"):
        return f"THK {b:.0f}" if b else ""
    return f"{b:.0f}×{h:.0f}" if b or h else ""


def _rec_code(r):
    t = str(r.get("name") or "").split()
    return t[-1].upper() if t else ""


class RelatedWindow(tk.Toplevel):
    """app: CadAnalysisApp / BdoiApp (project · sched_entries · _open_db_id · select_by_names · _sv_select)"""

    def __init__(self, app, name=None, sheet_aid=None, title=None):
        super().__init__(app.root)
        TH.ensure(self)
        self.app = app
        self.transient(app.root)
        self.geometry("980x620")
        self.configure(bg=TH.SURFACE)
        self._map = {}
        hd = tk.Frame(self, bg=TH.NAVY, height=44)
        hd.pack(fill="x")
        hd.pack_propagate(False)
        self.ttl = tk.Label(hd, text="", bg=TH.NAVY, fg="white", font=TH.FONT_L)
        self.ttl.pack(side="left", padx=14)
        tk.Label(hd, text="줄을 더블클릭하면 그 도면 · 칸으로 갑니다", bg=TH.NAVY, fg=TH.TOP_SUB, font=TH.FONT).pack(side="right", padx=14)
        self.body = ttk.Frame(self, padding=10)
        self.body.pack(fill="both", expand=True)
        bot = ttk.Frame(self, padding=(10, 0, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        if sheet_aid is not None:
            self._sheet_view(sheet_aid, title)
        else:
            self._member_view(name)

    # ------------------------------------------------------------------ 목록 하나 (제목 + 표)
    def _table(self, title, cols, rows, on_dbl, height=6):
        lf = ttk.LabelFrame(self.body, text=f"{title}  ({len(rows)})", padding=(8, 4, 8, 8), style="Panel.TLabelframe")
        lf.pack(fill="both", expand=True, pady=(0, 8))
        tv = ttk.Treeview(lf, columns=[c[0] for c in cols], show="headings", height=height, selectmode="browse")
        for k, t, w in cols:
            tv.heading(k, text=t)
            tv.column(k, width=w, anchor="w")
        sb = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        if not rows:
            tv.insert("", "end", values=("없음",) + ("",) * (len(cols) - 1))
        for vals, data in rows:
            iid = tv.insert("", "end", values=vals)
            self._map[(str(tv), iid)] = data
        tv.bind("<Double-Button-1>", lambda e, tv=tv: self._dbl(tv, on_dbl))
        return tv

    def _dbl(self, tv, fn):
        sel = tv.selection()
        if sel and (str(tv), sel[0]) in self._map:
            fn(self._map[(str(tv), sel[0])])

    # ------------------------------------------------------------------ 부재 하나
    def _member_view(self, name):
        name = (name or "").strip()
        key = name.upper()
        self.title(f"관련 목록 — {name}")
        es = [e for e in self.app.sched_entries() if _name(e).upper() == key or _code(e).upper() == key]
        kind = KIND_KO.get((es[0].get("kind") if es else ""), "")
        self.ttl.config(text=f"{name}  {kind}  관련 목록")
        self._table("일람표 (모든 층)", (("code", "부호", 90), ("story", "층", 70), ("kind", "종류", 60), ("size", "단면", 100),
                                       ("rebar", "배근", 520)),
                    [((_code(e), e.get("story", ""), KIND_KO.get(e.get("kind"), e.get("kind", "")), _size(e), _rebar(e)), e) for e in es],
                    self._open_entry, height=4)
        mem_rows, rec_rows = [], []
        tags = self.app._bd_tags() if hasattr(self.app, "_bd_tags") else {}
        for aid, nm in db.project_sheets(self.app.project):
            try:
                _n, res, _cs = db.load(aid)
            except Exception:       # noqa: BLE001
                continue
            tg = tags.get(str(aid)) or {}
            where = " · ".join(x for x in (tg.get("type"), tg.get("story")) if x) or nm
            ms = [m for m in res.members if (m.name or "").upper() == key]
            if ms:
                mem_rows.append(((nm, where, str(len(ms)), ms[0].size_text()), (aid, name)))
            byid = res.by_id()
            for r in res.surveys:
                m = byid.get(r.get("member"))
                if _rec_code(r) == key or (m is not None and (m.name or "").upper() == key):
                    size = "×".join(str(r.get(k)) for k in ("b", "h") if r.get(k)) or ""
                    reb = " · ".join(v for v in (r.get("rebar") or {}).values() if v)[:60]
                    rec_rows.append(((str(r.get("label") or r.get("no") or ""), nm, r.get("purpose", ""), size, reb,
                                      r.get("inspector", "")), (aid, r.get("id"))))
        self._table("도면 부재 (이 프로젝트 도면)", (("sheet", "도면", 220), ("where", "분류 · 층", 220), ("n", "개수", 60),
                                                ("size", "도면 단면", 120)), mem_rows, self._open_members, height=5)
        if hasattr(self.app, "_sv_select"):         # 현장 검측은 BDOI 에서만
            self._table("현장 검측 기록", (("no", "번호", 70), ("sheet", "도면", 200), ("pur", "용도", 80), ("size", "치수", 100),
                                         ("rebar", "철근", 260), ("who", "검토자", 80)), rec_rows, self._open_rec, height=5)

    # ------------------------------------------------------------------ 일람표 도면 하나
    def _sheet_view(self, aid, title):
        self.title(f"관련 목록 — {title or ''}")
        es = [e for e in self.app.sched_entries() if e.get("aid") == aid]
        self.ttl.config(text=f"{title or '일람표 도면'}  — 인식한 부재 {len(es)}개")
        es.sort(key=lambda e: (str(e.get("kind")), _code(e)))
        self._table("이 일람표 도면의 부재 (더블클릭 = 그 부재 관련 목록)",
                    (("code", "부호", 90), ("story", "층", 70), ("kind", "종류", 60), ("size", "단면", 100), ("rebar", "배근", 520)),
                    [((_code(e), e.get("story", ""), KIND_KO.get(e.get("kind"), e.get("kind", "")), _size(e), _rebar(e)), e) for e in es],
                    lambda e: RelatedWindow(self.app, _name(e)), height=18)
        if not es:
            ttk.Label(self.body, text="아직 인식한 부재가 없습니다 — Works › Story › 일람표 오른쪽 클릭 › 일람표 인식",
                      foreground=TH.MUTED).pack(anchor="w")

    # ------------------------------------------------------------------ 줄 더블클릭
    def _open_entry(self, e):
        if hasattr(self.app, "bd_sched_show"):
            self.app.bd_sched_show(e)

    def _goto(self, aid):
        if self.app.db_id != aid:
            if hasattr(self.app, "_confirm_discard") and not self.app._confirm_discard():
                return False
            self.app._open_db_id(aid)
        return True

    def _open_members(self, d):
        aid, name = d
        if self._goto(aid):
            self.app.select_by_names([name])

    def _open_rec(self, d):
        aid, rid = d
        if self._goto(aid) and rid is not None:
            try:
                self.app._sv_select(rid, center=True)
            except Exception:       # noqa: BLE001
                pass
