# 기준확인 → 메인 계정에 부탁 (STR API 추가, 공용 파일 수정 등)

<!-- 형식: - [ ] 날짜 · 무엇을 · 왜 -->
- [ ] 2026-12-21 (2차) · **`STR.kcsc(path)` → JSON — 국가건설기준센터 OpenAPI 서버 경유** · 원문 받기(`js/kcsc.js call()`). 인증키는 공개 저장소에 넣을 수 없으므로 **Supabase Secrets 에 `KCSC_KEY`** 로 두고 Edge Function 이 `https://kcsc.re.kr/OpenApi/{path}?key=…` 를 대신 불러 돌려주면 됨 (path 예: `CodeViewer/KDS/142052`, `CodeList`). 로그인한 사용자만. 이게 생기면 기기에 키를 넣을 필요가 없어짐. 그 전까지는 [내 기기 기준 › 인증키] 에 각자 넣어 직접 받음 (WebView 에서 CORS 가 막히면 실패할 수 있음 — CapacitorHttp 로 우회 필요).
- [ ] 2026-12-21 · **`STR.download(url, name)` → ArrayBuffer** (안드로이드는 CapacitorHttp) · [기준 받기] 버튼에서 국가건설기준센터 PDF 를 바로 받기 위해. WebView `fetch` 는 CORS 로 막힘. 지금은 `typeof STR.download === "function"` 일 때만 쓰고, 없으면 "PDF 가져오기" 안내 (`app.js` 의 `data-dl` 처리).
- [ ] 2026-12-21 · **파일 고르기 확인**: 안드로이드 WebView 에서 `<input type="file" accept=".pdf">` 가 열리는지 (`index.html #pick`). 안 되면 `STR.pickFile([".pdf"])` → `File`.
- [ ] 2026-12-21 · **조사 파일 허가일**: 현장조사 `meta` 에 `permit_date`(허가일) · `start_date`(착공일) 칸 (값 `YYYY-MM-DD`). 있으면 기준확인이 그때 기준을 자동으로 찾음 (`app.js permitFromSurvey()`).
- [x] 2026-12-21 · **모듈끼리 열기**: `STR.openModule("code", "#code=KDS 14 20 52")` — 부재검토 계산 과정의 조항을 누르면 기준확인 그 기준으로. 기준확인 쪽은 `index.html#code=…` · `#permit=YYYY-MM-DD` · `#q=단어` 를 이미 받음. → **v2.95 메인 반영**
- [x] 2026-12-21 · **바깥 링크 열기**: 건축법령 화면의 국가법령정보센터 링크(`target=_blank`)가 앱 밖 브라우저로 열리게 (Capacitor Browser / `STR.openUrl`). → **v2.95 메인 반영** (`STR.openUrl`, `target=_blank` 링크는 자동)
- [x] 2026-12-21 · **sw.js 캐시**: `modules/code/data/*.json`(약 480 KB) · `modules/code/js/*.js` 를 오프라인 캐시 목록에 넣기 (현장 인터넷 없음). → **v2.95 메인 반영**

## (2026-12-22) sw.js 미리 캐시 목록에 새 파일 하나 → **v2.101 메인 반영**
- 무엇: `sw.js` 의 `MODS` 목록에 `"modules/code/js/find.js"` 추가.
- 왜: 5차에서 원문 찾기(다음 · 이전 찾기)를 `js/find.js` 로 따로 뺐음. 웹(https)으로 처음 열 때 인터넷이 없으면 이 파일만 빠질 수 있음. (안드로이드 앱은 파일이 앱 안에 있어 상관없음)
