# 부재검토 — 바뀐 기록 (맨 위가 최신)

## 2026-12-20 — RC 보 검토 1차 (모듈 계정)
- 새 파일 `calc_beam.js`: PC `basic_design/rc/beam_calc.py` 를 옮긴 계산. `BEAM.calc()`(보 전체) · `checkSection()`(단면 하나: 휨 · 균열 · 전단) · `analyze()`(휨 단면 해석) · `layersOf()`(철근 층 위치) · `maxBars()`(1단 최대 개수) · `stressBlock()` · `phiOf()`
- `app.js` 새로 씀
  - 자료: `newBeam()` · `newSec()`(기본값) · `setForm()`(단면 구성 1 · 2 · 3개 바꾸기) · `calcOf()` · `load()` · `save()` · `snap()`(되돌리기용)
  - 그리기: `render()`(홈 / 작업 화면) · `refresh()`(값이 바뀔 때) · `homeHtml()` · `panelMat()` · `panelForm()` · `panelBars()` · `panelLoad()` · `tableHtml()` · `picsHtml()` · `resHtml()` · `secSvg()`(단면 그림) · `elevSvg()`(입면 띠)
  - 입력창: `specFor()`(칸마다 무엇을 고르는지) · `openPop()` · `drawPop()`(스와이프 레일 · 숫자 패드) · `syncPop()` · `closePop()` · `openMenu()`
  - 뒤로 버튼: `STR.onBack` — 입력창 닫기 → 결과 닫기 → 부재 목록 → 홈
- `index.html`: 머리줄에 [부재 목록] · [↶ 되돌리기] · [⋯ 메뉴], `calc_beam.js` 불러오기
- `style.css`: `rv-` 로 시작하는 모양 전부 (탭 가로 3단, 999px 이하 한 줄, 719px 이하 입력창이 아래 판)
- 시험: 계산은 PC 식과 400가지 입력으로 비교해 모두 같음. 화면은 1280×800 · 412×900 에서 자동 시험(입력 · 스와이프 · 2단 넘기기 · 하중 · 되돌리기 · 다시 열기 · 삭제), 콘솔 오류 0

## 2026-12-19 — 뼈대 (메인 계정)
- `index.html` · `app.js` · `style.css`: '준비 중' 화면, [← 홈], 사용자 · 등급 표시
