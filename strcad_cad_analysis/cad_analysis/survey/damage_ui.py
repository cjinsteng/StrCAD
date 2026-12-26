"""손상물량표 · 현황조사 사진첩 창 — BDOI Manager 만 씀 (survey/bdoi_app.py). 파일 만들기는 survey/report_out.py"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common import settings as S

FONT = TH.FONT
FONT_B = TH.FONT_B


class DamageMixin:
    def damage_report(self):
        """조사 내용 → 손상물량표(엑셀, 회사 양식) · 현황조사 사진첩(한글, 한 쪽 6칸).
        왼쪽: 넣을 조사 용도(전차검토 따로) · 넣을 범위(도면 → 오른쪽으로 옮겨 [보기]) · 추출 방식
        오른쪽: 목록(용도 칸 · 여러 줄 고르기 Ctrl/Shift · Sorting · ↑↓ 순서) — 목록 순서 그대로 엑셀·사진첩에"""
        from cad_analysis.survey import report_out as RO
        import re as _re
        if not self.res:
            messagebox.showinfo("손상물량표·사진첩", "도면을 먼저 여세요.", parent=self.root)
            return
        w = tk.Toplevel(self.root)
        w.title("손상물량표 · 현황조사 사진첩")
        w.geometry("1360x800")
        w.minsize(1060, 600)
        w.transient(self.root)
        pw = ttk.PanedWindow(w, orient="horizontal")
        pw.pack(fill="both", expand=True)
        f = ttk.Frame(pw, padding=12)
        right = ttk.Frame(pw, padding=(6, 12, 12, 12))
        pw.add(f, weight=0)
        pw.add(right, weight=1)
        foot = ttk.Frame(f)                                     # [만들기] 는 창이 낮아도 늘 보이게 맨 아래 고정
        foot.pack(side="bottom", fill="x")
        ON, OFF = (TH.SEL_BG, TH.SEL_INK), (TH.CHIP, TH.INK)

        def tbtn(parent, text, var, cmd=None, width=10):
            b = tk.Label(parent, text=text, width=width, pady=5, cursor="hand2", font=TH.FONT_B)

            def paint():
                bg, fg = ON if var.get() else OFF
                b.config(bg=bg, fg=fg)

            def click(_e=None):
                var.set(not var.get())
                paint()
                if cmd:
                    cmd()
            b.bind("<Button-1>", click)
            paint()
            return b
        # ---- 넣을 조사 용도 (전차검토 = 전차보고서 손상 다시 조사한 것, 균열검토와 따로)
        ttk.Label(f, text="넣을 조사 용도", font=(TH.FAM, 10, "bold")).pack(anchor="w")
        pf = ttk.Frame(f)
        pf.pack(fill="x", pady=(2, 8))
        pvars = {}
        names = list(self.P) + [RO.PREV_PURPOSE]
        for k, name in enumerate(names):
            v = tk.BooleanVar(value=name in ("균열검토", "기타", RO.PREV_PURPOSE) + RO.XL_SKIP or self.P.get(name, {}).get("crack", False))
            pvars[name] = v
            tbtn(pf, name, v, lambda: reload(), width=9).grid(row=k // 3, column=k % 3, padx=2, pady=2, sticky="ew")
        # ---- 넣을 범위 : 도면 목록 → (→) → 넣을 도면 → [보기]
        ttk.Label(f, text="넣을 범위", font=(TH.FAM, 10, "bold")).pack(anchor="w", pady=(4, 0))
        rf = ttk.Frame(f)
        rf.pack(fill="x", pady=(2, 4))
        sheets = list(db.project_sheets(self.project)) if self.project else []
        if not sheets or not any(a == self.db_id for a, _n in sheets):
            sheets = [(self.db_id, self.db_name or "도면")] + sheets
        name_of = dict(sheets)
        par_of = db.dev_parents(self.project) if self.project else {}     # (v2.114) 전개도는 평면도에 합침 — 목록에는 평면도만
        devs = {}
        for a, _n in sheets:
            if a in par_of:
                devs.setdefault(par_of[a], []).append(a)
        used = {}                                                          # 이름이 같은 도면 = 1F, 1F(2) … (사진 이름과 같게)
        for a, n in sheets:
            if a not in par_of:
                used.setdefault(n, []).append(a)
        sheets = [(a, n if used[n][0] == a else f"{n}({used[n].index(a) + 1})") for a, n in sheets if a not in par_of]
        label = {a: n + (f"  + 전개도 {len(devs[a])}" if a in devs else "") for a, n in sheets}
        lb_l = tk.Listbox(rf, selectmode="extended", height=6, width=18, exportselection=False, font=TH.FONT)
        lb_r = tk.Listbox(rf, selectmode="extended", height=6, width=18, exportselection=False, font=TH.FONT)
        mid = ttk.Frame(rf)
        lb_l.grid(row=0, column=0, sticky="nsew")
        mid.grid(row=0, column=1, padx=6)
        lb_r.grid(row=0, column=2, sticky="nsew")
        chosen = [par_of.get(self.db_id, self.db_id)]                                   # 처음 = 지금 도면

        def fill_lists():
            lb_l.delete(0, "end")
            lb_r.delete(0, "end")
            for aid, nm in sheets:
                if aid not in chosen:
                    lb_l.insert("end", label[aid])
            for aid in chosen:
                lb_r.insert("end", label.get(aid, "도면"))

        def move(to_right):
            src, lst = (lb_l, [a for a, _n in sheets if a not in chosen]) if to_right else (lb_r, list(chosen))
            pick = [lst[i] for i in src.curselection()]
            if to_right:
                chosen.extend(a for a in pick if a not in chosen)
                chosen.sort(key=lambda a: [x for x, _n in sheets].index(a))
            else:
                for a in pick:
                    chosen.remove(a)
            fill_lists()
        ttk.Button(mid, text="→", width=3, command=lambda: move(True)).pack(pady=2)
        ttk.Button(mid, text="←", width=3, command=lambda: move(False)).pack(pady=2)
        ttk.Button(mid, text="⇉", width=3, command=lambda: (chosen.clear(), chosen.extend(a for a, _n in sheets), fill_lists())).pack(pady=(8, 2))
        lb_l.bind("<Double-1>", lambda e: move(True))
        lb_r.bind("<Double-1>", lambda e: move(False))
        fill_lists()
        bv = ttk.Frame(f)
        bv.pack(fill="x")
        ttk.Button(bv, text="보기", style="Accent.TButton", command=lambda: reload()).pack(side="right")
        ttk.Label(bv, text="왼쪽에서 고르고(Ctrl·Shift) → 로 옮긴 뒤 [보기]", foreground="#666", font=(TH.FAM, 8)).pack(side="left")
        ttk.Separator(f).pack(fill="x", pady=8)
        # ---- 추출 방식
        ttk.Label(f, text="추출 방식", font=(TH.FAM, 10, "bold")).pack(anchor="w")
        do_x, do_h = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        tbtn(f, "손상물량표(엑셀) 뽑기", do_x, width=24).pack(anchor="w", pady=(4, 2))
        tf = ttk.Frame(f)
        tf.pack(fill="x", padx=(4, 0), pady=(0, 2))
        tpl = tk.StringVar(value=self.cfg.get("damage_xlsx_template") or "")
        ttk.Label(tf, text="양식", foreground="#666").pack(side="left")
        ttk.Entry(tf, textvariable=tpl, width=24).pack(side="left", padx=4, fill="x", expand=True)
        ttk.Button(tf, text="…", width=3, command=lambda: tpl.set(filedialog.askopenfilename(
            parent=w, filetypes=[("엑셀", "*.xlsx")]) or tpl.get())).pack(side="left")
        tbtn(f, "현황조사 사진첩(한글) 뽑기", do_h, width=24).pack(anchor="w", pady=(6, 2))
        ttk.Label(f, text="  한 쪽 6칸 · 외부전경 → 내부전경 → 손상현황 → 장비조사 순서", foreground="#666", font=(TH.FAM, 8)).pack(anchor="w")
        hf = ttk.Frame(f)
        hf.pack(fill="x", pady=2)
        task = (getattr(self, "bd_task", None) or {}).get("name") if isinstance(getattr(self, "bd_task", None), dict) else None
        title = tk.StringVar(value=task or self.cfg.get("album_title") or f"{self.project or ''} 정밀안전진단 용역".strip())
        header = tk.StringVar(value=self.cfg.get("album_header") or "현황조사 사진첩")
        old = {"damage": self.cfg.get("album_section")} | (self.cfg.get("album_sections") or {})      # (v2.114) 구분 = 4가지 따로
        sects = {k: tk.StringVar(value=old.get(k) or t) for k, t in RO.SECTIONS}
        bld = RO.building_name((getattr(self, "bd_proj", None) or {}).get("name") or self.project, task)      # 건물명 (과업명 뺌)
        nophoto = tk.BooleanVar(value=False)
        for i, (lab, var) in enumerate((("제목(●)", title), ("머리말", header))):
            ttk.Label(hf, text=lab).grid(row=i, column=0, sticky="w", pady=1)
            ttk.Entry(hf, textvariable=var, width=30).grid(row=i, column=1, sticky="ew", pady=1)
        sf = ttk.Frame(hf)
        ttk.Label(hf, text="구 분").grid(row=2, column=0, sticky="nw", pady=3)
        sf.grid(row=2, column=1, sticky="ew")
        for i, ((k, _t), lab) in enumerate(zip(RO.SECTIONS, ("전경 외부", "전경 내부", "균열검토", "장비조사"))):
            ttk.Label(sf, text=lab).grid(row=i // 2, column=i % 2 * 2, sticky="w", pady=1, padx=(8 if i % 2 else 0, 4))
            ttk.Entry(sf, textvariable=sects[k], width=11).grid(row=i // 2, column=i % 2 * 2 + 1, sticky="ew", pady=1)
        ttk.Checkbutton(hf, text="사진 없는 항목도 칸 넣기", variable=nophoto).grid(row=3, column=1, sticky="w")
        msg = ttk.Label(foot, text="", foreground=TH.NAVY_L, wraplength=330)

        st = {"rows": [], "off": set(), "ph_off": set(), "cache": {}, "imgs": [],
              "sort": list(self.cfg.get("damage_sort") or ["도면", "용도", "번호"])}
        group = tk.BooleanVar(value=self.cfg.get("damage_group", True))
        hd = ttk.Frame(right)
        hd.pack(fill="x")
        ttk.Label(hd, text="조사 목록 — 가져올 것 고르기", font=(TH.FAM, 10, "bold")).pack(side="left")
        cnt = ttk.Label(hd, text="", foreground=TH.NAVY)
        cnt.pack(side="left", padx=10)
        ttk.Checkbutton(hd, text="같은 균열 묶기", variable=group, command=lambda: reload()).pack(side="right")
        nb = ttk.Notebook(right, style="Light.TNotebook")          # (v2.117) 탭: 조사 목록 | 장비조사 표
        t1, t2 = ttk.Frame(nb), ttk.Frame(nb)
        nb.add(t1, text="조사 목록")
        nb.add(t2, text="장비조사 표")
        bar = ttk.Frame(t1)
        bar.pack(fill="x", pady=(4, 4))
        cols = ("chk", "purpose", "sheet", "no", "member", "desc", "size", "count", "cmp", "repair", "ph", "axis")
        heads = {"chk": "✓", "purpose": "용도", "sheet": "도면", "no": "번호", "member": "부재", "desc": "손상내용", "size": "크기",
                 "count": "개소", "cmp": "전차비교", "repair": "보수방안 (구조/비구조)", "ph": "사진", "axis": "위치(축)"}
        widths = {"chk": 34, "purpose": 70, "sheet": 100, "no": 60, "member": 70, "desc": 170, "size": 130, "count": 40, "cmp": 70,
                  "repair": 140, "ph": 50, "axis": 100}
        SORT_COLS = [heads[c] for c in cols if c != "chk"]
        lf = ttk.Frame(t1)
        lf.pack(fill="both", expand=True)
        tv = ttk.Treeview(lf, columns=cols, show="headings", selectmode="extended", height=12)
        for c in cols:
            tv.heading(c, text=heads[c])
            tv.column(c, width=widths[c], anchor="center" if c in ("chk", "count", "ph", "no", "purpose", "cmp") else "w",
                      stretch=c in ("desc", "axis"))
        vs = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        tv.tag_configure("off", foreground="#A0A7B4")
        tv.tag_configure("edited", background=TH.NOTE_BG)             # 직접 고친 줄 (고친 칸은 ✎ 표시)
        # ---- 장비조사 표 — 사진 왼쪽 아래에 들어가는 표를 미리 보고 고침 (한 줄 = 한 시험)
        bbar = ttk.Frame(t2)
        bbar.pack(fill="x", pady=(4, 4))
        bcols = ("chk", "sheet", "no", "site", "date", "item", "place", "ph")
        bheads = {"chk": "✓", "sheet": "도면", "no": "번호", "site": "현장명", "date": "조사일시", "item": "조사항목", "place": "위치", "ph": "사진"}
        bf = ttk.Frame(t2)
        bf.pack(fill="both", expand=True)
        bt = ttk.Treeview(bf, columns=bcols, show="headings", selectmode="extended", height=12)
        for c, wd in zip(bcols, (34, 110, 80, 260, 80, 140, 110, 50)):
            bt.heading(c, text=bheads[c])
            bt.column(c, width=wd, anchor="center" if c in ("chk", "no", "date", "ph") else "w", stretch=c in ("site", "item", "place"))
        bvs = ttk.Scrollbar(bf, orient="vertical", command=bt.yview)
        bt.configure(yscrollcommand=bvs.set)
        bt.pack(side="left", fill="both", expand=True)
        bvs.pack(side="right", fill="y")
        bt.tag_configure("off", foreground="#A0A7B4")
        bt.tag_configure("edited", background=TH.NOTE_BG)
        # ---- 목록에서 직접 고치기 — 고친 값은 프로젝트에 기억 (다음에 열어도 그대로), 엑셀 · 사진첩에 그 값으로
        import json as _json
        EDIT_COLS = {"no": "no", "member": "member", "desc": "desc", "size": "size", "count": "count", "cmp": "cmp",
                     "repair": "repair", "axis": "axis"}
        try:
            _pi = self._pinfo() if self.project else {}
        except Exception:       # noqa: BLE001
            _pi = {}
        edits = dict(_pi.get("damage_edits") or {})

        def ekey(it):
            k = it["key"]
            return _json.dumps([it.get("_aid"), list(k) if isinstance(k, (tuple, list)) else k], ensure_ascii=False)

        def save_edits():
            if not self.project:
                return
            try:
                info = self._pinfo()
                info["damage_edits"] = edits
                self._pinfo_save(info)
            except Exception as ex:     # noqa: BLE001
                self.log(f"직접 수정 저장 실패: {ex}")

        def apply_edits(it):
            ov = edits.get(ekey(it)) or {}
            it.setdefault("_orig", {})
            for f_, v in ov.items():
                if f_ == "size":
                    it["_orig"].setdefault("F", it.get("F"))
                    it["_orig"].setdefault("I", it.get("I"))
                    it["F"], it["I"] = v[0], v[1]
                else:
                    it["_orig"].setdefault(f_, it.get(f_))
                    it[f_] = v
            it["_edited"] = set(ov)
            it["qty"] = RO.qty_of(it)
        # 사진 고르기
        phf = ttk.LabelFrame(right, text=" 사진 — 줄을 고르면 그 항목 사진이 보입니다. 넣을 사진만 체크 ", padding=6)
        phf.pack(side="bottom", fill="x", pady=(8, 0))
        nb.pack(fill="both", expand=True, pady=(4, 0))
        phbar = ttk.Frame(phf)
        phbar.pack(fill="x")
        phinfo = ttk.Label(phbar, text="", foreground=TH.NAVY)
        phinfo.pack(side="left")
        phc = tk.Canvas(phf, height=172, bg="white", highlightthickness=0)
        phs = ttk.Scrollbar(phf, orient="horizontal", command=phc.xview)
        phc.configure(xscrollcommand=phs.set)
        phc.pack(fill="x")
        phs.pack(fill="x")
        phin = tk.Frame(phc, bg="white")
        phc.create_window(0, 0, window=phin, anchor="nw")
        phin.bind("<Configure>", lambda e: phc.configure(scrollregion=phc.bbox("all")))

        def row_tags(it):
            return (() if is_on(it) else ("off",)) + (("edited",) if it.get("_edited") else ())

        def is_on(it):
            return any(u not in st["off"] for u in it["uids"]) if it["uids"] else True

        def ph_on(it):
            return [p for p in it["photos"] if p not in st["ph_off"]]

        def row_vals(nm, it):
            n_all, n_on = len(it["photos"]), len(ph_on(it))
            on_u = [u for u in it["uids"] if u not in st["off"]]
            c = it["count"] if len(on_u) == len(it["uids"]) else f"{len(on_u)}/{it['count']}"
            rp = it.get("repair") or ""
            rp = f"{rp} ({'구' if it.get('struct') else '비'})" if rp else "-"
            vals = ["☑" if is_on(it) else "☐", it.get("purpose") or "", nm + (f" · {name_of.get(it['_aid'])}" if it.get("_aid") in par_of else ""), it["no"], it["member"], it["desc"], RO.size_text(it), c,
                    it.get("cmp") or "", rp, f"{n_on}/{n_all}" if n_all else "-", it.get("axis") or ""]
            for f_ in it.get("_edited") or ():                       # 직접 고친 칸 = ✎ 표시
                if f_ in cols:
                    vals[cols.index(f_)] = f"✎ {vals[cols.index(f_)]}"
            return tuple(vals)

        def nat(v):
            return [int(t) if t.isdigit() else t for t in _re.split(r"(\d+)", str(v or ""))]

        def sort_key(row):
            nm, it = row
            vals = dict(zip(SORT_COLS, [str(v).replace("✎ ", "") for v in row_vals(nm, it)[1:]]))
            ids, a = [x for x, _n in sheets], it.get("_aid")
            m = par_of.get(a, a)                                    # 평면도 다음에 그 전개도
            vals["도면"] = (ids.index(m) if m in ids else 999, devs[m].index(a) + 1 if a in par_of else 0)
            vals["용도"] = names.index(it.get("purpose")) if it.get("purpose") in names else 99
            return [nat(vals.get(k)) if k not in ("도면", "용도") else vals.get(k) for k in st["sort"]]

        def refresh_counts():
            on = [it for _nm, it in st["rows"] if is_on(it)]
            nph = sum(len(ph_on(it)) for it in on)
            cnt.config(text=f"고른 항목 {len(on)} / {len(st['rows'])}  ·  사진 {nph}장")

        def floor_of(aid, nm, res):
            """사진첩에 적을 층 — 도면 이름 · Works 층에서. 전개도는 평면도의 층"""
            par = par_of.get(aid)
            tags = _pi.get("bdoi_sheets") or {}
            names = []
            for a, n in ((aid, nm), (par, name_of.get(par, ""))):
                names += [n, (tags.get(str(a)) or {}).get("story")] if a is not None else []
            return RO.floor_text(*names)

        def load_groups():
            purposes = [k for k, v in pvars.items() if v.get()]
            out = []
            if not purposes:
                return out
            g = group.get()
            shown = dict(sheets)
            for main in list(chosen):
                its = []
                for aid in [main] + devs.get(main, []):
                    if aid == self.db_id:
                        nm, res = self.db_name or "도면", self.res
                    else:
                        if aid not in st["cache"]:
                            try:
                                st["cache"][aid] = db.load(aid)[:2]
                            except Exception:  # noqa: BLE001
                                st["cache"][aid] = None
                        if not st["cache"][aid]:
                            continue
                        nm, res = st["cache"][aid]
                    part = RO.items(res, self.P, purposes, sheet=nm, group=g, floor=floor_of(aid, nm, res))
                    for it in part:
                        it["_aid"] = aid
                    its = RO.merge_dev(its, part)
                if its:
                    out.append((shown.get(main, "도면"), its))
            return out

        def paint_rows(sel_keys=()):
            tv.delete(*tv.get_children())
            for i, (nm, it) in enumerate(st["rows"]):
                tv.insert("", "end", iid=str(i), values=row_vals(nm, it), tags=row_tags(it))
            refresh_counts()
            again = [str(i) for i, (nm, it) in enumerate(st["rows"]) if it["key"] in sel_keys]
            if again:
                tv.selection_set(again)
                tv.see(again[0])
            paint_board()
            show_photos()

        def reload():
            keep = {st["rows"][int(i)][1]["key"] for i in tv.selection()} if st["rows"] else set()
            st["rows"] = [(nm, it) for nm, its in load_groups() for it in its]
            for _nm, it in st["rows"]:
                apply_edits(it)
            st["rows"].sort(key=sort_key)
            paint_rows(keep)

        def sel_keys():
            return {st["rows"][int(i)][1]["key"] for i in tv.selection()}

        def move_rows(d):
            idx = sorted(int(i) for i in tv.selection())
            if not idx:
                return
            keys = sel_keys()
            rows = st["rows"]
            if d < 0 and idx[0] > 0:
                for i in idx:
                    rows[i - 1], rows[i] = rows[i], rows[i - 1]
            elif d > 0 and idx[-1] < len(rows) - 1:
                for i in reversed(idx):
                    rows[i + 1], rows[i] = rows[i], rows[i + 1]
            paint_rows(keys)

        def sorting():
            sw = tk.Toplevel(w)
            sw.title("Sorting Information")
            sw.transient(w)
            sw.resizable(False, False)
            fr = ttk.Frame(sw, padding=12)
            fr.pack()
            ttk.Label(fr, text="Table Columns").grid(row=0, column=0)
            ttk.Label(fr, text="Sort Key Columns").grid(row=0, column=2)
            la = tk.Listbox(fr, height=10, width=16, exportselection=False, font=TH.FONT)
            lk = tk.Listbox(fr, height=10, width=16, exportselection=False, font=TH.FONT)
            la.grid(row=1, column=0, sticky="ns")
            lk.grid(row=1, column=2, sticky="ns")
            keys = list(st["sort"])

            def fill():
                la.delete(0, "end")
                lk.delete(0, "end")
                for c in SORT_COLS:
                    if c not in keys:
                        la.insert("end", c)
                for c in keys:
                    lk.insert("end", c)

            def add():
                for i in la.curselection():
                    keys.append(la.get(i))
                fill()

            def rem():
                for i in reversed(lk.curselection()):
                    keys.pop(i)
                fill()

            def pri(dd):
                s2 = lk.curselection()
                if not s2:
                    return
                i = s2[0]
                j = i + dd
                if 0 <= j < len(keys):
                    keys[i], keys[j] = keys[j], keys[i]
                    fill()
                    lk.selection_set(j)
            mc = ttk.Frame(fr)
            mc.grid(row=1, column=1, padx=8)
            ttk.Button(mc, text="→", width=3, command=add).pack(pady=2)
            ttk.Button(mc, text="←", width=3, command=rem).pack(pady=2)
            ttk.Label(mc, text="Priority", foreground="#666").pack(pady=(10, 0))
            ttk.Button(mc, text="Up", width=5, command=lambda: pri(-1)).pack(pady=2)
            ttk.Button(mc, text="Down", width=5, command=lambda: pri(1)).pack(pady=2)
            la.bind("<Double-1>", lambda e: add())
            lk.bind("<Double-1>", lambda e: rem())
            fill()

            def do_sort():
                st["sort"] = list(keys) or ["도면", "용도", "번호"]
                self.cfg["damage_sort"] = st["sort"]
                S.save(self.cfg)
                k2 = sel_keys()
                st["rows"].sort(key=sort_key)
                paint_rows(k2)
            bb = ttk.Frame(fr)
            bb.grid(row=2, column=0, columnspan=3, sticky="e", pady=(10, 0))
            ttk.Button(bb, text="닫기", command=sw.destroy).pack(side="right")
            ttk.Button(bb, text="Sort", style="Accent.TButton", command=do_sort).pack(side="right", padx=6)
            ttk.Button(bb, text="기본값", command=lambda: (keys.clear(), keys.extend(["도면", "용도", "번호"]), fill())).pack(side="left")
            sw.grab_set()
            return sw

        def update_row(i):
            nm, it = st["rows"][int(i)]
            tv.item(i, values=row_vals(nm, it), tags=row_tags(it))
            refresh_counts()

        def edit_cell(i, col):
            """더블클릭한 칸을 그 자리에서 고치기 (크기 = 두 칸 창). Enter = 확정, Esc = 취소, 원래 값과 같으면 표시 지움"""
            _nm, it = st["rows"][int(i)]
            f_ = EDIT_COLS[col]
            k = ekey(it)

            def commit(v):
                orig = (it.get("_orig") or {})
                ov = edits.setdefault(k, {})
                if f_ == "size":
                    o = (orig.get("F", it.get("F")), orig.get("I", it.get("I")))
                    same = list(v) == [o[0], o[1]]
                else:
                    o = orig.get(f_, it.get(f_))
                    same = str(v) == str(o)
                if same:
                    ov.pop(f_, None)
                else:
                    ov[f_] = list(v) if f_ == "size" else v
                if not ov:
                    edits.pop(k, None)
                if f_ == "size":
                    it.setdefault("_orig", {}).setdefault("F", it.get("F"))
                    it["_orig"].setdefault("I", it.get("I"))
                    it["F"], it["I"] = v
                else:
                    it.setdefault("_orig", {}).setdefault(f_, it.get(f_))
                    it[f_] = v
                it["_edited"] = set(edits.get(k) or {})
                it["qty"] = RO.qty_of(it)
                save_edits()
                update_row(i)
            if f_ == "size":
                if it.get("kind") not in ("crack", "area", "length"):
                    messagebox.showinfo("직접 수정", "이 항목은 크기 칸이 없습니다.", parent=w)
                    return
                labs = {"crack": ("균열폭 (mm)", "길이 (m)"), "area": ("가로 (m)", "세로 (m)"), "length": ("길이 (m)", "")}[it["kind"]]
                d = tk.Toplevel(w)
                d.title("크기 직접 수정")
                d.transient(w)
                fr = ttk.Frame(d, padding=12)
                fr.pack()
                vs_ = []
                for r_, (lab, cur) in enumerate(zip(labs, (it.get("F"), it.get("I")))):
                    if not lab:
                        vs_.append(None)
                        continue
                    ttk.Label(fr, text=lab).grid(row=r_, column=0, sticky="w", pady=2)
                    v_ = tk.StringVar(value="" if cur is None else str(cur))
                    e_ = ttk.Entry(fr, textvariable=v_, width=12)
                    e_.grid(row=r_, column=1, padx=6, pady=2)
                    if not vs_:
                        d.after(60, lambda e_=e_: (e_.focus_set(), e_.select_range(0, "end")))
                    vs_.append(v_)

                def num(v_):
                    try:
                        return float(v_.get()) if v_ is not None and v_.get().strip() else None
                    except ValueError:
                        return None

                def width(v_):                                # 균열폭: '0.1~0.3' 도 됨
                    p_ = [x.strip() for x in v_.get().split("~")]
                    try:
                        [float(x) for x in p_]
                    except ValueError:
                        return None
                    return RO.SV.width_range(*p_)[0] if len(p_) == 2 and p_[0] != p_[1] else float(p_[0])

                def ok():
                    commit((width(vs_[0]) if it["kind"] == "crack" else num(vs_[0]), num(vs_[1]) if vs_[1] is not None else it.get("I")))
                    d.destroy()
                ttk.Button(fr, text="확인", style="Accent.TButton", command=ok).grid(row=3, column=1, sticky="e", pady=(8, 0))
                d.bind("<Return>", lambda e: ok())
                d.bind("<Escape>", lambda e: d.destroy())
                return
            def got(v):
                if f_ == "count":
                    try:
                        v = max(1, int(float(v)))
                    except ValueError:
                        return
                commit(v)
            cell_entry(tv, i, col, it.get(f_), got)

        def cell_entry(tree, i, col, raw, commit):
            """칸 자리에 입력칸 띄우기 — Enter · 다른 곳 클릭 = 확정, Esc = 취소"""
            bb = tree.bbox(i, col)
            if not bb:
                return
            x, y, cw, ch = bb
            ev = tk.StringVar(value="" if raw is None else str(raw))
            ent = tk.Entry(tree, textvariable=ev, font=TH.FONT, relief="solid", bd=1)
            ent.place(x=x, y=y, width=max(cw, 80), height=ch)
            ent.focus_set()
            ent.select_range(0, "end")
            done = {"v": False}

            def fin(save):
                if done["v"]:
                    return
                done["v"] = True
                v = ev.get().strip()
                ent.destroy()
                if save:
                    commit(v)
            ent.bind("<Return>", lambda e: fin(True))
            ent.bind("<Escape>", lambda e: fin(False))
            ent.bind("<FocusOut>", lambda e: fin(True))

        def undo_edits():
            n = 0
            for i in tv.selection():
                _nm, it = st["rows"][int(i)]
                if edits.pop(ekey(it), None) is not None:
                    n += 1
                    for f_, v in (it.get("_orig") or {}).items():
                        it[f_] = v
                    it["_orig"], it["_edited"] = {}, set()
                    it["qty"] = RO.qty_of(it)
                    update_row(i)
            if n:
                save_edits()
            msg.config(text=f"직접 수정 되돌림 {n}줄" if n else "되돌릴 직접 수정이 없습니다 (✎ 줄을 고르세요)")

        def on_dbl(e):
            i, c = tv.identify_row(e.y), tv.identify_column(e.x)
            if not i or c == "#1":
                return "break"
            col = cols[int(c[1:]) - 1]
            if col in EDIT_COLS:
                edit_cell(i, col)
            else:
                toggle(i)
            return "break"

        def toggle(i):
            _nm, it = st["rows"][int(i)]
            if is_on(it):
                st["off"].update(it["uids"])
            else:
                st["off"].difference_update(it["uids"])
            update_row(i)

        def set_all(on):
            for _nm, it in st["rows"]:
                (st["off"].difference_update if on else st["off"].update)(it["uids"])
            for i in tv.get_children():
                update_row(i)

        def on_click(e):
            if tv.identify_region(e.x, e.y) == "cell" and tv.identify_column(e.x) == "#1":
                i = tv.identify_row(e.y)
                if i:
                    sel = tv.selection()
                    for j in (sel if i in sel and len(sel) > 1 else (i,)):    # 여러 줄 골라 놓고 ✓ = 한꺼번에
                        toggle(j)
                    return "break"
            return None

        def on_key(_e):
            for i in tv.selection():
                toggle(i)
            return "break"

        tv.bind("<Button-1>", on_click)
        tv.bind("<space>", on_key)
        tv.bind("<Double-1>", on_dbl)
        tv.bind("<<TreeviewSelect>>", lambda e: show_photos())
        tv.bind("<Alt-Up>", lambda e: (move_rows(-1), "break")[1])
        tv.bind("<Alt-Down>", lambda e: (move_rows(1), "break")[1])

        # ---- 장비조사 표 탭
        def board_on():
            return nb.index("current") == 1

        def board_site():
            return title.get().strip() or bld

        def b_photos(it, code):
            return [p for p in it["photos"] if (it.get("tests") or {}).get(p, "") == code]

        def b_row(b):
            """탭의 줄 → (목록 줄 번호, 도면 이름, 항목, 시험)"""
            i, code = st["board"][int(b)]
            return (str(i),) + tuple(st["rows"][i]) + (code,)

        def b_vals(nm, it, code):
            v, mine = RO.board_vals(it, code, board_site(), nm), (it.get("board") or {}).get(code) or {}
            phs = b_photos(it, code)
            on = [p for p in phs if p not in st["ph_off"]] if is_on(it) else []
            no = (it.get("eqno") or {}).get(code) or it["no"]
            row = {"chk": "☑" if on else "☐", "sheet": nm, "no": no, "ph": f"{len(on)}/{len(phs)}", **{k: ("✎ " if k in mine else "") + v[k] for k in v}}
            return [row[c] for c in bcols], (() if on else ("off",)) + (("edited",) if mine else ())

        def paint_board(*_a):
            keep = {st["board"][int(b)] for b in bt.selection()} if st.get("board") else set()
            st["board"] = []
            for i, (_nm, it) in enumerate(st["rows"]):
                if it.get("sec") == "equip":
                    st["board"] += [(i, c) for c in dict.fromkeys((it.get("tests") or {}).get(p, "") for p in it["photos"])]
            bt.delete(*bt.get_children())
            for b in range(len(st["board"])):
                _i, nm, it, code = b_row(b)
                vals, tags = b_vals(nm, it, code)
                bt.insert("", "end", iid=str(b), values=vals, tags=tags)
            nb.tab(1, text=f"장비조사 표 ({len(st['board'])})")
            again = [str(b) for b, x in enumerate(st["board"]) if x in keep]
            if again:
                bt.selection_set(again)

        def board_set(bs, f_, v):
            """고른 줄들의 한 칸을 고침. 비우거나 처음 값과 같으면 표시를 지움"""
            for b in bs:
                _i, nm, it, code = b_row(b)
                bd = {c: dict(x) for c, x in (it.get("board") or {}).items()}
                mine = bd.setdefault(code, {})
                if not v or v == RO.board_default(it, code, board_site(), nm)[f_]:
                    mine.pop(f_, None)
                else:
                    mine[f_] = v
                keep_board(it, {c: x for c, x in bd.items() if x})
            save_edits()
            paint_board()
            show_photos()

        def keep_board(it, bd):
            k = ekey(it)
            ov = edits.setdefault(k, {})
            it["board"] = bd
            if bd:
                ov["board"] = bd
            else:
                ov.pop("board", None)
            if not ov:
                edits.pop(k, None)
            it.setdefault("_orig", {}).setdefault("board", None)
            it["_edited"] = set(ov)
            i = next(str(n) for n, (_nm, x) in enumerate(st["rows"]) if x is it)
            tv.item(i, tags=row_tags(it))

        def board_undo():
            for b in bt.selection():
                _i, _nm, it, code = b_row(b)
                keep_board(it, {c: x for c, x in (it.get("board") or {}).items() if c != code})
            save_edits()
            paint_board()
            show_photos()

        def board_toggle(b):
            i, _nm, it, code = b_row(b)
            phs = b_photos(it, code)
            if is_on(it) and any(p not in st["ph_off"] for p in phs):
                st["ph_off"].update(phs)
            else:
                if not is_on(it):                              # 뺀 항목을 다시 넣을 때는 이 시험 사진만
                    st["off"].difference_update(it["uids"])
                    st["ph_off"].update(it["photos"])
                st["ph_off"].difference_update(phs)
            update_row(i)

        def b_click(e):
            b = bt.identify_row(e.y)
            if b and bt.identify_region(e.x, e.y) == "cell" and bt.identify_column(e.x) == "#1":
                sel = bt.selection()
                for x in (sel if b in sel and len(sel) > 1 else (b,)):
                    board_toggle(x)
                paint_board()
                show_photos()
                return "break"
            return None

        def board_edit(b, col):
            _i, nm, it, code = b_row(b)
            cell_entry(bt, b, col, RO.board_vals(it, code, board_site(), nm)[col], lambda v: board_set((b,), col, v))

        def b_dbl(e):
            b, c = bt.identify_row(e.y), bt.identify_column(e.x)
            if b and c != "#1" and bcols[int(c[1:]) - 1] in dict(RO.BOARD):
                board_edit(b, bcols[int(c[1:]) - 1])
            return "break"

        def board_all():
            """고른 줄 모두 한꺼번에 — 칸을 골라 같은 글자로"""
            sel = bt.selection()
            if not sel:
                msg.config(text="장비조사 표에서 줄을 고르세요 (Ctrl·Shift = 여러 줄)")
                return None
            d = tk.Toplevel(w)
            d.title("고른 줄 한꺼번에 고치기")
            d.transient(w)
            fr = ttk.Frame(d, padding=12)
            fr.pack()
            ttk.Label(fr, text=f"고른 {len(sel)}줄 — 적은 칸만 바뀝니다").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
            vs_ = {}
            for r_, (k, _t) in enumerate(RO.BOARD, 1):
                ttk.Label(fr, text=bheads[k]).grid(row=r_, column=0, sticky="w", pady=2)
                vs_[k] = tk.StringVar()
                ttk.Entry(fr, textvariable=vs_[k], width=34).grid(row=r_, column=1, padx=6, pady=2)

            def ok():
                for k, v_ in vs_.items():
                    if v_.get().strip():
                        board_set(sel, k, v_.get().strip())
                d.destroy()
            ttk.Button(fr, text="확인", style="Accent.TButton", command=ok).grid(row=5, column=1, sticky="e", pady=(8, 0))
            d.bind("<Return>", lambda e: ok())
            d.bind("<Escape>", lambda e: d.destroy())
            return vs_, ok

        def big_photo():
            """고른 줄의 첫 사진을 표가 들어간 모습 그대로 크게"""
            sel = bt.selection()
            if not sel:
                return
            _i, nm, it, code = b_row(sel[0])
            p = next((x for x in b_photos(it, code) if os.path.isfile(str(x))), None)
            if p is None:
                msg.config(text="사진 파일이 없습니다")
                return
            from PIL import Image, ImageTk
            im = Image.open(RO._fit_image(p, 83, 60, RO.board_rows(RO.board_vals(it, code, board_site(), nm)), self.log)[0])
            im.thumbnail((900, 640))
            d = tk.Toplevel(w)
            d.title("사진첩에 들어가는 모습")
            d.transient(w)
            pic = ImageTk.PhotoImage(im, master=d)
            lab = tk.Label(d, image=pic, bg="white")
            lab.image = pic
            lab.pack()
            d.bind("<Escape>", lambda e: d.destroy())

        bt.bind("<Button-1>", b_click)
        bt.bind("<Double-1>", b_dbl)
        bt.bind("<<TreeviewSelect>>", lambda e: show_photos())
        ttk.Button(bbar, text="고른 줄 한꺼번에 고치기", command=board_all).pack(side="left")
        ttk.Button(bbar, text="직접 수정 되돌리기", command=board_undo).pack(side="left", padx=4)
        ttk.Button(bbar, text="사진 크게 보기", command=big_photo).pack(side="left")
        ttk.Label(bbar, text="칸 더블클릭 = 고치기(✎ 표시) · 비우면 처음 값", foreground="#666", font=(TH.FAM, 8)).pack(side="left", padx=8)
        title.trace_add("write", paint_board)
        nb.bind("<<NotebookTabChanged>>", lambda e: (paint_board(), show_photos()))

        def cur_sel():
            """지금 탭에서 고른 줄 → [(목록 줄 번호, 도면 이름, 항목, 사진들, 시험)]"""
            if board_on():
                return [(i, nm, it, b_photos(it, code), code) for i, nm, it, code in map(b_row, bt.selection())]
            return [(i, *st["rows"][int(i)], st["rows"][int(i)][1]["photos"], None) for i in tv.selection()]

        def set_photos(on):
            for i, _nm, _it, phs_, _c in cur_sel():
                (st["ph_off"].difference_update if on else st["ph_off"].update)(phs_)
                update_row(i)
            paint_board()
            show_photos()

        def show_photos():
            for c in phin.winfo_children():
                c.destroy()
            st["imgs"] = []
            sel = cur_sel()
            if not sel:
                phinfo.config(text="(줄을 고르세요)")
                return
            i, nm_, it, photos, code = sel[0]
            board = RO.board_rows(RO.board_vals(it, code, board_site(), nm_)) if code is not None else None
            phinfo.config(text=(f"{(it.get('eqno') or {}).get(code) or it['no']} — 사진 {len(photos)}장" if board else
                                f"[{it['no']}] {it['member']} {it['desc']} — 사진 {len(photos)}장")
                               + (f"  (고른 줄 {len(sel)}개 — 첫 줄 사진)" if len(sel) > 1 else "")
                               + (" · 묶음: 사진첩에 넣을 사진을 고르세요" if len(it["uids"]) > 1 else ""))
            if not photos:
                tk.Label(phin, text="(사진 없음)", bg="white", fg="#888").pack(padx=20, pady=40)
                return
            try:
                from PIL import Image, ImageTk
            except ImportError:
                Image = None
            for k, ph in enumerate(photos):
                cell = tk.Frame(phin, bg="white", bd=1, relief="solid")
                cell.grid(row=0, column=k, padx=4, pady=4, sticky="n")
                img = None
                src = self._photo_best(ph) if hasattr(self, "_photo_best") else ph
                if Image is not None and os.path.isfile(str(src)):
                    try:
                        im = Image.open(RO._fit_image(src, 83, 60, board, self.log)[0] if board else src)
                        im.thumbnail((170, 120))
                        img = ImageTk.PhotoImage(im)
                        st["imgs"].append(img)
                    except Exception:  # noqa: BLE001
                        img = None
                lab = tk.Label(cell, image=img, bg="white", cursor="hand2") if img else \
                    tk.Label(cell, text="(파일 없음)" if not os.path.isfile(str(ph)) else "(미리보기 없음)",
                             width=20, height=6, bg="#f3f4f6", fg="#888")
                lab.pack()
                v = tk.BooleanVar(value=ph not in st["ph_off"])

                def flip(p=ph, var=v):
                    (st["ph_off"].discard if var.get() else st["ph_off"].add)(p)
                    update_row(i)
                    if board:
                        paint_board()

                cb = tk.Checkbutton(cell, text=RO.photo_stem(ph)[:24], variable=v, command=flip, bg="white",
                                    font=(TH.FAM, 8), anchor="w")
                cb.pack(fill="x")
                lab.bind("<Button-1>", lambda e, var=v, fn=flip: (var.set(not var.get()), fn()))

        ttk.Button(bar, text="모두 선택", command=lambda: set_all(True)).pack(side="left")
        ttk.Button(bar, text="모두 해제", command=lambda: set_all(False)).pack(side="left", padx=4)
        ttk.Button(bar, text="직접 수정 되돌리기", command=lambda: undo_edits()).pack(side="left", padx=(0, 4))
        ttk.Label(bar, text="✓칸 클릭 · Space = 넣기·빼기 · 칸 더블클릭 = 직접 수정(✎ 표시) · Ctrl·Shift = 여러 줄", foreground="#666",
                  font=(TH.FAM, 8)).pack(side="left", padx=8)
        ttk.Button(bar, text="↓", width=3, command=lambda: move_rows(1)).pack(side="right")
        ttk.Button(bar, text="↑", width=3, command=lambda: move_rows(-1)).pack(side="right", padx=2)
        ttk.Button(bar, text="Sorting", command=sorting).pack(side="right", padx=6)
        ttk.Button(phbar, text="사진 모두 해제", command=lambda: set_photos(False)).pack(side="right")
        ttk.Button(phbar, text="사진 모두 선택", command=lambda: set_photos(True)).pack(side="right", padx=4)

        def go():
            purposes = [k for k, v in pvars.items() if v.get()]
            if not purposes:
                msg.config(text="용도를 하나 이상 고르세요")
                return
            if not (do_x.get() or do_h.get()):
                msg.config(text="추출 방식(엑셀 · 사진첩)을 하나 이상 고르세요")
                return
            order, grouped = [], {}
            for nm, it in st["rows"]:                       # 목록 순서 그대로 (도면별로 모음)
                if nm not in grouped:
                    order.append(nm)
                    grouped[nm] = []
                grouped[nm].append(it)
            groups = RO.apply_pick([(nm, grouped[nm]) for nm in order], st["off"], st["ph_off"])
            if not groups:
                msg.config(text="고른 항목이 없습니다. 오른쪽 목록에서 ✓ 하세요.")
                return
            folder = filedialog.askdirectory(parent=w, title="저장할 폴더", initialdir=self.cfg.get("last_dir") or None)
            if not folder:
                return
            self.cfg.update(damage_xlsx_template=tpl.get().strip(), album_title=title.get(), album_header=header.get(),
                            album_sections={k: v.get().strip() for k, v in sects.items()}, damage_group=bool(group.get()))
            S.save(self.cfg)
            base = os.path.join(folder, f"{self.project or self.db_name or '현장조사'}")
            done, n = [], sum(len(g[1]) for g in groups)
            RO.number_photos(groups)                             # 손상 사진번호 NO.01 … (엑셀 · 사진첩 같은 번호)
            lost = sum(not os.path.isfile(str(p)) for _nm, its in groups for it in its for p in it["photos"])
            try:
                if do_x.get():
                    dg = RO.damage_groups(groups)
                    if dg:
                        path = base + "_손상물량표.xlsx"
                        RO.write_excel(path, dg, template=tpl.get().strip() or None, log=self.log)
                        done.append(path)
                    else:
                        done.append("손상물량표: 넣을 손상이 없어 만들지 않음")
                if do_h.get():
                    secs = RO.album_sections(groups, project=bld, site=board_site(),
                                             titles={k: v.get().strip() for k, v in sects.items()}, with_nophoto=nophoto.get())
                    dx = base + "_현황조사사진첩.docx"
                    pages = RO.write_album_docx(dx, secs, title=title.get().strip(), header=header.get().strip(), log=self.log)
                    hw = base + "_현황조사사진첩.hwp"
                    msg.config(text="한글로 변환 중…")
                    w.update()
                    if RO.docx_to_hwp(dx, hw, log=self.log):
                        done.append(hw)
                        try:
                            os.remove(dx)
                        except OSError:
                            pass
                    else:
                        done.append(dx + "  (한글 자동화를 쓸 수 없어 Word 파일로 저장 — 한글에서 열어 '다른 이름으로 저장 → 한글 문서')")
                    self.log("사진첩: " + " · ".join(f"{t} {len(b)}칸" for t, b in secs) + f" · {pages}쪽")
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("손상물량표·사진첩", str(e), parent=w)
                return
            msg.config(text="")
            if lost:
                done.append(f"사진 파일을 찾지 못한 {lost}장은 사진첩에서 빠졌습니다 (번호도 매기지 않음)")
            self.log(f"손상물량표·사진첩: 항목 {n}개 → " + " / ".join(done))
            messagebox.showinfo("손상물량표·사진첩", f"항목 {n}개 (도면 {len(groups)}장)\n\n" + "\n".join(done), parent=w)
            try:
                os.startfile(folder)  # noqa: S606 — Windows 탐색기로 폴더 열기
            except Exception:  # noqa: BLE001
                pass

        ttk.Button(foot, text="만들기", style="Accent.TButton", command=go).pack(anchor="e", pady=(8, 4))
        msg.pack(anchor="w")
        ttk.Label(foot, text="· 오른쪽 목록에서 ✓한 항목·체크한 사진만, 목록 순서대로 들어갑니다\n"
                          "· 전개도에서 조사한 것은 그 평면도(메인도면)에 합쳐서 정리합니다\n"
                          "· 전경사진 · 장비조사는 사진첩에만 들어갑니다. 장비조사 사진 속 표는 오른쪽 [장비조사 표] 에서 고칩니다\n"
                          "· 손상 사진번호는 사진첩 순서대로 NO.01 부터, 손상물량표 사진 칸도 같은 번호\n"
                          "· '같은 균열 묶기'를 켜면 같은 균열번호(CR1 등)는 한 줄, 개소 = 위치 수",
                  foreground="#666", font=(TH.FAM, 8), justify="left").pack(anchor="w", pady=(6, 0))
        reload()
        if tv.get_children():
            tv.selection_set(tv.get_children()[0])
        w._dr = {"tv": tv, "st": st, "reload": reload, "sorting": sorting, "move": move_rows, "move_sheet": move,
                 "lb_l": lb_l, "lb_r": lb_r, "chosen": chosen, "pvars": pvars, "go": go, "title": title, "sects": sects,
                 "nb": nb, "bt": bt, "board_set": board_set, "board_undo": board_undo, "board_toggle": board_toggle, "board_edit": board_edit, "big": big_photo}      # (시험용)
        return w
