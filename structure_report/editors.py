# -*- coding: utf-8 -*-
"""입력 창 — 박스를 클릭하면 칸 종류(글 · 여러 줄 · 표 · 그림 · 첨부)에 맞는 창이 열린다"""
import copy
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from . import template as T

FAM = "Malgun Gothic" if sys.platform.startswith("win") else "Noto Sans CJK KR"
ORANGE, NAVY, MUTED = "#F28C28", "#1E2A44", "#6B7280"


def _src_note(f):
    s = f.get("source")
    if not s:
        return ""
    name = dict((k, n) for k, n, _ in T.SOURCES).get(s, s)
    return f"자동 입력 예정 자료: {name}"


class _Base(tk.Toplevel):
    def __init__(self, parent, key, field, value, title_extra=""):
        super().__init__(parent)
        self.result = None
        self.key, self.f = key, field
        self.value = copy.deepcopy(value)
        self.title(f"입력 — {field.get('label', key)}{title_extra}")
        self.transient(parent)
        self.configure(bg="#F4F6FA")
        top = tk.Frame(self, bg=NAVY)
        top.pack(fill="x")
        tk.Label(top, text=field.get("label", key), font=(FAM, 12, "bold"), bg=NAVY, fg="white",
                 padx=14, pady=8).pack(side="left")
        note = _src_note(field)
        if note:
            tk.Label(top, text=note, font=(FAM, 8), bg=NAVY, fg="#FDEBD8", padx=12).pack(side="right")
        if field.get("hint"):
            tk.Label(self, text=field["hint"], font=(FAM, 9), bg="#F4F6FA", fg=MUTED, anchor="w",
                     padx=14, pady=4).pack(fill="x")
        if field.get("_basis"):
            tk.Label(self, text="📌 작성 근거\n" + field["_basis"], font=(FAM, 9), bg="#FFF7E0", fg="#5B4A12",
                     anchor="w", justify="left", padx=14, pady=6, wraplength=760).pack(fill="x", padx=8, pady=(4, 0))
        self.body = tk.Frame(self, bg="#F4F6FA")
        self.body.pack(fill="both", expand=True, padx=12, pady=6)
        bar = tk.Frame(self, bg="#F4F6FA")
        bar.pack(fill="x", padx=12, pady=(0, 10))
        self.bar = bar
        tk.Button(bar, text="확인", width=10, bg=ORANGE, fg="white", relief="flat", font=(FAM, 10, "bold"),
                  command=self._ok).pack(side="right", padx=(6, 0))
        tk.Button(bar, text="취소", width=8, relief="flat", command=self.destroy).pack(side="right")
        if "default" in field:
            tk.Button(bar, text="기본값", relief="flat", command=self._default).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def _center(self, w, h):
        self.update_idletasks()
        p = self.master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - w) // 2
        y = p.winfo_rooty() + (p.winfo_height() - h) // 3
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        self.grab_set()
        self.focus_force()

    def _ok(self):
        self.result = self.collect()
        self.destroy()

    def _default(self):
        self.load(copy.deepcopy(self.f["default"]))

    def collect(self):
        return self.value

    def load(self, v):
        self.value = v


class TextDialog(_Base):
    """한 줄(text) / 여러 줄(memo)"""
    def __init__(self, parent, key, field, value):
        super().__init__(parent, key, field, value)
        self.multi = field.get("type") == "memo"
        if self.multi:
            fr = tk.Frame(self.body)
            fr.pack(fill="both", expand=True)
            self.t = tk.Text(fr, font=(FAM, 10), wrap="word", undo=True, relief="solid", bd=1, padx=6, pady=6)
            sb = ttk.Scrollbar(fr, command=self.t.yview)
            self.t.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            self.t.pack(fill="both", expand=True)
            self.bind("<Control-Return>", lambda e: (self._ok(), "break")[1])
            tk.Label(self.bar, text="Ctrl+Enter = 확인", bg="#F4F6FA", fg=MUTED, font=(FAM, 8)).pack(side="left", padx=8)
            self.load(value)
            self._center(720, 460)
            self.t.focus_set()
        else:
            self.var = tk.StringVar(value=str(value or ""))
            e = tk.Entry(self.body, textvariable=self.var, font=(FAM, 11), relief="solid", bd=1)
            e.pack(fill="x", ipady=4, pady=8)
            e.bind("<Return>", lambda ev: self._ok())
            self._center(620, 190)
            e.focus_set()
            e.select_range(0, "end")

    def load(self, v):
        if self.multi:
            self.t.delete("1.0", "end")
            self.t.insert("1.0", str(v or ""))
        else:
            self.var.set(str(v or ""))

    def collect(self):
        if self.multi:
            return self.t.get("1.0", "end-1c").rstrip()
        return self.var.get().strip()


