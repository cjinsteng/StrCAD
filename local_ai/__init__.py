# -*- coding: utf-8 -*-
"""이 PC 안에서만 도는 AI (로컬 LLM) — 모델 목록 · 설치 · 묻기

실행기는 Ollama(무료, MIT).  여기서 실행기와 모델을 받아 깔고, 127.0.0.1 로만 말을 검 → 보고서가 PC 밖으로 나가지 않음
  MODELS        받을 수 있는 모델.  **모델을 바꾸거나 더하려면 여기만** (이름은 ollama.com/library 의 태그)
  spec() · fit() · best()   이 PC 의 사양, 모델이 맞는지, 권하는 모델
  JOB           받기 하나 (여러 창이 같이 봄).  JOB.start(모델) · JOB.stop() · JOB.view()
  ready() · have() · chat()   켜져 있나, 받은 모델, 묻기
화면: window.py(런처, 처음 켤 때) · inspection_report/web/edit.js(정기점검의 AI와 작업)
"""
import atexit
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request

WIN = os.name == "nt"
# 고른 까닭 (2026-12): 모두 한국어와 사진이 되고, 회사에서 써도 되는 Apache 2.0.  gb = 받는 크기, vram · ram = 이만하면 무난한 그래픽 메모리 · PC 메모리(GB)
MODELS = [
    {"id": "gemma4:e2b-it-qat", "n": "Gemma 4 E2B", "by": "Google", "gb": 4.3, "vram": 6, "ram": 8, "t": "가장 가볍지만 시험에서 엉뚱한 문단을 고치기도 함. 메모리가 적은 PC에서만"},
    {"id": "gemma4:e4b-it-qat", "n": "Gemma 4 E4B", "by": "Google", "gb": 6.1, "vram": 8, "ram": 16, "t": "보통 PC에 무난함. 한국어 문구 다듬기와 짧은 사진 의견"},
    {"id": "gemma4:12b-it-qat", "n": "Gemma 4 12B", "by": "Google", "gb": 7.2, "vram": 12, "ram": 32, "t": "그래픽카드가 있는 PC에. 글과 사진을 더 꼼꼼히 봄"},
    {"id": "qwen3.8:27b", "n": "Qwen 3.8 27B", "by": "Alibaba", "gb": 18, "vram": 24, "ram": 48, "t": "목록에서 한국어 문서 시험 점수가 가장 높음. 작업용 그래픽카드가 있어야 함"},
]
ENGINE_GB, OLDEST = 6, (0, 31, 2)                             # 실행기가 쓰는 자리(설치 파일까지) · 이보다 오래된 실행기는 답의 모양을 지키지 못함 (github.com/ollama/ollama/issues/14645)
SETUP = "https://ollama.com/download/OllamaSetup.exe"
KEEP = os.path.join(os.path.expanduser("~"), ".strcad", "local_ai.json")      # {"asked": 처음 안내를 보였나, "model": 고른 모델}


SLOW = "답이 너무 오래 걸려 멈췄습니다. 더 가벼운 모델로 바꾸거나 요청을 나누어 주세요."


class LocalError(Exception):
    """화면에 그대로 보여 주는 글"""


class Gone(LocalError):
    """실행기나 모델이 없음 → 연결부터 다시"""


class Stopped(Exception):
    pass


def model(i):
    return next((m for m in MODELS if m["id"] == i), None)


