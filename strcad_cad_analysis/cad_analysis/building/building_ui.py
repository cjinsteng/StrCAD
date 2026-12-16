"""층별 부재검토 결과 창 · 3D 모델 보기 창 (MIDAS Gen 텍스트 내보내기)."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH

LV_COL = {"오류": "#b91c1c", "주의": "#b45309", "참고": "#475569"}
K3 = {"column": "#dc2626", "girder": "#2563eb", "beam": "#16a34a", "wall": "#6b7280", "masonry": "#a16207"}


class StoryCheckWindow(tk.Toplevel):
    COLS = (("story", "층", 60), ("level", "구분", 50), ("loc", "위치 (축)", 230), ("kind", "종류", 50),
            ("n", "개수", 45), ("msg", "내용", 560))

    def __init__(self, master, app, rows, stories, rerun, fixed=None):
        super().__init__(master)
        self.app, self.rows, self.rerun = app, rows, rerun
        self.title("층별 부재검토 — 중심축 기준")
        self.transient(master)
        self.geometry("1080x600")
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        n = {k: sum(1 for r in rows if r["level"] == k) for k in ("오류", "주의", "참고")}
        ttk.Label(top, font=TH.FONT_B, text=f"오류 {n['오류']} · 주의 {n['주의']} · 참고 {n['참고']}").pack(side="left")
        ttk.Label(top, text="  층").pack(side="left")
        self.fs = tk.StringVar(value="전체")
        sts = ["전체"] + [s["name"] for s in reversed(stories)]
        cb = ttk.Combobox(top, textvariable=self.fs, values=sts, state="readonly", width=8)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.fl = tk.StringVar(value="전체")
        cb2 = ttk.Combobox(top, textvariable=self.fl, values=("전체", "오류", "주의", "참고"), state="readonly", width=6)
        cb2.pack(side="left", padx=4)
        cb2.bind("<<ComboboxSelected>>", lambda e: self.fill())
        ttk.Button(top, text="↻ 다시 검토", command=self._rerun).pack(side="left", padx=8)
        ttk.Button(top, text="🧊 3D에서 오류 보기", command=lambda: app.view_3d(issues=self.rows)).pack(side="left")
        self.mark = tk.BooleanVar(value=app.cfg.get("show_check", True))
        ttk.Checkbutton(top, text="도면(2D)에 오류 표시", variable=self.mark, command=self._mark).pack(side="left", padx=8)
        self.fix = tk.BooleanVar(value=app.cfg.get("story_fix", True))
        ttk.Checkbutton(top, text="검토 전 층별 맞춤(추가 분석)", variable=self.fix, command=self._fix).pack(side="left")
        ttk.Button(top, text="⊕ 기준점 찍기", command=self._ref).pack(side="left", padx=6)
        ttk.Label(top, text="클릭 = 그 자리로 · 더블클릭 = 그 층 도면 열기",
                  foreground=TH.MUTED).pack(side="right")
        frm = ttk.Frame(self, padding=(8, 0, 8, 8))
        frm.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(frm, columns=[c[0] for c in self.COLS], show="headings")
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("loc", "msg") else "center")
        for k, c in LV_COL.items():
            self.tv.tag_configure(k, foreground=c)
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", self._dbl)
        self.tv.bind("<<TreeviewSelect>>", self._sel)
        self._map = {}
        txt = "  ".join(f"[{s['name']}] {s.get('shift_note', '')}" for s in stories if s.get("res") is not None)
        if fixed:
            nm = {s["sheet_id"]: s["name"] for s in stories}
            txt = ("층별 맞춤(저장됨): " + " · ".join(
                f"{nm.get(k, k)} 절점 {v.get('snap', 0)}·합침 {v.get('merge', 0)}·보끝이음 {v.get('join', 0)}·벽→보 {v.get('wall', 0)}·나눔 {v.get('split', 0)}·기둥 +{v.get('col', 0)}·보 +{v.get('horz', 0)}"
                for k, v in fixed.items()) + "\n" + txt)
        info = ttk.Label(self, foreground=TH.MUTED, padding=(8, 0, 8, 6), justify="left", wraplength=1040, text=txt)
        info.pack(fill="x")
        self.fill()

    def fill(self):
        self.tv.delete(*self.tv.get_children())
        self._map.clear()
        fs, fl = self.fs.get(), self.fl.get()
        for r in self.rows:
            if fs != "전체" and r["story"] != fs:
                continue
            if fl != "전체" and r["level"] != fl:
                continue
            iid = self.tv.insert("", "end", tags=(r["level"],), values=(
                r["story"], r["level"], r["loc"], r["kind"], r.get("n", 1), r["msg"]))
            self._map[iid] = r

    def _dbl(self, _e):
        sel = self.tv.selection()
        if sel and sel[0] in self._map:
            r = self._map[sel[0]]
            self.app.goto_story_member(r.get("sheet_id"), r.get("member_ids") or [])
            self.app.show_check_row(r)

    def _sel(self, _e):
        sel = self.tv.selection()
        if sel and sel[0] in self._map:
            self.app.show_check_row(self._map[sel[0]])

    def _mark(self):
        self.app.cfg["show_check"] = self.mark.get()
        self.app._save_cfg()
        if self.app.mode == "result":
            self.app.redraw()

    def _fix(self):
        self.app.cfg["story_fix"] = self.fix.get()
        self.app._save_cfg()

    def _ref(self):
        self.app.pick_ref_point()

    def _rerun(self):
        self.destroy()
        self.rerun()


# ============================================================================
ST_PAL = ("#f59e0b", "#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#f87171", "#60a5fa", "#facc15", "#fb923c", "#4ade80")


def parse_ids(text):
    """'1 3 5to9 12~14 20-22' → [1, 3, 5, 6, 7, 8, 9, 12, 13, 14, 20, 21, 22]  (MIDAS 처럼 'to' 범위)"""
    out = []
    for tok in text.replace(",", " ").split():
        t = tok.lower().replace("~", "to").replace("-", "to")
        if "to" in t:
            a, _, b = t.partition("to")
            try:
                a, b = int(a), int(b)
            except ValueError:
                continue
            if a > b:
                a, b = b, a
            out.extend(range(a, min(b, a + 200000) + 1))
        else:
            try:
                out.append(int(t))
            except ValueError:
                pass
    return out


def fmt_ids(ids, limit=40):
    """[1,2,3,5] → '1to3 5'"""
    ids = sorted(set(ids))
    parts, k = [], 0
    while k < len(ids):
        j = k
        while j + 1 < len(ids) and ids[j + 1] == ids[j] + 1:
            j += 1
        parts.append(str(ids[k]) if j == k else (f"{ids[k]} {ids[j]}" if j == k + 1 else f"{ids[k]}to{ids[j]}"))
        k = j + 1
        if len(parts) >= limit:
            parts.append("…")
            break
    return " ".join(parts)


def _dseg(px, py, a, b):
    ax_, ay = a[0], a[1]
    bx, by = b[0], b[1]
    L2 = (bx - ax_) ** 2 + (by - ay) ** 2
    if L2 < 1e-9:
        return math.hypot(px - ax_, py - ay)
    t = max(0.0, min(1.0, ((px - ax_) * (bx - ax_) + (py - ay) * (by - ay)) / L2))
    return math.hypot(px - (ax_ + t * (bx - ax_)), py - (ay + t * (by - ay)))


def _inside(px, py, poly):
    c = False
    n = len(poly)
    for k in range(n):
        x1, y1 = poly[k][0], poly[k][1]
        x2, y2 = poly[(k + 1) % n][0], poly[(k + 1) % n][1]
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / ((y2 - y1) or 1e-12) + x1:
            c = not c
    return c


SEL = "#ff3d8b"                       # 선택 색 (MIDAS 처럼 분홍)


class View3D(ttk.Frame):
    """3D 작업환경 (MIDAS Gen NX 모티브) — 메인 화면의 '🧊 3D 모델' 탭에 들어감.
    · 왼쪽 끌기 = 돌리기 (끈 방향), 오른쪽/가운데 끌기 = 옮기기, 휠 = 마우스 자리 기준 확대·축소
    · 클릭 = 부재(요소)·절점 선택, Ctrl+클릭 = 더하기/빼기, Shift+끌기 = 상자 선택, Esc = 해제
    · 절점·요소 번호(= MGT 번호) 표시, 위 칸에 번호 입력(예: 724 725 3252, 10to20) → 그 부재 선택·확대
    · 오른쪽 Works 목록과 연동 (Stories · Nodes · Elements · Section · Thickness)"""

    def __init__(self, master, app, md, stories, rebuild, export, opts, issues=None):
        super().__init__(master)
        self.app, self.md, self.stories = app, md, stories
        self.rebuild, self.export = rebuild, export
        self.sel_e, self.sel_n = set(), set()
        self._vis, self._vnodes = [], {}
        top = ttk.Frame(self, padding=(6, 4))
        top.pack(fill="x")
        self.up = tk.BooleanVar(value=opts.get("up", True))
        self.copy = tk.BooleanVar(value=opts.get("copy_down", True))
        ttk.Button(top, text="↻ 층 도면 다시 읽기", command=lambda: app.view_3d(issues=self.issues)).pack(side="left")
        ttk.Label(top, text="  기둥·벽:").pack(side="left")
        ttk.Radiobutton(top, text="그 층 → 위층", value=True, variable=self.up, command=self._rebuild).pack(side="left")
        ttk.Radiobutton(top, text="→ 아래층", value=False, variable=self.up, command=self._rebuild).pack(side="left")
        ttk.Checkbutton(top, text="도면 없는 층은 위 도면 이어 내림", variable=self.copy,
                        command=self._rebuild).pack(side="left", padx=6)
        # 번호 입력 (MIDAS 의 절점·요소 선택 칸)
        nf = tk.Frame(top, bg="#ecfccb", highlightthickness=1, highlightbackground="#84cc16")
        nf.pack(side="left", padx=8)
        self.node_ent = tk.StringVar()
        self.elem_ent = tk.StringVar()
        for txt, var, kind in (("● 절점", self.node_ent, "n"), ("╱ 요소", self.elem_ent, "e")):
            tk.Label(nf, text=txt, bg="#ecfccb", font=(TH.FAM, 9, "bold")).pack(side="left", padx=(6, 2))
            en = ttk.Entry(nf, textvariable=var, width=16)
            en.pack(side="left", pady=2)
            en.bind("<Return>", lambda e, k=kind: self.select_text(k))
        ttk.Button(top, text="📄 GEN(txt)", command=lambda: self.export(self.md)).pack(side="right")
        vb = ttk.Frame(self, padding=(6, 0, 6, 2))
        vb.pack(fill="x")
        for t, yaw, pit in (("등각", -40, 30), ("평면", 0, 89.9), ("정면 X", 0, 0), ("측면 Y", -90, 0)):
            ttk.Button(vb, text=t, width=6, command=lambda y=yaw, p=pit: self.set_view(y, p)).pack(side="left", padx=1)
        ttk.Button(vb, text="⛶", width=3, command=lambda: self.set_view(self.yaw, self.pitch)).pack(side="left", padx=1)
        self.show = {k: tk.BooleanVar(value=True) for k in ("column", "girder", "beam", "wall")}
        for k, t in (("column", "기둥"), ("girder", "거더"), ("beam", "보"), ("wall", "벽")):
            ttk.Checkbutton(vb, text=t, variable=self.show[k], command=self.redraw).pack(side="left", padx=2)
        self.num_n = tk.BooleanVar(value=False)
        self.num_e = tk.BooleanVar(value=False)
        ttk.Checkbutton(vb, text="절점 번호", variable=self.num_n, command=self.redraw).pack(side="left", padx=(10, 2))
        ttk.Checkbutton(vb, text="요소 번호", variable=self.num_e, command=self.redraw).pack(side="left", padx=2)
        self.info = ttk.Label(vb, foreground=TH.MUTED)
        self.info.pack(side="right")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.side = side = ttk.Frame(body, padding=4, width=250)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.cv = tk.Canvas(body, bg="#0b1220", highlightthickness=0, cursor="arrow")
        self.cv.pack(side="left", fill="both", expand=True)
        self.sel_lbl = tk.Label(self, text="", anchor="w", bg="#111827", fg="#f9a8d4", font=(TH.FAM, 9))
        self.sel_lbl.pack(fill="x")
        # 층 고르기
        self.lf = ttk.LabelFrame(side, text="층 (체크한 층만)", padding=4)
        self.lf.pack(fill="x")
        self.st_on, self.st_col = {}, {}
        self.mode = tk.StringVar(value="stack")
        mf = ttk.LabelFrame(side, text="보기", padding=4)
        mf.pack(fill="x", pady=(6, 0))
        ttk.Radiobutton(mf, text="쌓기 (실제 층 높이)", value="stack", variable=self.mode, command=self.redraw).pack(anchor="w")
        ttk.Radiobutton(mf, text="겹쳐 보기 (한 바닥, 층별 색)", value="overlap", variable=self.mode,
                        command=self._overlap).pack(anchor="w")
        self.hl = tk.BooleanVar(value=False)
        ttk.Checkbutton(mf, text="오류 강조 (나머지 흐리게)", variable=self.hl, command=self.redraw).pack(anchor="w")
        self.of = ttk.LabelFrame(side, text="층별 검토 오류", padding=4)
        self.of.pack(fill="both", expand=True, pady=(6, 0))
        self.tv = ttk.Treeview(self.of, columns=("lv", "st", "msg"), show="headings", height=10)
        for k, t, w in (("lv", "구분", 38), ("st", "층", 42), ("msg", "내용", 150)):
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k == "msg" else "center")
        for k, c in LV_COL.items():
            self.tv.tag_configure(k, foreground=c)
        sb = ttk.Scrollbar(self.of, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.tv.bind("<Double-1>", lambda e: self._goto())
        self.msg = ttk.Label(side, foreground="#b45309", wraplength=235, justify="left")
        self.msg.pack(fill="x", pady=(4, 0))
        self.cur = None
        self.yaw, self.pitch, self.zoom, self.pan = -40.0, 30.0, 1.0, [0.0, 0.0]
        self._drag = None
        cv = self.cv
        cv.bind("<Configure>", lambda e: self.redraw())
        cv.bind("<ButtonPress-1>", self._b1_down)
        cv.bind("<B1-Motion>", self._move)
        cv.bind("<ButtonRelease-1>", self._b1_up)
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            cv.bind(b, lambda e: self._start(e, "pan"))
        for b in ("<B2-Motion>", "<B3-Motion>"):
            cv.bind(b, self._move)
        cv.bind("<ButtonRelease-3>", self._b3_up)
        cv.bind("<ButtonRelease-2>", lambda e: setattr(self, "_drag", None))
        cv.bind("<MouseWheel>", lambda e: self._wheel(1 if e.delta > 0 else -1, e))
        cv.bind("<Button-4>", lambda e: self._wheel(1, e))
        cv.bind("<Button-5>", lambda e: self._wheel(-1, e))
        cv.bind("<Double-1>", self._dbl)
        self._pending = False
        self.set_model(md, stories, issues)

    # ------------------------------------------------------------------ 모델·층·오류
    def set_model(self, md, stories=None, issues=None):
        self.md = md
        if stories is not None:
            self.stories = stories
        if issues is not None:
            self.issues = [r for r in issues if r.get("xys") or r.get("member_ids")]
        elif not hasattr(self, "issues"):
            self.issues = []
        self.sel_e, self.sel_n = set(), set()
        for w in self.lf.winfo_children():
            w.destroy()
        old = {n: v.get() for n, v in self.st_on.items()}
        self.st_on, self.st_col = {}, {}
        names = [n for n, _lv in reversed(md.levels)] if md and md.levels else [s["name"] for s in reversed(self.stories)]
        lv = dict(md.levels) if md else {}
        for k, n in enumerate(names):
            v = tk.BooleanVar(value=old.get(n, True))
            self.st_on[n] = v
            self.st_col[n] = ST_PAL[k % len(ST_PAL)]
            row = ttk.Frame(self.lf)
            row.pack(fill="x")
            tk.Label(row, text="■", fg=self.st_col[n], font=(TH.FAM, 10)).pack(side="left")
            ttk.Checkbutton(row, text=f"{n}  ({lv.get(n, 0):+.2f})", variable=v, command=self.redraw).pack(side="left")
        bb = ttk.Frame(self.lf)
        bb.pack(fill="x", pady=(2, 0))
        ttk.Button(bb, text="전체", width=6, command=lambda: self._all(True)).pack(side="left")
        ttk.Button(bb, text="해제", width=6, command=lambda: self._all(False)).pack(side="left", padx=2)
        self.tv.delete(*self.tv.get_children())
        self._imap = {}
        for r in self.issues:
            iid = self.tv.insert("", "end", tags=(r["level"],), values=(r["level"], r["story"], f"{r['loc']} · {r['msg']}"))
            self._imap[iid] = r
        self.of.config(text=f"층별 검토 오류 {len(self.issues)}건")
        self.hl.set(bool(self.issues) and self.hl.get())
        self.hk = {}
        for r in self.issues:
            for mid in r.get("member_ids") or []:
                self.hk[(r["story"], mid)] = r["level"]
        # 요소 ↔ 부재 찾기표
        self.e_of_member = {}
        for k, e in enumerate(md.elems if md else []):
            self.e_of_member.setdefault((e["story"], getattr(e.get("member"), "id", None)), []).append(k)
        self.redraw()
        self._sel_changed()

    def set_issues(self, issues):
        self.set_model(self.md, None, issues or [])

    def _all(self, on):
        for v in self.st_on.values():
            v.set(on)
        self.redraw()

    def _overlap(self):
        if self.pitch < 60:
            self.pitch = 89.9
        self.redraw()

    def _rebuild(self):
        self.set_model(self.rebuild({"up": self.up.get(), "copy_down": self.copy.get()}))
        self.app._works_fill()

    def set_view(self, yaw, pitch):
        self.yaw, self.pitch, self.zoom, self.pan = yaw, pitch, 1.0, [0.0, 0.0]
        self.redraw()

    # ------------------------------------------------------------------ 마우스
    def _start(self, e, mode):
        self._drag = (mode, e.x, e.y, self.yaw, self.pitch, list(self.pan), False)

    def _b1_down(self, e):
        self.cv.focus_set()
        self._start(e, "box" if e.state & 0x1 else "rot")

    def _move(self, e):
        if not self._drag:
            return
        mode, x0, y0, yaw, pit, pan, moved = self._drag
        if not moved and abs(e.x - x0) + abs(e.y - y0) < 4:
            return
        self._drag = (mode, x0, y0, yaw, pit, pan, True)
        if mode == "rot":
            self.yaw = yaw + (e.x - x0) * 0.4          # 잡고 끄는 방향으로 돈다 (왼쪽으로 끌면 앞쪽이 왼쪽으로)
            self.pitch = max(-89.9, min(89.9, pit + (e.y - y0) * 0.4))
        elif mode == "pan":
            self.pan = [pan[0] + (e.x - x0), pan[1] + (e.y - y0)]
        else:
            self.cv.delete("box")
            self.cv.create_rectangle(x0, y0, e.x, e.y, outline=SEL, dash=(4, 2), tags=("box",))
            return
        if not self._pending:
            self._pending = True
            self.after(30, self._flush)

    def _b1_up(self, e):
        d, self._drag = self._drag, None
        if not d:
            return
        mode, x0, y0, _y, _p, _pan, moved = d
        add = bool(e.state & 0x4)
        if mode == "box" and moved:
            self.cv.delete("box")
            self._box_select(min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y), add or True)
        elif not moved:
            self._click(e.x, e.y, add)

    def _dbl(self, e):
        hit = self._hit(e.x, e.y)
        if hit and hit[0] == "e":
            if hit[1] not in self.sel_e:
                self.select([hit[1]], [], add=False)
            self.app.v3d_edit()

    def _b3_up(self, e):
        d, self._drag = self._drag, None
        if d and not d[6]:
            self._menu(e)

    def _flush(self):
        self._pending = False
        self.redraw()

    def _wheel(self, d, e=None):
        """마우스(화살표) 자리를 기준으로 확대·축소"""
        f = 1.15 if d > 0 else 1 / 1.15
        W, H = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        mx, my = (e.x, e.y) if e is not None else (W / 2, H / 2)
        ox, oy = W / 2 + self.pan[0], H / 2 + self.pan[1]
        nx, ny = mx - (mx - ox) * f, my - (my - oy) * f
        self.zoom *= f
        self.pan = [nx - W / 2, ny - H / 2]
        self.redraw()

    # ------------------------------------------------------------------ 선택
    def _click(self, x, y, add):
        hit = self._hit(x, y)
        if hit is None:
            if not add:
                self.select([], [], add=False)
            return
        kind, k = hit
        if kind == "n":
            if add and k in self.sel_n:
                self.sel_n.discard(k)
                self._sel_changed()
                self.redraw()
            else:
                self.select([], [k], add=add)
        else:
            if add and k in self.sel_e:
                self.sel_e.discard(k)
                self._sel_changed()
                self.redraw()
            else:
                self.select([k], [], add=add)

    def _hit(self, x, y):
        best_n = min(((math.hypot(x - p[0], y - p[1]), i) for i, p in self._vnodes.items()), default=None)
        best = None
        walls = []
        for k, typ, pts, d in self._vis:
            if typ == "WALL":
                walls.append((k, pts, d))
                continue
            dd = _dseg(x, y, pts[0], pts[1])
            if dd <= 7 and (best is None or dd < best[0]):
                best = (dd, k)
        if best_n and best_n[0] <= 5 and (best is None or best_n[0] < best[0] + 1.5):
            return ("n", best_n[1])               # 절점이 선보다 가까우면 절점
        if best:
            return ("e", best[1])
        if best_n and best_n[0] <= 5:
            return ("n", best_n[1])
        inn = [(d, k) for k, pts, d in walls if _inside(x, y, pts)]
        if inn:
            return ("e", min(inn)[1])
        return None

    def _box_select(self, x0, y0, x1, y1, add):
        es = [k for k, _t, pts, _d in self._vis if all(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in pts)]
        ns = [i for i, p in self._vnodes.items() if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
        self.select(es, ns, add=add)

    def select(self, elems, nodes, add=False, focus=False):
        if not add:
            self.sel_e, self.sel_n = set(), set()
        self.sel_e |= set(elems)
        self.sel_n |= set(nodes)
        for k in elems:                               # 숨긴 층이면 켬
            st = self.md.elems[k]["story"]
            if st in self.st_on and not self.st_on[st].get():
                self.st_on[st].set(True)
        self._sel_changed()
        if focus:
            self.focus_sel()
        else:
            self.redraw()

    def select_text(self, kind):
        """번호 칸 Enter → 그 번호 선택 + 확대"""
        md = self.md
        if not md:
            return
        ids = parse_ids((self.node_ent if kind == "n" else self.elem_ent).get())
        if kind == "n":
            ns = [i - 1 for i in ids if 1 <= i <= len(md.nodes)]
            self.select([], ns, add=False, focus=True)
        else:
            es = [i - 1 for i in ids if 1 <= i <= len(md.elems)]
            self.select(es, [], add=False, focus=True)

    def select_members(self, story, member_ids, focus=True):
        es = [k for mid in member_ids for k in self.e_of_member.get((story, mid), [])]
        self.select(es, [], add=False, focus=focus)

    def focus_sel(self):
        md = self.md
        idx = {i for k in self.sel_e for i in md.elems[k]["nodes"]} | set(self.sel_n)
        if not idx:
            self.redraw()
            return
        self.pan = [0.0, 0.0]
        P, *_r = self._proj_setup()
        pts = [P(*md.nodes[i])[:2] for i in idx]
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        W, H = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        f = min(W * 0.6 / max(x1 - x0, 40), H * 0.6 / max(y1 - y0, 40))
        f = max(0.2, min(f, 40.0 / self.zoom))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.zoom *= f
        self.pan = [-(cx - W / 2) * f, -(cy - H / 2) * f]
        self.redraw()

    def _sel_changed(self):
        md = self.md
        self.node_ent.set(fmt_ids([i + 1 for i in self.sel_n]))
        self.elem_ent.set(fmt_ids([k + 1 for k in self.sel_e]))
        txt = f"선택: 요소 {len(self.sel_e)} · 절점 {len(self.sel_n)}"
        if len(self.sel_e) == 1 and md:
            k = next(iter(self.sel_e))
            e = md.elems[k]
            nm = e.get("name") or ""
            if e["type"] == "BEAM":
                sec = next((s for s in md.secs.values() if s["id"] == e["sec"]), None)
                st = f"단면 {e['sec']} : {sec['name']} ({sec['b']:.0f}×{sec['h']:.0f})" if sec else ""
            else:
                st = f"두께 {e['thk']} mm"
            kk = {"column": "기둥", "girder": "거더", "beam": "보", "wall": "벽", "masonry": "조적"}.get(e["kind"], e["kind"])
            txt += (f"   |   요소 {k + 1} · {kk} {nm} · 층 {e['story']} · {st} · 절점 "
                    + "-".join(str(i + 1) for i in e["nodes"]))
        elif len(self.sel_n) == 1 and md:
            i = next(iter(self.sel_n))
            x, y, z = md.nodes[i]
            txt += f"   |   절점 {i + 1} · X {x:.3f} · Y {y:.3f} · Z {z:.3f} m"
        self.sel_lbl.config(text="  " + txt + "      (클릭 선택 · Ctrl+클릭 더하기 · Shift+끌기 상자 · Esc 해제 · Del 삭제 · 더블클릭 수정 · Works 단면 끌어 놓기)")
        cb = getattr(self.app, "_v3d_selected", None)
        if cb:
            cb(self)

    def _menu(self, e):
        hit = self._hit(e.x, e.y)
        mn = tk.Menu(self, tearoff=0)
        if hit and hit[0] == "e":
            k = hit[1]
            el = self.md.elems[k]
            m = el.get("member")
            st = next((s for s in self.stories if s["name"] == el["story"]), None)
            mn.add_command(label=f"요소 {k + 1} — 2D 도면에서 보기 ({el['story']})",
                           state="normal" if st and st.get("sheet_id") is not None and m is not None else "disabled",
                           command=lambda: self.app.goto_story_member(st["sheet_id"], [m.id]))
            mn.add_separator()
        if hit and hit[0] == "e" and hit[1] not in self.sel_e:
            self.select([hit[1]], [], add=False)
        n = len(self.sel_e)
        if n:
            ap = self.app
            mn.add_command(label=f"✎ 선택한 부재 {n}개 수정 (이름·크기)…", command=ap.v3d_edit)
            km = tk.Menu(mn, tearoff=0)
            for k, t in (("girder", "거더"), ("beam", "보"), ("wall", "벽"), ("masonry", "조적벽")):
                km.add_command(label=f"→ {t}", command=lambda k=k: ap.v3d_kind(k))
            mn.add_cascade(label="종류 바꾸기 (선부재)", menu=km)
            mn.add_command(label=f"🗑 삭제 ({n}개)   Del", command=ap.v3d_delete)
            mn.add_command(label="↶ 되돌리기   Ctrl+Z", command=ap.v3d_undo)
            mn.add_separator()
        mn.add_command(label="선택 해제", command=lambda: self.select([], [], add=False))
        mn.add_command(label="선택한 부재로 확대", command=self.focus_sel)
        mn.add_command(label="전체 보기", command=lambda: self.set_view(self.yaw, self.pitch))
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

    # ------------------------------------------------------------------ 오류 목록
    def _pick(self):
        sel = self.tv.selection()
        self.cur = self._imap.get(sel[0]) if sel else None
        if self.cur is None:
            return
        r = self.cur
        self.msg.config(text=f"[{r['level']}] {r['story']} · {r['loc']}\n{r['msg']}")
        if r["story"] in self.st_on and not self.st_on[r["story"]].get():
            self.st_on[r["story"]].set(True)
        pts = self._issue_pts(r)
        if pts:                                    # 그 자리를 가운데로
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            self.zoom = max(self.zoom, 2.5)
            self.pan = [0.0, 0.0]
            sx, sy = self._issue_pts(r)[0]
            self.pan = [W / 2 - sx, H / 2 - sy]
        self.redraw()

    def _goto(self):
        if self.cur is not None:
            self.app.goto_story_member(self.cur.get("sheet_id"), self.cur.get("member_ids") or [])

    # ------------------------------------------------------------------ 투영
    def _proj_setup(self):
        md = self.md
        W, H = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        on = {n for n, v in self.st_on.items() if v.get()}
        ov = self.mode.get() == "overlap"
        xs = [p[0] for p in md.nodes]
        ys = [p[1] for p in md.nodes]
        zs = [p[2] for p in md.nodes] if not ov else [0.0]
        cx, cy, cz = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2
        span = max(max(xs) - min(xs), max(ys) - min(ys), (max(zs) - min(zs)) * 2, 1.0)
        sc = 0.85 * min(W, H) / span * self.zoom
        ya, pa = math.radians(self.yaw), math.radians(self.pitch)
        cyw, syw, cp, sp = math.cos(ya), math.sin(ya), math.cos(pa), math.sin(pa)
        ox, oy = W / 2 + self.pan[0], H / 2 + self.pan[1]

        def P(x, y, z):
            if ov:
                z = 0.0
            x, y, z = x - cx, y - cy, z - cz
            xr = x * cyw - y * syw
            yr = x * syw + y * cyw
            # 오른손 좌표 (평면 보기 = 2D 도면과 같은 방향: X 오른쪽, Y 위) · 깊이 = 화면 안쪽으로 클수록 멀다
            return ox + xr * sc, oy - (z * cp + yr * sp) * sc, yr * cp - z * sp
        return P, on, ov, (xs, ys, cx, cy, cz, span, sc, cyw, syw, cp, sp, ox, oy)

    def _issue_pts(self, r):
        md = self.md
        if not md or not md.nodes or not r.get("xys"):
            return []
        P, _on, _ov, _k = self._proj_setup()
        dx, dy = md.shift.get(r["story"], (0.0, 0.0))
        ox, oy = md.origin
        z = dict(md.levels).get(r["story"], 0.0)
        out = []
        for x, y in r["xys"][:60]:
            sx, sy, _d = P((x + dx - ox) / 1000.0, (y + dy - oy) / 1000.0, z)
            out.append((sx, sy))
        return out

    def redraw(self):
        cv = self.cv
        cv.delete("all")
        md = self.md
        W, H = max(cv.winfo_width(), 100), max(cv.winfo_height(), 100)
        self._vis, self._vnodes = [], {}
        if not md or not md.nodes:
            cv.create_text(W / 2, H / 2, fill="#94a3b8", text="층에 연결된 도면이 없습니다 — 층 정보(Story)에서 Tracing Drawing 을 고르세요")
            return
        P, on, ov, k = self._proj_setup()
        xs, ys, cx, cy, cz, span, sc, cyw, syw, cp, sp, ox, oy = k
        pr = [P(*p) for p in md.nodes]
        hl = self.hl.get() and bool(self.hk)
        cur_keys = {(self.cur["story"], m) for m in (self.cur.get("member_ids") or [])} if self.cur else set()
        walls, lines, cols = [], [], []
        vis_nodes = set()
        for ek, e in enumerate(md.elems):
            if e["story"] not in on:
                continue
            kk = e["kind"] if e["kind"] in K3 else "beam"
            if not self.show["wall" if kk in ("wall", "masonry") else kk].get():
                continue
            mid = getattr(e.get("member"), "id", None)
            key = (e["story"], mid)
            lvl = self.hk.get(key)
            sel = ek in self.sel_e
            if sel:
                col, w = SEL, 3
            elif key in cur_keys:
                col, w = "#fde047", 4
            elif lvl and self.hl.get():
                col, w = LV_COL[lvl], 3
            elif hl:
                col, w = "#334155", 1
            else:
                col, w = (self.st_col.get(e["story"], "#94a3b8") if ov else K3[kk]), (2 if kk == "column" else 1)
            pts = [pr[i] for i in e["nodes"]]
            vis_nodes.update(e["nodes"])
            d = sum(p[2] for p in pts) / len(pts)
            self._vis.append((ek, e["type"], [(p[0], p[1]) for p in pts], d))
            if e["type"] == "WALL":
                walls.append((d, col, w, pts, bool(lvl and self.hl.get()) or key in cur_keys or sel, ek))
            elif kk == "column" and ov:
                cols.append((d, col, w, pts, ek))
            else:
                lines.append((d, col, w, pts, ek))
        for d, col, w, pts, bad, ek in sorted(walls, key=lambda t: -t[0]):
            if ov:
                cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=col, width=max(w, 2))
            else:
                cv.create_polygon(*[c for p in pts for c in p[:2]], fill=col if bad else "#64748b",
                                  stipple="gray50" if bad else "gray25", outline=col if bad else "#94a3b8",
                                  width=2 if ek in self.sel_e else 1)
        for d, col, w, pts, ek in sorted(lines, key=lambda t: -t[0]):
            cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=col, width=w)
        for d, col, w, pts, ek in cols:
            x, y = pts[0][0], pts[0][1]
            r = 3 + w
            cv.create_rectangle(x - r, y - r, x + r, y + r, outline=col, width=2)
        for d, col, w, pts, bad, ek in walls:            # 선택한 것은 맨 위에 다시
            if ek in self.sel_e and not ov:
                cv.create_polygon(*[c for p in pts for c in p[:2]], fill=SEL, stipple="gray50", outline=SEL, width=2)
        for d, col, w, pts, ek in lines:
            if ek in self.sel_e:
                cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=SEL, width=4)
        self._vnodes = {i: (pr[i][0], pr[i][1]) for i in vis_nodes}
        # 선택 절점
        for i in self.sel_n:
            if i < len(pr):
                x, y = pr[i][0], pr[i][1]
                cv.create_rectangle(x - 4, y - 4, x + 4, y + 4, outline=SEL, fill=SEL)
        # 번호 (MGT 번호)
        cen = []
        for ek, _t, pts, _d in self._vis:
            x = sum(p[0] for p in pts) / len(pts)
            y = sum(p[1] for p in pts) / len(pts)
            if 0 <= x <= W and 0 <= y <= H:
                cen.append((ek, x, y))
        onn = [i for i, p in self._vnodes.items() if 0 <= p[0] <= W and 0 <= p[1] <= H]
        many = len(cen) > 1500 or len(onn) > 1500           # 화면 안에 너무 많으면 선택한 것만
        if self.num_e.get():
            for ek, x, y in cen:
                if many and ek not in self.sel_e:
                    continue
                cv.create_text(x, y, text=str(ek + 1), fill=SEL if ek in self.sel_e else "#67e8f9",
                               font=(TH.FAM, 8, "bold" if ek in self.sel_e else "normal"))
        if self.num_n.get():
            nv = [i for i in self.sel_n if i in self._vnodes] if many else onn
            for i in nv:
                x, y = pr[i][0], pr[i][1]
                if 0 <= x <= W and 0 <= y <= H:
                    cv.create_text(x + 3, y - 3, text=str(i + 1), anchor="sw",
                                   fill=SEL if i in self.sel_n else "#fde68a", font=(TH.FAM, 7))
        if (self.num_e.get() or self.num_n.get()) and many:
            cv.create_text(W - 10, 10, anchor="ne", fill="#94a3b8", font=(TH.FAM, 9),
                           text="화면에 부재가 많아 번호는 선택한 것만 — 확대하거나 층을 줄이세요")
        # 오류 위치 표시
        if self.issues and self.hl.get():
            for r in self.issues:
                if r["story"] not in on:
                    continue
                big = r is self.cur
                rr = 12 if big else 6
                c = "#fde047" if big else LV_COL.get(r["level"], "#f87171")
                for k2, (sx, sy) in enumerate(self._issue_pts(r)):
                    cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, outline=c, width=3 if big else 2)
                    if big and k2 == 0:
                        cv.create_text(sx + rr + 4, sy, text=r["msg"][:60], fill="#fde047", anchor="w",
                                       font=(TH.FAM, 9, "bold"))
        # 층 레벨 표시
        if not ov:
            for name, lv in md.levels:
                if name not in on:
                    continue
                x, y, z = min(xs) - cx - span * 0.04, min(ys) - cy, lv - cz
                xr, yr = x * cyw - y * syw, x * syw + y * cyw
                sx, sy_ = ox + xr * sc, oy - (z * cp + yr * sp) * sc
                cv.create_text(sx, sy_, text=f"{name}  {lv:+.2f}", fill=self.st_col.get(name, "#fbbf24"), anchor="e",
                               font=(TH.FAM, 9, "bold"))
        else:
            cv.create_text(12, 12, anchor="nw", fill="#e2e8f0", font=(TH.FAM, 10, "bold"),
                           text="겹쳐 보기: " + "  ".join(n for n in self.st_on if n in on))
        # 축 표시 (왼쪽 아래)
        ax0 = (40, H - 40)
        for (vx, vy, vz), t, c in (((1, 0, 0), "X", "#f87171"), ((0, 1, 0), "Y", "#4ade80"), ((0, 0, 1), "Z", "#60a5fa")):
            xr, yr = vx * cyw - vy * syw, vx * syw + vy * cyw
            ex, ey = ax0[0] + xr * 28, ax0[1] - (vz * cp + yr * sp) * 28
            cv.create_line(*ax0, ex, ey, fill=c, width=2)
            cv.create_text(ex, ey, text=t, fill=c, font=(TH.FAM, 8, "bold"))
        self.info.config(text=f"절점 {len(md.nodes):,} · 요소 {len(md.elems):,} · 단면 {len(md.secs)} · 두께 {len(md.thks)}")
