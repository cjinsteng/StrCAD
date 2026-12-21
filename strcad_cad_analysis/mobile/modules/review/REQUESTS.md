# 부재검토 → 메인 계정에 부탁 (STR API 추가, 공용 파일 수정 등)

<!-- 형식: - [ ] 날짜 · 무엇을 · 왜 -->

- [x] 2026-12-20 · `STR.saveFile(name, bytes, mime)` 추가 · 부재검토의 [PDF로 저장]이 앱 안에서 파일을 내보낼 방법이 없었음.
  - **CJ 님 승인을 받고 부재검토 계정이 `mod/review` 에서 직접 넣음** (메인 계정은 합칠 때 아래 두 곳만 확인해 주세요).
  - `js/home.js` `STRHOST.saveFile(name, bytes, mime)`: 앱이면 `nativeShare()`(CACHE 에 쓰고 공유 창), 브라우저면 내려받기.
  - `modules/_shared/host.js` `STR.saveFile`: `A.saveFile` 이 있을 때만 생김 (옛 앱 · 개발 모드에서는 `undefined` → 모듈이 직접 내려받기).
- [x] 2026-12-20 · `modules/README.md` 의 STR API 설명에 `STR.saveFile` 한 줄 추가 · 다른 모듈(기준확인 · 3D View)도 쓸 수 있게. → **v2.95 메인 반영**
- [x] 2026-12-20 · `sw.js` 의 `CACHE` 이름(지금 `strcad-survey-v86`) 올리기 · 캐시를 먼저 쓰는 방식이라, 이름이 그대로면 앱을 업데이트해도 예전 `js/home.js` · `modules/review/*.js` 가 나올 수 있음. 버전 숫자는 메인 계정 것이라 손대지 않음. → **v2.95 메인 반영**
