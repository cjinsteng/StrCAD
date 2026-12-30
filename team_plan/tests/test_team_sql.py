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


OLD = """
create table public.team_members (user_id uuid primary key references auth.users (id) on delete cascade, org text not null, dept text not null check (dept in ('D', 'I', 'S')), team smallint not null check (team between 0 and 2),
  lead boolean not null default false, at timestamptz not null default now(), by_email text, check (lead = (team = 0)));
create function public.team_sync(p_tag text default null, p_items jsonb default '[]'::jsonb) returns jsonb language sql as $$ select null::jsonb $$;
insert into auth.users (id, email) values ('00000000-0000-0000-0000-000000000001', 'a@t'), ('00000000-0000-0000-0000-000000000002', 'b@t');
insert into public.team_members (user_id, org, dept, team, lead) values ('00000000-0000-0000-0000-000000000001', 'x', 'D', 0, true), ('00000000-0000-0000-0000-000000000002', 'x', 'D', 2, false);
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
        for f in ("01_strcad_account.sql", "03_work_share.sql", OLD, "04_team.sql", "04_team.sql"):      # 예전 04 를 넣은 서버에 · 두 번 넣어도 됨
            if f is OLD:
                q(f)
                continue
            with open(os.path.join(SQL, f), encoding="utf-8") as fp:
                q(fp.read())
        yield q
    finally:
        run(bins[-1] + "/pg_ctl", "-D", f"{d}/data", "-m", "immediate", "stop")


class Phone:
    """team.js 의 sync() 처럼: 바뀐 것만 받아 제 목록에 합침"""
    def __init__(self, q, name, dept, team, role=None, teams=(1, 2)):
        self.q, self.id, self.M, self.tag = q, str(uuid.uuid4()), {}, None
        q(f"insert into auth.users (id, email) values ('{self.id}', '{self.id}@t');"
          f"insert into public.profiles (id, email, name, org_type, org) values ('{self.id}', '{self.id}@t', '{name}', 'company', '시험회사')"
          f" on conflict (id) do update set name = excluded.name, org_type = 'company', org = excluded.org;"
          f"insert into public.work_members (user_id, org) values ('{self.id}', public._work_key('company', '시험회사'));"
          + (f"insert into public.team_members (user_id, org, dept, team, lead, role, teams) values ('{self.id}', public._work_key('company', '시험회사'), '{dept}', {team}, {team == 0},"
             f" '{role or ('staff' if team else 'lead')}', '{{{','.join(map(str, teams)) if not team and role in (None, 'lead') else ''}}}')" if dept else ""))

    def my(self, do=None, **v):
        d = "null" if do is None else f"'{do}'"
        return json.loads(self.q(f"set t.uid = '{self.id}'; select public.team_my({d}, $j${json.dumps(v)}$j$::jsonb)"))

    def seat(self):
        m = self.my()["me"]
        return m and (m["dept"], m["role"], m["team"], m["teams"])

    def sync(self, *items, tag="+", dept=None, see=None):
        t = f"'{self.tag}{tag}'" if self.tag else "null"
        r = json.loads(self.q(f"set t.uid = '{self.id}'; select public.team_sync({t}, $j${json.dumps(items, ensure_ascii=False)}$j$::jsonb{f", p_dept => '{dept}'" if dept else ""}{f", p_as => '{see}'" if see else ""})"))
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


def grow(who, dept, n):
    """한 팀씩 n 팀까지 → 바뀐 팀 수, 안 되면 까닭"""
    while (k := who.my()["n"][dept]) != n:
        r = who.my("count", dept=dept, n=k + (1 if n > k else -1))
        if "error" in r:
            return r["error"]
    return k


def test_team_count(db):
    """팀장부터 자기 부서의 팀을 늘리고 줄임. 직원은 안 됨"""
    lead, other, staff = Phone(db, "늘팀장", "D", 0, "lead", (1,)), Phone(db, "딴팀장", "D", 0, "lead", (2,)), Phone(db, "직원", "D", 1)
    assert staff.my()["count"] == [] and staff.my("count", dept="D", n=3)["error"] and lead.my("count", dept="S", n=3)["error"]
    r = lead.my("count", dept="D", n=3)
    assert r["count"] == ["D"] and r["n"]["D"] == 3 and r["me"]["teams"] == [1, 3] and lead.my("count", dept="D", n=5)["error"]
    assert other.my()["me"]["teams"] == [2] and "남아" in other.my("count", dept="D", n=2)["error"]      # 남이 맡은 팀은 못 없앰
    lead.sync(lead.ev("ev_c3", 3))
    assert "남아" in lead.my("count", dept="D", n=2)["error"]
    lead.sync(lead.ev("ev_c3", 3, deleted=True))
    assert lead.my("count", dept="D", n=2)["me"]["teams"] == [1] and lead.my("count", dept="D", n=3)["done"] and lead.my("count", dept="D", n=2)["done"]
    assert "이 팀뿐" in other.my("count", dept="D", n=1)["error"] and lead.my("count", dept="D", n=0)["error"]


def test_old_rows(db):
    """예전 팀장은 1 · 2팀 팀장으로, 직원은 그대로"""
    assert db("select role, teams from public.team_members where org = 'x' order by lead desc").split("\n") == ["lead|{1,2}", "staff|{}"]


def test_roles_see(db):
    """팀장 = 맡은 팀만 · 실장 = 부서 전부 · 본부장 = 부서를 골라 가며 전부"""
    head = Phone(db, "윤본부장", "D", 0, "head")
    assert grow(head, "I", 7) == 7
    chief, a, b, s1, s2, s5 = Phone(db, "표실장", "I", 0, "chief"), Phone(db, "가팀장", "I", 0, "lead", (1, 2, 3)), Phone(db, "나팀장", "I", 0, "lead", (4, 5)), Phone(db, "하나", "I", 1), Phone(db, "둘", "I", 2), Phone(db, "다섯", "I", 5)
    r = a.sync()
    assert r["me"]["teams"] == [1, 2, 3] and r["me"]["n"] == 7 and not r["me"]["all"]
    s1.sync(s1.ev("ev_r1", 1)), s2.sync(s2.ev("ev_r2", 2)), s5.sync(s5.ev("ev_r5", 5))
    a.sync(), b.sync(), chief.sync(), head.sync(dept="I")
    mine = lambda p: {i for i in p.M if i.startswith("ev_r")}      # noqa: E731
    assert (mine(a), mine(b), mine(chief), mine(head)) == ({"ev_r1", "ev_r2"}, {"ev_r5"}, {"ev_r1", "ev_r2", "ev_r5"}, {"ev_r1", "ev_r2", "ev_r5"})
    head.sync(dept="D")
    assert not mine(head)
    s5.tag = None
    names = {x["name"] for x in s5.sync()["people"]}
    assert names >= {"다섯", "나팀장", "표실장"} and not names & {"가팀장", "하나", "둘"}
    # 직원 · 팀장은 다른 부서를 달라고 해도 자기 것만
    assert s1.sync(dept="D")["me"]["dept"] == "I" and a.sync(dept="D")["me"]["dept"] == "I" and chief.sync(dept="D")["me"]["dept"] == "I"

    # 맡지 않은 팀: 고치기 · 옮기기 · 용역 넣기 모두 안 됨
    assert "ev_r5" in a.sync(dict(a.ev("ev_r5", 5), base=1))["bad"]
    assert "ev_r1" in a.sync(a.ev("ev_r1", 5))["bad"] and a.M["ev_r1"]["team"] == 1
    assert "job_r" in a.sync(dict(a.ev("job_r", 4, {"s": "용역"}), kind="job"))["bad"]
    assert not a.sync(dict(a.ev("job_r", 3, {"s": "용역"}), kind="job"))["bad"]
    # 실장이 4팀으로 옮기면 가팀장에게서는 사라지고 나팀장에게 나옴
    chief.sync(chief.ev("ev_r1", 4))
    a.sync(), b.sync()
    assert "ev_r1" not in a.M and "ev_r1" in b.M
    # 지원: 맡지 않은 팀의 일정에 팀장 이름이 있으면 볼 수만
    b.sync(b.ev("ev_r5", 5, {"type": "현장", "s": "현장", "memo": "숨김", "d0": "2026-12-28", "w": [[a.id, "가팀장"]]}))
    a.sync()
    assert a.M["ev_r5"]["sup"] and "memo" not in a.M["ev_r5"]["data"]
    assert "남아" in grow(head, "I", 3)


def test_move_needs_ok(db):
    """처음 정하는 직원은 바로, 옮길 때는 옮겨 갈 팀의 팀장이 허가"""
    ceo, boss1, boss3, w = Phone(db, "대표", "S", 0, "ceo"), Phone(db, "일팀장", "S", 0, "lead", (1, 2)), Phone(db, "삼팀장", "S", 0, "lead", (3,)), Phone(db, "신입", None, 0)
    grow(ceo, "S", 3)
    assert w.my()["me"] is None and w.my("set", dept="S", role="staff", team=9)["error"]
    assert w.my("set", dept="S", role="staff", team=1)["done"] and w.seat() == ("S", "staff", 1, [])

    r = w.my("set", dept="S", role="staff", team=3)
    assert r["asked"] and "삼팀장" in r["req"]["who"] and "일팀장" not in r["req"]["who"] and w.seat()[2] == 1
    assert boss1.my()["todo"] == [] and boss1.sync()["todo"] == 0 and boss3.sync()["todo"] == 1
    q = boss3.my()["todo"][0]
    assert q["name"] == "신입" and q["from"]["team"] == 1 and q["to"]["team"] == 3
    assert boss1.my("ok", id=w.id, at=q["at"])["error"] and w.my("ok", id=w.id, at=q["at"])["error"] and w.seat()[2] == 1
    w.my("set", dept="S", role="staff", team=2)                # 요청을 바꾸면 예전 화면에서 누른 허가는 안 됨
    assert boss3.my("ok", id=w.id, at=q["at"])["error"] and w.seat()[2] == 1
    w.my("set", dept="S", role="staff", team=3)
    assert boss3.my("no", id=w.id, at=boss3.my()["todo"][0]["at"])["done"] and w.seat()[2] == 1 and w.my()["req"] is None
    w.my("set", dept="S", role="staff", team=3)
    assert boss3.my("ok", id=w.id, at=boss3.my()["todo"][0]["at"])["todo"] == [] and w.seat()[2] == 3

    # 스스로 팀장 · 대표라고 해도 허가 전에는 그대로
    for role, teams in (("lead", [1, 2, 3]), ("chief", []), ("head", []), ("mgr", []), ("ceo", [])):
        assert w.my("set", dept="S", role=role, teams=teams)["asked"] and w.seat() == ("S", "staff", 3, [])
        at = [x for x in ceo.my()["todo"] if x["id"] == w.id][0]["at"]
        assert boss3.my("ok", id=w.id, at=at)["error"]
    assert w.my("cancel")["req"] is None

    # 실장은 자기 부서 팀장을 정하고, 본부장이 되는 것은 허가 못 함
    chief = Phone(db, "설계실장", "S", 0, "chief")
    w.my("set", dept="S", role="lead", teams=[1, 3])
    assert chief.my("ok", id=w.id, at=chief.my()["todo"][0]["at"])["done"] and w.seat() == ("S", "lead", 0, [1, 3])
    assert chief.my("give", id=w.id, dept="S", role="lead", teams=[2])["done"] and w.seat()[3] == [2]
    assert chief.my("give", id=w.id, dept="S", role="chief")["error"] and chief.my("give", id=w.id, dept="D", role="staff", team=1)["error"] and chief.my("give", id=ceo.id, dept="S", role="staff", team=1)["error"]
    assert boss3.my("give", id=w.id, dept="S", role="staff", team=3)["error"] and chief.my("give", id=chief.id, dept="S", role="ceo")["error"]
    # 맡은 팀 늘리기는 허가, 줄이기 · 내려가기는 바로
    assert w.my("set", dept="S", role="lead", teams=[1, 2])["asked"] and w.seat()[3] == [2]
    assert w.my("set", dept="S", role="staff", team=1)["asked"] and w.my("set", dept="S", role="staff", team=2)["done"] and w.seat() == ("S", "staff", 2, [])
    # 다른 회사 사람은 자리도 요청도 못 건드림
    db(f"update public.profiles set org = '다른회사' where id = '{w.id}'; insert into public.work_members (user_id, org) values ('{w.id}', '다른회사') on conflict (user_id) do update set org = excluded.org")
    assert w.my()["me"] is None and w.my("set", dept="S", role="ceo")["asked"]
    assert ceo.my("give", id=w.id, dept="S", role="staff", team=1)["error"] and w.id not in [x["id"] for x in ceo.my()["crew"] + ceo.my()["todo"]]


def test_program_admin(db):
    """프로그램 관리자: 직급이 없거나 직원이어도 회사 전부를 보고, 직원 화면을 보기만 함. 다른 회사는 못 봄"""
    adm, w1, w2, out = Phone(db, "관리", None, 0), Phone(db, "보통", "I", 1), Phone(db, "남팀", "S", 2), Phone(db, "바깥", "S", 1)
    for x in (adm, out):                                        # 회사가 다른 관리자와 회원
        org = "시험회사" if x is adm else "다른회사"
        db(f"update public.profiles set org = '{org}' where id = '{x.id}'; insert into public.work_members (user_id, org) values ('{x.id}', '{org}') on conflict (user_id) do update set org = excluded.org; update public.team_members set org = '{org}' where user_id = '{x.id}'")
    fails = lambda *a, **k: pytest.raises(AssertionError, match="관리자만|볼 수만")      # noqa: E731
    assert adm.my()["me"] is None and not adm.my()["admin"]
    with fails():
        adm.sync(see=w1.id)
    w1.sync(w1.ev("ev_p1", 1)), w2.sync(w2.ev("ev_p2", 2)), out.sync(out.ev("ev_px", 1))
    db(f"update public.profiles set role = 'admin' where id = '{adm.id}'")
    r = adm.sync(dept="S")
    assert r["me"]["role"] == "admin" and r["me"]["all"] and r["me"]["lead"] and "ev_p2" in adm.M and "ev_px" not in adm.M
    adm.sync(dept="I")
    assert "ev_p1" in adm.M and "ev_p2" not in adm.M
    assert not adm.sync(adm.ev("ev_p1", 1, {"type": "업무", "s": "고침", "d0": "2026-12-28"}), dept="I")["bad"]
    adm.my("set", dept="D", role="staff", team=1)               # 직원 자리를 정해도 그대로 다 봄
    r = adm.sync(dept="S")
    assert r["me"]["role"] == "admin" and "ev_p2" in adm.M

    adm.tag = None
    r = adm.sync(see=w1.id)
    assert r["me"]["id"] == w1.id and r["me"]["role"] == "staff" and r["me"]["teams"] == [1] and "ev_p1" in adm.M and "ev_p2" not in adm.M
    with fails():
        adm.sync(adm.ev("ev_p1", 1), see=w1.id)
    with fails():
        w2.sync(see=w1.id)
    q = json.loads(db(f"set t.uid = '{adm.id}'; select public.team_sync(null, '[]'::jsonb, null, '{out.id}')"))
    assert "우리 회사" in q["error"] and "items" not in q


def test_board(db):
    """전체일정표(co): 부서 · 팀과 상관없이 모두 보고, 팀장부터 고침.  다른 회사는 못 봄"""
    lead, a, b, i2, out = Phone(db, "다팀장", "S", 0, teams=(1,)), Phone(db, "라직원", "S", 1), Phone(db, "바직원", "D", 2), Phone(db, "사팀장", "I", 0, teams=(2,)), Phone(db, "타사", "S", 0)
    db(f"update public.profiles set org = '딴회사' where id = '{out.id}'; insert into public.work_members (user_id, org) values ('{out.id}', '딴회사') on conflict (user_id) do update set org = excluded.org; update public.team_members set org = '딴회사' where user_id = '{out.id}'")
    co = lambda p, i, d, **k: p.ev(i, 0, d, kind="co", **k)      # noqa: E731
    assert a.sync()["me"]["co"] and "co_t1" not in a.M
    assert not lead.sync(co(lead, "co_t1", {"c": "run", "s": "가"}))["bad"]
    a.sync(), b.sync(), i2.sync(), out.sync()
    assert all("co_t1" in p.M for p in (a, b, i2)) and "co_t1" not in out.M
    r = a.sync(co(a, "co_t1", {"c": "run", "s": "몰래"}), co(a, "co_t2", {"c": "run", "s": "몰래"}), dict(co(a, "co_t1", {}), deleted=True))
    assert set(r["bad"]) == {"co_t1", "co_t2"} and a.M["co_t1"]["data"]["s"] == "가"
    assert not i2.sync(co(i2, "co_t1", {"c": "run", "s": "나"}))["bad"]      # 다른 부서의 팀장도
    b.sync(), lead.sync()
    assert b.M["co_t1"]["data"]["s"] == lead.M["co_t1"]["data"]["s"] == "나"
    assert not lead.sync(dict(co(lead, "co_t1", {}), deleted=True))["bad"]
    b.sync(), i2.sync()
    assert "co_t1" not in b.M and "co_t1" not in i2.M


def test_work_see(db):
    """안전진단 과업: 직원은 자기 팀, 팀장은 맡은 팀, 실장은 부서, 본부장 · 관리자는 모두. 맞추기(work_sync)는 그대로 회사 전체"""
    t = lambda i, *who, **k: dict({"id": i, "kind": "task", "parent": "", "data": {"name": i, "members": list(who)}, "at": 1, "deleted": False, "base": None}, **k)      # noqa: E731
    b = lambda i, up, *who: {"id": i, "kind": "bld", "parent": up, "data": {"name": i, "owners": list(who)}, "at": 1, "deleted": False, "base": None}      # noqa: E731
    call = lambda x, sql: json.loads(db(f"set t.uid = '{x.id}'; select {sql}"))      # noqa: E731
    push = lambda x, *it: call(x, f"public.work_sync(0, $j${json.dumps(it, ensure_ascii=False)}$j$::jsonb, 'c:' || md5(public._work_key('company', '시험회사')))")      # noqa: E731

    def see(x, tag=None):
        r = call(x, f"public.work_see({f"'{tag}'" if tag else 'null'})")
        return "all" if r.get("all") else "same" if r.get("same") else {i for i in r["ids"] if i.startswith("wk")}
    one, two, l1, l2, ch, hd = Phone(db, "한직원", "D", 1), Phone(db, "두 직원", "D", 2), Phone(db, "일팀장", "D", 0, teams=(1,)), Phone(db, "이팀장", "D", 0, teams=(2,)), Phone(db, "김실장", "D", 0, "chief"), Phone(db, "박본부", "D", 0, "head")
    new, sis, boss = Phone(db, "새사람", None, 0), Phone(db, "설계원", "S", 1), Phone(db, "운영자", None, 0)
    db(f"update public.profiles set role = 'admin' where id = '{boss.id}'")
    push(hd, t("wk1", "한직원"), t("wk2"), b("wk2b", "wk2", "두직원"), t("wk3"), t("wk4", "퇴사자"), t("wk5"), b("wk5b", "wk5"), t("wk6", "설계원"))
    push(two, t("wk7"))
    assert see(one) == {"wk1"} and see(two) == {"wk2", "wk7"} and see(sis) == {"wk6"}
    free = {"wk3", "wk4", "wk5", "wk7"}                         # 담당자가 없거나 회원이 아닌 이름 → 팀장부터는 보고 배정
    assert see(l1) == {"wk1"} | free and see(l2) == {"wk2"} | free and see(ch) == {"wk1", "wk2"} | free
    assert see(hd) == see(new) == see(boss) == "all"
    tag = call(one, "public.work_see()")["tag"]
    assert see(one, tag) == "same"
    # 우리 팀 일정이 잡힌 건물 · 조사한 사람 · 진행을 적은 사람
    l1.sync(l1.ev("ev_wk", 1, {"type": "현장", "s": "조사", "d0": "2026-12-28", "bid": "wk5b"}))
    assert see(one, tag) == {"wk1", "wk5"} and see(two) == {"wk2", "wk7"}
    push(hd, {"id": "a:wk5b:x", "kind": "act", "parent": "wk5b", "data": {"n": 1, "who": ["두직원"]}, "at": 2, "deleted": False, "base": None},
         {"id": "g:wk2b:x", "kind": "prog", "parent": "wk2b", "data": {"worker": "한직원", "status": "작업전"}, "at": 2, "deleted": False, "base": None})
    assert see(two) == {"wk2", "wk5", "wk7"} and see(one) == {"wk1", "wk5"}
    # 팀을 옮기면 바로 바뀜, 가려진 것도 서버에는 그대로
    db(f"update public.team_members set team = 2 where user_id = '{one.id}'")
    assert see(one) == {"wk1", "wk2", "wk5"} and see(l1) == free
    assert {"wk1", "wk2", "wk3", "wk4", "wk5", "wk6", "wk7"} <= {x["id"] for x in push(one)["items"] if not x["deleted"]}
    assert db("select has_function_privilege('authenticated', 'public.work_see(text)', 'execute'), has_function_privilege('anon', 'public.work_see(text)', 'execute')") == "t|f"


def test_not_open(db):
    """안쪽 함수와 표는 로그인한 사람도 바로 못 씀"""
    for fn in ("_team_put(uuid, text, text, text, int, int[])", "_team_may(public.team_members, text, text, int)", "_team_bad(text, text, text, int, int[])"):
        assert db(f"select has_function_privilege('authenticated', 'public.{fn}', 'execute')") == "f"
    assert db("select has_function_privilege('authenticated', 'public.team_my(text, jsonb)', 'execute'), has_function_privilege('anon', 'public.team_my(text, jsonb)', 'execute')") == "t|f"
    assert db("select has_table_privilege('authenticated', 'public.team_reqs', 'select')") == "f"
