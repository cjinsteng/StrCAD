// StrCAD — 과업 파일(.strtask): 현장조사 메인에서 과업째 보내기 · 받기 (퀵 쉐어) — PC BDOI Manager ↔ 어플, 어플 ↔ 어플  (v2.108)
//   파일 = 압축 안 한 ZIP:  manifest.json (보낸 곳 · 과업 · 건물 정보) + b/<건물 id>.strsv (건물마다 조사 파일)
//   받을 때 이미 있는 과업이면 비교(diff) → 과업마다 합치기 · 덮어쓰기 · 받지 않기.  them = 보낸 쪽이 바꾼 것, me = 이 기기가 바꾼 것
//   PC 쪽 짝은 cad_analysis/survey/task_file.py — diff() 규칙이 같아야 함 (tests/task_diff_cases.json 으로 둘 다 시험)
//   IndexedDB "files":  x:<건물 id> = {k: {고유값: 고친 때}, g: {도면: 모양}} 마지막으로 주고받은 내용   undo:<건물 id> = 받기 전 조사 파일
//   과업(pj:index)에 더한 칸:  p.rx = [{at, k: "pc"|"app"|"undo", dev, who, f, act, txt}] 받은 기록 (최근 것부터)
//   진(지창진) 이 고칠 때: 화면 = sendDialog() · chooseDialog() · detail() · history(), 비교 = diff(), 넣기 = mergeInto()
"use strict";

