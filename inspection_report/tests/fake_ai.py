"""시험용 AI 서버: 진짜 anthropic SDK 가 말을 거는 /v1/messages 를 흉내 냄.  answers = 차례로 줄 답 (목록) 또는 함수(요청) → 덩어리 목록"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeAI:
    def __init__(self):
        self.asked, self.answers, me = [], [], self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.asked.append((dict(self.headers), q))
                a = me.answers.pop(0)
                a = a(q) if callable(a) else a
                if isinstance(a, int):
                    b = json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "bad"}}).encode()
                    self.send_response(a)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    self.wfile.write(b)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

                def ev(t, **k):
                    self.wfile.write(f"event: {t}\ndata: {json.dumps(dict(k, type=t))}\n\n".encode())
                ev("message_start", message={"id": "m", "type": "message", "role": "assistant", "model": q["model"], "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 9000, "output_tokens": 1}})
                for i, b in enumerate(a):
                    if b["type"] == "text":
                        ev("content_block_start", index=i, content_block={"type": "text", "text": ""})
                        ev("content_block_delta", index=i, delta={"type": "text_delta", "text": b["text"]})
                    else:
                        ev("content_block_start", index=i, content_block={"type": "tool_use", "id": f"t{len(me.asked)}{i}", "name": b["name"], "input": {}})
                        ev("content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": json.dumps(b["input"])})
                    ev("content_block_stop", index=i)
                ev("message_delta", delta={"stop_reason": "tool_use" if any(b["type"] == "tool_use" for b in a) else "end_turn", "stop_sequence": None}, usage={"output_tokens": 500})
                ev("message_stop")
        self.http = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def client(self):
        import anthropic
        return anthropic.Anthropic(api_key="sk-ant-test", base_url=self.url, max_retries=0)


def text(t):
    return {"type": "text", "text": t}


def tool(name, **q):
    return {"type": "tool_use", "name": name, "input": q}
