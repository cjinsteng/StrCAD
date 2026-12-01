"""층별 부재검토 결과 창 · 3D 모델 보기 창 (MIDAS Gen 텍스트 내보내기)."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from . import theme as TH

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
                f"{nm.get(k, k)} 절점 {v.get('snap', 0)}·합침 {v.get('merge', 0)}·벽나눔 {v.get('split', 0)}·기둥 +{v.get('col', 0)}·보 +{v.get('horz', 0)}"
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


class View3D(tk.Toplevel):
    """3D 모델 — 층 선택(체크) · 쌓기/겹쳐 보기 · 층별 검토 오류 강조 (돌리기 = 왼쪽 끌기, 옮기기 = 오른쪽 끌기, 확대 = 휠)"""

    def __init__(self, master, app, md, stories, rebuild, export, opts, issues=None):
        super().__init__(master)
        self.app, self.md, self.stories = app, md, stories
        self.rebuild, self.export = rebuild, export
        self.issues = [r for r in (issues or []) if r.get("xys") or r.get("member_ids")]
        self.title("3D 모델 — 층 높이로 쌓기 · 층 골라 겹쳐 보기 · 오류 표시")
        self.transient(master)
        self.geometry("1360x800")
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        self.up = tk.BooleanVar(value=opts.get("up", True))
        self.copy = tk.BooleanVar(value=opts.get("copy_down", True))
        ttk.Label(top, text="도면의 기둥·벽:").pack(side="left")
        ttk.Radiobutton(top, text="그 층 → 위층 (MIDAS Story)", value=True, variable=self.up,
                        command=self._rebuild).pack(side="left")
        ttk.Radiobutton(top, text="그 층 → 아래층", value=False, variable=self.up, command=self._rebuild).pack(side="left")
        ttk.Checkbutton(top, text="도면 없는 아래층은 위 도면 기둥·벽 이어 내림", variable=self.copy,
                        command=self._rebuild).pack(side="left", padx=8)
        ttk.Button(top, text="📄 GEN(txt) 내보내기", command=lambda: self.export(self.md)).pack(side="right")
        vb = ttk.Frame(self, padding=(8, 0))
        vb.pack(fill="x")
        for t, yaw, pit in (("등각", -40, 30), ("평면 (2D)", 0, 89.9), ("정면 X", 0, 0), ("측면 Y", -90, 0)):
            ttk.Button(vb, text=t, command=lambda y=yaw, p=pit: self.set_view(y, p)).pack(side="left", padx=2)
        self.show = {k: tk.BooleanVar(value=True) for k in ("column", "girder", "beam", "wall")}
        for k, t in (("column", "기둥"), ("girder", "거더"), ("beam", "보"), ("wall", "벽")):
            ttk.Checkbutton(vb, text=t, variable=self.show[k], command=self.redraw).pack(side="left", padx=4)
        self.info = ttk.Label(vb, foreground=TH.MUTED)
        self.info.pack(side="right")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        side = ttk.Frame(body, padding=6, width=330)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.cv = tk.Canvas(body, bg="#0f172a", highlightthickness=0)
        self.cv.pack(side="left", fill="both", expand=True)
        # 층 고르기
        lf = ttk.LabelFrame(side, text="층 (체크한 층만)", padding=4)
        lf.pack(fill="x")
        self.st_on = {}
        self.st_col = {}
        names = [n for n, _lv in reversed(md.levels)] if md else [s["name"] for s in reversed(stories)]
        for k, n in enumerate(names):
            v = tk.BooleanVar(value=True)
            self.st_on[n] = v
            self.st_col[n] = ST_PAL[k % len(ST_PAL)]
            row = ttk.Frame(lf)
            row.pack(fill="x")
            tk.Label(row, text="■", fg=self.st_col[n], font=(TH.FAM, 10)).pack(side="left")
            ttk.Checkbutton(row, text=f"{n}  ({dict(md.levels).get(n, 0):+.2f})" if md else n, variable=v,
                            command=self.redraw).pack(side="left")
        bb = ttk.Frame(lf)
        bb.pack(fill="x", pady=(2, 0))
        ttk.Button(bb, text="전체", width=6, command=lambda: self._all(True)).pack(side="left")
        ttk.Button(bb, text="해제", width=6, command=lambda: self._all(False)).pack(side="left", padx=2)
        self.mode = tk.StringVar(value="stack")
        mf = ttk.LabelFrame(side, text="보기", padding=4)
        mf.pack(fill="x", pady=(6, 0))
        ttk.Radiobutton(mf, text="쌓기 (실제 층 높이)", value="stack", variable=self.mode, command=self.redraw).pack(anchor="w")
        ttk.Radiobutton(mf, text="겹쳐 보기 (고른 층을 한 바닥에, 층별 색)", value="overlap", variable=self.mode,
                        command=self._overlap).pack(anchor="w")
        self.hl = tk.BooleanVar(value=bool(self.issues))
        ttk.Checkbutton(mf, text="오류 강조 (나머지는 흐리게)", variable=self.hl, command=self.redraw).pack(anchor="w")
        # 오류 목록
        of = ttk.LabelFrame(side, text=f"층별 검토 오류 {len(self.issues)}건 (고르면 그 자리로)", padding=4)
        of.pack(fill="both", expand=True, pady=(6, 0))
        self.tv = ttk.Treeview(of, columns=("lv", "st", "msg"), show="headings", height=12)
        for k, t, w in (("lv", "구분", 42), ("st", "층", 46), ("msg", "내용", 220)):
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k == "msg" else "center")
        for k, c in LV_COL.items():
            self.tv.tag_configure(k, foreground=c)
        sb = ttk.Scrollbar(of, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self._imap = {}
        for k, r in enumerate(self.issues):
            iid = self.tv.insert("", "end", tags=(r["level"],), values=(r["level"], r["story"], f"{r['loc']} · {r['msg']}"))
            self._imap[iid] = r
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.tv.bind("<Double-1>", lambda e: self._goto())
        self.msg = ttk.Label(side, foreground="#b45309", wraplength=310, justify="left")
        self.msg.pack(fill="x", pady=(4, 0))
        ttk.Label(side, text="더블클릭 = 그 층 도면을 열고 부재 선택", foreground=TH.MUTED).pack(anchor="w")
        self.cur = None
        self.yaw, self.pitch, self.zoom, self.pan = -40.0, 30.0, 1.0, [0.0, 0.0]
        self._drag = None
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.cv.bind("<ButtonPress-1>", lambda e: self._start(e, "rot"))
        self.cv.bind("<ButtonPress-3>", lambda e: self._start(e, "pan"))
        self.cv.bind("<ButtonPress-2>", lambda e: self._start(e, "pan"))
        for b in ("<B1-Motion>", "<B2-Motion>", "<B3-Motion>"):
            self.cv.bind(b, self._move)
        self.cv.bind("<MouseWheel>", lambda e: self._wheel(1 if e.delta > 0 else -1))
        self.cv.bind("<Button-4>", lambda e: self._wheel(1))
        self.cv.bind("<Button-5>", lambda e: self._wheel(-1))
        self._pending = False
        self._index_issues()

    # ------------------------------------------------------------------ 상태
    def _index_issues(self):
        self.hk = {}
        for r in self.issues:
            for mid in r.get("member_ids") or []:
                self.hk[(r["story"], mid)] = r["level"]

    def _all(self, on):
        for v in self.st_on.values():
            v.set(on)
        self.redraw()

    def _overlap(self):
        if self.pitch < 60:
            self.pitch = 89.9
        self.redraw()

    def set_model(self, md):
        self.md = md
        self.redraw()

    def _rebuild(self):
        self.set_model(self.rebuild({"up": self.up.get(), "copy_down": self.copy.get()}))

    def set_view(self, yaw, pitch):
        self.yaw, self.pitch, self.zoom, self.pan = yaw, pitch, 1.0, [0.0, 0.0]
        self.redraw()

    def _start(self, e, mode):
        self._drag = (mode, e.x, e.y, self.yaw, self.pitch, list(self.pan))

    def _move(self, e):
        if not self._drag:
            return
        mode, x0, y0, yaw, pit, pan = self._drag
        if mode == "rot":
            self.yaw = yaw - (e.x - x0) * 0.4          # 왼쪽으로 끌면 왼쪽으로 돈다
            self.pitch = max(-89.9, min(89.9, pit + (e.y - y0) * 0.4))
        else:
            self.pan = [pan[0] + (e.x - x0), pan[1] + (e.y - y0)]
        if not self._pending:
            self._pending = True
            self.after(30, self._flush)

    def _flush(self):
        self._pending = False
        self.redraw()

    def _wheel(self, d):
        self.zoom *= 1.15 if d > 0 else 1 / 1.15
        self.redraw()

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
            self.pan = [0.0, 0.0]
            self.redraw()
            sx, sy = pts[0]
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            self.zoom = max(self.zoom, 2.5)
            self.redraw()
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
            return ox + xr * sc, oy - (z * cp - yr * sp) * sc, yr * cp + z * sp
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
        if not md or not md.nodes:
            cv.create_text(W / 2, H / 2, fill="#94a3b8", text="층에 연결된 도면이 없습니다 — 층 정보(Story)에서 Tracing Drawing 을 고르세요")
            return
        P, on, ov, k = self._proj_setup()
        xs, ys, cx, cy, cz, span, sc, cyw, syw, cp, sp, ox, oy = k
        pr = [P(*p) for p in md.nodes]
        hl = self.hl.get() and bool(self.hk)
        cur_keys = {(self.cur["story"], m) for m in (self.cur.get("member_ids") or [])} if self.cur else set()
        walls, lines, cols = [], [], []
        for e in md.elems:
            if e["story"] not in on:
                continue
            kk = e["kind"] if e["kind"] in K3 else "beam"
            if not self.show["wall" if kk in ("wall", "masonry") else kk].get():
                continue
            mid = getattr(e.get("member"), "id", None)
            key = (e["story"], mid)
            lvl = self.hk.get(key)
            if key in cur_keys:
                col, w = "#fde047", 4
            elif lvl:
                col, w = LV_COL[lvl] if not ov else LV_COL[lvl], 3
            elif hl:
                col, w = "#334155", 1
            else:
                col, w = (self.st_col.get(e["story"], "#94a3b8") if ov else K3[kk]), (2 if kk == "column" else 1)
            pts = [pr[i] for i in e["nodes"]]
            d = sum(p[2] for p in pts) / len(pts)
            if e["type"] == "WALL":
                walls.append((d, col, w, pts, lvl or key in cur_keys))
            elif kk == "column" and ov:
                cols.append((d, col, w, pts))
            else:
                lines.append((d, col, w, pts))
        for d, col, w, pts, bad in sorted(walls, key=lambda t: -t[0]):
            if ov:
                cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=col, width=max(w, 2))
            else:
                cv.create_polygon(*[c for p in pts for c in p[:2]], fill=col if bad else "#64748b",
                                  stipple="gray50" if bad else "gray25", outline=col if bad else "#94a3b8")
        for d, col, w, pts in sorted(lines, key=lambda t: -t[0]):
            cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=col, width=w)
        for d, col, w, pts in cols:
            x, y = pts[0][0], pts[0][1]
            r = 3 + w
            cv.create_rectangle(x - r, y - r, x + r, y + r, outline=col, width=2)
        # 오류 위치 표시
        if self.issues and self.hl.get():
            for r in self.issues:
                if r["story"] not in on:
                    continue
                big = r is self.cur
                rr = 12 if big else 6
                c = "#fde047" if big else LV_COL.get(r["level"], "#f87171")
                for k, (sx, sy) in enumerate(self._issue_pts(r)):
                    cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, outline=c, width=3 if big else 2)
                    if big and k == 0:
                        cv.create_text(sx + rr + 4, sy, text=r["msg"][:60], fill="#fde047", anchor="w",
                                       font=(TH.FAM, 9, "bold"))
        # 층 레벨 표시
        if not ov:
            for name, lv in md.levels:
                if name not in on:
                    continue
                x, y, z = min(xs) - cx - span * 0.04, min(ys) - cy, lv - cz
                xr, yr = x * cyw - y * syw, x * syw + y * cyw
                sx, sy_ = ox + xr * sc, oy - (z * cp - yr * sp) * sc
                cv.create_text(sx, sy_, text=f"{name}  {lv:+.2f}", fill=self.st_col.get(name, "#fbbf24"), anchor="e",
                               font=(TH.FAM, 9, "bold"))
        else:
            cv.create_text(12, 12, anchor="nw", fill="#e2e8f0", font=(TH.FAM, 10, "bold"),
                           text="겹쳐 보기: " + "  ".join(n for n in self.st_on if n in on))
        self.info.config(text=f"절점 {len(md.nodes):,} · 요소 {len(md.elems):,} · 단면 {len(md.secs)} · 두께 {len(md.thks)}"
                              "   (왼쪽 끌기 = 돌리기, 오른쪽 끌기 = 옮기기, 휠 = 확대)")
