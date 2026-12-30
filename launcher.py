"""
STR Design & Check  —  런처 메인 화면
· 헤더: 타이틀 / 로그인 상태 / [로그인] 버튼
· 첫 화면: [일정관리] · [안전진단] · [정기점검] · [구조검토] 네 카드 (로그인 전 잠금)
    일정관리 → 업무홈 · 캘린더(주간표) (team_plan/, 등급과 상관없이 열림) / 안전진단 → BDOI 프로그램 실행 / 정기점검 → 정기점검 최종보고서 (inspection_report/) / 구조검토 → 아래 8개 카드 화면 ([← 처음으로] 로 돌아옴)
· CAD Analysis → DXF 분석기 창 실행
· Basic Design → 재료·부재 선택 후 부재별 기본 설계 (basic_design/)
· Report Design → 진단·검토 보고서 작성 도우미 (report_design/)
· Information → 건물정보 분석 — 주소·시설물·높이로 풍하중·지진하중·설하중 산정 (information/)
· BDOI(안전진단) → 건축물 진단 현장조사 관리 (과업·프로젝트·작업자별 진행 → 현장조사 화면) · SPE Manager (준비 중)
· Structure Report → 구조계산서 작성 환경 (structure_report/) — 보고서 틀의 박스를 눌러 입력, Word 내보내기
· 하단 ver. 1.0.0 · [로컬 AI] 모델 고르기와 설치 (local_ai/, 처음 로그인하면 한 번 저절로 뜸)
로그인: 어플(StrCAD 현장조사)과 같은 아이디 · 비밀번호 (accounts.py → 계정 서버). 가입 · 비밀번호 찾기는 브라우저에서 구글로 본인 확인
등급별로 열리는 프로그램: 관리자가 [🛠 관리자] 창(admin_window.py) › PC 권한 에서 정함 (기본값 = cad_analysis/license/licensing.py 의 PLAN_DEFAULT)
"""

import sys, os
if len(sys.argv) == 2 and os.environ.get("STRCAD_LOGIN_URL") and sys.argv[1].startswith("https://"):     # Claude Code 가 로그인 주소를 열려고 부름 → 주소만 적고 끝 (inspection_report/ai_login.py)
    with open(os.environ["STRCAD_LOGIN_URL"], "w", encoding="utf-8") as _f: _f.write(sys.argv[1] + "\n")
    os._exit(0)
import hashlib, threading, subprocess, webbrowser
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
    from cad_analysis.license import licensing as LC
except Exception as _e:                 # noqa: BLE001  — 라이선스 모듈이 없으면 실행하지 않음
    LC = None; _LIC_ERR = _e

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

from ui_bg import bg as _bg         # 서버 일은 뒤에서
import accounts as ACC_DB          # 어플과 같은 계정으로 로그인 (accounts.py)
RECHECK_MS = 60 * 60 * 1000        # 로그인 · 이용 정지를 서버에 다시 확인하는 간격 (1시간)

def _dk(h, a=20): return "#{:02x}{:02x}{:02x}".format(
    max(0,int(h[1:3],16)-a), max(0,int(h[3:5],16)-a), max(0,int(h[5:7],16)-a))


def _entry(parent, show="", size=11, pad=8):
    e = tk.Entry(parent, font=("Malgun Gothic",size), bg=BG3, fg=TXT, insertbackground=WHI, relief="flat", show=show,
                 highlightbackground=BDR, highlightcolor=ACCH, highlightthickness=1, disabledbackground=BG2, disabledforeground=TX2)
    e.pack(fill="x", ipady=pad); return e

def _button(parent, text, cmd, bg, fg):
    b = tk.Button(parent, text=text, command=cmd, font=("Malgun Gothic",10,"bold"), bg=bg, fg=fg, relief="flat",
                  cursor="hand2", pady=8, padx=12)
    b.bind("<Enter>", lambda _: b.config(bg=_dk(bg)))
    b.bind("<Leave>", lambda _: b.config(bg=bg)); return b

def _check(parent, text, var, wrap=0):
    return tk.Checkbutton(parent, text=text, variable=var, font=("Malgun Gothic",9), bg=BG2, fg=TX2, activebackground=BG2,
                          activeforeground=TXT, selectcolor=BG3, relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                          wraplength=wrap, justify="left", anchor="w")

def _errtext(e):
    return str(e) if isinstance(e, ACC_DB.AccountError) else f"처리하지 못했습니다: {e}"


