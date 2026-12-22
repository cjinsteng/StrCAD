"""PC 로그인(accounts.py) 시험 — 가짜 계정 서버로: python -m unittest tests.test_accounts"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(1, os.path.join(sys.path[0], "strcad_cad_analysis"))
import accounts as A  # noqa: E402
from cad_analysis.license import licensing as LC  # noqa: E402


class Fake(BaseHTTPRequestHandler):
    calls, status, refresh_ok, n, pw_err, saved, plan = [], {}, True, 0, None, {}, None

    def log_message(self, *a):
        pass

    def do_POST(self):
        F = Fake
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        F.calls.append(self.path)
        F.saved[self.path.rsplit("/", 1)[-1]] = body
        code, out = 200, None
        if self.path.endswith("login_lookup"):
            ok = body == {"p_login": "hong", "p_pw": "abcd1234"}
            out = {"email": "h@x.kr"} if ok else {"error": "아이디 또는 비밀번호가 맞지 않습니다"}
        elif self.path.endswith("save_profile"):
            F.status.update(profile_ok=True, login_id=body["p_login"], name=body["p_name"], org=body["p_org"])
            out = dict(F.status)
        elif self.path.endswith("redeem_coupon"):
            out = {"error": "없는 쿠폰이거나 사용할 수 없는 쿠폰입니다"}
            if body["p_code"] == "STR-1":
                F.status.update(plan="pro", source="coupon", pro_until=iso(30))
                out = dict(F.status, added_days=30)
        elif "grant_type=refresh_token" in self.path and not F.refresh_ok:
            code, out = 400, {"error_description": "Invalid Refresh Token"}
        elif "/token" in self.path:
            F.n += 1
            out = {"access_token": f"a{F.n}", "refresh_token": f"r{F.n}", "expires_in": 3600}
        elif self.path.endswith("my_status"):
            out = dict(F.status) if self.headers["Authorization"] == f"Bearer a{F.n}" else None
        elif self.path.endswith("pc_plan"):
            code, out = (200, F.plan) if F.plan else (404, {"code": "PGRST202", "message": "Could not find the function"})
        elif self.path.endswith("admin_users"):
            out = [{"id": "1"}] if F.status.get("source") == "admin" else {"error": "관리자만 할 수 있습니다"}
        b = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        code, out = (422, {"msg": Fake.pw_err}) if Fake.pw_err else (200, {})
        if not Fake.pw_err:
            Fake.status["has_pw"] = True
            Fake.saved["pw"] = body["password"]
        b = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def iso(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def browser(query="code=abc"):
    """가짜 브라우저: 구글 확인이 끝난 것처럼 이 PC 주소로 돌아옴"""
    def go(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert q["provider"] == "google" and q["redirect_to"].startswith("http://127.0.0.1:")
        threading.Thread(target=lambda: urllib.request.urlopen(q["redirect_to"] + "?" + query).read(), daemon=True).start()
        return True
    return go


FORM = {"login": "newbie", "pw": "abcd1234", "pw2": "abcd1234", "name": "김신입", "birth": "1990.01.31", "phone": "010-1234-5678",
        "org_type": "student", "org": "서울대학교", "dept": "건축공학과", "agree": True, "marketing": False}


class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        A.URL = f"http://127.0.0.1:{self.srv.server_port}"
        self.tmp = tempfile.TemporaryDirectory()
        A.DIR = self.tmp.name
        A.SESSION_PATH = os.path.join(A.DIR, "session.dat")
        A.LAST_ID_PATH = os.path.join(A.DIR, "last_id.txt")
        A._sess = None
        Fake.calls, Fake.refresh_ok, Fake.pw_err = [], True, None
        A.webbrowser = type("W", (), {"open": staticmethod(browser())})
        LC.DIR = self.tmp.name
        LC.LIC_PATH = os.path.join(self.tmp.name, "license.key")
        LC.STATE_PATH = os.path.join(self.tmp.name, ".state")
        LC.set_account(None)
        Fake.plan = None
        Fake.status = {"login_id": "hong", "name": "홍길동", "org": "회사A", "email": "h@x.kr", "plan": "pro",
                       "source": "company", "profile_ok": True, "offline_days": "3"}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def restart(self, **change):
        """프로그램을 껐다 켠 것처럼 (저장된 로그인만 남음). change = 저장 값 바꾸기"""
        A._sess = dict(A._sess, **change)
        A._store()
        A._sess = None

    def test_login_and_resume(self):
        u = A.login(" Hong ", "abcd1234")
        self.assertEqual((u["id"], u["name"], u["company"], u["plan_text"]), ("hong", "홍길동", "회사A", "프로 (회사)"))
        self.assertEqual(A.last_id(), "hong")
        self.assertFalse([c for c in Fake.calls if "license" in c or "device" in c])     # 기기 수에 넣지 않음
        old = A._sess["refresh_token"]
        self.restart(expires_at=0)
        self.assertEqual(A.resume()["name"], "홍길동")
        self.assertNotEqual(A._load()["refresh_token"], old)                              # 새 토큰이 저장됨

    def test_wrong_password(self):
        with self.assertRaisesRegex(A.AccountError, "맞지 않습니다"):
            A.login("hong", "x")
        self.assertIsNone(A.resume())

    def test_not_kept(self):
        A.login("hong", "abcd1234", keep=False)
        self.assertFalse(os.path.exists(A.SESSION_PATH))

    def test_blocked_accounts(self):
        for ch, msg in (({"source": "revoked"}, "정지"), ({"profile_ok": False}, "가입 정보")):
            Fake.status.update(ch)
            with self.assertRaisesRegex(A.AccountError, msg):
                A.login("hong", "abcd1234")
            self.assertIsNone(A._sess)
            self.assertFalse(os.path.exists(A.SESSION_PATH))
            Fake.status.update(source="company", profile_ok=True)

    def test_revoked_later(self):
        A.login("hong", "abcd1234")
        Fake.status["source"] = "revoked"
        with self.assertRaisesRegex(A.AccountError, "정지"):
            A.recheck()
        self.assertFalse(os.path.exists(A.SESSION_PATH))

    def test_expired(self):
        A.login("hong", "abcd1234")
        self.restart(expires_at=0)
        Fake.refresh_ok = False
        with self.assertRaises(A.ExpiredError):
            A.resume()
        self.assertFalse(os.path.exists(A.SESSION_PATH))

    def test_offline(self):
        A.login("hong", "abcd1234")
        A.URL = "http://127.0.0.1:9"
        self.restart()
        self.assertTrue(A.resume()["offline"])
        for days in (4, -1):                                                              # 기간 지남 · 날짜 되돌림
            A._sess = A._load()
            self.restart(checked=time.time() - days * 86400)
            with self.assertRaises(A.OfflineError):
                A.resume()
        self.assertTrue(os.path.exists(A.SESSION_PATH))
        with self.assertRaises(A.OfflineError):
            A.login("hong", "abcd1234")

    def test_logout_and_cancel(self):
        A.login("hong", "abcd1234")
        A.logout()
        self.assertFalse(os.path.exists(A.SESSION_PATH))
        time.sleep(.3)
        self.assertIn("/auth/v1/logout?scope=local", Fake.calls)                          # 휴대폰 로그인은 그대로
        with self.assertRaisesRegex(A.AccountError, "취소"):
            A.login("hong", "abcd1234", canceled=lambda: True)
        self.assertIsNone(A._sess)

    def test_google_signup(self):
        Fake.status.update(profile_ok=False, login_id=None, has_pw=False, plan="trial", source="trial")
        s = A.google()
        self.assertIsNone(A._sess)                                                        # 가입이 끝나기 전에는 로그인 안 됨
        self.assertIn("code_verifier", Fake.saved["token?grant_type=pkce"])
        need = A.missing(s)
        self.assertEqual(need, {"info", "login", "pw"})
        f = dict(FORM)
        self.assertEqual(A.check_signup(need, f), "")
        Fake.pw_err = "Password should be at least 10 characters"
        with self.assertRaisesRegex(A.AccountError, "짧거나"):
            A.signup(s, f)
        self.assertEqual(A.missing(s), {"pw"})                                            # 다시 누르면 비밀번호만
        Fake.pw_err = None
        A.signup(s, f)
        p = Fake.saved["save_profile"]
        self.assertEqual((p["p_birth"], p["p_org_dept"], Fake.saved["pw"]), ("1990-01-31", "건축공학과", "abcd1234"))
        self.assertEqual(A.commit(s)["id"], "newbie")
        self.assertEqual(A.last_id(), "newbie")

    def test_signup_form(self):
        need = {"info", "login", "pw"}
        for ch, msg in (({"login": "1ab"}, "아이디"), ({"pw": "short1"}, "8~64"), ({"pw": "abcdefgh"}, "영문과 숫자"),
                        ({"pw2": "x"}, "확인"), ({"name": "김"}, "성함"), ({"birth": "19901341"}, "생년월일"),
                        ({"phone": "02-123-4567"}, "휴대폰"), ({"dept": ""}, "학과"), ({"org": ""}, "학교"), ({"agree": False}, "동의")):
            self.assertIn(msg, A.check_signup(need, dict(FORM, **ch)))
        self.assertEqual(A.check_signup(need, dict(FORM, org_type="personal", org="", dept="")), "")

    def test_google_denied_and_cancel(self):
        A.webbrowser.open = staticmethod(browser("error=access_denied"))
        with self.assertRaisesRegex(A.AccountError, "취소"):
            A.google()
        A.webbrowser.open = staticmethod(lambda url: True)
        with self.assertRaisesRegex(A.AccountError, "취소했습니다"):
            A.google(lambda: True)

    def test_plan_and_coupon(self):
        Fake.status.update(plan="trial", source="trial", trial_until=iso(5))
        LC.set_account(A.login("hong", "abcd1234"))
        st = LC.status()
        self.assertEqual((st["ok"], st["days_left"], LC.should_warn(st)), (True, 5, False))
        self.assertEqual({m for m in LC.MODULES if LC.allows(st, m)}, LC.BASIC_MODULES)
        with self.assertRaisesRegex(A.AccountError, "없는 쿠폰"):
            A.redeem("bad")
        info, days = A.redeem("STR-1")
        LC.set_account(info)
        self.assertEqual(days, 30)
        self.assertTrue(all(LC.allows(LC.status(), m) for m in LC.MODULES))
        for ch in ({"plan": "expired"}, {"plan": "trial", "trial_until": iso(-1)}, {"pro_until": iso(-1)}, {"plan": ""}):
            LC.set_account(dict(info, **ch))                                              # 끝난 등급 · 그 뒤 기간이 지난 등급
            self.assertFalse(any(LC.allows(LC.status(), m) for m in LC.MODULES))

    def test_old_key_still_counts(self):
        seed = b"k" * 32
        LC.PUBLIC_KEY_B64, old = LC._b64e(LC.ed25519_public(seed)), LC.PUBLIC_KEY_B64
        try:
            LC.save_key(LC.make_key(seed, {"v": 1, "n": "고객", "m": "*", "e": None, "mods": ["auto_table"]}))
            LC.set_account({"plan": "expired", "name": "홍길동"})
            st = LC.status()
            self.assertTrue(LC.allows(st, "auto_table"))
            self.assertFalse(LC.allows(st, "bdoi"))
        finally:
            LC.PUBLIC_KEY_B64 = old

    def test_pc_plan(self):
        """관리자가 서버에 정한 등급별 PC 권한: 체크한 그대로, 오프라인에서도 유지, 관리자는 전체"""
        def opened(info):
            LC.set_account(info)
            return {m for m in LC.MODULES if LC.allows(LC.status(), m)}
        Fake.status.update(plan="trial", source="trial", trial_until=iso(5))
        Fake.plan = {"basic": ["bdoi", "auto_table"], "pro": ["bdoi", "csi"], "expired": ["information"]}
        self.assertEqual(opened(A.login("hong", "abcd1234")), {"bdoi", "auto_table"})
        url, A.URL = A.URL, "http://127.0.0.1:9"
        self.restart()
        self.assertEqual(opened(A.resume()), {"bdoi", "auto_table"})
        A.URL = url
        Fake.status.update(plan="expired")
        self.assertEqual(opened(A.recheck()), {"information"})
        self.assertIn("체험 끝", LC.short_text(LC.status()))
        with self.assertRaisesRegex(A.AccountError, "관리자만"):
            A.rpc("admin_users")
        Fake.status.update(plan="pro", source="company")
        self.assertEqual(opened(A.recheck()), {"bdoi", "csi"})
        Fake.plan = {"basic": [], "pro": ["*"], "expired": None}                            # 모두 끔 · 전체 · 정하지 않음
        self.assertEqual(opened(A.recheck()), set(LC.MODULES))
        self.assertEqual((LC.plan_modules(Fake.plan, "basic"), LC.plan_modules(Fake.plan, "expired")), (set(), set()))
        Fake.plan = {"basic": [], "pro": [], "expired": []}
        Fake.status.update(source="admin", is_admin=True)
        self.assertEqual(opened(A.recheck()), set(LC.MODULES))
        self.assertEqual(A.rpc("admin_users"), [{"id": "1"}])

    def test_basic_design_pro(self):
        """Basic Design 의 Pro 항목: 기본은 프로만, 관리자가 베이직에도 열 수 있음, 예전 키는 그대로"""
        def ok(**kw):
            LC.set_account(dict({"plan": "trial", "name": "홍", "trial_until": iso(5)}, **kw))
            return LC.allows(LC.status(), "basic_design_pro")
        self.assertFalse(ok())
        self.assertTrue(LC.allows(LC.status(), "basic_design"))
        self.assertTrue(ok(plan="pro", source="company"))
        self.assertTrue(ok(pc_plan={"basic": ["basic_design", "basic_design_pro"]}))
        self.assertFalse(ok(plan="pro", pc_plan={"pro": sorted(LC.MODULES)}))
        self.assertNotIn("전체 기능", LC.status()["message"])
        self.assertTrue(ok(is_admin=True, pc_plan={"pro": []}))
        self.assertTrue(LC.allows({"state": "licensed", "ok": True, "modules": {"basic_design"}}, "basic_design_pro"))

    def test_admin_window_helpers(self):
        try:
            import admin_window as W
        except ImportError:
            self.skipTest("tkinter 없음")
        self.assertTrue(W.org_similar("(주)한빛구조엔지니어링", "한빛구조"))
        self.assertFalse(W.org_similar("한빛구조", "대한구조"))
        self.assertEqual(W.modules_to_save({"a", "b"}, ["a", "b"]), ["*"])
        self.assertEqual(W.modules_to_save({"b"}, ["a", "b"]), ["b"])
        self.assertEqual([W._safe(v) for v in ("=1+1", None, 3)], ["'=1+1", "", "3"])
        users = [{"name": "가", "marketing": True}, {"name": "나"}, {"name": "다", "marketing": True, "revoked": True}]
        self.assertEqual([r[0] for r in W.csv_rows(users, [], [], True)[1:]], ["가"])


if __name__ == "__main__":
    unittest.main()
