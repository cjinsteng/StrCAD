# StrCAD — Claude 작업 안내 (모든 계정 · 모든 세션이 먼저 읽기)

운영자: 지창진(진, 구조기술사 · 구조설계 약 10년). 답은 **한국어**, 쉬운 말로.
저장소: https://github.com/cjinsteng/StrCAD (공개 저장소 — 비밀값 절대 커밋 금지)

## 1. 무엇이 어디에

| 폴더 | 내용 | 담당 |
|---|---|---|
| `strcad_cad_analysis/mobile/` | 안드로이드 앱(웹앱) — 홈 + **현장조사** | 메인 계정 |
| `strcad_cad_analysis/mobile/js/home.js` | 홈(앱 고르기) · 모듈이 쓰는 `STRHOST` | 메인 계정 |
| `strcad_cad_analysis/mobile/js/projects.js` | **현장조사 메인** (프로젝트 → 건물 → 현장조사, v2.93) | 메인 계정 |
| `strcad_cad_analysis/mobile/modules/review/` | **부재검토** 모듈 | 모듈 계정 (부재검토) |
| `strcad_cad_analysis/mobile/modules/code/` | **기준확인** 모듈 | 모듈 계정 (기준확인) |
| `strcad_cad_analysis/mobile/modules/view3d/` | **3D View** 모듈 | 모듈 계정 (3D View) |
| `strcad_cad_analysis/mobile/modules/plan/` | **일정관리** (업무홈 · 캘린더) | 메인 계정 |
| `strcad_cad_analysis/mobile/modules/insp/` | **정기점검** (용역관리 · 보고서 · 기성관리) | 메인 계정 |
| `strcad_cad_analysis/mobile/js/team.js` | 팀 · 일정 · 점검 자료 `TEAM` (서버 `04_team.sql`) | 메인 계정 |
| `strcad_cad_analysis/mobile/modules/_shared/` | 모듈 공용 `host.js`(STR API) · `base.css` | 메인 계정 (바꿀 땐 요청) |
| `strcad_cad_analysis/android-app/` | Capacitor 안드로이드 껍데기 (Java 플러그인) | 메인 계정 |
| `strcad_cad_analysis/server/supabase/` | 계정 서버 (SQL · Edge Function) | 메인 계정 |
| `strcad_cad_analysis/cad_analysis/` | PC 프로그램 (Python/Tkinter) | 메인 계정 |
| `basic_design/`, `design_2d/` | PC 부재설계 (Python) — **부재검토 계산 참고용** | 읽기만 |
| `inspection_report/` | PC 정기점검 최종보고서 (첫 창 `web/home.*` = 보고서 · 용역관리 · 기성관리, 편집 창 `web/index.html`, 모두 엣지 앱 창). 용역 · 기성 창은 어플 `modules/insp/act.js` · `claim.js` 를 그대로 씀 — 어플 `modules/insp` 의 `report.js` · `out.js` 와 같은 모양이어야 함 | 메인 계정 |
| `local_ai/` | 로컬 AI(이 PC 안에서만 도는 LLM): 모델 목록 `MODELS` · 설치 · 묻기, 런처의 설치 창 `window.py`. 정기점검과 안전진단의 [AI와 작업]이 씀 | 메인 계정 |
| `safety_report/` | PC 안전진단 보고서 (BDOI 메인 › 건물 줄의 [보고서]). 장마다 한글 파일을 따로 두고 상태 · 보내기 · 검사, [열기]는 편집 창(`web/edit.*`, 글 · 표 · 그림 고치기, 번호 · 차례 · 목차 맞추기). 줄 바꿈과 쪽 넘김은 `layout.py` 가 한글의 규칙으로 계산하므로 화면이 한글과 같음. PDF 장은 `web/pdf.*` 로 보기만. 편집 창 오른쪽에 다른 장을 나란히 보는 것은 `web/view.*`(보기 전용), 위에 뜨는 수정 알림은 `web/news.*`. 두 모습을 나란히 견주는 창은 `web/trial.js` 하나로, AI 제안을 적용 전에 보는 것(`trial.py`)과 보낸 기록의 [비교](`diff.py`)가 같이 씀. 장 넣기 · 지우기는 `plan.py`, 수정 중 잠금 · 작업자 · 알림은 `share.py`(공유 폴더의 파일로), 다른 장에 반영할 것은 `ripple.py`, 새로 넣거나 처음 여는 장에서 먼저 고칠 것은 `meet.py`. WMF · EMF · 개체(캐드 등)를 그림으로 그리는 것은 `metafile.py`, [그림 모으기]는 `pics.py`. AI 칸은 `inspection_report/ai.py` · `web/ai.js` 를 같이 쓰므로 그쪽을 바꾸면 여기도 확인. 한글 틀과 완성된 보고서는 용역 내용이라 저장소에 올리지 않음 | 메인 계정 |
| `pc_web/` | PC 창에서 어플의 팀 자료(`team.js`)를 쓰는 바탕 (정기점검 · 일정관리) — `mobile/` 파일을 읽어 쓰므로 그쪽 이름이 바뀌면 같이 고침 | 메인 계정 |
| `docs/` | GitHub Pages (개인정보처리방침 등) | 메인 계정 |
| `.github/workflows/` | CI (설치파일 · APK) | 메인 계정 |