class Dlg(tk.Toplevel):
    """계정 창 공통 모양: 파란 머리줄 + self.frm (내용) · self.say() 안내 글"""
    def __init__(self, parent, title, width):
        super().__init__(parent); self.result = None; self._busy = False
        self.title(title.strip()); self.configure(bg=BG2); self.resizable(False,False); self.transient(parent); self.grab_set()
        hdr = tk.Frame(self, bg=ACCD, height=54); hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text=title, font=("Malgun Gothic",14,"bold"), bg=ACCD, fg=WHI).pack(expand=True)
        self.frm = tk.Frame(self, bg=BG2); self.frm.pack(fill="both", expand=True, padx=30, pady=18)
        self._wd = width; self._msg = tk.StringVar()
        self._build(); self.update_idletasks()
        px = parent.winfo_rootx()+parent.winfo_width()//2; py = parent.winfo_rooty()+parent.winfo_height()//2
        h = self.winfo_reqheight()
        y = min(max(py-h//2,0), max(self.winfo_screenheight()-h-70,0))      # 작은 화면에서도 아래 버튼이 보이게
        self.geometry(f"{width}x{h}+{max(px-width//2,0)}+{y}")
        self.bind("<Escape>", lambda _: self.destroy())
    def label(self, text, size=9, fg=TX2, pady=(8,2), bold=False, parent=None):
        l = tk.Label(parent or self.frm, text=text, font=("Malgun Gothic",size) + (("bold",) if bold else ()), bg=BG2, fg=fg,
                     anchor="w", justify="left", wraplength=self._wd-60)
        l.pack(fill="x", pady=pady); return l
    def msgline(self, lines=2):
        self._ml = tk.Label(self.frm, textvariable=self._msg, font=("Malgun Gothic",9), height=lines, bg=BG2, fg="#f87171",
                            wraplength=self._wd-60, justify="left", anchor="nw"); self._ml.pack(fill="x", pady=(6,0))
    def say(self, text, ok=False):
        self._msg.set(text); self._ml.config(fg=TX2 if ok else "#f87171")
    def buttons(self, ok_text, cmd, cancel="취소"):
        br = tk.Frame(self.frm, bg=BG2); br.pack(fill="x", pady=(8,0))
        _button(br, cancel, self.destroy, BG3, TX2).pack(side="left", fill="x", expand=True, padx=(0,6))
        self._go = _button(br, ok_text, cmd, ACC, WHI); self._go.pack(side="right", fill="x", expand=True)
        self._gotext = ok_text; self.bind("<Return>", lambda _: cmd())
    def work(self, text, fn, done):
        """서버 일을 하는 동안 버튼을 막고 text 를 보임. 성공하면 done(결과), 실패하면 이유를 보임."""
        self._busy = True; self.say(text, ok=True); self._go.config(state="disabled")
        def fin(r, err):
            self._busy = False; self._go.config(state="normal", text=self._gotext); self.say("")
            if err: self.say(_errtext(err))
            else: done(r)
        _bg(self, fn, fin)


# ── 로그인 다이얼로그 ─────────────────────────────────────
class LoginDlg(Dlg):
    def __init__(self, parent):
        self._closed = self._in = False
        super().__init__(parent, "🔐   로그인", 380)
        self.after(60, (self._pw if self._id.get() else self._id).focus_set)

    def _build(self):
        self.label("StrCAD 현장조사 어플과 같은 아이디 · 비밀번호를 넣으세요.", size=8, pady=(0,0))
        self.label("아이디", pady=(10,3)); self._id = _entry(self.frm)
        self.label("비밀번호", pady=(10,3)); self._pw = _entry(self.frm, "●")
        self._id.insert(0, ACC_DB.last_id())
        self._keep = tk.BooleanVar(value=True)
        _check(self.frm, "이 PC에서 로그인 유지", self._keep).pack(anchor="w", pady=(8,0))
        self.msgline(); self.buttons("로그인", self._try)
        tk.Frame(self.frm, bg=BDR, height=1).pack(fill="x", pady=(16,12))
        _button(self.frm, "G   Google로 회원가입", lambda: self._google("signup"), WHI, "#1C2433").pack(fill="x")
        lk = tk.Label(self.frm, text="비밀번호를 잊었어요 · 아이디 찾기", font=("Malgun Gothic",9,"underline"), bg=BG2, fg=BLU, cursor="hand2")
        lk.pack(pady=(10,0)); lk.bind("<Button-1>", lambda _: self._google("reset"))

    def _try(self):
        if self._busy: return
        u = self._id.get().strip(); p = self._pw.get(); keep = self._keep.get()
        if not u or not p: self.say("아이디와 비밀번호를 입력하세요."); return
        def work():
            info = ACC_DB.login(u, p, keep, lambda: self._closed); self._in = True
            return info
        self._pw.delete(0,"end"); self._pw.focus_set()
        self.work("로그인 중…", work, self._finish)

    def _finish(self, info):
        self.result = info; self.destroy()

    def _google(self, mode):
        """구글로 본인 확인 → 가입 칸 채우기 / 새 비밀번호 정하기"""
        if self._busy: return
        if mode == "reset" and not messagebox.askokcancel("비밀번호 · 아이디 찾기",
                "가입할 때 쓴 구글 계정으로 본인 확인을 한 뒤 아이디를 알려 드리고 새 비밀번호를 정합니다.\n\n"
                "인터넷 브라우저가 열립니다. 계속할까요?", parent=self): return
        self.work("열린 브라우저에서 구글 계정을 고르세요. 끝나면 자동으로 이어집니다.",
                  lambda: ACC_DB.google(lambda: self._closed), lambda s: self._google_done(mode, s))

    def _google_done(self, mode, s):
        self.lift(); self.focus_force()
        if ACC_DB.missing(s): dlg = SignupDlg(self, s)              # 새 가입 · 가입하다 만 계정
        elif mode == "reset": dlg = ResetDlg(self, s)
        else:                                                       # 이미 가입한 구글 계정 → 바로 로그인
            messagebox.showinfo("회원가입", f"이미 가입한 구글 계정입니다. 아이디는 {s['status'].get('login_id')} 입니다.\n이 계정으로 로그인합니다.", parent=self)
            dlg = None
        if dlg:
            self.wait_window(dlg)
            if not dlg.result:
                ACC_DB.discard(s)
                if self.winfo_exists(): self.grab_set()
                return
        try: self._finish(ACC_DB.commit(s, self._keep.get()))
        except ACC_DB.AccountError as e: ACC_DB.discard(s); self.grab_set(); self.say(str(e))

    def destroy(self):
        self._closed = True                                 # 로그인 중에 [취소] → 늦게 끝난 로그인은 버림
        if self._in and not self.result: self._in = False; ACC_DB.logout()
        super().destroy()


# ── 회원가입 · 새 비밀번호 ────────────────────────────────
class SignupDlg(Dlg):
    """구글 확인 뒤 가입 마무리 — 빠진 것만 물음 (어플의 회원 가입 화면과 같은 칸)"""
    ORG = (("company","회사"), ("personal","개인"), ("student","학생"))
    def __init__(self, parent, s):
        self.s = s; self.need = ACC_DB.missing(s)
        super().__init__(parent, "📝   회원가입", 470)

    def _row(self, text, show="", hint="", value=""):
        r = tk.Frame(self.frm, bg=BG2); r.pack(fill="x", pady=(5,0))
        tk.Label(r, text=text, font=("Malgun Gothic",9), bg=BG2, fg=TX2, width=12, anchor="w").pack(side="left")
        if hint: tk.Label(r, text=hint, font=("Malgun Gothic",8), bg=BG2, fg=TX3, width=20, anchor="w").pack(side="right", padx=(8,0))
        c = tk.Frame(r, bg=BG2); c.pack(side="left", fill="x", expand=True)
        e = _entry(c, show, 10, 4); e.insert(0, value or ""); return e

    def _build(self):
        st = self.s["status"]; E = self.e = {}; V = self.v = {}
        self.label(f"구글 계정: {st.get('email') or ''}", fg=TXT, pady=(0,4))
        if "login" in self.need: E["login"] = self._row("아이디", hint="소문자·숫자 4~20자")
        elif "pw" in self.need: self.label(f"아이디: {st.get('login_id')}", pady=(0,0))
        if "pw" in self.need:
            E["pw"] = self._row("비밀번호", "●", "영문+숫자 8자 이상"); E["pw2"] = self._row("비밀번호 확인", "●", "한 번 더")
        if "info" in self.need:
            tk.Frame(self.frm, bg=BDR, height=1).pack(fill="x", pady=(12,4))
            E["name"] = self._row("성함", hint="실명", value=st.get("name"))
            E["birth"] = self._row("생년월일", hint="예: 1990-01-31")
            E["phone"] = self._row("휴대폰", hint="예: 010-1234-5678")
            r = tk.Frame(self.frm, bg=BG2); r.pack(fill="x", pady=(6,0))
            tk.Label(r, text="소속", font=("Malgun Gothic",9), bg=BG2, fg=TX2, width=12, anchor="w").pack(side="left")
            V["org_type"] = tk.StringVar(value=st.get("org_type") or "company")
            for k, t in self.ORG:
                tk.Radiobutton(r, text=t, value=k, variable=V["org_type"], command=self._org, font=("Malgun Gothic",9), bg=BG2, fg=TXT,
                               activebackground=BG2, activeforeground=WHI, selectcolor=BG3, bd=0, highlightthickness=0,
                               cursor="hand2").pack(side="left", padx=(0,12))
            E["org"] = self._row("회사 · 학교", hint="이름"); E["dept"] = self._row("학과", hint="학생만")
            self.label("성함 · 생년월일 · 휴대폰 · 소속은 가입한 뒤 직접 바꿀 수 없습니다 (어플에서 변경 요청 → 관리자 승인).",
                       size=8, fg="#fbbf24", pady=(8,2))
            V["agree"] = tk.BooleanVar(); V["marketing"] = tk.BooleanVar()
            _check(self.frm, "[필수] 개인정보 수집 · 이용 동의 — 아이디 · 성함 · 생년월일 · 회사 · 휴대폰 · 구글 이메일 · 기기 정보를 "
                   "회원 관리 · 부정 이용 방지에 씁니다 (탈퇴하면 지움).", V["agree"], 380).pack(fill="x")
            lk = tk.Label(self.frm, text="개인정보처리방침 보기", font=("Malgun Gothic",8,"underline"), bg=BG2, fg=BLU, cursor="hand2")
            lk.pack(anchor="w", padx=(22,0)); lk.bind("<Button-1>", lambda _: webbrowser.open(ACC_DB.PRIVACY))
            _check(self.frm, "[선택] 행사 · 이벤트 · 새 기능 안내 받기 (휴대폰 · 이메일)", V["marketing"], 380).pack(fill="x", pady=(4,0))
            self._org()
        self.msgline(); self.buttons("가입 완료" if "info" in self.need else "저장", self._ok)
        self.after(60, next(iter(E.values())).focus_set)

    def _org(self):
        t = self.v["org_type"].get()
        self.e["org"].config(state="disabled" if t == "personal" else "normal")
        self.e["dept"].config(state="normal" if t == "student" else "disabled")

    def _ok(self):
        if self._busy: return
        f = {k: e.get() if k in ("pw","pw2") else e.get().strip() for k, e in self.e.items()}
        f.update({k: v.get() for k, v in self.v.items()})
        if "login" in f: f["login"] = f["login"].lower()
        self.need = ACC_DB.missing(self.s)                  # 앞에서 일부만 저장됐으면 남은 것만
        why = ACC_DB.check_signup(self.need, f)
        if why: self.say(why); return
        if "info" in self.need:
            org = "개인" if f["org_type"] == "personal" else f["org"] + (f" · {f['dept']}" if f["org_type"] == "student" else "")
            if not messagebox.askyesno("가입 정보 확인", f"성함: {f['name']}\n생년월일: {f['birth']}\n휴대폰: {f['phone']}\n소속: {org}\n\n"
                    "이 네 가지는 가입한 뒤 직접 바꿀 수 없습니다. 맞습니까?", parent=self): return
        def done(_):
            self.result = True; self.destroy()
        self.work("저장 중…", lambda: ACC_DB.signup(self.s, f), done)


class ResetDlg(Dlg):
    """구글 확인 뒤 아이디 알려 주기 · 새 비밀번호 (비밀번호를 넣지 않고 [그냥 로그인] 도 됨)"""
    def __init__(self, parent, s):
        self.s = s; super().__init__(parent, "🔑   새 비밀번호", 380)
    def _build(self):
        self.label("구글 계정으로 본인 확인했습니다.", pady=(0,2))
        self.label(f"아이디:  {self.s['status'].get('login_id')}", size=12, fg=WHI, bold=True)
        self.label("새 비밀번호 (영문 + 숫자 8자 이상)", pady=(8,3)); self.p1 = _entry(self.frm, "●")
        self.label("새 비밀번호 확인", pady=(8,3)); self.p2 = _entry(self.frm, "●")
        self.label("바꾸면 휴대폰 · 탭에서는 새 비밀번호로 다시 로그인해야 할 수 있습니다.", size=8, fg=TX3)
        self.msgline(); self.buttons("비밀번호 바꾸기", self._ok)
        lk = tk.Label(self.frm, text="아이디만 확인 · 비밀번호는 그대로 두고 로그인", font=("Malgun Gothic",9,"underline"), bg=BG2, fg=BLU, cursor="hand2")
        lk.pack(pady=(12,0)); lk.bind("<Button-1>", lambda _: None if self._busy else self._done(None))
        self.after(60, self.p1.focus_set)
    def _ok(self):
        if self._busy: return
        pw = self.p1.get(); why = ACC_DB.pw_rule(pw, self.p2.get())
        if why: self.say(why); return
        self.work("비밀번호 저장 중…", lambda: ACC_DB.reset_password(self.s, pw), self._done)
    def _done(self, _):
        self.result = True; self.destroy()


# ── 내 등급 · 쿠폰 ────────────────────────────────────────
class PlanDlg(Dlg):
    """위쪽 등급 버튼 → 등급 · 쓸 수 있는 프로그램 · [등급 다시 확인] [쿠폰 등록]. result = 새 사용자 정보
    쿠폰 칸은 [쿠폰 등록] 을 누르면 나옴 (coupon=True 면 처음부터)"""
    def __init__(self, parent, info, st, mods, coupon=False):
        self.i = info; self.st = st; self.mods = mods; self.coupon = coupon; super().__init__(parent, "⭐   내 등급", 440)
    def _build(self):
        i, st = self.i, self.st
        self.label(f"{i.get('name')}  ({i.get('id')})" + (f" · {i['company']}" if i.get("company") else ""), size=11, fg=WHI, bold=True, pady=(0,4))
        self.label(st.get("message",""), size=10, fg=TXT, pady=(0,8))
        for mid, name in self.mods:
            ok = LC.allows(st, mid)
            self.label(("✔  " if ok else "🔒  ") + name + ("" if ok or not LC.allows({"state": "account", "ok": True, "modules": st.get("pro_modules", ())}, mid) or st.get("plan") == "pro" else "   프로"), fg=TXT if ok else TX3, pady=(1,0))
        self.cbox = tk.Frame(self.frm, bg=BG2); self.label("받은 쿠폰 번호를 넣으세요. 등록하면 프로 기간이 늘어납니다.", pady=(12,3), parent=self.cbox)
        self._go = _button(self.cbox, "등록", self._redeem, ACC, WHI); self._gotext = "등록"
        self._go.pack(side="right", padx=(8,0)); self.cp = _entry(self.cbox); self.cp.bind("<Return>", lambda _: self._redeem())
        self.msgline()
        br = self.br = tk.Frame(self.frm, bg=BG2); br.pack(fill="x", pady=(8,0))
        _button(br, "닫기", self.destroy, BG3, TX2).pack(side="left", fill="x", expand=True)
        _button(br, "등급 다시 확인", self._again, BG4, TXT).pack(side="left", fill="x", expand=True, padx=6)
        self._cbtn = _button(br, "쿠폰 등록", self._show_coupon, ACC, WHI); self._cbtn.pack(side="left", fill="x", expand=True)
        if self.coupon: self._show_coupon()
    def _show_coupon(self):
        """쿠폰 칸 펴기 · 접기"""
        if self._busy: return
        if self.cbox.winfo_manager(): self.cbox.pack_forget(); self.say("")
        else: self.cbox.pack(fill="x", before=self._ml); self.cp.focus_set()
        self.update_idletasks()
        if self.winfo_viewable():                                   # 창 크기를 내용에 맞추기 (작은 화면에서 아래가 잘리지 않게)
            h = self.winfo_reqheight()
            self.geometry(f"{self._wd}x{h}+{self.winfo_x()}+{max(min(self.winfo_y(), self.winfo_screenheight()-h-70),0)}")
    def _redeem(self):
        if self._busy: return
        code = self.cp.get().strip()
        if not code: self.say("쿠폰 번호를 넣으세요."); return
        def done(r):
            self.result, days = r
            messagebox.showinfo("쿠폰 등록", f"쿠폰을 등록했습니다. 프로 +{days}일", parent=self); self.destroy()
        self.work("쿠폰 확인 중…", lambda: ACC_DB.redeem(code), done)
    def _again(self):
        if self._busy: return
        def done(info): self.result = info; self.destroy()
        self.work("등급 확인 중…", ACC_DB.recheck, done)


# ── 모듈 카드 ─────────────────────────────────────────────
class ModCard(tk.Frame):
    def __init__(self, parent, title, subtitle, icon, badge=None, locked=True, on_click=None, big=False, on_locked=None):
        super().__init__(parent)
        self._t=title; self._s=subtitle; self._i=icon
        self._badge=badge; self._locked=locked; self._cb=on_click; self._why=""; self._big=big; self._lcb=on_locked
        self._draw()

    def _draw(self):
        for w in self.winfo_children(): w.destroy()
        lk = self._locked
        bg = BG3 if lk else BG4; bdr = BDR if lk else BDR2
        self.configure(bg=bg, highlightbackground=bdr, highlightthickness=1,
                       cursor="arrow" if lk else "hand2")
        big = self._big                               # 첫 화면의 큰 카드 (일정관리 · 안전진단 · 정기점검 · 구조검토)
        inn = tk.Frame(self, bg=bg); inn.pack(fill="both", expand=True, padx=28 if big else 16, pady=26 if big else 14)
        top = tk.Frame(inn, bg=bg); top.pack(fill="x")
        tk.Label(top, text=self._i, font=("Segoe UI Emoji",48 if big else 26),
                 bg=bg, fg=ACCH if not lk else DIS).pack(side="left")
        if lk:
            tk.Label(top, text="🔒", font=("Segoe UI Emoji",13), bg=bg, fg=DIS).pack(side="right", anchor="n")
            if self._why:
                tk.Label(inn, text=self._why, font=("Malgun Gothic",8,"bold"), bg=bg, fg=ORG,
                         anchor="w").pack(fill="x", side="bottom")
        elif self._badge:
            tk.Label(top, text=f"  {self._badge}  ", font=("Malgun Gothic",7,"bold"),
                     bg=BLU, fg=WHI).pack(side="right", anchor="n")
        tk.Label(inn, text=self._t, font=("Malgun Gothic",24 if big else 12,"bold"),
                 bg=bg, fg=TXT if not lk else DIS, anchor="w").pack(fill="x", pady=(24,8) if big else (10,3))
        if self._s:
            sb = tk.Label(inn, text=self._s, font=("Malgun Gothic",11 if big else 8),
                     bg=bg, fg=TX2 if not lk else DIS,
                     anchor="w", justify="left", wraplength=360 if big else 180)
            sb.pack(fill="x")
            sb.bind("<Configure>", lambda e: sb.config(wraplength=max(e.width-4, 60)))      # 좁은 칸에서 글이 잘리지 않게
        if not lk:
            tk.Frame(inn, bg=bg, height=6).pack()
            self._line = tk.Frame(inn, bg=ACC, height=2); self._line.pack(fill="x", side="bottom")
        ws = [self, inn] + inn.winfo_children() + top.winfo_children()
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
        if self._lcb: self._lcb()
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
        if self._line.winfo_exists(): self._line.configure(bg=ACC)      # 아래 파란 줄은 색 그대로
    def unlock(self): self._locked=False; self._why=""; self._draw()
    def lock(self, why=""): self._locked=True; self._why=why; self._draw()


# ── 메인 런처 ─────────────────────────────────────────────
class Launcher(tk.Tk):
    # 첫 화면 (id, 제목, 설명, 아이콘)
    _HOME = [
        ("plan", "일정관리", "우리 팀 일정과 내가 할 일\n연간 · 월간 · 주간표", "📅"),
        ("survey", "안전진단", "BDOI 프로그램 실행\n어플을 이용한 건축물 진단 현장조사 관리", "🏗"),
        ("insp", "정기점검", "보고서 · 용역관리\n기성관리", "📋"),
        ("review", "구조검토", "설계 · 도면분석 · 보고서 프로그램 8가지", "📐"),
    ]
    # 구조검토 화면 (id, 제목, 설명, 아이콘, 배지, 행, 열) — BDOI 는 첫 화면의 [안전진단]
    _MODS = [
        ("basic_design","Basic Design", "RC·Steel 부재별\n기본 설계", "📐","NEW", 0,0),
        ("2d_design",   "2D Design",    "2D 도면 작업",       "✏️","NEW", 0,1),
        ("information", "Information",  "건물정보 분석\n풍·지진·설하중", "🏢","NEW", 0,2),
        ("cad_analysis","CAD Analysis", "DXF 구조도면 분석",  "🔍",None,  0,3),
        ("auto_table",  "Auto Table",   "보·기둥·슬래브·벽\n배근표 자동 작성", "📊","NEW", 1,0),
        ("report_design","Report Design","진단·검토 보고서\n작성 도우미", "📝","NEW", 1,1),
        ("csi",         "Structure Report", "구조계산서 작성\nStructural Calculation Report", "📑","NEW", 1,2),   # 라이선스 키는 예전 'csi' 그대로
        ("spe",         "SPE Manager",  "내진성능평가 관리\nSeismic Performance Evaluation", "🌐","준비중", 1,3),
    ]
    def __init__(self):
        super().__init__()
        self.title("STR Design & Check")
        self.geometry("1180x780"); self.minsize(980,680)
        self.configure(bg=BG); self.resizable(True,True)
        self._user = ""; self._cards = {}; self._home = {}; self._lic = None; self._recheck_id = None; self._adm = None; self._insp = None; self._plan = None
        self._build(); self._center()
        try:
            from cad_analysis import theme as _TH; _TH.set_icon(self)
        except Exception: pass
        if LC is None:
            self.after(300, lambda: (messagebox.showerror("라이선스", f"라이선스 모듈을 불러오지 못했습니다.\n{_LIC_ERR}",
                                                          parent=self), self.destroy()))
        else:
            self._auto_login()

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
        self._licb = tk.Button(rf, text="등급 확인 중…", font=("Malgun Gothic",9,"bold"), bg=BG4, fg=TX2,
                               relief="flat", cursor="hand2", padx=10, pady=4, command=self._plan_dialog)
        self._sv = tk.StringVar(value="로그인 후 이용하세요")
        self._svl = tk.Label(rf, textvariable=self._sv, font=("Malgun Gothic",9), bg=BG2, fg=TX2)
        self._svl.pack(side="left", padx=(0,18))          # 등급 버튼은 로그인 후 이 앞에 표시
        self._adb = tk.Button(rf, text="🛠 관리자", font=("Malgun Gothic",9,"bold"), bg=BG4, fg=TXT, activebackground=BG5,
                              activeforeground=WHI, relief="flat", cursor="hand2", padx=10, pady=4, command=self._open_admin)      # 관리자만 보임
        self._lb = tk.Button(rf, text="  로그인  ",
                             font=("Malgun Gothic",10,"bold"),
                             bg=ACC, fg=WHI, relief="flat", cursor="hand2",
                             padx=18, pady=6, command=self._toggle)
        self._lb.pack(side="left")
        self._lb.bind("<Enter>", lambda _: self._lb.config(bg=ACCH))
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=GRNH if self._user else ACC))

    def _build_grid(self):
        self._pages = {}
        # 첫 화면: 일정관리 / 안전진단 / 정기점검 / 구조검토
        home = self._pages["home"] = tk.Frame(self, bg=BG)
        for c in range(len(self._HOME)): home.columnconfigure(c, weight=1, uniform="c")
        home.rowconfigure(0, weight=1)
        for col,(hid,title,sub,icon) in enumerate(self._HOME):
            card = ModCard(home, title=title, subtitle=sub, icon=icon, locked=True, on_click=self._mkhome(hid), big=True,
                           on_locked=lambda h=hid: self._locked({"survey": "bdoi", "insp": "insp"}.get(h)))
            card.grid(row=0, column=col, padx=12, pady=120, sticky="nsew")
            self._home[hid] = card
        # 구조검토 화면: 8가지
        rev = self._pages["review"] = tk.Frame(self, bg=BG)
        bar = tk.Frame(rev, bg=BG); bar.pack(fill="x", padx=10, pady=(0,8))
        bk = tk.Button(bar, text="←  처음으로", command=lambda: self._show("home"), font=("Malgun Gothic",10,"bold"),
                       bg=BG4, fg=TXT, activebackground=BG5, activeforeground=WHI, relief="flat", cursor="hand2", padx=14, pady=5)
        bk.pack(side="left")
        tk.Label(bar, text="구조검토", font=("Malgun Gothic",15,"bold"), bg=BG, fg=WHI).pack(side="left", padx=16)
        outer = tk.Frame(rev, bg=BG); outer.pack(fill="both", expand=True)
        for c in range(4): outer.columnconfigure(c, weight=1, uniform="c")
        for r in range(2): outer.rowconfigure(r, weight=1, uniform="r")
        for mid,title,sub,icon,badge,row,col in self._MODS:
            card = ModCard(outer, title=title or "─", subtitle=sub, icon=icon,
                           badge=badge, locked=True,
                           on_click=self._mkcb(mid), on_locked=lambda m=mid: self._locked(m))
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
            self._cards[mid] = card
        self.bind("<Escape>", lambda _: self._show("home"))
        self._show("home")

    def _show(self, page):
        """첫 화면(home) ↔ 구조검토(review)"""
        for k, f in self._pages.items():
            if k == page: f.pack(fill="both", expand=True, padx=32, pady=24)
            else: f.pack_forget()

    def _mkhome(self, hid):
        def _h():
            if not self._user: return
            if hid == "plan": self._open_plan()
            elif hid == "review": self._show("review")
            elif hid == "insp":
                if self._module_ok("insp"): self._open_insp()
            elif self._module_ok("bdoi"): self._open_bdoi()
        return _h

    def _build_ftr(self):
        ftr = tk.Frame(self, bg=BG2, height=38); ftr.pack(fill="x", side="bottom"); ftr.pack_propagate(False)
        tk.Label(ftr, text=VER, font=("Consolas",10,"bold"), bg=BG2, fg=TX3).pack(side="right", padx=28)
        tk.Label(ftr, text="© 2025  STR Engineering", font=("Malgun Gothic",8), bg=BG2, fg=TX3).pack(side="left",padx=24)
        self._ailb = tk.Label(ftr, text="로컬 AI", font=("Malgun Gothic",9,"underline"), bg=BG2, fg=BLU, cursor="hand2")
        self._ailb.pack(side="right"); self._ailb.bind("<Button-1>", self._open_ai); self.after(1000, self._watch_ai)
        self._ftr_lic = tk.StringVar(value="")
        tk.Label(ftr, textvariable=self._ftr_lic, font=("Malgun Gothic",8), bg=BG2, fg=TX2).pack(side="left",padx=8)

    def _toggle(self):
        if self._user:
            if messagebox.askyesno("로그아웃", f"{self._user} 님\n로그아웃 하시겠습니까?", parent=self):
                self._logout()
        else:
            dlg = LoginDlg(self); self.wait_window(dlg)
            if dlg.result: self._login(dlg.result)

    def _auto_login(self):
        """'로그인 유지' 로 저장된 로그인이 있으면 창을 띄우지 않고 로그인."""
        self._sv.set("로그인 확인 중…"); self._lb.config(state="disabled")
        def done(info, err):
            self._lb.config(state="normal")
            if info: self._login(info, quiet=True); return
            self._sv.set("로그인 후 이용하세요")
            if err: messagebox.showwarning("로그인", str(err), parent=self)
        _bg(self, ACC_DB.resume, done)

    def _recheck(self):
        """1시간마다: 이용 정지 · 만료된 계정이면 로그아웃 (열어 둔 프로그램 창은 그대로)"""
        uid = self._user
        def done(info, err):
            if self._user != uid or not uid: return
            if info: self._uinfo = info; self._show_user(); self._set_plan(); self._recheck_id = self.after(RECHECK_MS, self._recheck); return
            self._logout()
            messagebox.showwarning("로그인", str(err or "다시 로그인하세요."), parent=self)
        _bg(self, ACC_DB.recheck, done)

    def _show_user(self):
        i = self._uinfo
        self._sv.set(f"👤  {i.get('name') or self._user} 님" + (f" · {i['company']}" if i.get("company") else "")
                     + (" · 오프라인" if i.get("offline") else ""))
        if i.get("is_admin"): self._adb.pack(side="left", padx=(0,10), before=self._lb)
        else: self._adb.pack_forget(); self._close_admin()

    def _open_admin(self):
        """관리자 창 (admin_window.py) — 회원 · 변경 요청 · 회사 명단 · 쿠폰 · PC 권한 · 설정"""
        if self._adm is not None and self._adm.winfo_exists():
            self._adm.deiconify(); self._adm.lift(); self._adm.focus_force(); return
        from admin_window import AdminWindow
        self._adm = AdminWindow(self, self._uinfo, self._perm_list(), on_plan=self._reload_plan)

    def _perm_list(self):
        """등급별로 여닫는 것 [(id, 이름)] — PC 권한 표 · 내 등급 창"""
        out = [("bdoi", "안전진단 (BDOI)"), ("insp", "정기점검")]
        for m in self._MODS:
            out.append((m[0], m[1]))
            if m[0] == "basic_design": out.append(("basic_design_pro", "Basic Design 의 Pro 항목"))
        return out

    def _close_admin(self):
        if self._adm is not None and self._adm.winfo_exists(): self._adm.destroy()
        self._adm = None

    def _reload_plan(self):
        """PC 권한을 저장한 뒤 이 런처에도 바로 반영"""
        uid = self._user
        def done(info, err):
            if info and self._user == uid: self._uinfo = info; self._show_user(); self._set_plan()
        _bg(self, ACC_DB.recheck, done)

    def _login(self, info, quiet=False):
        uid = info["id"]; self._user = uid; self._uinfo = info
        nm = info.get("name") or uid
        self._show_user()
        self._recheck_id = self.after(RECHECK_MS, self._recheck)
        self._lb.config(text="  로그아웃  ", bg=GRNH)
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=GRNH))
        # 등급은 로그인 후에 확인·표시
        self._licb.pack(side="left", padx=(0,14), before=self._svl)
        self._set_plan(); st = self._lic
        if not st.get("ok"):
            self.after(150, lambda: self._user and (self._plan_dialog(), self._first_ai()))
        elif LC.should_warn(st) or not quiet:                    # 자동 로그인: 알릴 것이 없으면 조용히
            msg = f"환영합니다, {nm} 님!\n\n{st['message']}"
            if LC.should_warn(st): msg += f"\n\n⚠ {st['days_left']}일 뒤에 끝납니다. 위쪽 등급 버튼에서 쿠폰을 등록할 수 있습니다."
            self.after(150, lambda: (messagebox.showinfo("로그인 성공", msg, parent=self), self._first_ai()))
        else: self.after(600, self._first_ai)

    # ── 로컬 AI (local_ai/) ─────────────────────────────────
    def _first_ai(self):
        """프로그램을 설치하고 처음 로그인했을 때 한 번: 로컬 AI 모델 목록"""
        if not self._user: return
        try:
            from local_ai import window
            window.first(self)
        except Exception as e: print("local_ai:", e)
    def _open_ai(self, _=None):
        """맨 아래 [로컬 AI] → 모델 고르기 · 설치"""
        try:
            from local_ai import window
            window.show(self)
        except Exception as e: messagebox.showerror("로컬 AI", f"로컬 AI 창을 열지 못했습니다.\n({e})", parent=self)
    def _watch_ai(self):
        """받는 동안 맨 아래에 몇 % 인지"""
        try:
            from local_ai import window
            self._ailb.config(text=window.progress())
        except Exception: return
        self.after(1000, self._watch_ai)

    # ── 등급 (로그인 후에만 표시) ───────────────────────────
    def _set_plan(self):
        """로그인한 계정의 등급을 모든 프로그램(LC.status)에 알리고 카드 잠금에 반영"""
        LC.set_account(self._uinfo if self._user else None)
        self._lic = LC.status() if self._user else None
        self._apply_license()

    def _apply_license(self):
        st = self._lic or {}
        if not self._user:
            self._ftr_lic.set("")
        elif LC is not None and st:
            ok = st.get("ok")
            self._licb.config(text=LC.short_text(st),
                              bg=(GRN if st.get("plan") == "pro" else ORG) if ok else RED, fg=WHI)
            self._ftr_lic.set("등급: " + st.get("message","").replace("\n"," · "))
        for mid, c in self._cards.items():
            if not self._user:
                c.lock(); continue
            if LC is not None and LC.allows(st, mid): c.unlock()
            else: c.lock(self._why(mid))
        self._home["plan"].unlock() if self._user else self._home["plan"].lock()          # 일정관리는 등급과 상관없이 (기간이 끝나면 화면에서 보기만)
        self._home["review"].unlock() if self._user else self._home["review"].lock()      # 안의 카드마다 따로 잠김
        for hid, mid in (("survey", "bdoi"), ("insp", "insp")):
            if self._user and LC is not None and LC.allows(st, mid): self._home[hid].unlock()
            else: self._home[hid].lock(self._why(mid) if self._user else "")

    def _why(self, mid):
        """잠긴 카드에 적는 글"""
        st = self._lic or {}; pro = st.get("pro_modules", ())
        if not st.get("ok"): return "이용 기간 끝"
        return "프로 전용" if st.get("plan") != "pro" and ("*" in pro or mid in pro) else "사용할 수 없음"

    def _plan_dialog(self, coupon=False):
        if not self._user: return
        dlg = PlanDlg(self, self._uinfo, self._lic or LC.status(), self._perm_list(), coupon); self.wait_window(dlg)
        if dlg.result and self._user: self._uinfo = dlg.result; self._show_user(); self._set_plan()

    def _locked(self, mid, parent=None):
        """잠긴 카드(또는 parent 창의 잠긴 항목)를 눌렀을 때"""
        parent = parent or self
        if not self._user: self._toggle(); return
        st = self._lic or {}
        if self._why(mid) == "사용할 수 없음":
            messagebox.showinfo("사용할 수 없음", "관리자가 이 등급에서 닫아 둔 항목입니다.", parent=parent); return
        if st.get("ok"):
            name = dict(self._perm_list()).get(mid, "안전진단")
            if not messagebox.askyesno("프로 전용", f"{name} 은(는) 프로 등급에서 쓸 수 있습니다.\n지금 등급: {st['message']}\n\n쿠폰을 등록할까요?", parent=parent): return
        self._plan_dialog(coupon=True)

    def _module_ok(self, mid, parent=None):
        if not self._user: self._locked(mid); return False         # 로그아웃한 뒤 남아 있던 창
        self._lic = LC.status(); self._apply_license()            # 사용 중에 기간이 끝났는지도 확인
        if LC.allows(self._lic, mid): return True
        self._locked(mid, parent); return False

    def _logout(self):
        if self._recheck_id: self.after_cancel(self._recheck_id); self._recheck_id = None
        ACC_DB.logout()
        self._user = ""; self._uinfo = {}; self._lic = None; LC.set_account(None)
        self._adb.pack_forget(); self._close_admin()
        self._show("home")
        self._licb.pack_forget()
        self._sv.set("로그인 후 이용하세요")
        self._lb.config(text="  로그인  ", bg=ACC)
        self._lb.bind("<Leave>", lambda _: self._lb.config(bg=ACC))
        self._apply_license()

    def _mkcb(self, mid):
        def _h():
            if not self._user: return
            if not self._module_ok(mid): return
            if   mid == "cad_analysis":  self._open_cad()
            elif mid == "basic_design":  self._open_basic()
            elif mid == "2d_design":     self._open_2d()
            elif mid == "information":   self._open_information()
            elif mid == "auto_table":    self._open_auto_table()
            elif mid == "report_design": self._open_report()
            elif mid == "csi":           self._open_structure_report()
            elif mid == "spe":           messagebox.showinfo("준비 중", f"{dict((m[0], m[1]) for m in self._MODS)[mid]} 은(는) 준비 중입니다.", parent=self)
            else:                        messagebox.showinfo("준비 중","해당 모듈 준비 중입니다.", parent=self)
        return _h

    def _open_cad(self):
        """CAD Analysis (strcad_cad_analysis/cad_analysis) 실행.
        필요한 패키지가 없으면 이유를 보여 주고 설치를 제안한다 (구버전으로 몰래 넘어가지 않음)."""
        pkg_dir = None
        for d in (BASE_DIR / "strcad_cad_analysis", WORK_DIR / "strcad_cad_analysis", BASE_DIR, WORK_DIR):
            if (d / "cad_analysis" / "ui" / "app.py").exists():
                pkg_dir = d; break
        if pkg_dir is not None:
            if str(pkg_dir) in sys.path: sys.path.remove(str(pkg_dir))
            sys.path.insert(0, str(pkg_dir))              # 항상 이 폴더의 최신 cad_analysis 를 먼저 사용
        for attempt in (1, 2):
            try:
                import cad_analysis
                from cad_analysis.ui.app import open_window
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
            from cad_analysis.survey.bdoi_main import open_window as _bdoi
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

    def _open_plan(self, data=None):
        """일정관리 (team_plan/) — 업무홈 · 캘린더.  data = 다른 창이 보낸 값.  창은 하나만"""
        if self._plan is not None and self._plan.alive():
            self._plan.again(data, "insp"); return
        try:
            from team_plan import open_team_plan
            self._plan = open_team_plan(self, on_module=self._open_module, data=data)
        except Exception as e:
            import traceback
            messagebox.showerror("일정관리 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

    def _open_module(self, mid, data=None):
        """일정관리 · 정기점검 창이 서로를 열 때"""
        if not self._user: return
        if mid == "plan": self._open_plan(data)
        elif mid == "insp" and self._module_ok("insp"): self._open_insp(data)

    def _open_insp(self, data=None):
        """정기점검: 보고서 · 용역관리 · 기성관리 (inspection_report/) — 창은 하나만.  data = 일정관리에서 보낸 값 (열 자리)"""
        if self._insp is not None and self._insp.alive():
            self._insp.again(data, "plan"); return
        try:
            import pypdfium2, reportlab                      # noqa: F401  — 미리보기 · PDF
            from inspection_report import open_inspection_report
        except ImportError as e:
            if not getattr(sys, "frozen", False) and "inspection_report" not in str(e) and messagebox.askyesno("정기점검 — 패키지 필요",
                    f"정기점검에 필요한 파이썬 패키지가 없습니다: {getattr(e, 'name', None) or e}\n\n지금 설치할까요? (pip install -r requirements.txt)", parent=self):
                if self._pip_install(): messagebox.showinfo("정기점검", "설치했습니다. [정기점검]을 다시 눌러 주세요.", parent=self)
                return
            messagebox.showerror("정기점검", f"정기점검을 불러오지 못했습니다.\n({e})", parent=self); return
        try:
            nm = (getattr(self, "_uinfo", None) or {}).get("name") or self._user
            self._insp = open_inspection_report(self, username=nm, data=data, on_module=getattr(self, "_open_module", None))
        except Exception as e:
            import traceback
            messagebox.showerror("정기점검 오류", f"{e}\n\n{traceback.format_exc()}", parent=self)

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
            open_basic_design(self, username=nm, lock_text=lambda f: "" if LC.allows(self._lic or {}, f) else self._why(f),
                              check=self._module_ok)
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
        for m in ("accounts", "admin_window", "cad_analysis.ui.app", "cad_analysis.survey.bdoi_app", "cad_analysis.license.licensing", "cad_analysis.license.licensing_ui", "design_2d", "design_2d.section.panel", "design_2d.plan.panel", "basic_design", "basic_design.rc.slab_lite", "basic_design.rc.slab_table_app", "basic_design.rc.slab_pro_app", "basic_design.rc.beam_lite", "basic_design.rc.beam_pro", "basic_design.rc.column_lite", "basic_design.steel", "basic_design.steel.sections", "basic_design.steel.section_list", "basic_design.steel.member_calc", "basic_design.steel.beam_column",
                  "olefile", "docx", "hwp_reader", "docx_doc", "docx_table", "docx_pages", "hwp_to_word", "report_core", "report_assistant", "reportlab", "anthropic", "inspection_report.app", "team_plan", "pc_web.door", "safety_report.app", "local_ai.window"):
            try: importlib.import_module(m); lines.append("OK " + m)
            except Exception as e: lines.append(f"FAIL {m} {e!r}")
        try:                                     # cad_analysis 하위 폴더(common·recog·ui·sched·building·survey·link·license) 모듈 전부
            import pkgutil, cad_analysis
            mods = [x.name for x in pkgutil.walk_packages(cad_analysis.__path__, "cad_analysis.")]
            bad = []
            for m in mods:
                try: importlib.import_module(m)
                except Exception as e: bad.append(f"{m} {e!r}")
            lines.append(f"OK cad_analysis modules {len(mods)}" if mods and not bad else "FAIL cad_analysis modules " + ("; ".join(bad) or "none found"))
        except Exception as e: lines.append(f"FAIL cad_analysis walk {e!r}")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "autotable"))
        for m in ("auto_table", "at_core.app", "at_core.dxf_read", "at_core.dxf_write", "at_core.table_io", "at_core.image_io", "at_core.design", "at_core.drawing", "at_core.viewer", "at_core.recognize", "openpyxl"):
            try: importlib.import_module(m); lines.append("OK " + m)
            except Exception as e: lines.append(f"FAIL {m} {e!r}")
        try:
            from at_core import dxf_write as _DW
            lines.append(f"{'OK' if os.path.exists(_DW.default_template()) else 'MISSING'} autotable/templates/schedule_form.dxf")
        except Exception as e: lines.append(f"FAIL autotable template {e!r}")
        from cad_analysis import theme
        for rel in (("cad_analysis", "assets", "icon.ico"), ("mobile", "index.html"), ("mobile", "js", "sketch.js"), ("mobile", "css", "theme.css")):
            p = theme.resource(*rel); lines.append(f"{'OK' if os.path.exists(p) else 'MISSING'} {'/'.join(rel)}")
        try:                                     # 정기점검 편집 화면
            from inspection_report.server import WEB
            for f in ("index.html", "edit.js", "ai.js", "split.js", "edit.css", "home.html", "home.js", "home.css"): lines.append(f"{'OK' if os.path.exists(os.path.join(WEB, f)) else 'MISSING'} inspection_report/web/{f}")
        except Exception as e: lines.append(f"FAIL inspection_report web {e!r}")
        try:                                     # 앱의 팀 자료를 쓰는 창 (정기점검 · 일정관리)
            from pc_web import host as PW
            for p in (os.path.join(PW.HERE, "web", "pc.js"), os.path.join(PW.MOBILE, "js", "team.js"), os.path.join(PW.MOBILE, "modules", "_shared", "team-ui.js")): lines.append(f"{'OK' if os.path.exists(p) else 'MISSING'} pc_web {os.path.basename(p)}")
        except Exception as e: lines.append(f"FAIL pc_web {e!r}")
        try:                                     # 일정관리 화면
            from team_plan import WEB as TW
            for f in ("index.html", "week.js", "board.js", "home.js", "plan_pc.css", "board.css"): lines.append(f"{'OK' if os.path.exists(os.path.join(TW, f)) else 'MISSING'} team_plan/web/{f}")
        except Exception as e: lines.append(f"FAIL team_plan web {e!r}")
        try:                                     # 안전진단 보고서 화면
            from safety_report.app import WEB as SW
            for f in ("index.html", "book.js", "book.css", "edit.html", "edit.js", "edit.css"): lines.append(f"{'OK' if os.path.exists(os.path.join(SW, f)) else 'MISSING'} safety_report/web/{f}")
        except Exception as e: lines.append(f"FAIL safety_report web {e!r}")
        lines.append("license " + LC.status().get("state", "?") if LC else "FAIL license")
        try:                                     # 도면 사진 인식 (OpenCV + 글자 인식 모델)
            import numpy as np, cv2
            from cad_analysis.recog import photo_plan as PP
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
