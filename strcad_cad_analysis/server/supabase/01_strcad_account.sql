-- =====================================================================
-- StrCAD 계정 · 등급(베이직/프로) · 회사 명단 · 쿠폰  (v2.82)
-- Supabase › SQL Editor › New query 에 전체를 붙여넣고 Run.
-- 여러 번 실행해도 안전합니다 (이미 있으면 건너뜀 / 함수는 새로 덮어씀 / 관리자 이메일은 처음 한 번만 들어감).
-- v2.83: 가입 후 무료 체험(trial_days, 기본 14일) → 끝나면 체험 종료(쿠폰 · 회사 명단 · 관리자가 준 프로만 사용)
-- v2.84: 가입 정보(성함 · 생년월일 · 회사 · 휴대폰 · 행사 안내 동의), 관리자 메모, 기기 수 제한(베이직 1 · 프로 2) · 기기 바꾸기 횟수
-- v2.85: 아이디 · 비밀번호 로그인(가입은 구글로), 성함 · 생년월일 · 휴대폰은 변경 요청 → 관리자 승인/거절
-- v2.87: 소속 구분(회사 · 개인 · 학생 + 회사/학교 이름) — 바꿀 때도 변경 요청 → 관리자 승인
-- v2.88: 학생 = 학교 + 학과 따로, 관리자가 비슷한 소속 이름을 하나로 맞추자고 제안 → 사용자가 앱에서 수락/거절

-- v2.99: 회원별 수정요청(관리자 → 회원: 소속 등 확인 · 변경 요청, 회원이 앱에서 수락/직접 고치기/거절)

create schema if not exists extensions;
create extension if not exists pgcrypto with schema extensions;   -- 비밀번호 확인용 (Supabase 에는 이미 있음)
-- =====================================================================

-- ▼▼▼ 관리자 이메일: 아래 'admin@example.com' 을 진의 구글 이메일로 바꾸세요 ▼▼▼
create table if not exists public.app_config (k text primary key, v text);
insert into public.app_config (k, v) values ('admin_email', 'admin@example.com') on conflict (k) do nothing;
-- ▲▲▲ 여기까지만 바꾸면 됩니다 ▲▲▲

insert into public.app_config (k, v) values ('enforce', '0'), ('offline_days', '3'), ('trial_days', '14'),
  ('dev_basic', '1'), ('dev_pro', '2'), ('dev_swaps', '3') on conflict (k) do nothing;

-- ---------------------------------------------------------------- 표
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text,
  name text,
  org text,
  role text not null default 'user',            -- user | admin
  pro_until timestamptz,                         -- 쿠폰 · 관리자가 준 프로 만료일
  revoked boolean not null default false,        -- 관리자가 이용권 중지
  created_at timestamptz not null default now(),
  last_seen timestamptz
);
-- (v2.84) 가입 정보 · 관리자 메모 · 기기 수 (이미 만든 표에도 칸만 더함)
alter table public.profiles
  add column if not exists birth date,
  add column if not exists phone text,                 -- 010-1234-5678 (한 번호 = 한 계정)
  add column if not exists marketing boolean not null default false,   -- 행사 · 이벤트 안내 받기 (선택 동의)
  add column if not exists marketing_at timestamptz,   -- 동의/철회한 때
  add column if not exists joined_at timestamptz,      -- 가입 정보를 넣은 때 (없으면 아직 가입 정보 입력 전)
  add column if not exists memo text,                  -- 관리자 메모 (본인에게는 안 보임)
  add column if not exists dev_limit int;              -- 관리자가 정한 기기 수 (없으면 등급 기본값)
create unique index if not exists profiles_phone_uq on public.profiles (phone) where phone is not null;
-- (v2.85) 로그인 아이디 (영문 소문자 · 숫자 · _ , 한 번 정하면 못 바꿈)
alter table public.profiles add column if not exists login_id text;
create unique index if not exists profiles_login_uq on public.profiles (login_id) where login_id is not null;
create table if not exists public.login_fails (k text not null, at timestamptz not null default now());   -- 비밀번호 틀린 기록 (10분 5번 → 잠깐 막음)
create table if not exists public.change_requests (    -- 성함 · 생년월일 · 휴대폰 변경 요청
  id bigserial primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  new_name text, new_birth date, new_phone text,
  reason text,
  status text not null default 'pending',               -- pending | approved | rejected | canceled
  created_at timestamptz not null default now(),
  decided_at timestamptz, decided_by text, reject_reason text
);
-- (v2.87) 소속 구분: company 회사 · personal 개인 · student 학생 (org = 회사 이름 / 학교 이름 / '개인')
alter table public.profiles add column if not exists org_type text;
alter table public.change_requests add column if not exists new_org_type text, add column if not exists new_org text;
update public.profiles set org_type = case when org = '개인' then 'personal' else 'company' end
 where org_type is null and joined_at is not null;
-- (v2.88) 학생 학과 · 소속 이름 맞추기 제안
alter table public.profiles add column if not exists org_dept text;
alter table public.change_requests add column if not exists new_org_dept text;
create table if not exists public.org_suggest (
  id bigserial primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  org_type text, old_org text, new_org text not null,
  status text not null default 'pending',               -- pending | accepted | rejected | canceled
  created_at timestamptz not null default now(), created_by text,
  decided_at timestamptz
);
alter table public.org_suggest enable row level security;
-- (v2.99) 회원별 수정요청: 관리자가 한 사람에게 '이 정보가 맞나요?' (소속은 바꿀 값까지 제안 가능)
create table if not exists public.edit_requests (
  id bigserial primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  fields text[] not null,                               -- org | name | birth | phone (확인할 항목)
  new_org_type text, new_org text, new_org_dept text,   -- 제안하는 소속 (없으면 회원이 직접 고침)
  msg text,                                             -- 관리자가 적은 말 (회원에게 보임)
  status text not null default 'pending',               -- pending | accepted(수락) | changed(회원이 직접 변경 요청) | rejected(그대로 둠) | canceled
  reply text,                                           -- 회원이 적은 답
  created_at timestamptz not null default now(), created_by text,
  decided_at timestamptz
);
create index if not exists edit_requests_user_ix on public.edit_requests (user_id, id desc);
alter table public.edit_requests enable row level security;
revoke all on public.edit_requests from anon, authenticated;

create table if not exists public.devices (          -- 이 계정으로 쓰는 기기 (탭 · 휴대폰)
  user_id uuid not null references auth.users (id) on delete cascade,
  dev_id text not null,                                -- 기기 번호(앱이 만든 값을 한 번 더 감춘 것)
  label text,                                          -- 예: samsung SM-X710
  first_at timestamptz not null default now(),
  last_at timestamptz not null default now(),
  primary key (user_id, dev_id)
);
create table if not exists public.device_swaps (     -- 다른 기기를 빼고 바꾼 기록 (30일 횟수 제한)
  user_id uuid not null references auth.users (id) on delete cascade,
  at timestamptz not null default now(),
  old_label text
);

