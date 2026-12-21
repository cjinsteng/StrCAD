# 3D View 모듈 (`modules/view3d/`)

규칙: 저장소 맨 위 `CLAUDE.md` 2~5절 (이 폴더만 · 브랜치 `mod/view3d` · 빌드 도구 없음 · STR API).
설계 제안: 프로젝트 파일 `strapp-design/앱_부재검토_기준확인_3DView_제안.md` 3절.

## 무엇을 하나
MIDAS Gen 에서 **File › Export › MIDAS/Gen MGT File** 로 내보낸 `.mgt`(텍스트)를 열어
구조물 형태 · 층 · 단면 · 재료(강도) · 두께 · 배근을 3D 로 봅니다. **부재력 · 해석 결과는 보지 않습니다.**
파일은 기기 안(IndexedDB `strcad-view3d`, 최근 8개)에만 저장, 서버로 보내지 않음.

## 화면
- 위 도구 줄: 보기 **3D 전체 · 이 층만 · 층 평면(위에서 2D, 이름 표시) · 층 띄우기**, **색 기준**(부재 종류 · 단면 · 재료/강도 · 두께 · 배근 · 층별 바뀐 곳), **선 / 입체**(b×h 상자), 이름 표시, 시점 [처음 · 위 · 앞 · 옆], **번호 · 단면 찾기** (`724 725 10to20`, `RG1`)
- 왼쪽: 층 목록(켜기/끄기, 눌러서 현재 층), 부재 종류 켜기(기둥 · 보 · 가새 · 벽 · 슬래브), 모델 정보 · 경고
- 가운데: 3D — 한 손가락 돌리기 · 두 손가락 확대/이동 · 두 번 눌러 맞춤 · 눌러서 부재 고르기 (마우스: 왼쪽 돌리기, 오른쪽/Shift 이동, 휠 확대)
- 범례: 색마다 이름 · **어느 층(B2~B1)** · 개수, 누르면 그 부재 모두 고르기
- 오른쪽: 고른 부재(단면 · 크기 · 길이 · 재료 · 절점 · 배근 · 아래층과 다른 점, [같은 단면 모두 보기] [부재검토로 보내기]) / 안 골랐으면 **층 요약**(종류별 개수 · 재료 · 아래층과 바뀐 곳 · 주요 단면)
- 휴대폰(폭 760 이하): [층 · 부재] 서랍, 오른쪽 **세로 층 막대**(누르거나 밀어서 층 바꾸기), 아래 카드(선택 부재 / [층 요약]), 기본 '선' 보기

## 읽는 MGT 부분 (`mgt.js`)
`*UNIT` `*PROJINFO` `*NODE` `*ELEMENT`(BEAM · TRUSS · TENSTR · COMPTR · CABLE · PLATE · WALL …, SOLID 는 건너뜀) `*MATERIAL` `*SECTION`(DBUSER 사용자 치수 · DB 이름에서 치수) `*THICKNESS` `*STORY` `*REBAR-BEAM` `*REBAR-COLUMN` `*GROUP` `*DGN-CONC`
- 층: `*STORY` 가 없으면 보 · 슬래브 높이(Z)로 추정 (L1, L2 …)
- 층 나누기: 보 · 슬래브 = 가장 가까운 층 높이, 기둥 · 벽 · 가새 = 아래 끝이 속한 층 (예: B2 기둥 = B2~B1 사이)
- 종류: 프레임은 기울기로 기둥(수직) · 보(수평) · 가새, 판은 WALL 또는 수직 PLATE = 벽, 수평 PLATE = 슬래브
- '층별 바뀐 곳': 같은 자리(기둥은 아래 절점 XY, 나머지는 가운데 XY, 5 cm 반올림)의 아래층 부재와 단면 · 재료 비교

## 파일
- `index.html` — 화면 뼈대 (맨 위 [← 홈] 유지)
- `app.js` — 동작 (맨 위에 차례 1~10)
- `mgt.js` — MGT 읽기 `decodeMGT` `parseMGT` `parseIdList` `memberInfo`
- `style.css` — 이 모듈 모양 (공용: `../_shared/base.css`)
- `vendor/three.min.js` — three.js 0.187.0 (MIT, `vendor/LICENSE-three.txt`, 만든 방법 `vendor/README.md`)
- `CHANGELOG.md` — 바뀐 기록 · `REQUESTS.md` — 메인 계정에 부탁할 것

## 다음 할 일
- 실제 단면 모양 입체(H · 강관 · 상자), 벽 · 슬래브 두께 입체
- 현장조사 겹쳐 보기(`STR.survey()` 의 부재 이름 · 층으로 조사 기록 점 표시, 설계보다 낮은 조사 강도 빨강)
- 부재검토로 보내기 (`STR.openModule` 생기면 바로 동작)
- 오프셋(*SECTION OFFSET, 보 윗면 맞춤) 반영
