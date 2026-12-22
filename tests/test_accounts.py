"""PC 로그인(accounts.py) 시험 — 가짜 계정 서버로: python -m unittest tests.test_accounts"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts as A  # noqa: E402


class Fake(BaseHTTPRequestHandler):
    calls, status, refresh_ok, n = [], {}, True, 0

    def log_message(self, *a):
        pass

    def do_POST(self):
        F = Fake
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        F.calls.append(self.path)
        code, out = 200, None
        if self.path.endswith("login_lookup"):
            ok = body == {"p_login": "hong", "p_pw": "abcd1234"}
            out = {"email": "h@x.kr"} if ok else {"error": "아이디 또는 비밀번호가 맞지 않습니다"}
        elif "grant_type=refresh_token" in self.path and not F.refresh_ok:
            code, out = 400, {"error_description": "Invalid Refresh Token"}
        elif "/token" in self.path:
            F.n += 1
            out = {"access_token": f"a{F.n}", "refresh_token": f"r{F.n}", "expires_in": 3600}
        elif self.path.endswith("my_status"):
            out = dict(F.status) if self.headers["Authorization"] == f"Bearer a{F.n}" else None
        b = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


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
        Fake.calls, Fake.refresh_ok = [], True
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


if __name__ == "__main__":
    unittest.main()
