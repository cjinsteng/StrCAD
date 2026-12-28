# -*- coding: utf-8 -*-
"""정기점검 최종보고서 화면 (StrCAD 런처 첫 화면의 '정기점검')

목록  : [초안 받기] 어플의 PC 프로그램용 자료(.zip) → 보고서 목록 → 두 번 누르면 열림.  ListPage
보고서: 엣지의 앱 창으로 편집 화면(web/)을 띄움.  EditPage → server.py(창 · 주고받기) → edit.py(고치기) · ai.py(AI와 작업)
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from cad_analysis import theme as TH

from . import content as CT
from .draft import DraftError, Store, read_zip
from pc_web.host import open_window

from .server import Session

F, FT = (TH.FAM, 10), (TH.FAM, 14, "bold")


class App:
    def __init__(self, root, username="", store=None):
        self.root, self.user, self.store, self.page = root, username, store or Store(), None
        TH.ensure(root)
        root.title("StrCAD - 정기점검")
        root.geometry("1200x720")
        root.minsize(900, 520)
        root.configure(bg=TH.SURFACE)
        try:
            TH.set_icon(root)
        except Exception:  # noqa: BLE001
            pass
        self.show_list()

    def _swap(self, page):
        if self.page is not None:
            self.page.destroy()
        self.page = page
        page.pack(fill="both", expand=True)

    def show_list(self):
        self._swap(ListPage(self))

    def open(self, key):
        try:
            R = self.store.open(key)
        except DraftError as e:
            messagebox.showerror("정기점검", str(e), parent=self.root)
            return
        self._swap(EditPage(self, R))

    def bar(self, parent, title, sub=""):
        top = tk.Frame(parent, bg=TH.NAVY, height=56)
        top.pack(fill="x")
        top.pack_propagate(False)
        left = tk.Frame(top, bg=TH.NAVY)
        left.pack(side="left", padx=14)
        t = tk.Frame(top, bg=TH.NAVY)
        t.pack(side="left", padx=4)
        tk.Label(t, text=title, font=FT, bg=TH.NAVY, fg=TH.TOP_INK).pack(anchor="w")
        s = tk.Label(t, text=sub, font=(TH.FAM, 9), bg=TH.NAVY, fg=TH.TOP_SUB)
        s.pack(anchor="w")
        right = tk.Frame(top, bg=TH.NAVY)
        right.pack(side="right", padx=14)
        return left, right, s


# ================================================================== 목록
class ListPage(tk.Frame):
    COLS = (("site", "용역(현장)", 330), ("obj", "점검 대상", 190), ("r", "회차", 70), ("act", "점검일", 110), ("miss", "빠진 것", 90), ("state", "상태", 100), ("saved", "마지막으로 고친 때", 160))

    def __init__(self, app):
        super().__init__(app.root, bg=TH.SURFACE)
        self.app = app
        _, right, _ = app.bar(self, "정기점검", "어플에서 만든 보고서 초안을 받아 최종보고서로 마무리합니다")
        for t, cmd, st in (("보관함", self.box, "TButton"), ("목록에서 빼기", self.remove, "TButton"), ("열기", self.open, "TButton"), ("초안 받기", self.receive, "Accent.TButton")):
            ttk.Button(right, text=t, command=cmd, style=st).pack(side="left", padx=4)
        wrap = tk.Frame(self, bg=TH.PANEL, highlightbackground=TH.LINE, highlightthickness=1)
        wrap.pack(fill="both", expand=True, padx=16, pady=16)
        self.tv = ttk.Treeview(wrap, columns=[c[0] for c in self.COLS], show="headings", selectmode="browse")
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("site", "obj") else "center", stretch=k == "site")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.tv.identify_row(e.y) and self.open())
        self.tv.bind("<Return>", lambda _: self.open())
        self.empty = tk.Label(wrap, bg=TH.PANEL, fg=TH.MUTED, font=F, justify="left",
                              text="받은 보고서가 없습니다.\n\n1. 어플의 정기점검에서 보고서를 열고 [파일 만들기]를 누릅니다.\n2. [PC 프로그램용 자료]를 골라 이 PC로 보냅니다.\n3. 여기서 [초안 받기]를 눌러 그 파일을 고릅니다.")
        self.load()

    def load(self, pick=None):
        self.tv.delete(*self.tv.get_children())
        for R in self.app.store.all():
            d, rep = R.d, R.d["report"]
            n = len(CT.missing(R))
            self.tv.insert("", "end", iid=d["key"], values=(rep["site"] + ("  (연습)" if d.get("demo") else ""), rep["obj"], rep["r"], rep["act"].replace("-", "."), f"{n}개" if n else "없음", d["state"], d["saved"][:16]))
        L = self.tv.get_children()
        if L:
            self.empty.place_forget()
            self.tv.selection_set(pick if pick in L else L[0])
            self.tv.focus(self.tv.selection()[0])
        else:
            self.empty.place(relx=0.5, rely=0.45, anchor="center")

    def key(self):
        s = self.tv.selection()
        if not s:
            messagebox.showinfo("정기점검", "보고서를 먼저 골라 주세요.", parent=self)
        return s[0] if s else None

    def open(self):
        k = self.key()
        if k:
            self.app.open(k)

    def receive(self, path=None):
        path = path or filedialog.askopenfilename(parent=self, title="어플에서 만든 PC 프로그램용 자료", filetypes=[("보고서 자료", "*.zip"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            self.config(cursor="watch")
            self.update_idletasks()
            j, pics = read_zip(path)
            if self.app.store.has(j["key"]) and not messagebox.askyesno("초안 받기", f"이미 받은 보고서입니다.\n{j['report'].get('site')}  {j['report'].get('obj')}  {j['report'].get('r')}\n\n"
                                                                       "새 자료로 바꿀까요?\n평가, 글, 사진은 어플 것으로 바뀝니다. PC에서 넣은 사진, 첨부서류, 측정값, 자격은 그대로 옮깁니다.\n지금 것은 [보관함]에 남습니다.", parent=self):
                return
            R = self.app.store.install(j, pics)
        except (DraftError, OSError) as e:
            messagebox.showerror("초안 받기", str(e), parent=self)
            return
        finally:
            if self.winfo_exists():
                self.config(cursor="")
        self.app.open(R.d["key"])

    def remove(self):
        k = self.key()
        if k and messagebox.askyesno("목록에서 빼기", "이 보고서를 목록에서 뺄까요?\n[보관함]에서 다시 꺼낼 수 있습니다.", parent=self):
            try:
                self.app.store.trash(k)
            except OSError as e:
                messagebox.showerror("목록에서 빼기", f"옮기지 못했습니다. 열려 있는 파일을 닫고 다시 해 주세요.\n({e})", parent=self)
            self.load()

    def box(self):
        L = self.app.store.olds()
        if not L:
            messagebox.showinfo("보관함", "보관한 보고서가 없습니다.", parent=self)
            return
        w = tk.Toplevel(self)
        w.title("보관함")
        w.geometry("720x360")
        w.configure(bg=TH.SURFACE)
        w.transient(self.app.root)
        tv = ttk.Treeview(w, columns=("a", "b", "c"), show="headings", selectmode="browse")
        for k, t, n in (("a", "보고서", 420), ("b", "보관한 때", 140), ("c", "고친 때", 140)):
            tv.heading(k, text=t)
            tv.column(k, width=n, anchor="w" if k == "a" else "center")
        for n, R, at in L:
            rep = R.d["report"]
            tv.insert("", "end", iid=n, values=(f"{rep['site']}  {rep['obj']}  {rep['r']}", at, R.d["saved"][:16]))
        tv.selection_set(L[0][0])
        tv.pack(fill="both", expand=True, padx=12, pady=12)

        def back():
            s = tv.selection()
            if not s:
                return
            try:
                k = self.app.store.restore(s[0])
            except OSError as e:
                messagebox.showerror("보관함", f"꺼내지 못했습니다.\n({e})", parent=w)
                return
            w.destroy()
            self.load(k)
        b = tk.Frame(w, bg=TH.SURFACE)
        b.pack(fill="x", padx=12, pady=(0, 12))
        tk.Label(b, text="같은 회차가 목록에 있으면 그것을 대신 보관합니다.", bg=TH.SURFACE, fg=TH.MUTED, font=F).pack(side="left")
        ttk.Button(b, text="목록으로 꺼내기", style="Accent.TButton", command=back).pack(side="right")


# ================================================================== 편집 창이 열려 있는 동안
class EditPage(tk.Frame):
    """보고서는 편집 창(web/)에서 고침.  여기서는 창을 띄우고, 창이 닫히면 목록으로 돌아감"""
    def __init__(self, app, R):
        super().__init__(app.root, bg=TH.SURFACE)
        self.app, self.S = app, Session(R, app.store)
        rep = R.d["report"]
        app.bar(self, "  ".join(x for x in (rep["site"], rep["obj"], rep["r"]) if x), "편집 창에서 고치고 있습니다. 고친 것은 바로 저장됩니다")
        box = tk.Frame(self, bg=TH.SURFACE)
        box.place(relx=0.5, rely=0.45, anchor="center")
        self.msg = tk.Label(box, bg=TH.SURFACE, fg=TH.INK, font=F, justify="center")
        self.msg.pack(pady=(0, 14))
        r = tk.Frame(box, bg=TH.SURFACE)
        r.pack()
        ttk.Button(r, text="편집 창 다시 띄우기", command=self.show).pack(side="left", padx=4)
        ttk.Button(r, text="편집 마치고 목록으로", command=self.leave, style="Accent.TButton").pack(side="left", padx=4)
        self.S.start()
        self.show()
        self.job = self.after(1000, self.watch)

    def show(self):
        how = open_window(self.S, os.path.join(self.app.store.folder, ".window"))
        self.msg.config(text={"window": "보고서 편집 창을 열었습니다.\n편집 창을 닫으면 이 화면은 목록으로 돌아갑니다.", "browser": "보고서를 인터넷 창에서 열었습니다.\n그 창을 닫으면 이 화면은 목록으로 돌아갑니다.",
                              "": f"편집 창을 띄우지 못했습니다. 아래 주소를 엣지나 크롬에 붙여 넣어 주세요.\n{self.S.url()}"}[how])

    def watch(self):
        if self.S.closed():
            self.leave()
        else:
            self.job = self.after(1000, self.watch)

    def leave(self):
        key = self.S.E.R.d["key"]
        self.app.show_list()
        self.app.page.load(key)

    def destroy(self):
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        self.S.stop()
        super().destroy()


def open_inspection_report(parent=None, username=""):
    """StrCAD 런처에서 창으로 열기 → App"""
    win = tk.Toplevel(parent) if parent is not None else tk.Tk()
    app = App(win, username)
    win.lift()
    win.focus_force()
    return app
