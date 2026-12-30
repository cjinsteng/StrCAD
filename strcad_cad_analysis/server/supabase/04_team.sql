-- StrCAD 계정 서버: 팀 · 일정관리 · 정기점검
-- 넣는 곳: Supabase › SQL Editor › New query → 전체 붙여넣기 → Run  (01 · 03 을 먼저 실행한 서버에). 여러 번 실행해도 됨 (저장된 것은 남음)
--
-- 누가 무엇을 보나 (앱 화면이 아니라 여기서 막음)
--   팀 = 부서(D 진단 · I 정기점검 · S 설계) + 1 ~ 9팀 (부서마다 몇 팀인지는 team_counts, 처음은 2팀)
--   직급(role)  staff 직원 = 자기 팀 것만 · lead 팀장 = 맡은 팀들(teams)만 · chief 실장 = 자기 부서의 모든 팀 · head 본부장, mgr 관리자, ceo 대표 = 모든 부서의 모든 팀 (한 번에 한 부서씩 p_dept)
--   각자 [내 팀] 에서 정함 → team_my().  [회사 확인] 한 회원만.  바로 되는 것: 처음 정하는 직원의 팀, 스스로 낮추는 것.  나머지는 허가(_team_may)가 있어야 바뀜
--     직원의 팀 이동 = 옮겨 갈 팀의 팀장 · 팀장이 되기 · 맡은 팀 바꾸기 = 그 부서 실장 · 실장 = 본부장부터 · 본부장부터 위 = 관리자나 대표.  더 위 직급과 앱 관리자는 늘 허가할 수 있음
--   다른 팀 일정에 이름이 들어간 직원은 그 일정 한 줄만 봄 (sup = true: 금액 · 보고서 내용은 빠짐)
--   보고서 승인 · 용역 지우기 · 용역의 팀 바꾸기는 팀장부터 (자기가 맡은 팀 안에서)
--   프로그램 관리자(앱 관리자: profiles.role = admin)는 직급이나 팀이 없어도 자기 회사의 모든 부서 · 모든 팀을 보고 고침. 다른 직원의 화면도 그대로 열어 봄(p_as, 볼 수만 있음). 다른 회사 것은 못 봄
-- 줄 종류(kind): job 용역 · round 회차(점검 1번) · claim 기성 청구 · ev 그 밖의 일정(진단 현장 · 휴가 · 교육 · 회의)
-- · co 전체일정표(회사에 하나): 팀이 있는 회원 모두가 보고, 팀장부터 위가 고침. dept 는 처음 적은 사람의 부서일 뿐 뜻이 없음, team 은 늘 0
--   round · claim 의 팀은 늘 용역(job)의 팀을 따름.  team 0 = 부서 전체(회의)

create table if not exists public.team_members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  org text not null,                                             -- 정할 때의 회사(_work_key). 회사가 바뀌면 팀도 없어진 것으로 봄
  dept text not null check (dept in ('D', 'I', 'S')),
  team smallint not null check (team between 0 and 9),           -- 팀장부터 위 = 0
  lead boolean not null default false,
  at timestamptz not null default now(), by_email text,
  check (lead = (team = 0))
);
create table if not exists public.team_items (
  space text not null, id text not null, kind text not null,
  dept text not null, team smallint not null, job text not null default '',
  data jsonb not null default '{}'::jsonb, at bigint not null, by_id uuid, rev bigint not null,
  primary key (space, id)
);
create index if not exists team_items_see on public.team_items (space, dept, team);
create index if not exists team_items_job on public.team_items (space, job);
create table if not exists public.team_rev (space text primary key, rev bigint not null default 0);
-- 지운 줄의 번호 (받는 쪽이 자기 것도 지우게). 내용은 남기지 않음
create table if not exists public.team_gone (space text not null, id text not null, rev bigint not null, primary key (space, id));
create index if not exists team_items_rev on public.team_items (space, rev);
create index if not exists team_gone_rev on public.team_gone (space, rev);
-- 이 파일의 예전 것을 넣은 서버: 설계팀(S)을 받게 바꿈
alter table public.team_members drop constraint if exists team_members_dept_check;
alter table public.team_members add constraint team_members_dept_check check (dept in ('D', 'I', 'S'));
-- 직급 · 팀장이 맡은 팀들 · 3 ~ 9팀 (예전 팀장은 1 · 2팀을 맡은 팀장으로)
alter table public.team_members drop constraint if exists team_members_team_check;
alter table public.team_members add constraint team_members_team_check check (team between 0 and 9);
alter table public.team_members add column if not exists role text not null default 'staff', add column if not exists teams int[] not null default '{}';
update public.team_members set role = 'lead', teams = '{1,2}' where lead and role = 'staff';
alter table public.team_members drop constraint if exists team_members_role_check;
alter table public.team_members add constraint team_members_role_check check (role in ('staff', 'lead', 'chief', 'head', 'mgr', 'ceo') and lead = (role <> 'staff'));
create table if not exists public.team_counts (org text not null, dept text not null check (dept in ('D', 'I', 'S')), n smallint not null check (n between 1 and 9), primary key (org, dept));
-- 허가를 기다리는 요청 (한 사람에 하나)
create table if not exists public.team_reqs (
  user_id uuid primary key references auth.users (id) on delete cascade,
  org text not null, dept text not null, role text not null, team smallint not null, teams int[] not null default '{}', at timestamptz not null default clock_timestamp()
);
alter table public.team_counts enable row level security;
alter table public.team_reqs enable row level security;
revoke all on public.team_counts, public.team_reqs from anon, authenticated;
alter table public.team_members enable row level security;
alter table public.team_items enable row level security;
alter table public.team_rev enable row level security;
alter table public.team_gone enable row level security;
revoke all on public.team_members, public.team_items, public.team_rev, public.team_gone from anon, authenticated;

