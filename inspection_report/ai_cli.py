# -*- coding: utf-8 -*-
"""[AI와 작업]을 내 구독으로: 이 PC에 깔려 있고 사용자가 스스로 로그인해 둔 프로그램에 묻기

Claude = Claude Code 의 claude -p (Pro · Max),  Codex = codex exec (ChatGPT Plus · Pro)
  check()  → {"ok", "need": "install" | "login" | "update" | "", "plan": 무엇으로 연결됐나, "api": API 키라 요금이 나옴, "cmd": 단추가 안 될 때 터미널에 넣을 명령}
  install() · login() → 화면의 [설치하기] · [로그인하기].  그 회사의 공식 설치 파일과 그 프로그램의 로그인 명령을 대신 켜 줄 뿐임
  logout() → 화면의 [로그아웃].  이것도 그 프로그램의 로그아웃 명령을 켤 뿐이고, 로그인 파일을 직접 지우지 않음
  ask(글, 대화, 시작한 프로세스를 받을 함수) → (답 {say, view_photos, propose_edits}, 요금 어림)
지킬 것 (두 회사의 규정, 2026-12 확인: code.claude.com/docs/en/legal-and-compliance · learn.chatgpt.com/docs/auth)
  로그인은 그 프로그램이 여는 그 회사의 화면에서 사용자가 직접 함(그 화면을 기록이 없는 새 창에 띄움: ai_login.py). 여기서는 로그인 정보를 읽거나 저장하지 않으며, 프로그램이나 로그인 방식을 바꾸지 않음
부를 때마다 빈 임시 폴더에서 새로 켜고 대화를 처음부터 다시 줌 → PC 에 대화가 남지 않고, 멈추면 그대로 버리면 됨
파일 읽기 · 명령 실행 · 웹 검색 · 연결된 앱은 모두 끔: AI 가 볼 수 있는 것은 여기서 건넨 글과 사진뿐
"""
import base64
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading

from . import ai_login
from .draft import DraftError

WIN = os.name == "nt"
ROOM = 18_000_000                                             # 한 번에 건네는 사진의 합(글자 수).  이보다 많으면 Claude Code 가 말없이 몇 장을 뺌 (2.1.358 에서 24MB)
LIMIT = 900                                                   # 답을 기다리는 시간(초)
HOW = """

이 연결에서는 view_photos 와 propose_edits 를 도구로 부르지 않고 답의 칸으로 냅니다. 답은 늘 세 칸입니다.
- say: 사용자에게 할 말. 사진을 청하기만 할 때는 빈 글
- view_photos: 볼 사진 번호 목록, 예: ["P3"]. 없으면 []. 넣으면 다음 차례에 사진이 오고, 그때 이어서 답합니다
- propose_edits: 고칠 글 목록. 없으면 []
다른 도구는 쓰지 않습니다. 파일을 찾거나 명령을 실행하지 마세요. 필요한 것은 모두 대화에 있습니다."""


class Unlinked(DraftError):
    """로그인이 풀렸거나 프로그램이 없어짐 → 연결부터 다시"""


def _opt():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {"start_new_session": True}


def kill(p):
    """우리가 켠 프로세스와 그 아래 것을 끔 (로컬 AI 는 하던 요청을 끊음)"""
    if hasattr(p, "stop"):
        return p.stop()
    if p.poll() is not None:
        return
    try:
        if WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=10, **_opt())
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        p.kill()


def _run(cmd):
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=40, encoding="utf-8", errors="replace", **_opt())
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return -1, "", str(e)


def _first(L):
    return next((x for x in L if x and os.path.isfile(x)), None)


def schema(tools):
    """ai.TOOLS 의 입력 모양 → 답의 모양"""
    t = {x["name"]: x["input_schema"]["properties"] for x in tools}
    p = {"say": {"type": "string"}, "view_photos": t["view_photos"]["photos"], "propose_edits": t["propose_edits"]["edits"]}
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def flat(hist):
    """주고받은 것 → 한 번에 보낼 덩어리 목록"""
    out = []
    for m in hist:
        out.append({"type": "text", "text": "### 사용자 쪽" if m["role"] == "user" else "### 당신이 앞서 한 답"})
        out += m["content"]
    return out


def trim(hist):
    """사진이 너무 많으면 먼저 본 것부터 빼고 뺐다고 적음 → (보낼 대화, 뺀 사진 번호)"""
    left, gone, out = ROOM, set(), []
    for m in reversed(hist):
        c = list(m["content"])
        for i in range(len(c) - 1, -1, -1):
            if c[i]["type"] == "image":
                left -= len(c[i]["source"]["data"])
                if left < 0:
                    gone.add(c[i - 1]["text"].split(":")[0])
                    c[i] = {"type": "text", "text": "(이 사진은 자리가 모자라 뺐습니다. 보지 못한 것으로 여기고, 필요하면 view_photos 로 다시 청하세요)"}
        out.append(dict(m, content=c))
    return out[::-1], gone


