# -*- coding: utf-8 -*-
"""Midas Gen NX Open API (MAPI) 연결

Midas Gen NX 의 [Apps > API Settings] 에 나오는 Base URL 과 MAPI-Key 로,
지금 Midas 에 열려 있는 모델의 층 · 재료 · 하중조합을 읽어 보고서 칸에 넣는다.
  GET {Base URL}/db/STOR · /db/MATL · /db/STLD · /db/LCOM-GEN   (헤더 MAPI-Key)

키는 이 PC 의 사용자 설정 파일에만 저장한다 (저장소 · 프로젝트 파일에 넣지 않음):
  Windows  %APPDATA%\\StrCAD\\structure_report.json
  그 밖    ~/.config/strcad/structure_report.json
환경 변수 MIDAS_MAPI_KEY · MIDAS_BASE_URL 이 있으면 그것을 먼저 쓴다.
"""
import json
import os
import ssl
import urllib.error
import urllib.request

from .sources import MidasModel, Proposal, model_proposals

DEFAULT_URL = "https://moa-engineers.midasit.com:443/gen"


def _cfg_path():
    base = os.environ.get("APPDATA")
    if base:
        return os.path.join(base, "StrCAD", "structure_report.json")
    return os.path.join(os.path.expanduser("~"), ".config", "strcad", "structure_report.json")


def load_settings():
    d = {}
    try:
        with open(_cfg_path(), encoding="utf-8") as fp:
            d = json.load(fp)
    except (OSError, ValueError):
        pass
    m = d.get("midas", {})
    return {"base_url": os.environ.get("MIDAS_BASE_URL") or m.get("base_url") or DEFAULT_URL,
            "key": os.environ.get("MIDAS_MAPI_KEY") or m.get("key", "")}


def save_settings(base_url, key):
    p = _cfg_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    d = {}
    try:
        with open(p, encoding="utf-8") as fp:
            d = json.load(fp)
    except (OSError, ValueError):
        pass
    d["midas"] = {"base_url": base_url.strip().rstrip("/"), "key": key.strip()}
    with open(p, "w", encoding="utf-8") as fp:
        json.dump(d, fp, ensure_ascii=False, indent=1)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return p


class MidasAPIError(Exception):
    pass


class Client:
    def __init__(self, base_url=None, key=None, timeout=20):
        s = load_settings()
        self.base = (base_url or s["base_url"]).rstrip("/")
        self.key = key or s["key"]
        self.timeout = timeout
        if not self.key:
            raise MidasAPIError("MAPI-Key 가 없습니다. [Midas API 설정]에서 키를 넣어 주세요.")

    def _req(self, method, path, body=None, timeout=None):
        data = json.dumps(body).encode() if body is not None else None
        rq = urllib.request.Request(self.base + path, data=data, method=method,
                                    headers={"MAPI-Key": self.key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(rq, timeout=timeout or self.timeout, context=ssl.create_default_context()) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if e.code == 401:
                msg = "MAPI-Key 가 맞지 않습니다. Midas Gen NX 의 API Settings 에서 키를 다시 복사하세요. " + msg
            elif e.code == 404:
                msg = "Midas Gen NX 가 연결되어 있지 않습니다 (Apps > API Settings 에서 Connect). " + msg
            raise MidasAPIError(f"{path}: HTTP {e.code} {msg}") from e
        except urllib.error.URLError as e:
            raise MidasAPIError(f"연결 실패 ({e.reason}). Midas Gen NX 가 켜져 있고 API 가 Connected 인지 확인하세요.") from e

    def post(self, path, body=None, timeout=None):
        return self._check(path, self._req("POST", path, body if body is not None else {}, timeout))

    def put(self, path, body):
        return self._check(path, self._req("PUT", path, body))

    @staticmethod
    def _check(path, d):
        """Midas 는 오류를 HTTP 200 + {"error": …} 로도 돌려준다. 결과를 기대한 요청(/db · /post · /view)에
        {"message": …} 만 오면 그것도 오류 (/doc 명령은 성공 메시지가 message 로 옴)"""
        if not isinstance(d, dict):
            return d
        bad = "error" in d or ("message" in d and len(d) == 1 and not path.lower().startswith("/doc"))
        if isinstance(d, dict) and bad:
            e = d.get("error") or d.get("message")
            if isinstance(e, dict):
                e = e.get("message") or json.dumps(e, ensure_ascii=False)
            raise MidasAPIError(f"{path}: {str(e)[:300]}")
        return d

    def get(self, name):
        """GET /db/{name} → {id: {...}}"""
        d = self._check(f"/db/{name}", self._req("GET", f"/db/{name}"))
        for k, v in d.items():
            if k.upper() == name.upper() and isinstance(v, dict):
                return v
        return next((v for v in d.values() if isinstance(v, dict)), {})

    def ping(self):
        """연결 확인 — 층 수를 돌려줌"""
        return len(self.get("STOR"))


def _pick(d, *names):
    for n in names:
        for k, v in d.items():
            if k.upper() == n:
                return v
    return None


def read_model(client=None):
    """열린 Midas 모델 → MidasModel (층 · 재료 · 하중케이스 · 하중조합)"""
    c = client or Client()
    mm = MidasModel()
    st = []
    for _, v in c.get("STOR").items():
        nm = _pick(v, "STORY_NAME", "NAME")
        lv = _pick(v, "STORY_LEVEL", "LEVEL", "ELEV")
        if nm is not None and lv is not None:
            st.append((str(nm), float(lv)))
    mm.stories = sorted(st, key=lambda x: x[1])
    for _, v in c.get("MATL").items():
        ty = str(_pick(v, "TYPE") or "")
        nm = str(_pick(v, "NAME") or "")
        p = (_pick(v, "PARAM") or [{}])
        p = p[0] if isinstance(p, list) and p else (p if isinstance(p, dict) else {})
        std = str(_pick(p, "STANDARD") or "")
        db = str(_pick(p, "DB") or nm)
        mm.materials.append(("C" if ty.startswith("CONC") else "S", nm, std, db))
        rb = _pick(p, "R_DB")
        if rb and rb not in mm.rebars:
            mm.rebars.append(str(rb))
    try:
        for _, v in c.get("STLD").items():
            mm.load_cases.append((str(_pick(v, "NAME") or ""), str(_pick(v, "TYPE") or "")[:1]))
    except MidasAPIError:
        pass
    try:
        for _, v in c.get("LCOM-GEN").items():
            nm = str(_pick(v, "NAME") or "")
            parts = _pick(v, "vCOMB") or []
            desc = " + ".join(f"{x.get('FACTOR', 1):g}({x.get('ANAL', '')}{x.get('LCNAME', '')})" for x in parts
                              if isinstance(x, dict))
            mm.combos.append((nm, desc))
    except MidasAPIError:
        pass
    return mm


def analyze(log=None):
    """Midas API → (Proposal 목록, 메시지 목록). 설정이 없으면 빈 결과"""
    s = load_settings()
    if not s["key"]:
        return [], []
    try:
        c = Client()
        mm = read_model(c)
    except MidasAPIError as e:
        return [], [f"Midas API: {e}"]
    src = "Midas API"
    props = model_proposals(mm, src)
    for p in props:
        p.note = (p.note + " · " if p.note else "") + "Midas Gen NX 에 열린 모델에서 API 로 읽음"
    return props, [f"Midas API: 층 {len(mm.stories)}개 · 재료 {len(mm.materials)}개 · 하중조합 {len(mm.combos)}개"]


__all__ = ["Client", "MidasAPIError", "analyze", "load_settings", "save_settings", "read_model", "Proposal"]