앱 구조: 로그인 → **메인**(카드 6개) → [현장조사] = 현장조사 메인(프로젝트 → 건물 → 현장조사, v2.94) / 현장조사는 `index.html` 그대로, 나머지 5개는 `modules/<id>/index.html` 을 전체 화면 iframe 으로 엽니다. 같은 출처라 로그인 · 등급이 공유되고, 모듈은 `STR` API(아래 3)로 앱 기능을 씁니다.

## 2. 모듈 계정 규칙 (부재검토 · 기준확인 · 3D View)

1. **자기 폴더만 고친다**: `strcad_cad_analysis/mobile/modules/<id>/` 안만. 그 밖(특히 `_shared/`, `js/`, `index.html`, `sw.js`, `android-app/`, `server/`, `.github/`, 버전 번호)은 고치지 않는다.
   다른 곳을 바꿔야 하면 `modules/<id>/REQUESTS.md` 에 "무엇을 · 왜" 적고 진에게 알린다 → 메인 계정이 반영.
2. **브랜치**: `mod/<id>` (예: `mod/review`) 에서만 작업 · 푸시. `main` 에 직접 푸시 금지. 합치기 · 릴리스는 메인 계정이 한다.
   - 시작할 때 / 가끔: `git fetch origin && git merge origin/main` (메인 변경 받기 — 폴더가 달라 충돌 거의 없음)
   - 푸시하면 CI 가 그 브랜치 APK 를 GitHub 릴리스 `apk-mod-<id>` 에 올림 → 휴대폰에 설치해 시험.
     받기: `gh api repos/cjinsteng/StrCAD/releases/tags/apk-mod-<id> --jq '.assets[0].id'` → `gh api repos/cjinsteng/StrCAD/releases/assets/<id> -H "Accept: application/octet-stream" > StrCAD_<모듈>.apk`
3. **빌드 도구 없음**: 순수 HTML · CSS · JavaScript(ES2020, `"use strict"`). npm 번들러 · 프레임워크 없이.
   라이브러리가 필요하면(예: three.js) **CDN 금지**(현장은 인터넷이 없음) → `modules/<id>/vendor/` 에 파일로 넣고 라이선스 파일도 같이.
4. **앱 기능은 `STR` 로만** (`window.parent` 직접 접근 금지). 저장은 localStorage 키 `<id>.` 접두사 / IndexedDB 이름 `strcad-<id>`.
5. **화면**: 한국어 · 쉬운 말, 버튼 · 터치 영역 44px 이상, 탭(가로 1280×800) · 휴대폰(세로 412×900) 둘 다. 색 · 버튼은 `../_shared/base.css` (`.m-top` `.m-card` `.m-btn` `.m-input`).
   맨 위 `[← 홈]` 버튼(`data-str-close`)은 지우지 않기. 안드로이드 뒤로 버튼은 `STR.onBack(fn)`.
6. **등급**: 프로 전용 기능은 `if (!STR.need("기능 이름")) return;` / 입력 · 저장 전에 `if (!STR.canWork()) return STR.toast("뷰어 상태입니다");`
7. **기록**: 고칠 때마다 `modules/<id>/CHANGELOG.md` 맨 위에 날짜 · 바뀐 것 · **파일과 함수 이름**. (진은 직접 코드를 고칠 수 있게 "어느 파일 어느 부분"을 꼭 알고 싶어함)
8. **시험**: 고친 뒤 반드시 브라우저로 열어 확인(Playwright 권장), 콘솔 오류 0. 방법은 아래 5.
9. **커밋**: `git -c user.name=cjinsteng -c user.email=cjinsteng@users.noreply.github.com commit -m "<모듈>: 무엇"` — 비밀값(키 · 비밀번호 · `.env`) 커밋 금지.
10. **보고**: 끝나면 진에게 한국어로 짧게 — 무엇을 했는지, 수정 파일 · 함수 목록, 시험 결과, APK 릴리스 이름.

## 3. 모듈이 쓰는 앱 기능 — `STR` (`modules/_shared/host.js`)

