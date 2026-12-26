// StrCAD — 사진 등록 줄 (v2.109) : 사진을 넣으면 기다리지 않고 바로 다음 작업, 무거운 일은 뒤에서
//  · 등록하는 순간 = 찍은 원본을 기기 안 보관함(IndexedDB strcad-photoq)에 그대로 넣고 끝 → 그 뒤에는 앱이 꺼져도 원본이 남아 있음
//  · 뒤에서 차례로 = ① 화면용 축소본(예전과 같은 크기 · 화질) ② 휴대폰 저장소(StrCAD › 사진)에 원본 저장 ③ 조사 보관
//  · 셋이 모두 끝난 것을 확인한 뒤에만 보관함에서 지움. 도중에 꺼졌으면 그 조사를 다시 열 때 남은 일을 이어서 함 (recover)
//  · 축소본이 아직인 사진 = photos.data 가 NULL. 파일로 저장 · 공유 · PC 전송은 PHQ.flush() 로 다 끝난 뒤에 함
"use strict";

const PHQ = (() => {
  const DAY = 86400e3;
  const jobs = new Map();                    // id → { id, file, db, nm, dir, ext, eqc, img(축소본 남음), orig(원본 저장 남음), url }
  const late = new Map();                    // 지운 뒤(되돌리기 대비)에 끝난 사진 → { data, orig }
  const fin = new Map();                     // 다 끝나고 조사 보관만 남은 것 id → db
  let busyQ = false, cur = null, waiters = [];

  // ------------------------------------------------------------------ 보관함 (조사 자동저장 strcad-survey 와 따로 — 예전 버전으로 되돌려도 영향 없음)
  let dbP = null;
  function open() {
    if (!dbP) dbP = new Promise((res, rej) => { const r = indexedDB.open("strcad-photoq", 1);
      r.onupgradeneeded = () => { r.result.createObjectStore("meta", { keyPath: "id" }); r.result.createObjectStore("file"); };
      r.onsuccess = () => { r.result.onclose = () => { dbP = null; }; res(r.result); }; r.onerror = () => { dbP = null; rej(r.error); }; });
    return dbP;
  }
  async function tx(mode, fn) {              // strict = 저장 장치에 실제로 적힌 뒤에 끝남
    const db = await open();
    return new Promise((res, rej) => { const t = db.transaction(["meta", "file"], mode, { durability: "strict" }); let out;
      t.oncomplete = () => res(out && "result" in out ? out.result : undefined); t.onerror = () => rej(t.error); t.onabort = () => rej(t.error || new Error("저장 중단"));
      out = fn(t.objectStore("meta"), t.objectStore("file")); });
  }
  const forget = (ids) => tx("readwrite", (m, f) => { for (const id of ids) { m.delete(id); f.delete(id); } }).catch((e) => console.warn("사진 보관함 지우기", e));
  const patch = (id, o) => tx("readwrite", (m) => { const g = m.get(id); g.onsuccess = () => { if (g.result) m.put(Object.assign(g.result, o)); }; }).catch((e) => console.warn("사진 보관함 고치기", e));

  const nameOf = (id) => { const r = q("SELECT name FROM photos WHERE uid=?", [id])[0]; return r ? String(r.name).replace(/\.[^.]+$/, "") : ""; };
  function renamed(id, nm) { if (jobs.has(id) || fin.has(id)) patch(id, { nm }); }      // 이름이 바뀌면 보관함에도

  // ------------------------------------------------------------------ 넣기
  // list = [{ id, file, survey_uid, nm, dir, ext, eqc, created }] → true = 원본이 보관함에 안전하게 들어감, false = 못 넣음(공간 부족 등)
  async function add(list) {
    let ok = true;
    const bid = (S.cur && S.cur.bid) || "", fname = S.fileName, at = Date.now();
    for (const [i, x] of list.entries()) { x.nm = nameOf(x.id) || x.nm; x.at = at + i / 1000;      // 여러 장이면 첫 장 이름이 No.01 → No.01-01 로 바뀌어 있음
      const u = URL.createObjectURL(x.file); S.photoURL.set(x.id, u); jobs.set(x.id, Object.assign({ db: S.db, img: true, orig: NATIVE, url: u }, x)); }
    try {
      await tx("readwrite", (m, f) => { for (const x of list) { f.put(x.file, x.id); m.put({ id: x.id, survey_uid: x.survey_uid, nm: x.nm, dir: x.dir, ext: x.ext, eqc: x.eqc || "", created: x.created, bid, fname, at: x.at }); } });
    } catch (e) { ok = false; for (const x of list) { const j = jobs.get(x.id); if (j) j.noKeep = true; } console.warn("사진 보관함에 넣지 못함 — 예전처럼 끝날 때까지 기다림", e); }
    pump();
    return ok;
  }

  // ------------------------------------------------------------------ 뒤에서 하나씩 (축소본 먼저, 그다음 원본)
  const next = () => { const a = [...jobs.values()]; return a.find((j) => j.img) || a.find((j) => j.orig); };
  const wake = () => { const w = waiters; waiters = []; w.forEach((f) => f()); };
  async function pump() {
    if (busyQ) return; busyQ = true;
    try {
      for (let j; (j = next());) {
        cur = j;
        try { if (j.img) await doImg(j); else await doOrig(j); } finally { cur = null; }
        if (!j.img && !j.orig && jobs.get(j.id) === j) { jobs.delete(j.id); if (!j.fail) fin.set(j.id, j.db); }
        wake();
        await new Promise((r) => setTimeout(r, 0));          // 화면 · 누르기 먼저
      }
    } finally { busyQ = false; wake(); }
    if ([...fin.values()].includes(S.db)) { const ch = S.changed; persistSoon(); if (!ch) S.changed = ch; }
  }
  async function bytesOf(j) {
    try { return new Uint8Array(await j.file.arrayBuffer()); }
    catch (e) { const f = await tx("readonly", (m, fs) => fs.get(j.id)); if (!f) throw e; j.file = f; return new Uint8Array(await f.arrayBuffer()); }     // 고른 파일을 더 못 읽으면 보관함의 것으로
  }
  const rowOf = (j) => (S.db === j.db ? q("SELECT name, data IS NULL AS no FROM photos WHERE uid=?", [j.id])[0] : null);
  async function doImg(j) {
    try {
      await bytesOf(j);
      const data = new Uint8Array(await (await shrinkImage(j.file, 1280, 0.72)).arrayBuffer());
      if (j.dead || S.db !== j.db) return;                   // 다른 조사로 바뀜 → 그 조사를 다시 열 때 (보관함에 있음)
      if (rowOf(j)) run("UPDATE photos SET data=?, name=name WHERE uid=?", [data, j.id]);      // name=name → 바뀐 것 기록(fx_log)에 '지금'으로
      else late.set(j.id, Object.assign(late.get(j.id) || {}, { data }));
      const old = S.photoURL.get(j.id);
      if (old && old === j.url) {
        const u = URL.createObjectURL(new Blob([data], { type: "image/jpeg" })); S.photoURL.set(j.id, u);
        for (const im of document.querySelectorAll("img")) if (im.src === old) im.src = u;
        setTimeout(() => URL.revokeObjectURL(old), 10000);
      }
    } catch (e) { j.fail = true; console.warn("사진 축소본 실패", e); toast("사진 처리 실패 — 원본은 보관 중, 조사를 다시 열면 이어서 합니다", 4000); }
    finally { j.img = false; }
  }
  async function doOrig(j) {
    try {
      const stem = (o) => String(o.name).replace(/\.[^.]+$/, ""), r0 = rowOf(j), nm = r0 && !j.keepNm ? stem(r0) : j.nm;      // 기다리는 동안 이름이 바뀌었으면 새 이름으로
      const bytes = await bytesOf(j), r = await saveToDevice(`${j.dir}${nm}.${j.ext}`, bytes), path = r.rel || `${j.dir}${nm}.${j.ext}`;
      let st = null; try { st = await FSP().stat({ path, directory: r.dir }); } catch (e) { st = null; }
      if (st && st.size != null && +st.size !== bytes.length) throw new Error("저장된 크기가 다름");
      if (j.dead) { deleteOnDevice(path, r.dir); return; }
      await patch(j.id, { orig: { path, dir: r.dir, size: bytes.length } });
      if (S.db !== j.db) return;                             // 그 조사를 다시 열 때 연결
      const row = rowOf(j);
      if (!row) { late.set(j.id, Object.assign(late.get(j.id) || {}, { orig: [path, r.dir, bytes.length] })); return; }
      run("INSERT OR REPLACE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,0)", [j.id, path, r.dir, bytes.length]);
      S.origSaved = (S.origSaved || 0) + 1;
      if (stem(row) !== nm && window.FX && FX.renameOrig) await FX.renameOrig(j.id, row.name);      // 저장하는 사이에 이름이 바뀜
    } catch (e) { j.fail = true; console.warn("원본 저장 실패", e); toast((j.noKeep ? "원본 사진 저장 실패 — 축소본은 있음: " : "원본 사진 저장 실패 — 앱 안에 보관 중, 조사를 다시 열면 다시 저장합니다: ") + (e.message || e), 5000); }
    finally { j.orig = false; }
  }

  // ------------------------------------------------------------------ 기다리기
  async function until(f) { while (f()) { pump(); await new Promise((r) => waiters.push(r)); } }
  const some = (k, ids) => [...jobs.values()].some((j) => j[k] && j.db === S.db && (!ids || ids.includes(j.id)));
  const flush = () => until(() => some("img"));              // 지금 조사의 축소본이 모두 끝날 때까지
  const flushOrig = () => until(() => some("img") || some("orig"));
  const ready = (ids) => until(() => some("img", ids));
  const pending = (id) => !!(jobs.get(id) || {}).img;
  const hasOrig = (id) => !!(jobs.get(id) || {}).orig;

  // ------------------------------------------------------------------ 지우기 · 되돌리기 · 조사 보관
  function cancel(id) {                                       // 사진을 지움 → 남은 일도 그만
    const j = jobs.get(id); if (j) { j.dead = true; jobs.delete(id); }
    const was = fin.delete(id); if (j || was) forget([id]);
    if (j && cur !== j) wake();
  }
  function revive(id) {                                       // 지운 기록을 되돌림 → 그 사이 끝난 것 채우기
    const x = late.get(id); if (!x) return;
    if (x.data) run("UPDATE photos SET data=? WHERE uid=? AND data IS NULL", [x.data, id]);
    if (x.orig) run("INSERT OR IGNORE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,0)", [id, ...x.orig]);
  }
  function detach(ids) { for (const id of ids) if (jobs.has(id) || fin.has(id)) patch(id, { detached: true }); }      // 편집 취소 → 다시 열 때 기록에 붙이지 않음
  const take = () => [...fin].filter(([, d]) => d === S.db).map(([id]) => id);        // 조사를 보관하기 직전에 끝나 있던 것
  function saved(ids) { if (!ids.length) return; ids.forEach((id) => fin.delete(id)); return forget(ids); }        // 보관이 끝남 → 보관함에서 지움
  function leaving() {                                        // 지금 조사를 닫기 직전: 원본은 계속 저장, 축소본은 다시 열 때
    for (const j of jobs.values()) if (j.db === S.db) { const r = rowOf(j); if (r) j.nm = String(r.name).replace(/\.[^.]+$/, ""); }
    for (const j of [...jobs.values()]) if (j.db === S.db) { if (j.img && !j.orig) jobs.delete(j.id); if (j.img) j.fail = true; j.img = false; }
    fin.clear(); late.clear(); wake();
  }

  // ------------------------------------------------------------------ 앱이 도중에 꺼졌던 사진 이어서 하기 (조사를 연 뒤)
  async function recover() {
    const db = S.db; let list = [];
    try { list = await tx("readonly", (m) => m.getAll()); } catch (e) { return; }
    if (!list.length || S.db !== db) return;
    let tomb = new Set(); try { tomb = new Set(q("SELECT uid FROM fx_phdel").map((r) => r.uid)); } catch (e) { /* 표 없음 */ }
    const drop = [], todo = []; let back = 0, lost = 0;
    for (const m of list.sort((a, b) => a.at - b.at)) {
      const row = q("SELECT name, data IS NULL AS no FROM photos WHERE uid=?", [m.id])[0], r = q("SELECT sheet_id, deleted, rec FROM surveys WHERE uid=?", [m.survey_uid])[0];
      if (tomb.has(m.id) && r && !r.deleted) { drop.push(m.id); continue; }      // 사진만 지운 것
      if (!r || r.deleted) {                                               // 기록을 저장하기 전에 꺼짐 → 붙일 곳이 없으니 원본을 '복구' 폴더로
        const mine = row || r || (S.cur ? m.bid === S.cur.bid : !m.bid && m.fname === S.fileName);
        if (!mine && Date.now() - m.at < 30 * DAY) continue;  // 다른 조사의 사진
        if (m.orig) { drop.push(m.id); continue; }
        if (!NATIVE) continue;
        if (row) run("DELETE FROM photos WHERE uid=?", [m.id]);
        todo.push({ m, img: false, orig: true, dir: m.dir.replace(/^(StrCAD\/사진\/[^/]+\/).*$/, "$1복구/"), nm: `${m.nm}_${m.id.slice(-4)}`, keepNm: true }); lost++; continue;
      }
      if (!row) {
        const nm = q("SELECT 1 FROM photos WHERE name=?", [`${m.nm}.jpg`]).length ? `${m.nm}_복구${m.id.slice(-4)}` : m.nm;
        run("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,NULL,?)", [m.id, m.survey_uid, `${nm}.jpg`, "image/jpeg", m.created]);
        if (window.CO) CO.mark("ph", m.id);
      }
      const rec = JSON.parse(r.rec);
      if (!m.detached && !recPhotoIds(rec).has(m.id)) {       // 기록의 사진 목록에 다시 붙이기
        rec.photos = [...(rec.photos || []), m.id];
        if (m.eqc) { const E = (rec.fields = rec.fields || {}).eq = rec.fields.eq || {}, x = E[m.eqc] = E[m.eqc] || {}; x.ph = [...(x.ph || []), m.id];
          if (!x.no) { const g = /-([0-9][0-9,]*)(?:_\d+)?$/.exec(m.nm); if (g) x.no = String(+g[1] || g[1]); } }
        rec.updated = nowIso(); run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(rec), rec.updated, m.survey_uid]);
        if (window.CO) CO.mark("rec", m.survey_uid);
        back++;
      }
      const has = q("SELECT 1 FROM orig WHERE uid=?", [m.id]).length;
      if (m.orig && !has) run("INSERT OR REPLACE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,0)", [m.id, m.orig.path, m.orig.dir, m.orig.size]);
      const img = !row || !!row.no, orig = NATIVE && !m.orig && !has;
      if (img || orig) todo.push({ m, img, orig, dir: m.dir, nm: m.nm }); else fin.set(m.id, db);
    }
    if (drop.length) await forget(drop);
    for (const t of todo) {
      const f = await tx("readonly", (m, fs) => fs.get(t.m.id)).catch(() => null); if (S.db !== db) return;
      if (!f) continue;
      const u = t.img ? URL.createObjectURL(f) : ""; if (u) S.photoURL.set(t.m.id, u);
      jobs.set(t.m.id, { id: t.m.id, file: f, db, nm: t.nm, dir: t.dir, ext: t.m.ext, eqc: t.m.eqc, img: t.img, orig: t.orig, url: u, keepNm: t.keepNm });
    }
    if (back) { loadRecs(); renderList(); draw(); }
    if (back || lost) setTimeout(() => toast([back ? `등록하는 중에 꺼졌던 사진 ${back}장을 되살렸습니다` : "", lost ? `기록을 저장하기 전에 꺼진 사진 ${lost}장은 StrCAD › 사진 › … › 복구 폴더에 넣습니다` : ""].filter(Boolean).join(" · "), 5000), 2500);
    persistSoon(); pump();
  }

  // 열려 있지 않은 건물의 조사(bytes)를 보낼 때: 그 건물에서 축소본이 아직이던 사진을 채운 bytes (보관함은 그대로 — 그 건물을 열 때 마저 함)
  async function fill(bytes) {
    const metas = await tx("readonly", (m) => m.getAll()).catch(() => []); if (!metas.length) return bytes;
    await loadSQL();
    const d = new S.SQL.Database(new Uint8Array(bytes)); let n = 0;
    try {
      const L = (d.exec("SELECT uid FROM photos WHERE data IS NULL")[0] || { values: [] }).values.map((v) => v[0]);
      for (const id of L) {
        const f = await tx("readonly", (m, fs) => fs.get(id)).catch(() => null); if (!f) continue;
        d.run("UPDATE photos SET data=? WHERE uid=?", [new Uint8Array(await (await shrinkImage(f, 1280, 0.72)).arrayBuffer()), id]); n++;
      }
      return n ? d.export() : bytes;
    } finally { d.close(); }
  }

  return { add, fill, renamed, flush, flushOrig, ready, pending, hasOrig, cancel, revive, detach, take, saved, leaving, recover, get size() { return jobs.size; } };
})();
window.PHQ = PHQ;