class Cli:
    env, most, inside = {}, 0, False                          # most = 한 번에 볼 사진 수(0 = ai.py MOST),  inside = 이 PC 안에서만 돎

    def __init__(self, tools):
        self.schema = schema(tools)

    def install(self, started):
        """공식 설치 파일을 받아 실행 (창 없이)"""
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", f"$ErrorActionPreference='Stop'; irm {self.url}.ps1 | iex"] if WIN else ["bash", "-c", f"set -o pipefail; curl -fsSL {self.url}.sh | bash"]
        with tempfile.TemporaryFile() as f:
            self._wait(cmd, 900, started, stdin=subprocess.DEVNULL, stdout=f, stderr=f, env=dict(os.environ, CODEX_NON_INTERACTIVE="1"), **_opt())
            if self.find():
                return
            f.seek(0)
            t = " ".join(f.read().decode("utf-8", "replace").split())[-300:]
        raise DraftError(f"설치하지 못했습니다. 인터넷 연결이나 백신, 회사의 보안 설정이 막았을 수 있습니다. ({t or '까닭을 알려 주지 않음'})")

    def login(self, started):
        """그 프로그램의 로그인을 켜고, 로그인 화면은 기록이 없는 새 창에 띄움 (ai_login.py)"""
        exe = self.find()
        if not exe:
            raise Unlinked(f"{self.name}를 찾지 못했습니다.")
        s = ai_login.Sign(kill)
        started(s)
        ai_login.run(self.how, ([exe] if isinstance(exe, str) else exe) + self.enter, s, _opt())

    def logout(self, _started=None):
        """그 프로그램의 로그아웃을 켜고 정말 풀렸는지 확인.  이 PC 의 터미널이나 다른 편집기에서 쓰던 것도 같이 풀림"""
        exe = self.find()
        if not exe:
            return
        rc, out, err = _run(([exe] if isinstance(exe, str) else exe) + self.leave)
        if self.check()["ok"]:                                # 환경 변수로 넣은 키 같은 것은 이 명령으로 풀리지 않음
            t = " ".join((err or out).split())[-300:] if rc else ""
            raise DraftError(f"{self.name}의 연결이 풀리지 않았습니다. " + (f"잠시 뒤에 다시 해 주세요. ({t or '까닭을 알려 주지 않음'})" if rc else "로그인 말고 이 PC의 환경 변수나 설정에 따로 넣어 둔 키가 있는지 확인해 주세요."))
        if "didn't confirm" in out + err:                     # 인터넷이 끊긴 채 로그아웃 (2.1.358)
            raise DraftError("이 PC에서는 로그아웃했습니다. 다만 인터넷 문제로 Anthropic에 알리지 못했습니다. 여럿이 쓰는 PC라면 claude.ai/settings/claude-code 에서 이 로그인을 끊어 주세요.")

    def _wait(self, cmd, sec, started, **o):
        try:
            p = subprocess.Popen(cmd, **o)
        except OSError as e:
            raise DraftError(f"프로그램을 켜지 못했습니다. ({e})") from None
        try:
            started(p)
            p.wait(sec)
        except subprocess.TimeoutExpired:
            raise DraftError("너무 오래 걸려 멈췄습니다. 다시 해 주세요.") from None
        finally:
            kill(p)

    def _go(self, cmd, d, started, stdin):
        """실행 → (끝난 값, 나온 줄, 오류 글)"""
        room = os.path.join(d, "room")
        os.mkdir(room)
        with open(stdin, "rb") as fi, open(os.path.join(d, "err"), "w+b") as fe:
            try:
                p = subprocess.Popen(cmd, stdin=fi, stdout=subprocess.PIPE, stderr=fe, cwd=room, env=dict(os.environ, **self.env), **_opt())
            except OSError as e:
                raise Unlinked(f"{self.name}를 켜지 못했습니다. ({e})") from None
            late = threading.Timer(LIMIT, kill, (p,))
            late.start()
            try:
                started(p)
                L = [x.decode("utf-8", "replace") for x in p.stdout]
                p.wait()
            finally:
                on_time = late.is_alive()
                late.cancel()
                kill(p)
                p.stdout.close()
                p.wait(20)
            if not on_time:
                raise DraftError("답이 너무 오래 걸려 멈췄습니다. 요청을 나누어 다시 해 주세요.")
            fe.seek(0)
            return p.returncode, L, fe.read().decode("utf-8", "replace")

    @staticmethod
    def _lines(L):
        for x in L:
            try:
                j = json.loads(x)
            except ValueError:
                continue
            if isinstance(j, dict):
                yield j

    def _fail(self, t):
        """프로그램이 알려 준 까닭 → 화면에 보일 글"""
        t, low = " ".join(t.split())[-300:], t.lower()
        if "unknown option" in low or "unexpected argument" in low or "unknown configuration" in low:
            raise Unlinked(f"{self.name}가 오래된 버전입니다. 새 버전으로 바꾼 뒤 다시 확인해 주세요. ({t})")
        if any(w in low for w in ("not logged in", "/login", "authentication", "unauthorized", "401", "signed in", "sign in again", "log in again")):
            raise Unlinked(f"{self.name}의 로그인이 풀렸습니다. 다시 로그인해 주세요.")
        if "limit" in low:
            raise DraftError(f"지금은 구독의 사용 한도에 닿았습니다. 한도가 풀린 뒤에 다시 하거나 다른 연결로 바꿔 주세요. ({t})")
        raise DraftError(f"{self.name}에서 답을 받지 못했습니다. ({t or '까닭을 알려 주지 않음'})")

    def _fit(self, a):
        """답의 모양 확인"""
        if isinstance(a, dict) and isinstance(a.get("say"), str) and isinstance(a.get("view_photos"), list) and isinstance(a.get("propose_edits"), list):
            return a
        raise DraftError("AI 의 답이 형식에 맞지 않았습니다. 다시 요청해 주세요.")


