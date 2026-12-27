# -*- coding: utf-8 -*-
"""정기점검 최종보고서 화면 (StrCAD 런처 첫 화면의 '정기점검')

목록  : [초안 받기] 어플의 PC 프로그램용 자료(.zip) → 보고서 목록 → 두 번 누르면 열림.  ListPage
보고서: 왼쪽 목차와 빠진 것 · 가운데 미리보기(누르면 그 자리를 고침) · 오른쪽 입력칸 · 위 [한글에서 마무리] [한글] [워드] [PDF].  EditPage
    오른쪽 입력칸은 go(고칠 곳)마다 form_…():  항목 id → form_item · old-… → form_old · x-… → form_front · c:… → form_con · a:… → form_act
                                               i:info · i:org · i:men · i:refs · i:sheet → form_info · form_org · form_men · form_refs · form_sheet
    [한글에서 마무리] → in_hangul(): 최종본(.hwpx)을 한글로 열고 도우미 창(hwp_side.py)을 붙임. 그 뒤로는 그 한글 파일이 원본
    고치면 changed() → 0.5초 뒤 저장하고 미리보기를 다시 그림
"""
import copy
import io
import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from cad_analysis import theme as TH

from . import content as CT
from . import hwp_work, out_doc, out_pdf
from .draft import DONE, WORK, DraftError, Store, read_zip
from .report import PAGE

F, FB, FT = (TH.FAM, 10), (TH.FAM, 10, "bold"), (TH.FAM, 14, "bold")
PIC_TYPES = [("사진", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff"), ("모든 파일", "*.*")]
RCOL = {"양호": TH.OK, "보완": TH.NG, "해당 없음": TH.MUTED}
WAIT = 500                                                    # 고친 뒤 저장 · 다시 그리기까지 (ms)


def _open_file(path):
    if os.name == "nt":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def norm_date(t):
    """'2027.1.8' · '20270108' → '2027-01-08'.  빈 글 = '',  날짜가 아니면 None"""
    t = str(t or "").strip()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{4})\s*[-./년]?\s*(\d{1,2})\s*[-./월]?\s*(\d{1,2})\s*[.일]?", t)
    try:
        return date(*map(int, m.groups())).isoformat() if m else None
    except ValueError:
        return None


class Scroll(tk.Frame):
    """세로로 밀어 보는 칸 (안에 넣을 곳 = self.body)"""
    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=bg)
        w = self.cv.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", lambda _: self.cv.configure(scrollregion=(0, 0, 1, max(self.body.winfo_reqheight(), 1))))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(w, width=e.width))


class App:
    def __init__(self, root, username="", store=None):
        self.root, self.user, self.store, self.page = root, username, store or Store(), None
        TH.ensure(root)
        st = ttk.Style(root)                                  # 흰 바탕 위의 버튼 (입력칸)
        st.configure("Side.TButton", background=TH.SEL_BG, foreground=TH.SEL_INK, bordercolor=TH.SEL_LINE, relief="solid", borderwidth=1, padding=(8, 4))
        st.map("Side.TButton", background=[("active", TH.PRESS), ("disabled", TH.SOFT)], foreground=[("disabled", TH.FAINT)])
        root.title("StrCAD - 정기점검")
        root.geometry("1480x900")
        root.minsize(1100, 640)
        root.configure(bg=TH.SURFACE)
        try:
            TH.set_icon(root)
        except Exception:  # noqa: BLE001
            pass
        root.protocol("WM_DELETE_WINDOW", self.close)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.bind(ev, self._wheel)
        self.show_list()

    def _wheel(self, e):
        """마우스가 올라간 칸을 밈"""
        w = self.root.winfo_containing(e.x_root, e.y_root)
        n = -1 if getattr(e, "num", 0) == 4 or e.delta > 0 else 1
        while w is not None:
            if isinstance(w, (ttk.Treeview, tk.Listbox, tk.Text)):
                return
            if isinstance(w, tk.Canvas) and w.cget("scrollregion"):
                if w.yview() != (0.0, 1.0):
                    w.yview_scroll(n * 3, "units")
                return
            w = getattr(w, "master", None)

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

    def close(self):
        if isinstance(self.page, EditPage) and not self.page.leave():
            return
        self.root.destroy()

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


