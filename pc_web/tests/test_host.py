"""앱의 팀 자료를 쓰는 창: 들어올 수 있는 길 · 계정 서버 부르기 · 못 보낸 자료 저장"""
import http.client
import json
import os
import subprocess

import pytest

from pc_web.host import Host

from .fake import Account

PAGE = """<!doctype html><meta charset="utf-8"><body><div id="app"></div><script src="/pc/boot.js"></script><script src="/pc/pc.js"></script><script src="/mobile/js/team.js"></script>"""


@pytest.fixture()
def H(tmp_path):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "secret.js").write_text("x")
    h = Host("plan", str(tmp_path / "web"), {"hi": lambda j: {"hi": j["n"] + 1}}, Account(), str(tmp_path / "keep"))
    h.api.update(off=lambda j: setattr(h.account, "off", j["on"]), swap=lambda j: setattr(h.account, "id", j["id"]))
    h.start()
    yield h
    h.stop()


def ask(H, path, body=None, cookie=True, **head):
    c = http.client.HTTPConnection("127.0.0.1", H.port, timeout=10)
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"X-Strcad": "1", **({"Cookie": f"strcad{H.port}={H.key}"} if cookie else {}), **head})
    r = c.getresponse()
    b = r.read()
    return r.status, json.loads(b) if "json" in r.getheader("Content-Type") else b


def test_door(H):
    for p in ("/", "/pc/boot.js", "/mobile/js/team.js", "/api/ping"):
        assert ask(H, p, cookie=False)[0] == 403 and ask(H, p)[0] == 200, p
    for p in ("/mobile/../../accounts.py", "/mobile/js/..%2f..%2f..%2faccounts.py", "/web/../secret.js", "/pc/../host.py", "/mobile/README.md", "/mobile/", "/pc/no.js"):
        assert ask(H, p)[0] == 404, p
    assert ask(H, "/api/hi", {"n": 1}) == (200, {"hi": 2}) and ask(H, "/api/no", {})[0] == 404
    assert ask(H, "/api/hi", {"n": 1}, **{"X-Strcad": "0"})[0] == ask(H, "/api/hi", {"n": 1}, Host="evil.example")[0] == 403


def test_account(H):
    q = {"fn": "team_sync", "args": {"p_tag": None, "p_items": []}, "uid": "u-1"}
    assert ask(H, "/api/rpc", q)[1]["r"]["me"]["name"] == "한팀장"
    assert ask(H, "/api/rpc", dict(q, uid="other"))[1]["status"] == 401
    assert ask(H, "/api/rpc", dict(q, fn="admin_teams"))[0] == 400
    H.account.off = True
    assert ask(H, "/api/rpc", q)[1]["offline"] is True


def test_keep(H):
    assert ask(H, "/api/keep", {"do": "get", "k": "u-1"})[1]["v"] is None
    ask(H, "/api/keep", {"do": "put", "k": "u-1", "v": {"a": "가"}})
    assert ask(H, "/api/keep", {"do": "get", "k": "u-1"})[1]["v"] == {"a": "가"} and os.listdir(H.folder) == ["plan-u-1.json"]
    for k in ("u-2", "../x"):
        assert ask(H, "/api/keep", {"do": "get", "k": k})[0] == 400                      # 다른 사람 것 · 폴더 밖
    ask(H, "/api/keep", {"do": "del", "k": "u-1"})
    assert os.listdir(H.folder) == []


def test_inbox(H):
    H.send("insp", {"tab": "bill"})
    assert ask(H, "/api/ping")[1] == {"uid": "u-1", "mail": True}
    assert b'"tab": "bill"' in ask(H, "/pc/boot.js")[1] and ask(H, "/api/ping")[1]["mail"] is False
    ask(H, "/api/module", {"id": "insp", "data": {"job": "x"}})
    assert H.asks.get_nowait() == ("insp", {"job": "x"})


def test_team(H):
    """진짜 브라우저에서 앱의 team.js: 넣기 → 서버, 인터넷이 없을 때 넣기 → 다시 열어도 남음, 로그인이 바뀌면 앞사람 자료가 안 보임"""
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "team.js"), H.url()], capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        pytest.skip("node 없음")
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "ok 끝" in r.stdout, r.stdout + r.stderr
