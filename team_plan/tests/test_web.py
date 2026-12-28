"""일정관리 화면을 진짜 브라우저로: web.js 를 돌림 (node 와 playwright 가 있어야 함)"""
import os
import subprocess

import pytest

from pc_web.tests.fake import Account
from team_plan import make_host


class Design(Account):
    """설계1팀 직원 한 사람으로 들어온 것처럼"""
    PEOPLE = [{"id": "u-0", "name": "마팀장", "team": 0, "lead": True}, {"id": "u-1", "name": "가다온", "team": 1, "lead": False}, {"id": "u-2", "name": "나로운", "team": 1, "lead": False},
              {"id": "u-3", "name": "두리안", "team": 1, "lead": False}, {"id": "u-4", "name": "라임하", "team": 1, "lead": False}]

    def __init__(self):
        super().__init__("S", 1, "가다온")

    def rpc(self, fn, args):
        return dict(super().rpc(fn, args), people=self.PEOPLE)


def test_screen(tmp_path):
    H = make_host(Design(), str(tmp_path / "keep"))
    url = H.start()
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "web.js"), url, *filter(None, [os.environ.get("SHOTS")])], capture_output=True, text=True, timeout=150)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        H.stop()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "오류 없음" in r.stdout, "\n".join(bad) + r.stderr
