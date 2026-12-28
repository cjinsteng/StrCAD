# -*- coding: utf-8 -*-
"""창(Host)이 떠 있는 동안의 작은 안내 창.  화면 창을 닫으면 같이 닫힘

Door(부모, Host, 제목, on_module)      on_module(id, data) = 화면이 다른 모듈을 열어 달라고 할 때 (Tk 쪽에서 불림)
"""
import os
import queue
import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH

from .host import KEEP, front, open_window

F = (TH.FAM, 10)


class Door:
    def __init__(self, parent, host, title, on_module=None):
        self.host, self.on_module = host, on_module
        self.root = w = tk.Toplevel(parent) if parent is not None else tk.Tk()
        TH.ensure(w)
        w.title(f"StrCAD - {title}")
        w.geometry("460x190")
        w.resizable(False, False)
        w.configure(bg=TH.SURFACE)
        try:
            TH.set_icon(w)
        except Exception:  # noqa: BLE001
            pass
        self.msg = tk.Label(w, bg=TH.SURFACE, fg=TH.INK, font=F, justify="center", wraplength=420)
        self.msg.pack(expand=True, padx=16, pady=(18, 8))
        r = tk.Frame(w, bg=TH.SURFACE)
        r.pack(pady=(0, 20))
        ttk.Button(r, text="창 다시 띄우기", command=self.show).pack(side="left", padx=4)
        ttk.Button(r, text="마치기", command=self.close, style="Accent.TButton").pack(side="left", padx=4)
        w.protocol("WM_DELETE_WINDOW", self.close)
        self.title, self.job = title, None
        host.start()
        self.show()
        self.watch()

    def show(self):
        """화면 창 띄우기 (닫았으면 다시)"""
        how = open_window(self.host, os.path.join(os.path.dirname(KEEP), "window"))
        self.msg.config(text={"window": f"{self.title} 창을 열었습니다.\n그 창을 닫으면 이 창도 닫힙니다.", "browser": f"{self.title}을(를) 인터넷 창에서 열었습니다.\n그 창을 닫으면 이 창도 닫힙니다.",
                              "": f"창을 띄우지 못했습니다. 아래 주소를 엣지나 크롬에 붙여 넣어 주세요.\n{self.host.url()}"}[how])

    def again(self, data=None, frm=""):
        """이미 열려 있을 때 다시 눌렀거나 다른 창이 값을 보냄 → 화면 창을 앞으로"""
        if data is not None:
            self.host.send(frm, data)
        if not front("StrCAD " + self.title):                 # 화면의 <title> 과 같아야 함
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
            if self.host.closed():
                self.show()

    def alive(self):
        return bool(self.root.winfo_exists()) and self.host.http is not None

    def tick(self):
        """1초마다. 이어받은 쪽이 할 일을 더함 → 닫아도 되면 True"""
        return self.host.closed()

    def watch(self):
        self.job = None
        try:
            while True:
                m = self.host.asks.get_nowait()
                if self.on_module:
                    self.on_module(*m)
        except queue.Empty:
            pass
        if self.tick():
            self.close()
        else:
            self.job = self.root.after(1000, self.watch)

    def close(self):
        if self.job:
            self.root.after_cancel(self.job)
            self.job = None
        if self.host.http:
            self.host.stop()
        self.root.destroy()
