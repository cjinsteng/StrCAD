# StrCAD — STR Design & Check

구조도면 기준 부재검토·설계·분석 프로그램 모음. `launcher.py` 로 실행하면 첫 화면이 열립니다. 로그인 → **안전진단**(BDOI 프로그램 실행) / **정기점검**(보고서 · 용역 · 기성) / **구조검토**(아래 8개 프로그램 카드).

| 모듈 | 폴더 | 내용 |
|---|---|---|
| CAD Analysis | `strcad_cad_analysis/` | DXF 구조·건축 평면 분석, 부재리스트, 현장조사(휴대폰·태블릿 앱 연동), 간이 휨·전단 검토, 현장 스케치 |
| Basic Design | `basic_design/` | 재료(RC/Steel/Other) → 부재 → 설계 방식 선택. 현재 **RC Slab Lite** (1방향·2방향 단일 슬래브, 등분포하중 · 부재 목록 저장(.slab) · A4 PDF 출력), **RC Slab Table** (두께·철근·간격별 φMn 일람표), **RC Slab Pro** (유한요소 해석 · 사각형/다각형 · 집중/라인/면 하중 · 개구부 · 뚫림전단 · 2D/3D 결과), **RC Beam Lite** (직사각형 보 · 단면 1~3개 · 휨/균열/전단/비틀림), **RC Beam Pro** (깊은보 · 스트럿-타이 모델 KDS 14 20 24 · 타이/복부철근 자동 배근 · 절점영역 검토), **RC Column Lite** (사각·원형 기둥 · 2축 휨 P-M 상관도 · 세장효과 · 전단 · 2단 배근 · 하중조합 10개), **Steel 철골부재 LIST** (H형강 기둥용·보용 구분 · 강관 · 강봉 · 박스 · C · L 단면 성능), **Steel Beam/Column** (H · 각형강관 · 원형강관 · ㄷ · ㄱ 압축·휨·전단·조합력, KDS 41 30 10 LRFD) |
| 2D Design | `design_2d/` | 단면해석(2D 프레임: M·V·N·반력) / 평면해석(슬래브+보 FEM: Mx·My·Qx·Qy·처짐, 보 M·V, 반력) |
| Auto Table | `autotable/` | 보·기둥·벽·슬래브 배근 일람표 — 엑셀처럼 방향키로 입력, 가져오기(CAD DXF·MIDAS Gen txt·엑셀·PDF·사진), 내보내기(CAD DXF 원본 양식·엑셀·TXT). 사용법: [autotable/README.md](autotable/README.md) |
| Information | `information/` | 건물정보 분석 — 입력을 개요·풍하중·지진·설하중 탭으로 나눔. **풍하중**: 그림 5.5-1 기본풍속을 좌표로 바로 조회(선형보간 · 인근 등풍속선 중 큰 값), 지표면조도는 반경 40H·3km 안 8방위 부채꼴의 건물 밀도·층수·수면으로 A~D 자동 판정(지도 그림·방위별 수정), 지형계수 식 (5.5-3) Kzt = 1 + kt·s·φ′/(1+3.7Iz)를 DEM 지형단면으로 계산. **지진하중**: 국가지진위험지도 S(직선보간·올림), 국토지반정보 시추자료 반경 취합 → 공별 지반분류와 거리가중 현재 위치 추정, Fa·Fv·SDS·SD1·내진설계범주. **설하중**: 그림 4.2-1 지상설하중(선형보간·큰 값) → 지붕설하중. 각 값은 [🗺 상세]에서 KDS 그림 위 핀으로 확인. 점검: `python -m information.selftest` |
| Report Design | `report_design/` | 진단·검토 보고서(한글 .hwp) 작성 도우미 — 반복 내용 동기화, 절 단위 AI 검토(Claude / Ollama 무료), 번호 검사, 한글 파일 반영 |
| 정기점검 | `inspection_report/` | **보고서**(PC에서 새로 만들기 또는 휴대폰 초안 받기, 납품 기한 · 검토 단계), **용역관리**(목록 · 회차표), **기성관리**(청구서 · 입금 · 월별 합계) — 용역과 기성은 어플과 같은 자료. 어플 정기점검에서 만든 초안(PC 프로그램용 자료 .zip)을 받아 최종보고서로 마무리 — 편집 창에서 **채우기**(사진 · 점검 항목 · 보고서를 나란히)와 **다듬기**(글자 모양 · 표 · 그림 · 쪽)로 고치고, **[AI와 작업]** 에 글 다듬기, 사진 의견, 표 · 사진 · 장 · 쪽 넣고 빼기를 맡긴 뒤(이 PC의 Claude Code · Codex 에 로그인해 둔 Claude · ChatGPT 구독 또는 Claude API 키로, 적용은 사람이) 한글(.hwpx) · 워드(.docx) · PDF 로 내보냄. 저장 위치 `~/.strcad/insp/`. 시험: `python -m pytest inspection_report/tests` |
| (구버전) | `autocad_structure_analyzer/`, `modules/` | 이전 DXF 분석기 |

