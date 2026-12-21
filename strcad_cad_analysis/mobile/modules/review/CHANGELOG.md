# 부재검토 — 바뀐 기록 (맨 위가 최신)

## 2026-12-21 (7차) 홈부터 열기 · 재료부터 · 2방향 지지 그림 · 슬래브 처짐과 하중조합 계수 · 보 보강 · STEEL LIST 와 철골보 / 기둥

- **열 때**: 부재검토를 누르면 늘 홈 화면부터 (이전 부재는 "이어서 하기" 에서 고름). 새 부재 · 부재 열기는 ① 재료부터 — `app.js` 시작 부분 (이전 작업으로 바로 가던 줄 삭제, `view = "home"`) · 클릭 처리의 `d.new` `d.open` (`step = 0`)
- **단계 이름을 종류마다**: `T.steps` (이름 배열, 마지막 "결과" 는 자동), 판정이 없는 종류는 `T.none` — `app.js` `stepsOf()` · `lastOf()` · `refresh()`
- **숫자 입력창 음수**: 입력 칸에 `neg: true` 를 주면 ± 키와 − 입력 — `app.js` `drawPop()` · `syncPop()`
- **슬래브 2방향 지지 형식**: 숫자 대신 그림 9개에서 고르기 (굵은 파란 변 = 연속) — `t_slab.js` `caseSvg()` · `act()` (`cs`), `style.css` `.rv-cases`
- **슬래브 처짐 고려**: ② 형식에서 "고려함" 을 누르면 처짐 경간(자동 = 짧은 변), 단기 기준(L/180 ~ L/480), 장기 기준(L/240 · L/480 등), 장기처짐 기간(3개월 ~ 5년 이상) — `t_slab.js` `defl` `dfL` `dfLive` `dfLong` `dfMon`, `calc_slab.js` `calc()` (`inp.defl`) · `plateDefl()`, `calc_span.js` `deflect()` (`o.mom` `o.limLive` `o.limLong`)
  - 1방향은 유효 단면2차모멘트(Ie)로 계산. **2방향은 탄성 판 처짐에 Ig/Ie 를 곱한 근사 — 값 확인 필요**
- **슬래브 하중조합 계수**: ④ 하중에서 1.4 · 1.2 · 1.6 을 직접 고침 — `t_slab.js` `k1` `kd` `kl`, `calc_slab.js` `factored()` (`inp.combo`)
- **보 메뉴**: 일반보 검토 · 깊은보 검토 · 보 보강 검토 — `rv.js` `RV.menu`
- **보 보강 검토** (새로): 밑면 휨 보강(탄소섬유시트 · 탄소섬유판 · 강판) + 측면 전단 보강(U자 감기 · 양면 붙임 · 완전 감기 · 강판), 보강 전 · 뒤 φMn · φVn, 보강할 때 모멘트 M0, 보강 한계(1.1MD + 0.75ML) — `calc_bstr.js` `BSTR.calc()` · `flex()`, `t_bstr.js` (그림 `secSvg`)
  - **PC 에 없는 검토라 앱에서 새로 만든 식 (탄소섬유는 ACI 440.2R-17 방법, 강판은 항복 뒤 fy 일정) — 식 · 기본 값 확인 필요**
- **STEEL 철골부재 LIST** (새로): H형강 75 · 강관 28 · 강봉 19 · 각형강관 43 · ㄷ형강 16 · ㄱ형강 48개 단면 성능 표 — `steel_data.js` `STEEL_DATA` (PC `sections.py` 값), `t_steel.js` `st_list` · `secSvg()` · `propRows()` · `famBtns()`
- **STEEL 철골보 / 기둥** (새로): 폭두께비, 압축(휨 · 비틀림 좌굴, 세장판 Q), 인장, 휨(횡좌굴 · 국부좌굴), 전단, 조합력 H1-1 을 하중조합 3개까지 — `calc_steel.js` `STEEL.calc()` (PC `member_calc.py` `calc_member` 식), `t_steel.js` `st_bc`
- 시험: 철골 부재 500건을 PC 계산과 비교해 모두 같음. 보 400 · 기둥 120 · 슬래브 200 · 깊은보 300건 다시 확인. 탭(1280×800) · 휴대폰(412×900) 화면 콘솔 오류 0, PDF 저장 확인

## 2026-12-21 (6차) 슬래브 지점 조건 · 보 DL/LL 과 처짐 · 직접 입력 · 파일기초 정리 · STEEL/SRC 메뉴

