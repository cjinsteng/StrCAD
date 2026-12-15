"""
basic_design/steel/section_list.py
Steel — 철골부재 LIST : 강재 단면 일람 창

  왼쪽   종류 (H형강 · 강관 · 강봉 · 각형강관 · ㄷ형강 · ㄱ형강) — 그림 아이콘 + 개수
  가운데 단면 성능 표 — H형강은 광폭(기둥) · 중폭(보·기둥) · 세폭(보) 묶음과 색으로 구분,
         용도 필터 · 규격 검색 · 머리글 클릭 정렬
  오른쪽 선택한 단면 그림(치수) + 성능 카드
  버튼   규격 복사 · CSV 저장
"""
import csv
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .. import theme as T
from . import sections as S

FAM_INFO = {f: (title, std) for f, title, std in S.FAMILIES}
GROUP_BG = {"HW": "#EAF1FE", "HM": "#E8F7F0", "HN": "#FFF1E6"}
COLS = {  # 키, 머리글, 폭, 형식
    "H": [("use", "용도", 70, None), ("name", "규격  H×B×t1×t2", 150, None), ("r", "r", 34, "dim"),
          ("A", "A (cm²)", 66, 2), ("W", "W (kg/m)", 64, 1), ("Ix", "Ix (cm⁴)", 76, "i"), ("Iy", "Iy (cm⁴)", 70, "i"),
          ("Zx", "Zx (cm³)", 66, "i"), ("Zy", "Zy (cm³)", 62, "i"), ("Zpx", "Zpx (cm³)", 68, "i"),
          ("rx", "rx (cm)", 56, 2), ("ry", "ry (cm)", 56, 2), ("bt", "b/2t", 46, 1), ("htw", "h/tw", 46, 1)],
    "PIPE": [("name", "규격  D×t", 140, None), ("A", "A (cm²)", 80, 2), ("W", "W (kg/m)", 80, 1),
             ("Ix", "I (cm⁴)", 90, "i"), ("Zx", "Z (cm³)", 84, "i"), ("Zpx", "Zp (cm³)", 84, "i"),
             ("rx", "r (cm)", 70, 2), ("J", "J (cm⁴)", 90, "i"), ("Dt", "D/t", 60, 1)],
    "BAR": [("name", "규격  φD", 120, None), ("A", "A (cm²)", 84, 2), ("W", "W (kg/m)", 84, 2),
            ("Ix", "I (cm⁴)", 90, 2), ("Zx", "Z (cm³)", 84, 2), ("Zpx", "Zp (cm³)", 84, 2), ("rx", "r (cm)", 70, 2)],
    "BOX": [("name", "규격  H×B×t", 150, None), ("A", "A (cm²)", 74, 2), ("W", "W (kg/m)", 74, 1),
            ("Ix", "Ix (cm⁴)", 84, "i"), ("Iy", "Iy (cm⁴)", 84, "i"), ("Zx", "Zx (cm³)", 76, "i"),
            ("Zy", "Zy (cm³)", 76, "i"), ("Zpx", "Zpx (cm³)", 78, "i"), ("rx", "rx (cm)", 62, 2),
            ("ry", "ry (cm)", 62, 2), ("bt", "b/t", 52, 1)],
    "C": [("name", "규격  H×B×t1×t2", 160, None), ("A", "A (cm²)", 74, 2), ("W", "W (kg/m)", 74, 1),
          ("Ix", "Ix (cm⁴)", 84, "i"), ("Iy", "Iy (cm⁴)", 80, "i"), ("Zx", "Zx (cm³)", 76, "i"),
          ("Zy", "Zy (cm³)", 72, "i"), ("rx", "rx (cm)", 62, 2), ("ry", "ry (cm)", 62, 2), ("Cy", "Cy (cm)", 62, 2)],
    "L": [("use", "구분", 60, None), ("name", "규격  A×B×t", 140, None), ("A", "A (cm²)", 72, 2),
          ("W", "W (kg/m)", 72, 2), ("Ix", "Ix (cm⁴)", 78, "i"), ("Iy", "Iy (cm⁴)", 78, "i"), ("Zx", "Zx (cm³)", 72, "i"),
          ("Zy", "Zy (cm³)", 72, "i"), ("rx", "rx (cm)", 62, 2), ("ry", "ry (cm)", 62, 2), ("rv", "rv,min", 62, 2),
          ("Cx", "Cx (cm)", 62, 2), ("Cy", "Cy (cm)", 62, 2)],
}
FILTERS = [("ALL", "전체", T.NAVY_2), ("HW", "기둥용  ·  광폭 HW", S.H_CLASS["HW"][2]),
           ("HM", "보·기둥  ·  중폭 HM", S.H_CLASS["HM"][2]), ("HN", "보용  ·  세폭 HN", S.H_CLASS["HN"][2])]
