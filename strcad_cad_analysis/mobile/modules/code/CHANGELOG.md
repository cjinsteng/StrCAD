# 기준확인 — 바뀐 기록 (맨 위가 최신)

## 2026-12-22 (5차) — 왼쪽 쪽 미리보기 · 다음/이전 찾기
- **쪽 미리보기** `app.js V.doc()`: 원문 왼쪽 칸에 [쪽 미리보기 | 목차] 탭. 쪽마다 작은 그림을 2줄로 보여 주고 누르면 그 쪽으로 이동, 지금 보는 쪽은 파란 테두리로 따라감(`markThumb()`). PDF 쪽은 보이는 것만 하나씩 작은 그림으로(`tio` IntersectionObserver → jpeg), 글 쪽은 글을 작게 줄여서. 찾은 글자가 있는 쪽은 주황 점.
- **칸 숨기기** `app.js sidePanel()`: 칸 위 [◀ 숨기기] / 도구줄 [☰ 쪽] 으로 숨기기 · 다시 보이기. 넓은 화면은 기억(`KV.sideOff`), 고른 탭도 기억(`KV.sideTab`) — `js/db.js`. 휴대폰은 [☰ 쪽] 이 덮는 창을 엶. API 원문(`V.api()`)도 같은 칸(목차) · 숨기기.
- **찾기 → [▲ 이전 찾기][▼ 다음 찾기]** `app.js findBar()`, `finder()`: 아래 목록 대신, 글자를 치면 지금 보는 쪽부터 첫 곳으로 바로 이동, ▲ ▼ (또는 Enter / Shift+Enter) 로 앞뒤. "3/42 · 5쪽" 처럼 몇 번째 · 어느 쪽인지 표시. 글은 찾은 글자를 노랑, 지금 곳은 주황으로 칠함. PDF 그림 쪽은 그 쪽으로 넘기고 쪽 테두리 깜빡임.
- **새 파일** `js/find.js` (CFIND): `paint()` 찾은 곳 칠하기 · `clear()` · `count()` — 띄어쓰기 · 줄바꿈 무시하고 찾음. `index.html` 에 추가.
- `style.css`: `.c-stabs` `.c-st` `.c-thumbs` `.c-th` `.c-thb` `.c-tht` `.c-find` `.c-fcnt` `mark.c-hit`, `.side-off`.

## 2026-12-21 (4차) — 목차 중복 다시 정리 · 글자 확대/축소 · 사이트에서 원문 보기 · 설계기준 묶음 번호 · 자주 보는 기준
- **목차 중복 다시 정리** `js/kcsc.js normalize()` v2: 번호(라벨)가 (1)(2)… 로 달라도 **제목이 같으면** 한 조항으로 묶음 (`key = 제목`). `NORM = 2` — 예전에 받아 둔 원문도 앱을 열 때 `upgrade()` 가 다시 정리. 목차는 `app.js tocOf()` 가 같은 제목을 한 번만, 들여쓰기는 번호의 점 개수로.
- **글자 확대 · 축소**: 원문 화면(`V.api()`) 위 [가−][가+], 이어 보기(`V.doc()`)의 −/+ 는 글이면 글자 크기 · PDF 면 확대. 크기는 기기에 저장 (`KV.fontScale`, `js/db.js`), 처리 `app.js` 의 `[data-fz]` 클릭.
- **사이트에서 원문 보기**: 국가건설기준센터 뷰어 주소 `js/kcsc.js siteUrl()`. 원문 화면 [사이트 ↗], 기준 화면 원문 칸 [사이트에서 원문 보기 ↗], 연혁 판 카드 [사이트에서 이 판 보기 ↗] (`app.js codified()`, `siteFor()`, `openUrl()`, `[data-site]` 클릭). 인터넷이 될 때만 열림.
- **설계기준 묶음 이름** `V.cat()`: "KDS 14 00 00 구조 설계기준", "KDS 41 00 00 건축 구조기준" 식으로 번호를 앞에, 번호 순 정렬. 묶음은 처음엔 접힘.
- **자주 보는 기준**: 목록 맨 위 [★ 자주 보는 기준] 묶음, 각 줄의 ☆ 를 누르면 여기에 저장 (`codeRow()` 의 `.c-rstar`, `KV.fav`). '즐겨찾기' 이름을 모두 '자주 보는 기준'으로.
- `style.css`: `.c-fz` `.c-rstar` `.c-favgrp` `.c-gid`, 글자 크기 변수 `--fs`.

