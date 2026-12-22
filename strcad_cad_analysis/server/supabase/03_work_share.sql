-- StrCAD 계정 서버: 과업 목록 공유 (PC BDOI Manager ↔ 어플 현장조사 메인)
-- 넣는 곳: Supabase › SQL Editor › New query → 전체 붙여넣기 → Run  (01_strcad_account.sql 을 먼저 실행한 서버에)
-- 여러 번 실행해도 됨. 기존 표 · 함수 · 저장한 과업은 바꾸지 않음.
-- 같은 계정으로 로그인한 PC · 휴대폰 · 탭끼리만 보임. 도면 · 사진 · 조사 기록(.strsv)은 올라오지 않음.
--   kind: task 과업 · bld 프로젝트(건물) · act 어플 조사 요약(점 수 · 마지막 작업) · prog PC 작업자별 진행률
--   parent: bld → 과업 id, act · prog → 건물 id     at: 고친 때(1970년부터 ms)     rev: 계정마다 1씩 느는 번호(어디까지 받았나)

create table if not exists public.work_items (
  owner uuid not null references auth.users (id) on delete cascade,
  id text not null,
  kind text not null,
  parent text not null default '',
  data jsonb not null default '{}'::jsonb,
  at bigint not null,
  deleted boolean not null default false,
  rev bigint not null,
  primary key (owner, id)
);
create index if not exists work_items_rev on public.work_items (owner, rev);
create index if not exists work_items_parent on public.work_items (owner, parent);
create table if not exists public.work_rev (owner uuid primary key references auth.users (id) on delete cascade, rev bigint not null default 0);
alter table public.work_items enable row level security;
alter table public.work_rev enable row level security;
revoke all on public.work_items, public.work_rev from anon, authenticated;

-- 바꾼 것 올리기 + p_since 뒤에 바뀐 것 받기 (한 번에)
--   p_items: [{id, kind, parent, data, at, deleted, base}]   base = 이 기기가 마지막으로 받은 그 줄의 rev
--   받아들임: 서버 줄이 그대로이거나(base 같음) 내 것이 더 나중에 고친 것. 아니면 서버 줄을 돌려줌
--   결과: {rev, more, ok: {id: rev}, items: [...]}   more = true 면 rev 부터 이어서 한 번 더
create or replace function public.work_sync(p_since bigint default 0, p_items jsonb default '[]'::jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  cur bigint; since bigint; last bigint; n int; page constant int := 1000;
  it jsonb; r public.work_items; v_id text; v_kind text; v_at bigint; v_del boolean; v_data jsonb;
  nowms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  ok jsonb := '{}'::jsonb; lost text[] := '{}'; outs jsonb; cnt int;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  if not exists (select 1 from public.profiles p where p.id = uid and not p.revoked) then return jsonb_build_object('error', '이용할 수 없는 계정입니다'); end if;
  if jsonb_typeof(p_items) is distinct from 'array' then raise exception 'p_items'; end if;
  if jsonb_array_length(p_items) > 500 then raise exception '한 번에 500개까지'; end if;
  insert into public.work_rev (owner) values (uid) on conflict do nothing;
  select w.rev into cur from public.work_rev w where w.owner = uid for update;      -- 같은 계정은 한 번에 하나씩 (번호 순서 보장)
  since := case when coalesce(p_since, 0) between 0 and cur then coalesce(p_since, 0) else 0 end;
  select count(*) into cnt from public.work_items w where w.owner = uid;

  for it in select * from jsonb_array_elements(p_items) loop
    v_id := it ->> 'id'; v_kind := it ->> 'kind'; v_del := coalesce((it ->> 'deleted')::boolean, false);
    v_at := least(coalesce((it ->> 'at')::bigint, 0), nowms);                       -- 시계가 앞선 기기가 늘 이기지 않게
    v_data := case when v_del then '{}'::jsonb else coalesce(it -> 'data', '{}'::jsonb) end;
    if v_id is null or v_id !~ '^[A-Za-z0-9:_-]{2,100}$' or v_kind is null or v_kind not in ('task', 'bld', 'act', 'prog') then raise exception '과업 번호가 맞지 않습니다'; end if;
    if jsonb_typeof(v_data) <> 'object' or length(v_data::text) > 20000 then raise exception '과업 내용이 너무 깁니다'; end if;
    select * into r from public.work_items w where w.owner = uid and w.id = v_id;
    if found and r.rev is distinct from (it ->> 'base')::bigint and v_at < r.at then
      lost := lost || v_id; continue;
    end if;
    if not found then
      cnt := cnt + 1;
      if cnt > 20000 then raise exception '과업이 너무 많습니다'; end if;
    end if;
    cur := cur + 1;
    insert into public.work_items (owner, id, kind, parent, data, at, deleted, rev)
      values (uid, v_id, v_kind, left(coalesce(it ->> 'parent', ''), 100), v_data, v_at, v_del, cur)
      on conflict (owner, id) do update set kind = excluded.kind, parent = excluded.parent, data = excluded.data, at = excluded.at, deleted = excluded.deleted, rev = excluded.rev;
    if v_del then delete from public.work_items w where w.owner = uid and w.parent = v_id and w.kind in ('act', 'prog'); end if;
    ok := ok || jsonb_build_object(v_id, cur);
  end loop;
  update public.work_rev set rev = cur where owner = uid;

  select coalesce(jsonb_agg(to_jsonb(x) - 'owner' order by x.rev), '[]'::jsonb), max(x.rev), count(*) into outs, last, n
    from (select * from public.work_items w where w.owner = uid and w.rev > since and not (ok ? w.id) order by w.rev limit page) x;
  outs := outs || coalesce((select jsonb_agg(to_jsonb(w) - 'owner') from public.work_items w where w.owner = uid and w.id = any (lost) and w.rev <= since), '[]'::jsonb);
  return jsonb_build_object('rev', case when n = page then last else cur end, 'more', n = page, 'ok', ok, 'items', outs);
end $$;

revoke execute on function public.work_sync(bigint, jsonb) from public, anon;
grant execute on function public.work_sync(bigint, jsonb) to authenticated;
notify pgrst, 'reload schema';
