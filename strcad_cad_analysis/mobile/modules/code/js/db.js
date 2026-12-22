// 기준확인 — 기기 저장 (IndexedDB "strcad-code")
//   kv    : 즐겨찾기 · 최근 · 메모 · 설정 (key → value)
//   docs  : 가져온 기준 PDF 의 정보 + 쪽별 글 + 조항 목록 (id → {id, code, name, ver, size, added, pages:[글], clauses:[{no,t,p}]})
//   blobs : 가져온 PDF 원본 (id → ArrayBuffer)
"use strict";
window.CDB = (function () {
  let dbp = null;
  function open() {
    if (!dbp) dbp = new Promise((res, rej) => {
      const r = indexedDB.open("strcad-code", 1);
      r.onupgradeneeded = () => { const d = r.result; for (const s of ["kv", "docs", "blobs"]) if (!d.objectStoreNames.contains(s)) d.createObjectStore(s); };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
    return dbp;
  }
  async function tx(store, mode, fn) {
    const d = await open();
    return new Promise((res, rej) => {
      const t = d.transaction(store, mode), s = t.objectStore(store);
      const q = fn(s);
      t.oncomplete = () => res(q && "result" in q ? q.result : undefined);
      t.onerror = () => rej(t.error);
    });
  }
  const get = (store, k) => tx(store, "readonly", (s) => s.get(k));
  const put = (store, k, v) => tx(store, "readwrite", (s) => s.put(v, k));
  const del = (store, k) => tx(store, "readwrite", (s) => s.delete(k));
  const all = (store) => tx(store, "readonly", (s) => s.getAll());

  // 자주 쓰는 kv 는 메모리에 같이 들고 있기
  const KV = { fav: [], recent: [], memo: {}, permit: "", kcscKey: "", apiList: null, marks: [], fontScale: 1, sideOff: false, sideTab: "thumb" };
  async function load() {
    try { for (const k of Object.keys(KV)) { const v = await get("kv", k); if (v !== undefined) KV[k] = v; } }
    catch (e) { console.warn("IndexedDB 못 엶", e); }
    return KV;
  }
  function save(k) { return put("kv", k, KV[k]).catch((e) => console.warn(e)); }
  return { open, get, put, del, all, KV, load, save };
})();
