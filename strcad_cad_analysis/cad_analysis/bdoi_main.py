"""BDOI Manager 메인 화면 — Building Diagnosis On-site Inspection Management

· 진행 과업: (전체) 또는 과업 하나 — 위 요약·진행률이 그에 맞춰 바뀜
· 전체 진행률 = 완료 프로젝트(도면) / 전체 · 완료·진행중·작업전 = 항목(프로젝트×분야) 기준 · 작업자
· 과업별 진행률 (전체일 때) / 프로젝트별 진행률 (과업을 골랐을 때) — 준공마감 순 · 최근 진행 순 · 이름순
· 표: 과업 ▸ 프로젝트 — 외관조사·하중조사·재료시험(작업자 평균) · 작업인원 · 최종 변경 · [접속] = 현장조사 화면
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from . import theme as TH
from . import settings as S
from . import bdoi_store as BS

BG = TH.SURFACE
CARD = "#FFFFFF"
TRACK = "#DCE7F7"
FILL = "#F5A524"
SORTS = ("준공마감 순", "최근 과업진행 순", "이름순")


def _bar(parent, pct, w=420, h=10, bg=CARD):
    cv = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    cv.create_rectangle(0, 0, w, h, fill=TRACK, outline=TRACK)
    if pct > 0:
        cv.create_rectangle(0, 0, max(h, w * min(pct, 100) / 100), h, fill=FILL, outline=FILL)
    return cv



def _short(txt, n):
    """긴 이름은 … 로 줄임 (버튼·열이 밀리지 않게) — n = 영문 글자 폭 기준 (한글·전각은 2칸)"""
    import unicodedata
    txt = str(txt or "")
    wd = lambda ch: 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    if sum(wd(c) for c in txt) <= n:
        return txt
    out, w = "", 0
    for c in txt:
        if w + wd(c) > n - 2:
            break
        out += c
        w += wd(c)
    return out + "…"

def _dot(parent, status, bg=CARD, text=True):
    """칸 가운데에 ■ 상태 (outer 는 칸을 채우고, 글자는 inner 에)"""
    f = tk.Frame(parent, bg=bg)
    f.inner = tk.Frame(f, bg=bg)
    f.inner.pack()
    tk.Label(f.inner, text="■", fg=BS.STATE_COL.get(status, "#9ca3af"), bg=bg, font=(TH.FAM, 9)).pack(side="left")
    if text:
        tk.Label(f.inner, text=status, bg=bg, fg=TH.INK, font=TH.FONT).pack(side="left", padx=(3, 0))
    return f


class BdoiMain:
    def __init__(self, root, user="", on_close=None):
        self.root = root
        self.user = user or os.environ.get("USERNAME") or os.environ.get("USER") or "작업자"
        self.cfg = S.load()
        self.store = BS.Store(self.cfg.get("bdoi_dir") or None)
        self.on_close = on_close
        self.sort_i = 0
        self.mine = tk.BooleanVar(value=False)
        self.open_t = set()                    # 펼친 과업
        self.wins = {}
        root.title("StrCAD BDOI Manager")
        try:
            root.geometry("1280x860")
            root.minsize(1100, 720)
        except tk.TclError:
            pass
        TH.apply(root)
        TH.set_icon(root)
        root.configure(bg=BG)
        self._build()
        self.refresh()
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------------ UI
    def _build(self):
        r = self.root
        hd = tk.Frame(r, bg=TH.NAVY, height=58)
        hd.pack(fill="x")
        hd.pack_propagate(False)
        logo = TH.image("icon_32.png")
        if logo is not None:
            tk.Label(hd, image=logo, bg=TH.NAVY).pack(side="left", padx=(16, 8))
        tf = tk.Frame(hd, bg=TH.NAVY)
        tf.pack(side="left")
        tk.Label(tf, text="BDOI Manager", bg=TH.NAVY, fg="white", font=(TH.FAM, 16, "bold")).pack(anchor="w")
        tk.Label(tf, text="Building Diagnosis On-site Inspection Management", bg=TH.NAVY, fg=TH.ORANGE,
                 font=(TH.FAM, 8, "bold")).pack(anchor="w")
        lg = tk.Frame(hd, bg=TH.NAVY)
        lg.pack(side="right", padx=14)
        for s in ("완료", "진행중", "작업전"):
            tk.Label(lg, text="■", fg=BS.STATE_COL[s], bg=TH.NAVY, font=(TH.FAM, 9)).pack(side="left")
            tk.Label(lg, text=s, fg="#C9D3E4", bg=TH.NAVY, font=TH.FONT).pack(side="left", padx=(2, 8))
        tk.Button(hd, text="⚙", bg=TH.NAVY_2, fg="white", relief="flat", cursor="hand2", font=(TH.FAM, 10),
                  command=self.settings).pack(side="right", padx=4)
        tk.Label(hd, text=f"👤 {self.user} 님", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=14)
        self.task_var = tk.StringVar(value="(전체)")
        self.task_cb = ttk.Combobox(hd, textvariable=self.task_var, state="readonly", width=26, font=TH.FONT_M)
        self.task_cb.pack(side="right", padx=4)
        self.task_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        tk.Label(hd, text="진행 과업 :", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=(10, 4))

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=(12, 0))
        # ① 요약
        top = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        top.pack(fill="x")
        self.sum_l = tk.Frame(top, bg=CARD)
        self.sum_l.pack(side="left", fill="both", expand=True, padx=16, pady=10)
        tk.Frame(top, bg=TH.LINE, width=1).pack(side="left", fill="y", pady=10)
        self.sum_r = tk.Frame(top, bg=CARD)
        self.sum_r.pack(side="left", padx=10, pady=10)
        # ② 과업별 진행률
        mid = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        mid.pack(fill="x", pady=(10, 0))
        mh = tk.Frame(mid, bg=CARD)
        mh.pack(fill="x", padx=14, pady=(8, 2))
        self.mid_title = tk.Label(mh, text="과업별 진행률", bg=CARD, fg=TH.MUTED, font=TH.FONT_B)
        self.mid_title.pack(side="left")
        self.sort_btn = ttk.Button(mh, text=SORTS[0], command=self.next_sort)
        self.sort_btn.pack(side="right")
        self.mid_rows = tk.Frame(mid, bg=CARD)
        self.mid_rows.pack(fill="x", padx=14, pady=(0, 10))
        # ③ 표
        tb = tk.Frame(body, bg=BG)
        tb.pack(fill="x", pady=(8, 2))
        self.mine_btn = ttk.Checkbutton(tb, text="내 진행프로젝트만 보기", variable=self.mine, command=self.refresh)
        self.mine_btn.pack(side="right")
        tbl = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        tbl.pack(fill="both", expand=True)
        self.COLS = (("프로젝트", 330), ("외관조사", 110), ("하중조사", 110), ("재료시험", 110),
                     ("작업인원", 200), ("최종 변경", 150), ("", 70))
        hdr = tk.Frame(tbl, bg="#EEF2F8")
        hdr.pack(fill="x")
        for k, (t, w) in enumerate(self.COLS):
            hdr.grid_columnconfigure(k, minsize=w, weight=1 if k == 0 else 0)
            tk.Label(hdr, text=t, bg="#EEF2F8", fg=TH.NAVY, font=TH.FONT_B).grid(row=0, column=k, sticky="ew", pady=6, padx=1)
        hdr.grid_columnconfigure(len(self.COLS), minsize=18)            # 아래 표 스크롤바 자리 (칸 맞춤)
        wrap = tk.Frame(tbl, bg=CARD)
        wrap.pack(fill="both", expand=True)
        self.tcv = tk.Canvas(wrap, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tcv.yview)
        self.tcv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tcv.pack(side="left", fill="both", expand=True)
        self.trows = tk.Frame(self.tcv, bg=CARD)
        self._tw = self.tcv.create_window(0, 0, anchor="nw", window=self.trows)
        self.trows.bind("<Configure>", lambda e: self.tcv.configure(scrollregion=self.tcv.bbox("all")))
        self.tcv.bind("<Configure>", lambda e: self.tcv.itemconfigure(self._tw, width=e.width))
        for w in (self.tcv, self.trows):
            w.bind("<MouseWheel>", lambda e: self.tcv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        # ④ 아래 버튼
        bot = tk.Frame(r, bg=BG)
        bot.pack(fill="x", padx=16, pady=10)
        tk.Button(bot, text="저장", bg=TH.ORANGE, fg="white", activebackground=TH.ORANGE_D, relief="flat",
                  font=(TH.FAM, 11, "bold"), width=16, pady=6, cursor="hand2", command=self.save).pack(side="right")
        ttk.Button(bot, text="새로고침", command=self.refresh).pack(side="right", padx=8)
        ttk.Button(bot, text="＋ 과업 추가", command=self.add_task).pack(side="right")
        self.status = tk.Label(bot, text="", bg=BG, fg=TH.MUTED, font=TH.FONT)
        self.status.pack(side="left")

    # ------------------------------------------------------------------ 데이터
    def _load(self):
        self.tasks = self.store.tasks()
        self.projs = self.store.projects()
        self.prog = self.store.progress()
        self.psum = {p["id"]: BS.project_summary(p, self.prog) for p in self.projs}

    def _sel_task(self):
        v = self.task_var.get()
        return next((t for t in self.tasks if f"{t['name']}" == v), None)

    def _is_mine(self, p):
        return self.user in self.psum[p["id"]]["workers"]

    def refresh(self):
        self._load()
        vals = ["(전체)"] + [t["name"] for t in self.tasks]
        self.task_cb.config(values=vals)
        if self.task_var.get() not in vals:
            self.task_var.set("(전체)")
        st = self._sel_task()
        projs = [p for p in self.projs if st is None or p["task_id"] == st["id"]]
        self._summary(projs)
        self._mid(st)
        self._table(st)
        self.status.config(text=f"데이터: {self.store.path}")

    def _summary(self, projs):
        for w in self.sum_l.winfo_children() + self.sum_r.winfo_children():
            w.destroy()
        n = len(projs)
        done = sum(1 for p in projs if self.psum[p["id"]]["done"])
        pct = round(sum(self.psum[p["id"]]["pct"] for p in projs) / n) if n else 0      # 프로젝트 진행률 평균
        tk.Label(self.sum_l, text="전체 진행률", bg=CARD, fg=TH.MUTED, font=TH.FONT_B).pack(anchor="w")
        tk.Label(self.sum_l, text=f"{pct}%", bg=CARD, fg=TH.INK, font=(TH.FAM, 34, "bold")).pack(anchor="w")
        b = _bar(self.sum_l, pct, w=460, h=12)
        b.pack(anchor="w", pady=(2, 4))
        tk.Label(self.sum_l, text=f"도면(프로젝트) {n}개 중 {done}개 완료", bg=CARD, fg=TH.MUTED, font=TH.FONT_S).pack(anchor="w")
        cnt = {"완료": 0, "진행중": 0, "작업전": 0}
        workers = []
        for p in projs:
            s = self.psum[p["id"]]
            for st, _pc in s["cats"].values():
                if st in cnt:
                    cnt[st] += 1
            for w in s["workers"]:
                if w not in workers:
                    workers.append(w)
        for title, val, sub, col in (("완료", cnt["완료"], "항목 기준", BS.STATE_COL["완료"]),
                                     ("진행중", cnt["진행중"], "항목 기준", BS.STATE_COL["진행중"]),
                                     ("작업전", cnt["작업전"], "항목 기준", BS.STATE_COL["작업전"]),
                                     ("작업자", len(workers), BS.workers_text(workers, 3) or "-", None)):
            c = tk.Frame(self.sum_r, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE, width=150, height=104)
            c.pack(side="left", padx=6)
            c.pack_propagate(False)
            tk.Label(c, text=title, bg=CARD, fg=TH.MUTED, font=TH.FONT).pack(anchor="w", padx=10, pady=(8, 0))
            vf = tk.Frame(c, bg=CARD)
            vf.pack(anchor="w", padx=10)
            if col:
                tk.Label(vf, text="■", fg=col, bg=CARD, font=(TH.FAM, 11)).pack(side="left")
            tk.Label(vf, text=str(val), bg=CARD, fg=TH.INK, font=(TH.FAM, 20, "bold")).pack(side="left", padx=(4, 0))
            tk.Label(c, text=sub, bg=CARD, fg=TH.MUTED, font=TH.FONT_S, wraplength=135, justify="left").pack(anchor="w", padx=10)

    def next_sort(self):
        self.sort_i = (self.sort_i + 1) % len(SORTS)
        self.sort_btn.config(text=SORTS[self.sort_i])
        self.refresh()

    def _sort(self, items, key_due, key_upd, key_name):
        k = SORTS[self.sort_i]
        if k == "준공마감 순":
            return sorted(items, key=lambda x: (key_due(x) or "9999", key_name(x)))
        if k == "최근 과업진행 순":
            return sorted(items, key=lambda x: key_upd(x) or "", reverse=True)
        return sorted(items, key=key_name)

    def _mid(self, st):
        for w in self.mid_rows.winfo_children():
            w.destroy()
        rows = []
        if st is None:                                   # 과업별
            self.mid_title.config(text="과업별 진행률")
            for t in self._sort(self.tasks, lambda t: t.get("due"), lambda t: max([t.get("updated") or ""] + [
                    self.psum[p["id"]]["updated"] for p in self.projs if p["task_id"] == t["id"]]), lambda t: t["name"]):
                ps = [p for p in self.projs if p["task_id"] == t["id"]]
                done = sum(1 for p in ps if self.psum[p["id"]]["done"])
                ws = []
                for p in ps:
                    for w in self.psum[p["id"]]["workers"]:
                        if w not in ws:
                            ws.append(w)
                upd = max([t.get("updated") or ""] + [self.psum[p["id"]]["updated"] for p in ps])
                pct = round(sum(self.psum[p["id"]]["pct"] for p in ps) / len(ps)) if ps else 0   # 프로젝트 진행률 평균 (완료 수가 아니라)
                rows.append((t["name"], pct, f"{done}/{len(ps)} 도면", ws, upd, f"준공 {t['due']}" if t.get("due") else ""))
        else:                                            # 과업 안 프로젝트별
            self.mid_title.config(text=f"프로젝트별 진행률 — {st['name']}" + (f"  (준공 {st['due']})" if st.get("due") else ""))
            ps = [p for p in self.projs if p["task_id"] == st["id"]]
            for p in self._sort(ps, lambda p: st.get("due"), lambda p: self.psum[p["id"]]["updated"], lambda p: p["name"]):
                s = self.psum[p["id"]]
                n_done = sum(1 for v in s["cats"].values() if v[0] == "완료")
                n_act = sum(1 for v in s["cats"].values() if v[0] != "해당없음")
                rows.append((p["name"], s["pct"], f"완료 {n_done}/{n_act} 항목", s["workers"], s["updated"], ""))
        if not rows:
            tk.Label(self.mid_rows, text="과업이 없습니다 — 아래 '＋ 과업 추가'로 시작하세요.", bg=CARD, fg=TH.MUTED,
                     font=TH.FONT).pack(anchor="w", pady=6)
        for name, pct, frac, ws, upd, due in rows:
            f = tk.Frame(self.mid_rows, bg=CARD)
            f.pack(fill="x", pady=2)
            tk.Label(f, text=_short(name, 26), bg=CARD, fg=TH.INK, font=TH.FONT_B, width=22, anchor="w").pack(side="left")
            tk.Label(f, text=due, bg=CARD, fg=TH.MUTED, font=TH.FONT_S, width=14, anchor="w").pack(side="left")
            _bar(f, pct, w=380, h=10).pack(side="left", padx=8)
            tk.Label(f, text=f"{pct}%", bg=CARD, fg=TH.INK, font=TH.FONT_B, width=5, anchor="e").pack(side="left")
            tk.Label(f, text=frac, bg=CARD, fg=TH.MUTED, font=TH.FONT, width=12, anchor="w").pack(side="left", padx=(10, 0))
            tk.Label(f, text=BS.workers_text(ws, 2), bg=CARD, fg=TH.INK, font=TH.FONT, width=20, anchor="w").pack(side="left")
            tk.Label(f, text=(upd or "")[:16], bg=CARD, fg=TH.MUTED, font=TH.FONT_S).pack(side="right")

    def _table(self, st):
        for w in self.trows.winfo_children():
            w.destroy()
        for k, (_t, w) in enumerate(self.COLS):
            self.trows.grid_columnconfigure(k, minsize=w, weight=1 if k == 0 else 0)
        tasks = [t for t in self.tasks if st is None or t["id"] == st["id"]]
        if st is not None:
            self.open_t.add(st["id"])
        r = 0
        for t in self._sort(tasks, lambda t: t.get("due"), lambda t: t.get("updated"), lambda t: t["name"]):
            ps = [p for p in self.projs if p["task_id"] == t["id"]]
            if self.mine.get():
                ps = [p for p in ps if self._is_mine(p)]
                if not ps:
                    continue
            self._task_row(r, t, ps)
            r += 1
            if t["id"] in self.open_t or self.mine.get():
                for p in ps:
                    self._proj_row(r, t, p)
                    r += 1
        if r == 0:
            tk.Label(self.trows, text="표시할 과업이 없습니다.", bg=CARD, fg=TH.MUTED, font=TH.FONT).grid(
                row=0, column=0, columnspan=7, pady=20)
        for w in self.trows.winfo_children():
            w.bind("<MouseWheel>", lambda e: self.tcv.yview_scroll(-1 if e.delta > 0 else 1, "units"), add="+")

    def _cell(self, r, c, w, bg):
        w.grid(row=r, column=c, sticky="ew", pady=1, padx=1, ipady=3)

    def _task_row(self, r, t, ps):
        bg = "#F8FAFC"
        opened = t["id"] in self.open_t or self.mine.get()
        f = tk.Frame(self.trows, bg=bg)
        # 추가/삭제 버튼을 먼저 오른쪽에 고정 → 과업 이름이 길어도 항상 보임 (긴 이름은 … 로 줄임)
        ttk.Button(f, text="삭제", width=5, command=lambda t=t: self.del_dialog(t)).pack(side="right", padx=2)
        ttk.Button(f, text="추가", width=5, command=lambda t=t: self.add_project(t)).pack(side="right", padx=2)
        tg = tk.Label(f, text=("▼ " if opened else "▶ ") + _short(t["name"], 34), bg=bg, fg=TH.NAVY, font=TH.FONT_B,
                      cursor="hand2", anchor="w")
        tg.pack(side="left", padx=6)
        tg.bind("<Button-1>", lambda e, t=t: self.toggle(t["id"]))
        tg.bind("<Double-Button-1>", lambda e, t=t: self.edit_task(t))
        if t.get("due"):
            tk.Label(f, text=f"준공 {t['due']}", bg=bg, fg=TH.MUTED, font=TH.FONT_S).pack(side="left", padx=4)
        self._cell(r, 0, f, bg)
        sums = [self.psum[p["id"]] for p in ps]
        for k, c in enumerate(BS.CATS, 1):
            stt = BS.group_status([s["cats"][c][0] for s in sums]) if sums else "작업전"
            self._cell(r, k, _dot(self.trows, stt, bg), bg)
        ws = []
        for s in sums:
            for w in s["workers"]:
                if w not in ws:
                    ws.append(w)
        self._cell(r, 4, tk.Label(self.trows, text=BS.workers_text(ws, 2), bg=bg, font=TH.FONT), bg)
        upd = max([t.get("updated") or ""] + [s["updated"] for s in sums])
        self._cell(r, 5, tk.Label(self.trows, text=upd, bg=bg, fg=TH.MUTED, font=TH.FONT_S), bg)
        self._cell(r, 6, tk.Label(self.trows, text="", bg=bg), bg)

    def _proj_row(self, r, t, p):
        bg = CARD
        s = self.psum[p["id"]]
        f = tk.Frame(self.trows, bg=bg)
        lb = tk.Label(f, text=f"      - {_short(p['name'], 40)}", bg=bg, fg=TH.INK, font=TH.FONT, cursor="hand2")
        lb.pack(side="left")
        lb.bind("<Double-Button-1>", lambda e, p=p: self.edit_project(p))
        if s["done"]:
            tk.Label(f, text="✔", bg=bg, fg=BS.STATE_COL["완료"], font=TH.FONT_B).pack(side="left", padx=4)
        self._cell(r, 0, f, bg)
        for k, c in enumerate(BS.CATS, 1):
            stt, pct = s["cats"][c]
            d = _dot(self.trows, stt, bg)
            if stt == "진행중":
                tk.Label(d.inner, text=f" {pct}%", bg=bg, fg=TH.MUTED, font=TH.FONT_S).pack(side="left")
            self._cell(r, k, d, bg)
        self._cell(r, 4, tk.Label(self.trows, text=BS.workers_text(s["workers"], 2), bg=bg, font=TH.FONT), bg)
        self._cell(r, 5, tk.Label(self.trows, text=s["updated"], bg=bg, fg=TH.MUTED, font=TH.FONT_S), bg)
        b = tk.Button(self.trows, text="접속", bg=TH.NAVY_2, fg="white", relief="flat", cursor="hand2", font=TH.FONT_B,
                      activebackground=TH.ORANGE, command=lambda p=p, t=t: self.open_project(t, p))
        b.grid(row=r, column=6, padx=4, pady=1)

    # ------------------------------------------------------------------ 동작
    def toggle(self, tid):
        if tid in self.open_t:
            self.open_t.discard(tid)
        else:
            self.open_t.add(tid)
        self._table(self._sel_task())

    def add_task(self):
        d = _Form(self.root, "과업 추가", [("과업 이름", ""), ("준공 마감일 (YYYY-MM-DD)", "")])
        if d.result and d.result[0].strip():
            tid = self.store.add_task(d.result[0].strip(), d.result[1].strip())
            self.open_t.add(tid)
            self.refresh()

    def edit_task(self, t):
        d = _Form(self.root, "과업 수정", [("과업 이름", t["name"]), ("준공 마감일 (YYYY-MM-DD)", t.get("due") or "")])
        if d.result and d.result[0].strip():
            self.store.update_task(t["id"], name=d.result[0].strip(), due=d.result[1].strip())
            self.refresh()

    def del_task(self, t):
        n = sum(1 for p in self.projs if p["task_id"] == t["id"])
        if messagebox.askyesno("과업 삭제", f"과업 '{t['name']}' (프로젝트 {n}개)을 목록에서 지울까요?\n"
                                         "(CAD Analysis 도면 DB 는 지우지 않습니다)", parent=self.root):
            self.store.delete_task(t["id"])
            self.refresh()

    def add_project(self, t):
        d = _Form(self.root, f"프로젝트 추가 — {t['name']}", [("프로젝트(건물·시설) 이름", ""),
                                                          ("작업인원 (쉼표로)", self.user)])
        if d.result and d.result[0].strip():
            self.store.add_project(t["id"], d.result[0].strip(), d.result[1].strip())
            self.open_t.add(t["id"])
            self.refresh()

    def edit_project(self, p):
        d = _Form(self.root, "프로젝트 수정", [("프로젝트 이름", p["name"]), ("작업인원 (쉼표로)", p.get("members") or "")])
        if d.result and d.result[0].strip():
            self.store.update_project(p["id"], name=d.result[0].strip(), members=d.result[1].strip())
            self.refresh()

    def del_dialog(self, t):
        """과업 줄 [삭제] — 과업 안 프로젝트 고르기 (또는 과업 통째로)"""
        ps = [p for p in self.projs if p["task_id"] == t["id"]]
        w = tk.Toplevel(self.root)
        w.title(f"삭제 — {t['name']}")
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=12)
        f.pack()
        ttk.Label(f, text="지울 프로젝트를 고르세요 (여러 개: Ctrl+클릭)").pack(anchor="w")
        lb = tk.Listbox(f, selectmode="extended", width=40, height=min(12, max(4, len(ps))), font=TH.FONT_M)
        lb.pack(fill="x", pady=6)
        for p in ps:
            lb.insert("end", p["name"])
        b = ttk.Frame(f)
        b.pack(fill="x")

        def del_sel():
            sel = [ps[i] for i in lb.curselection()]
            if sel and messagebox.askyesno("프로젝트 삭제", "지울까요?\n" + "\n".join(p["name"] for p in sel)
                                           + "\n(CAD Analysis 도면 DB 는 지우지 않습니다)", parent=w):
                for p in sel:
                    self.store.delete_project(p["id"])
                w.destroy()
                self.refresh()

        def del_task():
            w.destroy()
            self.del_task(t)
        ttk.Button(b, text="선택 프로젝트 삭제", command=del_sel).pack(side="left")
        ttk.Button(b, text="과업 통째로 삭제", command=del_task).pack(side="left", padx=6)
        ttk.Button(b, text="닫기", command=w.destroy).pack(side="right")
        w.geometry(f"+{self.root.winfo_rootx() + 260}+{self.root.winfo_rooty() + 220}")

    def open_project(self, t, p):
        w = self.wins.get(p["id"])
        if w is not None:
            try:
                w.root.lift()
                w.root.focus_force()
                return
            except tk.TclError:
                self.wins.pop(p["id"], None)
        from .bdoi_app import open_project
        app = open_project(self.root, self.store, t, p, self.user, on_close=lambda pid=p["id"]: self._closed(pid))
        if app is not None:
            self.wins[p["id"]] = app
            if self.user not in [x.strip() for x in (p.get("members") or "").split(",")]:
                mem = ", ".join([x for x in [x.strip() for x in (p.get("members") or "").split(",")] if x] + [self.user])
                self.store.update_project(p["id"], members=mem)
            self.refresh()

    def _closed(self, pid):
        self.wins.pop(pid, None)
        try:
            self.refresh()
        except tk.TclError:
            pass

    def save(self):
        self.refresh()
        self.status.config(text="저장되었습니다 — " + BS.now())

    def settings(self):
        cur = self.store.folder
        v = filedialog.askdirectory(parent=self.root, title="BDOI 데이터 폴더 (팀 공유 폴더로 바꾸면 같은 과업 현황을 같이 봄)",
                                    initialdir=cur)
        if not v:
            return
        self.cfg["bdoi_dir"] = v
        S.save(self.cfg)
        self.store = BS.Store(v)
        self.refresh()

    def close(self):
        for w in list(self.wins.values()):
            try:
                if not w._confirm_discard():
                    return
                w.root.destroy()
            except tk.TclError:
                pass
        if self.on_close:
            self.on_close()
        self.root.destroy()


class _Form(tk.Toplevel):
    def __init__(self, master, title, fields):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        f = ttk.Frame(self, padding=14)
        f.pack()
        self.vars = []
        for r, (lab, val) in enumerate(fields):
            ttk.Label(f, text=lab).grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=val)
            e = ttk.Entry(f, textvariable=v, width=32)
            e.grid(row=r, column=1, pady=3, padx=(8, 0))
            if r == 0:
                e.focus_set()
            self.vars.append(v)
        b = ttk.Frame(f)
        b.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="확인", command=self.ok).pack(side="right")
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        self.geometry(f"+{master.winfo_rootx() + 200}+{master.winfo_rooty() + 160}")
        self.grab_set()
        self.wait_window()

    def ok(self):
        self.result = [v.get() for v in self.vars]
        self.destroy()


def open_window(master=None, user=""):
    """런처에서: open_window(launcher, 사용자) → Toplevel"""
    if master is None:
        root = tk.Tk()
        BdoiMain(root, user)
        root.mainloop()
        return None
    win = tk.Toplevel(master)
    return BdoiMain(win, user)
