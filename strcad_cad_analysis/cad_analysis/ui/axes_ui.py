"""축 편집 — 읽은 축(res.axes)의 이름 바꾸기 · 삭제 · 옮기기 · 간격 고치기 · 추가, 축 간격 표시.

축 = {"name", "p1", "p2", "ang", "grp"} (axes.read_axes). 간격은 서로 나란한 축(각도 차 2° 이내)끼리만 잼.
"""
from __future__ import annotations

import copy
import math
import re
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from cad_analysis import theme as TH


def _dir(a):
    (x1, y1), (x2, y2) = a["p1"], a["p2"]
    L = math.hypot(x2 - x1, y2 - y1) or 1.0
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    if ux < -1e-9 or (abs(ux) < 1e-9 and uy < 0):          # 방향을 한쪽으로 (같은 방향끼리 묶이게)
        ux, uy = -ux, -uy
    return ux, uy


def _nat(name):
    """축 이름 정렬 키: 'X10' > 'X9', 'B' > 'A'"""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", str(name or ""))]


def groups(axes):
    """나란한 축 묶음 → [(각도, ux, uy, [(offset, axis), …] 오프셋 순)]"""
    out = []
    for a in axes:
        ux, uy = _dir(a)
        ang = math.degrees(math.atan2(uy, ux)) % 180
        g = next((g for g in out if min(abs(g[0] - ang), 180 - abs(g[0] - ang)) < 2.0), None)
        if g is None:
            g = [ang, ux, uy, []]
            out.append(g)
        nx, ny = -g[2], g[1]
        off = a["p1"][0] * nx + a["p1"][1] * ny
        g[3].append((off, a))
    for g in out:
        g[3].sort(key=lambda t: t[0])
        ks = [_nat(t[1].get("name")) for t in g[3]]
        if sum(x > y for x, y in zip(ks, ks[1:])) > sum(x < y for x, y in zip(ks, ks[1:])):
            g[3].reverse()                                  # 이름 순서(A→M, 1→28)대로 보이게 (이웃끼리 다수결)
    out.sort(key=lambda g: g[0])
    return out


def spacing_marks(axes):
    """간격 표시용 [(a, b, 거리)] — 나란한 이웃 축끼리"""
    marks = []
    for _ang, _ux, _uy, lst in groups(axes):
        for (o1, a), (o2, b) in zip(lst, lst[1:]):
            marks.append((a, b, abs(o2 - o1)))
    return marks


def draw_spacing(app, axes, r=11):
    """캔버스: 나란한 축 묶음마다 간격(mm) 치수 한 줄 — 축들이 시작하는 곳(가장 바깥) 바로 바깥에, 축과 직각으로
    (축마다 시작점이 달라도 치수선은 한 줄로 곧게 — 축끼리 비스듬히 잇지 않음)"""
    cv = app.cv
    offw = r * 3.3 / max(app.s, 1e-9)
    for _ang, ux, uy, lst in groups(axes):
        if len(lst) < 2:
            continue
        nx, ny = -uy, ux
        t0 = min(min(a["p1"][0] * ux + a["p1"][1] * uy, a["p2"][0] * ux + a["p2"][1] * uy) for _o, a in lst)
        ts = t0 - offw                                       # 치수선 자리 (축 방향 위치)
        pts = []
        for o, a in lst:
            off = a["p1"][0] * nx + a["p1"][1] * ny
            pts.append((app.w2s(nx * off + ux * ts, ny * off + uy * ts), abs(o)))
        for (pa, oa), (pb, ob), (o1, _a), (o2, _b) in zip(pts, pts[1:], lst, lst[1:]):
            d = abs(o2 - o1)
            if d < 1 or math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 34:
                continue
            (x1, y1), (x2, y2) = pa, pb
            cv.create_line(x1, y1, x2, y2, fill="#be123c", width=1, arrow="both", arrowshape=(5, 6, 2))
            ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
            if ang > 90 or ang < -90:
                ang += 180
            cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=f"{d:,.0f}", fill="#be123c", angle=ang,
                           font=(TH.FAM, 8), anchor="s")