## 실행
```
pip install -r requirements.txt
python launcher.py
```
VS Code: 이 폴더를 열고 F5 → 'StrCAD 런처' / 'CAD Analysis 단독 실행' / '라이선스 발급' 선택
```
```

## 라이선스 (판매용)
- 런처는 **어플 계정 등급**을 따름: **프로**(관리자 · 회사 명단 · 쿠폰) = 전체, **베이직**(가입 후 무료 체험) = 안전진단 · 정기점검 · Basic Design · 2D Design · Information, 체험 끝 = 잠김
  - 위는 기본값. 등급마다 열 프로그램은 관리자가 런처 **🛠 관리자 › PC 권한** 에서 정함 (서버에 저장, 코드 수정 필요 없음). 기본값은 `licensing.py` 의 `PLAN_DEFAULT`
  - Basic Design 의 Pro 항목(Slab Pro · Beam Pro)은 따로 잠그며 기본은 프로만
  - 어플의 '프로 잠금(enforce)' 스위치와 상관없이 PC 는 항상 등급대로 잠금
- 예전에 등록한 라이선스 키는 기간이 끝날 때까지 그 키의 모듈을 계속 열어 줌. CAD Analysis 를 런처 없이 단독 실행할 때는 예전처럼 14일 체험판 · 키 방식
- 발급: `python strcad_cad_analysis/tools/license_admin.py` (판매자 개인키 필요 — **저장소에 올리지 말 것**)
- 자세한 절차: [라이선스_운영_안내.md](라이선스_운영_안내.md)

## 설치 파일
- GitHub Actions `build-suite.yml` 이 main에 push할 때마다 `StrCAD_Setup_<버전>.exe` 를 만들어 릴리스 **win-latest** 에 올립니다.
- 로컬에서 만들 때: Windows에서 `build_windows.bat 1.0.0` (Python 3.12, Inno Setup 6 필요)
- 휴대폰 앱(APK): `build-apk.yml` 이 `strcad_cad_analysis/mobile`·`android-app` 이 바뀌면 빌드해 릴리스 **apk-latest** 에 올립니다.
- (예전 `cjinsteng/cad_analysis` 저장소는 이 저장소의 `strcad_cad_analysis/` 로 합쳐졌습니다.)

## 관리자 창 (PC)
- 관리자 계정으로 로그인하면 런처 위에 **🛠 관리자** 버튼이 보임: 회원 · 변경 요청 · 회사 명단 · 쿠폰 · PC 권한 · 설정 (`admin_window.py`)
- 관리자인지는 서버가 매번 확인. PC 권한은 서버에 `strcad_cad_analysis/server/supabase/02_pc_plan.sql` 을 한 번 실행해야 저장됨

## 계정
- 어플(StrCAD 현장조사)과 **같은 아이디 · 비밀번호**로 로그인 (같은 계정 서버). 회원가입 · 비밀번호 · 아이디 찾기도 로그인 창에서 (브라우저에서 구글 계정으로 본인 확인)
- '이 PC에서 로그인 유지' = 다음 실행 때 자동 로그인 (비밀번호는 저장 안 함). 인터넷이 없으면 마지막 확인 뒤 서버 설정 offline_days(2026-12-22 현재 7일)까지 사용
- PC 로그인은 어플의 기기 수 제한에 넣지 않음. 예전 PC 계정(`users.json`, 1234 · user1)은 더 이상 쓰지 않음
- 시험: `python -m unittest tests.test_accounts` (가짜 서버로 로그인 · 만료 · 정지 · 오프라인)
- 등급은 **로그인 후** 상단 버튼(내 등급 · 쿠폰 등록)과 하단에 표시
