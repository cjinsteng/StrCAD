"""StrCAD PC 관리자 창 — 런처에서 관리자로 로그인하면 [🛠 관리자] 버튼으로 열림.

어플 관리자 모드(mobile/js/account.js 의 admin())와 같은 구성 + PC 권한:
  회원 · 변경 요청 · 회사 명단 · 쿠폰 · PC 권한 · 설정
서버 함수(admin_*)를 부르기만 하고, 관리자인지는 서버가 매번 확인함 (server/supabase/*.sql 의 _need_admin()).
PC 권한은 서버에 02_pc_plan.sql 을 넣어야 저장됨 (admin_pc_plan_set · pc_plan).
"""
from __future__ import annotations

import csv
import math
import re
import tkinter as tk
from datetime import date, datetime, timedelta, timezone
from tkinter import filedialog, messagebox, simpledialog, ttk

import accounts as A
from cad_analysis import theme as TH
from cad_analysis.license import licensing as LC
from ui_bg import bg

ORG_T = {"company": "회사", "personal": "개인", "student": "학생"}
FIELD_T = {"org": "소속", "name": "성함", "birth": "생년월일", "phone": "휴대폰"}
ER_T = {"pending": "수정요청 보냄", "accepted": "수정 수락", "changed": "직접 고침", "rejected": "그대로 둠"}
PLANS = (("basic", "베이직", "무료 체험 중"), ("pro", "프로", "회사 명단 · 쿠폰"), ("expired", "체험 끝", "기간이 끝난 회원"))
TYPE_COL = {"company": "#1D3FB8", "personal": "#0F766E", "student": "#B45309"}


