# StrCAD 모듈 (홈 카드)

| 카드 | 폴더 | 브랜치 | 시험 APK 릴리스 |
|---|---|---|---|
| 부재검토 | `review/` | `mod/review` | `apk-mod-review` |
| 기준확인 | `code/` | `mod/code` | `apk-mod-code` |
| 3D View | `view3d/` | `mod/view3d` | `apk-mod-view3d` |
| 일정관리 | `plan/` | 메인 계정 | `apk-latest` |
| 정기점검 | `insp/` | 메인 계정 | `apk-latest` |

- 각 모듈 = `index.html` + `app.js` + `style.css` (+ 필요하면 `vendor/`, 다른 js 파일). 폴더 안에서는 자유롭게 나눠도 됨.
- 공용: `_shared/host.js` (STR API), `_shared/base.css` (앱과 같은 모양) — 고치지 말고 요청.
- 규칙 전체: 저장소 맨 위 `CLAUDE.md` 2~5절.
- 각 모듈의 할 일 · 범위: `<id>/README.md`, 바뀐 기록: `<id>/CHANGELOG.md`, 메인에 부탁: `<id>/REQUESTS.md`

## STR API 추가 (v2.95)
- `STR.saveFile(name, bytes, mime)` — 만든 파일(PDF 등) 내보내기. 앱 = 공유 창, 브라우저 = 내려받기. 옛 앱 · 개발 모드는 `undefined`.
- `STR.openModule(id, data)` — 다른 모듈 열기. `data` 가 글이면 주소 뒤 `#…` (예: `STR.openModule("code", "#code=KDS 14 20 52")`), 값(객체)이면 받는 모듈이 `STR.inbox()` 로 꺼냄.
- `STR.inbox()` — 다른 모듈이 보낸 값 `{from, data}` 또는 `null`. 한 번 꺼내면 사라짐. 모듈이 열릴 때 한 번 불러 보기.
- `STR.openUrl(url)` — 바깥 링크(http/https)를 앱 밖 브라우저로. 모듈 안 `<a target="_blank">` 바깥 링크는 host.js 가 자동으로 이걸로 엶.
