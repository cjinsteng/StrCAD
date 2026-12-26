// StrCAD 정기점검 › 현장 사진 · 보고서 초안을 이 기기에 저장 (IndexedDB "strcad-insp")
//   photos {id, own, at(찍은 시각 ms), blob, th(작은 그림), w, h, raw}   raw = 아직 줄이지 않은 원본
//   drafts {own, m:{사진 id: 항목 id}, rate:{항목: 양호 · 보완 · 해당 없음}, note:{항목: 보완할 내용}, my:{항목: 직접 쓴 조사 결과}, con:{결론: 직접 쓴 글}, rep:{항목: 대표사진 id}, inf:{보고서 정보}, at}
//   own = "로그인한 사람|회차" → 한 기기를 여럿이 써도 섞이지 않음.  연습(예시)은 메모리에만 두고 저장하지 않음
"use strict";

const PST = (() => {
  const LONG = 2000, TH = 360;                              // 저장하는 사진 긴 변 · 목록용 작은 그림 (px)
  let dbp = null; const mem = { photos: new Map(), drafts: new Map() };
  const demo = (own) => own.startsWith("demo|");
  function db() {
    if (!dbp) dbp = new Promise((ok, no) => {
      const r = indexedDB.open("strcad-insp", 1);
      r.onupgradeneeded = () => { r.result.createObjectStore("photos", { keyPath: "id" }).createIndex("own", "own"); r.result.createObjectStore("drafts", { keyPath: "own" }); };
      r.onsuccess = () => { r.result.onversionchange = () => r.result.close(); ok(r.result); }; r.onerror = () => no(r.error);
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});      // 기기가 자리를 비우려고 지우지 않게
    }).catch((e) => { dbp = null; throw e; });
    return dbp;
  }
  // 쓰기가 끝까지 된 뒤에 돌아옴 (자리가 모자라면 오류)
  async function tx(store, mode, fn) { const d = await db(); return new Promise((ok, no) => { const t = d.transaction(store, mode), r = fn(t.objectStore(store)); t.oncomplete = () => ok(r && r.result); t.onerror = t.onabort = () => no(t.error || new Error("저장하지 못했습니다")); }); }
  const photos = async (own) => { const L = demo(own) ? [...mem.photos.values()].filter((p) => p.own === own) : await tx("photos", "readonly", (s) => s.index("own").getAll(own)); return L.sort((a, b) => a.at - b.at || (a.id < b.id ? -1 : 1)); };
  const put = (p) => (demo(p.own) ? void mem.photos.set(p.id, p) : tx("photos", "readwrite", (s) => s.put(p)));
  const del = (own, id) => (demo(own) ? void mem.photos.delete(id) : tx("photos", "readwrite", (s) => s.delete(id)));
  const count = async (own) => (demo(own) ? (await photos(own)).length : tx("photos", "readonly", (s) => s.index("own").count(own)));
  const draft = async (own) => (demo(own) ? mem.drafts.get(own) : await tx("drafts", "readonly", (s) => s.get(own))) || { own, m: {}, rate: {}, note: {}, my: {} };      // con · rep · inf 는 여는 쪽(photo.js open)이 채움
  const save = (d) => { const v = JSON.parse(JSON.stringify(Object.assign(d, { at: Date.now() }))); return demo(d.own) ? void mem.drafts.set(d.own, v) : tx("drafts", "readwrite", (s) => s.put(v)); };
  async function wipe(own) { for (const p of await photos(own)) await del(own, p.id); }

  // 사진을 긴 변 max 로 줄인 JPEG → {blob, w, h}.  휴대폰 사진의 돌림 정보도 반영됨
  async function shrink(blob, max, q) {
    const im = await createImageBitmap(blob, { imageOrientation: "from-image" }), k = Math.min(1, max / Math.max(im.width, im.height)), w = Math.max(1, Math.round(im.width * k)), h = Math.max(1, Math.round(im.height * k));
    const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, w, h); g.drawImage(im, 0, 0, w, h); im.close();
    const b = await new Promise((ok) => c.toBlob(ok, "image/jpeg", q || 0.86)); c.width = c.height = 0; if (!b) throw new Error("사진을 읽지 못했습니다"); return { blob: b, w, h };
  }
  // 원본 → 저장용 + 작은 그림
  async function fit(p) { const a = await shrink(p.blob, LONG, 0.88), t = await shrink(a.blob, TH, 0.75); return Object.assign({}, p, { blob: a.blob, w: a.w, h: a.h, th: t.blob, raw: false }); }
  return { photos, put, del, count, draft, save, wipe, shrink, fit };
})();
