// StrCAD 현장조사 — 계정 (v2.82): 구글 로그인 · 베이직/프로 · 쿠폰 · 회사 명단 · 관리자
//  · 로그인 = 안드로이드 구글 계정 선택(Credential Manager, StrGoogleAuth 플러그인) → Supabase Auth(id_token)
//  · 등급 = 서버(Supabase, server/supabase/01_strcad_account.sql)가 정하고, 이용권(license)은 서버가 Ed25519 로 서명
//    → 앱은 공개 키로 확인해 현장 오프라인에서도 며칠(기본 3일) 등급 유지
//  · 프로 잠금(enforce)은 관리자가 켤 때까지 꺼짐 = 모두 모든 기능 사용 (켜면 프로 기능은 프로만)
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
  const needProfile = () => loggedIn() && !!status && status.profile_ok === false;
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
  async function background() {           // 앱을 열 때 · 1시간마다: 등급 · 기기 다시 확인 (퇴사 처리 · 쿠폰 반영 · 다른 기기에서 빠짐)
    if (loggedIn()) { try { await refreshLicense(); } catch (e) { /* 오프라인 = 저장된 이용권 */ } }
    else await fetchPublic();
    applyLock();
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
  function clearLogin() {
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
          loggedIn() ? el("button", { class: "b ok", onclick: () => { closeModal(); myInfo(true); } }, "쿠폰 등록")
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
            : el("button", { class: "b ok", onclick: () => { closeModal(); myInfo(true); } }, "쿠폰 등록")));
    });
  }

  // ------------------------------------------------------------------ (v2.84) 가입 정보
  const fmtPhone = (v) => { const d = String(v || "").replace(/\D/g, "").slice(0, 11);
    return d.length < 4 ? d : d.length < 8 ? d.slice(0, 3) + "-" + d.slice(3) : d.length === 11 ? `${d.slice(0, 3)}-${d.slice(3, 7)}-${d.slice(7)}` : `${d.slice(0, 3)}-${d.slice(3, 6)}-${d.slice(6)}`; };
  const birthTxt = (iso) => (iso ? String(iso).slice(0, 10).replace(/-/g, ".") : "");
  function profileForm(required) {
    $("#menu").classList.remove("show");
    const st0 = status || {};
    sheet((b0) => {
      if (required) $("#modal").dataset.lock = "1";
      const b = el("div", { class: "acc-sheet acc-prof" }); b0.append(b);
      const nm = el("input", { type: "text", class: "sk-input", value: st0.name || (sess && sess.user.name) || "", placeholder: "홍길동", autocomplete: "name" });
      const bd = el("input", { type: "text", class: "sk-input", inputmode: "numeric", maxlength: "10", value: st0.birth ? String(st0.birth).slice(0, 10).replace(/-/g, "") : "", placeholder: "19850315 (8자리)" });
      const og = el("input", { type: "text", class: "sk-input", value: st0.org || "", placeholder: "회사 이름 (개인이면 개인)", autocomplete: "organization" });
      const ph = el("input", { type: "tel", class: "sk-input", inputmode: "numeric", value: st0.phone || "", placeholder: "010-1234-5678", autocomplete: "tel" });
      ph.addEventListener("input", () => { ph.value = fmtPhone(ph.value); });
      const ag = el("input", { type: "checkbox" }); ag.checked = !!st0.profile_ok;
      const mk = el("input", { type: "checkbox" }); mk.checked = !!st0.marketing;
      const msg = el("div", { class: "acc-msg" });
      const err = (t, f) => { msg.textContent = t; msg.className = "acc-msg err"; if (f) f.focus(); };
      const save = async () => {
        const d8 = bd.value.replace(/\D/g, "");
        if (nm.value.trim().length < 2) return err("성함을 넣어 주세요", nm);
        if (!/^(19|20)\d{6}$/.test(d8)) return err("생년월일 8자리를 넣어 주세요 (예: 19850315)", bd);
        const birth = `${d8.slice(0, 4)}-${d8.slice(4, 6)}-${d8.slice(6)}`;
        if (isNaN(Date.parse(birth))) return err("생년월일을 확인해 주세요", bd);
        if (!og.value.trim()) return err("회사 이름을 넣어 주세요 (개인이면 개인)", og);
        if (!/^01[016789]\d{7,8}$/.test(ph.value.replace(/\D/g, ""))) return err("휴대폰 번호를 확인해 주세요", ph);
        if (!ag.checked) return err("개인정보 수집 · 이용에 동의해 주세요 (필수)");
        try {
          const r = await withBusy("저장 중…", () => rpc("save_profile", { p_name: nm.value.trim(), p_birth: birth, p_phone: ph.value, p_org: og.value.trim(), p_marketing: mk.checked }));
          if (r && r.error) return err(r.error);
          const first = !st0.profile_ok;
          try { await withBusy("등급 확인 중…", () => refreshLicense()); } catch (e) { if (!e.devLimit && !e.offline) throw e; }
          closeModal(); lockShown = false; applyLock();
          toast(first ? `가입 완료 · ${planTxt()}` : "가입 정보 저장", 2600);
        } catch (e) { err(e.offline ? "가입 정보 저장은 인터넷이 필요합니다" : e.message || String(e)); }
      };
      const row = (t, inp, note) => el("label", { class: "acc-f" }, el("span", {}, t), inp, note ? el("small", {}, note) : "");
      b.append(el("h3", {}, required ? "📝 가입 정보 입력" : "📝 가입 정보 수정"),
        required ? el("p", { class: "small" }, `${(sess && sess.user.email) || ""} — 처음 한 번만 넣으면 됩니다.`) : "",
        row("성함", nm), row("생년월일", bd, "만 14세 이상"), row("회사", og), row("휴대폰", ph, "번호 하나에 계정 하나"),
        el("label", { class: "acc-ck" }, ag, el("span", {}, el("b", {}, "[필수] "), "개인정보 수집 · 이용 동의 — 성함 · 생년월일 · 회사 · 휴대폰 · 구글 이메일 · 기기 정보를 회원 관리 · 부정 이용 방지에 씁니다 (탈퇴하면 지움). ",
          el("a", { href: CFG.privacy, target: "_blank" }, "자세히"))),
        el("label", { class: "acc-ck" }, mk, el("span", {}, el("b", {}, "[선택] "), "행사 · 이벤트 · 새 기능 안내 받기 (휴대폰 · 이메일). 동의하지 않아도 앱을 쓸 수 있고, 내 정보에서 언제든 끌 수 있습니다.")),
        msg,
        el("div", { class: "btns" },
          required ? el("button", { class: "b gray", onclick: () => { delete $("#modal").dataset.lock; closeModal(); signOut(true); } }, "로그아웃")
            : el("button", { class: "b gray", onclick: closeModal }, "닫기"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: save }, required ? "가입 완료" : "저장")));
      if (required) setTimeout(() => (nm.value ? bd : nm).focus(), 120);
    });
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
  }

  // ------------------------------------------------------------------ 시작 화면 (앱을 열면)
  const AWAY_MS = 60 * 60 * 1000;
  const lastActive = () => { try { return +(localStorage.getItem("lastActive") || 0); } catch (e) { return 0; } };
  const touch = () => { try { localStorage.setItem("lastActive", String(Date.now())); } catch (e) { /* ignore */ } };
  const hide = () => { const s0 = $("#login"); if (s0) s0.classList.add("hidden"); touch(); paintBadge(); lockShown = false; };
  function startScreen(force) {
    const fresh = Date.now() - lastActive() <= AWAY_MS;
    const co = window.CO && CO.me && CO.me();
    if (!force && fresh && loggedIn()) { touch(); applyLock(); return true; }
    const box = $("#login"); box.innerHTML = ""; box.classList.remove("hidden");
    const card = el("div", { class: "lg-card" });
    card.append(el("div", { class: "lg-head" }, el("img", { src: "img/logo.png", alt: "" }), el("div", {}, el("b", {}, "StrCAD 현장조사"), el("small", {}, "검토자 로그인"))));
    if (loggedIn()) {
      const nm = (status && status.name) || sess.user.name || sess.user.email;
      card.append(el("button", { class: "bigbtn navy acc-cont", onclick: () => { hide(); applyLock(); background(); } }, el("b", {}, `${nm} 님으로 계속`), el("small", {}, `${sess.user.email} · ${planTxt()}`)),
        el("button", { class: "bigbtn ghost", onclick: async () => { await signOut(false); if (await signIn()) { hide(); applyLock(); } else startScreen(true); } }, "다른 구글 계정으로"));
    } else {
      card.append(el("button", { class: "bigbtn acc-google", onclick: async () => { if (await signIn()) { hide(); applyLock(); } } }, el("span", { class: "g" }, "G"), " Google로 계속하기"),
        el("p", { class: "small" }, `처음이면 자동으로 가입되고 ${pub.trial_days || 14}일 동안 무료로 씁니다 (베이직). 쿠폰을 등록하거나, 회사 직원은 관리자가 명단에 넣으면 프로가 됩니다.`));
    }
    if (!loggedIn()) card.append(el("p", { class: "small" }, "처음 로그인할 때 한 번은 인터넷이 필요합니다. 그 뒤에는 현장에서 인터넷이 없어도 며칠 동안 그대로 쓸 수 있습니다."));
    card.append(el("p", { class: "small" }, el("a", { href: CFG.privacy, target: "_blank" }, "개인정보처리방침")));
    box.append(card);
    return true;
  }

  // ------------------------------------------------------------------ 내 정보 · 쿠폰
  function myInfo(focusCoupon) {
    $("#menu").classList.remove("show");
    sheet((b0) => {
      const b = el("div", { class: "acc-sheet" }); b0.append(b);
      b.append(el("h3", {}, "👤 내 정보 · 쿠폰"));
      if (!loggedIn()) {
        b.append(el("p", {}, "구글 계정으로 로그인하면 쿠폰을 등록하거나 회사 프로 이용권을 받을 수 있습니다."),
          el("table", { class: "acc-plans" }, el("tr", {}, el("th", {}, "베이직"), el("td", {}, `가입 후 ${pub.trial_days || 14}일 무료 — 검측점 · 사진 · 스케치 · 하중조사 · 전개도 · 파일 저장/공유 · 촬영 목록`)),
            el("tr", {}, el("th", {}, "프로"), el("td", {}, "베이직 + 실시간 협업 · 현장 공유 합치기 · 일람표 인식"))),
          el("button", { class: "bigbtn acc-google", onclick: async () => { closeModal(); if (await signIn()) myInfo(); } }, el("span", { class: "g" }, "G"), " Google로 로그인"),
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
      const cpIn = el("input", { type: "text", class: "sk-input acc-cp", placeholder: "STR-XXXX-XXXX", autocapitalize: "characters" });
      const msg = el("div", { class: "acc-msg" });
      const redeem = async () => {
        const v = cpIn.value.trim(); if (!v) { cpIn.focus(); return; }
        msg.textContent = ""; msg.className = "acc-msg";
        try {
          const r = await withBusy("쿠폰 확인 중…", () => rpc("redeem_coupon", { p_code: v }));
          if (r && r.error) { msg.textContent = r.error; msg.className = "acc-msg err"; return; }
          await refreshLicense(); closeModal();
          toast(`쿠폰 등록 — 프로 +${(r && r.added_days) || ""}일 (${planTxt()})`, 3200); myInfo();
        } catch (e) { msg.textContent = e.offline ? "쿠폰 등록은 인터넷이 필요합니다" : e.message || String(e); msg.className = "acc-msg err"; }
      };
      cpIn.addEventListener("keydown", (e) => { if (e.key === "Enter") redeem(); });
      const pro = isPro();
      b.append(el("div", { class: "acc-card" + (pro ? " pro" : "") },
          el("div", { class: "acc-plan" }, pro ? "⭐ 프로" : L && L.plan === "trial" ? "베이직 (무료 체험)" : L ? "뷰어 (입력 잠김)" : "베이직", el("small", {}, planTxt())),
          el("div", { class: "acc-who" }, el("b", {}, st0.name || sess.user.name || ""), el("span", {}, sess.user.email)),
          el("small", {}, L ? `이용권 확인: ${new Date(L.iat * 1000).toLocaleString()} · 오프라인 사용 ~${new Date(L.exp * 1000).toLocaleDateString()}` : "이용권 없음 — 인터넷 연결 후 [다시 확인]"),
          enforced() ? "" : el("small", { class: "acc-note" }, "지금은 잠금이 꺼져 있어 기간과 상관없이 모든 기능을 쓸 수 있습니다")),
        el("div", { class: "grp" }, "쿠폰 등록"),
        el("div", { class: "acc-row" }, cpIn, el("button", { class: "b ok", onclick: redeem }, "등록")), msg,
        el("div", { class: "grp" }, "가입 정보"),
        el("div", { class: "acc-info" },
          el("div", {}, el("span", {}, "생년월일"), el("b", {}, birthTxt(st0.birth) || "-")),
          el("div", {}, el("span", {}, "회사"), el("b", {}, st0.org || "-")),
          el("div", {}, el("span", {}, "휴대폰"), el("b", {}, st0.phone || "-")),
          el("div", {}, el("span", {}, "행사 안내"), el("b", {}, st0.marketing ? "받음" : "안 받음")),
          el("button", { class: "b gray", onclick: () => profileForm(false) }, "수정")),
        el("div", { class: "grp" }, "내 기기"), devBox,
        el("div", { class: "btns acc-btns" },
          isAdmin() ? el("button", { class: "b edit", onclick: () => { closeModal(); admin(); } }, "🛠 관리자") : "",
          el("button", { class: "b gray", onclick: async () => { try { await withBusy("확인 중…", () => refreshLicense()); closeModal(); myInfo(); toast(planTxt()); } catch (e) { alert(e.message || e); } } }, "다시 확인"),
          el("button", { class: "b gray", onclick: () => { if (confirm("로그아웃할까요? (기기 안의 조사 파일은 그대로)")) { closeModal(); signOut(true); } } }, "로그아웃"),
          el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")),
        el("button", { class: "acc-del", onclick: delAccount }, "회원 탈퇴"));
      if (focusCoupon) setTimeout(() => cpIn.focus(), 80);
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
      const tabs = [["users", "회원"], ["roster", "회사 명단"], ["coupons", "쿠폰"], ["config", "설정"]];
      b.append(el("h3", {}, "🛠 관리자"), el("div", { class: "seg adm-tabs" }, ...tabs.map(([k, t]) => el("button", { class: adminTab === k ? "on" : "", onclick: () => { adminTab = k; closeModal(); admin(); } }, t))), body,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")));
      ({ users: admUsers, roster: admRoster, coupons: admCoupons, config: admConfig })[adminTab](body).catch((e) => { body.replaceChildren(el("p", { class: "acc-msg err" }, e.offline ? "관리자 기능은 인터넷이 필요합니다" : e.message || String(e))); });
    });
  }
  let admFilter = "all";
  async function admUsers(body, q) {
    const list = await rpc("admin_users", { p_q: q || null });
    const qi = el("input", { type: "search", class: "sk-input", placeholder: "성함 · 이메일 · 회사 · 휴대폰 찾기", value: q || "" });
    qi.addEventListener("keydown", (e) => { if (e.key === "Enter") admUsers(body, qi.value.trim()).catch((x) => alert(x.message)); });
    const reload = () => admUsers(body, qi.value.trim()).catch((x) => alert(x.message));
    const set = async (u, args, done) => { try { await rpc("admin_set_user", Object.assign({ p_id: u.id }, args)); toast(done); await reload(); } catch (e) { alert(e.message || e); } };
    const F = { all: ["전체", () => true], mk: ["행사 동의", (u) => u.marketing], stop: ["정지", (u) => u.revoked], dup: ["중복 의심", (u) => +u.dup > 0], noprof: ["가입 정보 없음", (u) => !u.profile_ok] };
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
          el("span", {}, [u.org, u.phone].filter(Boolean).join(" · ") || "가입 정보 입력 전"),
          el("span", {}, u.email),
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
          u.role === "admin" ? el("button", { class: "b gray", onclick: () => { if (confirm("관리자 지정을 해제할까요?")) set(u, { p_role: "user" }, "관리자 해제"); } }, "관리자 해제")
            : el("button", { class: "b gray", onclick: () => { if (confirm(`${u.name || u.email} 을(를) 관리자로 지정할까요?`)) set(u, { p_role: "admin" }, "관리자 지정"); } }, "관리자로")),
        det);
    };
    body.replaceChildren(qi,
      el("div", { class: "chips" }, ...Object.entries(F).map(([k, [t, f]]) => el("button", { class: "chip" + (admFilter === k ? " on" : ""), onclick: () => { admFilter = k; reload(); } }, `${t} ${list.filter(f).length}`))),
      el("p", { class: "small" }, `${shown.length}명 · 회사 명단 직원은 [회사 명단]에서 관리`),
      el("div", { class: "adm-list" }, ...shown.map(item)));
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
        const lines = ["성함,회사,휴대폰,이메일,동의일"].concat(m.map((x) => [x.name, x.org, x.phone, x.email, d10(x.marketing_at)].map(q).join(",")));
        const bytes = utf8("\ufeff" + lines.join("\r\n")), fn = `StrCAD_행사안내동의_${ymd}.csv`;
        if (NATIVE) await nativeShare(bytes, fn, "행사 안내 동의자 CSV");
        else { const a = el("a", { href: URL.createObjectURL(new Blob([bytes], { type: "text/csv" })), download: fn }); document.body.append(a); a.click(); a.remove(); }
        toast(`${m.length}명`); return;
      }
      const lines = ["[회원]", "이메일,성함,생년월일,회사,휴대폰,행사안내동의,동의일,등급,출처,프로만료,정지,관리자,기기수,메모,첫로그인,가입정보입력,최근"]
        .concat(u.map((x) => [x.email, x.name, x.birth, x.org, x.phone, x.marketing, x.marketing_at, x.plan, x.source, x.pro_until, x.revoked, x.is_admin, x.dev_n, x.memo, x.created_at, x.joined_at, x.last_seen].map(q).join(",")))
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
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && loggedIn() && sess.expires_at < nowSec()) background(); });

  return { profileForm, deviceChooser, myDev, canWork, applyLock, lockedPrompt, startScreen, signIn, signOut, myInfo, admin, need, isPro, enforced, loggedIn, isAdmin, planTxt, refreshLicense, background, paintBadge, rpc, hooks, CFG,
    get status() { return status; }, get lic() { return lic(); } };
})();
window.ACC = ACC;
