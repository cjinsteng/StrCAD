// 기준확인 — 국가건설기준센터 OpenAPI (원문 받기)
//   CodeViewer : GET https://kcsc.re.kr/OpenApi/CodeViewer/{Type}/{Code}?key=…  → [{no, codeType, code, name, version, updateDate, list:[{sort, title, level, label, contents(HTML)}]}]
//   CodeList   : GET https://kcsc.re.kr/OpenApi/CodeList?key=…                  → [{codeType, code, fullCode, name, version, updateDate, listParentCodes}]
//   인증키는 저장소(공개)에 넣지 않습니다. 받는 길 (앞에서부터):
//     ① STR.kcsc(path)  — 메인 앱이 서버(Supabase Edge Function, 키는 Secrets)로 대신 받아 줌 (REQUESTS.md)
//     ② 이 기기에 저장한 인증키로 직접 받기 (내 기기 기준 › 인증키) — 사이트가 CORS 를 막으면 실패
"use strict";
window.CKCSC = (function () {
  const BASE = "https://kcsc.re.kr/OpenApi/";
  const num = (id) => id.replace(/^[A-Z]+\s*/, "").replace(/\s/g, "");

  async function call(path) {
    if (typeof STR.kcsc === "function") return STR.kcsc(path);           // ①
    const key = CDB.KV.kcscKey;
    if (!key) throw new Error("인증키가 없습니다 — [내 기기 기준 › 국가건설기준센터 인증키] 에 넣어 주세요");
    let r;
    try { r = await fetch(BASE + path + (path.includes("?") ? "&" : "?") + "key=" + encodeURIComponent(key)); }
    catch (e) { throw new Error("국가건설기준센터에 연결하지 못했습니다 (인터넷 또는 사이트 접근 제한). 앱 업데이트 뒤에는 서버를 거쳐 받습니다."); }
    if (!r.ok) throw new Error(`국가건설기준센터 응답 ${r.status}`);
    return r.json();
  }

  // HTML 정리: 스크립트 · on* 속성 빼고, 상대 주소는 kcsc.re.kr 로
  function clean(html) {
    const doc = new DOMParser().parseFromString(`<div>${html || ""}</div>`, "text/html");
    doc.querySelectorAll("script,style,iframe,object,embed,link,meta,form").forEach((n) => n.remove());
    doc.querySelectorAll("*").forEach((n) => {
      for (const a of [...n.attributes]) {
        if (/^on/i.test(a.name) || (/^(href|src)$/i.test(a.name) && /^\s*javascript:/i.test(a.value))) n.removeAttribute(a.name);
        else if (/^(src|href)$/i.test(a.name) && a.value.startsWith("/")) n.setAttribute(a.name, "https://kcsc.re.kr" + a.value);
      }
      if (n.tagName === "A") { n.setAttribute("target", "_blank"); n.setAttribute("rel", "noopener"); }
    });
    return doc.body.firstChild.innerHTML;
  }
  const text = (html) => new DOMParser().parseFromString(html, "text/html").body.textContent.replace(/\s+\n/g, "\n").trim();

  // 원문 받기 → 기기 저장용 문서 {id:"api:KDS 14 20 52", kind:"api", code, name, ver, upd, fetched, items:[{lv, lb, t, h}], pages:[항목 글], n}
  async function fetchCode(id) {
    const t = id.split(" ")[0];
    const res = await call(`CodeViewer/${t}/${num(id)}`);
    const x = Array.isArray(res) ? res[0] : res;
    if (!x || x.message) throw new Error(x && x.message ? x.message : "받은 내용이 없습니다");
    const list = (x.list || []).slice().sort((a, b) => a.sort - b.sort);
    const items = list.map((it) => ({ lv: it.level || 1, lb: it.label || "", t: it.title || "", h: clean(it.contents) }));
    return {
      id: "api:" + id, kind: "api", code: id, name: x.name || id, ver: x.version || "", upd: (x.updateDate || "").slice(0, 10),
      fetched: new Date().toISOString().slice(0, 10), items, pages: items.map((i) => `${i.t}\n${text(i.h)}`), n: items.length,
      size: JSON.stringify(items).length,
    };
  }

  // 목록 새로 받기 → {id: {v, u}} (새 개정판 알림용)
  async function fetchList() {
    const res = await call("CodeList");
    const out = {};
    for (const x of res || []) out[`${x.codeType} ${(String(x.code).match(/\d\d/g) || []).join(" ")}`] = { v: x.version || "", u: (x.updateDate || "").slice(0, 10), n: x.name };
    return out;
  }

  return { fetchCode, fetchList, clean, text, num };
})();
