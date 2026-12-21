# 3D View → 메인 계정에 부탁 (STR API 추가, 공용 파일 수정 등)

<!-- 형식: - [ ] 날짜 · 무엇을 · 왜 -->
- [x] 2026-12-21 · `STR.openModule(id, data)` — 3D View 에서 고른 부재(단면 b·h · 재료 fck/fy · 배근 · 길이)를 부재검토로 보내 바로 열기. 보내는 값: `app.js sendReview()` 의 `data` (지금은 `localStorage "view3d.lastMember"` 에도 남김) → **v2.95 메인 반영**
- [ ] 2026-12-21 · 안드로이드 WebView 에서 `<input type="file">` 로 `.mgt` 고르기 확인 — 안 되면 `STR.pickFile([".mgt"])` (글 또는 ArrayBuffer 돌려주기). `.mgt` 는 MIME 이 없어 `accept` 를 비워 둠
- [x] 2026-12-21 · (선택) 홈 카드 설명 "도면 · 부재를 3D로 보기" → "MIDAS 모델(MGT) 3D 로 보기" (`js/home.js`) → **v2.95 메인 반영**
