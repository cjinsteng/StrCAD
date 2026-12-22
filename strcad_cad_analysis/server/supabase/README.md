# StrCAD 계정 서버 (Supabase) — v2.82

| 파일 | 넣는 곳 |
| --- | --- |
| `01_strcad_account.sql` | Supabase › SQL Editor › New query → 붙여넣기 → 맨 위 관리자 이메일 바꾸기 → Run |
| `license/index.ts` | Supabase › Edge Functions › Deploy a new function › Via Editor → 이름 `license` → 붙여넣기 → Deploy. 함수 설정에서 **Verify JWT(Enforce JWT verification) 끄기** (함수가 직접 로그인 확인) |
| `LICENSE_PRIVATE_KEY` (저장소에 없음, 따로 받은 파일) | Edge Functions › Secrets → Name `LICENSE_PRIVATE_KEY`, Value = 파일 안의 한 줄 |

- 표: profiles(회원) · roster(회사 명단) · coupons · coupon_uses · redeem_fails · edit_requests(수정요청, v2.99) · app_config(admin_email · enforce · offline_days)
- 앱은 표를 직접 못 읽고 함수(RPC)로만: app_public · my_status · redeem_coupon · delete_my_account · admin_*
- 이용권(license) = Ed25519 서명, 공개 키는 `mobile/js/account.js` 의 `CFG.licPub`. 개인키는 절대 저장소에 올리지 말 것.
