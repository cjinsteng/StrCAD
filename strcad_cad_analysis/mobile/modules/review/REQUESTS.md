# 부재검토 → 메인 계정에 부탁 (STR API 추가, 공용 파일 수정 등)

<!-- 형식: - [ ] 날짜 · 무엇을 · 왜 -->

- [ ] 2026-12-20 · `STR.saveFile(name, bytes, mime)` 추가 · 부재검토의 [PDF로 저장]이 앱 안(안드로이드 WebView)에서 파일을 저장 · 공유할 방법이 없음. 브라우저에서는 내려받기로 동작하지만 앱에서는 파일이 안 생김.
  - `js/home.js` 의 `STRHOST` 에: `saveFile: (name, bytes, mime) => (현장조사가 쓰는 "CACHE 에 쓰고 Share.share 로 공유" 함수 — js/app.js 988줄 근처 — 를 그대로 호출)`
  - `_shared/host.js` 의 `window.STR` 에: `saveFile: A.saveFile ? (name, bytes, mime) => A.saveFile(name, bytes, mime) : undefined,` (브라우저 개발 모드에서는 없음 → 모듈이 내려받기로 처리)
  - 모듈 쪽은 이미 준비됨: `app.js` `savePdf()` 가 `STR.saveFile` 이 있으면 그것을 쓰고, 없으면 내려받기.
