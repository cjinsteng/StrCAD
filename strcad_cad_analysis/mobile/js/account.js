// StrCAD 현장조사 — 계정 (v2.82): 구글 로그인 · 베이직/프로 · 쿠폰 · 회사 명단 · 관리자
//  · 로그인 = 안드로이드 구글 계정 선택(Credential Manager, StrGoogleAuth 플러그인) → Supabase Auth(id_token)
//  · 등급 = 서버(Supabase, server/supabase/01_strcad_account.sql)가 정하고, 이용권(license)은 서버가 Ed25519 로 서명
//    → 앱은 공개 키로 확인해 현장 오프라인에서도 며칠(기본 3일) 등급 유지
//  · 프로 잠금(enforce)은 관리자가 켤 때까지 꺼짐 = 모두 모든 기능 사용 (켜면 프로 기능은 프로만)
//  · (v2.99) 회원 목록 = 등급 · 남은 기간 · 이름 · 소속(색), 회원별 [수정요청] → 회원 앱에 확인 창, 관리자 지정은 설정 › 관리자 변경
//  · (v2.85) 가입은 구글로 → 아이디 · 비밀번호를 만들고 다음부터 아이디 · 비밀번호로 로그인. 성함 · 생년월일 · 휴대폰은 변경 요청 → 관리자 승인
//  · (v2.84) 가입 정보(성함 · 생년월일 · 회사 · 휴대폰 · 행사 안내 동의) 필수 입력, 기기 수 제한(베이직 1대 · 프로 2대, 다른 기기 빼기는 30일 3번)
//  · (v2.83) 가입 필수 · 가입 후 무료 체험(기본 14일, 베이직) → 끝나면 '체험 종료' = 뷰어(보기 · 저장 · 공유만), 쿠폰 · 회사 명단으로 프로
"use strict";

