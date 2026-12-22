"""Dialogs: layer mapping, coordinate system, DB browser."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from cad_analysis.common import db
from cad_analysis.common.model import LAYER_ROLES, LAYER_ROLE_KO, CoordSystem, GEO_ROLES, role_parts, role_ko
from cad_analysis import theme as TH

FONT = TH.FONT


# ============================================================================
class LayerDialog(tk.Toplevel):
    """레이어 창 — 레이어 파악(캐드 레이어 목록·켜기/끄기) + 분석(역할 정리) + 역할 지정(형상은 여러 개).

    roles: {layer: (role, 근거)} — 비어 있으면 아직 분석 안 한 상태 (역할 칸 '-')
    on_analyze(dialog): 🔍 분석 버튼 → 앱이 역할을 계산해서 dialog.set_roles(...) 로 채움
    hidden / on_vis(hidden): 👁 칸으로 레이어 켜기/끄기 (도면 표시에 바로 반영)
    """

    def __init__(self, master, summaries, roles, on_ok, on_reclassify=None, ok_text="확인 후 분석 ▶",
                 on_analyze=None, hidden=None, on_vis=None, analyze_now=False, title="레이어"):
        super().__init__(master)
        self.title(title)
        self._swatch = {}
        self.geometry("980x580")
        self.transient(master)
        self.summaries = {s["name"]: s for s in summaries}
        names = set(self.summaries) | set(roles)
        self.roles = {n: tuple(roles.get(n, ("", ""))) for n in names}   # "" = 아직 분석 안 함
        self.on_ok, self.on_reclassify, self.on_analyze, self.on_vis = on_ok, on_reclassify, on_analyze, on_vis
        self.hidden = hidden if hidden is not None else set()

        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="👁 칸 클릭 = 레이어 켜기/끄기 (도면에 바로 반영) · [🔍 분석] = 역할 자동 정리 · 역할 칸 클릭 = 역할 지정\n"
                            "형상 역할(기둥·거더·보·벽체·조적·자동판별)은 여러 개를 함께 고를 수 있습니다 (한 레이어에 기둥과 벽이 같이 그려진 경우).",
                  font=FONT).pack(side="left")
        tr = ttk.Frame(top)
        tr.pack(side="right")
        self.hide_ignore = tk.BooleanVar(value=False)
        ttk.Checkbutton(tr, text="무시 레이어 숨기기", variable=self.hide_ignore, command=self._fill).pack(anchor="e")
        bb = ttk.Frame(tr)
        bb.pack(anchor="e")
        ttk.Button(bb, text="모두 켜기", command=lambda: self._vis_all(True)).pack(side="left")
        ttk.Button(bb, text="모두 끄기", command=lambda: self._vis_all(False)).pack(side="left", padx=2)

        cols = ("vis", "role", "src", "ents", "texts")
        frm = ttk.Frame(self)
        frm.pack(fill="both", expand=True, padx=6)
        self.tv = ttk.Treeview(frm, columns=cols, show="tree headings", selectmode="extended")
        for c, t, w in (("#0", "레이어", 220), ("vis", "👁", 40), ("role", "역할", 170), ("src", "판정", 60),
                        ("ents", "엔티티", 230), ("texts", "텍스트 예시", 200)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="center" if c in ("src", "vis") else "w", stretch=c not in ("vis",))
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(side="left", fill="both", expand=True)
        self.tv.bind("<ButtonRelease-1>", self._cell_click)

        bot = ttk.Frame(self, padding=6)
        bot.pack(fill="x")
        if on_analyze:
            ttk.Button(bot, text="🔍 분석 (역할 정리)", style="Accent.TButton", command=self._analyze).pack(side="left")
        ttk.Button(bot, text="역할 지정… (선택한 줄)", command=lambda: self._pick(None)).pack(side="left", padx=6)
        if on_reclassify:
            ttk.Button(bot, text="AI 재분류", command=self._reclassify).pack(side="left", padx=6)
        self.msg = ttk.Label(bot, text="", foreground=TH.ACCENT)
        self.msg.pack(side="left", padx=8)
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="right")
        ttk.Button(bot, text=ok_text, command=self._ok).pack(side="right", padx=6)
        self._fill()
        if not any(r for r, _s in self.roles.values()):
            self.msg.config(text="아직 역할을 정리하지 않았습니다 — 🔍 분석을 누르세요.")
        if analyze_now and on_analyze:
            self.after(50, self._analyze)

    # ---------------------------------------------------------------- list
    def _fill(self):
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        order = {r: i for i, r in enumerate(LAYER_ROLES)}
        def key(n):
            r = self.roles[n][0]
            return (order.get(role_parts(r)[0], 98) if r else 99, n)
        for name in sorted(self.roles, key=key):
            role, src = self.roles[name]
            if self.hide_ignore.get() and role == "ignore":
                continue
            s = self.summaries.get(name, {})
            ents = ", ".join(f"{k} {v}" for k, v in sorted(s.get("entities", {}).items(), key=lambda x: -x[1])[:4])
            kw = {}
            col = name[4:10] if name.startswith("PDF_") and len(name) >= 10 else None   # PDF 레이어 = 선 색
            if col and all(c in "0123456789abcdef" for c in col):
                if col not in self._swatch:
                    im = tk.PhotoImage(width=16, height=10)
                    im.put("#" + col, to=(0, 0, 16, 10))
                    self._swatch[col] = im
                kw["image"] = self._swatch[col]
            self.tv.insert("", "end", iid=name, text=name, **kw,
                           values=("☐" if name in self.hidden else "☑", role_ko(role) if role else "-", src, ents,
                                   " ".join(s.get("sample_texts", [])[:5])))
        keep = [i for i in sel if self.tv.exists(i)]
        if keep:
            self.tv.selection_set(keep)

    def set_roles(self, roles):
        """🔍 분석 결과 채우기 (사용자가 직접 고친 줄은 그대로)."""
        for k, v in roles.items():
            if self.roles.get(k, ("", ""))[1] != "수정":
                self.roles[k] = tuple(v)
        self.msg.config(text="역할 정리 완료 — 확인하고 고칠 줄은 역할 칸을 누르세요.")
        self._fill()

    def busy(self, on):
        self.msg.config(text="분석 중…" if on else "")

    def _analyze(self):
        self.busy(True)
        self.on_analyze(self)

    def _vis_all(self, on):
        if on:
            self.hidden.clear()
        else:
            self.hidden.update(self.roles)
        self._fill()
        if self.on_vis:
            self.on_vis(self.hidden)

    def _cell_click(self, e):
        iid = self.tv.identify_row(e.y)
        col = self.tv.identify_column(e.x)
        if not iid:
            return
        if col == "#1":
            self.hidden.symmetric_difference_update({iid})
            self.tv.set(iid, "vis", "☐" if iid in self.hidden else "☑")
            if self.on_vis:
                self.on_vis(self.hidden)
        elif col == "#2":
            if iid not in self.tv.selection():
                self.tv.selection_set(iid)
            self._pick(e)

    # ---------------------------------------------------------------- 역할 고르기 (형상 여러 개)
    def _pick(self, e):
        rows = list(self.tv.selection())
        if not rows:
            messagebox.showinfo("역할 지정", "레이어 줄을 먼저 선택하세요 (Ctrl/Shift 로 여러 줄).", parent=self)
            return
        cur = role_parts(self.roles[rows[0]][0] or "ignore")
        w = tk.Toplevel(self)
        w.title(f"역할 지정 — {len(rows)}개 레이어")
        w.transient(self)
        w.resizable(False, False)
        if e is not None:
            w.geometry(f"+{e.x_root + 10}+{e.y_root - 40}")
        f = ttk.Frame(w, padding=10)
        f.pack()
        ttk.Label(f, text="형상 (여러 개 선택 가능)", font=TH.FONT_B).grid(row=0, column=0, sticky="w")
        gv = {}
        for i, r in enumerate(GEO_ROLES):
            gv[r] = tk.BooleanVar(value=r in cur)
            ttk.Checkbutton(f, text=LAYER_ROLE_KO[r], variable=gv[r],
                            command=lambda: other.set("")).grid(row=1 + i // 3, column=i % 3, sticky="w", padx=4)
        ttk.Separator(f).grid(row=4, column=0, columnspan=3, sticky="ew", pady=6)
        ttk.Label(f, text="그 외 (하나만)", font=TH.FONT_B).grid(row=5, column=0, sticky="w")
        other = tk.StringVar(value=cur[0] if len(cur) == 1 and cur[0] not in GEO_ROLES else "")
        others = [r for r in LAYER_ROLES if r not in GEO_ROLES]
        for i, r in enumerate(others):
            ttk.Radiobutton(f, text=LAYER_ROLE_KO[r], value=r, variable=other,
                            command=lambda: [v.set(False) for v in gv.values()]).grid(
                row=6 + i // 3, column=i % 3, sticky="w", padx=4)

        def ok():
            geo = [r for r in GEO_ROLES if gv[r].get()]
            role = "+".join(geo) if geo else (other.get() or "ignore")
            for iid in rows:
                self.roles[iid] = (role, "수정")
            w.destroy()
            self._fill()
        b = ttk.Frame(f)
        b.grid(row=9, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(b, text="취소", command=w.destroy).pack(side="right")
        ttk.Button(b, text="적용", style="Accent.TButton", command=ok).pack(side="right", padx=6)
        w.grab_set()

    def _reclassify(self):
        self.destroy()
        self.on_reclassify()

    def _ok(self):
        if not any(r for r, _s in self.roles.values()):
            messagebox.showinfo("레이어", "아직 역할이 없습니다 — 🔍 분석을 누르거나 역할 칸에서 지정하세요.", parent=self)
            return
        roles = {k: (v[0] or "ignore") for k, v in self.roles.items()}
        edited = {k: v[0] for k, v in self.roles.items() if v[1] == "수정"}
        self.destroy()
        self.on_ok(roles, edited)


# ============================================================================
class CoordDialog(tk.Toplevel):
    def __init__(self, master, cs: CoordSystem, on_ok, on_pick, auto_rot):
        super().__init__(master)
        self.title("좌표계 (X, Y 축 정의)")
        self.transient(master)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=10)
        f.pack()
        self.vx = tk.StringVar(value=f"{cs.x0:.1f}")
        self.vy = tk.StringVar(value=f"{cs.y0:.1f}")
        self.vr = tk.StringVar(value=f"{cs.rot:.4f}")
        for r, (lab, var) in enumerate((("원점 X", self.vx), ("원점 Y", self.vy), ("X축 회전각(°)", self.vr))):
            ttk.Label(f, text=lab).grid(row=r, column=0, sticky="w", pady=2)
            ttk.Entry(f, textvariable=var, width=18).grid(row=r, column=1, pady=2)
        ttk.Button(f, text="기둥/점 클릭으로 원점 지정", command=lambda: (self.destroy(), on_pick())).grid(
            row=0, column=2, rowspan=2, padx=6)
        ttk.Button(f, text="도면 주방향 자동", command=lambda: self.vr.set(f"{auto_rot():.4f}")).grid(
            row=2, column=2, padx=6)
        ttk.Label(f, text="국부좌표: 원점 기준, X축을 회전각만큼 돌린 축.\n(전역 DXF 좌표는 항상 함께 표시됩니다)",
                  foreground="#666").grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        b = ttk.Frame(f)
        b.grid(row=4, column=0, columnspan=3, pady=(8, 0), sticky="e")
        ttk.Button(b, text="초기화", command=lambda: (self.vx.set("0"), self.vy.set("0"), self.vr.set("0"))).pack(
            side="left")
        ttk.Button(b, text="확인", command=self._ok).pack(side="left", padx=4)
        self.on_ok = on_ok

    def _ok(self):
        try:
            cs = CoordSystem(float(self.vx.get()), float(self.vy.get()), float(self.vr.get()))
        except ValueError:
            messagebox.showerror("좌표계", "숫자를 입력하세요.", parent=self)
            return
        self.destroy()
        self.on_ok(cs)


# ============================================================================
class DbDialog(tk.Toplevel):
    """도면 LIST — saved analyses grouped by project (건물/과업), ordered by sheet order."""

    def __init__(self, master, on_open, db_path=None, project=None):
        super().__init__(master)
        self.title("도면 LIST (저장된 분석)")
        self.geometry("900x440")
        self.transient(master)
        self.on_open = on_open
        self.db_path = db_path or db.DB_PATH
        top = ttk.Frame(self, padding=(6, 4))
        top.pack(fill="x")
        ttk.Label(top, text="프로젝트").pack(side="left")
        self.proj = tk.StringVar(value=project if project is not None else "(전체)")
        self.pcb = ttk.Combobox(top, textvariable=self.proj, state="readonly", width=30)
        self.pcb.pack(side="left", padx=4)
        self.pcb.bind("<<ComboboxSelected>>", lambda e: self._fill())
        ttk.Label(top, text=f"DB: {self.db_path}", foreground="#666").pack(side="right")
        frm = ttk.Frame(self)
        frm.pack(fill="both", expand=True, padx=6)
        cols = ("proj", "seq", "name", "file", "cnt", "date")
        self.tv = ttk.Treeview(frm, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("proj", "프로젝트", 150), ("seq", "순서", 45), ("name", "도면(층)", 150),
                        ("file", "DXF 파일", 220), ("cnt", "기둥/거더/보/벽", 120), ("date", "수정일", 140)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="center" if c == "seq" else "w")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(side="left", fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self._open())
        b = ttk.Frame(self, padding=6)
        b.pack(fill="x")
        ttk.Button(b, text="열기", command=self._open).pack(side="left")
        ttk.Button(b, text="도면명 변경", command=self._rename).pack(side="left", padx=4)
        ttk.Button(b, text="▲", width=3, command=lambda: self._move(-1)).pack(side="left")
        ttk.Button(b, text="▼", width=3, command=lambda: self._move(1)).pack(side="left", padx=2)
        ttk.Button(b, text="삭제", command=self._delete).pack(side="left", padx=8)
        ttk.Button(b, text="닫기", command=self.destroy).pack(side="right")
        self._fill()
        self.grab_set()

    def _fill(self):
        self.pcb["values"] = ["(전체)"] + db.projects(self.db_path)
        self.tv.delete(*self.tv.get_children())
        pj = self.proj.get()
        for (aid, name, path, upd, nc, ng, nb, nw, proj, seq) in db.list_analyses(self.db_path):
            if pj != "(전체)" and (proj or "") != pj:
                continue
            self.tv.insert("", "end", iid=str(aid), values=(proj or "", seq or "", name, os.path.basename(path or ""),
                                                            f"{nc}/{ng}/{nb}/{nw}", (upd or "").replace("T", " ")))

    def _sel(self):
        s = self.tv.selection()
        return int(s[0]) if s else None

    def _open(self):
        aid = self._sel()
        if aid is None:
            return
        self.destroy()
        self.on_open(aid)

    def _rename(self):
        aid = self._sel()
        if aid is None:
            return
        old = self.tv.item(str(aid), "values")[2]
        new = simpledialog.askstring("도면명 변경", "도면(층) 이름:", initialvalue=old, parent=self)
        if new:
            db.rename(aid, new.strip(), self.db_path)
            self._fill()

    def _move(self, d):
        aid = self._sel()
        if aid is None:
            return
        name, proj, seq = db.meta(aid, self.db_path)
        sheets = db.project_sheets(proj or "", self.db_path)
        ids = [i for i, _ in sheets]
        k = ids.index(aid)
        j = k + d
        if not (0 <= j < len(ids)):
            return
        ids[k], ids[j] = ids[j], ids[k]
        db.reorder(ids, self.db_path)
        self._fill()
        self.tv.selection_set(str(aid))

    def _delete(self):
        aid = self._sel()
        if aid is None:
            return
        name = self.tv.item(str(aid), "values")[2]
        if messagebox.askyesno("삭제", f"'{name}' 분석을 DB에서 삭제할까요?", parent=self):
            db.delete(aid, self.db_path)
            self._fill()


class SaveDialog(tk.Toplevel):
    """DB 저장 — 프로젝트(건물) + 도면(층) 이름."""

    def __init__(self, master, project, name, on_ok):
        super().__init__(master)
        self.title("DB 저장")
        self.transient(master)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=12)
        f.pack()
        ttk.Label(f, text="프로젝트(건물·과업)").grid(row=0, column=0, sticky="w", pady=2)
        self.p = tk.StringVar(value=project)
        cb = ttk.Combobox(f, textvariable=self.p, values=db.projects(), width=28)
        cb.grid(row=0, column=1, pady=2)
        ttk.Label(f, text="도면(층) 이름").grid(row=1, column=0, sticky="w", pady=2)
        self.n = tk.StringVar(value=name)
        e = ttk.Entry(f, textvariable=self.n, width=30)
        e.grid(row=1, column=1, pady=2)
        ttk.Label(f, text="같은 프로젝트의 도면은 Works › Stories 에서 층별로 열 수 있습니다.", foreground="#666",
                  font=FONT).grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        b = ttk.Frame(f)
        b.grid(row=3, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(b, text="저장", command=self._ok).pack(side="left")
        self.on_ok = on_ok
        e.focus_set()
        self.bind("<Return>", lambda ev: self._ok())
        self.grab_set()

    def _ok(self):
        if not self.n.get().strip():
            return
        p, n = self.p.get().strip(), self.n.get().strip()
        self.destroy()
        self.on_ok(p, n)


# ============================================================================
class ReviewDialog(tk.Toplevel):
    """AI/규칙 검토 제안 목록 — 체크한 항목만 적용."""

    def __init__(self, master, cands, on_apply, on_focus):
        from cad_analysis.recog import review as RV
        super().__init__(master)
        self.title("AI 2차 검토 결과")
        self.geometry("1120x520")
        self.transient(master)
        self.cands = {c["id"]: c for c in cands}
        self.on_apply, self.on_focus = on_apply, on_focus
        n_ai = sum(1 for c in cands if c["source"] == "AI")
        n_lay = sum(1 for c in cands if c["type"] == "layer" and c["action"] != "keep")
        ttk.Label(self, padding=(6, 6, 6, 0), font=FONT, text=(
            f"검토 {len(cands)}건 (AI 판단 {n_ai}, 규칙 판단 {len(cands) - n_ai}). 변경 제안은 기본 체크되어 있습니다. "
            "행 클릭 = 도면에서 위치 보기, ☑ 칸 클릭 = 적용 여부 전환.")).pack(fill="x")
        if n_lay:
            ttk.Label(self, padding=(6, 0, 6, 4), font=FONT, foreground="#b45309", text=(
                "레이어 역할 변경을 적용하면 바뀐 레이어로 1차 분석을 다시 하고, 부재 검토(절점·기둥)를 새 결과로 "
                "다시 보여줍니다.")).pack(fill="x")
        frm = ttk.Frame(self)
        frm.pack(fill="both", expand=True, padx=6)
        cols = ("chk", "type", "member", "act", "src", "reason", "info")
        self.tv = ttk.Treeview(frm, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("chk", "적용", 46), ("type", "유형", 110), ("member", "대상", 200), ("act", "제안", 170),
                        ("src", "판정", 50), ("reason", "근거", 280), ("info", "수치", 340)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, anchor="center" if c in ("chk", "src") else "w")
        sb = ttk.Scrollbar(frm, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("keep", foreground="#888")
        self.tv.tag_configure("layer", background=TH.NOTE_BG)
        self.chk = {}
        prio = {"layer": 0, "add_col": 1, "joint": 2, "col_wall": 3}
        self.order = sorted(cands, key=lambda c: (c["action"] == "keep", prio.get(c["type"], 9), c["id"]))
        for c in self.order:
            self.chk[c["id"]] = c["action"] != "keep" and not c.get("weak")
        self.RV = RV
        self.show_keep = tk.BooleanVar(value=False)
        self._fill()
        self.tv.bind("<ButtonRelease-1>", self._click)
        b = ttk.Frame(self, padding=6)
        b.pack(fill="x")
        n_keep = sum(1 for c in cands if c["action"] == "keep")
        ttk.Checkbutton(b, text=f"'유지' 판정도 보기 ({n_keep}건)", variable=self.show_keep,
                        command=self._fill).pack(side="left", padx=(0, 10))
        ttk.Button(b, text="변경 제안 모두 선택", command=lambda: self._all(True)).pack(side="left")
        ttk.Button(b, text="모두 해제", command=lambda: self._all(False)).pack(side="left", padx=4)
        ttk.Button(b, text="닫기", command=self.destroy).pack(side="right")
        ttk.Button(b, text="체크한 항목 적용 ▶", command=self._apply).pack(side="right", padx=6)

    def _fill(self):
        RV = self.RV
        self.tv.delete(*self.tv.get_children())
        for c in self.order:
            if c["action"] == "keep" and not self.show_keep.get():
                continue
            mem, act, info = RV.describe(c)
            tags = ("keep",) if c["action"] == "keep" else (("layer",) if c["type"] == "layer" else ())
            self.tv.insert("", "end", iid=c["id"], tags=tags,
                           values=("☑" if self.chk[c["id"]] else "☐", RV.TYPE_KO[c["type"]], mem,
                                   act, c["source"], c["reason"], info))

    def _set(self, iid, v):
        c = self.cands[iid]
        if c["action"] == "keep":
            v = False
        self.chk[iid] = v
        if self.tv.exists(iid):
            self.tv.set(iid, "chk", "☑" if v else "☐")

    def _all(self, v):
        for iid in self.chk:
            self._set(iid, v)

    def _click(self, e):
        iid = self.tv.identify_row(e.y)
        if not iid:
            return
        if self.tv.identify_column(e.x) == "#1":
            self._set(iid, not self.chk[iid])
        self.on_focus(self.cands[iid])

    def _apply(self):
        sel = [self.cands[i] for i, v in self.chk.items() if v]
        if not sel:
            return
        self.destroy()
        self.on_apply(sel)


# ============================================================================
class TextWindow(tk.Toplevel):
    def __init__(self, master, title, text, size="760x620"):
        super().__init__(master)
        self.title(title)
        self.geometry(size)
        self.transient(master)
        t = tk.Text(self, wrap="word", font=(TH.FAM, 10), padx=12, pady=10)
        sb = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        t.insert("1.0", text)
        t.config(state="disabled")


# ============================================================================
class AboutDialog(tk.Toplevel):
    """정보 — 제품명·버전·경로·오픈소스 고지."""
    NOTICES = (("ezdxf", "MIT"), ("Pillow", "MIT-CMU"), ("tkinterdnd2", "MIT"), ("sql.js", "MIT"),
               ("Capacitor", "MIT"), ("LibreDWG / ODA File Converter", "DWG 변환 시 사용자 설치 프로그램 사용"))

    def __init__(self, master, rows=()):
        from cad_analysis import __version__
        super().__init__(master)
        self.title(f"{TH.APP_NAME} 정보")
        self.configure(bg=TH.PANEL)
        self.transient(master)
        self.resizable(False, False)
        hd = tk.Frame(self, bg=TH.NAVY, padx=22, pady=16)
        hd.pack(fill="x")
        logo = TH.image("icon_64.png")
        if logo is not None:
            tk.Label(hd, image=logo, bg=TH.NAVY).pack(side="left", padx=(0, 14))
        tt = tk.Frame(hd, bg=TH.NAVY)
        tt.pack(side="left")
        tk.Label(tt, text=f"{TH.APP_NAME} {TH.APP_SUB}", bg=TH.NAVY, fg="white", font=TH.FONT_XL).pack(anchor="w")
        tk.Label(tt, text=f"버전 {__version__}", bg=TH.NAVY, fg=TH.TOP_HI, font=TH.FONT_B).pack(anchor="w")
        body = tk.Frame(self, bg=TH.PANEL, padx=22, pady=14)
        body.pack(fill="both")
        tk.Label(body, bg=TH.PANEL, fg=TH.INK, font=TH.FONT_M, justify="left", text=(
            "구조·건축 평면도(DXF/DWG)에서 기둥·거더·보·벽을 찾아 중심선과 절점으로 정리하고,\n"
            "일람표·부재리스트, 층별 검토, 3D 모델과 현장조사(BDOI Manager)를 지원합니다.\n"
            "좌표·길이·크기는 도면 형상에서 직접 계산하며, AI(Ollama)는 레이어·부재명 해석과 검토에만 씁니다.")
                 ).pack(anchor="w")
        tk.Label(body, bg=TH.PANEL, fg=TH.WARN, font=TH.FONT_S, justify="left", text=(
            "간이 검토 결과는 현장 판단을 돕는 참고값이며 구조설계 검토를 대신하지 않습니다.")).pack(anchor="w", pady=(6, 0))
        if rows:
            g = tk.Frame(body, bg=TH.PANEL)
            g.pack(anchor="w", pady=(12, 0))
            for i, (k, v) in enumerate(rows):
                tk.Label(g, text=k, bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT).grid(row=i, column=0, sticky="w", padx=(0, 12))
                tk.Label(g, text=v, bg=TH.PANEL, fg=TH.INK, font=TH.FONT).grid(row=i, column=1, sticky="w")
        tk.Label(body, text="오픈소스 구성요소", bg=TH.PANEL, fg=TH.NAVY, font=TH.FONT_B).pack(anchor="w", pady=(14, 2))
        tk.Label(body, bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT_S, justify="left",
                 text="\n".join(f"· {n} — {lic}" for n, lic in self.NOTICES)).pack(anchor="w")
        bf = tk.Frame(self, bg=TH.PANEL, padx=22, pady=12)
        bf.pack(fill="x")
        tk.Label(bf, text=TH.COPYRIGHT, bg=TH.PANEL, fg=TH.NAVY_L, font=TH.FONT_S).pack(side="left")
        ttk.Button(bf, text="닫기", style="Navy.TButton", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())


# ============================================================================
class NewSheetDialog(tk.Toplevel):
    """DXF 없이 도면 만들기 — 빈 도면 / 사진·이미지 배경 / 종이 도면 사진 인식.
    recognize=False: 부재 인식 빼고 (BDOI) · fixed=(이름,): 프로젝트·이름을 묻지 않음"""
    PAPERS = ("A0", "A1", "A2", "A3", "A4")
    SCALES = ("50", "100", "150", "200", "300", "500")

    def __init__(self, master, project, on_ok, mode="blank", path="", recognize=True, fixed=None):
        super().__init__(master)
        self.title("새 도면 (DXF 없이)")
        self.transient(master)
        self.resizable(False, False)
        self.configure(bg=TH.PANEL)
        self.on_ok = on_ok
        f = ttk.Frame(self, padding=16, style="Card.TFrame")
        f.pack(fill="both")
        r = 0
        self.p = tk.StringVar(value=project)
        self.n = tk.StringVar(value=fixed or "1F")
        self.fixed = fixed
        if fixed:
            ttk.Label(f, text=fixed, style="Card.TLabel", font=TH.FONT_B).grid(row=r, column=0, columnspan=2, sticky="w", pady=3)
        else:
            ttk.Label(f, text="프로젝트(건물·과업)", style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=3)
            ttk.Combobox(f, textvariable=self.p, values=db.projects(), width=30).grid(row=r, column=1, sticky="w")
            r += 1
            ttk.Label(f, text="도면(층) 이름", style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(f, textvariable=self.n, width=32).grid(row=r, column=1, sticky="w")
        r += 1
        ttk.Separator(f).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10)
        r += 1
        self.mode = tk.StringVar(value=mode)
        modes = (("blank", "빈 도면 (격자)", "도면이 전혀 없을 때 — 1 m 격자"),
                 ("photo", "사진·이미지·PDF를 배경으로", "도면 사진/스캔/캡처/PDF를 바탕으로 깔기"),
                 ("recognize", "도면 사진·PDF → 부재 인식", "기둥·보·벽과 부재명(G1, C1 …)을 찾아 후보로 만듦 "
                                                          "(CAD에서 만든 PDF는 글자를 그대로 읽음)"))
        for k, t, d in modes if recognize else modes[:2]:
            ttk.Radiobutton(f, text=t, value=k, variable=self.mode, command=self._mode).grid(
                row=r, column=0, columnspan=2, sticky="w")
            ttk.Label(f, text="     " + d, foreground=TH.MUTED, font=TH.FONT_S, style="Card.TLabel").grid(
                row=r + 1, column=0, columnspan=2, sticky="w")
            r += 2
        ttk.Separator(f).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10)
        r += 1
        # blank size
        self.fb = ttk.Frame(f, style="Card.TFrame")
        self.fb.grid(row=r, column=0, columnspan=2, sticky="w")
        ttk.Label(self.fb, text="크기  가로", style="Card.TLabel").pack(side="left")
        self.bw = tk.StringVar(value="30")
        ttk.Entry(self.fb, textvariable=self.bw, width=6).pack(side="left", padx=4)
        ttk.Label(self.fb, text="m   세로", style="Card.TLabel").pack(side="left")
        self.bh = tk.StringVar(value="20")
        ttk.Entry(self.fb, textvariable=self.bh, width=6).pack(side="left", padx=4)
        ttk.Label(self.fb, text="m", style="Card.TLabel").pack(side="left")
        # photo
        self.fp = ttk.Frame(f, style="Card.TFrame")
        self.fp.grid(row=r + 1, column=0, columnspan=2, sticky="w")
        pr = ttk.Frame(self.fp, style="Card.TFrame")
        pr.pack(fill="x")
        self.path = tk.StringVar(value=path)
        ttk.Entry(pr, textvariable=self.path, width=36).pack(side="left")
        ttk.Button(pr, text="사진·PDF 선택…", command=self._pick).pack(side="left", padx=6)
        self.pdf_row = ttk.Frame(self.fp, style="Card.TFrame")
        ttk.Label(self.pdf_row, text="PDF 쪽", style="Card.TLabel").pack(side="left")
        self.page = tk.StringVar(value="1")
        self.page_sp = ttk.Spinbox(self.pdf_row, from_=1, to=1, textvariable=self.page, width=5, command=self._pdf_page)
        self.page_sp.pack(side="left", padx=4)
        self.page_sp.bind("<FocusOut>", lambda e: self._pdf_page())
        self.pdf_info = ttk.Label(self.pdf_row, text="", foreground=TH.NAVY_L, style="Card.TLabel")
        self.pdf_info.pack(side="left", padx=6)
        self._pdf_sizes = []
        sr = ttk.Frame(self.fp, style="Card.TFrame")
        sr.pack(fill="x", pady=(8, 0))
        self.sr = sr
        ttk.Label(sr, text="용지", style="Card.TLabel").pack(side="left")
        self.paper = tk.StringVar(value="A3")
        self.paper_cb = ttk.Combobox(sr, textvariable=self.paper, values=self.PAPERS, width=5, state="readonly")
        self.paper_cb.pack(side="left", padx=4)
        ttk.Label(sr, text="  축척 1 /", style="Card.TLabel").pack(side="left")
        self.scale = tk.StringVar(value="200")
        ttk.Combobox(sr, textvariable=self.scale, values=self.SCALES, width=6).pack(side="left", padx=4)
        self.warp = tk.BooleanVar(value=True)
        self.warp_cb = ttk.Checkbutton(self.fp, text="용지 모서리 맞춰 반듯하게 펴기 (비스듬히 찍은 사진)", variable=self.warp)
        self.warp_cb.pack(anchor="w", pady=(6, 0))
        ttk.Label(self.fp, text="축척을 모르면 그대로 두고, 나중에 📏 축척 맞추기로 아는 길이 두 점을 찍어 맞추세요.",
                  foreground=TH.MUTED, font=TH.FONT_S, style="Card.TLabel", wraplength=420).pack(anchor="w", pady=(4, 0))
        b = ttk.Frame(f, style="Card.TFrame")
        b.grid(row=r + 2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(b, text="만들기", style="Accent.TButton", command=self._ok).pack(side="left")
        self._mode()
        if path:
            self._is_pdf()
        self.bind("<Return>", lambda e: self._ok())
        self.grab_set()

    def _mode(self):
        if self.mode.get() == "blank":
            self.fp.grid_remove(); self.fb.grid()
        else:
            self.fb.grid_remove(); self.fp.grid()

    def _pick(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self, title="도면 사진·이미지·PDF",
                                       filetypes=[("사진·PDF", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.heic *.pdf"),
                                                  ("PDF", "*.pdf"), ("이미지", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.heic"),
                                                  ("모든 파일", "*.*")])
        if p:
            self.path.set(p)
            self._is_pdf()
            if not self.fixed and (not self.n.get().strip() or self.n.get() == "1F"):
                self.n.set(os.path.splitext(os.path.basename(p))[0][:30])

    def _is_pdf(self):
        """PDF 를 고르면 쪽 선택 · 용지 크기 자동 · 영역 지정은 선택 사항."""
        pdf = self.path.get().lower().endswith(".pdf")
        if pdf:
            from cad_analysis.recog import pdf_plan as PD
            ok, why = PD.available()
            if not ok:
                messagebox.showerror("PDF 도면", why, parent=self)
                self.path.set("")
                pdf = False
            else:
                try:
                    self._pdf_sizes = PD.page_sizes(self.path.get())
                except Exception as e:      # noqa: BLE001
                    messagebox.showerror("PDF 도면", f"PDF를 열 수 없습니다.\n{e}", parent=self)
                    self.path.set("")
                    pdf = False
        if pdf:
            self.page_sp.config(to=max(1, len(self._pdf_sizes)))
            self.page.set("1")
            self.pdf_row.pack(fill="x", pady=(6, 0), after=self.fp.winfo_children()[0])
            self.paper_cb.config(state="disabled")
            self.warp.set(False)
            self.warp_cb.config(text="영역 지정 (부재 인식할 골조 범위만 고르기 — 스캔 PDF 권장)")
            self._pdf_page()
        else:
            self._pdf_sizes = []
            self.pdf_row.pack_forget()
            self.paper_cb.config(state="readonly")
            self.warp_cb.config(text="용지 모서리 맞춰 반듯하게 펴기 (비스듬히 찍은 사진)")

    def _pdf_page(self):
        if not self._pdf_sizes:
            return
        try:
            i = min(max(int(self.page.get()), 1), len(self._pdf_sizes)) - 1
        except ValueError:
            i = 0
        from cad_analysis.recog import pdf_plan as PD
        w, h = self._pdf_sizes[i]
        self.pdf_info.config(text=f"/ {len(self._pdf_sizes)}쪽 · 용지 {PD.paper_name(w, h)} (PDF에서 자동)")

    def _ok(self):
        name = self.n.get().strip()
        if not name:
            messagebox.showwarning("새 조사 도면", "도면(층) 이름을 입력하세요.", parent=self)
            return
        out = {"project": self.p.get().strip(), "name": name, "mode": self.mode.get()}
        try:
            if out["mode"] == "blank":
                out["w"], out["h"] = float(self.bw.get()), float(self.bh.get())
                if not (1 <= out["w"] <= 2000 and 1 <= out["h"] <= 2000):
                    raise ValueError
            else:
                if not os.path.exists(self.path.get()):
                    messagebox.showwarning("새 조사 도면", "사진 파일을 선택하세요.", parent=self)
                    return
                out["path"] = self.path.get()
                out["paper"] = self.paper.get()
                out["scale"] = float(self.scale.get())
                out["warp"] = self.warp.get()
                if self._pdf_sizes:
                    out["pdf"] = True
                    out["page"] = min(max(int(self.page.get() or 1), 1), len(self._pdf_sizes)) - 1
        except ValueError:
            messagebox.showwarning("새 조사 도면", "크기·축척은 숫자로 입력하세요.", parent=self)
            return
        self.destroy()
        self.on_ok(out)


# ============================================================================
class CornerDialog(tk.Toplevel):
    """사진에서 용지 네 모서리 맞추기 (자동으로 찾은 점을 끌어서 조정)."""

    def __init__(self, master, pil_img, corners, on_ok):
        super().__init__(master)
        self.title("영역 맞추기 — 네 점을 끌어 용지 또는 골조 범위 모서리에 놓으세요")
        self.transient(master)
        self.configure(bg=TH.SURFACE)
        self.on_ok = on_ok
        from PIL import ImageTk
        W0, H0 = pil_img.size
        sw, sh = self.winfo_screenwidth() - 160, self.winfo_screenheight() - 220
        self.k = min(sw / W0, sh / H0, 1.0)
        im = pil_img.resize((max(1, int(W0 * self.k)), max(1, int(H0 * self.k))))
        self.photo = ImageTk.PhotoImage(im)
        self.cv = tk.Canvas(self, width=im.size[0], height=im.size[1], highlightthickness=0, bg="#333")
        self.cv.pack(padx=8, pady=8)
        self.cv.create_image(0, 0, image=self.photo, anchor="nw")
        self.pts = [[x * self.k, y * self.k] for x, y in corners]
        self.drag = None
        self.cv.bind("<Button-1>", self._down)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        b = ttk.Frame(self)
        b.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Label(b, text="주황 점 = 모서리(왼쪽 위부터). 부재 인식은 네 점을 기둥·보가 있는 골조 범위에 맞추면 "
                          "테두리·치수선이 빠져 훨씬 정확합니다. (축척은 용지 크기 기준으로 계산)",
                  wraplength=900, justify="left").pack(side="left")
        ttk.Button(b, text="확인", style="Accent.TButton", command=self._ok).pack(side="right")
        ttk.Button(b, text="사진 전체", command=self._full).pack(side="right", padx=6)
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right")
        self._W, self._H = im.size
        self._draw()
        self.grab_set()

    def _draw(self):
        self.cv.delete("ov")
        flat = [c for p in self.pts for c in p]
        self.cv.create_polygon(*flat, outline=TH.DRAW_SEL, fill="", width=3, tags="ov")
        for i, (x, y) in enumerate(self.pts):
            self.cv.create_oval(x - 9, y - 9, x + 9, y + 9, fill=TH.DRAW_SEL, outline="white", width=2, tags="ov")
            self.cv.create_text(x + 14, y - 12, text="①②③④"[i], fill=TH.DRAW_SEL, font=TH.FONT_L, tags="ov")

    def _down(self, e):
        d = [(abs(e.x - x) + abs(e.y - y), i) for i, (x, y) in enumerate(self.pts)]
        dist, i = min(d)
        self.drag = i if dist < 40 else None

    def _move(self, e):
        if self.drag is None:
            return
        self.pts[self.drag] = [min(max(e.x, 0), self._W), min(max(e.y, 0), self._H)]
        self._draw()

    def _full(self):
        self.pts = [[0, 0], [self._W, 0], [self._W, self._H], [0, self._H]]
        self._draw()

    def _ok(self):
        pts = [(x / self.k, y / self.k) for x, y in self.pts]
        self.destroy()
        self.on_ok(pts)