## 2026-12-21 (3차) — 중복 정리 · 판별 원문 · 조항 과거 이력 · 이어 보기 · 책갈피/형광펜/메모
- **API 원문 중복 정리** `js/kcsc.js normalize()`: 같은 번호 · 제목이 이어진 줄을 한 조항으로 묶고, 본문 안 제목 문단을 뺌 → 본문 · 목차 중복 없어짐. 이미 받은 원문도 앱을 열 때 `upgrade()` 로 정리 (`app.js start()`). `text()` 는 문단마다 줄 바꿈.
- **판(연도)별 원문**: 저장 id 를 `api:<번호>@<판>` 으로 — 새 판을 받아도 예전 판은 남김 (`app.js getApi()`, `apiDocs()`). 응답에 판이 여러 개 오면 판마다 저장 (`fetchCode()`). 연혁 띠의 판에 '원문' 표시, 판을 누르면 [그 판 원문 보기] / 없으면 [그 판 PDF 넣기] (`V.code()`, `verOf()`). 원문 화면 위 판 고르기.
- **조항 과거 이력** `clauseHist()`: 조항 제목 옆 [과거 이력] → 기기에 있는 다른 판(API · PDF)에서 같은 조항(번호 → 제목 순으로 `findItem()`)을 찾아 같음/바뀜 표시, [바뀐 곳] = `V.diff()` 문장 단위 빨강(빠짐)/초록(새로) (`js/diff.js` CDIFF), [그 판 원문].
- **이어 보기** `V.doc()` 새로: 쪽을 위아래로 이어서 스크롤, PDF 가 있으면 보이는 쪽 근처만 그림으로 그림(IntersectionObserver), 지금 쪽 표시 · 확대. 내진평가 앱 안 자료는 [원본 PDF 가져오기] 한 번이면 그 기기에서 쪽 그림으로 (`doc.link`, `pickFor.link`). 내진평가 글의 기호 글꼴(Ÿ 등) 바로잡음 (`tools/build_eval.py`).
- **책갈피 · 형광펜 · 메모** `js/marks.js` (CMARK) 새로: 글을 고르면 아래 줄 [형광펜 · 초록 · 메모 · 책갈피], 조항 제목 옆 🔖, PDF 쪽은 🔖(쪽 책갈피). 칠한 곳을 누르면 메모 고치기 · 지우기. 저장 `KV.marks`. 모아 보기 `V.marks()` (모두 · 책갈피 · 형광펜 · 메모), 홈에 [책갈피 · 메모] 카드 + 최근 4개, 왼쪽 메뉴에도.
- `style.css`: 긴 화면에서 맨 위 줄이 따라오도록 `body { height:auto }` (base.css 의 height:100% 덮어씀).

## 2026-12-21 (2차) — 원문 보기(API) · 설계기준 · 전문시방서 · 내진평가 자료
- **원문 받기** `js/kcsc.js` (CKCSC) 새로: 국가건설기준센터 OpenAPI `fetchCode(id)`(CodeViewer → 조항별 HTML), `fetchList()`(CodeList → 새 개정판 확인), `clean()`(HTML 정리: script · on* 빼기, 상대 주소 → kcsc.re.kr), `call()` 받는 길 = `STR.kcsc` → 기기 인증키 직접. 받은 원문은 IndexedDB `docs` 에 `api:<번호>` 로 저장 → 인터넷 없이 봄.
- `app.js`: `V.api()` 원문 보기(왼쪽 목차 · 본문 · 원문 안 찾기 · 그림 없을 때 안내), `getApi()` 받기, `V.code()` '원문' 칸(원문 보기 / 원문 받기 / 다시 받기 / 새 개정판 표시), `V.lib()` 인증키(기기에만 저장 `KV.kcscKey`) · 기준 목록 새로 받기(`KV.apiList`) · 주요 기준 모두 받기, `getDoc()` · `V.doc()` 앱 안 자료(글만) 보기.
- **'구조기준' → '설계기준'**: KDS 548개 전체 (`V.cat()` 묶음 접기 + 소분류). **시방서**: 표준시방서 KCS + 전문시방서 7종 종류 칩(`CD.TYPES`: 서울 SMCS · LH · 도로공사 EXCS · 수자원 KWCS · KRCCS · KRACS · NHCS).
- 데이터 `tools/build_data.py`: 모든 종류 3,557개 목록, 연혁은 종류별 `data/history-<종류>.json` (KDS · KCS 는 처음에, 나머지는 `CD.loadHist()` 로 열 때).
- **내진성능평가 자료 5개 앱 안에**: `tools/build_eval.py` → `data/eval/*.json` (쪽별 글 + 목차) — 학교시설 내진성능평가 및 보강 매뉴얼(2021) · 내진성능평가 세부지침(건축물) · 세부지침 해설서 · 기존 시설물(건축물) 내진성능평가 예제집(2024) · 내진보강 매뉴얼(2024). `V.eval()` 목록, 전체 검색에도 들어감 (`CD.loadAllEval()`). 검색에서 목차 쪽은 뒤로.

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
