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

    def __init__(self, master, app, rows, stories, rerun):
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
        ttk.Button(top, text="🧊 3D 모델", command=app.view_3d).pack(side="left")
        ttk.Label(top, text="더블클릭 = 그 층 도면을 열고 부재 선택 (고친 뒤 Ctrl+S → 다시 검토)",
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
        self._map = {}
        info = ttk.Label(self, foreground=TH.MUTED, padding=(8, 0, 8, 6), justify="left", wraplength=1040,
                         text="  ".join(f"[{s['name']}] {s.get('shift_note', '')}" for s in stories if s.get("res") is not None))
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

    def _rerun(self):
        self.destroy()
        self.rerun()


# ============================================================================
class View3D(tk.Toplevel):
    """3D 모델 (돌리기 = 왼쪽 끌기, 옮기기 = 오른쪽/가운데 끌기, 확대 = 휠)"""

    def __init__(self, master, app, md, stories, rebuild, export, opts):
        super().__init__(master)
        self.app, self.md, self.stories = app, md, stories
        self.rebuild, self.export = rebuild, export
        self.title("3D 모델 — 층 높이로 쌓기")
        self.transient(master)
        self.geometry("1180x760")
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
        for t, yaw, pit in (("등각", -40, 30), ("평면", 0, 89.9), ("정면 X", 0, 0), ("측면 Y", -90, 0)):
            ttk.Button(vb, text=t, command=lambda y=yaw, p=pit: self.set_view(y, p)).pack(side="left", padx=2)
        self.show = {k: tk.BooleanVar(value=True) for k in ("column", "girder", "beam", "wall")}
        for k, t in (("column", "기둥"), ("girder", "거더"), ("beam", "보"), ("wall", "벽")):
            ttk.Checkbutton(vb, text=t, variable=self.show[k], command=self.redraw).pack(side="left", padx=4)
        self.info = ttk.Label(vb, foreground=TH.MUTED)
        self.info.pack(side="right")
        self.cv = tk.Canvas(self, bg="#0f172a", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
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
            self.yaw = yaw + (e.x - x0) * 0.4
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

    def redraw(self):
        cv = self.cv
        cv.delete("all")
        md = self.md
        W, H = max(cv.winfo_width(), 100), max(cv.winfo_height(), 100)
        if not md or not md.nodes:
            cv.create_text(W / 2, H / 2, fill="#94a3b8", text="층에 연결된 도면이 없습니다 — 층 정보(Story)에서 Tracing Drawing 을 고르세요")
            return
        xs = [p[0] for p in md.nodes]
        ys = [p[1] for p in md.nodes]
        zs = [p[2] for p in md.nodes]
        cx, cy, cz = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2
        span = max(max(xs) - min(xs), max(ys) - min(ys), (max(zs) - min(zs)) * 2, 1.0)
        sc = 0.85 * min(W, H) / span * self.zoom
        ya, pa = math.radians(self.yaw), math.radians(self.pitch)
        cyw, syw, cp, sp = math.cos(ya), math.sin(ya), math.cos(pa), math.sin(pa)
        ox, oy = W / 2 + self.pan[0], H / 2 + self.pan[1]
        pr = []
        for x, y, z in md.nodes:
            x, y, z = x - cx, y - cy, z - cz
            xr = x * cyw - y * syw
            yr = x * syw + y * cyw
            # pitch: 위에서 내려다보는 각도
            sy_ = -(z * cp - yr * sp)
            depth = yr * cp + z * sp
            pr.append((ox + xr * sc, oy + sy_ * sc, depth))
        walls, lines = [], []
        for e in md.elems:
            k = e["kind"] if e["kind"] in K3 else "beam"
            if not self.show.get("wall" if k in ("wall", "masonry") else k, tk.BooleanVar(value=True)).get():
                continue
            pts = [pr[i] for i in e["nodes"]]
            d = sum(p[2] for p in pts) / len(pts)
            (walls if e["type"] == "WALL" else lines).append((d, k, pts))
        for d, k, pts in sorted(walls, key=lambda t: -t[0]):
            cv.create_polygon(*[c for p in pts for c in p[:2]], fill="#64748b", stipple="gray25", outline="#94a3b8")
        for d, k, pts in sorted(lines, key=lambda t: -t[0]):
            cv.create_line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], fill=K3[k], width=2 if k == "column" else 1)
        # 층 레벨 표시
        for name, lv in md.levels:
            x, y, z = min(xs) - cx - span * 0.04, min(ys) - cy, lv - cz
            xr, yr = x * cyw - y * syw, x * syw + y * cyw
            sx, sy_ = ox + xr * sc, oy - (z * cp - yr * sp) * sc
            cv.create_text(sx, sy_, text=f"{name}  {lv:+.2f}", fill="#fbbf24", anchor="e", font=(TH.FAM, 9, "bold"))
        self.info.config(text=f"절점 {len(md.nodes):,} · 요소 {len(md.elems):,} · 단면 {len(md.secs)} · 두께 {len(md.thks)}"
                              "   (왼쪽 끌기 = 돌리기, 오른쪽 끌기 = 옮기기, 휠 = 확대)")
