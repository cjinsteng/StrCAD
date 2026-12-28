"""04_team.sql 을 시험용 PostgreSQL 에 넣어 봄 — 팀마다 가르기, 바뀐 것만 받기.  PostgreSQL 이 없으면 건너뜀"""
import glob
import json
import os
import shutil
import subprocess
import uuid

import pytest

SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "strcad_cad_analysis", "server", "supabase")
STUB = """
create role anon; create role authenticated; create schema auth;
create table auth.users (id uuid primary key, email text, encrypted_password text, raw_user_meta_data jsonb default '{}', created_at timestamptz default now(), last_sign_in_at timestamptz);
create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('t.uid', true), '')::uuid $$;
create function auth.jwt() returns jsonb language sql stable as $$ select '{}'::jsonb $$;
create schema storage; create publication supabase_realtime;
"""


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    bins = sorted(glob.glob("/usr/lib/postgresql/*/bin"))
    if not bins or not shutil.which("psql"):
        pytest.skip("PostgreSQL 없음")
    d = tmp_path_factory.mktemp("pg")
    root = os.geteuid() == 0
    if root:                                                  # 서버는 root 로 켤 수 없음
        for p in (d, *list(d.parents)[:2]):
            os.chmod(p, 0o755)
        shutil.chown(d, "postgres")
    pre = ["runuser", "-u", "postgres", "--"] if root else []
    run = lambda *a: subprocess.run([*pre, *a], check=True, capture_output=True, text=True, cwd="/")      # noqa: E731
    run(bins[-1] + "/initdb", "-D", f"{d}/data", "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C.UTF-8")
    run(bins[-1] + "/pg_ctl", "-D", f"{d}/data", "-w", "-l", f"{d}/log", "-o", f"-k {d} -c listen_addresses=''", "start")

    def q(sql):
        r = subprocess.run([*pre, "psql", "-h", str(d), "-U", "postgres", "-qAtX", "-v", "ON_ERROR_STOP=1"], input=sql, capture_output=True, text=True, cwd="/")
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()
    try:
        q(STUB)
        for f in ("01_strcad_account.sql", "03_work_share.sql", "04_team.sql", "04_team.sql"):      # 두 번 넣어도 됨
            with open(os.path.join(SQL, f), encoding="utf-8") as fp:
                q(fp.read())
        yield q
    finally:
        run(bins[-1] + "/pg_ctl", "-D", f"{d}/data", "-m", "immediate", "stop")


class Phone:
    """team.js 의 sync() 처럼: 바뀐 것만 받아 제 목록에 합침"""
    def __init__(self, q, name, dept, team):
        self.q, self.id, self.M, self.tag = q, str(uuid.uuid4()), {}, None
        q(f"insert into auth.users (id, email) values ('{self.id}', '{self.id}@t');"
          f"insert into public.profiles (id, email, name, org_type, org) values ('{self.id}', '{self.id}@t', '{name}', 'company', '시험회사')"
          f" on conflict (id) do update set name = excluded.name, org_type = 'company', org = excluded.org;"
          f"insert into public.work_members (user_id, org) values ('{self.id}', public._work_key('company', '시험회사'));"
          f"insert into public.team_members (user_id, org, dept, team, lead) values ('{self.id}', public._work_key('company', '시험회사'), '{dept}', {team}, {team == 0})")

    def sync(self, *items, tag="+"):
        t = f"'{self.tag}{tag}'" if self.tag else "null"
        r = json.loads(self.q(f"set t.uid = '{self.id}'; select public.team_sync({t}, $j${json.dumps(items, ensure_ascii=False)}$j$::jsonb)"))
        self.tag = r["tag"]
        if not r.get("same"):
            if not r.get("part"):
                self.M = {}
            for i in r.get("gone", []):
                self.M.pop(i, None)
            self.M.update({x["id"]: x for x in r["items"]})
        return r

    def ev(self, i, team, data=None, **k):
        old = self.M.get(i)
        return dict({"id": i, "kind": "ev", "team": team, "job": "", "data": data or {"type": "업무", "s": i, "d0": "2026-12-28"}, "at": 9 ** 13, "base": old and old["rev"]}, **k)


