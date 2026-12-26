-- =====================================================================
-- StrCAD 휴대폰 알림 — 관리자 수정요청을 앱이 꺼져 있어도 알려 줌  (v2.124)
-- Supabase › SQL Editor › New query 에 전체를 붙여넣고 Run. 01 다음에, 바꿀 곳 없음, 여러 번 실행해도 안전.
--
--  · 로그인한 앱이 my_notice_token() 으로 '알림 확인 번호'(기기마다 하나)를 받아 휴대폰에 저장
--  · 앱이 꺼져 있어도 휴대폰이 15분쯤마다 poll_notice(번호) 로 물어봄 → 대기 중인 수정요청이 있으면 알림줄에 표시
--  · 이 번호로는 '대기 중인 요청의 번호 · 항목 이름'만 보임 (이름 · 연락처 · 소속 값은 안 나감). 서버에는 해시만 저장
-- =====================================================================
create table if not exists public.notice_tokens (
  token_hash text primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  dev_id text not null,
  created_at timestamptz not null default now(),
  last_at timestamptz,
  unique (user_id, dev_id)
);
alter table public.notice_tokens enable row level security;
revoke all on public.notice_tokens from anon, authenticated;

create or replace function public._notice_hash(p_token text) returns text
language sql immutable set search_path = public, extensions as $$
  select encode(extensions.digest(coalesce(p_token, ''), 'sha256'), 'hex')
$$;

-- 로그인한 기기: 새 번호 받기 (그 기기의 이전 번호는 못 쓰게 됨)
create or replace function public.my_notice_token(p_dev text) returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare uid uuid := auth.uid(); dv text := left(trim(coalesce(p_dev, '')), 80); tk text;
begin
  if uid is null then raise exception '로그인이 필요합니다'; end if;
  if dv = '' then return jsonb_build_object('error', '기기 번호가 없습니다'); end if;
  if not exists (select 1 from public.profiles where id = uid) then return jsonb_build_object('error', '가입 정보가 없습니다'); end if;
  tk := encode(extensions.gen_random_bytes(32), 'hex');
  delete from public.notice_tokens where dev_id = dv;          -- 이 기기를 전에 쓰던 다른 계정 것도 같이
  insert into public.notice_tokens (token_hash, user_id, dev_id) values (public._notice_hash(tk), uid, dv);
  return jsonb_build_object('token', tk);
end $$;

-- 휴대폰이 주기적으로 물어봄 (로그인 없이 번호로만). ok=false = 없는 번호 → 앱이 확인을 멈춤
create or replace function public.poll_notice(p_token text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid; r record;
begin
  update public.notice_tokens set last_at = now() where token_hash = public._notice_hash(p_token) returning user_id into uid;
  if uid is null then return jsonb_build_object('ok', false); end if;
  select e.id, e.fields into r from public.edit_requests e where e.user_id = uid and e.status = 'pending' order by e.id desc limit 1;
  if not found then return jsonb_build_object('ok', true, 'id', null); end if;
  return jsonb_build_object('ok', true, 'id', r.id, 'fields', to_jsonb(r.fields));
end $$;

-- 로그아웃: 번호 지우기
create or replace function public.drop_notice_token(p_token text) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  delete from public.notice_tokens where token_hash = public._notice_hash(p_token);
  return jsonb_build_object('ok', true);
end $$;

revoke all on function public._notice_hash(text), public.my_notice_token(text), public.poll_notice(text), public.drop_notice_token(text) from public, anon, authenticated;
grant execute on function public.my_notice_token(text) to authenticated;
grant execute on function public.poll_notice(text), public.drop_notice_token(text) to anon, authenticated;
notify pgrst, 'reload schema';
