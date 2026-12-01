"""층(Story) 정보 창 · 일람표 목록 창 · 일람표 매칭 결과 창.

Story (MIDAS Story Data 와 같은 모양)
    층 이름 · 레벨(m) 입력 → 층고(m) = 바로 위층 레벨 − 이 층 레벨 (맨 위층 0) 자동
    Tracing Drawing = 이 프로젝트에 저장된 구조도면 분석(영역 이름) 중 하나 → 층별 도면 (상하부 검토·일람표 층 매칭에 사용)
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk, messagebox

from . import theme as TH
from . import schedlist as SL

FONT = TH.FONT
DIAPH = ("고려 (Consider)", "고려 안 함 (Do not consider)")
NONE = "(없음)"


def sort_stories(rows):
    """레벨 높은 순 정렬 + 층고 계산 (맨 위 = 0)."""
    rows = sorted(rows, key=lambda r: -float(r.get("level") or 0.0))
    for k, r in enumerate(rows):
        r["height"] = 0.0 if k == 0 else round(float(rows[k - 1]["level"]) - float(r["level"]), 3)
    return rows


def story_of_sheet(info, sheet_id, sheet_name=""):
    """도면(분석 id) → 층 이름. Story 의 Tracing Drawing 이 먼저, 없으면 도면 이름에서."""
    for r in info.get("stories", []):
        if sheet_id is not None and r.get("drawing") == sheet_id:
            return r.get("name", "")
    for r in info.get("stories", []):
        if sheet_name and r.get("drawing_name") == sheet_name:
            return r.get("name", "")
    return SL.story_from_name(sheet_name)


# ============================================================================
class StoryDialog(tk.Toplevel):
    COLS = (("name", "층 이름\nStory Name", 120), ("level", "레벨(m)\nLevel", 90), ("height", "층고(m)\nHeight", 90),
            ("diaph", "강막\nFloor Diaphragm", 150), ("drawing", "도면\nTracing Drawing", 230),
            ("grid", "축선\nLine Grid", 70))

    def __init__(self, master, project, info, sheets, on_save, actions=None):
        super().__init__(master)
        self.actions = actions or {}
        self.title(f"층 정보 (Story Data) — {project or '프로젝트 없음'}")
        self.transient(master)
        self.geometry("860x460")
        self.configure(bg=TH.PANEL)
        self.on_save = on_save
        self.sheets = list(sheets)                 # [(id, name)]
        self.rows = sort_stories([dict(r) for r in info.get("stories", [])])
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="지반 레벨 (Ground Level)").pack(side="left")
        self.ground = tk.StringVar(value=f"{float(info.get('ground', 0.0)):g}")
        ttk.Entry(top, textvariable=self.ground, width=8).pack(side="left", padx=4)
        ttk.Label(top, text="m").pack(side="left")
        ttk.Label(top, text="   파랑 칸 = 입력 (더블클릭) · 층고 = 위층 레벨 − 이 층 레벨 (자동)",
                  foreground=TH.MUTED).pack(side="left", padx=10)
        frm = ttk.Frame(self, padding=(10, 0))
        frm.pack(fill="both", expand=True)
        st = ttk.Style(self)
        st.configure("Story.Treeview", rowheight=24, font=TH.FONT_M)
        st.configure("Story.Treeview.Heading", font=TH.FONT)
        self.tv = ttk.Treeview(frm, columns=[c[0] for c in self.COLS], show="headings", style="Story.Treeview",
                               selectmode="browse", height=12)
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t.replace("\n", " "))
            self.tv.column(k, width=w, anchor="center" if k not in ("name", "drawing") else "w")
        self.tv.tag_configure("odd", background="#F7F9FC")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", self._dbl)
        self.tv.bind("<Button-1>", self._click, add="+")
        self.tv.bind("<Delete>", lambda e: self.delete())
        bot = ttk.Frame(self, padding=10)
        bot.pack(fill="x")
        ttk.Button(bot, text="＋ 층 추가", command=self.add).pack(side="left")
        ttk.Button(bot, text="－ 층 삭제", command=self.delete).pack(side="left", padx=4)
        ttk.Button(bot, text="⚙ 자동 생성…", command=self.auto).pack(side="left", padx=4)
        if self.actions.get("batch"):
            ttk.Button(bot, text="⏩ 층별 일괄 분석", command=lambda: self._act("batch")).pack(side="left", padx=(16, 4))
        if self.actions.get("check"):
            ttk.Button(bot, text="🔍 층별 부재검토", command=lambda: self._act("check")).pack(side="left", padx=(16, 4))
        if self.actions.get("3d"):
            ttk.Button(bot, text="🧊 3D 모델", command=lambda: self._act("3d")).pack(side="left", padx=4)
        ttk.Button(bot, text="닫기 (저장)", command=self.close).pack(side="right")
        ttk.Button(bot, text="취소", command=self.destroy).pack(side="right", padx=4)
        self._ed = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    # ------------------------------------------------------------------
    def _drawing_label(self, r):
        did = r.get("drawing")
        for i, n in self.sheets:
            if i == did:
                return n
        return r.get("drawing_name") or NONE

    def refresh(self):
        self.rows = sort_stories(self.rows)
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        for k, r in enumerate(self.rows):
            self.tv.insert("", "end", iid=str(k), tags=("odd",) if k % 2 else (), values=(
                r.get("name", ""), f"{float(r.get('level') or 0):.2f}", f"{float(r.get('height') or 0):.2f}",
                DIAPH[0] if r.get("diaphragm", True) else DIAPH[1], self._drawing_label(r),
                "☑" if r.get("grid") else "☐"))
        if sel and self.tv.exists(sel[0]):
            self.tv.selection_set(sel[0])

    def _cell(self, e):
        iid = self.tv.identify_row(e.y)
        col = self.tv.identify_column(e.x)
        if not iid or not col:
            return None, None
        return iid, self.COLS[int(col[1:]) - 1][0]

    def _click(self, e):
        iid, key = self._cell(e)
        if key == "grid" and iid:
            r = self.rows[int(iid)]
            r["grid"] = not r.get("grid")
            self.refresh()

    def _dbl(self, e):
        iid, key = self._cell(e)
        if not iid or key in (None, "height", "grid"):
            return
        self._edit(iid, key)

    def _edit(self, iid, key):
        if self._ed is not None:
            self._ed.destroy()
        x, y, w, h = self.tv.bbox(iid, key)
        r = self.rows[int(iid)]
        if key == "diaph":
            var = tk.StringVar(value=DIAPH[0] if r.get("diaphragm", True) else DIAPH[1])
            ed = ttk.Combobox(self.tv, textvariable=var, values=DIAPH, state="readonly")
        elif key == "drawing":
            var = tk.StringVar(value=self._drawing_label(r))
            ed = ttk.Combobox(self.tv, textvariable=var, values=[NONE] + [n for _i, n in self.sheets], state="readonly")
        else:
            var = tk.StringVar(value=str(r.get(key if key != "level" else "level", "")) if key == "name"
                               else f"{float(r.get('level') or 0):.2f}")
            ed = ttk.Entry(self.tv, textvariable=var)
        ed.place(x=x, y=y, width=w, height=h)
        ed.focus_set()
        if isinstance(ed, ttk.Entry):
            ed.select_range(0, "end")
        self._ed = ed

        def done(_e=None):
            if self._ed is None:
                return
            v = var.get().strip()
            if key == "name":
                r["name"] = v
            elif key == "level":
                try:
                    r["level"] = float(v)
                except ValueError:
                    pass
            elif key == "diaph":
                r["diaphragm"] = v == DIAPH[0]
            elif key == "drawing":
                if v == NONE:
                    r["drawing"], r["drawing_name"] = None, ""
                else:
                    for i, n in self.sheets:
                        if n == v:
                            r["drawing"], r["drawing_name"] = i, n
                            break
                    if not r.get("name"):
                        r["name"] = SL.story_from_name(v) or r.get("name", "")
            self._ed.destroy()
            self._ed = None
            self.refresh()
        ed.bind("<Return>", done)
        ed.bind("<Escape>", lambda e: (self._ed.destroy(), setattr(self, "_ed", None)))
        ed.bind("<FocusOut>", done)
        if isinstance(ed, ttk.Combobox):
            ed.bind("<<ComboboxSelected>>", done)

    def add(self):
        low = min((float(r.get("level") or 0) for r in self.rows), default=3.0)
        n = len(self.rows) + 1
        self.rows.append({"name": f"층{n}", "level": round(low - 3.0, 2), "diaphragm": True, "drawing": None,
                          "drawing_name": "", "grid": False})
        self.refresh()

    def delete(self):
        sel = self.tv.selection()
        if not sel:
            return
        del self.rows[int(sel[0])]
        self.refresh()

    def auto(self):
        d = tk.Toplevel(self)
        d.title("층 자동 생성")
        d.transient(self)
        f = ttk.Frame(d, padding=12)
        f.pack()
        vs = {}
        for r, (k, t, v) in enumerate((("nb", "지하층 수", "2"), ("nf", "지상층 수", "1"), ("hb", "지하 층고 (m)", "3.5"),
                                       ("hf", "지상 층고 (m)", "3.3"), ("l1", "1층 레벨 (m)", "0"),
                                       ("roof", "지붕층 (Roof)", "1"))):
            ttk.Label(f, text=t).grid(row=r, column=0, sticky="w", pady=2)
            vs[k] = tk.StringVar(value=v)
            ttk.Entry(f, textvariable=vs[k], width=8).grid(row=r, column=1, sticky="w", padx=6)
        ttk.Label(f, text="(지금 목록을 바꿉니다 — 도면 연결은 같은 이름 층에 그대로)", foreground=TH.MUTED).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

        def go():
            try:
                nb, nf = int(vs["nb"].get()), int(vs["nf"].get())
                hb, hf, l1 = float(vs["hb"].get()), float(vs["hf"].get()), float(vs["l1"].get())
                roof = vs["roof"].get().strip() not in ("0", "", "no", "n")
            except ValueError:
                messagebox.showerror("층 자동 생성", "숫자를 확인하세요.", parent=d)
                return
            old = {r.get("name"): r for r in self.rows}
            rows = []
            for k in range(nb, 0, -1):
                rows.append((f"B{k}", l1 - hb * k))
            for k in range(1, nf + 1):
                rows.append((f"{k}F", l1 + hf * (k - 1)))
            if roof:
                rows.append(("Roof", l1 + hf * nf))
            out = []
            for name, lv in rows:
                o = old.get(name, {})
                out.append({"name": name, "level": round(lv, 3), "diaphragm": o.get("diaphragm", True),
                            "drawing": o.get("drawing"), "drawing_name": o.get("drawing_name", ""),
                            "grid": o.get("grid", False)})
            self.rows = out
            d.destroy()
            self.refresh()
        ttk.Button(f, text="만들기", command=go).grid(row=7, column=0, columnspan=2, pady=(8, 0))

    def _act(self, key):
        """저장하고 닫은 뒤 층별 부재검토 / 3D 실행"""
        fn = self.actions.get(key)
        if self.close() is not False and fn:
            self.master.after(10, fn)

    def close(self):
        if self._ed is not None:
            self._ed.event_generate("<Return>")
        try:
            g = float(self.ground.get())
        except ValueError:
            g = 0.0
        rows = sort_stories(self.rows)
        names = [r.get("name", "") for r in rows]
        dup = {n for n in names if n and names.count(n) > 1}
        if dup:
            messagebox.showwarning("Story", "같은 층 이름이 있습니다: " + ", ".join(sorted(dup)), parent=self)
            return False
        self.on_save(g, rows)
        self.destroy()


# ============================================================================
class ScheduleWindow(tk.Toplevel):
    """일람표 목록 (모든 층) — 층 걸러 보기, 더블클릭 = 도면에서 같은 이름 부재 선택."""
    COLS = (("code", "부호", 80), ("story", "층", 50), ("name", "부재", 60), ("kind", "종류", 50),
            ("size", "단면 b×h", 90), ("pos", "위치", 60), ("top", "상부근 / 주근", 130), ("bot", "하부근", 130),
            ("stir", "늑근 / 대근", 160), ("file", "파일", 150))

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title("일람표 (부재 리스트 — 모든 층)")
        self.transient(master)
        self.geometry("1180x580")
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Button(top, text="📂 일람표 DXF 열기…", command=app.open_schedule_dxf).pack(side="left")
        ttk.Label(top, text="  층").pack(side="left")
        self.flt = tk.StringVar(value="전체")
        self.flt_cb = ttk.Combobox(top, textvariable=self.flt, state="readonly", width=8)
        self.flt_cb.pack(side="left", padx=4)
        self.flt_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        self.kflt = tk.StringVar(value="전체")
        kc = ttk.Combobox(top, textvariable=self.kflt, state="readonly", width=6, values=("전체", "기둥", "거더", "보"))
        kc.pack(side="left", padx=4)
        kc.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(top, text="🔗 지금 도면과 매칭", command=app.match_schedule).pack(side="left", padx=8)
        ttk.Button(top, text="🗑 선택 파일 빼기", command=self.remove_file).pack(side="left")
        self.cnt = ttk.Label(top, text="", foreground=TH.MUTED)
        self.cnt.pack(side="right")
        frm = ttk.Frame(self, padding=(8, 0, 8, 8))
        frm.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(frm, columns=[c[0] for c in self.COLS], show="tree headings", selectmode="extended")
        self.tv.column("#0", width=28, stretch=False)
        for k, t, w in self.COLS:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("file", "top", "bot", "stir") else "center")
        self.tv.tag_configure("grp", background="#EEF2F8", font=TH.FONT_B)
        self.tv.tag_configure("sub", foreground="#555")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<Double-1>", self._dbl)
        self._map = {}
        self.refresh()

    def refresh(self):
        es = self.app.sched_entries()
        sts = sorted({SL.story_ko(e["story"]) for e in es}, key=_story_order)
        self.flt_cb.config(values=["전체"] + sts)
        f, kf = self.flt.get(), self.kflt.get()
        ko2 = {"기둥": ("column",), "거더": ("girder",), "보": ("beam",)}
        self.tv.delete(*self.tv.get_children())
        self._map.clear()
        n = 0
        for kind, ko in (("column", "기둥"), ("girder", "거더"), ("beam", "보"), ("wall", "벽"), ("slab", "슬래브")):
            if kf != "전체" and kind not in ko2.get(kf, ()):
                continue
            items = [e for e in es if e["kind"] == kind and (f == "전체" or SL.story_ko(e["story"]) == f)]
            if not items:
                continue
            g = self.tv.insert("", "end", text="", open=True, tags=("grp",),
                               values=(f"{ko} {len(items)}", "", "", "", "", "", "", "", "", ""))
            for e in sorted(items, key=lambda e: (_story_order(SL.story_ko(e["story"])), SL._nat(e["name"]))):
                ps = e.get("pos") or [{}]
                one = len(ps) == 1
                p0 = ps[0]
                iid = self.tv.insert(g, "end", open=False, values=(
                    e["code"], SL.story_ko(e["story"]), e["name"], SL.KO.get(kind, kind), SL.size_text(e),
                    p0.get("pos", "") if one else f"{len(ps)}곳",
                    _v(p0, "main" if kind == "column" else "top") if one else _join(ps, "top"),
                    _v(p0, "bot") if one else _join(ps, "bot"),
                    _v(p0, "hoop" if kind == "column" else "stir") if one else _join(ps, "stir"),
                    e.get("file", "")))
                self._map[iid] = e
                n += 1
                if not one:
                    for p in ps:
                        c = self.tv.insert(iid, "end", tags=("sub",), values=(
                            "", "", "", "", f"{p.get('b', 0) or 0:.0f}×{p.get('h', 0) or 0:.0f}", p.get("pos", ""),
                            _v(p, "top"), _v(p, "bot"), _v(p, "stir"), ""))
                        self._map[c] = e
        self.cnt.config(text=f"{n}개 · 파일 {len(self.app.sched_files())}개")

    def _dbl(self, _e):
        sel = self.tv.selection()
        es = [self._map[i] for i in sel if i in self._map]
        if es:
            self.app.select_by_names([e["name"] for e in es], kinds={e["kind"] for e in es})

    def remove_file(self):
        sel = self.tv.selection()
        files = sorted({self._map[i].get("file") for i in sel if i in self._map})
        if not files:
            messagebox.showinfo("일람표", "뺄 파일의 부재를 목록에서 고르세요.", parent=self)
            return
        if messagebox.askyesno("일람표", "이 파일의 일람표를 프로젝트에서 뺄까요?\n" + "\n".join(files), parent=self):
            self.app.remove_schedule_files(files)
            self.refresh()


def _v(p, k):
    v = p.get(k, None)
    return "-" if v == "" else (v or "")


def _join(ps, k):
    vals = [p.get(k) or "-" for p in ps]
    return " / ".join(vals) if any(v != "-" for v in vals) else "-"


def _story_order(s):
    k = SL.story_key(s)
    if k == "R":
        return (0, 0)
    m = re.match(r"PH(\d+)", k)
    if m:
        return (-1, -int(m.group(1)))
    m = re.match(r"B(\d+)", k)
    if m:
        return (2, int(m.group(1)))
    if k.isdigit():
        return (1, -int(k))
    return (3, 0) if k != "공통" else (4, 0)


# ============================================================================
class MatchWindow(tk.Toplevel):
    """일람표 매칭 결과 — 도면 부재명별 (더블클릭 = 도면에서 선택)."""

    def __init__(self, master, app, rows, unused, story, sheet):
        super().__init__(master)
        self.app = app
        self.title(f"일람표 매칭 — {sheet or '현재 도면'} (층 {SL.story_key(story) or '미정'})")
        self.transient(master)
        self.geometry("980x520")
        ok = sum(1 for r in rows if r["status"] == "일치")
        diff = sum(1 for r in rows if r["status"] == "크기 다름")
        part = sum(1 for r in rows if r["status"] == "일부 다름")
        miss = sum(1 for r in rows if r["status"] == "일람표 없음")
        amb = sum(1 for r in rows if r["status"] == "층 선택 필요")
        head = ttk.Frame(self, padding=(10, 8))
        head.pack(fill="x")
        ttk.Label(head, font=TH.FONT_B, text=f"부재명 {len(rows)}종 — 일치 {ok} · 일부 다름 {part} · 크기 다름 {diff} · 일람표 없음 {miss}"
                  + (f" · 층 선택 필요 {amb}" if amb else "")).pack(side="left")
        ttk.Label(head, text="   더블클릭 = 도면에서 선택 (크기 다른 것이 있으면 그것만) · Property › 일람표 에 철근 표시",
                  foreground=TH.MUTED).pack(side="left")
        frm = ttk.Frame(self, padding=(10, 0, 10, 4))
        frm.pack(fill="both", expand=True)
        cols = (("name", "도면 부재명", 90), ("kind", "종류", 50), ("n", "개수", 50), ("code", "일람표 부호", 90),
                ("size", "일람표 단면", 90), ("rebar", "철근", 300), ("st", "상태", 90), ("note", "비고", 260))
        self.tv = ttk.Treeview(frm, columns=[c[0] for c in cols], show="headings")
        for k, t, w in cols:
            self.tv.heading(k, text=t)
            self.tv.column(k, width=w, anchor="w" if k in ("rebar", "note") else "center")
        self.tv.tag_configure("ok", foreground=TH.OK)
        self.tv.tag_configure("diff", foreground=TH.WARN)
        self.tv.tag_configure("miss", foreground=TH.NG)
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self._rows = {}
        for r in rows:
            e = r["entry"] or {}
            tag = {"일치": "ok", "크기 다름": "diff", "일부 다름": "diff"}.get(r["status"], "miss")
            iid = self.tv.insert("", "end", tags=(tag,), values=(
                r["name"], SL.KO.get(r["kind"], r["kind"]), r["n"], e.get("code", ""),
                SL.size_text(e) if e else "", SL.rebar_text(e) if e else "", r["status"], r["note"]))
            self._rows[iid] = r
        self.tv.bind("<Double-1>", self._dbl)
        if unused:
            uf = ttk.LabelFrame(self, text=f"이 층 일람표에 있지만 도면에 없는 부재 {len(unused)}개", padding=6)
            uf.pack(fill="x", padx=10, pady=(0, 8))
            ttk.Label(uf, wraplength=920, justify="left",
                      text=", ".join(e["code"] for e in sorted(unused, key=lambda e: (e["kind"], SL._nat(e["name"]))))
                      ).pack(anchor="w")
        ttk.Button(self, text="닫기", command=self.destroy).pack(pady=(0, 8))

    def _dbl(self, _e):
        sel = self.tv.selection()
        rs = [self._rows[i] for i in sel]
        ms = [m for r in rs for m in (r.get("off") or r["members"])]   # 크기 다른 것이 있으면 그것만
        if ms:
            self.app.select_members(ms)
