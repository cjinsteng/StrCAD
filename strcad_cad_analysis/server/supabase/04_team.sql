-- StrCAD 계정 서버: 팀 · 일정관리 · 정기점검
-- 넣는 곳: Supabase › SQL Editor › New query → 전체 붙여넣기 → Run  (01 · 03 을 먼저 실행한 서버에). 여러 번 실행해도 됨 (저장된 것은 남음)
--
-- 누가 무엇을 보나 (앱 화면이 아니라 여기서 막음)
--   팀 = 부서(D 진단 · I 정기점검 · S 설계) + 1 · 2팀. 관리자가 [회사 확인] 한 회원에게 관리자가 정함 (앱 › 관리자 › 회원 › 정보 보기 › 팀)
--   직원 = 자기 팀 것만 보고 고침 · 팀장 = 자기 부서의 1 · 2팀 모두. 다른 부서 것은 아무도 못 봄
--   다른 팀 일정에 이름이 들어간 직원은 그 일정 한 줄만 봄 (sup = true: 금액 · 보고서 내용은 빠짐)
--   보고서 승인 · 용역 지우기 · 용역의 팀 바꾸기는 팀장만
-- 줄 종류(kind): job 용역 · round 회차(점검 1번) · claim 기성 청구 · ev 그 밖의 일정(진단 현장 · 휴가 · 교육 · 회의)
--   round · claim 의 팀은 늘 용역(job)의 팀을 따름.  team 0 = 부서 전체(회의)

