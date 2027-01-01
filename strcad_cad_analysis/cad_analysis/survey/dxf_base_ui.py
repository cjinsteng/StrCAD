"""검측·스케치 DXF 로 내보낼 때 바탕 고르기 창 — 원본 도면 / 전차도면 / 전차도면 색 표시 숨김 / 바탕 없음

· KINDS        : 고를 수 있는 바탕 (이름 · 설명)
· DxfBaseDlg   : 창. why = {바탕: 지금 못 고르는 까닭}, done(바탕, 전차 색 표시도 겹칠지) 를 부름
어떤 도면 · 그림이 들어가는지는 survey/bdoi_app.py 의 _dxf_why · _dxf_parts
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH

KINDS = (("orig", "원본 도면", "구조평면도 · 건축평면도처럼 등록한 도면 (캐드 선 · PDF · 사진)"),
         ("prev", "전차도면", "손상 번호 · 균열 색 표시까지 그대로"),
         ("mono", "전차도면 — 색 표시 숨김", "색 표시를 빼고 흑백 도면만"),
         ("none", "바탕 없음", "검측점 · 스케치만 (원본 캐드 파일에 겹쳐 쓸 때)"))


class DxfBaseDlg(tk.Toplevel):
    def __init__(self, app, why, first, marks, done):
        super().__init__(app.root)
        self.title("DXF로 내보내기 — 바탕 고르기")
        self.transient(app.root)
        self.resizable(False, False)
        self.done, self.marks = done, marks
        self.kind = tk.StringVar(master=self, value=first)
        self.over = tk.BooleanVar(master=self, value=marks)
        st = ttk.Style(self)
        bg = st.lookup("TFrame", "background")
        for n in ("Dlg.TRadiobutton", "Dlg.TCheckbutton"):     # 창 바탕색과 같게
            st.configure(n, background=bg)
            st.map(n, background=[("active", bg)])
        f = ttk.Frame(self, padding=16)
        f.pack()
        ttk.Label(f, text="검측점 · 스케치 밑에 깔 도면을 고르세요.", font=TH.FONT_B).pack(anchor="w", pady=(0, 8))
        self.rb = {}
        for k, name, note in KINDS:
            b = self.rb[k] = ttk.Radiobutton(f, text=name, value=k, variable=self.kind, command=self._sync,
                                             style="Dlg.TRadiobutton")
            b.pack(anchor="w", pady=(4, 0))
            if why.get(k):
                b.state(["disabled"])
            ttk.Label(f, text=why.get(k) or note, foreground=TH.MUTED, font=TH.FONT_S, justify="left",
                      wraplength=430).pack(anchor="w", padx=(22, 0))
            if k == "orig" and marks:
                self.ck = ttk.Checkbutton(f, text="겹쳐 둔 전차 손상 번호 · 균열도 위에 넣기", variable=self.over,
                                          style="Dlg.TCheckbutton")
                self.ck.pack(anchor="w", padx=(22, 0))
        ttk.Label(f, text="PDF · 사진 도면은 그림(PNG)으로 DXF 옆에 같이 저장됩니다. 옮길 때 함께 옮기세요.",
                  foreground=TH.MUTED, font=TH.FONT_S).pack(anchor="w", pady=(12, 0))
        b = ttk.Frame(f)
        b.pack(anchor="e", pady=(12, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(b, text="저장할 곳 고르기", style="Accent.TButton", command=self._ok).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self._sync()
        self.geometry(f"+{app.root.winfo_rootx() + 240}+{app.root.winfo_rooty() + 150}")
        self.grab_set()

    def _sync(self):
        if self.marks:
            self.ck.state(["!disabled" if self.kind.get() == "orig" else "disabled"])

    def _ok(self):
        k, over = self.kind.get(), self.marks and self.kind.get() == "orig" and self.over.get()
        self.destroy()
        self.done(k, over)
