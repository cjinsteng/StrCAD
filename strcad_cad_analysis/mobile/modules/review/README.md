# 부재검토 모듈 (`modules/review/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/review` · 빌드 도구 없음 · STR API).

## 지금 되는 것
- 부재 5종: **슬래브(1방향 · 2방향) · 보 · 기둥(사각 · 원형) · 벽체 · 독립기초**. 모두 ① 재료 → ② 형식 → ③ 배근 → ④ 하중 → 결과
- 입력: 표의 칸을 누르면 입력창 → 좌우로 밀어 찾고 **값을 눌러서** 넣기 (밀기만 해서는 바뀌지 않음), 하중은 숫자 패드
- 결과(검토서): 그림 + 강도 표 + **기준 검토 (KDS) 표**(항목 · 값 · 기준 · 판정 · 기준 번호), PDF 저장(여러 쪽)
  - 판정 `확인` = 판정(O.K / N.G)에는 넣지 않고 알려만 주는 항목 (처짐 최소 두께, 피복, 표피철근, 경계요소 등)
- 보: 단면 구성 1 · 2 · 3개, 1단 최대 개수, 골조 종류별 내진 상세, 스터럽 leg 수만큼 그림에 다리 표시
- 기둥: 2축 P-M (P-M 상관도), 세장효과, 전단, 띠철근(단부 · 중앙부), 하중조합 3개
- 부재 여러 개, 자동 저장(이 기기), 되돌리기, 복사 추가(빈 번호 / 마지막 번호), 삭제
- 화면: 탭 가로(목록 · 입력 · 결과 3단) / 휴대폰 · 탭 세로(한 줄, 결과는 위 띠를 눌러 펼침)

## 계산식의 출처 (중요)
| 부재 | 출처 | 확인 |
|---|---|---|
| 보 | PC `basic_design/rc/beam_calc.py` | 400건 비교, 값 모두 같음 |
| 슬래브 | PC `slab_calc.py` · `slab_coef.py` (모멘트 · 전단 · 최소 두께 · 최소 철근 · φMn) | 200건 비교, 값 모두 같음 |
| 기둥 | PC `column_calc.py` | 120건 비교, 값 모두 같음 |
| 벽체 | PC 에 없음 → KDS 14 20 72 · 22 를 보고 앱에서 새로 작성 | **기준과 맞는지 확인 필요** |
| 독립기초 | PC 에 없음 → KDS 14 20 70 · 22 를 보고 앱에서 새로 작성 (뚫림 전단 식 포함) | **기준과 맞는지 확인 필요** |
| 내진 상세(보 · 기둥 단부 간격, 특수구조벽) | 앱에서 추가 (KDS 14 20 80) | **기준과 맞는지 확인 필요** |
| 기준 검토 표의 기준 번호(ref) | 기억에 의존해 적은 것 | **조항 번호 확인 필요** |

## 아직 안 된 것
- 철골 부재, 플랫 슬래브, 말뚝 기초, 벽체 면외 휨 · 경계요소 상세
- 슬래브 처짐 계산(최소 두께보다 얇을 때), 보 비틀림 · 측면철근 · 겹침이음 폭, 기둥 2단 배근
- 현장조사 자료 가져오기(`STR.query`), 프로 전용 기능 구분(`STR.need`) — 지금은 뷰어 상태(`STR.canWork`)만 막음

## 파일
- `index.html` — 화면 뼈대 (맨 위 [← 홈] 유지), 스크립트 순서
- `calc_span.js`(한 경간 끝 조건 · 처짐) `calc_plate.js`(2방향 판 해석) `calc_beam.js` `calc_deep.js`(깊은보) `calc_slab.js` `calc_slist.js`(슬래브 리스트) `calc_col.js` `calc_wall.js` `calc_bstr.js`(보 보강) `steel_data.js`(형강 단면표) `calc_steel.js`(철골보 / 기둥) `calc_found.js`(지내력기초 `calc` · 파일기초 `calcPile`) — 계산 (화면과 무관). 식을 고칠 때는 여기만
- `rv.js` — 공용 도구 `RV` (입력 표 `RV.table`, 입력창 틀 `RV.matSpec` · `dimSpec` · `barSpec` · `numSpec`, 기준 검토 표 `RV.checksTable`)
- `t_beam.js` `t_deep.js` `t_slab.js` `t_slist.js` `t_col.js` `t_wall.js` `t_found.js` `t_bstr.js`(보 보강) `t_steel.js`(철골 LIST · 철골보 / 기둥) — 부재 종류별 화면: 단계 이름 `steps`(없으면 재료 · 형식 · 배근 · 하중), 판정 없는 종류 `none`, 기본값 `create`, 단계 화면 `panels`, 입력창 `spec`, 검토서 `report`, 짧은 결과 `quick`, 그림
- `app.js` — 화면 틀과 동작 (그리기 `render` · `refresh`, 결과 `reportHtml` · `resHtml`, 입력창 `openPop` · `drawPop`, PDF `savePdf`)
- `report.js` — 검토서 PDF (`REPORT.pagesSvg` 배치 · `REPORT.pdf`)
- `style.css` — 이 모듈 모양 (이름이 모두 `rv-` 로 시작, 공용: `../_shared/base.css`)
- `CHANGELOG.md` — 바뀐 기록 (파일 · 함수 이름까지), `REQUESTS.md` — 메인 계정에 부탁할 것

## 고칠 때 자주 찾는 곳
- 새 부재의 기본값: 각 `t_*.js` 의 `create()` (보의 단면은 `newSec()`)
- 고를 수 있는 값 목록(강도 · 지름 · 간격 …): 각 `t_*.js` 의 `spec()`, 공통은 `rv.js` `matSpec()` · `SPACINGS` · `MAIN_BARS`
- 기준 검토 항목 · 기준값 · 기준 번호: `calc_beam.js` `codeChecks()`, 다른 부재는 각 `calc_*.js` `calc()` 안의 `add(...)` 줄
- 내진 기준 숫자: `calc_beam.js` `SEIS`, `calc_col.js` `SEIS`
- 뚫림 전단 식: `calc_found.js` `PUNCH()`.  벽체 최소 철근비 · 간격: `calc_wall.js` `calc()`
- 검토서 표 내용: 각 `t_*.js` `report()`,  PDF 배치: `report.js` `pagesSvg()`
- 새 부재 종류를 더하려면: `calc_x.js` + `t_x.js` 를 만들고 `RV.reg("x", {...})`, `rv.js` 의 `menu`(홈 화면 탭 · 묶음) 와 `index.html` 에 추가 (`rv.js` 머리말 참고)

## 시험
```bash
cd strcad_cad_analysis/mobile && python3 -m http.server 8080
# http://localhost:8080/modules/review/index.html  (개발 모드)
```
