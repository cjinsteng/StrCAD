// StrCAD — 아침 알림 (업무홈의 [아침 알림]). 앱이 받아 둔 일정으로 휴대폰이 스스로 알림 → 서버에 저장하는 것 없음
//   · 앞으로 30일치 글을 TEAM.morning(날짜)로 만들어 안드로이드(MorningPlugin.java)에 맡김. 일정이 바뀌거나 앱을 열 때마다 새로 맡김
//   · 그래서 앱을 마지막으로 연 뒤에 다른 사람이 바꾼 일정은 알림에 없을 수 있음
//   · 켬 · 시각은 이 기기에 사람마다 저장 (localStorage "morning.<회원 번호>"). 로그아웃하면 맡긴 알림도 지움
//   · 모듈은 STR.morning 으로 씀: native 앱인가 · get() → {on, time} · set({on, time}) → 켜졌는가 · test() 지금 한 번 보내기
"use strict";

const MORN = (() => {
  const DAYS = 30, P = () => (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StrMorning) || null, N = () => (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StrNotice) || null;
  const key = () => "morning." + TEAM.S.uid;
  let timer = null, last = "";
  function get() { let o = {}; try { o = JSON.parse(localStorage.getItem(key()) || "{}") || {}; } catch (e) { /* 처음 값 */ } return { on: !!o.on, time: /^\d\d:\d\d$/.test(o.time) ? o.time : "07:30" }; }
  // 앞으로 보낼 알림 [{at 시각(ms), title, text}]
  function list() {
    const { time } = get(), o = [];
    for (let i = 0; i < DAYS; i++) { const d = TEAM.addDay(TEAM.today(), i), at = new Date(`${d}T${time}:00`).getTime(), m = at > Date.now() ? TEAM.morning(d) : null; if (m) o.push(Object.assign({ at }, m)); }
    return o;
  }
  async function update() {
    const p = P(), S = TEAM.S; if (!p) return;
    if (S.mode === "none" && S.why !== "login" && S.why !== "team") return; if (S.mode === "demo" || S.as) return;      // 불러오는 중 · 연습 · 다른 사람 화면 보기 = 그대로 둠
    const L = S.mode === "live" && get().on ? list() : [], k = JSON.stringify(L); if (k === last) return;
    try { if (L.length) await p.set({ items: L }); else await p.clear(); last = k; } catch (e) { console.warn("아침 알림", e); }
  }
  const soon = () => { clearTimeout(timer); timer = setTimeout(update, 1500); };
  // 켜고 끄기 · 시각.  알림이 휴대폰 설정에서 꺼져 있으면 물어보고, 그래도 꺼져 있으면 false
  async function set(o) {
    const v = Object.assign(get(), o); localStorage.setItem(key(), JSON.stringify(v)); if (v.on && !(await allowed())) { localStorage.setItem(key(), JSON.stringify(Object.assign(v, { on: false }))); await update(); return false; }
    await update(); return true;
  }
  async function allowed() { const n = N(); if (!n) return false; try { let s = await n.state(); if (!s.enabled) s = await n.ask(); return !!s.enabled; } catch (e) { return false; } }
  async function test() { const p = P(); if (!p || !(await allowed())) return false; await p.test(TEAM.morning(TEAM.today()) || { title: "오늘은 알릴 일정이 없습니다", text: "현장, 회의, 납품 기한이 있는 날 아침에 알려 드립니다." }); return true; }
  const settings = () => { const n = N(); if (n) n.openSettings().catch(() => {}); };
  // 알림을 눌러 들어왔으면 일정관리를 엶
  async function tap() { const p = P(); if (!p || !window.HOME) return; try { const r = await p.takeTap(); if (r && r.tapped && TEAM.S.mode === "live") HOME.open("plan"); } catch (e) { /* ignore */ } }
  TEAM.on(soon);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { soon(); setTimeout(tap, 300); } });
  setTimeout(tap, 2500);
  return { get native() { return !!P(); }, get, set, test, settings, list, update };
})();
window.MORN = MORN;
