"""정기점검 첫 창: 목록 · 새로 만들기 · 초안 받기 · 보관함 · 회사 서류 (파이썬 쪽)과 진짜 브라우저 화면(home.js)"""
import copy
import json
import os
import subprocess

import pytest

from inspection_report import home as HM
from inspection_report.draft import read_zip
from pc_web.host import HostError
from pc_web.tests.fake import Account

from .test_draft import jpg, make


@pytest.fixture()
def H(store, tmp_path, monkeypatch):
    monkeypatch.setattr(HM, "open_window", lambda S, folder: "window")
    monkeypatch.setattr(HM, "front", lambda title: False)
    h = HM.Home(store, Account(), str(tmp_path / "keep"))
    yield h
    h.stop()


def gone(H, k):
    """보고서 창을 닫은 것처럼"""
    S = H.reps[k]
    S.seen, S.bye = 1.0, 2.0


def doc(tmp_path, **o):
    return read_zip(make(tmp_path / "d.zip", photos=[], put={}, rate={}, note={}, **o))[0]


def test_new_open_close(H, store, tmp_path):
    assert H.new({"j": doc(tmp_path, key="r_1"), "prevKey": ""})["how"] == "window"
    p, = H.list()["list"]
    assert (p["id"], p["site"], p["open"], p["rated"], p["n"], p["bad"]) == ("r_1", "다온지구", True, 0, 2, []) and p["miss"]
    assert H.open({"id": "r_1"}) == {"already": 1} and H.open({"id": "r_1", "again": 1})["how"] == "window" and len(H.reps) == 1
    with pytest.raises(HostError, match="창이 열려"):
        H.trash({"id": "r_1"})
    H.reps["r_1"].do({"op": "rate", "i": "b", "v": "보완"})
    gone(H, "r_1")
    j = H.list()
    assert not H.reps and j["over"] == {"r_1": {"bad": [["b", "항목b", "나쁨"]], "demo": False}} and not j["list"][0]["open"]
    assert HM.Home(store, Account(), str(tmp_path / "keep2")).over == j["over"]                 # 창을 다 닫았다가 열어도 남음
    H.told({"ids": ["r_1"]})
    assert H.list()["over"] == {} and HM.Home(store, Account(), str(tmp_path / "keep2")).over == {}
    for k in ("../x", "no", ""):
        with pytest.raises(HostError):
            H.open({"id": k})
    with pytest.raises(HostError):
        H.new({"j": dict(doc(tmp_path), key="../x")})


def test_takes_last_round(H, store, tmp_path):
    """지난 회차 보고서가 이 PC 에 있으면 보완 항목의 사진도 가져옴"""
    store.install(*read_zip(make(tmp_path / "a.zip", put={"b": ["photos/002.jpg"]})))
    prev = {"r": "1차", "act": "2026-12-12", "list": [{"id": "b", "n": "항목b", "was": "벌어짐", "fix": "", "before": ""}]}
    H.new({"j": doc(tmp_path, key="r_2", prev=prev), "prevKey": "round_1"})
    R = store.open("r_2")
    o, = R.d["prev"]["list"]
    assert o["before"] == "photos/prev-001.jpg" and os.path.exists(R.file(o["before"])) and R.d["rate"] == {}


def test_take_and_box(H, tmp_path):
    from pc_web.tests.test_host import ask
    H.start()
    with open(make(tmp_path / "a.zip"), "rb") as f:
        z = f.read()

    def up(q=""):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", H.port, timeout=10)
        c.request("POST", "/api/upload?name=a.zip" + q, z, {"X-Strcad": "1", "Cookie": f"strcad{H.port}={H.key}"})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    assert up() == (200, {"id": "round_1"}) and up() == (200, {"dup": "다온지구  천공기 2호기  1차"}) and up("&force=1")[1] == {"id": "round_1"}
    assert len(H.box()) == 1
    H.open({"id": "round_1"})
    assert up("&force=1")[0] == 400                          # 창이 열려 있으면 안 바꿈
    gone(H, "round_1")
    H.trash({"id": "round_1"})
    assert H.list()["list"] == [] and len(H.box()) == 2 and H.restore({"n": H.box()[0]["n"]}) == {"id": "round_1"}
    with pytest.raises(HostError):
        H.restore({"n": "../../x"})
    assert ask(H, "/")[0] == 200 and ask(H, "/", cookie=False)[0] == 403


def test_firm(H):
    import base64
    b = base64.b64encode(jpg()).decode()
    own = "u-1|corps"
    assert H.firm({"do": "draft", "own": own}) is None and H.firm({"do": "photos", "own": own}) == []
    H.firm({"do": "save", "own": own, "v": {"own": own, "list": [1]}})
    p = {"id": "p1", "own": own, "at": 1, "corp": "c", "kind": "biz", "w": 1, "h": 2, "blob": b, "th": b}
    H.firm({"do": "put", "own": own, "v": copy.copy(p)})
    assert H.firm({"do": "photos", "own": own}) == [p] and H.firm({"do": "draft", "own": own})["list"] == [1] and H.firm({"do": "photos", "own": "demo|corps"}) == []
    H.firm({"do": "del", "own": own, "id": "p1"})
    assert H.firm({"do": "photos", "own": own}) == []
    for o, i in (("../x|corps", "p"), ("u-1", "p"), (own, "../p")):
        with pytest.raises(HostError):
            H.firm({"do": "put", "own": o, "v": dict(p, id=i)})


def test_screen(H, store, tmp_path):
    """진짜 브라우저: 용역 등록(엑셀 붙여넣기) → 조사 완료 → 보고서 만들기 → 승인 → 납품 → 청구 → 입금 · 직접 적기 · 초안 받기 · 연습"""
    make(tmp_path / "a.zip", key="z_1", report={"site": "휴대폰현장", "con": "", "obj": "천공기", "r": "2차", "when": "", "act": "2026-12-12", "org": "", "lead": "", "men": ["이나래"]})
    (tmp_path / "biz.jpg").write_bytes(jpg(300, 400))
    H.api["_gone"] = lambda j: [gone(H, k) for k in list(H.reps)] and None
    H.api["_rate"] = lambda j: H.reps[j["id"]].do({"op": "rate", "i": H.reps[j["id"]].E.R.d["checks"][0]["id"], "v": "보완"}) and None
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "home.js"), H.start(), str(tmp_path)], capture_output=True, text=True, timeout=150)
    except FileNotFoundError:
        pytest.skip("node 없음")
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "ok 끝" in r.stdout, r.stdout + r.stderr
    R = {x.d["report"]["site"]: x.d for x in store.all()}
    assert R["가나현장"]["report"]["con"] == "가나건설" and R["가나현장"]["report"]["men"][0]["n"] == "김가온" and R["직접현장"]["form"]["name"] and "휴대폰현장" in R
    k = [x["kind"] for x in H.account.items.values()]
    assert (k.count("job"), k.count("round"), k.count("claim")) == (1, 5, 1)
