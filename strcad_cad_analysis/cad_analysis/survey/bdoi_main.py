"""BDOI Manager 메인 화면 — Building Diagnosis On-site Inspection Management

· 진행 과업: (전체) 또는 과업 하나 — 위 요약·진행률이 그에 맞춰 바뀜
· 과업 상태: 작업전 · 진행중 · 완료 · 중지 — 위 버튼으로 골라 보기, 상태 글자를 누르면 바꾸기 (자동 = 진행률에 따라)
· 어플 현장조사 메인과 과업 목록 공유 (task_share.py) — 열 때 · 바꿀 때 · 1분마다 · [새로고침]
· 전체 진행률 = 완료 프로젝트(도면) / 전체 · 완료·진행중·작업전 = 항목(프로젝트×분야) 기준 · 작업자
· 과업별 진행률 (전체일 때) / 프로젝트별 진행률 (과업을 골랐을 때) — 준공마감 순 · 최근 진행 순 · 이름순
· 과업 보내기 · 받기 (task_file_ui.py) — 도면 · 기록 · 사진까지 과업째 퀵 쉐어로, 표의 [받은 파일] 칸 = 어플 · PC 에서 받은 날
· 표: 과업 ▸ 프로젝트 — 외관조사·하중조사·재료시험(작업자 평균) · 작업인원 · 받은 파일 · 최종 변경 · [접속] = 현장조사 화면
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from cad_analysis import theme as TH
from cad_analysis.common import settings as S
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import task_file as TF
from cad_analysis.survey import task_share as TS
from cad_analysis.survey.task_file_ui import TaskFileMixin

BG = TH.SURFACE
CARD = "#FFFFFF"
TRACK = "#DCE7F7"
FILL = TH.ACCENT
SHARE_MS = 60_000                          # 어플과 과업 맞추는 간격
MID_H = 236                                # 과업별 진행률 표 높이 (넘치면 스크롤)
#          제목       너비  맞춤
MID_COLS = (("상태", 74, ""), ("제목", 170, "w"), ("진행률", 214, "w"), ("도면", 50, ""), ("작업자", 100, "w"),
            ("준공시작", 88, ""), ("준공마감", 88, ""), ("남은일수", 82, ""), ("마지막 작업일", 102, ""))
PROJ_COLS = (("상태", 74, ""), ("제목", 300, "w"), ("진행률", 210, "w"), ("항목", 80, ""), ("작업자", 240, "w"), ("마지막 작업일", 120, ""))
SORTS = ("준공마감 순", "최근 과업진행 순", "이름순")


def _all(w):
    """w 안의 모든 위젯"""
    for c in w.winfo_children():
        yield c
        yield from _all(c)


def _bar(parent, pct, w=420, h=10, bg=CARD, fill=FILL):
    cv = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    cv.create_rectangle(0, 0, w, h, fill=TRACK, outline=TRACK)
    if pct > 0:
        cv.create_rectangle(0, 0, max(h, w * min(pct, 100) / 100), h, fill=fill, outline=fill)
    return cv



def _short(txt, n):
    """긴 이름은 … 로 줄임 (버튼·열이 밀리지 않게) — n = 영문 글자 폭 기준 (한글·전각은 2칸)"""
    import unicodedata
    txt = str(txt or "")
    wd = lambda ch: 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    if sum(wd(c) for c in txt) <= n:
        return txt
    out, w = "", 0
    for c in txt:
        if w + wd(c) > n - 2:
            break
        out += c
        w += wd(c)
    return out + "…"

def _dot(parent, status, bg=CARD, text=True):
    """칸 가운데에 ■ 상태 (outer 는 칸을 채우고, 글자는 inner 에)"""
    f = tk.Frame(parent, bg=bg)
    f.inner = tk.Frame(f, bg=bg)
    f.inner.pack()
    tk.Label(f.inner, text="■", fg=BS.STATE_COL.get(status, "#9ca3af"), bg=bg, font=(TH.FAM, 9)).pack(side="left")
    if text:
        tk.Label(f.inner, text=status, bg=bg, fg=TH.INK, font=TH.FONT).pack(side="left", padx=(3, 0))
    return f


class BdoiMain(TaskFileMixin):
    def __init__(self, root, user="", on_close=None):
        self.root = root
        self.user = user or os.environ.get("USERNAME") or os.environ.get("USER") or "작업자"
        self.cfg = S.load()
        self.store = BS.Store(self.cfg.get("bdoi_dir") or None)
        self.store.acct = TS.account()
        self.on_close = on_close
        self.sort_i = 0
        self.mine = tk.BooleanVar(value=False)
        self.open_t = set()                    # 펼친 과업
        self.wins = {}
        self.stf = "전체"                      # 고른 상태
        self._sh_run = self._sh_again = False
        self._sh_done = None                   # 뒤 스레드가 남긴 결과 (안내 글, 바뀐 줄 수)
        self._alive = True
        root.title("StrCAD BDOI Manager")
        try:
            root.geometry("1280x860")
            root.minsize(1100, 720)
        except tk.TclError:
            pass
        TH.apply(root)
        TH.set_icon(root)
        root.configure(bg=BG)
        self._build()
        self.refresh()
        root.bind("<Destroy>", lambda e: setattr(self, "_alive", self._alive and e.widget is not self.root), add="+")
        self._share_loop()
        root.bind("<FocusIn>", lambda e: self.tf_scan() if e.widget is self.root else None, add="+")
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------------ UI
    def _build(self):
        r = self.root
        hd = TH.header(r, "BDOI Manager", 52)
        tk.Label(hd, text="Building Diagnosis On-site Inspection Management", bg=TH.NAVY, fg=TH.TOP_SUB,
                 font=TH.FONT).pack(side="left")
        lg = tk.Frame(hd, bg=TH.NAVY)
        lg.pack(side="right", padx=14)
        for s in ("완료", "진행중", "작업전"):
            tk.Label(lg, text="■", fg=BS.STATE_COL[s], bg=TH.NAVY, font=(TH.FAM, 9)).pack(side="left")
            tk.Label(lg, text=s, fg=TH.TOP_SUB, bg=TH.NAVY, font=TH.FONT).pack(side="left", padx=(2, 8))
        tk.Button(hd, text="⚙", bg=TH.NAVY_2, fg="white", activebackground=TH.NAVY_3, activeforeground="white", relief="flat", cursor="hand2", font=(TH.FAM, 10),
                  command=self.settings).pack(side="right", padx=4)
        tk.Label(hd, text=f" {self.user} 님", image=TH.image("icons/user_16.png"), compound="left", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=14)
        self.task_var = tk.StringVar(value="(전체)")
        self.task_cb = ttk.Combobox(hd, textvariable=self.task_var, state="readonly", width=26, font=TH.FONT_M)
        self.task_cb.pack(side="right", padx=4)
        self.task_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        tk.Label(hd, text="진행 과업 :", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=(10, 4))

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=(12, 0))
        # ① 요약
        top = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        top.pack(fill="x")
        self.sum_l = tk.Frame(top, bg=CARD)
        self.sum_l.pack(side="left", fill="both", expand=True, padx=16, pady=10)
        tk.Frame(top, bg=TH.LINE, width=1).pack(side="left", fill="y", pady=10)
        self.sum_r = tk.Frame(top, bg=CARD)
        self.sum_r.pack(side="left", padx=10, pady=10)
        # ② 과업별 진행률
        mid = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        mid.pack(fill="x", pady=(10, 0))
        mh = tk.Frame(mid, bg=CARD)
        mh.pack(fill="x", padx=14, pady=(8, 2))
        self.mid_title = tk.Label(mh, text="과업별 진행률", bg=CARD, fg=TH.MUTED, font=TH.FONT_B)
        self.mid_title.pack(side="left")
        self.chips = tk.Frame(mh, bg=CARD)
        self.chips.pack(side="left", padx=(16, 0))
        self.sort_btn = ttk.Button(mh, text=SORTS[0], command=self.next_sort)
        self.sort_btn.pack(side="right")
        mw = tk.Frame(mid, bg=CARD)
        mw.pack(fill="x", padx=(14, 4), pady=(2, 10))
        self.mcv = tk.Canvas(mw, bg=CARD, highlightthickness=0, height=60)
        msb = ttk.Scrollbar(mw, orient="vertical", command=self.mcv.yview)
        self.mcv.configure(yscrollcommand=msb.set)
        msb.pack(side="right", fill="y")
        self.mcv.pack(side="left", fill="x", expand=True)
        self.mid_rows = tk.Frame(self.mcv, bg=CARD)
        mwin = self.mcv.create_window(0, 0, anchor="nw", window=self.mid_rows)

        def fit(_e=None):
            self.mcv.configure(scrollregion=self.mcv.bbox("all"), height=min(MID_H, max(30, self.mid_rows.winfo_reqheight())))
        self.mid_rows.bind("<Configure>", fit)
        self.mcv.bind("<Configure>", lambda e: self.mcv.itemconfigure(mwin, width=e.width))
        # ③ 표
        tb = tk.Frame(body, bg=BG)
        tb.pack(fill="x", pady=(8, 2))
        self.mine_btn = ttk.Checkbutton(tb, text="내 진행프로젝트만 보기", variable=self.mine, command=self.refresh)
        self.mine_btn.pack(side="right")
        self.tf_buttons(tb)
        tbl = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        tbl.pack(fill="both", expand=True)
        self.COLS = (("프로젝트", 270), ("외관조사", 92), ("하중조사", 92), ("재료시험", 92),
                     ("작업인원", 140), ("받은 파일", 160), ("최종 변경", 130), ("", 64))
        hdr = tk.Frame(tbl, bg=TH.SOFT)
        hdr.pack(fill="x")
        for k, (t, w) in enumerate(self.COLS):
            hdr.grid_columnconfigure(k, minsize=w, weight=1 if k == 0 else 0)
            tk.Label(hdr, text=t, bg=TH.SOFT, fg=TH.MUTED, font=TH.FONT_B).grid(row=0, column=k, sticky="ew", pady=6, padx=1)
        hdr.grid_columnconfigure(len(self.COLS), minsize=18)            # 아래 표 스크롤바 자리 (칸 맞춤)
        wrap = tk.Frame(tbl, bg=CARD)
        wrap.pack(fill="both", expand=True)
        self.tcv = tk.Canvas(wrap, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tcv.yview)
        self.tcv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tcv.pack(side="left", fill="both", expand=True)
        self.trows = tk.Frame(self.tcv, bg=CARD)
        self._tw = self.tcv.create_window(0, 0, anchor="nw", window=self.trows)
        self.trows.bind("<Configure>", lambda e: self.tcv.configure(scrollregion=self.tcv.bbox("all")))
        self.tcv.bind("<Configure>", lambda e: self.tcv.itemconfigure(self._tw, width=e.width))
        for w in (self.tcv, self.trows):
            w.bind("<MouseWheel>", lambda e: self.tcv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        # ④ 아래 버튼
        bot = tk.Frame(r, bg=BG)
        bot.pack(side="bottom", fill="x", padx=16, pady=10, before=body)      # 표가 길어도 버튼이 밀려나지 않게
        tk.Button(bot, text="저장", bg=TH.ACCENT, fg="white", activebackground=TH.ACCENT_D, activeforeground="white", relief="flat",
                  font=(TH.FAM, 11, "bold"), width=16, pady=6, cursor="hand2", command=self.save).pack(side="right")
        ttk.Button(bot, text="새로고침", command=self.reload).pack(side="right", padx=8)
        ttk.Button(bot, text="＋ 과업 추가", command=self.add_task).pack(side="right")
        self.status = tk.Label(bot, text="", bg=BG, fg=TH.MUTED, font=TH.FONT)
        self.status.pack(side="left")
        self.share_lb = tk.Label(bot, text="", bg=BG, fg=TH.MUTED, font=TH.FONT)
        self.share_lb.pack(side="left", padx=(14, 0))

    # ------------------------------------------------------------------ 데이터
    def _load(self):
        self.tasks = self.store.tasks()
        self.projs = self.store.projects()
        self.prog = self.store.progress()
        self.rx = TF.received()
        acts = self.store.acts()
        self.psum = {p["id"]: BS.project_summary(p, self.prog, acts) for p in self.projs}
        self.tst = {t["id"]: BS.task_state(t, self._sums(t)) for t in self.tasks}

    def _sums(self, t):
        return [self.psum[p["id"]] for p in self.projs if p["task_id"] == t["id"]]

    def _worked(self, t):
        """마지막 작업일 (작업한 적 없으면 '')"""
        return max([s["worked"] for s in self._sums(t)] or [""])

    def _ordered(self, st):
        """보이는 과업을 고른 순서로 — 전체 보기에서는 진행중 · 작업전 · 중지 · 완료 끼리 모음"""
        ts = self._sort(self._shown(st), lambda t: BS.norm_date(t.get("due")), self._worked, lambda t: t["name"])
        return sorted(ts, key=lambda t: BS.TASK_ORDER.index(self.tst[t["id"]]))

    def _shown(self, st):
        """상태 버튼 · 과업 고르기에 맞는 과업"""
        return [t for t in self.tasks if (t["id"] == st["id"] if st else self.stf in ("전체", self.tst[t["id"]]))]

    def _sel_task(self):
        v = self.task_var.get()
        return next((t for t in self.tasks if f"{t['name']}" == v), None)

    def _is_mine(self, p):
        return self.user in self.psum[p["id"]]["workers"]

    def refresh(self):
        self._load()
        vals = ["(전체)"] + [t["name"] for t in self.tasks]
        self.task_cb.config(values=vals)
        if self.task_var.get() not in vals:
            self.task_var.set("(전체)")
        st = self._sel_task()
        projs = [p for p in self.projs if st is None or p["task_id"] == st["id"]]
        self._summary(projs)
        self._mid(st)
        self._table(st)
        self.status.config(text=f"데이터: {self.store.path}")

    def _summary(self, projs):
        for w in self.sum_l.winfo_children() + self.sum_r.winfo_children():
            w.destroy()
        n = len(projs)
        done = sum(1 for p in projs if self.psum[p["id"]]["done"])
        pct = round(sum(self.psum[p["id"]]["pct"] or 0 for p in projs) / n) if n else 0      # 프로젝트 진행률 평균
        tk.Label(self.sum_l, text="전체 진행률", bg=CARD, fg=TH.MUTED, font=TH.FONT_B).pack(anchor="w")
        tk.Label(self.sum_l, text=f"{pct}%", bg=CARD, fg=TH.INK, font=(TH.FAM, 34, "bold")).pack(anchor="w")
        b = _bar(self.sum_l, pct, w=460, h=12)
        b.pack(anchor="w", pady=(2, 4))
        tk.Label(self.sum_l, text=f"도면(프로젝트) {n}개 중 {done}개 완료", bg=CARD, fg=TH.MUTED, font=TH.FONT_S).pack(anchor="w")
        cnt = {"완료": 0, "진행중": 0, "작업전": 0}
        workers = []
        for p in projs:
            s = self.psum[p["id"]]
            for st, _pc in s["cats"].values():
                if st in cnt:
                    cnt[st] += 1
            for w in s["workers"]:
                if w not in workers:
                    workers.append(w)
        for title, val, sub, col in (("완료", cnt["완료"], "항목 기준", BS.STATE_COL["완료"]),
                                     ("진행중", cnt["진행중"], "항목 기준", BS.STATE_COL["진행중"]),
                                     ("작업전", cnt["작업전"], "항목 기준", BS.STATE_COL["작업전"]),
                                     ("작업자", len(workers), BS.workers_text(workers, 3) or "-", None)):
            c = tk.Frame(self.sum_r, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE, width=150, height=104)
            c.pack(side="left", padx=6)
            c.pack_propagate(False)
            tk.Label(c, text=title, bg=CARD, fg=TH.MUTED, font=TH.FONT).pack(anchor="w", padx=10, pady=(8, 0))
            vf = tk.Frame(c, bg=CARD)
            vf.pack(anchor="w", padx=10)
            if col:
                tk.Label(vf, text="■", fg=col, bg=CARD, font=(TH.FAM, 11)).pack(side="left")
            tk.Label(vf, text=str(val), bg=CARD, fg=TH.INK, font=(TH.FAM, 20, "bold")).pack(side="left", padx=(4, 0))
            tk.Label(c, text=sub, bg=CARD, fg=TH.MUTED, font=TH.FONT_S, wraplength=135, justify="left").pack(anchor="w", padx=10)

    def next_sort(self):
        self.sort_i = (self.sort_i + 1) % len(SORTS)
        self.sort_btn.config(text=SORTS[self.sort_i])
        self.refresh()

    def _sort(self, items, key_due, key_upd, key_name):
        k = SORTS[self.sort_i]
        if k == "준공마감 순":
            return sorted(items, key=lambda x: (key_due(x) or "9999", key_name(x)))
        if k == "최근 과업진행 순":
            return sorted(items, key=lambda x: key_upd(x) or "", reverse=True)
        return sorted(items, key=key_name)

    def _chips(self, st):
        for w in self.chips.winfo_children():
            w.destroy()
        if st is not None:
            return
        for k in ("전체",) + BS.TASK_STATES:
            n = len(self.tasks) if k == "전체" else sum(1 for v in self.tst.values() if v == k)
            on = self.stf == k
            f = tk.Frame(self.chips, bg=TH.NAVY if on else TH.CHIP, highlightthickness=1, highlightbackground=TH.NAVY if on else TH.LINE2, cursor="hand2")
            f.pack(side="left", padx=2)
            if k != "전체":
                tk.Label(f, text="■", fg=BS.STATE_COL[k], bg=f["bg"], font=(TH.FAM, 8)).pack(side="left", padx=(8, 0))
            tk.Label(f, text=f"{k} {n}", fg="white" if on else TH.INK, bg=f["bg"], font=TH.FONT_B).pack(side="left", padx=(4 if k != "전체" else 10, 10), pady=2)
            for w in (f, *f.winfo_children()):
                w.bind("<Button-1>", lambda e, k=k: self._pick_state(k))

    def _pick_state(self, k):
        self.stf = k
        self.refresh()

    def _state_menu(self, e, t):
        """상태 글자를 누르면: 자동 / 작업전 / 진행중 / 완료 / 중지"""
        m = tk.Menu(self.root, tearoff=0, font=TH.FONT_M)
        cur = t.get("state") or ""
        auto = BS.task_state(dict(t, state=""), self._sums(t))
        for k in ("",) + BS.TASK_STATES:
            m.add_command(label=("✔ " if cur == k else "    ") + (k or f"자동 ({auto})"), command=lambda k=k: self._set_state(t, k))
        m.tk_popup(e.x_root, e.y_root)

    def _set_state(self, t, k):
        self.store.update_task(t["id"], state=k)
        self.changed()

    def _mid(self, st):
        """과업별 진행률 (전체) / 프로젝트별 진행률 (과업을 골랐을 때) — 한 줄 = MID_COLS / PROJ_COLS"""
        for w in self.mid_rows.winfo_children():
            w.destroy()
        self._chips(st)
        rows = []                              # (상태, 과업 | None, 이름, %, n, 나머지 칸 글 …)
        if st is None:                                   # 과업별
            self.mid_title.config(text="과업별 진행률")
            cols = MID_COLS
            for t in self._ordered(None):
                ss = self._sums(t)
                ws = BS.task_members(t)
                for s in ss:
                    ws += [w for w in s["workers"] if w not in ws]
                state = self.tst[t["id"]]
                left, n = BS.days_left(t.get("due"))
                col = TH.MUTED if state in ("완료", "중지") else TH.NG if n is not None and n <= 7 else TH.WARN if n is not None and n <= 30 else TH.INK
                rows.append((state, t, t["name"], BS.task_pct(t, ss), sum(s["n"] for s in ss),
                             ((f"{sum(1 for s in ss if s['done'])}/{len(ss)}", None), (BS.workers_text(ws, 2) or "-", None),
                              (BS.norm_date(t.get("start")) or t.get("start") or "-", None), (BS.norm_date(t.get("due")) or t.get("due") or "-", None),
                              ("-" if state == "완료" or not left else left, col), (self._worked(t)[:10] or "-", None))))
        else:                                            # 과업 안 프로젝트별
            per = " ~ ".join(x for x in (st.get("start"), st.get("due")) if x)
            self.mid_title.config(text=f"프로젝트별 진행률 — {st['name']}  [{self.tst[st['id']]}]" + (f"  (준공 {per})" if per else ""))
            cols = PROJ_COLS
            ps = [p for p in self.projs if p["task_id"] == st["id"]]
            for p in self._sort(ps, lambda p: st.get("due"), lambda p: self.psum[p["id"]]["worked"], lambda p: p["name"]):
                s = self.psum[p["id"]]
                act = [v for v in s["cats"].values() if v[0] != "해당없음"]
                rows.append((s["state"], None, p["name"], s["pct"], s["n"], (
                    (f"{sum(1 for v in act if v[0] == '완료')}/{len(act)}", None), (BS.workers_text(s["workers"], 4) or "-", None), (s["worked"][:10] or "-", None))))
        g = self.mid_rows
        for k in range(len(MID_COLS)):
            on = k < len(cols)
            g.grid_columnconfigure(k, minsize=cols[k][1] if on else 0, weight=(3 if k == 1 else 1 if k in (2, 4) else 0) if on else 0)
        if not rows:
            tk.Label(g, text="이 상태의 과업이 없습니다." if self.tasks and st is None else "프로젝트가 없습니다 — 아래 표의 [추가]로 넣으세요." if st
                     else "과업이 없습니다 — 아래 '＋ 과업 추가'로 시작하세요.", bg=CARD, fg=TH.MUTED,
                     font=TH.FONT).grid(row=0, column=0, columnspan=len(cols), sticky="w", pady=6)
        else:
            for k, (tx, _w, an) in enumerate(cols):
                tk.Label(g, text=tx, bg=TH.SOFT, fg=TH.MUTED, font=TH.FONT_B, anchor=an or "center").grid(row=0, column=k, sticky="ew", ipady=3, ipadx=4)
        for r, (state, t, name, pct, n, cells) in enumerate(rows, 1):
            d = _dot(g, state)
            d.grid(row=r, column=0, sticky="ew", pady=3)
            nm = tk.Label(g, text=_short(name, 40 if t else 48), bg=CARD, fg=TH.INK, font=TH.FONT_B, anchor="w", width=1)      # width=1: 글 길이와 관계없이 칸 너비대로
            nm.grid(row=r, column=1, sticky="ew", padx=4)
            if t:
                for w in (d, d.inner, *d.inner.winfo_children()):
                    w.config(cursor="hand2")
                    w.bind("<Button-1>", lambda e, t=t: self._state_menu(e, t))
                nm.config(cursor="hand2")
                nm.bind("<Double-Button-1>", lambda e, t=t: self.edit_task(t))
            f = tk.Frame(g, bg=CARD)
            f.grid(row=r, column=2, sticky="ew", padx=4)
            _bar(f, pct or 0, w=140, h=10, fill=BS.STATE_COL[state] if state in ("완료", "중지") else FILL).pack(side="left")
            tk.Label(f, text=f"{pct}%" if pct is not None else f"검측 {n}점", bg=CARD, fg=TH.INK, font=TH.FONT_B).pack(side="left", padx=(8, 0))
            for k, (tx, col) in enumerate(cells, 3):
                tk.Label(g, text=tx, bg=CARD, fg=col or TH.INK, font=TH.FONT, anchor=cols[k][2] or "center", width=1).grid(row=r, column=k, sticky="ew", padx=4)
        for w in _all(g):
            w.bind("<MouseWheel>", lambda e: self.mcv.yview_scroll(-1 if e.delta > 0 else 1, "units") if self.mid_rows.winfo_reqheight() > MID_H else None, add="+")

    def _table(self, st):
        for w in self.trows.winfo_children():
            w.destroy()
        for k, (_t, w) in enumerate(self.COLS):
            self.trows.grid_columnconfigure(k, minsize=w, weight=1 if k == 0 else 0)
        if st is not None:
            self.open_t.add(st["id"])
        r = 0
        for t in self._ordered(st):
            ps = [p for p in self.projs if p["task_id"] == t["id"]]
            if self.mine.get():
                ps = [p for p in ps if self._is_mine(p)]
                if not ps:
                    continue
            self._task_row(r, t, ps)
            r += 1
            if t["id"] in self.open_t or self.mine.get():
                for p in ps:
                    self._proj_row(r, t, p)
                    r += 1
        if r == 0:
            tk.Label(self.trows, text="표시할 과업이 없습니다.", bg=CARD, fg=TH.MUTED, font=TH.FONT).grid(
                row=0, column=0, columnspan=len(self.COLS), pady=20)
        for w in self.trows.winfo_children():
            w.bind("<MouseWheel>", lambda e: self.tcv.yview_scroll(-1 if e.delta > 0 else 1, "units"), add="+")

    def _cell(self, r, c, w, bg):
        w.grid(row=r, column=c, sticky="ew", pady=1, padx=1, ipady=3)

    def _task_row(self, r, t, ps):
        bg = TH.SOFT
        opened = t["id"] in self.open_t or self.mine.get()
        f = tk.Frame(self.trows, bg=bg)
        # 추가/삭제 버튼을 먼저 오른쪽에 고정 → 과업 이름이 길어도 항상 보임 (긴 이름은 … 로 줄임)
        ttk.Button(f, text="삭제", width=5, command=lambda t=t: self.del_dialog(t)).pack(side="right", padx=2)
        ttk.Button(f, text="추가", width=5, command=lambda t=t: self.add_project(t)).pack(side="right", padx=2)
        tg = tk.Label(f, text=("▼ " if opened else "▶ ") + _short(t["name"], 34), bg=bg, fg=TH.NAVY, font=TH.FONT_B,
                      cursor="hand2", anchor="w")
        tg.pack(side="left", padx=6)
        tg.bind("<Button-1>", lambda e, t=t: self.toggle(t["id"]))
        tg.bind("<Double-Button-1>", lambda e, t=t: self.edit_task(t))
        tk.Label(f, text=self.tst[t["id"]], bg=bg, fg=BS.STATE_COL[self.tst[t["id"]]], font=TH.FONT_B).pack(side="left", padx=(2, 4))
        if t.get("due"):
            tk.Label(f, text=f"준공 {t['due']}", bg=bg, fg=TH.MUTED, font=TH.FONT_S).pack(side="left", padx=4)
        self._cell(r, 0, f, bg)
        sums = [self.psum[p["id"]] for p in ps]
        for k, c in enumerate(BS.CATS, 1):
            stt = BS.group_status([s["cats"][c][0] for s in sums]) if sums else "작업전"
            self._cell(r, k, _dot(self.trows, stt, bg), bg)
        ws = []
        for s in sums:
            for w in s["workers"]:
                if w not in ws:
                    ws.append(w)
        self._cell(r, 4, tk.Label(self.trows, text=BS.workers_text(ws, 2), bg=bg, font=TH.FONT), bg)
        upd = max([t.get("updated") or ""] + [s["updated"] for s in sums])
        self._cell(r, 5, self.tf_cell(self.trows, t, bg), bg)
        self._cell(r, 6, tk.Label(self.trows, text=upd, bg=bg, fg=TH.MUTED, font=TH.FONT_S), bg)
        self._cell(r, 7, tk.Label(self.trows, text="", bg=bg), bg)

    def _proj_row(self, r, t, p):
        bg = CARD
        s = self.psum[p["id"]]
        f = tk.Frame(self.trows, bg=bg)
        lb = tk.Label(f, text=f"      - {_short(p['name'], 40)}", bg=bg, fg=TH.INK, font=TH.FONT, cursor="hand2")
        lb.pack(side="left")
        lb.bind("<Double-Button-1>", lambda e, p=p: self.edit_project(p))
        if s["done"]:
            tk.Label(f, text="✔", bg=bg, fg=BS.STATE_COL["완료"], font=TH.FONT_B).pack(side="left", padx=4)
        self._cell(r, 0, f, bg)
        for k, c in enumerate(BS.CATS, 1):
            stt, pct = s["cats"][c]
            d = _dot(self.trows, stt, bg)
            if stt == "진행중":
                tk.Label(d.inner, text=f" {pct}%", bg=bg, fg=TH.MUTED, font=TH.FONT_S).pack(side="left")
            self._cell(r, k, d, bg)
        self._cell(r, 4, tk.Label(self.trows, text=BS.workers_text(s["workers"], 2), bg=bg, font=TH.FONT), bg)
        self._cell(r, 6, tk.Label(self.trows, text=s["updated"], bg=bg, fg=TH.MUTED, font=TH.FONT_S), bg)
        b = tk.Button(self.trows, text="접속", bg=TH.ACCENT, fg="white", relief="flat", cursor="hand2", font=TH.FONT_B,
                      activebackground=TH.ACCENT_D, activeforeground="white", command=lambda p=p, t=t: self.open_project(t, p))
        b.grid(row=r, column=7, padx=4, pady=1)

    # ------------------------------------------------------------------ 동작
    def toggle(self, tid):
        if tid in self.open_t:
            self.open_t.discard(tid)
        else:
            self.open_t.add(tid)
        self._table(self._sel_task())

    def _task_form(self, title, t=None):
        """과업 칸 → {name, start, due} 또는 None (날짜가 틀리면 다시)"""
        t = t or {}
        val = [t.get("name") or "", t.get("start") or "", t.get("due") or ""]
        while True:
            d = _Form(self.root, title, list(zip(("과업 이름", "준공시작 (YYYY-MM-DD)", "준공마감 (YYYY-MM-DD)"), val)))
            if not d.result or not d.result[0].strip():
                return None
            val = [x.strip() for x in d.result]
            dt = [BS.norm_date(x) for x in val[1:]]
            if any(v and not n for v, n in zip(val[1:], dt)):
                messagebox.showwarning(title, "날짜를 2026-12-31 처럼 넣어 주세요.", parent=self.root)
            elif all(dt) and dt[0] > dt[1]:
                messagebox.showwarning(title, "준공마감이 준공시작보다 빠릅니다.", parent=self.root)
            else:
                return {"name": val[0], "start": dt[0], "due": dt[1]}

    def add_task(self):
        v = self._task_form("과업 추가")
        if v:
            self.open_t.add(self.store.add_task(**v))
            self.changed()

    def edit_task(self, t):
        v = self._task_form("과업 수정", t)
        if v:
            self.store.update_task(t["id"], **v)
            self.changed()

    def del_task(self, t):
        n = sum(1 for p in self.projs if p["task_id"] == t["id"])
        org = self.store.company()["org"]
        if messagebox.askyesno("과업 삭제", f"과업 '{t['name']}' (프로젝트 {n}개)을 목록에서 지울까요?\n"
                                         "(CAD Analysis 도면 DB 는 지우지 않습니다)\n" + (f"{org} 모든 사람의 과업 목록과 " if org else "") + "어플 과업 목록에서도 지워집니다 "
                                         "(어플에서 조사한 것이 있으면 그 기기에는 남음).", parent=self.root):
            self.store.delete_task(t["id"])
            self.changed()

    def add_project(self, t):
        d = _Form(self.root, f"프로젝트 추가 — {t['name']}", [("프로젝트(건물·시설) 이름", ""),
                                                          ("작업인원 (쉼표로)", self.user)])
        if d.result and d.result[0].strip():
            self.store.add_project(t["id"], d.result[0].strip(), d.result[1].strip())
            self.open_t.add(t["id"])
            self.changed()

    def edit_project(self, p):
        d = _Form(self.root, "프로젝트 수정", [("프로젝트 이름", p["name"]), ("작업인원 (쉼표로)", p.get("members") or "")])
        if d.result and d.result[0].strip():
            self.store.update_project(p["id"], name=d.result[0].strip(), members=d.result[1].strip())
            self.changed()

    def del_dialog(self, t):
        """과업 줄 [삭제] — 과업 안 프로젝트 고르기 (또는 과업 통째로)"""
        ps = [p for p in self.projs if p["task_id"] == t["id"]]
        w = tk.Toplevel(self.root)
        w.title(f"삭제 — {t['name']}")
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=12)
        f.pack()
        ttk.Label(f, text="지울 프로젝트를 고르세요 (여러 개: Ctrl+클릭)").pack(anchor="w")
        lb = tk.Listbox(f, selectmode="extended", width=40, height=min(12, max(4, len(ps))), font=TH.FONT_M)
        lb.pack(fill="x", pady=6)
        for p in ps:
            lb.insert("end", p["name"])
        b = ttk.Frame(f)
        b.pack(fill="x")

        def del_sel():
            sel = [ps[i] for i in lb.curselection()]
            if sel and messagebox.askyesno("프로젝트 삭제", "지울까요?\n" + "\n".join(p["name"] for p in sel)
                                           + "\n(CAD Analysis 도면 DB 는 지우지 않습니다)", parent=w):
                for p in sel:
                    self.store.delete_project(p["id"])
                w.destroy()
                self.changed()

        def del_task():
            w.destroy()
            self.del_task(t)
        ttk.Button(b, text="선택 프로젝트 삭제", command=del_sel).pack(side="left")
        ttk.Button(b, text="과업 통째로 삭제", command=del_task).pack(side="left", padx=6)
        ttk.Button(b, text="닫기", command=w.destroy).pack(side="right")
        w.geometry(f"+{self.root.winfo_rootx() + 260}+{self.root.winfo_rooty() + 220}")

    def open_project(self, t, p):
        w = self.wins.get(p["id"])
        if w is not None:
            try:
                w.root.lift()
                w.root.focus_force()
                return
            except tk.TclError:
                self.wins.pop(p["id"], None)
        from cad_analysis.survey.bdoi_app import open_project
        app = open_project(self.root, self.store, t, p, self.user, on_close=lambda pid=p["id"]: self._closed(pid))
        if app is not None:
            self.wins[p["id"]] = app
            if self.user not in [x.strip() for x in (p.get("members") or "").split(",")]:
                mem = ", ".join([x for x in [x.strip() for x in (p.get("members") or "").split(",")] if x] + [self.user])
                self.store.update_project(p["id"], members=mem)
            self.changed()

    def _closed(self, pid):
        self.wins.pop(pid, None)
        try:
            self.changed()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 어플과 과업 공유 (task_share.py)
    def changed(self):
        """과업 · 프로젝트를 바꾼 뒤: 다시 그리고 어플에도 보냄"""
        self.refresh()
        self.share()

    def reload(self):
        self.refresh()
        self.share()

    def _share_loop(self):
        if self._alive:
            self.share()
            self.root.after(SHARE_MS, self._share_loop)

    def share(self):
        if self._sh_run:
            self._sh_again = True
            return
        self._sh_run, self._sh_again, self._sh_done = True, False, None
        store = self.store

        def work():
            try:
                n = TS.sync_account(store)
                co = store.company()
                res = (f"☁ {co['org'] + ' · 어플' if co['org'] else '어플'}과 과업 공유 · {BS.now()[11:16]}" + (" · 회사 확인 대기" if co["wait"] else ""), n)
            except TS.NotReady as e:
                res = (f"☁ {e}", 0)
            except Exception as e:  # noqa: BLE001  — 공유가 안 돼도 PC 과업 관리는 그대로
                res = (f"☁ 과업 공유 안 됨 ({type(e).__name__}: {e})"[:90], 0)
            self._sh_done = res
        threading.Thread(target=work, daemon=True).start()
        self.root.after(150, self._share_wait)

    def _share_wait(self):
        if not self._alive:
            return
        if self._sh_done is None:
            self.root.after(150, self._share_wait)
            return
        txt, n = self._sh_done
        self._sh_run = False
        self.share_lb.config(text=txt)
        if n:
            self.refresh()
        if self._sh_again:
            self.share()

    def save(self):
        self.changed()
        self.status.config(text="저장되었습니다 — " + BS.now())

    def settings(self):
        cur = self.store.folder
        v = filedialog.askdirectory(parent=self.root, title="BDOI 데이터 폴더 (팀 공유 폴더로 바꾸면 같은 과업 현황을 같이 봄)",
                                    initialdir=cur)
        if not v:
            return
        self.cfg["bdoi_dir"] = v
        S.save(self.cfg)
        self.store = BS.Store(v)
        self.store.acct = TS.account()
        self.changed()

    def close(self):
        for w in list(self.wins.values()):
            try:
                if not w._confirm_discard():
                    return
                w.root.destroy()
            except tk.TclError:
                pass
        self._alive = False
        if self.on_close:
            self.on_close()
        self.root.destroy()


class _Form(tk.Toplevel):
    def __init__(self, master, title, fields):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        f = ttk.Frame(self, padding=14)
        f.pack()
        self.vars = []
        for r, (lab, val) in enumerate(fields):
            ttk.Label(f, text=lab).grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=val)
            e = ttk.Entry(f, textvariable=v, width=32)
            e.grid(row=r, column=1, pady=3, padx=(8, 0))
            if r == 0:
                e.focus_set()
            self.vars.append(v)
        b = ttk.Frame(f)
        b.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="확인", command=self.ok).pack(side="right")
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        self.geometry(f"+{master.winfo_rootx() + 200}+{master.winfo_rooty() + 160}")
        self.grab_set()
        self.wait_window()

    def ok(self):
        self.result = [v.get() for v in self.vars]
        self.destroy()


def open_window(master=None, user=""):
    """런처에서: open_window(launcher, 사용자) → Toplevel"""
    if master is None:
        root = tk.Tk()
        BdoiMain(root, user)
        root.mainloop()
        return None
    win = tk.Toplevel(master)
    return BdoiMain(win, user)
