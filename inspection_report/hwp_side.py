# -*- coding: utf-8 -*-
"""한글 옆에 붙는 도우미 창 — [한글에서 마무리]를 누르면 열림 (한글 파일 · 한글 부리기는 hwp_work.py)

[넣기]      사진 · 점검 항목 · 결론 · 표 · 정보를 골라 한글의 커서 자리에 넣음.  put()
[바뀐 항목] 최종본을 만든 뒤 어플이나 마무리 화면에서 달라진 것.  load_changes()
아래 단추   저장 · PDF · 한글 파일 · 예전 파일 · 마치기.  save() · to_pdf() · to_hwp() · olds() · finish()
"""
import os
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from cad_analysis import theme as TH

from . import hwp_work as HW
from . import out_doc
from .draft import DraftError

F, FB = (TH.FAM, 10), (TH.FAM, 10, "bold")
WIDTH = 430
ERR = (DraftError, OSError)                                   # HwpError 는 DraftError 의 한 종류


class Side(tk.Toplevel):
    def __init__(self, page, han):
        """page = 마무리 화면(EditPage), han = 최종본을 연 HW.Hangul"""
        super().__init__(page, bg=TH.PANEL)
        self.page, self.R, self.han, self.W = page, page.R, han, HW.Work(page.R)
        self.P, self.C, self.im, self.lost = [], [], None, False
        self.title("한글 도우미")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight() - 80
        self.geometry(f"{WIDTH}x{sh}+{sw - WIDTH - 8}+0")
        self.minsize(360, 480)
        self.attributes("-topmost", True)                     # 한글을 눌러도 가려지지 않게
        self.protocol("WM_DELETE_WINDOW", self.finish)

        foot = tk.Frame(self, bg=TH.SOFT)
        foot.pack(side="bottom", fill="x")
        self.msg = tk.Label(foot, text="", font=F, bg=TH.SOFT, fg=TH.MUTED, anchor="w", justify="left", wraplength=WIDTH - 30)
        self.msg.pack(fill="x", padx=12, pady=(8, 2))
        r = tk.Frame(foot, bg=TH.SOFT)
        r.pack(fill="x", padx=10, pady=(2, 4))
        for t, fn in (("PDF", self.to_pdf), ("한글 파일", self.to_hwp), ("예전 파일", self.olds)):
            ttk.Button(r, text=t, command=fn, style="Side.TButton", width=-6).pack(side="left", padx=2)
        r = tk.Frame(foot, bg=TH.SOFT)
        r.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(r, text="저장", command=self.save, style="Side.TButton").pack(side="left", fill="x", expand=True, padx=2)
        ttk.Button(r, text="마치기", command=self.finish, style="Accent.TButton").pack(side="left", fill="x", expand=True, padx=2)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self._tab_put()
        self._tab_changes()
        self.refresh()
        self._watch()

    # ------------------------------------------------------------------ 넣기
    def _tab_put(self):
        a = tk.Frame(self.nb, bg=TH.PANEL)
        self.nb.add(a, text="넣기")
        g = tk.Frame(a, bg=TH.PANEL)
        g.pack(fill="x", pady=(8, 4))
        self.g = tk.StringVar(self, HW.GROUPS[0])
        for x in HW.GROUPS:
            tk.Radiobutton(g, text=x, value=x, variable=self.g, command=self.load, indicatoron=False, font=F, bg=TH.PANEL, fg=TH.INK, selectcolor=TH.SEL_BG, relief="flat", bd=1, padx=8, pady=5,
                           overrelief="flat").pack(side="left", padx=1)
        r = tk.Frame(a, bg=TH.PANEL)
        r.pack(fill="x", padx=6, pady=2)
        tk.Label(r, text="찾기", font=F, bg=TH.PANEL, fg=TH.MUTED).pack(side="left")
        self.q = tk.StringVar(self)
        tk.Entry(r, textvariable=self.q, font=F, relief="solid", bd=1).pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=3)
        self.q.trace_add("write", lambda *_: self.load())
        b = tk.Frame(a, bg=TH.PANEL)
        b.pack(side="bottom", fill="x", pady=8)
        self.b_text = ttk.Button(b, text="글만 넣기", command=lambda: self.put("text"), style="Side.TButton")
        self.b_part = ttk.Button(b, command=lambda: self.put("part"), style="Accent.TButton")
        self.see = tk.Label(a, bg=TH.SOFT, fg=TH.INK, font=F, justify="left", anchor="nw", wraplength=WIDTH - 50, padx=8, pady=8)
        self.see.pack(side="bottom", fill="x", padx=6)
        self.tv = self._list(a, (("n", "", 380),), "extended", show="tree")
        self.tv.bind("<<TreeviewSelect>>", lambda _: self.show())
        self.tv.bind("<Double-1>", lambda e: self.tv.identify_row(e.y) and self.put("part" if self.g.get() in ("사진", "표") else "text"))

    @staticmethod
    def _list(parent, cols, mode, show="headings"):
        w = tk.Frame(parent, bg=TH.PANEL)
        w.pack(fill="both", expand=True, padx=6, pady=4)
        tv = ttk.Treeview(w, columns=[c[0] for c in cols] if show == "headings" else (), show=show, selectmode=mode)
        for i, (k, t, n) in enumerate(cols):
            k = k if show == "headings" else "#0"
            tv.heading(k, text=t)
            tv.column(k, width=n, stretch=i == len(cols) - 1)
        sb = ttk.Scrollbar(w, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        return tv

    def refresh(self):
        """보고서 내용이 바뀐 뒤 (마무리 화면이 저장할 때도 부름)"""
        self.P = HW.pieces(self.R, self.page.M)
        self.load()
        self.load_changes()

    def load(self):
        g, q, had = self.g.get(), self.q.get().replace(" ", ""), set(self.tv.selection())
        self.tv.delete(*self.tv.get_children())
        for i, p in enumerate(self.P):
            if p["g"] == g and q in (p["n"] + p["x"]).replace(" ", ""):
                self.tv.insert("", "end", iid=p["id"], text=" " + p["n"])
        L = self.tv.get_children()
        self.tv.selection_set([x for x in L if x in had] or L[:1])
        self.b_text.pack_forget()
        self.b_part.pack_forget()
        if g not in ("사진", "표"):
            self.b_text.config(style="Side.TButton" if g == "점검 항목" else "Accent.TButton")
            self.b_text.pack(side="left", fill="x", expand=True, padx=6)
        if g in ("사진", "표", "점검 항목"):
            self.b_part.config(text={"사진": "사진 넣기", "표": "표 넣기"}.get(g, "표로 넣기"))
            self.b_part.pack(side="left", fill="x", expand=True, padx=6)
        self.show()

    def picked(self):
        s = set(self.tv.selection())
        return [p for p in self.P if p["id"] in s]

    def show(self):
        """고른 것 미리보기"""
        L = self.picked()
        self.im = None
        if not L:
            self.see.config(image="", text="넣을 것이 없습니다.")
        elif L[0]["pic"]:
            from PIL import Image, ImageTk
            try:
                with Image.open(self.R.thumb(L[0]["pic"]["key"])) as im:
                    im.thumbnail((WIDTH - 60, 240))
                    self.im = ImageTk.PhotoImage(im.convert("RGB"), master=self)
            except OSError:
                pass
            n = f"{len(L)}장을 고름 (두 장씩 나란히 들어감)" if len(L) > 1 else L[0]["n"]
            self.see.config(image=self.im or "", compound="top", text=n)
        else:
            t = L[0]["x"] or "적은 글이 없습니다."
            self.see.config(image="", text=t if len(t) < 260 else t[:260] + " …")

    def say(self, t, bad=False):
        self.msg.config(text=t, fg=TH.NG if bad else TH.MUTED)

    def _try(self, fn):
        """한글에 시키고, 안 되면 까닭을 보여 줌 → 되었으면 True"""
        if not self.han.alive():
            self._gone()
            return False
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            fn()
            return True
        except ERR as e:
            messagebox.showerror("한글", str(e), parent=self)
            return False
        finally:
            if self.winfo_exists():
                self.config(cursor="")

    def put(self, how):
        L = self.picked()
        if L and self._try(lambda: self._put(L, how)):
            self.W.seen([("", p, None) for p in L])           # 지금 내용을 넣었으므로 바뀐 항목에서 뺌
            self.load_changes()
            self.say(f"넣었습니다: {L[0]['n']}" + (f" 외 {len(L) - 1}개" if len(L) > 1 else "") + ". 잘못 넣었으면 한글에서 Ctrl+Z를 누르세요.")
            self.han.front()

    def _put(self, L, how):
        if how == "text":
            t = "\n".join(p["x"] for p in L if p["x"])
            if not t:
                raise DraftError("넣을 글이 없습니다.")
            self.han.text(t)
            return
        t = self.W.tmp("part.jpg" if L[0]["pic"] and self.han.in_table() else "part.hwpx")
        try:
            if t.endswith(".jpg"):                            # 표의 칸 안: 사진만 칸 크기에 맞춰
                if len(L) > 1:
                    raise DraftError("표의 칸에는 사진을 한 장씩 넣을 수 있습니다. 여러 장은 표 밖의 본문을 누른 뒤 넣어 주세요.")
                with open(t, "wb") as f:
                    f.write(out_doc.jpeg(L[0]["pic"])[0])
                self.han.picture(t)
            else:
                HW.write_part(HW.photo_blocks(L) if L[0]["pic"] else [b for p in L for b in p["blocks"] + [{"k": "g", "h": 3}]], t)
                self.han.part(t)
        finally:
            if os.path.exists(t):
                os.remove(t)

    # ------------------------------------------------------------------ 바뀐 항목
    def _tab_changes(self):
        a = tk.Frame(self.nb, bg=TH.PANEL)
        self.nb.add(a, text="바뀐 항목")
        tk.Label(a, text="최종본을 만든 뒤에 달라진 것입니다. 한글 파일은 저절로 바뀌지 않으니, 그 자리를 찾아 고친 뒤 [반영함]을 누르세요.", font=F, bg=TH.PANEL, fg=TH.MUTED,
                 justify="left", anchor="w", wraplength=WIDTH - 40).pack(fill="x", padx=8, pady=8)
        b = tk.Frame(a, bg=TH.PANEL)
        b.pack(side="bottom", fill="x", pady=8, padx=4)
        for t, fn in (("그 자리 찾기", self.goto), ("새 내용 넣기", self.put_change), ("반영함", self.seen)):
            ttk.Button(b, text=t, command=fn, style="Side.TButton", width=-6).pack(side="left", fill="x", expand=True, padx=2)
        self.old = tk.Label(a, bg=TH.SOFT, fg=TH.INK, font=F, justify="left", anchor="nw", wraplength=WIDTH - 50, padx=8, pady=8)
        self.old.pack(side="bottom", fill="x", padx=6)
        self.cv = self._list(a, (("k", "", 74), ("g", "종류", 74), ("n", "내용", 230)), "extended")
        self.cv.bind("<<TreeviewSelect>>", lambda _: self.show_change())

    def load_changes(self):
        had = set(self.cv.selection())
        self.C = self.W.changes(self.P)
        self.cv.delete(*self.cv.get_children())
        for i, (k, p, _) in enumerate(self.C):
            self.cv.insert("", "end", iid=p["id"], values=(k, p["g"], p["n"]))
        self.nb.tab(1, text=f"바뀐 항목 {len(self.C)}" if self.C else "바뀐 항목")
        L = self.cv.get_children()
        self.cv.selection_set([x for x in L if x in had] or L[:1])
        self.show_change()

    def picked_change(self):
        s = set(self.cv.selection())
        return [c for c in self.C if c[1]["id"] in s]

    def show_change(self):
        L = self.picked_change()
        if not L:
            self.old.config(text="바뀐 항목이 없습니다." if not self.C else "")
            return
        k, p, o = L[0]

        def cut(t):
            return t if len(t) < 200 else t[:200] + " …"
        if p["g"] == "사진":
            t = p["n"] + ("\n이 사진은 이제 보고서에서 빠졌습니다." if k == "없어짐" else "\n새 사진입니다.")
        elif k == "바뀜" and o["x"] != p["x"]:
            t = f"예전: {cut(o['x'])}\n\n지금: {cut(p['x'])}"
        elif k == "바뀜":                                       # 글은 같고 평가 · 조치 방법만 바뀜
            t = f"예전: {cut(o['s'])}\n\n지금: {cut(p['s'])}"
        else:
            t = cut(p["x"])
        self.old.config(text=t)

    def goto(self):
        L = self.picked_change()
        if not L:
            return
        k, p, o = L[0]
        name = p["n"].split(". ", 1)[-1].rsplit(" (", 1)[0]
        # 예전 글 → 없으면 이름으로 찾음.  표는 제목으로
        tries = [name] if p["g"] in ("표", "사진") else [(o or p)["x"], name]
        hit = []
        if self._try(lambda: hit.append(any(self.han.find(t) for t in tries))):
            self.say("한글에서 그 자리를 찾았습니다. 같은 글이 여러 곳에 있으면 다시 눌러 다음 자리로 갑니다." if hit[0] else "한글에서 그 글을 찾지 못했습니다. 이미 고친 글일 수 있습니다.", not hit[0])
            self.han.front()

    def put_change(self):
        L = [p for k, p, _ in self.picked_change()[:1] if k != "없어짐"]
        if not L:
            self.say("없어진 것은 넣을 수 없습니다. 한글에서 지운 뒤 [반영함]을 누르세요.", True)
            return
        self.g.set(L[0]["g"])
        self.q.set("")
        self.load()
        self.tv.selection_set(L[0]["id"])
        self.tv.see(L[0]["id"])
        self.put("part" if L[0]["g"] in ("사진", "표") else "text")

    def seen(self):
        L = self.picked_change()
        if L:
            self.W.seen(L)
            self.load_changes()

    # ------------------------------------------------------------------ 저장 · 내보내기 · 마치기
    def save(self):
        ok = self._try(lambda: self.han.save(self.W.file))
        if ok:
            self.say("저장했습니다.")
        return ok

    def to_pdf(self, path=None):
        path = path or filedialog.asksaveasfilename(parent=self, title="PDF 저장", initialfile=self.page.out_name() + ".pdf", defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if path and self.save() and self._try(lambda: self._pdf(path)):
            self.say(f"PDF를 만들었습니다: {path}")
            return True
        return False

    def _pdf(self, path):
        t = self.W.tmp("out.pdf")
        self.han.pdf(t)
        shutil.copyfile(t, path)
        os.remove(t)

    def to_hwp(self, path=None):
        path = path or filedialog.asksaveasfilename(parent=self, title="한글 파일 저장", initialfile=self.page.out_name() + ".hwpx", defaultextension=".hwpx",
                                                    filetypes=[("한글 파일 (.hwpx)", "*.hwpx"), ("한글 파일 (.hwp)", "*.hwp")])
        if not path or not self.save():
            return False
        old = path.lower().endswith(".hwp")
        if self._try(lambda: self.han.save_hwp(path, self.W.file) if old else shutil.copyfile(self.W.file, path)):
            self.say(f"한글 파일을 만들었습니다: {path}")
            return True
        return False

    def olds(self):
        L = self.W.olds()
        if not L:
            messagebox.showinfo("예전 파일", "아직 남겨 둔 예전 파일이 없습니다.\n[한글에서 마무리]를 누를 때마다 고치기 전 파일을 남깁니다.", parent=self)
            return
        w = tk.Toplevel(self, bg=TH.PANEL)
        w.title("예전 파일")
        w.geometry("360x340")
        w.transient(self)
        w.attributes("-topmost", True)
        tk.Label(w, text="고치기 전에 남겨 둔 파일입니다.\n지금 파일도 남긴 뒤에 바꿉니다.", font=F, bg=TH.PANEL, fg=TH.MUTED, justify="left", anchor="w").pack(fill="x", padx=12, pady=8)
        ttk.Button(w, text="이 파일로 되돌리기", style="Accent.TButton", command=lambda: tv.selection() and self._back(tv.selection()[0], w)).pack(side="bottom", pady=10)
        tv = self._list(w, (("n", "남긴 때", 300),), "browse")
        for n, at in L:
            tv.insert("", "end", iid=n, values=(at,))
        tv.selection_set(L[0][0])

    def _back(self, name, w=None):
        def go():
            self.han.save(self.W.file)
            self.han.close_doc()
            try:
                self.W.restore(name)
            finally:
                self.han.open(self.W.file)
        if self._try(go):
            self.say("예전 파일로 되돌렸습니다.")
            if w is not None:
                w.destroy()

    def finish(self):
        """저장하고 한글과 이 창을 닫음.  저장이 안 되면 그대로 두고 False"""
        if self.lost or not self.han.alive():
            self._gone()
            return True
        if not self.save():
            return False
        self.han.quit()
        self._end()
        return True

    def _end(self):
        if self.winfo_exists():
            self.destroy()
        self.page.side_closed()

    def _gone(self):
        """한글을 먼저 닫은 경우 (저장할지는 한글이 물었음)"""
        if not self.lost:
            self.lost = True
            self._end()

    def _watch(self):
        if not self.han.alive():
            self._gone()
            return
        self.after(1500, self._watch)