```js
STR.standalone        // true = 브라우저에서 따로 연 개발 모드 (가짜 사용자 · 프로)
STR.user()            // {name, email, login_id, org} 또는 null
STR.plan()            // "pro" | "trial" | "expired" | null      STR.planText() = "프로 (회사)" 같은 글
STR.isPro()           // 프로인가
STR.canWork()         // false = 뷰어 (체험 끝 · 정지 · 기기 초과) → 입력 · 저장 막기
STR.need("기능")      // 프로 기능: true 면 진행, false 면 앱이 '프로 기능' 안내 창을 띄움
STR.toast("글")       // 아래 알림
STR.myInfo()          // 내 정보 창
STR.close()           // 홈으로
STR.onBack(fn)        // 뒤로 버튼: fn() 이 true 면 모듈 안에서 처리(예: 열린 창 닫기), 아니면 홈으로
STR.survey()          // 현장조사에서 열어 둔 조사 파일 {name, sheets:[{id,name,lv}]} 또는 null
STR.query(sql, args)  // 그 파일(sql.js)에 SELECT(읽기만) → [{...}] — 표 구조는 mobile/js/app.js 의 CREATE TABLE 참고
STR.saveFile(name, bytes, mime)  // 파일 내보내기 (앱 = 공유 창, 브라우저 = 내려받기)
STR.openModule(id, data)  // 다른 모듈 열기: 글 = 주소 뒤 "#…", 값 = 받는 쪽 STR.inbox() 로   (v2.95)
STR.inbox()           // 다른 모듈이 보낸 {from, data} 또는 null (한 번 꺼내면 사라짐)
STR.openUrl(url)      // 바깥 링크를 앱 밖 브라우저로 (target=_blank 링크는 자동)
STR.team              // 팀 자료 TEAM (js/team.js) — 일정관리 · 정기점검이 씀, 없으면 null
STR.morning           // 아침 알림 켬 · 시각 (js/morning.js) — 일정관리가 씀, 없으면 null
STR.openSurvey(pid, bid, start)  // 현장조사의 그 건물 열기 · start = true 면 바로 조사까지 (점검팀은 막힘)
STR.camera({title, need, onShot, onDrop})  // 앱 안 연속 촬영 → File[] · null = 카메라를 못 씀
```
새 기능이 필요하면 `REQUESTS.md` 에 적기 (메인이 `js/home.js` 의 `STRHOST` 와 `_shared/host.js` 에 추가).

## 4. 메인 계정 (현장조사 · 계정 · 서버 · 안드로이드 · 릴리스)

- 버전 올리기(릴리스 때만): `cad_analysis/__init__.py __version__`, `android-app/android/app/build.gradle versionCode/versionName`, `mobile/sw.js CACHE`
- 기록: `strcad_cad_analysis/수정내역_코드위치.md` 맨 위에 "## vX" 추가 + `strcad_cad_analysis/README.md` 끝에 절 추가
- 모듈 합치기: `git merge origin/mod/<id>` → 시험 → 릴리스
- 안드로이드 Java 를 바꾸면 먼저 브랜치로 CI 빌드 확인 후 main
- 비밀값: 라이선스 서명 키 · DB 비밀번호 · keystore 는 저장소 밖 (Supabase Secrets / GitHub Secrets)
- **정식 출시(Play) 때 버전 번호를 1.0.1 로 리셋** (진 결정, 2026-12-20): 출시 직전에 versionName · `__version__` · sw CACHE 를 1.0.1 로.
  안드로이드 versionCode 는 숫자가 내려가면 기존 설치 위에 업데이트가 안 되므로, Play 에는 새로 시작(1부터 가능 — Play 설치본은 서명이 달라 개발 APK 와 어차피 따로)하되 개발 APK 를 쓰던 기기는 지우고 설치. 출시 때 진과 한 번 더 확인.

## 5. 시험하는 법 (모든 계정)

```bash
cd strcad_cad_analysis/mobile && python3 -m http.server 8080
# 모듈만:   http://localhost:8080/modules/<id>/index.html   (개발 모드 — 가짜 STR)
# 앱 안에서: http://localhost:8080/index.html  → 로그인 화면은 서버가 필요하므로 시험 땐 콘솔에서
#   document.querySelector('#login').classList.add('hidden'); HOME.open('<id>')
# 조사 파일이 필요한 시험: 메뉴 › 새 조사파일 열기 로 .strsv 를 연 뒤 홈 › 모듈 (STR.survey() / STR.query())
```
Playwright: `pip install playwright --break-system-packages && python3 -m playwright install chromium`

## 6. 참고 자료
- 구조 기준(KDS 41 · 14 시리즈 PDF)은 Claude 프로젝트 파일로 올려 두고 참고 (저장소에는 없음).
- 기존 계산 코드: 모바일 간이 검토 `mobile/js/check.js` (CK), PC `basic_design/rc/*.py`, `basic_design/steel/*.py`, `design_2d/section/check.py`