- **한 경간 계산** (새 파일): 끝 조건(고정 / 고정률 / 핀 / 자유)별 모멘트 · 전단, 처짐 — `calc_span.js` `SPAN.forces()` · `deflect()` · `iCracked()` · `iEff()` · `ecOf()` (**앱에서 새로 만든 식.** 고정률은 고정도 계수 γ: M1 = wL²/12 · 3γ1(2 − γ2)/(4 − γ1γ2))
- **판 해석** (새 파일): 네 변 조건을 따로 주는 2방향 슬래브용 유한요소(ACM 요소 12 × 12, ν 0.2, Wood–Armer) — `calc_plate.js` `PLATE.solve()` · `element()` (**앱에서 새로 만든 해석, 값 확인 필요.** 교과서 값과 비교: 네 변 단순 0.0446qa² (정해 0.0442), 네 변 고정 끝 0.0508 (0.0513))
- **슬래브 1방향**: 지지 조건에 "양 끝 직접 설정" → 왼쪽 · 오른쪽 끝을 고정 / 고정률 / 핀 / 자유 — `calc_slab.js` `calc()` (sup "USER"), `t_slab.js` `endSpec()` · `e1` `e2`
- **슬래브 2방향**: 지지 방식 "변마다 직접 설정" → 위 · 아래 · 왼쪽 · 오른쪽 변을 고정 / 고정률 / 핀 / 자유 — `calc_slab.js` `calc()` (`inp.edges`), `t_slab.js` `planUserSvg()` · `em` `ed`
- **슬래브 하중**: "계수하중 직접" 방식 추가 (Wu 를 바로 넣음) — `t_slab.js` `wuMode` `wu`, `calc_slab.js` `wuDirect`
- **보 하중**: "Mu · Vu 직접" / "DL · LL (처짐 계산)" 고르기. DL · LL 은 등분포 kN/m + 순경간 + 양 끝 조건 + 자중으로 Mu · Vu 를 구해 단면에 넣고, 처짐(활하중 L/360, 장기 L/240 · L/480)을 검토 — `t_beam.js` `dlLoads()` · `effSecs()` · `deflOf()` · `calc()`
- **직접 입력**: 숫자 입력창의 값 칸을 누르면 기기 자판으로 바로 넣을 수 있음 (숫자판도 그대로) — `app.js` `drawPop()` · `syncPop()`, `style.css` `.rv-numin`
- **기초**: ② 형식 표를 가로 · 세로 두 칸으로 (기초 크기, 기둥 크기, 말뚝 간격이 한 줄). 파일 종류(PHC · 강관 · 현장타설 · 마이크로 · 기타), 말뚝 개수(개수에 맞춰 배치), "파일에 맞춰 기초 사이즈 정리" 버튼 — `calc_found.js` `PILE_TYPES` · `pileLayout()` · `fitSize()` · `calcPile()`, `t_found.js` `pileRows()` · `fit()` · `act()`
  - 기본 기준: 간격 2.5D, 가장자리 1.25D (현장타설 1.0D, 마이크로 3.0D · 1.5D). 기준 값은 화면에서 고칠 수 있음 — **값 확인 필요**
- **홈 STEEL · SRC**: PC Basic Design 의 Steel 메뉴와 같은 묶음(부재 LIST, 보 · 기둥, 합성보, 접합, 계단). 아직 화면이 없는 것은 "준비 중" — `rv.js` `RV.menu`, `app.js` `homeHtml()`
- 시험: 보 400 · 기둥 120 · 슬래브 200건 PC 비교 그대로 같음. 탭 · 휴대폰 화면 콘솔 오류 0

## 2026-12-20 (5차) 홈 탭(RC · STEEL · SRC) · 슬래브 리스트 · 깊은보 · 파일기초 · 기둥 입력 고침

- **홈 화면**: RC · STEEL · SRC 탭. RC 는 슬래브(리스트 / 1 · 2방향 검토) · 보(보 검토 / 깊은보) · 기둥 · 벽체 · 기초로 묶음. STEEL · SRC 는 "준비 중" — `rv.js` `RV.menu` (목록은 여기서 고침), `app.js` `homeHtml()` · `homeTab`, `style.css` `.rv-tabs` `.rv-grp` `.rv-gname` `.rv-empty`
- **슬래브 리스트** (새로): 두께(6개까지) × 배근 5줄 × 간격(7개까지) 의 φMn 표, 최소철근 간격, φVc. 필요 Mu 를 넣으면 만족하는 칸이 파란색 — `calc_slist.js` `SLIST.calc()` · `combos()` · `effDepth()` (PC `slab_table.py` 식. 다른 점: fy 하나만 씀), `t_slist.js`
- **깊은보** (새로): 스트럿-타이 모델. 타이 개수 · 복부 철근 간격은 자동(0) 또는 직접 — `calc_deep.js` `DEEP.calc()` · `nodalLoads()` · `solveTruss()` · `tieLayout()` (PC `beam_stm.py` `calc_deep` 식), `t_deep.js` (입면 그림 `elevSvg`, 단면 그림 `secSvg`)
  - PC 는 수직 철근 간격이 10 mm 보다 작게 나오면 멈추는데, 앱은 "간격을 정할 수 없습니다" 안내를 띄움
