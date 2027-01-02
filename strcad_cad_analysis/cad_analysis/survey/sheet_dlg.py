"""어플처럼 한 장씩 넘어가는 작은 창 (검측점 놓기 · 균열 추가 · 장비조사 입력 …) 과 그 안에서 같이 쓰는 버튼 · 칩"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH

BG = TH.PANEL
ORANGE, ORANGE_BG = "#c2410c", "#fff7ed"          # 빠진 번호 (어플과 같은 주황)


class Sheet(tk.Toplevel):
    """draw(창) 을 부를 때마다 내용을 새로 그리는 창. Esc · ✕ = on_cancel 부르고 닫기"""

    def __init__(self, app, title, draw, on_cancel=None, width=460, grab=True, at=None):
        super().__init__(app.root)
        self._at, self.shown = at, False
        self.app, self._draw, self.on_cancel, self.wd = app, draw, on_cancel, width
        self.title(title)
        self.configure(bg=BG)
        self.transient(app.root)
        self.resizable(False, False)
        self.foot = tk.Frame(self, bg=BG, padx=14, pady=10)          # 아래 버튼줄은 내용이 길어도 늘 보이게
        self.foot.pack(side="bottom", fill="x")
        self.cvs = tk.Canvas(self, bg=BG, highlightthickness=0, width=width)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.cvs.yview)
        self.cvs.configure(yscrollcommand=self.bar.set)
        self.cvs.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cvs, bg=BG, padx=14, pady=10)
        self._win = self.cvs.create_window(0, 0, window=self.body, anchor="nw", width=width)
        self.body.bind("<Configure>", self._fit)             # 좁은 칸의 긴 글이 두 줄이 되면 높이도 다시
        for s in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(s, self._wheel)
        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.withdraw()
        self.render()
        self._place()
        self.deiconify()
        self.shown = True
        if grab:
            self._grab()
        self.focus_set()

    def _grab(self, n=20):
        """이 창을 닫기 전에는 뒤 화면을 못 누르게 (창이 화면에 뜰 때까지 잠깐씩 다시)"""
        try:
            self.grab_set()
        except tk.TclError:
            if n and self.winfo_exists():
                self.after(50, lambda: self._grab(n - 1))

    def render(self):
        """내용을 새로 그림 (굴린 자리는 그대로)"""
        y = self.cvs.yview()[0]
        for w in (*self.body.winfo_children(), *self.foot.winfo_children()):
            w.destroy()
        self._draw(self)
        self.update_idletasks()
        self._fit()
        self.cvs.yview_moveto(y)

    def _fit(self, _e=None):
        """창 높이를 내용에 맞춤 — 화면보다 길면 굴림 막대, 길어져도 화면 안에"""
        h = self.body.winfo_reqheight()
        mx = int(self.winfo_screenheight() * 0.78)
        self.cvs.configure(height=min(h, mx), scrollregion=(0, 0, self.wd, h))
        if h > mx:
            self.bar.pack(side="right", fill="y")
        else:
            self.bar.pack_forget()
        if self.shown:
            self._place()

    def _wheel(self, e):
        if self.body.winfo_reqheight() > self.cvs.winfo_height():
            self.cvs.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or e.num == 4) else 1, "units")

    def _place(self):
        """마우스 가까이 — 화면 밖으로 나가지 않게"""
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        if self._at is None:
            self._at = (self.winfo_pointerx() + 20, self.winfo_pointery() - 60)
        x, y = (self.winfo_x(), self.winfo_y()) if self.shown else self._at      # 옮겨 놓은 창은 그 자리
        x = max(0, min(x, self.winfo_screenwidth() - w - 10))
        y = max(0, min(y, self.winfo_screenheight() - h - 60))
        self.geometry(f"+{x}+{y}")

    def close(self):
        if self.winfo_exists():
            self.grab_release()
            self.destroy()

    def cancel(self):
        self.close()
        if self.on_cancel:
            self.on_cancel()

    # ---- 버튼줄
    def left(self, text, cmd, **k):
        return self._foot(text, cmd, "left", **k)

    def right(self, text, cmd, **k):
        return self._foot(text, cmd, "right", **k)

    def _foot(self, text, cmd, side, main=False, danger=False):
        b = ttk.Button(self.foot, text=text, command=cmd, style="Accent.TButton" if main else "Danger.TButton" if danger else "TButton")
        b.pack(side=side, padx=3)
        return b

    def head(self, text, warn=False):
        tk.Label(self.body, text=text, bg=BG, fg=TH.NG if warn else TH.INK, font=(TH.FAM, 13, "bold"), anchor="w", justify="left",
                 wraplength=self.wd - 30).pack(fill="x", pady=(0, 6))

    def note(self, text, warn=False):
        tk.Label(self.body, text=text, bg=BG, fg=TH.NG if warn else TH.MUTED, font=TH.FONT, anchor="w", justify="left",
                 wraplength=self.wd - 30).pack(fill="x", pady=(2, 4))


def pick(parent, text, cmd, on=False, sub="", color=None, main=False, size=11, warn=False, **k):
    """누르는 칸 — 큰 글자 + 작은 설명"""
    bg = TH.ACCENT if main else TH.SEL_BG if on else ORANGE_BG if warn else TH.CHIP
    fg = "white" if main else TH.SEL_INK if on else ORANGE if warn else (color or TH.INK)
    b = tk.Button(parent, text=text + (f"\n{sub}" if sub else ""), command=cmd, bg=bg, fg=fg, relief="flat", bd=0, cursor="hand2",
                  activebackground=TH.ACCENT_D if main else TH.SEL_BG, activeforeground="white" if main else TH.SEL_INK, highlightthickness=1,
                  highlightbackground=TH.SEL_LINE if on else "#fdba74" if warn else TH.LINE, font=(TH.FAM, size, "bold" if on or main or sub else "normal"),
                  padx=6, pady=6, **k)
    b.bind("<Configure>", lambda e: b.configure(wraplength=max(40, e.width - 14)))      # 좁은 칸에서는 줄을 바꿔 다 보이게
    return b


def cells(parent, items, cols=3):
    """[(글자, 설명, 명령, {옵션})] → 격자"""
    g = tk.Frame(parent, bg=parent["bg"])
    for c in range(cols):
        g.columnconfigure(c, weight=1, uniform="c")
    for i, (t, sub, cmd, o) in enumerate(items):
        pick(g, t, cmd, sub=sub, **o).grid(row=i // cols, column=i % cols, sticky="nsew", padx=3, pady=3, ipady=4)
    return g


def entry(parent, value, on_type, width=10, font=11, justify="center"):
    """칠 때마다 on_type(글자) 를 부르는 입력 칸 (창이 바뀌어도 친 값이 남게)"""
    v = tk.StringVar(master=parent, value="" if value is None else str(value))
    e = tk.Entry(parent, textvariable=v, width=width, font=(TH.FAM, font), justify=justify, relief="flat", bg=TH.PANEL, fg=TH.INK,
                 highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT)
    e.var = v
    v.trace_add("write", lambda *_a: on_type(v.get().strip()))
    return e


def ask_text(app, title, on_ok, value="", hint="", check=None):
    """한 줄 묻기 — check(글자) 가 글을 돌려주면 그 까닭을 보이고 닫지 않음"""
    st = {"v": value, "why": ""}

    def draw(s):
        s.head(title)
        if hint:
            s.note(hint)
        e = entry(s.body, st["v"], lambda t: st.update(v=t), width=30, justify="left")
        e.pack(fill="x", ipady=5)
        e.bind("<Return>", lambda ev: ok())
        if st["why"]:
            s.note(st["why"], warn=True)
        s.right("확인", ok, main=True)
        s.right("취소", s.cancel)
        s.entry = e
        s.after(60, lambda: e.winfo_exists() and (e.focus_set(), e.select_range(0, "end")))

    def ok():
        why = check(st["v"]) if check else ""
        if why:
            st["why"] = why
            sh.render()
            return
        sh.close()
        on_ok(st["v"])
    sh = Sheet(app, title, draw, width=380)
    sh.ok = ok
    return sh


def choose(app, title, text, options, cancel="취소"):
    """고를 때까지 기다림 → 고른 값 (취소 = None). options = [(글자, 설명, 값)]"""
    got = {"v": None}

    def draw(s):
        s.head(title)
        if text:
            s.note(text)
        for i, (t, sub, v) in enumerate(options):
            pick(s.body, t, lambda v=v: (got.update(v=v), s.close()), sub=sub, main=i == 0).pack(fill="x", pady=3)
        s.right(cancel, s.cancel)
    sh = Sheet(app, title, draw, width=420)
    app.root.wait_window(sh)
    return got["v"]
