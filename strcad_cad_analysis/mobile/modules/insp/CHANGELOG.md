# 정기점검 — 바뀐 기록 (맨 위가 최신)

## 2026-12-25 (2차) — 현장 사진 보고서 (천공기)
- **순서**: 연속 촬영 → 사진 넣고 양호 · 보완 · 해당 없음 고르기 → 초안 확인 → 한글(.hwpx) · 워드(.docx) · PC용 자료(.zip). 용역 상세의 [현장 사진 · 보고서] 또는 보고서 창의 [사진으로 쓰기].
- **화면** `photo.js` (`PREP`): `shoot()` 촬영, `tray()` 찍은 사진(2분 넘게 비면 다른 묶음 `GAP`), `itemCard()` · `rates()` 평가, `paper()` 미리보기, `opinion()` 검토의견, `outSheet()` 파일 고르기.
- **점검 항목 · 문구** `forms.js` `FORMS`: 공종을 더하려면 여기에 하나 더 넣기. 지금은 천공기 18개 항목.
- **저장** `store.js` (`PST`): 기기 안 IndexedDB `strcad-insp`. 찍는 즉시 저장. 사진 긴 변 2000px(`LONG`). 서버나 다른 기기로는 보내지 않음.
- **파일** `out.js` (`IOUT`): `hwpx()` · `docx()` · `zip()`. 여백 · 칸 너비 `PAGE` · `COL`, 사진 크기 `PIC`.
- **앱 쪽**: `js/camera.js burst()` 에 `need` · `onShot` · `onDrop`, `js/home.js` · `_shared/host.js` 에 `STR.camera()`.
- `style.css`: 빨간 버튼(`.bt.x`) 글이 버튼 끝에 붙던 것 고침.

## 2026-12-25 — 처음 만듦
- **용역관리** `app.js proj()`: 목록, 상세 `projDrawer()`, 등록 · 고치기 `jobForm()`, 조사 완료 `doneForm()`. 납품 기한은 조사일 + 1개월로 채우고 고칠 수 있음.
- **보고서** `app.js rep()`, 창 `repSheet()`: 작성 전 → 작성 중 → 검토 중 → 납품 대기. 승인은 팀장만. 보고서 파일은 주소(링크)만 적음.
- **기성관리** `app.js bill()`: 청구 `claimForm()`, 입금 `payForm()`, 엑셀용 CSV 저장. 금액은 부가세 포함, 직원은 자기 팀 금액만.