# ================================================================== 보고서 마무리
class EditPage(tk.Frame):
    def __init__(self, app, R):
        super().__init__(app.root, bg=TH.SURFACE)
        self.app, self.R, self.go = app, R, "i:info"
        self.job = self.pdf = self.side_win = None            # 저장 예약 · 미리보기 PDF
        self.hist, self.last = [], copy.deepcopy(R.d)
        self.hits, self.tops, self.shown, self.imgs, self.scale, self.busy = [], [], {}, [], 1.0, False
        rep = R.d["report"]
        left, right, self.sub = app.bar(self, "", "")
        self.title = self.sub.master.winfo_children()[0]
        ttk.Button(left, text="← 목록", command=self.to_list).pack()
        self.undo_b = ttk.Button(right, text="되돌리기", command=self.undo, state="disabled")
        self.undo_b.pack(side="left", padx=(0, 12))
        self.done_b = ttk.Button(right, command=self.toggle_done)
        self.done_b.pack(side="left", padx=(0, 12))
        self.han_b = ttk.Button(right, text="한글에서 마무리", command=self.in_hangul, style="Accent.TButton")
        self.han_b.pack(side="left", padx=(0, 12))
        self.out_b = [ttk.Button(right, text=t, command=lambda e=e: self.export(e)) for t, e in (("한글", "hwpx"), ("워드", "docx"), ("PDF", "pdf"))]
        for b in self.out_b:
            b.pack(side="left", padx=2)

        body = tk.PanedWindow(self, orient="horizontal", bg=TH.LINE, sashwidth=5, bd=0)
        body.pack(fill="both", expand=True)
        # 왼쪽: 목차 · 빠진 것
        lf = tk.Frame(body, bg=TH.PANEL)
        self.miss_t = tk.Label(lf, font=FB, bg=TH.PANEL, anchor="w")
        self.miss_t.pack(fill="x", padx=10, pady=(10, 4))
        mf = tk.Frame(lf, bg=TH.PANEL)
        mf.pack(fill="both", expand=True, padx=(10, 4))
        self.miss = tk.Listbox(mf, font=F, activestyle="none", exportselection=False, highlightthickness=0, bg=TH.PANEL, selectbackground=TH.SEL_BG, selectforeground=TH.SEL_INK, bd=0)
        sb = ttk.Scrollbar(mf, command=self.miss.yview)
        self.miss.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.miss.pack(fill="both", expand=True)
        self.miss.bind("<<ListboxSelect>>", lambda _: self.miss.curselection() and self.jump(self.miss_go[self.miss.curselection()[0]]))
        tk.Label(lf, text="목차", font=FB, bg=TH.PANEL, anchor="w").pack(fill="x", padx=10, pady=(12, 4))
        tf = tk.Frame(lf, bg=TH.PANEL)
        tf.pack(fill="both", expand=True, padx=(10, 4), pady=(0, 10))
        self.toc = ttk.Treeview(tf, columns=("p",), show="tree", selectmode="browse")
        self.toc.column("#0", width=210)
        self.toc.column("p", width=34, anchor="e", stretch=False)
        sb = ttk.Scrollbar(tf, command=self.toc.yview)
        self.toc.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.toc.pack(fill="both", expand=True)
        self.toc.bind("<<TreeviewSelect>>", self.on_toc)
        # 가운데: 미리보기
        cf = tk.Frame(body, bg="#8A93A3")
        self.cv = tk.Canvas(cf, bg="#8A93A3", highlightthickness=0)
        sb = ttk.Scrollbar(cf, command=self.cv.yview)
        self.cv.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self.after_idle(self.paint)))
        sb.pack(side="right", fill="y")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", self.on_size)
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<Motion>", lambda e: self.cv.config(cursor="hand2" if self.hit(e) else ""))
        # 오른쪽: 입력칸
        rf = tk.Frame(body, bg=TH.PANEL)
        nav = tk.Frame(rf, bg=TH.SOFT)
        nav.pack(fill="x")
        for t, g in (("보고서 정보", "i:info"), ("점검기관", "i:org"), ("기술진", "i:men"), ("첨부서류", "i:refs"), ("결론", "c:all")) + ((("측정값", "i:sheet"),) if R.d["form"]["sheets"] else ()):
            ttk.Button(nav, text=t, command=lambda g=g: self.jump(g), width=-4, style="Side.TButton").pack(side="left", padx=2, pady=6)
        self.side = Scroll(rf, TH.PANEL)
        self.side.pack(fill="both", expand=True)
        body.add(lf, width=280, minsize=200)
        body.add(cf, width=740, minsize=380, stretch="always")
        body.add(rf, width=470, minsize=430)
        self.title.config(text="  ".join(x for x in (rep["site"], rep["obj"], rep["r"]) if x))
        self.rebuild()
        self.form()

    # ------------------------------------------------------------------ 저장 · 다시 그리기
    def changed(self):
        """내용을 고친 뒤 부름"""
        if self.R.d["state"] == DONE:
            self.R.d["state"] = WORK
        self.sub.config(text="고치는 중")
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(WAIT, self.flush)

    def flush(self):
        """저장 → 미리보기.  저장하지 못하면 False"""
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        if self.R.d != self.last:
            try:
                self.R.save()
                self.app.store.remember(self.R)
            except OSError as e:
                self.sub.config(text="저장하지 못함")
                messagebox.showerror("저장", f"저장하지 못했습니다. 디스크 공간을 확인해 주세요.\n({e})", parent=self)
                return False
            self.hist.append(self.last)
            del self.hist[:-50]
            self.last = copy.deepcopy(self.R.d)
        self.rebuild()
        if self.side_win is not None:
            self.side_win.refresh()
        return True

    def undo(self):
        if not self.flush() or not self.hist:
            return
        self.R.d = self.hist.pop()
        try:
            self.R.save()
        except OSError as e:
            messagebox.showerror("저장", f"저장하지 못했습니다.\n({e})", parent=self)
        self.last = copy.deepcopy(self.R.d)
        self.rebuild()
        self.form()
        if self.side_win is not None:
            self.side_win.refresh()

    def leave(self):
        """닫기 전에: 저장하고 True.  저장이 안 되면 물어봄"""
        if self.busy:
            messagebox.showinfo("보고서", "파일을 만들고 있습니다. 끝난 뒤에 닫아 주세요.", parent=self)
            return False
        self.focus_set()
        self.update_idletasks()
        if self.side_win is not None:
            if not messagebox.askyesno("한글", "한글에서 고치던 최종본을 저장하고 한글을 닫을까요?", parent=self) or not self.side_win.finish():
                return False
        return self.flush() or messagebox.askyesno("보고서", "저장하지 못한 내용이 있습니다. 그대로 닫을까요?", parent=self)

    def to_list(self):
        if self.leave():
            self.app.show_list()
            self.app.page.load(self.R.d["key"])

    def destroy(self):
        if self.job:
            self.after_cancel(self.job)
        if self.pdf is not None:
            self.pdf.close()
            self.pdf = None
        super().destroy()

    def toggle_done(self):
        if not self.flush():
            return
        d, n = self.R.d, len(CT.missing(self.R))
        if d["state"] != DONE and n and not messagebox.askyesno("완료", f"빠진 것이 {n}개 있습니다. 그래도 완료로 표시할까요?", parent=self):
            return
        d["state"] = WORK if d["state"] == DONE else DONE
        self.flush()

    def rebuild(self):
        import pypdfium2 as pdfium
        R, b = self.R, io.BytesIO()
        self.M = CT.model(R)
        try:
            self.hits = out_pdf.pdf(self.M, b, lambda p: R.thumb(p["key"]))
        except (OSError, RuntimeError) as e:
            self.sub.config(text=f"미리보기를 그리지 못했습니다: {e}")
            return
        if self.pdf is not None:
            self.pdf.close()
        self.pdf = pdfium.PdfDocument(b.getvalue())
        self.layout()
        miss = CT.missing(R)
        self.miss_go = [g for g, _ in miss]
        self.miss_t.config(text=f"빠진 것 {len(miss)}개" if miss else "빠진 것 없음", fg=TH.NG if miss else TH.OK)
        y = self.miss.yview()[0]
        self.miss.delete(0, "end")
        for _, t in miss:
            self.miss.insert("end", " " + t)
        self.miss.yview_moveto(y)
        toc = [(x, lv, p) for x, lv, p in self.M["toc"]]
        if toc != getattr(self, "_toc", None):
            self._toc, up = toc, ""
            self.toc.delete(*self.toc.get_children())
            for i, (x, lv, p) in enumerate(toc):
                it = self.toc.insert(up if lv > 1 else "", "end", iid=str(i), text=x, values=(p,), open=True)
                up = it if lv == 1 else up
        st = R.d["state"]
        self.done_b.config(text="다시 작성 중으로" if st == DONE else "완료로 표시")
        self.sub.config(text=f"{st} · 저장됨 {R.d['saved'][11:16]}" + (f" · {len(self.M['pages'])}쪽"))
        self.undo_b.config(state="normal" if self.hist else "disabled")

    # ------------------------------------------------------------------ 미리보기
    def on_size(self, e):
        s = max(1.2, (e.width - 28) / PAGE["w"])
        if abs(s - self.scale) > 0.01:
            at, self.scale = self.cv.yview()[0], s
            self.layout()
            self.cv.yview_moveto(at)

    def layout(self):
        """쪽 자리 잡기 (그림은 보이는 쪽만 paint 에서)"""
        if self.pdf is None:
            return
        cv, s = self.cv, self.scale
        w, h = round(PAGE["w"] * s), round(PAGE["h"] * s)
        x = max(8, (cv.winfo_width() - w) // 2)
        cv.delete("all")
        self.shown, self.imgs, self.tops = {}, [], [10 + i * (h + 12) for i in range(len(self.pdf))]
        for y in self.tops:
            cv.create_rectangle(x, y, x + w, y + h, fill="white", outline="")
        self.x0 = x
        cv.configure(scrollregion=(0, 0, w, self.tops[-1] + h + 10), yscrollincrement=20)
        self.mark()
        self.paint()

    def paint(self):
        if self.pdf is None or not self.tops:
            return
        from PIL import ImageTk
        cv, h = self.cv, PAGE["h"] * self.scale
        a, b = cv.canvasy(0) - h * 0.3, cv.canvasy(cv.winfo_height()) + h * 0.3
        for i, y in enumerate(self.tops):
            see = y + h > a and y < b
            if see and i not in self.shown:
                im = ImageTk.PhotoImage(self.pdf[i].render(scale=self.scale * 25.4 / 72).to_pil(), master=cv)
                self.shown[i] = (im, cv.create_image(self.x0, y, anchor="nw", image=im))
                cv.tag_raise("mark")
            elif not see and i in self.shown and len(self.shown) > 8:
                cv.delete(self.shown.pop(i)[1])

    def mark(self, scroll=False):
        """지금 고치는 자리에 파란 테두리"""
        self.cv.delete("mark")
        s, first = self.scale, None
        for i, H in enumerate(self.hits):
            for x0, y0, x1, y1, g in H:
                if g == self.go and i < len(self.tops):
                    y = self.tops[i]
                    self.cv.create_rectangle(self.x0 + x0 * s, y + y0 * s, self.x0 + x1 * s, y + y1 * s, outline=TH.ACCENT, width=2, tags="mark")
                    big = (y1 - y0, y + y0 * s)
                    # 같은 것이 여러 곳에 있으면(요약문 · 표 · 사진) 제2장의 표부터
                    if first is None or (self.go in self.ids() and self.where(i) and not first[1]):
                        first = (big[1], self.where(i))
        if scroll and first:
            H = float(self.cv.cget("scrollregion").split()[3])
            self.cv.yview_moveto(max(0, first[0] - self.cv.winfo_height() * 0.3) / H)

    def ids(self):
        return {c["id"] for c in self.R.d["checks"]}

    def where(self, i):
        """이 쪽이 제2장부터인가"""
        return i + 1 >= next((p for x, _, p in self.M["toc"] if x.startswith("제2장")), 0)

    def hit(self, e):
        y, x = self.cv.canvasy(e.y), e.x
        for i, t in enumerate(self.tops):
            if t <= y < t + PAGE["h"] * self.scale and i < len(self.hits):
                mx, my = (x - self.x0) / self.scale, (y - t) / self.scale
                return next((g for x0, y0, x1, y1, g in self.hits[i] if x0 <= mx <= x1 and y0 <= my <= y1), None)
        return None

    def on_click(self, e):
        g = self.hit(e)
        if g:
            self.jump(g, scroll=False)

    def on_toc(self, _):
        s = self.toc.selection()
        if s:
            p = self._toc[int(s[0])][2] - 1
            self.cv.yview_moveto(max(0, self.tops[p] - 6) / float(self.cv.cget("scrollregion").split()[3]))

    # ------------------------------------------------------------------ 입력칸 공통
    def jump(self, go, scroll=True):
        if not go:
            return
        if self.job:                                          # 치던 글을 먼저 저장
            self.flush()
        self.go = go
        self.form()
        self.mark(scroll)

    def form(self):
        for w in self.side.body.winfo_children():
            w.destroy()
        self._pics = []
        g, d = self.go, self.R.d
        c = next((c for c in d["checks"] if c["id"] == g), None)
        kind, _, arg = g.partition(":")
        if c:
            self.form_item(c)
        elif g.startswith("old-") and d.get("prev"):
            self.form_old(next(o for o in d["prev"]["list"] if "old-" + o["id"] == g))
        elif g.startswith("x-"):
            self.form_front(g)
        elif kind == "c":
            self.form_con(arg)
        elif kind == "a":
            self.form_act(next(c for c in d["checks"] if c["id"] == arg))
        else:
            {"info": self.form_info, "org": self.form_org, "men": self.form_men, "refs": self.form_refs, "sheet": self.form_sheet}.get(arg, self.form_info)()
        def paint(w):
            for x in w.winfo_children():
                if x.winfo_class() == "TButton":
                    x.config(style="Side.TButton")
                paint(x)
        paint(self.side.body)
        self.side.cv.yview_moveto(0)

    def redo(self):
        """입력칸을 다시 만들고 저장 예약 (사진을 넣고 뺄 때)"""
        self.changed()
        y = self.side.cv.yview()[0]
        self.form()
        self.side.update_idletasks()
        self.side.cv.yview_moveto(y)

    def head(self, t, sub=""):
        tk.Label(self.side.body, text=t, font=FT, bg=TH.PANEL, fg=TH.INK, anchor="w", justify="left", wraplength=420).pack(fill="x", padx=14, pady=(14, 2))
        if sub:
            self.hint(sub)

    def hint(self, t, fg=TH.MUTED):
        tk.Label(self.side.body, text=t, font=(TH.FAM, 9), bg=TH.PANEL, fg=fg, anchor="w", justify="left", wraplength=420).pack(fill="x", padx=14, pady=(0, 4))

    def label(self, t, parent=None):
        tk.Label(parent or self.side.body, text=t, font=FB, bg=TH.PANEL, anchor="w").pack(fill="x", padx=14 if parent is None else 0, pady=(10, 3))

    def row(self, **kw):
        r = tk.Frame(self.side.body, bg=TH.PANEL)
        r.pack(fill="x", padx=14, **kw)
        return r

    def entry(self, t, value, put, isdate=False):
        """한 줄 입력칸.  put(글) 로 바로 넣음"""
        self.label(t)
        return self.box(self.side.body, value, put, isdate, padx=14)

    def box(self, parent, value, put, isdate=False, width=None, **pk):
        v = tk.StringVar(self, value=value or "")
        e = tk.Entry(parent, textvariable=v, font=F, relief="flat", bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT, **({"width": width} if width else {}))
        e.pack(**dict({"fill": "x", "ipady": 5}, **pk))
        e.var = v                                             # 값이 사라지지 않게 붙들어 둠

        def on(*_):
            s = v.get()
            if isdate:
                s = norm_date(s)
                e.config(highlightbackground=TH.NG if s is None else TH.LINE2, highlightcolor=TH.NG if s is None else TH.ACCENT)
                if s is None:
                    return
            put(s)
            self.changed()
        v.trace_add("write", on)
        if isdate:
            def out(_):
                s = norm_date(v.get())
                if s and s != v.get():
                    v.set(s)
            e.bind("<FocusOut>", out)
        return e

    def area(self, value, put, h=4):
        t = tk.Text(self.side.body, height=h, font=F, wrap="word", undo=True, relief="flat", bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT, padx=6, pady=5, spacing1=2, spacing3=2)
        t.insert("1.0", value)
        t.edit_reset()
        t.edit_modified(False)
        t.pack(fill="x", padx=14)

        def on(_):
            if t.edit_modified():
                t.edit_modified(False)
                put(t.get("1.0", "end-1c"))
                self.changed()
        t.bind("<<Modified>>", on)
        return t

    def set_area(self, t, value):
        """자동 글이 바뀌었을 때 칸에만 반영 (직접 고친 것으로 치지 않음)"""
        b = t.bind("<<Modified>>")
        t.unbind("<<Modified>>")
        t.delete("1.0", "end")
        t.insert("1.0", value)
        t.edit_modified(False)
        t.update_idletasks()
        t.bind("<<Modified>>", b)

    # ---------------- 사진
    def ask(self, title, types=PIC_TYPES, many=True):
        r = (filedialog.askopenfilenames if many else filedialog.askopenfilename)(parent=self, title=title, filetypes=types)
        return list(r) if many and r else [r] if r else []

    def add(self, paths, fn):
        """파일마다 fn(경로).  못 연 것은 알림 → 넣은 것들"""
        ok, bad = [], []
        self.app.root.config(cursor="watch")
        self.app.root.update_idletasks()
        for p in paths:
            try:
                ok.append(fn(p))
            except DraftError as e:
                bad.append(str(e))
            except OSError as e:
                bad.append(f"{os.path.basename(p)}: 저장하지 못했습니다 ({e})")
        self.app.root.config(cursor="")
        if bad:
            messagebox.showwarning("파일 넣기", "\n\n".join(bad), parent=self)
        return ok

    def thumb(self, parent, f, side):
        from PIL import Image, ImageTk
        with Image.open(self.R.thumb(f)) as im:
            im.thumbnail((side, side))
            p = ImageTk.PhotoImage(im, master=self)
        self._pics.append(p)
        b = tk.Label(parent, image=p, bg=TH.PANEL, cursor="hand2")
        b.bind("<Button-1>", lambda _: _open_file(self.R.file(f)))
        return b

    def photos(self, key, one=False, name="사진"):
        """이 자리의 사진: 추가 · 빼기 · 대표사진"""
        put = self.R.d["put"]
        L = [f for f in put.get(key, []) if self.R.pic(f)]
        self.label(name if one else f"{name} {len(L)}장")
        for i, f in enumerate(L):
            r = self.row(pady=3)
            self.thumb(r, f, 150).pack(side="left")
            b = tk.Frame(r, bg=TH.PANEL)
            b.pack(side="left", padx=10)
            if i == 0 and len(L) > 1:
                tk.Label(b, text="대표사진", font=FB, bg=TH.PANEL, fg=TH.ACCENT).pack(anchor="w", pady=2)
            elif i:
                ttk.Button(b, text="대표사진으로", command=lambda f=f: (put.__setitem__(key, [f] + [x for x in put[key] if x != f]), self.redo())).pack(anchor="w", pady=2)
            ttk.Button(b, text="빼기", command=lambda f=f: (put.__setitem__(key, [x for x in put[key] if x != f]), self.redo())).pack(anchor="w", pady=2)

        def into(fs):
            if fs:
                put[key] = fs[:1] + [f for f in put.get(key, []) if f not in fs] if one else put.get(key, []) + [f for f in fs if f not in put.get(key, [])]
                self.redo()
        r = self.row(pady=6)
        ttk.Button(r, text="PC에서 넣기", command=lambda: into(self.add(self.ask("사진 넣기", many=not one), self.R.add_photo))).pack(side="left")
        n = len(self.R.left())
        if n:
            ttk.Button(r, text=f"남은 사진에서 고르기 ({n})", command=lambda: self.pick_left(lambda f: into([f]))).pack(side="left", padx=6)

    def pick_left(self, done):
        """보고서에 넣지 않은 사진 가운데 고르기 (누르면 바로 들어감)"""
        from PIL import Image, ImageTk
        w = tk.Toplevel(self)
        w.title("남은 사진")
        w.geometry("760x560")
        w.transient(self.app.root)
        tk.Label(w, text="넣을 사진을 누르세요.", font=F, bg=TH.PANEL, anchor="w").pack(fill="x", ipady=8, ipadx=12)
        sc = Scroll(w, TH.PANEL)
        sc.pack(fill="both", expand=True)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            w.bind(ev, lambda e: sc.cv.yview_scroll(-3 if getattr(e, "num", 0) == 4 or e.delta > 0 else 3, "units"))
        sc.keep = []
        for i, f in enumerate(self.R.left()):
            with Image.open(self.R.thumb(f)) as im:
                im.thumbnail((170, 170))
                p = ImageTk.PhotoImage(im, master=w)
            sc.keep.append(p)
            b = tk.Label(sc.body, image=p, bg=TH.PANEL, cursor="hand2")
            b.grid(row=i // 4, column=i % 4, padx=6, pady=6)
            b.bind("<Button-1>", lambda _, f=f: (w.destroy(), done(f)))

    # ------------------------------------------------------------------ 항목
    def steps(self, i, order):
        r = self.row(pady=(12, 0))
        ttk.Button(r, text="‹ 앞", width=6, command=lambda: self.jump(order[i - 1]), state="normal" if i else "disabled").pack(side="left")
        ttk.Button(r, text="다음 ›", width=6, command=lambda: self.jump(order[i + 1]), state="normal" if i + 1 < len(order) else "disabled").pack(side="right")

    def order(self):
        d = self.R.d
        return [x for s in d["secs"] for x in [c["id"] for c in d["checks"] if c["sec"] == s["id"]] + ["c:" + s["id"]]] + ["c:all", "c:care"]

    def form_item(self, c):
        d, k, O = self.R.d, c["id"], self.order()
        self.steps(O.index(k), O)
        self.head(f"{c['no']}. {c['n']}", c["q"])
        self.label("평가")
        v, r = tk.StringVar(self, value=d["rate"].get(k, "")), self.row()
        r.var = v

        def rate():
            d["rate"][k] = v.get()
            d["my"].pop(k, None)
            self.redo()
        for x in CT.RATES:
            tk.Radiobutton(r, text=x, value=x, variable=v, command=rate, indicatoron=False, font=FB, width=10, pady=6, relief="flat", bd=0, bg=TH.CHIP, fg=TH.INK, selectcolor=RCOL[x],
                           activebackground=TH.HOVER, highlightthickness=1, highlightbackground=TH.LINE).pack(side="left", padx=(0, 5))
        for b in r.winfo_children():
            if b.cget("value") == v.get():
                b.config(fg="white", activeforeground=TH.INK)

        def fresh():
            """보완할 내용을 고치면 조사 결과의 자동 글도 따라 바뀜"""
            d["my"].pop(k, None)
            self.set_area(ta, CT.text(self.R, c))
        if d["rate"].get(k) == "보완":
            self.entry("보완할 내용", d["note"].get(k), lambda s: (d["note"].__setitem__(k, s), fresh()))
            self.entry("조치 방법", d["fixes"].get(k) or c["fix"], lambda s: d["fixes"].__setitem__(k, "" if s.strip() == c["fix"] else s))
        self.label("조사 결과 (보고서에 들어가는 글)")
        ta = self.area(CT.text(self.R, c), lambda s: d["my"].__setitem__(k, s), 3)
        self.auto_b(k, d["my"])
        if d["rate"].get(k) == "해당 없음":
            self.hint("해당 없음으로 평가한 항목의 사진은 보고서에 나오지 않습니다.")
        self.photos(k)
        if d["rate"].get(k) == "보완":
            r = self.row(pady=8)
            ttk.Button(r, text="조치 확인서 채우기", command=lambda: self.jump("a:" + k)).pack(side="left")

    def auto_b(self, k, bag):
        r = self.row(pady=4)
        ttk.Button(r, text="자동 문구로", command=lambda: k in bag and (bag.pop(k), self.redo())).pack(side="left")

    def form_con(self, k):
        d, O = self.R.d, self.order()
        self.steps(O.index("c:" + k), O)
        self.head(CT.con_name(self.R, k), "한 줄이 한 항목으로 들어갑니다." if k == "care" else "평가에 맞춰 저절로 쓰입니다. 직접 고치면 고친 글이 들어갑니다.")
        self.area(CT.con(self.R, k), lambda s: d["con"].__setitem__(k, s), 12)
        self.auto_b(k, d["con"])

    def form_old(self, o):
        self.head(o["n"], f"{self.R.d['prev']['r']} 지적: {o['was']}")
        self.label("조치 결과")
        v, r = tk.StringVar(self, value=o["fix"]), self.row()
        r.var = v
        for x, t in (("조치됨", "조치됨"), ("아직", "조치 안 됨")):
            ttk.Radiobutton(r, text=t, value=x, variable=v, style="Toolbutton", command=lambda: (o.__setitem__("fix", v.get()), self.redo())).pack(side="left", padx=(0, 6))
        if o["fix"] == "아직" and self.R.d["rate"].get(o["id"]) == "양호":
            self.hint("이번 평가가 양호로 되어 있습니다. 항목 평가도 확인해 주세요.", TH.NG)
        self.label("지난 사진")
        r = self.row()
        if self.R.pic(o["before"]):
            self.thumb(r, o["before"], 150).pack(side="left")

        def put():
            fs = self.add(self.ask("지난 사진", many=False), self.R.add_photo)
            if fs:
                o["before"] = fs[0]
                self.redo()
        ttk.Button(r, text="사진 바꾸기" if o["before"] else "PC에서 넣기", command=put).pack(side="left", padx=(10 if o["before"] else 0, 0))
        self.photos("old-" + o["id"], name="이번(조치 뒤) 사진")
        if not self.R.d["put"].get("old-" + o["id"]) and CT.shots(self.R, o["id"]):
            self.hint("비워 두면 이번 점검 항목의 대표사진이 들어갑니다.")

    def form_front(self, k):
        self.head("위치도" if k == "x-map" else "전경사진", "지도를 캡처한 그림이나 현장 사진을 넣습니다." if k == "x-map" else "점검 대상이 모두 보이는 사진을 넣습니다.")
        self.photos(k, one=True)

    def form_act(self, c):
        A = self.R.d["acts"].setdefault(c["id"], {})
        self.head(f"조치 확인서 · {c['no']}. {c['n']}", "비워 두면 시공자가 적고 사진을 붙이는 빈칸으로 나옵니다.")
        self.entry("조치한 날 (예: 2027-01-05)", A.get("day"), lambda s: A.__setitem__("day", s), isdate=True)
        self.entry("확인한 사람", A.get("who"), lambda s: A.__setitem__("who", s))
        for k, t in (("before", "조치 전 사진"), ("after", "조치 후 사진")):
            self.label(t)
            r = self.row()
            if self.R.pic(A.get(k)):
                self.thumb(r, A[k], 150).pack(side="left", padx=(0, 10))
                ttk.Button(r, text="빼기", command=lambda k=k: (A.__setitem__(k, ""), self.redo())).pack(side="left", padx=(0, 6))

            def put(k=k):
                fs = self.add(self.ask(t, many=False), self.R.add_photo)
                if fs:
                    A[k] = fs[0]
                    self.redo()
            ttk.Button(r, text="PC에서 넣기", command=put).pack(side="left")
            L = CT.shots(self.R, c["id"])
            if k == "before" and L and A.get(k) != L[0]:
                ttk.Button(r, text="점검 사진 쓰기", command=lambda: (A.__setitem__("before", L[0]), self.redo())).pack(side="left", padx=6)

    # ------------------------------------------------------------------ 정보 · 기관 · 기술진 · 첨부 · 측정값
    def form_info(self):
        d, rep, inf = self.R.d, self.R.d["report"], self.R.d["inf"]
        self.head("보고서 정보", "비워 두면 보고서에 ○○○○로 나옵니다.")

        def title(k, s):
            rep[k] = s
            self.title.config(text="  ".join(x for x in (rep["site"], rep["obj"], rep["r"]) if x))
        self.entry("제출일 (예: 2027-01-08)", inf.get("date"), lambda s: inf.__setitem__("date", s), isdate=True)
        self.entry("용역(현장) 이름", rep["site"], lambda s: title("site", s))
        self.entry("시공자 (제출문의 받는 회사)", rep["con"], lambda s: title("con", s))
        self.entry("점검일", rep["act"], lambda s: rep.__setitem__("act", s), isdate=True)
        must, meas = CT.info_fields(self.R)
        for k, t in must[1:] + meas:
            self.entry(t, inf.get(k), lambda s, k=k: inf.__setitem__(k, s))
        if meas:
            self.hint("측정값을 적으면 사용장비와 기본조사 결과에 들어갑니다.")

    def form_org(self):
        d = self.R.d
        self.head("점검기관", "한 번 적으면 다음 보고서에도 들어갑니다.")
        self.entry(CT.ORG[0][1], d["report"]["org"], lambda s: d["report"].__setitem__("org", s))
        for k, t in CT.ORG[1:4]:
            self.entry(t, d["inf"].get(k), lambda s, k=k: d["inf"].__setitem__(k, s))

    def form_men(self):
        d = self.R.d
        rep, inf = d["report"], d["inf"]
        self.head("참여기술진", "자격은 사람마다 기억해 다음 보고서에 채웁니다.")
        lic = self.app.store.company()["lic"]
        self.entry("책임기술자", rep["lead"], lambda s: rep.__setitem__("lead", s))
        self.entry("책임기술자 자격", inf.get("licLead"), lambda s: inf.__setitem__("licLead", s))
        for i, m in enumerate(rep["men"]):
            r = self.row(pady=(14, 0))
            tk.Label(r, text=f"참여기술자 {i + 1}" + (" (보고서 작성)" if not i else ""), font=FB, bg=TH.PANEL, fg=TH.ACCENT).pack(side="left")
            ttk.Button(r, text="빼기", command=lambda i=i: (rep["men"].pop(i), self.redo())).pack(side="right")
            if i:
                ttk.Button(r, text="위로", command=lambda i=i: (self.men_first(i), self.redo())).pack(side="right", padx=4)
            self.entry("이름", m["n"], lambda s, m=m: m.__setitem__("n", s))

            def setlic(s, m=m, i=i):
                m["lic"] = s
                if not i:
                    inf["licAu"] = s
            self.entry("자격", m["lic"] or ("" if i else inf.get("licAu")) or "", setlic)
            self.entry("담당", m["work"] or ("현장조사" if i else "현장조사 · 작성"), lambda s, m=m: m.__setitem__("work", s))
        names = [n for n in lic if n != rep["lead"] and n not in [m["n"] for m in rep["men"]]]
        r = self.row(pady=14)
        ttk.Button(r, text="+ 참여기술자", command=lambda: (rep["men"].append({"n": "", "lic": "", "work": ""}), self.redo())).pack(side="left")
        for n in names[:3]:
            ttk.Button(r, text="+ " + n, command=lambda n=n: (rep["men"].append({"n": n, "lic": lic[n], "work": ""}), self.redo())).pack(side="left", padx=(6, 0))

    def men_first(self, i):
        """한 칸 위로. 맨 위 사람의 자격은 inf.licAu 에도 있으므로 함께 맞춤"""
        d = self.R.d
        men = d["report"]["men"]
        men[0]["lic"] = men[0]["lic"] or d["inf"].get("licAu") or ""
        men[i - 1], men[i] = men[i], men[i - 1]
        d["inf"]["licAu"] = men[0]["lic"]

    def form_refs(self):
        L = self.R.d["refs"]
        self.head("참고자료와 첨부서류", "PDF나 그림을 붙이면 보고서 맨 뒤에 한 쪽씩 들어가고 목차에도 나옵니다.")
        for i, x in enumerate(L):
            r = self.row(pady=(14, 2))
            tk.Label(r, text=f"{i + 1}.", font=FB, bg=TH.PANEL).pack(side="left")
            ttk.Button(r, text="빼기", command=lambda i=i: (not L[i]["files"] or messagebox.askyesno("첨부서류", "붙인 파일도 함께 뺄까요?", parent=self)) and (L.pop(i), self.redo())).pack(side="right")
            self.box(r, x["n"], lambda s, x=x: x.__setitem__("n", s), side="left", expand=True, padx=6)
            for f in x["files"]:
                q = self.row()
                tk.Label(q, text=f"    {f['name']} ({len(f['pages'])}쪽)", font=(TH.FAM, 9), bg=TH.PANEL, fg=TH.MUTED, anchor="w").pack(side="left")
                ttk.Button(q, text="✕", width=3, command=lambda x=x, f=f: (x["files"].remove(f), self.redo())).pack(side="right")

            def put(x=x):
                fs = self.add(self.ask("붙일 서류", [("PDF · 그림", "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff"), ("모든 파일", "*.*")]), self.R.add_doc)
                if fs:
                    x["files"].extend(fs)
                    self.redo()
            q = self.row(pady=2)
            ttk.Button(q, text="파일 붙이기", command=put).pack(side="left", padx=(20, 0))
        r = self.row(pady=14)
        ttk.Button(r, text="+ 자료", command=lambda: (L.append({"n": "", "files": []}), self.redo())).pack(side="left")

    def form_sheet(self):
        d = self.R.d
        self.head("측정값 표", "비워 둔 줄은 빈칸으로 나옵니다.")
        for _, name, n in d["form"]["sheets"]:
            self.label(name)
            V = d["sheets"].get(name) or []
            V = [(list(r) + [""] * 4)[:4] for r in V] + [[""] * 4 for _ in range(n - len(V))]
            g = self.row()
            for j, (t, w) in enumerate((("측정 위치", 15), ("설계값", 9), ("측정값", 9), ("판정", 9))):
                g.columnconfigure(j, weight=w)
                tk.Label(g, text=t, font=(TH.FAM, 9), bg=TH.PANEL, fg=TH.MUTED).grid(row=0, column=j, sticky="w")
            for i, row in enumerate(V):
                for j in range(4):
                    f = tk.Frame(g, bg=TH.PANEL)
                    f.grid(row=i + 1, column=j, sticky="ew", padx=(0, 3), pady=1)
                    self.box(f, row[j], lambda s, V=V, i=i, j=j, name=name: (V[i].__setitem__(j, s), d["sheets"].__setitem__(name, V)), width=5)
            r = self.row(pady=4)
            ttk.Button(r, text="+ 줄", command=lambda V=V, name=name: (V.append([""] * 4), d["sheets"].__setitem__(name, V), self.redo())).pack(side="left")

    # ------------------------------------------------------------------ 한글에서 마무리
    def in_hangul(self):
        """최종본을 한글로 열고 도우미 창을 붙임"""
        if self.side_win is not None:
            self.side_win.lift()
            self.side_win.han.front()
            return
        if self.busy or not self.flush():
            return
        W, fresh, n = hwp_work.Work(self.R), True, len(CT.missing(self.R))
        if W.exists():
            a = messagebox.askyesnocancel("한글에서 마무리", "한글에서 고치던 최종본이 있습니다. 이어서 고칠까요?\n\n예: 고치던 파일을 이어서 엽니다.\n아니요: 지금 화면의 내용으로 새로 만듭니다. 고치던 파일은 [예전 파일]에 남습니다.", parent=self)
            if a is None:
                return
            fresh = not a
        elif n and not messagebox.askyesno("한글에서 마무리", f"빠진 것이 {n}개 있습니다. 여기서 먼저 채우면 보고서의 여러 곳에 한 번에 들어갑니다.\n그대로 한글에서 시작할까요?", parent=self):
            return
        self.sub.config(text="한글을 여는 중")
        self.config(cursor="watch")
        self.update()
        han = None
        try:
            han = hwp_work.Hangul()                           # 한글이 없는 PC 면 여기서 멈춤 (파일은 그대로)
            W.make() if fresh else W.backup()
            han.open(W.file)
        except (DraftError, OSError) as e:
            if han is not None:
                han.quit()
            messagebox.showerror("한글에서 마무리", str(e), parent=self)
            return
        finally:
            self.config(cursor="")
            self.rebuild()
        from .hwp_side import WIDTH, Side
        self.side_win = Side(self, han)
        han.place(0, 0, self.winfo_screenwidth() - WIDTH - 16, self.winfo_screenheight() - 48)
        han.front()

    def side_closed(self):
        """도우미 창이 닫힘 (hwp_side.py 가 부름)"""
        self.side_win = None

    def out_name(self):
        rep = self.R.d["report"]
        return re.sub(r'[\\/:*?"<>|\r\n]', "·", "_".join(x for x in (rep["site"], rep["obj"], rep["r"], "정기안전점검보고서") if x))

    # ------------------------------------------------------------------ 내보내기
    def export(self, ext, path=None):
        if self.busy or not self.flush():
            return
        W = hwp_work.Work(self.R)
        if W.exists():                                        # 한글에서 고친 최종본이 있으면 그것이 원본
            if ext != "docx":
                self.export_final(ext, W, path)
                return
            if not messagebox.askyesno("보고서 만들기", "워드 파일은 이 화면의 내용으로 만듭니다. 한글에서 고친 것은 들어가지 않습니다.\n그대로 만들까요?", parent=self):
                return
        n = len(CT.missing(self.R))
        if n and not messagebox.askyesno("보고서 만들기", f"빠진 것이 {n}개 있습니다. 왼쪽 위 목록에서 볼 수 있습니다.\n그대로 만들까요?", parent=self):
            return
        path = path or filedialog.asksaveasfilename(parent=self, title="보고서 저장", initialfile=f"{self.out_name()}.{ext}", defaultextension="." + ext,
                                                    filetypes=[({"hwpx": "한글 파일", "docx": "워드 파일", "pdf": "PDF"}[ext], "*." + ext)])
        if not path:
            return
        from ui_bg import bg
        M = CT.model(self.R)
        self.busy = True
        for b in self.out_b:
            b.config(state="disabled")
        self.sub.config(text="파일을 만드는 중")

        def work():
            tmp = path + ".tmp"
            try:
                if ext == "pdf":
                    out_pdf.pdf(M, tmp, lambda p: io.BytesIO(out_doc.jpeg(p)[0]))
                else:
                    getattr(out_doc, ext)(M, tmp)
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)

        def done(_, err):
            self.busy = False
            for b in self.out_b:
                b.config(state="normal")
            self.sub.config(text=f"{self.R.d['state']} · 저장됨 {self.R.d['saved'][11:16]} · {len(self.M['pages'])}쪽")
            if isinstance(err, PermissionError):
                messagebox.showerror("보고서 만들기", "같은 이름의 파일이 열려 있습니다. 그 파일을 닫고 다시 눌러 주세요.", parent=self)
            elif err:
                messagebox.showerror("보고서 만들기", f"파일을 만들지 못했습니다.\n({err})", parent=self)
            elif messagebox.askyesno("보고서 만들기", f"보고서를 만들었습니다.\n{path}\n\n지금 열까요?", parent=self):
                try:
                    _open_file(path)
                except OSError as e:
                    messagebox.showerror("보고서 만들기", f"파일을 열 프로그램이 없습니다.\n({e})", parent=self)
        bg(self, work, done)

    def export_final(self, ext, W, path=None):
        """한글에서 고친 최종본으로 한글 · PDF 만들기"""
        if self.side_win is not None:
            (self.side_win.to_pdf if ext == "pdf" else self.side_win.to_hwp)(path)
            return
        path = path or filedialog.asksaveasfilename(parent=self, title="최종본 저장 (한글에서 고친 것)", initialfile=f"{self.out_name()}.{ext}", defaultextension="." + ext,
                                                    filetypes=[({"hwpx": "한글 파일", "pdf": "PDF"}[ext], "*." + ext)])
        if not path:
            return
        han = None
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            if ext == "hwpx":
                shutil.copyfile(W.file, path)
            else:
                han, t = hwp_work.Hangul(visible=False), W.tmp("out.pdf")
                han.open(W.file)
                han.pdf(t)
                shutil.copyfile(t, path)
                os.remove(t)
        except PermissionError:
            messagebox.showerror("보고서 만들기", "같은 이름의 파일이 열려 있습니다. 그 파일을 닫고 다시 눌러 주세요.", parent=self)
            return
        except (DraftError, OSError) as e:
            messagebox.showerror("보고서 만들기", str(e), parent=self)
            return
        finally:
            if han is not None:
                han.quit()
            self.config(cursor="")
        messagebox.showinfo("보고서 만들기", f"한글에서 고친 최종본으로 만들었습니다.\n{path}", parent=self)


def open_inspection_report(parent=None, username=""):
    """StrCAD 런처에서 창으로 열기 → App"""
    win = tk.Toplevel(parent) if parent is not None else tk.Tk()
    app = App(win, username)
    win.lift()
    win.focus_force()
    return app
