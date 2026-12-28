"""시험용 Ollama: /api/version · tags · pull · chat · delete 를 흉내 냄.  answers = 차례로 줄 답 (dict · 글 · 함수(요청) · "hang")"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOllama:
    def __init__(self, version="0.40.22", models=()):
        self.version, self.models, self.answers, self.asked, self.slow, self.cut, me = version, list(models), [], [], 0, [], self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _j(self, x, code=200):
                b = json.dumps(x).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self._j({"version": me.version} if self.path == "/api/version" else {"models": [{"name": m} for m in me.models]})

            def do_DELETE(self):
                me.models.remove(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"])
                self._j({})

            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                try:
                    self.pull(q) if self.path == "/api/pull" else self.chat(q)
                except OSError:
                    me.cut.append(self.path)

            def _s(self, x):
                self.wfile.write(json.dumps(x).encode() + b"\n")
                self.wfile.flush()

            def pull(self, q):
                self.send_response(200)
                self.end_headers()
                self._s({"status": "pulling manifest"})
                for i in range(1, 11):
                    time.sleep(me.slow)
                    self._s({"status": "pulling a", "digest": "a", "total": 5_000_000_000, "completed": 500_000_000 * i})
                self._s({"status": "verifying sha256 digest"})
                me.models.append(q["model"])
                self._s({"status": "success"})

            def chat(self, q):
                me.asked.append(q)
                a = me.answers.pop(0)
                if a == "hang":                               # 모델을 켜는 동안: 머리글도 아직 안 보냄
                    self.connection.settimeout(20)
                    if not self.connection.recv(1):
                        me.cut.append(self.path)
                    return
                if isinstance(a, tuple):
                    return self._j({"error": a[1]}, a[0])
                a = a(q) if callable(a) else a
                t = a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)
                self.send_response(200)
                self.end_headers()
                for i in range(0, len(t), 40):
                    self._s({"message": {"role": "assistant", "content": t[i:i + 40]}, "done": False})
                self._s({"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 100})
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