create table if not exists public.roster (       -- 회사 명단: 여기 있는(active) 구글 이메일 = 프로(회사)
  email text primary key,
  name text,
  dept text,
  active boolean not null default true,
  added_at timestamptz not null default now(),
  removed_at timestamptz
);
create table if not exists public.coupons (
  code text primary key,
  days int not null check (days > 0),
  max_uses int not null default 1 check (max_uses > 0),
  used int not null default 0,
  expires_at timestamptz,                        -- 등록 마감 (없으면 계속)
  memo text,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create table if not exists public.coupon_uses (
  code text not null references public.coupons (code) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  used_at timestamptz not null default now(),
  primary key (code, user_id)
);
create table if not exists public.redeem_fails (user_id uuid not null, at timestamptz not null default now());

-- 표는 앱에서 직접 못 읽고, 아래 함수로만 (함수가 권한을 확인)
alter table public.app_config enable row level security;
alter table public.profiles enable row level security;
alter table public.roster enable row level security;
alter table public.coupons enable row level security;
alter table public.coupon_uses enable row level security;
alter table public.redeem_fails enable row level security;
alter table public.devices enable row level security;
alter table public.device_swaps enable row level security;
alter table public.login_fails enable row level security;
alter table public.change_requests enable row level security;
revoke all on public.app_config, public.profiles, public.roster, public.coupons, public.coupon_uses, public.redeem_fails from anon, authenticated;

-- ---------------------------------------------------------------- 도우미
create or replace function public._cfg(p_k text) returns text
language sql stable security definer set search_path = public as $$
  select v from public.app_config where k = p_k
$$;

create or replace function public._my_email() returns text
language sql stable as $$
  select lower(coalesce(auth.jwt() ->> 'email', ''))
$$;

create or replace function public._is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select auth.uid() is not null and (
    exists (select 1 from public.profiles p where p.id = auth.uid() and p.role = 'admin')
    or public._my_email() = lower(coalesce(public._cfg('admin_email'), '-'))
  )
$$;

create or replace function public._need_admin() returns void
language plpgsql stable security definer set search_path = public as $$
begin
  if not public._is_admin() then raise exception '관리자만 할 수 있습니다'; end if;
end $$;

-- 한 사람의 상태 (등급 · 출처)
create or replace function public._status_of(p_id uuid) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare
  p public.profiles;
  adm boolean;
  company boolean;
  plan text := 'expired';
  src text := 'trial_end';
  tdays int := coalesce(nullif(public._cfg('trial_days'), '')::int, 14);
  trial_until timestamptz;
  dlim int;
begin
  select * into p from public.profiles where id = p_id;
  if not found then return null; end if;
  trial_until := p.created_at + make_interval(days => tdays);
  adm := p.role = 'admin' or lower(coalesce(p.email, '')) = lower(coalesce(public._cfg('admin_email'), '-'));
  company := exists (select 1 from public.roster r where lower(r.email) = lower(coalesce(p.email, '')) and r.active);
  -- 등급: pro(관리자 · 회사 명단 · 쿠폰) / trial(가입 후 무료 체험 = 베이직) / expired(체험 끝 · 이용 중지)
  if adm then plan := 'pro'; src := 'admin';
  elsif p.revoked then plan := 'expired'; src := 'revoked';
  elsif company then plan := 'pro'; src := 'company';
  elsif p.pro_until is not null and p.pro_until > now() then plan := 'pro'; src := 'coupon';
  elsif trial_until > now() then plan := 'trial'; src := 'trial';
  end if;
  -- (v2.84) 기기 수: 관리자 = 제한 없음(99), 관리자가 정한 값, 아니면 프로 dev_pro · 그 밖(체험 포함) dev_basic
  dlim := case when adm then 99 else coalesce(p.dev_limit, case when plan = 'pro'
            then coalesce(nullif(public._cfg('dev_pro'), '')::int, 2) else coalesce(nullif(public._cfg('dev_basic'), '')::int, 1) end) end;
  return jsonb_build_object(
    'id', p.id, 'email', p.email, 'name', p.name, 'org', p.org, 'org_type', p.org_type, 'org_dept', p.org_dept, 'role', p.role,
    'is_admin', adm, 'company', company, 'plan', plan, 'source', src,
    'pro_until', p.pro_until, 'revoked', p.revoked, 'trial_until', trial_until,
    'created_at', p.created_at, 'last_seen', p.last_seen,
    'birth', p.birth, 'phone', p.phone, 'marketing', p.marketing, 'marketing_at', p.marketing_at, 'joined_at', p.joined_at,
    'profile_ok', p.joined_at is not null, 'dev_limit', dlim, 'dev_limit_set', p.dev_limit,
    'login_id', p.login_id,
    'has_pw', coalesce((select u.encrypted_password from auth.users u where u.id = p.id), '') <> '',
    'change', (select jsonb_build_object('id', c.id, 'status', c.status, 'new_name', c.new_name, 'new_birth', c.new_birth, 'new_phone', c.new_phone,
        'new_org_type', c.new_org_type, 'new_org', c.new_org, 'new_org_dept', c.new_org_dept, 'reason', c.reason, 'reject_reason', c.reject_reason, 'created_at', c.created_at, 'decided_at', c.decided_at)
      from public.change_requests c where c.user_id = p.id and c.status <> 'canceled' order by c.id desc limit 1),
    'org_suggest', (select jsonb_build_object('id', g.id, 'status', g.status, 'old_org', g.old_org, 'new_org', g.new_org, 'created_at', g.created_at, 'decided_at', g.decided_at)
      from public.org_suggest g where g.user_id = p.id and g.status <> 'canceled' order by g.id desc limit 1),
    'edit_request', (select jsonb_build_object('id', e.id, 'status', e.status, 'fields', to_jsonb(e.fields), 'new_org_type', e.new_org_type, 'new_org', e.new_org,
        'new_org_dept', e.new_org_dept, 'msg', e.msg, 'reply', e.reply, 'created_at', e.created_at, 'decided_at', e.decided_at)
      from public.edit_requests e where e.user_id = p.id and e.status <> 'canceled' order by e.id desc limit 1),
    'dev_n', (select count(*) from public.devices d where d.user_id = p.id));
end $$;

-- ---------------------------------------------------------------- 앱 (누구나)
-- 로그인 없이: 프로 잠금 여부 · 오프라인 일수
create or replace function public.app_public() returns jsonb
language sql stable security definer set search_path = public as $$
  select jsonb_build_object('enforce', coalesce(public._cfg('enforce'), '0'), 'offline_days', coalesce(public._cfg('offline_days'), '3'), 'trial_days', coalesce(public._cfg('trial_days'), '14'),
    'dev_basic', coalesce(public._cfg('dev_basic'), '1'), 'dev_pro', coalesce(public._cfg('dev_pro'), '2'), 'dev_swaps', coalesce(public._cfg('dev_swaps'), '3'))
$$;

-- 로그인 후: 내 정보 만들기/고치기 + 상태
create or replace function public.my_status(p_name text default null, p_org text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  em text := public._my_email();
  nm text := nullif(trim(coalesce(p_name, '')), '');
  og text := nullif(trim(coalesce(p_org, '')), '');
  st jsonb;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  -- (v2.85) 가입은 구글로만 (이메일로 직접 만든 계정은 막음 — 구글로 가입한 뒤 만든 비밀번호 로그인은 OK)
  if not (coalesce(auth.jwt() -> 'app_metadata' -> 'providers', '[]'::jsonb) ? 'google')
     and not exists (select 1 from public.profiles where id = uid) then
    raise exception '구글 계정으로 가입해 주세요 (앱 시작 화면 › Google로 가입하기)';
  end if;
  insert into public.profiles (id, email, name, org, last_seen)
  values (uid, em, coalesce(nm, auth.jwt() -> 'user_metadata' ->> 'full_name', auth.jwt() -> 'user_metadata' ->> 'name'), og, now())
  on conflict (id) do update set
    email = excluded.email,
    -- 가입 정보를 넣은 뒤에는 성함 · 소속을 여기서 못 바꿈 (변경 요청 → 관리자 승인)
    name = case when public.profiles.joined_at is null then coalesce(nm, public.profiles.name, excluded.name) else public.profiles.name end,
    org = case when public.profiles.joined_at is null then coalesce(og, public.profiles.org) else public.profiles.org end,
    last_seen = now();
  st := public._status_of(uid);
  return st || jsonb_build_object('enforce', coalesce(public._cfg('enforce'), '0'), 'offline_days', coalesce(public._cfg('offline_days'), '3'), 'trial_days', coalesce(public._cfg('trial_days'), '14'));
end $$;

-- (v2.84) 가입 정보 저장: 성함 · 생년월일 · 회사 · 휴대폰 (필수) + 행사 · 이벤트 안내 (선택)
--   틀리면 {"error": …} 로 돌려줌. 만 14세 미만은 가입 불가, 휴대폰 번호 하나 = 계정 하나.
drop function if exists public.save_profile(text, date, text, text, boolean);
drop function if exists public.save_profile(text, date, text, text, boolean, text);
drop function if exists public.save_profile(text, date, text, text, boolean, text, text);
-- 휴대폰 번호 정리 (010-1234-5678), 틀리면 null
create or replace function public._norm_phone(p text) returns text
language plpgsql immutable as $$
declare ph text := regexp_replace(coalesce(p, ''), '\D', '', 'g');
begin
  if ph !~ '^01[016789][0-9]{7,8}$' then return null; end if;
  return case when length(ph) = 11 then substr(ph, 1, 3) || '-' || substr(ph, 4, 4) || '-' || substr(ph, 8, 4)
              else substr(ph, 1, 3) || '-' || substr(ph, 4, 3) || '-' || substr(ph, 7, 4) end;
end $$;
-- 성함 · 생년월일 확인 (틀리면 오류 문구, 맞으면 null)
create or replace function public._check_person(p_name text, p_birth date) returns text
language plpgsql stable as $$
begin
  if p_name is not null and (length(trim(p_name)) < 2 or length(trim(p_name)) > 30) then return '성함을 2~30자로 넣어 주세요'; end if;
  if p_birth is not null then
    if p_birth < date '1900-01-01' or p_birth > current_date then return '생년월일을 확인해 주세요'; end if;
    if p_birth > (current_date - interval '14 years')::date then return '만 14세 이상만 가입할 수 있습니다'; end if;
  end if;
  return null;
end $$;
-- (v2.87) 소속 확인 → 정리된 이름, 틀리면 오류 문구는 o_err 로 / (v2.88) 학생은 학과(o_dept)도 필수
drop function if exists public._norm_org(text, text);
create or replace function public._norm_org(p_type text, p_org text, p_dept text, out o_org text, out o_dept text, out o_err text)
language plpgsql immutable as $$
declare og text := trim(coalesce(p_org, '')); dp text := trim(coalesce(p_dept, ''));
begin
  if p_type not in ('company', 'personal', 'student') then o_err := '소속(회사 · 개인 · 학생)을 골라 주세요'; return; end if;
  if p_type = 'personal' then o_org := '개인'; return; end if;
  if length(og) < 1 then o_err := case when p_type = 'student' then '학교 이름을 넣어 주세요' else '회사 이름을 넣어 주세요' end; return; end if;
  if length(og) > 60 then o_err := '이름이 너무 깁니다 (60자까지)'; return; end if;
  if p_type = 'student' then
    if length(dp) < 1 then o_err := '학과를 넣어 주세요'; return; end if;
    if length(dp) > 60 then o_err := '학과 이름이 너무 깁니다 (60자까지)'; return; end if;
    o_dept := dp;
  end if;
  o_org := og;
end $$;
-- 아이디 확인 (틀리면 오류 문구)
create or replace function public._check_login(p_login text, p_uid uuid) returns text
language plpgsql stable security definer set search_path = public as $$
begin
  if coalesce(p_login, '') !~ '^[a-z][a-z0-9_]{3,19}$' then return '아이디는 영문 소문자로 시작, 영문 소문자 · 숫자 · _ 4~20자'; end if;
  if exists (select 1 from public.profiles where login_id = p_login and id <> p_uid) then return '이미 쓰는 아이디입니다'; end if;
  return null;
end $$;

-- 처음 가입 정보 저장: 아이디 · 성함 · 생년월일 · 회사 · 휴대폰 (필수) + 행사 · 이벤트 안내 (선택)
--   틀리면 {"error": …}. 만 14세 미만 불가, 휴대폰 번호 하나 = 계정 하나.
--   이미 가입 정보가 있으면 성함 · 생년월일 · 휴대폰은 request_change(변경 요청)로만 바뀜
create or replace function public.save_profile(p_name text, p_birth date, p_phone text, p_org text, p_marketing boolean default false, p_login text default null, p_org_type text default 'company', p_org_dept text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  nm text := trim(coalesce(p_name, ''));
  og text := trim(coalesce(p_org, ''));
  ph text := public._norm_phone(p_phone);
  lg text := lower(trim(coalesce(p_login, '')));
  mk boolean := coalesce(p_marketing, false);
  er text; od text;
  p public.profiles;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  perform public.my_status();
  select * into p from public.profiles where id = uid;
  if p.joined_at is not null then return jsonb_build_object('error', '가입 정보는 내 정보 수정 › 변경 요청으로 바꿀 수 있습니다'); end if;
  if p.login_id is null then
    er := public._check_login(lg, uid); if er is not null then return jsonb_build_object('error', er); end if;
  end if;
  if nm = '' then return jsonb_build_object('error', '성함을 넣어 주세요'); end if;
  if p_birth is null then return jsonb_build_object('error', '생년월일을 넣어 주세요'); end if;
  er := public._check_person(nm, p_birth); if er is not null then return jsonb_build_object('error', er); end if;
  if ph is null then return jsonb_build_object('error', '휴대폰 번호를 확인해 주세요 (예: 010-1234-5678)'); end if;
  select o_org, o_dept, o_err into og, od, er from public._norm_org(p_org_type, p_org, p_org_dept);
  if er is not null then return jsonb_build_object('error', er); end if;
  if exists (select 1 from public.profiles where phone = ph and id <> uid) then
    return jsonb_build_object('error', '이미 다른 계정에 등록된 휴대폰 번호입니다. 관리자에게 문의해 주세요');
  end if;
  update public.profiles set
    login_id = coalesce(login_id, lg),
    name = nm, birth = p_birth, phone = ph, org = og, org_type = p_org_type, org_dept = od,
    marketing_at = case when marketing is distinct from mk then now() else marketing_at end,
    marketing = mk,
    joined_at = now()
  where id = uid;
  return public.my_status();
end $$;

-- (v2.85) 아이디 만들기 (v2.84 이전 가입자 · 아직 없는 사람만, 한 번 정하면 못 바꿈)
create or replace function public.set_login_id(p_login text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid := auth.uid(); lg text := lower(trim(coalesce(p_login, ''))); er text;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  perform public.my_status();
  if exists (select 1 from public.profiles where id = uid and login_id is not null) then return jsonb_build_object('error', '아이디는 바꿀 수 없습니다'); end if;
  er := public._check_login(lg, uid); if er is not null then return jsonb_build_object('error', er); end if;
  update public.profiles set login_id = lg where id = uid;
  return public.my_status();
end $$;

-- (v2.85) 아이디 + 비밀번호 → 로그인할 이메일 (비밀번호가 맞을 때만 알려줌 · 10분에 5번 틀리면 잠깐 막음)
--   앱은 이 이메일 + 비밀번호로 Supabase 로그인(grant_type=password)
create or replace function public.login_lookup(p_login text, p_pw text) returns jsonb
language plpgsql security definer set search_path = public, auth as $$
declare v_k text := lower(trim(coalesce(p_login, ''))); em text; hp text; n int;
begin
  if v_k = '' or coalesce(p_pw, '') = '' then return jsonb_build_object('error', '아이디와 비밀번호를 넣어 주세요'); end if;
  select count(*) into n from public.login_fails where login_fails.k = 'id:' || v_k and at > now() - interval '10 minutes';
  if n >= 5 then return jsonb_build_object('error', '비밀번호를 여러 번 틀렸습니다. 10분 뒤에 다시 해 주세요'); end if;
  select p.email, coalesce(u.encrypted_password, '') into em, hp
    from public.profiles p join auth.users u on u.id = p.id
   where p.login_id = v_k or (position('@' in v_k) > 0 and lower(p.email) = v_k)
   limit 1;
  if em is null or hp = '' or extensions.crypt(p_pw, hp) <> hp then
    insert into public.login_fails (k) values ('id:' || v_k);
    return jsonb_build_object('error', '아이디 또는 비밀번호가 맞지 않습니다');
  end if;
  delete from public.login_fails where login_fails.k = 'id:' || v_k;
  return jsonb_build_object('email', em);
end $$;

-- (v2.85) 내 정보 수정 들어갈 때 비밀번호 확인
create or replace function public.check_my_password(p_pw text) returns jsonb
language plpgsql security definer set search_path = public, auth as $$
declare uid uuid := auth.uid(); hp text; n int;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select count(*) into n from public.login_fails where k = 'uid:' || uid and at > now() - interval '10 minutes';
  if n >= 5 then return jsonb_build_object('error', '비밀번호를 여러 번 틀렸습니다. 10분 뒤에 다시 해 주세요'); end if;
  select coalesce(encrypted_password, '') into hp from auth.users where id = uid;
  if hp = '' then return jsonb_build_object('ok', true, 'no_pw', true); end if;
  if extensions.crypt(coalesce(p_pw, ''), hp) <> hp then
    insert into public.login_fails (k) values ('uid:' || uid);
    return jsonb_build_object('error', '비밀번호가 맞지 않습니다');
  end if;
  delete from public.login_fails where k = 'uid:' || uid;
  return jsonb_build_object('ok', true);
end $$;

-- (v2.85) 바로 바뀌는 정보: 회사 · 행사 안내 동의
create or replace function public.update_my_info(p_org text default null, p_marketing boolean default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid := auth.uid();
begin
  -- (v2.87) 소속(회사 이름)은 변경 요청으로만 — p_org 는 옛 앱 호환용으로 받기만 하고 무시
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  update public.profiles set
    marketing_at = case when p_marketing is not null and marketing is distinct from p_marketing then now() else marketing_at end,
    marketing = coalesce(p_marketing, marketing)
  where id = uid;
  return public.my_status();
end $$;

-- (v2.85) 성함 · 생년월일 · 휴대폰 · (v2.87) 소속 변경 요청 (관리자가 승인해야 바뀜, 대기 중인 요청은 새 요청으로 바뀜)
drop function if exists public.request_change(text, date, text, text);
drop function if exists public.request_change(text, date, text, text, text, text);
create or replace function public.request_change(p_name text default null, p_birth date default null, p_phone text default null, p_reason text default null,
  p_org_type text default null, p_org text default null, p_org_dept text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid(); p public.profiles;
  nm text := nullif(trim(coalesce(p_name, '')), '');
  bd date := p_birth;
  ph text := null; er text;
  ot text := null; og text := null; od text := null;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into p from public.profiles where id = uid;
  if not found or p.joined_at is null then return jsonb_build_object('error', '가입 정보를 먼저 넣어 주세요'); end if;
  if p_org_type is not null then
    select o_org, o_dept, o_err into og, od, er from public._norm_org(p_org_type, p_org, p_org_dept);
    if er is not null then return jsonb_build_object('error', er); end if;
    ot := p_org_type;
    if ot = coalesce(p.org_type, '') and og = coalesce(p.org, '') and coalesce(od, '') = coalesce(p.org_dept, '') then ot := null; og := null; od := null; end if;
  end if;
  if nullif(trim(coalesce(p_phone, '')), '') is not null then
    ph := public._norm_phone(p_phone);
    if ph is null then return jsonb_build_object('error', '휴대폰 번호를 확인해 주세요 (예: 010-1234-5678)'); end if;
  end if;
  if nm = p.name then nm := null; end if;
  if bd = p.birth then bd := null; end if;
  if ph = p.phone then ph := null; end if;
  if nm is null and bd is null and ph is null and ot is null then return jsonb_build_object('error', '바뀐 내용이 없습니다'); end if;
  er := public._check_person(nm, bd); if er is not null then return jsonb_build_object('error', er); end if;
  if ph is not null and exists (select 1 from public.profiles where phone = ph and id <> uid) then
    return jsonb_build_object('error', '이미 다른 계정에 등록된 휴대폰 번호입니다. 관리자에게 문의해 주세요');
  end if;
  update public.change_requests set status = 'canceled', decided_at = now() where user_id = uid and status = 'pending';
  insert into public.change_requests (user_id, new_name, new_birth, new_phone, new_org_type, new_org, new_org_dept, reason) values (uid, nm, bd, ph, ot, og, od, left(nullif(trim(coalesce(p_reason, '')), ''), 200));
  -- (v2.99) 관리자 수정요청을 받고 그 항목을 직접 고쳤으면 '직접 고침' 으로
  update public.edit_requests set status = 'changed', decided_at = now()
   where user_id = uid and status = 'pending' and fields && array_remove(array[
     case when ot is not null then 'org' end, case when nm is not null then 'name' end,
     case when bd is not null then 'birth' end, case when ph is not null then 'phone' end], null);
  return public.my_status();
end $$;
create or replace function public.cancel_change() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception '로그인이 필요합니다'; end if;
  update public.change_requests set status = 'canceled', decided_at = now() where user_id = auth.uid() and status = 'pending';
  return public.my_status();
end $$;

-- (v2.84) 기기: 30일 안에 남은 '기기 바꾸기' 횟수
create or replace function public._swaps_left(p_id uuid) returns int
language sql stable security definer set search_path = public as $$
  select case when (public._status_of(p_id) ->> 'is_admin')::boolean then 99
    else greatest(0, coalesce(nullif(public._cfg('dev_swaps'), '')::int, 3)
      - (select count(*) from public.device_swaps where user_id = p_id and at > now() - interval '30 days')::int) end
$$;
create or replace function public._dev_list(p_id uuid) returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object('dev_id', dev_id, 'label', label, 'first_at', first_at, 'last_at', last_at) order by last_at desc), '[]'::jsonb)
  from public.devices where user_id = p_id
$$;

-- 이 기기로 써도 되나 (license 함수가 부름). 기기 수 안이면 등록 · 최근 사용 시각 갱신.
--   이미 등록된 기기 = 최근에 쓴 순서로 '기기 수' 안에 들면 OK (등급이 내려가 기기 수가 줄면 오래 안 쓴 기기부터 막힘)
--   잠금(enforce)이 꺼져 있으면 기록만 하고 막지 않음
create or replace function public.claim_device(p_dev text, p_label text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  dv text := left(trim(coalesce(p_dev, '')), 80);
  enf boolean := coalesce(public._cfg('enforce'), '0') = '1';
  lim int; n int; ok boolean; st jsonb;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  if dv = '' then
    if enf then return jsonb_build_object('ok', false, 'code', 'old_app', 'error', '앱을 최신 버전으로 업데이트해 주세요'); end if;
    return jsonb_build_object('ok', true);
  end if;
  st := public._status_of(uid);
  lim := (st ->> 'dev_limit')::int;
  -- 체험 끝 · 정지 = 어차피 뷰어 → 기기 수로 막지 않음 (기록만)
  if st ->> 'plan' not in ('pro', 'trial') then enf := false; end if;
  if exists (select 1 from public.devices where user_id = uid and dev_id = dv) then
    ok := dv in (select dev_id from public.devices where user_id = uid order by last_at desc limit lim);
  else
    select count(*) into n from public.devices where user_id = uid;
    ok := n < lim;
  end if;
  if ok or not enf then
    insert into public.devices (user_id, dev_id, label) values (uid, dv, left(p_label, 60))
    on conflict (user_id, dev_id) do update set last_at = now(), label = coalesce(excluded.label, public.devices.label);
    return jsonb_build_object('ok', true, 'limit', lim);
  end if;
  return jsonb_build_object('ok', false, 'code', 'device_limit', 'limit', lim, 'swaps_left', public._swaps_left(uid), 'devices', public._dev_list(uid),
    'error', format('이 계정은 기기 %s대까지 쓸 수 있습니다', lim));
end $$;

-- 다른 기기를 빼고 이 기기로 (30일에 dev_swaps 번까지) — 빠진 기기는 다음에 인터넷에 연결될 때 잠김
create or replace function public.replace_device(p_old text, p_dev text, p_label text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid := auth.uid(); ol text;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  if p_old is null or p_old = coalesce(p_dev, '') then return jsonb_build_object('error', '뺄 기기를 고르세요'); end if;
  select label into ol from public.devices where user_id = uid and dev_id = p_old;
  if found then
    if public._swaps_left(uid) <= 0 then
      return jsonb_build_object('error', format('30일 동안 기기 바꾸기를 %s번 다 했습니다. 관리자에게 문의해 주세요', coalesce(public._cfg('dev_swaps'), '3')));
    end if;
    delete from public.devices where user_id = uid and dev_id = p_old;
    insert into public.device_swaps (user_id, old_label) values (uid, ol);
  end if;
  if coalesce(p_dev, '') = '' then return jsonb_build_object('ok', true); end if;
  return public.claim_device(p_dev, p_label);
end $$;

-- 로그아웃 = 이 기기 자리 비움 (바꾸기 횟수 안 셈)
create or replace function public.release_device(p_dev text) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception '로그인이 필요합니다'; end if;
  delete from public.devices where user_id = auth.uid() and dev_id = p_dev;
  return jsonb_build_object('ok', true);
end $$;

-- 내 기기 목록
create or replace function public.my_devices() returns jsonb
language plpgsql stable security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception '로그인이 필요합니다'; end if;
  return jsonb_build_object('devices', public._dev_list(auth.uid()), 'limit', (public._status_of(auth.uid()) ->> 'dev_limit')::int, 'swaps_left', public._swaps_left(auth.uid()));
end $$;

-- 쿠폰 등록 (틀린 코드는 오류 대신 {"error": …} 로 돌려줌 — 틀린 횟수 기록이 남도록)
create or replace function public.redeem_coupon(p_code text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  c public.coupons;
  code_n text := upper(regexp_replace(coalesce(p_code, ''), '\s', '', 'g'));
  fails int;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select count(*) into fails from public.redeem_fails where user_id = uid and at > now() - interval '10 minutes';
  if fails >= 5 then return jsonb_build_object('error', '쿠폰을 여러 번 틀렸습니다. 10분 뒤에 다시 해 주세요'); end if;
  select * into c from public.coupons where code = code_n for update;
  if not found or not c.active then
    insert into public.redeem_fails (user_id) values (uid);
    return jsonb_build_object('error', '없는 쿠폰이거나 사용할 수 없는 쿠폰입니다');
  end if;
  if c.expires_at is not null and c.expires_at < now() then return jsonb_build_object('error', '등록 기간이 끝난 쿠폰입니다'); end if;
  if c.used >= c.max_uses then return jsonb_build_object('error', '사용 인원이 다 찬 쿠폰입니다'); end if;
  if exists (select 1 from public.coupon_uses where code = code_n and user_id = uid) then return jsonb_build_object('error', '이미 등록한 쿠폰입니다'); end if;
  perform public.my_status();
  insert into public.coupon_uses (code, user_id) values (code_n, uid);
  update public.coupons set used = used + 1 where code = code_n;
  update public.profiles
     set pro_until = greatest(coalesce(pro_until, now()), now()) + make_interval(days => c.days),
         revoked = false
   where id = uid;
  return public.my_status() || jsonb_build_object('added_days', c.days);
end $$;

-- 회원 탈퇴 (내 계정과 기록 삭제)
create or replace function public.delete_my_account() returns jsonb
language plpgsql security definer set search_path = public, auth as $$
declare uid uuid := auth.uid();
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  delete from public.coupon_uses where user_id = uid;
  delete from public.redeem_fails where user_id = uid;
  delete from public.devices where user_id = uid;
  delete from public.device_swaps where user_id = uid;
  delete from public.change_requests where user_id = uid;
  delete from public.org_suggest where user_id = uid;
  delete from public.edit_requests where user_id = uid;
  delete from public.profiles where id = uid;
  delete from auth.users where id = uid;
  return jsonb_build_object('deleted', true);
end $$;

-- ---------------------------------------------------------------- 관리자
create or replace function public.admin_users(p_q text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_agg(public._status_of(p.id) || jsonb_build_object(
      'memo', p.memo,
      -- 같은 성함 + 생년월일인데 다른 구글 계정 수 (여러 계정으로 체험 반복 의심)
      'dup', (select count(*) from public.profiles x where x.id <> p.id and x.birth = p.birth and x.name = p.name))
    order by p.last_seen desc nulls last)
    from public.profiles p
    where p_q is null or p_q = '' or p.email ilike '%' || p_q || '%' or p.name ilike '%' || p_q || '%' or p.org ilike '%' || p_q || '%'
       or replace(coalesce(p.phone, ''), '-', '') like '%' || replace(p_q, '-', '') || '%' or p.login_id ilike '%' || p_q || '%'), '[]'::jsonb);
end $$;

-- (v2.85) 변경 요청 목록 (대기 중 전부 + 최근 처리 30개) · 승인/거절
create or replace function public.admin_changes() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_agg(x order by (x ->> 'status') <> 'pending', (x ->> 'id')::bigint desc) from (
    select jsonb_build_object('id', c.id, 'user_id', c.user_id, 'status', c.status, 'reason', c.reason, 'reject_reason', c.reject_reason,
      'created_at', c.created_at, 'decided_at', c.decided_at, 'decided_by', c.decided_by,
      'new_name', c.new_name, 'new_birth', c.new_birth, 'new_phone', c.new_phone, 'new_org_type', c.new_org_type, 'new_org', c.new_org, 'new_org_dept', c.new_org_dept,
      'name', p.name, 'birth', p.birth, 'phone', p.phone, 'email', p.email, 'login_id', p.login_id, 'org', p.org, 'org_type', p.org_type, 'org_dept', p.org_dept) as x
    from public.change_requests c left join public.profiles p on p.id = c.user_id
    where c.status = 'pending' or c.id in (select id from public.change_requests where status in ('approved', 'rejected') order by id desc limit 30)) t), '[]'::jsonb);
end $$;
create or replace function public.admin_change_decide(p_id bigint, p_ok boolean, p_reason text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare c public.change_requests;
begin
  perform public._need_admin();
  select * into c from public.change_requests where id = p_id for update;
  if not found or c.status <> 'pending' then return jsonb_build_object('error', '이미 처리했거나 취소된 요청입니다'); end if;
  if p_ok then
    if c.new_phone is not null and exists (select 1 from public.profiles where phone = c.new_phone and id <> c.user_id) then
      return jsonb_build_object('error', '그 휴대폰 번호는 이미 다른 계정에 있습니다 — 거절하세요');
    end if;
    update public.profiles set name = coalesce(c.new_name, name), birth = coalesce(c.new_birth, birth), phone = coalesce(c.new_phone, phone),
      org_type = coalesce(c.new_org_type, org_type), org = case when c.new_org_type is not null then c.new_org else org end,
      org_dept = case when c.new_org_type is not null then c.new_org_dept else org_dept end where id = c.user_id;
    -- 소속이 바뀌면 대기 중인 '소속 이름 맞추기' 제안은 취소
    if c.new_org_type is not null then update public.org_suggest set status = 'canceled', decided_at = now() where user_id = c.user_id and status = 'pending'; end if;
    update public.change_requests set status = 'approved', decided_at = now(), decided_by = public._my_email() where id = p_id;
  else
    update public.change_requests set status = 'rejected', decided_at = now(), decided_by = public._my_email(),
      reject_reason = left(nullif(trim(coalesce(p_reason, '')), ''), 200) where id = p_id;
  end if;
  return jsonb_build_object('ok', true);
end $$;

-- (v2.88) 소속 이름 맞추기: 관리자가 고른 회원들에게 '이 이름이 맞나요?' 제안 (이미 같은 이름이면 건너뜀)
create or replace function public.admin_org_suggest(p_ids uuid[], p_org text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare og text := trim(coalesce(p_org, '')); n int := 0; r record;
begin
  perform public._need_admin();
  if length(og) < 1 or length(og) > 60 then return jsonb_build_object('error', '맞출 이름을 넣어 주세요 (60자까지)'); end if;
  for r in select id, org, org_type from public.profiles where id = any(p_ids) and org_type in ('company', 'student') and org is distinct from og loop
    update public.org_suggest set status = 'canceled', decided_at = now() where user_id = r.id and status = 'pending';
    insert into public.org_suggest (user_id, org_type, old_org, new_org, created_by) values (r.id, r.org_type, r.org, og, public._my_email());
    n := n + 1;
  end loop;
  return jsonb_build_object('ok', true, 'sent', n);
end $$;
create or replace function public.admin_org_suggest_cancel(p_id uuid) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  update public.org_suggest set status = 'canceled', decided_at = now() where user_id = p_id and status = 'pending';
  return jsonb_build_object('ok', true);
end $$;
-- 사용자: 제안 수락(소속 이름 바뀜) / 거절(그대로)
create or replace function public.answer_org_suggest(p_id bigint, p_ok boolean) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid := auth.uid(); g public.org_suggest; p public.profiles;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into g from public.org_suggest where id = p_id and user_id = uid for update;
  if not found or g.status <> 'pending' then return public.my_status(); end if;
  select * into p from public.profiles where id = uid;
  if p_ok and p.org_type is not distinct from g.org_type then
    update public.profiles set org = g.new_org where id = uid;
    update public.org_suggest set status = 'accepted', decided_at = now() where id = p_id;
  elsif p_ok then
    update public.org_suggest set status = 'canceled', decided_at = now() where id = p_id;     -- 그 사이 소속 구분이 바뀜
  else
    update public.org_suggest set status = 'rejected', decided_at = now() where id = p_id;
  end if;
  return public.my_status();
end $$;

-- (v2.99) 회원별 수정요청 보내기 (대기 중인 이전 요청은 새 요청으로 바뀜). p_org_type 이 있으면 소속을 그 값으로 제안
create or replace function public.admin_edit_request(p_id uuid, p_fields text[], p_msg text default null,
  p_org_type text default null, p_org text default null, p_org_dept text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare p public.profiles; og text; od text; er text; ot text := null;
begin
  perform public._need_admin();
  if coalesce(cardinality(p_fields), 0) = 0 or not p_fields <@ array['org', 'name', 'birth', 'phone'] then
    return jsonb_build_object('error', '수정요청할 항목을 골라 주세요'); end if;
  select * into p from public.profiles where id = p_id;
  if not found then return jsonb_build_object('error', '없는 회원입니다'); end if;
  if p.joined_at is null then return jsonb_build_object('error', '아직 가입 정보를 넣지 않은 회원입니다'); end if;
  if p_org_type is not null and 'org' = any(p_fields) then
    select o_org, o_dept, o_err into og, od, er from public._norm_org(p_org_type, p_org, p_org_dept);
    if er is not null then return jsonb_build_object('error', er); end if;
    if p_org_type = coalesce(p.org_type, '') and og = coalesce(p.org, '') and coalesce(od, '') = coalesce(p.org_dept, '') then
      return jsonb_build_object('error', '지금 소속과 같습니다'); end if;
    ot := p_org_type;
  end if;
  update public.edit_requests set status = 'canceled', decided_at = now() where user_id = p_id and status = 'pending';
  update public.org_suggest set status = 'canceled', decided_at = now() where user_id = p_id and status = 'pending';
  insert into public.edit_requests (user_id, fields, new_org_type, new_org, new_org_dept, msg, created_by)
  values (p_id, p_fields, ot, og, od, left(nullif(trim(coalesce(p_msg, '')), ''), 300), public._my_email());
  return jsonb_build_object('ok', true);
end $$;
create or replace function public.admin_edit_request_cancel(p_id uuid) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  update public.edit_requests set status = 'canceled', decided_at = now() where user_id = p_id and status = 'pending';
  return jsonb_build_object('ok', true);
end $$;
-- 회원: 수정요청에 답하기. 수락 = 제안한 소속으로 바뀜 (제안 값이 없는 요청은 request_change 로 직접 고침) / 거절 = 그대로
create or replace function public.answer_edit_request(p_id bigint, p_ok boolean, p_reply text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid := auth.uid(); e public.edit_requests;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  select * into e from public.edit_requests where id = p_id and user_id = uid for update;
  if not found or e.status <> 'pending' then return public.my_status(); end if;
  if p_ok and e.new_org_type is null then return jsonb_build_object('error', '내 정보 수정에서 직접 고쳐 주세요'); end if;
  if p_ok then
    update public.profiles set org_type = e.new_org_type, org = e.new_org, org_dept = e.new_org_dept where id = uid;
  end if;
  update public.edit_requests set status = case when p_ok then 'accepted' else 'rejected' end, decided_at = now(),
    reply = left(nullif(trim(coalesce(p_reply, '')), ''), 200) where id = p_id;
  return public.my_status();
end $$;

-- (v2.84) 회원 기기 목록 · 빼기
create or replace function public.admin_user_devices(p_id uuid) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return jsonb_build_object('devices', public._dev_list(p_id), 'limit', (public._status_of(p_id) ->> 'dev_limit')::int,
    'swaps_left', public._swaps_left(p_id),
    'swaps', coalesce((select jsonb_agg(jsonb_build_object('at', at, 'old_label', old_label) order by at desc) from public.device_swaps where user_id = p_id and at > now() - interval '30 days'), '[]'::jsonb));
end $$;
create or replace function public.admin_device_del(p_id uuid, p_dev text) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  delete from public.devices where user_id = p_id and dev_id = p_dev;
  return public.admin_user_devices(p_id);
end $$;

-- 회원 고치기: 프로 만료일 · 이용 중지 · 관리자 지정 · (v2.84) 메모 · 기기 수 · 바꾸기 횟수 초기화 (null = 그대로)
drop function if exists public.admin_set_user(uuid, timestamptz, boolean, boolean, text);
create or replace function public.admin_set_user(p_id uuid, p_pro_until timestamptz default null, p_clear_pro boolean default false,
  p_revoked boolean default null, p_role text default null, p_memo text default null, p_dev_limit int default null,
  p_reset_swaps boolean default false) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  update public.profiles set
    pro_until = case when p_clear_pro then null when p_pro_until is not null then p_pro_until else pro_until end,
    revoked = coalesce(p_revoked, revoked),
    role = case when p_role in ('user', 'admin') then p_role else role end,
    memo = case when p_memo is null then memo else nullif(trim(p_memo), '') end,
    dev_limit = case when p_dev_limit is null then dev_limit when p_dev_limit < 1 then null else least(p_dev_limit, 20) end   -- 0 = 등급 기본값
  where id = p_id;
  if p_reset_swaps then delete from public.device_swaps where user_id = p_id; end if;
  return public._status_of(p_id);
end $$;

create or replace function public.admin_roster() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_agg(jsonb_build_object('email', r.email, 'name', r.name, 'dept', r.dept, 'active', r.active,
      'added_at', r.added_at, 'removed_at', r.removed_at,
      'joined', exists (select 1 from public.profiles p where lower(p.email) = lower(r.email)))
    order by r.active desc, r.dept nulls last, r.name) from public.roster r), '[]'::jsonb);
end $$;

-- 회사 명단 추가 · 고치기 · 해제 (p_active=false = 퇴사 처리)
create or replace function public.admin_roster_set(p_email text, p_name text default null, p_dept text default null, p_active boolean default true) returns jsonb
language plpgsql security definer set search_path = public as $$
declare em text := lower(trim(coalesce(p_email, '')));
begin
  perform public._need_admin();
  if em !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' then raise exception '이메일 형식이 아닙니다: %', p_email; end if;
  insert into public.roster (email, name, dept, active, removed_at)
  values (em, nullif(trim(coalesce(p_name, '')), ''), nullif(trim(coalesce(p_dept, '')), ''), p_active, case when p_active then null else now() end)
  on conflict (email) do update set
    name = coalesce(nullif(trim(coalesce(p_name, '')), ''), public.roster.name),
    dept = coalesce(nullif(trim(coalesce(p_dept, '')), ''), public.roster.dept),
    active = p_active,
    removed_at = case when p_active then null else now() end;
  return public.admin_roster();
end $$;

create or replace function public.admin_coupons() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  return coalesce((select jsonb_agg(jsonb_build_object('code', c.code, 'days', c.days, 'max_uses', c.max_uses, 'used', c.used,
      'expires_at', c.expires_at, 'memo', c.memo, 'active', c.active, 'created_at', c.created_at,
      'users', coalesce((select jsonb_agg(jsonb_build_object('email', p.email, 'name', p.name, 'at', u.used_at) order by u.used_at desc)
                          from public.coupon_uses u left join public.profiles p on p.id = u.user_id where u.code = c.code), '[]'::jsonb))
    order by c.created_at desc) from public.coupons c), '[]'::jsonb);
end $$;

-- 쿠폰 만들기: STR-XXXX-XXXX (헷갈리는 글자 0 O 1 I 뺌)
create or replace function public.admin_coupon_create(p_days int, p_max_uses int default 1, p_expires_at timestamptz default null,
  p_memo text default null, p_code text default null) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  abc text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  cd text;
  i int;
begin
  perform public._need_admin();
  if coalesce(p_days, 0) <= 0 then raise exception '기간(일)을 넣으세요'; end if;
  cd := upper(regexp_replace(coalesce(p_code, ''), '\s', '', 'g'));
  if cd = '' then
    loop
      cd := 'STR-';
      for i in 1..8 loop
        cd := cd || substr(abc, 1 + floor(random() * length(abc))::int, 1);
        if i = 4 then cd := cd || '-'; end if;
      end loop;
      exit when not exists (select 1 from public.coupons where code = cd);
    end loop;
  elsif exists (select 1 from public.coupons where code = cd) then
    raise exception '이미 있는 쿠폰 코드입니다: %', cd;
  end if;
  insert into public.coupons (code, days, max_uses, expires_at, memo) values (cd, p_days, greatest(1, coalesce(p_max_uses, 1)), p_expires_at, p_memo);
  return jsonb_build_object('code', cd);
end $$;

create or replace function public.admin_coupon_set(p_code text, p_active boolean) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  update public.coupons set active = p_active where code = upper(p_code);
  return public.admin_coupons();
end $$;

-- 설정: enforce (잠금 '1'/'0' — 체험 종료 잠금 + 프로 기능 잠금), offline_days (오프라인 이용권 일수), trial_days (무료 체험 일수)
create or replace function public.admin_config_set(p_k text, p_v text) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform public._need_admin();
  if p_k not in ('enforce', 'offline_days', 'trial_days', 'dev_basic', 'dev_pro', 'dev_swaps') then raise exception '바꿀 수 없는 설정: %', p_k; end if;
  if p_k in ('dev_basic', 'dev_pro') and (p_v !~ '^\d+$' or p_v::int < 1 or p_v::int > 10) then raise exception '기기 수는 1~10'; end if;
  if p_k = 'dev_swaps' and (p_v !~ '^\d+$' or p_v::int > 30) then raise exception '바꾸기 횟수는 0~30'; end if;
  if p_k = 'offline_days' and (p_v !~ '^\d+$' or p_v::int < 1 or p_v::int > 30) then raise exception '오프라인 일수는 1~30'; end if;
  if p_k = 'trial_days' and (p_v !~ '^\d+$' or p_v::int > 365) then raise exception '무료 체험 일수는 0~365'; end if;
  insert into public.app_config (k, v) values (p_k, p_v) on conflict (k) do update set v = excluded.v;
  return public.app_public();
end $$;

-- ---------------------------------------------------------------- 권한
revoke all on function public._cfg(text), public._is_admin(), public._need_admin(), public._status_of(uuid),
  public._swaps_left(uuid), public._dev_list(uuid), public._check_login(text, uuid) from public, anon, authenticated;
grant execute on function public.login_lookup(text, text) to anon, authenticated;
revoke execute on function public.my_status(text, text), public.redeem_coupon(text), public.delete_my_account(),
  public.save_profile(text, date, text, text, boolean, text, text, text), public.set_login_id(text), public.check_my_password(text), public.update_my_info(text, boolean), public.request_change(text, date, text, text, text, text, text), public.admin_org_suggest(uuid[], text), public.admin_org_suggest_cancel(uuid), public.answer_org_suggest(bigint, boolean), public.admin_edit_request(uuid, text[], text, text, text, text), public.admin_edit_request_cancel(uuid), public.answer_edit_request(bigint, boolean, text), public.cancel_change(), public.admin_changes(), public.admin_change_decide(bigint, boolean, text), public.claim_device(text, text), public.replace_device(text, text, text),
  public.release_device(text), public.my_devices(),
  public.admin_users(text), public.admin_set_user(uuid, timestamptz, boolean, boolean, text, text, int, boolean), public.admin_roster(),
  public.admin_roster_set(text, text, text, boolean), public.admin_coupons(), public.admin_coupon_create(int, int, timestamptz, text, text),
  public.admin_coupon_set(text, boolean), public.admin_config_set(text, text),
  public.admin_user_devices(uuid), public.admin_device_del(uuid, text) from public, anon;
grant execute on function public.app_public() to anon, authenticated;
grant execute on function public.my_status(text, text), public.redeem_coupon(text), public.delete_my_account(),
  public.save_profile(text, date, text, text, boolean, text, text, text), public.set_login_id(text), public.check_my_password(text), public.update_my_info(text, boolean), public.request_change(text, date, text, text, text, text, text), public.admin_org_suggest(uuid[], text), public.admin_org_suggest_cancel(uuid), public.answer_org_suggest(bigint, boolean), public.admin_edit_request(uuid, text[], text, text, text, text), public.admin_edit_request_cancel(uuid), public.answer_edit_request(bigint, boolean, text), public.cancel_change(), public.admin_changes(), public.admin_change_decide(bigint, boolean, text), public.claim_device(text, text), public.replace_device(text, text, text),
  public.release_device(text), public.my_devices(),
  public.admin_users(text), public.admin_set_user(uuid, timestamptz, boolean, boolean, text, text, int, boolean), public.admin_roster(),
  public.admin_roster_set(text, text, text, boolean), public.admin_coupons(), public.admin_coupon_create(int, int, timestamptz, text, text),
  public.admin_coupon_set(text, boolean), public.admin_config_set(text, text),
  public.admin_user_devices(uuid), public.admin_device_del(uuid, text) to authenticated;
