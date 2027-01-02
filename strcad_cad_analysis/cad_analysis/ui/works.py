"""Works 목록 (MIDAS Gen 'Tree Menu' 처럼) — 오른쪽 하나 또는 양쪽(왼쪽+오른쪽), CadAnalysisApp Mixin

  Works
    절점 Nodes / 부재 Elements(종류 › 이름·크기 › 부재) / 슬래브 / 축 Grids
  단면 Section (종류·이름·크기 묶음)

· 줄 선택(Ctrl/Shift 로 여러 줄) = 도면에서 그 부재들 선택, 더블클릭 = 선택 + 그쪽으로 화면 이동, Esc = 해제
· 줄을 끌어 도면에 놓기 = 선택한 부재를 그 종류/단면으로 바꿈
· 오른쪽 클릭 = Property(부재 정보) · 도면에 표시 · 종류 바꾸기 · 삭제
단계 인식(①②) 중에는 단계 부재를, 결과 화면에서는 결과 부재를 보여 줌.
"""
from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import ttk

from cad_analysis import theme as TH
from cad_analysis.common.model import KIND_KO, VERT_KINDS, HORZ_KINDS
from cad_analysis.ui.source_ui import bind_list_drag, dims_of, ST_COL, GRAY

FAM = TH.FAM
KINDS = ("column", "girder", "beam", "wall", "masonry")
OTHER_COL = "#475569"