create table if not exists public.team_members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  org text not null,                                             -- 정할 때의 회사(_work_key). 회사가 바뀌면 팀도 없어진 것으로 봄
  dept text not null check (dept in ('D', 'I', 'S')),
  team smallint not null check (team between 0 and 2),           -- 팀장 = 0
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
create or replace function public.team_sync(p_tag text default null, p_items jsonb default '[]'::jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid(); p public.profiles; m public.team_members; sp text; cur bigint; head jsonb; ppl jsonb; tg text; hd text; since bigint := -1; gone jsonb;
  it jsonb; r public.team_items; j public.team_items; v_id text; v_kind text; v_dept text; v_team int; v_job text; v_data jsonb; v_at bigint; v_del boolean; why text; cnt int;
  nowms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  ok jsonb := '{}'::jsonb; bad jsonb := '{}'::jsonb; outs jsonb;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where profiles.id = uid;
  if not found or p.revoked then return jsonb_build_object('error', '이용할 수 없는 계정입니다'); end if;
  m := public._team_of(uid);
  if m.user_id is null then return jsonb_build_object('me', null, 'wait', public._work_key(p.org_type, p.org) is not null and not public._work_ok(p)); end if;
  if jsonb_typeof(p_items) is distinct from 'array' or jsonb_array_length(p_items) > 300 then raise exception '한 번에 300개까지'; end if;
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
    if v_id is null or v_id !~ '^[A-Za-z0-9_-]{4,60}$' or v_kind is null or v_kind not in ('job', 'round', 'claim', 'ev') then raise exception '번호가 맞지 않습니다'; end if;
    if jsonb_typeof(v_data) <> 'object' or length(v_data::text) > 20000 then raise exception '내용이 너무 깁니다'; end if;
    why := null; v_dept := m.dept; v_team := case when m.lead then coalesce((it ->> 'team')::int, -1) else m.team end;
    select * into r from public.team_items t where t.space = sp and t.id = v_id;
    if r.id is not null and (r.dept <> m.dept or r.kind <> v_kind or not (m.lead or r.team = m.team)) then
      why := '다른 팀 것은 고칠 수 없습니다';
    elsif r.id is null and (v_del or it ->> 'base' is not null) then
      if v_del then ok := ok || jsonb_build_object(v_id, 0); continue; end if;
      why := '다른 사람이 이미 지웠습니다';
    elsif r.id is not null and r.rev is distinct from (it ->> 'base')::bigint and v_at < r.at then
      why := '다른 사람이 더 나중에 고쳤습니다';
    elsif v_kind in ('round', 'claim') then
      select * into j from public.team_items t where t.space = sp and t.id = coalesce(r.job, v_job) and t.kind = 'job';
      if j.id is null then why := '용역을 찾을 수 없습니다';
      elsif j.dept <> m.dept or not (m.lead or j.team = m.team) then why := '다른 팀 것은 고칠 수 없습니다'; end if;
      v_job := j.id; v_team := j.team;
    elsif v_kind = 'job' then
      v_job := '';
      if m.dept <> 'I' then why := '정기점검팀만 할 수 있습니다';
      elsif v_del and not m.lead then why := '용역은 팀장만 지울 수 있습니다';
      elsif v_team not in (1, 2) then why := '팀을 골라 주세요'; end if;
    else
      v_job := '';
      if v_team not between 0 and 2 then why := '팀을 골라 주세요'; end if;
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

  -- 이름 목록: 직원 = 자기 팀 + 팀장, 팀장 = 부서 전체
  select coalesce(jsonb_agg(jsonb_build_object('id', x.user_id, 'name', coalesce(q.name, ''), 'team', x.team, 'lead', x.lead) order by x.lead desc, x.team, q.name), '[]'::jsonb) into ppl
    from public.team_members x join public.profiles q on q.id = x.user_id
   where x.org = m.org and x.dept = m.dept and (m.lead or x.lead or x.team = m.team) and public._work_ok(q) and public._work_key(q.org_type, q.org) = m.org;
  head := jsonb_build_object('me', jsonb_build_object('id', uid, 'name', coalesce(p.name, ''), 'dept', m.dept, 'team', m.team, 'lead', m.lead), 'org', p.org, 'people', ppl);
  hd := md5(head::text); tg := hd || ':' || cur;
  if tg = rtrim(p_tag, '+') and jsonb_array_length(p_items) = 0 then return jsonb_build_object('same', true, 'me', head -> 'me', 'tag', tg); end if;
  if p_tag ~ '^[0-9a-f]{32}:[0-9]{1,18}[+]$' and split_part(p_tag, ':', 1) = hd then since := rtrim(split_part(p_tag, ':', 2), '+')::bigint; end if;
  if since > cur then since := -1; end if;                                            -- 서버 자료를 새로 만든 경우
  select coalesce(jsonb_agg(x.o), '[]'::jsonb) into outs from (
    select jsonb_build_object('id', t.id, 'kind', t.kind, 'dept', t.dept, 'team', t.team, 'job', t.job, 'data', t.data, 'at', t.at, 'rev', t.rev) as o
      from public.team_items t where t.space = sp and t.dept = m.dept and (m.lead or t.team in (0, m.team)) and (since < 0 or t.rev > since or bad ? t.id)
    union all                                                                         -- 다른 팀 일정에 지원 나가는 날 (그 줄만, 필요한 칸만)
    select jsonb_build_object('id', t.id, 'kind', t.kind, 'dept', t.dept, 'team', t.team, 'job', '', 'at', t.at, 'rev', t.rev, 'sup', true,
        'data', jsonb_strip_nulls(jsonb_build_object('s', coalesce(g.data ->> 's', t.data ->> 's'), 'sub', t.data -> 'sub', 'type', t.data -> 'type', 'l', t.data -> 'l', 't', t.data -> 't', 'r', t.data -> 'r',
          'plan', t.data -> 'plan', 'act', t.data -> 'act', 'd0', t.data -> 'd0', 'd1', t.data -> 'd1', 'tm', t.data -> 'tm', 'w', t.data -> 'w', 'ln', t.data -> 'ln', 'c', t.data -> 'c', 'x', t.data -> 'x', 'ok', t.data -> 'ok')))
      from public.team_items t left join public.team_items g on g.space = t.space and g.id = t.job
     where t.space = sp and t.dept = m.dept and not m.lead and t.team not in (0, m.team) and t.kind in ('round', 'ev') and public._team_in(t.data, uid) and (since < 0 or t.rev > since or g.rev > since or bad ? t.id)) x;
  if since >= 0 then
    select coalesce(jsonb_agg(y.id), '[]'::jsonb) into gone from (
      select t.id from public.team_gone t where t.space = sp and t.rev > since
      union select t.id from public.team_items t where t.space = sp and (t.rev > since or bad ? t.id)
      union select k from jsonb_object_keys(bad) k) y
     where y.id not in (select o ->> 'id' from jsonb_array_elements(outs) o);
    return head || jsonb_build_object('tag', tg, 'ok', ok, 'bad', bad, 'items', outs, 'part', true, 'gone', gone);
  end if;
  return head || jsonb_build_object('tag', tg, 'ok', ok, 'bad', bad, 'items', outs);
end $$;

-- ---------------------------------------------------------------- 관리자: 팀 정하기
create or replace function public.admin_teams() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_object_agg(x.user_id, jsonb_build_object('dept', x.dept, 'team', x.team, 'lead', x.lead)) from public.team_members m0 cross join lateral public._team_of(m0.user_id) x where x.user_id is not null), '{}'::jsonb);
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
  if p_dept not in ('D', 'I', 'S') or p_team is null or p_team not between 0 and 2 then return jsonb_build_object('error', '팀이 맞지 않습니다'); end if;
  insert into public.team_members (user_id, org, dept, team, lead, by_email) values (p_id, public._work_key(p.org_type, p.org), p_dept, p_team, p_team = 0, public._my_email())
    on conflict (user_id) do update set org = excluded.org, dept = excluded.dept, team = excluded.team, lead = excluded.lead, at = now(), by_email = excluded.by_email;
  return jsonb_build_object('ok', true);
end $$;

revoke execute on function public._team_of(uuid), public._team_in(jsonb, uuid) from public, anon, authenticated;
revoke execute on function public.team_sync(text, jsonb), public.admin_teams(), public.admin_team_set(uuid, text, int) from public, anon;
grant execute on function public.team_sync(text, jsonb), public.admin_teams(), public.admin_team_set(uuid, text, int) to authenticated;
notify pgrst, 'reload schema';