class AxesEditor(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.res = app.res
        self.orig = copy.deepcopy(self.res.axes or [])
        self.title("축 편집")
        try:                                                # 프로그램 창 오른쪽 위에 (도면을 가리지 않게)
            rx, ry, rw = app.root.winfo_rootx(), app.root.winfo_rooty(), app.root.winfo_width()
            self.geometry(f"520x620+{max(0, rx + rw - 540)}+{ry + 120}")
        except Exception:       # noqa: BLE001
            self.geometry("520x620")
        self.transient(app.root)
        f = ttk.Frame(self, padding=8)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="축을 고르면 도면에 빨갛게 표시됩니다 · 이름을 더블클릭하면 이름 바꾸기 · 간격 = 다음 축까지(mm)",
                  foreground=TH.MUTED, wraplength=490).pack(anchor="w", pady=(0, 6))
        self.tv = ttk.Treeview(f, columns=("ang", "gap"), show="tree headings", selectmode="browse", height=14)
        self.tv.heading("#0", text="축")
        self.tv.heading("ang", text="방향")
        self.tv.heading("gap", text="간격 (mm)")
        self.tv.column("#0", width=170)
        self.tv.column("ang", width=90, anchor="center")
        self.tv.column("gap", width=120, anchor="e")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._hl())
        self.tv.bind("<Double-1>", lambda e: self.rename())
        self.tv.bind("<Delete>", lambda e: self.delete())
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        for t, c in (("✎ 이름", self.rename), ("🗑 삭제", self.delete), ("↔ 옮기기", self.move),
                     ("⇔ 간격 고치기", self.set_gap), ("＋ 축 추가", self.add)):
            ttk.Button(b, text=t, command=c).pack(side="left", padx=2)
        b2 = ttk.Frame(f)
        b2.pack(fill="x", pady=(6, 0))
        ttk.Button(b2, text="처음대로", command=self.reset).pack(side="left")
        if hasattr(self.app, "bd_axes_import"):
            ttk.Button(b2, text="⧉ 다른 층 축 가져오기", command=self.app.bd_axes_import).pack(side="left", padx=6)
        ttk.Button(b2, text="닫기", command=self.close).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.map = {}
        self.fill()

    # ---- 목록
    def fill(self, keep=None):
        self.tv.delete(*self.tv.get_children())
        self.map = {}
        axes = self.res.axes or []
        for gi, (ang, _ux, _uy, lst) in enumerate(groups(axes)):
            pid = self.tv.insert("", "end", text=f"방향 {ang:.0f}°  ({len(lst)}개)", values=("", ""), open=True)
            for i, (off, a) in enumerate(lst):
                gap = f"{abs(lst[i + 1][0] - off):,.0f}" if i + 1 < len(lst) else ""
                iid = self.tv.insert(pid, "end", text=a.get("name") or "?", values=(f"{ang:.0f}°", gap))
                self.map[iid] = a
                if keep is a:
                    self.tv.selection_set(iid)
                    self.tv.see(iid)
        if not axes:
            self.tv.insert("", "end", text="축이 없습니다 — 리본 '축 읽기'", values=("", ""))

    def cur(self):
        s = self.tv.selection()
        return self.map.get(s[0]) if s else None

    def _hl(self):
        a = self.cur()
        self.app._hl_axis = a
        self.app.redraw()

    def changed(self, keep=None):
        self.app._set_dirty(True)
        try:
            self.app._works_fill()
        except Exception:       # noqa: BLE001
            pass
        self.fill(keep)
        self.app._hl_axis = keep
        self.app.redraw()

    def _need(self):
        a = self.cur()
        if a is None:
            messagebox.showinfo("축 편집", "목록에서 축을 고르세요.", parent=self)
        return a

    def _normal(self, a):
        ux, uy = _dir(a)
        return -uy, ux

    # ---- 고치기
    def rename(self):
        a = self._need()
        if a is None:
            return
        v = simpledialog.askstring("축 이름", "새 이름 (예: X3, Y2, A)", initialvalue=a.get("name", ""), parent=self)
        if v is None or not v.strip():
            return
        a["name"] = v.strip()
        self.changed(a)

    def delete(self):
        a = self._need()
        if a is None:
            return
        self.res.axes = [x for x in self.res.axes if x is not a]
        self.changed(None)

    def _shift(self, a, d):
        nx, ny = self._normal(a)
        a["p1"] = (round(a["p1"][0] + nx * d, 1), round(a["p1"][1] + ny * d, 1))
        a["p2"] = (round(a["p2"][0] + nx * d, 1), round(a["p2"][1] + ny * d, 1))

    def move(self):
        a = self._need()
        if a is None:
            return
        d = simpledialog.askfloat("축 옮기기", f"'{a.get('name')}' 축을 옮길 거리 (mm, 반대쪽은 -)", parent=self)
        if not d:
            return
        self._shift(a, d)
        self.changed(a)

    def set_gap(self):
        a = self._need()
        if a is None:
            return
        for _ang, _ux, _uy, lst in groups(self.res.axes):
            idx = next((i for i, (_o, x) in enumerate(lst) if x is a), None)
            if idx is None:
                continue
            if idx + 1 >= len(lst):
                messagebox.showinfo("간격 고치기", "마지막 축입니다 — 앞 축을 골라 간격을 고치세요.", parent=self)
                return
            now = lst[idx + 1][0] - lst[idx][0]               # 부호 = 목록 방향 (이름순으로 뒤집혔을 수 있음)
            v = simpledialog.askfloat("간격 고치기", f"'{a.get('name')}' → '{lst[idx + 1][1].get('name')}' 간격 (mm)\n"
                                      "뒤쪽 축들이 함께 옮겨져 다른 간격은 그대로입니다", initialvalue=round(abs(now)), parent=self)
            if not v or v <= 0:
                return
            d = (v - abs(now)) * (1 if now >= 0 else -1)
            for _o, x in lst[idx + 1:]:
                self._shift(x, d)
            self.changed(a)
            return

    def add(self):
        a = self._need()
        if a is None:
            return
        d = simpledialog.askfloat("축 추가", f"'{a.get('name')}' 축에서 떨어진 거리 (mm, 반대쪽은 -)", parent=self)
        if not d:
            return
        name = simpledialog.askstring("축 추가", "새 축 이름", parent=self)
        if not name:
            return
        n = copy.deepcopy(a)
        n["name"] = name.strip()
        self._shift(n, d)
        self.res.axes.append(n)
        self.changed(n)

    def reset(self):
        self.res.axes = copy.deepcopy(self.orig)
        self.changed(None)

    def close(self):
        self.app._hl_axis = None
        self.app.redraw()
        self.destroy()


