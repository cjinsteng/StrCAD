"""직원 · 팀장 · 본부장이 저마다 창을 열고 같은 서버를 쓰는 것처럼 (two.js).  서버는 시험용 PostgreSQL 에 넣은 진짜 SQL"""
import json
import os
import subprocess

import pytest

from pc_web.tests.fake import AccountError, OfflineError
from team_plan import make_host
from team_plan.tests.test_team_sql import Phone, db, grow      # noqa: F401


class Person:
    AccountError, OfflineError = AccountError, OfflineError

    def __init__(self, q, ph, name):
        self.q, self.id, self.name = q, ph.id, name

    def uid(self):
        return self.id

    def me(self):
        return {"id": self.name, "name": self.name, "company": "시험회사", "email": "", "plan": "pro", "plan_text": "프로"}

    def rpc(self, fn, args):
        a = ", ".join(f"{k} => " + ("null" if v is None else f"$j${v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}$j$") for k, v in args.items())
        return json.loads(self.q(f"set t.uid = '{self.id}'; select public.{fn}({a})"))


def test_three(db, tmp_path):      # noqa: F811
    new, lead, head, five = Phone(db, "신입", None, 0), Phone(db, "일팀장", "S", 0, "lead", (1, 2, 3)), Phone(db, "윤본부장", "D", 0, "head"), Phone(db, "다섯", "S", 5)
    assert grow(head, "S", 7) == 7
    five.sync(five.ev("ev_five", 5))
    adm = Phone(db, "관리", None, 0)
    db(f"update public.profiles set role = 'admin' where id = '{adm.id}'")
    H = [make_host(Person(db, p, n), str(tmp_path / n)) for p, n in ((new, "신입"), (lead, "일팀장"), (head, "윤본부장"), (adm, "관리"))]
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "two.js"), *[h.start() for h in H]], capture_output=True, text=True, timeout=170)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        for h in H:
            h.stop()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "오류 없음" in r.stdout, "\n".join(bad) + r.stderr
