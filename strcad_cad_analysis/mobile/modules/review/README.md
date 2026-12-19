# 부재검토 모듈 (`modules/review/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/review` · 빌드 도구 없음 · STR API).

## 목표 (처음 안 — 진과 맞춰 가며 고치기)
현장 · 사무실에서 **부재 하나를 빠르게 검토**: 단면 · 재료 · 배근 · 하중을 넣으면 강도와 N.G/O.K.
- RC: 보(휨 · 전단), 기둥(P-M 상관 · 전단), 슬래브(1방향/2방향 간이), 벽 — KDS 41 20 00 / KDS 14 20 20 · 22
- 철골: 보(휨 · 횡좌굴 · 전단), 기둥(압축 · 조합) — KDS 41 30 10, 형강 목록
- 결과: 소요/설계강도 비, 계산 과정(식 · 조항 번호) 펼쳐 보기, 공유(이미지 · PDF 는 나중)
- 현장조사 연동: 조사 파일의 검측 부재(치수 · 철근 탐사)를 골라 바로 검토 (`STR.query`)
- 프로 기능 후보: 여러 부재 한꺼번에, 보고서 내보내기 → `STR.need("부재검토 보고서")`

## 참고 코드 (계산식은 여기서 옮겨 오기 — 단위 mm · kN · MPa)
- `mobile/js/check.js` (CK) — 지금 현장조사의 간이 N.G 계산 (RC 보 · 기둥, H형강, 철근 면적표)
- PC: `basic_design/rc/beam_calc.py` · `column_calc.py` · `slab_calc.py`, `basic_design/steel/member_calc.py` · `sections.py`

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
