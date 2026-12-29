# -*- coding: utf-8 -*-
"""구독 로그인 창: 쓰던 브라우저가 아니라 기록이 없는 새 창(시크릿)에서 그 회사의 로그인 화면을 엶

쓰던 브라우저로 열면 거기 남은 로그인으로 아이디 없이 들어가 버림.  새 창은 매번 빈 폴더로 열고 끝나면 닫고 지우므로 늘 계정을 직접 넣어야 하고, 넣은 것도 남지 않음
로그인 자체는 그 프로그램이 하던 그대로임.  여기서는 그 프로그램이 열려던 주소를 받아 다른 창에 띄울 뿐, 아이디나 비밀번호는 보지 않음
  Claude Code → claude auth login 이 브라우저(BROWSER)를 부를 때 주소만 받아 적음(catch).  설치한 StrCAD 에서는 launcher.py 맨 위가 받아 적음
  Codex       → codex app-server 의 account/login/start 가 주소를 돌려주고, 끝나면 account/login/completed 를 보냄 (learn.chatgpt.com/docs/app-server)
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

from pc_web.host import edge

from .draft import DraftError

WAIT, ROOM = 40, 900                                          # 주소를 기다리는 시간 · 로그인을 기다리는 시간(초)
LATE = "너무 오래 걸려 멈췄습니다. 다시 해 주세요."
NOTE = "STRCAD_LOGIN_URL"                                     # 주소를 적을 파일 (launcher.py 와 같은 이름)
HOOK = f"import os, sys\nf, u = os.environ.get({NOTE!r}), (sys.orig_argv or [''])[-1]\nif f and u.startswith('https://'):\n    open(f, 'w', encoding='utf-8').write(u + '\\n')\n    os._exit(0)\n"


class Sign:
    """로그인 하나: 켠 것을 모아 두었다가 한 번에 끔"""

    def __init__(self, kill):
        self.kill, self.L, self.dead, self.lock = kill, [], False, threading.Lock()

    def open(self, cmd, **o):
        with self.lock:
            if self.dead:
                raise DraftError("로그인을 그만두었습니다.")
            try:
                p = subprocess.Popen(cmd, **o)
            except OSError as e:
                raise DraftError(f"프로그램을 켜지 못했습니다. ({e})") from None
            self.L.append(p)
            return p

    def stop(self):
        with self.lock:
            self.dead, L = True, self.L[::-1]
        for p in L:
            self.kill(p)


def window(url, d):
    """기록이 남지 않는 창을 여는 명령"""
    exe = edge()
    if not exe:
        raise DraftError("로그인 창을 열 엣지나 크롬을 찾지 못했습니다.")
    return [exe, "--inprivate" if "edge" in os.path.basename(exe).lower() else "--incognito", f"--user-data-dir={os.path.join(d, 'web')}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--new-window", url]


def catch(d):
    """프로그램이 브라우저를 부르면 주소만 파일에 적게 하는 환경 → (환경, 파일)"""
    f = os.path.join(d, "url")
    e = {"BROWSER": sys.executable, NOTE: f}
    if not getattr(sys, "frozen", False):                     # 파이썬으로 켰을 때: 파이썬이 뜨자마자 HOOK 이 적고 끝냄
        with open(os.path.join(d, "sitecustomize.py"), "w", encoding="utf-8") as h:
            h.write(HOOK)
        e["PYTHONPATH"] = d
    return e, f


def _until(sign, f, sec, late):
    t = time.time()
    while time.time() - t < sec:
        if sign.dead:
            raise DraftError("로그인을 그만두었습니다.")
        x = f()
        if x:
            return x
        time.sleep(0.2)
    raise DraftError(late)


def claude(cmd, sign, d, opt):
    """→ (열 주소, 끝났는지 보는 함수)"""
    e, f = catch(d)
    p = sign.open(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, **e), **opt)

    def url():
        try:
            with open(f, encoding="utf-8") as h:
                t = h.read()
        except OSError:
            t = ""
        return t.strip() if t.endswith("\n") else "" if p.poll() is None else "-"
    u = _until(sign, url, WAIT, "로그인 주소를 받지 못했습니다. 다시 해 보고, 그래도 안 되면 아래 [단추가 안 되면 직접 하기]로 해 주세요.")
    if u == "-":
        raise DraftError("로그인을 시작하지 못했습니다. 다시 해 보고, 그래도 안 되면 아래 [단추가 안 되면 직접 하기]로 해 주세요.")
    return u, lambda: p.poll() is not None


def codex(cmd, sign, d, opt):
    p = sign.open(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **opt)
    got = {}

    def read():
        for x in p.stdout:
            try:
                j = json.loads(x)
            except ValueError:
                continue
            if isinstance(j, dict) and (j.get("id") == 2 or j.get("method") == "account/login/completed"):
                got["url" if j.get("id") == 2 else "end"] = j
        got["out"] = True
    threading.Thread(target=read, daemon=True).start()
    try:
        for x in ({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "strcad", "title": "StrCAD", "version": "1"}}}, {"method": "initialized"},
                  {"id": 2, "method": "account/login/start", "params": {"type": "chatgpt"}}):
            p.stdin.write((json.dumps(x) + "\n").encode())
        p.stdin.flush()
    except OSError:
        pass                                                  # 바로 꺼짐: 아래에서 알려 줌
    _until(sign, lambda: "url" in got or "out" in got, WAIT, "로그인 주소를 받지 못했습니다. 다시 해 주세요.")
    j = got.get("url") or {}
    u = (j.get("result") or {}).get("authUrl")
    if not u:
        raise DraftError(f"로그인을 시작하지 못했습니다. Codex 를 새 버전으로 바꾸거나 아래 [단추가 안 되면 직접 하기]로 해 주세요. ({(j.get('error') or {}).get('message') or '까닭을 알려 주지 않음'})")

    def end():
        if "end" not in got:
            return "out" in got
        q = got["end"].get("params") or {}
        if not q.get("success"):
            raise DraftError(f"로그인하지 못했습니다. ({q.get('error') or '까닭을 알려 주지 않음'})")
        return True
    return u, end


def run(how, cmd, sign, opt):
    """로그인이 끝날 때까지 기다림.  창을 닫으면 그만둔 것으로 봄"""
    with tempfile.TemporaryDirectory(prefix="strcad-login-", ignore_cleanup_errors=True) as d:
        try:
            url, end = how(cmd, sign, d, opt)
            w, t, shut = sign.open(window(url, d), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({} if os.name == "nt" else opt)), time.time(), []

            def done():
                if end():
                    return True
                if not shut and w.poll() is not None:
                    shut.append(time.time())
                    if shut[0] - t < 5:                       # 관리자로 켠 때: 엣지가 저를 다시 띄우고 먼저 것은 바로 끝남 → 닫힌 것이 아님
                        shut[0] = float("inf")
                if shut and time.time() - shut[0] > 4:
                    raise DraftError("로그인 창이 닫혔습니다. 다시 하려면 [로그인하기]를 눌러 주세요.")
                return False
            _until(sign, done, ROOM, LATE)
            time.sleep(1.5)                                   # 끝났다는 화면이 보일 틈
        finally:
            sign.stop()
            for p in sign.L:
                try:
                    p.wait(5)                                 # 다 꺼져야 폴더를 지울 수 있음
                except subprocess.TimeoutExpired:
                    pass
