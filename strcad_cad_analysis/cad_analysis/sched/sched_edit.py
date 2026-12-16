"""일람표 고치기 창 — 부재 정보(Property)에서 연결된 일람표 항목의 단면·철근을 그림을 보며 고침.

값 표기는 Auto Table 규칙 그대로: '3-22' → 3-D22, '4/2-22' → 4/2-D22(2단), '10@200' → D10@200
저장 = 프로젝트 일람표의 그 항목이 바뀌고, 지금 도면에서 그 부호에 연결된 부재 모두에 다시 적용
"""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import ttk

from cad_analysis.sched import at_bridge as AB
from cad_analysis import theme as TH

BEAM_FIELDS = (("b", "B (폭)"), ("h", "H (춤)"), ("slab", "슬래브 두께"))
COL_FIELDS = (("b", "B (Cx)"), ("h", "D (Cy)"), ("main", "주근"), ("hoop_e", "대근 단부"), ("hoop_m", "대근 중앙"),
              ("tie_x", "보조대근 X"), ("tie_y", "보조대근 Y"))
WALL_FIELDS = (("t", "두께"), ("vert", "수직근"), ("horz", "수평근"), ("end", "단부보강근"))
ZONE_KEYS = (("top", "상부근", "rebar"), ("bot", "하부근", "rebar"), ("stir", "늑근", "stir"))


class SchedEditDialog(tk.Toplevel):
    def __init__(self, master, entry, on_save):
        super().__init__(master)
        self.on_save = on_save
        self.e = copy.deepcopy(entry)
        self.mtype, row = AB.entry_row(self.e)
        self.row = dict(row)
        self.title(f"일람표 고치기 — {entry.get('code', '')}")
        self.transient(master)
        self.geometry("760x470")
        self.vars = {}
        left = ttk.Frame(self, padding=10)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="부호", font=TH.FONT_B).grid(row=0, column=0, sticky="w")
        self._var(left, "name", 0, 1, 12)
        r = 1
        if self.mtype == "beam":
            for k, t in BEAM_FIELDS:
                ttk.Label(left, text=t).grid(row=r, column=0, sticky="w", pady=1)
                self._var(left, k, r, 1, 8)
                r += 1
            ttk.Label(left, text="구분").grid(row=r, column=0, sticky="w")
            self.vars["kind"] = tk.StringVar(value=self.row.get("kind") or "양단/중앙")
            cb = ttk.Combobox(left, textvariable=self.vars["kind"], state="readonly", width=12,
                              values=list(AB.ZONES))
            cb.grid(row=r, column=1, sticky="w")
            cb.bind("<<ComboboxSelected>>", lambda e: self._zones())
            r += 1
            self.zf = ttk.Frame(left)
            self.zf.grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0))
            r += 1
            self._zones()
        else:
            fields = COL_FIELDS if self.mtype == "column" else WALL_FIELDS
            for k, t in fields:
                ttk.Label(left, text=t).grid(row=r, column=0, sticky="w", pady=1)
                self._var(left, k, r, 1, 12)
                r += 1
        ttk.Label(left, text="숫자만 써도 됨: 3-22 → 3-D22, 4/2-22 → 2단, 10@200 → D10@200",
                  foreground=TH.MUTED, wraplength=300).grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 0))
        bf = ttk.Frame(left)
        bf.grid(row=r + 1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(bf, text="저장 (프로젝트 일람표)", command=self.save).pack(side="left")
        ttk.Button(bf, text="취소", command=self.destroy).pack(side="left", padx=6)
        self.cv = tk.Canvas(self, bg=TH.SOFT, highlightthickness=1, highlightbackground=TH.LINE)
        self.cv.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        self.cv.bind("<Configure>", lambda e: self.redraw())

    def _var(self, parent, key, r, c, w):
        v = tk.StringVar(value=self.row.get(key, ""))
        en = ttk.Entry(parent, textvariable=v, width=w)
        en.grid(row=r, column=c, sticky="w", padx=4)
        en.bind("<FocusOut>", lambda e: self._norm())
        en.bind("<Return>", lambda e: self._norm())
        self.vars[key] = v
        return v

    def _zones(self):
        for w in self.zf.winfo_children():
            w.destroy()
        zones = AB.ZONES.get(self.vars["kind"].get(), AB.ZONES["양단/중앙"])
        for c, (pname, _pre) in enumerate(zones):
            ttk.Label(self.zf, text=pname, font=TH.FONT_B).grid(row=0, column=c + 1)
        for r, (k, t, _kind) in enumerate(ZONE_KEYS):
            ttk.Label(self.zf, text=t).grid(row=r + 1, column=0, sticky="w")
            for c, (_pname, pre) in enumerate(zones):
                key = pre + k
                v = self.vars.get(key) or tk.StringVar(value=self.row.get(key, ""))
                self.vars[key] = v
                en = ttk.Entry(self.zf, textvariable=v, width=10)
                en.grid(row=r + 1, column=c + 1, padx=2, pady=1)
                en.bind("<FocusOut>", lambda e: self._norm())
                en.bind("<Return>", lambda e: self._norm())
        self.redraw()

    def _norm(self):
        M = AB._M()
        pfx = "D"
        for key, v in self.vars.items():
            col = M.col_by_key(self.mtype, key)
            if col is not None and col.kind in ("rebar", "stir", "spacing", "num"):
                nv = M.normalize(col.kind, v.get(), pfx, col.choices)
                if nv != v.get():
                    v.set(nv)
        self.redraw()

    def _collect(self):
        r = dict(self.row)
        for k, v in self.vars.items():
            r[k] = v.get().strip()
        return r

    def redraw(self):
        cv = getattr(self, "cv", None)
        if cv is None:
            return
        cv.delete("all")
        W, H = max(cv.winfo_width(), 100), max(cv.winfo_height(), 100)
        e = copy.deepcopy(self.e)
        e["at"] = {"type": self.mtype, "row": self._collect()}
        AB.refresh_entry(e)
        prims, why = AB.section_prims(e)
        if not prims:
            cv.create_text(W / 2, H / 2, text=why or "그림 없음", fill="#999")
            return
        n = len(prims)
        for k, (lab, pr) in enumerate(prims):
            AB.draw_prims(cv, pr, (k * W / n, 0, (k + 1) * W / n, H), lab)

    def save(self):
        self._norm()
        e = copy.deepcopy(self.e)
        e["at"] = {"type": self.mtype, "row": self._collect()}
        AB.refresh_entry(e)
        self.on_save(self.e.get("code", ""), e)
        self.destroy()


def draw_design(cv, design, kind):
    """Property 안 작은 캔버스에 연결된 일람표 단면 그림."""
    cv.delete("all")
    W, H = max(cv.winfo_width(), 100), max(cv.winfo_height(), 60)
    if not design:
        cv.create_text(W / 2, H / 2, text="일람표 연결 없음 — 일람표 가져오기 후 표시", fill="#9CA3AF",
                       font=(TH.FAM, 9))
        return
    e = {"code": design.get("code", ""), "kind": kind, "b": design.get("b"), "h": design.get("h"),
         "pos": design.get("pos", []), "story": design.get("story", "")}
    if design.get("at"):
        e["at"] = design["at"]
    prims, why = AB.section_prims(e)
    if not prims:
        cv.create_text(W / 2, H / 2, text=why or "그림 없음", fill="#9CA3AF")
        return
    n = len(prims)
    for k, (lab, pr) in enumerate(prims):
        AB.draw_prims(cv, pr, (k * W / n, 0, (k + 1) * W / n, H), lab)
