# 기준확인 — 바뀐 기록 (맨 위가 최신)

## 2026-12-21 — 첫 동작판 (모듈 계정)
- **데이터** `tools/build_data.py` (앱에는 안 들어감): 공공데이터포털 건설기준 3개 파일 → `data/catalog.json`(현행 130개: KDS 14 · 17 · 41, KCS 14 · 41 콘크리트/강구조) · `data/history.json`(125개 기준의 제·개정 연혁, 코드화 이전 판까지) · `data/legacy.json`(과거 기준 49개 목차). 고를 범위는 맨 위 `KEEP_KDS` · `KEEP_KCS` · `LEG_IN` · `LEG_OUT`.
- `js/data.js` (CD): `load()` 데이터 읽기, `editionAt(id, 날짜)` 그때 판, `lookup(날짜)` 허가일로 무리별 판 묶기(`FAMILY`), `legacyFor()` 옛 판 → 과거 기준 목차, `search()` 전체 검색. 분류 · 법령 목록 · 내진평가 목록은 `CATS` · `LAWS` · `EVAL_CODES` · `EVAL_DOCS`.
- `js/db.js` (CDB): IndexedDB `strcad-code` — `kv`(즐겨찾기 fav · 최근 recent · 메모 memo · 허가일 permit), `docs`(가져온 PDF 글 · 조항), `blobs`(PDF 원본).
- `js/pdf.js` (CPDF): 앱 공용 pdf.js(`../../vendor/pdfjs`, 읽기만)로 `importFile()` 쪽별 글 뽑기 · `clauses()` 조항 번호 나누기 · `guess()` 기준 번호/판 연도 찾기 · `render()` 쪽 그리기.
- `js/tables.js` (CTAB): 자주 쓰는 표 `T` (피복두께 · φ 판별 비교 · 하중조합 · 철근 단면적) + 정착 · 이음 · 갈고리 · 압축 정착 계산 `ld()`. **모든 표에 '원문 확인' 표시** — 검수 끝나면 `CHECKED` 에 key 추가.
- `app.js` 화면: `V.home`(검색 · 허가일 카드 `permitCard()` · 분류 카드), `V.cat`(분류별 목록 + 과거 기준), `V.code`(연혁 띠 · 판 내용 · 두 판 비교 · 원문 · 메모 · 즐겨찾기), `V.legacy`(과거 기준 목차), `V.law`(법령 목록 · 국가법령정보센터 연결), `V.eval`(평가요령 · 관련 기준), `V.tables`, `V.favs`, `V.lib`(내 기기 기준 · 기준 받기 목록), `V.doc`(PDF 보기: 쪽 넘기기 · 확대 · 조항 목록 · 원문 안 찾기 · 좌우로 밀기), `V.search`. 이동 `go()` / 뒤로 `back()` (STR.onBack).
- 다른 모듈에서 열기: `index.html#code=KDS 14 20 52` · `#permit=2010-05-01` · `#q=정착` (`fromHash()`).
- `style.css`: 분류 색(`--c-kds` 파랑 · `--c-kcs` 청록 · `--c-law` 주황 · `--c-eval` 보라), 너비 1000 이상 왼쪽 메뉴 / 아래는 아래 탭 6개.

## 2026-12-19 — 뼈대 (메인 계정)
- `index.html` · `app.js` · `style.css`: '준비 중' 화면, [← 홈], 사용자 · 등급 표시
