# 기준확인 모듈 (`modules/code/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/code` · 빌드 도구 없음 · STR API).

## 목표 (처음 안 — 진과 맞춰 가며 고치기)
현장에서 **인터넷 없이** 구조 기준 조항을 찾고 확인.
- KDS 41 (건축물) · KDS 14 (콘크리트) 조항 목록 · 검색 (조항 번호, 단어), 즐겨찾기
- 자주 쓰는 표 · 값 바로 보기: 피복두께, 정착 · 이음 길이, 하중조합, 철근 간격, 내진 관련 계수 등
- 간단 계산기 (정착길이 ld 등) — 조항 번호 같이 표시
- 데이터: Claude 프로젝트에 올린 KDS PDF 에서 글을 뽑아 `code/data/*.json` 으로 넣기 (용량 주의 — 필요한 장 · 절 위주, 원문 출처 표시)
- 저장은 IndexedDB `strcad-code` (즐겨찾기 · 최근 본 조항)

## 현장조사 데이터 쓰기 (선택)
`STR.survey()` 로 열린 조사 파일이 있는지 보고, `STR.query("SELECT ...")` 로 읽기:
- `sheets(id, name, origin, extents, members, grid, ...)` — 도면. `members` = 도면에서 인식한 부재 JSON 배열 (k = 종류 c 기둥 · b 보 …, n = 부재 이름, 치수 b/h/w/d, 길이 L …) · `grid` = 축선
- `surveys(uid, sheet_id, deleted, rec)` — 검측점. `rec` = JSON (purpose 용도, name 부재명, fields 입력값, x/y 위치 …)
- `meta(key, value)` — 프로젝트 정보
정확한 모양은 `mobile/js/app.js` 에서 `members` · `rec.fields` 를 쓰는 곳을 찾아 확인.

## 파일
- `index.html` — 화면 뼈대 (맨 위 [← 홈] 유지)
- `app.js` — 동작
- `style.css` — 이 모듈 모양 (공용: `../_shared/base.css`)
- `CHANGELOG.md` — 바뀐 기록 (파일 · 함수 이름까지)
- `REQUESTS.md` — 메인 계정에 부탁할 것
