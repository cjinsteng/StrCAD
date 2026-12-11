"""축 편집 — 읽은 축(res.axes)의 이름 바꾸기 · 삭제 · 옮기기 · 간격 고치기 · 추가, 축 간격 표시.

축 = {"name", "p1", "p2", "ang", "grp"} (axes.read_axes). 간격은 서로 나란한 축(각도 차 2° 이내)끼리만 잼.
"""
from __future__ import annotations

import copy
import math
import re
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import theme as TH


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
    """캔버스: 이웃 축 버블 사이에 간격(mm) — 축 시작쪽(p1) 버블 바깥에"""
    cv = app.cv
    for a, b, d in spacing_marks(axes):
        if d < 1:
            continue
        pa, pb = app.w2s(*a["p1"]), app.w2s(*b["p1"])
        qa, qb = app.w2s(*a["p2"]), app.w2s(*b["p2"])
        if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 34:
            continue
        for (s1, e1), (s2, e2) in (((pa, qa), (pb, qb)),):
            ux, uy = s1[0] - e1[0], s1[1] - e1[1]
            L = math.hypot(ux, uy) or 1
            ux, uy = ux / L, uy / L
            k = r * 3.3                                    # 버블 바깥으로
            x1, y1 = s1[0] + ux * k, s1[1] + uy * k
            x2, y2 = s2[0] + ux * k, s2[1] + uy * k
            cv.create_line(x1, y1, x2, y2, fill="#be123c", width=1, arrow="both", arrowshape=(5, 6, 2))
            ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
            if ang > 90 or ang < -90:
                ang += 180
            cv.create_text((x1 + x2) / 2 - uy * 0, (y1 + y2) / 2, text=f"{d:,.0f}", fill="#be123c", angle=ang,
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
        from .axes import grid_segments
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
        self.first = set(self.sel)
        self.mode = tk.StringVar(value="add")
        self._p = None
        self.undo = []
        old = getattr(app, "_axpick", None)
        if old is not None:
            old.close(redraw=False)
        app._axpick = self
        cv = app.cv
        bar = self.bar = tk.Frame(cv, bg="#FFF7ED", highlightbackground="#F59E0B", highlightthickness=2, padx=6, pady=4)
        tk.Label(bar, text=f"# {title} — 축으로 읽을 선 고르기", bg="#FFF7ED", fg="#9A3412",
                 font=(TH.FAM, 10, "bold")).grid(row=0, column=0, columnspan=8, sticky="w")
        tk.Radiobutton(bar, text="＋ 넣기", variable=self.mode, value="add", indicatoron=False, width=7,
                       selectcolor="#FDE68A", bg="#FFF7ED").grid(row=1, column=0, padx=2)
        tk.Radiobutton(bar, text="－ 빼기", variable=self.mode, value="del", indicatoron=False, width=7,
                       selectcolor="#FECACA", bg="#FFF7ED").grid(row=1, column=1, padx=2)
        ttk.Button(bar, text="↶", width=3, command=self.undo_last).grid(row=1, column=2, padx=2)
        ttk.Button(bar, text="처음대로", command=self.reset).grid(row=1, column=3, padx=2)
        ttk.Button(bar, text="모두 빼기", command=self.clear).grid(row=1, column=4, padx=2)
        ttk.Button(bar, text="▶ 이 선으로 축 분석", style="Accent.TButton", command=self.finish).grid(row=1, column=5, padx=(10, 2))
        ttk.Button(bar, text="취소", command=self.close).grid(row=1, column=6, padx=2)
        self.info = tk.Label(bar, text="", bg="#FFF7ED", fg="#57534E", font=(TH.FAM, 9), justify="left")
        self.info.grid(row=2, column=0, columnspan=8, sticky="w")
        bar.place(x=10, y=10)
        self._esc = app.root.bind("<Escape>", lambda e: self.close(), add="+")
        self._upd()
        app.redraw()
        app.log(f"{title}: 축 레이어 선 {len(self.sel)}개를 빨갛게 표시 — 클릭·드래그로 넣고 빼고 [▶ 이 선으로 축 분석]")

    # ---- 상태
    def _upd(self):
        lays = sorted({self.layer[i] for i in self.sel})
        lt = ", ".join(lays[:4]) + (f" 외 {len(lays) - 4}" if len(lays) > 4 else "")
        self.info.config(text=f"대상 선 {len(self.sel)}개" + (f" · 레이어 {lt}" if lays else " — 축선을 클릭하거나 드래그해서 넣으세요")
                         + "\n클릭 = 넣기/빼기 · Ctrl+클릭 = 레이어 통째로 · 드래그 왼→오 = 상자 안, 오→왼 = 걸친 선 · Shift = 반대 · Esc = 취소")

    def _push(self):
        self.undo.append(set(self.sel))
        del self.undo[:-30]

    def undo_last(self):
        if self.undo:
            self.sel = self.undo.pop()
            self._upd()
            self.app.redraw()

    def reset(self):
        self._push()
        self.sel = set(self.first)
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
            for i, sg in enumerate(self.pool):
                if min(sg.x1, sg.x2) - tol > x or max(sg.x1, sg.x2) + tol < x or min(sg.y1, sg.y2) - tol > y or max(sg.y1, sg.y2) + tol < y:
                    continue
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
            idx = {i for i, ly in enumerate(self.layer) if ly == self.layer[best]} if e.state & 0x4 else {best}
            on = best not in self.sel                         # 한 번 누르면 넣기, 또 누르면 빼기
            if on:
                self.sel |= idx
            else:
                self.sel -= idx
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
