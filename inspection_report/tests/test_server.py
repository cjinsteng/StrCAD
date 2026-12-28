"""편집 창의 작은 서버: 열쇠가 없으면 못 들어오고, 폴더 밖 파일은 주지 않음"""
import http.client
import json

import pytest

from inspection_report.draft import read_zip
from inspection_report.server import Session

from .test_draft import jpg, make


@pytest.fixture()
def S(store, tmp_path):
    s = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    s.start()
    yield s
    s.stop()


def ask(S, path, body=None, cookie=True, **head):
    c = http.client.HTTPConnection("127.0.0.1", S.port, timeout=10)
    h = {"X-Strcad": "1", **({"Cookie": f"strcad{S.port}={S.key}"} if cookie else {}), **head}
    c.request("GET" if body is None else "POST", path, body, h)
    r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def test_door(S):
    assert ask(S, "/", cookie=False)[0] == ask(S, "/api/state", cookie=False)[0] == ask(S, "/?t=wrong", cookie=False)[0] == 403
    st, _, h = ask(S, "/?t=" + S.key, cookie=False)
    assert st == 303 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    assert ask(S, "/")[0] == ask(S, "/web/edit.js")[0] == 200
    assert ask(S, "/", Host="evil.example")[0] == 403                          # 다른 이름으로 들어온 요청
    assert ask(S, "/api/do", b"{}", **{"X-Strcad": "0"})[0] == 403
    for p in ("/web/../server.py", "/web/%2e%2e/server.py", "/img?f=../report.json", "/img?f=report.json", "/src?i=0&p=0"):
        assert ask(S, p)[0] == 404, p


def test_work(S):
    st, b, _ = ask(S, "/api/do", json.dumps({"op": "rate", "i": "b", "v": "양호"}))
    assert st == 200 and json.loads(b)["undo"] == 1
    st, b, _ = ask(S, "/api/do", json.dumps({"op": "_put"}))
    assert st == 400 and "error" in json.loads(b)
    st, b, _ = ask(S, "/api/upload?kind=photo&name=a.jpg", jpg())
    f = json.loads(b)["got"]
    assert st == 200 and f.startswith("photos/pc-") and ask(S, "/img?f=" + f)[1][:2] == b"\xff\xd8"
    assert ask(S, "/api/upload?kind=photo&name=a.jpg", b"not a photo")[0] == 400
    st, b, h = ask(S, "/api/export", '{"ext": "hwpx"}')
    assert st == 200 and b[:2] == b"PK" and ".hwpx" in h["Content-Disposition"]
