-- StrCAD 계정 서버: 과업 목록 공유 (PC BDOI Manager ↔ 어플 현장조사 메인) — 회사별
-- 넣는 곳: Supabase › SQL Editor › New query → 전체 붙여넣기 → Run  (01_strcad_account.sql 을 먼저 실행한 서버에)
-- 여러 번 실행해도 됨. v2.101 의 03 을 이미 실행했어도 그대로 한 번 더 Run (저장된 과업은 남음)
--
-- 과업함(space): 'c:…' = 회사 (같은 회사로 확인된 회원끼리) · 회원 번호 = 나만 (개인 · 학생 · 회사 확인 전)
--   회사 이름은 가입자가 직접 적으므로, 이름만 같다고 보여 주지 않고 관리자가 [회사 확인] 한 회원만 회사 과업함을 씀.
--   확인된 회원이 회사를 옮기면(관리자가 승인 · 제안한 것만 바뀜) 새 회사로 이어서 확인 (아래 _work_org_changed). 확인 전 회원은 옮겨도 확인 전
--   회사가 바뀌면 다음에 맞출 때 새 회사 과업함으로 옮겨 감. 예전 회사의 과업은 예전 회사에 남음
-- 도면 · 사진 · 조사 기록(.strsv)은 올라오지 않음.
--   kind: task 과업 · bld 프로젝트(건물) · act 어플 조사 요약(점 수 · 마지막 작업) · prog PC 작업자별 진행률
--   parent: bld → 과업 id, act · prog → 건물 id     at: 고친 때(1970년부터 ms)     rev: 과업함마다 1씩 느는 번호(어디까지 받았나)

create table if not exists public.work_items (
  owner uuid references auth.users (id) on delete cascade,      -- 나만 보는 과업함의 주인 (회사 과업함은 비움 → 탈퇴해도 회사 과업은 남음)
  id text not null,
  kind text not null,
  parent text not null default '',
  data jsonb not null default '{}'::jsonb,
  at bigint not null,
  deleted boolean not null default false,
  rev bigint not null
);
create table if not exists public.work_rev (owner uuid references auth.users (id) on delete cascade, rev bigint not null default 0);
-- v2.101 표(주인마다) → 과업함마다
do $$ begin
  if not exists (select 1 from information_schema.columns where table_schema = 'public' and table_name = 'work_items' and column_name = 'space') then
    alter table public.work_items add column space text;
    alter table public.work_rev add column space text;
    update public.work_items set space = owner::text;
    update public.work_rev set space = owner::text;
    alter table public.work_items drop constraint if exists work_items_pkey;
    alter table public.work_rev drop constraint if exists work_rev_pkey;
    alter table public.work_items alter column owner drop not null, add primary key (space, id);
    alter table public.work_rev alter column owner drop not null, add primary key (space);
    drop index if exists public.work_items_rev, public.work_items_parent;
  end if;
end $$;
create index if not exists work_items_srev on public.work_items (space, rev);
create index if not exists work_items_sparent on public.work_items (space, parent);
-- 관리자가 확인한 회원: org = 확인한 회사 이름(_work_key). 지금 소속과 다르면 확인 안 된 것
create table if not exists public.work_members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  org text not null, at timestamptz not null default now(), by_email text
);
alter table public.work_items enable row level security;
alter table public.work_rev enable row level security;
alter table public.work_members enable row level security;
revoke all on public.work_items, public.work_rev, public.work_members from anon, authenticated;

-- ---------------------------------------------------------------- 어느 과업함인가
-- 회사 이름 → 비교용 (띄어쓰기 · (주) · ㈜ · 주식회사 · 대소문자는 같은 것으로). 회사가 아니면 null
create or replace function public._work_key(p_type text, p_org text) returns text
language sql immutable as $$
  select case when p_type = 'company' then nullif(regexp_replace(lower(coalesce(p_org, '')), '\s|\(주\)|㈜|주식회사', '', 'g'), '') end
$$;
-- 이 회원이 그 회사로 확인됐나 (관리자는 스스로)
create or replace function public._work_ok(p public.profiles) returns boolean
language sql stable security definer set search_path = public as $$
  select public._work_key(p.org_type, p.org) is not null and not p.revoked and (
    p.role = 'admin' or lower(coalesce(p.email, '')) = lower(coalesce(public._cfg('admin_email'), '-'))
    or exists (select 1 from public.work_members m where m.user_id = p.id and m.org = public._work_key(p.org_type, p.org)))
