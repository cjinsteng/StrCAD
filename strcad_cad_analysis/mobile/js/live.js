// StrCAD 현장조사 — 현장 실시간 협업 (v2.81)
//  · 방장(탭 한 대)이 [방 만들기] → 근처 팀원이 [참가하기]에서 방을 골라 연결 요청 → 방장이 허락
//  · 연결은 인터넷 없이 근처 기기끼리 (안드로이드 Nearby: 블루투스 · Wi-Fi Direct), 방장 중심(별 모양)
//  · 주고받는 내용 = 현장 공유(.strsx)와 같은 '바뀐 것 묶음' → 같은 합치기 규칙 (사진 합침 · 번호 겹치면 나중 쪽 다음 번호)
//  · 방장은 참가자에게 받은 묶음을 다른 참가자에게 그대로 전달
//  · 끊기면 참가자는 같은 방을 다시 찾아 자동으로 다시 연결, 끊긴 동안 바뀐 것은 다시 연결되면 주고받음
//  · (v2.93) 방장 프로젝트로 자동 접속: 방장이 연 프로젝트 · 건물(pj)을 hello 에 실어 보냄 → 참가자는
//      같은 건물 조사가 열려 있으면 그대로 / 이 기기에 그 건물 조사가 있으면 그것으로 바꿔 열고 / 없으면 {t:"need"} → 방장이 조사 통째(full)를 보냄
//      확인되기 전(st.pjOk=false)에는 참가자가 아무것도 보내지 않음 (다른 프로젝트 내용이 섞이지 않게)
//      연결 중에 방장 · 참가자가 다른 건물 조사로 바꾸면 주고받기를 멈춤 (sameBld)
"use strict";