# --------------------------------------------------------------------------- 축 읽기 전에 대상 선 고르기
class AxisPicker:
    """축 읽기 — 인식할 선(축 레이어 선)을 먼저 빨갛게 띄우고 클릭·드래그로 넣고/빼고 → [▶ 이 선으로 축 분석]

    · 선 클릭 = 넣기/빼기 · Ctrl+클릭 = 그 레이어 선 통째로 넣기/빼기
    · 드래그 상자: 왼→오 = 상자 안에 다 든 선, 오→왼 = 상자에 걸친 선 (CAD 와 같음) — '넣기/빼기' 모드대로, Shift = 반대
    · 오른쪽(가운데) 버튼 드래그 = 화면 이동, 휠 = 확대 · Esc = 취소
    """
    MAX_POOL = 250000

    def __init__(self, app, dd, roles, on_done, title="축 읽기", min_seg=300.0):
        from cad_analysis.recog.axes import grid_segments
        self.app, self.dd, self.roles, self.on_done = app, dd, roles, on_done
        self.pool, self.layer = [], []
        for name, ld in dd.layers.items():
            for sg in ld.segments:
                if sg.length >= min_seg:
                    self.pool.append(sg)
                    self.layer.append(name)
                    if len(self.pool) >= self.MAX_POOL:
                        break
        base = {id(sg) for sg in grid_segments(dd, roles, min_seg)}
        self.sel = {i for i, sg in enumerate(self.pool) if id(sg) in base}
        self.active = {self.layer[i] for i in self.sel}              # 읽을 레이어 (여기 선만 클릭·드래그로 고름)
        if not self.active:
            self.active = {ly for ly in set(self.layer) if any(k in ly.upper() for k in ("CEN", "GRID", "AXIS", "축"))}
            self.sel = {i for i, ly in enumerate(self.layer) if ly in self.active}
        self.first, self.first_active = set(self.sel), set(self.active)
        self.any_layer = tk.BooleanVar(value=False)
        self.mode = tk.StringVar(value="add")
        self._p = None
        self.undo = []
        old = getattr(app, "_axpick", None)
        if old is not None:
            old.close(redraw=False)
        app._axpick = self
        cv = app.cv
        bar = self.bar = tk.Frame(cv, bg=TH.NOTE_BG, highlightbackground=TH.NOTE_LINE, highlightthickness=2, padx=6, pady=4)
        tk.Label(bar, text=f"# {title} — 축으로 읽을 선 고르기", bg=TH.NOTE_BG, fg=TH.NOTE_INK,
                 font=(TH.FAM, 10, "bold")).grid(row=0, column=0, columnspan=8, sticky="w")
        tk.Radiobutton(bar, text="＋ 넣기", variable=self.mode, value="add", indicatoron=False, width=7,
                       selectcolor="#FDE68A", bg=TH.NOTE_BG).grid(row=1, column=0, padx=2)
        tk.Radiobutton(bar, text="－ 빼기", variable=self.mode, value="del", indicatoron=False, width=7,
                       selectcolor="#FECACA", bg=TH.NOTE_BG).grid(row=1, column=1, padx=2)
        ttk.Button(bar, text="🗂 레이어…", command=self.layer_dialog).grid(row=0, column=6, columnspan=2, sticky="e")
        ttk.Button(bar, text="↶", width=3, command=self.undo_last).grid(row=1, column=2, padx=2)
        ttk.Button(bar, text="처음대로", command=self.reset).grid(row=1, column=3, padx=2)
        ttk.Button(bar, text="모두 빼기", command=self.clear).grid(row=1, column=4, padx=2)
        ttk.Button(bar, text="▶ 이 선으로 축 분석", style="Accent.TButton", command=self.finish).grid(row=1, column=5, padx=(10, 2))
        ttk.Button(bar, text="취소", command=self.close).grid(row=1, column=6, padx=2)
        self.info = tk.Label(bar, text="", bg=TH.NOTE_BG, fg=TH.MUTED, font=(TH.FAM, 9), justify="left")
        self.info.grid(row=2, column=0, columnspan=8, sticky="w")
        bar.place(x=10, y=10)
        self._esc = app.root.bind("<Escape>", lambda e: self.close(), add="+")
        self._upd()
        app.redraw()
        app.log(f"{title}: 축 레이어 선 {len(self.sel)}개를 빨갛게 표시 — 먼저 읽을 레이어를 확인하세요 · 클릭·드래그로 넣고 빼고 [▶ 이 선으로 축 분석]")
        app.root.after(200, self.layer_dialog)                   # 인식할 레이어부터 보여 줌

    # ---- 레이어
    def layer_dialog(self):
        """인식할 레이어 고르기 — 고른 레이어의 선만 축 대상 (다른 레이어는 클릭·드래그해도 안 들어감)"""
        old = getattr(self, "_ldlg", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        stat = {}
        for sg, ly in zip(self.pool, self.layer):
            n, nl, ln = stat.get(ly, (0, 0, 0.0))
            stat[ly] = (n + 1, nl + (sg.length >= 3000), ln + sg.length)
        w = self._ldlg = tk.Toplevel(self.app.root)
        w.title("축 읽기 — 인식할 레이어")
        w.transient(self.app.root)
        f = ttk.Frame(w, padding=10)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="축으로 읽을 레이어만 체크하세요 (체크한 레이어의 선만 빨갛게 · 축 분석 대상)", font=TH.FONT_B).pack(anchor="w")
        ttk.Label(f, text="자동으로 고른 레이어가 체크되어 있습니다. 필요 없는 레이어는 빼고, 축선이 있는 레이어를 넣으세요.",
                  foreground=TH.MUTED).pack(anchor="w", pady=(0, 6))
        q = tk.StringVar()
        ent = ttk.Entry(f, textvariable=q)
        ent.pack(fill="x")
        fr = ttk.Frame(f)
        fr.pack(fill="both", expand=True, pady=4)
        cv = tk.Canvas(fr, height=360, width=460, highlightthickness=0, bg=TH.SURFACE if hasattr(TH, "SURFACE") else "#fff")
        sb = ttk.Scrollbar(fr, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window(0, 0, window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        order = sorted(stat, key=lambda ly: (ly not in self.active, -stat[ly][1], -stat[ly][2]))
        vs = {ly: tk.BooleanVar(value=ly in self.active) for ly in order}

        def fill(*_a):
            for c in inner.winfo_children():
                c.destroy()
            t = q.get().strip().upper()
            for ly in order:
                if t and t not in ly.upper():
                    continue
                n, nl, ln = stat[ly]
                ttk.Checkbutton(inner, variable=vs[ly], text=f"{ly}   — 긴 선(3m↑) {nl} · 전체 {n} · {ln / 1000:,.0f}m").pack(anchor="w")
        q.trace_add("write", fill)
        fill()
        bt = ttk.Frame(f)
        bt.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(bt, text="다른 레이어 선도 클릭·드래그로 넣기", variable=self.any_layer).pack(side="left")

        def ok():
            act = {ly for ly, v in vs.items() if v.get()}
            self._push()
            self.active = act
            self.sel = {i for i, ly in enumerate(self.layer) if ly in act}
            w.destroy()
            self._upd()
            self.app.redraw()
        ttk.Button(bt, text="닫기", command=w.destroy).pack(side="right")
        ttk.Button(bt, text="이 레이어로", style="Accent.TButton", command=ok).pack(side="right", padx=6)
        try:
            w.geometry(f"+{self.app.root.winfo_rootx() + 380}+{self.app.root.winfo_rooty() + 150}")
        except Exception:       # noqa: BLE001
            pass

    def _usable(self, i):
        return self.any_layer.get() or self.layer[i] in self.active

    # ---- 상태
    def _upd(self):
        lays = sorted(self.active | {self.layer[i] for i in self.sel})
        lt = ", ".join(lays[:4]) + (f" 외 {len(lays) - 4}" if len(lays) > 4 else "")
        self.info.config(text=f"대상 선 {len(self.sel)}개" + (f" · 레이어 {lt}" if lays else " — 축선을 클릭하거나 드래그해서 넣으세요")
                         + "\n클릭 = 넣기/빼기 · Ctrl+클릭 = 레이어 통째로 · 드래그 왼→오 = 상자 안, 오→왼 = 걸친 선 · Shift = 반대 · Esc = 취소")

    def _push(self):
        self.undo.append((set(self.sel), set(self.active)))
        del self.undo[:-30]

    def undo_last(self):
        if self.undo:
            self.sel, self.active = self.undo.pop()
            self._upd()
            self.app.redraw()

    def reset(self):
        self._push()
        self.sel, self.active = set(self.first), set(self.first_active)
        self._upd()
        self.app.redraw()

    def clear(self):
        self._push()
        self.sel.clear()
        self._upd()
        self.app.redraw()

    # ---- 그리기
    def draw(self):
        app, cv = self.app, self.app.cv
        x0, y0, x1, y1 = app._view_box()
        n = 0
        for i in self.sel:
            sg = self.pool[i]
            if max(sg.x1, sg.x2) < x0 or min(sg.x1, sg.x2) > x1 or max(sg.y1, sg.y2) < y0 or min(sg.y1, sg.y2) > y1:
                continue
            cv.create_line(*app.w2s(sg.x1, sg.y1), *app.w2s(sg.x2, sg.y2), fill="#EF4444", width=2.4, tags=("axpick",))
            n += 1
            if n > 40000:
                break

    # ---- 마우스
    def _adding(self, e):
        add = self.mode.get() == "add"
        return (not add) if (e.state & 0x1) else add

    def down(self, e):
        self._p = [e.x, e.y, False]

    def move(self, e):
        p = self._p
        if not p:
            return
        if not p[2] and abs(e.x - p[0]) + abs(e.y - p[1]) < 5:
            return
        p[2] = True
        cv = self.app.cv
        cv.delete("axbox")
        cross = e.x < p[0]
        col = "#16A34A" if self._adding(e) else "#DC2626"
        cv.create_rectangle(p[0], p[1], e.x, e.y, outline=col, width=1.5, dash=(5, 3) if cross else (),
                            fill=col, stipple="gray12", tags=("axbox",))

    def up(self, e):
        p, self._p = self._p, None
        if not p:
            return
        app = self.app
        app.cv.delete("axbox")
        add = self._adding(e)
        if not p[2]:                                  # 클릭 = 가까운 선 하나 (Ctrl = 그 레이어 통째로)
            x, y = app.s2w(e.x, e.y)
            tol = 7.0 / max(app.s, 1e-9)
            best, bd, bsel, bds = None, tol, None, tol      # 빨간 선(넣은 선) 위를 누르면 빼기가 먼저
            ctrl = bool(e.state & 0x4)
            for i, sg in enumerate(self.pool):
                if min(sg.x1, sg.x2) - tol > x or max(sg.x1, sg.x2) + tol < x or min(sg.y1, sg.y2) - tol > y or max(sg.y1, sg.y2) + tol < y:
                    continue
                if not ctrl and i not in self.sel and not self._usable(i):
                    continue                                  # 고른 레이어가 아닌 선은 안 들어감 (Ctrl+클릭 = 그 레이어 넣기)
                d = _pt_seg(x, y, sg.x1, sg.y1, sg.x2, sg.y2)
                if d < bd:
                    best, bd = i, d
                if i in self.sel and d < bds:
                    bsel, bds = i, d
            if bsel is not None:
                best = bsel
            if best is None:
                return
            self._push()
            idx = {i for i, ly in enumerate(self.layer) if ly == self.layer[best]} if ctrl else {best}
            on = best not in self.sel                         # 한 번 누르면 넣기, 또 누르면 빼기
            if on:
                self.sel |= idx
                if ctrl:
                    self.active.add(self.layer[best])
            else:
                self.sel -= idx
                if ctrl:
                    self.active.discard(self.layer[best])
            app.status.config(text=f"{'넣음' if on else '뺌'}: {len(idx)}개 ({self.layer[best]})")
        else:
            ax, ay = app.s2w(p[0], p[1])
            bx, by = app.s2w(e.x, e.y)
            X0, X1, Y0, Y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            cross = e.x < p[0]
            hit = set()
            for i, sg in enumerate(self.pool):
                if max(sg.x1, sg.x2) < X0 or min(sg.x1, sg.x2) > X1 or max(sg.y1, sg.y2) < Y0 or min(sg.y1, sg.y2) > Y1:
                    continue
                if add and not self._usable(i):
                    continue
                inside = X0 <= sg.x1 <= X1 and X0 <= sg.x2 <= X1 and Y0 <= sg.y1 <= Y1 and Y0 <= sg.y2 <= Y1
                if inside or (cross and _seg_box(sg, X0, Y0, X1, Y1)):
                    hit.add(i)
            ch = (hit - self.sel) if add else (hit & self.sel)
            if not ch:
                app.status.config(text="바뀐 선 없음" + (" — 빼기 모드입니다" if not add else ""))
                return
            self._push()
            if add:
                self.sel |= ch
            else:
                self.sel -= ch
            app.status.config(text=f"{'넣음' if add else '뺌'}: 선 {len(ch)}개")
        self._upd()
        app.redraw()

    # ---- 끝
    def finish(self):
        if not self.sel:
            messagebox.showinfo("축 읽기", "축으로 읽을 선을 하나 이상 넣으세요.", parent=self.app.root)
            return
        segs = [self.pool[i] for i in sorted(self.sel)]
        cb = self.on_done
        self.close(redraw=False)
        cb(segs)

    def close(self, redraw=True):
        app = self.app
        if getattr(app, "_axpick", None) is self:
            app._axpick = None
        try:
            app.root.unbind("<Escape>", self._esc)
        except Exception:       # noqa: BLE001
            pass
        dlg = getattr(self, "_ldlg", None)
        if dlg is not None and dlg.winfo_exists():      # 열어 둔 레이어 창도 같이 닫음
            dlg.destroy()
        try:
            self.bar.destroy()
        except Exception:       # noqa: BLE001
            pass
        if redraw:
            app.cv.delete("axpick")
            app.redraw()


def _pt_seg(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def _seg_box(sg, X0, Y0, X1, Y1):
    """선분이 상자에 걸치는지 (Liang–Barsky)"""
    x1, y1, dx, dy = sg.x1, sg.y1, sg.x2 - sg.x1, sg.y2 - sg.y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - X0), (dx, X1 - x1), (-dy, y1 - Y0), (dy, Y1 - y1)):
        if p == 0:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return False
    return True


# --------------------------------------------------------------------------- 다른 층으로 축 복사
def copy_offset(axes, marks, src_region=None, dst_region=None):
    """인식된 층의 축 → 다른 층 도면 좌표로 옮길 거리 (dx, dy, 방법)
    ① 다른 층 도면의 축 이름 글자(버블) 위치와 같은 이름 축을 맞춤 (방향별 중앙값) ② 안 되면 도면 영역 왼쪽아래끼리"""
    import statistics as stt
    by = {}
    for a in axes or []:
        ang = math.radians(float(a.get("ang") or 0.0))
        nx, ny = -math.sin(ang), math.cos(ang)
        off = nx * a["p1"][0] + ny * a["p1"][1]
        by.setdefault(str(a.get("name") or "").upper(), []).append((nx, ny, off, a.get("grp", "A")))
    cand = {"A": [], "B": []}
    nvec = {}
    for m in marks or []:
        for nx, ny, off, g in by.get(str(m[0]).upper(), []):
            cand[g].append(nx * m[1] + ny * m[2] - off)
            nvec[g] = (nx, ny)
    def inl(v, c):                                   # 중앙값 근처(±600mm)에 모인 비율 — 엉뚱한 같은 글자(방 번호 등) 걸러내기
        return sum(1 for x in v if abs(x - c) <= 600) / max(1, len(v))
    if cand["A"] and cand["B"] and len(cand["A"]) + len(cand["B"]) >= 3:
        ca, cb = stt.median(cand["A"]), stt.median(cand["B"])
        (a1, b1), (a2, b2) = nvec["A"], nvec["B"]
        det = a1 * b2 - a2 * b1
        if abs(det) > 0.2 and inl(cand["A"], ca) >= 0.5 and inl(cand["B"], cb) >= 0.5:
            dx, dy = (ca * b2 - cb * b1) / det, (a1 * cb - a2 * ca) / det
            ok = True
            if dst_region:                               # 옮긴 축이 그 층 도면 안에 들어오는지
                x0, y0, x1, y1 = dst_region
                mx, my = (x1 - x0) * 0.1, (y1 - y0) * 0.1
                mids = [((a["p1"][0] + a["p2"][0]) / 2 + dx, (a["p1"][1] + a["p2"][1]) / 2 + dy) for a in axes]
                ok = sum(1 for x, y in mids if x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my) >= 0.8 * len(mids)
            if ok:
                return dx, dy, "축 이름 글자 맞춤"
    if src_region and dst_region:
        return dst_region[0] - src_region[0], dst_region[1] - src_region[1], "도면 영역 기준"
    return 0.0, 0.0, "좌표 그대로"


def moved_axes(axes, dx, dy):
    out = copy.deepcopy(axes)
    for a in out:
        a["p1"] = (round(a["p1"][0] + dx, 1), round(a["p1"][1] + dy, 1))
        a["p2"] = (round(a["p2"][0] + dx, 1), round(a["p2"][1] + dy, 1))
    return out


# --------------------------------------------------------------------------- 축 가져오기 (다른 층 축 → 지금 도면, 기준점)
def intersect(a, b):
    """두 축(무한 직선)의 교점 — 나란하면 None"""
    (x1, y1), (x2, y2) = a["p1"], a["p2"]
    (x3, y3), (x4, y4) = b["p1"], b["p2"]
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-9 * max(1.0, math.hypot(x2 - x1, y2 - y1) * math.hypot(x4 - x3, y4 - y3)):
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return x1 + t * (x2 - x1), y1 + t * (y2 - y1)


def transform_axes(axes, S1, T1, S2=None, T2=None):
    """기준점 S1→T1 (이동), S2→T2 가 있으면 회전까지 (도면이 틀어졌을 때). → (축, 회전각°)"""
    th = 0.0
    if S2 is not None and T2 is not None and math.dist(S1, S2) > 1 and math.dist(T1, T2) > 1:
        th = math.atan2(T2[1] - T1[1], T2[0] - T1[0]) - math.atan2(S2[1] - S1[1], S2[0] - S1[0])
    c, s = math.cos(th), math.sin(th)

    def f(p):
        x, y = p[0] - S1[0], p[1] - S1[1]
        return (round(T1[0] + c * x - s * y, 1), round(T1[1] + s * x + c * y, 1))
    out = copy.deepcopy(axes)
    for a in out:
        a["p1"], a["p2"] = f(a["p1"]), f(a["p2"])
        a["ang"] = round((float(a.get("ang") or 0.0) + math.degrees(th)) % 180, 3)
    return out, math.degrees(th)


def refine_with_marks(axes, marks, tol=1500.0):
    """찍은 기준점 오차를 축 이름 글자(버블)로 다듬기 — 가까운(±tol) 같은 이름 글자만. → (dx, dy) 또는 None"""
    import statistics as stt
    res = {}
    for a in axes:
        ux, uy = _dir(a)
        nx, ny = -uy, ux
        off = nx * a["p1"][0] + ny * a["p1"][1]
        key = round(math.degrees(math.atan2(uy, ux)) % 180)
        for m in marks or []:
            if str(m[0]).upper() != str(a.get("name") or "").upper():
                continue
            r = nx * m[1] + ny * m[2] - off
            if abs(r) <= tol:
                res.setdefault(key, [[], (nx, ny)])[0].append(r)
    gs = sorted(res.values(), key=lambda g: -len(g[0]))
    if len(gs) < 2 or len(gs[0][0]) < 2 or len(gs[1][0]) < 2:
        return None
    (r1, (a1, b1)), (r2, (a2, b2)) = (stt.median(gs[0][0]), gs[0][1]), (stt.median(gs[1][0]), gs[1][1])
    det = a1 * b2 - a2 * b1
    if abs(det) < 0.2:
        return None
    return (r1 * b2 - r2 * b1) / det, (a1 * r2 - a2 * r1) / det


class RefPicker:
    """도면에서 기준점 찍기 (AxisPicker 와 같은 연결: app._axpick) — labels 개수만큼 클릭, 두 번째부터는 [이 점까지만]"""

    def __init__(self, app, labels, on_done, title="축 가져오기 — 기준점"):
        self.app, self.labels, self.on_done, self.pts = app, labels, on_done, []
        old = getattr(app, "_axpick", None)
        if old is not None:
            old.close(redraw=False)
        app._axpick = self
        bar = self.bar = tk.Frame(app.cv, bg="#EFF6FF", highlightbackground="#2563EB", highlightthickness=2, padx=8, pady=5)
        tk.Label(bar, text=title, bg="#EFF6FF", fg="#1E3A8A", font=(TH.FAM, 10, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        self.info = tk.Label(bar, text="", bg="#EFF6FF", fg="#1E293B", font=(TH.FAM, 10), justify="left")
        self.info.grid(row=1, column=0, sticky="w")
        self.b_one = ttk.Button(bar, text="이 점까지만 (이동만)", command=self.finish)
        self.b_one.grid(row=1, column=1, padx=6)
        ttk.Button(bar, text="취소", command=self.close).grid(row=1, column=2)
        bar.place(x=10, y=10)
        self._esc = app.root.bind("<Escape>", lambda e: self.close(), add="+")
        self._p = None
        self._upd()
        app.redraw()

    def _upd(self):
        k = len(self.pts)
        self.info.config(text=f"기준점 {k + 1}/{len(self.labels)}: 이 도면에서 [{self.labels[k]}] 교차점을 클릭하세요"
                         "\n(확대해서 정확히 · 오른쪽 드래그 = 이동 · 휠 = 확대 · 찍은 뒤 버블 글자로 조금 다듬음)")
        self.b_one.state(["!disabled"] if k >= 1 else ["disabled"])

    def down(self, e):
        self._p = (e.x, e.y)

    def move(self, e):
        pass

    def up(self, e):
        p, self._p = self._p, None
        if not p or abs(e.x - p[0]) + abs(e.y - p[1]) > 6:
            return
        self.pts.append(self.app.s2w(e.x, e.y))
        if len(self.pts) >= len(self.labels):
            self.finish()
            return
        self._upd()
        self.app.redraw()

    def draw(self):
        cv = self.app.cv
        for i, (x, y) in enumerate(self.pts):
            sx, sy = self.app.w2s(x, y)
            cv.create_line(sx - 14, sy, sx + 14, sy, fill="#2563EB", width=2)
            cv.create_line(sx, sy - 14, sx, sy + 14, fill="#2563EB", width=2)
            cv.create_text(sx + 8, sy - 8, anchor="sw", text=f"{i + 1} {self.labels[i]}", fill="#1D4ED8", font=(TH.FAM, 10, "bold"))

    def finish(self):
        pts, cb = list(self.pts), self.on_done
        self.close(redraw=False)
        if pts:
            cb(pts)
        else:
            self.app.redraw()

    def close(self, redraw=True):
        app = self.app
        if getattr(app, "_axpick", None) is self:
            app._axpick = None
        try:
            app.root.unbind("<Escape>", self._esc)
        except Exception:       # noqa: BLE001
            pass
        try:
            self.bar.destroy()
        except Exception:       # noqa: BLE001
            pass
        if redraw:
            app.redraw()
