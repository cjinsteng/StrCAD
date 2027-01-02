"""BDOI Manager 메인 화면 — Building Diagnosis On-site Inspection Management

· 왼쪽 = 과업 목록 (찾기 · 순서 · 내 과업만), 오른쪽 = 고른 과업의 준공 기간 · 작업자 · 건물, [접속] = 현장조사 화면
· 완료 · 중지 과업은 목록 아래 [끝난 과업 보기] 로 접어 둠. 과업의 [끝내기 ▾] 에서 완료 · 중지로 바꾸고 [다시 진행] 으로 되돌림
· 어플 현장조사 메인과 과업 목록 공유 (task_share.py) — 열 때 · 바꿀 때 · 1분마다 · [새로고침]
· 과업 보내기 · 받기 (task_file_ui.py) — 도면 · 기록 · 사진까지 과업째 퀵 쉐어로, 받은 과업은 [받은 파일] 에 어플 · PC 에서 받은 날
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from cad_analysis import theme as TH
from cad_analysis.common import settings as S
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import task_file as TF
from cad_analysis.survey import task_share as TS
from cad_analysis.survey.task_file_ui import TaskFileMixin

BG = TH.SURFACE
CARD = "#FFFFFF"
NEWS_MS = 20_000                           # 보고서 알림을 보는 간격
SHARE_MS = 60_000                          # 어플과 과업 맞추는 간격
LEFT = TH.SOFT                             # 왼쪽 과업 목록 바탕
LEFT_W = 370                               # 왼쪽 과업 목록 너비
SORTS = ("준공마감 순", "최근 작업 순", "이름순")
ENDED = ("완료", "중지")                   # 접어 두는 과업
F_NAME = (TH.FAM, 11, "bold")              # 왼쪽 과업 이름
F_TITLE = (TH.FAM, 19, "bold")             # 오른쪽 과업 이름
F_BUILD = (TH.FAM, 12, "bold")             # 건물 이름
FIND = "과업, 건물, 작업자 찾기"


def _all(w):
    """w 안의 모든 위젯"""
    for c in w.winfo_children():
        yield c
        yield from _all(c)


def _btn(parent, text, cmd, main=False, pad=14):
    """납작한 단추 — main = 파란 단추"""
    a, b, c = (TH.ACCENT, "white", TH.ACCENT_D) if main else (CARD, TH.INK, TH.HOVER)
    return tk.Button(parent, text=text, bg=a, fg=b, activebackground=c, activeforeground=b, relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=a if main else TH.LINE2, font=TH.FONT_B if main else TH.FONT_M, padx=pad, pady=5, cursor="hand2", command=cmd)


def _link(parent, text, cmd, fg=TH.MUTED):
    """테두리 없는 글자 단추"""
    return tk.Button(parent, text=text, bg=parent["bg"], fg=fg, activebackground=TH.HOVER, activeforeground=fg, relief="flat", bd=0,
                     highlightthickness=0, font=TH.FONT_M, padx=8, pady=4, cursor="hand2", command=cmd)


def _scrolled(parent, bg):
    """세로로 넘치면 스크롤되는 상자 → (canvas, 안쪽 Frame)"""
    cv = tk.Canvas(parent, bg=bg, highlightthickness=0)
    sb = ttk.Scrollbar(parent, orient="vertical", command=cv.yview)
    box = tk.Frame(cv, bg=bg)
    win = cv.create_window(0, 0, anchor="nw", window=box)

    def fit(_e=None):
        cv.configure(scrollregion=(0, 0, 1, max(box.winfo_reqheight(), 1)))
        if box.winfo_reqheight() > cv.winfo_height() > 1:
            sb.pack(side="right", fill="y", before=cv)
        else:
            sb.pack_forget()
            cv.yview_moveto(0)
    cv.configure(yscrollcommand=sb.set)
    cv.pack(side="left", fill="both", expand=True)
    box.bind("<Configure>", fit)
    cv.bind("<Configure>", lambda e: (cv.itemconfigure(win, width=e.width), fit()))
    return cv, box


def _wheel(cv, box):
    """상자 안 어디에서 굴려도 스크롤 (안을 새로 그린 뒤 부름)"""
    def go(e):
        if box.winfo_reqheight() > cv.winfo_height():
            cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
    for w in (cv, box, *_all(box)):
        w.bind("<MouseWheel>", go)


def _md(txt):
    """2026-12-22 06:26:29 → 12.22"""
    d = BS.norm_date((txt or "")[:10])
    return d[5:].replace("-", ".") if d else ""


class BdoiMain(TaskFileMixin):
    def __init__(self, root, user="", on_close=None):
        self.root = root
        self.user = user or os.environ.get("USERNAME") or os.environ.get("USER") or "작업자"
        self.cfg = S.load()
        self.store = BS.Store(self.cfg.get("bdoi_dir") or None)
        self.store.acct = TS.account()
        self.on_close = on_close
        self.mine = tk.BooleanVar(value=False)
        self.sort = tk.StringVar(value=SORTS[0])
        self.find = tk.StringVar()
        self.cur = None                        # 고른 과업 id
        self.ended = False                     # 끝난 과업도 보기
        self.wins = {}
        self._pop, self._popped = None, set()   # 위에 뜬 알림 창, 이미 띄운 것
        self.news = []                         # 보고서에서 나에게 온 알림 (safety_report/share.py)
        self.reports = {}                      # 보고서 창 (건물 id → Door)
        self._sh_run = self._sh_again = False
        self._sh_done = None                   # 뒤 스레드가 남긴 결과 (안내 글, 바뀐 줄 수)
        self._alive = True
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
        root.bind("<Destroy>", lambda e: setattr(self, "_alive", self._alive and e.widget is not self.root), add="+")
        self._share_loop()
        self._news_loop()
        root.bind("<FocusIn>", lambda e: self.tf_scan() if e.widget is self.root else None, add="+")
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------------ UI
    def _build(self):
        r = self.root
        hd = TH.header(r, "BDOI Manager", 52)
        tk.Label(hd, text="Building Diagnosis On-site Inspection Management", bg=TH.NAVY, fg=TH.TOP_SUB,
                 font=TH.FONT).pack(side="left")
        tk.Button(hd, text="⚙", bg=TH.NAVY_2, fg="white", activebackground=TH.NAVY_3, activeforeground="white", relief="flat", cursor="hand2", font=(TH.FAM, 10),
                  command=self.settings).pack(side="right", padx=(4, 14))
        tk.Label(hd, text=f" {self.user} 님", image=TH.image("icons/user_16.png"), compound="left", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=14)
        self.news_btn = tk.Button(hd, text="", bg="#FFD66B", fg=TH.INK, activebackground="#FFE08F", relief="flat", bd=0, padx=10, cursor="hand2", font=TH.FONT_B, command=self.show_news)

        body = tk.Frame(r, bg=CARD)
        body.pack(fill="both", expand=True)
        # ① 왼쪽: 과업 목록
        lf = tk.Frame(body, bg=LEFT, width=LEFT_W)
        lf.pack(side="left", fill="y")
        lf.pack_propagate(False)
        tk.Frame(body, bg=TH.LINE, width=1).pack(side="left", fill="y")
        h = tk.Frame(lf, bg=LEFT)
        h.pack(fill="x", padx=16, pady=(18, 10))
        tk.Label(h, text="과업 목록", bg=LEFT, fg=TH.INK, font=(TH.FAM, 15, "bold")).pack(side="left")
        _btn(h, "＋ 과업 추가", self.add_task, main=True).pack(side="right")
        self.find_e = tk.Entry(lf, textvariable=self.find, font=TH.FONT_M, bg=CARD, fg=TH.INK, relief="flat", highlightthickness=1,
                               highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT)
        self.find_e.pack(fill="x", padx=16, ipady=7)
        hint = tk.Label(self.find_e, text=FIND, bg=CARD, fg=TH.MUTED, font=TH.FONT_M, cursor="xterm")
        hint.bind("<Button-1>", lambda e: self.find_e.focus_set())

        def found(*_a):
            if self.find.get():
                hint.place_forget()
            else:
                hint.place(x=6, rely=.5, anchor="w")
            if hasattr(self, "tasks"):
                self._draw()
        self.find.trace_add("write", found)
        found()
        o = tk.Frame(lf, bg=LEFT)
        o.pack(fill="x", padx=16, pady=(10, 8))
        cb = ttk.Combobox(o, textvariable=self.sort, values=SORTS, state="readonly", width=13, font=TH.FONT_M)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: (cb.selection_clear(), self._draw()))
        self.mine_btn = tk.Checkbutton(o, text="내 과업만", variable=self.mine, command=self._draw, bg=LEFT, activebackground=LEFT, fg=TH.INK,
                                       font=TH.FONT_M, highlightthickness=0, bd=0, cursor="hand2")
        self.mine_btn.pack(side="right")
        lb = tk.Frame(lf, bg=LEFT)
        lb.pack(fill="both", expand=True, padx=(8, 4), pady=(0, 8))
        self.lcv, self.lrows = _scrolled(lb, LEFT)
        # ② 오른쪽: 고른 과업
        rf = tk.Frame(body, bg=CARD)
        rf.pack(side="left", fill="both", expand=True)
        bot = tk.Frame(rf, bg=CARD)
        bot.pack(side="bottom", fill="x", padx=(32, 24), pady=(6, 10))
        _link(bot, "새로고침", self.reload).pack(side="right")
        _link(bot, "받기", self.tf_receive).pack(side="right")
        _link(bot, "여러 과업 보내기", lambda: self.tf_send(True)).pack(side="right")
        self.share_lb = tk.Label(bot, text="", bg=CARD, fg=TH.MUTED, font=TH.FONT)
        self.share_lb.pack(side="left")
        self.note = tk.Frame(rf, bg=CARD, height=1)                            # 새로 받은 과업 파일 알림 자리
        self.note.pack(fill="x", padx=(20, 24))
        self.tf_notice(self.note)
        self.pane = tk.Frame(rf, bg=CARD)
        self.pane.pack(fill="both", expand=True, padx=(32, 24), pady=(16, 0))

    # ------------------------------------------------------------------ 데이터
    def _load(self):
        self.tasks = self.store.tasks()
        self.projs = self.store.projects()
        self.prog = self.store.progress()
        self.rx = TF.received()
        acts = self.store.acts()
        self.psum = {p["id"]: BS.project_summary(p, self.prog, acts) for p in self.projs}
        self.tst = {t["id"]: BS.task_state(t, self._sums(t)) for t in self.tasks}

    def _sums(self, t):
        return [self.psum[p["id"]] for p in self.projs if p["task_id"] == t["id"]]

    def _worked(self, t):
        """마지막 작업일 (작업한 적 없으면 '')"""
        return max([s["worked"] for s in self._sums(t)] or [""])

    def _workers(self, t):
        """과업 작업자 — 어플에서 정한 사람 + 건물마다 작업한 사람"""
        ws = BS.task_members(t)
        for s in self._sums(t):
            ws += [w for w in s["workers"] if w not in ws]
        return ws

    def _hit(self, t):
        """[내 과업만] · 찾기 글에 맞는 과업인가"""
        ws = self._workers(t)
        q = self.find.get().strip().lower()
        names = [t["name"], *ws, *(p["name"] for p in self.projs if p["task_id"] == t["id"])]
        return (not self.mine.get() or self.user in ws) and (not q or any(q in str(n).lower() for n in names))

    def _is_ended(self, t):
        return self.tst[t["id"]] in ENDED

    def _sel_task(self):
        return next((t for t in self.tasks if t["id"] == self.cur), None)

    def refresh(self):
        self._load()
        self._draw()

    def _sort(self, items, key_due, key_upd, key_name):
        k = self.sort.get()
        if k == SORTS[0]:
            return sorted(items, key=lambda x: (key_due(x) or "9999", key_name(x)))
        if k == SORTS[1]:
            return sorted(items, key=lambda x: key_upd(x) or "", reverse=True)
        return sorted(items, key=key_name)

    # ------------------------------------------------------------------ 그리기
    def _due(self, t):
        """→ (짧은 글 D-6, 긴 글 6일 남음, 글자 색)"""
        st = self.tst[t["id"]]
        if st in ENDED:
            return st, st, TH.MUTED
        left, n = BS.days_left(t.get("due"))
        if n is None:
            return "마감 미정", "날짜 없음", TH.MUTED
        return (f"D-{n}" if n > 0 else "D-DAY" if n == 0 else f"D+{-n}"), left, TH.NG if n <= 7 else TH.WARN if n <= 30 else TH.INK

    def _draw(self):
        """왼쪽 목록 · 오른쪽 내용을 다시 그림 (고른 과업이 목록에 없으면 맨 위 과업)"""
        hit = self._sort([t for t in self.tasks if self._hit(t)], lambda t: BS.norm_date(t.get("due")), self._worked, lambda t: t["name"])
        old = [t for t in hit if self._is_ended(t)]
        self.shown = [t for t in hit if not self._is_ended(t)] + (old if self.ended else [])
        if self.cur not in [t["id"] for t in self.shown]:
            self.cur = self.shown[0]["id"] if self.shown else None
        y = self.lcv.yview()[0]
        for w in self.lrows.winfo_children():
            w.destroy()
        for t in self.shown:
            self._task_row(t)
        if not self.shown:
            tx = "찾는 과업이 없습니다." if self.find.get().strip() or self.mine.get() else "진행하는 과업이 없습니다." if self.tasks else \
                "우리 팀 과업이 없습니다.\n담당자에 우리 팀 사람을 넣으면 나옵니다." if self.store.tasks(hidden=True) else "과업이 없습니다.\n[＋ 과업 추가] 로 시작하세요."
            tk.Label(self.lrows, text=tx, bg=LEFT, fg=TH.MUTED, font=TH.FONT_M, justify="left").pack(anchor="w", padx=10, pady=14)
        self.end_btn = None
        if old:
            self.end_btn = _link(self.lrows, f"끝난 과업 {'숨기기' if self.ended else '보기'} ({len(old)})", self.toggle_ended)
            self.end_btn.pack(anchor="w", padx=2, pady=(8, 4))
        _wheel(self.lcv, self.lrows)
        self.lrows.update_idletasks()
        self.lcv.yview_moveto(y)
        self._detail(self._sel_task())

    def _task_row(self, t):
        on = t["id"] == self.cur
        bg = TH.SEL_BG if on else LEFT
        short, _long, col = self._due(t)
        f = tk.Frame(self.lrows, bg=bg, cursor="hand2")
        f.pack(fill="x", pady=1)
        tk.Label(f, text=short, bg=bg, fg=col, font=TH.FONT_B).pack(side="right", padx=(6, 12))
        tk.Label(f, text=t["name"], bg=bg, fg=TH.MUTED if self._is_ended(t) else TH.INK, font=F_NAME, anchor="w", justify="left",
                 wraplength=LEFT_W - 130).pack(side="left", fill="x", expand=True, padx=(12, 0), pady=11)
        for w in (f, *f.winfo_children()):
            w.bind("<Button-1>", lambda e, k=t["id"]: self.pick(k))
            w.bind("<Double-Button-1>", lambda e, t=t: self.edit_task(t))
            if not on:
                w.bind("<Enter>", lambda e, f=f: self._tint(f, TH.HOVER))
                w.bind("<Leave>", lambda e, f=f: self._tint(f, LEFT))

    @staticmethod
    def _tint(f, bg):
        for w in (f, *f.winfo_children()):
            w.config(bg=bg)

    def pick(self, tid):
        if tid != self.cur:
            self.cur = tid
            self._draw()

    def toggle_ended(self):
        self.ended = not self.ended
        self._draw()

    def _detail(self, t):
        """오른쪽: 과업 이름 · 단추 / 준공 · 작업자 · 받은 파일 / 건물 [접속]"""
        g = self.pane
        for w in g.winfo_children():
            w.destroy()
        if t is None:
            return
        h = tk.Frame(g, bg=CARD)
        h.pack(fill="x")
        b = tk.Frame(h, bg=CARD)
        b.pack(side="right", anchor="n", padx=(16, 0))
        _btn(b, "보내기", lambda: self.tf_send(False)).pack(side="left")
        _btn(b, "수정", lambda: self.edit_task(t)).pack(side="left", padx=6)
        if self._is_ended(t):
            self.state_btn = _btn(b, "다시 진행", lambda: self.reopen(t))
        else:
            self.state_btn = _btn(b, "끝내기 ▾", lambda: self._end_menu(t))
        self.state_btn.pack(side="left", padx=(0, 6))
        _btn(b, "삭제", lambda: self.del_dialog(t)).pack(side="left")
        nm = tk.Label(h, text=t["name"], bg=CARD, fg=TH.INK, font=F_TITLE, anchor="nw", justify="left")
        nm.pack(side="left", fill="x", expand=True)
        nm.bind("<Configure>", lambda e: nm.config(wraplength=max(e.width - 4, 100)))
        tk.Frame(g, bg=TH.LINE, height=1).pack(fill="x", pady=(18, 14))
        info = tk.Frame(g, bg=CARD)
        info.pack(fill="x")
        _s, left, col = self._due(t)
        a, z = (BS.norm_date(t.get(k)).replace("-", ".") for k in ("start", "due"))
        for ko, tx, fg in (("준공마감", left, col), ("준공 기간", f"{a} ~ {z}".strip() if a or z else "기간을 넣지 않음", TH.INK),
                           ("작업자", BS.workers_text(self._workers(t), 3) or "없음", TH.INK)):
            c = tk.Frame(info, bg=CARD)
            c.pack(side="left", anchor="n", padx=(0, 40))
            tk.Label(c, text=ko, bg=CARD, fg=TH.MUTED, font=TH.FONT).pack(anchor="w")
            tk.Label(c, text=tx, bg=CARD, fg=fg, font=(TH.FAM, 11, "bold")).pack(anchor="w", pady=(2, 0))
        if self.rx.get(t["uid"]):
            c = tk.Frame(info, bg=CARD)
            c.pack(side="left", anchor="n")
            tk.Label(c, text="받은 파일", bg=CARD, fg=TH.MUTED, font=TH.FONT).pack(anchor="w")
            self.tf_cell(c, t, CARD).pack(anchor="w", pady=(4, 0))
        tk.Frame(g, bg=TH.LINE, height=1).pack(fill="x", pady=(14, 18))
        ps = [p for p in self.projs if p["task_id"] == t["id"]]
        tk.Label(g, text=f"건물 {len(ps)}동" if ps else "건물이 없습니다", bg=CARD, fg=TH.INK, font=(TH.FAM, 11, "bold")).pack(anchor="w", pady=(0, 8))
        wrap = tk.Frame(g, bg=CARD)
        wrap.pack(fill="both", expand=True)
        cv, box = _scrolled(wrap, CARD)
        for p in ps:
            self._build_row(box, t, p)
        add = tk.Button(box, text="＋ 건물 추가", bg=TH.SOFT, fg=TH.ACCENT_D, activebackground=TH.HOVER, activeforeground=TH.ACCENT_D, relief="flat", bd=0,
                        highlightthickness=1, highlightbackground=TH.LINE, font=TH.FONT_M, pady=10, cursor="hand2", command=lambda: self.add_project(t))
        add.pack(fill="x", pady=(0, 6))
        _wheel(cv, box)

    def _build_row(self, box, t, p):
        s = self.psum[p["id"]]
        f = tk.Frame(box, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        f.pack(fill="x", pady=(0, 8))
        for k, (w, wt) in enumerate(((160, 1), (150, 0), (140, 0), (0, 0), (0, 0), (0, 0))):
            f.grid_columnconfigure(k, minsize=w, weight=wt)
        nm = tk.Label(f, text=p["name"], bg=CARD, fg=TH.INK, font=F_BUILD, anchor="w", justify="left", width=1)
        nm.grid(row=0, column=0, sticky="ew", padx=(16, 10), pady=14)
        nm.bind("<Configure>", lambda e: nm.config(wraplength=max(e.width - 4, 60)))
        tk.Label(f, text=BS.workers_text(s["workers"], 2) or "작업자 없음", bg=CARD, fg=TH.MUTED, font=TH.FONT_M, anchor="w").grid(row=0, column=1, sticky="w", padx=(0, 12))
        last = _md(s["worked"])
        tk.Label(f, text=f"마지막 작업 {last}" if last else "작업 기록 없음", bg=CARD, fg=TH.MUTED, font=TH.FONT_M, anchor="w").grid(row=0, column=2, sticky="w")
        _link(f, "수정", lambda: self.edit_project(p)).grid(row=0, column=3, padx=6)
        _btn(f, "접속", lambda: self.open_project(t, p), main=True, pad=18).grid(row=0, column=4, padx=(0, 6))
        _btn(f, "보고서", lambda: self.open_report(t, p)).grid(row=0, column=5, padx=(0, 14))

    # ------------------------------------------------------------------ 동작
    def _end_menu(self, t):
        m = tk.Menu(self.root, tearoff=0, font=TH.FONT_M)
        for k in ENDED:
            m.add_command(label=f"{k}로 바꾸기", command=lambda k=k: self._set_state(t, k))
        b = self.state_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def reopen(self, t):
        """[다시 진행] — 건물이 모두 완료라 저절로 완료가 되는 과업은 '진행중'으로 정해 둠"""
        auto = BS.task_state(dict(t, state=""), self._sums(t))
        self._set_state(t, "진행중" if auto in ENDED else "")

    def _set_state(self, t, k):
        self.store.update_task(t["id"], state=k)
        self.changed()

    def _task_form(self, title, t=None):
        """과업 칸 → {name, start, due} 또는 None (날짜가 틀리면 다시)"""
        t = t or {}
        val = [t.get("name") or "", t.get("start") or "", t.get("due") or ""]
        while True:
            d = _Form(self.root, title, list(zip(("과업 이름", "준공시작 (YYYY-MM-DD)", "준공마감 (YYYY-MM-DD)"), val)))
            if not d.result or not d.result[0].strip():
                return None
            val = [x.strip() for x in d.result]
            dt = [BS.norm_date(x) for x in val[1:]]
            if any(v and not n for v, n in zip(val[1:], dt)):
                messagebox.showwarning(title, "날짜를 2026-12-31 처럼 넣어 주세요.", parent=self.root)
            elif all(dt) and dt[0] > dt[1]:
                messagebox.showwarning(title, "준공마감이 준공시작보다 빠릅니다.", parent=self.root)
            else:
                return {"name": val[0], "start": dt[0], "due": dt[1]}

    def add_task(self):
        v = self._task_form("과업 추가")
        if v:
            tid = self.store.add_task(**v)
            self.mine.set(False)
            self.find.set("")                  # 찾기를 비우면 목록을 다시 그리므로, 고르기는 그 뒤에
            self.cur = tid
            self.changed()

    def edit_task(self, t):
        v = self._task_form("과업 수정", t)
        if v:
            self.store.update_task(t["id"], **v)
            self.changed()

    def del_task(self, t):
        n = sum(1 for p in self.projs if p["task_id"] == t["id"])
        org = self.store.company()["org"]
        if messagebox.askyesno("과업 삭제", f"과업 '{t['name']}' (건물 {n}동)을 목록에서 지울까요?\n"
                                         "(CAD Analysis 도면 DB 는 지우지 않습니다)\n" + (f"{org} 모든 사람의 과업 목록과 " if org else "") + "어플 과업 목록에서도 지워집니다 "
                                         "(어플에서 조사한 것이 있으면 그 기기에는 남음).", parent=self.root):
            self.store.delete_task(t["id"])
            self.changed()

    def add_project(self, t):
        d = _Form(self.root, f"건물 추가 — {t['name']}", [("건물(시설) 이름", ""),
                                                          ("작업인원 (쉼표로)", self.user)])
        if d.result and d.result[0].strip():
            self.store.add_project(t["id"], d.result[0].strip(), d.result[1].strip())
            self.changed()

    def edit_project(self, p):
        d = _Form(self.root, "건물 수정", [("건물 이름", p["name"]), ("작업인원 (쉼표로)", p.get("members") or "")])
        if d.result and d.result[0].strip():
            self.store.update_project(p["id"], name=d.result[0].strip(), members=d.result[1].strip())
            self.changed()

    def del_dialog(self, t):
        """과업 줄 [삭제] — 과업 안 건물 고르기 (또는 과업 통째로)"""
        ps = [p for p in self.projs if p["task_id"] == t["id"]]
        w = tk.Toplevel(self.root)
        w.title(f"삭제 — {t['name']}")
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=12)
        f.pack()
        ttk.Label(f, text="지울 건물을 고르세요 (여러 개: Ctrl+클릭)").pack(anchor="w")
        lb = tk.Listbox(f, selectmode="extended", width=40, height=min(12, max(4, len(ps))), font=TH.FONT_M)
        lb.pack(fill="x", pady=6)
        for p in ps:
            lb.insert("end", p["name"])
        b = ttk.Frame(f)
        b.pack(fill="x")

        def del_sel():
            sel = [ps[i] for i in lb.curselection()]
            if sel and messagebox.askyesno("건물 삭제", "지울까요?\n" + "\n".join(p["name"] for p in sel)
                                           + "\n(CAD Analysis 도면 DB 는 지우지 않습니다)", parent=w):
                for p in sel:
                    self.store.delete_project(p["id"])
                w.destroy()
                self.changed()

        def del_task():
            w.destroy()
            self.del_task(t)
        ttk.Button(b, text="선택 건물 삭제", command=del_sel).pack(side="left")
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
        from cad_analysis.survey.bdoi_app import open_project
        app = open_project(self.root, self.store, t, p, self.user, on_close=lambda pid=p["id"]: self._closed(pid))
        if app is not None:
            self.wins[p["id"]] = app
            if self.user not in [x.strip() for x in (p.get("members") or "").split(",")]:
                mem = ", ".join([x for x in [x.strip() for x in (p.get("members") or "").split(",")] if x] + [self.user])
                self.store.update_project(p["id"], members=mem)
            self.changed()

    def open_report(self, t, p):
        """[보고서] — 장별 파일 · 상태 · 검사 (safety_report/). 건물마다 창 하나"""
        d = self.reports.get(p["id"])
        if d is not None and d.alive():
            d.again()
            return
        try:
            from safety_report.app import open_report
            self.reports[p["id"]] = open_report(self.root, self.store.folder, t["name"], p, self.user)
        except Exception as e:  # noqa: BLE001 — 패키지가 없거나 창을 못 띄워도 과업 화면은 그대로
            messagebox.showerror("보고서", f"보고서 창을 열지 못했습니다.\n({e})", parent=self.root)

    # ------------------------------------------------------------------ 보고서 알림 (참여 요청 · 메모 알림)
    def _news_loop(self):
        """20초마다 공유 폴더에서 나에게 온 알림을 봄 (폴더가 느려도 화면이 멈추지 않게 뒤에서)"""
        if not self._alive:
            return
        box, folder = [], self.store.folder

        def work():
            try:
                from safety_report import share
                box.append(share.news(folder, share.me(self.user)))
            except Exception:  # noqa: BLE001 — 폴더가 끊겼거나 패키지가 없으면 다음에
                box.append(None)

        def done():
            if not self._alive:
                return
            if not box:
                self.root.after(300, done)
                return
            if box[0] is not None:
                self._set_news(box[0])
            self.root.after(NEWS_MS, self._news_loop)
        threading.Thread(target=work, daemon=True).start()
        self.root.after(300, done)

    def _set_news(self, news):
        self.news = news
        new = [n for n in news if n["id"] not in self._popped]
        self._popped.update(n["id"] for n in new)
        if new:                                # 보고서 창이 열려 있으면 그 창이 먼저 띄울 틈을 줌
            self.root.after(9000 if any(d.alive() for d in self.reports.values()) else 0, lambda: self.pop_news(new))
        if news:
            self.news_btn.config(text=f"보고서 알림 {len(news)}")
            self.news_btn.pack(side="right", padx=4, pady=10)
        else:
            self.news_btn.pack_forget()

    def pop_news(self, L):
        """화면 위 가운데에 잠깐 뜨는 알림.  12초 뒤 사라지고, 안 본 것은 위쪽 [보고서 알림]에 남음"""
        from safety_report import share
        here = {n["id"] for n in self.news}
        L = [n for n in L if n["id"] in here and n["id"] not in share.SHOWN]
        if not L or not self._alive:
            return
        if self._pop is not None:
            self._pop.destroy()
        w = self._pop = tk.Toplevel(self.root, bg=TH.ACCENT)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        f = tk.Frame(w, bg=CARD)
        f.pack(fill="both", expand=True, padx=(5, 1), pady=1)
        for n in L[:3]:
            what = {"edit": {"put": "파일을 넣었습니다", "list": "장 목록을 바꿨습니다"}.get(n.get("ref"), "수정했습니다"), "talk": "알림을 남겼습니다", "ask": "함께 만들자고 요청했습니다"}.get(n["kind"], "대신 수정합니다")
            tk.Label(f, text=(f"{n['part']} · " if n.get("part") else "") + f"{n['who']} 님이 {what}", bg=CARD, fg=TH.INK, font=TH.FONT_B, anchor="w", justify="left", wraplength=480).pack(fill="x", padx=14, pady=(10, 0))
            tk.Label(f, text=f"{n['building']} · {n['text'][:120]}", bg=CARD, fg=TH.MUTED, font=TH.FONT, anchor="w", justify="left", wraplength=480).pack(fill="x", padx=14)
        b = tk.Frame(f, bg=CARD)
        b.pack(fill="x", padx=10, pady=8)

        def off():
            if self._pop is w:
                self._pop = None
            if w.winfo_exists():
                w.destroy()

        def go():
            off()
            self.show_news()
        _btn(b, "닫기", off).pack(side="right", padx=4)
        _btn(b, "알림 보기", go, main=True).pack(side="right", padx=4)
        if len(L) > 3:
            tk.Label(b, text=f"외 {len(L) - 3}건", bg=CARD, fg=TH.MUTED, font=TH.FONT).pack(side="left", padx=4)
        w.update_idletasks()
        w.geometry(f"520x{w.winfo_reqheight()}+{(w.winfo_screenwidth() - 520) // 2}+14")
        w.deiconify()
        w.after(12000, off)
        return w

    def show_news(self):
        """알림 목록: [보고서 열기] · [확인]"""
        from safety_report import share
        w = tk.Toplevel(self.root, bg=CARD)
        w.title("보고서 알림")
        w.transient(self.root)
        w.geometry(f"560x420+{self.root.winfo_rootx() + 380}+{self.root.winfo_rooty() + 70}")
        cv, box = _scrolled(w, CARD)
        for n in self.news:
            f = tk.Frame(box, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
            f.pack(fill="x", padx=12, pady=(10, 0))
            tk.Label(f, text=f"{n['who']} 님 · {n['at'][5:]} · {n['building']}" + (f" · {n['part']}" if n.get("part") else ""), bg=CARD, fg=TH.MUTED, font=TH.FONT, anchor="w", justify="left", wraplength=500).pack(fill="x", padx=12, pady=(8, 2))
            tk.Label(f, text=n["text"], bg=CARD, fg=TH.INK, font=TH.FONT_M, anchor="w", justify="left", wraplength=500).pack(fill="x", padx=12)
            b = tk.Frame(f, bg=CARD)
            b.pack(anchor="e", padx=8, pady=8)

            def ok(n=n, f=f):
                share.seen(self.store.folder, share.me(self.user), n["id"])
                self._set_news([x for x in self.news if x["id"] != n["id"]])
                f.destroy()
                if not self.news:
                    w.destroy()

            def go(n=n):
                p = next((p for p in self.projs if p["uid"] == n["uid"]), None)
                t = p and next((t for t in self.tasks if t["id"] == p["task_id"]), None)
                if t:
                    self.open_report(t, p)
                else:
                    messagebox.showinfo("보고서 알림", f"내 과업 목록에 '{n['task']}' 과업이 없습니다. 과업의 담당자에 나를 넣어 달라고 하거나 [새로고침]을 눌러 주세요.", parent=w)
            _btn(b, "보고서 열기", go, main=True).pack(side="left", padx=4)
            _btn(b, "확인", ok).pack(side="left", padx=4)
        _wheel(cv, box)
        return w

    def _closed(self, pid):
        self.wins.pop(pid, None)
        try:
            self.changed()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 어플과 과업 공유 (task_share.py)
    def changed(self):
        """과업 · 프로젝트를 바꾼 뒤: 다시 그리고 어플에도 보냄"""
        self.refresh()
        self.share()

    def reload(self):
        self.refresh()
        self.share()

    def _share_loop(self):
        if self._alive:
            self.share()
            self.root.after(SHARE_MS, self._share_loop)

    def share(self):
        if self._sh_run:
            self._sh_again = True
            return
        self._sh_run, self._sh_again, self._sh_done = True, False, None
        store = self.store

        def work():
            try:
                n = TS.sync_account(store)
                co = store.company()
                res = (f"☁ {co['org'] + ' · 어플' if co['org'] else '어플'}과 과업 공유 · {BS.now()[11:16]}" + (" · 회사 확인 대기" if co["wait"] else ""), n)
            except TS.NotReady as e:
                res = (f"☁ {e}", 0)
            except Exception as e:  # noqa: BLE001  — 공유가 안 돼도 PC 과업 관리는 그대로
                res = (f"☁ 과업 공유 안 됨 ({type(e).__name__}: {e})"[:90], 0)
            self._sh_done = res
        threading.Thread(target=work, daemon=True).start()
        self.root.after(150, self._share_wait)

    def _share_wait(self):
        if not self._alive:
            return
        if self._sh_done is None:
            self.root.after(150, self._share_wait)
            return
        txt, n = self._sh_done
        self._sh_run = False
        self.share_lb.config(text=txt)
        if n:
            self.refresh()
        if self._sh_again:
            self.share()

    def settings(self):
        cur = self.store.folder
        v = filedialog.askdirectory(parent=self.root, title="BDOI 데이터 폴더 (팀 공유 폴더로 바꾸면 같은 과업 현황을 같이 봄)",
                                    initialdir=cur)
        if not v:
            return
        self.cfg["bdoi_dir"] = v
        S.save(self.cfg)
        self.store = BS.Store(v)
        self.store.acct = TS.account()
        self.changed()

    def close(self):
        for w in list(self.wins.values()):
            try:
                if not w._confirm_discard():
                    return
                w.root.destroy()
            except tk.TclError:
                pass
        for d in self.reports.values():
            if d.alive():
                d.close()
        self._alive = False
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
