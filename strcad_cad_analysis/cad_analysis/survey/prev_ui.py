"""BDOI 현장조사 전 › 전차보고서 — 외관조사망도 열기 창(야장도면 ↔ 손상물량표 짝) · 결과 표(층별 손상 · 외관사진)"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

from cad_analysis import theme as TH
from cad_analysis.survey.pdf_open_ui import PageGrid, format_pages, wait_for

SCALES = ("50", "100", "150", "200", "250", "300", "400", "500", "600")
CMP_OPTS = ("변화없음", "범위확대", "보수완료")


class PrevOpenDialog(tk.Toplevel):
    """외관조사망도 PDF → [야장도면 선택] [손상물량표 선택] [등록] → 짝 목록 → [분석]
    book = prev_report.Book (PDF 여러 개를 이어 붙인 것) · ask(parent) = PDF 고르기 창 → [경로 …] ([+ PDF 추가])"""

    def __init__(self, master, book, on_ok, scale="100", ask=None):
        super().__init__(master)
        self.title("전차보고서 열기 — 외관조사망도")
        self.transient(master)
        self.resizable(False, False)
        self.configure(bg=TH.SURFACE)
        self.book, self.kinds, self.on_ok, self.ask = book, book.kinds, on_ok, ask
        self.dw, self.tb = [], []
        f = ttk.Frame(self, padding=16)
        f.grid(row=0, column=0, sticky="n")
        fh = ttk.Frame(f)
        fh.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.file_lbl = ttk.Label(fh, text="", font=TH.FONT_B, justify="left")
        self.file_lbl.pack(side="left", fill="x", expand=True)
        if ask is not None:
            ttk.Button(fh, text="+ PDF 추가", command=self._add_pdf).pack(side="right", anchor="n", padx=(8, 0))
        ttk.Label(f, text="오른쪽 쪽 그림에서 고르고 (Ctrl·Shift = 여러 장) → 야장도면 선택 / 손상물량표 선택 → 등록\n"
                          "글자·선 분석 없이 야장도면은 원본 그대로 '전차도면' 으로 넣고, 표만 읽습니다.",
                  foreground=TH.MUTED, font=TH.FONT_S, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 10))
        ttk.Button(f, text="야장도면 선택", width=16, command=lambda: self._take("dw")).grid(row=2, column=0, sticky="ew", padx=(0, 4))
        ttk.Button(f, text="손상물량표 선택", width=16, command=lambda: self._take("tb")).grid(row=2, column=1, sticky="ew", padx=(0, 4))
        self.cur_lbl = ttk.Label(f, text="", foreground=TH.NAVY)
        self.cur_lbl.grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Button(f, text="등록", style="Accent.TButton", width=8, command=self._add).grid(row=2, column=2, rowspan=2, sticky="ns")
        box = tk.Frame(f, bg="white", highlightthickness=1, highlightbackground=TH.LINE)
        box.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 6))
        self.lst = tk.Frame(box, bg="white")
        self.lst.pack(fill="both", expand=True, padx=6, pady=6)
        self.lst.configure(width=330, height=200)
        ttk.Button(f, text="↺ 자동 짝짓기", command=self._auto).grid(row=5, column=0, sticky="w")
        sf = ttk.Frame(f)
        sf.grid(row=5, column=1, columnspan=2, sticky="e")
        ttk.Label(sf, text="축척 1/").pack(side="left")
        self.scale = tk.StringVar(value=str(scale))
        ttk.Combobox(sf, textvariable=self.scale, values=SCALES, width=6).pack(side="left")
        b = ttk.Frame(f)
        b.grid(row=6, column=0, columnspan=3, sticky="e", pady=(14, 0))
        ttk.Button(b, text="취소", command=self.close).pack(side="right")
        ttk.Button(b, text="분석", style="Accent.TButton", width=10, command=self._ok).pack(side="right", padx=6)
        self.grid_ = PageGrid(self, book.paths[0], len(book), multi=lambda: True, tags=self._tags(),
                              on_change=lambda s: self._show_cur(), locate=book.locate)
        self.grid_.configure(padding=(0, 16, 16, 16))
        self.grid_.grid(row=0, column=1, sticky="ns")
        self.grid_.hint.config(text="클릭 = 그 쪽 · Ctrl·Shift = 여러 장")
        self.grid_.start()
        self.pairs, self.touched = [], False           # touched = 짝을 직접 고침 → PDF 를 더해도 그대로 둠
        self._show_files()
        self._auto()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        try:
            self.geometry(f"+{master.winfo_rootx() + 160}+{master.winfo_rooty() + 90}")
        except Exception:       # noqa: BLE001
            pass
        self.grab_set()

    def _tags(self):
        return {i: {"dwg": "위치도", "table": "현황표", "photo": "사진"}.get(k, "") for i, (k, _t) in enumerate(self.kinds)}

    def _show_files(self):
        fs = self.book.files
        rows = []
        for path, start, n in fs:
            nm = os.path.basename(path)
            nm = nm if len(nm) <= 30 else nm[:18] + "…" + nm[-11:]
            rows.append(nm if len(fs) == 1 else f"{nm}   {format_pages(range(start, start + n))}쪽")
        self.file_lbl.config(text="\n".join(rows))

    def _add_pdf(self):
        """[+ PDF 추가] — 다른 폴더에 있는 PDF 도 뒤에 이어 붙임"""
        n0 = len(self.book)
        for p in self.ask(self) or ():
            try:
                wait_for(self, lambda p=p: self.book.add(p), f"{os.path.basename(p)} 읽는 중…")
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("PDF 추가", f"{os.path.basename(p)}\n{e}", parent=self)
        if len(self.book) == n0:
            return
        self._show_files()
        self.grid_.extend(len(self.book), self._tags())
        if not (self.touched and self.pairs):
            self._auto()

    def _title(self, pages):
        for p in pages:
            t = self.kinds[p][1] if p < len(self.kinds) else ""
            if t:
                return t
        return ""

    def _take(self, which):
        sel = list(self.grid_.sel)
        if which == "dw":
            self.dw = sel
        else:
            self.tb = sel
        self._show_cur()

    def _show_cur(self):
        a = format_pages(self.dw) or "—"
        b = format_pages(self.tb) or "—"
        self.cur_lbl.config(text=f"야장도면 {a}쪽  →  손상물량표 {b}쪽")

    def _add(self):
        if not self.tb:
            messagebox.showinfo("등록", "손상물량표 쪽을 먼저 고르세요 (손상물량표 선택).", parent=self)
            return
        self.pairs.append((list(self.dw), list(self.tb)))
        self.touched = True
        self.dw, self.tb = [], []
        self._show_cur()
        self._fill()

    def _auto(self):
        self.pairs, self.touched = self.book.pairs(), False
        self._fill()

    def _del(self, i):
        self.pairs.pop(i)
        self.touched = True
        self._fill()

    def _fill(self):
        for w in self.lst.winfo_children():
            w.destroy()
        if not self.pairs:
            tk.Label(self.lst, text="등록된 짝이 없습니다", bg="white", fg=TH.MUTED, font=TH.FONT).pack(anchor="w")
        for i, (dw, tb) in enumerate(self.pairs):
            r = tk.Frame(self.lst, bg="white")
            r.pack(fill="x", pady=2)
            t = self._title(tb) or self._title(dw)
            tk.Label(r, text=f"야장도면 {format_pages(dw) or '—'}쪽   →   {format_pages(tb)}쪽" + (f"   ({t})" if t else ""),
                     bg="white", fg=TH.NAVY, font=TH.FONT, anchor="w").pack(side="left", fill="x", expand=True)
            ttk.Button(r, text="-삭제", width=6, command=lambda i=i: self._del(i)).pack(side="right")
        left = self.book.left(self.pairs)
        if left:
            tk.Label(self.lst, text=f"짝이 없는 위치도: {format_pages(left)}쪽 — " + ("오른쪽에서 골라 등록하세요" if self.touched else
                     "분석할 때 번호로 맞춰 봅니다 (오른쪽에서 골라 등록해도 됨)"), bg="white", fg="#E0452B",
                     font=TH.FONT_S).pack(anchor="w", pady=(4, 0))

    def _ok(self):
        if not self.pairs:
            messagebox.showinfo("분석", "야장도면 ↔ 손상물량표 짝을 등록하세요.", parent=self)
            return
        try:
            sc = float(self.scale.get())
        except ValueError:
            messagebox.showerror("분석", "축척에 숫자를 넣으세요.", parent=self)
            return
        pairs = list(self.pairs)
        self.close()
        self.on_ok({"book": self.book, "pairs": pairs, "scale": sc, "auto": not self.touched, "rot": dict(self.grid_.rot)})

    def close(self):
        self.grid_.stop()
        try:
            self.grab_release()
        except Exception:       # noqa: BLE001
            pass
        self.destroy()


class PrevResultWindow(tk.Toplevel):
    """전차보고서 결과 — 손상(층별) · 외관사진 · 사진 미리보기 · 더블클릭 = 고치기"""
    COLS = (("no", "번호", 46), ("member", "부재", 90), ("content", "손상 내용", 190), ("size", "손상 규모", 150),
            ("b", "B(mm)", 60), ("d", "D(mm)", 66), ("ea", "개소", 44), ("cmp", "전차비교", 70),
            ("pno", "사진", 70), ("pos", "위치", 54))

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("전차보고서 — 분석 결과")
        self.geometry("1300x680")
        self.transient(app.root)
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.sum_lbl = ttk.Label(top, text="", font=TH.FONT_B)
        self.sum_lbl.pack(side="left")
        ttk.Button(top, text="닫기", command=self.destroy).pack(side="right")
        ttk.Button(top, text="✏ 고치기", command=self.edit).pack(side="right", padx=4)
        ttk.Button(top, text="📂 전차도면 열기", command=self.open_sheet).pack(side="right", padx=4)
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        nb = ttk.Notebook(body)
        self.nb = nb
        f1 = ttk.Frame(nb)
        nb.add(f1, text="손상 (손상물량표)")
        self.tv = ttk.Treeview(f1, columns=[c[0] for c in self.COLS], show="tree headings", selectmode="browse")
        self.tv.column("#0", width=120, stretch=False)
        self.tv.heading("#0", text="층")
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("member", "content", "size") else "center", stretch=k == "content")
        ys = ttk.Scrollbar(f1, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=ys.set)
        self.tv.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        self.tv.bind("<Double-1>", lambda e: self.edit())
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._preview())
        f2 = ttk.Frame(nb)
        nb.add(f2, text="외관사진 · 사진첩")
        self.pv = ttk.Treeview(f2, columns=("no", "loc", "content", "link"), show="headings", selectmode="browse")
        for k, t, w in (("no", "No.", 60), ("loc", "위치", 200), ("content", "내용", 360), ("link", "손상 연결", 120)):
            self.pv.heading(k, text=t)
            self.pv.column(k, width=w, anchor="center" if k in ("no", "link") else "w")
        ys2 = ttk.Scrollbar(f2, orient="vertical", command=self.pv.yview)
        self.pv.configure(yscrollcommand=ys2.set)
        self.pv.pack(side="left", fill="both", expand=True)
        ys2.pack(side="right", fill="y")
        self.pv.bind("<<TreeviewSelect>>", lambda e: self._preview())
        body.add(nb, weight=4)
        side = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(side, weight=1)
        ttk.Label(side, text="전차 사진", font=TH.FONT_B).pack(anchor="w")
        self.img_lbl = tk.Label(side, bg=TH.SOFT, width=36, height=16, text="사진 없음", fg=TH.MUTED)
        self.img_lbl.pack(fill="both", expand=True, pady=4)
        self.cap_lbl = ttk.Label(side, text="", wraplength=300, justify="left")
        self.cap_lbl.pack(anchor="w")
        self._img = None
        self.fill()

    def data(self):
        return self.app._pinfo().get("prev_report") or {}

    def fill(self):
        d = self.data()
        items, photos = d.get("items", []), d.get("photos", [])
        self.tv.delete(*self.tv.get_children())
        self.pv.delete(*self.pv.get_children())
        floors = []
        for it in items:
            if it.get("story") not in floors:
                floors.append(it.get("story"))
        for st in floors:
            lst = [it for it in items if it.get("story") == st]
            pl = sum(1 for it in lst if it.get("pts"))
            pid = self.tv.insert("", "end", iid=f"F:{st}", text=st, open=True,
                                 values=("", "", f"{len(lst)}개 · 위치 {pl}", "", "", "", "", "", "", ""))
            for it in lst:
                vals = (it.get("no", ""), it.get("member", ""), it.get("content", ""), it.get("size", ""), it.get("b", ""), it.get("d", ""),
                        it.get("ea", ""), it.get("cmp", ""), ",".join(f"No.{n}" for n in it.get("photos", [])) + (" 📷" if it.get("ph") else ""),
                        f"✓{len(it['pts'])}" if it.get("pts") else "—")
                self.tv.insert(pid, "end", iid=f"I:{it['key']}", text="", values=vals)
        linked = {u: it for it in items for u in it.get("ph", [])}
        for ph in photos:
            it = linked.get(ph["uid"])
            self.pv.insert("", "end", iid=f"P:{ph['uid']}", values=(f"No.{ph['no']}" if ph.get("no") is not None else "위치",
                                                                      ph.get("loc", ""), ph.get("content", ""),
                                                                      f"{it['story']} {it['no']}" if it else ("외관사진" + (" 📍" if ph.get("pos") else "") if ph.get("no") is None else "—")))
        nph = sum(1 for p in photos if p.get("no") is None)
        self.sum_lbl.config(text=f"손상 {len(items)}개 (층 {len(floors)}) · 위치 {sum(1 for it in items if it.get('pts'))}개 · "
                                 f"사진 {len(photos)}장 (외관사진 {nph}) · 사진 연결 {sum(1 for it in items if it.get('ph'))}개")

    def _item(self):
        s = self.tv.selection()
        if not s or not s[0].startswith("I:"):
            return None
        key = s[0][2:]
        return next((it for it in self.data().get("items", []) if it["key"] == key), None)

    def _preview(self):
        d = self.data()
        ph = None
        if self.nb.index("current") == 0:
            it = self._item()
            if it and it.get("ph"):
                ph = next((p for p in d.get("photos", []) if p["uid"] == it["ph"][0]), None)
        else:
            s = self.pv.selection()
            if s:
                ph = next((p for p in d.get("photos", []) if p["uid"] == s[0][2:]), None)
        if not ph or not os.path.exists(ph.get("file", "")):
            self.img_lbl.config(image="", text="사진 없음")
            self.cap_lbl.config(text="")
            self._img = None
            return
        try:
            from PIL import Image, ImageTk
            im = Image.open(ph["file"])
            im.thumbnail((320, 260))
            self._img = ImageTk.PhotoImage(im, master=self)
            self.img_lbl.config(image=self._img, text="")
        except Exception:       # noqa: BLE001
            self.img_lbl.config(image="", text="사진을 열 수 없음")
        self.cap_lbl.config(text=(f"No.{ph['no']}  " if ph.get("no") is not None else "위치  ") + f"{ph.get('loc', '')}\n내용  {ph.get('content', '')}")

    def open_sheet(self):
        it = self._item()
        d = self.data()
        aid = None
        if it and it.get("pts"):
            aid = it["pts"][0][4]
        elif it:
            fl = next((f for f in d.get("floors", []) if f.get("story") == it.get("story")), None)
            aid = (fl or {}).get("sheets", [None])[0]
        if aid is None:
            messagebox.showinfo("전차도면", "손상을 고르세요 (위치가 있는 것).", parent=self)
            return
        self.app._open_db_id(int(aid))

    def edit(self):
        it = self._item()
        if it is None:
            return
        w = tk.Toplevel(self)
        w.title(f"전차 손상 고치기 — {it.get('story')} {it.get('no')}")
        w.transient(self)
        f = ttk.Frame(w, padding=14)
        f.pack()
        fields = (("member", "부재"), ("content", "손상 내용"), ("b", "B (mm)"), ("d", "D (mm)"), ("ea", "개소"), ("cmp", "전차비교"))
        vs = {}
        for r, (k, t) in enumerate(fields):
            ttk.Label(f, text=t).grid(row=r, column=0, sticky="w", pady=2)
            vs[k] = tk.StringVar(value=str(it.get(k, "")))
            ttk.Entry(f, textvariable=vs[k], width=34).grid(row=r, column=1, sticky="w", padx=6)
        ttk.Label(f, text=f"원문 규모: {it.get('size', '')}", foreground=TH.MUTED).grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(6, 0))

        def ok():
            from cad_analysis.survey import prev_report as PR
            info = self.app._pinfo()
            d = info.get("prev_report") or {}
            for x in d.get("items", []):
                if x["key"] == it["key"]:
                    for k in vs:
                        x[k] = vs[k].get().strip()
                    x["cmem"] = PR.MEMBER_MAP.get(x["member"], x["member"])
                    x["ctype"] = PR.ctype_of(x["content"])
            self.app._pinfo_save(info)
            w.destroy()
            self.fill()
            try:
                self.tv.selection_set(f"I:{it['key']}")
                self.tv.see(f"I:{it['key']}")
            except tk.TclError:
                pass
        b = ttk.Frame(f)
        b.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="확인", style="Accent.TButton", command=ok).pack(side="right")
        ttk.Button(b, text="취소", command=w.destroy).pack(side="right", padx=6)
        w.bind("<Return>", lambda e: ok())
        w.grab_set()
        return w
