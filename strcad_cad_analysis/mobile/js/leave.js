// StrCAD — 도면에서 나가기 (v2.112) : 고친 것이 있으면 [저장하고 나가기] [저장 안 하고 나가기] [계속하기]
//  · 조사는 작업하는 동안 앱 안에 자동 보관됨 (app.js persistSoon — 앱이 꺼져도 남게). 그래서 '저장 안 하고 나가기' 는
//    들어올 때(또는 마지막으로 저장했을 때)의 조사를 따로 두었다가 그것으로 되돌리는 것
//  · 처음 모습 = base { map: 기록마다 지문, src: 같은 내용이 있는 보관 열쇠, bytes: 아직 보관 전이면 파일 내용, kept: IndexedDB "base" 에 옮겨 둠 }
//    고친 내용을 처음 자동 보관하기 직전에만 옮겨 둠 (keep) → 보기만 할 때는 용량 · 시간이 들지 않음
//  · 진이 고칠 때: 문구 · 단추 = ask(), 무엇을 '고친 것' 으로 볼지 = snap(), 되돌리기 = discard()
"use strict";

const LEAVE = (() => {
  const KEY = "base";
  const SKIP = new Set(["pj_id", "pj_bid", "pj_info", "mobile_saved"]);          // 앱이 스스로 적는 값 = 고친 것 아님
  let base = null, tail = Promise.resolve(), busyL = false;
  const hash = (s) => { let h = 5381, g = 52711; for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); h = (h * 33) ^ c; g = (g * 31) ^ c; } return `${h >>> 0}.${g >>> 0}.${s.length}`; };
  const noTime = (s) => String(s || "").replace(/"updated":"[^"]*",?/g, "");
  function rows(sql) { try { return q(sql); } catch (e) { return []; } }          // 표가 없는 예전 파일
  // 지금 조사의 모습: 열쇠 "종류:id" → 지문
  function snap() {
    const m = new Map(); if (!S.db) return m;
    for (const r of rows("SELECT uid, sheet_id, rec FROM surveys WHERE deleted=0")) m.set("r:" + r.uid, hash(r.sheet_id + noTime(r.rec)));
    for (const r of rows("SELECT uid, sheet_id, data FROM sketches WHERE deleted=0")) m.set("k:" + r.uid, hash(r.sheet_id + noTime(r.data)));
    for (const r of rows("SELECT uid, survey_uid, name FROM photos")) m.set("p:" + r.uid, hash(r.survey_uid + "|" + r.name));
    for (const r of rows("SELECT id, name, origin, extents, grid, length(members) AS a, length(background) AS b FROM sheets")) m.set("d:" + r.id, hash([r.name, r.origin, r.extents, r.grid, r.a, r.b].join("|")));
    for (const r of rows("SELECT sheet_id, rect, length(image) AS n FROM sheet_ext")) m.set("e:" + r.sheet_id, hash(r.rect + "|" + r.n));
    for (const r of rows("SELECT key, value FROM meta")) if (!SKIP.has(r.key)) m.set("m:" + r.key, hash(String(r.value)));
    return m;
  }
  function diff(b) { const now = snap(), out = []; for (const [k, v] of now) if (b.map.get(k) !== v) out.push(k); for (const k of b.map.keys()) if (!now.has(k)) out.push(k); return out; }
  const mine = () => (base && base.db === S.db ? base : null);
  const changed = () => { const b = mine(); return !!b && diff(b).length > 0; };
  const srcOf = () => (S.cur && S.cur.bid ? "b:" + S.cur.bid : "current");

  const line = (fn) => { const p = tail.then(fn); tail = p.catch(() => {}); return p; };      // 보관은 한 번에 하나씩, 차례대로
  function setBase(b) { base = b; line(() => (base === b ? IDB.del(KEY) : null)).catch(() => {}); }
  // 조사를 연 직후 (app.js openBytes): 지금 모습이 처음 모습
  function mark(bytes) { setBase({ db: S.db, map: snap(), bytes, src: null, kept: false, lost: false, team: false }); }
  async function keep(b) {
    if (b.kept || b.lost) return;
    try {
      const v = b.bytes ? { bytes: b.bytes } : await IDB.get(b.src);
      if (!v || !v.bytes) throw new Error("처음 조사가 없음");
      await IDB.put(KEY, { bytes: v.bytes }); b.kept = true; b.bytes = null;
    } catch (e) { b.lost = !b.bytes; console.warn("처음 조사 옮겨 두기", e); }      // 공간 부족 등 → 자동 보관이 먼저
  }
  // 앱 안에 보관 (persistSoon · persistNow 가 부름)
  function write() {
    const ph = PHQ.take(), bid = S.cur && S.cur.bid, src = srcOf(), b = mine(), ch = changed(), v = { bytes: S.db.export(), name: S.fileName, saved: nowIso() };
    return line(async () => {
      if (b && ch) await keep(b);
      await IDB.put("current", v);
      if (bid) await IDB.put("b:" + bid, v);
      if (b && !ch && !b.kept) { b.src = src; b.bytes = null; }
      await PHQ.saved(ph);
    });
  }
  // 지금까지를 저장한 것으로 (저장하고 나가기 · 파일로 저장한 뒤) → 다음 '처음 모습' 은 지금
  async function commit() {
    if (!S.db) return true;
    clearTimeout(S.dirtyPersist);
    const db = S.db, map = snap(), src = srcOf();
    try { await write(); } catch (e) { console.warn(e); return false; }
    if (S.db === db) setBase({ db, map, bytes: null, src, kept: false, lost: false, team: false });
    return true;
  }

  // ------------------------------------------------------------------ 저장 안 하고 나가기 = 처음 모습으로
  async function discard() {
    const b = mine(); if (!b) return false;
    clearTimeout(S.dirtyPersist);
    await PHQ.flushOrig();                                              // 등록 중인 사진을 끝낸 뒤 (되돌린 조사에 다시 붙지 않게)
    PHQ.detach(rows("SELECT uid FROM photos").map((r) => r.uid).filter((id) => !b.map.has("p:" + id)));
    clearTimeout(S.dirtyPersist);
    await write();
    const v = b.kept ? await IDB.get(KEY) : b.bytes ? { bytes: b.bytes } : await IDB.get(b.src);
    if (!v || !v.bytes) return false;
    const bytes = await patch(v.bytes), name = S.fileName, bind = S.cur ? { pid: S.cur.pid, bid: S.cur.bid } : null, o = { bytes, name, saved: nowIso() };
    clearTimeout(S.dirtyPersist);
    await line(async () => { await IDB.put("current", o); if (bind) await IDB.put("b:" + bind.bid, o); });
    saveView();
    await openBytes(bytes, name, bind);
    restoreView(name);
    return true;
  }
  // 처음 모습에 있던 사진: 그 사이 끝난 축소본 · 원본이 저장된 곳은 이어받음
  async function patch(bytes) {
    const d = new S.SQL.Database(new Uint8Array(bytes)); let n = 0;
    const all = (sql) => { try { return (d.exec(sql)[0] || { values: [] }).values; } catch (e) { return []; } };
    try {
      for (const [id] of all("SELECT uid FROM photos WHERE data IS NULL")) { const r = q("SELECT data FROM photos WHERE uid=?", [id])[0]; if (r && r.data) { d.run("UPDATE photos SET data=? WHERE uid=?", [r.data, id]); n++; } }
      const now = new Map(rows("SELECT uid, path, dir, size, sent FROM orig").map((r) => [r.uid, r])), old = new Map(all("SELECT uid, path, dir FROM orig").map((r) => [r[0], r]));
      for (const [id] of all("SELECT uid FROM photos")) {
        const r = now.get(id), o = old.get(id);
        if (r) { d.run("INSERT OR REPLACE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,?)", [id, r.path, r.dir, r.size, r.sent]); n++; }
        else if (o && NATIVE) { let st = null; try { st = await FSP().stat({ path: o[1], directory: o[2] || "DOCUMENTS" }); } catch (e) { st = null; } if (!st) { d.run("DELETE FROM orig WHERE uid=?", [id]); n++; } }      // 지운 원본 파일은 되살릴 수 없음
      }
      return n ? d.export() : bytes;
    } finally { d.close(); }
  }

  // ------------------------------------------------------------------ 묻는 창
  const KIND = [["r:", "검측 기록", "개"], ["k:", "스케치", "개"], ["p:", "사진", "장"], ["d:", "도면", "장"]];
  function what(keys) {
    const a = KIND.map(([p, t, u]) => [t, keys.filter((k) => k.startsWith(p)).length, u]).filter((x) => x[1]).map(([t, n, u]) => `${t} ${n}${u}`);
    return a.length ? a.join(" · ") : "도면 · 목록 설정";
  }
  const sharing = () => !!((window.LV && LV.active()) || (window.CO && CO.active && CO.active()));
  function ask(b, keys, out) {
    overlay((box, close) => {
      box.parentNode.classList.add("lv-ask");
      const no = sharing() ? "협업 중에는 고친 내용이 이미 팀원에게 전해져서 되돌릴 수 없습니다." : b.lost ? "저장 공간이 모자라 처음 조사를 남겨 두지 못해 되돌릴 수 없습니다." : "";
      const run1 = (text, fn, bad) => async () => {
        if (busyL) return; busyL = true; close();
        try { if (await withBusy(text, fn)) out(); else toast(bad, 4000); } catch (e) { console.error(e); alert(`${bad}\n${e.message || e}`); } finally { busyL = false; }
      };
      box.append(el("h3", {}, "수정된 부분이 있습니다. 저장하시겠습니까?"),
        el("p", { class: "small" }, "고친 것: " + what(keys)),
        no ? el("p", { class: "small" }, no) : b.team ? el("p", { class: "small acc-warn" }, "저장 안 하고 나가면 그 사이 팀원에게 받은 내용도 함께 빠집니다.") : "",
        el("div", { class: "lv-btns" },
          el("button", { class: "b ok", "data-lv": "save", onclick: run1("저장하는 중…", commit, "저장하지 못했습니다 — 저장 공간을 확인하세요") }, "저장하고 나가기"),
          el("button", { class: "b danger", "data-lv": "drop", disabled: no ? "" : null, onclick: run1("고치기 전으로 되돌리는 중…", discard, "되돌리지 못했습니다 — 고친 내용은 그대로 있습니다") }, "저장 안 하고 나가기"),
          el("button", { class: "b gray", "data-lv": "stay", onclick: close }, "계속하기")));
    });
  }
  // 도면(조사 화면)에서 나가기: 뒤로 버튼 · 메뉴 › 프로젝트 · 촬영 목록의 [프로젝트]
  function go() {
    if (busyL || document.querySelector(".lv-ask")) return;
    if (!S.db) { HOME.show(); return; }
    if (!guardEdit()) return;
    const out = () => { if (S.cur) HOME.show(); else $("#welcome").classList.add("show"); };      // 프로젝트 조사 → 그 프로젝트 화면, 파일로만 연 조사 → 시작 화면
    const b = mine(), keys = b ? diff(b) : [];
    if (!keys.length) { clearTimeout(S.dirtyPersist); write().catch((e) => console.warn(e)); out(); return; }
    ask(b, keys, out);
  }
  const team = () => { const b = mine(); if (b) b.team = true; };                 // 팀원 것을 합침 (fieldshare.js)
  return { mark, write, commit, go, team, changed };
})();
window.LEAVE = LEAVE;
