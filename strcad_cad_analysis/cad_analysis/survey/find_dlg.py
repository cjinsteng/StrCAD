"""[찾기] — 일람표에서 읽은 부재를 골라 부재명 · 치수 · 배근을 한 번에 (어플 schedview.js openFind)"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH
from cad_analysis.sched import schedlist as SL
from cad_analysis.survey import point_rules as PR
from cad_analysis.survey.sheet_dlg import Sheet, entry, pick

KG = [("girder", "거더 (큰보)"), ("beam", "보 (작은보)"), ("column", "기둥"), ("wall", "벽체"), ("slab", "슬래브")]
MEM_TO_KG = {"큰보": "girder", "거더": "girder", "작은보": "beam", "보": "beam", "기둥": "column", "내력벽": "wall", "벽체": "wall", "조적벽": "wall", "슬래브": "slab", "바닥": "slab"}


def natural(t):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(t or ""))]


def entries(app):
    """일람표 부재 — 불러온 일람표, 없으면 부재리스트"""
    try:
        lst = [e for es in (app._pinfo().get("schedule") or {}).values() for e in es if e.get("src") != "section"]
    except Exception:       # noqa: BLE001
        lst = []
    return lst or [e for e in getattr(app.res, "schedule", None) or [] if e.get("name")]


def story_list(st):
    """'1~3, R' → ['1', '2', '3', 'R']"""
    num = lambda k: -int(k[1:]) if re.fullmatch(r"B\d+", k) else int(k) if k.isdigit() else None      # noqa: E731
    out = []
    for tok in re.split(r"[,·/\s]+", str(st or "")):
        a, _s, b = tok.partition("~")
        a, b = SL.story_key(a), SL.story_key(b)
        if a and b and num(a) is not None and num(b) is not None:
            lo, hi = sorted((num(a), num(b)))
            out += [f"B{-i}" if i < 0 else str(i) for i in range(lo, hi + 1) if i]
        else:
            out += [x for x in (a, b) if x]
    return out


def numbers(app, code):
    """그 기호로 일람표에 있는 번호"""
    return sorted({n for e in entries(app) for c, n in [PR.code_num(e)] if c and c == code}, key=natural)


def open_find(app, on_pick):
    """on_pick(일람표 줄)"""
    es, rec = entries(app), app._sv_rec() or {}
    s0 = SL.story_key(app.bd_story.get()) if hasattr(app, "bd_story") else ""
    has = bool(s0) and any(s0 in story_list(e.get("story")) for e in es)
    st = {"q": "", "all": not has, "kind": MEM_TO_KG.get(PR.name_parts3(rec)[0])}
    done = {}
    for r in app.res.surveys:
        _k, c, n = PR.name_parts3(r)
        P = app.P.get(r.get("purpose")) or {}
        if c and (P.get("size") or P.get("equip")):
            done[(c, n)] = done.get((c, n), 0) + 1

    def fill():
        tv = sh.tv
        tv.delete(*tv.get_children())
        q = re.sub(r"\s", "", st["q"]).upper()
        L = [e for e in es if (not q or q in f"{e.get('code') or ''}|{e.get('name') or ''}".upper()) and (st["all"] or not e.get("story") or s0 in story_list(e.get("story")))]
        sh.rows = {}
        for k, ko in KG:
            ks = sorted((e for e in L if ("wall" if e.get("kind") == "masonry" else e.get("kind") or "beam") == k), key=lambda e: natural(e.get("code") or e.get("name")))
            if not ks:
                continue
            g = tv.insert("", "end", text=f"{ko}  ({len(ks)})", open=bool(q) or st["kind"] in (None, k))
            for e in ks:
                n = done.get(PR.code_num(e), 0)
                i = tv.insert(g, "end", text=e.get("code") or e.get("name"), values=(PR.sched_size(e), e.get("story") or "", f"● 조사 {n}" if n else ""))
                sh.rows[i] = e
                if (rec.get("design") or {}).get("code") == (e.get("code") or e.get("name")):
                    tv.selection_set(i)
        sh.count.configure(text=f"{len(L)}개")

    def draw(s):
        s.head("일람표에서 찾기")
        if not es:
            s.note("불러온 일람표가 없습니다. 리본 [현장조사 전] 에서 일람표를 먼저 불러오세요.")
            s.right("닫기", s.cancel)
            return
        top = tk.Frame(s.body, bg=s.body["bg"])
        top.pack(fill="x", pady=(0, 6))
        e = entry(top, st["q"], lambda t: (st.update(q=t), fill()), width=18, justify="left")
        e.pack(side="left", ipady=4)
        if s0:
            for t, v in ((f"{app.bd_story.get()} 일람표", False), ("전체 일람표", True)):
                pick(top, t, lambda v=v: (st.update(all=v), s.render()), on=st["all"] == v, size=10).pack(side="left", padx=(6, 0))
        s.count = tk.Label(top, text="", bg=s.body["bg"], fg=TH.MUTED, font=TH.FONT)
        s.count.pack(side="right")
        bx = tk.Frame(s.body)
        bx.pack(fill="both")
        s.tv = ttk.Treeview(bx, columns=("size", "story", "done"), height=16)
        for c, t, w in (("#0", "부재명 (예: G1)", 170), ("size", "크기", 120), ("story", "층", 90), ("done", "", 80)):
            s.tv.heading(c, text=t)
            s.tv.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(bx, orient="vertical", command=s.tv.yview)
        s.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        s.tv.pack(side="left", fill="both", expand=True)
        s.tv.bind("<ButtonRelease-1>", lambda ev: take(s.tv.identify_row(ev.y)))
        s.tv.bind("<Return>", lambda ev: take((s.tv.selection() or [""])[0]))
        s.note("줄을 누르면 부재명 · 치수 · 배근이 이 기록에 들어갑니다 (배근은 비어 있을 때만).")
        s.right("닫기", s.cancel)
        s.after(60, lambda: e.winfo_exists() and e.focus_set())
        s.after(1, fill)

    def take(i):
        x = sh.rows.get(i)
        if x is not None:
            sh.close()
            on_pick(x)
    sh = Sheet(app, "찾기", draw, width=520)
    sh.take = take
    return sh