def test_team_sync(db):
    lead, a, b, other = Phone(db, "마팀장", "S", 0), Phone(db, "가다온", "S", 1), Phone(db, "나로운", "S", 2), Phone(db, "오하늘", "D", 1)
    for p in (lead, a, b, other):
        assert not p.sync().get("part") and p.M == {}
    assert a.sync().get("same")

    r = a.sync(a.ev("ev_a1", 1), a.ev("ev_a2", 1))
    assert r["part"] and set(a.M) == {"ev_a1", "ev_a2"} and not r["bad"]
    r = lead.sync()
    assert r["part"] and set(lead.M) == {"ev_a1", "ev_a2"}
    b.sync(), other.sync()
    assert b.M == {} and other.M == {}                        # 다른 팀 · 다른 부서

    r = a.sync(a.ev("ev_a1", 1, {"type": "업무", "s": "고침", "d0": "2026-12-28", "x": 1}))
    assert [x["id"] for x in r["items"]] == ["ev_a1"]          # 바뀐 것만
    r = lead.sync()
    assert [x["id"] for x in r["items"]] == ["ev_a1"] and lead.M["ev_a1"]["data"]["s"] == "고침"

    # 다른 팀 사람을 넣으면 그 사람도 봄 (필요한 칸만), 빼면 사라짐
    lead.sync(lead.ev("ev_a2", 1, {"type": "파견", "s": "현장", "memo": "숨김", "d0": "2026-12-28", "ok": 1, "w": [[b.id, "나로운"]]}))
    b.sync()
    assert b.M["ev_a2"]["sup"] and b.M["ev_a2"]["data"]["ok"] == 1 and "memo" not in b.M["ev_a2"]["data"]
    r = b.sync(b.ev("ev_a2", 1))
    assert "ev_a2" in r["bad"] and b.M["ev_a2"]["sup"]         # 볼 수만 있음
    lead.sync(lead.ev("ev_a2", 1))
    b.sync()
    assert b.M == {}
    # 팀을 옮기면 예전 팀에서는 사라짐
    a.sync()
    lead.sync(lead.ev("ev_a2", 2))
    a.sync(), b.sync()
    assert set(a.M) == {"ev_a1"} and set(b.M) == {"ev_a2"}

    # 지우기 · 되돌리기
    b.sync(b.ev("ev_a2", 2, deleted=True))
    r = lead.sync()
    assert r["gone"] == ["ev_a2"] and set(lead.M) == {"ev_a1"}
    b.sync(b.ev("ev_a2", 2))
    lead.sync()
    assert set(lead.M) == {"ev_a1", "ev_a2"}

    # 늦게 고친 사람이 이김. 진 사람은 서버 것을 다시 받음
    old = a.ev("ev_a1", 1, {"type": "업무", "s": "늦음", "d0": "2026-12-28"}, at=5)
    lead.sync(lead.ev("ev_a1", 1, {"type": "업무", "s": "팀장", "d0": "2026-12-28"}))
    r = a.sync(old)
    assert "ev_a1" in r["bad"] and a.M["ev_a1"]["data"]["s"] == "팀장"

    # 예전 앱('+' 없이)은 늘 전부 받음, 사람이 늘어도 전부
    assert not a.sync(a.ev("ev_a3", 1), tag="").get("part") and set(a.M) == {"ev_a1", "ev_a3"}
    lead.sync()
    c = Phone(db, "다라한", "S", 1)
    assert not lead.sync().get("part") and len(lead.M) == 3
    c.sync()
    assert set(c.M) == {"ev_a1", "ev_a3"}


def test_job_delete(db):
    """용역을 지우면 회차도 받는 쪽에서 사라짐"""
    lead, a = Phone(db, "한팀장", "I", 0), Phone(db, "김가온", "I", 1)
    lead.sync(), a.sync()
    a.sync(dict(a.ev("job_1", 1, {"s": "용역"}), kind="job"))
    a.sync(dict(a.ev("round_1", 1, {"l": "비계"}), kind="round", job="job_1"))
    lead.sync()
    assert set(lead.M) == {"job_1", "round_1"}
    assert "job_1" in a.sync(dict(a.ev("job_1", 1), kind="job", deleted=True))["bad"]
    lead.sync(dict(lead.ev("job_1", 1), kind="job", deleted=True))
    a.sync()
    assert lead.M == {} and a.M == {}
