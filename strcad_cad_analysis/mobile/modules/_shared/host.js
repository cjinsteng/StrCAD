// StrCAD 모듈 공용 — 앱(현장조사 앱 홈) 안에서 열리면 앱 기능, 브라우저에서 따로 열면 시험용 가짜(개발용)
//   <script src="../_shared/host.js"></script> 다음에 쓰기:  STR.user(), STR.isPro(), STR.need("기능"), STR.toast("…"), STR.close() …
//   이 파일은 모든 모듈이 같이 씀 — 바꾸려면 메인 작업(현장조사 담당)과 먼저 맞추기 (modules/README.md)
"use strict";
(function () {
  let H = null;
  try { if (window.parent !== window && window.parent.STRHOST) H = window.parent.STRHOST; } catch (e) { H = null; }
  const backFns = [];
  const stub = {
    api: 1, version: "dev", native: false,
    user: () => ({ name: "개발자", email: "dev@example.com", login_id: "dev", org: "시험" }),
    plan: () => "pro", planText: () => "프로 (개발용 가짜)", isPro: () => true, canWork: () => true, need: () => true,
    myInfo: () => alert("내 정보는 앱 안에서만 열립니다 (지금은 브라우저 개발 모드)"),
    toast: (m) => { console.log("[toast]", m); const t = document.createElement("div"); t.className = "m-toast"; t.textContent = m; document.body.append(t); setTimeout(() => t.remove(), 2200); },
    close: () => { if (history.length > 1) history.back(); else alert("앱 안에서는 홈으로 돌아갑니다"); },
    setBack: () => {},
    survey: () => null, query: () => null,
    openModule: (id, data) => { const h = typeof data === "string" ? data : ""; if (data != null && typeof data !== "string") try { sessionStorage.setItem("str.inbox." + id, JSON.stringify({ from: null, data })); } catch (e) { /* ignore */ } location.href = "../" + id + "/index.html" + h; return true; },
    inbox: () => { const k = "str.inbox." + location.pathname.split("/").slice(-2, -1)[0]; try { const v = sessionStorage.getItem(k); sessionStorage.removeItem(k); return v ? JSON.parse(v) : null; } catch (e) { return null; } },
  };
  const A = H || stub;
  window.STR = {
    standalone: !H,                         // true = 브라우저에서 따로 연 개발 모드
    api: A.api, get version() { return A.version; }, native: A.native,
    user: () => A.user(),                   // {name, email, login_id, org} 또는 null
    plan: () => A.plan(),                   // "pro" | "trial" | "expired" | null
    planText: () => A.planText(),
    isPro: () => A.isPro(),
    canWork: () => A.canWork(),             // false = 뷰어 (입력 막기)
    need: (feature) => A.need(feature),     // 프로 기능: true 면 진행, false 면 앱이 안내 창을 띄움
    myInfo: () => A.myInfo(),
    toast: (msg, ms) => A.toast(msg, ms),
    close: () => A.close(),                 // 홈으로
    // 안드로이드 뒤로 버튼: fn() 이 true 를 돌려주면 모듈 안에서 처리, 아니면 홈으로
    onBack(fn) { backFns.push(fn); A.setBack(() => { for (let i = backFns.length - 1; i >= 0; i--) if (backFns[i]() === true) return true; return false; }); },
    // 파일 내보내기 (PDF 등): 앱 = 공유 창, 브라우저 = 내려받기. 옛 앱이거나 개발 모드면 없음(undefined) → 모듈이 직접 내려받기
    saveFile: A.saveFile ? (name, bytes, mime) => A.saveFile(name, bytes, mime) : undefined,
    // 모듈끼리 열기 (v2.95): STR.openModule("code", "#code=KDS 14 20 52") · STR.openModule("review", {…값})
    //   받는 쪽: 글은 location.hash, 값은 STR.inbox() → {from, data} 또는 null (한 번 꺼내면 사라짐)
    openModule: A.openModule ? (id, data) => A.openModule(id, data) : undefined,
    inbox: () => (A.inbox ? A.inbox() : null),
    // 바깥 링크(http/https)를 앱 밖 브라우저로 (v2.95). 개발 모드 = 새 탭
    openUrl: (url) => (A.openUrl ? A.openUrl(url) : (window.open(url, "_blank", "noopener"), true)),
    get team() { return A.team || null; },                       // 팀 자료 (일정관리 · 정기점검, mobile/js/team.js). 개발 모드 = null
    get morning() { return A.morning || null; },                 // 아침 알림 켬 · 시각 (mobile/js/morning.js). 개발 모드 = null
    openSurvey: A.openSurvey ? (pid, bid, start) => A.openSurvey(pid, bid, start) : undefined,   // 현장조사 메인에서 그 건물 열기 (start = 바로 조사까지)
    // 앱 안 연속 촬영: STR.camera({ title, need, onShot(사진 약속, 번호, 시각), onDrop(번호) }) → File[] · null = 카메라를 못 씀. 개발 모드 = 늘 null
    camera: (opts) => (A.camera ? A.camera(opts) : Promise.resolve(null)),
    survey: () => A.survey(),               // 현장조사에서 열어 둔 조사 파일 {name, sheets} 또는 null
    query: (sql, params) => A.query(sql, params),   // 그 파일에 SELECT (읽기만) → [{…}] 또는 null
  };
  // [← 홈] 버튼 (data-str-close) 자동 연결
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-str-close]"); if (b) { e.preventDefault(); STR.close(); } });
  // target=_blank 바깥 링크 → STR.openUrl (모듈 iframe 안에서 사이트가 열려 갇히지 않게)
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[target="_blank"][href]'); if (!a || e.defaultPrevented) return;
    if (!/^https?:/i.test(a.href) || new URL(a.href).origin === location.origin) return;
    e.preventDefault(); STR.openUrl(a.href);
  });
})();
