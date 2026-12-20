# 부재검토 모듈 (`modules/review/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/review` · 빌드 도구 없음 · STR API).

## 지금 되는 것 (1차)
- **RC 보** 검토: ① 재료 → ② 형식 → ③ 배근 → ④ 하중, 결과는 값을 바꿀 때마다 바로 계산
  - 단면 구성 1 · 2 · 3개 (전단면 같음 / 양단부 같음 / 연속 · 불연속단) — 그림과 표의 열이 같이 바뀜
  - 입력: 표의 칸을 누르면 입력창 → 좌우로 밀거나 눌러서 고르기 (개수 · 지름 · 간격), 하중은 숫자 패드
  - 1단 최대 개수: 자동(순간격 25 mm 또는 철근 지름) 또는 직접, 넘으면 "넘는 만큼 2단으로"
  - 계산: 휨(복근보 변형률 적합) · 최소 휨강도 · 균열 간격 · 전단 — PC `basic_design/rc/beam_calc.py` 와 같은 식
- 골조 종류(보통 · 중간 · 특수 모멘트골조)에 따른 내진 상세 검토, 강도감소계수 · 균열 계수 수정
- 결과(검토서) 화면과 PDF 저장 — 앱 안에서는 `STR.saveFile` 이 필요 (`REQUESTS.md`)
- 부재 여러 개, 자동 저장(이 기기), 되돌리기, 복사 추가(빈 번호 / 마지막 번호), 삭제
- 화면: 탭 가로(목록 · 입력 · 결과 3단) / 휴대폰 · 탭 세로(한 줄, 결과는 위 띠를 눌러 펼침)

## 아직 안 된 것 (다음 차례)
- 슬래브 · 기둥 · 벽체 · 기초, 철골 (홈에 "준비 중"으로 보임)
- 보: 비틀림(Tu) · 측면철근 · 겹침이음 폭, 내진 설계전단력(Mpr) 자동 계산, 현장조사 자료 가져오기(`STR.query`)
- 프로 전용 기능 구분 (`STR.need`) — 지금은 뷰어 상태(`STR.canWork`)만 막음

## 파일
- `index.html` — 화면 뼈대 (맨 위 [← 홈] 유지)
- `calc_beam.js` — RC 보 계산 (`BEAM.calc` · `BEAM.maxBars` …). 화면과 무관, 식을 고칠 때는 여기만
- `report.js` — 검토서 PDF 만들기 (`REPORT.beamSvg` 내용 · `REPORT.beamPdf`)
- `app.js` — 화면과 동작 (그리기 `render` · `refresh`, 입력창 `specFor` · `openPop` · `drawPop`)
- `style.css` — 이 모듈 모양 (이름이 모두 `rv-` 로 시작, 공용: `../_shared/base.css`)
- `CHANGELOG.md` — 바뀐 기록 (파일 · 함수 이름까지)
- `REQUESTS.md` — 메인 계정에 부탁할 것

## 고칠 때 자주 찾는 곳
- 기본값(새 보의 치수 · 철근): `app.js` `newBeam()` · `newSec()`
- 고를 수 있는 값 목록(강도 · 지름 · 간격 …): `app.js` `specFor()`
- 강도감소계수 · κcr · 골조 기본값: `app.js` 맨 위 `DEF`
- 내진 상세 기준 숫자: `calc_beam.js` `SEIS`
- 검토서(PDF) 내용: `report.js` `beamSvg()`, 화면 결과: `app.js` `panelReport()`
- 결과 표 · 판정 글: `app.js` `resHtml()`
- 색 · 크기: `style.css`

## 시험
```bash
cd strcad_cad_analysis/mobile && python3 -m http.server 8080
# http://localhost:8080/modules/review/index.html  (개발 모드)
```
계산은 PC 식과 같은 입력 400가지로 비교해 값이 모두 같았음 (2026-12-20).