const ACC = (() => {
  const CFG = {
    url: "https://badacceioyimzjszakox.supabase.co",
    key: "sb_publishable_9DOM_Nvm2OK9dMz04VHKsA_F1ytla3J",
    gweb: "1001422500912-muih38bam33gn67389m16o2k0d3jcg6l.apps.googleusercontent.com",
    licPub: "kvUQOau1h1lVphnmT4W55xJLKYaHLazwmPUYQjd3TV4=",
    privacy: "https://cjinsteng.github.io/StrCAD/privacy.html",
  };
  const LS = {
    get(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; } },
    set(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ignore */ } },
  };
  let sess = LS.get("acc_sess");            // {access_token, refresh_token, expires_at, user:{id,email,name}}
  let licTok = LS.get("acc_lic");           // 서명된 이용권
  let status = LS.get("acc_status");        // 마지막으로 받은 상태
  let pub = LS.get("acc_pub") || { enforce: "0", offline_days: "3" };
  const hooks = { fetch: (...a) => fetch(...a), plugin: null };      // 시험용
  const plugin = () => hooks.plugin || (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StrGoogleAuth) || null;
  const nowSec = () => Math.floor(Date.now() / 1000);
  const closeModal = () => $("#modal").classList.remove("show");

  // ------------------------------------------------------------------ 서버
  async function http(path, opt = {}) {
    const { method = "POST", body, auth = true, timeout = 15000 } = opt;
    if (auth) await ensureFresh();
    const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), timeout);
    try {
      const h = { apikey: CFG.key, "Content-Type": "application/json" };
      if (auth && sess) h.Authorization = "Bearer " + sess.access_token;
      const r = await hooks.fetch(CFG.url + path, { method, headers: h, body: body == null ? undefined : JSON.stringify(body), signal: ctl.signal });
      const txt = await r.text(); let j = null;
      try { j = txt ? JSON.parse(txt) : null; } catch (e) { j = { message: txt }; }
      if (!r.ok) { const e = new Error((j && (j.error_description || j.msg || j.message || j.error)) || "HTTP " + r.status); e.status = r.status; e.data = j; throw e; }
      return j;
    } catch (e) {
      if (e.name === "AbortError" || e instanceof TypeError) { const x = new Error("인터넷에 연결할 수 없습니다"); x.offline = true; throw x; }
      throw e;
    } finally { clearTimeout(t); }
  }
  const rpc = (fn, args) => http(`/rest/v1/rpc/${fn}`, { body: args || {} });
  function saveSession(r) {
    const u = r.user || (sess && sess.user) || {};
    sess = { access_token: r.access_token, refresh_token: r.refresh_token, expires_at: r.expires_at || nowSec() + (r.expires_in || 3600),
      user: { id: u.id, email: u.email, name: (u.user_metadata && (u.user_metadata.full_name || u.user_metadata.name)) || (sess && sess.user && sess.user.name) || "" } };
    LS.set("acc_sess", sess);
  }
  let refreshing = null;
  async function ensureFresh() {
    if (!sess || sess.expires_at - 90 > nowSec()) return;
    if (!refreshing) refreshing = (async () => {
      try { saveSession(await http("/auth/v1/token?grant_type=refresh_token", { auth: false, body: { refresh_token: sess.refresh_token } })); }
      catch (e) { if (!e.offline && (e.status === 400 || e.status === 401)) { clearLogin(); toast("로그인이 만료되었습니다 — 다시 로그인하세요", 3000); } throw e; }
      finally { refreshing = null; }
    })();
    return refreshing;
  }

  // ------------------------------------------------------------------ 이용권 (서명 확인 · 오프라인)
  const b64u = (s) => { s = s.replace(/-/g, "+").replace(/_/g, "/"); while (s.length % 4) s += "="; return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); };
  const utf8 = (s) => new TextEncoder().encode(s), unutf8 = (u) => new TextDecoder().decode(u);
  let pubKey = null;
  function parseLic(tok) {
    if (!tok || !window.nacl) return null;
    try {
      const [b, s] = String(tok).split("."); if (!b || !s) return null;
      if (!pubKey) pubKey = Uint8Array.from(atob(CFG.licPub), (c) => c.charCodeAt(0));
      if (!window.nacl.sign.detached.verify(utf8(b), b64u(s), pubKey)) return null;
      return JSON.parse(unutf8(b64u(b)));
    } catch (e) { return null; }
  }
  function lic() {
    const L = parseLic(licTok); if (!L) return null;
    if (sess && sess.user && L.sub !== sess.user.id) return null;
    if (L.dev && devC && devC.id && L.dev !== devC.id) return null;          // (v2.84) 다른 기기에서 받은 이용권
    return L;
  }
  // (v2.84) 이 기기 번호: 안드로이드 = ANDROID_ID 를 SHA-256 (앱을 지웠다 깔아도 같음), 그 밖 = 무작위 (한 번 만들고 저장)
  let devC = LS.get("acc_dev");             // {id, label}
  async function myDev() {
    if (devC && devC.id) return devC;
    let id = "", label = "";
    const P = plugin();
    try { if (P && P.deviceInfo) { const r = await P.deviceInfo(); if (r && r.id) { id = (await sha256hex("strcad-dev:" + r.id)).slice(0, 40); label = r.model || ""; } } } catch (e) { /* 무작위로 */ }
    if (!id) id = "w" + hex(crypto.getRandomValues(new Uint8Array(16)));
    if (!label) label = NATIVE ? "Android" : /Android/i.test(navigator.userAgent) ? "Android 브라우저" : /iPhone|iPad/i.test(navigator.userAgent) ? "iOS 브라우저" : "PC 브라우저";
    devC = { id, label }; LS.set("acc_dev", devC); return devC;
  }
  let devBlock = null;                      // 기기 수 초과 정보 (서버가 409 로 알려줌)
  // 가입 마무리가 필요한가 (가입 정보 · 아이디 · 비밀번호 중 빠진 것) — 옛 서버(칸 없음 = undefined)면 묻지 않음
  const needProfile = () => loggedIn() && !!status && (status.profile_ok === false || status.login_id === null || status.has_pw === false);
  function clockOk(L) {                       // 기기 날짜를 되돌리면 이용권 무효
    const n = nowSec(), mx = +(LS.get("acc_maxt") || 0);
    if (L && n < L.iat - 600) return false;
    if (n < mx - 3600) return false;
    if (n > mx) LS.set("acc_maxt", n);
    return true;
  }
  function isPro() { const L = lic(); return !!(L && L.plan === "pro" && L.exp > nowSec() && clockOk(L)); }
  // 입력할 수 있나 (잠금이 켜졌을 때: 프로 · 무료 체험 중만) — 아니면 뷰어(보기 · 저장 · 공유)
  function canWork() {
    if (needProfile()) return false;          // (v2.84) 가입 정보 입력 전
    if (devBlock && loggedIn()) return false; // (v2.84) 기기 수 초과 (서버가 잠금 켜짐일 때만 알려줌)
    if (!enforced()) return true;
    const L = lic();
    return !!(L && (L.plan === "pro" || L.plan === "trial") && L.exp > nowSec() && clockOk(L));
  }
  const daysLeft = (iso) => Math.max(0, Math.ceil((Date.parse(iso) - Date.now()) / 864e5));
  function enforced() { const L = lic(); return String((L && L.enf) || pub.enforce || "0") === "1" || String(pub.enforce) === "1"; }
  function loggedIn() { return !!(sess && sess.user && sess.user.id); }
  function isAdmin() { const L = lic(); return !!((L && L.adm && L.exp > nowSec()) || (status && status.is_admin && loggedIn())); }
  function planTxt() {
    const L = lic();
    if (!loggedIn()) return "로그인 안 함 · 베이직";
    if (!L) return "확인 필요";
    if (L.plan === "trial") return `베이직 · 무료 체험${L.tu ? ` ~${String(L.tu).slice(5, 10).replace("-", "/")} (${daysLeft(L.tu)}일 남음)` : ""}`;
    if (L.plan !== "pro") return L.src === "revoked" ? "이용 정지" : "무료 체험 끝";
    const src = { admin: "관리자", company: "회사", coupon: "쿠폰" }[L.src] || "";
    const pu = L.src === "coupon" && L.pu ? ` ~${String(L.pu).slice(0, 10)}` : "";
    return `프로${src ? " (" + src + ")" : ""}${pu}`;
  }

  function setPub(o) { pub = { enforce: String(o.enforce || "0"), offline_days: String(o.offline_days || "3"), trial_days: String(o.trial_days || "14") }; LS.set("acc_pub", pub); }
  async function refreshLicense(extra) {
    if (!loggedIn()) return null;
    const d = await myDev();
    let j;
    try { j = await http("/functions/v1/license", { body: Object.assign({}, extra || {}, { dev: d.id, dev_label: d.label }) }); }
    catch (e) {
      if (e.status === 409 && e.data && e.data.device) {           // 기기 수 초과 → 이용권 지우고 뷰어 + 기기 고르기
        devBlock = e.data.device; licTok = null; LS.set("acc_lic", null);
        if (e.data.status) { status = e.data.status; LS.set("acc_status", status); setPub(status); }
        lockShown = false; applyLock();
        e.devLimit = true;
      }
      throw e;
    }
    devBlock = null;
    if (!parseLic(j.license)) throw new Error("이용권 서명이 맞지 않습니다 (앱을 최신으로 업데이트하세요)");
    licTok = j.license; status = j.status; LS.set("acc_lic", licTok); LS.set("acc_status", status);
    if (status) setPub(status);
    if (status && status.name) { try { localStorage.setItem("inspector", status.name); } catch (e) { /* ignore */ } if (window.showInspector) showInspector(); }
    applyLock();
    return status;
  }
  async function fetchPublic() {
    try { const j = await http("/rest/v1/rpc/app_public", { auth: false, body: {} }); if (j) { pub = { enforce: String(j.enforce || "0"), offline_days: String(j.offline_days || "3"), trial_days: String(j.trial_days || "14") }; LS.set("acc_pub", pub); } }
    catch (e) { /* 오프라인 = 마지막 값 */ }
  }
  let lastBg = 0;
  async function background() {           // 앱을 열 때 · 1시간마다: 등급 · 기기 다시 확인 (퇴사 처리 · 쿠폰 반영 · 다른 기기에서 빠짐)
    lastBg = Date.now();
    if (loggedIn()) { try { await refreshLicense(); } catch (e) { /* 오프라인 = 저장된 이용권 */ } }
    else await fetchPublic();
    applyLock();
    setupNotice();
  }

  // ------------------------------------------------------------------ 로그인 · 로그아웃
  const hex = (u) => [...u].map((b) => b.toString(16).padStart(2, "0")).join("");
  async function sha256hex(s) { return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", utf8(s)))); }
  async function signIn() {
    const P = plugin();
    if (!P) { alert("구글 로그인은 안드로이드 앱(StrCAD 현장조사)에서만 됩니다."); return false; }
    const raw = hex(crypto.getRandomValues(new Uint8Array(24)));
    let g;
    try { g = await P.signIn({ clientId: CFG.gweb, nonce: await sha256hex(raw) }); }
    catch (e) {
      const m = String((e && (e.message || e)) || "");
      if (e && e.code === "CANCELED") return false;
      if ((e && e.code === "NO_CREDENTIAL") || /NoCredential/i.test(m)) { alert("이 기기에 구글 계정이 없습니다.\n휴대폰 설정 › 계정에서 구글 계정을 추가한 뒤 다시 해 주세요."); return false; }
      alert("구글 로그인 실패\n" + m + (/10|DEVELOPER/i.test(m) ? "\n\n(앱 서명 SHA-1 이 Google Cloud 에 등록되지 않았을 수 있습니다 — 안내서 2-4 · 2-5)" : ""));
      return false;
    }
    try {
      const r = await withBusy("로그인 중…", () => http("/auth/v1/token?grant_type=id_token", { auth: false, body: { provider: "google", id_token: g.idToken, nonce: raw } }));
      saveSession(r);
      if (!sess.user.name && g.name) sess.user.name = g.name;
      try { await withBusy("등급 확인 중…", () => refreshLicense({ name: status && status.name ? null : g.name || null })); }
      catch (e) { if (!e.devLimit) throw e; return true; }          // 기기 수 초과 = 로그인은 됨, 기기 고르기 화면
      if (needProfile()) return true;                               // 가입 정보 입력 화면은 applyLock 이 띄움
      toast(`${(status && status.name) || g.email} · ${planTxt()}`, 2600);
      return true;
    } catch (e) { alert("로그인 실패: " + (e.message || e)); return false; }
  }
  // (v2.85) 아이디 · 비밀번호 로그인: 서버가 비밀번호를 확인하고 로그인 이메일을 알려줌 → Supabase 비밀번호 로그인
  async function signInPw(login, pw) {
    const r = await http("/rest/v1/rpc/login_lookup", { auth: false, body: { p_login: login, p_pw: pw } });
    if (r && r.error) throw new Error(r.error);
    let t;
    try { t = await http("/auth/v1/token?grant_type=password", { auth: false, body: { email: r.email, password: pw } }); }
    catch (e) { if (e.offline) throw e; throw new Error(/confirm/i.test(e.message) ? "이메일 확인이 필요한 계정입니다 — 관리자에게 문의하세요" : "로그인 실패: " + e.message); }
    saveSession(t);
    try { localStorage.setItem("acc_lastid", login); } catch (e) { /* ignore */ }
    try { await refreshLicense(); } catch (e) { if (!e.devLimit) throw e; }
    return true;
  }
  const pwRule = (pw) => (pw.length < 8 || pw.length > 64 ? "비밀번호는 8~64자" : !/[A-Za-z]/.test(pw) || !/\d/.test(pw) ? "비밀번호는 영문과 숫자를 섞어 주세요" : null);
  async function setPassword(pw) {
    try { await http("/auth/v1/user", { method: "PUT", body: { password: pw } }); }
    catch (e) {
      const m = String(e.message || e);
      if (e.offline) throw e;
      if (/different/i.test(m)) throw new Error("지금 비밀번호와 같습니다 — 다른 비밀번호를 넣어 주세요");
      if (/reauth|nonce/i.test(m)) throw new Error("서버 설정 확인 필요: Supabase › Authentication › Email › 'Secure password change' 를 꺼 주세요");
      if (/at least|short|weak/i.test(m)) throw new Error("비밀번호가 너무 짧거나 쉽습니다");
      throw new Error("비밀번호 저장 실패: " + m);
    }
  }
  function clearLogin() {
    dropNotice();
    sess = null; licTok = null; status = null; devBlock = null;
    LS.set("acc_sess", null); LS.set("acc_lic", null); LS.set("acc_status", null);
    paintBadge();
  }
  async function signOut(toStart) {
    if (loggedIn()) {                         // (v2.84) 이 기기 자리 비우기 (인터넷 없으면 그냥 로그아웃)
      try { const d = await myDev(); await Promise.race([rpc("release_device", { p_dev: d.id }), new Promise((r) => setTimeout(r, 3000))]); } catch (e) { /* 오프라인 */ }
      http("/auth/v1/logout", { body: {} }).catch(() => {});
    }
    const P = plugin(); if (P && P.signOut) P.signOut().catch(() => {});
    clearLogin();
    try { localStorage.setItem("offlineStart", "0"); } catch (e) { /* ignore */ }
    toast("로그아웃");
    if (toStart) startScreen(true);
  }

  // ------------------------------------------------------------------ 프로 기능 확인
  function need(feature) {
    if (!enforced() || isPro()) return true;
    if (!canWork()) { lockedPrompt(); return false; }
    paywall(feature);
    return false;
  }
  // 체험 종료 · 이용 중지 · 이용권 기간 지남 → 뷰어로, 안내
  function lockedPrompt() {
    if (needProfile()) { profileForm(true); return; }
    if (devBlock && loggedIn()) { deviceChooser(); return; }
    const L = lic(), stale = L && (L.plan === "pro" || L.plan === "trial") && L.exp <= nowSec();
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      b.append(el("h3", {}, stale ? "⏳ 이용권 확인 필요" : L && L.src === "revoked" ? "⛔ 이용 정지" : "⏰ 무료 체험이 끝났습니다"),
        el("p", {}, stale ? "저장된 이용권 기간이 지났습니다. 인터넷에 연결한 뒤 [다시 확인]을 누르세요."
          : L && L.src === "revoked" ? "관리자가 이용을 정지했습니다. 관리자에게 문의하세요."
          : "계속 입력하려면 쿠폰을 등록하거나, 회사 직원이면 관리자에게 회사 명단 등록을 요청하세요."),
        el("p", { class: "small" }, "지금은 뷰어입니다 — 조사 파일을 열어 보고, 저장 · 공유 · 내보내기는 할 수 있습니다."),
        el("div", { class: "btns" },
          loggedIn() ? el("button", { class: "b gray", onclick: async () => { try { await withBusy("확인 중…", () => refreshLicense()); closeModal(); applyLock(); toast(planTxt()); } catch (e) { alert(e.message || e); } } }, "다시 확인") : "",
          el("span", { class: "sp" }),
          loggedIn() ? el("button", { class: "b ok", onclick: () => { closeModal(); couponSheet(); } }, "쿠폰 등록")
            : el("button", { class: "b ok", onclick: async () => { closeModal(); if (await signIn()) applyLock(); } }, "Google로 로그인")));
    });
  }
  let lockShown = false, trialTold = "", forcedView = false;
  function applyLock() {
    const ok = canWork();
    document.body.classList.toggle("acc-locked", !ok);
    if (!ok) {
      if (window.setViewOnly && !S.viewOnly) { setViewOnly(true); forcedView = true; }
      const login = $("#login"), onStart = login && !login.classList.contains("hidden");
      if (!lockShown && !onStart) { lockShown = true; setTimeout(lockedPrompt, 400); }
    } else {
      lockShown = false;
      if (forcedView) { forcedView = false; if (S.viewOnly && window.setViewOnly) setViewOnly(false); }      // 쿠폰 등록 등으로 풀리면 편집으로 되돌림
    }
    const L = lic();
    if (ok && enforced() && L && L.plan === "trial" && L.tu && daysLeft(L.tu) <= 3) {
      const k = new Date().toDateString(); if (trialTold !== k) { trialTold = k; toast(`무료 체험 ${daysLeft(L.tu)}일 남음 — 메뉴 › 내 정보 · 쿠폰`, 3500); }
    }
    paintBadge();
    maybeSuggest();
    return ok;
  }
  function paywall(feature) {
    sheet((b) => {
      const L = lic(), expired = L && L.plan === "pro" && L.exp <= nowSec();
      b.append(el("h3", {}, "⭐ 프로 기능"), el("p", {}, el("b", {}, feature), " 은(는) 프로 등급에서 쓸 수 있습니다."),
        el("p", { class: "small" }, `지금: ${planTxt()}`),
        expired ? el("p", { class: "small acc-warn" }, "저장된 이용권 기간이 지났습니다. 인터넷에 연결한 뒤 [다시 확인]을 누르세요.") : "",
        el("div", { class: "btns" },
          loggedIn() ? el("button", { class: "b gray", onclick: async () => { try { await withBusy("확인 중…", () => refreshLicense()); closeModal(); toast(planTxt()); } catch (e) { alert(e.message || e); } } }, "다시 확인") : "",
          el("span", { class: "sp" }),
          !loggedIn() ? el("button", { class: "b ok", onclick: async () => { closeModal(); if (await signIn() && !isPro()) myInfo(); } }, "Google로 로그인")
            : el("button", { class: "b ok", onclick: () => { closeModal(); couponSheet(); } }, "쿠폰 등록")));
    });
  }

  // ------------------------------------------------------------------ (v2.84) 가입 정보
  const fmtPhone = (v) => { const d = String(v || "").replace(/\D/g, "").slice(0, 11);
    return d.length < 4 ? d : d.length < 8 ? d.slice(0, 3) + "-" + d.slice(3) : d.length === 11 ? `${d.slice(0, 3)}-${d.slice(3, 7)}-${d.slice(7)}` : `${d.slice(0, 3)}-${d.slice(3, 6)}-${d.slice(6)}`; };
  const birthTxt = (iso) => (iso ? String(iso).slice(0, 10).replace(/-/g, ".") : "");
  // (v2.87) 소속: 회사 · 개인 · 학생 (+ 회사 / 학교 이름)
  const ORG_T = { company: "회사", personal: "개인", student: "학생" };
  const orgTxt = (t, org, dept) => (t === "personal" ? "개인" : t === "student" ? `학생 · ${org || ""}${dept ? " · " + dept : ""}` : t === "company" ? `회사 · ${org || ""}` : org || "");
  // (v2.88) 학생 = 학교 + 학과 따로
  function orgPicker(type0, org0, dept0) {
    let type = type0 || "";
    const name = el("input", { type: "text", class: "sk-input", value: type0 && type0 !== "personal" ? org0 || "" : "", autocomplete: "organization" });
    const dept = el("input", { type: "text", class: "sk-input", value: type0 === "student" ? dept0 || "" : "", placeholder: "학과 (예: 건축공학과)" });
    const seg = el("div", { class: "acc-seg" });
    const paint = () => {
      seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.t === type));
      name.style.display = type === "company" || type === "student" ? "" : "none";
      dept.style.display = type === "student" ? "" : "none";
      name.placeholder = type === "student" ? "학교 (예: 서울대학교)" : "회사 이름";
    };
    Object.entries(ORG_T).forEach(([k, t]) => seg.append(el("button", { type: "button", "data-t": k, onclick: () => { type = k; paint(); if (k !== "personal") name.focus(); } }, t)));
    paint();
    const box = el("div", { class: "acc-orgpick" }, seg, name, dept);
    return {
      el: box, input: name, deptInput: dept,
      get type() { return type; }, get org() { return type === "personal" ? "개인" : name.value.trim(); },
      get dept() { return type === "student" ? dept.value.trim() : null; },
      check() {
        if (!type) return "소속(회사 · 개인 · 학생)을 골라 주세요";
        if (type !== "personal" && !name.value.trim()) return type === "student" ? "학교 이름을 넣어 주세요" : "회사 이름을 넣어 주세요";
        if (type === "student" && !dept.value.trim()) return "학과를 넣어 주세요";
        return null;
      },
    };
  }
  // (v2.88) 비슷한 소속 이름 알아보기 — (주) · 주식회사 · 띄어쓰기 · 끝의 '엔지니어링' 등을 빼고 비교
  const CORP_RE = /\(주\)|㈜|주식회사|\(유\)|유한회사|\(사\)|사단법인|\(재\)|재단법인|co\.?,?\s*ltd\.?|inc\.?|corp\.?/gi;
  const ORG_SUF = ["엔지니어링", "engineering", "eng", "기술사사무소", "건축사사무소", "사무소", "컨설턴트", "컨설팅", "consultant", "consulting", "기술단", "학교"];
  function orgCore(v) {
    let t = String(v || "").toLowerCase().replace(CORP_RE, "").replace(/[\s()[\]·.,\-_'"]/g, "");
    for (let again = true; again;) { again = false; for (const x of ORG_SUF) if (t.length > x.length + 1 && t.endsWith(x)) { t = t.slice(0, -x.length); again = true; } }
    return t;
  }
  function lev1(a, b) {               // 글자 하나만 다른가 (편집거리 ≤ 1)
    if (Math.abs(a.length - b.length) > 1) return false;
    let i = 0, j = 0, e = 0;
    while (i < a.length && j < b.length) { if (a[i] === b[j]) { i++; j++; continue; } if (++e > 1) return false; if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; } }
    return e + (a.length - i) + (b.length - j) <= 1;
  }
  function orgSimilar(a, b) {
    const x = orgCore(a), y = orgCore(b);
    if (!x || !y) return false;
    if (x === y) return true;
    const sh = x.length < y.length ? x : y, lg = sh === x ? y : x;
    if (sh.length >= 2 && lg.startsWith(sh)) return true;
    if (sh.length >= 3 && lg.includes(sh)) return true;
    return sh.length >= 4 && lev1(x, y);
  }
  // 하위 창의 '뒤로' (버튼 · 안드로이드 뒤로 버튼 같이 씀)
  const setBack = (fn) => { $("#modal")._back = fn; };
  const backBtn = (fn) => el("button", { class: "b gray", onclick: fn }, "← 뒤로");

  // (v2.86) 생년월일 고르기 — 년 · 월 · 일 바퀴를 위아래로 끌어서 (다른 앱처럼). 확인 = "YYYY-MM-DD", 취소 = null
  function wheelDate(cur) {
    return new Promise((done) => {
      const now = new Date(), maxY = now.getFullYear() - 14, minY = 1920, IH = 44;
      let [y, m, d] = /^\d{4}-\d{2}-\d{2}/.test(cur || "") ? String(cur).slice(0, 10).split("-").map(Number) : [1990, 1, 1];
      y = Math.min(maxY, Math.max(minY, y));
      const dim = () => new Date(y, m, 0).getDate();
      const title = el("div", { class: "wd-title" });
      const age = () => { let a = now.getFullYear() - y; if (now.getMonth() + 1 < m || (now.getMonth() + 1 === m && now.getDate() < d)) a--; return a; };
      const paint = () => { title.textContent = `${y}년 ${m}월 ${d}일 (만 ${age()}세)`; };
      const mk = (vals, get, set, fmt) => {
        const c = el("div", { class: "wd-col" });
        const fill = () => {
          c.replaceChildren(el("div", { class: "wd-pad" }), ...vals().map((v) => el("div", { class: "wd-it" + (v === get() ? " on" : ""), "data-v": v, onclick: () => c.scrollTo({ top: vals().indexOf(v) * IH, behavior: "smooth" }) }, fmt(v))), el("div", { class: "wd-pad" }));
          c.scrollTop = Math.max(0, vals().indexOf(get())) * IH;
        };
        let t = null;
        c.addEventListener("scroll", () => {
          clearTimeout(t);
          t = setTimeout(() => {
            const vs = vals(), i = Math.max(0, Math.min(vs.length - 1, Math.round(c.scrollTop / IH)));
            if (vs[i] !== get()) { set(vs[i]); c.querySelectorAll(".wd-it").forEach((e) => e.classList.toggle("on", +e.dataset.v === vs[i])); }
          }, 90);
        });
        return { c, fill };
      };
      const range = (a, b, step = 1) => { const r = []; for (let i = a; step > 0 ? i <= b : i >= b; i += step) r.push(i); return r; };
      let D;
      const fixDay = () => { if (d > dim()) d = dim(); D.fill(); paint(); };
      const Y = mk(() => range(maxY, minY, -1), () => y, (v) => { y = v; fixDay(); }, (v) => v + "년");
      const M = mk(() => range(1, 12), () => m, (v) => { m = v; fixDay(); }, (v) => v + "월");
      D = mk(() => range(1, dim()), () => d, (v) => { d = v; paint(); }, (v) => v + "일");
      const close = (v) => { ov.remove(); done(v); };
      const ov = el("div", { class: "wd-ov", onclick: (e) => { if (e.target === ov) close(null); } },
        el("div", { class: "wd-box" }, el("div", { class: "wd-head" }, el("b", {}, "생년월일"), title),
          el("div", { class: "wd-wheels" }, el("div", { class: "wd-band" }), Y.c, M.c, D.c),
          el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => close(null) }, "취소"), el("span", { class: "sp" }),
            el("button", { class: "b ok", onclick: () => close(`${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`) }, "확인"))));
      document.body.append(ov);
      Y.fill(); M.fill(); D.fill(); paint();
    });
  }
  // 생년월일 칸: 눌러서 바퀴로 고름, 값은 "1990.01.01"
  function birthField(iso) {
    const f = el("input", { type: "text", class: "sk-input wd-field", readonly: "", placeholder: "눌러서 고르기 (년 · 월 · 일)", value: iso ? birthTxt(iso) : "" });
    f.addEventListener("click", async () => {
      const cur = f.value ? f.value.replace(/\./g, "-") : "";
      const v = await wheelDate(cur); if (v) { f.value = birthTxt(v); f.dispatchEvent(new Event("change")); }
    });
    return f;
  }

  // 가입 마무리 (처음 가입 · 옛 가입자): 아이디 · 비밀번호 · 가입 정보 중 빠진 것만 묻고, 다 넣기 전에는 닫히지 않음
  function profileForm() {
    $("#menu").classList.remove("show");
    const st0 = status || {};
    const needInfo = st0.profile_ok === false, needId = !st0.login_id, needPw = st0.has_pw === false;
    sheet((b0) => {
      $("#modal").dataset.lock = "1";
      const b = el("div", { class: "acc-sheet acc-prof" }); b0.append(b);
      const inp = (o) => el("input", Object.assign({ class: "sk-input" }, o));
      const lg = inp({ type: "text", value: "", placeholder: "영문 소문자 · 숫자 4~20자", autocapitalize: "none", autocomplete: "username", spellcheck: "false" });
      lg.addEventListener("input", () => { lg.value = lg.value.toLowerCase().replace(/[^a-z0-9_]/g, ""); });
      const pw1 = inp({ type: "password", placeholder: "영문 + 숫자 8자 이상", autocomplete: "new-password" });
      const pw2 = inp({ type: "password", placeholder: "한 번 더", autocomplete: "new-password" });
      const nm = inp({ type: "text", value: st0.name || (sess && sess.user.name) || "", placeholder: "홍길동", autocomplete: "name" });
      const bd = birthField("");
      const og = orgPicker(st0.org_type || "", st0.org || "", st0.org_dept || "");
      const ph = inp({ type: "tel", inputmode: "numeric", value: "", placeholder: "010-1234-5678", autocomplete: "tel" });
      ph.addEventListener("input", () => { ph.value = fmtPhone(ph.value); });
      const ag = el("input", { type: "checkbox" }), mk = el("input", { type: "checkbox" });
      const msg = el("div", { class: "acc-msg" });
      const err = (t, f) => { msg.textContent = t; msg.className = "acc-msg err"; if (f) f.focus(); return false; };
      const save = async () => {
        msg.textContent = ""; msg.className = "acc-msg";
        let birth = null;
        if (needId && !/^[a-z][a-z0-9_]{3,19}$/.test(lg.value)) return err("아이디: 영문 소문자로 시작, 영문 소문자 · 숫자 · _ 4~20자", lg);
        if (needPw) { const r = pwRule(pw1.value); if (r) return err(r, pw1); if (pw1.value !== pw2.value) return err("비밀번호 확인이 다릅니다", pw2); }
        if (needInfo) {
          const d8 = bd.value.replace(/\D/g, "");
          if (nm.value.trim().length < 2) return err("성함을 넣어 주세요", nm);
          if (!/^(19|20)\d{6}$/.test(d8)) return err("생년월일을 골라 주세요 (칸을 누르면 년 · 월 · 일 바퀴)", bd);
          birth = `${d8.slice(0, 4)}-${d8.slice(4, 6)}-${d8.slice(6)}`;
          if (isNaN(Date.parse(birth))) return err("생년월일을 확인해 주세요", bd);
          const oe = og.check(); if (oe) return err(oe, og.type ? og.input : null);
          if (!/^01[016789]\d{7,8}$/.test(ph.value.replace(/\D/g, ""))) return err("휴대폰 번호를 확인해 주세요", ph);
          if (!ag.checked) return err("개인정보 수집 · 이용에 동의해 주세요 (필수)");
          if (!confirm(`성함 ${nm.value.trim()}\n생년월일 ${birthTxt(birth)}\n휴대폰 ${ph.value}\n소속 ${orgTxt(og.type, og.org, og.dept)}\n\n이 네 가지는 가입 후 직접 바꿀 수 없습니다 (변경 요청 → 관리자 승인). 맞습니까?`)) return false;
        }
        try {
          await withBusy("저장 중…", async (bz) => {
            let r = null;
            if (needInfo) r = await rpc("save_profile", { p_name: nm.value.trim(), p_birth: birth, p_phone: ph.value, p_org: og.org, p_org_type: og.type, p_org_dept: og.dept, p_marketing: mk.checked, p_login: needId ? lg.value : null });
            else if (needId) r = await rpc("set_login_id", { p_login: lg.value });
            if (r && r.error) throw new Error(r.error);
            if (needPw) { bz.set("비밀번호 저장 중…"); await setPassword(pw1.value); }
            bz.set("등급 확인 중…");
            try { await refreshLicense(); } catch (e) { if (!e.devLimit && !e.offline) throw e; }
          });
          try { if (needId) localStorage.setItem("acc_lastid", lg.value); } catch (e) { /* ignore */ }
          if (needProfile()) { profileForm(); return; }           // 아직 빠진 것 (예: 비밀번호 저장 실패 후 다시)
          delete $("#modal").dataset.lock; closeModal(); lockShown = false; applyLock();
          toast(needInfo ? `가입 완료 · 다음부터 아이디 ${(status && status.login_id) || ""} 로 로그인 · ${planTxt()}` : "아이디 · 비밀번호를 만들었습니다", 3200);
        } catch (e) { err(e.offline ? "인터넷 연결이 필요합니다" : e.message || String(e)); }
      };
      const row = (t, f, note) => el("label", { class: "acc-f" }, el("span", {}, t), f, note ? el("small", {}, note) : "");
      b.append(el("h3", {}, needInfo ? "📝 회원 가입" : "🔑 아이디 · 비밀번호 만들기"),
        el("p", { class: "small" }, `${(sess && sess.user.email) || ""} — ${needInfo ? "처음 한 번만 넣으면 됩니다." : "다음부터 아이디 · 비밀번호로 로그인합니다."}`));
      // 로그인 정보: 아이디 바로 아래 비밀번호 · 확인 (한 상자)
      if (needId || needPw) {
        const box = el("div", { class: "acc-box" }, el("div", { class: "grp" }, "로그인 정보"));
        box.append(needId ? row("아이디", lg) : row("아이디", inp({ type: "text", value: st0.login_id || "", disabled: "" })));
        if (needPw) box.append(row("비밀번호", pw1), row("비밀번호 확인", pw2));
        if (needId) box.append(el("small", { class: "acc-boxnote" }, "아이디는 한 번 정하면 바꿀 수 없습니다 · 다음부터 이 아이디와 비밀번호로 로그인"));
        b.append(box);
      }
      if (needInfo) b.append(el("div", { class: "grp" }, "가입 정보"),
        el("div", { class: "acc-warn-box" }, "⚠ 성함 · 생년월일 · 휴대폰 · 소속은 가입 후 직접 바꿀 수 없습니다 (내 정보 수정 › 변경 요청 → 관리자 승인). 정확히 입력해 주세요."),
        row("성함", nm, "실명"), row("생년월일", bd, "눌러서 년 · 월 · 일을 위아래로 끌어 고르세요 · 만 14세 이상"), row("휴대폰", ph, "번호 하나에 계정 하나"), el("div", { class: "acc-f" }, el("span", {}, "소속"), og.el),
        el("label", { class: "acc-ck" }, ag, el("span", {}, el("b", {}, "[필수] "), "개인정보 수집 · 이용 동의 — 아이디 · 성함 · 생년월일 · 회사 · 휴대폰 · 구글 이메일 · 기기 정보를 회원 관리 · 부정 이용 방지에 씁니다 (탈퇴하면 지움). ",
          el("a", { href: CFG.privacy, target: "_blank" }, "자세히"))),
        el("label", { class: "acc-ck" }, mk, el("span", {}, el("b", {}, "[선택] "), "행사 · 이벤트 · 새 기능 안내 받기 (휴대폰 · 이메일). 동의하지 않아도 앱을 쓸 수 있고, 내 정보 수정에서 언제든 끌 수 있습니다.")));
      b.append(msg, el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => { delete $("#modal").dataset.lock; closeModal(); signOut(true); } }, "로그아웃"),
        el("span", { class: "sp" }), el("button", { class: "b ok", onclick: save }, needInfo ? "가입 완료" : "저장")));
      setTimeout(() => (needId ? lg : needPw ? pw1 : nm).focus(), 120);
    });
  }
  // 비밀번호 새로 정하기 — reset: 구글로 본인 확인한 직후 (비밀번호를 잊었을 때) / change: 내 정보 수정 안
  function pwForm(mode) {
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet acc-prof" }); b0.append(b);
      const p1 = el("input", { type: "password", class: "sk-input", placeholder: "영문 + 숫자 8자 이상", autocomplete: "new-password" });
      const p2 = el("input", { type: "password", class: "sk-input", placeholder: "한 번 더", autocomplete: "new-password" });
      const msg = el("div", { class: "acc-msg" });
      const go = async () => {
        const r = pwRule(p1.value); if (r) { msg.textContent = r; msg.className = "acc-msg err"; return; }
        if (p1.value !== p2.value) { msg.textContent = "비밀번호 확인이 다릅니다"; msg.className = "acc-msg err"; return; }
        try { await withBusy("비밀번호 저장 중…", () => setPassword(p1.value)); if (mode === "reset") closeModal(); else editForm(); toast("비밀번호를 바꿨습니다", 2600); try { await refreshLicense(); } catch (e) { /* ignore */ } }
        catch (e) { msg.textContent = e.offline ? "인터넷 연결이 필요합니다" : e.message || String(e); msg.className = "acc-msg err"; }
      };
      b.append(el("h3", {}, mode === "reset" ? "🔑 새 비밀번호 정하기" : "🔑 비밀번호 바꾸기"),
        mode === "reset" ? el("p", { class: "small" }, `구글 계정(${(sess && sess.user.email) || ""})으로 본인 확인했습니다. 아이디는 ${(status && status.login_id) || "-"} 입니다.`) : "",
        el("label", { class: "acc-f" }, el("span", {}, "새 비밀번호"), p1), el("label", { class: "acc-f" }, el("span", {}, "새 비밀번호 확인"), p2), msg,
        el("div", { class: "btns" }, mode === "reset" ? el("button", { class: "b gray", onclick: closeModal }, "나중에") : backBtn(editForm), el("span", { class: "sp" }), el("button", { class: "b ok", onclick: go }, "저장")));
      if (mode !== "reset") setBack(editForm);
      setTimeout(() => p1.focus(), 120);
    });
  }

  // ------------------------------------------------------------------ (v2.88) 소속 이름 맞추기 제안 (관리자 → 사용자 확인)
  let sugShownId = null;
  function orgSuggestPrompt() {
    const g = status && status.org_suggest;
    if (!g || g.status !== "pending") return;
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      const answer = async (ok) => {
        try {
          const r = await withBusy("저장 중…", () => rpc("answer_org_suggest", { p_id: g.id, p_ok: ok }));
          status = r; LS.set("acc_status", status); closeModal(); paintBadge();
          toast(ok ? `소속을 '${g.new_org}' 로 바꿨습니다` : "지금 소속 이름을 그대로 둡니다", 2800);
        } catch (e) { alert(e.offline ? "인터넷 연결이 필요합니다 — 다음에 다시 물어볼게요" : e.message || e); }
      };
      b.append(el("h3", {}, "🏢 소속 이름 확인"),
        el("p", {}, `같은 ${(status && status.org_type) === "student" ? "학교" : "회사"}를 여러 이름으로 적는 경우가 있어 관리자가 이름을 하나로 맞추고 있습니다. 아래 이름이 내 소속이 맞나요?`),
        el("div", { class: "acc-sug" }, el("div", {}, el("span", {}, "지금"), el("s", {}, g.old_org || "-")), el("div", {}, el("span", {}, "바꿀 이름"), el("b", {}, g.new_org))),
        el("p", { class: "small" }, "[네] 를 누르면 소속 이름만 바뀝니다. [아니요] 를 누르면 지금 이름 그대로 둡니다."),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => answer(false) }, "아니요, 그대로"), el("span", { class: "sp" }),
          el("button", { class: "b ok", onclick: () => answer(true) }, "네, 바꿀게요")));
    });
  }
  // (v2.99) 관리자 수정요청 → 회원에게 확인 창. 소속 값을 제안했으면 [네, 바꿀게요], 아니면 [직접 고치기](내 정보 수정 › 변경 요청)
  const FIELD_T = { org: "소속", name: "성함", birth: "생년월일", phone: "휴대폰" };
  const fieldsTxt = (r) => (r.fields || []).map((k) => FIELD_T[k] || k).join(" · ");
  function editRequestPrompt() {
    const r = status && status.edit_request;
    if (!r || r.status !== "pending") return;
    const st0 = status, prop = r.new_org_type ? orgTxt(r.new_org_type, r.new_org, r.new_org_dept) : "";
    const cur = { org: orgTxt(st0.org_type, st0.org, st0.org_dept), name: st0.name, birth: birthTxt(st0.birth), phone: st0.phone };
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      const answer = async (ok) => {
        let reply = null;
        if (!ok) { reply = prompt("그대로 두는 이유 (관리자에게 보입니다, 비워도 됩니다)", "지금 정보가 맞습니다"); if (reply == null) return; }
        try {
          const j = await withBusy("저장 중…", () => rpc("answer_edit_request", { p_id: r.id, p_ok: ok, p_reply: reply }));
          if (j && j.error) { alert(j.error); return; }
          status = j; LS.set("acc_status", status); closeModal(); paintBadge();
          toast(ok ? `소속을 '${prop}' 로 바꿨습니다` : "지금 정보를 그대로 둡니다", 2800);
        } catch (e) { alert(e.offline ? "인터넷 연결이 필요합니다 — 다음에 다시 물어볼게요" : e.message || e); }
      };
      b.append(el("h3", {}, "✏️ 회원 정보 수정요청"),
        el("p", {}, "관리자가 아래 정보를 확인해 달라고 요청했습니다."),
        r.msg ? el("div", { class: "acc-chg" }, "💬 " + r.msg) : "",
        el("div", { class: "acc-sug" }, ...(r.fields || []).map((k) => el("div", {}, el("span", {}, FIELD_T[k] || k), k === "org" && prop ? el("s", {}, cur.org || "-") : el("b", {}, cur[k] || "-"))),
          prop ? el("div", {}, el("span", {}, "바꿀 소속"), el("b", {}, prop)) : ""),
        el("p", { class: "small" }, prop ? "[네]를 누르면 소속이 바로 바뀝니다. 다른 값으로 고치려면 [직접 고치기]를 누르세요." : "틀린 곳이 있으면 [직접 고치기]로 고쳐 주세요. 관리자가 승인하면 바뀝니다."),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => answer(false) }, "그대로 두기"), el("span", { class: "sp" }),
          el("button", { class: "b " + (prop ? "gray" : "ok"), onclick: editInfo }, "직접 고치기"),
          prop ? el("button", { class: "b ok", onclick: () => answer(true) }, "네, 바꿀게요") : ""));
    });
  }
  // (v2.124) 휴대폰 알림: 앱이 꺼져 있어도 15분쯤마다 서버에 물어봄 (안드로이드 NoticePlugin · NoticeWorker, 서버 04_notice.sql)
  const ntc = () => hooks.notice || (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StrNotice) || null;
  let ntcTok = LS.get("acc_ntc"), ntcBusy = false, ntcSeen = null;      // {uid, dev, token}
  async function setupNotice() {
    const N = ntc(); if (!loggedIn() || needProfile() || ntcBusy) return;
    ntcBusy = true;
    try {
      const d = await myDev(), uid = sess.user.id;
      if (!ntcTok || ntcTok.uid !== uid || ntcTok.dev !== d.id) {
        const r = await rpc("my_notice_token", { p_dev: d.id });           // 옛 서버(04 SQL 전)면 오류 → 조용히 넘어감
        if (!r || !r.token || !loggedIn() || sess.user.id !== uid) return;
        ntcTok = { uid, dev: d.id, token: r.token }; LS.set("acc_ntc", ntcTok);
      }
      if (!N) return;
      const st = await N.start({ url: CFG.url, key: CFG.key, token: ntcTok.token });
      if (st && !st.enabled && !LS.get("acc_ntc_ask")) { LS.set("acc_ntc_ask", 1); await N.ask(); }     // 알림 허용은 한 번만 물어봄
    } catch (e) { /* 다음에 다시 */ } finally { ntcBusy = false; }
  }
  function dropNotice() {
    const N = ntc(), t = ntcTok; ntcTok = null; ntcSeen = null; LS.set("acc_ntc", null);
    if (N) N.stop().catch(() => {});
    if (t) http("/rest/v1/rpc/drop_notice_token", { auth: false, body: { p_token: t.token } }).catch(() => {});
  }
  // 앱을 켜 둔 동안: 3분마다 가볍게 확인, 새 요청이면 상태를 다시 받아 창을 띄움
  async function pollNotice() {
    if (!ntcTok || !loggedIn() || document.visibilityState !== "visible") return;
    try {
      const t = ntcTok, r = await http("/rest/v1/rpc/poll_notice", { auth: false, body: { p_token: t.token } });
      if (ntcTok !== t) return;
      if (!r || !r.ok) { ntcTok = null; LS.set("acc_ntc", null); setupNotice(); return; }
      const er = status && status.edit_request, cur = er && er.status === "pending" ? er.id : null;
      if ((r.id || null) !== cur && ntcSeen !== (r.id || 0)) { ntcSeen = r.id || 0; await background(); } else maybeSuggest();
    } catch (e) { /* 오프라인 */ }
  }
  // 알림을 눌러 들어왔으면 바로 새로 받아서 창을 다시 띄움
  async function noticeTap() {
    const N = ntc(); if (!N) return false;
    try { const r = await N.takeTap(); if (!r || !r.tapped) return false; } catch (e) { return false; }
    sugShownId = null; await background(); return true;
  }
  // 홈 아래 띠: 창을 닫았어도 답하기 전까지 보임
  function paintErBar() {
    const er = loggedIn() && status && status.edit_request, on = !!er && er.status === "pending", h = $("#home");
    let bar = $("#erBar");
    if (!on) { if (bar) bar.remove(); const N = ntc(); if (N && N.clear && loggedIn()) N.clear().catch(() => {}); return; }
    if (!h) return;
    if (!bar) { bar = el("button", { id: "erBar", onclick: () => editRequestPrompt() }); h.after(bar); }
    bar.replaceChildren(el("b", {}, "✏️ 관리자 수정요청"), el("span", {}, `${fieldsTxt(er)} 확인`), el("i", {}, "확인하기 ›"));
  }
  function maybeSuggest() {
    const er = status && status.edit_request, isEr = !!er && er.status === "pending";
    const g = isEr ? { id: "e" + er.id, status: er.status } : status && status.org_suggest, login = $("#login");
    if (!g || g.status !== "pending" || sugShownId === g.id || !loggedIn() || needProfile() || devBlock) return;
    if ($("#modal").classList.contains("show") || (login && !login.classList.contains("hidden"))) return;
    sugShownId = g.id;
    setTimeout(() => { if ($("#modal").classList.contains("show")) { sugShownId = null; return; } if (isEr) editRequestPrompt(); else orgSuggestPrompt(); }, 700);
  }

  // ------------------------------------------------------------------ (v2.84) 기기 수
  const dt16 = (s) => (s ? new Date(s).toLocaleString([], { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");
  async function swapTo(oldDev, label) {
    const d = await myDev();
    if (!confirm(`'${label || "기기"}' 를 이 계정에서 뺄까요?\n그 기기는 다음에 인터넷에 연결될 때 잠깁니다 (조사 파일은 그대로).\n30일에 정해진 횟수까지만 바꿀 수 있습니다.`)) return false;
    const r = await withBusy("기기 바꾸는 중…", () => rpc("replace_device", { p_old: oldDev, p_dev: d.id, p_label: d.label }));
    if (r && r.error) { alert(r.error); return false; }
    try { await withBusy("등급 확인 중…", () => refreshLicense()); } catch (e) { if (!e.devLimit) alert(e.message || e); return false; }
    return true;
  }
  function deviceChooser() {
    const info = devBlock || {};
    sheet((b0) => {
      $("#modal").dataset.lock = "1";
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      const left = +info.swaps_left || 0;
      b.append(el("h3", {}, "📱 기기 수 초과"),
        el("p", {}, `이 계정(${status && status.plan === "pro" ? "프로" : "베이직"})은 기기 ${info.limit || 1}대까지 함께 쓸 수 있습니다. 이 기기에서 쓰려면 다른 기기를 하나 빼세요.`),
        el("p", { class: "small" }, `빼기는 30일에 남은 ${left}번 · 빠진 기기는 다음에 인터넷에 연결될 때 뷰어로 바뀝니다. 지금은 이 기기도 뷰어입니다.`),
        el("div", { class: "adm-list" }, ...(info.devices || []).map((d) => el("div", { class: "adm-item" },
          el("div", { class: "adm-main" }, el("b", {}, d.label || "기기"), el("small", {}, `마지막 사용 ${dt16(d.last_at)} · 처음 ${d10(d.first_at)}`)),
          el("div", { class: "adm-acts" }, el("button", { class: "b ok", disabled: left <= 0 ? "" : null,
            onclick: async () => { try { if (await swapTo(d.dev_id, d.label)) { delete $("#modal").dataset.lock; closeModal(); toast(`이 기기로 바꿈 · ${planTxt()}`, 2600); } } catch (e) { alert(e.message || e); } } }, "빼고 이 기기 쓰기"))))),
        left <= 0 ? el("p", { class: "acc-msg err" }, "30일 바꾸기 횟수를 다 썼습니다. 관리자에게 문의하거나, 다른 기기에서 로그아웃하면 자리가 비워집니다.") : "",
        el("div", { class: "btns" },
          el("button", { class: "b gray", onclick: async () => { delete $("#modal").dataset.lock; closeModal(); await signOut(true); } }, "로그아웃"),
          el("span", { class: "sp" }),
          el("button", { class: "b gray", onclick: async () => { try { await withBusy("확인 중…", () => refreshLicense()); delete $("#modal").dataset.lock; closeModal(); toast(planTxt()); } catch (e) { if (e.devLimit) deviceChooser(); else alert(e.message || e); } } }, "다시 확인"),
          el("button", { class: "b gray", onclick: () => { delete $("#modal").dataset.lock; closeModal(); } }, "뷰어로 보기")));
    });
  }

  // ------------------------------------------------------------------ 헤더 표시
  function paintBadge() {
    const b = $("#btnInsp"); if (!b) return;
    const pro = loggedIn() && isPro(), L = lic(), locked = enforced() && !canWork();
    const tag = pro ? "PRO" : locked ? "뷰어" : L && L.plan === "trial" && enforced() ? "체험" : "";
    b.classList.toggle("pro", pro);
    let t = b.querySelector(".acc-badge");
    if (t) t.remove();
    if (tag) b.append(el("i", { class: "acc-badge" + (locked ? " off" : tag === "체험" ? " trial" : "") }, tag));
    const mi = $("#miAcc"); if (mi) { const s = mi.querySelector("small"); if (s) s.textContent = loggedIn() ? `${(status && status.email) || sess.user.email} · ${planTxt()}` : "구글 로그인 · 쿠폰 · 등급"; }
    const ma = $("#miAdmin"); if (ma) ma.classList.toggle("hidden", !isAdmin());
    if (window.HOME) HOME.paint();
    paintErBar();
  }

  // ------------------------------------------------------------------ 시작 화면 (앱을 열면)
  const AWAY_MS = 60 * 60 * 1000;
  const lastActive = () => { try { return +(localStorage.getItem("lastActive") || 0); } catch (e) { return 0; } };
  const touch = () => { try { localStorage.setItem("lastActive", String(Date.now())); } catch (e) { /* ignore */ } };
  const hide = () => { const s0 = $("#login"); if (s0) s0.classList.add("hidden"); touch(); paintBadge(); lockShown = false; };
  function startScreen(force) {
    const fresh = Date.now() - lastActive() <= AWAY_MS;
    if (!force && fresh && loggedIn()) { touch(); applyLock(); return true; }
    const box = $("#login"); box.innerHTML = ""; box.classList.remove("hidden");
    const card = el("div", { class: "lg-card" });
    card.append(el("div", { class: "lg-head" }, el("img", { src: "img/logo.png", alt: "" }), el("div", {}, el("b", {}, "StrCAD 현장조사"), el("small", {}, "검토자 로그인"))));
    const afterGoogle = () => { hide(); applyLock(); };
    if (loggedIn()) {
      const nm = (status && status.name) || sess.user.name || sess.user.email;
      card.append(el("button", { class: "bigbtn navy acc-cont", onclick: () => { hide(); applyLock(); background(); } }, el("b", {}, `${nm} 님으로 계속`),
          el("small", {}, `${status && status.login_id ? status.login_id + " · " : ""}${planTxt()}`)),
        el("button", { class: "bigbtn ghost", onclick: async () => { await signOut(true); } }, "다른 아이디로 로그인"));
    } else {
      let last = ""; try { last = localStorage.getItem("acc_lastid") || ""; } catch (e) { /* ignore */ }
      const id = el("input", { type: "text", class: "sk-input", placeholder: "아이디", value: last, autocapitalize: "none", autocomplete: "username", spellcheck: "false" });
      const pw = el("input", { type: "password", class: "sk-input", placeholder: "비밀번호", autocomplete: "current-password" });
      const msg = el("div", { class: "acc-msg" });
      const go = async () => {
        const a = id.value.trim().toLowerCase(), p = pw.value;
        if (!a) { id.focus(); return; } if (!p) { pw.focus(); return; }
        msg.textContent = ""; msg.className = "acc-msg";
        try { await withBusy("로그인 중…", () => signInPw(a, p)); hide(); applyLock(); if (!needProfile() && !devBlock) toast(`${(status && status.name) || a} · ${planTxt()}`, 2400); }
        catch (e) { msg.textContent = e.offline ? "인터넷에 연결할 수 없습니다 (처음 로그인은 인터넷 필요)" : e.message || String(e); msg.className = "acc-msg err"; pw.select(); }
      };
      [id, pw].forEach((x) => x.addEventListener("keydown", (e) => { if (e.key === "Enter") { if (x === id) pw.focus(); else go(); } }));
      card.append(el("div", { class: "lg-pw" }, id, pw, el("button", { class: "bigbtn navy", onclick: go }, "로그인"), msg,
          el("button", { class: "lg-link", onclick: async () => {
            if (!confirm("비밀번호를 잊었으면 가입한 구글 계정으로 본인 확인을 한 뒤 새 비밀번호를 정합니다. 계속할까요?")) return;
            if (await signIn()) { hide(); if (needProfile() || devBlock) applyLock(); else pwForm("reset"); } } }, "비밀번호를 잊었어요 · 아이디 찾기")),
        el("div", { class: "lg-or" }, el("span", {}, "처음이세요?")),
        el("button", { class: "bigbtn acc-google", onclick: async () => { if (await signIn()) afterGoogle(); } }, el("span", { class: "g" }, "G"), " Google로 가입하기"),
        el("p", { class: "small" }, `구글 계정으로 시작해 아이디 · 비밀번호를 만듭니다 (다음부터 아이디 · 비밀번호로 로그인). 가입 후 ${pub.trial_days || 14}일 무료 (베이직) · 쿠폰이나 회사 명단으로 프로.`),
        el("p", { class: "small" }, "로그인할 때는 인터넷이 필요합니다. 그 뒤에는 현장에서 인터넷이 없어도 며칠 동안 그대로 쓸 수 있습니다."));
      setTimeout(() => (last ? pw : id).focus(), 150);
    }
    card.append(el("p", { class: "small" }, el("a", { href: CFG.privacy, target: "_blank" }, "개인정보처리방침")));
    box.append(card);
    return true;
  }

  // ------------------------------------------------------------------ 내 정보 · 쿠폰
  function couponSheet() {
    $("#menu").classList.remove("show");
    if (!loggedIn()) { myInfo(); return; }
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      const cpIn = el("input", { type: "text", class: "sk-input acc-cp", placeholder: "STR-XXXX-XXXX", autocapitalize: "characters" });
      const msg = el("div", { class: "acc-msg" });
      const redeem = async () => {
        const v = cpIn.value.trim(); if (!v) { cpIn.focus(); return; }
        msg.textContent = ""; msg.className = "acc-msg";
        try {
          const r = await withBusy("쿠폰 확인 중…", () => rpc("redeem_coupon", { p_code: v }));
          if (r && r.error) { msg.textContent = r.error; msg.className = "acc-msg err"; return; }
          try { await refreshLicense(); } catch (e) { if (!e.devLimit) throw e; }
          closeModal(); toast(`쿠폰 등록 — 프로 +${(r && r.added_days) || ""}일 (${planTxt()})`, 3200);
        } catch (e) { msg.textContent = e.offline ? "쿠폰 등록은 인터넷이 필요합니다" : e.message || String(e); msg.className = "acc-msg err"; }
      };
      cpIn.addEventListener("keydown", (e) => { if (e.key === "Enter") redeem(); });
      b.append(el("h3", {}, "🎟 쿠폰 등록"), el("p", { class: "small" }, `지금: ${planTxt()}`),
        el("div", { class: "acc-row" }, cpIn, el("button", { class: "b ok", onclick: redeem }, "등록")), msg,
        el("div", { class: "btns" }, backBtn(() => myInfo()), el("span", { class: "sp" })));
      setBack(() => myInfo());
      setTimeout(() => cpIn.focus(), 80);
    });
  }
  const chgTxt = (c) => [c.new_name ? `성함 → ${c.new_name}` : "", c.new_birth ? `생년월일 → ${birthTxt(c.new_birth)}` : "", c.new_phone ? `휴대폰 → ${c.new_phone}` : "",
    c.new_org_type ? `소속 → ${orgTxt(c.new_org_type, c.new_org, c.new_org_dept)}` : ""].filter(Boolean).join(" · ");
  function chgNote(c) {
    if (!c) return "";
    if (c.status === "pending") return el("div", { class: "acc-chg" }, `⏳ 변경 요청 중 (${d10(c.created_at)}): ${chgTxt(c)}`);
    if (Date.now() - Date.parse(c.decided_at || 0) > 14 * 864e5) return "";
    return c.status === "approved" ? el("div", { class: "acc-chg ok" }, `✅ 변경 요청 승인 (${d10(c.decided_at)}): ${chgTxt(c)}`)
      : el("div", { class: "acc-chg no" }, `❌ 변경 요청 거절 (${d10(c.decided_at)})${c.reject_reason ? " — " + c.reject_reason : ""}`);
  }
  function myInfo(focusCoupon) {
    $("#menu").classList.remove("show");
    if (focusCoupon && loggedIn()) { couponSheet(); return; }
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      b.append(el("h3", {}, "👤 내 정보"));
      if (!loggedIn()) {
        b.append(el("p", {}, "로그인하면 쿠폰을 등록하거나 회사 프로 이용권을 받을 수 있습니다."),
          el("table", { class: "acc-plans" }, el("tr", {}, el("th", {}, "베이직"), el("td", {}, `가입 후 ${pub.trial_days || 14}일 무료 — 검측점 · 사진 · 스케치 · 하중조사 · 전개도 · 파일 저장/공유 · 촬영 목록`)),
            el("tr", {}, el("th", {}, "프로"), el("td", {}, "베이직 + 실시간 협업 · 현장 공유 합치기 · 일람표 인식"))),
          el("button", { class: "bigbtn navy", onclick: () => { closeModal(); startScreen(true); } }, "로그인 · 가입"),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")));
        return;
      }
      const L = lic(), st0 = status || {};
      const devBox = el("div", { class: "adm-list acc-devs" }, el("small", {}, "불러오는 중…"));
      (async () => {
        try {
          const me = await myDev(), r = await rpc("my_devices");
          devBox.replaceChildren(el("small", {}, `${r.devices.length}/${r.limit >= 99 ? "제한 없음" : r.limit + "대"} · 30일 남은 바꾸기 ${r.swaps_left >= 99 ? "제한 없음" : r.swaps_left + "번"}`),
            ...r.devices.map((d) => el("div", { class: "adm-item" + (d.dev_id === me.id ? " me" : "") },
              el("div", { class: "adm-main" }, el("b", {}, (d.label || "기기") + (d.dev_id === me.id ? " (이 기기)" : "")), el("small", {}, `마지막 사용 ${dt16(d.last_at)}`)),
              d.dev_id === me.id ? "" : el("div", { class: "adm-acts" }, el("button", { class: "b gray", onclick: async () => { try { if (await swapTo(d.dev_id, d.label)) { closeModal(); myInfo(); toast("기기를 뺐습니다"); } } catch (e) { alert(e.message || e); } } }, "빼기")))));
        } catch (e) { devBox.replaceChildren(el("small", {}, e.offline ? "기기 목록은 인터넷이 필요합니다" : e.message || String(e))); }
      })();
      const ntfBox = el("div", {});            // (v2.124) 휴대폰 알림이 꺼져 있으면 켜는 단추
      if (ntc()) ntc().state().then((r) => { if (!r.enabled) ntfBox.replaceChildren(el("div", { class: "acc-chg no" }, "🔕 휴대폰 알림이 꺼져 있어 관리자 요청을 바로 못 받습니다 — ",
        el("button", { class: "lg-link", onclick: async () => { try { const a = await ntc().ask(); if (a.enabled) { ntfBox.replaceChildren(); toast("알림을 켰습니다"); } else await ntc().openSettings(); } catch (e) { alert(e.message || e); } } }, "알림 켜기"))); }).catch(() => {});
      const pro = isPro();
      b.append(el("div", { class: "acc-card" + (pro ? " pro" : "") },
          el("div", { class: "acc-plan" }, pro ? "⭐ 프로" : L && L.plan === "trial" ? "베이직 (무료 체험)" : L ? "뷰어 (입력 잠김)" : "베이직", el("small", {}, planTxt())),
          el("div", { class: "acc-who" }, el("b", {}, st0.name || sess.user.name || ""), el("span", {}, [st0.login_id ? "아이디 " + st0.login_id : "", sess.user.email].filter(Boolean).join(" · ")),
            st0.org_type || st0.org ? el("span", {}, orgTxt(st0.org_type, st0.org, st0.org_dept)) : ""),
          el("small", {}, L ? `이용권 확인: ${new Date(L.iat * 1000).toLocaleString()} · 오프라인 사용 ~${new Date(L.exp * 1000).toLocaleDateString()}` : "이용권 없음 — 인터넷 연결 후 [다시 확인]"),
          enforced() ? "" : el("small", { class: "acc-note" }, "지금은 잠금이 꺼져 있어 기간과 상관없이 모든 기능을 쓸 수 있습니다")),
        chgNote(st0.change),
        st0.edit_request && st0.edit_request.status === "pending" ? el("div", { class: "acc-chg" }, `✏️ 관리자 수정요청: ${fieldsTxt(st0.edit_request)} — `,
          el("button", { class: "lg-link", onclick: editRequestPrompt }, "확인하기")) : "",
        st0.org_suggest && st0.org_suggest.status === "pending" ? el("div", { class: "acc-chg" }, `🏢 소속 이름 확인 요청: '${st0.org_suggest.new_org}' — `,
          el("button", { class: "lg-link", onclick: orgSuggestPrompt }, "확인하기")) : "",
        ntfBox, el("div", { class: "grp" }, "내 기기"), devBox,
        el("div", { class: "btns acc-btns" },
          isAdmin() ? el("button", { class: "b edit", onclick: () => { closeModal(); admin(); } }, "🛠 관리자") : "",
          el("button", { class: "b gray", onclick: async () => { try { await withBusy("확인 중…", () => refreshLicense()); closeModal(); myInfo(); toast(planTxt()); } catch (e) { alert(e.message || e); } } }, "다시 확인"),
          el("button", { class: "b gray", onclick: editInfo }, "✏️ 내 정보 수정"),
          el("button", { class: "b gray", onclick: () => { if (confirm("로그아웃할까요? (기기 안의 조사 파일은 그대로)")) { closeModal(); signOut(true); } } }, "로그아웃"),
          el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")),
        el("div", { class: "acc-foot" },
          el("button", { class: "b ok", onclick: couponSheet }, "🎟 쿠폰 등록"),
          el("button", { class: "acc-del", onclick: delAccount }, "회원 탈퇴")));
    });
  }
  // 내 정보 수정: 비밀번호 한 번 더 확인 → 수정 화면
  function editInfo() {
    if (!status || status.has_pw === false) { editForm(); return; }
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      const pw = el("input", { type: "password", class: "sk-input", placeholder: "비밀번호", autocomplete: "current-password" });
      const msg = el("div", { class: "acc-msg" });
      const go = async () => {
        if (!pw.value) { pw.focus(); return; }
        try {
          const r = await withBusy("확인 중…", () => rpc("check_my_password", { p_pw: pw.value }));
          if (r && r.error) { msg.textContent = r.error; msg.className = "acc-msg err"; pw.select(); return; }
          editForm();
        } catch (e) { msg.textContent = e.offline ? "내 정보 수정은 인터넷이 필요합니다" : e.message || String(e); msg.className = "acc-msg err"; }
      };
      pw.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
      b.append(el("h3", {}, "🔒 비밀번호 확인"), el("p", { class: "small" }, `내 정보를 고치려면 비밀번호를 한 번 더 넣어 주세요 (아이디 ${status.login_id || "-"}).`),
        el("div", { class: "acc-row" }, pw, el("button", { class: "b ok", onclick: go }, "확인")), msg,
        el("p", { class: "small" }, "비밀번호를 잊었으면: 로그아웃 › 시작 화면 › '비밀번호를 잊었어요'"),
        el("div", { class: "btns" }, backBtn(() => myInfo()), el("span", { class: "sp" })));
      setBack(() => myInfo());
      setTimeout(() => pw.focus(), 100);
    });
  }
  function editForm() {
    const st0 = status || {}, c = st0.change;
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet acc-prof" }); b0.append(b);
      const inp = (o) => el("input", Object.assign({ class: "sk-input" }, o));
      const nm = inp({ type: "text", value: st0.name || "" });
      const bd = birthField(st0.birth ? String(st0.birth).slice(0, 10) : "");
      const ph = inp({ type: "tel", inputmode: "numeric", value: st0.phone || "" }); ph.addEventListener("input", () => { ph.value = fmtPhone(ph.value); });
      const why = inp({ type: "text", placeholder: "바꾸는 이유 (예: 번호 변경, 오타)" });
      const og = orgPicker(st0.org_type || (st0.org ? "company" : ""), st0.org || "", st0.org_dept || "");
      const mk = el("input", { type: "checkbox" }); mk.checked = !!st0.marketing;
      const m1 = el("div", { class: "acc-msg" }), m2 = el("div", { class: "acc-msg" });
      const say = (m, t, ok) => { m.textContent = t; m.className = "acc-msg " + (ok ? "ok" : "err"); };
      const reqChange = async () => {
        const d8 = bd.value.replace(/\D/g, "");
        if (!/^(19|20)\d{6}$/.test(d8)) return say(m1, "생년월일을 골라 주세요");
        const birth = `${d8.slice(0, 4)}-${d8.slice(4, 6)}-${d8.slice(6)}`;
        const oe = og.check(); if (oe) return say(m1, oe);
        try {
          const r = await withBusy("요청 중…", () => rpc("request_change", { p_name: nm.value.trim(), p_birth: birth, p_phone: ph.value, p_reason: why.value.trim() || null, p_org_type: og.type, p_org: og.org, p_org_dept: og.dept }));
          if (r && r.error) return say(m1, r.error);
          status = r; LS.set("acc_status", status); toast("변경 요청을 보냈습니다 — 관리자 승인 후 바뀝니다", 3000); editForm();
        } catch (e) { say(m1, e.offline ? "인터넷 연결이 필요합니다" : e.message || String(e)); }
      };
      const saveNow = async () => {
        try {
          const r = await withBusy("저장 중…", () => rpc("update_my_info", { p_marketing: mk.checked }));
          if (r && r.error) return say(m2, r.error);
          status = r; LS.set("acc_status", status); say(m2, "저장했습니다", true);
        } catch (e) { say(m2, e.offline ? "인터넷 연결이 필요합니다" : e.message || String(e)); }
      };
      const row = (t, f) => el("label", { class: "acc-f" }, el("span", {}, t), f);
      b.append(el("h3", {}, "✏️ 내 정보 수정"),
        row("아이디", inp({ type: "text", value: st0.login_id || "-", disabled: "" })),
        el("div", { class: "grp" }, "성함 · 생년월일 · 휴대폰 · 소속 — 변경 요청"),
        el("p", { class: "small" }, "직접 바꿀 수 없고, 고쳐서 [변경 요청]을 누르면 관리자가 승인 · 거절합니다."),
        chgNote(c),
        c && c.status === "pending" ? el("button", { class: "b gray", onclick: async () => { try { status = await withBusy("취소 중…", () => rpc("cancel_change")); LS.set("acc_status", status); toast("요청 취소"); editForm(); } catch (e) { alert(e.message || e); } } }, "요청 취소") : "",
        row("성함", nm), row("생년월일", bd), row("휴대폰", ph), el("div", { class: "acc-f" }, el("span", {}, "소속"), og.el), why, m1,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b ok", onclick: reqChange }, c && c.status === "pending" ? "다시 요청 (이전 요청 대신)" : "변경 요청")),
        el("div", { class: "grp" }, "행사 안내 — 바로 저장"),
        el("label", { class: "acc-ck" }, mk, el("span", {}, "행사 · 이벤트 · 새 기능 안내 받기 (선택)")), m2,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b ok", onclick: saveNow }, "저장")),
        el("div", { class: "grp" }, "비밀번호"),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => pwForm("change") }, "🔑 비밀번호 바꾸기")),
        el("div", { class: "btns acc-backrow" }, backBtn(() => myInfo()), el("span", { class: "sp" })));
      setBack(() => myInfo());
    });
  }
  async function delAccount() {
    if (!confirm("회원 탈퇴하면 계정 · 등급 · 쿠폰 기록이 서버에서 지워집니다.\n(기기 안의 조사 파일은 그대로 남습니다)\n\n탈퇴할까요?")) return;
    if (prompt("확인을 위해 '탈퇴' 라고 입력하세요") !== "탈퇴") return;
    try { await withBusy("탈퇴 처리 중…", () => rpc("delete_my_account")); closeModal(); await signOut(true); alert("탈퇴했습니다. 그동안 이용해 주셔서 감사합니다."); }
    catch (e) { alert("탈퇴 실패: " + (e.message || e) + "\n인터넷 연결을 확인하거나 개인정보처리방침의 연락처로 요청해 주세요."); }
  }

  // ------------------------------------------------------------------ 관리자
  const d10 = (s) => (s ? String(s).slice(0, 10) : "");
  const srcTxt = (u) => (u.plan === "pro" ? { admin: "프로 (관리자)", company: "프로 (회사)", coupon: `프로 (쿠폰 ~${d10(u.pro_until)})` }[u.source] || "프로"
    : u.plan === "trial" ? `무료 체험 ~${d10(u.trial_until)}` : u.revoked ? "정지" : "체험 끝");
  let adminTab = "users";
  function admin(tab) {
    if (tab) adminTab = tab;
    $("#menu").classList.remove("show");
    if (!loggedIn()) { myInfo(); return; }
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet acc-admin" }); b0.append(b);
      const body = el("div", { class: "adm-body" }, el("p", { class: "small" }, "불러오는 중…"));
      const tabs = [["users", "회원"], ["changes", "변경 요청"], ["roster", "회사 명단"], ["coupons", "쿠폰"], ["config", "설정"]];
      b.append(el("h3", {}, "🛠 관리자"), el("div", { class: "seg adm-tabs" }, ...tabs.map(([k, t]) => el("button", { class: adminTab === k ? "on" : "", onclick: () => { adminTab = k; closeModal(); admin(); } }, t))), body,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")));
      rpc("admin_changes").then((l) => { const n = l.filter((x) => x.status === "pending").length; const t = b.querySelector(".adm-tabs button:nth-child(2)"); if (t && n) t.append(el("i", { class: "adm-cnt" }, String(n))); }).catch(() => {});
      ({ users: admUsers, changes: admChanges, roster: admRoster, coupons: admCoupons, config: admConfig })[adminTab](body).catch((e) => { body.replaceChildren(el("p", { class: "acc-msg err" }, e.offline ? "관리자 기능은 인터넷이 필요합니다" : e.message || String(e))); });
    });
  }
  let admFilter = "all", admType = "all", admPlan = "all", admView = "group";
  // (v2.99) 등급 = 베이직 / 프로 두 가지, 남은 기간은 따로 (admin_users 한 줄 → 글 · 색)
  const isProU = (u) => u.plan === "pro";
  function leftOf(u) {
    if (u.revoked && !u.is_admin) return ["정지", "end"];
    const iso = isProU(u) ? (u.source === "coupon" ? u.pro_until : null) : u.trial_until;
    if (isProU(u) && !iso) return ["무기한", "free"];
    const n = iso ? daysLeft(iso) : 0;
    return n > 0 ? [`${n}일 남음`, n <= 7 ? "soon" : ""] : ["기간 끝", "end"];
  }
  const typeOf = (u) => (ORG_T[u.org_type] ? u.org_type : "none");
  const planBadges = (u) => { const [t, c] = leftOf(u); return [el("i", { class: "adm-pl " + (isProU(u) ? "pro" : "basic") }, isProU(u) ? "프로" : "베이직"), el("i", { class: "adm-left " + c }, t)]; };
  const typeTag = (t) => el("i", { class: "adm-type t-" + t }, ORG_T[t] || "미입력");
  const orgName = (u) => (u.org_type === "personal" ? "" : [u.org, u.org_type === "student" ? u.org_dept : ""].filter(Boolean).join(" · "));
  const ER_T = { pending: "수정요청 보냄", accepted: "수정 수락", changed: "직접 고침", rejected: "그대로 둠" };
  // 서버 SQL(v2.99)이 아직이면 PostgREST 가 404(PGRST202)를 돌려줌
  const noFn = (e) => e.status === 404 || (e.data && e.data.code === "PGRST202");
  function editRequestSheet(u, similar) {
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet acc-prof" }); b0.append(b);
      const back = () => admin("users");
      const pick = new Set(["org"]);
      const og = orgPicker(u.org_type, u.org || "", u.org_dept || "");
      const msg = el("textarea", { class: "sk-input adm-ermsg", maxlength: "300", placeholder: "회원에게 보일 말 (예: 회사 이름을 정식 이름으로 맞춰 주세요)" });
      const err = el("div", { class: "acc-msg" });
      const orgBox = el("div", {}, el("div", { class: "grp" }, "바꿀 소속"), og.el,
        similar.length ? el("div", { class: "chips adm-simpick" }, el("span", { class: "small" }, "비슷한 이름"), ...similar.map((n) => el("button", { class: "chip", onclick: () => { og.input.value = n; } }, n))) : "",
        el("p", { class: "small" }, "지금 값 그대로 두면 바꿀 값 없이 '소속을 확인해 주세요'로 보냅니다."));
      const chips = el("div", { class: "chips" });
      const paint = () => {
        chips.replaceChildren(...Object.entries(FIELD_T).map(([k, t]) => el("button", { class: "chip" + (pick.has(k) ? " on" : ""), onclick: () => { if (pick.has(k)) pick.delete(k); else pick.add(k); paint(); } }, t)));
        orgBox.style.display = pick.has("org") ? "" : "none";
      };
      paint();
      const send = async () => {
        const fail = (t) => { err.textContent = t; err.className = "acc-msg err"; };
        err.textContent = "";
        if (!pick.size) return fail("수정요청할 항목을 골라 주세요");
        let prop = null;
        if (pick.has("org")) {
          const oe = og.check(); if (oe) return fail(oe);
          if (og.type !== u.org_type || og.org !== (u.org || "") || (og.dept || "") !== (u.org_dept || "")) prop = { t: og.type, o: og.org, d: og.dept };
        }
        const m = msg.value.trim() || null;
        try {
          await withBusy("보내는 중…", async () => {
            let r;
            try { r = await rpc("admin_edit_request", { p_id: u.id, p_fields: [...pick], p_msg: m, p_org_type: prop && prop.t, p_org: prop && prop.o, p_org_dept: prop && prop.d }); }
            catch (e) {
              if (!noFn(e)) throw e;
              // 옛 서버: 같은 구분 안에서 이름만 바꾸는 요청은 예전 함수로 보낼 수 있음
              if (!(prop && prop.t === u.org_type && prop.t !== "personal" && (prop.d || "") === (u.org_dept || "") && pick.size === 1 && !m)) throw new Error("서버 업데이트가 필요합니다 — Supabase › SQL Editor 에서 01_strcad_account.sql (v2.99) 을 실행해 주세요");
              r = await rpc("admin_org_suggest", { p_ids: [u.id], p_org: prop.o });
            }
            if (r && r.error) throw new Error(r.error);
          });
          toast(`${u.name || u.email} 님에게 수정요청을 보냈습니다`, 2600); back();
        } catch (e) { fail(e.offline ? "인터넷 연결이 필요합니다" : e.message || String(e)); }
      };
      b.append(el("h3", {}, "✏️ 수정요청"), el("p", {}, el("b", {}, u.name || "(이름 없음)"), " 님 · 지금 소속: " + (orgTxt(u.org_type, u.org, u.org_dept) || "-")),
        el("div", { class: "grp" }, "확인할 항목"), chips, orgBox, el("div", { class: "grp" }, "전할 말 (선택)"), msg, err,
        el("p", { class: "small" }, "회원이 앱을 열면 확인 창이 뜨고, 앱이 꺼져 있으면 휴대폰 알림이 갑니다 (보통 15분 안, 절전 중이면 더 늦을 수 있음 · v2.124 이상 앱). 회원이 수락하거나 직접 고치기 전에는 바뀌지 않습니다."),
        el("div", { class: "btns" }, backBtn(back), el("span", { class: "sp" }), el("button", { class: "b ok", onclick: send }, "수정요청 보내기")));
      setBack(back);
    });
  }
  // (v2.99) 설정 › 관리자 변경: 이용한 회원 중에서 관리자를 지정 · 해제
  function adminPick() {
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet acc-admin" }); b0.append(b);
      const back = () => admin("config");
      const qi = el("input", { type: "search", class: "sk-input", placeholder: "성함 · 이메일 · 회사 찾기" });
      const box = el("div", {}, el("p", { class: "small" }, "불러오는 중…"));
      let list = [];
      const setRole = async (u, on) => {
        const who = `${u.name || "(이름 없음)"} (${u.email})`;
        if (!confirm(on ? `${who} 을(를) 관리자로 지정할까요?\n회원 정보 보기 · 정지 · 쿠폰 · 설정까지 모두 할 수 있게 됩니다.` : `${who} 의 관리자 지정을 해제할까요?`)) return;
        try { await withBusy("저장 중…", () => rpc("admin_set_user", { p_id: u.id, p_role: on ? "admin" : "user" })); toast(on ? "관리자로 지정했습니다" : "관리자를 해제했습니다"); await load(); }
        catch (e) { alert(e.message || e); }
      };
      const row = (u) => el("div", { class: "adm-item t-" + typeOf(u) },
        el("div", { class: "adm-main" }, el("b", {}, u.name || "(이름 없음)"), el("span", {}, [ORG_T[u.org_type], orgName(u)].filter(Boolean).join(" · ")), el("small", {}, u.email)),
        !u.is_admin ? el("button", { class: "b ok", onclick: () => setRole(u, true) }, "관리자로 지정")
          : u.role !== "admin" ? el("span", { class: "adm-badge pro" }, "대표 관리자")
          : u.id === sess.user.id ? el("span", { class: "adm-badge pro" }, "나")
          : el("button", { class: "b danger", onclick: () => setRole(u, false) }, "해제"));
      const paint = () => {
        const k = qi.value.trim().toLowerCase(), hit = (u) => !k || [u.name, u.email, u.org, u.login_id].some((v) => String(v || "").toLowerCase().includes(k));
        const adm = list.filter((u) => u.is_admin), rest = list.filter((u) => !u.is_admin && u.profile_ok && !u.revoked && hit(u)).sort((a, c) => (a.name || "").localeCompare(c.name || "", "ko"));
        box.replaceChildren(el("div", { class: "grp" }, `지금 관리자 ${adm.length}명`), el("div", { class: "adm-list" }, ...adm.map(row)),
          el("div", { class: "grp" }, `회원 ${rest.length}명`), rest.length ? el("div", { class: "adm-list" }, ...rest.map(row)) : el("p", { class: "small" }, "맞는 회원이 없습니다."));
      };
      const load = async () => { list = await rpc("admin_users", { p_q: null }); paint(); };
      qi.addEventListener("input", paint);
      b.append(el("h3", {}, "👑 관리자 변경"), el("p", { class: "small" }, "가입한 회원 중에서 관리자를 지정합니다. 정지된 회원과 가입 정보를 아직 안 넣은 회원은 나오지 않습니다."), qi, box,
        el("div", { class: "btns" }, backBtn(back), el("span", { class: "sp" })));
      setBack(back);
      load().catch((e) => box.replaceChildren(el("p", { class: "acc-msg err" }, e.offline ? "관리자 기능은 인터넷이 필요합니다" : e.message || String(e))));
    });
  }
  const admOpen = new Set(), admGrpOpen = new Set();
  async function admUsers(body, q) {
    const [list, co, tm] = await Promise.all([rpc("admin_users", { p_q: q || null }), rpc("admin_work_members").catch((e) => { if (e.status === 404) return {}; throw e; }),
      rpc("admin_teams").catch((e) => { if (e.status === 404) return null; throw e; })]);                        // 팀 (04_team.sql 을 넣기 전이면 null)
    // 팀 · 직급: 고르는 값은 자리(JSON). 팀장이 맡은 팀을 1 · 3팀처럼 따로 고르는 것은 일정관리 › 내 팀 › 사람 관리에서
    const mine = tm ? await rpc("team_my").catch(() => null) : null, cnt = (mine && mine.n) || { D: 2, I: 2, S: 2 }, seatV = (m) => (m ? JSON.stringify({ dept: m.dept, role: m.role || (m.lead ? "lead" : "staff"), team: m.team, teams: m.teams || [] }) : ""), seatT = (v) => (v && window.TEAM ? TEAM.seat(JSON.parse(v)) : "팀 없음"), tmOf = (u) => seatV((tm || {})[u.id]);
    const TM = ["", ...["D", "I", "S"].flatMap((d) => { const N = Array.from({ length: cnt[d] }, (_, i) => i + 1); return [...N.map((t) => ({ dept: d, role: "staff", team: t, teams: [] })), { dept: d, role: "lead", team: 0, teams: N }, { dept: d, role: "chief", team: 0, teams: [] }].map(seatV); })], TOP = ["head", "mgr", "ceo"];
    const tmList = (u) => { const m = (tm || {})[u.id], v = tmOf(u), L = [...TM, ...TOP.map((r) => (m && m.role === r ? v : seatV({ dept: (m && m.dept) || "D", role: r, team: 0, teams: [] })))]; return L.includes(v) ? L : [v, ...L]; };
    const tmSet = async (u, v) => {
      const x = v ? JSON.parse(v) : null;
      try { const r = await rpc("team_my", { p_do: "give", p_v: { id: u.id, ...(x || {}) } }).catch((e) => { if (e.status === 404 && (!x || x.role === "staff" || x.role === "lead")) return rpc("admin_team_set", { p_id: u.id, p_dept: x ? x.dept : null, p_team: x ? x.team : 0 }); throw e; }); if (r && r.error) { alert(r.error); return reload(); } toast(`${u.name || u.email} 님: ${seatT(v)}`); if (window.TEAM) TEAM.sync(); await reload(); }
      catch (e) { alert(e.message || e); }
    };
    for (const u of list) u.co_ok = u.profile_ok ? (co || {})[u.id] : undefined;        // 회사 확인: true · false · undefined(회사 아님)
    const coSet = async (u, on) => {
      const who = u.name || u.email;
      if (!confirm(on ? `${who} 님이 '${u.org}' 직원이 맞나요?\n\n확인하면 같은 회사로 확인된 회원끼리 과업 목록을 함께 보고 고칩니다. ${who} 님이 혼자 쓰던 과업도 회사 목록에 들어갑니다.`
        : `${who} 님이 '${u.org}' 과업 목록을 더 못 보게 할까요?\n이 회원이 올린 과업은 회사 목록에 남습니다.`)) return;
      try { const r = await rpc("admin_work_member_set", { p_id: u.id, p_org: u.org, p_ok: on }); if (r && r.error) { alert(r.error); return; } toast(on ? "회사 확인" : "회사 확인 취소"); await reload(); } catch (e) { alert(e.message || e); }
    };
    const qi = el("input", { type: "search", class: "sk-input", placeholder: "성함 · 이메일 · 회사 · 휴대폰 찾기", value: q || "" });
    qi.addEventListener("keydown", (e) => { if (e.key === "Enter") admUsers(body, qi.value.trim()).catch((x) => alert(x.message)); });
    const reload = () => admUsers(body, qi.value.trim()).catch((x) => alert(x.message));
    const set = async (u, args, done) => { try { await rpc("admin_set_user", Object.assign({ p_id: u.id }, args)); toast(done); await reload(); } catch (e) { alert(e.message || e); } };
    const F = { all: ["전체", () => true], mk: ["행사 동의", (u) => u.marketing], stop: ["정지", (u) => u.revoked], co: ["회사 확인 전", (u) => u.co_ok === false], dup: ["중복 의심", (u) => +u.dup > 0], noprof: ["가입 정보 없음", (u) => !u.profile_ok], stu: ["학생", (u) => u.org_type === "student"] };
    const shown = list.filter(F[admFilter][1]);
    const devBox = (u) => {
      const box = el("div", { class: "adm-devs" }, el("small", {}, "불러오는 중…"));
      const load = async () => {
        const r = await rpc("admin_user_devices", { p_id: u.id });
        const lim = u.dev_limit_set;
        box.replaceChildren(
          el("small", {}, `기기 ${r.devices.length}/${r.limit >= 99 ? "제한 없음" : r.limit + "대"} · 30일 바꾸기 ${r.swaps.length}번 (남은 ${r.swaps_left >= 99 ? "제한 없음" : r.swaps_left})`),
          ...r.devices.map((d) => el("div", { class: "adm-dev" }, el("span", {}, `${d.label || "기기"} · 마지막 ${dt16(d.last_at)} · 처음 ${d10(d.first_at)}`),
            el("button", { class: "b gray", onclick: async () => { if (!confirm(`${d.label || "기기"} 를 빼까요? (바꾸기 횟수 안 셈)`)) return; try { await rpc("admin_device_del", { p_id: u.id, p_dev: d.dev_id }); toast("기기 뺌"); load(); } catch (e) { alert(e.message); } } }, "빼기"))),
          el("div", { class: "chips" }, el("span", { class: "small" }, "기기 수"),
            ...[[0, "등급 기본"], [1, "1대"], [2, "2대"], [3, "3대"], [5, "5대"]].map(([v, t]) => el("button", { class: "chip" + ((v === 0 && !lim) || v === lim ? " on" : ""), onclick: () => set(u, { p_dev_limit: v }, `기기 수 ${t}`) }, t))),
          r.swaps.length ? el("button", { class: "b gray", onclick: () => set(u, { p_reset_swaps: true }, "바꾸기 횟수 초기화") }, "바꾸기 횟수 초기화") : "");
      };
      return { box, load };
    };
    const erPend = (u) => u.edit_request && u.edit_request.status === "pending";
    const similarNames = (u) => (u.org_type === "company" || u.org_type === "student" ? [...new Set(list.filter((x) => x.org_type === u.org_type).map((x) => (x.org || "").trim()))].filter((n) => n && n !== (u.org || "").trim() && orgSimilar(n, u.org)) : []);
    const erNote = (u) => { const r = u.edit_request; if (!r) return "";
      return el("small", { class: "adm-ernote" }, `✏️ ${ER_T[r.status] || ""} ${d10(r.decided_at || r.created_at)} · ${fieldsTxt(r)}${r.new_org_type ? " → " + orgTxt(r.new_org_type, r.new_org, r.new_org_dept) : ""}${r.reply ? ` · 답: ${r.reply}` : ""}`); };
    const item = (u) => {
      const dv = devBox(u);
      const det = el("details", { class: "adm-more" }, el("summary", {}, `📱 기기 ${u.dev_n || 0}${u.dev_limit >= 99 ? "" : "/" + u.dev_limit} · 메모`),
        el("div", { class: "adm-memo" }, u.memo ? el("p", {}, "📝 " + u.memo) : "",
          el("button", { class: "b gray", onclick: () => { const v = prompt("관리자 메모 (본인에게는 안 보임, 비우면 지움)", u.memo || ""); if (v != null) set(u, { p_memo: v }, "메모 저장"); } }, u.memo ? "메모 고치기" : "메모")),
        dv.box);
      det.addEventListener("toggle", () => { if (det.open && !det.dataset.ld) { det.dataset.ld = "1"; dv.load().catch((e) => dv.box.replaceChildren(el("small", {}, e.message))); } });
      return el("div", { class: "adm-item adm-user" + (u.revoked ? " off" : "") },
        el("div", { class: "adm-main" },
          el("b", {}, u.name || "(이름 없음)", u.birth ? el("small", {}, " " + birthTxt(u.birth)) : ""),
          el("span", {}, [u.org_type || u.org ? orgTxt(u.org_type, u.org, u.org_dept) : "", u.phone].filter(Boolean).join(" · ") || "가입 정보 입력 전"),
          el("span", {}, [u.login_id ? "아이디 " + u.login_id : "아이디 없음", u.email].join(" · ")),
          u.change && u.change.status === "pending" ? el("small", { class: "acc-warn" }, "⏳ 변경 요청 대기 — [변경 요청] 탭") : "",
          erNote(u),
          u.co_ok == null ? "" : el("small", { class: u.co_ok ? "" : "acc-warn" }, u.co_ok ? "과업 공유: 회사 회원들과 같이 봄" : "과업 공유: 회사 확인 전 (혼자만 봄)"),
          tm && u.co_ok ? el("label", { class: "adm-team" }, "팀 ", el("select", { onchange: (e) => tmSet(u, e.target.value) }, ...tmList(u).map((v) => el("option", v === tmOf(u) ? { value: v, selected: "" } : { value: v }, seatT(v))))) : "",
          el("small", {}, [u.joined_at ? "가입 " + d10(u.joined_at) : "로그인 " + d10(u.created_at), u.last_seen ? "최근 " + d10(u.last_seen) : "", u.marketing ? "행사 안내 동의 " + d10(u.marketing_at) : ""].filter(Boolean).join(" · ")),
          +u.dup > 0 ? el("small", { class: "acc-warn" }, `⚠ 같은 성함 · 생년월일의 다른 계정 ${u.dup}개`) : "",
          u.memo ? el("small", { class: "adm-memo1" }, "📝 " + u.memo) : ""),
        el("span", { class: "adm-badge " + (u.plan === "pro" ? "pro" : u.plan === "trial" ? "" : "off") }, srcTxt(u)),
        el("div", { class: "adm-acts" },
          el("button", { class: "b gray", onclick: () => { const v = prompt("프로 기간 더하기 (일)", "30"); if (!v || !(+v > 0)) return;
            const base = u.pro_until && Date.parse(u.pro_until) > Date.now() ? Date.parse(u.pro_until) : Date.now();
            set(u, { p_pro_until: new Date(base + +v * 864e5).toISOString(), p_revoked: false }, `+${v}일`); } }, "+기간"),
          u.revoked ? el("button", { class: "b gray", onclick: () => set(u, { p_revoked: false }, "정지 해제") }, "정지 해제")
            : el("button", { class: "b danger", onclick: () => { const why = prompt(`${u.name || u.email} 을(를) 이용 정지할까요?\n체험 · 쿠폰 · 회사 명단 모두 막히고 뷰어가 됩니다.\n\n정지 이유 (메모에 남음):`, u.memo || "이상 가입"); if (why == null) return; set(u, { p_revoked: true, p_clear_pro: true, p_memo: why }, "이용 정지"); } }, "정지"),
          u.profile_ok ? el("button", { class: "b edit", onclick: () => editRequestSheet(u, similarNames(u)) }, "수정요청") : "",
          u.co_ok === false ? el("button", { class: "b ok", onclick: () => coSet(u, true) }, "회사 확인") : u.co_ok && !u.is_admin ? el("button", { class: "b gray", onclick: () => coSet(u, false) }, "확인 취소") : "",
          erPend(u) ? el("button", { class: "b gray", onclick: async () => { try { await rpc("admin_edit_request_cancel", { p_id: u.id }); toast("수정요청 취소"); await reload(); } catch (e) { alert(e.message || e); } } }, "요청 취소") : ""),
        det);
    };
    // (v2.88) 목록은 이름 · 소속만, [정보 보기]를 눌러야 자세히 (item)
    // (v2.99) 줄 = 등급 · 남은 기간 · 이름 · 소속 · 회사 이름, 왼쪽 띠 색 = 회사 / 개인 / 학생
    const sugBadge = (u) => {
      if (u.edit_request) return el("i", { class: "adm-sug " + u.edit_request.status }, ER_T[u.edit_request.status] || "");
      const g = u.org_suggest; if (!g) return ""; const t = { pending: "소속 확인 대기", accepted: "소속 맞춤 수락", rejected: "소속 맞춤 거절" }[g.status]; return t ? el("i", { class: "adm-sug " + g.status }, t) : ""; };
    const urow = (u) => {
      const d = el("details", { class: "adm-u t-" + typeOf(u) + (u.revoked ? " off" : ""), open: admOpen.has(u.id) ? "" : null },
        el("summary", {}, ...planBadges(u), el("b", {}, u.name || "(이름 없음)"), typeTag(typeOf(u)), orgName(u) ? el("span", { class: "adm-u-org" }, orgName(u)) : "",
          sugBadge(u), el("span", { class: "sp" }), el("span", { class: "adm-see" }, "정보 보기")));
      let built = false;
      const build = () => { if (!built) { built = true; d.append(item(u)); } };
      if (admOpen.has(u.id)) build();
      d.addEventListener("toggle", () => { if (d.open) { admOpen.add(u.id); build(); } else admOpen.delete(u.id); });
      return d;
    };
    const T = { all: ["전체", () => true], company: ["회사", (u) => u.org_type === "company"], personal: ["개인", (u) => u.org_type === "personal"], student: ["학생", (u) => u.org_type === "student"], none: ["미입력", (u) => typeOf(u) === "none"] };
    const P = { all: ["전체", () => true], basic: ["베이직", (u) => !isProU(u)], pro: ["프로", isProU] };
    const byPlan = shown.filter(P[admPlan][1]), byType = shown.filter(T[admType][1]);      // 숫자는 다른 쪽 구분을 고른 상태에서 센 것
    const inType = byPlan.filter(T[admType][1]);
    let listEl;
    if (admView === "list") {
      listEl = el("div", { class: "adm-list" }, ...inType.slice().sort((a, b) => (a.name || "").localeCompare(b.name || "", "ko")).map(urow));
    } else {
      const groups = new Map();
      for (const u of inType) {
        const t = u.org_type || "none", nm = t === "personal" ? "개인" : t === "none" ? "가입 정보 입력 전" : (u.org || "").trim() || "(이름 없음)";
        const k = t + "|" + nm;
        if (!groups.has(k)) groups.set(k, { k, t, nm, users: [] });
        groups.get(k).users.push(u);
      }
      const G0 = [...groups.values()];
      const simOf = (g) => (g.t === "company" || g.t === "student" ? G0.filter((h) => h !== g && h.t === g.t && orgSimilar(g.nm, h.nm)) : []);
      // 비슷한 소속끼리 붙여 보이기: 묶음(서로 비슷한 것들) 단위로 인원 많은 순, 묶음 안은 인원 순
      const cl = new Map(); let cn = 0;
      for (const g of G0) if (!cl.has(g)) { const q = [g]; cl.set(g, cn); while (q.length) { const x = q.pop(); for (const h of simOf(x)) if (!cl.has(h)) { cl.set(h, cn); q.push(h); } } cn++; }
      const tot = new Map(); for (const g of G0) tot.set(cl.get(g), (tot.get(cl.get(g)) || 0) + g.users.length);
      const G = G0.sort((a, b) => tot.get(cl.get(b)) - tot.get(cl.get(a)) || cl.get(a) - cl.get(b) || b.users.length - a.users.length || a.nm.localeCompare(b.nm, "ko"));
      listEl = el("div", { class: "adm-groups" }, ...G.map((g) => {
        const sims = simOf(g);
        const d = el("details", { class: "adm-grp t-" + g.t, open: admGrpOpen.has(g.k) || q || G.length === 1 ? "" : null },   // 찾기 중이거나 묶음 1개면 펼침
          el("summary", {}, typeTag(g.t), el("b", {}, g.nm), el("span", { class: "adm-grp-n" }, `${g.users.length}명`)),
          sims.length ? el("p", { class: "small adm-simnote" }, `비슷한 이름의 소속: ${sims.map((h) => `${h.nm}(${h.users.length})`).join(", ")} — 고칠 회원은 정보 보기 › [수정요청]`) : "",
          el("div", { class: "adm-list" }, ...g.users.map(urow)));
        d.addEventListener("toggle", () => { if (d.open) admGrpOpen.add(g.k); else admGrpOpen.delete(g.k); });
        return d;
      }));
    }
    body.replaceChildren(qi,
      el("div", { class: "chips adm-fl" }, el("span", { class: "small" }, "구분"), ...Object.entries(T).filter(([k, [, f]]) => k !== "none" || admType === "none" || shown.some(f)).map(([k, [t, f]]) => el("button", { class: `chip t-${k}` + (admType === k ? " on" : ""), onclick: () => { admType = k; reload(); } }, `${t} ${byPlan.filter(f).length}`))),
      el("div", { class: "chips adm-fl" }, el("span", { class: "small" }, "등급"), ...Object.entries(P).map(([k, [t, f]]) => el("button", { class: "chip" + (admPlan === k ? " on" : ""), onclick: () => { admPlan = k; reload(); } }, `${t} ${byType.filter(f).length}`))),
      el("div", { class: "chips adm-fl" }, el("span", { class: "small" }, "보기"),
        el("button", { class: "chip" + (admView !== "list" ? " on" : ""), onclick: () => { admView = "group"; reload(); } }, "소속별"),
        el("button", { class: "chip" + (admView === "list" ? " on" : ""), onclick: () => { admView = "list"; reload(); } }, "이름순 목록")),
      el("details", { class: "adm-morefilter", open: admFilter !== "all" ? "" : null }, el("summary", {}, `더 거르기${admFilter !== "all" ? " · " + F[admFilter][0] : ""}`),
        el("div", { class: "chips" }, ...Object.entries(F).filter(([k]) => k !== "stu").map(([k, [t, f]]) => el("button", { class: "chip" + (admFilter === k ? " on" : ""), onclick: () => { admFilter = k; reload(); } }, `${t} ${list.filter(f).length}`)))),
      el("p", { class: "small" }, `${inType.length}명 · 이름을 누르면 정보 보기 · 회사 명단 직원은 [회사 명단]에서 관리`),
      listEl);
  }
  // (v2.85) 성함 · 생년월일 · 휴대폰 변경 요청 — 승인/거절
  async function admChanges(body) {
    const list = await rpc("admin_changes");
    const decide = async (c, ok) => {
      let why = null;
      if (ok) { if (!confirm(`${c.name || c.email} 의 정보를 바꿀까요?\n${chgTxt(c)}`)) return; }
      else { why = prompt("거절 이유 (본인에게 보입니다)", "본인 확인이 필요합니다 — 연락 주세요"); if (why == null) return; }
      try { const r = await rpc("admin_change_decide", { p_id: c.id, p_ok: ok, p_reason: why }); if (r && r.error) { alert(r.error); return; } toast(ok ? "승인 — 다음 접속 때 반영" : "거절"); closeModal(); admin("changes"); }
      catch (e) { alert(e.message || e); }
    };
    const diff = (t, a, b2) => (b2 ? el("div", { class: "adm-diff" }, el("span", {}, t), el("s", {}, a || "-"), " → ", el("b", {}, b2)) : "");
    const item = (c) => el("div", { class: "adm-item adm-user" + (c.status === "pending" ? "" : " off") },
      el("div", { class: "adm-main" },
        el("b", {}, c.name || "(이름 없음)", el("small", {}, ` ${c.login_id || ""} · ${c.email || "(탈퇴)"}`)),
        diff("성함", c.name, c.new_name), diff("생년월일", birthTxt(c.birth), c.new_birth && birthTxt(c.new_birth)), diff("휴대폰", c.phone, c.new_phone), diff("소속", orgTxt(c.org_type, c.org, c.org_dept), c.new_org_type && orgTxt(c.new_org_type, c.new_org, c.new_org_dept)),
        c.reason ? el("small", {}, "이유: " + c.reason) : "",
        el("small", {}, `요청 ${dt16(c.created_at)}` + (c.status === "pending" ? "" : ` · ${c.status === "approved" ? "승인" : "거절"} ${dt16(c.decided_at)}${c.reject_reason ? " — " + c.reject_reason : ""}`))),
      c.status === "pending" ? el("div", { class: "adm-acts" }, el("button", { class: "b ok", onclick: () => decide(c, true) }, "승인"), el("button", { class: "b danger", onclick: () => decide(c, false) }, "거절"))
        : el("span", { class: "adm-badge " + (c.status === "approved" ? "pro" : "off") }, c.status === "approved" ? "승인" : "거절"));
    const pend = list.filter((c) => c.status === "pending"), done = list.filter((c) => c.status !== "pending");
    body.replaceChildren(el("p", { class: "small" }, "성함 · 생년월일 · 휴대폰은 회원이 직접 못 바꾸고 여기서 승인해야 바뀝니다. 휴대폰 번호가 다른 계정과 겹치면 승인되지 않습니다."),
      el("div", { class: "grp" }, `대기 ${pend.length}건`), pend.length ? el("div", { class: "adm-list" }, ...pend.map(item)) : el("p", { class: "small" }, "대기 중인 요청이 없습니다."),
      done.length ? el("details", {}, el("summary", {}, `처리한 요청 ${done.length}건`), el("div", { class: "adm-list" }, ...done.map(item))) : "");
  }
  async function admRoster(body) {
    const list = await rpc("admin_roster");
    const em = el("input", { type: "email", class: "sk-input", placeholder: "구글 이메일" }), nm = el("input", { type: "text", class: "sk-input", placeholder: "이름" }), dp = el("input", { type: "text", class: "sk-input", placeholder: "부서" });
    const add = async (e1, n1, d1, quiet) => { await rpc("admin_roster_set", { p_email: e1, p_name: n1 || null, p_dept: d1 || null, p_active: true }); if (!quiet) toast(`${e1} 추가 — 프로(회사)`); };
    const bulk = el("textarea", { class: "sk-input adm-bulk", placeholder: "여러 명 한 번에: 한 줄에 한 명\n이메일, 이름, 부서\nkim@gmail.com, 김현장, 구조1팀" });
    const act = list.filter((r) => r.active), old = list.filter((r) => !r.active);
    const row = (r) => el("div", { class: "adm-item" + (r.active ? "" : " off") },
      el("div", { class: "adm-main" }, el("b", {}, r.name || "(이름 없음)"), el("span", {}, r.email), el("small", {}, [r.dept, r.joined ? "가입함" : "아직 로그인 안 함", r.active ? "" : "해제 " + d10(r.removed_at)].filter(Boolean).join(" · "))),
      el("div", { class: "adm-acts" }, r.active
        ? el("button", { class: "b danger", onclick: async () => { if (!confirm(`${r.name || r.email} 을(를) 회사 명단에서 해제할까요? (퇴사 — 프로 이용권 끊김)`)) return; try { await rpc("admin_roster_set", { p_email: r.email, p_active: false }); toast("해제 — 다음 접속 때 베이직"); admRoster(body); } catch (e) { alert(e.message); } } }, "해제")
        : el("button", { class: "b gray", onclick: async () => { try { await rpc("admin_roster_set", { p_email: r.email, p_active: true }); toast("다시 추가"); admRoster(body); } catch (e) { alert(e.message); } } }, "복구")));
    body.replaceChildren(
      el("p", { class: "small" }, "명단의 구글 이메일로 로그인하면 프로(회사), 해제하면 다음 접속 때 베이직 (인터넷이 끊긴 기기는 저장된 이용권이 끝나는 날)."),
      el("div", { class: "acc-row adm-add" }, em, nm, dp, el("button", { class: "b ok", onclick: async () => { const v = em.value.trim(); if (!v) { em.focus(); return; } try { await add(v, nm.value.trim(), dp.value.trim()); admRoster(body); } catch (e) { alert(e.message || e); } } }, "추가")),
      el("details", { class: "adm-bulkbox" }, el("summary", {}, "여러 명 붙여넣기"), bulk, el("button", { class: "b ok", onclick: async () => {
        const lines = bulk.value.split(/\n/).map((s) => s.split(/[,\t]/).map((x) => x.trim())).filter((a) => a[0] && a[0].includes("@"));
        if (!lines.length) { toast("이메일이 있는 줄이 없습니다"); return; }
        let ok = 0, bad = [];
        await withBusy("명단 추가 중…", async (bz) => { for (const [e1, n1, d1] of lines) { try { await add(e1, n1, d1, true); ok++; } catch (e) { bad.push(`${e1}: ${e.message}`); } bz.set("명단 추가 중…", `${ok}/${lines.length}`); } });
        toast(`${ok}명 추가`); if (bad.length) alert("추가 못 한 줄:\n" + bad.join("\n")); admRoster(body); } }, `추가`)),
      el("div", { class: "grp" }, `재직 ${act.length}명`), el("div", { class: "adm-list" }, ...act.map(row)),
      old.length ? el("details", {}, el("summary", {}, `해제(퇴사) ${old.length}명`), el("div", { class: "adm-list" }, ...old.map(row))) : "");
  }
  async function admCoupons(body) {
    const list = await rpc("admin_coupons");
    let days = 30;
    const dIn = el("input", { type: "number", class: "sk-input", value: "30", min: "1" }), uIn = el("input", { type: "number", class: "sk-input", value: "1", min: "1" });
    const xIn = el("input", { type: "date", class: "sk-input" }), mIn = el("input", { type: "text", class: "sk-input", placeholder: "메모 (업체 · 행사)" });
    const chips = el("div", { class: "chips" }, ...[7, 30, 90, 365].map((d) => el("button", { class: "chip" + (d === days ? " on" : ""), onclick: (ev) => { days = d; dIn.value = d; chips.querySelectorAll(".chip").forEach((c) => c.classList.remove("on")); ev.currentTarget.classList.add("on"); } }, `${d}일`)));
    const made = el("div", { class: "adm-made" });
    const create = async () => {
      const dd = +dIn.value; if (!(dd > 0)) { dIn.focus(); return; }
      try {
        const r = await rpc("admin_coupon_create", { p_days: dd, p_max_uses: Math.max(1, +uIn.value || 1), p_expires_at: xIn.value ? new Date(xIn.value + "T23:59:59").toISOString() : null, p_memo: mIn.value.trim() || null });
        made.replaceChildren(el("small", {}, `${dd}일 · ${Math.max(1, +uIn.value || 1)}명용`), el("b", {}, r.code),
          el("button", { class: "b ok", onclick: () => { try { navigator.clipboard.writeText(r.code); toast("복사했습니다"); } catch (e) { prompt("복사하세요", r.code); } } }, "복사"));
        const l2 = await rpc("admin_coupons"); listBox.replaceChildren(...l2.map(item));
      } catch (e) { alert(e.message || e); }
    };
    const item = (c) => el("details", { class: "adm-item cp" + (c.active ? "" : " off") },
      el("summary", {}, el("b", {}, c.code), el("span", {}, `${c.days}일 · ${c.used}/${c.max_uses}명${c.expires_at ? " · 마감 " + d10(c.expires_at) : ""}${c.memo ? " · " + c.memo : ""}`),
        el("span", { class: "adm-badge " + (c.active ? "pro" : "off") }, c.active ? "사용 가능" : "꺼짐")),
      el("div", { class: "adm-uses" }, c.users.length ? c.users.map((u) => el("div", {}, `${u.name || ""} ${u.email || "(탈퇴)"} · ${String(u.at).slice(0, 16).replace("T", " ")}`)) : el("small", {}, "아직 쓴 사람 없음")),
      el("button", { class: "b gray", onclick: async () => { try { const l2 = await rpc("admin_coupon_set", { p_code: c.code, p_active: !c.active }); listBox.replaceChildren(...l2.map(item)); } catch (e) { alert(e.message); } } }, c.active ? "쿠폰 끄기" : "다시 켜기"));
    const listBox = el("div", { class: "adm-list" }, ...list.map(item));
    body.replaceChildren(el("div", { class: "grp" }, "쿠폰 만들기"), chips,
      el("div", { class: "acc-row adm-cpform" }, el("label", {}, "기간(일)", dIn), el("label", {}, "사용 인원", uIn), el("label", {}, "등록 마감", xIn)), mIn,
      el("button", { class: "bigbtn", onclick: create }, "쿠폰 만들기"), made,
      el("div", { class: "grp" }, `쿠폰 ${list.length}개`), listBox);
  }
  async function admConfig(body) {
    const p = await http("/rest/v1/rpc/app_public", { body: {} });
    const set = async (k, v) => { try { const r = await rpc("admin_config_set", { p_k: k, p_v: String(v) }); pub = { enforce: String(r.enforce), offline_days: String(r.offline_days), trial_days: String(r.trial_days || 14) }; LS.set("acc_pub", pub); await refreshLicense(); toast("저장"); admConfig(body); } catch (e) { alert(e.message || e); } };
    const on = String(p.enforce) === "1";
    body.replaceChildren(
      el("div", { class: "grp" }, "관리자"),
      el("p", { class: "small" }, "가입한 회원 중에서 관리자를 지정하거나 해제합니다."),
      el("button", { class: "bigbtn navy", onclick: adminPick }, "👑 관리자 변경"),
      el("div", { class: "grp" }, "잠금 (무료 체험 기간 · 프로 기능)"),
      el("p", { class: "small" }, on ? `켜짐 — 가입 후 ${p.trial_days}일 무료 체험(베이직)이 끝나면 뷰어(보기 · 저장 · 공유만). 프로 기능(실시간 협업 · 현장 공유 합치기 · 일람표 인식)은 프로만.`
        : "꺼짐 — 기간과 상관없이 모든 사람이 모든 기능을 씁니다. 회사 명단 · 쿠폰 준비가 끝나면 켜세요."),
      el("button", { class: "bigbtn " + (on ? "ghost" : "navy"), onclick: () => { if (confirm(on ? "잠금을 끌까요? (모두 모든 기능 사용)" : `잠금을 켤까요?\n가입 후 ${p.trial_days}일이 지난 사람 중 회사 명단 · 쿠폰이 없는 사람은 뷰어가 됩니다.`)) set("enforce", on ? "0" : "1"); } }, on ? "잠금 끄기" : "잠금 켜기"),
      el("div", { class: "grp" }, "무료 체험 일수 (가입한 날부터)"),
      el("div", { class: "chips" }, ...[7, 14, 30].map((d) => el("button", { class: "chip" + (String(d) === String(p.trial_days) ? " on" : ""), onclick: () => set("trial_days", d) }, `${d}일`)),
        el("button", { class: "chip", onclick: () => { const v = prompt("무료 체험 일수 (0 = 체험 없음)", p.trial_days); if (v != null && /^\d+$/.test(v.trim())) set("trial_days", v.trim()); } }, "직접")),
      el("div", { class: "grp" }, "기기 수 (한 계정으로 동시에 쓰는 탭 · 휴대폰)"),
      el("p", { class: "small" }, "잠금이 켜져 있을 때만 막습니다. 넘으면 다른 기기를 빼야 씁니다 (빠진 기기는 다음 접속 때 뷰어). 회원별로 따로 정할 수도 있습니다 (회원 › 기기)."),
      el("div", { class: "chips" }, el("span", { class: "small" }, "베이직 · 체험"), ...[1, 2, 3].map((d) => el("button", { class: "chip" + (String(d) === String(p.dev_basic) ? " on" : ""), onclick: () => set("dev_basic", d) }, `${d}대`))),
      el("div", { class: "chips" }, el("span", { class: "small" }, "프로"), ...[1, 2, 3, 5].map((d) => el("button", { class: "chip" + (String(d) === String(p.dev_pro) ? " on" : ""), onclick: () => set("dev_pro", d) }, `${d}대`))),
      el("div", { class: "chips" }, el("span", { class: "small" }, "30일 기기 바꾸기"), ...[1, 3, 5, 10].map((d) => el("button", { class: "chip" + (String(d) === String(p.dev_swaps) ? " on" : ""), onclick: () => set("dev_swaps", d) }, `${d}번`))),
      el("div", { class: "grp" }, "오프라인 이용권 일수"),
      el("p", { class: "small" }, "인터넷이 끊겨도 프로가 유지되는 날수. 짧을수록 퇴사 처리가 빨리 반영됩니다."),
      el("div", { class: "chips" }, ...[1, 3, 7, 14].map((d) => el("button", { class: "chip" + (String(d) === String(p.offline_days) ? " on" : ""), onclick: () => set("offline_days", d) }, `${d}일`))),
      el("div", { class: "grp" }, "백업"),
      el("button", { class: "b gray", onclick: () => exportCsv(false) }, "회원 · 명단 · 쿠폰 내보내기 (CSV)"),
      el("button", { class: "b gray", onclick: () => exportCsv(true) }, "행사 안내 동의자만 내보내기 (CSV)"),
      el("p", { class: "small" }, "행사 · 이벤트 문자/메일은 '행사 안내 동의'한 회원에게만 보내세요 (광고성 정보는 수신 동의 필요)."));
  }
  async function exportCsv(mkOnly) {
    try {
      const [u, r, c] = await withBusy("내보내는 중…", () => Promise.all([rpc("admin_users"), rpc("admin_roster"), rpc("admin_coupons")]));
      const q = (v) => `"${String(v == null ? "" : v).replace(/"/g, '""')}"`;
      const d = new Date(), ymd = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`;
      if (mkOnly) {
        const m = u.filter((x) => x.marketing && !x.revoked);
        const lines = ["성함,소속구분,회사·학교,학과,휴대폰,이메일,동의일"].concat(m.map((x) => [x.name, ORG_T[x.org_type] || "", x.org, x.org_dept, x.phone, x.email, d10(x.marketing_at)].map(q).join(",")));
        const bytes = utf8("\ufeff" + lines.join("\r\n")), fn = `StrCAD_행사안내동의_${ymd}.csv`;
        if (NATIVE) await nativeShare(bytes, fn, "행사 안내 동의자 CSV");
        else { const a = el("a", { href: URL.createObjectURL(new Blob([bytes], { type: "text/csv" })), download: fn }); document.body.append(a); a.click(); a.remove(); }
        toast(`${m.length}명`); return;
      }
      const lines = ["[회원]", "이메일,성함,생년월일,소속구분,회사·학교,학과,휴대폰,행사안내동의,동의일,등급,출처,프로만료,정지,관리자,기기수,메모,첫로그인,가입정보입력,최근"]
        .concat(u.map((x) => [x.email, x.name, x.birth, ORG_T[x.org_type] || "", x.org, x.org_dept, x.phone, x.marketing, x.marketing_at, x.plan, x.source, x.pro_until, x.revoked, x.is_admin, x.dev_n, x.memo, x.created_at, x.joined_at, x.last_seen].map(q).join(",")))
        .concat(["", "[회사 명단]", "이메일,이름,부서,재직,추가,해제"]).concat(r.map((x) => [x.email, x.name, x.dept, x.active, x.added_at, x.removed_at].map(q).join(",")))
        .concat(["", "[쿠폰]", "코드,일수,인원,사용,마감,메모,사용가능,만든날"]).concat(c.map((x) => [x.code, x.days, x.max_uses, x.used, x.expires_at, x.memo, x.active, x.created_at].map(q).join(",")));
      const bytes = utf8("\ufeff" + lines.join("\r\n")), fn = `StrCAD_계정백업_${ymd}.csv`;
      if (NATIVE) await nativeShare(bytes, fn, "계정 백업 CSV");
      else { const a = el("a", { href: URL.createObjectURL(new Blob([bytes], { type: "text/csv" })), download: fn }); document.body.append(a); a.click(); a.remove(); }
    } catch (e) { alert(e.message || e); }
  }

  // ------------------------------------------------------------------ 메뉴 · 시작
  const mi = $("#miAcc"); if (mi) mi.onclick = () => myInfo();
  const ma = $("#miAdmin"); if (ma) ma.onclick = () => admin();
  setTimeout(background, 1500);
  setInterval(() => { if (document.visibilityState === "visible") background(); }, 3600 * 1000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && loggedIn() && (sess.expires_at < nowSec() || Date.now() - lastBg > 60 * 1000)) background(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") setTimeout(noticeTap, 300); });
  setTimeout(noticeTap, 2500);
  setInterval(pollNotice, 3 * 60 * 1000);

  return { orgSimilar, orgCore, orgSuggestPrompt, editRequestPrompt, setupNotice, pollNotice, noticeTap, adminPick, wheelDate, couponSheet, editInfo, editForm, pwForm, signInPw, profileForm, deviceChooser, myDev, canWork, applyLock, lockedPrompt, startScreen, signIn, signOut, myInfo, admin, need, isPro, enforced, loggedIn, isAdmin, planTxt, refreshLicense, background, paintBadge, rpc, hooks, CFG,
    get status() { return status; }, get lic() { return lic(); } };
})();
window.ACC = ACC;
