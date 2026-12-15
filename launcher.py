"""
STR Design & Check  —  런처 메인 화면
· 헤더: 타이틀 / 로그인 상태 / [로그인] 버튼
· 3×3 모듈 카드 그리드 (로그인 전 잠금)
· CAD Analysis → DXF 분석기 창 실행
· Basic Design → 재료·부재 선택 후 부재별 기본 설계 (basic_design/)
· Report Design → 진단·검토 보고서 작성 도우미 (report_design/)
· Information → 건물정보 분석 — 주소·시설물·높이로 풍하중·지진하중·설하중 산정 (information/)
· BDOI Manager → 건축물 진단 현장조사 관리 (과업·프로젝트·작업자별 진행 → 현장조사 화면) · SPE Manager (준비 중)
· Structure Report → 구조계산서 작성 환경 (structure_report/) — 보고서 틀의 박스를 눌러 입력, Word 내보내기
· 하단 ver. 1.0.0
로그인: StrCAD 서버 계정 (cad_analysis/session.py ↔ 서버 auth_store.py) — 서버 주소를 비우면 이 PC 계정 (accounts.py)
· 서버 계정: 등급(최고관리자·관리자·일반) · 사용 기간 · 모듈 권한은 서버 관리자 페이지(http://서버:8780/admin)에서
· 모듈을 열고 닫을 때 사용 기록, 1분마다 '접속 중' 신호 (_track_open, SS.start_heartbeat)
"""

import sys, os, hashlib, threading, subprocess, webbrowser
from pathlib import Path

if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS);  WORK_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent; WORK_DIR = Path(__file__).parent

sys.path.insert(0, str(BASE_DIR))
for _d in (BASE_DIR / "strcad_cad_analysis", WORK_DIR / "strcad_cad_analysis"):     # cad_analysis 패키지 (라이선스 포함)
    if (_d / "cad_analysis").exists() and str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:                                    # 라이선스 (사용기간 · 체험판 · PC 고정)
    from cad_analysis import licensing as LC
    from cad_analysis.licensing_ui import LicenseDialog
except Exception as _e:                 # noqa: BLE001  — 라이선스 모듈이 없으면 실행하지 않음
    LC = None; _LIC_ERR = _e
try:                                    # 서버 로그인 세션 (회사 StrCAD 서버 · 협업 공용)
    from cad_analysis import session as SS
except Exception:                       # noqa: BLE001
    SS = None

# ── 팔레트 ────────────────────────────────────────────────
BG  = "#0f1520"; BG2 = "#141d2e"; BG3 = "#1a2540"
BG4 = "#1f2d4a"; BG5 = "#263556"
BDR = "#2c3f62"; BDR2 = "#3a5280"
ACC = "#1a56db"; ACCH = "#2563eb"; ACCD = "#1e40af"
GRN = "#15803d"; GRNH = "#16a34a"
RED = "#dc2626"; ORG = "#d97706"; BLU = "#3b82f6"
TXT = "#dde4f0"; TX2 = "#8fa3c0"; TX3 = "#546887"
WHI = "#f0f5ff"; DIS = "#3d5070"
VER = "ver. 1.0.0"

import accounts as ACC_DB          # 이 PC 계정 (서버 없이 쓸 때 · accounts.py)
def _dk(h, a=20): return "#{:02x}{:02x}{:02x}".format(
    max(0,int(h[1:3],16)-a), max(0,int(h[3:5],16)-a), max(0,int(h[5:7],16)-a))


# ── 로그인 다이얼로그 ─────────────────────────────────────
class LoginDlg(tk.Toplevel):
    """서버 주소가 있으면 StrCAD 서버 계정으로 (session.py), 비우면 이 PC 계정(accounts.py, 외부 판매·오프라인용)."""
    def __init__(self, parent):
        super().__init__(parent); self.result = None; self._job = None
        self.title("로그인"); self.configure(bg=BG2)
        self.resizable(False,False); self.transient(parent); self.grab_set()
        self._build()
        self.update_idletasks()
        px = parent.winfo_rootx()+parent.winfo_width()//2
        py = parent.winfo_rooty()+parent.winfo_height()//2
        self.geometry(f"380x470+{px-190}+{py-235}")
        self.bind("<Return>", lambda _: self._try())
        self.bind("<Escape>", lambda _: self.destroy())
        self.after(60, self._id.focus_set)
        self._check_server()

    def _build(self):
        hdr = tk.Frame(self, bg=ACCD, height=54); hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="🔐   로그인", font=("Malgun Gothic",14,"bold"),
                 bg=ACCD, fg=WHI).pack(expand=True)
        frm = tk.Frame(self, bg=BG2); frm.pack(fill="both", expand=True, padx=30, pady=16)
        def field(lbl, show=""):
            tk.Label(frm, text=lbl, font=("Malgun Gothic",9), bg=BG2, fg=TX2, anchor="w").pack(fill="x", pady=(10,3))
            e = tk.Entry(frm, font=("Malgun Gothic",11), bg=BG3, fg=TXT,
                         insertbackground=WHI, relief="flat", show=show,
                         highlightbackground=BDR, highlightthickness=1)
            e.pack(fill="x", ipady=8)
            e.bind("<FocusIn>",  lambda _: e.config(highlightbackground=ACCH))
            e.bind("<FocusOut>", lambda _: e.config(highlightbackground=BDR))
            return e
        self._id = field("아이디"); self._pw = field("비밀번호", "●")
        last = (SS.config().get("last_login") if SS else "") or ""
        if last: self._id.insert(0, last)
        # 서버 주소 (회사 서버 · Tailscale 주소) — 비우면 이 PC 계정
        tk.Label(frm, text="서버 (비우면 이 PC 계정으로)", font=("Malgun Gothic",8), bg=BG2, fg=TX3, anchor="w").pack(fill="x", pady=(10,2))
        sr = tk.Frame(frm, bg=BG2); sr.pack(fill="x")
        self._url = tk.Entry(sr, font=("Consolas",9), bg=BG3, fg=TX2, insertbackground=WHI, relief="flat",
                             highlightbackground=BDR, highlightthickness=1)
        self._url.pack(side="left", fill="x", expand=True, ipady=4)
        if SS: self._url.insert(0, SS.server_url())
        self._url.bind("<FocusOut>", lambda _: self._check_server(), add="+")
        self._srv = tk.StringVar(value="")
        self._srvl = tk.Label(frm, textvariable=self._srv, font=("Malgun Gothic",8), bg=BG2, fg=TX3, anchor="w",
                              wraplength=310, justify="left")
        self._srvl.pack(fill="x", pady=(2,0))
        self._err = tk.StringVar(); self._ok = tk.StringVar()
        tk.Label(frm, textvariable=self._err, font=("Malgun Gothic",8), bg=BG2, fg=RED, wraplength=310,
                 justify="left").pack(anchor="w", pady=(4,0))
        tk.Label(frm, textvariable=self._ok, font=("Malgun Gothic",8), bg=BG2, fg=GRNH, wraplength=310,
                 justify="left").pack(anchor="w")
        br = tk.Frame(frm, bg=BG2); br.pack(fill="x", pady=(8,0))
        def mkb(p, t, cmd, bg_, fg_):
            b = tk.Button(p, text=t, command=cmd, font=("Malgun Gothic",10,"bold"),
                          bg=bg_, fg=fg_, relief="flat", cursor="hand2", pady=8)
            b.bind("<Enter>", lambda _: b.config(bg=_dk(bg_)))
            b.bind("<Leave>", lambda _: b.config(bg=bg_)); return b
        mkb(br,"취소",self.destroy,BG3,TX2).pack(side="left", fill="x", expand=True, padx=(0,6))
        self._go = mkb(br,"로그인",self._try,ACC,WHI); self._go.pack(side="right", fill="x", expand=True)
        sg = tk.Frame(frm, bg=BG2); sg.pack(fill="x", pady=(10,0))
        tk.Label(sg, text="계정이 없으신가요?", font=("Malgun Gothic",9), bg=BG2, fg=TX3).pack(side="left")
        lk = tk.Label(sg, text="회원가입", font=("Malgun Gothic",9,"bold","underline"), bg=BG2, fg=BLU, cursor="hand2")
        lk.pack(side="left", padx=6); lk.bind("<Button-1>", lambda _: self._signup())

    def _bg(self, fn, done):
        """서버 통신은 뒤에서 (창이 멈추지 않게) → 끝나면 done(결과, 오류)"""
        box = {}
        def run():
            try: box["r"] = fn()
            except Exception as e: box["e"] = e      # noqa: BLE001
        t = threading.Thread(target=run, daemon=True); t.start()
        def poll():
            if t.is_alive(): self.after(80, poll); return
            try: done(box.get("r"), box.get("e"))
            except tk.TclError: pass
        self.after(80, poll)

    def _check_server(self):
        url = self._url.get().strip()
        if not SS or not url:
            self._srv.set("이 PC 계정으로 로그인합니다 (서버 없음 · 라이선스 키 방식)."); self._srvl.config(fg=TX3); return
        self._srv.set("서버 확인 중…"); self._srvl.config(fg=TX3)
        def done(r, e):
            if e: self._srv.set("● 서버에 연결되지 않습니다 — 이 PC에서 최근에 로그인했다면 오프라인으로 쓸 수 있습니다.\n"
                                "  (서버 PC가 켜져 있는지, 밖이면 Tailscale이 켜져 있는지 확인)"); self._srvl.config(fg=ORG)
            else: self._srv.set(f"● {r.get('name')} · {r.get('company')} 연결됨"); self._srvl.config(fg=GRNH)
        self._bg(lambda: SS.ping(url), done)

    def _signup(self):
        self.grab_release()
        dlg = SignupDlg(self, self._url.get().strip() if SS else ""); self.wait_window(dlg)
        try: self.grab_set()
        except tk.TclError: pass
        if dlg.result:
            self._id.delete(0,"end"); self._id.insert(0, dlg.result)
            self._pw.delete(0,"end"); self._pw.focus_set()
            self._err.set("")
            self._ok.set(dlg.message or "가입 완료! 비밀번호를 입력해 로그인하세요.")

    def _try(self):
        u = self._id.get().strip(); p = self._pw.get(); url = self._url.get().strip()
        if not u or not p: self._err.set("아이디와 비밀번호를 입력하세요."); return
        if not (SS and url):                                  # 이 PC 계정
            info = ACC_DB.authenticate(u, p)
            if info: self.result = info; self.destroy()
            else:
                self._err.set("아이디 또는 비밀번호가 틀렸습니다."); self._pw.delete(0,"end"); self._pw.focus_set()
            return
        self._err.set(""); self._ok.set("로그인 중…"); self._go.config(state="disabled")
        def done(sess, e):
            self._go.config(state="normal"); self._ok.set("")
            if e:
                self._err.set(str(e)); self._pw.delete(0,"end"); self._pw.focus_set(); return
            try:
                c = SS._rj(SS.CONF_PATH); c["last_login"] = u; SS._wj(SS.CONF_PATH, c)
            except Exception: pass
            us = sess["user"]
            self.result = {"id": us["login"], "name": us.get("name") or us["login"], "company": us.get("company", ""),
                           "role": us.get("role", "member"), "session": sess}
            self.destroy()
        self._bg(lambda: SS.login(u, p, url), done)