- **기초 형식**: ② 형식에서 지내력기초 / 파일기초 고르기 (`m.ftype`) — `t_found.js` `panels[1]` · `act()` · `pileRows()` · `planSvg()` (말뚝 그림), `calc_found.js` `calcPile()` (새로: 말뚝 반력, 1방향 · 뚫림 전단, 말뚝 하나의 뚫림, 휨 — **앱에서 새로 만든 식, 값 확인 필요**)
- **기둥**: 휨 · 축력 강도감소계수 자동 / 직접 — `calc_col.js` `Section(…, phiFix)`, `t_col.js` `phiP`. 전체 주근 개수를 넣고 가로 · 세로 면 개수를 맞춤 — `t_col.js` `setBars()`. "전단에 쓰는 다리" → "내부 띠철근 포함", 배근 표의 작은 설명 글 삭제, 그림 아래 "단부 D10@150 / 중앙부 D10@300" — `t_col.js` `tieLines()`
- **슬래브 자중**: ④ 하중에서 포함 / 미포함 (24 kN/m³ × 두께를 고정하중에 더함) — `t_slab.js` `swOf()` · `selfW`
- 시험: 슬래브 리스트 60건 · 깊은보 300건을 PC 계산과 비교해 모두 같음. 보 400 · 기둥 120 · 슬래브 200건 다시 확인. 탭(1280×800) · 휴대폰(412×900) 화면 콘솔 오류 0

## 2026-12-20 (4차) 입력 방식 · 스터럽 다리 그림 · 기준 검토 표 · 슬래브 / 기둥 / 벽체 / 기초

- **입력창**: 좌우로 밀면 움직이기만 하고, 값을 눌러야 들어감 — `app.js` `drawPop()` (밀다 멈춘 자리를 고르던 scroll 처리 삭제), `style.css` `.rv-rail` (멈춘 자리에 붙는 것 끔)
- **스터럽 leg 그림**: leg 수가 2 보다 많으면 안쪽 다리를 같은 간격으로 그림 — `t_beam.js` `secSvg()`
- **기준 검토 (KDS) 표**: 결과 화면과 PDF 에 항목 · 값 · 기준 · 판정 · 기준 번호 — `calc_beam.js` `codeChecks()` (새로), `rv.js` `RV.checksTable()`, `app.js` `reportHtml()`
  - 보: 변형률, 최소 휨강도, 균열 간격, 철근 순간격, Vs 한계, 스터럽 간격, 피복, 처짐 최소 춤 · 깊은 보 · 횡지지(순경간을 넣었을 때), 표피철근
  - 보 ② 형식에 "순경간 L" 칸 추가 (안 넣어도 됨) — `t_beam.js`
- **구조 바꿈**: 부재 종류마다 파일을 나눔. `app.js` = 틀, `rv.js` = 공용 도구(새로), `t_*.js` = 부재별 화면(새로). 보 화면 코드는 `app.js` → `t_beam.js` 로 옮김
- **슬래브** (새로): `calc_slab.js` `SLAB.calc()` (PC `slab_calc.py` 식), `t_slab.js`
- **기둥** (새로): `calc_col.js` `COL.calc()` · `Section()` · `capacity()` · `slender()` · `shearDir()` (PC `column_calc.py` 식), `t_col.js` (단면 그림 `secSvg`, P-M 상관도 `pmSvg`)
- **벽체** (새로, PC 에 없음): `calc_wall.js` `WALL.calc()` · `vertLayout()`, `t_wall.js`
- **독립기초** (새로, PC 에 없음): `calc_found.js` `FOUND.calc()` · `PUNCH()`, `t_found.js`
- **PDF**: 모든 부재 공용, 여러 쪽 — `report.js` `pagesSvg()` · `jpegPdf()` · `REPORT.pdf()` (예전 `beamSvg` · `beamPdf` 는 없앰)
- 시험: PC 와 값 비교 (보 400건 · 기둥 120건 · 슬래브 200건 모두 같음). 화면은 탭 1280×800 · 휴대폰 412×900 에서 다섯 부재 모두 입력 → 결과 → PDF, 콘솔 오류 0. 예전에 저장한 보 자료도 그대로 열림. 실제 기기에서는 아직 못 해 봄.
- **확인 필요**: 벽체 · 기초 식, 내진 상세 숫자, 기준 검토 표의 기준 번호는 기준 원문과 대조하지 못함 (`README.md` "계산식의 출처" 표)