# ------------------------------------------------------------------ 글
def _dt(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def d10(iso):
    d = _dt(iso) if iso else None
    return d.strftime("%Y-%m-%d") if d else ""


def dt16(iso):
    d = _dt(iso) if iso else None
    return d.strftime("%Y-%m-%d %H:%M") if d else ""


def is_pro(u):
    return u.get("plan") == "pro"


def left_of(u):
    """남은 기간 → (글, 정렬용 날수)"""
    if u.get("revoked") and not u.get("is_admin"):
        return "정지", -2
    iso = (u.get("pro_until") if u.get("source") == "coupon" else None) if is_pro(u) else u.get("trial_until")
    if is_pro(u) and not iso:
        return "무기한", 99999
    d = _dt(iso) if iso else None
    n = math.ceil((d - datetime.now(timezone.utc)).total_seconds() / 86400) if d else 0
    return (f"{n}일 남음", n) if n > 0 else ("기간 끝", -1)


def org_txt(t, org, dept=None):
    if t == "personal":
        return "개인"
    s = " · ".join(x for x in (org, dept if t == "student" else None) if x)
    return f"{ORG_T[t]} · {s}" if t in ORG_T else s


# 비슷한 소속 이름 (어플 orgSimilar() 와 같은 규칙): (주) · 띄어쓰기 · 끝의 '엔지니어링' 등을 빼고 비교
_CORP = re.compile(r"\(주\)|㈜|주식회사|\(유\)|유한회사|\(사\)|사단법인|\(재\)|재단법인|co\.?,?\s*ltd\.?|inc\.?|corp\.?", re.I)
_SUF = ("엔지니어링", "engineering", "eng", "기술사사무소", "건축사사무소", "사무소", "컨설턴트", "컨설팅", "consultant",
        "consulting", "기술단", "학교")


def _core(v):
    t = re.sub(r"[\s()\[\]·.,\-_'\"]", "", _CORP.sub("", str(v or "").lower()))
    again = True
    while again:
        again = False
        for x in _SUF:
            if len(t) > len(x) + 1 and t.endswith(x):
                t, again = t[:-len(x)], True
    return t


def org_similar(a, b):
    x, y = sorted((_core(a), _core(b)), key=len)
    if not x:
        return False
    if x == y or (len(x) >= 2 and y.startswith(x)) or (len(x) >= 3 and x in y):
        return True
    if len(x) < 4 or len(y) - len(x) > 1:
        return False
    k = next((i for i, c in enumerate(x) if c != y[i]), len(x))              # 글자 하나만 다른가
    return x[k + 1:] == y[k + 1:] if len(x) == len(y) else x[k:] == y[k + 1:]


def modules_to_save(checked, all_ids):
    """체크한 프로그램 → 저장할 목록. 모두 체크 = ["*"] (나중에 새로 생기는 프로그램도 열림)"""
    return ["*"] if set(checked) >= set(all_ids) else [m for m in all_ids if m in checked]


def csv_rows(users, roster, coupons, marketing_only=False):
    """백업 CSV 줄 (어플 exportCsv() 와 같은 칸)"""
    if marketing_only:
        return [["성함", "소속구분", "회사·학교", "학과", "휴대폰", "이메일", "동의일"]] + [
            [u.get("name"), ORG_T.get(u.get("org_type"), ""), u.get("org"), u.get("org_dept"), u.get("phone"), u.get("email"),
             d10(u.get("marketing_at"))] for u in users if u.get("marketing") and not u.get("revoked")]
    out = [["[회원]"], ["이메일", "성함", "생년월일", "소속구분", "회사·학교", "학과", "휴대폰", "행사안내동의", "동의일", "등급", "출처", "프로만료",
                      "정지", "관리자", "기기수", "메모", "첫로그인", "가입정보입력", "최근"]]
    keys = ("email", "name", "birth", "org_type", "org", "org_dept", "phone", "marketing", "marketing_at", "plan", "source",
            "pro_until", "revoked", "is_admin", "dev_n", "memo", "created_at", "joined_at", "last_seen")
    out += [[ORG_T.get(u.get(k), "") if k == "org_type" else u.get(k) for k in keys] for u in users]
    out += [[], ["[회사 명단]"], ["이메일", "이름", "부서", "재직", "추가", "해제"]]
    out += [[r.get(k) for k in ("email", "name", "dept", "active", "added_at", "removed_at")] for r in roster]
    out += [[], ["[쿠폰]"], ["코드", "일수", "인원", "사용", "마감", "메모", "사용가능", "만든날"]]
    out += [[c.get(k) for k in ("code", "days", "max_uses", "used", "expires_at", "memo", "active", "created_at")] for c in coupons]
    return out


def _safe(v):
    """엑셀이 회원이 적은 글을 수식으로 실행하지 않게"""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


# ------------------------------------------------------------------ 창
class AdminWindow(tk.Toplevel):
    TABS = (("users", "회원"), ("changes", "변경 요청"), ("roster", "회사 명단"), ("coupons", "쿠폰"), ("plan", "PC 권한"),
            ("config", "설정"))

    def __init__(self, master, info, mods, on_plan=None):
        super().__init__(master)
        TH.ensure(master)
        st = ttk.Style(self)                                    # 흰 바탕에서도 보이는 보통 버튼
        st.configure("Adm.TButton", background=TH.SURFACE)
        st.map("Adm.TButton", background=[("pressed", TH.PRESS), ("active", TH.HOVER), ("disabled", TH.SOFT)])
        self.me, self.mods, self.on_plan = info, mods, on_plan
        self.users, self.sel = [], None
        self.title("StrCAD 관리자")
        self.configure(bg=TH.SURFACE)
        w, h = min(1240, self.winfo_screenwidth() - 40), min(780, self.winfo_screenheight() - 90)
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{max((self.winfo_screenheight() - h) // 2 - 20, 0)}")
        self.minsize(1000, 600)
        TH.set_icon(self)
        hd = TH.header(self, "관리자", 52)
        tk.Label(hd, text=f"{info.get('name')} 님", bg=TH.NAVY, fg="white", font=TH.FONT_B).pack(side="right", padx=16)
        ttk.Button(hd, style="Adm.TButton", text="새로고침", command=self.reload).pack(side="right")
        self.status = ttk.Label(self, style="Status.TLabel", text="")
        self.status.pack(side="bottom", fill="x")
        self.nb = ttk.Notebook(self, style="Light.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=12, pady=10)
        self.page = {}
        for k, t in self.TABS:
            f = self.page[k] = tk.Frame(self.nb, bg=TH.PANEL)
            self.nb.add(f, text=t)
        self._build_users()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.reload())
        self.lift()
        self.focus_force()

    # ---- 공통
    def tab(self):
        return self.TABS[self.nb.index("current")][0]

    def say(self, text):
        self.status.config(text=text)

    def call(self, fn, done, busy="처리 중…"):
        """서버 일을 뒤에서 하고 done(결과). 실패하면 안내."""
        self.say(busy)
        self.config(cursor="watch")

        def fin(r, err):
            self.config(cursor="")
            self.say("")
            if err:
                self.say(f"실패: {err}")
                messagebox.showerror("관리자", str(err), parent=self)
            else:
                done(r)
        bg(self, fn, fin)

    def rpc(self, name, args, done=None, msg=""):
        def ok(r):
            (done or (lambda _: self.reload()))(r)
            if msg:
                self.say(msg)
        self.call(lambda: A.rpc(name, args), ok)

    def reload(self):
        getattr(self, "load_" + self.tab())()

    def clear(self, key):
        f = self.page[key]
        for c in f.winfo_children():
            c.destroy()
        return f

    def text(self, parent, t, font=TH.FONT, fg=TH.INK, pady=(0, 0), wrap=0, **kw):
        w = tk.Label(parent, text=t, font=font, fg=fg, bg=parent.cget("bg"), anchor="w", justify="left", wraplength=wrap)
        w.pack(fill="x", pady=pady, **kw)
        return w

    def tree(self, parent, cols, height=10):
        """cols = ((id, 제목, 폭), …) → 스크롤 있는 표. 제목을 누르면 정렬"""
        f = tk.Frame(parent, bg=TH.PANEL)
        f.pack(fill="both", expand=True)
        t = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=height, selectmode="browse")
        for cid, title, w in cols:
            t.heading(cid, text=title, command=lambda c=cid: self._sort(t, c))
            t.column(cid, width=w, minwidth=40, stretch=cid in ("org", "memo", "email", "what"))
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("off", foreground=TH.FAINT)
        t.sort_key, t.sort_desc = {}, {}
        return t

    def _sort(self, t, col):
        key = t.sort_key.get(col, lambda iid: (t.set(iid, col) == "", t.set(iid, col)))
        desc = t.sort_desc[col] = not t.sort_desc.get(col, True)
        for parent in ("", *t.get_children("")):
            for i, iid in enumerate(sorted(t.get_children(parent), key=key, reverse=desc)):
                t.move(iid, parent, i)

    # ================================================================== 회원
    def _build_users(self):
        f = self.page["users"]
        bar = tk.Frame(f, bg=TH.PANEL)
        bar.pack(fill="x", padx=12, pady=10)
        tk.Label(bar, text="찾기", bg=TH.PANEL, font=TH.FONT_B).pack(side="left")
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *a: self.show_users())
        ttk.Entry(bar, textvariable=self.q, width=24).pack(side="left", padx=(6, 14))
        self.f = {}
        for key, title, vals, w in (("type", "구분", ("전체", "회사", "개인", "학생", "미입력"), 7),
                                    ("plan", "등급", ("전체", "베이직", "프로"), 7),
                                    ("more", "더 거르기", ("전체", "관리자", "행사 동의", "정지", "기간 끝", "회사 확인 전", "중복 의심", "가입 정보 없음"), 12),
                                    ("view", "보기", ("소속별", "이름순"), 7)):
            tk.Label(bar, text=title, bg=TH.PANEL, font=TH.FONT_B).pack(side="left")
            cb = ttk.Combobox(bar, values=vals, state="readonly", width=w)
            cb.set(vals[0])
            cb.pack(side="left", padx=(6, 14))
            cb.bind("<<ComboboxSelected>>", lambda e: self.show_users())
            self.f[key] = cb
        self.cnt = tk.Label(bar, text="", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT)
        self.cnt.pack(side="right")
        body = tk.Frame(f, bg=TH.PANEL)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        side = tk.Frame(body, bg=TH.SOFT, width=360, highlightthickness=1, highlightbackground=TH.LINE)
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        self.det = tk.Frame(side, bg=TH.SOFT)
        self.det.pack(fill="both", expand=True, padx=14, pady=12)
        left = tk.Frame(body, bg=TH.PANEL)
        left.pack(side="left", fill="both", expand=True)
        t = self.ut = self.tree(left, (("plan", "등급", 60), ("left", "남은 기간", 80), ("type", "구분", 50), ("org", "소속", 150),
                                       ("phone", "휴대폰", 105), ("seen", "최근", 85), ("note", "알림", 110)))
        t.configure(show="tree headings")
        t.heading("#0", text="성함", command=lambda: self._sort_name())
        t.column("#0", width=170, minwidth=110)
        for k, c in TYPE_COL.items():
            t.tag_configure(k, foreground=c)
        t.tag_configure("off", foreground=TH.FAINT)
        t.tag_configure("grp", background=TH.SOFT, font=TH.FONT_B)
        t.sort_key["left"] = lambda iid: left_of(self.by[iid])[1] if iid in self.by else 0
        t.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.by = {}

    def _sort_name(self):
        self.ut.sort_key["#0"] = lambda iid: self.ut.item(iid, "text")
        self._sort(self.ut, "#0")

    @staticmethod
    def _co_members():
        """{회원 번호: 회사 확인했나} — 확인한 회원끼리 과업을 같이 봄. 서버에 03_work_share.sql 이 없으면 {}"""
        try:
            return A.rpc("admin_work_members") or {}
        except A.OfflineError:
            raise
        except A.AccountError as e:
            if getattr(e, "status", None) != 404:
                raise
            return {}

    def load_users(self):
        def ok(r):
            self.users = r[0] or []
            for u in self.users:
                u["co_ok"] = r[2].get(u["id"])       # True 확인 · False 확인 전 · None 회사 아님
            self._count_changes(r[1])
            self.show_users()
        self.call(lambda: (A.rpc("admin_users", {"p_q": None}), A.rpc("admin_changes"), self._co_members()), ok, "회원을 불러오는 중…")

    def _shown(self):
        q = self.q.get().strip().lower()
        ty, pl, mo = (self.f[k].get() for k in ("type", "plan", "more"))
        more = {"전체": lambda u: True, "관리자": lambda u: u.get("is_admin"), "행사 동의": lambda u: u.get("marketing"),
                "정지": lambda u: u.get("revoked"), "기간 끝": lambda u: left_of(u)[1] == -1,
                "회사 확인 전": lambda u: u.get("co_ok") is False and u.get("profile_ok"),
                "중복 의심": lambda u: int(u.get("dup") or 0) > 0, "가입 정보 없음": lambda u: not u.get("profile_ok")}[mo]

        def hit(u):
            if not q:
                return True
            digits = re.sub(r"\D", "", q)
            return (any(q in str(u.get(k) or "").lower() for k in ("name", "email", "org", "org_dept", "login_id", "phone", "memo"))
                    or (len(digits) >= 3 and digits in re.sub(r"\D", "", u.get("phone") or "")))
        return [u for u in self.users if hit(u) and more(u) and (ty == "전체" or ORG_T.get(u.get("org_type"), "미입력") == ty)
                and (pl == "전체" or is_pro(u) == (pl == "프로"))]

    def show_users(self):
        t, us = self.ut, self._shown()
        opened = {t.item(i, "text").rsplit("  (", 1)[0] for i in t.get_children() if i not in self.by and not t.item(i, "open")}
        t.delete(*t.get_children())
        self.by = {u["id"]: u for u in us}
        us.sort(key=lambda u: u.get("name") or "")
        groups = {}
        if self.f["view"].get() == "소속별":
            for u in us:
                nm = {"personal": "개인"}.get(u.get("org_type"), (u.get("org") or "").strip() or "가입 정보 입력 전")
                groups.setdefault((u.get("org_type") or "", nm), []).append(u)
            for i, ((ty, nm), l) in enumerate(sorted(groups.items(), key=lambda x: (-len(x[1]), x[0][1]))):
                sims = [n for (t2, n) in groups if t2 == ty in ("company", "student") and n != nm and org_similar(n, nm)]
                t.insert("", "end", iid=f"g{i}", text=f"{nm}  ({len(l)}명)", open=nm not in opened, tags=("grp",),
                         values=("", "", ORG_T.get(ty, ""), "비슷한 이름: " + ", ".join(sims) if sims else ""))
                for u in l:
                    self._urow(f"g{i}", u)
        else:
            for u in us:
                self._urow("", u)
        self.cnt.config(text=f"{len(us)}명 / 전체 {len(self.users)}명")
        if self.sel in self.by:
            t.selection_set(self.sel)
            t.see(self.sel)
        else:
            self.sel = None
            self.show_detail()

    def _urow(self, parent, u):
        note = []
        if u.get("is_admin"):
            note.append("관리자")
        if u.get("co_ok") is False and u.get("profile_ok"):
            note.append("회사 확인 전")
        if (u.get("change") or {}).get("status") == "pending":
            note.append("변경 요청")
        if u.get("edit_request"):
            note.append(ER_T.get(u["edit_request"].get("status"), ""))
        if int(u.get("dup") or 0):
            note.append("중복 의심")
        self.ut.insert(parent, "end", iid=u["id"], text=u.get("name") or "(이름 없음)", tags=("off" if u.get("revoked") else u.get("org_type") or "",),
                       values=("프로" if is_pro(u) else "베이직", left_of(u)[0], ORG_T.get(u.get("org_type"), ""),
                               "" if u.get("org_type") == "personal" else " · ".join(x for x in (u.get("org"), u.get("org_dept")) if x),
                               u.get("phone") or "", d10(u.get("last_seen")), " · ".join(x for x in note if x)))

    def _pick(self):
        s = self.ut.selection()
        if s and s[0] in self.by:
            self.sel = s[0]
            self.show_detail()

    def set_user(self, u, msg, **args):
        self.rpc("admin_set_user", dict(args, p_id=u["id"]), msg=msg)

    def show_detail(self):
        f = self.det
        for c in f.winfo_children():
            c.destroy()
        u = self.by.get(self.sel)
        if not u:
            self.text(f, "왼쪽에서 회원을 고르면\n정보와 할 수 있는 일이 나옵니다.", fg=TH.MUTED)
            return
        self.text(f, u.get("name") or "(이름 없음)", TH.FONT_L)
        src = {"admin": "관리자", "company": "회사 명단", "coupon": "쿠폰"}.get(u.get("source"), "")
        self.text(f, f"{'프로' if is_pro(u) else '베이직'}{' (' + src + ')' if src else ''} · {left_of(u)[0]}", TH.FONT_B,
                  TH.ACCENT if is_pro(u) else TH.MUTED, (2, 8))
        g = tk.Frame(f, bg=TH.SOFT)
        g.pack(fill="x")
        rows = (("소속", org_txt(u.get("org_type"), u.get("org"), u.get("org_dept"))), ("생년월일", u.get("birth")), ("휴대폰", u.get("phone")),
                ("아이디", u.get("login_id")), ("이메일", u.get("email")), ("가입", d10(u.get("joined_at") or u.get("created_at"))),
                ("최근 접속", dt16(u.get("last_seen"))), ("행사 안내", f"동의 {d10(u.get('marketing_at'))}" if u.get("marketing") else "동의 안 함"),
                ("메모", u.get("memo")))
        for i, (k, v) in enumerate(rows):
            tk.Label(g, text=k, bg=TH.SOFT, fg=TH.MUTED, font=TH.FONT, anchor="nw").grid(row=i, column=0, sticky="nw", pady=1)
            tk.Label(g, text=v or "-", bg=TH.SOFT, fg=TH.INK, font=TH.FONT, anchor="w", justify="left", wraplength=235).grid(
                row=i, column=1, sticky="w", padx=(10, 0), pady=1)
        er = u.get("edit_request")
        if er:
            t = f"{ER_T.get(er.get('status'), '')} {d10(er.get('decided_at') or er.get('created_at'))} · " + " · ".join(
                FIELD_T.get(k, k) for k in er.get("fields") or [])
            if er.get("new_org_type"):
                t += " → " + org_txt(er["new_org_type"], er.get("new_org"), er.get("new_org_dept"))
            if er.get("reply"):
                t += f"\n답: {er['reply']}"
            self.text(f, t, fg=TH.WARN, pady=(6, 0), wrap=320)
        if int(u.get("dup") or 0):
            self.text(f, f"⚠ 성함 · 생년월일이 같은 다른 계정 {u['dup']}개", fg=TH.WARN, pady=(6, 0))

        def row(*btns):
            r = tk.Frame(f, bg=TH.SOFT)
            r.pack(fill="x", pady=(6, 0))
            for text, cmd, style in btns:
                ttk.Button(r, text=text, command=cmd, style=style or "Adm.TButton").pack(side="left", fill="x", expand=True, padx=(0, 4))
        tk.Frame(f, bg=TH.LINE, height=1).pack(fill="x", pady=(10, 4))
        row(("프로 기간 더하기", lambda: self.add_days(u), "Accent.TButton"), ("메모", lambda: self.memo(u), None))
        a = [("정지 해제", lambda: self.set_user(u, "정지를 풀었습니다", p_revoked=False), None) if u.get("revoked")
             else ("이용 정지", lambda: self.revoke(u), "Danger.TButton")]
        if u.get("profile_ok"):
            a.append(("수정요청 취소", lambda: self.rpc("admin_edit_request_cancel", {"p_id": u["id"]}, msg="수정요청을 취소했습니다"), None)
                     if er and er.get("status") == "pending" else ("수정요청", lambda: EditRequest(self, u), None))
        row(*a)
        if u.get("co_ok") is not None and u.get("profile_ok"):
            self.text(f, f"과업 공유: {u.get('org')} 회원들과 같이 봄" if u["co_ok"] else "과업 공유: 회사 확인 전 (혼자만 봄)",
                      fg=TH.OK if u["co_ok"] else TH.WARN, pady=(8, 0), wrap=320)
            if not (u.get("is_admin") and u["co_ok"]):               # 관리자는 늘 확인된 것
                row(("회사 확인 취소", lambda: self.co_member(u, False), None) if u["co_ok"]
                    else ("회사 확인 (과업 공유)", lambda: self.co_member(u, True), "Accent.TButton"))
        if u.get("is_admin"):
            if u.get("role") != "admin":
                self.text(f, "대표 관리자 (해제할 수 없음)", fg=TH.MUTED, pady=(8, 0))
            elif u.get("email") != self.me.get("email"):
                row(("관리자 해제", lambda: self.role(u, False), "Danger.TButton"))
        elif u.get("profile_ok") and not u.get("revoked"):
            row(("관리자로 지정", lambda: self.role(u, True), None))
        self.devbox = tk.Frame(f, bg=TH.SOFT)
        self.devbox.pack(fill="x", pady=(12, 0))
        lim = "제한 없음" if (u.get("dev_limit") or 0) >= 99 else f"{u.get('dev_limit')}대"
        self.text(self.devbox, f"어플 기기 {u.get('dev_n') or 0} / {lim}", TH.FONT_B)
        ttk.Button(self.devbox, style="Adm.TButton", text="기기 보기 · 기기 수 정하기", command=lambda: Devices(self, u)).pack(anchor="w", pady=(4, 0))

    def co_member(self, u, on):
        who = u.get("name") or u.get("email")
        if messagebox.askyesno("회사 확인", f"{who} 님이 '{u.get('org')}' 직원이 맞나요?\n\n확인하면 같은 회사로 확인된 회원끼리 과업 목록을 함께 보고 고칩니다.\n"
                               f"{who} 님이 혼자 쓰던 과업도 회사 목록에 들어갑니다." if on
                               else f"{who} 님이 '{u.get('org')}' 과업 목록을 더 못 보게 할까요?\n이 회원이 올린 과업은 회사 목록에 남습니다.", parent=self):
            self.rpc("admin_work_member_set", {"p_id": u["id"], "p_org": u.get("org"), "p_ok": on}, msg="회사를 확인했습니다" if on else "회사 확인을 취소했습니다")

    def add_days(self, u):
        n = simpledialog.askinteger("프로 기간 더하기", f"{u.get('name') or u.get('email')} 님에게 프로를 며칠 더할까요?", parent=self,
                                    initialvalue=30, minvalue=1, maxvalue=3650)
        if not n:
            return
        now = datetime.now(timezone.utc)
        cur = _dt(u.get("pro_until")) if u.get("pro_until") else None
        self.set_user(u, f"프로 +{n}일", p_pro_until=((max(cur, now) if cur else now) + timedelta(days=n)).isoformat(), p_revoked=False)

    def memo(self, u):
        v = simpledialog.askstring("관리자 메모", "회원에게는 보이지 않습니다. 비우면 지웁니다.", parent=self, initialvalue=u.get("memo") or "")
        if v is not None:
            self.set_user(u, "메모를 저장했습니다", p_memo=v)

    def revoke(self, u):
        v = simpledialog.askstring("이용 정지", f"{u.get('name') or u.get('email')} 님의 이용을 정지합니다.\n체험 · 쿠폰 · 회사 명단이 모두 막히고 남은 프로 기간도 지워집니다.\n\n"
                                   "정지 이유 (메모에 남음):", parent=self, initialvalue=u.get("memo") or "이상 가입")
        if v is not None:
            self.set_user(u, "이용을 정지했습니다", p_revoked=True, p_clear_pro=True, p_memo=v)

    def role(self, u, on):
        who = f"{u.get('name') or '(이름 없음)'} ({u.get('email')})"
        if messagebox.askyesno("관리자", f"{who} 을(를) 관리자로 지정할까요?\n회원 정보 보기 · 정지 · 쿠폰 · 권한 · 설정까지 모두 할 수 있게 됩니다." if on
                               else f"{who} 의 관리자 지정을 해제할까요?", parent=self):
            self.set_user(u, "관리자로 지정했습니다" if on else "관리자를 해제했습니다", p_role="admin" if on else "user")

    # ================================================================== 변경 요청
    def load_changes(self):
        self.call(lambda: A.rpc("admin_changes"), self.show_changes, "변경 요청을 불러오는 중…")

    def show_changes(self, l):
        f = self.clear("changes")
        n = self._count_changes(l)
        box = tk.Frame(f, bg=TH.PANEL)
        box.pack(fill="both", expand=True, padx=12, pady=10)
        self.text(box, f"대기 {n}건 · 성함 · 생년월일 · 휴대폰 · 소속은 여기서 승인해야 바뀝니다. 휴대폰 번호가 다른 계정과 겹치면 승인되지 않습니다.", fg=TH.MUTED, pady=(0, 8))
        t = self.tree(box, (("st", "상태", 60), ("name", "회원", 160), ("what", "바꿀 내용", 480), ("why", "이유", 200), ("at", "요청", 120)))
        by = {}
        for c in l:
            by[str(c["id"])] = c
            t.insert("", "end", iid=str(c["id"]), tags=() if c["status"] == "pending" else ("off",), values=(
                {"pending": "대기", "approved": "승인"}.get(c["status"], "거절"), f"{c.get('name') or '(이름 없음)'} · {c.get('login_id') or ''}",
                self._change_txt(c, " / "), c.get("reject_reason") or c.get("reason") or "", dt16(c.get("created_at"))))
        b = tk.Frame(box, bg=TH.PANEL)
        b.pack(fill="x", pady=(8, 0))

        def go(ok):
            c = by.get((t.selection() or ("",))[0])
            if not c or c["status"] != "pending":
                messagebox.showinfo("변경 요청", "대기 중인 요청을 고르세요.", parent=self)
                return
            why = None
            if ok:
                if not messagebox.askyesno("승인", f"{c.get('name') or c.get('email')} 님의 정보를 바꿀까요?\n\n{self._change_txt(c, chr(10))}"
                                           + ("\n\n회사 확인된 회원이면 새 회사의 과업 목록을 바로 같이 보게 됩니다." if c.get("new_org_type") == "company" else ""), parent=self):
                    return
            else:
                why = simpledialog.askstring("거절", "거절 이유 (본인에게 보입니다)", parent=self, initialvalue="본인 확인이 필요합니다. 연락 주세요")
                if why is None:
                    return
            self.rpc("admin_change_decide", {"p_id": c["id"], "p_ok": ok, "p_reason": why}, msg="승인했습니다" if ok else "거절했습니다")
        ttk.Button(b, text="승인", style="Accent.TButton", command=lambda: go(True)).pack(side="left")
        ttk.Button(b, text="거절", style="Danger.TButton", command=lambda: go(False)).pack(side="left", padx=6)

    def _count_changes(self, l):
        """탭 제목에 대기 건수"""
        n = sum(c["status"] == "pending" for c in l or [])
        self.nb.tab(self.page["changes"], text=f"변경 요청 ({n})" if n else "변경 요청")
        return n

    @staticmethod
    def _change_txt(c, sep):
        out = [f"{t}: {c.get(k) or '-'} → {c['new_' + k]}" for k, t in (("name", "성함"), ("birth", "생년월일"), ("phone", "휴대폰")) if c.get("new_" + k)]
        if c.get("new_org_type"):
            out.append(f"소속: {org_txt(c.get('org_type'), c.get('org'), c.get('org_dept')) or '-'} → "
                       + org_txt(c["new_org_type"], c.get("new_org"), c.get("new_org_dept")))
        return sep.join(out)

    # ================================================================== 회사 명단
    def load_roster(self):
        self.call(lambda: A.rpc("admin_roster"), self.show_roster, "회사 명단을 불러오는 중…")

    def show_roster(self, l):
        f = self.clear("roster")
        box = tk.Frame(f, bg=TH.PANEL)
        box.pack(fill="both", expand=True, padx=12, pady=10)
        self.text(box, "명단에 있는 구글 이메일로 로그인하면 프로(회사)가 됩니다. 해제하면 다음 접속 때 프로가 풀립니다.", fg=TH.MUTED, pady=(0, 8))
        r = tk.Frame(box, bg=TH.PANEL)
        r.pack(fill="x", pady=(0, 8))
        e = {}
        for k, t, w in (("email", "구글 이메일", 28), ("name", "이름", 12), ("dept", "부서", 14)):
            tk.Label(r, text=t, bg=TH.PANEL, font=TH.FONT_B).pack(side="left")
            e[k] = ttk.Entry(r, width=w)
            e[k].pack(side="left", padx=(6, 12))

        def add():
            em = e["email"].get().strip()
            if em:
                self.rpc("admin_roster_set", {"p_email": em, "p_name": e["name"].get().strip() or None, "p_dept": e["dept"].get().strip() or None,
                                              "p_active": True}, self.show_roster, f"{em} 추가")
        ttk.Button(r, text="추가", style="Accent.TButton", command=add).pack(side="left")
        ttk.Button(r, style="Adm.TButton", text="여러 명 붙여넣기…", command=lambda: Bulk(self)).pack(side="left", padx=6)
        t = self.tree(box, (("st", "상태", 60), ("name", "이름", 120), ("dept", "부서", 140), ("email", "이메일", 260), ("join", "가입", 110), ("at", "추가 / 해제", 110)))
        by = {}
        for i, x in enumerate(l):
            by[str(i)] = x
            t.insert("", "end", iid=str(i), tags=() if x["active"] else ("off",), values=(
                "재직" if x["active"] else "해제", x.get("name") or "", x.get("dept") or "", x["email"], "가입함" if x.get("joined") else "로그인 전",
                d10(x.get("added_at") if x["active"] else x.get("removed_at"))))
        b = tk.Frame(box, bg=TH.PANEL)
        b.pack(fill="x", pady=(8, 0))

        def go(on):
            x = by.get((t.selection() or ("",))[0])
            if not x or bool(x["active"]) == on:
                messagebox.showinfo("회사 명단", "해제된 사람을 고르세요." if on else "재직 중인 사람을 고르세요.", parent=self)
            elif on or messagebox.askyesno("해제", f"{x.get('name') or x['email']} 을(를) 회사 명단에서 해제할까요?\n프로 이용권이 끊깁니다.", parent=self):
                self.rpc("admin_roster_set", {"p_email": x["email"], "p_active": on}, self.show_roster, "복구했습니다" if on else "해제했습니다")
        ttk.Button(b, text="해제 (퇴사)", style="Danger.TButton", command=lambda: go(False)).pack(side="left")
        ttk.Button(b, style="Adm.TButton", text="복구", command=lambda: go(True)).pack(side="left", padx=6)
        tk.Label(b, text=f"재직 {sum(bool(x['active']) for x in l)}명", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT).pack(side="right")

    # ================================================================== 쿠폰
    def load_coupons(self):
        self.call(lambda: A.rpc("admin_coupons"), self.show_coupons, "쿠폰을 불러오는 중…")

    def show_coupons(self, l, made=""):
        f = self.clear("coupons")
        box = tk.Frame(f, bg=TH.PANEL)
        box.pack(fill="both", expand=True, padx=12, pady=10)
        r = tk.Frame(box, bg=TH.PANEL)
        r.pack(fill="x", pady=(0, 8))
        e = {}
        for k, t, w, v in (("days", "프로 기간(일)", 6, "30"), ("uses", "사용 인원", 5, "1"), ("exp", "등록 마감 (2027-01-31, 비우면 없음)", 11, ""), ("memo", "메모", 18, "")):
            tk.Label(r, text=t, bg=TH.PANEL, font=TH.FONT_B).pack(side="left")
            e[k] = ttk.Entry(r, width=w)
            e[k].insert(0, v)
            e[k].pack(side="left", padx=(6, 12))

        def make():
            try:
                days, uses, x = int(e["days"].get()), int(e["uses"].get()), e["exp"].get().strip()
                if days < 1 or uses < 1:
                    raise ValueError
                exp = datetime.combine(date.fromisoformat(x), datetime.max.time().replace(microsecond=0)).astimezone().isoformat() if x else None
            except ValueError:
                messagebox.showwarning("쿠폰", "기간 · 인원은 1 이상의 숫자, 마감은 2027-01-31 처럼 넣어 주세요.", parent=self)
                return
            args = {"p_days": days, "p_max_uses": uses, "p_expires_at": exp, "p_memo": e["memo"].get().strip() or None}

            def work():
                code = A.rpc("admin_coupon_create", args)["code"]
                return code, A.rpc("admin_coupons")
            self.call(work, lambda z: self.show_coupons(z[1], z[0]))
        ttk.Button(r, text="쿠폰 만들기", style="Accent.TButton", command=make).pack(side="left")

        def copy(code):
            self.clipboard_clear()
            self.clipboard_append(code)
            self.say(f"{code} 를 복사했습니다")
        if made:
            m = tk.Frame(box, bg=TH.OK_BG, highlightthickness=1, highlightbackground=TH.OK_LINE)
            m.pack(fill="x", pady=(0, 8))
            tk.Label(m, text=f"새 쿠폰   {made}", bg=TH.OK_BG, font=TH.FONT_L).pack(side="left", padx=12, pady=8)
            ttk.Button(m, style="Adm.TButton", text="복사", command=lambda: copy(made)).pack(side="left")
        t = self.tree(box, (("code", "쿠폰", 150), ("st", "상태", 70), ("days", "기간", 60), ("used", "사용", 70), ("exp", "등록 마감", 100), ("memo", "메모", 200), ("at", "만든 날", 100)))
        t.configure(show="tree headings")
        t.column("#0", width=26, minwidth=26, stretch=False)
        for c in l:
            t.insert("", "end", iid=c["code"], tags=() if c["active"] else ("off",), values=(
                c["code"], "사용 가능" if c["active"] else "꺼짐", f"{c['days']}일", f"{c['used']}/{c['max_uses']}명", d10(c.get("expires_at")), c.get("memo") or "", d10(c.get("created_at"))))
            for i, u in enumerate(c.get("users") or []):
                t.insert(c["code"], "end", iid=f"{c['code']}#{i}", tags=("off",), values=("", "", "", "", "", f"{u.get('name') or ''} {u.get('email') or '(탈퇴)'}", d10(u.get("at"))))
        b = tk.Frame(box, bg=TH.PANEL)
        b.pack(fill="x", pady=(8, 0))
        by = {c["code"]: c for c in l}

        def sel(fn):
            c = by.get((t.selection() or ("",))[0].split("#")[0])
            fn(c) if c else messagebox.showinfo("쿠폰", "쿠폰을 고르세요.", parent=self)
        ttk.Button(b, style="Adm.TButton", text="복사", command=lambda: sel(lambda c: copy(c["code"]))).pack(side="left")
        ttk.Button(b, style="Adm.TButton", text="끄기 / 다시 켜기", command=lambda: sel(lambda c: self.rpc(
            "admin_coupon_set", {"p_code": c["code"], "p_active": not c["active"]}, self.show_coupons))).pack(side="left", padx=6)
        tk.Label(b, text="▸ 를 누르면 쓴 사람이 나옵니다", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT).pack(side="right")

    # ================================================================== PC 권한
    def load_plan(self):
        def work():
            try:
                return A.rpc("pc_plan"), True
            except A.OfflineError:
                raise
            except A.AccountError as e:
                if getattr(e, "status", None) == 404:
                    return None, False
                raise
        self.call(work, lambda r: self.show_plan(*r), "PC 권한을 불러오는 중…")

    def show_plan(self, plan, ready=True):
        f = self.clear("plan")
        box = tk.Frame(f, bg=TH.PANEL)
        box.pack(anchor="nw", padx=20, pady=16)
        self.text(box, "회원 등급마다 PC에서 열 수 있는 프로그램", TH.FONT_L)
        self.text(box, "체크한 프로그램만 열립니다. 저장하면 회원 PC에는 다음에 켤 때, 켜 둔 PC에는 1시간 안에 반영됩니다. 관리자는 항상 전체를 씁니다.",
                  fg=TH.MUTED, pady=(4, 12))
        if not ready:
            self.text(box, "아직 저장할 수 없습니다. 서버 업데이트가 필요합니다: Supabase › SQL Editor 에서 02_pc_plan.sql 을 실행한 뒤 [새로고침]을 누르세요.\n"
                      "지금은 아래 기본값으로 동작합니다.", TH.FONT_B, TH.WARN, (0, 12), 900)
        g = tk.Frame(box, bg=TH.LINE)
        g.pack(anchor="w")
        ids = [m for m, _ in self.mods]
        self.pv = {}

        def cell(r, c, w=17, bg=TH.PANEL, **kw):
            x = tk.Label(g, bg=bg, width=w, pady=7, **kw)
            x.grid(row=r, column=c, sticky="nsew", padx=1, pady=1)
        cell(0, 0, 26, TH.SOFT, text="프로그램", font=TH.FONT_B)
        for j, (k, t, sub) in enumerate(PLANS, 1):
            cell(0, j, bg=TH.SOFT, text=f"{t}\n{sub}", font=TH.FONT_B)
        for i, (mid, name) in enumerate(self.mods, 1):
            cell(i, 0, 26, text=name, font=TH.FONT_M, anchor="w", padx=12)
            for j, (k, _, _) in enumerate(PLANS, 1):
                allow = LC.plan_modules(plan, k)
                v = self.pv[k, mid] = tk.BooleanVar(self, value="*" in allow or mid in allow)
                h = tk.Frame(g, bg=TH.PANEL)
                h.grid(row=i, column=j, sticky="nsew", padx=1, pady=1)
                ttk.Checkbutton(h, variable=v).pack(expand=True)
        b = tk.Frame(box, bg=TH.PANEL)
        b.pack(fill="x", pady=(14, 0))

        def default():
            for (k, mid), v in self.pv.items():
                v.set("*" in LC.PLAN_DEFAULT[k] or mid in LC.PLAN_DEFAULT[k])

        def save():
            args = {f"p_{k}": modules_to_save([m for m in ids if self.pv[k, m].get()], ids) for k, _, _ in PLANS}
            if not messagebox.askyesno("PC 권한", "이대로 저장할까요?\n\n" + "\n".join(
                    f"{t}: " + ("전체" if args[f"p_{k}"] == ["*"] else ", ".join(n for m, n in self.mods if m in args[f"p_{k}"]) or "없음") for k, t, _ in PLANS), parent=self):
                return

            def ok(r):
                self.show_plan(r)
                self.say("PC 권한을 저장했습니다")
                if self.on_plan:
                    self.on_plan()
            self.call(lambda: A.rpc("admin_pc_plan_set", args), ok, "저장 중…")
        s = ttk.Button(b, text="저장", style="Accent.TButton", command=save)
        s.pack(side="left")
        ttk.Button(b, style="Adm.TButton", text="기본값으로 채우기", command=default).pack(side="left", padx=8)
        if not ready:
            s.config(state="disabled")

    # ================================================================== 설정
    def load_config(self):
        self.call(lambda: A.rpc("app_public"), self.show_config, "설정을 불러오는 중…")

    def show_config(self, p):
        f = self.clear("config")
        box = tk.Frame(f, bg=TH.PANEL)
        box.pack(anchor="nw", fill="x", padx=20, pady=14)

        def put(k, v, msg="저장했습니다"):
            self.rpc("admin_config_set", {"p_k": k, "p_v": str(v)}, self.show_config, msg)

        def head(t, sub=""):
            self.text(box, t, TH.FONT_B, TH.NAVY, (12, 0))
            if sub:
                self.text(box, sub, fg=TH.MUTED, wrap=1000)

        def choice(label, k, vals, unit, lo, hi):
            r = tk.Frame(box, bg=TH.PANEL)
            r.pack(fill="x", pady=(6, 0))
            tk.Label(r, text=label, bg=TH.PANEL, font=TH.FONT, width=16, anchor="w").pack(side="left")
            cur = str(p.get(k))
            for v in vals:
                ttk.Button(r, text=f"{v}{unit}", style="Accent.TButton" if str(v) == cur else "Adm.TButton",
                           command=lambda v=v: put(k, v)).pack(side="left", padx=(0, 6))

            def ask():
                n = simpledialog.askinteger("설정", f"{label} ({lo}~{hi}{unit})", parent=self, initialvalue=int(cur), minvalue=lo, maxvalue=hi)
                if n is not None:
                    put(k, n)
            ttk.Button(r, style="Adm.TButton", text="직접", command=ask).pack(side="left")
            tk.Label(r, text=f"지금 {cur}{unit}", bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT).pack(side="left", padx=10)
        on = str(p.get("enforce")) == "1"
        head("어플 잠금: " + ("켜짐" if on else "꺼짐"), (f"가입 후 {p.get('trial_days')}일 무료 체험이 끝나면 어플은 뷰어(보기 · 저장 · 공유만)가 되고, 프로 기능은 프로만 씁니다." if on
             else "어플은 기간과 상관없이 모든 사람이 모든 기능을 씁니다.") + " PC는 이 설정과 상관없이 항상 [PC 권한]대로 잠깁니다.")

        def lock():
            if messagebox.askyesno("어플 잠금", "잠금을 끌까요? 어플에서 모두 모든 기능을 쓰게 됩니다." if on else
                                   f"잠금을 켤까요?\n가입 후 {p.get('trial_days')}일이 지난 사람 중 회사 명단 · 쿠폰이 없는 사람은 어플이 뷰어가 됩니다.", parent=self):
                put("enforce", "0" if on else "1")
        ttk.Button(box, text="잠금 끄기" if on else "잠금 켜기", command=lock, style="Adm.TButton" if on else "Navy.TButton").pack(anchor="w", pady=(6, 0))
        head("무료 체험", "가입한 날부터 세며 어플과 PC에 같이 적용됩니다. 이미 가입한 회원의 남은 기간도 바뀝니다.")
        choice("체험 일수", "trial_days", (7, 14, 30), "일", 0, 365)
        head("어플 기기 수", "한 계정으로 같이 쓰는 탭 · 휴대폰 수. 어플 잠금이 켜져 있을 때만 막습니다. 회원별로는 [회원] 탭에서 정합니다.")
        choice("베이직 · 체험", "dev_basic", (1, 2, 3), "대", 1, 10)
        choice("프로", "dev_pro", (1, 2, 3, 5), "대", 1, 10)
        choice("30일 기기 바꾸기", "dev_swaps", (1, 3, 5, 10), "번", 0, 30)
        head("오프라인 사용", "인터넷이 없어도 로그인과 등급이 유지되는 날수입니다. 어플과 PC에 같이 적용됩니다.")
        choice("오프라인 일수", "offline_days", (1, 3, 7, 14), "일", 1, 30)
        head("백업", "행사 · 이벤트 안내는 수신에 동의한 회원에게만 보내세요.")
        r = tk.Frame(box, bg=TH.PANEL)
        r.pack(fill="x", pady=(6, 0))
        ttk.Button(r, style="Adm.TButton", text="회원 · 명단 · 쿠폰 내보내기 (CSV)", command=lambda: self.export(False)).pack(side="left")
        ttk.Button(r, style="Adm.TButton", text="행사 안내 동의자만 (CSV)", command=lambda: self.export(True)).pack(side="left", padx=6)

    def export(self, mk):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile=f"StrCAD_{'행사안내동의' if mk else '계정백업'}_{date.today():%Y%m%d}.csv")
        if not path:
            return

        def work():
            rows = csv_rows(A.rpc("admin_users", {"p_q": None}), [] if mk else A.rpc("admin_roster"), [] if mk else A.rpc("admin_coupons"), mk)
            with open(path, "w", encoding="utf-8-sig", newline="") as fp:
                csv.writer(fp).writerows([[_safe(v) for v in r] for r in rows])
        self.call(work, lambda _: self.say(f"저장했습니다: {path}"), "내보내는 중…")


