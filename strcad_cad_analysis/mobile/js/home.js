// StrCAD — 홈 (v2.86)
//  · (v2.95) 모듈끼리 열기 STRHOST.openModule(id, data) / inbox() — 세 모듈 main 합침: 로그인 후 앱 고르기 — 현장조사 · 부재검토 · 기준확인 · 3D View
//  · (v2.94) 두 화면: view "apps" = 메인(앱 고르기 카드 4개) / view "pj" = 현장조사 메인(프로젝트, js/projects.js 의 PJ.render)
//          [현장조사] 카드 → 현장조사 메인, 현장조사 메인의 [⌂ 메인] → 메인. 로그인 직후 = 메인
//  · 현장조사 = 지금 앱 (이 index.html 그대로)
//  · 나머지 3개 = modules/<id>/index.html 을 전체 화면 iframe 으로 띄움 (같은 출처라 로그인 · 등급 공유)
//  · 모듈은 window.parent.STRHOST 로 앱 기능을 씀 → modules/_shared/host.js 가 감싸서 STR 로 제공
//    (모듈 쪽 규칙 · API 설명: modules/README.md)
"use strict";

const HOME = (() => {
  const APPS = [
    { id: "survey", name: "현장조사", sub: "검측점 · 사진 · 스케치 · 하중조사 · 기울기 · 전개도", tone: "blue", dept: "D",
      svg: '<path d="M9 4h6l1 2h3v14H5V6h3z"/><path d="M9 11h6M9 15h4"/>' },
    { id: "plan", name: "일정관리", sub: "업무홈 · 캘린더", tone: "teal", src: "modules/plan/index.html",
      svg: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M4 10h16M8 3v4M16 3v4M8 14h3M8 17h6"/>' },
    { id: "insp", name: "정기점검", sub: "용역관리 · 보고서 · 기성관리", tone: "rose", src: "modules/insp/index.html", dept: "I",
      svg: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>' },
    { id: "review", name: "부재검토", sub: "보 · 기둥 · 슬래브 · 벽 강도 검토", tone: "green", src: "modules/review/index.html",
      svg: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h8M8 11h2M12 11h2M16 11h0M8 15h2M12 15h2M8 18h8"/>' },
    { id: "code", name: "기준확인", sub: "KDS · KBC 조항 찾기 · 확인", tone: "amber", src: "modules/code/index.html",
      svg: '<path d="M4 5a2 2 0 0 1 2-2h12v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M9 7h6M9 11h5"/>' },
    { id: "view3d", name: "3D View", sub: "MIDAS 모델(MGT) 3D 로 보기", tone: "violet", src: "modules/view3d/index.html",
      svg: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>' },
  ];
  // 팀이 정해진 사람만: dept 가 다른 카드는 회색 (진단팀 = 정기점검, 점검팀 = 현장조사). 팀이 없거나 설계팀, 모든 부서를 보는 본부장 · 관리자 · 대표면 모두 열림
  const DEPT = { D: "진단팀", I: "정기점검팀" };
  const myDept = () => (window.TEAM && window.ACC && ACC.loggedIn && ACC.loggedIn() && ACC.status ? TEAM.dept(ACC.status.id) : "");
  const blocked = (a) => { const d = myDept(); return !!(a.dept && d && d !== "S" && a.dept !== d); };
  const $h = () => document.getElementById("home");
  let frame = null, cur = null, modBack = null, view = "apps";

  function svgIc(path) { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.innerHTML = path; return s; }
  function paint() {
    const h = $h(); if (!h) return;
    h.classList.toggle("hm-apps", view === "apps");
    if (view === "pj" && window.PJ) { PJ.render(); return; }           // 현장조사 메인 (프로젝트)
    h.classList.remove("pj-wide");
    if (window.TEAM) TEAM.start();                                      // 로그인한 사람이 바뀌었으면 팀 자료도 바꿈
    const st = (window.ACC && ACC.status) || {};
    const who = (window.ACC && ACC.loggedIn && ACC.loggedIn()) ? (st.name || "") : "";
    h.replaceChildren(
      el("div", { class: "hm-top" },
        el("img", { src: "img/logo.png", alt: "" }),
        el("div", { class: "hm-brand" }, el("b", {}, "StrCAD"), el("small", {}, "구조 현장 도구")),
        el("span", { class: "sp" }),
        el("button", { class: "hm-me", onclick: () => window.ACC && ACC.myInfo() }, ic("user", 17), el("span", {}, who || "내 정보"),
          window.ACC && ACC.isPro && ACC.isPro() ? el("i", { class: "acc-badge" }, "PRO") : "")),
      el("div", { class: "hm-grid" }, ...APPS.map((a) => { const no = blocked(a); return el("button", { class: "hm-card " + a.tone + (no ? " hm-no" : ""), "data-app": a.id, "aria-disabled": no ? "true" : null, onclick: () => open(a.id) },
        el("span", { class: "hm-ic" }, svgIc(a.svg)), el("b", {}, a.name), el("small", {}, a.sub), no ? el("i", {}, DEPT[a.dept] + " 전용") : ""); })),
      el("p", { class: "hm-foot" }, `© 2026 StrCAD${window.APP_VERSION ? " · v" + window.APP_VERSION : ""}`));
  }
  // show(v, list): list = 목록부터 (휴대폰). v 없으면 현장조사 메인(프로젝트) — 조사 화면에서 돌아올 때. "apps" = 메인
  function show(v, list) { const h = $h(); if (!h) return; view = v === "apps" ? "apps" : "pj"; if (window.SH && SH.exit) SH.exit(); if (window.PJ && typeof S !== "undefined" && S.cur) { PJ.focus(S.cur); PJ.summarize(); } if (list && window.PJ) PJ.toList(); paint(); h.classList.remove("hidden"); cur = null; }
  function hide() { const h = $h(); if (h) h.classList.add("hidden"); }
  const isShown = () => { const h = $h(); return !!h && !h.classList.contains("hidden"); };

  const inbox = {};                                   // (v2.95) 모듈끼리 열기로 넘긴 값 — 받는 모듈이 STR.inbox() 로 한 번 꺼냄
  // open(id, hash): hash = "#code=KDS 14 20 52" 처럼 모듈 주소 뒤에 붙일 글 (모듈끼리 열기)
  function open(id, hash) {
    const a = APPS.find((x) => x.id === id); if (!a) return;
    if (blocked(a)) { if (window.toast) toast(`${DEPT[a.dept]}만 쓰는 메뉴입니다`); return; }
    try { localStorage.setItem("home_last", id); } catch (e) { /* ignore */ }
    if (id === "survey") { show("pj", true); return; }                 // (v2.94) 현장조사 → 현장조사 메인 · (v2.112) 항상 프로젝트 목록부터
    closeModule(true);
    frame = el("iframe", { id: "modFrame", src: a.src + "?v=" + encodeURIComponent(window.APP_VERSION || "") + (hash ? (hash[0] === "#" ? hash : "#" + hash) : ""), title: a.name, allow: "fullscreen" });
    document.body.append(frame);
    cur = id; modBack = null;
  }
  function closeModule(quiet) {
    if (frame) { frame.remove(); frame = null; }
    modBack = null;
    if (!quiet) { cur = null; show(view); }
  }
  // 안드로이드 뒤로 버튼: 모듈 안 뒤로(모듈이 setBack 으로 등록) → 모듈 닫기 → 홈. true = 처리함
  function back() {
    if (frame) { try { if (modBack && modBack() === true) return true; } catch (e) { console.error(e); } closeModule(); return true; }
    return false;                                        // (프로젝트 화면 안 뒤로 = backInside())
  }
  // 홈이 보일 때 뒤로: 프로젝트 화면 안(만들기 창 · 상세) → 현장조사 메인 목록 → 메인. 메인에서는 false (두 번 눌러 종료)
  function backInside() {
    if (view === "pj") { if (window.PJ && PJ.back()) return true; show("apps"); return true; }
    return false;
  }

  const hasDb = () => typeof S !== "undefined" && !!S.db;      // S = app.js 의 상태 (const 라 window.S 아님)
  // ---------------------------------------------------------------- 모듈이 쓰는 앱 기능 (modules/_shared/host.js 가 감쌈)
  window.STRHOST = {
    api: 1,
    get version() { return window.APP_VERSION || ""; },
    native: !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform()),
    user() { const st = (window.ACC && ACC.status) || {}; return window.ACC && ACC.loggedIn() ? { name: st.name || "", email: st.email || "", login_id: st.login_id || "", org: st.org || "" } : null; },
    plan() { const L = window.ACC && ACC.lic; return L ? L.plan : null; },              // "pro" | "trial" | "expired" | null
    planText() { return window.ACC ? ACC.planTxt() : ""; },
    isPro() { return !!(window.ACC && ACC.isPro()); },
    canWork() { return !window.ACC || ACC.canWork(); },                                 // false = 뷰어 (체험 끝 · 정지 · 기기 초과)
    need(feature) { return !window.ACC || ACC.need(feature); },                        // 프로 기능 확인 (아니면 안내 창)
    myInfo() { if (window.ACC) ACC.myInfo(); },
    toast(msg, ms) { if (window.toast) toast(msg, ms); },
    close() { closeModule(); },
    setBack(fn) { modBack = typeof fn === "function" ? fn : null; },
    // (v2.95) 모듈끼리 열기: data 가 글이면 주소 뒤(#…)에 붙이고, 값(객체)이면 받는 모듈이 STR.inbox() 로 꺼냄
    openModule(id, data) {
      if (!APPS.some((x) => x.id === id && x.src)) return false;
      const hash = typeof data === "string" ? data : "";
      if (data != null && typeof data !== "string") inbox[id] = { from: cur, data };
      setTimeout(() => open(id, hash), 0);              // 부른 모듈(iframe) 안에서 바로 지우지 않도록 다음 차례에
      return true;
    },
    // (v2.95) 바깥 링크 → 앱 밖 브라우저 (앱: 큰 창에서 열면 Capacitor 가 기본 브라우저로 넘김 — projects.js 지도와 같은 길)
    openUrl(url) {
      const u = String(url || ""); if (!/^https?:\/\//i.test(u)) return false;
      window.open(u, "_blank", "noopener"); return true;
    },
    // 일정관리 · 정기점검이 같이 쓰는 팀 자료 (js/team.js)
    get team() { return window.TEAM || null; },
    get morning() { return window.MORN || null; },                                     // 아침 알림 (js/morning.js)
    // 현장조사 메인에서 그 건물을 골라 엶.  start = true 면 바로 그 건물의 현장조사까지 (조사가 없으면 시작 방법 고르는 창)
    openSurvey(pid, bid, start) { if (!window.PJ || !PJ.data.projects.some((p) => p.id === pid)) return false; setTimeout(() => { closeModule(true); PJ.focus({ pid, bid }); view = "pj"; cur = null; paint(); $h().classList.remove("hidden"); if (start && bid) PJ.startSurvey(pid, bid); }, 0); return true; },
    // 모듈에서 앱 안 연속 촬영 카메라 열기 (js/camera.js burst) → File[] 또는 null(카메라를 못 씀)
    camera(opts) { return window.CAM && CAM.supported() ? CAM.burst(opts || {}) : Promise.resolve(null); },
    inbox() { const v = cur && inbox[cur]; if (cur) delete inbox[cur]; return v || null; },   // {from, data} 또는 null
    // 모듈이 만든 파일(PDF 등) 내보내기 — 앱: 공유 창(저장 · 카카오톡 · 메일), 브라우저: 내려받기. bytes = Uint8Array
    async saveFile(name, bytes, mime) {
      const fname = String(name || "file").replace(/[\\/:*?"<>|]/g, "_");
      if (this.native && typeof nativeShare === "function") { await nativeShare(bytes, fname, fname); return true; }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([bytes], { type: mime || "application/octet-stream" })); a.download = fname;
      document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
      return true;
    },
    // 현장조사에서 열어 둔 조사 파일 (sql.js) — 읽기 전용 질의. 파일이 없으면 null
    survey() { return hasDb() ? { name: S.fileName || S.name || "", sheets: (S.sheets || []).map((x) => ({ id: x.id, name: x.name, lv: x.lv })) } : null; },
    query(sql, params) {
      if (!hasDb()) return null;
      if (!/^\s*(select|with|pragma)\b/i.test(String(sql))) throw new Error("읽기(SELECT)만 됩니다");
      return q(sql, params || []);
    },
  };

  // 앱 버전 (안드로이드 앱 = 설치된 버전)
  try { const A = window.Capacitor && Capacitor.Plugins && Capacitor.Plugins.App; if (A && A.getInfo) A.getInfo().then((i) => { window.APP_VERSION = i.version; paint(); }).catch(() => {}); } catch (e) { /* ignore */ }
  // 메뉴에 '홈' 항목
  const mh = document.getElementById("miHome");
  if (mh) mh.onclick = () => { document.getElementById("menu").classList.remove("show"); if (S.db && S.cur) LEAVE.go(); else show(); };
  if (window.TEAM) { TEAM.start(); let d0 = myDept(); TEAM.on(() => { const d = myDept(); if (d !== d0) { d0 = d; if (view === "apps" && isShown()) paint(); } }); }
  paint();
  return { show, hide, open, back, backInside, closeModule, isShown, paint, get current() { return cur; }, get view() { return view; }, APPS };
})();
window.HOME = HOME;
