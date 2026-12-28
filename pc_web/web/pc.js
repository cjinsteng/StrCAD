"use strict";
/* 앱의 STR(modules/_shared/host.js) · ACC(js/account.js) · 기기 저장소를 PC 에 맞게 만들어, 앱의 team.js · team-ui.js · 모듈 화면을 그대로 쓰게 함
   부르는 순서: /pc/boot.js → /pc/pc.js → /mobile/js/team.js → /mobile/modules/_shared/team-ui.js → 화면
   PC.call(이름, 값) 그 창의 파이썬 함수(/api/이름) · PC.upload(주소, 파일) · PC.every(ms, 함수) */
{
  const B = window.PC_BOOT, H = { "X-Strcad": "1", "Content-Type": "application/json" };
  const LOST = "StrCAD 와 연결이 끊어졌습니다. 이 창을 닫고 다시 열어 주세요.";
  async function call(name, body) {
    let r; try { r = await fetch("/api/" + name, { method: "POST", headers: H, body: JSON.stringify(body || {}) }); } catch (e) { throw new Error(LOST); }
    let j = null; try { j = await r.json(); } catch (e) { /* 글이 아닌 답 */ }
    if (!r.ok) throw new Error((j && j.error) || LOST); return j;
  }
  async function upload(q, file) {
    let r; try { r = await fetch("/api/upload?" + new URLSearchParams(q), { method: "POST", headers: { "X-Strcad": "1" }, body: file }); } catch (e) { throw new Error(LOST); }
    const j = await r.json().catch(() => null); if (!r.ok) throw new Error((j && j.error) || LOST); return j;
  }
  // 화면 설정: 포트가 켤 때마다 바뀌어 localStorage 가 비므로, 아래 이름으로 시작하는 것을 PC 파일에 두었다가 다시 채움
  const KEEP = /^(plan|insp|team)\./, LS = localStorage, put0 = Storage.prototype.setItem, del0 = Storage.prototype.removeItem; let pt = null;
  for (const [k, v] of Object.entries(B.prefs)) put0.call(LS, k, v);
  const prefs = () => { clearTimeout(pt); pt = null; const o = {}; for (let i = 0; i < LS.length; i++) if (KEEP.test(LS.key(i))) o[LS.key(i)] = LS.getItem(LS.key(i)); fetch("/api/prefs", { method: "POST", headers: H, body: JSON.stringify(o), keepalive: true }).catch(() => {}); };
  const later = (s, k) => { if (s === LS && KEEP.test(k)) { clearTimeout(pt); pt = setTimeout(prefs, 300); } };
  Storage.prototype.setItem = function (k, v) { put0.call(this, k, v); later(this, k); };
  Storage.prototype.removeItem = function (k) { del0.call(this, k); later(this, k); };
  addEventListener("pagehide", () => { if (pt) prefs(); });

  let tb = null, tt = null;
  function toast(t, ms) { if (tb) tb.remove(); clearTimeout(tt); tb = document.createElement("div"); tb.className = "m-toast"; tb.setAttribute("role", "status"); tb.textContent = t; document.body.append(tb); tt = setTimeout(() => { tb.remove(); tb = null; }, ms || 2600); }
  window.toast = toast;
  window.PC = { call, upload, boot: B, every: (ms, fn) => setInterval(() => { if (!document.hidden) fn(); }, ms) };

  // 계정: 로그인은 StrCAD 런처가 하고, 화면은 서버 함수만 부름
  window.ACC = { loggedIn: () => !!B.uid, status: B.uid ? { id: B.uid } : null,
    async rpc(fn, args) { const j = await call("rpc", { fn, args, uid: B.uid }); if ("fail" in j) throw Object.assign(new Error(j.fail), { status: j.status, offline: j.offline }); return j.r; } };
  // team.js 의 저장소: 기기(IndexedDB) 대신 이 PC 의 파일
  window.TEAM_DB = { do(mode, fn) { let p = null; const go = (o) => (p = call("keep", o).then((r) => r.v)); fn({ get: (k) => go({ do: "get", k }), put: (v, k) => go({ do: "put", k, v }), delete: (k) => go({ do: "del", k }) }); return p; } };

  const u = B.user || {}; let inbox = B.inbox; const back = [];
  window.STR = {
    standalone: false, api: 1, version: "pc", native: false, pc: true,
    user: () => (B.uid ? { name: u.name, email: u.email, login_id: u.id, org: u.company } : null), plan: () => u.plan || null, planText: () => u.plan_text || "", isPro: () => u.plan === "pro",
    canWork: () => !B.uid || u.plan !== "expired", need: () => true, myInfo: () => {}, toast,
    close: () => window.close(), onBack: (fn) => { back.push(fn); }, saveFile: undefined,
    openModule: (id, data) => { call("module", { id, data: data == null ? null : data }).catch((e) => toast(e.message)); return true; },
    inbox: () => { const v = inbox; inbox = null; return v; },
    openUrl: (url) => { window.open(url, "_blank", "noopener"); return true; },
    team: null, morning: null, camera: () => Promise.resolve(null), survey: () => null, query: () => null,
  };

  // 살아 있다고 알리기.  로그인이 바뀌었거나 다른 창이 보낸 것이 있으면 새로 읽음 (글을 쓰는 창이 열려 있으면 닫힌 뒤에)
  let lost = 0;
  async function ping() {
    let j; try { const r = await fetch("/api/ping"); if (!r.ok) throw 0; j = await r.json(); lost = 0; } catch (e) { if (++lost === 2) document.body.innerHTML = '<p style="margin:30vh auto;text-align:center;font-size:16px">StrCAD 에서 이 창을 마쳤습니다. 입력한 것은 저장되어 있습니다.<br>이 창을 닫아 주세요.</p>'; return; }
    if (j.uid !== B.uid || (j.mail && !document.querySelector(".sh"))) location.reload();
  }
  setInterval(ping, 3000);
  addEventListener("pagehide", () => navigator.sendBeacon("/api/bye", ""));
  addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
  addEventListener("DOMContentLoaded", () => { if (window.TEAM) window.TEAM.start(); });
}