const TF = (() => {
  const FMT = "strcad-tasks", EXT = ".strtask", VER = 1, STAMP = "2000-01-01T00:00:00.000Z";
  const KO = { app: "어플", pc: "PC" }, ICON = { app: "📱", pc: "💻" }, OPS = { add: "추가", mod: "수정", del: "삭제" };
  const TASK_KO = { name: "과업명", kind: "과업 구분", client: "발주처", start: "시작일", end: "마감일", members: "참여자", state: "상태" };
  const BLD_KO = { name: "건물명", addr: "주소", use: "주용도", year: "준공년도", struct: "구조", b1: "지하", f: "지상", area: "연면적", found: "기초형식", target: "계획 검측점", owners: "담당", stage: "진행 단계", done: "완료" };
  const key = (s) => String(s || "").replace(/\s+/g, "").toLowerCase();
  const rowsOf = (db, sql, p = []) => { const st = db.prepare(sql); st.bind(p); const out = []; while (st.step()) out.push(st.getAsObject()); st.free(); return out; };
  const js = (t) => { try { const d = JSON.parse(t || "{}"); return d && typeof d === "object" ? d : {}; } catch (e) { return {}; } };
  const del = async (k) => { try { const db = await IDB.open(); await new Promise((res) => { const tx = db.transaction("files", "readwrite"); tx.objectStore("files").delete(k); tx.oncomplete = res; tx.onerror = res; }); } catch (e) { /* 없음 */ } };

  // ------------------------------------------------------------------ ZIP (압축 없음)
  const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[i] = c >>> 0; } return t; })();
  function crc32(u) { let c = 0xffffffff; for (let i = 0; i < u.length; i++) c = CRC[(c ^ u[i]) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }
  // files = [{name, blob, crc, size}] → Blob
  function zip(files) {
    const enc = new TextEncoder(), parts = [], cen = []; let off = 0;
    const d = new Date(), tm = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1), dt = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    const head = (sig, extra, f, n) => { const b = new Uint8Array((extra ? 46 : 30) + n.length), v = new DataView(b.buffer); let p = 0;
      const w2 = (x) => { v.setUint16(p, x, true); p += 2; }, w4 = (x) => { v.setUint32(p, x, true); p += 4; };
      w4(sig); if (extra) w2(20); w2(20); w2(0x800); w2(0); w2(tm); w2(dt); w4(f.crc); w4(f.size); w4(f.size); w2(n.length); w2(0);
      if (extra) { w2(0); w2(0); w2(0); w4(0); w4(f.off); } b.set(n, p); return b; };
    for (const f of files) { const n = enc.encode(f.name); f.off = off; const h = head(0x04034b50, false, f, n); parts.push(h, f.blob); off += h.length + f.size; cen.push(head(0x02014b50, true, f, n)); }
    if (off > 0xfffffff0) throw new Error("한 번에 보내기에 너무 큽니다. 과업을 나눠서 보내세요.");
    const cs = cen.reduce((a, b) => a + b.length, 0), e = new Uint8Array(22), v = new DataView(e.buffer);
    v.setUint32(0, 0x06054b50, true); v.setUint16(8, files.length, true); v.setUint16(10, files.length, true); v.setUint32(12, cs, true); v.setUint32(16, off, true);
    return new Blob([...parts, ...cen, e], { type: "application/octet-stream" });
  }
  const entry = async (name, bytes) => ({ name, blob: new Blob([bytes]), crc: crc32(bytes), size: bytes.length });
  const BAD = "StrCAD 과업 파일(.strtask)이 아니거나 덜 받은 파일입니다.";
  // Blob → {이름: () => Promise<Uint8Array>}
  async function unzip(blob) {
    const at = async (a, n) => new Uint8Array(await blob.slice(a, a + n).arrayBuffer());
    const tl = await at(Math.max(0, blob.size - 65557), 65557); let i = tl.length - 22;
    while (i >= 0 && !(tl[i] === 0x50 && tl[i + 1] === 0x4b && tl[i + 2] === 5 && tl[i + 3] === 6)) i--;
    if (i < 0) throw new Error(BAD);
    const ev = new DataView(tl.buffer, i), cs = ev.getUint32(12, true), co = ev.getUint32(16, true), c = await at(co, cs), v = new DataView(c.buffer), out = {};
    for (let p = 0; p + 46 <= c.length && v.getUint32(p, true) === 0x02014b50;) {
      const method = v.getUint16(p + 10, true), crc = v.getUint32(p + 16, true), size = v.getUint32(p + 20, true), nl = v.getUint16(p + 28, true), xl = v.getUint16(p + 30, true), ml = v.getUint16(p + 32, true), off = v.getUint32(p + 42, true);
      const name = new TextDecoder().decode(c.subarray(p + 46, p + 46 + nl)); p += 46 + nl + xl + ml;
      out[name] = async () => { const h = new DataView((await at(off, 30)).buffer); const u = await at(off + 30 + h.getUint16(26, true) + h.getUint16(28, true), size);
        if (method !== 0 || u.length !== size || crc32(u) !== crc) throw new Error(BAD); return u; };
    }
    return out;
  }
  async function read(blob) {
    const z = await unzip(blob); if (!z["manifest.json"]) throw new Error(BAD);
    let m = null; try { m = JSON.parse(new TextDecoder().decode(await z["manifest.json"]())); } catch (e) { throw new Error(BAD); }
    const obj = (x) => x && typeof x === "object" && !Array.isArray(x);
    if (!obj(m) || m.format !== FMT || !Array.isArray(m.tasks)) throw new Error(BAD);
    if ((+m.ver || 1) > VER) throw new Error("더 새 버전의 StrCAD 에서 보낸 파일입니다. 어플을 업데이트하세요.");
    for (const t of m.tasks) if (!obj(t) || typeof t.id !== "string" || !obj(t.data) || !Array.isArray(t.buildings) || t.buildings.some((b) => !obj(b) || typeof b.id !== "string" || !obj(b.data))) throw new Error(BAD);
    return { man: m, get: z };
  }

  // ------------------------------------------------------------------ 조사 내용 → 비교용 줄 {uid: {u, del, k, link, d, sheet, sid}}
  function items(db) {
    const out = {}, nm = new Map(rowsOf(db, "SELECT id, name FROM sheets").map((r) => [r.id, r.name]));
    for (const r of rowsOf(db, "SELECT uid, sheet_id, updated, deleted, rec FROM surveys")) out[r.uid] = { u: r.updated || "", del: !!r.deleted, k: "rec", link: false, d: js(r.rec), sheet: nm.get(r.sheet_id) || "", sid: r.sheet_id };
    let sk = []; try { sk = rowsOf(db, "SELECT uid, sheet_id, updated, deleted, data FROM sketches"); } catch (e) { sk = []; }
    for (const r of sk) { const d = js(r.data); out[r.uid] = { u: r.updated || "", del: !!r.deleted, k: "sk", link: !!(d.pc_mid || d.pc_ax), d, sheet: nm.get(r.sheet_id) || "", sid: r.sheet_id }; }
    return out;
  }
  const isPc = (uid) => /^pc[mx]-/.test(uid);
  function skSame(a, b) {
    const f = (x) => JSON.stringify([(x.pts || []).map((v) => Math.round(+v) || 0), x.name || "", x.text || "", ...["b", "h", "w", "t"].map((k) => Math.round(+x[k]) || 0)]);
    return f(a) === f(b);
  }
  // 비교 — PC task_file.py 의 diff() 와 같은 규칙. → [[누가, 무엇, uid, 양쪽 모두 고침]]
  function diff(inc, loc, known, side) {
    const out = [];
    for (const uid of [...Object.keys(inc), ...Object.keys(loc).filter((u) => !(u in inc))]) {
      const i = inc[uid], m = loc[uid], kn = known[uid];
      if (isPc(uid)) {
        if (side === "pc") {
          if (i && i.u !== STAMP && kn !== i.u && m) { if (i.del) out.push(["them", "del", uid, false]); else if (!skSame(i.d, m.d)) out.push(["them", "mod", uid, false]); }
          continue;
        }
        if (i && m && m.u === STAMP && i.u === STAMP) { if (!skSame(i.d, m.d)) out.push(["them", "mod", uid, false]); continue; }
        if (i && m && i.u === STAMP) {                       // 이 어플에서 고친 부재 — PC 로 보낸 뒤에도 다르면 PC 가 다시 바꾼 것
          if (m.del || !skSame(i.d, m.d)) out.push(kn === m.u ? ["them", m.del ? "add" : "mod", uid, false] : ["me", m.del ? "del" : "mod", uid, false]);
          continue;
        }
        if (m && !i) { if (m.u === STAMP && !m.del) out.push(["them", "del", uid, false]); continue; }
      }
      if ((i && i.link) || (m && m.link)) continue;          // 스케치 → PC 부재로 등록됨 (지운 것이 아님)
      const ia = !!i && !i.del, la = !!m && !m.del;
      if (ia && la) { if (i.u !== m.u) out.push([i.u > m.u ? "them" : "me", "mod", uid, kn != null && kn !== i.u && kn !== m.u]); }
      else if (ia) {
        if (m) out.push(i.u > m.u ? ["them", "add", uid, false] : ["me", "del", uid, false]);
        else out.push(kn != null && kn === i.u ? ["me", "del", uid, false] : ["them", "add", uid, false]);
      } else if (la) {
        if (!i) out.push(["me", "add", uid, false]);
        else out.push(i.u >= m.u ? ["them", "del", uid, false] : ["me", "mod", uid, true]);
      }
    }
    return out;
  }

  // ------------------------------------------------------------------ 바뀐 내용을 글로 (PC changes() 와 같은 글)
  const REC_KO = [["purpose", "조사"], ["label", "번호"], ["name", "부재"], ["size_b", "폭"], ["size_h", "춤"], ["length", "길이"], ["exist", "존재"], ["memo", "메모"], ["inspector", "조사자"]];
  const SK_KO = { column: "기둥", beam: "보", wall: "벽체", axis: "축", text: "글자", img: "그림", free: "자유선" };
  const sv = (v) => (v == null ? "" : String(v)), cut = (v) => { const t = (sv(v) || "없음").replace(/\n/g, " "); return t.length <= 16 ? t : t.slice(0, 15) + "…"; };
  const eqj = (a, b) => JSON.stringify(a == null ? null : a) === JSON.stringify(b == null ? null : b);
  const title = (x) => (x.k === "rec" ? [`${x.d.purpose || "검측"} ${x.d.label || sv(x.d.no)}`.trim(), sv(x.d.name)].filter(Boolean).join(" · ") : ["스케치", SK_KO[x.d.kind] || "", sv(x.d.name || x.d.text)].filter(Boolean).join(" "));
  function changes(a, b, fields) {
    const out = [];
    for (const [k, ko] of REC_KO) if (sv(a[k]) !== sv(b[k])) out.push(`${ko} ${cut(a[k])} → ${cut(b[k])}`);
    const fa = a.fields || {}, fb = b.fields || {};
    for (const k of new Set([...Object.keys(fa), ...Object.keys(fb)])) {
      if (eqj(fa[k] || "", fb[k] || "")) continue;
      if (k === "eq") out.push("장비조사 값");
      else if ((fa[k] && typeof fa[k] === "object") || (fb[k] && typeof fb[k] === "object")) out.push(fields[k] || "입력값");
      else out.push(`${fields[k] || "입력값"} ${cut(fa[k])} → ${cut(fb[k])}`);
    }
    if (!eqj(a.rebar || {}, b.rebar || {})) out.push("배근");
    const pa = (a.photos || []).length, pb = (b.photos || []).length; if (pa !== pb) out.push(`사진 ${pa} → ${pb}장`);
    if (!eqj(a.notes || [], b.notes || [])) out.push("추가사항");
    if (["x", "y", "t0", "t1"].some((k) => sv(a[k]) !== sv(b[k])) || !eqj(a.pts || [], b.pts || [])) out.push("위치");
    return [...new Set(out)].join(" · ") || "내용";
  }
  function lines(df, inc, loc, purposes) {
    const f = {}; for (const P of Object.values(Object.assign({}, DEFAULT_PURPOSES, purposes || {}))) for (const x of P.fields || []) f[x[0]] = x[1];
    return df.map(([who, op, uid, both]) => {
      const i = inc[uid], m = loc[uid]; let x = (op !== "del" && who === "them" ? i : m) || i || m;
      if (x.del && !(x.d.purpose || x.d.kind)) x = (x === i ? m : i) || x;
      const d = op === "mod" && x.k === "rec" && i && m && !i.del && !m.del ? (who === "them" ? changes(m.d, i.d, f) : changes(i.d, m.d, f)) : "";
      return { who, op, both, uid, t: title(x), sheet: x.sheet, d };
    });
  }
  function infoLines(inc, loc, ko) {
    const s = (k, v) => (Array.isArray(v) ? v.join(", ") : k === "done" ? (v ? "예" : "") : sv(v)), out = [];
    for (const [k, t] of Object.entries(ko)) if (s(k, inc[k]) !== s(k, loc[k])) out.push(`${t} ${cut(s(k, loc[k]))} → ${cut(s(k, inc[k]))}`);
    return out;
  }
  function count(L) { const c = { them: { add: 0, mod: 0, del: 0 }, me: { add: 0, mod: 0, del: 0 } }; for (const x of L) c[x.who][x.op]++; return c; }
  const countTxt = (c) => Object.entries(OPS).filter(([k]) => c[k]).map(([k, t]) => `${t} ${c[k]}`).join(" · ");

  // ------------------------------------------------------------------ 도면 모양 (축척 · 원점 · 부재 · 바탕선 · 도면 종류 · 층)
  function norm(x) { if (typeof x === "number") return Math.round(x); if (Array.isArray(x)) return x.map(norm); if (x && typeof x === "object") return Object.keys(x).sort().map((k) => [k, norm(x[k])]); return x == null ? "" : x; }
  const noTurn = (o) => { o = Object.assign({}, o); for (const k of ["turn", "pdfRot", "pdfAxes"]) delete o[k]; return o; };      // (v2.111) 돌린 각도 · 축 위치는 받은 도면 것으로 (없으면 = 안 돌린 도면)
  function geom(db) {
    const out = {};
    for (const s of rowsOf(db, "SELECT * FROM sheets")) {
      let rect = ""; try { rect = (rowsOf(db, "SELECT rect FROM sheet_ext WHERE sheet_id=?", [s.id])[0] || {}).rect || ""; } catch (e) { rect = ""; }
      const o = js(s.origin), t = JSON.stringify([norm(js(s.extents)), norm([o.ox, o.oy, o.cat, o.lv].concat(o.turn ? [o.turn] : [])), norm(js(s.members)), norm(js(s.background)), norm(js(s.grid)), norm(rect ? JSON.parse(rect) : [])]);
      out[FX.sheetKey(db, s.id)] = { id: s.id, name: s.name, h: crc32(new TextEncoder().encode(t)) };
    }
    return out;
  }
  // 받은 도면 열쇠 → 내 도면 열쇠 (FX.merge 와 같은 순서: 고유값 → 하나뿐인 같은 이름)
  function matchSheets(gi, gl) {
    const M = {}; for (const [k, s] of Object.entries(gi)) { if (gl[k]) { M[k] = k; continue; } const c = Object.keys(gl).filter((x) => gl[x].name === s.name); if (c.length === 1) M[k] = c[0]; }
    return M;
  }

  // ------------------------------------------------------------------ 보내기
  const known = async (bid) => { const v = await IDB.get("x:" + bid); return v && v.k ? v : { k: {}, g: {} }; };
  async function remember(bid, it, g) {
    const v = await known(bid); for (const [u, x] of Object.entries(it)) if (x.u !== STAMP) v.k[u] = x.u;
    for (const [k, s] of Object.entries(g)) v.g[k] = s.h; await IDB.put("x:" + bid, v);
  }
  async function flush() {                                    // 화면에서 고치던 것 · 저장 중인 사진까지 조사 파일에
    try { if (typeof PHQ !== "undefined" && PHQ.flush) { await PHQ.flush(); if (PHQ.flushOrig) await PHQ.flushOrig(); } } catch (e) { console.warn("사진 저장 기다리기", e); }
    if (S.db && S.cur) { PJ.summarize(); await persistNow(); }
  }
  function fileName(names) {
    const s = (t) => String(t || "").replace(/[\\/:*?"<>|\s]+/g, "_").replace(/^[_.]+|[_.]+$/g, "").slice(0, 40) || "과업", d = new Date(), p = (n) => String(n).padStart(2, "0");
    return `과업_${s(names[0])}${names.length > 1 ? `_외${names.length - 1}건` : ""}_${s(FX.devName())}_${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${EXT}`;
  }
  // pick = Map {과업 id → 보낼 건물 id 모음}
  async function build(pick, bz) {
    await loadSQL(); await flush();
    const D = PJ.data, L = D.projects.filter((p) => pick.has(p.id)), names = [], files = [], seen = [], rep = { tasks: L.length, bld: 0, rec: 0, ph: 0 };
    const man = { format: FMT, ver: VER, created: nowIso(), from: { kind: "app", id: FX.me(), dev: FX.devName(), who: inspector() }, tasks: [] };
    for (const p of L) {
      const t = { id: p.id, data: TS.taskData(p), buildings: [] }, S0 = pick.get(p.id), BL = p.buildings.filter((b) => S0.has(b.id)), part = BL.length < p.buildings.length; delete t.data.pre;
      if (part) t.total = p.buildings.length;                 // 건물을 골라 보냄: 이 과업의 건물 수 (받는 쪽에 "몇 동 중 몇 동")
      names.push(part ? `${p.name.slice(0, 24)}_${BL.length === 1 ? BL[0].name : BL.length + "동"}` : p.name); rep.bld += BL.length;
      for (const b of BL) {
        if (bz) { bz.set("과업 파일 만드는 중…", `${p.name} › ${b.name}`); await paint(); }
        const v = await IDB.get("b:" + b.id), o = { id: b.id, data: TS.bldData(b), file: "" };
        if (v && v.bytes) {
          const u = new Uint8Array(await PHQ.fill(v.bytes)), db = new S.SQL.Database(u);      // (v2.109) 닫아 둔 건물에서 아직 처리 중이던 사진 채우기
          try { seen.push([b.id, items(db), geom(db)]); } finally { db.close(); }
          const a = TS.actData(b.sum || {}); o.file = `b/${b.id}.strsv`; o.sum = { rec: a.n, ph: a.ph, sh: a.sh, who: a.who, last: a.last };
          rep.rec += a.n; rep.ph += a.ph; files.push(await entry(o.file, u));
        }
        t.buildings.push(o);
      }
      man.tasks.push(t);
    }
    files.push(await entry("manifest.json", new TextEncoder().encode(JSON.stringify(man))));
    return { blob: zip(files), seen, rep, name: fileName(names) };
  }
  async function writeCache(name, blob, bz) {                 // 큰 파일도 조각조각 (3의 배수 = base64 를 이어 붙일 수 있음)
    const CH = 3 << 20;
    for (let i = 0; i === 0 || i < blob.size; i += CH) {
      const data = b64(new Uint8Array(await blob.slice(i, i + CH).arrayBuffer()));
      if (i === 0) await FSP().writeFile({ path: name, data, directory: "CACHE" }); else await FSP().appendFile({ path: name, data, directory: "CACHE" });
      if (bz) bz.set("과업 파일 만드는 중…", `${Math.min(100, Math.round(((i + CH) / blob.size) * 100))}%`);
    }
    return (await FSP().getUri({ path: name, directory: "CACHE" })).uri;
  }
  async function clearCache() {                               // 예전에 보낸 파일 지우기 (저장 공간)
    try { const r = await FSP().readdir({ path: "", directory: "CACHE" }); for (const f of r.files) { const n = f.name || f; if (String(n).endsWith(EXT)) await FSP().deleteFile({ path: n, directory: "CACHE" }); } } catch (e) { /* 없음 */ }
  }
  async function send(pick) {
    if (!pick.size || !guardEdit()) return;
    try {
      const r = await withBusy("과업 파일 만드는 중…", async (bz) => { const x = await build(pick, bz); if (NATIVE) { await clearCache(); x.uri = await writeCache(x.name, x.blob, bz); } return x; });
      const txt = `과업 ${r.rep.tasks}건 · 건물 ${r.rep.bld}동 · 검측 ${r.rep.rec}점 · 사진 ${r.rep.ph}장 · ${(r.blob.size / 1048576).toFixed(1)}MB`;
      const done = async () => { for (const [b, it, g] of r.seen) await remember(b, it, g); };
      const go = async () => {
        if (NATIVE) { await window.Capacitor.Plugins.Share.share({ title: r.name, dialogTitle: "퀵 쉐어로 보내기", files: [r.uri] }); return true; }
        const file = new File([r.blob], r.name, { type: "application/octet-stream" });
        if (navigator.canShare && navigator.canShare({ files: [file] })) { await navigator.share({ files: [file], title: r.name }); return true; }
        const a = el("a", { href: URL.createObjectURL(file), download: r.name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); return true;
      };
      overlay((b, close) => { b.classList.add("tf-sheet");      // 파일을 만든 뒤 한 번 더 누름 (브라우저는 누른 직후에만 공유 창을 열 수 있음)
        b.append(el("h3", {}, "보낼 파일을 만들었습니다"), el("p", { class: "tf-file" }, r.name), el("p", { class: "small" }, txt),
          el("p", { class: "small" }, "아래 단추를 누르고 공유 창에서 [Quick Share]를 고르세요. 받은 PC 는 BDOI Manager › [받기], 받은 휴대폰 · 탭은 현장조사 › [받기]로 엽니다."),
          el("div", { class: "btns" }, el("button", { class: "b gray", onclick: close }, "닫기"), el("span", { class: "sp" }),
            el("button", { class: "b ok", onclick: async () => { try { if (await go()) { await done(); close(); toast(`보냈습니다 — ${txt}`, 3000); } } catch (e) { if (!/abort|cancel/i.test(String((e && (e.name + e.message)) || e))) alert("보내지 못했습니다: " + (e.message || e)); } } }, "📤 퀵 쉐어로 보내기"))); });
    } catch (e) { console.warn("과업 보내기", e); alert("보내지 못했습니다: " + (e.message || e)); }
  }
  // 과업 고르기 창: every = 전체 보내기 (완료 · 중지만 빼고 모두 골라 둠), only = 이 과업만 골라 둠
  //   과업 줄 = 건물 모두, 오른쪽 [건물 n동 ▾] 을 펴면 건물마다 고름.  on = 고른 것 {과업 id → 건물 id 모음}
  function sendDialog(every, only) {
    const D = PJ.data; if (!D.projects.length) { toast("보낼 과업이 없습니다"); return; }
    const L = [...D.projects].sort((a, b) => TS.ORDER.indexOf(TS.stageOf(D, a)) - TS.ORDER.indexOf(TS.stageOf(D, b)));
    const on = new Map(), shown = new Set(only ? [only] : []), all = (p) => on.set(p.id, new Set(p.buildings.map((b) => b.id))), nRec = (b) => (b.sum && b.sum.nRec) || 0;
    for (const p of L) if (only ? p.id === only : every && !["완료", "중지"].includes(TS.stageOf(D, p))) all(p);
    overlay((b, close) => { b.classList.add("tf-sheet");
      const ok = el("button", { class: "b ok", onclick: () => { close(); send(on); } }), list = el("div", { class: "tf-list" }), rows = [];
      const mark = (x, v) => { x.classList.toggle("on", v === "all"); x.classList.toggle("some", v === "some"); x.setAttribute("aria-pressed", v === "some" ? "mixed" : String(v === "all")); };
      const paintAll = () => {
        const nb = [...on.values()].reduce((a, x) => a + x.size, 0);
        ok.textContent = on.size ? `과업 ${on.size}건 · 건물 ${nb}동 보내기` : "보낼 것을 고르세요"; ok.disabled = !on.size;
        for (const r of rows) { const s = on.get(r.p.id), n = r.p.buildings.length, open = shown.has(r.p.id);
          mark(r.head, !s ? "" : s.size === n ? "all" : "some");
          if (r.more) { r.more.textContent = `${s && s.size < n ? `${n}동 중 ${s.size}동` : `건물 ${n}동`} ${open ? "▴" : "▾"}`; r.more.setAttribute("aria-expanded", String(open)); r.sub.classList.toggle("hidden", !open);
            for (const x of r.sub.children) mark(x, s && s.has(x.dataset.bid) ? "all" : ""); } }
      };
      for (const p of L) {
        const many = p.buildings.length > 1, r = { p };
        r.head = el("button", { class: "tf-pick", "data-id": p.id, onclick: () => { const s = on.get(p.id); if (s && s.size === p.buildings.length) on.delete(p.id); else all(p); paintAll(); } }, el("i", { class: "tf-chk" }),
          el("span", {}, el("b", {}, p.name), el("small", {}, `${TS.stageOf(D, p)} · ${many ? "" : `건물 ${p.buildings.length}동 · `}검측 ${p.buildings.reduce((a, x) => a + nRec(x), 0)}점`)));
        if (many) {
          r.more = el("button", { class: "tf-more", "aria-label": `${p.name} 건물 고르기`, onclick: () => { if (shown.has(p.id)) shown.delete(p.id); else shown.add(p.id); paintAll(); } });
          r.sub = el("div", { class: "tf-blds" }, ...p.buildings.map((x) => el("button", { class: "tf-pick", "data-bid": x.id, onclick: () => {
            const s = on.get(p.id) || new Set(); if (s.has(x.id)) s.delete(x.id); else s.add(x.id); if (s.size) on.set(p.id, s); else on.delete(p.id); paintAll(); } },
            el("i", { class: "tf-chk" }), el("span", {}, el("b", {}, x.name || "(이름 없음)"), el("small", {}, x.hasSurvey ? `검측 ${nRec(x)}점` : "조사 없음 · 건물 정보만")))));
        }
        rows.push(r); list.append(el("div", { class: "tf-task" }, r.head, r.more || "", r.sub || ""));
      }
      b.append(el("h3", {}, "과업 보내기"), el("p", { class: "small" }, "도면 · 검측 기록 · 스케치 · 사진이 모두 들어갑니다. 건물 수를 누르면 건물을 골라 보낼 수 있습니다." + (every ? " 완료 · 중지 과업은 빼 두었습니다." : "")),
        el("div", { class: "tf-row" }, el("button", { class: "tf-mini", onclick: () => { L.forEach(all); paintAll(); } }, "모두 고르기"), el("button", { class: "tf-mini", onclick: () => { on.clear(); paintAll(); } }, "모두 빼기")),
        list, el("p", { class: "small" }, "사진은 화면용 크기로 갑니다. 원본 화질은 메뉴의 [원본 사진 따로 내보내기]로 따로 보내세요."),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: close }, "취소"), el("span", { class: "sp" }), ok));
      paintAll(); });
  }

  // ------------------------------------------------------------------ 받기 ① 읽고 비교
  async function plan(blob, fname, bz) {
    await loadSQL(); await flush();
    const D = PJ.data, { man, get } = await read(blob), out = { man, get, file: fname, own: (man.from || {}).id === FX.me(), kind: (man.from || {}).kind === "pc" ? "pc" : "app", tasks: [] };
    for (const t of man.tasks) {
      const nm = String(t.data.name || "(이름 없음)"), lt = D.projects.find((p) => p.id === t.id) || D.projects.find((p) => key(p.name) === key(nm)) || null;
      const pt = { id: t.id, name: nm, data: t.data, local: lt, blocked: "", info: lt ? infoLines(t.data, TS.taskData(lt), TASK_KO) : [], blds: [], extra: [], total: +t.total || 0 };
      if (!lt && TS.inStash(D, t.id)) pt.blocked = "예전 회사에서 쓰던 과업이라 지금 회사 목록으로 받을 수 없습니다";
      const left = lt ? [...lt.buildings] : [], every = D.projects.flatMap((p) => p.buildings);
      for (const b of t.buildings) {
        const bn = String(b.data.name || "(이름 없음)"); if (bz) { bz.set("받은 과업 살펴보는 중…", `${nm} › ${bn}`); await paint(); }
        const lb = left.find((x) => x.id === b.id) || left.find((x) => key(x.name) === key(bn)) || every.find((x) => x.id === b.id) || null;
        if (left.includes(lb)) left.splice(left.indexOf(lb), 1);
        const pb = { id: b.id, name: bn, data: b.data, file: b.file || "", sum: b.sum || {}, local: lb, has: false, lines: [], df: [], newSheets: [], only: [], geo: [], info: lb ? infoLines(b.data, TS.bldData(lb), BLD_KO) : [] };
        if (pb.file && !get[pb.file]) throw new Error(`'${nm} › ${bn}' 의 조사 파일이 빠졌습니다. 다시 받아 주세요.`);
        const v = lb && pb.file ? await IDB.get("b:" + lb.id) : null;
        if (v && v.bytes) { pb.has = true; const bytes = await get[pb.file](); compare(pb, bytes, new Uint8Array(v.bytes), await known(lb.id), out.kind); }
        pt.blds.push(pb);
      }
      pt.extra = left.map((x) => x.name); out.tasks.push(pt);
    }
    return out;
  }
  function compare(pb, bi, bl, kn, kind) {
    const a = new S.SQL.Database(bi); let c = null;
    try {
      if ((rowsOf(a, "SELECT value FROM meta WHERE key='format'")[0] || {}).value !== FORMAT) throw new Error(BAD);
      c = new S.SQL.Database(bl);
      const inc = items(a), loc0 = items(c), gi = geom(a), gl = geom(c), M = matchSheets(gi, gl), hit = new Set(Object.values(M).map((k) => gl[k].id));
      pb.newSheets = Object.keys(gi).filter((k) => !M[k]).map((k) => gi[k].name);
      pb.only = Object.keys(gl).filter((k) => !hit.has(gl[k].id)).map((k) => gl[k].name);
      for (const [k, lk] of Object.entries(M)) if (gi[k].h !== gl[lk].h) {      // 도면 모양이 다름: 내가 안 바꿨으면 받은 쪽으로 (모르면 PC 쪽으로)
        const g0 = kn.g[k] != null ? kn.g[k] : kn.g[lk], mine = gl[lk].h === g0, theirs = gi[k].h === g0;
        pb.geo.push({ k, id: gl[lk].id, name: gl[lk].name, take: theirs ? false : mine || kind === "pc", who: theirs ? "me" : "them" });
      }
      const loc = {}; for (const [u, x] of Object.entries(loc0)) if (hit.has(x.sid) || u in inc) loc[u] = x;       // 이 기기에만 있는 도면은 그대로 두므로 비교하지 않음
      let df = diff(inc, loc, kn.k, "app");
      // 다른 PC 에서 온 부재 스케치는 번호(pcm-…)만 다르고 내용이 같을 수 있음 → 바뀐 것으로 세지 않음
      pb.swap = {}; const gone = df.filter((x) => isPc(x[2]) && x[0] === "them" && x[1] === "del"), came = df.filter((x) => isPc(x[2]) && x[0] === "them" && x[1] === "add");
      const sig = (x) => JSON.stringify([x.sheet, x.d.kind, (x.d.pts || []).map((v) => Math.round(v)), x.d.name || x.d.text || ""]), by = new Map(came.map((x) => [sig(inc[x[2]]), x[2]]));
      for (const g of gone) { const s = sig(loc[g[2]]); if (by.has(s)) { pb.swap[g[2]] = by.get(s); by.delete(s); } }
      const quiet = new Set([...Object.keys(pb.swap), ...Object.values(pb.swap)]);
      pb.df = df; pb.lines = lines(df.filter((x) => !quiet.has(x[2])), inc, loc, js((rowsOf(a, "SELECT value FROM meta WHERE key='purposes'")[0] || {}).value));
    } finally { a.close(); if (c) c.close(); }
  }
  const taskLines = (pt) => pt.blds.flatMap((b) => b.lines);
  const same = (pt) => !!pt.local && !pt.info.length && !pt.blds.some((b) => b.lines.length || b.info.length || b.newSheets.length || b.geo.some((g) => g.take) || !b.local || (b.file && !b.has));

  // ------------------------------------------------------------------ 받기 ② 넣기 (지금 열린 조사 S.db 에). act = "merge" 합치기 · "over" 덮어쓰기
  async function mergeInto(pb, bytes, act, kind) {
    const pkg = FX.parse(bytes, ""), over = act === "over";
    const inDb = new S.SQL.Database(new Uint8Array(bytes));
    try {
      FX.ensure();
      const D0 = new Map(pb.df.map((x) => [x[2], x])), inc = items(inDb), photosOf = (r) => { const s = new Set(r.photos || []); for (const e of Object.values((r.fields || {}).eq || {})) for (const x of (e && e.ph) || []) s.add(x); return s; };
      const phDel = new Map(pkg.phdel.map((x) => [x.uid, x])), locPh = new Map(); for (const r of q("SELECT uid, survey_uid FROM photos")) { if (!locPh.has(r.survey_uid)) locPh.set(r.survey_uid, []); locPh.get(r.survey_uid).push(r.uid); }
      const drop = (tb, uid) => run(`DELETE FROM ${tb} WHERE uid=?`, [uid]), tbOf = (x) => (x.k === "sk" ? "sketches" : "surveys");
      const skipRec = new Set(), skipSk = new Set(), skipPh = new Set();
      // 1) 도면 모양
      const took = new Set();
      for (const g of pb.geo) {
        if (!(g.take || over)) continue;
        const s = pkg.sheets.find((x) => x.key === g.k); if (!s) continue; const lo = js((q("SELECT origin FROM sheets WHERE id=?", [g.id])[0] || {}).origin);
        run("UPDATE sheets SET origin=?, extents=?, members=?, background=?, grid=? WHERE id=?", [JSON.stringify(Object.assign(noTurn(lo), js(s.row.origin))), s.row.extents, s.row.members, s.row.background, s.row.grid, g.id]);
        if (s.ext) { const im = s.ext.image && s.ext.image(); run("UPDATE sheet_ext SET rect=?, iw=?, ih=? WHERE sheet_id=?", [s.ext.rect, s.ext.iw, s.ext.ih, g.id]); if (im) run("UPDATE sheet_ext SET image=?, mime=? WHERE sheet_id=?", [im, s.ext.mime, g.id]); }
        // (v2.130) 확대할 때 쓰는 PDF 도 그림과 같은 방향으로 — PC 에서 돌린 도면. 받은 것에 PDF 가 없고 방향이 다르면 내 PDF 는 뺌
        if (s.pdf && (s.pdf.data || s.pdf.srcData)) {
          if (s.pdf.fid && s.pdf.srcData && !q("SELECT 1 FROM pdf_src WHERE fid=?", [s.pdf.fid]).length) { const d = s.pdf.srcData(); if (d) run("INSERT INTO pdf_src (fid, name, data) VALUES (?,?,?)", [s.pdf.fid, s.pdf.name || "", d]); }
          run("INSERT OR REPLACE INTO sheet_pdf (sheet_id, page, data, fid) VALUES (?,?,?,?)", [g.id, s.pdf.page || 0, s.pdf.data ? s.pdf.data() : null, s.pdf.fid || null]);
          run("DELETE FROM sheet_marks WHERE sheet_id=?", [g.id]); if (s.pdf.marks) run("INSERT INTO sheet_marks (sheet_id, data) VALUES (?,?)", [g.id, s.pdf.marks]);
        } else if ((+js(s.row.origin).turn || 0) !== (+lo.turn || 0)) { run("DELETE FROM sheet_pdf WHERE sheet_id=?", [g.id]); run("DELETE FROM sheet_marks WHERE sheet_id=?", [g.id]); }
        took.add(g.k);
      }
      for (const s of pkg.sheets) s.t = "";                  // 모양은 위에서 정함 (FX.merge 가 다시 정하지 않게)
      // 2) 기록 · 스케치마다: FX.merge 에 넘길 것 고르기
      const loc = items(S.db), PATCH = ["member", "skm", "x", "y", "pts", "t0", "t1", "face"], GEO = ["bx", "by", "dx", "dy", "area", "poly", "line"];      // GEO = 도면 모양을 받은 도면만 (PC 에서 돌림 · 축척)
      for (const r of [...pkg.recs, ...pkg.sketches]) {
        const x = D0.get(r.uid), i = inc[r.uid], m = loc[r.uid], skip = i.k === "sk" ? skipSk : skipRec;
        if (i.k === "sk" && isPc(r.uid)) {                   // PC 부재 · 축
          if ((!m && !i.del) || (x && (x[0] === "them" || over))) { if (m) drop("sketches", r.uid); } else skip.add(r.uid);
          continue;
        }
        if (x && x[0] === "me") {
          if (over) { if (m) drop(tbOf(i), r.uid); if (i.k === "rec") for (const p of photosOf(i.d)) run("DELETE FROM fx_phdel WHERE uid=?", [p]); }
          else if (x[1] === "del" || !x[3]) { skip.add(r.uid); if (i.k === "rec") skipPh.add(r.uid); }
        } else if (!x && m && i.u === m.u && !i.link) {      // 같은 것
          skip.add(r.uid);
          if (i.k === "rec" && !m.del && (took.has(r.skey) || (m.d.skm && !i.d.skm))) { const d = m.d; for (const k of took.has(r.skey) ? PATCH.concat(GEO) : PATCH) { if (i.d[k] === undefined) delete d[k]; else d[k] = i.d[k]; } run("UPDATE surveys SET rec=? WHERE uid=?", [JSON.stringify(d), r.uid]); }
          if (i.k === "sk" && !m.del && took.has(r.skey) && i.d.pts) run("UPDATE sketches SET data=? WHERE uid=?", [JSON.stringify(Object.assign({}, m.d, ...["pts", "b", "h", "rot"].map((k) => (i.d[k] === undefined ? {} : { [k]: i.d[k] })))), r.uid]);
        }
        // 보낸 쪽에서 뺀 사진: 이 기기가 그 기록을 안 고쳤거나 덮어쓰기면 여기서도 뺌 (양쪽 다 고쳤으면 사진은 모두 남김)
        if (i.k === "rec" && m && !i.del && x && x[1] === "mod" && (over || (x[0] === "them" && !x[3] && pb.known.k[r.uid] != null))) { const keep = photosOf(i.d); for (const p of locPh.get(r.uid) || []) if (!keep.has(p)) phDel.set(p, { uid: p, t: FX.nowT() }); }
      }
      // 3) 받은 파일에 없는 것: 덮어쓰기면 내가 더한 것을 지움 · PC 에서 없어진 부재는 지움
      const t = nowIso();
      for (const [who, op, uid] of pb.df) {
        if (uid in inc) continue; const m = loc[uid]; if (!m) continue;
        if (who === "them" && op === "del") drop("sketches", uid);
        else if (who === "me" && op === "add" && over) { run(`UPDATE ${tbOf(m)} SET deleted=1, updated=? WHERE uid=?`, [t, uid]); for (const p of locPh.get(uid) || []) run("DELETE FROM photos WHERE uid=?", [p]); }
      }
      for (const [a, b] of Object.entries(pb.swap || {})) for (const r of q("SELECT uid, rec FROM surveys WHERE rec LIKE ?", [`%"${a}"%`])) run("UPDATE surveys SET rec=? WHERE uid=?", [r.rec.split(`"${a}"`).join(`"${b}"`), r.uid]);
      pkg.recs = pkg.recs.filter((r) => !skipRec.has(r.uid)); pkg.sketches = pkg.sketches.filter((r) => !skipSk.has(r.uid)); pkg.photos = pkg.photos.filter((p) => !skipPh.has(p.survey_uid));
      pkg.phdel = [...phDel.values()].filter((x) => { const L = [...Object.values(inc)].some((i) => i.k === "rec" && !i.del && photosOf(i.d).has(x.uid)); return !L; });
      const r = await FX.merge(pkg);
      if (kind === "pc") {                                   // PC 에서 만드는 것: 일람표 · 고르기 목록 · 전차보고서
        const mt = pkg.meta; for (const k of ["schedule", "picklists", "prev_report"]) if (mt[k]) saveMeta(k, mt[k]);
        if (mt.prev_marks) saveMeta("prev_marks", JSON.stringify(Object.assign({}, js(mt.prev_marks), js(S.meta.prev_marks))));
        if (rowsOf(inDb, "SELECT 1 AS a FROM sqlite_master WHERE name='prev_photos'").length) { run("CREATE TABLE IF NOT EXISTS prev_photos (uid TEXT PRIMARY KEY, name TEXT, mime TEXT, data BLOB)");
          for (const { uid: u } of rowsOf(inDb, "SELECT uid FROM prev_photos")) { const x = rowsOf(inDb, "SELECT * FROM prev_photos WHERE uid=?", [u])[0]; run("INSERT OR REPLACE INTO prev_photos VALUES (?,?,?,?)", [x.uid, x.name, x.mime, x.data]); } }
      }
      return r.rep;
    } finally { pkg.close(); inDb.close(); }
  }
  const fill = (o, inc, act, ko) => { for (const k of Object.keys(ko)) if (k in inc && (act === "over" || !(Array.isArray(o[k]) ? o[k].length : o[k]))) o[k] = inc[k]; };
  // acts = {과업 순번: "merge" | "over" | "skip"}
  async function apply(pl, acts, bz) {
    const D = PJ.data, V = PJ.view, view = { pid: V.pid, bid: V.bid }, out = [], done = new Set(); await flush();
    const prev = S.db ? { bytes: S.db.export(), name: S.fileName, cur: S.cur, changed: S.changed } : null; let opened = false, first = null;
    try {
      for (const [k, pt] of pl.tasks.entries()) {
        const act = acts[k] || "skip"; if (act === "skip" || pt.blocked) continue;
        const nothing = same(pt); let p = pt.local, nrec = 0;
        if (!p) {
          p = { id: pt.id, name: pt.name, kind: "", client: "", start: "", end: "", members: [], done: false, created: pt.data.created || nowIso(), buildings: [] };
          D.projects.unshift(p); if (D.hidden) delete D.hidden[pt.id];
        }
        fill(p, pt.data, act, TASK_KO); if (!Array.isArray(p.members)) p.members = [];
        for (const pb of pt.blds) {
          let b = pb.local;
          if (!b) { b = Object.assign(PJ.blankB(), { id: pb.id }); fill(b, pb.data, "over", BLD_KO); p.buildings.push(b); }
          else { fill(b, pb.data, act, BLD_KO); if (!p.buildings.includes(b)) { for (const x of D.projects) x.buildings = x.buildings.filter((y) => y !== b); p.buildings.push(b); } }
          if (!Array.isArray(b.owners)) b.owners = [];
          if (!pb.file) continue;
          if (bz) { bz.set("과업 넣는 중…", `${p.name} › ${b.name}`); await paint(); }
          nrec += +pb.sum.rec || 0;
          const bytes = await pl.get[pb.file](), v = pb.has ? await IDB.get("b:" + b.id) : null, bind = { pid: p.id, bid: b.id };
          if (v) { await IDB.put("undo:" + b.id, { bytes: v.bytes, name: v.name, saved: nowIso(), task: p.id }); pb.known = await known(b.id); } else await del("undo:" + b.id);
          opened = true;
          if (v) { await openBytes(new Uint8Array(v.bytes), v.name, bind); await mergeInto(pb, bytes, act, pl.kind); }
          else {
            await openBytes(bytes, `${p.name}_${b.name}.strsv`, bind); FX.ensure();
            if (!pl.own) run("DELETE FROM orig");            // 보낸 기기에만 있는 원본 사진 자리 · 보내기 기록은 뺌
            run("DELETE FROM fx_log"); run("DELETE FROM fx_kv WHERE k LIKE 'live_%' OR k='sent'");
          }
          PJ.summarize(); await persistNow(); done.add(b.id);
          const db = new S.SQL.Database(bytes); try { await remember(b.id, items(db), geom(db)); } finally { db.close(); }
        }
        const c = count(taskLines(pt)), ko = !pt.local ? "새 과업" : nothing ? "바뀐 것 없음" : act === "over" ? "덮어쓰기" : "합치기", f = pl.man.from || {};
        const txt = !pt.local ? `건물 ${pt.blds.length}동 · 검측 ${nrec}점` : nothing ? "" : countTxt(c.them) || "과업 정보 · 도면";
        p.rx = [{ at: nowIso(), k: pl.kind, dev: sv(f.dev), who: sv(f.who), f: pl.file, act: ko, txt: [pt.total ? partTxt(pt) : "", txt].filter(Boolean).join(" · ") }, ...(p.rx || [])].slice(0, 20);
        p.lastEdit = { who: sv(f.who) || KO[pl.kind], at: nowIso(), what: `${KO[pl.kind]}에서 받음` };
        first = first || p.id; out.push({ name: p.name, act: ko, txt });
      }
    } finally {
      if (opened) {                                          // 보던 조사로 돌아가기
        if (prev && !(prev.cur && done.has(prev.cur.bid))) { await openBytes(prev.bytes, prev.name, prev.cur || undefined); S.changed = prev.changed; }
        else if (prev && prev.cur) { const v = await IDB.get("b:" + prev.cur.bid); await openBytes(new Uint8Array(v.bytes), v.name, prev.cur); }
        if (S.cur) await persistNow();
      }
      HOME.show();                                           // (열어 둔 조사의 과업으로 옮겨 가므로 보던 자리는 그 뒤에)
      V.pid = window.innerWidth >= 900 && first ? first : view.pid; V.bid = V.pid === view.pid ? view.bid : null;
      await PJ.saveNow(); PJ.render();
    }
    return out;
  }

  // ------------------------------------------------------------------ 받기 화면
  function receive() {
    if (window.ACC && !ACC.canWork()) { ACC.lockedPrompt(); return; }
    if (window.LV && LV.active()) { alert("팀원과 함께 조사하는 중입니다. 방을 나온 뒤 받으세요."); return; }
    const i = $("#taskOpen"); i.value = ""; i.click();
  }
  async function open(f) {                                    // 고른 파일 → 비교 → 정하기
    if (window.ACC && !ACC.canWork()) { ACC.lockedPrompt(); return; }
    if (window.LV && LV.active()) { alert("팀원과 함께 조사하는 중입니다. 방을 나온 뒤 받으세요."); return; }
    if (S.db && !guardEdit()) return;
    if (!/\.strtask$/i.test(f.name || "") && /\.(strsv|strsx)$/i.test(f.name || "")) { alert("이 파일은 조사 파일입니다. 과업 파일(.strtask)을 고르세요.\n조사 파일은 건물의 [현장조사 시작 › 조사 파일 불러오기]로 엽니다."); return; }
    try { const pl = await withBusy("받은 과업 살펴보는 중…", (bz) => plan(f, f.name || "과업" + EXT, bz)); chooseDialog(pl); }
    catch (e) { console.warn("과업 받기", e); alert("받을 수 없습니다: " + (e.message || e)); }
  }
  const nums = (c) => el("span", { class: "tf-nums" }, ...Object.entries(OPS).map(([k, t]) => el("b", { class: c[k] ? k : "zero" }, `${t} ${c[k]}`)));
  function chooseDialog(pl) {
    const acts = {}, ko = KO[pl.kind], f = pl.man.from || {};
    overlay((b, close) => { b.classList.add("tf-sheet");
      const cards = pl.tasks.map((pt, k) => card(pt, k, acts, ko)), n = Object.values(acts).filter((a) => a !== "skip").length;
      b.append(el("h3", {}, `${ICON[pl.kind]} ${ko}에서 받은 과업 ${pl.tasks.length}건`), el("p", { class: "small" }, [f.dev, f.who, String(pl.man.created || "").length > 10 ? when(pl.man.created) + "에 보냄" : ""].filter(Boolean).join(" · ")),
        pl.own ? el("p", { class: "tf-warn" }, "⚠ 이 기기에서 보냈던 파일입니다. 덮어쓰면 보낸 때의 내용으로 돌아갑니다.") : "", el("div", { class: "tf-list" }, ...cards),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: close }, "취소"), el("span", { class: "sp" }), n ? el("button", { class: "b ok", onclick: async () => {
          const lost = pl.tasks.map((pt, k) => ({ n: pt.name, c: acts[k] === "over" ? Object.values(count(taskLines(pt)).me).reduce((a, x) => a + x, 0) : 0 })).filter((x) => x.c);
          if (lost.length && !confirm("이 기기에서 바꾼 내용이 받은 내용으로 바뀝니다.\n\n" + lost.map((x) => `· ${x.n}: ${x.c}건`).join("\n") + "\n\n덮어쓸까요? (과업의 [받은 파일]에서 받기 전으로 되돌릴 수 있습니다)")) return;
          close(); if (Object.values(acts).every((a) => a === "skip")) return;
          try { const r = await withBusy("과업 넣는 중…", (bz) => apply(pl, acts, bz)); toast("받았습니다 — " + r.map((x) => `${x.name} ${x.act}`).join(", "), 4000); }
          catch (e) { console.warn("과업 넣기", e); alert("받는 중 문제가 생겼습니다: " + (e.message || e)); }
        } }, "정한 대로 받기") : "")); });
  }
  const partTxt = (pt) => `건물 ${pt.total}동 중 ${pt.blds.length}동만 받음: ${pt.blds.slice(0, 5).map((b) => b.name).join(", ")}${pt.blds.length > 5 ? " …" : ""}`;
  function card(pt, k, acts, ko) {
    const box = el("div", { class: "tf-card" }), L = taskLines(pt), none = same(pt); acts[k] = pt.blocked ? "skip" : "merge";
    const tag = pt.blocked ? ["받을 수 없음", "del"] : !pt.local ? ["새 과업", "add"] : none ? ["바뀐 것 없음", "zero"] : ["이미 있는 과업", "mod"];
    box.append(el("div", { class: "tf-ch" }, el("b", {}, pt.name), el("span", { class: "tf-tag " + tag[1] }, tag[0])));
    if (pt.blocked) { box.append(el("small", {}, pt.blocked)); return box; }
    if (pt.total) box.append(el("small", { class: "tf-part" }, partTxt(pt)));
    if (!pt.local || none) box.append(el("small", {}, `건물 ${pt.blds.length}동 · 검측 ${pt.blds.reduce((a, b) => a + (+b.sum.rec || 0), 0)}점${none ? " · 받은 날짜만 적습니다" : ""}`));
    else {
      const c = count(L), both = L.filter((x) => x.both).length;
      box.append(el("div", { class: "tf-cmp" }, el("span", {}, `${ko}에서 바뀐 것`), nums(c.them), el("span", {}, "이 기기에서 바뀐 것"), nums(c.me)));
      if (both) box.append(el("small", { class: "tf-warn" }, `⚠ ${both}건은 양쪽에서 모두 고쳤습니다. 합치면 나중에 고친 쪽이 남고 사진은 모두 남습니다.`));
      if (pt.info.length) box.append(el("small", {}, "과업 정보: " + pt.info.join(" · ")));
      for (const b of pt.blds) { const g = b.geo.filter((x) => x.who === "them"), x = [b.local ? "" : "새 건물", ...b.info, b.newSheets.length ? `새 도면 ${b.newSheets.slice(0, 4).join(", ")}${b.newSheets.length > 4 ? " …" : ""}` : "", g.length ? `도면 모양 · 부재 바뀜 ${g.map((y) => y.name).slice(0, 4).join(", ")}` : "", b.only.length ? `이 기기에만 있는 도면 ${b.only.length}장은 그대로 둡니다` : ""].filter(Boolean);
        if (x.length) box.append(el("small", {}, `${b.name}: ${x.join(" · ")}`)); }
      if (pt.extra.length) box.append(el("small", {}, `${pt.total ? "보내지 않은" : "이 기기에만 있는"} 건물은 그대로 둡니다: ${pt.extra.slice(0, 5).join(", ")}`));
      if (L.length) box.append(el("button", { class: "tf-mini", onclick: () => detail(pt, ko) }, `바뀐 내용 ${L.length}건 자세히 보기`));
    }
    const opts = !pt.local || none ? [["merge", "받기", ""], ["skip", "받지 않기", ""]] : [["merge", "합치기", "양쪽 것을 모두 살리고, 같은 것은 나중에 고친 쪽"], ["over", "덮어쓰기", `${ko} 내용으로 바꿈`], ["skip", "받지 않기", "이 기기 그대로"]];
    const row = el("div", { class: "tf-opts" }), paintO = () => row.querySelectorAll("button").forEach((x) => { x.classList.toggle("on", x.dataset.v === acts[k]); x.setAttribute("aria-pressed", x.dataset.v === acts[k]); });
    row.append(...opts.map(([v, t, s]) => el("button", { "data-v": v, class: v, onclick: () => { acts[k] = v; paintO(); } }, el("b", {}, t), s ? el("small", {}, s) : ""))); paintO(); box.append(row);
    return box;
  }
  function detail(pt, ko) {
    overlay((b, close) => { b.classList.add("tf-sheet");
      const box = el("div", { class: "tf-list" }), many = pt.blds.length > 1;
      for (const [w, t] of [["them", `${ko}에서 바뀐 것`], ["me", "이 기기에서 바뀐 것 (덮어쓰면 사라짐)"]]) for (const bl of pt.blds) {
        const L = bl.lines.filter((x) => x.who === w).sort((a, c) => Object.keys(OPS).indexOf(a.op) - Object.keys(OPS).indexOf(c.op)); if (!L.length) continue;
        box.append(el("div", { class: "tf-dh" }, `${many ? bl.name + " — " : ""}${t} · ${countTxt(count(L)[w])}`), ...L.slice(0, 300).map((x) => el("div", { class: "tf-line" }, el("b", { class: "tf-tag " + x.op }, OPS[x.op]), el("div", {}, el("b", {}, x.t), x.sheet ? el("small", {}, " " + x.sheet) : "", x.d || x.both ? el("p", {}, (x.both ? "⚠ 양쪽 수정 · " : "") + x.d) : ""))));
        if (L.length > 300) box.append(el("small", {}, `… 외 ${L.length - 300}건`));
      }
      b.append(el("h3", {}, `바뀐 내용 — ${pt.name}`), el("p", { class: "small" }, "→ 뒤가 고친 뒤의 값입니다."), box, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기"))); });
  }

  // ------------------------------------------------------------------ 받은 파일 표시
  function when(iso) { const d = new Date(iso); if (isNaN(d)) return ""; const p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear() === new Date().getFullYear() ? "" : d.getFullYear() + "-"}${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; }
  // 어플 · PC 에서 마지막으로 받은 날 → [글, …] 최근 것부터
  function lastRx(p) { const m = {}; for (const r of p.rx || []) if (KO[r.k] && !m[r.k]) m[r.k] = r; return Object.values(m).sort((a, b) => (a.at < b.at ? 1 : -1)).map((r) => `${ICON[r.k]} ${KO[r.k]}에서 받음 ${when(r.at)}`); }
  const badges = (p) => { const L = lastRx(p); return L.length ? el("div", { class: "tf-badges" }, ...L.map((t) => el("span", {}, t))) : ""; };
  const rxCard = (p) => { const L = lastRx(p); return L.length ? el("button", { class: "tf-rx", onclick: () => history(p) }, el("span", {}, ...L.map((t) => el("b", {}, t))), el("small", {}, "받은 파일 ›")) : ""; };
  async function history(p) {
    const back = []; for (const b of p.buildings) { const u = await IDB.get("undo:" + b.id); if (u && u.bytes) back.push([b, u]); }
    overlay((b, close) => { b.classList.add("tf-sheet");
      b.append(el("h3", {}, `받은 파일 — ${p.name}`), el("div", { class: "tf-list" }, ...(p.rx || []).map((r) => el("div", { class: "tf-line" }, el("div", {}, el("b", {}, `${ICON[r.k] || "↺"} ${when(r.at)}${KO[r.k] ? ` · ${KO[r.k]}에서` : ""} · ${r.act}`), el("p", {}, [r.dev, r.who, r.txt].filter(Boolean).join(" · ")), r.f ? el("small", {}, r.f) : "")))),
        el("div", { class: "btns" }, back.length ? el("button", { class: "b gray", onclick: async () => {
          if (window.LV && LV.active()) { alert("팀원과 함께 조사하는 중입니다. 방을 나온 뒤 되돌리세요."); return; }
          if (!confirm(`마지막으로 받기 전 조사로 되돌릴까요?\n${back.map(([x, u]) => `· ${x.name} (${when(u.saved)} 받기 전)`).join("\n")}\n\n받은 뒤 이 기기에서 한 작업도 함께 없어집니다.`)) return;
          close(); await withBusy("되돌리는 중…", () => undo(p)); toast("받기 전으로 되돌렸습니다", 3000); } }, "↺ 받기 전으로 되돌리기") : "", el("span", { class: "sp" }), el("button", { class: "b ok", onclick: close }, "닫기"))); });
  }
  async function undo(p) {
    const cur = S.cur, V = PJ.view, view = { pid: V.pid, bid: V.bid }; await flush();
    const prev = S.db ? { bytes: S.db.export(), name: S.fileName, changed: S.changed } : null; let mine = false;
    for (const b of p.buildings) { const u = await IDB.get("undo:" + b.id); if (!u || !u.bytes) continue;
      await openBytes(new Uint8Array(u.bytes), u.name, { pid: p.id, bid: b.id }); PJ.summarize(); await persistNow(); await del("undo:" + b.id); if (cur && cur.bid === b.id) mine = true; }
    p.rx = [{ at: nowIso(), k: "undo", dev: "", who: inspector(), f: "", act: "되돌림", txt: "마지막으로 받기 전 조사로" }, ...(p.rx || [])].slice(0, 20);
    if (prev && !mine) { await openBytes(prev.bytes, prev.name, cur || undefined); S.changed = prev.changed; } else if (mine) { const v = await IDB.get("b:" + cur.bid); await openBytes(new Uint8Array(v.bytes), v.name, cur); }
    if (S.cur) await persistNow();
    HOME.show(); Object.assign(V, view); await PJ.saveNow(); PJ.render();
  }
  const bar = () => el("div", { class: "tf-bar" }, el("button", { onclick: () => sendDialog(true) }, "📤 전체 보내기"), el("button", { onclick: () => sendDialog(false) }, "☑ 선택 보내기"), el("button", { onclick: receive }, "📥 받기"));
  const forget = async (bid) => { await del("x:" + bid); await del("undo:" + bid); };
  { const i = $("#taskOpen"); if (i) i.onchange = (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) open(f); }; }
  return { EXT, diff, items, build, plan, apply, undo, send, sendDialog, receive, open, badges, rxCard, history, bar, forget, same, taskLines, count, unzip };
})();
window.TF = TF;