# ------------------------------------------------------------------ 작은 창
class _Dlg(tk.Toplevel):
    def __init__(self, win, title):
        super().__init__(win, bg=TH.PANEL)
        self.win = win
        self.title(title)
        self.transient(win)
        self.resizable(False, False)
        self.f = tk.Frame(self, bg=TH.PANEL)
        self.f.pack(padx=20, pady=16)
        self.build()
        self.update_idletasks()
        self.geometry(f"+{win.winfo_rootx() + (win.winfo_width() - self.winfo_reqwidth()) // 2}+{win.winfo_rooty() + 90}")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.focus_force()

    def fail(self, e):
        messagebox.showerror("관리자", str(e), parent=self)

    def foot(self, text=None, cmd=None):
        b = tk.Frame(self.f, bg=TH.PANEL)
        b.pack(fill="x", pady=(14, 0))
        if text:
            ttk.Button(b, text=text, style="Accent.TButton", command=cmd).pack(side="right")
        ttk.Button(b, style="Adm.TButton", text="닫기", command=self.destroy).pack(side="right", padx=6)


class EditRequest(_Dlg):
    """회원에게 '이 정보가 맞나요?' 보내기 (어플 editRequestSheet() 와 같음)"""
    def __init__(self, win, u):
        self.u = u
        super().__init__(win, "수정요청")

    def build(self):
        u, w = self.u, self.win
        w.text(self.f, f"{u.get('name')} 님 · 지금 소속: {org_txt(u.get('org_type'), u.get('org'), u.get('org_dept')) or '-'}", TH.FONT_B)
        w.text(self.f, "회원이 어플을 열면 확인 창이 뜹니다. 회원이 수락하거나 직접 고치기 전에는 바뀌지 않습니다.", fg=TH.MUTED, pady=(2, 10))
        r = tk.Frame(self.f, bg=TH.PANEL)
        r.pack(fill="x")
        self.pick = {}
        for k, t in FIELD_T.items():
            v = self.pick[k] = tk.BooleanVar(self, value=k == "org")
            ttk.Checkbutton(r, text=t, variable=v).pack(side="left", padx=(0, 12))
        w.text(self.f, "바꿀 소속 (그대로 두면 확인만 부탁)", TH.FONT_B, pady=(12, 4))
        g = tk.Frame(self.f, bg=TH.PANEL)
        g.pack(fill="x")
        self.ty = ttk.Combobox(g, values=list(ORG_T.values()), state="readonly", width=6)
        self.ty.set(ORG_T.get(u.get("org_type"), "회사"))
        self.ty.pack(side="left")
        names = sorted({x["org"].strip() for x in w.users if x.get("org") and x.get("org_type") == u.get("org_type") in ("company", "student")
                        and org_similar(x["org"], u.get("org")) and x["org"].strip() != (u.get("org") or "").strip()})
        self.org = ttk.Combobox(g, values=names, width=28)                 # 아래 목록 = 비슷한 이름
        self.org.set("" if u.get("org_type") == "personal" else u.get("org") or "")
        self.org.pack(side="left", padx=6)
        tk.Label(g, text="학과", bg=TH.PANEL, font=TH.FONT).pack(side="left")
        self.dept = ttk.Entry(g, width=16)
        self.dept.insert(0, u.get("org_dept") or "")
        self.dept.pack(side="left", padx=6)
        w.text(self.f, "전할 말 (선택, 300자까지)", TH.FONT_B, pady=(12, 4))
        self.msg = tk.Text(self.f, width=64, height=4, font=TH.FONT_M)
        self.msg.pack()
        self.foot("수정요청 보내기", self.send)

    def send(self):
        u, fields = self.u, [k for k, v in self.pick.items() if v.get()]
        if not fields:
            self.fail("수정요청할 항목을 골라 주세요.")
            return
        prop = (None, None, None)
        if "org" in fields:
            ty = next(k for k, t in ORG_T.items() if t == self.ty.get())
            new = (ty, "개인" if ty == "personal" else self.org.get().strip(), self.dept.get().strip() or None if ty == "student" else None)
            if not new[1] or (ty == "student" and not new[2]):
                self.fail("소속 이름(학생은 학과도)을 넣어 주세요.")
                return
            if new != (u.get("org_type"), u.get("org"), u.get("org_dept") or None):
                prop = new
        args = {"p_id": u["id"], "p_fields": fields, "p_msg": self.msg.get("1.0", "end").strip()[:300] or None,
                "p_org_type": prop[0], "p_org": prop[1], "p_org_dept": prop[2]}

        def done(_, err):
            if err:
                self.fail(err)
                return
            self.destroy()
            self.win.reload()
        bg(self, lambda: A.rpc("admin_edit_request", args), done)