$$;
-- 과업함 하나를 다른 과업함에 합침 (같은 번호는 나중에 고친 쪽)
create or replace function public._work_move(p_from text, p_to text) returns void
language plpgsql security definer set search_path = public as $$
declare cur bigint;
begin
  if p_from = p_to or not exists (select 1 from public.work_items where space = p_from) then return; end if;
  insert into public.work_rev (space) values (p_from), (p_to) on conflict do nothing;
  perform 1 from public.work_rev where space in (p_from, p_to) order by space for update;
  select rev into cur from public.work_rev where space = p_to;
  insert into public.work_items as t (space, id, kind, parent, data, at, deleted, rev)
    select p_to, w.id, w.kind, w.parent, w.data, w.at, w.deleted, cur + row_number() over (order by w.rev) from public.work_items w where w.space = p_from
    on conflict (space, id) do update set kind = excluded.kind, parent = excluded.parent, data = excluded.data, at = excluded.at,
      deleted = excluded.deleted, rev = excluded.rev where excluded.at > t.at;
  update public.work_rev set rev = cur + (select count(*) from public.work_items where space = p_from) where space = p_to;
  delete from public.work_items where space = p_from;
end $$;

-- 소속이 바뀐 때 (가입 뒤에는 관리자가 승인하거나 제안한 것만 바뀜) → 전에 확인된 회원이면 새 회사도 확인한 것으로
create or replace function public._work_org_changed() returns trigger
language plpgsql security definer set search_path = public as $$
declare k0 text := public._work_key(old.org_type, old.org); k1 text := public._work_key(new.org_type, new.org); was boolean := public._work_ok(old); named boolean;
begin
  if k0 is not distinct from k1 then return null; end if;
  named := exists (select 1 from public.org_suggest g where g.user_id = new.id and g.status = 'pending' and g.new_org = new.org);
  if k1 is null or old.joined_at is null or not was then
    delete from public.work_members where user_id = new.id;
  else
    insert into public.work_members (user_id, org, by_email) values (new.id, k1, public._my_email())
      on conflict (user_id) do update set org = excluded.org, at = now(), by_email = excluded.by_email;
    -- 회사 이름만 맞춘 것: 옛 이름을 쓰는 확인된 회원이 더 없으면 옛 이름의 과업도 옮김
    if named and not exists (select 1 from public.profiles p where p.id <> new.id and public._work_key(p.org_type, p.org) = k0 and public._work_ok(p)) then
      perform public._work_move('c:' || md5(k0), 'c:' || md5(k1));
    end if;
  end if;
  return null;
end $$;
drop trigger if exists work_org_changed on public.profiles;
create trigger work_org_changed after update of org, org_type on public.profiles for each row execute function public._work_org_changed();