H_NOTE = {"HW": "B ≈ H — 강축·약축 강성이 비슷해 좌굴에 강함 → 주로 기둥",
          "HM": "B ≈ 0.5 ~ 0.8H — 큰 보, 트러스 현재, 가새, 낮은 층 기둥",
          "HN": "B ≈ H/2 — 강축 휨에 효율적 → 주로 보 (작은보 · 큰보)"}


def fmt(v, f):
    if f is None or isinstance(v, str):
        return str(v)
    if f == "dim":
        return f"{v:g}"
    if f == "i":
        return f"{v:,.0f}" if v >= 1000 else (f"{v:,.1f}" if v >= 10 else f"{v:.2f}")
    return f"{v:,.{f}f}"


class SectionListWindow:
    def __init__(self, parent, username=""):
        self.win = win = tk.Toplevel(parent)
        win.title("Steel Sections — 철골부재 LIST" + (f"  ─  {username}" if username else ""))
        win.geometry("1600x900")
        win.minsize(1200, 640)
        win.configure(bg=T.SURFACE)
        T.set_icon(win)
        self.fam = "H"
        self.flt = "ALL"
        self.sort = (None, False)
        self.rows = {}
        self.cur = None
        self.v_search = tk.StringVar(win)
        self.v_search.trace_add("write", lambda *_: self.fill())
        self._style()
        self._build()
        self.select_family("H")
        win.bind("<Control-c>", lambda _: self.copy_name())
        win.bind("<Escape>", lambda _: win.destroy())
        win.lift()
        win.focus_force()

    # ── 화면 ─────────────────────────────────────────────────
    def _style(self):
        st = ttk.Style(self.win)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("SL.Treeview", font=(T.FAM, 9), rowheight=24, background="white", fieldbackground="white",
                     bordercolor=T.LINE, foreground=T.INK)
        st.configure("SL.Treeview.Heading", font=(T.FAM, 9, "bold"), background=T.NAVY_2, foreground="white",
                     relief="flat", padding=(2, 5))
        st.map("SL.Treeview.Heading", background=[("active", T.NAVY)])
        st.map("SL.Treeview", background=[("selected", T.ORANGE)], foreground=[("selected", "white")])

    def _build(self):
        win = self.win
        bar = tk.Frame(win, bg=T.NAVY, height=44)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="Steel Sections", font=(T.FAM, 13, "bold"), bg=T.NAVY, fg="white").pack(side="left", padx=(16, 6))
        tk.Label(bar, text=" LIST ", font=(T.FAM, 8, "bold"), bg=T.ORANGE, fg="white").pack(side="left")
        tk.Label(bar, text="강재 단면 성능 일람  ·  치수로 직접 계산한 값 (필릿 포함)", font=(T.FAM, 9), bg=T.NAVY,
                 fg="#B9C4DA").pack(side="left", padx=14)
        for txt, cmd in (("CSV 저장", self.save_csv), ("규격 복사  Ctrl+C", self.copy_name)):
            tk.Button(bar, text=txt, command=cmd, font=(T.FAM, 9), bg=T.NAVY_2, fg="white", relief="flat",
                      activebackground=T.ORANGE, activeforeground="white", cursor="hand2", padx=12).pack(
                side="right", padx=4, pady=7)

        body = tk.Frame(win, bg=T.SURFACE)
        body.pack(fill="both", expand=True)
        # 왼쪽 종류
        rail = tk.Frame(body, bg="white", width=210, highlightbackground=T.LINE, highlightthickness=1)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        tk.Label(rail, text="단면 종류", font=(T.FAM, 9, "bold"), bg="white", fg=T.MUTED, anchor="w").pack(
            fill="x", padx=14, pady=(14, 6))
        self.fam_cards = {}
        for f, title, std in S.FAMILIES:
            self.fam_cards[f] = self._fam_card(rail, f, title, std)

        # 오른쪽 상세
        self.side = side = tk.Frame(body, bg="white", width=380, highlightbackground=T.LINE, highlightthickness=1)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.lbl_name = tk.Label(side, text="", font=(T.FAM, 14, "bold"), bg="white", fg=T.NAVY, anchor="w")
        self.lbl_name.pack(fill="x", padx=16, pady=(14, 0))
        self.lbl_cls = tk.Label(side, text="", font=(T.FAM, 9, "bold"), bg="white", fg="white", anchor="w")
        self.lbl_cls.pack(anchor="w", padx=16, pady=(4, 0))
        self.cv = tk.Canvas(side, bg="#F8FAFC", height=270, highlightthickness=0)
        self.cv.pack(fill="x", padx=14, pady=10)
        self.props = tk.Frame(side, bg="white")
        self.props.pack(fill="both", expand=True, padx=14)

        # 가운데 표
        mid = tk.Frame(body, bg=T.SURFACE)
        mid.pack(side="left", fill="both", expand=True, padx=14, pady=10)
        head = tk.Frame(mid, bg=T.SURFACE)
        head.pack(fill="x")
        self.lbl_title = tk.Label(head, text="", font=(T.FAM, 15, "bold"), bg=T.SURFACE, fg=T.NAVY)
        self.lbl_title.pack(side="left")
        self.lbl_std = tk.Label(head, text="", font=(T.FAM, 9), bg=T.SURFACE, fg=T.MUTED)
        self.lbl_std.pack(side="left", padx=10, pady=(6, 0))
        sf = tk.Frame(head, bg="white", highlightbackground=T.LINE, highlightthickness=1)
        sf.pack(side="right")
        tk.Label(sf, text="🔍", bg="white", fg=T.MUTED).pack(side="left", padx=(6, 0))
        e = tk.Entry(sf, textvariable=self.v_search, width=22, font=(T.FAM, 10), relief="flat", fg=T.INPUT_FG)
        e.pack(side="left", padx=4, pady=4)
        tk.Label(sf, text="예: 400, 300×300", font=(T.FAM, 8), bg="white", fg="#9CA3AF").pack(side="left", padx=(0, 6))

        self.filt = tk.Frame(mid, bg=T.SURFACE)
        self.filt.pack(fill="x", pady=(8, 0))
        self.chips = {}
        for key, txt, col in FILTERS:
            b = tk.Label(self.filt, text=f"  {txt}  ", font=(T.FAM, 9, "bold"), cursor="hand2", padx=4, pady=4)
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda _, k=key: self.set_filter(k))
            self.chips[key] = (b, col)
        self.lbl_note = tk.Label(mid, text="", font=(T.FAM, 9), bg=T.SURFACE, fg=T.MUTED, anchor="w", justify="left")
        self.lbl_note.pack(fill="x", pady=(6, 4))

        tf = tk.Frame(mid, bg=T.LINE)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, style="SL.Treeview", show="headings", selectmode="browse")
        vs = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        hs = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", lambda _: self.copy_name())
        for cls, bg in GROUP_BG.items():
            self.tree.tag_configure(cls, background=bg)
        self.tree.tag_configure("grp", background=T.NAVY, foreground="white", font=(T.FAM, 9, "bold"))
        self.tree.tag_configure("odd", background="#F7F9FC")
        self.status = tk.Label(win, text="", font=(T.FAM, 9), bg="#E9EDF4", fg=T.MUTED, anchor="w")
        self.status.pack(fill="x", side="bottom")

    def _fam_card(self, rail, f, title, std):
        card = tk.Frame(rail, bg="white", cursor="hand2")
        card.pack(fill="x", padx=8, pady=2)
        acc = tk.Frame(card, bg="white", width=4)
        acc.pack(side="left", fill="y")
        ic = tk.Canvas(card, width=46, height=46, bg="white", highlightthickness=0)
        ic.pack(side="left", padx=(6, 8), pady=6)
        self._icon(ic, f)
        tx = tk.Frame(card, bg="white")
        tx.pack(side="left", fill="x", expand=True)
        l1 = tk.Label(tx, text=title, font=(T.FAM, 11, "bold"), bg="white", fg=T.INK, anchor="w")
        l1.pack(fill="x")
        l2 = tk.Label(tx, text=f"{std}  ·  {len(S.sections(f))}종", font=(T.FAM, 8), bg="white", fg=T.MUTED,
                      anchor="w")
        l2.pack(fill="x")
        for w in (card, ic, tx, l1, l2):
            w.bind("<Button-1>", lambda _, f=f: self.select_family(f))
        return card, acc, (card, ic, tx, l1, l2)

    @staticmethod
    def _icon(cv, f, col=T.NAVY_2):
        c = col
        if f == "H":
            cv.create_rectangle(9, 8, 37, 13, fill=c, outline="")
            cv.create_rectangle(9, 33, 37, 38, fill=c, outline="")
            cv.create_rectangle(21, 13, 25, 33, fill=c, outline="")
        elif f == "PIPE":
            cv.create_oval(8, 8, 38, 38, outline=c, width=5)
        elif f == "BAR":
            cv.create_oval(12, 12, 34, 34, fill=c, outline="")
        elif f == "BOX":
            cv.create_rectangle(10, 10, 36, 36, outline=c, width=5)
        elif f == "C":
            cv.create_rectangle(13, 8, 35, 13, fill=c, outline="")
            cv.create_rectangle(13, 33, 35, 38, fill=c, outline="")
            cv.create_rectangle(13, 13, 18, 33, fill=c, outline="")
        elif f == "L":
            cv.create_rectangle(12, 8, 17, 38, fill=c, outline="")
            cv.create_rectangle(17, 33, 38, 38, fill=c, outline="")

    # ── 동작 ─────────────────────────────────────────────────
    def select_family(self, f):
        self.fam = f
        self.flt = "ALL"
        self.sort = (None, False)
        for k, (card, acc, ws) in self.fam_cards.items():
            sel = k == f
            bg = "#FFF4EA" if sel else "white"
            acc.config(bg=T.ORANGE if sel else "white")
            for w in ws:
                w.config(bg=bg)
        title, std = FAM_INFO[f]
        self.lbl_title.config(text=title)
        self.lbl_std.config(text=std)
        if f == "H":
            self.filt.pack(fill="x", pady=(8, 0), before=self.lbl_note)
        else:
            self.filt.pack_forget()
        cols = COLS[f]
        self.tree.configure(columns=[c[0] for c in cols])
        for key, txt, w, _ in cols:
            self.tree.heading(key, text=txt, command=lambda k=key: self.sort_by(k))
            self.tree.column(key, width=w, minwidth=40, anchor="w" if key in ("name", "use") else "e",
                             stretch=key == "name")
        self.set_filter("ALL")

    def set_filter(self, key):
        self.flt = key
        for k, (b, col) in self.chips.items():
            sel = k == key
            b.config(bg=col if sel else "white", fg="white" if sel else col,
                     highlightthickness=1, highlightbackground=col)
        notes = {
            "H": "■ 광폭 HW: " + H_NOTE["HW"] + "\n■ 중폭 HM: " + H_NOTE["HM"] + "\n■ 세폭 HN: " + H_NOTE["HN"],
            "PIPE": "원형강관 — 기둥, 트러스, 가새.  모든 방향 성능이 같음 (I · Z 하나)",
            "BAR": "원형 봉강 — 수평 · 수직 가새(턴버클), 행거.  인장재로 주로 사용",
            "BOX": "각형강관 — 기둥(CFT 포함), 트러스.  모서리 외측 반지름 2t · 내측 t 로 계산",
            "C": "ㄷ형강 — 중도리, 띠장, 계단 측판, 가새.  Cy: 웨브 바깥면에서 도심까지",
            "L": "ㄱ형강 — 가새, 트러스, 보조재.  rv: 최소 회전반지름(약축 v)  ·  Cx, Cy: 뒷면에서 도심까지",
        }
        self.lbl_note.config(text=notes[self.fam], fg=T.MUTED)
        self.fill()

    def sort_by(self, key):
        k, rev = self.sort
        self.sort = (key, not rev if k == key else False)
        self.fill()

    def _match(self, e):
        q = self.v_search.get().strip().lower().replace("x", "×").replace("*", "×").replace(" ", "")
        if not q:
            return True
        return q in e["name"].lower().replace(" ", "")

    def fill(self):
        tr = self.tree
        tr.delete(*tr.get_children())
        self.rows = {}
        f = self.fam
        cols = COLS[f]
        items = [e for e in S.sections(f) if self._match(e)]
        if f == "H" and self.flt != "ALL":
            items = [e for e in items if e["cls"] == self.flt]
        key, rev = self.sort
        if key and key not in ("use", "name"):
            items = sorted(items, key=lambda e: e.get(key, 0), reverse=rev)
        elif key == "name":
            items = sorted(items, key=lambda e: tuple(e["dims"].values()), reverse=rev)
        groups = None
        if f == "H" and not key:
            groups = [(c, [e for e in items if e["cls"] == c]) for c in ("HW", "HM", "HN")]
        elif f == "L" and not key:
            groups = [("EQ", [e for e in items if e["eq"]]), ("UN", [e for e in items if not e["eq"]])]
        n = 0
        if groups:
            for g, lst in groups:
                if not lst:
                    continue
                if f == "H":
                    nm, use, _ = S.H_CLASS[g]
                    label = [f"▼ {use}", f"{nm}  —  {len(lst)}종"] + [""] * (len(cols) - 2)
                else:
                    label = ["▼", ("등변" if g == "EQ" else "부등변") + f"  —  {len(lst)}종"] + \
                            [""] * (len(cols) - 2)
                tr.insert("", "end", values=label, tags=("grp",))
                for i, e in enumerate(lst):
                    n += 1
                    self._row(e, cols, i)
        else:
            for i, e in enumerate(items):
                n += 1
                self._row(e, cols, i)
        self.status.config(text=f"  {FAM_INFO[f][0]}  {n}종 표시   ·   머리글 클릭: 정렬   ·   더블클릭 / Ctrl+C: 규격 복사"
                                f"   ·   단위  A cm² · W kg/m · I cm⁴ · Z cm³ · r cm")
        first = next((iid for iid in tr.get_children() if iid in self.rows), None)
        if first:
            tr.selection_set(first)
            tr.see(first)
        else:
            self.show(None)

    def _row(self, e, cols, i):
        vals = []
        for key, _, _, f_ in cols:
            if key == "use":
                if e["family"] == "H":
                    vals.append("■ " + S.H_CLASS[e["cls"]][1])
                else:
                    vals.append("등변" if e.get("eq") else "부등변")
            elif key == "name":
                vals.append(e["name"])
            elif key == "r":
                vals.append(fmt(e["dims"][key], f_))
            else:
                vals.append(fmt(e.get(key, ""), f_))
        tag = e["cls"] if e["family"] == "H" else ("odd" if i % 2 else "")
        iid = self.tree.insert("", "end", values=vals, tags=(tag,))
        self.rows[iid] = e

    def _on_select(self, _=None):
        sel = self.tree.selection()
        if not sel:
            return
        e = self.rows.get(sel[0])
        if e is None:                                   # 묶음 머리 행 → 다음 행
            nxt = self.tree.next(sel[0])
            if nxt:
                self.tree.selection_set(nxt)
            return
        self.show(e)

    # ── 상세 ─────────────────────────────────────────────────
    def show(self, e):
        self.cur = e
        cv = self.cv
        cv.delete("all")
        for w in self.props.winfo_children():
            w.destroy()
        if e is None:
            self.lbl_name.config(text="")
            self.lbl_cls.config(text="", bg="white")
            return
        self.lbl_name.config(text=e["name"])
        if e["family"] == "H":
            nm, use, col = S.H_CLASS[e["cls"]]
            self.lbl_cls.config(text=f"  {nm}  ·  주로 {use}  ", bg=col)
        else:
            self.lbl_cls.config(text=f"  {FAM_INFO[e['family']][0]}  ", bg=T.NAVY_2)
        self.win.update_idletasks()
        self._draw(e)
        self._cards(e)

    def _draw(self, e):
        cv = self.cv
        w, h = max(cv.winfo_width(), 340), 270
        shapes = S.outline(e)
        xs = [x for p, _ in shapes for x, _ in p]
        ys = [y for p, _ in shapes for _, y in p]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        sc = min((w - 120) / (x1 - x0), (h - 90) / (y1 - y0))
        ox = w / 2 - (x0 + x1) / 2 * sc
        oy = h / 2 + 4 + (y0 + y1) / 2 * sc

        def P(x, y):
            return ox + x * sc, oy - y * sc
        fill = S.H_CLASS[e["cls"]][2] if e["family"] == "H" else T.NAVY_2
        for p, hole in shapes:
            pts = [c for q in p for c in P(*q)]
            cv.create_polygon(*pts, fill="#F8FAFC" if hole else fill, outline=T.INK, width=1)
        # 도심 · 축
        cx, cy = P(0, 0)
        cv.create_line(cx - (x1 - x0) / 2 * sc - 18, cy, cx + (x1 - x0) / 2 * sc + 18, cy, fill="#94A3B8", dash=(4, 3))
        cv.create_line(cx, cy - (y1 - y0) / 2 * sc - 14, cx, cy + (y1 - y0) / 2 * sc + 14, fill="#94A3B8", dash=(4, 3))
        cv.create_text(cx + (x1 - x0) / 2 * sc + 24, cy, text="x", font=(T.FAM, 9, "italic"), fill=T.MUTED)
        cv.create_text(cx, cy - (y1 - y0) / 2 * sc - 22, text="y", font=(T.FAM, 9, "italic"), fill=T.MUTED)
        cv.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=T.ORANGE, outline="")
        # 치수
        d = e["dims"]
        f = e["family"]
        bx0, by0 = P(x0, y0)
        bx1, by1 = P(x1, y1)

        def hdim(xa, xb, yy, txt):
            cv.create_line(xa, yy, xb, yy, fill=T.INK, arrow="both", arrowshape=(6, 7, 2))
            cv.create_text((xa + xb) / 2, yy + 10, text=txt, font=(T.FAM, 8), fill=T.INK)

        def vdim(xx, ya, yb, txt):
            cv.create_line(xx, ya, xx, yb, fill=T.INK, arrow="both", arrowshape=(6, 7, 2))
            cv.create_text(xx - 6, (ya + yb) / 2, text=txt, font=(T.FAM, 8), fill=T.INK, anchor="e")
        if f in ("PIPE", "BAR"):
            hdim(bx0, bx1, by0 + 16, f"D = {d['D']:g}")
            if f == "PIPE":
                cv.create_text(bx1 + 6, by1 + 10, text=f"t = {d['t']:g}", font=(T.FAM, 8), fill=T.INK, anchor="w")
        else:
            hdim(bx0, bx1, by0 + 16, f"{'B' if f != 'L' else 'B'} = {d.get('B', 0):g}")
            vdim(bx0 - 14, by1, by0, f"{'A' if f == 'L' else 'H'} = {d.get('A', d.get('H', 0)):g}")
            tx = {"H": f"t1 = {d.get('t1', 0):g}\nt2 = {d.get('t2', 0):g}\nr = {d.get('r', 0):g}",
                  "C": f"t1 = {d.get('t1', 0):g}\nt2 = {d.get('t2', 0):g}\nr1 = {d.get('r', 0):g}",
                  "BOX": f"t = {d.get('t', 0):g}\nr = {d.get('r', 0):g} (외측)",
                  "L": f"t = {d.get('t', 0):g}\nr1 = {d.get('r', 0):g}"}[f]
            cv.create_text(bx1 + 10, by1 + 4, text=tx, font=(T.FAM, 8), fill=T.INK, anchor="nw", justify="left")

    def _table(self, title, head, rows):
        box = tk.Frame(self.props, bg="white")
        box.pack(fill="x", pady=(2, 8))
        tk.Label(box, text=title, font=(T.FAM, 9, "bold"), bg="white", fg=T.ORANGE_D, anchor="w").pack(fill="x")
        grid = tk.Frame(box, bg=T.LINE)
        grid.pack(fill="x")
        ncol = len(rows[0]) if rows else len(head)
        for c in range(ncol):
            grid.columnconfigure(c, weight=1 if c >= 1 else 0)
        r0 = 0
        if head:
            for c, h in enumerate(head):
                tk.Label(grid, text=h, font=(T.FAM, 8, "bold"), bg="#E5E9F0", fg=T.NAVY, anchor="e" if c else "w",
                         padx=6).grid(row=0, column=c, sticky="nsew", padx=(1 if c == 0 else 0, 1), pady=(1, 1))
            r0 = 1
        for i, row in enumerate(rows):
            bg = "#F8FAFC" if i % 2 == 0 else "white"
            for c, cell in enumerate(row):
                txt, kind = cell if isinstance(cell, tuple) else (cell, "v")
                font = (T.FAM, 9, "bold") if kind == "k" else ((T.FAM, 8) if kind == "d" else (T.FAM, 10, "bold"))
                fg = T.NAVY if kind == "k" else (T.MUTED if kind == "d" else T.INK)
                tk.Label(grid, text=txt, font=font, bg=bg, fg=fg, anchor="w" if kind in ("k", "d") else "e",
                         padx=6).grid(row=r0 + i, column=c, sticky="nsew", padx=(1 if c == 0 else 0, 1), pady=(0, 1))

    def _cards(self, e):
        f = e["family"]
        self._table("단면", None, [[("A", "k"), ("단면적", "d"), f"{e['A']:,.2f} cm²"],
                                   [("W", "k"), ("단위중량", "d"), f"{e['W']:,.2f} kg/m"]])
        if f in ("PIPE", "BAR"):
            self._table("휨 · 좌굴", None, [[("I", "k"), ("단면2차모멘트", "d"), fmt(e["Ix"], "i") + " cm⁴"],
                                          [("Z", "k"), ("탄성단면계수", "d"), fmt(e["Zx"], "i") + " cm³"],
                                          [("Zp", "k"), ("소성단면계수", "d"), fmt(e["Zpx"], "i") + " cm³"],
                                          [("r", "k"), ("회전반지름", "d"), f"{e['rx']:.2f} cm"]])
        else:
            self._table("강축 x  ·  약축 y", ["", "강축 x", "약축 y"],
                        [[("I  (cm⁴)", "k"), fmt(e["Ix"], "i"), fmt(e["Iy"], "i")],
                         [("Z  (cm³)", "k"), fmt(e["Zx"], "i"), fmt(e["Zy"], "i")],
                         [("Zp (cm³)", "k"), fmt(e["Zpx"], "i"), fmt(e["Zpy"], "i")],
                         [("r  (cm)", "k"), f"{e['rx']:.2f}", f"{e['ry']:.2f}"]])
        etc = []
        if "J" in e:
            etc.append([("J", "k"), ("비틀림상수", "d"), fmt(e["J"], "i") + " cm⁴"])
        if "Cw" in e:
            etc.append([("Cw", "k"), ("뒴상수", "d"), fmt(e["Cw"], "i") + " cm⁶"])
        if "bt" in e:
            etc.append([("b/t", "k"), ("플랜지 폭두께비", "d"), f"{e['bt']:.1f}"])
        if "htw" in e:
            etc.append([("h/tw", "k"), ("웨브 폭두께비", "d"), f"{e['htw']:.1f}"])
        if "Dt" in e:
            etc.append([("D/t", "k"), ("지름두께비", "d"), f"{e['Dt']:.1f}"])
        if "rv" in e:
            etc.append([("rv", "k"), ("최소 회전반지름", "d"), f"{e['rv']:.2f} cm"])
        if "Cx" in e:
            etc.append([("Cx, Cy", "k"), ("도심 (뒷면에서)", "d"), f"{e['Cx']:.2f}, {e['Cy']:.2f} cm"])
        elif "Cy" in e:
            etc.append([("Cy", "k"), ("도심 (웨브 바깥면에서)", "d"), f"{e['Cy']:.2f} cm"])
        if etc:
            self._table("기타", None, etc)

    # ── 내보내기 ─────────────────────────────────────────────
    def copy_name(self):
        if not self.cur:
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(self.cur["name"])
        self.status.config(text=f"  '{self.cur['name']}' 을(를) 클립보드에 복사했습니다.")

    def save_csv(self):
        f = self.fam
        path = filedialog.asksaveasfilename(parent=self.win, title="CSV 저장", defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")], initialfile=f"강재단면_{FAM_INFO[f][0]}.csv")
        if not path:
            return
        cols = COLS[f]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fp:
                w = csv.writer(fp)
                w.writerow([c[1] for c in cols])
                for iid, e in self.rows.items():
                    w.writerow(self.tree.item(iid, "values"))
        except OSError as ex:
            messagebox.showerror("저장 실패", str(ex), parent=self.win)
            return
        self.status.config(text=f"  CSV 를 저장했습니다: {path}")


def open_section_list(parent, username=""):
    return SectionListWindow(parent, username=username)