## 2026-12-20 (3차) 앱 안에서 PDF 내보내기

- `app.js` `savePdf()`: `STR.saveFile` 이 있으면 그것으로 내보냄. 공유 창을 그냥 닫은 것(취소)은 오류로 보지 않음.
- **모듈 폴더 밖 두 곳 (CJ 님 승인)**
  - `js/home.js` `STRHOST.saveFile(name, bytes, mime)` 추가: 앱 = `nativeShare()` 로 공유 창(저장 · 카카오톡 · 메일), 브라우저 = 내려받기.
  - `modules/_shared/host.js` `STR.saveFile` 추가 (`A.saveFile` 이 없으면 `undefined`).
- 시험: 메인 화면에서 부재검토를 열어 [PDF로 저장] → 브라우저 내려받기 확인, 가짜 Capacitor 로 CACHE 쓰기 + 공유 호출 확인, 공유 취소 확인. 기존 화면 시험(태블릿 · 휴대폰) 통과. 실제 기기에서는 아직 못 해 봄.

## 2026-12-20 (2차) — 재료 계수 · 골조 종류, 배근 화면 정리, 결과(검토서) · PDF, 부재 추가 방식
- `calc_beam.js`
  - `seismicCheck()` · `SEIS` 표 새로: 중간 · 특수 모멘트골조 보의 내진 상세(접합면 정/부 휨강도 비, 최소 휨강도, 후프 · 스터럽 간격, 특수는 주근비 · 보 폭). **PC 에 없는 계산이라 `SEIS` 의 숫자는 KDS 14 20 80 원문과 대조 필요**
  - `checkSection()`: 단면마다 `sec.maxN`(1단 최대 직접 입력)이면 폭 검토 건너뜀, 결과에 `asTop` · `asBot` · `shear.avs` 추가
- 새 파일 `report.js`: `REPORT.beamSvg()`(검토서 한 장 그리기) · `svgToJpeg()` · `jpegPdf()`(PDF 파일 쓰기) · `REPORT.beamPdf()`
- `app.js`
  - ① 재료 `panelMat()`: 골조 종류 · 휨/전단 강도감소계수 · 균열 계수 칸 추가 (`specFor()` 의 `frame` · `phiF` · `phiV` · `kcr`), 기본값 `DEF`, 예전 저장 자료 채우기 `norm()`
  - ② 형식 `panelForm()`: 이름을 전단면 · 양단부 · 불연속부(`FORM_NAMES`)로, 설명 글 삭제, 1단 최대 개수 줄 삭제
  - ③ 배근 `panelBars()`: "leg 수", 그 아래 "1단 최대 개수"(단면마다, `specFor()` 의 `maxN`). `secSvg()` 에 폭 · 춤 치수선(`dims`), `picsHtml()` 글을 `2-D10@200` 꼴로(`stir()`). 그림을 누르면 [다른 단면에 복사] · [완료]만 (`specFor()` 의 `pic`)
  - 결과: 단계에 "결과" 추가(`STEPS`), `panelReport()`(위에 단면 그림, 휨 · 전단 · 내진 표), [PDF로 저장] `savePdf()`
  - 부재 추가: `askAdd()`(빈 번호 / 마지막 번호 고르기) · `addBeam()`(지금 부재 복사) · `numbering()`
- `style.css`: `.rv-rail.wide`, 검토서 `.rv-rpt` · `.rv-rp` · `.rv-info`. 좁은 화면에서는 위 결과 띠만 보이고 누르면 결과 단계로
- `REQUESTS.md`: `STR.saveFile` 요청 (앱 안에서 PDF 저장)
- 시험: PC 식 비교 400가지 그대로 일치. 화면 자동 시험(1280×800 · 412×900): 예전 저장 자료 열기, 골조 · 계수 바꾸기, 그림 눌러 복사, 1단 최대, 하중, 결과, PDF 내려받기, 빈 번호 추가 — 콘솔 오류 0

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
