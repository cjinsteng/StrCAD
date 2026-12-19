# StrCAD 모듈 (홈 카드 3개)

| 카드 | 폴더 | 브랜치 | 시험 APK 릴리스 |
|---|---|---|---|
| 부재검토 | `review/` | `mod/review` | `apk-mod-review` |
| 기준확인 | `code/` | `mod/code` | `apk-mod-code` |
| 3D View | `view3d/` | `mod/view3d` | `apk-mod-view3d` |

- 각 모듈 = `index.html` + `app.js` + `style.css` (+ 필요하면 `vendor/`, 다른 js 파일). 폴더 안에서는 자유롭게 나눠도 됨.
- 공용: `_shared/host.js` (STR API), `_shared/base.css` (앱과 같은 모양) — 고치지 말고 요청.
- 규칙 전체: 저장소 맨 위 `CLAUDE.md` 2~5절.
- 각 모듈의 할 일 · 범위: `<id>/README.md`, 바뀐 기록: `<id>/CHANGELOG.md`, 메인에 부탁: `<id>/REQUESTS.md`
