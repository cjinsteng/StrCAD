# 3D View — 바뀐 기록 (맨 위가 최신)

## 2026-12-21 (2) — 양쪽 목록 접기, 층 띄우기 수직재 선택
- 양쪽 목록 접기 (탭 · PC): 3D 화면 위 왼쪽 `◀ / ▶ 층`, 오른쪽 `▶ / 정보 ◀` 버튼 — `index.html #tglLeft #tglRight`, `app.js applyPanels()`, `style.css .fold .v3-tgl`. 접힌 상태는 기억(`view3d.settings` leftOpen · rightOpen). 휴대폰은 전처럼 서랍 · 아래 카드
- 층 띄우기에서 **같이 띄울 수직재** [아래 수직재] [위 수직재] (둘 다 고르면 기둥 · 벽을 양쪽 바닥에 모두 그림, 하나는 늘 켜짐) — `index.html #vOpt #btnVdn #btnVup`, `app.js copies()`(요소를 몇 번 · 어느 높이에 그릴지), `applyVisibility()`, `buildScene()` 의 수직재 둘째 묶음 `g.root2`, 고르기 `pick()` · 선택선 `drawSelection()` · 이름 `drawLabels()` · 맞춤 `visiblePoints()` 도 `copies()` 로
- 층 띄우기 간격을 층고만큼 더 벌림 (`zOff()`), 원근 맞춤 여유 늘림 (`fit()`)

## 2026-12-21 — MGT 읽기 + 3D 보기 첫 판
- `mgt.js` (새 파일): `decodeMGT()` UTF-8/EUC-KR 판별, `parseMGT()` *UNIT · *NODE · *ELEMENT · *MATERIAL · *SECTION · *THICKNESS · *STORY · *REBAR-BEAM · *REBAR-COLUMN · *GROUP 읽기 (길이 m 로), `readSection()` · `readMaterial()` · `readRebarBeam()` · `readRebarCol()`, 층 추정 `guessStories()`, 층 나누기 `storyOf()`, `parseIdList()`(10to20by2), `memberInfo()`
- `app.js` (다시 씀): 최근 파일 `DB`(IndexedDB `strcad-view3d`) · `showRecent()`, `openFile()` · `loadText()` · `showModel()`, 3D `initGL()` · `buildScene()`(층×종류 묶음: 선 LineSegments / 입체 InstancedMesh / 판 Mesh) · `frameBasis()`(MIDAS 부재 축 · β각), 색 기준 `keyOf()` · `computeColors()` · `applyColors()` · `drawLegend()`, 아래층 비교 `analyzeChanges()`, 보기 `applyVisibility()` · `applyDraw()` · `zOff()`(층 띄우기), 카메라 `updCam()` · `setView()` · `fit()` · `bindPointer()`(터치 · 마우스) · `pan()`, 고르기 `pick()` · `select()` · `drawSelection()`, 이름 `drawLabels()`, 화면 `renderStories()` · `renderKinds()` · `renderInfo()` · `memberHTML()` · `storyHTML()`, 찾기(`#findForm`), `sendReview()`, 휴대폰 층 막대 `storyBar()`, 뒤로 버튼 `STR.onBack`
- `index.html`: 도구 줄(`#bar`) · 왼쪽(`#left`) · 3D(`#stage`) · 오른쪽(`#right`) · 처음 화면(`#empty`), `app.js` 를 `type="module"` 로
- `style.css`: 3칸 배치(탭 1280×800), 휴대폰(760 이하) 서랍 · 아래 카드 · 세로 층 막대, 범례
- `vendor/three.min.js` + `LICENSE-three.txt` + `README.md`: three.js 0.187.0 (MIT) 한 파일
- 시험: 평.mgt(요소 4,339 · 층 3) 와 강구조 시험 MGT(H형강 DB 단면 · PLATE · 단위 MM · 층 없음) — 탭 · 휴대폰 화면, 앱 안(iframe)에서 열기, 콘솔 오류 0

## 2026-12-19 — 뼈대 (메인 계정)
- `index.html` · `app.js` · `style.css`: '준비 중' 화면, [← 홈], 사용자 · 등급 표시
