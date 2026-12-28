# StrCAD 계정 서버 (Supabase) — v2.82

| 파일 | 넣는 곳 |
| --- | --- |
| `01_strcad_account.sql` | Supabase › SQL Editor › New query → 붙여넣기 → 맨 위 관리자 이메일 바꾸기 → Run |
| `02_pc_plan.sql` | 01 다음에 SQL Editor 에서 Run (고칠 것 없음, 여러 번 실행해도 됨). 등급별 PC 권한: `pc_plan()` · `admin_pc_plan_set()`, 값은 app_config 의 pc_basic · pc_pro · pc_expired |
| `03_work_share.sql` | 과업 목록 공유 (PC BDOI Manager ↔ 어플). 관리자가 [회사 확인] 한 같은 회사 회원끼리 공유. SQL Editor 에 붙여넣기 → Run. 바꿀 곳 없음, v2.101 의 03 을 넣었어도 한 번 더 Run. 넣기 전에는 PC · 어플이 예전처럼 따로 동작 |
| `04_team.sql` | 일정관리 · 정기점검 (팀별 자료). 01 · 03 다음에 SQL Editor 에서 Run. 바꿀 곳 없음, 여러 번 실행해도 됨. 그다음 앱 관리자 화면 › 회원 › 정보 보기 › [팀] 에서 진단 · 점검 1 · 2팀 · 팀장을 정함. 자기 팀 것만 보내는 일은 서버가 함 (`_team_in` · `team_sync`) |
| `04_notice.sql` | 관리자 수정요청 휴대폰 알림 (v2.124). 01 다음에 SQL Editor 에서 Run. 바꿀 곳 없음 |
| `license/index.ts` | Supabase › Edge Functions › Deploy a new function › Via Editor → 이름 `license` → 붙여넣기 → Deploy. 함수 설정에서 **Verify JWT(Enforce JWT verification) 끄기** (함수가 직접 로그인 확인) |
| `LICENSE_PRIVATE_KEY` (저장소에 없음, 따로 받은 파일) | Edge Functions › Secrets → Name `LICENSE_PRIVATE_KEY`, Value = 파일 안의 한 줄 |

- 표: profiles(회원) · roster(회사 명단) · coupons · coupon_uses · redeem_fails · edit_requests(수정요청, v2.99) · app_config(admin_email · enforce · offline_days)
- 앱은 표를 직접 못 읽고 함수(RPC)로만: app_public · my_status · redeem_coupon · delete_my_account · admin_*
- 이용권(license) = Ed25519 서명, 공개 키는 `mobile/js/account.js` 의 `CFG.licPub`. 개인키는 절대 저장소에 올리지 말 것.
