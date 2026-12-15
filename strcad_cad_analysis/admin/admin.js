// StrCAD 서버 관리 페이지 — 사용자 · 접속 중 · 프로그램 사용 · 접속 기록 · 기기 · 설정
// 서버 API: /api/admin/* (auth_store.py), 로그인 토큰은 이 탭에만(sessionStorage) 보관
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const S = { token: sessionStorage.getItem("strcadAdmin") || "", ov: null, filter: "all", tab: "users", idleMin: 30, last: Date.now() };
  const CLIENT = { launcher: "PC 런처", mobile: "휴대폰 앱", "admin-web": "관리자 페이지" };

  // ---------------------------------------------------------------- 공통
  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "class") e.className = v;
      else if (v === true) e.setAttribute(k, "");
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) e.append(c instanceof Node ? c : String(c));
    return e;
  }
  async function api(path, body, binary) {
    const h = { Authorization: "Bearer " + S.token };
    if (body !== undefined) h["Content-Type"] = "application/json";
    const r = await fetch("../" + path, { method: body !== undefined ? "POST" : "GET", headers: h, body: body !== undefined ? JSON.stringify(body) : undefined, cache: "no-store" });
    if (binary) { if (!r.ok) throw new Error("받기 실패"); return r.blob(); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (r.status === 401) { logout(true); }
      throw new Error(j.error || ("오류 " + r.status));
    }
    return j;
  }
  let toastT;
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(toastT); toastT = setTimeout(() => t.classList.add("hidden"), 2600); }
  const dt = (s) => (s ? s.replace("T", " ").slice(0, 16) : "");
  const dur = (sec) => { sec = +sec || 0; const h = Math.floor(sec / 3600), m = Math.round((sec % 3600) / 60); return h ? `${h}시간 ${m}분` : `${m}분`; };
  const today = () => new Date().toISOString().slice(0, 10);
  const daysLeft = (d) => (d ? Math.round((new Date(d + "T00:00:00") - new Date(today() + "T00:00:00")) / 86400000) : null);
  const isOwner = () => S.ov && S.ov.me.role === "owner";
  const modName = (id) => (S.ov && S.ov.modules[id]) || id;
  function modsText(m) { if (!m || m === "*") return el("span", { class: "tag ok" }, "전체"); return m.split(",").filter(Boolean).map((x) => el("span", { class: "tag" }, modName(x))); }
  function roleTag(u) { return el("span", { class: "tag " + (u.role === "member" ? "" : u.role) }, u.role_name || u.role); }
  function fail(e) { alert(e.message || e); }

  // ---------------------------------------------------------------- 로그인
  async function showLogin() {
    $("#app").classList.add("hidden"); $("#login").classList.remove("hidden");
    try { const i = await (await fetch("../api/auth/info")).json(); $("#srvName").textContent = `${i.name} · ${i.company} — 관리자·최고관리자 계정으로 로그인하세요.`; } catch (e) { /* ignore */ }
    setTimeout(() => $("#lgId").focus(), 50);
  }
  $("#loginForm").addEventListener("submit", async (ev) => {
    ev.preventDefault(); $("#lgErr").textContent = "";
    try {
      const r = await fetch("../api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ login: $("#lgId").value.trim(), password: $("#lgPw").value, client: "admin-web" }) });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || "로그인 실패");
      if (!["admin", "owner"].includes(j.user.role)) { S.token = j.token; await api("api/logout", {}).catch(() => {}); throw new Error("관리자 계정이 아닙니다."); }
      S.token = j.token; sessionStorage.setItem("strcadAdmin", j.token); $("#lgPw").value = "";
      start();
    } catch (e) { $("#lgErr").textContent = e.message; }
  });
  function logout(expired) {
    if (S.token && !expired) api("api/logout", {}).catch(() => {});
    S.token = ""; sessionStorage.removeItem("strcadAdmin");
    if (expired) toast("로그인이 끝났습니다. 다시 로그인하세요.");
    showLogin();
  }
  $("#btnLogout").onclick = () => logout(false);
  // 자동 로그아웃 (아무것도 안 하면)
  ["click", "keydown", "mousemove"].forEach((e) => document.addEventListener(e, () => { S.last = Date.now(); }, { passive: true }));
  setInterval(() => { if (S.token && Date.now() - S.last > S.idleMin * 60000) { logout(false); toast(`${S.idleMin}분 동안 사용하지 않아 로그아웃했습니다.`); } }, 30000);

  // ---------------------------------------------------------------- 시작 · 탭
  async function start() {
    try { await loadOverview(); } catch (e) { return; }
    $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
    showTab(S.tab);
  }
  async function loadOverview() {
    S.ov = await api("api/admin/overview");
    const o = S.ov;
    S.idleMin = Math.max(5, +o.settings.admin_idle_min || 30);
    $("#hdName").textContent = o.server.name; $("#hdCompany").textContent = o.server.company;
    $("#hdMe").textContent = `${o.me.name} (${o.me.role_name})`;
    const pend = o.users.filter((u) => u.pending).length; $("#cntPending").textContent = pend || "";
    $("#cntOnline").textContent = o.users.filter((u) => u.online).length || "";
    document.title = `StrCAD 서버 관리 — ${o.server.company}`;
  }
  $$("#tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  function showTab(t) {
    S.tab = t;
    $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
    $$(".tab").forEach((x) => x.classList.toggle("hidden", x.id !== "tab-" + t));
    ({ users: renderUsers, online: loadOnline, usage: loadUsage, events: loadEvents, devices: loadDevices, settings: renderSettings })[t]();
  }
  setInterval(async () => { if (!S.token || $("#app").classList.contains("hidden") || $("#modal:not(.hidden)")) return;
    try { await loadOverview(); if (S.tab === "online") loadOnline(); else if (S.tab === "users") renderUsers(); } catch (e) { /* ignore */ } }, 20000);
  $$("[data-refresh]").forEach((b) => (b.onclick = () => showTab(b.dataset.refresh)));

  // ---------------------------------------------------------------- 사용자
  $$("#userFilter button").forEach((b) => (b.onclick = () => { S.filter = b.dataset.f; $$("#userFilter button").forEach((x) => x.classList.toggle("on", x === b)); renderUsers(); }));
  $("#userSearch").oninput = () => renderUsers();
  function renderUsers() {
    const q = $("#userSearch").value.trim().toLowerCase();
    const tb = $("#userTable tbody"); tb.innerHTML = "";
    const list = S.ov.users.filter((u) => {
      const dl = daysLeft(u.expires);
      if (S.filter === "pending" && !u.pending) return false;
      if (S.filter === "online" && !u.online) return false;
      if (S.filter === "soon" && !(dl !== null && dl >= 0 && dl <= 30)) return false;
      if (S.filter === "off" && u.active && !u.expired) return false;
      return !q || [u.name, u.login, u.dept, u.company].join(" ").toLowerCase().includes(q);
    });
    for (const u of list) {
      const dl = daysLeft(u.expires);
      const st = u.pending ? el("span", { class: "tag warn" }, "승인 대기") : !u.active ? el("span", { class: "tag bad" }, "중지") : u.expired ? el("span", { class: "tag bad" }, "만료") : null;
      tb.append(el("tr", { class: u.pending ? "pend" : (!u.active || u.expired) ? "off" : "" },
        el("td", {}, el("span", { class: "dot" + (u.online ? " on" : ""), title: u.online ? "접속 중" : "" })),
        el("td", {}, el("b", {}, u.name), " ", st, el("small", {}, u.login)),
        el("td", {}, u.dept || "-", el("small", {}, u.company)),
        el("td", {}, roleTag(u)),
        el("td", {}, u.expires ? [u.expires, el("small", {}, dl < 0 ? "기간 끝남" : `${dl}일 남음`)] : el("span", { class: "muted" }, "제한 없음")),
        el("td", {}, modsText(u.modules)),
        el("td", { class: "num" }, `${u.devices}` + (u.max_devices ? ` / ${u.max_devices}` : "")),
        el("td", {}, dt(u.last_seen) || el("span", { class: "muted" }, "없음")),
        el("td", { class: "num" },
          u.pending ? el("button", { class: "btn sm primary", onclick: () => act({ action: "approve", id: u.id }, `${u.name} 승인`) }, "승인") : "",
          " ", el("button", { class: "btn sm", onclick: () => editUser(u) }, "관리"))));
    }
    if (!list.length) tb.append(el("tr", {}, el("td", { colspan: 9, class: "empty" }, "해당하는 계정이 없습니다.")));
  }
  async function act(body, ok) {
    try { await api("api/admin/user", body); toast(ok); await loadOverview(); renderUsers(); return true; } catch (e) { fail(e); return false; }
  }
  function modal(build) { const m = $("#modalBody"); m.innerHTML = ""; build(m); $("#modal").classList.remove("hidden"); }
  function closeModal() { $("#modal").classList.add("hidden"); }
  $("#modal").addEventListener("mousedown", (e) => { if (e.target.id === "modal") closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

  function moduleBoxes(cur) {
    const all = !cur || cur === "*";
    const set = new Set(all ? [] : cur.split(","));
    const allBox = el("input", { type: "checkbox", checked: all });
    const boxes = Object.entries(S.ov.modules).map(([id, nm]) => { const c = el("input", { type: "checkbox", value: id, checked: all || set.has(id), disabled: all }); return el("label", {}, c, nm); });
    allBox.onchange = () => boxes.forEach((l) => { const c = l.querySelector("input"); c.disabled = allBox.checked; if (allBox.checked) c.checked = true; });
    const wrap = el("div", {}, el("label", { class: "chk" }, allBox, "전체 모듈 (새 모듈도 자동 포함)"), el("div", { class: "mods" }, boxes));
    wrap.value = () => (allBox.checked ? "*" : boxes.map((l) => l.querySelector("input")).filter((c) => c.checked).map((c) => c.value));
    return wrap;
  }
  function expiryField(cur) {
    const inp = el("input", { type: "date", value: cur || "" });
    const add = (m) => { const d = new Date(Math.max(Date.now(), inp.value ? new Date(inp.value + "T00:00:00") : 0)); d.setMonth(d.getMonth() + m); inp.value = d.toISOString().slice(0, 10); };
    return el("label", {}, "사용 기간 (빈칸 = 제한 없음)", inp,
      el("div", { class: "quick" }, [["+1개월", 1], ["+3개월", 3], ["+6개월", 6], ["+1년", 12]].map(([t, m]) => el("button", { type: "button", class: "btn sm", onclick: () => add(m) }, t)),
        el("button", { type: "button", class: "btn sm", onclick: () => (inp.value = "") }, "제한 없음")));
  }
  function editUser(u) {
    const meOwner = isOwner();
    const locked = !meOwner && u.role !== "member";
    modal((b) => {
      const f = {};
      const inp = (k, lab, type) => { f[k] = el("input", { type: type || "text", value: u[k] ?? "", disabled: locked }); return el("label", {}, lab, f[k]); };
      const exp = expiryField(u.expires); f.expires = exp.querySelector("input");
      const mods = moduleBoxes(u.modules);
      const comp = el("select", { disabled: !meOwner }, S.ov.companies.map((c) => el("option", { value: c.id, selected: c.id === u.company_id }, c.name)));
      const role = el("select", { disabled: !meOwner }, Object.entries(S.ov.roles).map(([k, v]) => el("option", { value: k, selected: k === u.role }, v)));
      b.append(el("h3", {}, `${u.name}`, el("span", { class: "muted" }, u.login), roleTag(u)),
        locked ? el("p", { class: "err" }, "관리자·최고관리자 계정은 최고관리자만 바꿀 수 있습니다.") : "",
        u.pending ? el("p", { class: "tag warn" }, "가입 승인 대기 중") : "",
        el("div", { class: "form2" }, inp("name", "이름"), inp("dept", "부서"), inp("email", "이메일"), inp("phone", "연락처"),
          el("label", {}, "업체", comp), el("label", {}, "등급" + (meOwner ? "" : " (최고관리자만 변경)"), role),
          exp, inp("max_devices", "PC 수 한도 (0 = 서버 기본값)", "number")),
        el("label", {}, "사용 모듈"), mods, inp("note", "메모"),
        el("p", { class: "muted" }, `가입 ${dt(u.created)} · 마지막 접속 ${dt(u.last_seen) || "없음"} · 등록 PC ${u.devices}대`));
      const save = async () => {
        const body = { action: "update", id: u.id, name: f.name.value, dept: f.dept.value, email: f.email.value, phone: f.phone.value,
          note: f.note.value, expires: f.expires.value, modules: mods.value(), max_devices: +f.max_devices.value || 0 };
        if (meOwner && +comp.value !== u.company_id) body.company_id = +comp.value;
        if (!(await act(body, "저장했습니다"))) return;
        if (meOwner && role.value !== u.role && !(await act({ action: "role", id: u.id, value: role.value }, "등급을 바꿨습니다"))) return;
        closeModal();
      };
      b.append(el("div", { class: "actions" },
        u.pending ? el("button", { class: "btn primary", disabled: locked, onclick: async () => { if (await act({ action: "approve", id: u.id }, "승인했습니다")) closeModal(); } }, "가입 승인") : "",
        el("button", { class: "btn", disabled: locked, onclick: async () => { if (confirm(`${u.name} 님을 ${u.active ? "사용 중지" : "다시 사용"}할까요?` + (u.active ? "\n지금 접속 중이면 바로 끊깁니다." : ""))) { if (await act({ action: "active", id: u.id, value: !u.active }, u.active ? "사용 중지" : "사용 재개")) closeModal(); } } }, u.active ? "사용 중지" : "사용 재개"),
        el("button", { class: "btn", disabled: locked, onclick: async () => { const p = prompt(`${u.name} 님의 새 비밀번호 (6자 이상)\n본인에게 알려 주고, 로그인 후 바꾸게 하세요.`); if (p) await act({ action: "reset", id: u.id, password: p }, "비밀번호를 초기화했습니다"); } }, "비밀번호 초기화"),
        el("button", { class: "btn danger", disabled: locked || u.role === "owner", onclick: async () => { if (confirm(`${u.name}(${u.login}) 계정을 지울까요?\n접속 기록은 남습니다.`)) { if (await act({ action: "delete", id: u.id }, "계정을 지웠습니다")) closeModal(); } } }, "삭제"),
        el("span", { class: "sp" }),
        el("button", { class: "btn", onclick: closeModal }, "닫기"),
        el("button", { class: "btn primary", disabled: locked, onclick: save }, "저장")));
    });
  }
  $("#btnAdd").onclick = () => modal((b) => {
    const f = {};
    const inp = (k, lab, type, ph) => { f[k] = el("input", { type: type || "text", placeholder: ph || "" }); return el("label", {}, lab, f[k]); };
    const exp = expiryField(""); f.expires = exp.querySelector("input");
    const mods = moduleBoxes("*");
    const role = el("select", { disabled: !isOwner() }, Object.entries(S.ov.roles).filter(([k]) => k !== "owner").map(([k, v]) => el("option", { value: k }, v)));
    const comp = el("select", { disabled: !isOwner() }, S.ov.companies.map((c) => el("option", { value: c.id }, c.name)));
    b.append(el("h3", {}, "＋ 계정 추가"),
      el("div", { class: "form2" }, inp("login", "아이디 *", "text", "영문·숫자 3~20자"), inp("password", "처음 비밀번호 *", "text", "6자 이상"),
        inp("name", "이름 *"), inp("dept", "부서"), inp("email", "이메일"), inp("phone", "연락처"),
        el("label", {}, "업체", comp), el("label", {}, "등급", role), exp),
      el("label", {}, "사용 모듈"), mods,
      el("div", { class: "actions" }, el("span", { class: "sp" }), el("button", { class: "btn", onclick: closeModal }, "취소"),
        el("button", { class: "btn primary", onclick: async () => {
          if (await act({ action: "add", login: f.login.value.trim(), password: f.password.value, name: f.name.value.trim(), dept: f.dept.value,
            email: f.email.value, phone: f.phone.value, company_id: +comp.value, role: role.value, expires: f.expires.value, modules: mods.value() }, "계정을 만들었습니다")) closeModal();
        } }, "만들기")));
    setTimeout(() => f.login.focus(), 30);
  });

  // ---------------------------------------------------------------- 접속 중
  async function loadOnline() {
    const tb = $("#onlineTable tbody");
    let r; try { r = await api("api/admin/online"); } catch (e) { return fail(e); }
    tb.innerHTML = "";
    for (const o of r.online) {
      tb.append(el("tr", {},
        el("td", {}, el("span", { class: "dot on" }), " ", el("b", {}, o.name), el("small", {}, `${o.login}${o.dept ? " · " + o.dept : ""}`)),
        el("td", {}, CLIENT[o.client] || o.client || "-"),
        el("td", {}, o.open.length ? o.open.map((m) => el("span", { class: "tag ok" }, modName(m))) : el("span", { class: "muted" }, o.client === "launcher" ? "런처 화면" : "-")),
        el("td", {}, o.device_label || "", el("small", {}, o.device || "")),
        el("td", {}, o.ip || ""), el("td", {}, dt(o.since)), el("td", {}, dt(o.last).slice(11))));
    }
    if (!r.online.length) tb.append(el("tr", {}, el("td", { colspan: 7, class: "empty" }, "지금 접속한 사람이 없습니다.")));
  }

  // ---------------------------------------------------------------- 프로그램 사용
  $("#usageDays").onchange = () => loadUsage();
  async function loadUsage() {
    let r; try { r = await api("api/admin/usage?days=" + $("#usageDays").value); } catch (e) { return fail(e); }
    const max = Math.max(1, ...r.totals.map((t) => t.seconds));
    const tb = $("#usageTotals tbody"); tb.innerHTML = "";
    for (const t of r.totals) tb.append(el("tr", {}, el("td", {}, t.name || t.login), el("td", {}, t.module_name), el("td", { class: "num" }, t.count),
      el("td", { class: "num" }, dur(t.seconds)), el("td", { style: "width:30%" }, el("div", { class: "barfill", style: `width:${(t.seconds / max) * 100}%` }))));
    if (!r.totals.length) tb.append(el("tr", {}, el("td", { colspan: 5, class: "empty" }, "사용 기록이 없습니다.")));
    const tr = $("#usageRecent tbody"); tr.innerHTML = "";
    for (const u of r.recent.slice(0, 80)) tr.append(el("tr", {}, el("td", {}, u.name || u.login), el("td", {}, u.module_name),
      el("td", {}, dt(u.started)), el("td", { class: "num" }, u.ended ? dur(u.seconds) : el("span", { class: "tag ok" }, "사용 중"))));
    if (!r.recent.length) tr.append(el("tr", {}, el("td", { colspan: 4, class: "empty" }, "-")));
  }

  // ---------------------------------------------------------------- 접속 기록
  const KIND = { login: "로그인", login_fail: "로그인 실패", logout: "로그아웃", signup: "가입", admin: "관리 작업", password: "비밀번호 변경" };
  $("#evKind").onchange = () => loadEvents();
  let evT; $("#evUser").oninput = () => { clearTimeout(evT); evT = setTimeout(loadEvents, 300); };
  async function loadEvents() {
    let r; try { r = await api(`api/admin/events?limit=500&kind=${$("#evKind").value}&user=${encodeURIComponent($("#evUser").value.trim())}`); } catch (e) { return fail(e); }
    const tb = $("#evTable tbody"); tb.innerHTML = "";
    for (const e of r.events) tb.append(el("tr", { class: e.kind === "login_fail" ? "pend" : "" }, el("td", {}, dt(e.ts)), el("td", {}, e.login || ""),
      el("td", {}, el("span", { class: "tag" + (e.kind === "login_fail" ? " bad" : e.kind === "admin" ? " admin" : "") }, KIND[e.kind] || e.kind)),
      el("td", {}, e.detail || ""), el("td", {}, e.device || ""), el("td", {}, e.ip || ""), el("td", {}, CLIENT[e.client] || e.client || "")));
    if (!r.events.length) tb.append(el("tr", {}, el("td", { colspan: 7, class: "empty" }, "기록이 없습니다.")));
  }
  $$("[data-export]").forEach((b) => (b.onclick = async () => {
    try {
      const what = b.dataset.export;
      const blob = await api(`api/admin/export?what=${what}&days=${$("#usageDays").value}`, undefined, true);
      const a = el("a", { href: URL.createObjectURL(blob), download: `strcad_${what === "usage" ? "사용기록" : "접속기록"}_${today()}.csv` });
      document.body.append(a); a.click(); a.remove();
    } catch (e) { fail(e); }
  }));

  // ---------------------------------------------------------------- 기기
  async function loadDevices() {
    let r; try { r = await api("api/admin/devices"); } catch (e) { return fail(e); }
    const tb = $("#devTable tbody"); tb.innerHTML = "";
    const dact = async (body, ok) => { try { await api("api/admin/device", body); toast(ok); loadDevices(); loadOverview(); } catch (e) { fail(e); } };
    for (const d of r.devices) tb.append(el("tr", { class: d.blocked ? "off" : "" },
      el("td", {}, el("b", {}, d.name), el("small", {}, d.login)), el("td", {}, el("code", {}, d.code)),
      el("td", {}, d.label || "-", " ", el("button", { class: "btn sm ghost", onclick: () => { const v = prompt("PC 이름 (예: 현장노트북1)", d.label || ""); if (v !== null) dact({ action: "label", id: d.id, value: v }, "이름을 바꿨습니다"); } }, "✎")),
      el("td", {}, dt(d.first_seen)), el("td", {}, dt(d.last_seen)), el("td", {}, d.last_ip || ""),
      el("td", {}, d.blocked ? el("span", { class: "tag bad" }, "차단") : el("span", { class: "tag ok" }, "사용")),
      el("td", { class: "num" },
        el("button", { class: "btn sm", onclick: () => dact({ action: d.blocked ? "unblock" : "block", id: d.id }, d.blocked ? "차단을 풀었습니다" : "차단했습니다") }, d.blocked ? "차단 풀기" : "차단"), " ",
        el("button", { class: "btn sm danger", onclick: () => { if (confirm(`${d.name} 님의 PC(${d.label || d.code}) 등록을 해제할까요?`)) dact({ action: "delete", id: d.id }, "해제했습니다"); } }, "해제"))));
    if (!r.devices.length) tb.append(el("tr", {}, el("td", { colspan: 8, class: "empty" }, "등록된 PC가 없습니다. (PC 런처로 로그인하면 등록됩니다)")));
  }

  // ---------------------------------------------------------------- 설정
  function renderSettings() {
    const o = S.ov, fm = $("#setForm"), own = isOwner();
    const v = { ...o.settings, home_company: o.server.company };
    for (const i of fm.querySelectorAll("input")) {
      if (i.type === "checkbox") i.checked = v[i.name] === "1"; else i.value = v[i.name] ?? "";
      i.disabled = !own && i.name !== "team_code";
    }
    $("#setNote").textContent = own ? "" : "관리자는 팀 코드만 바꿀 수 있습니다. 나머지는 최고관리자만 바꿀 수 있습니다.";
    const tb = $("#compTable tbody"); tb.innerHTML = "";
    for (const c of o.companies) tb.append(el("tr", {}, el("td", {}, c.id), el("td", {}, c.name), el("td", {}, c.note || ""),
      el("td", { class: "num" }, o.users.filter((u) => u.company_id === c.id).length),
      el("td", { class: "num" }, own ? el("button", { class: "btn sm", onclick: () => compEdit(c) }, "수정") : "")));
    $("#btnComp").disabled = !own;
    const s = o.server;
    $("#srvInfo").innerHTML = "";
    $("#srvInfo").append(el("span", {}, "주소"), el("span", {}, location.origin + "/"), el("span", {}, "서버 ID"), el("code", {}, s.server_id),
      el("span", {}, "서명 공개키"), el("code", {}, s.pubkey), el("span", {}, "모듈"), el("span", {}, Object.values(o.modules).join(", ")));
  }
  $("#setForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const body = {};
    for (const i of ev.target.querySelectorAll("input")) if (!i.disabled) body[i.name] = i.type === "checkbox" ? (i.checked ? "1" : "0") : i.value;
    try {
      if (isOwner()) await api("api/admin/settings", body);
      else await api("api/team_code", { team_code: body.team_code });
      toast("설정을 저장했습니다"); await loadOverview(); renderSettings();
    } catch (e) { fail(e); }
  });
  function compEdit(c) {
    const name = prompt("업체 이름", c ? c.name : ""); if (!name) return;
    const note = prompt("메모 (선택)", c ? c.note || "" : "") || "";
    api("api/admin/company", c ? { action: "rename", id: c.id, name, note } : { action: "add", name, note })
      .then(async () => { toast("저장했습니다"); await loadOverview(); renderSettings(); }).catch(fail);
  }
  $("#btnComp").onclick = () => compEdit(null);

  // ---------------------------------------------------------------- 시작
  if (S.token) start().catch(() => showLogin()); else showLogin();
  window.addEventListener("unhandledrejection", () => {});
})();
