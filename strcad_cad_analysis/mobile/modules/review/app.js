// StrCAD 모듈 — 부재검토 (review)
// 앱 기능은 STR (../_shared/host.js): STR.user() · STR.isPro() · STR.need("기능") · STR.canWork() · STR.toast() · STR.close() · STR.onBack(fn) · STR.survey() · STR.query(sql)
"use strict";
(function () {
  const u = STR.user();
  document.getElementById("who").textContent = u ? `${u.name} · ${STR.planText()}` : "";
  if (STR.standalone) document.body.insertAdjacentHTML("beforeend", '<div class="m-dev">개발 모드 (브라우저)</div>');
})();
