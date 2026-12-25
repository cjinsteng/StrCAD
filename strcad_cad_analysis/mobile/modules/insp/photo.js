// StrCAD 정기점검 › 현장 사진 보고서 — 1 사진 찍기 → 2 사진 · 평가 → 3 초안 확인 → 한글 · 워드 파일
//   PREP.open(회차 id)                                  화면 열기
//   shoot() · take() · bring()                          연속 촬영 · 찍는 즉시 저장 · 사진첩에서 가져오기
//   putView() · tray() · itemCard()                     사진을 항목에 넣고 양호 · 보완 · 해당 없음 고르기
//   draftView() · paper() · opinion()                   보고서 미리보기 · 검토의견 고치기
//   model() · outSheet()                                파일에 넣을 내용 모으기 · 파일 고르기 (파일 만들기는 out.js)
//   사진과 초안은 store.js 가 이 기기에만 저장. 점검 항목과 문구는 forms.js
"use strict";

const PREP = (() => {
  const { T, S, h, wide, mdw, tag, chips, can, toast, sheet } = TU;
  const RT = ["양호", "보완", "해당 없음"], RC = { "양호": "g", "보완": "r", "해당 없음": "n" }, GAP = 2 * 60e3;      // 사진 사이가 2분 넘게 비면 다른 묶음
  let R = null;                                           // 열려 있는 보고서 {id, own, F, d, ph, view, cur, …}
  let box = null, job = Promise.resolve(), saveT = null;

  const item = (id) => R.F.items.find((x) => x.id === id), inIt = (id) => R.ph.filter((p) => R.d.m[p.id] === id), left = () => R.ph.filter((p) => !item(R.d.m[p.id]));
  const noPhoto = () => R.F.items.filter((x) => x.need && R.d.rate[x.id] !== "해당 없음" && inIt(x.id).length < x.need), noRate = () => R.F.items.filter((x) => !R.d.rate[x.id]);
  const auto = (x) => { const r = R.d.rate[x.id]; return !r ? "" : x.say[r] + (r === "보완" && (R.d.note[x.id] || "").trim() ? "\n" + R.d.note[x.id].trim() : ""); };
  const text = (x) => (R.d.my[x.id] != null ? R.d.my[x.id] : auto(x));
  const round = () => S.items.get(R.id), owner = (id) => (S.mode === "demo" ? "demo" : S.uid) + "|" + id;
  const locked = () => { const x = round(); return !x || x.data.rep >= 2 || !!x.data.del; };                // 검토 요청 뒤에는 보기만

  // ------------------------------------------------------------------ 열기 · 닫기 · 저장
  async function open(id) {
    const x = S.items.get(id), F = x && IFORM.of(x.data.l); if (!F) return;
    const own = owner(id); let ph, d;
    try { [ph, d] = await Promise.all([PST.photos(own), PST.draft(own)]); } catch (e) { toast("이 기기의 사진 저장소를 열지 못했습니다"); return; }
    if (R) close();
    R = { id, own, F, d, ph, view: Object.keys(d.rate).length === F.items.length ? "draft" : "put", cur: (F.items.find((i) => !d.rate[i.id]) || F.items[0]).id, oc: F.items[0].id, tray: "un", tab: "pv", hist: [], url: new Map(), img: new Map(), busy: 0 };
    box = h("div", { class: "pr", role: "dialog", "aria-modal": "true", "aria-label": "현장 사진 보고서" }); document.body.append(box); paint();
    for (const p of ph) if (p.raw) queue(() => settle(p));                                                    // 지난번에 다 줄이지 못한 사진
    if (!ph.length && !locked()) shoot();
  }
  function close() { if (!R) return; flush(); for (const u of R.url.values()) URL.revokeObjectURL(u); box.remove(); R = box = null; TU.draw(); }
  function back() { if (!R) return false; const v = box.querySelector(".pr-big"); if (v) v.remove(); else if (R.view === "draft") go("put"); else close(); return true; }
  const go = (v, o) => { Object.assign(R, o || {}, { view: v }); paint(); };
  const fail = (e) => toast(e && e.name === "QuotaExceededError" ? "기기 저장 공간이 모자랍니다. 필요 없는 파일을 지워 주세요" : "저장하지 못했습니다. 다시 해 주세요");
  function flush() { if (!saveT) return; clearTimeout(saveT); saveT = null; Promise.resolve(PST.save(R.d)).catch(fail); }
  // 고치기: 뷰어 · 검토 중이면 막고, 바로 저장 (글을 치는 동안은 잠깐 모았다가)
  function mut(fn, slow) {
    if (locked()) { toast("검토를 요청한 보고서라 고칠 수 없습니다"); return false; } if (!can()) return false;
    fn(R.d); clearTimeout(saveT); saveT = setTimeout(flush, slow ? 400 : 0);
    const x = round(); if (x.data.act && !x.data.rep) T.edit(R.id, { data: { rep: 1 } });                     // 작성 전 → 작성 중
    return true;
  }
  const keep = () => { R.hist.push(JSON.stringify(R.d.m)); if (R.hist.length > 50) R.hist.shift(); };
  const move = (ids, to) => { if (mut((d) => { keep(); for (const i of ids) if (to) d.m[i] = to; else delete d.m[i]; })) paint(); };
  const rate = (x, r) => { if (mut((d) => { if (d.rate[x.id] === r) delete d.rate[x.id]; else d.rate[x.id] = r; delete d.my[x.id]; })) paint(); };
  window.addEventListener("pagehide", () => { if (R) flush(); });
  document.addEventListener("visibilitychange", () => { if (document.hidden && R) flush(); });

  // ------------------------------------------------------------------ 사진 찍기
  const queue = (fn) => { const r = R; if (r) { r.busy++; tick(); } job = job.then(fn).catch(fail).then(() => { if (r) { r.busy--; if (r === R) tick(); } }); return job; };
  const tick = () => { const e = box && box.querySelector(".pr-busy"); if (e) e.textContent = R.busy ? `사진 정리 중 ${R.busy}장` : ""; };
  // 저장된 원본을 줄여서 바꿔 넣음 (그 사이 지웠으면 그대로 둠)
  async function settle(p) { if (p.gone) return; const q = await PST.fit(p); if (p.gone) return; await PST.put(q); Object.assign(p, q); }
  // 한 장 받기: 원본부터 저장 → 줄이기
  function take(r, blobP, id, at) {
    return queue(async () => {
      const blob = await blobP; if (!blob || r.drop.has(id)) return;
      const p = { id, own: r.own, at, blob, th: null, w: 0, h: 0, raw: true };
      await PST.put(p); r.ph.push(p); r.ph.sort((a, b) => a.at - b.at || (a.id < b.id ? -1 : 1));
      try { await settle(p); } catch (e) { p.gone = true; r.ph.splice(r.ph.indexOf(p), 1); await PST.del(r.own, id); toast("읽을 수 없는 사진 한 장을 뺐습니다"); }
    });
  }
  async function drop(r, id) { r.drop.add(id); await queue(async () => { const i = r.ph.findIndex((p) => p.id === id); if (i >= 0) { r.ph[i].gone = true; r.ph.splice(i, 1); } await PST.del(r.own, id); }); }
  // to = 항목 id 를 주면 찍은 사진이 바로 그 항목으로
  async function shoot(to) {
    if (locked()) { toast("검토를 요청한 보고서라 고칠 수 없습니다"); return; } if (!can()) return;
    const r = R; r.drop = r.drop || new Set(); const got = [];
    const files = await STR.camera({ title: to ? item(to).n : "현장 사진", need: to ? null : r.F.items.filter((x) => x.need && r.d.rate[x.id] !== "해당 없음" && !inIt(x.id).length).map((x) => x.n),
      onShot: (b, id, at) => { got.push(id); take(r, b, id, at); }, onDrop: (id) => { got.splice(got.indexOf(id), 1); drop(r, id); }, onSys: () => pickFiles(true, to) });
    if (r !== R) return;
    if (files === null) { r.noCam = true; toast("앱 안 카메라를 쓸 수 없습니다. [기본 카메라]나 [사진 가져오기]를 써 주세요"); paint(); return; }
    await job; if (r !== R) return; if (to && got.length) move(got, to); else { if (got.length) mut(() => {}); paint(); }
  }
  // 기본 카메라 앱(cam) · 사진첩에서 여러 장 가져오기
  function pickFiles(cam, to) {
    if (locked()) { toast("검토를 요청한 보고서라 고칠 수 없습니다"); return; } if (!can()) return; const r = R; r.drop = r.drop || new Set();
    const inp = h("input", { type: "file", accept: "image/*", multiple: !cam, capture: cam ? "environment" : null, style: "display:none" }); document.body.append(inp);
    inp.addEventListener("cancel", () => inp.remove());
    inp.addEventListener("change", async () => { const L = [...inp.files]; inp.remove(); const ids = L.map((f, i) => `${Date.now().toString(36)}_f${i}`); L.forEach((f, i) => take(r, Promise.resolve(f), ids[i], f.lastModified || Date.now())); await job; if (r !== R) return; const ok = ids.filter((i) => r.ph.some((p) => p.id === i)); if (to && ok.length) move(ok, to); else { if (ok.length) mut(() => {}); paint(); } });
    inp.click();
  }

  // ------------------------------------------------------------------ 화면 틀
  const src = (p, big) => { const k = p.id + (big ? "b" : "t"); if (!R.url.has(k) || (p.raw === false && R.url.get(k + "r"))) { R.url.set(k, URL.createObjectURL(big || !p.th ? p.blob : p.th)); if (p.raw) R.url.set(k + "r", "x"); else R.url.delete(k + "r"); } return R.url.get(k); };
  // 사진이 수백 장이어도 누를 때마다 다시 읽지 않게 <img> 를 자리(w)마다 하나씩 두고 다시 씀
  const pic = (p, w, big) => { const k = w + p.id; let e = R.img.get(k); const u = src(p, big); if (!e) R.img.set(k, (e = h("img", { alt: "현장 사진", draggable: "false" }))); if (e.getAttribute("src") !== u) e.src = u; return e; };
  function paint() {
    if (!R) return; const x = round(); if (!x) { close(); return; }
    const pos = {}; box.querySelectorAll("[data-k]").forEach((e) => { pos[e.dataset.k] = [e.scrollTop, e.scrollLeft]; }); const f = document.activeElement, fk = f && box.contains(f) && f.dataset.f, ro = locked();
    box.replaceChildren(
      h("header", { class: "pr-top" }, h("button", { class: "bk", onclick: close }, "← 닫기"), h("div", { class: "g1" }, h("b", { class: "el" }, (T.jobOf(x) || { data: {} }).data.s || ""), h("small", { class: "el" }, T.rName(x.data), " ", h("span", { class: "pr-busy", role: "status" }))),
        h("div", { class: "seg" }, [["shoot", "1 사진 찍기"], ["put", "2 사진 · 평가"], ["draft", "3 초안 확인"]].map(([k, t]) => h("button", { class: R.view === k ? "on" : "", "aria-pressed": String(R.view === k), onclick: () => (k === "shoot" ? shoot() : go(k)) }, t)))),
      ro ? h("div", { class: "net" }, "검토를 요청했거나 끝난 보고서입니다. 볼 수만 있습니다.") : "",
      R.view === "put" ? putView() : draftView());
    box.querySelectorAll("[data-k]").forEach((e) => { const v = pos[e.dataset.k]; if (v) { e.scrollTop = v[0]; e.scrollLeft = v[1]; } });
    if (fk) { const n = box.querySelector(`[data-f="${fk}"]`); if (n) n.focus(); } tick();
  }
  // 사진 크게 보기 (넘기기 · 지우기)
  function big(list, i) {
    const old = box.querySelector(".pr-big"); if (old) old.remove(); if (!list.length) return; i = Math.max(0, Math.min(i, list.length - 1)); const p = list[i], nav = (d, t, c) => h("button", { class: "nav " + c, "aria-label": t, onclick: () => big(list, i + d) }, d < 0 ? "‹" : "›");
    const im = h("img", { src: src(p, true), alt: "현장 사진" }), it = item(R.d.m[p.id]); let x0 = null;
    const v = h("div", { class: "pr-big" }, h("div", { class: "row" }, h("button", { class: "bt", onclick: () => v.remove() }, "닫기"), h("div", { class: "g1" }, h("b", {}, `${i + 1} / ${list.length}`), h("small", {}, `${hm(p.at)}${it ? " · " + it.n : ""}`)), locked() ? "" : h("button", { class: "bt x", onclick: () => { if (!can() || !confirm("이 사진을 지울까요? 되돌릴 수 없습니다.")) return; mut((d) => { delete d.m[p.id]; }); drop(Object.assign(R, { drop: R.drop || new Set() }), p.id).then(() => { if (R) { paint(); const L = list.filter((q) => q !== p); if (L.length) big(L, i); } }); } }, "사진 지우기")), h("div", { class: "im" }, im, i ? nav(-1, "앞 사진", "l") : "", i < list.length - 1 ? nav(1, "다음 사진", "r") : ""));
    v.addEventListener("pointerdown", (e) => { x0 = e.clientX; }); v.addEventListener("pointerup", (e) => { if (x0 != null && Math.abs(e.clientX - x0) > 60) big(list, i + (e.clientX < x0 ? 1 : -1)); x0 = null; });
    box.append(v);
  }
  const hm = (at) => { const d = new Date(at), t = (n) => String(n).padStart(2, "0"); return `${t(d.getHours())}:${t(d.getMinutes())}`; };
  // 짧게 누르면 tap, 길게 누르면 크게 보기
  function press(e, tap, long) { let t = null, done = false, x = 0, y = 0; const off = () => { clearTimeout(t); t = null; }; e.addEventListener("pointerdown", (v) => { done = false; x = v.clientX; y = v.clientY; off(); t = setTimeout(() => { done = true; long(); }, 450); }); e.addEventListener("pointermove", (v) => { if (Math.hypot(v.clientX - x, v.clientY - y) > 10) off(); }); for (const k of ["pointerup", "pointercancel", "pointerleave"]) e.addEventListener(k, off); e.addEventListener("contextmenu", (v) => v.preventDefault()); e.addEventListener("click", () => { if (!done) tap(); done = false; }); return e; }

  // ------------------------------------------------------------------ 2 사진 · 평가
  const groups = () => { const G = []; let last = null; for (const p of R.ph) { if (!last || p.at - last.at > GAP) G.push([]); G[G.length - 1].push(p); last = p; } return G; };
  function tray() {
    const un = left(), G = groups().map((g) => [g, g.filter((p) => R.tray === "all" || !item(R.d.m[p.id]))]).filter((x) => x[1].length), all = G.flatMap((x) => x[1]), lab = (g) => { const a = hm(g[0].at), b = hm(g[g.length - 1].at); return a === b ? a : `${a} ~ ${b}`; };
    return h("section", { class: "pr-tray" }, h("div", { class: "row" }, chips([["un", `남은 사진 ${un.length}`], ["all", `전체 ${R.ph.length}`]], R.tray, (k) => { R.tray = k; paint(); }), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => shoot() }, "+ 찍기")),
      h("div", { class: "pr-sc", "data-k": "tray" }, R.noCam ? h("button", { class: "bt", onclick: () => pickFiles(true) }, "기본 카메라로 찍기") : "",
        G.map(([g, L]) => h("div", {}, h("div", { class: "row gh" }, h("b", {}, lab(g)), h("span", { class: "mu" }, `${L.length}장`), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => move(L.map((p) => p.id), R.cur) }, "묶음 모두 넣기")),
          h("div", { class: "pr-g" }, L.map((p) => { const t = R.d.m[p.id], it = item(t); return press(h("button", { class: "ph" + (t === R.cur ? " on" : it ? " in" : ""), "aria-label": `${hm(p.at)} 사진${it ? " · " + it.n : ""}` }, pic(p, "t"), it ? h("span", {}, it.n) : ""), () => move([p.id], t === R.cur ? "" : R.cur), () => big(all, all.indexOf(p))); })))),
        !R.ph.length ? h("div", { class: "emp" }, "아직 사진이 없습니다. [+ 찍기]로 현장 사진을 먼저 찍어 주세요.") : !all.length ? h("div", { class: "emp" }, "남은 사진이 없습니다.") : "",
        h("div", { class: "row wrap" }, h("button", { class: "bt", onclick: () => pickFiles(false) }, "사진첩에서 가져오기"), all.length ? h("span", { class: "mu" }, "사진을 길게 누르면 크게 보입니다") : "")));
  }
  const rates = (x) => h("div", { class: "rt", role: "group", "aria-label": x.n + " 평가" }, RT.map((r) => { const on = R.d.rate[x.id] === r; return h("button", { class: on ? "on c-" + RC[r] : "", "aria-pressed": String(on), onclick: () => rate(x, r) }, r); }));
  const noteIn = (x, k) => (R.d.rate[x.id] === "보완" ? h("input", { class: "in", "data-f": k + x.id, "aria-label": x.n + " 보완할 내용", placeholder: "보완할 내용 (나중에 적어도 됩니다)", maxlength: 300, readonly: locked(), value: R.d.note[x.id] || "", oninput: (e) => { const v = e.target.value; mut((d) => { d.note[x.id] = v; delete d.my[x.id]; }, true); live(x); }, onblur: () => { if (R) flush(); } }) : "");
  const put1 = (x) => { const L = inIt(x.id); return h("div", { class: "pr-in", "data-k": "in" + x.id }, L.length ? L.map((p, i) => h("div", { class: "p1" }, h("button", { "aria-label": "사진 크게 보기", onclick: () => big(L, i) }, pic(p, "i")), h("button", { class: "rm", "aria-label": "이 항목에서 빼기", onclick: () => move([p.id], "") }, "×"))) : h("div", { class: "no" }, wide() ? "왼쪽 사진을 누르면 여기에 들어갑니다" : "아래 사진을 누르면 여기에 들어갑니다")); };
  const step = (n) => { const L = R.F.items, i = (item(R.cur).i + n + L.length) % L.length; R.cur = L[i].id; paint(); show(); };
  const show = () => { const e = box.querySelector(".it2.on"); if (e) e.scrollIntoView({ block: "nearest" }); };      // 고른 항목이 화면 안에 다 보이게
  const tags = (x) => { const n = inIt(x.id).length, r = R.d.rate[x.id]; return [tag(`${n}장`, n ? "g" : x.need && r !== "해당 없음" ? "r" : "w"), r ? tag(r, RC[r]) : tag("평가 전", "y")]; };
  function itemCard(x) {
    const on = x.id === R.cur;
    return h("div", { class: "it2" + (on ? " on" : "") }, h("button", { class: "hd2", "aria-expanded": String(on), onclick: () => { R.cur = x.id; paint(); show(); } }, h("span", { class: "g1" }, h("b", { class: "el" }, x.n), h("small", { class: "el mu" }, x.q)), tags(x)),
      on ? h("div", { class: "bd2" }, put1(x), rates(x), noteIn(x, "n"), h("div", { class: "row" }, h("button", { class: "bt", onclick: () => shoot(x.id) }, "여기 바로 찍기"), h("span", { class: "sp" }), h("button", { class: "bt p", onclick: () => step(1) }, "다음 항목"))) : "");
  }
  function putView() {
    const a = noPhoto().length, b = noRate().length, x = item(R.cur);
    const foot = h("footer", { class: "pr-ft" }, tag(`사진 빠짐 ${a}`, a ? "r" : "g"), tag(`평가 전 ${b}`, b ? "y" : "g"), h("span", { class: "sp" }), h("button", { class: "bt", disabled: !R.hist.length, onclick: () => { const m = R.hist.pop(); if (mut((d) => { d.m = JSON.parse(m); for (const i of Object.keys(d.m)) if (!R.ph.some((p) => p.id === i)) delete d.m[i]; })) paint(); } }, "되돌리기"), h("button", { class: "bt p", onclick: () => go("draft") }, "초안 보기"));
    if (!wide()) return h("div", { class: "pr-b col" }, h("section", { class: "pr-cur" }, h("div", { class: "row" }, h("button", { class: "bt sq", "aria-label": "앞 항목", onclick: () => step(-1) }, "‹"), h("button", { class: "g1 nm2", "aria-label": "항목 고르기", onclick: pickItem }, h("small", { class: "mu" }, `보고서 항목 ${x.i + 1} / ${R.F.items.length} ▾`), h("b", { class: "el" }, x.n)), h("button", { class: "bt p", onclick: () => step(1) }, "다음 ›")), put1(x), rates(x), noteIn(x, "n")), tray(), foot);
    return h("div", { class: "pr-b" }, tray(), h("div", { class: "pr-r" }, h("div", { class: "pr-sc", "data-k": "items" }, R.F.secs.map(([sec]) => [h("h3", {}, sec), R.F.items.filter((i) => i.sec === sec).map(itemCard)])), foot));
  }
  // 휴대폰: 항목 이름을 누르면 전체 목록
  function pickItem() { sheet("보고서 항목", ({ close: c }) => ({ foot: [h("button", { class: "bt", onclick: () => { c(); shoot(R.cur); } }, "지금 항목 바로 찍기")], body: h("section", { class: "cd" }, R.F.items.map((x) => h("button", { class: "it", onclick: () => { R.cur = x.id; c(); paint(); } }, h("span", { class: "g1" }, h("b", {}, x.n)), tags(x)))) })); }

  // ------------------------------------------------------------------ 3 초안 확인
  const info = () => { const x = round(), d = x.data, j = (T.jobOf(x) || { data: {} }).data; return [["현장명", j.s || ""], ["점검 대상", [d.l, d.t].filter(Boolean).join(" ")], ["점검 회차", d.r || ""], ["점검일", d.act || d.plan || T.today()], ["작성자", (d.au || [])[1] || S.me.name]]; };
  const pics = () => R.F.items.flatMap((x) => inIt(x.id).map((p) => ({ p, cap: x.n }))).map((v, i) => ({ p: v.p, cap: `사진 ${i + 1}. ${v.cap}` }));
  const pickRow = (x) => { R.oc = x.id; R.tab = "op"; paint(); };
  function paper() {
    const P = pics();
    return h("div", { class: "pp" }, h("section", {}, h("h2", {}, "점검대상물의 평가"), h("table", {}, h("tbody", {}, info().map(([a, b]) => h("tr", {}, h("th", { scope: "row", style: "width:26%" }, a), h("td", {}, b))))),
      R.F.secs.map(([sec]) => [h("h3", {}, sec), h("table", {}, h("thead", {}, h("tr", {}, h("th", { style: "width:43%" }, "점검 항목"), h("th", { style: "width:17%" }, "평가"), h("th", {}, "검토의견"))), h("tbody", {}, R.F.items.filter((x) => x.sec === sec).map((x) => { const r = R.d.rate[x.id]; return h("tr", { class: x.id === R.oc ? "on" : "", onclick: () => pickRow(x) }, h("td", {}, x.q), h("td", { class: "rr" + (r ? " c-" + RC[r] : "") }, r || ""), h("td", { class: "op1", "data-op": x.id }, text(x) || h("span", { class: "mu" }, "평가를 고르면 채워집니다"))); })))])),
      h("section", {}, h("h2", {}, "현장조사 사진"), P.length ? h("div", { class: "ppg" }, P.map((v, i) => h("figure", {}, h("button", { "aria-label": v.cap + " 크게 보기", onclick: () => big(P.map((y) => y.p), i) }, pic(v.p, "p")), h("figcaption", {}, v.cap)))) : h("p", { class: "mu" }, "넣은 사진이 없습니다.")));
  }
  // 글을 치는 동안 화면 전체를 다시 그리지 않고 미리보기 · 검토의견 칸만 바꿈
  function live(x) { const c = box.querySelector(`[data-op="${x.id}"]`), a = box.querySelector(`[data-f="o${x.id}"]`); if (c) c.textContent = text(x); if (a && a !== document.activeElement) a.value = text(x); }
  function opinion() {
    const x = item(R.oc), L = inIt(x.id), mv = (n) => () => { const A = R.F.items; R.oc = A[(x.i + n + A.length) % A.length].id; paint(); }, my = R.d.my[x.id] != null;
    return h("section", { class: "cd op2" }, h("div", { class: "row" }, h("button", { class: "bt sq", "aria-label": "앞 항목", onclick: mv(-1) }, "‹"), h("div", { class: "g1", style: "text-align:center" }, h("small", { class: "mu" }, `검토의견 ${x.i + 1} / ${R.F.items.length}`), h("b", { class: "el", style: "display:block;font-size:17px" }, x.n)), h("button", { class: "bt sq", "aria-label": "다음 항목", onclick: mv(1) }, "›")),
      L.length ? h("div", { class: "pr-in", "data-k": "op" + x.id }, L.map((p, i) => h("div", { class: "p1" }, h("button", { "aria-label": "사진 크게 보기", onclick: () => big(L, i) }, pic(p, "o"))))) : h("div", { class: "mu", style: "padding:9px 0 0" }, "넣은 사진이 없습니다."), rates(x), noteIn(x, "m"),
      h("div", { class: "row", style: "min-height:44px;margin-top:8px" }, h("b", { id: "opl" }, "검토의견"), h("span", { class: "sp" }), my && !locked() ? h("button", { class: "bt", onclick: () => { if (mut((d) => { delete d.my[x.id]; })) paint(); } }, "자동 문구로") : ""),
      h("textarea", { class: "in", "data-f": "o" + x.id, "aria-labelledby": "opl", rows: 4, maxlength: 1000, readonly: locked(), placeholder: "평가를 고르면 문구가 채워집니다. 직접 고칠 수도 있습니다", value: text(x), oninput: (e) => { const v = e.target.value, was = R.d.my[x.id] != null; if (!mut((d) => { d.my[x.id] = v; }, true)) return; live(x); if (!was) paint(); }, onblur: () => { if (R) flush(); } }));
  }
  function draftView() {
    const A = noPhoto(), B = noRate(), miss = R.F.items.filter((x) => A.includes(x) || B.includes(x));
    const chk = !miss.length ? h("div", { class: "nt c-g", style: "background:var(--cb);color:var(--ci)" }, "사진과 평가가 모두 들어갔습니다.") : h("section", { class: "cd miss" }, h("b", {}, `현장을 떠나기 전에 채워 주세요 (${miss.length})`), h("div", { class: "ml", "data-k": "miss" }, miss.map((x) => h("button", { class: "it", onclick: () => { go("put", { cur: x.id }); show(); } }, h("b", { class: "g1" }, x.n), h("span", { class: "tag c-r" }, [A.includes(x) ? "사진" : "", B.includes(x) ? "평가" : ""].filter(Boolean).join(" · ") + " 없음"), h("span", { class: "go" }, "›")))));
    const un = left().length, rest = un ? h("div", { class: "mu" }, `넣지 않은 사진 ${un}장은 보고서에 나오지 않고 이 기기에 남아 있습니다.`) : "", out = h("button", { class: "bt p big2", onclick: outSheet }, "보고서 파일 만들기");
    if (!wide()) return h("div", { class: "pr-b col" }, h("div", { class: "pr-sc", "data-k": "dr" }, chk, chips([["pv", "보고서 미리보기"], ["op", "검토의견"]], R.tab, (k) => { R.tab = k; paint(); }), R.tab === "pv" ? paper() : opinion(), rest), h("footer", { class: "pr-ft" }, out));
    return h("div", { class: "pr-b" }, h("div", { class: "pr-l" }, h("div", { class: "row lh" }, h("b", {}, "보고서 미리보기"), h("span", { class: "mu" }, "줄을 누르면 오른쪽에서 고칩니다")), h("div", { class: "pr-sc", "data-k": "pp" }, paper())), h("div", { class: "pr-s" }, h("div", { class: "pr-sc", "data-k": "side" }, opinion(), chk, rest), out));
  }

  // ------------------------------------------------------------------ 파일 만들기
  // 파일에 넣을 내용. 사진은 보고서 크기로 줄여서 {bytes, w, h, cap}
  async function model(note) {
    const P = pics(), out = []; for (let i = 0; i < P.length; i++) { note(`사진 ${i + 1} / ${P.length}`); const a = await PST.shrink(P[i].p.blob, 1280, 0.85); out.push({ bytes: new Uint8Array(await a.blob.arrayBuffer()), w: a.w, h: a.h, cap: P[i].cap }); }
    return { title: "점검대상물의 평가", info: info(), secs: R.F.secs.map(([sec]) => ({ n: sec, rows: R.F.items.filter((x) => x.sec === sec).map((x) => [x.q, R.d.rate[x.id] || "", text(x)]) })), pics: out };
  }
  // PC 프로그램용 자료: 보고서에 넣은 사진 + report.json (항목별 평가 · 의견 · 사진 이름)
  async function pcFiles() {
    const P = pics(), f = [], names = new Map(); for (let i = 0; i < P.length; i++) { const n = `photos/${String(i + 1).padStart(3, "0")}.jpg`; names.set(P[i].p.id, n); f.push([n, new Uint8Array(await P[i].p.blob.arrayBuffer())]); }
    const j = { format: "strcad-insp-report", v: 1, form: R.F.id, info: Object.fromEntries(info()), items: R.F.items.map((x) => ({ id: x.id, sec: x.sec, q: x.q, rate: R.d.rate[x.id] || "", note: R.d.note[x.id] || "", text: text(x), photos: inIt(x.id).map((p) => ({ file: names.get(p.id), at: new Date(p.at).toISOString() })) })) };
    return [["report.json", new TextEncoder().encode(JSON.stringify(j, null, 1))], ...f];
  }
  function outSheet() {
    flush(); let msg = "", busy = false; const miss = noPhoto().length + noRate().length;
    sheet("어떤 파일로 만들까요", ({ close: c, paint: again, fail: err }) => {
      const make = (ext, mime, fn) => async () => {
        if (busy) return; busy = true; msg = "만드는 중"; again(); const say = (t) => { msg = t; const e = document.getElementById("omsg"); if (e) e.textContent = t; };
        try { await job; const I = Object.fromEntries(info()), name = [I["현장명"], I["점검 대상"], I["점검 회차"], ext === "zip" ? "PC자료" : "보고서"].filter(Boolean).join("_") + "." + ext, bytes = await fn(say); say("파일을 여는 중"); await save(name, bytes, mime); busy = false; c(); }
        catch (e) { busy = false; msg = ""; again(); if (!/cancel/i.test((e && e.message) || "")) err("파일을 만들지 못했습니다: " + ((e && e.message) || e)); }
      };
      const o = (t, s, fn) => h("button", { class: "op o3", disabled: busy, onclick: fn }, h("span", {}, h("b", {}, t), h("small", { class: "mu" }, s)));
      return { body: [miss ? h("div", { class: "nt y" }, "빈 항목이 있습니다. 그대로 만들어도 됩니다.") : "",
        o("한글 파일", ".hwpx · 한글에서 이어서 고치기", make("hwpx", "application/hwp+zip", async (s) => IOUT.hwpx(await model(s)))),
        o("워드 파일", ".docx · 워드에서 이어서 고치기", make("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", async (s) => IOUT.docx(await model(s)))),
        o("PC 프로그램용 자료", ".zip · 사진과 평가를 그대로 옮기기", make("zip", "application/zip", async () => IOUT.zip(await pcFiles()))),
        h("div", { id: "omsg", role: "status", class: "mu" }, msg)], foot: h("button", { class: "bt", disabled: busy, onclick: c }, "닫기") };
    });
  }
  async function save(name, bytes, mime) { if (STR.saveFile) return STR.saveFile(name, bytes, mime); const a = h("a", { href: URL.createObjectURL(new Blob([bytes], { type: mime })), download: name.replace(/[\\/:*?"<>|]/g, "_") }); document.body.append(a); a.click(); a.remove(); }

  // ------------------------------------------------------------------ 보고서 창(app.js repSheet)에 들어가는 칸
  function card(x, go2) {
    const own = owner(x.id), F = IFORM.of(x.data.l), s = h("small", { class: "mu" }, "사진은 이 기기에만 저장됩니다"), e = h("section", { class: "cd" }, h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, "현장 사진 보고서"), s), h("button", { class: "bt" + ((x.data.rep || 0) < 2 && !x.data.del ? " p" : ""), onclick: go2 }, (x.data.rep || 0) < 2 && !x.data.del ? "사진으로 쓰기" : "보기")));
    Promise.all([PST.count(own), PST.draft(own)]).then(([n, d]) => { if (!n) return; s.textContent = `이 기기에 사진 ${n}장 · 평가 ${F.items.filter((i) => d.rate[i.id]).length} / ${F.items.length}`;
      if (x.data.del) e.append(h("button", { class: "more", onclick: () => { if (can() && confirm(`이 기기에 남은 사진 ${n}장을 지울까요?\n되돌릴 수 없습니다. 보고서 파일을 먼저 챙겨 두세요.`)) PST.wipe(own).then(() => { e.querySelector(".more").remove(); s.textContent = "이 기기에 사진이 없습니다"; toast("사진을 지웠습니다"); }).catch(fail); } }, "이 기기에서 사진 지우기")); }).catch(() => {});
    return e;
  }
  let w0 = wide(); window.addEventListener("resize", () => { if (R && wide() !== w0) paint(); w0 = wide(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && R && !document.querySelector(".sh")) back(); });
  return { open, back, card, get state() { return R; } };
})();
