# -*- coding: utf-8 -*-
"""로컬 AI 설치 창 (런처) — 모델 목록에서 고르면 실행기와 모델을 받아 설치까지 함

프로그램을 설치하고 처음 로그인하면 한 번 저절로 뜨고(first), 그 뒤에는 런처 맨 아래 [로컬 AI] 로 엶(show).  창을 닫아도 받기는 이어짐
"""
import tkinter as tk
from tkinter import messagebox, ttk

from cad_analysis import theme as TH
from ui_bg import bg

import local_ai as LA

F, SMALL, BOLD = (TH.FAM, 10), (TH.FAM, 9), (TH.FAM, 11, "bold")
FIT = {"good": ("이 PC에 무난함", "#1f7a45"), "slow": ("되지만 느림", "#8a5a00"), "no": ("메모리가 모자람", "#9b1c10")}


def progress():
    """받는 중이면 '로컬 AI 받는 중 34%', 아니면 '로컬 AI' (런처 맨 아래 글)"""
    J = LA.JOB.view()
    if not J.get("on"):
        return "로컬 AI"
    return "로컬 AI 받는 중" + (f" {J['got'] * 100 // J['all']}%" if J["all"] and J["got"] else "")


class LocalAI(tk.Toplevel):
    one = None

    def __init__(self, parent, first=False):
        super().__init__(parent)
        LocalAI.one = self
        TH.ensure(self)
        self.title("StrCAD - 로컬 AI")
        self.configure(bg=TH.SURFACE)
        self.resizable(False, False)
        try:
            TH.set_icon(self)
        except Exception:  # noqa: BLE001
            pass
        self.first, self.got, self.job, self.why, self.old = first, [], None, "", None
        self.box = tk.Frame(self, bg=TH.SURFACE)
        self.box.pack(fill="both", expand=True, padx=22, pady=18)
        self.look()
        self.tick()
        self.update_idletasks()
        x, y = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2, parent.winfo_rooty() + 40
        self.geometry(f"+{max(x, 0)}+{max(min(y, self.winfo_screenheight() - self.winfo_reqheight() - 80), 0)}")

    # ---------------------------------------------- 그리기
    def _say(self, t, font=F, fg=None, pad=(0, 0), parent=None):
        w = tk.Label(parent or self.box, text=t, font=font, bg=TH.SURFACE, fg=fg or TH.INK, justify="left", anchor="w", wraplength=600)
        w.pack(fill="x", pady=pad)
        return w

    def draw(self):
        for w in self.box.winfo_children():
            w.destroy()
        J, s, best = LA.JOB.view(), LA.spec(), LA.best(LA.spec())
        self._say("이 PC에서 도는 AI를 설치할까요?" if self.first else "로컬 AI", (TH.FAM, 14, "bold"))
        self._say("보고서가 밖으로 나가지 않는 무료 AI입니다. 정기점검의 [AI와 작업]에서 씁니다. Claude나 ChatGPT보다 서툴러서 문구 다듬기에 알맞고, 꼭 설치하지 않아도 됩니다.", pad=(6, 2))
        self._say(f"이 PC: 메모리 {s['ram']}GB, " + (f"그래픽 메모리 {s['vram']}GB" if s["vram"] > 1 else "따로 단 그래픽카드 없음") + f", 빈자리 {s['disk']}GB", SMALL, TH.MUTED, (0, 8))
        if J.get("on"):
            self.step = self._say("", BOLD, pad=(10, 4))
            self.bar = ttk.Progressbar(self.box, length=600)
            self.bar.pack(fill="x")
            self.num = self._say("", SMALL, TH.MUTED, (4, 8))
            self._say("이 창은 닫아도 됩니다. StrCAD를 끄면 멈추고, 다음에 다시 누르면 받은 데서 이어집니다.", SMALL)
            r = self._row()
            ttk.Button(r, text="그만두기", command=LA.JOB.stop).pack(side="left")
            ttk.Button(r, text="창 닫기", command=self.destroy).pack(side="right")
            return
        if J.get("done"):
            self._say(f"{LA.model(J['model'])['n']} 설치가 끝났습니다. 정기점검 보고서의 [AI와 작업]에서 연결을 '로컬 AI'로 고르면 됩니다.", BOLD, "#1f7a45", (4, 6))
        if J.get("err") or self.why:
            self._say(J.get("err") or self.why, F, "#9b1c10", (4, 6))
        for m in LA.MODELS:
            t, c = FIT[LA.fit(m, s)]
            b = tk.Frame(self.box, bg=TH.SURFACE, highlightthickness=1, highlightbackground=TH.LINE)
            b.pack(fill="x", pady=4)
            r = tk.Frame(b, bg=TH.SURFACE)
            r.pack(side="right", padx=12)
            if m["id"] in self.got:
                tk.Label(r, text="설치됨", font=SMALL, bg=TH.SURFACE, fg="#1f7a45").pack()
                ttk.Button(r, text="지우기", command=lambda m=m: self.drop(m)).pack(pady=(4, 0))
            else:
                ttk.Button(r, text="받아서 설치", style="Accent.TButton" if m["id"] == best else "TButton", command=lambda m=m: self.pull(m)).pack()
            i = tk.Frame(b, bg=TH.SURFACE)
            i.pack(side="left", fill="x", expand=True, padx=12, pady=9)
            h = tk.Frame(i, bg=TH.SURFACE)
            h.pack(fill="x")
            tk.Label(h, text=m["n"] + ("  (권함)" if m["id"] == best else ""), font=BOLD, bg=TH.SURFACE, fg=TH.INK).pack(side="left")
            tk.Label(h, text=t, font=SMALL, bg=TH.SURFACE, fg=c).pack(side="left", padx=10)
            for x, fg in ((m["t"], TH.INK), (f"{m['gb']}GB · {m['by']} · 그래픽 메모리 {m['vram']}GB 이상, 없으면 메모리 {m['ram']}GB 이상", TH.MUTED)):
                tk.Label(i, text=x, font=SMALL, bg=TH.SURFACE, fg=fg, justify="left", anchor="w", wraplength=440).pack(fill="x")
        self._say("모델을 켜 주는 무료 프로그램 Ollama도 함께 설치합니다(처음 한 번 약 2GB 더 받음). 윈도우를 켤 때 같이 켜지며, 윈도우 설정의 앱 목록에서 지울 수 있습니다.", SMALL, TH.MUTED, (8, 0))
        r = self._row()
        if self.first and not J.get("done"):
            tk.Label(r, text="나중에 하려면 첫 화면 맨 아래의 [로컬 AI]를 누르세요.", font=SMALL, bg=TH.SURFACE, fg=TH.MUTED).pack(side="left")
        ttk.Button(r, text="나중에" if self.first and not J.get("done") else "닫기", command=self.destroy).pack(side="right")

    def _row(self):
        r = tk.Frame(self.box, bg=TH.SURFACE)
        r.pack(fill="x", pady=(12, 0))
        return r

    # ---------------------------------------------- 하는 일
    def look(self):
        """받아 둔 모델 알아보기 (뒤에서)"""
        def done(got, err):
            self.got, self.why = got or [], str(err) if err else ""
            self.old = None
        bg(self, lambda: LA.have() if LA.ready() else [], done)

    def pull(self, m):
        if LA.fit(m, LA.spec()) == "no" and not messagebox.askyesno("로컬 AI", f"이 PC에는 {m['n']}을(를) 돌릴 메모리가 모자라 켜지지 않거나 아주 느릴 수 있습니다. 그래도 받을까요?", parent=self):
            return
        LA.JOB.start(m["id"])

    def drop(self, m):
        if messagebox.askyesno("로컬 AI", f"{m['n']}을(를) 이 PC에서 지울까요? 다시 쓰려면 새로 받아야 합니다.", parent=self):
            LA.JOB.clear()
            bg(self, lambda: LA.drop(m["id"]), lambda _, err: (messagebox.showwarning("로컬 AI", str(err), parent=self) if err else None, self.look()))

    def tick(self):
        J = LA.JOB.view()
        k = (J.get("on"), J.get("done"), J.get("err"), tuple(self.got), self.why)
        if k != self.old:
            if self.old and self.old[0] and not J.get("on"):
                self.look()
            self.old = k
            self.draw()
        if J.get("on"):
            on = bool(J["all"] and J["got"])
            self.step.config(text=J["step"])
            self.bar.config(value=J["got"] / J["all"] * 100 if on else 0)
            self.num.config(text=f"{J['got'] / 1e9:.1f}GB / {J['all'] / 1e9:.1f}GB" if on else "잠시 기다려 주세요")
        self.job = self.after(300, self.tick)

    def destroy(self):
        if self.job:
            self.after_cancel(self.job)
        super().destroy()


def show(parent, first=False):
    w = LocalAI.one
    if w is not None and w.winfo_exists():
        w.deiconify()
        w.lift()
        w.focus_force()
        return w
    return LocalAI(parent, first)


def first(parent):
    """설치하고 처음 한 번만"""
    if LA.load().get("asked"):
        return None
    LA.save(asked=True)
    return show(parent, True)