const LV = (() => {
  const st = { role: "", room: "", peers: new Map(), found: new Map(), hostId: "", busy: false, sending: false, timer: null, inbox: [], prog: "", lastErr: "", roster: [], reconnect: null, started: 0,
    pj: null, pjOk: false, expectFull: null, hold: false };
  const curPj = () => (window.PJ ? PJ.curInfo() : null);
  // 지금 열린 조사가 이번 방의 건물인가 (pj 를 모르는 옛 버전 방이면 그냥 통과)
  const sameBld = () => { if (!st.pj) return true; const c = curPj(); return !!(c && c.bid === st.pj.bid); };
  let T = null, bound = false;

  // ------------------------------------------------------------------ 연결 수단 (앱 = Nearby 플러그인)
  function nativeT() {
    const P = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StrNearby;
    if (!P || !NATIVE) return null;
    return {
      on: (ev, fn) => P.addListener(ev, fn),
      ensurePerms: () => P.ensurePerms().then((r) => !!(r && r.granted)),
      startHost: (name) => P.startHost({ name }), stopAdvertising: () => P.stopAdvertising(),
      startDiscovery: () => P.startDiscovery(), stopDiscovery: () => P.stopDiscovery(),
      connect: (id, name) => P.connect({ id, name }), accept: (id) => P.accept({ id }), reject: (id) => P.reject({ id }), disconnect: (id) => P.disconnect({ id }),
      sendText: (ids, text) => P.sendText({ ids, text }),
      async sendBytes(ids, bytes) { const uri = await writeBytesNative(`live/o_${Date.now()}_${Math.random().toString(36).slice(2, 6)}.strsx`, bytes, "CACHE"); return P.sendFile({ ids, uri }); },
      async readFile(ev) { const r = await fetch(window.Capacitor.convertFileSrc("file://" + ev.path)); return r.arrayBuffer(); },
      stop: () => P.stop(), keepAwake: (on) => P.keepAwake({ on }),
      // (v2.92) 앱을 닫거나 전화가 와도 연결 유지 (앞쪽 서비스 · 알림줄), idleMin 분 동안 주고받은 것이 없으면 자동 종료
      service: (on, text, idleMin) => (P.service ? P.service({ on, text, idleMin }) : Promise.resolve()),
      ensureNotif: () => (P.ensureNotif ? P.ensureNotif().catch(() => null) : Promise.resolve()),
    };
  }
  const IDLE_MIN = 15, MAX_RECOMMEND = 7;                 // (v2.92) 자동 종료(분) · 권장 최대 참가자 수
  const myVer = () => window.APP_VERSION || "";
  const verLt = (a, b) => { const x = String(a || "0").split(".").map(Number), y = String(b || "0").split(".").map(Number); for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) < (y[i] || 0); } return false; };
  async function keepAlive(text) {
    try { T.keepAwake(true); } catch (e) { /* ignore */ }
    try { if (T.ensureNotif) await T.ensureNotif(); if (T.service) await T.service(true, text, IDLE_MIN); } catch (e) { console.warn("연결 유지 서비스 실패", e); }
  }
  function tr() { if (!T) T = nativeT(); if (T && !bound) bind(); return T; }
  function useTransport(t) { T = t; bound = false; bind(); }       // 시험용

  // 이름: 방장 = S1|방번호|사람·기기|프로젝트, 참가자 = G1|사람·기기|기기id
  const cut = (s, n) => String(s || "").replace(/\|/g, "/").slice(0, n);
  const hostName = () => `S1|${st.room}|${cut(FX.who(), 16)}|${cut(st.pj ? `${st.pj.pname} ${st.pj.bname}` : S.meta.project, 24)}`;
  const guestName = () => `G1|${cut(FX.who(), 16)}|${FX.me()}`;
  function parseName(n) { const a = String(n || "").split("|"); return a[0] === "S1" ? { host: true, room: a[1], who: a[2], project: a[3] } : a[0] === "G1" ? { host: false, who: a[1], me: a[2] } : { who: n }; }

  // (v2.89) 연결 실패 이유를 쉬운 말로 (Nearby 상태 코드 이름 기준) — 원래 코드는 괄호 안에 남김
  function why(e) {
    const m = String((e && e.message) || e || "");
    const tip = /LOCATION_MUST_BE_ON|SETTING_LOCATION/.test(m) ? "휴대폰 설정에서 '위치'를 켜 주세요"
      : /PERMISSION/.test(m) ? "근처 기기 권한이 없습니다 — 설정 › 애플리케이션 › StrCAD › 권한 › '근처 기기'(Android 12 이하는 '위치'도) 허용"
      : /RADIO_ERROR|BLUETOOTH_ERROR|BLUETOOTH|WIFI/.test(m) ? "블루투스와 Wi-Fi 를 켜 주세요 (비행기 모드 끄기)"
      : /ALREADY_HAVE_ACTIVE_STRATEGY|ALREADY_ADVERTISING|ALREADY_DISCOVERING|OUT_OF_ORDER/.test(m) ? "이전 연결이 남아 있습니다 — [끝내기] 후 다시 해 주세요"
      : /ENDPOINT_UNKNOWN|NOT_CONNECTED/.test(m) ? "방이 사라졌습니다 — 방장 기기 가까이에서 다시 찾아 주세요"
      : /CONNECTION_REJECTED/.test(m) ? "방장이 허락하지 않았습니다"
      : /ENDPOINT_IO_ERROR|TIMEOUT|8012/.test(m) ? "연결이 중간에 끊겼습니다 — 가까이에서 다시 해 주세요"
      : "";
    return tip ? `${tip}\n(${m})` : m;
  }
  const okPeers = () => [...st.peers.entries()].filter(([, p]) => p.ok).map(([id]) => id);
  const active = () => !!st.role;
  function say(t, ms) { toast("⚡ " + t, ms || 2200); }

  // ------------------------------------------------------------------ 이벤트
  function bind() {
    if (!T || bound) return; bound = true;
    T.on("found", (e) => {
      const info = parseName(e.name); if (!info.host) return;
      st.found.set(e.id, Object.assign({ id: e.id }, info)); paint();
      if (st.role === "guest" && !st.hostId && !st.pendingHost && st.room && info.room === st.room && st.reconnect) join(e.id, true);     // 끊긴 뒤 같은 방 → 다시 연결
    });
    T.on("lost", (e) => { st.found.delete(e.id); paint(); });
    T.on("connReq", (e) => {
      const info = parseName(e.name);
      if (!e.incoming) { T.accept(e.id).catch((x) => say("연결 실패: " + why(x), 5000)); return; }        // 내가 요청한 연결
      if (st.role !== "host") { T.reject(e.id); return; }
      if (st.peers.size >= 7) { T.reject(e.id); say(`${info.who} — 인원이 가득 찼습니다`); return; }
      const known = (FX.getK("live_ok") || "").split(",").includes(info.me);              // 이번 방에서 이미 허락한 기기 = 바로
      if (known) { T.accept(e.id); st.peers.set(e.id, { who: info.who, me: info.me, ok: false }); paint(); return; }
      approve(e.id, info, e.digits);
    });
    T.on("connResult", (e) => {
      if (!e.ok) { const p = st.peers.get(e.id); st.peers.delete(e.id); if (st.role === "guest" && e.id === st.pendingHost) { st.pendingHost = ""; say(`방장이 허락하지 않았거나 연결하지 못했습니다 (code ${e.code})`, 3500); scheduleRetry(); } else if (p) say(`${p.who} 연결 실패 (code ${e.code})`); paint(); return; }
      const f = st.found.get(e.id);
      if (!st.peers.has(e.id)) st.peers.set(e.id, { who: f ? f.who : "", ok: false });
      if (st.role === "guest") { st.hostId = e.id; st.pendingHost = ""; st.reconnect = null; try { T.stopDiscovery(); } catch (x) { /* ignore */ } }
      if (st.role === "guest") { st.pjOk = false; st.expectFull = null; }
      T.sendText([e.id], JSON.stringify({ t: "hello", me: FX.me(), who: FX.who(), project: (S.meta && S.meta.project) || "", role: st.role, room: st.room, ver: myVer(), pj: st.role === "host" ? st.pj : curPj() }));
      paint();
    });
    T.on("disconnected", (e) => {
      const p = st.peers.get(e.id); st.peers.delete(e.id);
      if (st.role === "guest" && e.id === st.hostId) { st.hostId = ""; say("방장과 연결이 끊겼습니다 — 다시 찾는 중", 3000); scheduleRetry(); }
      else if (p && p.ok) say(`${p.who} 나감`);
      if (st.role === "host") sendRoster();
      paint();
    });
    T.on("msg", (e) => onMsg(e.id, e.text));
    // (v2.92) 오래 주고받은 것이 없어 앱(서비스)이 방을 닫음
    T.on("idle", (e) => { const min = (e && e.min) || IDLE_MIN; stop(true); alert(`${min}분 동안 주고받은 것이 없어 실시간 협업을 끝냈습니다.\n다시 하려면 [방 만들기] / [참가하기].`); });
    T.on("file", async (e) => {
      st.prog = "";
      try {
        // (v2.91) 앱이 보내는 e.bytes 는 '받은 바이트 수(숫자)'라 내용이 아님 → 내용은 항상 파일(path)에서 읽음
        const isBuf = (x) => x instanceof ArrayBuffer || ArrayBuffer.isView(x);
        const bytes = isBuf(e.data) ? e.data : await T.readFile(e);
        if (st.role === "guest" && st.expectFull && e.id === st.hostId && isDb(bytes) && !(await isDelta(bytes))) { await gotFull(e.id, bytes); paint(); return; }   // (v2.93) 방장 조사 통째
        if (!isDb(bytes)) { askResend(e.id, `받은 묶음이 깨짐 (${bytes && bytes.byteLength != null ? bytes.byteLength : "?"}B / ${e.size || "?"}B)`); paint(); return; }   // (v2.90)
        st.inbox.push({ from: e.id, bytes }); if (st.role === "host") forward(e.id, bytes); pump();
      }
      catch (x) { console.warn("받은 묶음 읽기 실패", x); askResend(e.id, "받은 묶음 읽기 실패: " + (x.message || x)); }
      paint();
    });
    T.on("progress", (e) => {
      if (e.status === 3 && e.total > 200000) { st.prog = `${e.out ? "보내는" : "받는"} 중 ${Math.round(100 * e.bytes / e.total)}%`; paintPill(); }
      else if (e.status !== 3) { st.prog = ""; paintPill(); if (e.status === 2) { if (e.out) { say("보내기 실패 — 다시 보냅니다"); resetSince(e.id); } else askResend(e.id, "받기 실패" + (e.why ? " (" + e.why + ")" : "")); } }
    });
  }
  // (v2.90) 받은 묶음이 비었거나 깨졌으면: 보낸 기기에 '내가 마지막으로 받은 때'를 다시 알려 그 뒤 것을 다시 받음 (기기마다 1분에 3번까지)
  const isDb = (b) => { try { const u = new Uint8Array(b, 0, 16); return String.fromCharCode(...u.subarray(0, 15)) === "SQLite format 3"; } catch (x) { return false; } };
  function askResend(id, why) {
    const p = st.peers.get(id); if (!p || !p.me) { say(why, 4000); return; }
    const now = Date.now(); p.rs = (p.rs || []).filter((t) => now - t < 60000);
    if (p.rs.length >= 3) { say(`${why} — 계속 실패합니다. [현장 공유]로 파일을 주고받아 주세요`, 5000); return; }
    p.rs.push(now); console.warn("다시 보내기 요청", why);
    say("받은 묶음이 깨져 다시 받는 중…", 2000);
    T.sendText([id], JSON.stringify({ t: "rx", again: true, rx: FX.getK("live_rx:" + p.me) || "" })).catch(() => {});
  }
  const isDelta = (b) => FX.isDeltaFile({ name: "", arrayBuffer: async () => b });
  function resetSince(id) { const p = st.peers.get(id); if (p && p.sentPrev != null) { p.since = p.sentPrev; } }

  async function onMsg(id, text) {
    let m; try { m = JSON.parse(text); } catch (x) { return; }
    const p = st.peers.get(id) || {}; st.peers.set(id, p);
    if (m.t === "hello" && st.role === "guest" && m.role === "host") { onHostHello(id, p, m); return; }        // (v2.93)
    if (m.t === "hello") {
      if (!("pj" in m) && m.project && S.meta.project && m.project !== S.meta.project) {           // 옛 버전 참가자: 프로젝트 이름으로만 확인
        T.sendText([id], JSON.stringify({ t: "bye", why: `다른 프로젝트입니다 (${S.meta.project})` })); setTimeout(() => T.disconnect(id), 500);
        say(`${m.who} — 다른 프로젝트(${m.project})라 연결하지 않습니다`, 4000); return;
      }
      Object.assign(p, { who: m.who, me: m.me, ver: m.ver || "" });
      // (v2.92) 앱 버전이 다르면 알림 — 옛 버전은 받은 묶음이 깨지는 문제(v2.91 에서 고침)가 남아 있음
      if (m.ver && myVer() && verLt(m.ver, myVer())) say(`⚠ ${m.who} 기기 앱이 옛 버전(${m.ver})입니다 — 같은 버전(${myVer()})으로 업데이트해야 제대로 주고받습니다`, 6000);
      else if (!m.ver && myVer()) say(`⚠ ${m.who} 기기 앱이 옛 버전입니다 — 업데이트해야 제대로 주고받습니다`, 6000);
      else if (m.ver && myVer() && verLt(myVer(), m.ver)) say(`⚠ 내 앱이 옛 버전(${myVer()})입니다 — ${m.ver} 로 업데이트해 주세요`, 6000);
      T.sendText([id], JSON.stringify({ t: "rx", rx: FX.getK("live_rx:" + m.me) || "" }));     // 내가 그 기기에서 마지막으로 받은 때 → 그 뒤 것만 보내 달라고
      paint();
    } else if (m.t === "rx") {
      p.since = m.rx || (st.role === "guest" && FX.getK("live_base")) || null;   // 상대가 나한테서 마지막으로 받은 때 (없으면 = 새 기기 → 전부 · (v2.93) 방장 조사를 통째로 받은 기기는 받은 때부터)
      p.catchup = true; p.ok = true;
      if (m.again) { tick(true); return; }                 // (v2.90) 다시 보내 달라는 요청
      if (st.role === "host") { const ok = new Set((FX.getK("live_ok") || "").split(",").filter(Boolean)); ok.add(p.me); FX.setK("live_ok", [...ok].join(",")); sendRoster(); }
      say(`${m.who} 연결됨`); paint(); tick(true);
    } else if (m.t === "bye") {
      if (m.end && st.role === "guest") { stop(true); if (m.kick || m.idle) alert(m.why || "연결이 끊겼습니다"); else say(m.why || "연결 종료", 4000); }
      else say(m.why || "연결 종료", 4000);
    }
    else if (m.t === "roster") { st.roster = m.list || []; paint(); }
    else if (m.t === "need" && st.role === "host") sendFull(id, p);                 // (v2.93) 참가자에게 이 건물 조사가 없음 → 통째로
    else if (m.t === "full" && st.role === "guest") { st.expectFull = { wm: m.wm || "", hostMe: p.me || m.me || "", pj: m.pj || st.pj }; say(`방장 조사 받는 중… (${(m.pj && m.pj.bname) || ""})`, 4000); }
  }

  // ------------------------------------------------------------------ (v2.93) 방장 프로젝트로 맞추기
  async function onHostHello(id, p, m) {
    Object.assign(p, { who: m.who, me: m.me, ver: m.ver || "" });
    if (m.ver && myVer() && verLt(myVer(), m.ver)) say(`⚠ 내 앱이 옛 버전(${myVer()})입니다 — ${m.ver} 로 업데이트해 주세요`, 6000);
    st.pj = m.pj || null;
    if (!st.pj) {                                      // 옛 버전 방장 — 예전처럼 지금 열린 조사로
      if (!S.db) { say("방장 앱이 옛 버전이라 조사를 받을 수 없습니다 — 방장 앱을 업데이트하거나 같은 조사 파일을 먼저 여세요", 6000); return; }
      st.pjOk = true; sendRx(id, m.me); paint(); return;
    }
    const c = curPj();
    if (c && c.bid === st.pj.bid) { st.pjOk = true; sendRx(id, m.me); paint(); return; }
    if (S.db && !c && m.project && S.meta.project === m.project) {        // 예전 방식: 같은 조사 파일을 열고 참가 → 그 파일을 방장 프로젝트로 묶고 바뀐 것만 주고받음
      PJ.adopt(st.pj); st.pjOk = true; sendRx(id, m.me); paint(); return;
    }
    await waitIdle();
    if (await PJ.hasLocal(st.pj.bid)) {
      try { await PJ.openLocal(st.pj.pid, st.pj.bid); } catch (x) { say("조사를 열지 못했습니다: " + (x.message || x), 5000); return; }
      say(`방장 프로젝트로 바꿈 — ${st.pj.pname} · ${st.pj.bname}`, 3500);
      st.pjOk = true; sendRx(id, m.me); paint(); return;
    }
    say(`방장 조사(${st.pj.pname} · ${st.pj.bname})를 받는 중…`, 4000);
    T.sendText([id], JSON.stringify({ t: "need" })).catch(() => {});
    st.expectFull = { wm: "", hostMe: m.me, pj: st.pj };
    paint();
  }
  function sendRx(id, hostMe) { T.sendText([id], JSON.stringify({ t: "rx", rx: FX.getK("live_rx:" + hostMe) || "" })).catch(() => {}); }
  async function waitIdle() { for (let i = 0; i < 600 && (S.edit || (window.SK && SK.busy)); i++) await new Promise((r) => setTimeout(r, 500)); }
  async function sendFull(id, p) {
    if (!S.db || !sameBld()) { T.sendText([id], JSON.stringify({ t: "bye", why: "방장이 조사를 열고 있지 않습니다" })).catch(() => {}); return; }
    try {
      st.prog = "조사 보내는 중"; paintPill();
      await PHQ.flush();
      const wm = FX.nowT(), bytes = S.db.export();                     // 같은 순간: 이 때(wm) 까지 = 통째 파일 안, 그 뒤 = 보통 묶음으로
      await T.sendText([id], JSON.stringify({ t: "full", wm, me: FX.me(), pj: st.pj }));
      await T.sendBytes([id], bytes);
      say(`${p.who || "팀원"} 에게 조사 통째로 보냄 (${Math.round(bytes.byteLength / 1024)}KB)`, 3000);
    } catch (x) { say("조사 보내기 실패: " + why(x), 5000); }
    finally { st.prog = ""; paintPill(); }
  }
  async function gotFull(id, bytes) {
    const x = st.expectFull; st.expectFull = null;
    await waitIdle();
    try { await PJ.receiveFull(bytes, x.hostMe, x.wm); }
    catch (e) { say("받은 조사를 열지 못했습니다: " + (e.message || e), 5000); return; }
    const c = curPj(); if (c && x.pj && c.bid !== x.pj.bid) console.warn("받은 조사의 건물이 다름", c, x.pj);
    const hp = st.peers.get(id); if (hp && !hp.since) hp.since = FX.getK("live_base") || null;     // 받은 통째 내용을 방장에게 되돌려 보내지 않음
    st.pjOk = true; say(`방장 프로젝트로 접속 — ${(x.pj && x.pj.pname) || ""} · ${(x.pj && x.pj.bname) || ""}`, 3500);
    sendRx(id, x.hostMe);
  }
  function sendRoster() {
    if (st.role !== "host") return;
    const list = [FX.who() + " (방장)", ...okPeers().map((id) => st.peers.get(id).who)];
    st.roster = list; const ids = okPeers(); if (ids.length) T.sendText(ids, JSON.stringify({ t: "roster", list })).catch(() => {});
  }
  function forward(from, bytes) {             // 방장: 받은 묶음을 다른 참가자에게 그대로
    const ids = okPeers().filter((x) => x !== from); if (!ids.length) return;
    T.sendBytes(ids, new Uint8Array(bytes)).catch((x) => console.warn("전달 실패", x));
  }

  // ------------------------------------------------------------------ 받은 것 합치기 (입력 중이면 기다림)
  async function pump() {
    if (st.busy) return;
    st.busy = true;
    try {
      while (st.inbox.length) {
        if (S.edit || (window.SK && SK.busy) || !sameBld() || (st.role === "guest" && !st.pjOk)) { paintPill(); setTimeout(() => { st.busy = false; pump(); }, 1500); return; }
        const it = st.inbox.shift(); const p = st.peers.get(it.from) || {};
        try {
          const rep = await FX.mergeBytes(it.bytes, "live.strsx");
          if (rep.fromId && rep.until) { const k = "live_rx:" + rep.fromId; if (String(rep.until) > String(FX.getK(k) || "")) FX.setK(k, rep.until); }
          if (rep.renum.length) say(`번호 겹침 → ${rep.renum.map((x) => x.t).join(", ")}`, 4000);
          else if (rep.sheetsNew) say(`${p.who || rep.from}: 새 도면 ${rep.sheetsNew}장 받음${rep.recNew || rep.ph ? " · " + FX.repTxt(rep) : ""} — 도면LIST 에서 보세요`, 3500);   // (v2.96)
          else if (rep.recNew || rep.ph || rep.recDel) say(`${p.who || rep.from}: ${FX.repTxt(rep)}`, 1800);
        } catch (x) {
          console.warn("합치기 실패", x);
          if (/strsx|strsv|not a database|malformed/i.test(String(x.message || x))) askResend(it.from, "합치기 실패: 묶음이 깨짐");
          else say("합치기 실패: " + (x.message || x), 4000);
        }
      }
    } finally { if (st.busy) st.busy = false; paintPill(); }
  }

  // ------------------------------------------------------------------ 보내기 (바뀐 것이 있으면 1.5초마다)
  function hasLocal(since) {
    try { if (since == null) return true;
      return !!(q("SELECT 1 FROM fx_log WHERE recv=0 AND t>? LIMIT 1", [since]).length || q("SELECT 1 FROM fx_phdel WHERE t>? LIMIT 1", [since]).length); } catch (e) { return false; }
  }
  async function tick(force) {
    if (!active() || st.sending || !S.db) return;
    if (st.role === "guest" && !st.pjOk) return;                // (v2.93) 방장 프로젝트로 맞추기 전에는 보내지 않음
    if (!sameBld()) return;                                     // 연결 중 다른 건물 조사로 바꿈 → 멈춤
    if (!force && holding()) return;                            // (v2.93) 입력 · 연속 촬영 중 → 저장(닫기)하면 한 번에
    const ids = okPeers(); if (!ids.length) return;
    st.sending = true;
    try {
      const groups = new Map();                   // 처음(따라잡기) = 받은 것 포함 전부, 그다음 = 내가 바꾼 것만
      for (const id of ids) { const p = st.peers.get(id); const k = (p.catchup ? "C|" : "N|") + (p.since == null ? "" : p.since);
        if (!p.catchup && !hasLocal(p.since)) continue; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(id); }
      for (const [k, g] of groups) {
        const catchup = k.startsWith("C|"), since = k.slice(2) || null;
        const { bytes, c } = await FX.build(!since, false, null, catchup, since || "");
        const empty = !c.recs.length && !c.sks.length && !c.phs.length && !c.dels.length && !c.shChanged.size;
        if (!empty) await T.sendBytes(g, bytes);
        for (const id of g) { const p = st.peers.get(id); if (!p) continue; p.sentPrev = p.since; p.since = c.until; p.catchup = false; }
      }
      st.lastErr = "";
    } catch (x) { st.lastErr = String(x.message || x); console.warn("실시간 보내기 실패", x); }
    finally { st.sending = false; paintPill(); }
  }
  // (v2.93) 입력창이 열려 있거나 촬영 목록의 사진 창(📷 연속 촬영)이 열려 있으면 보내기를 미룸
  const holding = () => !!(S.edit || document.querySelector(".ov2 .sh-btns"));
  function startTimer() { stopTimer(); st.timer = setInterval(() => { tick(); if (st.inbox.length) pump(); }, 1500); }
  function stopTimer() { if (st.timer) clearInterval(st.timer); st.timer = null; }

  // ------------------------------------------------------------------ 방장 · 참가
  async function ready(guest) {
    if (!S.db && !guest) { alert("먼저 프로젝트의 건물 조사를 여세요 — 팀원은 [참가하기]만 누르면 방장 조사로 자동 접속합니다."); return false; }
    if (!tr()) { alert("실시간 협업은 안드로이드 앱(StrCAD 현장조사 APK)에서만 됩니다.\n브라우저에서는 [현장 공유] 파일 주고받기를 쓰세요."); return false; }
    if (!inspector()) { askInspector(); if (!inspector()) return false; }
    if (S.db) FX.ensure();
    let ok = false; try { ok = await T.ensurePerms(); } catch (e) { ok = false; }
    if (!ok) { alert("근처 기기 연결 권한이 필요합니다.\n설정 › 애플리케이션 › StrCAD 현장조사 › 권한 에서 '근처 기기'(와 '위치')를 허용하세요."); return false; }
    return true;
  }
  async function host() {
    if (active()) { panel(); return; }
    if (window.ACC && !ACC.need("실시간 협업")) return;          // (v2.82) 프로 기능
    if (!(await ready())) return;
    if (window.PJ) { try { PJ.ensureBound(); } catch (e) { console.warn(e); } }      // (v2.93) 파일로 연 조사도 프로젝트로 → 팀원이 같은 프로젝트로 접속
    st.pj = curPj();
    st.room = String(Math.floor(1000 + Math.random() * 9000)); st.role = "host"; st.peers.clear(); st.started = Date.now();
    FX.setK("live_ok", "");
    try { await T.startHost(hostName()); } catch (e) { st.role = ""; alert("방을 만들지 못했습니다\n" + why(e)); return; }
    await keepAlive(`방 ${st.room} · 방장`);
    startTimer(); sendRoster(); panel();
  }
  async function search() {
    if (active() && st.role === "host") { panel(); return; }
    if (window.ACC && !ACC.need("실시간 협업")) return;
    if (!(await ready(true))) return;
    st.role = "guest"; st.found.clear(); st.room = ""; st.hostId = ""; st.pj = null; st.pjOk = false; st.expectFull = null;
    try { await T.startDiscovery(); }
    catch (e) {
      // (v2.89) 이전 것이 남아 있으면 한 번 정리하고 다시
      try { await T.stop(); await T.startDiscovery(); }
      catch (e2) { st.role = ""; alert("방 찾기를 시작하지 못했습니다\n" + why(e2)); return; }
    }
    await keepAlive("참가 · 방 찾는 중");
    startTimer(); panel();
  }
  async function join(id, auto) {
    const f = st.found.get(id); if (!f || st.pendingHost || st.hostId) return;
    // (v2.93) 다른 프로젝트 방이어도 됨 — 연결되면 방장 프로젝트로 바꿔 엶 (지금 조사는 이 기기에 저장됨)
    st.room = f.room; st.pendingHost = id; st.peers.set(id, { who: f.who, ok: false });
    try { await T.connect(id, guestName()); if (!auto) say(`방 ${f.room} — 방장의 허락을 기다리는 중…`, 3000); }
    catch (e) { st.peers.delete(id); st.pendingHost = ""; if (!auto) alert("참가 요청을 보내지 못했습니다\n" + why(e)); else scheduleRetry(); }
    paint();
  }
  function scheduleRetry() {
    if (st.role !== "guest" || !st.room) return;
    st.reconnect = Date.now();
    setTimeout(async () => { if (st.role !== "guest" || st.hostId) return;
      try { await T.stopDiscovery(); } catch (e) { /* ignore */ } try { await T.startDiscovery(); } catch (e) { /* ignore */ }
      if (st.pendingHost) return;
      for (const [id, f] of st.found) if (f.room === st.room) { join(id, true); break; }
      if (!st.hostId && !st.pendingHost) scheduleRetry(); }, 2500);
  }
  async function stop(quiet) {
    stopTimer();
    if (st.role === "host" && T) { const ids = okPeers(); if (ids.length) { try { await T.sendText(ids, JSON.stringify({ t: "bye", end: true, why: "방장이 실시간 협업을 끝냈습니다" })); } catch (e) { /* ignore */ } await new Promise((r) => setTimeout(r, 400)); } }
    try { if (T) await T.stop(); } catch (e) { /* ignore */ }
    st.role = ""; st.room = ""; st.peers.clear(); st.found.clear(); st.hostId = ""; st.reconnect = null; st.roster = []; st.prog = ""; st.pj = null; st.pjOk = false; st.expectFull = null;
    paint(); if (!quiet) say("실시간 협업을 끝냈습니다");
  }
  // (v2.92) 방장: 팀원 연결 끊기 — 끊긴 사람은 다시 들어오려면 방장 허락을 다시 받아야 함
  async function kick(id) {
    const p = st.peers.get(id); if (!p) return;
    if (!confirm(`${p.who || "이 기기"} 의 연결을 끊을까요?\n다시 들어오려면 방장이 다시 허락해야 합니다.`)) return;
    try { await T.sendText([id], JSON.stringify({ t: "bye", end: true, kick: true, why: "방장이 연결을 끊었습니다" })); } catch (e) { /* ignore */ }
    if (p.me) { const ok = new Set((FX.getK("live_ok") || "").split(",").filter(Boolean)); ok.delete(p.me); FX.setK("live_ok", [...ok].join(",")); }
    setTimeout(() => { try { T.disconnect(id); } catch (e) { /* ignore */ } st.peers.delete(id); sendRoster(); paint(); }, 400);
    say(`${p.who || "기기"} 연결을 끊었습니다`);
  }
  function approve(id, info, digits) {
    overlay((b, close) => {
      const n = okPeers().length;
      b.append(el("h3", {}, "⚡ 참가 요청"), el("p", {}, el("b", {}, info.who || "기기"), " 님이 방에 들어오려고 합니다."),
        n >= MAX_RECOMMEND ? el("p", { class: "small", style: "color:#b45309" }, `⚠ 이미 ${n}명이 연결돼 있습니다. 한 방에 ${MAX_RECOMMEND}명이 넘으면 느려지거나 끊길 수 있습니다.`) : "",
        digits ? el("p", { class: "small" }, `확인 숫자 ${digits} (상대 화면과 같으면 허락)`) : "",
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { T.reject(id); close(); } }, "거절"), el("span", { class: "sp" }),
          el("button", { class: "b ok", onclick: () => { T.accept(id).catch((x) => say("허락 실패: " + why(x), 5000)); st.peers.set(id, { who: info.who, me: info.me, ok: false }); close(); paint(); } }, "허락")));
    });
  }

  // ------------------------------------------------------------------ 화면
  let panelOpen = false, closeP = null;
  function paintPill() {
    const b = $("#btnLive"); if (!b) return;
    b.classList.toggle("hidden", !active());
    if (!active()) return;
    const n = okPeers().length, wait = st.inbox.length;
    let t;                                                                  // 휴대폰은 ⚡ 만 (.tx 숨김)
    if (st.prog) t = st.prog;
    else if (st.role === "host") t = `방 ${st.room} · ${n}명`;
    else if (st.hostId && n) t = `${st.room} 연결`;
    else if (st.hostId && !st.pjOk) t = "방장 조사 받는 중";
    else if (st.room) t = "끊김 · 찾는 중";
    else t = "방 찾는 중";
    b.className = "pill live" + ((st.role === "host" || (st.hostId && n)) ? " ok" : " off") + (st.sending || st.busy || st.prog ? " busy" : "");
    b.replaceChildren("⚡", el("span", { class: "tx" }, t), wait ? el("i", { class: "badge" }, String(wait)) : "");
    b.title = wait ? `받은 것 ${wait}개 — 입력창을 저장하면 합칩니다` : (st.lastErr || "");
  }
  function paint() { paintPill(); if (panelOpen && $("#modal").classList.contains("show") && $("#modalBody .lv-panel")) render(); else panelOpen = false; }
  function render() {
    const b = $("#modalBody"); b.replaceChildren(body());
  }
  function body() {
    const box = el("div", { class: "lv-panel" });
    box.append(el("h3", {}, "⚡ 실시간 협업 (근처 기기)"));
    if (!active()) {
      box.append(el("p", { class: "small" }, "인터넷 · 공유기 없이 근처 팀원 기기와 바로 연결해 검측 · 사진 · 스케치를 실시간으로 주고받습니다. 방장이 연 프로젝트 · 건물로 팀원이 자동 접속합니다 (조사 파일을 따로 주고받지 않아도 됨)."),
        el("div", { class: "lv-two" },
          el("button", { class: "lv-big host", onclick: () => host() }, el("b", {}, "⚡ 방 만들기"), el("small", {}, "방장 — 보통 팀장 탭")),
          el("button", { class: "lv-big", onclick: () => search() }, el("b", {}, "🔍 참가하기"), el("small", {}, "근처 방 찾기"))),
        el("p", { class: "small" }, `처음 한 번 '근처 기기' · '알림' 권한을 묻습니다. 연결 중에는 앱을 닫거나 전화가 와도 연결이 유지되고(알림줄에 표시), ${IDLE_MIN}분 동안 주고받은 것이 없으면 자동으로 끝납니다.`));
    } else if (st.role === "host") {
      box.append(el("div", { class: "lv-room" }, el("small", {}, "방 번호"), el("b", {}, st.room), el("small", {}, "팀원은 [참가하기]에서 이 번호의 방을 고르세요")),
        st.pj ? el("p", { class: "small" }, `프로젝트: ${st.pj.pname} · ${st.pj.bname}`, sameBld() ? "" : el("b", { style: "color:#b91c1c" }, " — 지금 다른 조사가 열려 있어 멈춤")) : "");
      const L = el("div", { class: "lv-list" }, el("div", { class: "lv-who me" }, "👑 ", FX.who(), el("small", {}, " 방장 (나)")));
      for (const [pid, p] of st.peers) {
        const old = p.ok && myVer() && (!p.ver || verLt(p.ver, myVer()));
        L.append(el("div", { class: "lv-who" + (p.ok ? "" : " wait") }, p.ok ? "🟢 " : "⏳ ", p.who || "기기",
          el("small", {}, p.ok ? (p.catchup ? " 맞추는 중…" : " 연결됨") : " 연결 중…"),
          old ? el("small", { class: "lv-old" }, ` ⚠ 옛 버전${p.ver ? " " + p.ver : ""} — 업데이트`) : "",
          el("span", { class: "sp" }),
          el("button", { class: "b gray lv-kick", onclick: () => kick(pid) }, "연결 끊기")));
      }
      box.append(L, el("p", { class: "small" }, `연결 ${okPeers().length}명 · 한 방에 ${MAX_RECOMMEND}명까지 권장`));
    } else {
      if (st.hostId && okPeers().length) {
        const h = st.peers.get(st.hostId) || {};
        box.append(el("div", { class: "lv-room" }, el("small", {}, "연결된 방"), el("b", {}, st.room), el("small", {}, `방장 ${h.who || ""}`)),
          st.pj ? el("p", { class: "small" }, `프로젝트: ${st.pj.pname} · ${st.pj.bname}`, !st.pjOk ? " — 방장 조사 받는 중…" : sameBld() ? "" : el("b", { style: "color:#b91c1c" }, " — 지금 다른 조사가 열려 있어 멈춤")) : "");
        if (st.roster.length) box.append(el("div", { class: "lv-list" }, ...st.roster.map((w) => el("div", { class: "lv-who" }, "🟢 ", w))));
      } else {
        box.append(el("p", { class: "small" }, st.room ? `방 ${st.room} 과 연결이 끊겨 다시 찾는 중… (가까이 가면 자동으로 다시 연결)` : "근처 방을 찾는 중… 방장이 [방 만들기]를 눌렀는지 확인하세요."));
        const rooms = [...st.found.values()];
        box.append(el("div", { class: "lv-list" }, rooms.length ? rooms.map((f) => el("button", { class: "lv-roomrow" + (st.pendingHost === f.id ? " wait" : ""), onclick: () => join(f.id) },
          el("b", {}, `방 ${f.room}`), el("span", {}, `${f.who}${f.project ? " · " + f.project : ""}`), el("small", {}, st.pendingHost === f.id ? "허락 기다리는 중…" : "참가 ›"))) : el("div", { class: "lv-spin" }, "찾는 중…")));
        if (!rooms.length) box.append(el("p", { class: "small" }, "안 보이면: 두 기기 모두 블루투스 · Wi-Fi 켜기, 1~2 m 가까이, 방장 화면이 켜져 있는지 확인 → ",
          el("button", { class: "lg-link", onclick: async () => { try { await T.stop(); st.found.clear(); await T.startDiscovery(); say("다시 찾는 중"); } catch (e) { alert("방 찾기를 시작하지 못했습니다\n" + why(e)); } paint(); } }, "다시 찾기")));
      }
    }
    if (active()) box.append(el("p", { class: "small" }, "연결 중에는 저장한 내용이 1~2초 안에 다른 팀원에게 갑니다. 번호가 겹치면 나중에 만든 쪽이 다음 번호로 바뀝니다 (사진 이름도). 원본 화질 사진은 [현장 공유]로 보내세요."));
    box.append(el("div", { class: "btns" }, active() ? el("button", { class: "b danger", onclick: () => { if (confirm("실시간 협업을 끝낼까요?")) stop(); } }, "끝내기") : "",
      el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { panelOpen = false; if (closeP) closeP(); } }, "닫기")));
    return box;
  }
  function panel() {
    $("#menu").classList.remove("show");
    closeP = sheet((b) => b.append(body())); panelOpen = true;
  }

  // 헤더 알약
  (() => { const sh = $("#btnShare"); if (sh && !$("#btnLive")) { const b = el("button", { class: "pill live hidden", id: "btnLive" }); sh.before(b); } const b = $("#btnLive"); if (b) b.onclick = () => panel(); })();
  const mi = $("#miLive"); if (mi) mi.onclick = () => panel();

  return { panel, host, search, join, stop, kick, tick, pump, useTransport, active, why, holding, get st() { return st; } };
})();
window.LV = LV;