class Claude(Cli):
    how, name, effort, url, enter, leave = staticmethod(ai_login.claude), "Claude Code", "medium", "https://claude.ai/install", ["auth", "login"], ["auth", "logout"]
    env = {"DISABLE_ERROR_REPORTING": "1", "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1"}      # 오류 보고와 설문은 보내지 않음 (code.claude.com/docs/en/data-usage)

    def find(self):
        w, h = shutil.which("claude"), os.path.expanduser("~")
        if not WIN:
            return w or _first([os.path.join(h, ".local", "bin", "claude")])
        npm = [os.path.dirname(w)] if w else []
        npm.append(os.path.join(os.environ.get("APPDATA", h), "npm"))      # claude.cmd 는 글을 온전히 넘기지 못해 그 안의 exe 를 씀
        return _first([w if w and w.lower().endswith(".exe") else None, os.path.join(h, ".local", "bin", "claude.exe"),
                       *[os.path.join(x, "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe") for x in npm]])

    def check(self):
        exe = self.find()
        if not exe:
            return {"ok": False, "need": "install", "cmd": "irm https://claude.ai/install.ps1 | iex" if WIN else "curl -fsSL https://claude.ai/install.sh | bash"}
        _, out, _ = _run([exe, "auth", "status"])
        login = "claude auth login" if shutil.which("claude") else f'& "{exe}" auth login' if WIN else f'"{exe}" auth login'
        try:
            s = json.loads(out)
        except ValueError:
            return {"ok": False, "need": "update", "cmd": login.replace("auth login", "update")}
        if not s.get("loggedIn"):
            return {"ok": False, "need": "login", "cmd": login}
        sub = s.get("authMethod") in ("claude.ai", "oauth_token")
        return {"ok": True, "need": "", "api": not sub, "plan": f"Claude 구독{' · ' + str(s['subscriptionType']).capitalize() if s.get('subscriptionType') else ''}" if sub else "Claude Code · 구독이 아닌 연결"}

    def ask(self, system, hist, started):
        exe = self.find()
        if not exe:
            raise Unlinked("Claude Code 를 찾지 못했습니다.")
        with tempfile.TemporaryDirectory(prefix="strcad-ai-", ignore_cleanup_errors=True) as d:
            sy, q = os.path.join(d, "system.txt"), os.path.join(d, "ask.jsonl")
            with open(sy, "w", encoding="utf-8") as f:
                f.write(system + HOW)
            with open(q, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "user", "message": {"role": "user", "content": flat(hist)}}, ensure_ascii=False) + "\n")
            # --safe-mode: 사용자가 따로 넣어 둔 규칙 · 훅 · 연결은 빼고, 로그인과 모델 고르기는 그대로
            _, L, err = self._go([exe, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--effort", self.effort, "--system-prompt-file", sy,
                                   "--json-schema", json.dumps(self.schema), "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"], d, started, q)
        r = next((x for x in reversed(list(self._lines(L))) if x.get("type") == "result"), None)
        if r is None or r.get("is_error"):
            self._fail(str((r or {}).get("result") or "") or err)
        if r.get("structured_output") is None:
            raise DraftError("AI 가 이 요청에는 답하지 않았습니다. 말을 바꿔 다시 요청해 주세요.")
        return self._fit(r["structured_output"]), float(r.get("total_cost_usd") or 0)


