"""시험용 claude · codex: PATH 맨 앞에 놓는 가짜 프로그램.  받은 것은 asked() 로, 줄 답은 answers 로 (글 속의 {T:낱말} 은 그 글의 T번호로 바뀜)"""
import json
import os
import sys

SRC = r'''#!%s
import json, os, re, sys, time
D, A = %r, sys.argv[1:]
who = os.path.basename(sys.argv[0])
S = json.load(open(D + "/state.json"))
if A[:2] == ["auth", "status"]:
    print(json.dumps(S["claude"])); sys.exit(0 if S["claude"].get("loggedIn") else 1)
if A[:2] == ["login", "status"]:
    sys.stderr.write(S["codex"] + "\n"); sys.exit(0 if S["codex"].startswith("Logged in") else 1)
if A == ["exec", "--help"]:
    print("--ignore-user-config --output-schema --effort --no-subagents --web-search"); sys.exit()
if A == ["features", "list"]:
    print("shell_tool stable true\napps stable true"); sys.exit()
if A in (["auth", "login"], ["login"]):
    if S.get("slow"):
        time.sleep(60)
    S.update(claude={"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro"}, codex="Logged in using ChatGPT")
    json.dump(S, open(D + "/state.json", "w")); sys.exit()
if A in (["auth", "logout"], ["logout"]):
    if not S.get("stuck"):
        S.update(claude={"loggedIn": False, "authMethod": "none"}) if who == "claude" else S.update(codex="Not logged in")
        json.dump(S, open(D + "/state.json", "w"))
    print(S.get("bye", ""))
    sys.exit(S.get("stuck") == "error" and "network down")
q = sys.stdin.read()
n = len(os.listdir(D + "/asked"))
pic = [open(A[i + 1], "rb").read(3).hex() for i, x in enumerate(A) if x == "-i"]
json.dump({"who": who, "argv": A, "q": q, "pic": pic, "cwd": os.getcwd(), "files": os.listdir("."), "pid": os.getpid()}, open(D + "/asked/%%03d" %% n, "w"))
a = S["answers"][n]
if a == "hang":
    time.sleep(60)
if isinstance(a, dict):
    text = q if who == "codex" else "\n".join(b.get("text", "") for b in json.loads(q)["message"]["content"])
    a = json.loads(re.sub(r"\{T:(.*?)\}", lambda m: re.search(r"\[(T\d+)\] [^|\n]*" + m[1], text)[1], json.dumps(a, ensure_ascii=False)))
if who == "claude":
    print(json.dumps({"type": "system"}))
    print(json.dumps({"type": "result", "is_error": isinstance(a, str), "result": a if isinstance(a, str) else "", "structured_output": None if isinstance(a, str) else a, "total_cost_usd": 0.5}))
elif isinstance(a, str):
    print(json.dumps({"type": "turn.failed", "error": {"message": a}})); sys.exit(1)
else:
    print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(a)}}))
    print(json.dumps({"type": "turn.completed"}))
'''


class FakeCli:
    def __init__(self, d, monkeypatch):
        self.d, self.s = str(d), {"claude": {"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "max"}, "codex": "Logged in using ChatGPT", "answers": []}
        os.makedirs(self.d + "/asked")
        for n in ("claude", "codex"):
            with open(f"{self.d}/{n}", "w", encoding="utf-8") as f:
                f.write(SRC % (sys.executable, self.d))
            os.chmod(f"{self.d}/{n}", 0o755)
        monkeypatch.setenv("PATH", self.d + os.pathsep + os.environ["PATH"])
        monkeypatch.delenv("CODEX_API_KEY", raising=False)
        self.set()

    def set(self, **k):
        self.s.update(k)
        with open(self.d + "/state.json", "w", encoding="utf-8") as f:
            json.dump(self.s, f)

    def asked(self):
        out = []
        for n in sorted(os.listdir(self.d + "/asked")):
            with open(f"{self.d}/asked/{n}", encoding="utf-8") as f:
                out.append(json.load(f))
        return out


def ans(say="", photos=(), edits=()):
    return {"say": say, "view_photos": list(photos), "propose_edits": list(edits)}