-- 내 팀 (회사 확인이 풀렸거나 회사가 바뀌었으면 없음)
create or replace function public._team_of(p_id uuid) returns public.team_members
language sql stable security definer set search_path = public as $$
  select m.* from public.team_members m join public.profiles p on p.id = m.user_id
   where m.user_id = p_id and public._work_ok(p) and m.org = public._work_key(p.org_type, p.org)
$$;
-- 그 부서가 몇 팀인가
create or replace function public._team_n(p_org text, p_dept text) returns int
language sql stable security definer set search_path = public as $$
  select coalesce((select c.n::int from public.team_counts c where c.org = p_org and c.dept = p_dept), 2)
$$;
create or replace function public._team_rank(p_role text) returns int
language sql immutable as $$ select coalesce(array_position(array['staff', 'lead', 'chief', 'head', 'mgr', 'ceo'], p_role), 0) $$;
-- 볼 수 있는 팀들
create or replace function public._team_ts(m public.team_members) returns int[]
language sql stable security definer set search_path = public as $$
  select case m.role when 'staff' then array[m.team::int] when 'lead' then m.teams else array(select generate_series(1, public._team_n(m.org, m.dept))) end
$$;
-- m 이 그 자리(부서 · 직급 · 팀)를 허가하거나 정해 줄 수 있나 (앱 관리자는 이것과 상관없이 늘 됨)
create or replace function public._team_may(m public.team_members, p_dept text, p_role text, p_team int) returns boolean
language sql immutable as $$
  select coalesce(case when m.role in ('ceo', 'mgr') then true
    when m.role = 'head' then public._team_rank(p_role) < 4
    when m.role = 'chief' then m.dept = p_dept and public._team_rank(p_role) < 3
    when m.role = 'lead' then m.dept = p_dept and p_role = 'staff' and p_team = any(m.teams) end, false)
$$;
-- 이 일정에 그 사람이 들어 있나 (data.w = [[회원 번호, 이름], …])
create or replace function public._team_in(p_data jsonb, p_id uuid) returns boolean
language sql immutable as $$
  select jsonb_typeof(p_data -> 'w') = 'array' and exists (select 1 from jsonb_array_elements(case when jsonb_typeof(p_data -> 'w') = 'array' then p_data -> 'w' else '[]'::jsonb end) e where e ->> 0 = p_id::text)
$$;

