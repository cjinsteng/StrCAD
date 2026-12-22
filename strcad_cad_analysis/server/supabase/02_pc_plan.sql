-- StrCAD 계정 서버: 등급별 PC 프로그램 권한 (PC 관리자 창 › PC 권한)
-- 넣는 곳: Supabase › SQL Editor › New query → 전체 붙여넣기 → Run  (01_strcad_account.sql 을 먼저 실행한 서버에)
-- 여러 번 실행해도 됨. 기존 표 · 함수 · 저장한 설정은 바꾸지 않음.
-- 저장: app_config 의 pc_basic(무료 체험) · pc_pro · pc_expired(체험 끝) = 프로그램 id 의 JSON 목록, ["*"] = 전체

-- 로그인한 사람: 지금 설정 (아직 저장 전이면 null → PC 프로그램의 기본값)
create or replace function public.pc_plan() returns jsonb
language sql stable security definer set search_path = public as $$
  select jsonb_build_object('basic', public._cfg('pc_basic')::jsonb, 'pro', public._cfg('pc_pro')::jsonb, 'expired', public._cfg('pc_expired')::jsonb)
$$;

-- 관리자: 세 등급을 한 번에 저장
create or replace function public.admin_pc_plan_set(p_basic text[], p_pro text[], p_expired text[]) returns jsonb
language plpgsql security definer set search_path = public as $$
declare m text;
begin
  perform public._need_admin();
  if p_basic is null or p_pro is null or p_expired is null then raise exception '세 등급을 모두 보내야 합니다'; end if;
  foreach m in array p_basic || p_pro || p_expired loop
    if m is null or m !~ '^(\*|[a-z0-9_]{1,40})$' then raise exception '프로그램 이름이 맞지 않습니다: %', m; end if;
  end loop;
  insert into public.app_config (k, v) values
    ('pc_basic', to_jsonb(p_basic)::text), ('pc_pro', to_jsonb(p_pro)::text), ('pc_expired', to_jsonb(p_expired)::text)
  on conflict (k) do update set v = excluded.v;
  return public.pc_plan();
end $$;

revoke execute on function public.pc_plan(), public.admin_pc_plan_set(text[], text[], text[]) from public, anon;
grant execute on function public.pc_plan(), public.admin_pc_plan_set(text[], text[], text[]) to authenticated;
notify pgrst, 'reload schema';