class Codex(Cli):
    how, name, effort, url, enter, leave = staticmethod(ai_login.codex), "Codex", "medium", "https://chatgpt.com/codex/install", ["app-server"], ["logout"]
    OFF = ("shell_tool", "view_image", "apps", "plugins", "remote_plugin", "browser_use", "browser_use_external", "in_app_browser", "computer_use", "image_generation", "hooks", "tool_suggest", "goals", "sleep_tool")

    def find(self):
        """→ 부를 명령의 앞부분"""
        w = shutil.which("codex")
        if not WIN:
            w = w or _first([os.path.join(os.path.expanduser("~"), ".local", "bin", "codex")])
            return [w] if w else None
        exe = _first([w if w and w.lower().endswith(".exe") else None, os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "OpenAI", "Codex", "bin", "codex.exe")])
        if exe:
            return [exe]
        js = _first([os.path.join(x, "node_modules", "@openai", "codex", "bin", "codex.js") for x in ([os.path.dirname(w)] if w else []) + [os.path.join(os.environ.get("APPDATA", ""), "npm")]])
        node = shutil.which("node")
        return [node, js] if js and node else None

    def check(self):
        exe = self.find()
        if not exe:
            return {"ok": False, "need": "install", "cmd": 'powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"' if WIN else "curl -fsSL https://chatgpt.com/codex/install.sh | sh"}
        rc, out, err = _run(exe + ["login", "status"])
        t = (out + err).lower()
        if rc:
            return {"ok": False, "need": "login", "cmd": "codex login" if shutil.which("codex") else f'& "{exe[-1]}" login' if WIN else f'"{exe[-1]}" login'}
        sub = "chatgpt" in t and not os.environ.get("CODEX_API_KEY")
        return {"ok": True, "need": "", "api": not sub, "plan": "ChatGPT 구독" if sub else "Codex · 구독이 아닌 연결"}

    def _flags(self, exe):
        """버전마다 다른 선택은 있는 것만"""
        h, have = _run(exe + ["exec", "--help"])[1], {x.split()[0] for x in _run(exe + ["features", "list"])[1].splitlines() if x.strip()}
        if "--ignore-user-config" not in h or "--output-schema" not in h or "shell_tool" not in have:
            raise Unlinked("Codex 가 오래된 버전입니다. 새 버전으로 바꾼 뒤 다시 확인해 주세요.")
        f = [x for k in self.OFF if k in have for x in ("--disable", k)]
        f += ["--web-search", "disabled"] if "--web-search" in h else ["-c", 'web_search="disabled"']
        f += ["--effort", self.effort] if "--effort" in h else ["-c", f'model_reasoning_effort="{self.effort}"']
        return f + (["--no-subagents"] if "--no-subagents" in h else [])

    def ask(self, system, hist, started):
        exe = self.find()
        if not exe:
            raise Unlinked("Codex 를 찾지 못했습니다.")
        with tempfile.TemporaryDirectory(prefix="strcad-ai-", ignore_cleanup_errors=True) as d:
            sy, sc, q, T, pic = os.path.join(d, "system.txt"), os.path.join(d, "schema.json"), os.path.join(d, "ask.txt"), [], []
            for b in flat(hist):
                if b["type"] == "image":                      # 사진은 글 사이에 못 넣어 따로 붙이고 순서로 가리킴
                    pic.append(os.path.join(d, f"{len(pic) + 1}.jpg"))
                    with open(pic[-1], "wb") as f:
                        f.write(base64.b64decode(b["source"]["data"]))
                    T.append(f"(위 설명의 사진 = 붙인 그림 {len(pic)}번째)")
                else:
                    T.append(b["text"])
            for path, x in ((sy, system + HOW), (sc, json.dumps(self.schema)), (q, "\n".join(T))):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(x)
            rc, L, err = self._go([*exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules", "--sandbox", "read-only", *self._flags(exe), "-c", 'approval_policy="never"',
                                   "-c", "model_instructions_file=" + json.dumps(sy), *[x for p in pic for x in ("-i", p)], "--output-schema", sc, "-"], d, started, q)
        say, bad, done = None, "", False
        for j in self._lines(L):
            if j.get("type") == "item.completed" and (j.get("item") or {}).get("type") == "agent_message":
                say = j["item"].get("text")
            elif j.get("type") == "turn.completed":
                done = True
            elif j.get("type") in ("turn.failed", "error"):
                e = j.get("error")
                bad = str(j.get("message") or (e.get("message") if isinstance(e, dict) else e) or bad)
        if rc or not done:
            self._fail(bad or err)
        try:
            return self._fit(json.loads(say or "")), 0.0
        except ValueError:
            raise DraftError("AI 의 답이 형식에 맞지 않았습니다. 다시 요청해 주세요.") from None