class Devices(_Dlg):
    """회원의 어플 기기 · 기기 수"""
    def __init__(self, win, u):
        self.u = u
        super().__init__(win, f"기기: {u.get('name') or u.get('email')}")

    def build(self):
        self.win.text(self.f, "불러오는 중…", fg=TH.MUTED)
        self.run("admin_user_devices", {"p_id": self.u["id"]})

    def run(self, fn, args):
        def work():
            res = A.rpc(fn, args)
            return res if fn != "admin_set_user" else (res, A.rpc("admin_user_devices", {"p_id": self.u["id"]}))

        def done(r, err):
            if err:
                self.fail(err)
                return
            if isinstance(r, tuple):
                self.u.update(r[0])
                r = r[1]
            self.show(r)
        bg(self, work, done)

    def show(self, r):
        for c in self.f.winfo_children():
            c.destroy()
        t = self.win.text
        many = lambda n, u: "제한 없음" if n >= 99 else f"{n}{u}"            # noqa: E731
        t(self.f, f"기기 {len(r['devices'])} / {many(r['limit'], '대')} · 최근 30일 기기 바꾸기 {len(r['swaps'])}번 (남은 {many(r['swaps_left'], '번')})", TH.FONT_B, pady=(0, 8))
        for d in r["devices"]:
            row = tk.Frame(self.f, bg=TH.PANEL)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{d.get('label') or '기기'} · 마지막 {dt16(d.get('last_at'))} · 처음 {d10(d.get('first_at'))}", bg=TH.PANEL, font=TH.FONT).pack(side="left")
            ttk.Button(row, style="Adm.TButton", text="빼기", command=lambda d=d: self.drop(d)).pack(side="right", padx=(16, 0))
        if not r["devices"]:
            t(self.f, "등록된 기기가 없습니다.", fg=TH.MUTED)
        row = tk.Frame(self.f, bg=TH.PANEL)
        row.pack(fill="x", pady=(14, 0))
        tk.Label(row, text="기기 수", bg=TH.PANEL, font=TH.FONT_B).pack(side="left", padx=(0, 8))
        cur = self.u.get("dev_limit_set") or 0
        for v, name in ((0, "등급 기본"), (1, "1대"), (2, "2대"), (3, "3대"), (5, "5대")):
            ttk.Button(row, text=name, style="Accent.TButton" if v == cur else "Adm.TButton",
                       command=lambda v=v: self.run("admin_set_user", {"p_id": self.u["id"], "p_dev_limit": v})).pack(side="left", padx=(0, 4))
        if r["swaps"]:
            ttk.Button(self.f, style="Adm.TButton", text="바꾸기 횟수 초기화", command=lambda: self.run("admin_set_user", {"p_id": self.u["id"], "p_reset_swaps": True})).pack(anchor="w", pady=(10, 0))
        self.foot()

    def drop(self, d):
        if messagebox.askyesno("기기 빼기", f"{d.get('label') or '기기'} 를 뺄까요? (바꾸기 횟수는 세지 않음)", parent=self):
            self.run("admin_device_del", {"p_id": self.u["id"], "p_dev": d["dev_id"]})