class TableDialog(_Base):
    """표 입력 — 엑셀에서 복사한 범위를 [붙여넣기] 로 바로 넣을 수 있음"""
    def __init__(self, parent, key, field, value):
        super().__init__(parent, key, field, value)
        self.cols = field.get("columns", [])
        tb = tk.Frame(self.body, bg="#F4F6FA")
        tb.pack(fill="x", pady=(0, 6))
        for txt, cmd in (("+ 행 추가", self._add), ("선택 행 삭제", self._del), ("▲", lambda: self._move(-1)),
                         ("▼", lambda: self._move(1)), ("엑셀에서 붙여넣기", self._paste), ("모두 지우기", self._clear)):
            tk.Button(tb, text=txt, relief="flat", bg="white", command=cmd).pack(side="left", padx=2)
        tk.Label(tb, text="Tab/Enter 로 칸 이동", bg="#F4F6FA", fg=MUTED, font=(FAM, 8)).pack(side="right")
        wrap = tk.Frame(self.body, bg="white", relief="solid", bd=1)
        wrap.pack(fill="both", expand=True)
        self.cv = tk.Canvas(wrap, bg="white", highlightthickness=0)
        sb = ttk.Scrollbar(wrap, command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(fill="both", expand=True)
        self.grid_fr = tk.Frame(self.cv, bg="white")
        self.cv.create_window(0, 0, window=self.grid_fr, anchor="nw")
        self.grid_fr.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.sel = None
        self.load(value)
        self._center(min(1100, 160 * max(3, len(self.cols)) + 60), 480)

    def load(self, v):
        self.rows = [list(map(str, r)) + [""] * (len(self.cols) - len(r)) for r in (v or [])]
        self._render()

    def _sync(self):
        if hasattr(self, "vars"):
            self.rows = [[var.get() for var in rv] for rv in self.vars]

    def _render(self):
        for w in self.grid_fr.winfo_children():
            w.destroy()
        tk.Label(self.grid_fr, text="", bg="#E5E7EB", width=3).grid(row=0, column=0, sticky="nsew")
        for c, name in enumerate(self.cols):
            tk.Label(self.grid_fr, text=name, bg="#E5E7EB", font=(FAM, 9, "bold"), padx=6, pady=4,
                     relief="solid", bd=1).grid(row=0, column=c + 1, sticky="nsew")
            self.grid_fr.columnconfigure(c + 1, weight=1)
        self.vars = []
        self.entries = []
        for r, row in enumerate(self.rows):
            b = tk.Label(self.grid_fr, text=str(r + 1), bg="#FDEBD8" if r == self.sel else "#F4F6FA", width=3,
                         cursor="hand2")
            b.grid(row=r + 1, column=0, sticky="nsew")
            b.bind("<Button-1>", lambda e, r=r: self._select(r))
            rv, re_ = [], []
            for c in range(len(self.cols)):
                var = tk.StringVar(value=row[c] if c < len(row) else "")
                e = tk.Entry(self.grid_fr, textvariable=var, font=(FAM, 10), relief="solid", bd=1, width=18)
                e.grid(row=r + 1, column=c + 1, sticky="nsew")
                e.bind("<FocusIn>", lambda ev, r=r: self._select(r, redraw=False))
                e.bind("<Return>", lambda ev, r=r, c=c: self._focus(r + 1, c))
                rv.append(var)
                re_.append(e)
            self.vars.append(rv)
            self.entries.append(re_)

    def _focus(self, r, c):
        if r >= len(self.entries):
            self._add()
        self.entries[r][c].focus_set()

    def _select(self, r, redraw=True):
        self.sel = r
        if redraw:
            self._sync()
            self._render()

    def _add(self):
        self._sync()
        at = (self.sel + 1) if self.sel is not None else len(self.rows)
        self.rows.insert(at, [""] * len(self.cols))
        self.sel = at
        self._render()
        self.entries[at][0].focus_set()

    def _del(self):
        self._sync()
        if self.sel is not None and self.sel < len(self.rows):
            del self.rows[self.sel]
            self.sel = min(self.sel, len(self.rows) - 1) if self.rows else None
            self._render()

    def _move(self, d):
        self._sync()
        s = self.sel
        if s is None or not (0 <= s + d < len(self.rows)):
            return
        self.rows[s], self.rows[s + d] = self.rows[s + d], self.rows[s]
        self.sel = s + d
        self._render()

    def _paste(self):
        try:
            txt = self.clipboard_get()
        except tk.TclError:
            return messagebox.showinfo("붙여넣기", "클립보드에 글이 없습니다.", parent=self)
        self._sync()
        new = [ln.split("\t") for ln in txt.replace("\r", "").split("\n") if ln.strip()]
        if not new:
            return
        if len(new) > 1 and [c.strip() for c in new[0]][:len(self.cols)] == self.cols[:len(new[0])]:
            new = new[1:]                      # 제목 줄까지 복사했으면 뺌
        self.rows += [(r + [""] * len(self.cols))[:len(self.cols)] for r in new]
        self._render()

    def _clear(self):
        if messagebox.askyesno("표", "모든 행을 지울까요?", parent=self):
            self.rows = []
            self.sel = None
            self._render()

    def collect(self):
        self._sync()
        return [r for r in self.rows if any(c.strip() for c in r)]


IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif")


class ImageDialog(_Base):
    def __init__(self, parent, key, field, value, asset_dir=None):
        super().__init__(parent, key, field, value)
        self.asset_dir = asset_dir
        self.var = tk.StringVar(value=value or "")
        row = tk.Frame(self.body, bg="#F4F6FA")
        row.pack(fill="x", pady=8)
        tk.Entry(row, textvariable=self.var, font=(FAM, 10), relief="solid", bd=1).pack(side="left", fill="x",
                                                                                     expand=True, ipady=3)
        tk.Button(row, text="찾기…", relief="flat", command=self._browse).pack(side="left", padx=4)
        tk.Button(row, text="지우기", relief="flat", command=lambda: self.var.set("")).pack(side="left")
        tk.Button(self.body, text="클립보드 그림 붙여넣기 (캡처 → Ctrl+V 대신)", relief="flat",
                  command=self._clip).pack(anchor="w")
        tk.Label(self.body, text="그림 파일(png · jpg)을 고르거나, Midas 화면을 캡처해 붙여넣으세요.",
                 bg="#F4F6FA", fg=MUTED).pack(anchor="w", pady=6)
        self._center(640, 240)

    def _browse(self):
        p = filedialog.askopenfilename(parent=self, title="그림 선택",
                                       filetypes=[("그림", "*.png *.jpg *.jpeg *.bmp *.gif"), ("모든 파일", "*.*")])
        if p:
            self.var.set(p)

    def _clip(self):
        try:
            from PIL import ImageGrab
            im = ImageGrab.grabclipboard()
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("붙여넣기", f"클립보드 그림을 읽지 못했습니다.\n{e}", parent=self)
        if im is None or isinstance(im, list):
            if isinstance(im, list) and im and im[0].lower().endswith(IMG_EXT):
                return self.var.set(im[0])
            return messagebox.showinfo("붙여넣기", "클립보드에 그림이 없습니다.", parent=self)
        folder = self.asset_dir
        if not folder:
            return messagebox.showinfo("붙여넣기", "먼저 프로젝트를 저장하면 캡처 그림을 프로젝트 폴더에 보관합니다.",
                                       parent=self)
        os.makedirs(folder, exist_ok=True)
        n = 1
        while os.path.exists(os.path.join(folder, f"{T.base_key(self.key)}_{n}.png")):
            n += 1
        p = os.path.join(folder, f"{T.base_key(self.key)}_{n}.png")
        im.save(p)
        self.var.set(p)

    def load(self, v):
        self.var.set(v or "")

    def collect(self):
        return self.var.get().strip()


class FilesDialog(_Base):
    """첨부 — Midas 출력 PDF · 계산근거 · 그림 (보고서 출력 시 이 위치에 쪽 그림으로 들어감)"""
    def __init__(self, parent, key, field, value):
        super().__init__(parent, key, field, value)
        self.files = list(value or [])
        fr = tk.Frame(self.body, bg="#F4F6FA")
        fr.pack(fill="both", expand=True)
        self.lb = tk.Listbox(fr, font=(FAM, 10), relief="solid", bd=1, activestyle="none")
        self.lb.pack(side="left", fill="both", expand=True)
        side = tk.Frame(fr, bg="#F4F6FA")
        side.pack(side="left", fill="y", padx=(6, 0))
        for txt, cmd in (("추가…", self._add), ("삭제", self._del), ("▲ 위로", lambda: self._move(-1)),
                         ("▼ 아래로", lambda: self._move(1)), ("열어 보기", self._open)):
            tk.Button(side, text=txt, relief="flat", width=10, command=cmd).pack(pady=2)
        tk.Label(self.body, text="PDF·그림 파일은 Word 내보내기 때 쪽 그림으로 들어갑니다. "
                                 "(그 밖의 파일은 목록만 표시)", bg="#F4F6FA", fg=MUTED).pack(anchor="w", pady=4)
        self._fill()
        self._center(660, 380)

    def _fill(self):
        self.lb.delete(0, "end")
        for f in self.files:
            mark = "" if os.path.exists(f) else "  (파일 없음)"
            self.lb.insert("end", os.path.basename(f) + mark)

    def _add(self):
        ps = filedialog.askopenfilenames(parent=self, title="첨부 파일", filetypes=[
            ("PDF · 그림 · Midas 출력", "*.pdf *.png *.jpg *.jpeg *.txt *.mgb *.mgt *.xlsx *.xls"),
            ("모든 파일", "*.*")])
        self.files += [p for p in ps if p not in self.files]
        self._fill()

    def _cur(self):
        s = self.lb.curselection()
        return s[0] if s else None

    def _del(self):
        i = self._cur()
        if i is not None:
            del self.files[i]
            self._fill()

    def _move(self, d):
        i = self._cur()
        if i is None or not (0 <= i + d < len(self.files)):
            return
        self.files[i], self.files[i + d] = self.files[i + d], self.files[i]
        self._fill()
        self.lb.selection_set(i + d)

    def _open(self):
        i = self._cur()
        if i is not None and os.path.exists(self.files[i]):
            open_path(self.files[i])

    def load(self, v):
        self.files = list(v or [])
        self._fill()

    def collect(self):
        return list(self.files)


def open_path(p):
    try:
        if sys.platform.startswith("win"):
            os.startfile(p)  # noqa: S606
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", p])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", p])
    except Exception:  # noqa: BLE001
        pass


