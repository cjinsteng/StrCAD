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
