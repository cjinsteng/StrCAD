# 3D View 모듈 (`modules/view3d/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/view3d` · 빌드 도구 없음 · STR API).

## 목표 (처음 안 — 진과 맞춰 가며 고치기)
도면 · 조사 정보를 **3D 로 돌려 보기** (탭 · 휴대폰 터치: 한 손가락 회전, 두 손가락 확대 · 이동).
- 현장조사 조사 파일의 층(도면) · 축선 · 부재(기둥 · 보)로 간단한 골조 3D 만들기 (`STR.query`)
- 층 높이는 직접 넣기 (기본 3.0 m), 층 켜고 끄기, 부재 눌러 이름 · 치수 · 검측 기록 보기
- 검측점 위치 표시 (용도별 색: 균열 빨강 · 장비 파랑 …)
- 라이브러리: three.js 를 `view3d/vendor/` 에 파일로 (CDN 금지, LICENSE 같이) — 탭에서 부드럽게 (그리기 수 줄이기)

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