class Bulk(_Dlg):
    """회사 명단 여러 명 붙여넣기"""
    def __init__(self, win):
        super().__init__(win, "여러 명 붙여넣기")

    def build(self):
        self.win.text(self.f, "한 줄에 한 명: 이메일, 이름, 부서   (엑셀에서 복사해 붙여도 됩니다)", pady=(0, 6))
        self.t = tk.Text(self.f, width=70, height=14, font=TH.FONT_M)
        self.t.pack()
        self.foot("추가", self.go)

    def go(self):
        rows = [[x.strip() for x in re.split(r"[,\t]", ln)] + ["", ""] for ln in self.t.get("1.0", "end").splitlines()]
        rows = [r for r in rows if "@" in r[0]]
        if not rows:
            self.fail("이메일이 있는 줄이 없습니다.")
            return

        def work():
            bad = []
            for em, nm, dp, *_ in rows:
                try:
                    A.rpc("admin_roster_set", {"p_email": em, "p_name": nm or None, "p_dept": dp or None, "p_active": True})
                except A.OfflineError:
                    raise
                except A.AccountError as e:
                    bad.append(f"{em}: {e}")
            return bad

        def done(bad, err):
            if err:
                self.fail(err)
                return
            if bad:
                messagebox.showwarning("회사 명단", "추가하지 못한 줄:\n" + "\n".join(bad), parent=self)
            self.destroy()
            self.win.reload()
            self.win.say(f"{len(rows) - len(bad)}명 추가")
        bg(self, work, done)