# ── 회원가입 다이얼로그 ───────────────────────────────────
class SignupDlg(tk.Toplevel):
    """server_url 이 있으면 서버에 가입 신청 (팀 코드가 맞으면 바로 사용, 아니면 관리자 승인 대기)"""
    def __init__(self, parent, server_url=""):
        super().__init__(parent); self.result = None; self.message = ""
        self._url = server_url
        self.title("회원가입"); self.configure(bg=BG2)
        self.resizable(False,False); self.transient(parent); self.grab_set()
        hdr = tk.Frame(self, bg=ACCD, height=54); hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="📝   회원가입", font=("Malgun Gothic",14,"bold"), bg=ACCD, fg=WHI).pack(expand=True)
        frm = tk.Frame(self, bg=BG2); frm.pack(fill="both", expand=True, padx=30, pady=14)
        self.e = {}
        if server_url:
            rows = [("id","아이디 *","영문·숫자 3~20자",""), ("pw","비밀번호 *","6자 이상","●"),
                    ("pw2","비밀번호 확인 *","","●"), ("name","이름 *","",""), ("dept","부서","",""),
                    ("email","이메일","",""), ("phone","연락처","",""),
                    ("team","팀 코드","관리자에게 받았으면 입력 → 바로 사용 (없으면 승인 대기)","")]
        else:
            rows = [("id","아이디 *","영문·숫자 4~20자",""), ("pw","비밀번호 *","영문+숫자 8자 이상","●"),
                    ("pw2","비밀번호 확인 *","","●"), ("name","이름 *","",""), ("company","회사","",""),
                    ("email","이메일","",""), ("phone","연락처","","")]
        for k,lbl,hint,show in rows:
            r = tk.Frame(frm, bg=BG2); r.pack(fill="x", pady=(6,0))
            tk.Label(r, text=lbl, font=("Malgun Gothic",9), bg=BG2, fg=TX2, width=12, anchor="w").pack(side="left")
            e = tk.Entry(r, font=("Malgun Gothic",10), bg=BG3, fg=TXT, insertbackground=WHI, relief="flat",
                         show=show, highlightbackground=BDR, highlightthickness=1, width=24)
            e.pack(side="left", fill="x", expand=True, ipady=5)
            e.bind("<FocusIn>",  lambda _, w=e: w.config(highlightbackground=ACCH))
            e.bind("<FocusOut>", lambda _, w=e: w.config(highlightbackground=BDR))
            self.e[k] = e
            if hint:
                tk.Label(frm, text=hint, font=("Malgun Gothic",7), bg=BG2, fg=TX3, anchor="e").pack(fill="x")
        if not server_url:
            self.e["id"].bind("<FocusOut>", lambda _: self._check_id(), add="+")
        self._err = tk.StringVar()
        tk.Label(frm, textvariable=self._err, font=("Malgun Gothic",8), bg=BG2, fg=RED, wraplength=300,
                 justify="left").pack(anchor="w", pady=(8,0))
        tk.Label(frm, text=(f"계정은 회사 서버({server_url})에 저장되며 비밀번호는 암호화(해시)되어 보관됩니다."
                            if server_url else "계정 정보는 이 PC에만 저장되며 비밀번호는 암호화(해시)되어 보관됩니다."),
                 font=("Malgun Gothic",7), bg=BG2, fg=TX3, wraplength=300, justify="left").pack(anchor="w")
        br = tk.Frame(frm, bg=BG2); br.pack(fill="x", pady=(10,0))
        for t,cmd,bg_,fg_,side in (("취소",self.destroy,BG3,TX2,"left"),("가입하기",self._ok,ACC,WHI,"right")):
            b = tk.Button(br, text=t, command=cmd, font=("Malgun Gothic",10,"bold"), bg=bg_, fg=fg_,
                          relief="flat", cursor="hand2", pady=8)
            b.pack(side=side, fill="x", expand=True, padx=(0,6) if side=="left" else 0)
        self.bind("<Return>", lambda _: self._ok()); self.bind("<Escape>", lambda _: self.destroy())
        self.update_idletasks()
        px = parent.winfo_rootx()+parent.winfo_width()//2; py = parent.winfo_rooty()+parent.winfo_height()//2
        w, h = 390, self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{px-w//2}+{max(py-h//2,0)}")
        self.after(60, self.e["id"].focus_set)

    def _check_id(self):
        u = self.e["id"].get().strip()
        if u and ACC_DB.exists(u): self._err.set("이미 사용 중인 아이디입니다.")
        elif u and not ACC_DB.ID_RE.match(u): self._err.set("아이디는 영문·숫자·_ . - 로 4~20자입니다.")
        else: self._err.set("")

    def _ok(self):
        v = {k: e.get() for k,e in self.e.items()}
        if v["pw"] != v["pw2"]:
            self._err.set("비밀번호 확인이 일치하지 않습니다."); self.e["pw2"].delete(0,"end"); self.e["pw2"].focus_set(); return
        if self._url:
            try:
                r = SS.signup(v["id"].strip(), v["pw"], v["name"].strip(), v.get("team", "").strip(),
                              v.get("email", ""), v.get("phone", ""), v.get("dept", ""), url=self._url)
            except Exception as e:                       # noqa: BLE001
                self._err.set(str(e)); return
            if r.get("pending"):
                messagebox.showinfo("가입 신청", r.get("message") or "관리자 승인 후 로그인할 수 있습니다.", parent=self)
                self.message = "가입 신청 완료 — 관리자가 승인하면 로그인할 수 있습니다."
            elif r.get("user", {}).get("role") == "owner":
                self.message = "가입 완료! 첫 가입자라 최고관리자가 되었습니다. 비밀번호를 입력해 로그인하세요."
            try:                                          # 가입하면서 받은 토큰은 쓰지 않음 (로그인 때 PC 등록)
                if r.get("token"): SS.api("api/logout", {}, token=r["token"], url=self._url, timeout=4)
            except Exception: pass
            self.result = r["user"]["login"]; self.destroy(); return
        try:
            u = ACC_DB.register(v["id"], v["pw"], v["name"], v["company"], v["email"], v["phone"])
        except ACC_DB.AccountError as e:
            self._err.set(str(e)); return
        except OSError as e:
            self._err.set(f"저장하지 못했습니다: {e}"); return
        self.result = u["id"]; self.destroy()


# ── 모듈 카드 ─────────────────────────────────────────────
class ModCard(tk.Frame):
    def __init__(self, parent, title, subtitle, icon, badge=None, locked=True, on_click=None):
        super().__init__(parent)
        self._t=title; self._s=subtitle; self._i=icon
        self._badge=badge; self._locked=locked; self._cb=on_click; self._why=""
        self._draw()

    def _draw(self):
        for w in self.winfo_children(): w.destroy()
        lk = self._locked
        bg = BG3 if lk else BG4; bdr = BDR if lk else BDR2
        self.configure(bg=bg, highlightbackground=bdr, highlightthickness=1,
                       cursor="arrow" if lk else "hand2")
        inn = tk.Frame(self, bg=bg); inn.pack(fill="both", expand=True, padx=16, pady=14)
        top = tk.Frame(inn, bg=bg); top.pack(fill="x")
        tk.Label(top, text=self._i, font=("Segoe UI Emoji",26),
                 bg=bg, fg=ACCH if not lk else DIS).pack(side="left")
        if lk:
            tk.Label(top, text="🔒", font=("Segoe UI Emoji",13), bg=bg, fg=DIS).pack(side="right", anchor="n")
            if self._why:
                tk.Label(inn, text=self._why, font=("Malgun Gothic",8,"bold"), bg=bg, fg=ORG,
                         anchor="w").pack(fill="x", side="bottom")
        elif self._badge:
            tk.Label(top, text=f"  {self._badge}  ", font=("Malgun Gothic",7,"bold"),
                     bg=BLU, fg=WHI).pack(side="right", anchor="n")
        tk.Label(inn, text=self._t, font=("Malgun Gothic",12,"bold"),
                 bg=bg, fg=TXT if not lk else DIS, anchor="w").pack(fill="x", pady=(10,3))
        if self._s:
            tk.Label(inn, text=self._s, font=("Malgun Gothic",8),
                     bg=bg, fg=TX2 if not lk else DIS,
                     anchor="w", justify="left", wraplength=180).pack(fill="x")
        if not lk:
            tk.Frame(inn, bg=bg, height=6).pack()
            tk.Frame(inn, bg=ACC, height=2).pack(fill="x", side="bottom")
        ws = [self, inn] + inn.winfo_children()
        if not lk:
            for w in ws:
                w.bind("<Button-1>", self._click)
                w.bind("<Enter>",    self._hon)
                w.bind("<Leave>",    self._hoff)
        else:
            for w in ws: w.bind("<Button-1>", self._shake)

    def _click(self, _=None):
        if self._cb: self._cb()
    def _shake(self, _=None):
        orig = self.cget("highlightbackground")
        self.configure(highlightbackground=RED)
        self.after(180, lambda: self.configure(highlightbackground=orig))
    def _hon(self, _=None):
        self.configure(bg=BG5, highlightbackground=ACCH); self._tint(BG5)
    def _hoff(self, _=None):
        self.configure(bg=BG4, highlightbackground=BDR2); self._tint(BG4)
    def _tint(self, c):
        def rec(w):
            try:
                if not isinstance(w,(tk.Button,ttk.Widget)): w.configure(bg=c)
            except: pass
            for ch in w.winfo_children(): rec(ch)
        rec(self)
        for ch in self.winfo_children():
            for cc in ch.winfo_children():
                if isinstance(cc,tk.Frame) and cc.winfo_height()<=2:
                    try: cc.configure(bg=ACC)
                    except: pass
    def unlock(self): self._locked=False; self._why=""; self._draw()
    def lock(self, why=""): self._locked=True; self._why=why; self._draw()


# ── 메인 런처 ─────────────────────────────────────────────
class Launcher(tk.Tk):
    _MODS = [
        ("basic_design","Basic Design", "RC·Steel 부재별\n기본 설계", "📐","NEW", 0,0),
        ("2d_design",   "2D Design",    "2D 도면 작업",       "✏️","NEW", 0,1),
        ("information", "Information",  "건물정보 분석\n풍·지진·설하중", "🏢","NEW", 0,2),
        ("cad_analysis","CAD Analysis", "DXF 구조도면 분석",  "🔍",None,  1,0),
        ("auto_table",  "Auto Table",   "보·기둥·슬래브·벽\n배근표 자동 작성", "📊","NEW", 1,1),
        ("report_design","Report Design","진단·검토 보고서\n작성 도우미", "📝","NEW", 1,2),
        ("bdoi",        "BDOI Manager", "건축물 진단 현장조사 관리\nBuilding Diagnosis On-site Inspection", "🏗","NEW", 2,0),
        ("csi",         "Structure Report", "구조계산서 작성\nStructural Calculation Report", "📑","NEW", 2,1),   # 라이선스 키는 예전 'csi' 그대로
        ("spe",         "SPE Manager",  "내진성능평가 관리\nSeismic Performance Evaluation", "🌐","준비중", 2,2),
    ]
    def __init__(self):
        super().__init__()
        self.title("STR Design & Check")
        self.geometry("960x780"); self.minsize(820,680)
        self.configure(bg=BG); self.resizable(True,True)
        self._user = ""; self._cards = {}; self._lic = None
        self._sess = None; self._open = {}          # 서버 세션 · 열려 있는 모듈 창 {창: (모듈id, 사용기록)}
        self._build(); self._center()
        self.protocol("WM_DELETE_WINDOW", self._quit)
        try:
            from cad_analysis import theme as _TH; _TH.set_icon(self)
        except Exception: pass
        if LC is None:
            self.after(300, lambda: (messagebox.showerror("라이선스", f"라이선스 모듈을 불러오지 못했습니다.\n{_LIC_ERR}",
                                                          parent=self), self.destroy()))

    def _build(self):
        self._build_hdr()
        tk.Frame(self, bg=BDR, height=1).pack(fill="x")
        self._build_grid()
        tk.Frame(self, bg=BDR, height=1).pack(fill="x", side="bottom")
        self._build_ftr()

    def _build_hdr(self):
        hdr = tk.Frame(self, bg=BG2, height=76); hdr.pack(fill="x"); hdr.pack_propagate(False)
        lf = tk.Frame(hdr, bg=BG2); lf.pack(side="left", padx=32, pady=14)
        tk.Label(lf, text="STR Design & Check",
                 font=("Malgun Gothic",18,"bold"), bg=BG2, fg=WHI).pack(anchor="w")
        tk.Label(lf, text="Structural Design & Analysis Platform",
                 font=("Malgun Gothic",8), bg=BG2, fg=TX3).pack(anchor="w", pady=(2,0))
        rf = tk.Frame(hdr, bg=BG2); rf.pack(side="right", padx=28, pady=20)
        self._licb = tk.Button(rf, text="라이선스 확인 중…", font=("Malgun Gothic",9,"bold"), bg=BG4, fg=TX2,
                               relief="flat", cursor="hand2", padx=10, pady=4, command=self._license_dialog)
        self._admb = tk.Button(rf, text="⚙ 관리자", font=("Malgun Gothic",9,"bold"), bg=BG4, fg=WHI,
                               relief="flat", cursor="hand2", padx=10, pady=4, command=self._admin_page)
        self._sv = tk.StringVar(value="로그인 후 이용하세요")
        self._svl = tk.Label(rf, textvariable=self._sv, font=("Malgun Gothic",9), bg=BG2, fg=TX2)
        self._svl.pack(side="left", padx=(0,18))          # 라이선스 버튼은 로그인 후 이 앞에 표시
        self._lb = tk.Button(rf, text="  로그인  ",
                             font=("Malgun Gothic",10,"bold"),
                             bg=ACC, fg=WHI, relief="flat", cursor="hand2",
                             padx=18, pady=6, command=self._toggle)
        self._lb.pack(side="left")
        self._lb.bind("<Enter>", lambda _: self._lb.config(bg=ACCH))
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=GRNH if self._user else ACC))

    def _build_grid(self):
        outer = tk.Frame(self, bg=BG); outer.pack(fill="both", expand=True, padx=32, pady=24)
        for c in range(3): outer.columnconfigure(c, weight=1, uniform="c")
        for r in range(3): outer.rowconfigure(r, weight=1, uniform="r")
        for mid,title,sub,icon,badge,row,col in self._MODS:
            card = ModCard(outer, title=title or "─", subtitle=sub, icon=icon,
                           badge=badge, locked=True,
                           on_click=self._mkcb(mid))
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
            self._cards[mid] = card

    def _build_ftr(self):
        ftr = tk.Frame(self, bg=BG2, height=38); ftr.pack(fill="x", side="bottom"); ftr.pack_propagate(False)
        tk.Label(ftr, text=VER, font=("Consolas",10,"bold"), bg=BG2, fg=TX3).pack(side="right", padx=28)
        tk.Label(ftr, text="© 2025  STR Engineering", font=("Malgun Gothic",8), bg=BG2, fg=TX3).pack(side="left",padx=24)
        self._ftr_lic = tk.StringVar(value="")
        tk.Label(ftr, textvariable=self._ftr_lic, font=("Malgun Gothic",8), bg=BG2, fg=TX2).pack(side="left",padx=8)

    def _toggle(self):
        if self._user:
            if messagebox.askyesno("로그아웃", f"{self._user} 님\n로그아웃 하시겠습니까?", parent=self):
                self._logout()
        else:
            dlg = LoginDlg(self); self.wait_window(dlg)
            if dlg.result: self._login(dlg.result)

    def _login(self, info):
        if isinstance(info, str): info = {"id": info, "name": info}
        uid = info["id"]; self._user = uid; self._uinfo = info
        self._sess = info.get("session")
        nm = info.get("name") or uid
        role = {"owner": " · 최고관리자", "admin": " · 관리자"}.get(info.get("role"), "") if self._sess else ""
        self._sv.set(f"👤  {nm} 님" + (f" · {info['company']}" if info.get("company") else "") + role)
        self._lb.config(text="  로그아웃  ", bg=GRNH)
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=GRNH))
        # 라이선스(서버 계정이면 사용 기간·모듈 권한)는 로그인 후에 확인·표시
        self._licb.pack(side="left", padx=(0,14), before=self._svl)
        if self._sess and SS.is_admin(self._sess) and not self._sess.get("offline"):
            self._admb.pack(side="left", padx=(0,8), before=self._licb)
        self._lic = self._status()
        self._apply_license()
        st = self._lic or {}
        if self._sess:
            SS.start_heartbeat(lambda: sorted({m for m, _ in self._open.values()}))
            self.after(5000, self._poll_session)
            if self._sess.get("offline"):
                self.after(150, lambda: messagebox.showwarning("오프라인 로그인",
                    f"{nm} 님, 서버에 연결되지 않아 오프라인으로 로그인했습니다.\n\n{st.get('message','')}\n\n"
                    "협업(서버 공유)은 서버에 연결된 뒤 다시 로그인하면 쓸 수 있습니다.", parent=self))
                return
        if st.get("ok"):
            msg = f"환영합니다, {nm} 님!\n\n" + ("사용 권한: " if self._sess else "라이선스: ") + st.get('message','')
            dl = st.get("days_left")
            if self._sess and dl is not None and dl <= 14:
                msg += f"\n\n⚠ 사용 기간이 {dl}일 남았습니다. 관리자에게 연장을 요청하세요."
            elif not self._sess and LC.should_warn(st):
                msg += ("\n\n⚠ " + (f"체험판이 {st['days_left']}일 남았습니다." if st["state"] == "trial"
                                      else f"라이선스 만료까지 {st['days_left']}일 남았습니다.")
                        + "\n상단 라이선스 버튼에서 키를 등록·연장할 수 있습니다.")
            self.after(150, lambda: messagebox.showinfo("로그인 성공", msg, parent=self))
        elif self._sess:
            self.after(150, lambda: messagebox.showwarning("사용 불가", st.get("message", ""), parent=self))
        else:
            self.after(150, lambda: (messagebox.showwarning("라이선스 필요",
                f"환영합니다, {nm} 님!\n\n{st.get('message','라이선스가 필요합니다.')}\n라이선스 키를 등록하세요.", parent=self),
                self._license_dialog()))

    def _status(self):
        """서버 계정이면 서버 권한표, 아니면 이 PC 라이선스 키"""
        if self._sess: return SS.license_status(self._sess)
        return LC.status() if LC is not None else {}

    def _poll_session(self):
        """서버에서 권한이 바뀌었거나(기간·모듈) 계정이 중지되면 바로 반영"""
        if not self._sess: return
        if SS.take_changed():
            self._lic = self._status(); self._apply_license()
            if self._sess.get("revoked"):
                why = self._sess["revoked"]
                self._logout(remote=True)
                messagebox.showwarning("로그아웃", f"서버에서 로그인이 끊겼습니다.\n\n{why}", parent=self)
                return
            st = self._lic
            self._ftr_lic.set("사용 권한이 바뀌었습니다 — " + st.get("message", "").replace("\n", " "))
        self.after(5000, self._poll_session)

    def _admin_page(self):
        if self._sess: webbrowser.open(self._sess["url"] + "admin/")

    def _quit(self):
        if self._open and not messagebox.askyesno("종료", "열려 있는 모듈 창도 모두 닫힙니다. 종료할까요?", parent=self):
            return
        for w, (_, h) in list(self._open.items()):
            if SS: SS.usage_end(h)
        if self._sess and SS:
            try: SS.stop_heartbeat(closing=True)
            except Exception: pass
        self.destroy()

    # ── 라이선스 (로그인 후에만 표시) ───────────────────────
    def _apply_license(self):
        st = self._lic or {}
        if not self._user:
            self._ftr_lic.set("")
        elif self._sess and st:
            ok = st.get("ok")
            self._licb.config(text=SS.short_text(st), bg=(GRN if st.get("state") == "server" else ORG) if ok else RED, fg=WHI)
            self._ftr_lic.set(("사용 권한: " + st.get("message","").replace("\n"," ")) if ok else st.get("message", ""))
        elif LC is not None and st:
            ok = st.get("ok")
            self._licb.config(text=LC.short_text(st),
                              bg=(GRN if st.get("state") == "licensed" else ORG) if ok else RED, fg=WHI)
            self._ftr_lic.set(("라이선스: " + st.get("message","").replace("\n"," ")) if ok
                              else "라이선스 없음 — 상단 '라이선스'에서 등록")
        for mid, c in self._cards.items():
            if not self._user:
                c.lock(); continue
            if self._sess:
                if SS.allows(st, mid): c.unlock()
                else: c.lock("사용 불가" if not st.get("ok") else "권한 없음")
            elif LC is not None and LC.allows(st, mid): c.unlock()
            else: c.lock("라이선스 필요" if not st.get("ok") else "라이선스 미포함")

    def _license_dialog(self):
        if self._sess:                                   # 서버 계정: 권한 보기 (변경은 관리자 페이지)
            st = self._lic or {}; g = self._sess["grant"]
            mods = g.get("modules") or []
            mtxt = "전체" if "*" in mods else ", ".join(LC.MODULES.get(m, m) for m in mods) if LC else ", ".join(mods)
            messagebox.showinfo("사용 권한",
                f"서버: {self._sess['url']}\n업체: {g.get('company','')}\n계정: {g.get('name')} ({g.get('login')}) · "
                f"{ {'owner':'최고관리자','admin':'관리자'}.get(g.get('role'),'일반') }\n\n"
                f"사용 기간: {g.get('expires') or '제한 없음'}\n사용 모듈: {mtxt}\n\n{st.get('message','')}\n\n"
                "기간 연장·모듈 추가는 관리자에게 요청하세요.", parent=self)
            return
        if LC is None: return
        dlg = LicenseDialog(self, self._lic)
        self.wait_window(dlg)
        self._lic = LC.status(); self._apply_license()

    def _module_ok(self, mid):
        self._lic = self._status()                                # 사용 중 만료도 확인
        self._apply_license()
        if self._sess:
            if SS.allows(self._lic, mid): return True
            st = self._lic or {}
            messagebox.showwarning("사용 권한", (st.get("message") if not st.get("ok") else
                                   "이 모듈은 사용 권한이 없습니다.\n관리자에게 권한 추가를 요청하세요."), parent=self)
            return False
        if LC is not None and LC.allows(self._lic, mid): return True
        self._license_dialog()
        return LC is not None and LC.allows(self._lic or {}, mid)

    def _logout(self, remote=False):
        if self._sess and SS:
            for w, (_, h) in list(self._open.items()): SS.usage_end(h)
            self._open.clear()
            if not remote: SS.logout()
            else: SS.stop_heartbeat()
        self._sess = None
        self._user = ""; self._lic = None
        self._licb.pack_forget(); self._admb.pack_forget()
        self._sv.set("로그인 후 이용하세요")
        self._lb.config(text="  로그인  ", bg=ACC)
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=ACC))
        self._apply_license()

    def _toplevels(self):
        return {w for w in self.winfo_children() if isinstance(w, tk.Toplevel)}

    def _track_open(self, mid, before):
        """모듈을 연 뒤 새로 생긴 창마다 사용 기록 시작 → 창이 닫히면 끝 (서버 관리자 페이지 '프로그램 사용')"""
        if not (self._sess and SS) or self._sess.get("offline"): return
        for w in self._toplevels() - before:
            if w in self._open: continue
            self._open[w] = (mid, SS.usage_start(mid))
            def gone(ev, w=w):
                if ev.widget is w and w in self._open:
                    SS.usage_end(self._open.pop(w)[1])
            w.bind("<Destroy>", gone, add="+")

    def _mkcb(self, mid):
        def _h():
            if not self._user: return
            if not self._module_ok(mid): return
            before = self._toplevels()
            try: self._open_mod(mid)
            finally: self._track_open(mid, before)
        return _h

    def _open_mod(self, mid):
        if   mid == "cad_analysis":  self._open_cad()
        elif mid == "basic_design":  self._open_basic()
        elif mid == "2d_design":     self._open_2d()
        elif mid == "information":   self._open_information()
        elif mid == "auto_table":    self._open_auto_table()
        elif mid == "report_design": self._open_report()
        elif mid == "bdoi":          self._open_bdoi()
        elif mid == "csi":           self._open_structure_report()
        elif mid == "spe":           messagebox.showinfo("준비 중", f"{dict((m[0], m[1]) for m in self._MODS)[mid]} 은(는) 준비 중입니다.\n먼저 BDOI Manager 부터 사용하세요.", parent=self)
        else:                        messagebox.showinfo("준비 중","해당 모듈 준비 중입니다.", parent=self)

    def _open_cad(self):
        """CAD Analysis (strcad_cad_analysis/cad_analysis) 실행.
        필요한 패키지가 없으면 이유를 보여 주고 설치를 제안한다 (구버전으로 몰래 넘어가지 않음)."""
        pkg_dir = None
        for d in (BASE_DIR / "strcad_cad_analysis", WORK_DIR / "strcad_cad_analysis", BASE_DIR, WORK_DIR):
            if (d / "cad_analysis" / "app.py").exists():
                pkg_dir = d; break
        if pkg_dir is not None:
            if str(pkg_dir) in sys.path: sys.path.remove(str(pkg_dir))
            sys.path.insert(0, str(pkg_dir))              # 항상 이 폴더의 최신 cad_analysis 를 먼저 사용
        for attempt in (1, 2):
            try:
                import cad_analysis
                from cad_analysis.app import open_window
                break
            except ImportError as e:
                missing = getattr(e, "name", None) or str(e)
                if attempt == 1 and not getattr(sys, "frozen", False) and missing and "cad_analysis" not in missing:
                    if messagebox.askyesno("CAD Analysis — 패키지 필요",
                            f"CAD Analysis 실행에 필요한 파이썬 패키지가 없습니다: {missing}\n\n"
                            f"지금 설치할까요? (pip install -r requirements.txt)\n\n파이썬: {sys.executable}", parent=self):
                        if self._pip_install():
                            for k in [k for k in sys.modules if k == "cad_analysis" or k.startswith("cad_analysis.")]:
                                sys.modules.pop(k, None)
                            continue
                if messagebox.askyesno("CAD Analysis 실행 오류",
                        f"CAD Analysis를 불러오지 못했습니다.\n({e})\n\n"
                        f"폴더: {pkg_dir}\n파이썬: {sys.executable}\n\n"
                        "터미널에서  pip install -r requirements.txt  실행 후 다시 시도하세요.\n\n"
                        "구버전 DXF 분석기로 대신 열까요?", parent=self):
                    return self._open_cad_legacy()
                return
        try:
            from cad_analysis import __version__ as _cv
            app = open_window(self)                     # Toplevel로 열림
            win = app.root
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            win.title(f"StrCAD - CAD Analysis v{_cv}  ─  {nm}")
            win.minsize(1000, 640)
            win.lift(); win.focus_force()
        except Exception as e:
            import traceback
            messagebox.showerror("CAD Analysis 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_bdoi(self):
        """BDOI Manager (건축물 진단 현장조사 관리) — 메인 화면 → 프로젝트 [접속] = 현장조사 화면 (CAD Analysis 기반)"""
        try:
            from cad_analysis.bdoi_main import open_window as _bdoi
        except ImportError as e:
            messagebox.showerror("BDOI Manager", f"BDOI Manager 를 불러오지 못했습니다.\n({e})\n\n"
                                 "터미널에서  pip install -r requirements.txt  실행 후 다시 시도하세요.", parent=self)
            return
        try:
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            app = _bdoi(self, nm)
            app.root.lift(); app.root.focus_force()
        except Exception as e:
            import traceback
            messagebox.showerror("BDOI Manager 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _pip_install(self):
        req = BASE_DIR / "requirements.txt"
        cmd = [sys.executable, "-m", "pip", "install"] + (["-r", str(req)] if req.exists()
                                                         else ["ezdxf", "pillow", "tkinterdnd2", "openpyxl", "numpy"])
        self.config(cursor="watch"); self.update()
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except Exception as e:
            messagebox.showerror("설치 실패", str(e), parent=self); return False
        finally:
            self.config(cursor="")
        if r.returncode != 0:
            messagebox.showerror("설치 실패", (r.stderr or r.stdout)[-1500:], parent=self); return False
        import importlib; importlib.invalidate_caches()
        return True

    def _open_cad_legacy(self):
        win = tk.Toplevel(self)
        win.title(f"CAD Analysis  ─  {self._user}")
        win.geometry("920x700"); win.minsize(740,560)
        win.configure(bg="#0d1117"); win.lift(); win.focus_force()
        CadPanel(win, username=self._user)

    def _open_report(self):
        """Report Design (report_design/report_assistant.py) — 한글 보고서 작성 도우미"""
        for d in (BASE_DIR / "report_design", WORK_DIR / "report_design"):
            if (d / "report_assistant.py").exists():
                if str(d) in sys.path: sys.path.remove(str(d))
                sys.path.insert(0, str(d)); break
        for attempt in (1, 2):
            try:
                from report_assistant import open_report_design
                break
            except ImportError as e:
                missing = getattr(e, "name", None) or str(e)
                if attempt == 1 and not getattr(sys, "frozen", False) and missing and "report_" not in missing:
                    if messagebox.askyesno("Report Design — 패키지 필요",
                            f"Report Design 실행에 필요한 파이썬 패키지가 없습니다: {missing}\n\n"
                            f"지금 설치할까요? (pip install -r requirements.txt)", parent=self):
                        if self._pip_install():
                            continue
                messagebox.showerror("Report Design 실행 오류",
                    f"Report Design을 불러오지 못했습니다.\n({e})\n\nreport_design 폴더와 "
                    "pip install python-docx olefile pywin32 를 확인하세요.", parent=self)
                return
        try:
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            app = open_report_design(self, username=nm)
            app.root.title(f"StrCAD - Report Design  ─  {nm}")
        except Exception as e:
            import traceback
            messagebox.showerror("Report Design 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_structure_report(self):
        """Structure Report (structure_report/) — 구조계산서 작성 환경"""
        try:
            from structure_report import open_structure_report
        except ImportError as e:
            messagebox.showerror("Structure Report", f"structure_report 폴더를 찾을 수 없습니다.\n{e}", parent=self)
            return
        try:
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            app = open_structure_report(self, username=nm)
            app.root.lift(); app.root.focus_force()
        except Exception as e:
            import traceback
            messagebox.showerror("Structure Report 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_basic(self):
        """Basic Design (basic_design/) — 재료 → 부재 → 설계 방식 선택 후 부재별 설계 창"""
        try:
            from basic_design import open_basic_design
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            open_basic_design(self, username=nm)
        except ImportError as e:
            messagebox.showerror("모듈 오류", f"basic_design 폴더를 찾을 수 없습니다.\n{e}", parent=self)
        except Exception as e:
            import traceback
            messagebox.showerror("Basic Design 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_information(self):
        """Information (information/) — 건물정보 분석: 풍하중 · 지진하중 · 설하중"""
        try:
            from information import open_information
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            open_information(self, username=nm)
        except ImportError as e:
            messagebox.showerror("모듈 오류", f"information 폴더를 찾을 수 없습니다.\n{e}", parent=self)
        except Exception as e:
            import traceback
            messagebox.showerror("Information 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_auto_table(self):
        try:
            import sys, os
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "autotable"))
            from auto_table import open_auto_table
            open_auto_table(parent=self, username=self._user)
        except ImportError as e:
            messagebox.showerror("모듈 오류",
                f"autotable 폴더를 찾을 수 없습니다.\n{e}", parent=self)

    def _center(self):
        self.update_idletasks()
        sw=self.winfo_screenwidth(); sh=self.winfo_screenheight()
        w=self.winfo_width(); h=self.winfo_height()
        self.geometry(f"+{(sw-w)//2}+{(sh-h)//2}")
    
    def _open_2d(self):
        try:
            from design_2d import open_2d_design
            open_2d_design(self, username=self._user)
        except ImportError as e:
            from tkinter import messagebox
            messagebox.showerror(
                "모듈 오류",
                f"design_2d 폴더를 찾을 수 없습니다.\\n{e}",
                parent=self)


# ── CAD Analysis 패널 ─────────────────────────────────────
class CadPanel:
    C = dict(BG="#0d1117",BG2="#161b22",BG3="#21262d",ACC="#238636",AC2="#2ea043",
             BLU="#1f6feb",RED="#da3633",ORG="#e3b341",TEA="#39d353",
             TXT="#c9d1d9",T2="#8b949e",BOR="#30363d",WHI="#f0f6fc")

    def __init__(self, win, username=""):
        self.win=win; self.user=username
        self.dxf=tk.StringVar(); self.opt_x=tk.BooleanVar(value=True)
        self.opt_p=tk.BooleanVar(value=True); self.opt_h=tk.BooleanVar(value=True)
        self.stat=tk.StringVar(value="대기 중..."); self.run=[False]
        self.outs=[]; self._pv=[None]; self._rb=[None]; self._lt=[None]; self._fl=[None]
        self._build()

    def _build(self):
        C=self.C; win=self.win
        hdr=tk.Frame(win,bg=C["BG2"],height=56); hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr,text="🔍  CAD Analysis",font=("Malgun Gothic",14,"bold"),bg=C["BG2"],fg=C["WHI"]).pack(side="left",padx=20)
        if self.user: tk.Label(hdr,text=f"  ({self.user})",font=("Malgun Gothic",9),bg=C["BG2"],fg=C["T2"]).pack(side="left")
        tk.Button(hdr,text="📂 프로젝트 관리",command=self._pm,
                  font=("Malgun Gothic",9),bg=C["BG3"],fg=C["TXT"],
                  relief="flat",padx=10,cursor="hand2").pack(side="right",padx=12,pady=10)
        tk.Frame(win,bg=C["BOR"],height=1).pack(fill="x")
        body=tk.Frame(win,bg=C["BG"]); body.pack(fill="both",expand=True,padx=24,pady=20)
        left=tk.Frame(body,bg=C["BG"]); left.pack(side="left",fill="both",expand=True)
        right=tk.Frame(body,bg=C["BG2"],highlightbackground=C["BOR"],highlightthickness=1)
        right.pack(side="right",fill="both",padx=(16,0),ipadx=12,ipady=12)
        right.pack_propagate(False); right.configure(width=240)
        self._left(left); self._right(right)

    def _left(self,p):
        C=self.C
        def sec(t): tk.Label(p,text=t,font=("Malgun Gothic",10,"bold"),bg=C["BG"],fg=C["TXT"]).pack(anchor="w")
        def sep(): tk.Frame(p,bg=C["BOR"],height=1).pack(fill="x",pady=14)
        def mkb(par,t,cmd,bg=None,fg=None,fs=10,py=6):
            bg=bg or C["BG3"]; fg=fg or C["TXT"]
            b=tk.Button(par,text=t,command=cmd,font=("Malgun Gothic",fs,"bold"),
                        bg=bg,fg=fg,activebackground=C["AC2"],activeforeground=C["WHI"],
                        relief="flat",cursor="hand2",pady=py)
            b.bind("<Enter>",lambda _:b.config(bg=C["AC2"] if bg==C["ACC"] else C["BG3"]))
            b.bind("<Leave>",lambda _:b.config(bg=bg)); return b
        sec("① DXF 파일 선택")
        fr=tk.Frame(p,bg=C["BG"]); fr.pack(fill="x",pady=(6,0))
        tk.Entry(fr,textvariable=self.dxf,font=("Consolas",10),bg=C["BG3"],fg=C["TXT"],
                 insertbackground=C["WHI"],relief="flat",
                 highlightbackground=C["BOR"],highlightthickness=1,
                 state="readonly").pack(side="left",fill="x",expand=True,ipady=8,padx=(0,8))
        mkb(fr,"파일 선택",self._sel).pack(side="left")
        tk.Label(p,text="또는 파일을 여기에 드래그하세요",font=("Malgun Gothic",9),bg=C["BG"],fg=C["T2"]).pack(anchor="w",pady=(4,0))
        sep()
        sec("② 출력 옵션")
        of=tk.Frame(p,bg=C["BG"]); of.pack(fill="x",pady=(6,0))
        for t,v in [("📊  Excel 리포트",self.opt_x),("🖼  보 평면도(PNG)",self.opt_p),("🖥  인터랙티브 뷰어",self.opt_h)]:
            f2=tk.Frame(of,bg=C["BG"]); f2.pack(anchor="w",pady=2)
            tk.Checkbutton(f2,text=t,variable=v,font=("Malgun Gothic",10),
                           bg=C["BG"],fg=C["TXT"],activebackground=C["BG"],
                           selectcolor=C["BG3"],relief="flat").pack(side="left")
        sep()
        sec("③ 분석 실행")
        rb=mkb(p,"▶  분석 시작",self._run_a,bg=C["ACC"],fg=C["WHI"],fs=12,py=10)
        rb.pack(fill="x",pady=(8,0)); self._rb[0]=rb
        style=ttk.Style()
        try: style.configure("CA.Horizontal.TProgressbar",background=C["TEA"],troughcolor=C["BG3"],bordercolor=C["BG3"],lightcolor=C["TEA"],darkcolor=C["TEA"])
        except: pass
        self.prog=ttk.Progressbar(p,style="CA.Horizontal.TProgressbar",mode="determinate",maximum=100)
        self.prog.pack(fill="x",pady=(10,4))
        tk.Label(p,textvariable=self.stat,font=("Malgun Gothic",9),bg=C["BG"],fg=C["T2"],anchor="w").pack(fill="x")
        sep()
        sec("실행 로그")
        lf=tk.Frame(p,bg=C["BG3"],highlightbackground=C["BOR"],highlightthickness=1)
        lf.pack(fill="both",expand=True,pady=(6,0))
        lt=tk.Text(lf,bg=C["BG3"],fg=C["TXT"],font=("Consolas",9),relief="flat",state="disabled",wrap="word",padx=8,pady=6)
        sc=tk.Scrollbar(lf,command=lt.yview,bg=C["BG3"],troughcolor=C["BG3"])
        lt.configure(yscrollcommand=sc.set); sc.pack(side="right",fill="y"); lt.pack(fill="both",expand=True)
        for tag,col,bold in [("ok",C["TEA"],False),("warn",C["ORG"],False),("err",C["RED"],False),("info",C["BLU"],False),("header",C["WHI"],True)]:
            lt.tag_config(tag,foreground=col,font=("Consolas",9,"bold" if bold else "normal"))
        self._lt[0]=lt

    def _right(self,p):
        C=self.C
        tk.Label(p,text="생성된 파일",font=("Malgun Gothic",10,"bold"),bg=C["BG2"],fg=C["WHI"]).pack(anchor="w",padx=12,pady=(12,6))
        tk.Frame(p,bg=C["BOR"],height=1).pack(fill="x",padx=12)
        fl=tk.Frame(p,bg=C["BG2"]); fl.pack(fill="both",expand=True,padx=12,pady=8)
        tk.Label(fl,text="분석 완료 후\n파일이 표시됩니다",font=("Malgun Gothic",9),bg=C["BG2"],fg=C["T2"],justify="center").pack(pady=24)
        self._fl[0]=fl
        tk.Frame(p,bg=C["BOR"],height=1).pack(fill="x",padx=12)
        tk.Button(p,text="📁  출력 폴더 열기",command=self._odir,
                  font=("Malgun Gothic",9,"bold"),bg=C["BG3"],fg=C["TXT"],
                  relief="flat",cursor="hand2",pady=6).pack(fill="x",padx=12,pady=10)

    def _sel(self):
        p=filedialog.askopenfilename(title="DXF 선택",parent=self.win,
                                     filetypes=[("DXF","*.dxf"),("모든","*.*")])
        if p: self.dxf.set(p); self._log(f"파일: {Path(p).name}","info")

    def _run_a(self):
        if self.run[0]: return
        p=self.dxf.get()
        if not p or not os.path.exists(p):
            messagebox.showwarning("파일 없음","DXF 파일을 먼저 선택하세요.",parent=self.win); return
        self.run[0]=True; rb=self._rb[0]
        if rb: rb.config(text="⏳  분석 중...",state="disabled",bg=self.C["BG3"])
        self.prog["value"]=0; self.outs.clear()
        fl=self._fl[0]
        if fl:
            for w in fl.winfo_children(): w.destroy()
            tk.Label(fl,text="분석 완료 후\n파일이 표시됩니다",font=("Malgun Gothic",9),
                     bg=self.C["BG2"],fg=self.C["T2"],justify="center").pack(pady=24)
        lt=self._lt[0]
        if lt: lt.config(state="normal"); lt and lt.delete("1.0","end"); lt and lt.config(state="disabled")
        threading.Thread(target=self._worker,args=(p,),daemon=True).start()

    def _worker(self,dxf):
        try:
            self._log("="*50,"header"); self._log("STRCAD 구조도면 분석 시작","header"); self._log("="*50,"header")
            out=Path(dxf).parent/"STRCAD_출력"; out.mkdir(exist_ok=True)
            from modules import DXFReader,ColumnAnalyzer,BeamAnalyzer,DiscontinuityChecker,ExcelExporter
            from modules.beam_visualizer import BeamVisualizer
            self._st("DXF 로드...",5); reader=DXFReader(dxf)
            if not reader.load(): self._log("✗ DXF 로드 실패","err"); return
            self._log("✓ DXF 로드 완료","ok")
            self._st("기둥 분석...",15); cols=reader.get_columns(); cp=[]; ca=None
            if cols:
                ca=ColumnAnalyzer(cols); cp=ca.extract_positions()
                xg=ca.find_grid_spacing('x'); yg=ca.find_grid_spacing('y')
                self._log(f"✓ 기둥 {len(cp)}개  X:{len(xg['gridlines'])} Y:{len(yg['gridlines'])} 그리드","ok")
            self._st("형상 파싱...",25)
            cs=reader.get_column_shapes(); ws=reader.get_wall_shapes(); cn=reader.get_column_nodes()
            self._log(f"✓ 기둥형상 {len(cs)}개/Node {len(cn)}개  벽체 {len(ws)}개","ok")
            self._st("보 분석...",40); beams=reader.get_beams(); ba=None
            if beams:
                ba=BeamAnalyzer(beams,cp,dxf_reader=reader); ba.analyze_spans(); sm=ba.get_summary()
                self._log(f"✓ 보 스팬 {sm['total_spans']}개  X:{sm['x_direction_spans']} Y:{sm['y_direction_spans']}","ok")
            if ba and cn:
                self._st("스냅...",48); ba.beam_data=reader.snap_beams_to_columns(ba.beam_data)
                self._log("✓ 기둥 스냅 완료","ok")
            self._st("불연속 검사...",55); disc=None; am=(beams or[])+reader.get_walls()
            if am:
                disc=DiscontinuityChecker(am); disc.find_discontinuities()
                self._log(f"✓ 불연속 {len(disc.discontinuities)}개","ok")
            if self.opt_x.get():
                self._st("Excel 생성...",65)
                import config as _c; _c.OUTPUT['folder']=str(out); ex=ExcelExporter()
                if ba and ba.beam_data: self._add(ex.export_beam_spans(ba.beam_data),"📊 보 스팬")
                if disc and disc.discontinuities: self._add(ex.export_discontinuities(disc.discontinuities),"📊 불연속")
                if ca: self._add(ex.export_column_spacing({'x_spacings':xg['spacings'],'y_spacings':yg['spacings']}),"📊 기둥 간격")
                self._log("✓ Excel 완료","ok")
            if self.opt_p.get() and ba and ba.beam_data:
                self._st("PNG 생성...",78)
                viz=BeamVisualizer(beam_data=ba.beam_data,column_positions=cp,title="구조 평면도")
                self._add(viz.save_image(str(out/"beam_plan.png")),"🖼 보 평면도"); self._log("✓ PNG 완료","ok")
            if self.opt_h.get() and ba and ba.beam_data:
                self._st("뷰어 준비...",90)
                self._pv[0]={'beam_data':ba.beam_data,'column_positions':cp,'column_shapes':cs,
                             'wall_shapes':ws,'column_nodes':cn,'project_name':Path(dxf).stem,
                             'dxf_path':dxf,'db_path':str(out/"strcad_data.db")}
                self.win.after(100,self._viewer); self._log(f"✓ 뷰어 준비 (기둥 {len(cn)}개)","ok")
            self._st("✅  완료!",100); self._log("="*50,"header"); self._log(f"✅ 완료! → {out}","ok"); self._log("="*50,"header")
        except Exception as e:
            import traceback; self._log(f"✗ {e}","err"); self._log(traceback.format_exc(),"err"); self._st("오류",0)
        finally:
            self.run[0]=False; rb=self._rb[0]
            if rb: self.win.after(0,lambda:rb.config(text="▶  분석 시작",state="normal",bg=self.C["ACC"]))

    def _viewer(self):
        v=self._pv[0]
        if not v: return
        self._pv[0]=None
        try:
            from modules.beam_editor import open_viewer
            open_viewer(self.win,beam_data=v['beam_data'],column_positions=v['column_positions'],
                        column_shapes=v.get('column_shapes',[]),wall_shapes=v.get('wall_shapes',[]),
                        column_nodes=v.get('column_nodes',[]),project_name=v['project_name'],
                        dxf_path=v['dxf_path'],db_path=v['db_path'])
        except Exception as e:
            import traceback; messagebox.showerror("뷰어 오류",f"{e}\n\n{traceback.format_exc()}",parent=self.win)

    def _pm(self):
        try:
            from modules.beam_editor import open_project_manager
            open_project_manager(self.win,str(WORK_DIR/"strcad_data.db"))
        except Exception as e: messagebox.showerror("오류",str(e),parent=self.win)

    def _odir(self):
        p=self.dxf.get()
        if p:
            out=Path(p).parent/"STRCAD_출력"; out.mkdir(exist_ok=True)
            if os.name=="nt": os.startfile(str(out))
            else: subprocess.Popen(["open",str(out)])
        else: messagebox.showinfo("안내","DXF 파일을 먼저 선택하세요.",parent=self.win)

    def _log(self,msg,tag=""):
        lt=self._lt[0]
        if not lt: return
        def d(): lt.config(state="normal"); lt.insert("end",msg+"\n",tag); lt.see("end"); lt.config(state="disabled")
        self.win.after(0,d)

    def _st(self,msg,pct):
        self.win.after(0,lambda:self.stat.set(msg))
        self.win.after(0,lambda:self.prog.config(value=pct))

    def _add(self,path,label):
        if not path: return
        self.outs.append((label,path))
        def d():
            fl=self._fl[0]
            if not fl: return
            for w in fl.winfo_children(): w.destroy()
            for lbl,p in self.outs:
                row=tk.Frame(fl,bg=self.C["BG2"]); row.pack(fill="x",pady=2)
                tk.Label(row,text=lbl,font=("Malgun Gothic",9),bg=self.C["BG2"],
                         fg=self.C["TXT"],anchor="w",wraplength=160).pack(side="left",fill="x",expand=True)
                tk.Button(row,text="열기",font=("Malgun Gothic",8),bg=self.C["BG3"],fg=self.C["TEA"],
                          relief="flat",cursor="hand2",command=lambda fp=p:self._of(fp)).pack(side="right")
        self.win.after(0,d)

    def _of(self,path):
        try:
            if path.endswith(".html"): webbrowser.open(f"file:///{path}")
            elif os.name=="nt": os.startfile(path)
            else: subprocess.Popen(["open",path])
        except Exception as e: messagebox.showerror("오류",str(e),parent=self.win)


def _selftest(out):
    """설치판 점검: python launcher.py --selftest result.txt"""
    lines = []
    try:
        import importlib
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "report_design"))
        for m in ("accounts", "cad_analysis.app", "cad_analysis.licensing", "cad_analysis.licensing_ui", "design_2d", "design_2d.section.panel", "design_2d.plan.panel", "basic_design", "basic_design.rc.slab_lite", "basic_design.rc.slab_table_app", "basic_design.rc.slab_pro_app", "basic_design.rc.beam_lite", "basic_design.rc.beam_pro",
                  "olefile", "docx", "hwp_reader", "docx_doc", "docx_table", "docx_pages", "hwp_to_word", "report_core", "report_assistant"):
            try: importlib.import_module(m); lines.append("OK " + m)
            except Exception as e: lines.append(f"FAIL {m} {e!r}")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "autotable"))
        for m in ("auto_table", "at_core.app", "at_core.dxf_read", "at_core.dxf_write", "at_core.table_io", "at_core.image_io", "at_core.design", "at_core.drawing", "at_core.viewer", "at_core.recognize", "openpyxl"):
            try: importlib.import_module(m); lines.append("OK " + m)
            except Exception as e: lines.append(f"FAIL {m} {e!r}")
        try:
            from at_core import dxf_write as _DW
            lines.append(f"{'OK' if os.path.exists(_DW.default_template()) else 'MISSING'} autotable/templates/schedule_form.dxf")
        except Exception as e: lines.append(f"FAIL autotable template {e!r}")
        from cad_analysis import theme
        for rel in (("cad_analysis", "assets", "icon.ico"), ("mobile", "index.html"), ("mobile", "sketch.js")):
            p = theme.resource(*rel); lines.append(f"{'OK' if os.path.exists(p) else 'MISSING'} {'/'.join(rel)}")
        lines.append("license " + LC.status().get("state", "?") if LC else "FAIL license")
        try:                                     # 도면 사진 인식 (OpenCV + 글자 인식 모델)
            import numpy as np, cv2
            from cad_analysis import photo_plan as PP
            from rapidocr_onnxruntime import RapidOCR
            img = np.full((120, 320, 3), 255, np.uint8)
            cv2.putText(img, "G12", (20, 85), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (0, 0, 0), 5)
            got = [t[1] for t in (RapidOCR()(img)[0] or [])]
            lines.append(("OK" if any("G12" in g for g in got) else "FAIL") + f" photo-ocr {got}")
        except Exception as e:
            lines.append(f"FAIL photo-ocr {e!r}")
    except Exception as e:
        import traceback; lines.append("FAIL " + traceback.format_exc())
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")


# ── 진입점 ────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        _selftest(sys.argv[2]); sys.exit(0)
    app = Launcher()
    app.mainloop()