-- 바꾼 것 올리기 + 내가 볼 수 있는 것 전부 받기
--   p_items: [{id, kind, dept, team, job, data, at, deleted, base}]   base = 마지막으로 받은 그 줄의 rev (새 줄 = null)
--   p_tag: 지난번에 받은 표시. 그대로면 {same: true} 만 돌려줌.  뒤에 '+' 를 붙이면 그 뒤로 바뀐 것만 받음
--          → {part: true, items: 바뀐 줄, gone: [지워졌거나 이제 못 보는 줄의 번호]}.  내 팀이나 이름 목록이 바뀌었으면 전부 옴 (part 없음)
--   결과: {me, org, people, tag, ok: {id: rev}, bad: {id: 까닭}, items: [...]}   팀이 없으면 {me: null, wait: 회사 확인 전인가}
--   p_as: 프로그램 관리자만 — 같은 회사의 그 회원이 보는 그대로 받음. p_items 를 같이 보낼 수 없음
--   p_dept: 본부장부터 위 · 프로그램 관리자만 — 볼 부서 (없으면 자기 부서)
--   me: {id, name, dept, team, lead 팀장부터 위인가, role, teams 볼 수 있는 팀들, n 그 부서의 팀 수, all 모든 부서를 보나, co 전체일정표를 받는 서버인가}.  todo = 내가 허가할 요청 수
drop function if exists public.team_sync(text, jsonb);
drop function if exists public.team_sync(text, jsonb, text);
create or replace function public.team_sync(p_tag text default null, p_items jsonb default '[]'::jsonb, p_dept text default null, p_as uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid(); p public.profiles; m public.team_members; adm boolean := public._is_admin(); v_org text; sp text; cur bigint; head jsonb; ppl jsonb; tg text; hd text; since bigint := -1; gone jsonb; todo int; ts int[]; vs int[]; es int[];
  it jsonb; r public.team_items; j public.team_items; v_id text; v_kind text; v_dept text; v_team int; v_job text; v_data jsonb; v_at bigint; v_del boolean; why text; cnt int;
  nowms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  ok jsonb := '{}'::jsonb; bad jsonb := '{}'::jsonb; outs jsonb;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where profiles.id = uid;
  if not found or p.revoked then return jsonb_build_object('error', '이용할 수 없는 계정입니다'); end if;
  m := public._team_of(uid);
  if p_as is not null then                                                             -- 그 직원의 화면 그대로 (보기만)
    if not adm then raise exception '프로그램 관리자만 할 수 있습니다'; end if;
    if jsonb_typeof(p_items) is distinct from 'array' or jsonb_array_length(p_items) > 0 then raise exception '다른 사람 화면은 볼 수만 있습니다'; end if;
    v_org := case when public._work_ok(p) then public._work_key(p.org_type, p.org) end;
    m := public._team_of(p_as);
    if v_org is null or m.org is distinct from v_org then return jsonb_build_object('error', '우리 회사에서 팀이 정해진 회원만 볼 수 있습니다'); end if;
    uid := p_as; adm := false; select * into p from public.profiles where profiles.id = uid;
  elsif adm and public._work_ok(p) then                                                -- 프로그램 관리자: 직급과 상관없이 모두
    m.user_id := uid; m.org := public._work_key(p.org_type, p.org); m.dept := coalesce(m.dept, 'D'); m.team := 0; m.lead := true; m.role := 'ceo';
  end if;
  if m.user_id is null then return jsonb_build_object('me', null, 'wait', public._work_key(p.org_type, p.org) is not null and not public._work_ok(p)); end if;
  if jsonb_typeof(p_items) is distinct from 'array' or jsonb_array_length(p_items) > 300 then raise exception '한 번에 300개까지'; end if;
  select count(*) into todo from public.team_reqs q where q.org = m.org and q.user_id <> uid and (adm or public._team_may(m, q.dept, q.role, q.team));
  if public._team_rank(m.role) >= 4 and p_dept in ('D', 'I', 'S') then m.dept := p_dept; end if;
  ts := public._team_ts(m); vs := 0 || ts; es := case when m.lead then vs else ts end;          -- ts 맡은 팀 · vs 보는 팀 (0 = 부서 전체) · es 고칠 수 있는 팀
  sp := 'c:' || md5(m.org);
  insert into public.team_rev (space) values (sp) on conflict do nothing;
  if jsonb_array_length(p_items) > 0 then
    select t.rev into cur from public.team_rev t where t.space = sp for update;        -- 같은 회사는 한 번에 하나씩
  else
    select t.rev into cur from public.team_rev t where t.space = sp;
  end if;
  select count(*) into cnt from public.team_items t where t.space = sp;

  for it in select * from jsonb_array_elements(p_items) loop
    v_id := it ->> 'id'; v_kind := it ->> 'kind'; v_del := coalesce((it ->> 'deleted')::boolean, false); v_job := coalesce(it ->> 'job', '');
    v_at := least(coalesce((it ->> 'at')::bigint, 0), nowms); v_data := coalesce(it -> 'data', '{}'::jsonb);
    if v_id is null or v_id !~ '^[A-Za-z0-9_-]{4,60}$' or v_kind is null or v_kind not in ('job', 'round', 'claim', 'ev', 'co') then raise exception '번호가 맞지 않습니다'; end if;
    if jsonb_typeof(v_data) <> 'object' or length(v_data::text) > 20000 then raise exception '내용이 너무 깁니다'; end if;
    why := null; v_dept := m.dept; v_team := case when m.lead then coalesce((it ->> 'team')::int, -1) else m.team end;
    select * into r from public.team_items t where t.space = sp and t.id = v_id;
    if v_kind = 'co' then v_team := 0; end if;
    if v_kind = 'co' and not m.lead then
      why := '전체일정표는 팀장부터 고칠 수 있습니다';
    elsif r.id is not null and ((r.dept <> m.dept and v_kind <> 'co') or r.kind <> v_kind or not r.team = any(es)) then
      why := '다른 팀 것은 고칠 수 없습니다';
    elsif r.id is null and (v_del or it ->> 'base' is not null) then
      if v_del then ok := ok || jsonb_build_object(v_id, 0); continue; end if;
      why := '다른 사람이 이미 지웠습니다';
    elsif r.id is not null and r.rev is distinct from (it ->> 'base')::bigint and v_at < r.at then
      why := '다른 사람이 더 나중에 고쳤습니다';
    elsif v_kind in ('round', 'claim') then
      select * into j from public.team_items t where t.space = sp and t.id = coalesce(r.job, v_job) and t.kind = 'job';
      if j.id is null then why := '용역을 찾을 수 없습니다';
      elsif j.dept <> m.dept or not j.team = any(es) then why := '다른 팀 것은 고칠 수 없습니다'; end if;
      v_job := j.id; v_team := j.team;
    elsif v_kind = 'job' then
      v_job := '';
      if m.dept <> 'I' then why := '정기점검팀만 할 수 있습니다';
      elsif v_del and not m.lead then why := '용역은 팀장만 지울 수 있습니다';
      elsif not v_team = any(ts) then why := '맡은 팀을 골라 주세요'; end if;
    else
      v_job := '';
      if not v_team = any(es) then why := '맡은 팀을 골라 주세요'; end if;
    end if;
    -- 보고서: 승인(rep 3)은 팀장만, 납품은 승인된 뒤에
    if why is null and v_kind = 'round' and not v_del then
      if coalesce((v_data ->> 'rep')::int, 0) >= 3 and not m.lead and coalesce((r.data ->> 'rep')::int, 0) < 3 then why := '보고서 승인은 팀장만 할 수 있습니다';
      elsif coalesce(v_data ->> 'del', '') <> '' and coalesce((v_data ->> 'rep')::int, 0) < 3 then why := '승인된 보고서만 납품으로 바꿀 수 있습니다'; end if;
    end if;
    if why is null and r.id is null and cnt >= 50000 then why := '자료가 너무 많습니다'; end if;
    if why is not null then bad := bad || jsonb_build_object(v_id, why); continue; end if;
    cur := cur + 1;
    if v_del then
      if r.kind = 'claim' then update public.team_items t set data = t.data - 'cl', rev = cur where t.space = sp and t.job = r.job and t.kind = 'round' and t.data ->> 'cl' = v_id; end if;
      with x as (delete from public.team_items t where t.space = sp and (t.id = v_id or (r.kind = 'job' and t.job = v_id)) returning t.id)
        insert into public.team_gone (space, id, rev) select sp, x.id, cur from x on conflict (space, id) do update set rev = excluded.rev;
      ok := ok || jsonb_build_object(v_id, cur); continue;
    end if;
    if r.id is null then cnt := cnt + 1; end if;
    insert into public.team_items (space, id, kind, dept, team, job, data, at, by_id, rev) values (sp, v_id, v_kind, v_dept, v_team, v_job, v_data, v_at, uid, cur)
      on conflict (space, id) do update set team = excluded.team, data = excluded.data, at = excluded.at, by_id = excluded.by_id, rev = excluded.rev;
    if r.id is null then delete from public.team_gone t where t.space = sp and t.id = v_id; end if;
    if v_kind = 'job' and r.id is not null and r.team <> v_team then update public.team_items t set team = v_team, rev = cur where t.space = sp and t.job = v_id; end if;
    ok := ok || jsonb_build_object(v_id, cur);
  end loop;
  update public.team_rev t set rev = cur where t.space = sp and t.rev <> cur;

  -- 이름 목록: 직원 = 자기 팀 + 그 팀을 맡은 팀장 · 실장, 팀장부터 위 = 부서 전체
  select coalesce(jsonb_agg(jsonb_build_object('id', x.user_id, 'name', coalesce(q.name, ''), 'team', x.team, 'lead', x.lead, 'role', x.role, 'teams', x.teams) order by x.lead desc, x.team, q.name), '[]'::jsonb) into ppl
    from public.team_members x join public.profiles q on q.id = x.user_id
   where x.org = m.org and x.dept = m.dept and (m.lead or x.team = m.team or m.team = any(x.teams) or x.role = 'chief') and public._work_ok(q) and public._work_key(q.org_type, q.org) = m.org;
  head := jsonb_build_object('me', jsonb_build_object('id', uid, 'name', coalesce(p.name, ''), 'dept', m.dept, 'team', m.team, 'lead', m.lead, 'role', case when adm then 'admin' else m.role end, 'teams', to_jsonb(ts), 'n', public._team_n(m.org, m.dept), 'co', true, 'all', public._team_rank(m.role) >= 4), 'org', p.org, 'people', ppl);
  hd := md5(head::text); tg := hd || ':' || cur;
  if tg = rtrim(p_tag, '+') and jsonb_array_length(p_items) = 0 then return jsonb_build_object('same', true, 'me', head -> 'me', 'tag', tg, 'todo', todo); end if;
  if p_tag ~ '^[0-9a-f]{32}:[0-9]{1,18}[+]$' and split_part(p_tag, ':', 1) = hd then since := rtrim(split_part(p_tag, ':', 2), '+')::bigint; end if;
  if since > cur then since := -1; end if;                                            -- 서버 자료를 새로 만든 경우
  select coalesce(jsonb_agg(x.o), '[]'::jsonb) into outs from (
    select jsonb_build_object('id', t.id, 'kind', t.kind, 'dept', t.dept, 'team', t.team, 'job', t.job, 'data', t.data, 'at', t.at, 'rev', t.rev) as o
      from public.team_items t where t.space = sp and (t.kind = 'co' or (t.dept = m.dept and t.team = any(vs))) and (since < 0 or t.rev > since or bad ? t.id)
    union all                                                                         -- 다른 팀 일정에 지원 나가는 날 (그 줄만, 필요한 칸만)
    select jsonb_build_object('id', t.id, 'kind', t.kind, 'dept', t.dept, 'team', t.team, 'job', '', 'at', t.at, 'rev', t.rev, 'sup', true,
        'data', jsonb_strip_nulls(jsonb_build_object('s', coalesce(g.data ->> 's', t.data ->> 's'), 'sub', t.data -> 'sub', 'pj', t.data -> 'pj', 'type', t.data -> 'type', 'l', t.data -> 'l', 't', t.data -> 't', 'r', t.data -> 'r',
          'plan', t.data -> 'plan', 'act', t.data -> 'act', 'd0', t.data -> 'd0', 'd1', t.data -> 'd1', 'tm', t.data -> 'tm', 'w', t.data -> 'w', 'ln', t.data -> 'ln', 'c', t.data -> 'c', 'x', t.data -> 'x', 'ok', t.data -> 'ok')))
      from public.team_items t left join public.team_items g on g.space = t.space and g.id = t.job
     where t.space = sp and t.dept = m.dept and not t.team = any(vs) and t.kind in ('round', 'ev') and public._team_in(t.data, uid) and (since < 0 or t.rev > since or g.rev > since or bad ? t.id)) x;
  if since >= 0 then
    select coalesce(jsonb_agg(y.id), '[]'::jsonb) into gone from (
      select t.id from public.team_gone t where t.space = sp and t.rev > since
      union select t.id from public.team_items t where t.space = sp and (t.rev > since or bad ? t.id)
      union select k from jsonb_object_keys(bad) k) y
     where y.id not in (select o ->> 'id' from jsonb_array_elements(outs) o);
    return head || jsonb_build_object('todo', todo, 'tag', tg, 'ok', ok, 'bad', bad, 'items', outs, 'part', true, 'gone', gone);
  end if;
  return head || jsonb_build_object('todo', todo, 'tag', tg, 'ok', ok, 'bad', bad, 'items', outs);
end $$;

-- ---------------------------------------------------------------- 내 팀 · 직급 · 허가
-- 한 사람의 자리를 정함 (허가는 부르는 쪽이 이미 확인).  잘못된 값이면 까닭을 글로 돌려줌
create or replace function public._team_bad(p_org text, p_dept text, p_role text, p_team int, p_teams int[]) returns text
language sql stable security definer set search_path = public as $$
  select case when p_dept is null or p_dept not in ('D', 'I', 'S') then '부서를 골라 주세요' when public._team_rank(p_role) = 0 then '직급을 골라 주세요'
    when p_role = 'staff' and (p_team is null or p_team not between 1 and public._team_n(p_org, p_dept)) then '팀을 골라 주세요'
    when p_role = 'lead' and (coalesce(cardinality(p_teams), 0) = 0 or not p_teams <@ array(select generate_series(1, public._team_n(p_org, p_dept)))) then '맡은 팀을 골라 주세요' end
$$;
create or replace function public._team_put(p_id uuid, p_org text, p_dept text, p_role text, p_team int, p_teams int[]) returns void
language sql security definer set search_path = public as $$
  insert into public.team_members (user_id, org, dept, team, lead, role, teams, by_email)
    values (p_id, p_org, p_dept, case when p_role = 'staff' then p_team else 0 end, p_role <> 'staff', p_role, case when p_role = 'lead' then p_teams else '{}' end, public._my_email())
    on conflict (user_id) do update set org = excluded.org, dept = excluded.dept, team = excluded.team, lead = excluded.lead, role = excluded.role, teams = excluded.teams, at = now(), by_email = excluded.by_email;
  delete from public.team_reqs where user_id = p_id;
$$;
-- 내 팀 창이 쓰는 함수 하나.  p_do 를 하고 나서 지금 상태를 돌려줌
--   (없음) 보기만 · set 내 자리 정하기 {role, dept, team, teams} · cancel 요청 거두기 · ok / no 허가 · 거절 {id, at} · give 남의 자리 정하기 {id, role, …} (role 없으면 팀 빼기) · count 부서의 팀 수 {dept, n}
--   결과: {me 내 자리 | null, name, wait 회사 확인 전, n {D, I, S}, req 내 요청 {…, who [허가할 수 있는 사람]}, todo [내가 허가할 것 {id, name, at, from, to}], crew [내가 돌보는 사람 {id, name, …, may}], count 팀 수를 바꿀 수 있는 부서들, done | asked | error}
create or replace function public.team_my(p_do text default null, p_v jsonb default '{}'::jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid(); p public.profiles; m public.team_members; o public.team_members; q public.team_reqs; adm boolean := public._is_admin(); k text; rk int; ko text;
  v_dept text := p_v ->> 'dept'; v_role text := p_v ->> 'role'; v_team int := coalesce((p_v ->> 'team')::int, 0); v_teams int[] := '{}'; v_id uuid := (p_v ->> 'id')::uuid; v_n int := (p_v ->> 'n')::int; t public.profiles;
  out_ jsonb := '{}'::jsonb; bad text;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where profiles.id = uid;
  if not found or p.revoked then return jsonb_build_object('error', '이용할 수 없는 계정입니다'); end if;
  k := case when public._work_ok(p) then public._work_key(p.org_type, p.org) end;
  if k is null and not (adm and p_do = 'give') then return jsonb_build_object('me', null, 'name', p.name, 'wait', true); end if;
  if p_do is not null then
    perform pg_advisory_xact_lock(hashtext('team_my'), hashtext(coalesce(k, '')));
    if jsonb_typeof(p_v -> 'teams') = 'array' then select coalesce(array_agg(distinct e::int order by e::int), '{}') into v_teams from jsonb_array_elements_text(p_v -> 'teams') e; end if;
    if v_role <> 'staff' then v_team := 0; end if; if v_role <> 'lead' then v_teams := '{}'; end if;
  end if;
  m := public._team_of(uid); rk := public._team_rank(m.role);

  if p_do = 'set' then
    bad := public._team_bad(k, v_dept, v_role, v_team, v_teams);
    if bad is null then
      if adm or (m.user_id is null and v_role = 'staff')                                                   -- 처음 정하는 직원
        or (m.role = v_role and m.dept = v_dept and m.team = v_team and v_teams <@ m.teams)                 -- 그대로 · 맡은 팀 줄이기
        or (m.role = v_role and rk >= 4)                                                                    -- 본부장부터 위는 부서만 바꾸는 것
        or (public._team_rank(v_role) < rk and public._team_may(m, v_dept, v_role, v_team)) then            -- 스스로 낮추기
        perform public._team_put(uid, k, v_dept, v_role, v_team, v_teams); out_ := '{"done": true}';
      else
        insert into public.team_reqs (user_id, org, dept, role, team, teams) values (uid, k, v_dept, v_role, v_team, v_teams)
          on conflict (user_id) do update set org = excluded.org, dept = excluded.dept, role = excluded.role, team = excluded.team, teams = excluded.teams, at = clock_timestamp();
        out_ := '{"asked": true}';
      end if;
    end if;
  elsif p_do = 'cancel' then delete from public.team_reqs where user_id = uid; out_ := '{"done": true}';
  elsif p_do in ('ok', 'no') then
    select * into q from public.team_reqs r where r.user_id = v_id and r.org = k for update;
    if q.user_id is null or q.at is distinct from (p_v ->> 'at')::timestamptz then bad := '이미 처리했거나 바뀐 요청입니다';
    elsif v_id = uid and not adm or not (adm or public._team_may(m, q.dept, q.role, q.team)) then bad := '허가할 수 있는 사람이 아닙니다';
    elsif p_do = 'no' then delete from public.team_reqs where user_id = v_id; out_ := '{"done": true}';
    else
      select * into t from public.profiles where profiles.id = v_id;
      if not public._work_ok(t) or public._work_key(t.org_type, t.org) <> k then bad := '우리 회사로 확인된 회원이 아닙니다'; else bad := public._team_bad(k, q.dept, q.role, q.team, q.teams); end if;
      if bad is null then perform public._team_put(v_id, k, q.dept, q.role, q.team, q.teams); out_ := '{"done": true}'; end if;
    end if;
  elsif p_do = 'give' then
    select * into t from public.profiles where profiles.id = v_id;
    ko := case when t.id is not null and public._work_ok(t) then public._work_key(t.org_type, t.org) end; o := public._team_of(v_id);
    if ko is null then bad := '먼저 [회사 확인]을 해 주세요';
    elsif not adm and (ko is distinct from k or v_id = uid or (o.user_id is null and rk < 4) or (o.user_id is not null and not public._team_may(m, o.dept, o.role, o.team))
        or (v_role is null and rk < 4) or (v_role is not null and not public._team_may(m, v_dept, v_role, v_team))) then bad := '이 사람의 자리를 정할 수 없습니다';
    elsif v_role is null then delete from public.team_members where user_id = v_id; delete from public.team_reqs where user_id = v_id; out_ := '{"done": true}';
    else bad := public._team_bad(ko, v_dept, v_role, v_team, v_teams); if bad is null then perform public._team_put(v_id, ko, v_dept, v_role, v_team, v_teams); out_ := '{"done": true}'; end if; end if;
  elsif p_do = 'count' then
    -- 팀장 · 실장은 자기 부서만, 본부장부터 위는 모든 부서.  늘린 팀은 늘린 팀장이 맡고(빈 팀이라 허가가 필요 없음), 줄일 때는 자기 것에서도 뺌
    if not adm and (rk < 2 or (rk < 4 and v_dept is distinct from m.dept)) then bad := '팀장부터 자기 부서의 팀 수를 바꿀 수 있습니다';
    elsif v_dept is null or v_dept not in ('D', 'I', 'S') or v_n is null or v_n not between 1 and 9 then bad := '팀은 1 ~ 9팀까지입니다';
    elsif abs(v_n - public._team_n(k, v_dept)) > 1 then bad := '한 팀씩 바꿀 수 있습니다. 창을 다시 열어 주세요';
    elsif m.role = 'lead' and m.dept = v_dept and m.teams = array[v_n + 1] then bad := '맡은 팀이 이 팀뿐이라 없앨 수 없습니다';
    elsif v_n < public._team_n(k, v_dept) and (exists (select 1 from public.team_members x where x.org = k and not (x.user_id = uid and x.role = 'lead') and x.dept = v_dept and (x.team > v_n or v_n < any(x.teams)))
       or exists (select 1 from public.team_items x where x.space = 'c:' || md5(k) and x.dept = v_dept and x.team > v_n)) then bad := '없애려는 팀에 사람이나 일정이 남아 있습니다';
    else
      if m.role = 'lead' and m.dept = v_dept then
        update public.team_members x set teams = case when v_n > public._team_n(k, v_dept) then x.teams || v_n else array_remove(x.teams, v_n + 1) end where x.user_id = uid;
      end if;
      insert into public.team_counts (org, dept, n) values (k, v_dept, v_n) on conflict (org, dept) do update set n = excluded.n; out_ := '{"done": true}'; end if;
  elsif p_do is not null then raise exception '모르는 명령입니다'; end if;
  if bad is not null then out_ := jsonb_build_object('error', bad); end if;
  if k is null then return out_; end if;

  m := public._team_of(uid); rk := public._team_rank(m.role);
  select * into q from public.team_reqs r where r.user_id = uid and r.org = k;
  return out_ || jsonb_build_object('id', uid, 'name', p.name, 'wait', false, 'n', jsonb_build_object('D', public._team_n(k, 'D'), 'I', public._team_n(k, 'I'), 'S', public._team_n(k, 'S')), 'count', case when adm or rk >= 4 then '["D", "I", "S"]'::jsonb when rk >= 2 then jsonb_build_array(m.dept) else '[]'::jsonb end, 'admin', adm,
    'me', case when m.user_id is not null then jsonb_build_object('dept', m.dept, 'role', m.role, 'team', m.team, 'teams', m.teams) end,
    'req', case when q.user_id is not null then jsonb_build_object('dept', q.dept, 'role', q.role, 'team', q.team, 'teams', q.teams, 'who',
      (select coalesce(jsonb_agg(z.name order by public._team_rank(x.role), z.name), '[]'::jsonb) from public.team_members x join public.profiles z on z.id = x.user_id where x.org = k and x.user_id <> uid and public._team_may(x, q.dept, q.role, q.team) and public._work_ok(z) and public._work_key(z.org_type, z.org) = k)) end,
    'todo', (select coalesce(jsonb_agg(jsonb_build_object('id', r.user_id, 'name', z.name, 'at', r.at, 'to', jsonb_build_object('dept', r.dept, 'role', r.role, 'team', r.team, 'teams', r.teams),
        'from', (select jsonb_build_object('dept', x.dept, 'role', x.role, 'team', x.team, 'teams', x.teams) from public._team_of(r.user_id) x where x.user_id is not null)) order by r.at), '[]'::jsonb)
      from public.team_reqs r join public.profiles z on z.id = r.user_id where r.org = k and r.user_id <> uid and public._work_ok(z) and public._work_key(z.org_type, z.org) = k and (adm or public._team_may(m, r.dept, r.role, r.team))),
    'crew', (select coalesce(jsonb_agg(jsonb_build_object('id', z.id, 'name', z.name, 'dept', x.dept, 'role', x.role, 'team', x.team, 'teams', x.teams) order by x.dept nulls first, public._team_rank(x.role) desc, x.team, z.name), '[]'::jsonb)
      from public.profiles z left join lateral (select * from public._team_of(z.id) y where y.user_id is not null) x on true
      where (adm or rk >= 2) and z.id <> uid and public._work_key(z.org_type, z.org) = k and public._work_ok(z) and (adm or (x.user_id is null and rk >= 4) or public._team_may(m, x.dept, x.role, x.team))));
end $$;

-- ---------------------------------------------------------------- 안전진단 과업(03 의 work_items) 가운데 내가 볼 것
-- 과업을 만든 사람 (담당자를 아직 안 넣은 과업도 만든 사람에게는 보이게). 이 파일을 넣은 뒤에 만든 것부터 적힘
alter table public.work_items add column if not exists by_id uuid;
create or replace function public._work_by() returns trigger
language plpgsql as $$ begin if new.by_id is null and pg_trigger_depth() = 1 then new.by_id := coalesce(new.owner, auth.uid()); end if; return new; end $$;      -- 깊이 2 = 회사 이름을 바꿔 통째로 옮기는 중(_work_org_changed): 옮긴 사람이 만든 것이 되지 않게
drop trigger if exists work_items_by on public.work_items;
create trigger work_items_by before insert on public.work_items for each row execute function public._work_by();
-- PC 안전진단과 어플 현장조사가 목록을 거르는 데 씀 (맞추기 work_sync 는 그대로 회사 전체 — 그래서 거르다가 자료가 지워지는 일이 없음)
--   {tag, all: true} 모두 봄: 본부장부터 위 · 프로그램 관리자 · 아직 팀을 안 정한 사람 · 회사로 확인되지 않은 사람(자기 것뿐)
--   {tag, ids: [과업 번호]} 이것만 봄.  p_tag = 지난번 tag, 그대로면 {same: true}
--   보이는 과업 = 우리 팀(팀장은 맡은 팀, 실장은 부서) 사람이 담당자 · 작업인원이거나 조사한 것 + 내가 만든 것 + 우리 팀 일정이 잡힌 것
--              + 팀장부터는 담당자가 없거나 담당자 이름이 팀을 정한 회원 가운데 없는 것 (배정하게)
create or replace function public.work_see(p_tag text default null) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare uid uuid := auth.uid(); p public.profiles; m public.team_members; ts int[]; sp text; mine text[]; known text[]; ids jsonb; tg text;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where profiles.id = uid;
  m := public._team_of(uid);
  if m.user_id is null or public._is_admin() or public._team_rank(m.role) >= 4 then return jsonb_build_object('tag', 'all', 'all', true); end if;
  ts := public._team_ts(m); sp := 'c:' || md5(m.org);
  select array_agg(z.nm), array_agg(z.nm) filter (where z.id = uid or (z.dept = m.dept and (z.team = any(ts) or m.role = 'chief'))) into known, mine
    from (select x.user_id as id, x.dept, x.team, regexp_replace(coalesce(q.name, ''), '\s', '', 'g') as nm from public.team_members x join public.profiles q on q.id = x.user_id
           where x.org = m.org and public._work_ok(q) and public._work_key(q.org_type, q.org) = m.org) z where z.nm <> '';
  with b as (select w.id, w.parent, w.data from public.work_items w where w.space = sp and w.kind = 'bld' and not w.deleted),
    n as (                                                                              -- 과업마다 사람 이름
      select w.id, e.v from public.work_items w cross join lateral jsonb_array_elements_text(case when jsonb_typeof(w.data -> 'members') = 'array' then w.data -> 'members' else '[]'::jsonb end) e(v) where w.space = sp and w.kind = 'task' and not w.deleted
      union all select b.parent, e.v from b cross join lateral jsonb_array_elements_text(case when jsonb_typeof(b.data -> 'owners') = 'array' then b.data -> 'owners' else '[]'::jsonb end) e(v)
      union all select b.parent, e.v from b join public.work_items a on a.space = sp and a.parent = b.id and a.kind = 'act' and not a.deleted cross join lateral jsonb_array_elements_text(case when jsonb_typeof(a.data -> 'who') = 'array' then a.data -> 'who' else '[]'::jsonb end) e(v)
      union all select b.parent, g.data ->> 'worker' from b join public.work_items g on g.space = sp and g.parent = b.id and g.kind = 'prog' and not g.deleted where coalesce(g.data ->> 'status', '작업전') not in ('작업전', '해당없음')),
    g as (select n.id, array_agg(regexp_replace(n.v, '\s', '', 'g')) as nms from n where n.v is not null group by n.id),
    ev as (select distinct b.parent as id from public.team_items e join b on b.id = e.data ->> 'bid' where e.space = sp and e.kind = 'ev' and ((e.dept = m.dept and e.team = any(ts)) or public._team_in(e.data, uid)))
  select coalesce(jsonb_agg(w.id order by w.id), '[]'::jsonb) into ids from public.work_items w left join g on g.id = w.id
   where w.space = sp and w.kind = 'task' and not w.deleted
     and (coalesce(g.nms && mine, false) or w.by_id = uid or w.id in (select ev.id from ev) or (m.lead and not coalesce(g.nms && known, false)));
  tg := md5(ids::text);
  if tg = p_tag then return jsonb_build_object('same', true, 'tag', tg); end if;
  return jsonb_build_object('tag', tg, 'ids', ids);
end $$;

-- ---------------------------------------------------------------- 관리자: 팀 정하기 (예전 앱의 관리자 화면이 씀. 새 앱은 team_my 의 give)
create or replace function public.admin_teams() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_object_agg(x.user_id, jsonb_build_object('dept', x.dept, 'team', x.team, 'lead', x.lead, 'role', x.role, 'teams', x.teams)) from public.team_members m0 cross join lateral public._team_of(m0.user_id) x where x.user_id is not null), '{}'::jsonb);
end $$;
-- p_dept null = 팀 빼기.  p_team 0 = 팀장
create or replace function public.admin_team_set(p_id uuid, p_dept text, p_team int default 0) returns jsonb
language plpgsql security definer set search_path = public as $$
declare p public.profiles;
begin
  perform public._need_admin();
  if p_dept is null then delete from public.team_members where user_id = p_id; return jsonb_build_object('ok', true); end if;
  select * into p from public.profiles where profiles.id = p_id for update;
  if not found or not public._work_ok(p) then return jsonb_build_object('error', '먼저 [회사 확인]을 해 주세요'); end if;
  if p_dept not in ('D', 'I', 'S') or p_team is null or p_team not between 0 and 9 then return jsonb_build_object('error', '팀이 맞지 않습니다'); end if;
  perform public._team_put(p_id, public._work_key(p.org_type, p.org), p_dept, case when p_team = 0 then 'lead' else 'staff' end, p_team,
    array(select generate_series(1, public._team_n(public._work_key(p.org_type, p.org), p_dept))));
  return jsonb_build_object('ok', true);
end $$;

revoke execute on function public._team_of(uuid), public._team_in(jsonb, uuid), public._team_n(text, text), public._team_rank(text), public._team_ts(public.team_members), public._team_may(public.team_members, text, text, int),
  public._work_by(), public._team_bad(text, text, text, int, int[]), public._team_put(uuid, text, text, text, int, int[]) from public, anon, authenticated;
revoke execute on function public.team_sync(text, jsonb, text, uuid), public.team_my(text, jsonb), public.work_see(text), public.admin_teams(), public.admin_team_set(uuid, text, int) from public, anon;
grant execute on function public.team_sync(text, jsonb, text, uuid), public.team_my(text, jsonb), public.work_see(text), public.admin_teams(), public.admin_team_set(uuid, text, int) to authenticated;
notify pgrst, 'reload schema';
