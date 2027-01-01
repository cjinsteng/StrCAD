// StrCAD 현장조사 — 현장 공유 (v2.80): PC·서버 없이 현장 사람끼리 파일(퀵쉐어)로 주고받아 합치기
//  · 보내기 = 지난번 보낸 뒤 바뀐 것(기록 · 스케치 · 사진 · 지운 사진 · 새 도면)만 담은 .strsx 파일 → 퀵쉐어로 팀원 모두에게
//  · 받기 = 받은 파일(여러 개 한 번에, 팀원의 .strsv 전체 파일도 됨)을 내 조사에 합침
//  · 합치는 규칙: 기록 = 나중에 고친 쪽, 사진 = 항상 합침(지운 사진은 지움 표시로 전달), 번호가 겹치면 나중에 만든 쪽을 다음 번호로 (사진 이름도 같이)
//  · 바뀐 것 기록은 SQLite 트리거(fx_log)로 — 직접 고친 것 · 받아서 합친 것 모두 (그래서 받은 것을 다른 팀원에게 다시 전달 가능)
"use strict";

const FX = (() => {
  const FMT = "strcad-fieldshare";
  const T_NOW = "strftime('%Y-%m-%dT%H:%M:%f','now')";
  let installed = null;

  // ------------------------------------------------------------------ 나 (기기마다 고유 id)
  function sheetC(build) { let c = null; c = sheet((b) => build(b, () => c && c())); return c; }        // sheet() + 닫기 함수
  function me() {
    let id = ""; try { id = localStorage.getItem("fxAuthor") || ""; } catch (e) { /* ignore */ }
    if (!id) { id = "a" + uid().slice(0, 10); try { localStorage.setItem("fxAuthor", id); } catch (e) { /* ignore */ } }
    return id;
  }
  function isPhone() { return Math.min(screen.width, screen.height) < 600; }
  function devName() { let v = ""; try { v = localStorage.getItem("fxDev") || ""; } catch (e) { /* ignore */ } return v || (isPhone() ? "휴대폰" : "탭"); }
  function who() { return `${inspector() || "이름 없음"} · ${devName()}`; }
  function stamp(o) { if (!o) return o; o.author = me(); o.author_name = who(); o.created_at = nowIso(); return o; }

  // ------------------------------------------------------------------ 표 · 트리거
  function qOn(db, sql, p = []) { const st = db.prepare(sql); st.bind(p); const out = []; while (st.step()) out.push(st.getAsObject()); st.free(); return out; }
  function has(db, tb) { return qOn(db, "SELECT name FROM sqlite_master WHERE type='table' AND name=?", [tb]).length > 0; }
  function ensure() {
    if (!S.db) return;
    if (installed === S.db) return;
    run("CREATE TABLE IF NOT EXISTS fx_log (kind TEXT, uid TEXT, t TEXT, recv INTEGER DEFAULT 0, PRIMARY KEY (kind, uid))");   // recv=1 = 받아서 합친 것 (내가 고치면 0)
    run("CREATE TABLE IF NOT EXISTS fx_phdel (uid TEXT PRIMARY KEY, t TEXT)");
    run("CREATE TABLE IF NOT EXISTS fx_kv (k TEXT PRIMARY KEY, v TEXT)");
    run("CREATE TABLE IF NOT EXISTS sheet_uid (sheet_id INTEGER PRIMARY KEY, suid TEXT)");
    const L = (kind, col) => `INSERT OR REPLACE INTO fx_log (kind, uid, t) VALUES ('${kind}', ${col}, ${T_NOW})`;
    const trg = [
      ["fx_rec_i", "AFTER INSERT ON surveys", L("rec", "NEW.uid")], ["fx_rec_u", "AFTER UPDATE ON surveys", L("rec", "NEW.uid")],
      ["fx_sk_i", "AFTER INSERT ON sketches", L("sk", "NEW.uid")], ["fx_sk_u", "AFTER UPDATE ON sketches", L("sk", "NEW.uid")],
      ["fx_ph_i", "AFTER INSERT ON photos", L("ph", "NEW.uid") + "; DELETE FROM fx_phdel WHERE uid=NEW.uid"],
      ["fx_ph_u", "AFTER UPDATE OF name, survey_uid ON photos", L("ph", "NEW.uid")],
      ["fx_ph_d", "AFTER DELETE ON photos", `INSERT OR REPLACE INTO fx_phdel (uid, t) VALUES (OLD.uid, ${T_NOW}); DELETE FROM fx_log WHERE kind='ph' AND uid=OLD.uid`],
      ["fx_sh_i", "AFTER INSERT ON sheets", L("sheet", "NEW.id")], ["fx_sh_u", "AFTER UPDATE ON sheets", L("sheet", "NEW.id")],
      ["fx_sx_i", "AFTER INSERT ON sheet_ext", L("sheet", "NEW.sheet_id")], ["fx_sx_u", "AFTER UPDATE ON sheet_ext", L("sheet", "NEW.sheet_id")],
    ];
    for (const [n, on, body] of trg) { try { run(`CREATE TRIGGER IF NOT EXISTS ${n} ${on} BEGIN ${body}; END`); } catch (e) { console.warn("fx trigger", n, e); } }
    installed = S.db;
  }
  const getK = (k) => { try { const r = q("SELECT v FROM fx_kv WHERE k=?", [k])[0]; return r ? r.v : ""; } catch (e) { return ""; } };
  const setK = (k, v) => { run("INSERT OR REPLACE INTO fx_kv (k, v) VALUES (?,?)", [k, String(v)]); persistSoon(); };
  const nowT = () => q(`SELECT ${T_NOW} AS t`)[0].t;
  function onOpen() { installed = null; ensure(); }

  // 도면 열쇠: 협업/새 도면 = suid, PC에서 온 도면 = base:번호:이름 (같은 조사 파일에서 시작한 기기끼리 같음)
  function sheetKey(db, sid) {
    try { const r = qOn(db, "SELECT suid FROM sheet_uid WHERE sheet_id=?", [sid])[0]; if (r && r.suid) return r.suid; } catch (e) { /* 표 없음 */ }
    try { const r = qOn(db, "SELECT suid FROM sheet_ext WHERE sheet_id=?", [sid])[0]; if (r && r.suid) return r.suid; } catch (e) { /* 표 없음 */ }
    const s = qOn(db, "SELECT name FROM sheets WHERE id=?", [sid])[0];
    return `base:${sid}:${s ? s.name : ""}`;
  }
  // (v2.94) 도면 모양(축척 · 원점 · 크기 · 그림 위치)을 마지막으로 바꾼 때 — 받은 쪽이 더 새것이면 덮어씀
  function sheetT(db, sid) { try { const r = qOn(db, "SELECT t FROM fx_log WHERE kind='sheet' AND uid=?", [String(sid)])[0]; return r ? r.t : ""; } catch (e) { return ""; } }
  const turnOf = (origin) => { try { return +(JSON.parse(origin || "{}").turn) || 0; } catch (e) { return 0; } };
  const GEOM_COLS = ["origin", "extents", "members", "background", "grid"];
  function sheetRow(db, sid) { const r = qOn(db, "SELECT * FROM sheets WHERE id=?", [sid])[0]; return r || null; }
  function extRow(db, sid) { try { return qOn(db, "SELECT sheet_id, suid, kind, mime, iw, ih, rect, image IS NOT NULL AS has_img FROM sheet_ext WHERE sheet_id=?", [sid])[0] || null; } catch (e) { return null; } }

  // ------------------------------------------------------------------ 보낼 것 모으기
  function collect(full, relay, sinceAt) {
    ensure();
    const since = full ? "" : sinceAt != null ? sinceAt : getK("sent");
    const until = nowT();
    const logged = (kind) => new Set(q(`SELECT uid FROM fx_log WHERE kind=? AND t>?${relay ? "" : " AND recv=0"}`, [kind, since || ""]).map((r) => r.uid));
    const recs = full ? q("SELECT uid, sheet_id, updated, deleted FROM surveys") : (() => { const L = logged("rec"); return q("SELECT uid, sheet_id, updated, deleted FROM surveys").filter((r) => L.has(r.uid)); })();
    const sks = full ? q("SELECT uid, sheet_id, updated, deleted FROM sketches") : (() => { const L = logged("sk"); return q("SELECT uid, sheet_id, updated, deleted FROM sketches").filter((r) => L.has(r.uid)); })();
    const live = new Set(q("SELECT uid FROM surveys WHERE deleted=0").map((r) => r.uid));
    const phs = full ? q("SELECT uid, survey_uid, LENGTH(data) AS n FROM photos").filter((p) => live.has(p.survey_uid))
      : (() => { const L = logged("ph"); return q("SELECT uid, survey_uid, LENGTH(data) AS n FROM photos").filter((p) => L.has(p.uid)); })();
    const dels = full ? q("SELECT uid, t FROM fx_phdel") : q("SELECT uid, t FROM fx_phdel WHERE t>?", [since || ""]);      // 지운 사진 표시는 늘 (작음)
    // 도면 통째로 = 조사 파일을 연 뒤 새로 만들거나 바뀐 도면만 (처음 조사 파일에 있던 도면은 모두 가지고 있음)
    const shChanged = full ? new Set(q("SELECT DISTINCT uid FROM fx_log WHERE kind='sheet'").map((r) => +r.uid)) : new Set([...logged("sheet")].map(Number));
    let origN = 0, origB = 0;
    try { for (const p of phs) { const o = q("SELECT size FROM orig WHERE uid=?", [p.uid])[0]; if (o) { origN++; origB += o.size || 0; } } } catch (e) { /* 표 없음 */ }
    const phB = phs.reduce((a, p) => a + (p.n || 0), 0);
    return { since, until, full, relay, recs, sks, phs, dels, shChanged, origN, origB, phB };
  }
  function countTxt(c) {
    const nr = c.recs.length, ns = c.sks.length, np = c.phs.length;
    return `기록 ${nr} · 스케치 ${ns} · 사진 ${np}장${c.dels.length ? ` · 지운 사진 ${c.dels.length}` : ""}${c.shChanged.size ? ` · 도면 ${c.shChanged.size}` : ""}`;
  }
  const mb = (b) => (b / 1048576).toFixed(b > 10485760 ? 0 : 1) + "MB";

  async function readOrig(o) {
    const fs = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.Filesystem;
    if (!fs || !o) return null;
    try { const r = await fs.readFile({ path: o.path, directory: o.dir || "DOCUMENTS" }); const s = atob(r.data); const u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u; }
    catch (e) { console.warn("원본 읽기 실패", o.path, e); return null; }
  }

  async function build(full, withOrig, bz, relay, sinceAt) {
    await (withOrig ? PHQ.flushOrig() : PHQ.flush());        // (v2.109) 뒤에서 하던 사진을 마치고
    const c = collect(full, relay, sinceAt);
    await loadSQL();
    const D = new S.SQL.Database();
    D.run("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)");
    D.run("CREATE TABLE items (kind TEXT, uid TEXT, data TEXT)");
    D.run("CREATE TABLE blobs (id TEXT PRIMARY KEY, data BLOB)");
    const put = (kind, id, o) => D.run("INSERT INTO items (kind, uid, data) VALUES (?,?,?)", [kind, String(id), JSON.stringify(o)]);
    const blob = (id, bytes) => D.run("INSERT OR REPLACE INTO blobs (id, data) VALUES (?,?)", [id, bytes]);
    // 도면: 기록·스케치가 놓인 도면은 열쇠만, 새로 만들거나 바뀐 도면은 통째로 (그림 포함)
    const sids = new Set([...c.recs.map((r) => r.sheet_id), ...c.sks.map((r) => r.sheet_id), ...c.shChanged]);
    for (const sid of sids) {
      const row = sheetRow(S.db, sid); if (!row) continue;
      const d = { key: sheetKey(S.db, sid), id: sid, name: row.name, seq: row.seq };
      if (c.shChanged.has(sid)) {
        d.row = row; d.t = sheetT(S.db, sid); const ex = extRow(S.db, sid);
        if (ex) { d.ext = { suid: ex.suid, kind: ex.kind, mime: ex.mime, iw: ex.iw, ih: ex.ih, rect: ex.rect };
          if (ex.has_img) { const im = q("SELECT image FROM sheet_ext WHERE sheet_id=?", [sid])[0]; if (im && im.image) { blob("sx:" + sid, im.image); d.ext.img = "sx:" + sid; } } }
        try { const pr = q("SELECT page, fid, data FROM sheet_pdf WHERE sheet_id=?", [sid])[0];        // PDF 도면 원본 (확대하면 선명하게)
          if (pr) { d.pdf = { page: pr.page, fid: pr.fid || "" };
            try { d.pdf.marks = (q("SELECT data FROM sheet_marks WHERE sheet_id=?", [sid])[0] || {}).data || null; } catch (e) { /* 표 없음 */ }      // (v2.130) 회색 손상 번호 자리
            if (pr.data) { blob("pd:" + sid, pr.data); d.pdf.blob = "pd:" + sid; }
            else if (pr.fid) { const src = q("SELECT name, data FROM pdf_src WHERE fid=?", [pr.fid])[0]; if (src && src.data) { blob("pf:" + pr.fid, src.data); d.pdf.src = "pf:" + pr.fid; d.pdf.name = src.name || ""; } } } } catch (e) { /* 표 없음 */ }
      }
      put("sheet", sid, d);
    }
    const keyOf = new Map([...sids].map((sid) => [sid, sheetKey(S.db, sid)]));
    for (const r of c.recs) { const x = q("SELECT uid, sheet_id, updated, deleted, rec FROM surveys WHERE uid=?", [r.uid])[0];
      put("rec", r.uid, { uid: x.uid, skey: keyOf.get(x.sheet_id), updated: x.updated, deleted: x.deleted, rec: x.rec }); }
    for (const r of c.sks) { const x = q("SELECT uid, sheet_id, updated, deleted, data FROM sketches WHERE uid=?", [r.uid])[0];
      put("sk", r.uid, { uid: x.uid, skey: keyOf.get(x.sheet_id), updated: x.updated, deleted: x.deleted, data: x.data }); }
    let k = 0;
    for (const p of c.phs) {
      const x = q("SELECT uid, survey_uid, name, mime, data, created FROM photos WHERE uid=?", [p.uid])[0]; if (!x || !x.data) continue;
      const d = { uid: x.uid, survey_uid: x.survey_uid, name: x.name, mime: x.mime, created: x.created };
      blob("ph:" + x.uid, x.data);
      if (withOrig) {
        let o = null; try { o = q("SELECT path, dir FROM orig WHERE uid=?", [x.uid])[0]; } catch (e) { o = null; }
        if (o) { if (bz) bz.set("보낼 파일 만드는 중…", `원본 사진 ${++k}장`); const ob = await readOrig(o);
          if (ob) { blob("og:" + x.uid, ob); d.orig = "og:" + x.uid; d.orig_rel = o.path.replace(/^StrCAD\/사진\/[^/]+\//, ""); } }
      }
      put("ph", x.uid, d);
    }
    for (const t of c.dels) put("phdel", t.uid, t);
    const metaOut = { format: FMT, ver: "1", project: S.meta.project || "", from_id: me(), from_name: who(), created: nowIso(), since: c.since, until: c.until, full: full ? "1" : "",
      purposes: S.meta.purposes || "", crack_types: S.meta.crack_types || "", crack_kinds: S.meta.crack_kinds || "", sheet_cats_m: S.meta.sheet_cats_m || "" };
    for (const [kk, v] of Object.entries(metaOut)) D.run("INSERT INTO meta (key, value) VALUES (?,?)", [kk, String(v)]);
    const bytes = D.export(); D.close();
    return { bytes, c };
  }
  function fileName() {
    const d = new Date(), p = (n) => String(n).padStart(2, "0");
    const nm = (inspector() || "현장").replace(/[\\/:*?"<>|\s]/g, "_");
    return `${(S.meta.project || "현장조사").replace(/[\\/:*?"<>|\s]/g, "_")}_${nm}_${devName()}_${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}.strsx`;
  }

  async function send(full, withOrig, relay) {
    if (!S.db) return;
    if (S.edit && !guardEdit()) return;
    if (withOrig) { const c0 = collect(full, relay); if (c0.origB > 150 * 1048576 && !confirm(`원본 사진이 ${mb(c0.origB)} 입니다. 휴대폰 메모리가 부족하면 멈출 수 있습니다.\n그래도 원본까지 보낼까요? (취소 = 원본 빼고 보냄)`)) withOrig = false; }
    try {
      const { bytes, c } = await withBusy("보낼 파일 만드는 중…", (bz) => build(full, withOrig, bz, relay));
      if (!c.recs.length && !c.sks.length && !c.phs.length && !c.dels.length && !c.shChanged.size) { toast("보낼 것이 없습니다 — 지난번 보낸 뒤 바뀐 것 없음", 2600); return; }
      const fname = fileName();
      if (NATIVE) await nativeShare(bytes, fname, "현장 공유 — 퀵쉐어로 팀원에게");
      else {
        const file = new File([bytes], fname, { type: "application/octet-stream" });
        let done = false;
        if (navigator.canShare && navigator.canShare({ files: [file] })) { try { await navigator.share({ files: [file], title: fname }); done = true; } catch (e) { if (e.name === "AbortError") return; } }
        if (!done) { const a = el("a", { href: URL.createObjectURL(file), download: fname }); document.body.append(a); a.click(); a.remove(); }
      }
      setK("sent", c.until);
      hist({ t: nowIso(), dir: "보냄", txt: countTxt(c) + (full ? " (전부)" : "") });
      toast(`보냄 — ${countTxt(c)}`, 3000);
    } catch (e) { alert("보내기 실패: " + (e.message || e)); }
  }
  function hist(e) { let h = []; try { h = JSON.parse(getK("hist") || "[]"); } catch (x) { h = []; } h.unshift(e); setK("hist", JSON.stringify(h.slice(0, 12))); }

  // ------------------------------------------------------------------ 받은 파일 읽기
  function parse(bytes, fname) {
    const db = new S.SQL.Database(new Uint8Array(bytes));
    let meta = {}; try { meta = Object.fromEntries(db.exec("SELECT key, value FROM meta")[0].values); } catch (e) { meta = {}; }
    const getBlob = (id) => { if (!id) return null; const r = qOn(db, "SELECT data FROM blobs WHERE id=?", [id])[0]; return r ? r.data : null; };
    const pkg = { meta, fname, sheets: [], recs: [], sketches: [], photos: [], phdel: [], close: () => db.close() };
    if (meta.format === FMT) {
      for (const it of qOn(db, "SELECT kind, data FROM items")) {
        const d = JSON.parse(it.data);
        if (it.kind === "sheet") { if (d.ext && d.ext.img) { const id = d.ext.img; d.ext.image = () => getBlob(id); }
          if (d.pdf) { const b1 = d.pdf.blob, b2 = d.pdf.src; d.pdf.data = b1 ? () => getBlob(b1) : null; d.pdf.srcData = b2 ? () => getBlob(b2) : null; }
          pkg.sheets.push(d); }
        else if (it.kind === "rec") pkg.recs.push(d);
        else if (it.kind === "sk") pkg.sketches.push(d);
        else if (it.kind === "ph") { const id = d.uid, oid = d.orig; d.data = () => getBlob("ph:" + id); d.origData = oid ? () => getBlob(oid) : null; pkg.photos.push(d); }
        else if (it.kind === "phdel") pkg.phdel.push(d);
      }
      return pkg;
    }
    if (meta.format === FORMAT) {                       // 팀원의 조사 파일(.strsv) 전체를 합치기
      meta.from_name = meta.from_name || (fname || "").replace(/\.strsv$/, "");
      const keyOf = new Map();
      for (const s of qOn(db, "SELECT * FROM sheets")) {
        const key = sheetKey(db, s.id); keyOf.set(s.id, key);
        const d = { key, id: s.id, name: s.name, seq: s.seq, row: s, t: sheetT(db, s.id) };
        let ex = null; try { ex = qOn(db, "SELECT sheet_id, suid, kind, mime, iw, ih, rect FROM sheet_ext WHERE sheet_id=?", [s.id])[0]; } catch (e) { ex = null; }
        if (ex) { const sid = s.id; d.ext = { suid: ex.suid, kind: ex.kind, mime: ex.mime, iw: ex.iw, ih: ex.ih, rect: ex.rect, image: () => { const r = qOn(db, "SELECT image FROM sheet_ext WHERE sheet_id=?", [sid])[0]; return r ? r.image : null; } }; }
        if (has(db, "sheet_pdf")) { try { const sid = s.id, pr = qOn(db, "SELECT * FROM sheet_pdf WHERE sheet_id=?", [sid])[0], fid = (pr && pr.fid) || "";      // (v2.108) PDF 도면 원본도 같이
          if (pr) { const src = fid && has(db, "pdf_src") ? qOn(db, "SELECT name FROM pdf_src WHERE fid=?", [fid])[0] : null;
            d.pdf = { page: pr.page, fid, name: (src && src.name) || "", marks: has(db, "sheet_marks") ? (qOn(db, "SELECT data FROM sheet_marks WHERE sheet_id=?", [sid])[0] || {}).data || null : null, data: pr.data ? () => (qOn(db, "SELECT data FROM sheet_pdf WHERE sheet_id=?", [sid])[0] || {}).data : null,
              srcData: src ? () => (qOn(db, "SELECT data FROM pdf_src WHERE fid=?", [fid])[0] || {}).data : null }; } } catch (e) { console.warn("PDF 원본 읽기", e); } }
        pkg.sheets.push(d);
      }
      for (const r of qOn(db, "SELECT uid, sheet_id, updated, deleted, rec FROM surveys")) pkg.recs.push({ uid: r.uid, skey: keyOf.get(r.sheet_id), updated: r.updated, deleted: r.deleted, rec: r.rec });
      if (has(db, "sketches")) for (const r of qOn(db, "SELECT uid, sheet_id, updated, deleted, data FROM sketches")) pkg.sketches.push({ uid: r.uid, skey: keyOf.get(r.sheet_id), updated: r.updated, deleted: r.deleted, data: r.data });
      for (const p of qOn(db, "SELECT uid, survey_uid, name, mime, created FROM photos")) { const id = p.uid; p.data = () => (qOn(db, "SELECT data FROM photos WHERE uid=?", [id])[0] || {}).data; pkg.photos.push(p); }
      if (has(db, "fx_phdel")) pkg.phdel = qOn(db, "SELECT uid, t FROM fx_phdel");
      return pkg;
    }
    db.close();
    throw new Error(`${fname || "파일"}: StrCAD 현장 공유 파일(.strsx)이나 조사 파일(.strsv)이 아닙니다.`);
  }

  // ------------------------------------------------------------------ 합치기
  const pad2 = (n) => String(n).padStart(2, "0"), pad3 = (n) => String(n).padStart(3, "0");
  const reEsc = (s) => String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function authorKey(r) { return r.author || "legacy:" + (r.inspector || r.owner || ""); }
  function authorName(r) { return r.author_name || r.inspector || ""; }
  function createdOf(r) { return r.created_at || (r.date ? r.date + "T00:00:00" : "") || r.updated || "9999"; }

  // 받은 쪽이 더 나중인가: 고친 시각(초) → 같으면 삭제가 이김 → 그래도 같으면 내용 글자 순 (양쪽 기기가 같은 결과)
  function newer(tIn, tLoc, dIn, dLoc, bodyIn, bodyLoc) {
    const a = String(tIn || ""), b = String(tLoc || "");
    if (a !== b) return a > b;
    if (dIn !== dLoc) return dIn;
    return String(bodyIn || "") > String(bodyLoc || "");
  }
  function unionPhotos(win, lose, tomb) {
    let added = false;
    win.photos = (win.photos || []).filter((x) => !tomb.has(x));
    for (const x of lose.photos || []) if (!tomb.has(x) && !win.photos.includes(x)) { win.photos.push(x); added = true; }
    const le = ((lose.fields || {}).eq) || {};
    for (const c of Object.keys(le)) {
      const lph = (le[c].ph || []).filter((x) => !tomb.has(x)); if (!lph.length) continue;
      win.fields = win.fields || {}; win.fields.eq = win.fields.eq || {};
      const w = win.fields.eq[c] = win.fields.eq[c] || { no: le[c].no };
      w.ph = (w.ph || []).filter((x) => !tomb.has(x));
      for (const x of lph) if (!w.ph.includes(x)) { w.ph.push(x); added = true; }
    }
    return added;
  }
  function dropTombFrom(r, tomb) {
    let ch = false;
    const f = (a) => { const b = (a || []).filter((x) => !tomb.has(x)); if (b.length !== (a || []).length) ch = true; return b; };
    if (r.photos) r.photos = f(r.photos);
    const eq = ((r.fields || {}).eq) || {};
    for (const c of Object.keys(eq)) if (eq[c].ph) eq[c].ph = f(eq[c].ph);
    return ch;
  }

  async function renameOrig(phUid, newName) {
    let o = null; try { o = q("SELECT path, dir FROM orig WHERE uid=?", [phUid])[0]; } catch (e) { o = null; }
    if (!o || !NATIVE) return;
    const dir = o.path.replace(/[^/]*$/, ""), ext = (o.path.match(/\.[^./]+$/) || [".jpg"])[0];
    const to = dir + newName.replace(/\.[^.]+$/, "") + ext;
    if (to === o.path) return;
    try { await window.Capacitor.Plugins.Filesystem.rename({ from: o.path, to, directory: o.dir, toDirectory: o.dir }); run("UPDATE orig SET path=? WHERE uid=?", [to, phUid]); }
    catch (e) { console.warn("원본 이름 변경 실패", e); }
  }
  function freeName(name, selfUid) {                 // 같은 이름이 있으면 _02, _03 …
    const ck = /^((?:.*_)?No\.[^-_.]+)(?:-\d+)?(\.[A-Za-z0-9]+)$/.exec(name);                 // (v2.105) 균열 사진 No.01 → No.01-02 …
    if (ck) for (let k = 2; k < 999; k++) { const nm = `${ck[1]}-${pad2(k)}${ck[2]}`; if (!q("SELECT 1 FROM photos WHERE name=? AND uid<>?", [nm, selfUid || ""]).length) return nm; }
    const ext = (name.match(/\.[^.]+$/) || [""])[0], base = name.slice(0, name.length - ext.length).replace(/_\d{2}$/, "");
    for (let k = 2; k < 999; k++) { const nm = `${base}_${pad2(k)}${ext}`; if (!q("SELECT 1 FROM photos WHERE name=? AND uid<>?", [nm, selfUid || ""]).length) return nm; }
    return name;
  }
  async function renamePhoto(phUid, newName) {
    const cur = q("SELECT name FROM photos WHERE uid=?", [phUid])[0]; if (!cur || cur.name === newName) return;
    run("UPDATE photos SET name=? WHERE uid=?", [newName, phUid]);
    await renameOrig(phUid, newName);
  }
  // 사진 이름 겹침 정리: 같은 이름이면 먼저 찍은 사진(만든 시각 → uid 순)이 그 이름, 나머지는 다음 순번 — 같은 사진을 가진 기기끼리 같은 결과
  async function dedupeNames() {
    const out = [];
    for (const d of q("SELECT name FROM photos GROUP BY name HAVING COUNT(*) > 1")) {
      const L = q("SELECT uid, created FROM photos WHERE name=? ORDER BY created, uid", [d.name]);
      for (const p of L.slice(1)) { const nn = freeName(d.name, p.uid); run("UPDATE photos SET name=? WHERE uid=?", [nn, p.uid]); await renameOrig(p.uid, nn); out.push([d.name, nn]); }
    }
    return out;
  }
  // 번호가 바뀐 기록의 사진 이름: No.08-01 → No.12-01 (예전 NO.8_CR_… → NO.12_CR_…) · 장비조사_DS-03 → DS-05 · …_002_전경_01 → …_004_전경_01
  async function renamePhotosFor(r, changes) {
    const ids = new Set(r.photos || []); const eq = ((r.fields || {}).eq) || {};
    for (const c of Object.keys(eq)) for (const x of eq[c].ph || []) ids.add(x);
    for (const id of ids) {
      const p = q("SELECT name FROM photos WHERE uid=?", [id])[0]; if (!p) continue;
      let nm = p.name;
      for (const ch of changes) {
        if (ch.kind === "label") nm = nm.replace(new RegExp("^NO\\." + reEsc(ch.old) + "_"), `NO.${ch.nw}_`).replace(new RegExp("(^|_)" + reEsc(crackStem(ch.old)) + "(?=[-_.])"), (_, a) => a + crackStem(ch.nw));
        else if (ch.kind === "eq") nm = nm.replace(new RegExp("_(" + [...new Set([ch.mark || ch.code, ch.code, ...(ch.code === "DS" ? ["RC-DS", "S-DS", "SRC-DS"] : [])])].map(reEsc).join("|") + ")-" + reEsc(eqNoTxt(ch.old)) + "(?=[_.]|$)"), (_, c) => `_${ch.code === "DS" ? "DS" : c}-${eqNoTxt(ch.nw)}`);
        else if (ch.kind === "no") nm = nm.replace(new RegExp("_" + pad3(ch.old) + "_" + reEsc(purposeCode(r.purpose)) + "_"), `_${pad3(ch.nw)}_${purposeCode(r.purpose)}_`);
      }
      if (nm !== p.name) await renamePhoto(id, nm);
    }
  }

  // (v2.102) 부재검측 사진 이름을 지금 구조 · 번호로: 장비조사_RC-DS-01 → 장비조사_DS-01 (v2.111 부터 구조 글자 없음). r = 저장하기 직전의 기록
  function renameDs(r) {
    const eq = ((r.fields || {}).eq) || {}, e = eq.DS; if (!e || !e.no) return;
    const to = `_DS-${namePart(eqNoTxt(e.no))}`;
    for (const id of e.ph || []) {
      const p = q("SELECT name FROM photos WHERE uid=?", [id])[0]; if (!p) continue;
      let nm = p.name.replace(/_(?:(?:RC|S|SRC)-)?DS-[^_.]+(?=[_.]|$)/, to); if (nm === p.name) continue;
      if (q("SELECT 1 FROM photos WHERE name=? AND uid<>?", [nm, id]).length) nm = freeName(nm, id);
      for (const n of Array.isArray(r.notes) ? r.notes : []) if (n.t === "photo") { if (n.ph === id) n.pn = nm; if (n.sk === id) n.sn = nm; }
      renamePhoto(id, nm).catch((x) => console.warn("사진 이름 변경 실패", x));
    }
  }

  // 번호 겹침: 같은 번호를 서로 다른 사람(기기)이 만들었으면 먼저 만든 쪽이 그 번호, 나중 쪽은 다음 번호로
  async function renumber(touched) {
    const grp = numGroups(), rows = q("SELECT uid, sheet_id, rec FROM surveys WHERE deleted=0").map((x) => { const r = JSON.parse(x.rec); r._sid = x.sheet_id; r._g = grp.get(x.sheet_id) ?? x.sheet_id; return r; });      // _g = 번호를 같이 쓰는 묶음 (평면도 + 전개도)
    const isPrev = (r) => !!(window.PV && PV.isPrev && PV.isPrev(r));
    const changed = new Map(), out = [];
    const note = (r, ch) => { if (!changed.has(r.uid)) changed.set(r.uid, { r, ch: [] }); changed.get(r.uid).ch.push(ch); };
    const resolve = (buckets, onLoser) => {        // buckets: Map(key → Map(author → [recs]))
      for (const [key, byA] of buckets) {
        if (byA.size < 2) continue;
        const all = [...byA.values()].flat(); if (!all.some((r) => touched.has(r.uid))) continue;
        const groups = [...byA.entries()].map(([a, L]) => ({ a, L, t: L.map(createdOf).sort()[0] })).sort((x, y) => (x.t < y.t ? -1 : x.t > y.t ? 1 : x.a < y.a ? -1 : 1));
        for (const g of groups.slice(1)) onLoser(key, g.L);
      }
    };
    const shName = (sid) => { const sh = (S.sheets || []).find((s) => s.id === sid); return sh ? ` (${sh.name})` : ""; };
    // ① 균열번호 (v2.113: 도면마다 1번부터)
    const crack = rows.filter((r) => (S.purposes[r.purpose] || {}).crack && !isPrev(r) && /^\d+$/.test(String(r.label || "")));
    const cb = new Map();
    for (const r of crack) { const k = `${r._g}|${+r.label}`; if (!cb.has(k)) cb.set(k, new Map()); const m = cb.get(k), a = authorKey(r); if (!m.has(a)) m.set(a, []); m.get(a).push(r); }
    const cmax = new Map(); for (const r of rows.filter((r) => (S.purposes[r.purpose] || {}).crack && /^\d+$/.test(String(r.label || ""))))      // (v2.131) 전차번호 그대로인 기록의 번호도 피함
       cmax.set(r._g, Math.max(cmax.get(r._g) || 0, +r.label));
    resolve(cb, (key, L) => { const sid = L[0]._g, old = key.split("|")[1], nw = cmax.get(sid) + 1; cmax.set(sid, nw);
      for (const r of L) { r.label = String(nw); if (!r.no || +r.no === +old) r.no = nw; note(r, { kind: "label", old: String(old), nw: String(nw) }); }
      out.push({ t: `균열 ${old} → ${nw}${shName(sid)}`, who: authorName(L[0]) }); });
    // ② 장비조사 번호 (시험마다 · 도면마다)
    for (const t of EQUIP_TYPES) {
      const b = new Map(), mk = eqMark(t), mxs = new Map(), up = (sid, n) => mxs.set(sid, Math.max(mxs.get(sid) || 0, n));
      for (const r of rows) { const eq = ((r.fields || {}).eq) || {}, e = eq[t.c]; if (t.c === "DS") for (const x of String((eq.SDS || {}).no || "").split(/[,\s]+/)) up(r._g, parseInt(x) || 0);
        if (!e || !e.no) continue;
        for (const x of String(e.no).split(/[,\s]+/)) { const n = parseInt(x); if (!(n > 0)) continue; up(r._g, n);
          const k = `${r._g}|${n}`; if (!b.has(k)) b.set(k, new Map()); const m = b.get(k), a = authorKey(r); if (!m.has(a)) m.set(a, []); if (!m.get(a).includes(r)) m.get(a).push(r); } }
      resolve(b, (key, L) => { const sid = L[0]._g, old = +key.split("|")[1], nw = mxs.get(sid) + 1; mxs.set(sid, nw);
        for (const r of L) { const e = r.fields.eq[t.c]; e.no = String(e.no).split(/[,\s]+/).filter(Boolean).map((x) => (parseInt(x) === +old ? String(nw) : x)).join(",");
          note(r, { kind: "eq", code: t.c, mark: mk, old, nw }); }
        out.push({ t: `${mk}-${eqNoTxt(old)} → ${mk}-${eqNoTxt(nw)}${shName(sid)}`, who: authorName(L[0]) }); });
    }
    // ③ 그 밖의 검측 번호 (도면마다 · 조사마다)
    const ob = new Map(), omax = new Map();
    for (const r of rows) {
      if ((S.purposes[r.purpose] || {}).crack || isPrev(r) || !(+r.no > 0)) continue;
      const g = `${r._g}|${noGroup(r.purpose)}`, k = `${g}|${+r.no}`;
      omax.set(g, Math.max(omax.get(g) || 0, +r.no));
      if (!ob.has(k)) ob.set(k, new Map()); const m = ob.get(k), a = authorKey(r); if (!m.has(a)) m.set(a, []); m.get(a).push(r);
    }
    resolve(ob, (k, L) => { const g = k.split("|").slice(0, 2).join("|"), old = +k.split("|")[2], nw = (omax.get(g) || 0) + 1; omax.set(g, nw);
      for (const r of L) { r.no = nw; note(r, { kind: "no", old, nw }); }
      out.push({ t: `${L[0].purpose} ${old} → ${nw}${shName(L[0]._g)}`, who: authorName(L[0]) }); });
    // 쓰기 + 사진 이름
    for (const { r, ch } of changed.values()) {
      const sid = r._sid, g = r._g; delete r._sid; delete r._g; r.updated = nowIso();
      run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(r), r.updated, r.uid]);
      await renamePhotosFor(r, ch);
      r._sid = sid; r._g = g;
    }
    return out;
  }

  function mergeMeta(meta) {
    let ch = false;
    mergeSheetCats(meta.sheet_cats_m);                 // (v2.113) 추가한 도면 분류
    try { const P = JSON.parse(meta.purposes || "{}"); for (const k of Object.keys(P)) if (!S.purposes[k]) { S.purposes[k] = P[k]; ch = true; }
      if (ch) { saveMeta("purposes", JSON.stringify(S.purposes)); buildPurposeSeg(); buildFilters(); } } catch (e) { /* ignore */ }
    try { const a = JSON.parse(meta.crack_types || "[]"), cur = customTypes(); let c2 = false;
      for (const t of a) if (t && t.k && !cur.some((x) => x.k === t.k)) { cur.push(t); c2 = true; } if (c2) setCustomTypes(cur); } catch (e) { /* ignore */ }
    try { const a = JSON.parse(meta.crack_kinds || "[]"), cur = crackKinds(); const nw = [...new Set([...cur, ...a])]; if (nw.length !== cur.length) setCrackKinds(nw); } catch (e) { /* ignore */ }
  }

  async function merge(pkg, bz) {
    ensure();
    const t0 = nowT();
    const rep = { from: pkg.meta.from_name || pkg.meta.project || pkg.fname || "", t: pkg.meta.created || "", recNew: 0, recUpd: 0, recDel: 0, sk: 0, ph: 0, phDel: 0, sheetsNew: 0, missing: 0, renum: [] };
    mergeMeta(pkg.meta);
    // 1) 도면
    const mine = new Map(); for (const s of q("SELECT id FROM sheets")) mine.set(sheetKey(S.db, s.id), s.id);
    const smap = new Map(); let sheetsChanged = false;
    const cols = q("PRAGMA table_info(sheets)").map((c) => c.name);
    for (const s of pkg.sheets) {
      let sid = mine.get(s.key);
      if (sid == null) { const cand = q("SELECT id FROM sheets WHERE name=?", [s.name]); if (cand.length === 1) sid = cand[0].id; }
      if (sid == null && s.row) {
        sid = (q("SELECT MAX(id) AS m FROM sheets")[0].m || 0) + 1;
        const cs = cols.filter((c) => c !== "id" && c in s.row);
        run(`INSERT INTO sheets (id, ${cs.join(", ")}) VALUES (?, ${cs.map(() => "?").join(", ")})`, [sid, ...cs.map((c) => s.row[c])]);
        run("INSERT OR REPLACE INTO sheet_uid (sheet_id, suid) VALUES (?,?)", [sid, s.key]);
        if (s.ext) { const img = s.ext.image ? s.ext.image() : null;
          run("INSERT OR REPLACE INTO sheet_ext (sheet_id, suid, kind, image, mime, iw, ih, rect) VALUES (?,?,?,?,?,?,?,?)", [sid, s.ext.suid || s.key, s.ext.kind, img, s.ext.mime, s.ext.iw, s.ext.ih, s.ext.rect]); }
        if (s.pdf) { try {
          run("CREATE TABLE IF NOT EXISTS sheet_pdf (sheet_id INTEGER PRIMARY KEY, page INTEGER, data BLOB, fid TEXT)"); run("CREATE TABLE IF NOT EXISTS pdf_src (fid TEXT PRIMARY KEY, name TEXT, data BLOB)");
          if (s.pdf.fid && s.pdf.srcData && !q("SELECT 1 FROM pdf_src WHERE fid=?", [s.pdf.fid]).length) { const d = s.pdf.srcData(); if (d) run("INSERT INTO pdf_src (fid, name, data) VALUES (?,?,?)", [s.pdf.fid, s.pdf.name || "", d]); }
          run("INSERT OR REPLACE INTO sheet_pdf (sheet_id, page, data, fid) VALUES (?,?,?,?)", [sid, s.pdf.page || 0, s.pdf.data ? s.pdf.data() : null, s.pdf.fid || null]);
          if (s.pdf.marks) run("INSERT OR REPLACE INTO sheet_marks (sheet_id, data) VALUES (?,?)", [sid, s.pdf.marks]);
        } catch (e) { console.warn("PDF 원본 받기 실패", e); } }
        rep.sheetsNew++; sheetsChanged = true; mine.set(s.key, sid);
      } else if (sid != null) {
        if (s.ext && s.ext.image) {        // 내 도면에 그림이 없으면 채움
          try { const h = q("SELECT image IS NOT NULL AS h FROM sheet_ext WHERE sheet_id=?", [sid])[0]; if (h && !h.h) { const img = s.ext.image(); if (img) run("UPDATE sheet_ext SET image=? WHERE sheet_id=?", [img, sid]); } } catch (e) { /* ignore */ }
        }
        // (v2.94) 이미 있는 도면의 모양이 바뀜 (축척 맞추기 · 축 조정 · 원점) → 더 새것이면 그대로 받음
        //   전에는 새 도면만 받고 바뀐 도면은 무시 → 기록 · 스케치 좌표만 바뀌어 팀원 화면에서 도면이 줄어든 것처럼 보였음
        if (s.row && s.t) {
          const loc = sheetRow(S.db, sid), lt = sheetT(S.db, sid);
          const diff = loc ? GEOM_COLS.filter((c) => c in s.row && cols.includes(c) && String(s.row[c] ?? "") !== String(loc[c] ?? "")) : [];
          const exL = extRow(S.db, sid);
          const exDiff = !!(s.ext && exL && (String(s.ext.rect ?? "") !== String(exL.rect ?? "") || s.ext.iw !== exL.iw || s.ext.ih !== exL.ih));
          const turned = diff.includes("origin") && turnOf(s.row.origin) !== turnOf(loc.origin);          // (v2.111) 돌린 도면 = 그림도 같이 받음
          if ((diff.length || exDiff) && (!lt || s.t > lt)) {
            if (diff.length) run(`UPDATE sheets SET ${diff.map((c) => c + "=?").join(", ")} WHERE id=?`, [...diff.map((c) => s.row[c]), sid]);
            if (exDiff) run("UPDATE sheet_ext SET rect=?, iw=?, ih=? WHERE sheet_id=?", [s.ext.rect, s.ext.iw, s.ext.ih, sid]);
            if (turned && s.ext && s.ext.image) { const img = s.ext.image(); if (img) run("UPDATE sheet_ext SET image=?, mime=? WHERE sheet_id=?", [img, s.ext.mime, sid]); }
            sheetBgCache.delete(sid);
            run("UPDATE fx_log SET t=?, recv=1 WHERE kind='sheet' AND uid=?", [s.t, String(sid)]);   // 바꾼 때 = 보낸 쪽 시각 (다음 비교용)
            rep.sheetsUpd = (rep.sheetsUpd || 0) + 1; sheetsChanged = true;
          }
        }
      }
      if (sid != null) smap.set(s.key, sid);
    }
    // 2) 지운 사진 · 사진
    const tomb = new Set(q("SELECT uid FROM fx_phdel").map((r) => r.uid));
    for (const t of pkg.phdel) {
      if (q("SELECT 1 FROM photos WHERE uid=?", [t.uid]).length) { run("DELETE FROM photos WHERE uid=?", [t.uid]); const u = S.photoURL.get(t.uid); if (u) { URL.revokeObjectURL(u); S.photoURL.delete(t.uid); } rep.phDel++; }
      else run("INSERT OR IGNORE INTO fx_phdel (uid, t) VALUES (?,?)", [t.uid, t.t || nowT()]);
      tomb.add(t.uid);
    }
    const inRecs = new Set(pkg.recs.map((r) => r.uid)), recWon = new Set(), renameLater = [];
    let k = 0;
    for (const p of pkg.photos) {
      if (tomb.has(p.uid)) continue;
      const loc = q("SELECT name FROM photos WHERE uid=?", [p.uid])[0];
      if (loc) { if (loc.name !== p.name) renameLater.push(p); continue; }
      const data = p.data(); if (!data) continue;
      if (bz && ++k % 5 === 0) { bz.set("합치는 중…", `사진 ${k}장`); await paint(); }
      run("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,?,?)", [p.uid, p.survey_uid, p.name, p.mime || "image/jpeg", data, p.created || nowIso()]);   // 이름 겹침은 맨 끝에서 정리
      rep.ph++;
      if (p.origData && NATIVE) {
        const ob = p.origData();
        if (ob) { try { const rel = `StrCAD/사진/${safeName(S.meta.project)}/${p.orig_rel || p.name}`; const r = await saveToDevice(rel, ob);
          run("INSERT OR REPLACE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,0)", [p.uid, r.rel || rel, r.dir, ob.length]); } catch (e) { console.warn("받은 원본 저장 실패", e); } }
      }
    }
    // 3) 기록: 나중에 고친 쪽 + 사진은 합침
    const touched = new Set();
    for (const r of pkg.recs) {
      const sid = smap.get(r.skey); if (sid == null) { rep.missing++; continue; }
      const loc = q("SELECT sheet_id, updated, deleted, rec FROM surveys WHERE uid=?", [r.uid])[0];
      if (!loc) {
        const inc = JSON.parse(r.rec); dropTombFrom(inc, tomb);
        run("INSERT INTO surveys (uid, sheet_id, updated, deleted, rec) VALUES (?,?,?,?,?)", [r.uid, sid, r.updated, r.deleted ? 1 : 0, JSON.stringify(inc)]);
        if (!r.deleted) { rep.recNew++; touched.add(r.uid); } recWon.add(r.uid); continue;
      }
      if (loc.rec === r.rec && !!loc.deleted === !!r.deleted) continue;
      const inc = JSON.parse(r.rec), L = JSON.parse(loc.rec);
      const incNewer = newer(r.updated, loc.updated, !!r.deleted, !!loc.deleted, r.rec, loc.rec);
      const win = incNewer ? inc : L, lose = incNewer ? L : inc, winDel = incNewer ? !!r.deleted : !!loc.deleted;
      const added = winDel ? false : unionPhotos(win, lose, tomb);
      if (!incNewer && !added) continue;
      if (incNewer) { recWon.add(r.uid);
        if (winDel && !loc.deleted) { rep.recDel++; for (const ph of q("SELECT uid FROM photos WHERE survey_uid=?", [r.uid])) { run("DELETE FROM photos WHERE uid=?", [ph.uid]); } }
        else rep.recUpd++; }
      const upd = added ? nowIso() : r.updated; win.updated = upd;
      run("UPDATE surveys SET sheet_id=?, updated=?, deleted=?, rec=? WHERE uid=?", [incNewer ? sid : loc.sheet_id, upd, winDel ? 1 : 0, JSON.stringify(win), r.uid]);
      if (!winDel) touched.add(r.uid);
    }
    // 4) 스케치: 나중에 고친 쪽
    for (const s of pkg.sketches) {
      const sid = smap.get(s.skey); if (sid == null) { rep.missing++; continue; }
      const loc = q("SELECT updated, deleted, data FROM sketches WHERE uid=?", [s.uid])[0];
      if (loc && (loc.data === s.data && !!loc.deleted === !!s.deleted)) continue;
      if (loc && !newer(s.updated, loc.updated, !!s.deleted, !!loc.deleted, s.data, loc.data)) continue;
      run("INSERT OR REPLACE INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,?,?)", [s.uid, sid, s.updated, s.deleted ? 1 : 0, s.data]);
      rep.sk++;
    }
    // 5) 지운 사진 → 기록의 사진 목록에서도 뺌
    if (pkg.phdel.length) for (const x of q("SELECT uid, rec FROM surveys WHERE deleted=0")) {
      if (!pkg.phdel.some((t) => x.rec.includes(t.uid))) continue;
      const r = JSON.parse(x.rec); if (dropTombFrom(r, tomb)) run("UPDATE surveys SET rec=? WHERE uid=?", [JSON.stringify(r), x.uid]);
    }
    // 6) 이름이 바뀐 사진 (번호가 바뀌어 보낸 쪽에서 이름을 바꾼 것)
    for (const p of renameLater) if (recWon.has(p.survey_uid) || !inRecs.has(p.survey_uid)) await renamePhoto(p.uid, p.name);
    run("UPDATE fx_log SET recv=1 WHERE t>=?", [t0]);          // 받은 것 = 다음 [바뀐 것만] 보내기에서 뺌 (번호 바꿈은 아래에서 다시 0)
    // 7) 번호 겹침
    rep.renum = await renumber(touched);
    await dedupeNames();
    return { rep, sheetsChanged };
  }

  function refreshUI(sheetsChanged) {
    if (sheetsChanged) { S.sheets = sheetList(); const pl = $("#pgLbl"); if (pl && S.sheet) pl.textContent = `${S.sheetIdx + 1}/${S.sheets.length}`; }
    if (!S.sheet) return;
    if (sheetsChanged) {                             // (v2.94) 지금 보는 도면의 모양이 바뀌었으면 다시 읽음 (축척 · 원점 · 그림 위치)
      try { const row = q("SELECT * FROM sheets WHERE id=?", [S.sheet.id])[0];
        if (row) {
          Object.assign(S.sheet, { origin: JSON.parse(row.origin), ext: JSON.parse(row.extents), members: JSON.parse(row.members), bg: JSON.parse(row.background), grid: JSON.parse(row.grid) });
          S.sheet.byId = new Map(S.sheet.members.map((m) => [m.i, m])); loadSheetImage(S.sheet);
        } } catch (e) { console.warn("도면 다시 읽기", e); }
    }
    const selU = S.sel && S.sel.uid;                 // 화면 · 열린 창은 그대로, 기록 · 스케치만 다시 읽음
    loadRecs(); if (window.SK && !SK.busy) SK.load();
    if (selU) S.sel = S.recs.find((r) => r.uid === selU) || null;
    if (S.sel && !S.edit && !$("#panel").classList.contains("hidden")) renderForm();
    renderList(); draw();
    if (window.SH && SH.isOpen()) SH.render();
  }

  async function receiveBytesList(list) {      // list: [{bytes, name}]
    if (window.ACC && !ACC.need("현장 공유 합치기")) return null;       // (v2.82) 프로 기능
    if (!S.db) { alert("먼저 조사 파일(.strsv)을 여세요 — 팀장이 보낸 조사 파일로 시작한 뒤 [받기]로 합칩니다."); return null; }
    if (S.edit && !guardEdit()) return null;
    await loadSQL();
    const pkgs = [];
    for (const f of list) { try { pkgs.push(parse(f.bytes, f.name)); } catch (e) { alert(e.message || e); } }
    pkgs.sort((a, b) => String(a.meta.until || a.meta.created || "").localeCompare(String(b.meta.until || b.meta.created || "")));
    const reps = []; let sheetsChanged = false;
    try {
      await withBusy("합치는 중…", async (bz) => {
        for (const p of pkgs) {
          if (p.meta.project && S.meta.project && p.meta.project !== S.meta.project
            && !confirm(`다른 프로젝트 파일 같습니다.\n받은 파일: ${p.meta.project}\n지금 조사: ${S.meta.project}\n그래도 합칠까요?`)) continue;
          bz.set("합치는 중…", p.meta.from_name || p.fname || "");
          const { rep, sheetsChanged: sc } = await merge(p, bz); if (sc) sheetsChanged = true;
          rep.self = p.meta.from_id === me();
          reps.push(rep);
          hist({ t: nowIso(), dir: "받음", txt: `${rep.from} — ${repTxt(rep)}` });
        }
      });
      LEAVE.team();
    } catch (e) { console.error(e); alert("합치기 실패: " + (e.message || e)); }
    finally { for (const p of pkgs) { try { p.close(); } catch (e) { /* ignore */ } } }
    persistSoon(); refreshUI(sheetsChanged);
    if (reps.length) showReport(reps);
    return reps;
  }
  function repTxt(r) {
    const a = [];
    if (r.recNew) a.push(`새 기록 ${r.recNew}`); if (r.recUpd) a.push(`고침 ${r.recUpd}`); if (r.recDel) a.push(`삭제 ${r.recDel}`);
    if (r.ph) a.push(`사진 ${r.ph}장`); if (r.phDel) a.push(`지운 사진 ${r.phDel}`); if (r.sk) a.push(`스케치 ${r.sk}`); if (r.sheetsNew) a.push(`새 도면 ${r.sheetsNew}`);
    if (r.renum.length) a.push(`번호 바꿈 ${r.renum.length}`);
    return a.join(" · ") || "새로운 것 없음 (이미 합친 내용)";
  }
  function showReport(reps) {
    sheetC((b, close) => {
      b.append(el("h3", {}, "📥 합치기 완료"));
      for (const r of reps) {
        const box = el("div", { class: "fx-rep" }, el("b", {}, r.from + (r.self ? " (내가 보낸 파일)" : "")), el("div", {}, repTxt(r)));
        if (r.renum.length) box.append(el("div", { class: "fx-renum" }, el("small", {}, "번호가 겹쳐 바꿈 (사진 이름도 같이)"),
          ...r.renum.map((x) => el("div", {}, `${x.t}${x.who ? ` · ${x.who}` : ""}`))));
        if (r.missing) box.append(el("div", { class: "fx-warn" }, `도면이 없어 못 합친 것 ${r.missing}건 — 보낸 사람에게 [전부 보내기]를 부탁하세요`));
        b.append(box);
      }
      b.append(el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b ok", onclick: close }, "닫기")));
    });
  }
  // (v2.81) 실시간 협업: 조용히 합치기 (창 없이) — 받은 묶음 하나
  async function mergeBytes(bytes, name) {
    await loadSQL();
    const p = parse(bytes, name);
    try {
      if (p.meta.project && S.meta.project && p.meta.project !== S.meta.project) throw new Error(`다른 프로젝트(${p.meta.project})`);
      const { rep, sheetsChanged } = await merge(p, null);
      LEAVE.team(); rep.fromId = p.meta.from_id || ""; rep.until = p.meta.until || "";
      persistSoon(); refreshUI(sheetsChanged);
      return rep;
    } finally { try { p.close(); } catch (e) { /* ignore */ } }
  }
  async function isDeltaFile(f) {
    if (/\.strsx$/i.test(f.name || "")) return true;
    try { await loadSQL(); const db = new S.SQL.Database(new Uint8Array(await f.arrayBuffer())); let ok = false;
      try { ok = db.exec("SELECT value FROM meta WHERE key='format'")[0].values[0][0] === FMT; } catch (e) { ok = false; } db.close(); return ok; } catch (e) { return false; }
  }
  async function receiveFiles(files) {
    const list = []; for (const f of files) list.push({ bytes: await f.arrayBuffer(), name: f.name });
    return receiveBytesList(list);
  }

  // ------------------------------------------------------------------ 화면: 현장 공유
  function hub() {
    if (!S.db) { alert("먼저 조사 파일을 여세요."); return; }
    ensure();
    sheetC((b, close) => {
      let full = !getK("sent"), withOrig = true, relay = false;
      const info = el("div", { class: "fx-info" }), modeBox = el("div", { class: "seg fx-mode" });
      const origChk = el("input", { type: "checkbox", checked: "" }); origChk.onchange = () => { withOrig = origChk.checked; paintInfo(); };
      const relChk = el("input", { type: "checkbox" }); relChk.onchange = () => { relay = relChk.checked; paintInfo(); };
      const paintInfo = () => {
        const c = collect(full, relay);
        modeBox.replaceChildren(
          el("button", { class: full ? "" : "on", onclick: () => { if (!getK("sent")) { toast("처음 보낼 때는 전부 보냅니다", 2000); return; } full = false; paintInfo(); } },
            "바뀐 것만", el("small", {}, getK("sent") ? `지난번 보낸 뒤` : "처음")),
          el("button", { class: full ? "on" : "", onclick: () => { full = true; paintInfo(); } }, "전부", el("small", {}, "새 팀원 · 빠진 것")));
        info.replaceChildren(el("b", {}, countTxt(c)), el("small", {}, `약 ${mb(c.phB + (withOrig ? c.origB : 0) + 50000)}${withOrig && c.origN ? ` (원본 ${c.origN}장 포함)` : ""}`));
      };
      paintInfo();
      const pick = el("input", { type: "file", multiple: "", hidden: "" });
      pick.onchange = async (e) => { const fs = [...e.target.files]; e.target.value = ""; if (!fs.length) return; close(); await receiveFiles(fs); };
      let h = []; try { h = JSON.parse(getK("hist") || "[]"); } catch (x) { h = []; }
      b.append(el("h3", {}, "🤝 현장 공유 (퀵쉐어)"),
        el("div", { class: "fx-me" }, el("span", {}, "나: ", el("b", {}, who())),
          el("button", { class: "b gray", onclick: () => { askInspector(); close(); hub(); } }, "이름"),
          el("button", { class: "b gray", onclick: () => { const v = prompt("이 기기 이름 (예: 탭, 휴대폰, 탭2)", devName()); if (v == null) return; try { localStorage.setItem("fxDev", v.trim()); } catch (x) { /* ignore */ } close(); hub(); } }, "기기")),
        el("div", { class: "fx-box" }, el("div", { class: "fx-h" }, "📤 보내기"), modeBox, info,
          el("label", { class: "fx-chk" }, origChk, " 원본 사진도 같이 (화질 그대로 — 용량 큼)"),
          el("label", { class: "fx-chk" }, relChk, " 다른 팀원에게 받은 것도 다시 전달 (못 받은 팀원이 있을 때)"),
          el("button", { class: "b ok fx-big", onclick: () => { close(); send(full, withOrig, relay); } }, "📤 퀵쉐어로 보내기"),
          el("small", {}, "공유 창에서 Quick Share → 팀원 기기를 모두 선택하면 한 번에 갑니다.")),
        el("div", { class: "fx-box" }, el("div", { class: "fx-h" }, "📥 받기"),
          el("button", { class: "b edit fx-big", onclick: () => pick.click() }, "📥 받은 파일 합치기"), pick,
          el("small", {}, "내 파일 › 다운로드 › Quick Share 에서 .strsx 파일을 고르세요 (여러 개 한 번에). 팀원의 조사 파일(.strsv)도 합칠 수 있습니다.")),
        h.length ? el("div", { class: "fx-hist" }, el("div", { class: "fx-h" }, "최근"), ...h.slice(0, 6).map((x) => el("div", {}, el("small", {}, `${x.t.slice(5, 16).replace("T", " ")} ${x.dir}`), " ", x.txt))) : "",
        el("details", { class: "fx-help" }, el("summary", {}, "처음 시작하는 방법"),
          el("ol", {}, el("li", {}, "팀장: 메뉴 › 저장하기 › 공유하기 로 조사 파일(.strsv)을 팀원에게 보냄"),
            el("li", {}, "팀원: 받은 .strsv 를 열어 시작 (탭 · 휴대폰 모두)"),
            el("li", {}, "작업 중 수시로: [퀵쉐어로 보내기] → 받은 사람은 [받은 파일 합치기]"),
            el("li", {}, "번호가 겹치면 나중에 만든 쪽이 다음 번호로 바뀌고 사진 이름도 같이 바뀝니다"))),
        el("button", { class: "b edit fx-live", onclick: () => { close(); if (window.LV) LV.panel(); } }, window.LV && LV.active() ? "⚡ 실시간 협업 — 연결 중" : "⚡ 실시간 협업 (근처 기기와 바로 연결)"),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { close(); SH.open(); } }, "📷 촬영 목록"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }

  // ------------------------------------------------------------------ 추가촬영 요청 (입력창)
  function reqRow(rec, can) {
    const rq = rec.req;
    const set = (v) => { if (!beginEdit()) return; if (v) S.edit.req = v; else delete S.edit.req; renderForm(); };
    return el("div", { class: "row fx-req" + (rq ? " on" : "") }, el("div", { class: "lab" }, "📌 촬영요청"),
      rq ? el("div", { class: "fx-reqv" }, el("span", {}, rq.note || "촬영 요청"), can ? el("button", { class: "b gray", onclick: () => set(null) }, "✓ 완료") : "")
        : el("button", { class: "val" + (can ? "" : " dim"), onclick: () => { if (!can && !beginEdit()) return;
          const v = prompt("휴대폰 촬영 목록에 보일 요청 (예: 균열 끝부분 근접, 반대면)", ""); if (v == null) return; set({ note: v.trim() || "추가 촬영", by: inspector(), t: nowIso() }); } }, "요청하기"));
  }

  return { renameOrig, mergeBytes, repTxt, nowT, me, who, stamp, onOpen, ensure, hub, send, build, collect, parse, merge, sheetKey, receiveBytesList, receiveFiles, isDeltaFile, reqRow, refreshUI, getK, setK, isPhone, devName, renameDs };
})();
window.FX = FX;

// ======================================================================= 📷 촬영 모드 (휴대폰)
//  탭에서 기록 → 휴대폰은 목록에서 골라 촬영 (사진 유무 · 추가촬영 요청 표시) → [보내기] 로 탭에 합침
//  (v2.93) 휴대폰 '현장 촬영용' 화면: 조사를 열면 촬영 목록이 첫 화면(main) — 촬영 목록 · 📍 위치(도면 보기만)만
//          메뉴 › 현장 촬영용 화면 으로 켜고 끔 (localStorage shootMode, v2.112: 기본 끔 = 도면부터)
//          사진 창(📷)을 연 동안 연속으로 찍고 [완료]를 누르면 그때 한 번에 실시간 협업으로 보냄 (LV.holding)
const SH = (() => {
  let root = null, filt = "none", kindF = "", testF = "", sheetF = "", back = null, main = false;
  const modeOn = () => { try { const v = localStorage.getItem("shootMode"); return main || v === "1"; } catch (e) { return false; } };
  function setMode(on) {
    try { localStorage.setItem("shootMode", on ? "1" : "0"); } catch (e) { /* ignore */ }
    paintMenu();
    if (on && S.db) { open(true); toast("📷 현장 촬영용 화면 — 촬영 목록 · 위치만", 2400); }
    else { main = false; leaveView(); close(); toast("전체 기능 화면", 1800); }
  }
  function paintMenu() { const mi = $("#miShootMode"); if (mi) { const sm = mi.querySelector("small"); if (sm) sm.textContent = modeOn() ? "켜짐 — 촬영 목록 · 위치만 (끄면 전체 기능)" : "꺼짐 — 켜면 촬영 목록 · 위치만"; mi.classList.toggle("on", modeOn()); } }
  // 도면 보기(위치) 동안: 입력 막기 (뷰어) · 편집 · 펜 단추 숨김
  function enterView() { if (!document.body.classList.contains("shootview")) { S._vo = S.viewOnly; S.viewOnly = true; document.body.classList.add("shootview"); if (typeof syncInputBtns === "function") syncInputBtns(); } }
  function leaveView() { if (document.body.classList.contains("shootview")) { document.body.classList.remove("shootview"); S.viewOnly = !!S._vo; if (typeof syncInputBtns === "function") syncInputBtns(); draw(); } if (back) { back.remove(); back = null; } }
  // (v2.112) join = 팀원 방에 참가: 휴대폰은 끄지 않았으면 촬영 목록부터. 그 밖에는 직접 켰을 때만 (기본 = 도면)
  function autoShoot(join) { let v = null; try { v = localStorage.getItem("shootMode"); } catch (e) { /* ignore */ } if (S.db && (v === "1" || (join && v == null && FX.isPhone()))) open(true); else { main = false; paintMenu(); } }
  const isOpen = () => !!(root && root.isConnected);
  function items() {
    const out = [], order = new Map((S.sheets || []).map((s, i) => [s.id, i]));
    for (const row of q("SELECT uid, sheet_id, rec FROM surveys WHERE deleted=0")) {
      const r = JSON.parse(row.rec);
      if (window.PV && PV.isPrev && PV.isPrev(r)) continue;
      if (sheetF && String(row.sheet_id) !== sheetF) continue;
      const P = S.purposes[r.purpose] || {}, color = P.color || "#64748b", sh = (S.sheets || []).find((s) => s.id === row.sheet_id);
      const base = { r, kind: r.purpose || "기타", sid: row.sheet_id, sname: sh ? sh.name : "", so: order.has(row.sheet_id) ? order.get(row.sheet_id) : 999, color };
      const rq = r.req;
      if (P.equip) {
        const eq = ((r.fields || {}).eq) || {}; let any = false;
        for (const [ti, t] of EQUIP_TYPES.entries()) { const e = eq[t.c]; if (!e || !e.no) continue; any = true;
          out.push(Object.assign({}, base, { eqc: t.c, lab: `${eqMark(t)}-${eqNoTxt(e.no)}`, title: t.k, sub: r.name || "", n: (e.ph || []).length, req: rq && (!rq.code || rq.code === t.c) ? rq : null, k1: 2, k2: String(ti).padStart(2, "0"), k3: parseInt(e.no) || 0 })); }
        if (!any) out.push(Object.assign({}, base, { lab: `장비 ${r.no || ""}`, title: "장비조사 (시험 등록 전)", sub: r.name || "", n: (r.photos || []).length, req: rq, k1: 2, k2: "", k3: +r.no || 0 }));
        continue;
      }
      if (P.crack) out.push(Object.assign({}, base, { lab: String(r.label || r.no || "?"), title: ((r.fields || {}).ctype || "균열"), sub: [r.name, typeof crackSize === "function" ? crackSize(r.fields || {}) : ""].filter((x) => x && !String(x).includes("?")).join(" · "),
        n: (r.photos || []).length, req: rq, k1: 1, k2: "", k3: parseInt(r.label) || 0 }));
      else out.push(Object.assign({}, base, { lab: `${r.no || "?"}`, title: r.purpose || "", sub: P.photoOnly ? viewText(r) : r.name || "", n: (r.photos || []).length, req: rq, k1: 0, k2: r.purpose || "", k3: +r.no || 0 }));
    }
    out.sort((a, b) => a.so - b.so || a.k1 - b.k1 || String(a.k2).localeCompare(String(b.k2)) || a.k3 - b.k3);
    return out;
  }
  function open(asMain) {
    if (!S.db) { alert("먼저 조사 파일을 여세요."); return; }
    $("#menu").classList.remove("show");
    if (asMain === true) main = true; else if (asMain === false) main = false;
    paintMenu();
    leaveView();
    if (!root) { root = el("div", { id: "shoot", class: "shoot" }); }
    root.classList.toggle("main", main); document.body.classList.toggle("shooting", main);
    document.body.append(root); render();
  }
  function close() { if (root) root.remove(); document.body.classList.remove("shooting"); }
  function toProjects() { LEAVE.go(); }                // (v2.112) 고친 것이 있으면 묻고 나감 (닫기는 HOME.show → exit)
  function render() {
    if (!root) return;
    // (v2.97) 맨 위 [전체 · 전경사진 · 균열검토 · 장비조사 …] 로 나눠 보기, 장비조사는 시험별(SH · CT …)로 한 번 더
    const every = items(), st = (i) => filt === "all" || (filt === "none" ? !i.n : !!i.req), kinds = ["전경사진", "균열검토", "장비조사"];
    for (const i of every) if (!kinds.includes(i.kind)) kinds.push(i.kind);
    if (kindF && !kinds.includes(kindF)) kindF = "";
    const inKind = kindF ? every.filter((i) => i.kind === kindF) : every;
    const tests = kindF === "장비조사" ? EQUIP_TYPES.filter((t) => inKind.some((i) => i.eqc === t.c)) : [];
    if (testF && !tests.some((t) => t.c === testF)) testF = "";
    const all = testF ? inKind.filter((i) => i.eqc === testF) : inKind, nNone = all.filter((i) => !i.n).length, nReq = all.filter((i) => i.req).length;
    const list = all.filter(st);
    const K = (k, t) => el("button", { class: kindF === k ? "on" : "", "aria-pressed": String(kindF === k), onclick: () => { kindF = k; testF = ""; render(); } }, t, el("b", {}, String(every.filter((i) => (!k || i.kind === k) && st(i)).length)));
    const T = (k, t) => el("button", { class: testF === k ? "on" : "", "aria-pressed": String(testF === k), onclick: () => { testF = k; render(); } }, t, el("b", {}, String(inKind.filter((i) => (!k || i.eqc === k) && st(i)).length)));
    const oldT = root.querySelector(".sh-tests"), tx = oldT ? oldT.scrollLeft : 0, oldK = root.querySelector(".sh-kind"), kx = oldK ? oldK.scrollLeft : 0;
    const sel = el("select", { class: "sh-sel" }, el("option", { value: "" }, "모든 도면"), ...(S.sheets || []).map((s) => el("option", { value: String(s.id), ...(String(s.id) === sheetF ? { selected: "" } : {}) }, s.name)));
    sel.onchange = () => { sheetF = sel.value; render(); };
    const F = (k, t, n) => el("button", { class: filt === k ? "on" : "", onclick: () => { filt = k; render(); } }, t, el("b", {}, String(n)));
    root.replaceChildren(
      main ? el("div", { class: "sh-top" }, el("button", { class: "sh-ic", "aria-label": "메뉴", onclick: () => $("#btnMenu").click() }, ic("menu", 22)),
          el("div", { class: "sh-tt" }, el("b", {}, "📷 현장 촬영"), el("small", {}, (window.PJ && PJ.curInfo() ? `${PJ.curInfo().pname} · ${PJ.curInfo().bname}` : S.meta.project) || "")), el("span", { class: "sp" }),
          window.LV && LV.active() ? el("button", { class: "sh-live", onclick: () => LV.panel() }, "⚡") : "",
          window.HOME ? el("button", { class: "b gray", onclick: toProjects }, "프로젝트") : "")
        : el("div", { class: "sh-top" }, el("b", {}, "📷 촬영 목록"), el("small", {}, S.meta.project || ""), el("span", { class: "sp" }),
        el("button", { class: "b gray", onclick: close }, "닫기")),
      el("div", { class: "sh-kind" }, K("", "전체"), ...kinds.map((k) => K(k, k))),
      tests.length > 1 ? el("div", { class: "sh-tests" }, T("", "모든 시험"), ...tests.map((t) => T(t.c, `${eqMark(t)} ${t.k}`))) : "",
      el("div", { class: "sh-filt" }, F("none", "사진 없음", nNone), F("req", "📌 요청", nReq), F("all", "전체", all.length)),
      sel,
      el("div", { class: "sh-list" }, list.length ? list.map(rowEl) : el("p", { class: "sh-empty" }, filt === "none" ? `사진 없는 ${kindF || "검측점"}${kindF ? " 기록" : ""}이 없습니다 ✓` : filt === "req" ? "추가촬영 요청이 없습니다" : "기록이 없습니다")),
      el("div", { class: "sh-bot" }, main ? el("button", { class: "b gray", onclick: () => gotoSheet() }, "📍 도면 보기") : "",
        // (v2.96) 현장 촬영용 화면(휴대폰 · 팀원 기본)에도 도면 추가 — 전에는 이 화면에 도면 추가 단추가 없어 팀원이 도면을 넣을 수 없었음
        //   넣은 도면은 실시간 협업(⚡) · 파일 보내기 · 협업 서버로 다른 팀원에게도 같이 들어감 (fieldshare collect 의 shChanged)
        main && window.NS ? el("button", { class: "b gray", onclick: addSheet }, "＋ 도면 추가") : "",
        el("button", { class: "b ok", onclick: () => FX.hub() }, window.LV && LV.active() ? "📤 파일로 보내기 · 받기" : "📤 보내기 · 📥 받기")));
    { const a = root.querySelector(".sh-tests"), k = root.querySelector(".sh-kind"); if (a) a.scrollLeft = tx; if (k) k.scrollLeft = kx; }
  }
  function rowEl(it) {
    return el("div", { class: "sh-rowwrap" }, el("button", { class: "sh-row" + (it.n ? "" : " zero") + (it.req ? " req" : ""), onclick: () => act(it) },
      el("span", { class: "sh-lab", style: `background:${it.color}` }, it.lab),
      el("span", { class: "sh-main" }, el("b", {}, it.title), el("small", {}, [it.sname, it.sub].filter(Boolean).join(" · ")),
        it.req ? el("em", {}, "📌 " + (it.req.note || "추가 촬영")) : ""),
      el("span", { class: "sh-n" + (it.n ? " ok" : "") }, it.n ? `📷 ${it.n}` : "📷 0")),
      el("button", { class: "sh-pin", "aria-label": "위치", title: "도면에서 위치 보기", onclick: () => goto(it) }, "📍"));
  }
  function fresh(it) { const x = q("SELECT rec FROM surveys WHERE uid=?", [it.r.uid])[0]; return x ? JSON.parse(x.rec) : it.r; }
  function saveRow(r, sid) {
    r.updated = nowIso();
    run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(r), r.updated, r.uid]);
    if (window.CO) CO.mark("rec", r.uid);
    if (S.sheet && S.sheet.id === sid) { const i = S.recs.findIndex((x) => x.uid === r.uid); if (i >= 0) S.recs[i] = r; }
    if (S.sel && S.sel.uid === r.uid && !S.edit) { S.sel = r; if (typeof renderForm === "function") renderForm(); }      // (v2.98) 열어 둔 입력창도 같은 내용으로
    persistSoon();
  }
  async function addTo(it, files) {
    const r = fresh(it); S.photoSheet = (S.sheets || []).find((s) => s.id === it.sid) || null;
    try {
      if (it.eqc) { const E = ((r.fields = r.fields || {}).eq = r.fields.eq || {}); const x = E[it.eqc] = E[it.eqc] || {}; if (!x.no) x.no = String(eqNextNo(it.eqc));
        const ids = await addPhotoFiles(files, r, it.eqc); r.photos = [...(r.photos || []), ...ids]; x.ph = [...(x.ph || []), ...ids]; if (ids.length) saveRow(r, it.sid); return ids.length; }
      const ids = await addPhotoFiles(files, r); r.photos = [...(r.photos || []), ...ids]; if (ids.length) saveRow(r, it.sid); return ids.length;
    } finally { S.photoSheet = null; }
  }
  // (v2.98) 촬영 목록에서도 사진 삭제 — 여기는 [저장] 단추가 없어 물어보고 바로 지움
  function delPhoto(it, id) {
    if (window.ACC && ACC.canWork && !ACC.canWork()) { if (ACC.lockedPrompt) ACC.lockedPrompt(); return false; }
    const old = fresh(it), r = fresh(it);
    if (!isMine(r)) { notMineToast(r); return false; }
    if (S.edit && S.edit.uid === r.uid) { toast("입력창에서 편집 중인 기록입니다 — 먼저 저장하거나 취소하세요", 2600); return false; }
    if (!confirm(`${it.lab} 사진을 지울까요?`)) return false;
    removePhoto(r, id); saveRow(r, it.sid); dropRemovedPhotos(old, r); return true;
  }
  function act(it) {
    overlay((b, closeO) => {
      const r = fresh(it);
      const ids = it.eqc ? ((((r.fields || {}).eq || {})[it.eqc] || {}).ph || []) : (r.photos || []);
      const cam = el("input", { type: "file", accept: "image/*", capture: "environment", multiple: "", style: "display:none" });
      const gal = el("input", { type: "file", accept: "image/*", multiple: "", style: "display:none" });
      let shot = 0, gone = 0;
      // (v2.93) 찍을 때마다 창을 닫지 않음 → 연속 촬영. 실시간 협업은 이 창을 닫을 때(완료) 한 번에 보냄
      const onF = async (ev) => { const fs = [...ev.target.files]; ev.target.value = ""; if (!fs.length) return; const n = await addTo(it, fs); shot += n; paintGal(); render();
        toast(`${it.lab} 사진 ${n}장 저장 — 계속 찍거나 [완료]`, 1800); };
      const finish = () => { closeO(); render();
        if ((shot || gone) && window.LV && LV.active()) setTimeout(() => LV.tick(), 50);
        const r2 = fresh(it); if (shot && r2.req && (!r2.req.code || r2.req.code === it.eqc) && confirm(`📌 요청 "${r2.req.note || "추가 촬영"}" 을 완료로 할까요?`)) { delete r2.req; saveRow(r2, it.sid); render(); } };
      cam.onchange = onF; gal.onchange = onF;
      const g = el("div", { class: "sh-gal" }), none = el("p", { class: "small" }, "아직 사진이 없습니다");
      const paintGal = () => { const r3 = fresh(it); const L = it.eqc ? ((((r3.fields || {}).eq || {})[it.eqc] || {}).ph || []) : (r3.photos || []);
        g.replaceChildren(...L.map((id) => { const c = photoCell(r3, id, false), rm = el("button", { type: "button", class: "del", "aria-label": "사진 삭제", onclick: () => { if (delPhoto(it, id)) { gone++; paintGal(); render(); } } }, "✕"); c.append(rm); return c; }));
        g.classList.toggle("hidden", !L.length); none.classList.toggle("hidden", !!L.length);
        done.textContent = shot ? `완료 (${shot}장${window.LV && LV.active() ? " · 팀원에게 보내기" : ""})` : "닫기"; };
      const done = el("button", { class: "b ok" }, "닫기"); done.onclick = finish;
      b.append(el("h3", {}, el("span", { class: "sh-lab", style: `background:${it.color}` }, it.lab), " ", it.title),
        el("p", { class: "small" }, [it.sname, it.sub].filter(Boolean).join(" · ")),
        it.req ? el("div", { class: "sh-reqbox" }, "📌 ", it.req.note || "추가 촬영", it.req.by ? el("small", {}, ` — ${it.req.by}`) : "",
          el("button", { class: "b gray", onclick: () => { const r2 = fresh(it); delete r2.req; saveRow(r2, it.sid); closeO(); render(); } }, "✓ 완료")) : "",
        el("div", { class: "sh-btns" }, el("button", { class: "b ok", onclick: () => cam.click() }, "📷 촬영"), el("button", { class: "b gray", onclick: () => gal.click() }, "🖼 앨범")), cam, gal,
        g, none,
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { finish(); goto(it); } }, "📍 도면에서 보기"), el("span", { class: "sp" }), done));
      paintGal(); void ids;
    });
  }
  function goto(it) {
    const i = (S.sheets || []).findIndex((s) => s.id === it.sid); if (i < 0) return;
    close(); if (main) enterView();
    if (!S.sheet || S.sheet.id !== it.sid) loadSheet(i);
    showRec(it.r.uid, true); draw();
    if (back) back.remove();
    back = el("button", { class: "sh-back", onclick: () => open() }, "‹ 촬영 목록"); document.body.append(back);
  }
  function addSheet() {                            // (v2.96) ＋ 도면 추가 (현장 촬영용 화면에서)
    if (window.ACC && ACC.canWork && !ACC.canWork()) { if (ACC.lockedPrompt) ACC.lockedPrompt(); return; }
    NS.dialog(false);
  }
  function gotoSheet() {                           // 📍 도면 보기 (현장 촬영용: 보기만)
    const i = sheetF ? (S.sheets || []).findIndex((s) => String(s.id) === sheetF) : -1;
    close(); enterView(); if (i >= 0 && S.sheetIdx !== i) loadSheet(i); draw();
    if (back) back.remove();
    back = el("button", { class: "sh-back", onclick: () => open() }, "‹ 촬영 목록"); document.body.append(back);
  }
  function backKey() { if (back && main) { open(); return true; } if (isOpen() && main) { toProjects(); return true; } if (isOpen()) { close(); return true; } return false; }
  paintMenu();
  return { open, close, render, isOpen, items, autoShoot, exit: () => { leaveView(); close(); main = false; paintMenu(); }, setMode, modeOn, backKey, get main() { return main; } };
})();
window.SH = SH;

$("#miFx").onclick = () => { $("#menu").classList.remove("show"); FX.hub(); };
$("#miShoot").onclick = () => { $("#menu").classList.remove("show"); SH.open(); };
{ const mi = $("#miShootMode"); if (mi) mi.onclick = () => { $("#menu").classList.remove("show"); SH.setMode(!SH.modeOn()); }; }
if (S.db) FX.onOpen();