class WorksMixin:
    def _works_init(self):
        self.trees = []
        self._wmap = {}
        self._wsync = False
        self._wfilter = {}
        self.list_dock = tk.StringVar(value=self.cfg.get("list_dock", "right"))

    # ---------------------------------------------------------------- build
    def _build_works(self, parent, title="Works"):
        lf = ttk.LabelFrame(parent, text=title, padding=(8, 4, 8, 8), style="Panel.TLabelframe")
        lf.pack(fill="both", expand=True, padx=2, pady=2)
        fv = tk.StringVar()
        top = tk.Frame(lf, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE, highlightcolor=TH.ACCENT)
        top.pack(fill="x", pady=(0, 8))
        sim = TH.image("icons/search_16.png")
        tk.Label(top, image=sim, text="" if sim else "🔍", bg=TH.PANEL).pack(side="left", padx=(8, 2))
        ent = tk.Entry(top, textvariable=fv, relief="flat", bg=TH.PANEL, fg=TH.INK, font=TH.FONT, highlightthickness=0)
        ent.pack(side="left", fill="x", expand=True, padx=2, ipady=5)
        tv = ttk.Treeview(lf, columns=("info", "n"), show="tree headings", selectmode="extended")
        for c, t, w, a in (("#0", "이름", 140, "w"), ("info", "종류·크기", 100, "w"), ("n", "개수 / L", 70, "e")):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor=a)
        vs = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        self._wfilter[str(tv)] = fv
        fv.trace_add("write", lambda *_: self._works_fill_tv(tv, self._wrows))
        tv.bind("<<TreeviewSelect>>", lambda e=None: self._works_select(tv))
        tv.bind("<Double-Button-1>", lambda e: self._works_dbl(tv, e))
        tv.bind("<Button-3>", lambda e: self._works_menu(tv, e))
        bind_list_drag(self, tv, self._works_payload, self._works_drop)
        self.trees.append(tv)
        if not hasattr(self, "_wrows"):
            self._wrows = []
        return tv

    def set_dock(self, mode=None):
        """목록 위치: right(오른쪽만) / both(왼쪽+오른쪽)."""
        mode = mode or self.list_dock.get()
        self.list_dock.set(mode)
        self.cfg["list_dock"] = mode
        self._save_cfg()
        shown = str(self.left_dock) in [str(p) for p in self.pw.panes()]
        if mode == "both" and not shown:
            self.pw.insert(0, self.left_dock, weight=1)
        elif mode != "both" and shown:
            self.pw.forget(self.left_dock)
        self._works_fill()

    # ---------------------------------------------------------------- rows
    def _works_rows(self):
        rows = []

        def add(parent, iid, text, color=None, info="", n="", data=None):
            rows.append((parent, iid, text, color, (info, n), data))

        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None and self.v3d.md:
            self._works_rows_3d(add)
            return rows

        if self.mode == "stage" and self.st:
            pools = self._st_pools()
            items = {}
            gray = []
            for src, g in pools:
                for m in self.st[src]:
                    (gray if g else items.setdefault(m.kind, [])).append(m)
            allm = [m for v in items.values() for m in v]
            add("", "W", "Works", info=("① 수직재" if self.stage == "vert" else "② 수평재"), data={"members": allm})
            add("W", "W:elem", "부재 Elements", n=len(allm), data={"members": allm})
            order = ("column", "wall", "masonry") if self.stage == "vert" else ("girder", "beam", "column", "wall",
                                                                               "masonry")
            self._works_kinds(add, items, order)
            if self.stage == "vert":
                add("W:elem", "E:gray", "보·거더 (참고)", OTHER_COL, n=len(gray), data={"kind": "__gray__", "members": gray})
                for m in gray:
                    add("E:gray", f"M:{id(m)}", f"#{m.id} {m.name or ''}".strip(), None, f"{KIND_KO[m.kind]} {m.size_text()}",
                        f"{m.length_cc:,.0f}", {"kind": m.kind, "members": [m]})
            elif gray:
                add("W:elem", "E:gray", "연회색 후보", GRAY, n=len(gray), data={"members": gray})
            self._works_axes(add, getattr(self.st["base"], "axes", []))
            self._works_sections(add, items, order)
            return rows
        if self.mode == "result" and self.res:
            ms = list(self.members)
            add("", "W", "Works", info=self.res.kind == "arch" and "건축" or "구조", data={"members": ms})
            self._works_stories_2d(add)
            self._works_sheets_2d(add)
            add("W", "W:node", "절점 Nodes", n=len(self.res.nodes))
            add("W", "W:elem", "부재 Elements", n=len(ms), data={"members": ms})
            items = {}
            for m in ms:
                items.setdefault(m.kind, []).append(m)
            self._works_kinds(add, items, KINDS)
            slabs = getattr(self.res, "slabs", None) or []
            if slabs:
                add("W", "W:slab", "슬래브 Slabs", "#f5c26b", n=len(slabs))
                groups = {}
                for sl in slabs:
                    groups.setdefault(sl.get("name") or "(미표기)", []).append(sl)
                for name, lst in sorted(groups.items(), key=lambda kv: (kv[0] == "(미표기)", kv[0])):
                    gid = f"SG:{name}"
                    add("W:slab", gid, name, "#f5c26b", f"{sum(s['area'] for s in lst):.1f}㎡", len(lst))
                    for sl in lst:
                        add(gid, f"SL:{sl['id']}", f"S#{sl['id']}", None, f"t={sl['t']}" if sl.get("t") else "",
                            f"{sl['area']:.1f}㎡")
            self._works_axes(add, getattr(self.res, "axes", []))
            self._works_sections(add, items, KINDS)
        if not rows and getattr(self, "project", None):
            add("", "W", "Works", info="프로젝트")
            self._works_stories_2d(add)
            self._works_sheets_2d(add)
            if len(rows) == 1:
                rows.clear()
        return rows

    def _works_kinds(self, add, items, order):
        for k in order:
            lst = items.get(k, [])
            if not lst:
                continue
            # 부재 Elements = 종류별 개수만 (이름·단면별은 아래 '단면 Section' 에서 — 끌어 놓기로 바꾸기)
            nlc = sum(1 for m in lst if (m.name or "").endswith("_Listcheck"))
            add("W:elem", f"E:{k}", KIND_KO[k], ST_COL[k], f"_Listcheck {nlc}" if nlc else "", n=len(lst),
                data={"kind": k, "members": lst})

    def _works_axes(self, add, axes):
        if not axes:
            return
        add("W", "W:grid", "축 Grids", "#e11d48", n=len(axes), data={"axes": list(axes)})
        for i, a in enumerate(axes):
            L = math.dist(a["p1"], a["p2"])
            add("W:grid", f"AX:{i}", a["name"] or "?", None, "방향 " + a.get("grp", ""), f"{L / 1000:,.1f}m",
                {"axes": [a]})

    def _works_sections(self, add, items, order):
        groups = {}
        for k in order:
            for m in items.get(k, []):
                groups.setdefault((k, m.name or "", m.size_text()), []).append(m)
        add("", "P", "단면 Section", n=len(groups))
        for (k, name, size), g in sorted(groups.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order
                                                                             else 9, kv[0][1] == "", kv[0][1], kv[0][2])):
            add("P", f"S:{k}:{name}:{size}", name or "(미표기)", ST_COL[k], f"{KIND_KO[k]} {size}", len(g),
                {"kind": k, "name": name, "dims": dims_of(g[0]), "members": g})

    # ---------------------------------------------------------------- fill
    def _works_fill(self):
        if not self.trees:
            return
        self._wrows = self._works_rows()
        self._wmap = {r[1]: r[5] for r in self._wrows}
        for tv in self.trees:
            if tv.winfo_ismapped() or True:
                self._works_fill_tv(tv, self._wrows)

    def _works_fill_tv(self, tv, rows):
        def all_items(p=""):
            out = []
            for i in tv.get_children(p):
                out.append(i)
                out += all_items(i)
            return out
        had = all_items()
        opened = {i for i in had if tv.item(i, "open")} if had else {"W", "W:elem", "P"}
        opened |= {"W", "W:elem"} if not had else set()
        sel = tv.selection()
        f = self._wfilter.get(str(tv)).get().strip().lower() if str(tv) in self._wfilter else ""
        keep = None
        if f:
            par = {r[1]: r[0] for r in rows}
            keep = set()
            for r in rows:
                if f in r[2].lower() or any(f in str(v).lower() for v in r[4]):
                    i = r[1]
                    while i:
                        keep.add(i)
                        i = par.get(i, "")
        self._wsync = True
        try:
            tv.delete(*tv.get_children())
            for parent, iid, text, color, vals, _d in rows:
                if keep is not None and iid not in keep:
                    continue
                if parent and not tv.exists(parent):
                    continue
                kw = {"image": self.swatch(color)} if color else {}
                tv.insert(parent, "end", iid=iid, text=text, values=vals,
                          open=(iid in opened) or (keep is not None), **kw)
            keep_sel = [i for i in sel if tv.exists(i)]
            if keep_sel:
                tv.selection_set(keep_sel)
        finally:
            self._wsync = False

    # ---------------------------------------------------------------- events
    def _works_members(self, tv):
        out, seen = [], set()
        for iid in tv.selection():
            d = self._wmap.get(iid) or {}
            for m in d.get("members", []):
                if id(m) not in seen:
                    seen.add(id(m))
                    out.append(m)
        return out

    def _works_3d_sel(self, tv):
        es, ns = [], []
        for iid in tv.selection():
            d = self._wmap.get(iid) or {}
            es += d.get("elems", [])
            ns += d.get("nodes", [])
        return es, ns

    def _works_select(self, tv, focus=False):
        if self._wsync or time.time() < getattr(self, "_wskip_until", 0):
            return
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            es, ns = self._works_3d_sel(tv)
            if es or ns or not tv.selection():
                self.v3d.select(es, ns if len(ns) < 20000 else [], add=False, focus=focus)
            return
        ms = self._works_members(tv)
        if self.mode == "stage" and self.st:
            self.st_msel = [t for t in (self._st_locate(m) for m in ms) if t]
            self.st_sel = self.st_msel[0] if len(self.st_msel) == 1 else None
            if focus:
                self._st_focus(self.st_msel)
            else:
                self.redraw()
            self._st_show_sel()
        elif self.mode == "result" and self.res:
            ms = [m for m in ms if m in self.res.members]
            if len(ms) == 1:
                self.msel = []
                self.select(ms[0], from_tree=True)
            else:
                self.msel, self.sel = ms, None
                self._draw_selection()
                self._show_info(None)
            if focus and ms:
                self._focus_members(ms)
        n = len(ms)
        if n > 1:
            self.status.config(text=f"{n}개 선택 — 목록 줄을 도면에 끌어 놓으면 바뀝니다 · 오른쪽 클릭 = Property/종류 · Esc = 해제")

    def _focus_members(self, ms):
        pts = [m.center if m.kind == "column" else ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2) for m in ms]
        cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
        cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
        x0, y0, x1, y1 = self._view_box()
        if not (x0 <= cx <= x1 and y0 <= cy <= y1) or len(ms) == 1:
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        self.redraw()

    def _member_box(self, m):
        if m.kind == "column":
            pts = list(m.polygon or []) or [m.center]
        else:
            pts = [m.p1, m.p2]
        return pts

    def _show_where(self, ms):
        """목록 더블클릭 = 도면에서 그 부재들이 보이게 확대 + 잠깐 깜빡이는 동그라미로 위치 표시"""
        if not ms:
            return
        pts = [p for m in ms for p in self._member_box(m)]
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        W, H = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        bw, bh = max(x1 - x0, 6000.0), max(y1 - y0, 4000.0)     # 한 부재여도 주변이 보이게 (최소 6 × 4 m)
        self.s = min(W / (bw * 1.25), H / (bh * 1.25))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        self.redraw()
        self.root.after(60, lambda: self._flash(ms))      # 선택 바뀜(목록 이벤트)으로 다시 그린 뒤에 표시

    def _flash(self, ms, step=0):
        cv = self.cv
        cv.delete("wflash")
        if step % 2 == 0:                      # 깜빡임 3번 → 마지막은 남겨 둠 (다음 다시 그리기까지)
            for m in ms[:400]:
                pts = self._member_box(m)
                cx = sum(p[0] for p in pts) / len(pts)
                cy = sum(p[1] for p in pts) / len(pts)
                sx, sy = self.w2s(cx, cy)
                r = 14 if len(ms) > 30 else 22
                cv.create_oval(sx - r, sy - r, sx + r, sy + r, outline="#f59e0b", width=3, tags=("wflash",))
                if m.kind != "column":
                    a, b = self.w2s(*m.p1), self.w2s(*m.p2)
                    cv.create_line(*a, *b, fill="#f59e0b", width=6, tags=("wflash",))
        if step < 6:
            self.root.after(380 if step % 2 == 0 else 180, lambda: self._flash(ms, step + 1))

    def _works_dbl(self, tv, e):
        iid = tv.identify_row(e.y)
        if iid and iid not in tv.selection():
            tv.selection_set(iid)
        d = self._wmap.get(iid) or {}
        if "pdf" in d:                         # Sheets › PDF 시트 더블클릭 = 열기
            self.open_pdf_sheet(d["pdf"])
            return "break"
        if "story" in d:                       # Stories › 층 더블클릭 = 그 층 도면 열기
            if d.get("sheet_id") is None:
                self.status.config(text=f"층 {d['story']}: 연결된 도면이 없습니다 — 층 정보(Story) › Tracing Drawing")
            else:
                self.goto_story_member(d["sheet_id"], [])
                self._works_fill()
            return "break"
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            self._works_select(tv, focus=True)
            return "break"
        if d.get("axes"):
            a = d["axes"][0]
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            cx, cy = (a["p1"][0] + a["p2"][0]) / 2, (a["p1"][1] + a["p2"][1]) / 2
            self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
            self._hl_axis = a
            self.redraw()
            return "break"
        self._works_select(tv, focus=False)
        ms = self._works_members(tv)
        if self.mode == "result" and self.res:
            self._show_where([m for m in ms if m in self.res.members])
        elif self.mode == "stage" and self.st:
            self._st_focus(self.st_msel)
        n = len(ms)
        if n:
            self.root.after(80, lambda: self.status.config(
                text=f"도면에 위치 표시: {n}개 (주황 동그라미) — 다른 줄을 도면에 끌어 놓으면 이 부재들이 그 단면으로 바뀝니다"))
        return "break"

    def _works_payload(self, iid):
        d = self._wmap.get(iid)
        if getattr(self, "view_mode", "2d") == "3d":
            return d if d and ("sec3" in d or "thk3" in d) else None
        if not d or not d.get("kind"):
            return None
        return d

    def _works_drop(self, payload, sx, sy):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            self.v3d_section(payload, sx, sy)
        elif self.mode == "stage":
            self._st_drop(payload, sx, sy)
        elif self.mode == "result":
            self._res_drop(payload, sx, sy)

    def _works_show_member(self, m):
        """도면에서 고른 부재를 목록에서도 표시."""
        if m is None:
            return
        iid = f"M:{m.id}" if self.mode == "result" else f"M:{id(m)}"
        self._wsync = True
        try:
            for tv in self.trees:
                if tv.exists(iid):
                    tv.selection_set(iid)
                    tv.see(iid)
        finally:
            self._wsync = False

    def _works_menu(self, tv, e):
        iid = tv.identify_row(e.y)
        if not iid:
            return
        if iid not in tv.selection():
            self._wsync = True
            tv.selection_set(iid)
            self._wsync = False
            self._works_select(tv)
        ms = self._works_members(tv)
        mn = tk.Menu(self.root, tearoff=0)
        d0 = self._wmap.get(iid) or {}
        if "pdf" in d0:
            self._works_pdf_menu(mn, d0["pdf"])
        if d0.get("axes") is not None and self.mode == "result" and self.res is not None:      # 축 Grids → 축 편집
            from cad_analysis.ui.axes_ui import AxesEditor
            mn.add_command(label="✎ 축 편집 (이름·삭제·옮기기·간격)…", command=lambda: AxesEditor(self))
            if hasattr(self, "bd_axes_import"):
                mn.add_command(label="⧉ 축 가져오기 — 다른 층 축 복사 (기준점)…", command=self.bd_axes_import)
            mn.add_separator()
        mn.add_command(label="Property (부재 정보)…", state="normal" if ms else "disabled",
                       command=lambda: self.prop_open(ms[0] if ms else None, len(ms)))
        mn.add_command(label="도면에 표시", state="normal" if ms else "disabled",
                       command=lambda: self._works_select(tv, focus=True))
        if ms:
            sub = tk.Menu(mn, tearoff=0)
            if self.mode == "stage":
                kinds = VERT_KINDS + (() if self.stage == "vert" else HORZ_KINDS)
                for k in kinds:
                    sub.add_command(label=KIND_KO[k], command=lambda k=k: self._st_apply(self.st_msel, k))
                if self.stage == "vert":
                    sub.add_command(label="보·거더 (참고)", command=lambda: self._st_apply(self.st_msel, "__gray__"))
            else:
                for k in KINDS:
                    sub.add_command(label=KIND_KO[k], command=lambda k=k: self._res_apply(
                        [m for m in ms if m in self.res.members], k))
            mn.add_cascade(label=f"종류 바꾸기 ({len(ms)}개)", menu=sub)
            mn.add_command(label=f"삭제 ({len(ms)}개)", command=lambda: (
                self._st_delete_many(self.st_msel) if self.mode == "stage"
                else self._res_delete_many([m for m in ms if m in self.res.members])))
        mn.add_separator()
        mn.add_command(label="모두 펼치기", command=lambda: self._works_expand(tv, True))
        mn.add_command(label="모두 접기", command=lambda: self._works_expand(tv, False))
        try:
            mn.tk_popup(e.x_root, e.y_root)
        finally:
            mn.grab_release()

    def _works_expand(self, tv, on):
        def rec(p=""):
            for i in tv.get_children(p):
                tv.item(i, open=on)
                rec(i)
        rec()

    # ---------------------------------------------------------------- Property (부재 정보 창)
    def _build_prop(self):
        w = tk.Toplevel(self.root)
        w.title("Property — 부재 정보")
        w.transient(self.root)
        w.geometry("420x840")
        w.withdraw()
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        self.prop_win = w
        self._build_info(w)

    def prop_open(self, m=None, n=1):
        w = self.prop_win
        w.deiconify()
        w.lift()
        try:
            x, y = self.root.winfo_pointerx(), self.root.winfo_pointery()
            w.geometry(f"+{max(0, x - 420)}+{max(0, y - 80)}")
        except tk.TclError:
            pass
        if self.mode == "result" and m is not None:
            if n <= 1:
                self.select(m, from_tree=True)
            else:
                self._show_info(m)
        elif self.mode == "stage" and m is not None:
            self._prop_stage(m)
        w.title("Property — 부재 정보" + (f" ({n}개 중 첫 부재)" if n > 1 else ""))

    def _prop_stage(self, m):
        """단계 인식 중인 부재 정보 (절점 전이라 읽기만)."""
        self.name_var.set(m.name or "(미표기)")
        self.kind_var.set(KIND_KO.get(m.kind, m.kind))
        r = self.info_rows
        for k in r:
            r[k].set("")
        r["크기"].set(m.size_text())
        if m.kind == "column":
            r["중심"].set(self._fmt_pt(m.center))
        else:
            r["길이 L(중심)"].set(f"{m.length_cc:,.0f}")
            r["시점"].set(self._fmt_pt(m.p1))
            r["종점"].set(self._fmt_pt(m.p2))
        r["각도"].set(f"{m.angle:.1f}°")
        r["레이어"].set(m.layer or "-")
        r["비고"].set(" / ".join(m.notes[-3:]))
        self.kind_note.config(text="(단계 인식 중 — 종류는 목록 오른쪽 클릭으로)")