def edit(parent, key, field, value, asset_dir=None):
    """칸 종류에 맞는 입력 창을 열고 결과(취소면 None)를 돌려줌"""
    t = field.get("type", "text")
    if t == "image":
        dlg = ImageDialog(parent, key, field, value, asset_dir)
    else:
        cls = {"table": TableDialog, "files": FilesDialog}.get(t, TextDialog)
        dlg = cls(parent, key, field, value)
    parent.wait_window(dlg)
    return dlg.result


class ApplyDialog(tk.Toplevel):
    """[보고서에 입히기] — 입력 자료 분석 결과를 칸별로 보여 주고, 고른 것만 넣음"""
    def __init__(self, parent, project, proposals, messages):
        super().__init__(parent)
        from .project import full_key
        self.full_key = full_key
        self.p, self.props, self.result = project, proposals, None
        self.title("보고서에 입히기 — 입력 자료 분석 결과")
        self.transient(parent)
        self.configure(bg="#F4F6FA")
        top = tk.Frame(self, bg=NAVY)
        top.pack(fill="x")
        tk.Label(top, text="보고서에 입히기", font=(FAM, 12, "bold"), bg=NAVY, fg="white", padx=14, pady=8).pack(side="left")
        tk.Label(top, text="넣을 구역", bg=NAVY, fg="#C9D3E3").pack(side="left", padx=(20, 4))
        self.parts = [(x["id"], x["name"]) for x in project.parts]
        self.pvar = tk.StringVar(value=self.parts[0][1])
        cb = ttk.Combobox(top, textvariable=self.pvar, values=[n for _, n in self.parts], state="readonly", width=18)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._fill())
        tk.Label(self, text="✔ 표시한 항목만 넣습니다. 줄을 누르면 넣기/빼기가 바뀝니다. 이미 입력한 칸은 기본으로 빼 두었습니다.",
                 bg="#F4F6FA", fg=MUTED, anchor="w", padx=12, pady=4).pack(fill="x")
        fr = tk.Frame(self)
        fr.pack(fill="both", expand=True, padx=10)
        cols = ("chk", "field", "new", "cur", "src")
        self.tv = ttk.Treeview(fr, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("chk", "넣기", 50), ("field", "보고서 칸", 200), ("new", "넣을 값", 420), ("cur", "지금 값", 200),
                        ("src", "자료", 160)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="center" if c == "chk" else "w")
        sb = ttk.Scrollbar(fr, command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<ButtonRelease-1>", self._toggle)
        if messages:
            t = tk.Text(self, height=min(6, len(messages) + 1), font=(FAM, 9), bg="#EEF4FF", relief="flat", padx=8)
            t.insert("1.0", "\n".join("· " + m for m in messages))
            t.configure(state="disabled")
            t.pack(fill="x", padx=10, pady=6)
        bar = tk.Frame(self, bg="#F4F6FA")
        bar.pack(fill="x", padx=10, pady=(0, 10))
        tk.Button(bar, text="모두 선택", relief="flat", command=lambda: self._all(True)).pack(side="left")
        tk.Button(bar, text="모두 해제", relief="flat", command=lambda: self._all(False)).pack(side="left", padx=4)
        tk.Button(bar, text="선택 항목 넣기", bg=ORANGE, fg="white", relief="flat", font=(FAM, 10, "bold"), width=14,
                  command=self._ok).pack(side="right")
        tk.Button(bar, text="취소", relief="flat", width=8, command=self.destroy).pack(side="right", padx=6)
        self.chk = {}
        self._fill()
        self.update_idletasks()
        self.geometry("1100x560")
        self.grab_set()

    def _pid(self):
        return next(i for i, n in self.parts if n == self.pvar.get())

    @staticmethod
    def _short(v):
        if isinstance(v, list):
            if v and isinstance(v[0], list):
                return f"표 {len(v)}행: " + " / ".join(" ".join(str(c) for c in r if str(c).strip()) for r in v[:3])
            return ", ".join(os.path.basename(str(x)) for x in v)
        s = str(v).replace("\n", " ⏎ ")
        return s[:200]

    def _fill(self):
        self.tv.delete(*self.tv.get_children())
        pid = self._pid()
        for i, pr in enumerate(self.props):
            fk = self.full_key(pid, pr.key)
            f = self.p.field(fk)
            cur = self.p.get(fk)
            untouched = fk not in self.p.values
            self.chk[i] = pr.mode == "add" or untouched or not self.p.filled(fk)
            lab = f.get("label", pr.key) + (" (추가)" if pr.mode == "add" else "")
            src = os.path.basename(pr.source) + (f" · {pr.note}" if pr.note else "")
            self.tv.insert("", "end", iid=str(i), values=("✔" if self.chk[i] else "", lab, self._short(pr.value),
                                                          self._short(cur) if self.p.filled(fk) else "(비어 있음)", src))

    def _toggle(self, e):
        iid = self.tv.identify_row(e.y)
        if iid:
            i = int(iid)
            self.chk[i] = not self.chk[i]
            self.tv.set(iid, "chk", "✔" if self.chk[i] else "")

    def _all(self, v):
        for i in self.chk:
            self.chk[i] = v
            self.tv.set(str(i), "chk", "✔" if v else "")

    def _ok(self):
        pid = self._pid()
        n = 0
        for i, pr in enumerate(self.props):
            if not self.chk.get(i):
                continue
            self.p.apply(pid, pr)
            n += 1
        self.result = n
        self.destroy()


class MidasSettingsDialog(tk.Toplevel):
    """Midas Gen NX API 설정 — Base URL · MAPI-Key (이 PC 사용자 설정에만 저장)"""
    def __init__(self, parent):
        super().__init__(parent)
        from . import midas_api as M
        self.M = M
        s = M.load_settings()
        self.title("Midas API 설정")
        self.transient(parent)
        self.configure(bg="#F4F6FA")
        top = tk.Frame(self, bg=NAVY)
        top.pack(fill="x")
        tk.Label(top, text="Midas Gen NX API", font=(FAM, 12, "bold"), bg=NAVY, fg="white", padx=14, pady=8).pack(side="left")
        tk.Label(self, text="Midas Gen NX 의 [Apps > API Settings] 창에 있는 Base URL 과 MAPI-Key 를 복사해 넣으세요.\n"
                            "키는 이 PC 의 사용자 설정에만 저장되고 프로젝트 파일 · 저장소에는 들어가지 않습니다.\n"
                            "읽을 때 Midas Gen NX 가 켜져 있고 API 상태가 Connected 여야 합니다.",
                 justify="left", bg="#F4F6FA", fg=MUTED, font=(FAM, 9), padx=14, pady=6).pack(fill="x")
        g = tk.Frame(self, bg="#F4F6FA")
        g.pack(fill="x", padx=14)
        tk.Label(g, text="Base URL", bg="#F4F6FA").grid(row=0, column=0, sticky="w", pady=3)
        tk.Label(g, text="MAPI-Key", bg="#F4F6FA").grid(row=1, column=0, sticky="w", pady=3)
        self.url = tk.StringVar(value=s["base_url"])
        self.key = tk.StringVar(value=s["key"])
        tk.Entry(g, textvariable=self.url, width=60).grid(row=0, column=1, padx=6)
        self.ke = tk.Entry(g, textvariable=self.key, width=60, show="•")
        self.ke.grid(row=1, column=1, padx=6)
        self.showv = tk.BooleanVar(value=False)
        tk.Checkbutton(g, text="보기", variable=self.showv, bg="#F4F6FA",
                       command=lambda: self.ke.config(show="" if self.showv.get() else "•")).grid(row=1, column=2)
        self.st = tk.Label(self, text="", bg="#F4F6FA", fg=NAVY, anchor="w", padx=14)
        self.st.pack(fill="x", pady=4)
        bar = tk.Frame(self, bg="#F4F6FA")
        bar.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(bar, text="연결 확인", relief="flat", command=self._test).pack(side="left")
        tk.Button(bar, text="저장", width=10, bg=ORANGE, fg="white", relief="flat", font=(FAM, 10, "bold"),
                  command=self._save).pack(side="right")
        tk.Button(bar, text="닫기", relief="flat", width=8, command=self.destroy).pack(side="right", padx=6)
        self.grab_set()

    def _test(self):
        try:
            n = self.M.Client(self.url.get(), self.key.get(), timeout=8).ping()
            self.st.config(text=f"연결됨 — 열린 모델의 층 {n}개", fg="#15803D")
        except Exception as e:  # noqa: BLE001
            self.st.config(text=f"연결 안 됨: {e}", fg="#B91C1C")

    def _save(self):
        p = self.M.save_settings(self.url.get(), self.key.get())
        self.st.config(text=f"저장했습니다 ({p})", fg="#15803D")


class MidasRunDialog(tk.Toplevel):
    """Midas 해석 → 보고서: 모델 열기 · 해석 · 결과 값 · 그림 (midas_auto). 끝나면 self.result = (제안, 메시지)"""
    def __init__(self, parent, out_dir, model=None, cd_ie=None, drift_limit=0.015):
        super().__init__(parent)
        import queue
        from . import midas_auto as MX
        self.MX, self.q, self.out_dir, self.result = MX, queue.Queue(), out_dir, None
        self.title("Midas 해석 → 보고서")
        self.transient(parent)
        self.configure(bg="#F4F6FA")
        top = tk.Frame(self, bg=NAVY)
        top.pack(fill="x")
        tk.Label(top, text="Midas Gen NX 해석 → 보고서", font=(FAM, 12, "bold"), bg=NAVY, fg="white",
                 padx=14, pady=8).pack(side="left")
        tk.Label(self, text="Midas Gen NX 를 켜고 API 를 Connected 로 둔 뒤 [실행]. 모델을 비우면 지금 열린 모델로 합니다.\n"
                            "해석 → 고유치 · 밑면전단력 · 풍하중 변위 · 층간변위비 · 그림(모델 · 모드 형상 · 변형)을 읽어\n"
                            "2장 칸에 넣을 값으로 보여 줍니다. 받은 값 전부는 midas_결과.json 에 남습니다.",
                 justify="left", bg="#F4F6FA", fg=MUTED, font=(FAM, 9), padx=14, pady=6).pack(fill="x")
        g = tk.Frame(self, bg="#F4F6FA")
        g.pack(fill="x", padx=14)
        tk.Label(g, text="모델 파일", bg="#F4F6FA").grid(row=0, column=0, sticky="w", pady=3)
        self.model = tk.StringVar(value=model or "")
        tk.Entry(g, textvariable=self.model, width=58).grid(row=0, column=1, padx=6)
        tk.Button(g, text="찾기", relief="flat", command=self._browse).grid(row=0, column=2)
        tk.Label(g, text="Cd / Ie", bg="#F4F6FA").grid(row=1, column=0, sticky="w", pady=3)
        self.cdie = tk.StringVar(value=f"{cd_ie:.4g}" if cd_ie else "")
        tk.Entry(g, textvariable=self.cdie, width=10).grid(row=1, column=1, sticky="w", padx=6)
        tk.Label(g, text="층간변위비에 곱함 (지진하중 칸 Cd · IE 에서 자동, 비우면 1)", bg="#F4F6FA", fg=MUTED,
                 font=(FAM, 8)).grid(row=1, column=1, sticky="w", padx=(90, 0))
        tk.Label(g, text="허용 층간변위비", bg="#F4F6FA").grid(row=2, column=0, sticky="w", pady=3)
        self.lim = tk.StringVar(value=f"{drift_limit:g}")
        tk.Entry(g, textvariable=self.lim, width=10).grid(row=2, column=1, sticky="w", padx=6)
        self.anal = tk.BooleanVar(value=True)
        self.save = tk.BooleanVar(value=False)
        cf = tk.Frame(self, bg="#F4F6FA")
        cf.pack(fill="x", padx=14)
        tk.Checkbutton(cf, text="해석 실행 (끄면 이미 해석된 결과만 읽음)", variable=self.anal, bg="#F4F6FA").pack(side="left")
        tk.Checkbutton(cf, text="해석 후 모델 저장", variable=self.save, bg="#F4F6FA").pack(side="left", padx=10)
        self.logt = tk.Text(self, height=14, width=90, font=(FAM, 9), relief="solid", bd=1)
        self.logt.pack(fill="both", expand=True, padx=14, pady=6)
        bar = tk.Frame(self, bg="#F4F6FA")
        bar.pack(fill="x", padx=14, pady=(0, 12))
        self.btn = tk.Button(bar, text="실행 ▶", width=10, bg=ORANGE, fg="white", relief="flat",
                             font=(FAM, 10, "bold"), command=self._start)
        self.btn.pack(side="right")
        tk.Button(bar, text="닫기", relief="flat", width=8, command=self.destroy).pack(side="right", padx=6)
        self.grab_set()

    def _browse(self):
        p = filedialog.askopenfilename(parent=self, title="Midas Gen 모델",
                                       filetypes=[("Midas Gen", "*.mgbx *.mgb"), ("모든 파일", "*.*")])
        if p:
            self.model.set(p)

    def _log(self, s):
        self.q.put(("log", s))

    def _start(self):
        import threading
        MX = self.MX

        def num(v):
            try:
                return float(v)
            except ValueError:
                return None
        opt = MX.Options(model_path=self.model.get().strip() or None, analyse=self.anal.get(),
                         save_model=self.save.get(), cd_ie=num(self.cdie.get().strip()),
                         drift_limit=num(self.lim.get().strip()) or 0.015)
        self.btn.config(state="disabled")

        def work():
            try:
                self.q.put(("done", MX.run(self.out_dir, opt, log=self._log)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("fail", str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def _poll(self):
        import queue
        try:
            while True:
                kind, v = self.q.get_nowait()
                if kind == "log":
                    self.logt.insert("end", v + "\n")
                    self.logt.see("end")
                elif kind == "fail":
                    self.logt.insert("end", f"실패: {v}\n")
                    self.btn.config(state="normal")
                    return
                else:
                    self.result = v
                    self.destroy()
                    return
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(150, self._poll)