def load():
    try:
        with open(KEEP, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    return s if isinstance(s, dict) else {}


def save(**k):
    os.makedirs(os.path.dirname(KEEP), exist_ok=True)
    s = dict(load(), **k)
    with open(KEEP + ".tmp", "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
    os.replace(KEEP + ".tmp", KEEP)


# ------------------------------------------------------------------ 이 PC
def _ram():
    if not WIN:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in ("total", "a", "b", "c", "d", "e", "f")]
    m = M()
    m.n = ctypes.sizeof(M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.total


def _gpu():
    """가장 큰 그래픽카드 → (이름, 전용 메모리 바이트).  윈도우 장치 목록(레지스트리)에서"""
    best = ("", 0)
    if not WIN:
        return best
    import winreg
    top = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for i in range(16):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{top}\\{i:04d}") as k:
                n, v = winreg.QueryValueEx(k, "DriverDesc")[0], winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
        except OSError:
            continue
        v = int.from_bytes(v, "little") if isinstance(v, bytes) else int(v)
        best = max(best, (str(n), v), key=lambda x: x[1])
    return best


_HW = []


def store():
    """모델이 저장되는 곳 (있는 윗폴더까지)"""
    d = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    while not os.path.isdir(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    return d


def spec():
    """→ {ram, vram, gpu, disk} (GB)"""
    if not _HW:
        try:
            r = _ram()
        except (OSError, AttributeError, ValueError):
            r = 0
        g, v = _gpu()
        _HW.append({"ram": round(r / 2**30), "gpu": g, "vram": round(v / 2**30)})
    return dict(_HW[0], disk=int(shutil.disk_usage(store()).free / 1e9))


def fit(m, s):
    """good 무난함 · slow 되지만 느림(그래픽카드 없이) · no 메모리가 모자람"""
    if s["vram"] >= m["vram"]:
        return "good"
    return "slow" if s["ram"] >= m["ram"] or s["vram"] + s["ram"] >= m["ram"] + 6 else "no"


def best(s):
    """권하는 모델.  가장 작은 것은 자주 틀려서 권하지 않음 → 맞는 것이 없으면 빈 글"""
    good = [m for m in MODELS[1:] if fit(m, s) == "good"]
    if good:
        return good[-1]["id"]
    return MODELS[1]["id"] if fit(MODELS[1], s) == "slow" else ""      # 그래픽카드가 없으면 더 큰 것은 너무 느림


# ------------------------------------------------------------------ 실행기에 말 걸기 (늘 이 PC 안: 프록시도 거치지 않음)
def _port():
    m = re.search(r":(\d+)/?$", os.environ.get("OLLAMA_HOST", ""))
    return int(m[1]) if m else 11434


class Call:
    """요청 하나.  stop() 을 부르면 끊김 → 실행기도 하던 일을 멈춤"""
    def __init__(self, path, body=None, timeout=5, method=None, started=None):
        """started = 답을 기다리기 전에 이 요청을 받을 함수 (모델을 켜고 글을 읽는 동안에도 멈출 수 있게)"""
        self.c, self.off = http.client.HTTPConnection("127.0.0.1", _port(), timeout=timeout), False
        try:
            self.c.request(method or ("GET" if body is None else "POST"), path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
            if started:
                started(self)
            self.r = self.c.getresponse()
        except (OSError, http.client.HTTPException) as e:
            self.c.close()
            if self.off:
                raise Stopped from None
            if isinstance(e, TimeoutError):
                raise LocalError(SLOW) from None
            raise Gone(f"로컬 AI 실행기에 연결하지 못했습니다. ({e})") from None
        except BaseException:
            self.c.close()
            raise
        if self.r.status >= 400:
            t = self.r.read().decode("utf-8", "replace")
            self.c.close()
            raise (Gone if self.r.status == 404 else LocalError)(why(t))

    def stop(self):
        self.off = True
        try:
            self.c.sock and self.c.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def lines(self):
        try:
            for x in self.r:
                if self.off:
                    raise Stopped
                if x.strip():
                    j = json.loads(x)
                    if j.get("error"):
                        raise LocalError(why(str(j["error"])))
                    yield j
            if self.off:
                raise Stopped
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as e:
            if self.off:
                raise Stopped from None
            raise LocalError(SLOW if isinstance(e, TimeoutError) else f"로컬 AI 와 연결이 끊어졌습니다. ({e})") from None
        finally:
            self.c.close()

    def json(self):
        try:
            return json.loads(self.r.read() or b"{}")
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise LocalError(f"로컬 AI 의 답을 읽지 못했습니다. ({e})") from None
        finally:
            self.c.close()


def why(t):
    """실행기가 알려 준 까닭 → 화면에 보일 글"""
    try:
        t = str(json.loads(t).get("error") or t)
    except (ValueError, AttributeError):
        pass
    low, t = t.lower(), " ".join(t.split())[:300]
    if "memory" in low:
        return f"이 PC의 메모리가 모자라 모델을 켜지 못했습니다. 다른 프로그램을 닫거나 더 가벼운 모델로 바꿔 주세요. ({t})"
    if "context" in low and ("exceed" in low or "length" in low):
        return "대화가 길어져 이 모델이 한 번에 읽을 수 없습니다. [새 대화]를 눌러 다시 시작해 주세요."
    if "no space" in low or "not enough space" in low:
        return "디스크에 빈자리가 모자랍니다. 파일을 정리한 뒤 다시 해 주세요."
    if "dial tcp" in low or "no such host" in low or "tls" in low or "timeout" in low or "connection" in low:
        return f"인터넷에서 받지 못했습니다. 연결이나 회사의 보안 설정을 확인한 뒤 다시 누르면 이어서 받습니다. ({t})"
    return f"로컬 AI 에서 문제가 생겼습니다. ({t})"


def version():
    """켜져 있는 실행기의 판 (3, 1, 2).  꺼져 있으면 None"""
    try:
        return tuple(int(x) for x in re.findall(r"\d+", Call("/api/version").json().get("version", ""))[:3])
    except LocalError:
        return None


def find():
    w = shutil.which("ollama")
    p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return w or (p if WIN and os.path.isfile(p) else None)


_MINE = []


def _off():
    for p in _MINE:
        if p.poll() is None:
            if WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                p.terminate()


atexit.register(_off)                                         # 우리가 켠 것만 끔


def ready(sec=20):
    """꺼져 있으면 켬 → 판.  깔려 있지 않으면 None"""
    v = version()
    if v or not find():
        return v
    try:
        _MINE.append(subprocess.Popen([find(), "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, OLLAMA_NO_CLOUD="1"),
                                      **({"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {"start_new_session": True})))
    except OSError as e:
        raise LocalError(f"로컬 AI 실행기를 켜지 못했습니다. ({e})") from None
    end = time.time() + sec
    while time.time() < end:
        v = version()
        if v:
            return v
        time.sleep(0.3)
    raise LocalError("로컬 AI 실행기가 켜지지 않습니다. PC를 다시 켠 뒤 해 주세요.")


def have():
    """받아 둔 모델 가운데 목록에 있는 것"""
    L = {m.get("name") for m in Call("/api/tags").json().get("models") or []}
    return [m["id"] for m in MODELS if m["id"] in L]


def drop(i):
    """받은 모델 지우기"""
    Call("/api/delete", {"model": i}, 30, "DELETE").json()


def chat(name, system, msgs, form, ctx, out, started, sec=1800):
    """msgs = [{role, content, images}], form = 답의 모양(JSON schema), ctx = 한 번에 읽는 길이 → 답 글"""
    c = Call("/api/chat", {"model": name, "messages": [{"role": "system", "content": system}, *msgs], "format": form, "think": False, "stream": True, "keep_alive": "15m", "truncate": False, "shift": False,
                           "options": {"num_ctx": ctx, "num_predict": out, "temperature": 0.2}}, sec, started=started)
    t, end = [], None
    for j in c.lines():
        t.append((j.get("message") or {}).get("content") or "")
        if j.get("done"):
            end = j
    if not end:
        raise LocalError("답이 중간에 끊겼습니다. 다시 요청해 주세요.")
    if end.get("done_reason") == "length":
        raise LocalError("답이 너무 길어 끊겼습니다. 요청을 나누어 다시 해 주세요.")
    return "".join(t)


# ------------------------------------------------------------------ 받기 · 설치
def _signed(path):
    """설치 파일이 Ollama 회사가 서명한 그대로인가 (공식 설치 스크립트 install.ps1 과 같은 확인)"""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "$s = Get-AuthenticodeSignature -LiteralPath $env:STRCAD_F; \"$($s.Status)|$($s.SignerCertificate.Subject)\""],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=dict(os.environ, STRCAD_F=path), creationflags=subprocess.CREATE_NO_WINDOW)
    ok, _, who = r.stdout.strip().partition("|")
    return ok == "Valid" and "O=Ollama Inc." in who.replace('"', "")


class Job:
    """실행기와 모델 받기.  하나씩만, 창을 닫아도 프로그램이 켜져 있으면 이어서 받음"""
    def __init__(self):
        self.lock, self.v, self.call, self.off, self.n = threading.Lock(), {}, None, False, 0      # n = 다 받은 횟수 (창마다 새로 받은 것이 있나 알아봄)

    def view(self):
        """→ {} 또는 {model, step 하는 일, got, all (바이트), on 하는 중, err, done}"""
        with self.lock:
            return dict(self.v)

    def _set(self, **k):
        with self.lock:
            if self.off:
                raise Stopped
            self.v.update(k)

    def start(self, i):
        m = model(i)
        with self.lock:
            if not m or self.v.get("on"):
                return
            self.off, self.v = False, {"model": i, "step": "준비하는 중", "got": 0, "all": 0, "on": True, "err": "", "done": False}
        threading.Thread(target=self._go, args=(m,), daemon=True).start()

    def stop(self):
        with self.lock:
            if not self.v.get("on"):
                return
            self.off, c = True, self.call
        if c:
            c.stop()

    def clear(self):
        with self.lock:
            if not self.v.get("on"):
                self.v = {}

    def _hold(self, c):
        self._set()
        self.call = c

    def _go(self, m):
        end = {}
        try:
            v = ready()
            new = v is None or v < OLDEST
            need, free = m["gb"] + 2 + (ENGINE_GB if new else 0), spec()["disk"]
            if v and m["id"] in have() and not new:
                end = {"done": True}
            elif free < need:
                raise LocalError(f"디스크에 {need:.0f}GB 가 필요한데 {free}GB 남아 있습니다. 파일을 정리한 뒤 다시 해 주세요.")
            else:
                if new:
                    self._engine()
                self._pull(m)
                end = {"done": True}
            save(model=m["id"])
        except Stopped:
            end = {"err": "받기를 멈췄습니다. 다시 누르면 받은 데서 이어집니다."}
        except LocalError as e:
            end = {"err": str(e)}
        except Exception as e:  # noqa: BLE001
            end = {"err": f"설치하지 못했습니다. 인터넷 연결이나 백신, 회사의 보안 설정이 막았을 수 있습니다. ({type(e).__name__}: {e})"}
        with self.lock:
            self.call = None
            self.v.update(end, on=False)
            self.n += bool(end.get("done"))

    def _engine(self):
        """실행기(Ollama) 설치 · 새 판으로"""
        if not WIN:
            raise LocalError("이 단추는 윈도우에서만 됩니다. ollama.com 에서 Ollama 를 설치한 뒤 다시 해 주세요.")
        with tempfile.TemporaryDirectory(prefix="strcad-ollama-", ignore_cleanup_errors=True) as d:
            f = os.path.join(d, "OllamaSetup.exe")
            with urllib.request.urlopen(urllib.request.Request(SETUP, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r, open(f, "wb") as o:
                n, got = int(r.headers.get("Content-Length") or 0), 0
                while True:
                    self._set(step="실행기(Ollama)를 받는 중", got=got, all=n)
                    b = r.read(1 << 20)
                    if not b:
                        break
                    o.write(b)
                    got += len(b)
            if n and got != n:
                raise LocalError("실행기를 받다가 끊겼습니다. 다시 해 주세요.")
            self._set(step="실행기를 설치하는 중", got=0, all=0)
            if not _signed(f):
                raise LocalError("받은 설치 파일이 Ollama 의 정식 파일인지 확인되지 않아 설치하지 않았습니다. 다시 해도 같으면 회사의 보안 설정을 확인해 주세요.")
            mark = os.path.join(os.environ["LOCALAPPDATA"], "Ollama")      # 설치 뒤 Ollama 의 창이 뜨지 않게 (공식 설치 스크립트와 같음)
            os.makedirs(mark, exist_ok=True)
            open(os.path.join(mark, "upgraded"), "w").close()
            rc = subprocess.run([f, "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"], timeout=1200).returncode
        if rc:
            raise LocalError(f"실행기를 설치하지 못했습니다. (번호 {rc}) PC를 다시 켠 뒤 해 주세요.")
        end = time.time() + 60
        while time.time() < end:                              # 새 판이 켜질 때까지
            self._set()
            v = ready()
            if v and v >= OLDEST:
                return
            time.sleep(1)
        raise LocalError("설치는 했지만 실행기가 켜지지 않습니다. PC를 다시 켠 뒤 한 번 더 눌러 주세요.")

    def _pull(self, m):
        self._set(step=f"{m['n']} 모델을 받는 중", got=0, all=int(m["gb"] * 1e9))
        size, good = {}, False
        for j in Call("/api/pull", {"model": m["id"], "stream": True}, 300, started=self._hold).lines():
            if j.get("digest") and j.get("total"):
                size[j["digest"]] = (j.get("completed") or 0, j["total"])
                self._set(got=sum(a for a, _ in size.values()), all=max(int(m["gb"] * 1e9), sum(b for _, b in size.values())))
            elif str(j.get("status", "")).startswith("verifying"):
                self._set(step="받은 모델을 확인하는 중")
            good = good or j.get("status") == "success"
        if not good:
            raise LocalError("모델을 받다가 끊겼습니다. 다시 누르면 받은 데서 이어집니다.")


JOB = Job()
