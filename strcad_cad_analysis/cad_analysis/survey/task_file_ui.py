"""과업 보내기 · 받기 창 (BDOI Manager 메인) — 계산은 task_file.py

· [전체 보내기] [선택 보내기] → 과업 고르기 → 파일 하나(.strtask) → 폴더를 열어 퀵 쉐어로 보내기
· [받기] 또는 다운로드 폴더에 새 과업 파일이 오면 나타나는 알림 → 과업마다 무엇이 추가 · 수정 · 삭제됐는지 보고 덮어쓰기 · 합치기 · 받지 않기
· 표의 [받은 파일] 칸을 누르면 받은 기록 · 받기 전으로 되돌리기
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from cad_analysis import theme as TH
from cad_analysis.common import settings as S
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import task_file as TF

CARD, OUT_DIR = "#FFFFFF", os.path.join(os.path.expanduser("~"), "Documents", "StrCAD", "보낸 과업")
ICON = {"app": "📱", "pc": "💻"}
OP = {"add": ("추가", "#16a34a"), "mod": ("수정", "#d97706"), "del": ("삭제", "#dc2626")}


def when(at):
    """'2026-12-23 14:10:00' → '12-23 14:10' (올해가 아니면 '25-12-23 14:10')"""
    at = str(at or "")
    return at[5:16] if at[:4] == BS.now()[:4] else at[2:16]


def show_in_folder(path):
    """파일이 든 폴더를 열고 그 파일을 골라 둠"""
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def _win(master, title, w, h):
    d = tk.Toplevel(master)
    d.title(title)
    d.transient(master)
    d.configure(bg=TH.SURFACE)
    h = min(h, d.winfo_screenheight() - 120)
    d.geometry(f"{w}x{h}+{max(0, master.winfo_rootx() + (master.winfo_width() - w) // 2)}+{max(0, master.winfo_rooty() + 60)}")
    d.bind("<Escape>", lambda e: d.destroy())
    return d


def _scroll(parent):
    """세로로 넘기는 상자 → 안쪽 Frame"""
    f = tk.Frame(parent, bg=TH.SURFACE)
    f.pack(fill="both", expand=True)
    cv = tk.Canvas(f, bg=TH.SURFACE, highlightthickness=0)
    sb = ttk.Scrollbar(f, orient="vertical", command=cv.yview)
    cv.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    cv.pack(side="left", fill="both", expand=True)
    box = tk.Frame(cv, bg=TH.SURFACE)
    w = cv.create_window(0, 0, anchor="nw", window=box)
    box.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
    cv.bind("<Configure>", lambda e: cv.itemconfigure(w, width=e.width))

    def wheel(e):
        if box.winfo_reqheight() > cv.winfo_height():
            cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
    parent.winfo_toplevel().bind("<MouseWheel>", wheel)
    return box


def _big(parent, text, cmd):
    return tk.Button(parent, text=text, bg=TH.ACCENT, fg="white", activebackground=TH.ACCENT_D, activeforeground="white", relief="flat",
                     font=TH.FONT_B, padx=18, pady=5, cursor="hand2", command=cmd)


class TaskFileMixin:
    # ------------------------------------------------------------------ 단추 · 알림 · 표 칸
    def tf_buttons(self, tb):
        ttk.Button(tb, text="📤 전체 보내기", command=lambda: self.tf_send(True)).pack(side="left")
        ttk.Button(tb, text="☑ 선택 보내기", command=lambda: self.tf_send(False)).pack(side="left", padx=6)
        ttk.Button(tb, text="📥 받기", command=self.tf_receive).pack(side="left")
        self.tf_new = tk.Label(tb, text="", bg="#FEF3C7", fg="#92400E", font=TH.FONT_B, cursor="hand2", padx=10, pady=3)
        self._tf_path, self._tf_busy = "", False

    def tf_scan(self):
        """다운로드 폴더에 새 과업 파일이 왔으면 알림을 보임 (창으로 돌아올 때마다)"""
        fs = TF.new_files()
        self._tf_path = fs[0] if fs else ""
        if not fs:
            self.tf_new.pack_forget()
            return
        self.tf_new.config(text=f"📥 새로 받은 과업 파일: {os.path.basename(fs[0])[:44]}" + (f" 외 {len(fs) - 1}개" if len(fs) > 1 else "") + "  ▸ 열기")
        self.tf_new.bind("<Button-1>", lambda e: self.tf_receive(self._tf_path))
        self.tf_new.pack(side="left", padx=12)

    def tf_cell(self, parent, t, bg):
        """표의 [받은 파일] 칸 — 어플 · PC 에서 마지막으로 받은 날"""
        f = tk.Frame(parent, bg=bg)
        rx = self.rx.get(t["uid"]) or {}
        for r in sorted(rx.values(), key=lambda r: r["at"], reverse=True):
            tk.Label(f, text=f"{ICON[r['kind']]} {TF.KIND_KO[r['kind']]} {when(r['at'])}", bg=bg, fg=TH.ACCENT, font=TH.FONT_S, cursor="hand2").pack()
        if not rx:
            tk.Label(f, text="-", bg=bg, fg=TH.MUTED, font=TH.FONT_S).pack()
        else:
            for w in (f, *f.winfo_children()):
                w.bind("<Button-1>", lambda e, t=t: self.tf_history(t))
        return f

    # ------------------------------------------------------------------ 뒤에서 하기
    def tf_run(self, title, fn, done):
        """fn(progress) 을 뒤에서 돌리고 끝나면 done(결과). 그동안 '… 중' 창"""
        if self._tf_busy:
            return
        self._tf_busy = True
        d = _win(self.root, title, 440, 120)
        d.protocol("WM_DELETE_WINDOW", lambda: None)
        d.unbind("<Escape>")
        tk.Label(d, text=title + " …", bg=TH.SURFACE, fg=TH.INK, font=TH.FONT_B).pack(pady=(18, 4))
        lb = tk.Label(d, text="", bg=TH.SURFACE, fg=TH.MUTED, font=TH.FONT)
        lb.pack()
        bar = ttk.Progressbar(d, mode="indeterminate", length=380)
        bar.pack(pady=8)
        bar.start(15)
        d.grab_set()
        st = {"t": "", "r": None}

        def work():
            try:
                st["r"] = (True, fn(lambda t: st.update(t=t)))
            except TF.Bad as e:
                st["r"] = (False, str(e))
            except Exception as e:      # noqa: BLE001
                st["r"] = (False, f"{type(e).__name__}: {e}")
        threading.Thread(target=work, daemon=True).start()

        def wait():
            if not self._alive:
                return
            if st["r"] is None:
                lb.config(text=st["t"][:60])
                self.root.after(100, wait)
                return
            self._tf_busy = False
            d.destroy()
            ok, r = st["r"]
            if ok:
                done(r)
            else:
                messagebox.showerror(title, r, parent=self.root)
        wait()

    # ------------------------------------------------------------------ 보내기
    def tf_send(self, every):
        """과업 고르기 창 (every = 전체 보내기: 완료 · 중지만 빼고 모두 골라 둠)"""
        self._load()
        if not self.tasks:
            messagebox.showinfo("과업 보내기", "보낼 과업이 없습니다.", parent=self.root)
            return
        cur = self._sel_task()
        d = _win(self.root, "과업 보내기", 620, 560)
        tk.Label(d, text="보낼 과업 · 건물을 고르세요 (여러 개 가능)", bg=TH.SURFACE, fg=TH.INK, font=TH.FONT_L).pack(anchor="w", padx=16, pady=(14, 0))
        tk.Label(d, text="도면 · 검측 기록 · 스케치 · 사진이 모두 들어가서 받는 쪽에서 바로 이어서 조사할 수 있습니다.\n"
                         + ("완료 · 중지 과업은 빼 두었습니다. 필요하면 체크하세요." if every else "사진은 줄여서 보내고, 원본은 이 PC 에 그대로 있습니다."),
                 bg=TH.SURFACE, fg=TH.MUTED, font=TH.FONT, justify="left").pack(anchor="w", padx=16, pady=(2, 8))
        bot = tk.Frame(d, bg=TH.SURFACE)
        bot.pack(side="bottom", fill="x", padx=16, pady=12)
        mid = tk.Frame(d, bg=TH.SURFACE)
        mid.pack(fill="both", expand=True, padx=16)
        box = _scroll(mid)
        vs, bs, subs = {}, {}, {}                            # 과업 · 건물 체크 · 과업마다 (건물 줄 상자, 펴기 단추)
        for t in self._sort(self.tasks, lambda t: BS.norm_date(t.get("due")), self._worked, lambda t: t["name"]):
            st = self.tst[t["id"]]
            v = tk.BooleanVar(value=st not in ("완료", "중지") if every else bool(cur and cur["id"] == t["id"]))
            vs[t["id"]] = v
            ps = [p for p in self.projs if p["task_id"] == t["id"]]
            bs[t["id"]] = {p["id"]: tk.BooleanVar(value=v.get()) for p in ps}
            card = tk.Frame(box, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
            card.pack(fill="x", pady=2)
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x")
            tk.Checkbutton(row, text=t["name"] if len(t["name"]) < 40 else t["name"][:39] + "…", variable=v, bg=CARD, activebackground=CARD, fg=TH.INK,
                           font=TH.FONT_M, anchor="w", pady=5, highlightthickness=0, command=lambda k=t["id"]: whole(k)).pack(side="left", padx=6, fill="x", expand=True)
            if len(ps) > 1:                                  # 건물마다 고르기
                more = tk.Label(row, bg=CARD, fg=TH.ACCENT, font=TH.FONT_B, cursor="hand2", width=13, anchor="e")
                more.pack(side="right", padx=10)
                more.bind("<Button-1>", lambda e, k=t["id"]: fold(k))
                sub = tk.Frame(card, bg=CARD)
                for p in ps:
                    n = self.psum[p["id"]]["n"]
                    tk.Checkbutton(sub, text=p["name"] + (f"   (검측 {n}점)" if n else ""), variable=bs[t["id"]][p["id"]], bg=CARD, activebackground=CARD, fg=TH.INK,
                                   font=TH.FONT, anchor="w", highlightthickness=0, command=lambda k=t["id"]: one(k)).pack(fill="x", padx=(34, 6), pady=1)
                subs[t["id"]] = (sub, more)
            else:
                tk.Label(row, text=f"건물 {len(ps)}동", bg=CARD, fg=TH.MUTED, font=TH.FONT, width=13, anchor="e").pack(side="right", padx=10)
            tk.Label(row, text=st, bg=CARD, fg=BS.STATE_COL[st], font=TH.FONT_B).pack(side="right")

        def whole(k):                                        # 과업 체크 → 건물 모두
            for b in bs[k].values():
                b.set(vs[k].get())
            count()

        def one(k):                                          # 건물 체크 → 하나라도 있으면 과업도
            vs[k].set(any(b.get() for b in bs[k].values()))
            count()

        def fold(k):
            sub = subs[k][0]
            if sub.winfo_manager():
                sub.pack_forget()
            else:
                sub.pack(fill="x", pady=(0, 6))
            count()

        def pick(on):
            for v in [*vs.values(), *(b for x in bs.values() for b in x.values())]:
                v.set(on)
            count()

        def count():
            n = sum(v.get() for v in vs.values())
            nb = sum(b.get() for x in bs.values() for b in x.values())
            for k, (sub, more) in subs.items():
                q = sum(b.get() for b in bs[k].values())
                more.config(text=(f"{len(bs[k])}동 중 {q}동" if 0 < q < len(bs[k]) else f"건물 {len(bs[k])}동") + (" ▴" if sub.winfo_manager() else " ▾"))
            ok.config(text=f"과업 {n}건 · 건물 {nb}동 보내기" if n else "보낼 것을 고르세요", state="normal" if n else "disabled")

        def go():
            ids = [k for k, v in vs.items() if v.get()]
            blds = {p for k in ids for p, b in bs[k].items() if b.get()}
            d.destroy()
            self._tf_export(ids, blds)
        ttk.Button(bot, text="모두 고르기", command=lambda: pick(True)).pack(side="left")
        ttk.Button(bot, text="모두 빼기", command=lambda: pick(False)).pack(side="left", padx=6)
        ok = _big(bot, "보내기", go)
        ok.pack(side="right")
        ttk.Button(bot, text="취소", command=d.destroy).pack(side="right", padx=8)
        count()
        d.grab_set()
        self._tf_dlg = d
        d.vars, d.bvars, d.one, d.fold, d.go = vs, bs, one, fold, go

    def _tf_export(self, ids, blds):
        dirty = [w for w in self.wins.values() if getattr(w, "dirty", False)]
        if dirty and not messagebox.askyesno("과업 보내기", "열어 둔 프로젝트에 저장하지 않은 내용이 있습니다.\n저장한 것까지만 보냅니다. 계속할까요?", parent=self.root):
            return
        os.makedirs(OUT_DIR, exist_ok=True)
        names = []
        for t in self.tasks:
            if t["id"] in ids:
                ps = [p for p in self.projs if p["task_id"] == t["id"]]
                names.append(TF.file_label(t["name"], [p["name"] for p in ps if p["id"] in blds], len(ps)))
        path = os.path.join(OUT_DIR, TF.file_name(names))
        cfg = S.load()
        self.tf_run("과업 파일 만드는 중", lambda pr: TF.export(self.store, ids, path, cfg, self.user, progress=pr, blds=blds), lambda r: self._tf_sent(path, r))

    def _tf_sent(self, path, r):
        TF.mark_seen(path)
        show_in_folder(path)
        d = _win(self.root, "과업 보내기", 560, 330)
        tk.Label(d, text="✔ 보낼 파일을 만들었습니다", bg=TH.SURFACE, fg=TH.INK, font=TH.FONT_L).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(d, text=os.path.basename(path), bg=TH.SURFACE, fg=TH.ACCENT, font=TH.FONT_B, wraplength=520, justify="left").pack(anchor="w", padx=18)
        tk.Label(d, text=f"과업 {r['tasks']}건 · 건물 {r['bld']}동 · 검측 {r['rec']}점 · 사진 {r['ph']}장 · {r['size'] / 1048576:.1f} MB", bg=TH.SURFACE, fg=TH.MUTED, font=TH.FONT).pack(anchor="w", padx=18, pady=(0, 10))
        tk.Label(d, text="퀵 쉐어로 보내기\n"
                         "1. 방금 열린 폴더에서 골라진 파일을 마우스 오른쪽 단추로 누르기\n"
                         "2. [Quick Share로 보내기] → 받을 휴대폰 · 탭 · PC 고르기\n"
                         "    (메뉴에 없으면 Quick Share 창에 파일을 끌어다 놓기)\n"
                         "3. 받은 휴대폰에서: StrCAD › 현장조사 › [받기] 로 그 파일 고르기",
                 bg=CARD, fg=TH.INK, font=TH.FONT_M, justify="left", anchor="w", padx=14, pady=10, highlightthickness=1, highlightbackground=TH.LINE).pack(fill="x", padx=18)
        b = tk.Frame(d, bg=TH.SURFACE)
        b.pack(side="bottom", fill="x", padx=18, pady=12)
        _big(b, "확인", d.destroy).pack(side="right")
        ttk.Button(b, text="📂 폴더 다시 열기", command=lambda: show_in_folder(path)).pack(side="left")
        self._tf_dlg = d

    # ------------------------------------------------------------------ 받기
    def tf_receive(self, path=None):
        """과업 파일 고르기 → 비교 → 과업마다 정하기 → 넣기"""
        if self._tf_busy:
            return
        if not path:
            dirs = TF.download_dirs()
            path = filedialog.askopenfilename(parent=self.root, title="받은 과업 파일 고르기 (퀵 쉐어는 보통 다운로드 › Quick Share 에 저장)",
                                              initialdir=dirs[0] if dirs else None, filetypes=[("과업 파일", "*" + TF.EXT), ("모든 파일", "*.*")])
        if not path:
            return
        tmp = tempfile.mkdtemp(prefix="strtask_")
        cfg = next((w.cfg for w in self.wins.values()), None) or S.load()

        def work(pr):
            try:
                return TF.plan(self.store, path, cfg, tmp, progress=pr)
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                raise

        def done(pl):
            TF.mark_seen(path)
            self.tf_scan()
            self._tf_choose(pl, cfg, tmp)
        self.tf_run("받은 과업 살펴보는 중", work, done)

    def _tf_choose(self, pl, cfg, tmp):
        fr = pl["man"].get("from") or {}
        kind = "pc" if fr.get("kind") == "pc" else "app"
        d = _win(self.root, "과업 받기", 760, 640)

        def close():
            shutil.rmtree(tmp, ignore_errors=True)
            d.destroy()
        d.protocol("WM_DELETE_WINDOW", close)
        d.bind("<Escape>", lambda e: close())
        tk.Label(d, text=f"{ICON[kind]} {TF.KIND_KO[kind]}에서 받은 과업 {len(pl['tasks'])}건", bg=TH.SURFACE, fg=TH.INK, font=TH.FONT_L).pack(anchor="w", padx=16, pady=(14, 0))
        sub = " · ".join(x for x in (str(fr.get("dev") or ""), str(fr.get("who") or ""), str(pl["man"].get("created") or "").replace("T", " ")[:16] + " 에 보냄") if x)
        tk.Label(d, text=sub, bg=TH.SURFACE, fg=TH.MUTED, font=TH.FONT).pack(anchor="w", padx=16, pady=(0, 6))
        if pl["own"]:
            tk.Label(d, text="⚠ 이 PC 에서 보냈던 파일입니다. 덮어쓰면 보낸 때의 내용으로 돌아갑니다.", bg="#FEF3C7", fg="#92400E", font=TH.FONT_B, padx=10, pady=5).pack(fill="x", padx=16, pady=(0, 6))
        bot = tk.Frame(d, bg=TH.SURFACE)
        bot.pack(side="bottom", fill="x", padx=16, pady=12)
        mid = tk.Frame(d, bg=TH.SURFACE)
        mid.pack(fill="both", expand=True, padx=16)
        box = _scroll(mid)
        vs = {}
        for k, pt in enumerate(pl["tasks"]):
            vs[k] = self._tf_card(box, pt, TF.KIND_KO[kind], d)

        def go():
            acts = {k: v.get() for k, v in vs.items()}
            lost = [(pt["name"], sum(TF.count(TF.task_lines(pt))["me"].values())) for k, pt in enumerate(pl["tasks"]) if acts[k] == "over" and pt["local"]]
            lost = [x for x in lost if x[1]]
            if lost and not messagebox.askyesno("덮어쓰기", "이 PC 에서 바꾼 내용이 받은 내용으로 바뀝니다.\n\n" + "\n".join(f"· {n}: {c}건" for n, c in lost)
                                                + "\n\n덮어쓸까요? ([받은 파일] 칸에서 받기 전으로 되돌릴 수 있습니다)", parent=d):
                return
            if all(a == "skip" for a in acts.values()):
                close()
                return
            self._tf_apply(pl, acts, cfg, tmp, d)
        _big(bot, "정한 대로 받기", go).pack(side="right")
        ttk.Button(bot, text="취소", command=close).pack(side="right", padx=8)
        d.grab_set()
        self._tf_dlg = d
        d.vars, d.go, d.close = vs, go, close

    def _tf_card(self, box, pt, ko, d):
        c = tk.Frame(box, bg=CARD, highlightthickness=1, highlightbackground=TH.LINE)
        c.pack(fill="x", pady=4)
        h = tk.Frame(c, bg=CARD)
        h.pack(fill="x", padx=12, pady=(8, 2))
        v = tk.StringVar(value="skip" if pt["blocked"] else "merge")
        lines = TF.task_lines(pt)
        nothing = TF.same(pt)
        badge, col = ("받을 수 없음", TH.NG) if pt["blocked"] else ("새 과업", "#16a34a") if not pt["local"] else ("바뀐 것 없음", TH.MUTED) if nothing else ("이미 있는 과업", "#d97706")
        tk.Label(h, text=pt["name"], bg=CARD, fg=TH.INK, font=TH.FONT_L, wraplength=470, justify="left").pack(side="left")
        tk.Label(h, text=badge, bg=CARD, fg=col, font=TH.FONT_B).pack(side="left", padx=10)

        def note(t, fg=TH.INK, font=TH.FONT):
            tk.Label(c, text=t, bg=CARD, fg=fg, font=font, wraplength=680, justify="left").pack(anchor="w", padx=12)
        if pt["blocked"]:
            note(pt["blocked"], TH.NG)
            tk.Frame(c, bg=CARD, height=8).pack()
            return v
        if pt["total"]:
            note(TF.part_text(pt), TH.ACCENT, TH.FONT_B)
        if not pt["local"] or nothing:
            n = sum(int(b["sum"].get("rec") or 0) for b in pt["blds"])
            note(f"건물 {len(pt['blds'])}동 · 검측 {n}점" + (" · 받은 날짜만 적습니다" if nothing else ""), TH.MUTED)
        else:
            cn = TF.count(lines)
            g = tk.Frame(c, bg=CARD)
            g.pack(anchor="w", padx=12, pady=(2, 2))
            for r, (w, t) in enumerate((("them", f"{ko}에서 바뀐 것"), ("me", "이 PC에서 바뀐 것"))):
                tk.Label(g, text=t, bg=CARD, fg=TH.INK, font=TH.FONT_B, anchor="w", width=18).grid(row=r, column=0, sticky="w", pady=1)
                for j, (o, (n, oc)) in enumerate(OP.items(), 1):
                    q = cn[w][o]
                    tk.Label(g, text=f"{n} {q}", bg=CARD, fg=oc if q else TH.LINE2, font=TH.FONT_B, width=8, anchor="w").grid(row=r, column=j)
            both = sum(x["both"] for x in lines)
            if both:
                note(f"⚠ {both}건은 양쪽에서 모두 고쳤습니다. 합치면 나중에 고친 쪽이 남습니다.", "#92400E", TH.FONT_B)
            if pt["info"]:
                note("과업 정보: " + " · ".join(pt["info"]), TH.MUTED)
            for b in pt["blds"]:
                x = ([] if b["local"] else ["새 건물"]) + b["info"] + ([f"새 도면 {', '.join(b['new_sheets'][:4])}{' …' if len(b['new_sheets']) > 4 else ''}"] if b["new_sheets"] else []) \
                    + ([f"이 PC 에만 있는 도면 {len(b['only'])}장은 그대로 둡니다"] if b["only"] else [])
                if x:
                    note(f"{b['name']}: " + " · ".join(x), TH.MUTED)
            if ko == "PC":
                note("다른 PC 의 부재 분석(CAD Analysis) 결과는 비교하지 않고 이 PC 것을 그대로 둡니다.", TH.MUTED)
            if pt["extra"]:
                note(f"{'보내지 않은' if pt['total'] else '이 PC 에만 있는'} 건물은 그대로 둡니다: {', '.join(pt['extra'][:5])}", TH.MUTED)
            if lines:
                ttk.Button(g, text="자세히 보기", command=lambda: self._tf_detail(d, pt, ko)).grid(row=0, column=5, rowspan=2, padx=(16, 0))
        rb = tk.Frame(c, bg=CARD)
        rb.pack(fill="x", padx=8, pady=(4, 8))
        if not pt["local"] or nothing:
            opts = (("merge", "받기", ""), ("skip", "받지 않기", ""))
        else:
            opts = (("merge", "합치기", "양쪽 것을 모두 살리고, 같은 것은 나중에 고친 쪽"), ("over", "덮어쓰기", f"{ko} 내용으로 바꿈"), ("skip", "받지 않기", "이 PC 그대로"))
        for val, t, s in opts:
            tk.Radiobutton(rb, text=t + (f"  ({s})" if s else ""), value=val, variable=v, bg=CARD, activebackground=CARD, fg=TH.INK, font=TH.FONT_M, highlightthickness=0).pack(anchor="w")
        return v

    def _tf_detail(self, master, pt, ko):
        """바뀐 것 하나하나"""
        d = _win(master, f"바뀐 내용 — {pt['name']}", 900, 520)
        b = tk.Frame(d, bg=TH.SURFACE)
        b.pack(side="bottom", fill="x", padx=12, pady=8)
        ttk.Button(b, text="닫기", command=d.destroy).pack(side="right")
        tk.Label(b, text="수정 칸의 → 뒤가 고친 뒤의 값입니다.", bg=TH.SURFACE, fg=TH.MUTED, font=TH.FONT).pack(side="left")
        f = tk.Frame(d)
        f.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        cols = (("op", "구분", 60), ("t", "무엇", 210), ("sheet", "도면", 150), ("d", "바뀐 내용", 420))
        tv = ttk.Treeview(f, columns=[x[0] for x in cols], show="tree headings")
        tv.column("#0", width=40, stretch=False)
        for k, t, w in cols:
            tv.heading(k, text=t)
            tv.column(k, width=w, stretch=k == "d")
        sb = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        for o, (_n, c) in OP.items():
            tv.tag_configure(o, foreground=c)
        tv.tag_configure("h", font=TH.FONT_B)
        for w, t in (("them", f"{ko}에서 바뀐 것"), ("me", "이 PC에서 바뀐 것 (덮어쓰면 사라짐)")):
            for bl in pt["blds"]:
                ls = sorted((x for x in bl["lines"] if x["who"] == w), key=lambda x: ("add", "mod", "del").index(x["op"]))
                if ls:
                    n = tv.insert("", "end", values=("", bl["name"], "", f"{t} · {TF.count_txt(TF.count(ls)[w])}"), open=True, tags=("h",))
                    for x in ls:
                        tv.insert(n, "end", values=(OP[x["op"]][0], x["t"], x["sheet"], ("⚠ 양쪽 수정 · " if x["both"] else "") + x["d"]), tags=(x["op"],))
        d.grab_set()
        d.bind("<Destroy>", lambda e: master.grab_set() if e.widget is d and master.winfo_exists() else None)
        d.tv = tv
        self._tf_det = d

    def _tf_apply(self, pl, acts, cfg, tmp, dlg):
        opened, apps, reps = {}, [], []
        ids = {b["local"]["id"] for k, pt in enumerate(pl["tasks"]) if acts[k] != "skip" for b in pt["blds"] if b["local"] and b["f"]}
        for pid, w in list(self.wins.items()):               # 창이 열려 있는 프로젝트
            if pid not in ids:
                continue
            if getattr(w, "busy", False):
                messagebox.showwarning("과업 받기", "열어 둔 프로젝트에서 작업이 진행 중입니다. 끝난 뒤 다시 하세요.", parent=dlg)
                return
            if not w._confirm_discard():
                return

            def imp(f, w=w, **kw):
                rep = w._import_file(f, **kw)
                reps.append((w, rep))
                return rep
            opened[pid] = imp
            apps.append(w)
        dlg.destroy()

        def work(pr):
            try:
                return TF.apply(self.store, pl, acts, cfg, opened=opened, progress=pr)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        def done(res):
            S.save(cfg)
            for w, rep in reps:
                try:
                    w._after_mobile_import(rep)
                except tk.TclError:
                    pass
            self.changed()
            warn = [x for r in res for x in r["warn"]]
            txt = "\n".join(f"· {r['name']}: {r['act']}" + (f" ({r['txt']})" if r["txt"] else "") for r in res)
            (messagebox.showwarning if warn else messagebox.showinfo)("과업 받기", "받았습니다.\n\n" + txt + ("\n\n⚠ " + "\n⚠ ".join(warn[:6]) if warn else ""), parent=self.root)
        self.tf_run("과업 넣는 중", work, done)

    # ------------------------------------------------------------------ 받은 기록
    def tf_history(self, t):
        rs = TF.received(t["uid"])
        d = _win(self.root, f"받은 파일 — {t['name']}", 860, 380)
        b = tk.Frame(d, bg=TH.SURFACE)
        b.pack(side="bottom", fill="x", padx=12, pady=10)
        cols = (("at", "받은 때", 130), ("k", "어디서", 60), ("dev", "기기 · 보낸 사람", 150), ("act", "처리", 90), ("txt", "바뀐 것", 160), ("f", "파일", 250))
        tv = ttk.Treeview(d, columns=[x[0] for x in cols], show="headings")
        for k, h, w in cols:
            tv.heading(k, text=h)
            tv.column(k, width=w, stretch=k == "f")
        tv.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        for r in rs:
            tv.insert("", "end", values=(r["at"][:16], TF.KIND_KO.get(r["kind"], ""), " · ".join(x for x in (r["dev"], r["who"]) if x), r["act"], r["txt"], r["file"]))
        at = TF.undo_info(t["uid"])

        def undo():
            ids = {p["id"] for p in self.projs if p["task_id"] == t["id"]}
            if ids & set(self.wins):
                messagebox.showwarning("되돌리기", "이 과업의 프로젝트 창을 닫고 다시 하세요.", parent=d)
                return
            if messagebox.askyesno("되돌리기", f"{at[:16]} 에 받기 전 도면 · 기록으로 되돌릴까요?\n그 뒤에 이 PC 에서 한 작업도 함께 없어집니다.", parent=d):
                TF.undo(t["uid"])
                d.destroy()
                self.changed()
        if at:
            ttk.Button(b, text="↺ 받기 전으로 되돌리기", command=undo).pack(side="left")
        ttk.Button(b, text="닫기", command=d.destroy).pack(side="right")
        d.undo = undo
        self._tf_dlg = d