-- ---------------------------------------------------------------- 맞추기
-- 바꾼 것 올리기 + p_since 뒤에 바뀐 것 받기 (한 번에)
--   p_items: [{id, kind, parent, data, at, deleted, base}]   base = 이 기기가 마지막으로 받은 그 줄의 rev
--   p_space: 이 기기가 알고 있는 과업함 (모르면 ''). 지금 과업함과 다르면 아무것도 하지 않고 {space, moved: true} → 기기가 목록을 바꾼 뒤 다시 부름
--            null = v2.101 앱 · PC → 예전처럼 나만 보는 과업함
--   받아들임: 서버 줄이 그대로이거나(base 같음) 내 것이 더 나중에 고친 것. 아니면 서버 줄을 돌려줌
--   결과: {space, org, wait, rev, more, ok: {id: rev}, items: [...]}
--     org = 회사 이름(회사 과업함일 때) · wait = 회사 확인을 기다리는 중 · more = true 면 rev 부터 이어서 한 번 더
drop function if exists public.work_sync(bigint, jsonb);
create or replace function public.work_sync(p_since bigint default 0, p_items jsonb default '[]'::jsonb, p_space text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid(); p public.profiles; sp text; own uuid; head jsonb; key text;
  cur bigint; since bigint; last bigint; n int; page constant int := 1000;
  it jsonb; r public.work_items; v_id text; v_kind text; v_at bigint; v_del boolean; v_data jsonb;
  nowms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  ok jsonb := '{}'::jsonb; lost text[] := '{}'; outs jsonb; cnt int;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where profiles.id = uid;
  if not found or p.revoked then return jsonb_build_object('error', '이용할 수 없는 계정입니다'); end if;
  if jsonb_typeof(p_items) is distinct from 'array' then raise exception 'p_items'; end if;
  if jsonb_array_length(p_items) > 500 then raise exception '한 번에 500개까지'; end if;
  key := public._work_key(p.org_type, p.org);
  if p_space is not null and public._work_ok(p) then sp := 'c:' || md5(key); own := null; else sp := uid::text; own := uid; end if;
  head := jsonb_build_object('space', sp, 'org', case when own is null then p.org end, 'wait', key is not null and own is not null);
  if p_space is distinct from sp and p_space is not null then
    return head || jsonb_build_object('moved', true, 'rev', 0, 'more', false, 'ok', ok, 'items', '[]'::jsonb);
  end if;
  if own is null then perform public._work_move(uid::text, sp); end if;               -- 확인 전에 혼자 쓰던 과업을 회사로
  insert into public.work_rev (space, owner) values (sp, own) on conflict do nothing;
  select w.rev into cur from public.work_rev w where w.space = sp for update;          -- 같은 과업함은 한 번에 하나씩 (번호 순서 보장)
  since := case when coalesce(p_since, 0) between 0 and cur then coalesce(p_since, 0) else 0 end;
  select count(*) into cnt from public.work_items w where w.space = sp;

  for it in select * from jsonb_array_elements(p_items) loop
    v_id := it ->> 'id'; v_kind := it ->> 'kind'; v_del := coalesce((it ->> 'deleted')::boolean, false);
    v_at := least(coalesce((it ->> 'at')::bigint, 0), nowms);                       -- 시계가 앞선 기기가 늘 이기지 않게
    v_data := case when v_del then '{}'::jsonb else coalesce(it -> 'data', '{}'::jsonb) end;
    if v_id is null or v_id !~ '^[A-Za-z0-9:_-]{2,100}$' or v_kind is null or v_kind not in ('task', 'bld', 'act', 'prog') then raise exception '과업 번호가 맞지 않습니다'; end if;
    if jsonb_typeof(v_data) <> 'object' or length(v_data::text) > 20000 then raise exception '과업 내용이 너무 깁니다'; end if;
    select * into r from public.work_items w where w.space = sp and w.id = v_id;
    if found and r.rev is distinct from (it ->> 'base')::bigint and v_at < r.at then
      lost := lost || v_id; continue;
    end if;
    if not found then
      cnt := cnt + 1;
      if cnt > 20000 then raise exception '과업이 너무 많습니다'; end if;
    end if;
    cur := cur + 1;
    insert into public.work_items (space, owner, id, kind, parent, data, at, deleted, rev)
      values (sp, own, v_id, v_kind, left(coalesce(it ->> 'parent', ''), 100), v_data, v_at, v_del, cur)
      on conflict (space, id) do update set kind = excluded.kind, parent = excluded.parent, data = excluded.data, at = excluded.at, deleted = excluded.deleted, rev = excluded.rev;
    if v_del then delete from public.work_items w where w.space = sp and w.parent = v_id and w.kind in ('act', 'prog'); end if;
    ok := ok || jsonb_build_object(v_id, cur);
  end loop;
  update public.work_rev set rev = cur where work_rev.space = sp;

  select coalesce(jsonb_agg(to_jsonb(x) - 'owner' - 'space' order by x.rev), '[]'::jsonb), max(x.rev), count(*) into outs, last, n
    from (select * from public.work_items w where w.space = sp and w.rev > since and not (ok ? w.id) order by w.rev limit page) x;
  outs := outs || coalesce((select jsonb_agg(to_jsonb(w) - 'owner' - 'space') from public.work_items w where w.space = sp and w.id = any (lost) and w.rev <= since), '[]'::jsonb);
  return head || jsonb_build_object('rev', case when n = page then last else cur end, 'more', n = page, 'ok', ok, 'items', outs);
end $$;

-- ---------------------------------------------------------------- 관리자: 회사 확인
-- 회사 회원마다 확인했나 → {회원 번호: true | false}
create or replace function public.admin_work_members() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_object_agg(p.id, public._work_ok(p)) from public.profiles p where public._work_key(p.org_type, p.org) is not null), '{}'::jsonb);
end $$;
-- 확인 · 확인 취소. p_org = 관리자가 화면에서 본 회사 이름 (그 사이 바뀌었으면 안 함)
create or replace function public.admin_work_member_set(p_id uuid, p_org text, p_ok boolean) returns jsonb
language plpgsql security definer set search_path = public as $$
declare p public.profiles; k text;
begin
  perform public._need_admin();
  select * into p from public.profiles where profiles.id = p_id for update;
  k := public._work_key(p.org_type, p.org);
  if k is null or p.joined_at is null then return jsonb_build_object('error', '회사 소속 회원이 아닙니다'); end if;
  if p_ok then
    if p.org is distinct from p_org then return jsonb_build_object('error', '그 사이 회원의 회사가 바뀌었습니다. 새로고침한 뒤 다시 확인해 주세요'); end if;
    insert into public.work_members (user_id, org, by_email) values (p_id, k, public._my_email())
      on conflict (user_id) do update set org = excluded.org, at = now(), by_email = excluded.by_email;
  else delete from public.work_members where user_id = p_id; end if;
  return jsonb_build_object('ok', true);
end $$;

revoke execute on function public._work_ok(public.profiles), public._work_move(text, text), public._work_org_changed() from public, anon, authenticated;
revoke execute on function public.work_sync(bigint, jsonb, text), public.admin_work_members(), public.admin_work_member_set(uuid, text, boolean) from public, anon;
grant execute on function public.work_sync(bigint, jsonb, text), public.admin_work_members(), public.admin_work_member_set(uuid, text, boolean) to authenticated;
notify pgrst, 'reload schema';
