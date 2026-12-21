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
  // 중복 정리: API 는 한 조항을 여러 줄(문단마다 같은 제목)로 주고, 본문 맨 앞에 제목 문단이 또 들어 있음
  //   → 같은 번호 · 제목이 이어지면 한 조항으로 묶고, 본문 안 제목 문단은 빼기. 이미 저장된 원문도 열 때 이 함수를 거침.
  const NORM = 2;   // 정리 규칙 판 — 규칙을 바꾸면 올리기 (받아 둔 원문도 다시 정리됨)
  const sq = (s) => (s || "").replace(/\s+/g, "");
  function normalize(items) {
    const out = [];
    for (const it of items || []) {
      const key = sq(it.t) || sq(it.lb);   // v2: 번호(label)가 (1) · (2) 처럼 달라도 제목이 같으면 한 조항
      const doc = new DOMParser().parseFromString(`<div>${it.h || ""}</div>`, "text/html").body.firstChild;
      // 제목과 글이 같은 문단(또는 '1.1 적용범위' 만 있는 줄)은 빼기
      [...doc.children].forEach((n) => { const t = sq(n.textContent); if (t && (t === sq(it.t) || t === sq(it.lb + it.t) || t === sq(it.lb + " " + it.t))) n.remove(); });
      if (!doc.children.length && sq(doc.textContent) === sq(it.t)) doc.textContent = "";
      const h = doc.innerHTML.trim();
      const last = out[out.length - 1];
      if (last && last.key === key) { if (h) last.h += h; continue; }
      out.push({ key, lv: it.lv, lb: (it.t.match(/^[\d.]+/) || [it.lb])[0], t: it.t, h });
    }
    return out.map(({ key, ...r }) => r);
  }
  const text = (html) => new DOMParser().parseFromString((html || "").replace(/<\/(p|div|li|tr|h\d)>|<br\s*\/?>/gi, "$&\n"), "text/html").body.textContent.replace(/\s+\n/g, "\n").trim();

  // 원문 받기 → 기기 저장용 문서 배열 (응답에 판이 여러 개 오면 판마다 하나씩)
  //   {id:"api:KDS 14 20 52@2024", kind:"api", code, name, ver, upd, fetched, items:[{lv, lb, t, h}], pages:[조항 글], n, norm:1}
  function toDoc(id, x) {
    const list = (x.list || []).slice().sort((a, b) => a.sort - b.sort);
    const raw = list.map((it) => ({ lv: it.level || 1, lb: it.label || "", t: it.title || "", h: clean(it.contents) }));
    return finish({ id: `api:${id}@${x.version || ""}`, kind: "api", code: id, name: x.name || id, ver: x.version || "", upd: (x.updateDate || "").slice(0, 10),
      fetched: new Date().toISOString().slice(0, 10), items: normalize(raw), norm: NORM });
  }
  function finish(d) { d.pages = d.items.map((i) => `${i.t}\n${text(i.h)}`); d.n = d.items.length; d.size = JSON.stringify(d.items).length; return d; }
  // 예전에 저장한 원문(중복 정리 전)도 열 때 정리
  function upgrade(d) { if (d.kind !== "api" || d.norm === NORM) return false; d.items = normalize(d.items); d.norm = NORM; if (!d.id.includes("@")) d.newId = `api:${d.code}@${d.ver}`; finish(d); return true; }
  async function fetchCode(id) {
    const t = id.split(" ")[0];
    const res = await call(`CodeViewer/${t}/${num(id)}`);
    const xs = (Array.isArray(res) ? res : [res]).filter((x) => x && !x.message && x.list);
    if (!xs.length) { const m = (Array.isArray(res) ? res[0] : res) || {}; throw new Error(m.message || "받은 내용이 없습니다"); }
    return xs.map((x) => toDoc(id, x));
  }

  // 목록 새로 받기 → {id: {v, u}} (새 개정판 알림용)
  async function fetchList() {
    const res = await call("CodeList");
    const out = {};
    for (const x of res || []) out[`${x.codeType} ${(String(x.code).match(/\d\d/g) || []).join(" ")}`] = { v: x.version || "", u: (x.updateDate || "").slice(0, 10), n: x.name };
    return out;
  }

  // 사이트에서 보기: https://www.kcsc.re.kr/standardCode/viewer/KDS%2014%2020%2010:2022-01-10 (날짜 = 그 판 제·개정일)
  const siteUrl = (code, date) => `https://www.kcsc.re.kr/standardCode/viewer/${encodeURIComponent(code)}${date ? ":" + date : ""}`;
  return { siteUrl, fetchCode, fetchList, clean, text, num, normalize, upgrade, sq };
})();
