// StrCAD 정기점검 › 현장 사진 보고서 — 1 사진 찍기 → 2 사진 · 평가 → 3 초안 확인 → 한글 · 워드 파일
//   PREP.open(회차 id)                                  화면 열기
//   shoot() · take() · bring()                          연속 촬영 · 찍는 즉시 저장 · 사진첩에서 가져오기
//   putView() · tray() · itemCard()                     사진을 항목에 넣고 양호 · 보완 · 해당 없음 고르기
//   draftView() · paper() · opinion()                   보고서 미리보기 · 조사 결과와 결론 고치기
//   prevOf() · withOld() · share() · oldCard()            지난 회차의 보완 항목 이어받기 (조치됨 · 아직)
//   SAY · saySheet()                                    자주 쓰는 지적 문구 저장 · 고르기 (이 기기에)
//   conAuto() · infoSheet()                             표 아래 결론 자동 문구 · 보고서 정보(표지 · 제출문에 들어갈 값)
//   data() · model() · outSheet()                       보고서에 넣을 내용 모으기 · 파일 고르기 (내용 · 쪽은 report.js, 파일은 out.js)
//   사진과 초안은 store.js 가 이 기기에만 저장. 점검 항목과 문구는 forms.js
"use strict";

const PREP = (() => {
  const { T, S, h, wide, mdw, tag, chips, can, toast, sheet } = TU;
  const RT = ["양호", "보완", "해당 없음"], RC = { "양호": "g", "보완": "r", "해당 없음": "n" }, GAP = 2 * 60e3;      // 사진 사이가 2분 넘게 비면 다른 묶음
  let R = null;                                           // 열려 있는 보고서 {id, own, F, d, ph, view, cur, …}
  let box = null, job = Promise.resolve(), saveT = null;

  const item = (id) => R.F.items.find((x) => x.id === id), left = () => R.ph.filter((p) => !item(R.d.m[p.id]));
  // 이 항목의 사진. 따로 넣은 것이 없으면 '지난 보완' 칸에 넣은 조치 뒤 사진을 씀
  const shots = (id) => { const L = inIt(id); return L.length ? L : inIt("old-" + id); };
  const inIt = (id) => { const L = R.ph.filter((p) => R.d.m[p.id] === id), k = L.findIndex((p) => p.id === R.d.rep[id]); if (k > 0) L.unshift(...L.splice(k, 1)); return L; };      // 대표사진이 맨 앞
  const noPhoto = () => R.F.items.filter((x) => x.need && R.d.rate[x.id] !== "해당 없음" && shots(x.id).length < x.need), noRate = () => [...R.F.olds.filter((x) => !R.d.fix[x.src]), ...R.F.checks.filter((x) => !R.d.rate[x.id])];
  // 항목의 조사 결과: 양호 · 해당 없음 = 정해진 짧은 글, 보완 = 적은 내용 + '보완이 필요함'
  const auto = (x) => { const r = R.d.rate[x.id], n = (R.d.note[x.id] || "").trim(); return !r ? "" : r !== "보완" || !n ? x.say[r] : /보완|필요/.test(n) ? n : n.replace(/[.\s]+$/, "") + ". 보완이 필요함"; };
  const text = (x) => (R.d.my[x.id] != null ? R.d.my[x.id] : auto(x));
  // 결론: 표마다(c:표 id) · 종합결론(c:all) · 특별히 관리할 사항(c:care). 직접 고치지 않으면 평가에 맞춰 저절로 바뀜
  const secN = (k) => (k === "all" ? "종합결론" : k === "care" ? "특별히 관리할 사항" : R.F.secs.find((s) => s.id === k).n + " 결론");
  function conAuto(k) {
    if (k === "care") return R.F.care.join("\n");
    const s = R.F.secs.find((x) => x.id === k), L = s ? s.items : R.F.checks, by = (r) => L.filter((x) => R.d.rate[x.id] === r), g = by("양호"), b = by("보완"), n = by("해당 없음"), un = L.length - g.length - b.length - n.length, nm = (a) => a.map((x) => x.n).join(", "), o = [];
    if (un === L.length) return "";
    if (!s) { const d = round().data; o.push(`${[d.l, d.t].filter(Boolean).join(" ")}의 ${d.r || "이번"} 점검 결과, ${L.length}개 항목 가운데 ${[g.length ? `${g.length}개가 양호` : "", b.length ? `${b.length}개는 보완이 필요` : "", n.length ? `${n.length}개는 이번 점검에 해당하지 않음` : ""].filter(Boolean).join(", ")}한 것으로 조사되었습니다.`.replace("않음한", "않는")); o.push(b.length ? `보완이 필요한 항목은 ${nm(b)}입니다. 조치하고 확인한 뒤 작업을 진행해야 합니다.` : un ? "" : "전반적으로 양호하므로 지금의 안전관리 상태를 유지하기 바랍니다."); }
    else {
      if (g.length) o.push(g.length === L.length ? `${L.length}개 항목 모두 양호한 것으로 조사되었습니다.` : `${nm(g)} 항목은 양호한 것으로 조사되었습니다.`);
      for (const x of b) o.push(`${x.n} 항목은 보완이 필요합니다(${((R.d.my[x.id] || R.d.note[x.id] || x.say["보완"]).trim().replace(/[.\s]*(보완이 필요함)?[.\s]*$/, "") || x.say["보완"]).replace(/\n/g, " ")}). ${x.fix}해야 합니다.`.replace(/(함|음|갖춤|알림)해야/, (m, a) => ({ 갖춤: "갖춰야", 알림: "알려야" }[a] || m)));
      if (n.length) o.push(`${nm(n)} 항목은 이번 점검에 해당하지 않습니다.`);
    }
    if (un) o.push(`아직 평가하지 않은 항목이 ${un}개 있습니다.`); return o.filter(Boolean).join("\n");
  }
  // 점검 시기: 처음에는 회차를 보고 고르고(IFORM.guess), 화면에서 바꾸면 그 시기의 항목만 보임. 다른 시기에만 있는 항목의 사진은 [남은 사진]으로 감
  const stageOf = (x, d) => { const L = x.job ? T.rounds(x.job).filter((y) => y.data.l === x.data.l && y.data.t === x.data.t).sort((a, b) => a.data.i - b.data.i) : [x], i = L.findIndex((y) => y.id === x.id); return (d && d.stage) || IFORM.guess(x.data.l, L.length > 1 ? i : (parseInt(x.data.r, 10) || 1) - 1, L.length); };
  const formOf = (x, d) => IFORM.of(x.data.l, stageOf(x, d));
  // ---------------- 지난 회차 이어받기.  지난 회차 = 같은 공종 · 대상에서 바로 앞의 평가가 있는 회차
  //   보완 항목의 이름과 내용은 회차 자료(data.bad)로 팀이 같이 봄. 사진은 찍은 기기에만 있으므로 그 기기에서만 보임
  async function prevOf(x) {
    const L = x.job ? T.rounds(x.job).filter((y) => y.data.l === x.data.l && (y.data.t || "") === (x.data.t || "") && (y.data.i || 0) < (x.data.i || 0)).reverse() : [];
    for (const y of L) {
      const own = owner(y.id), d = await PST.draft(own), F = formOf(y, d), here = F && Object.keys(d.rate).length > 0; if (!here && !Array.isArray(y.data.bad)) continue;
      const bad = here ? badOf(F, d) : y.data.bad, ph = bad.length ? await PST.photos(own) : [];
      return { r: y.data.r || "지난 회차", act: y.data.act || y.data.plan || "", list: bad.map(([id, n, t]) => { const P = ph.filter((p) => d.m[p.id] === id || d.m[p.id] === "old-" + id), rep = d.rep || {}; return { src: id, n, was: t, pic: P.find((p) => p.id === rep[id]) || P.find((p) => d.m[p.id] === id) || P[0] || null }; }) };
    }
    return null;
  }
  const badOf = (F, d) => [...F.checks.filter((c) => d.rate[c.id] === "보완").map((c) => [c.id, c.n, String((d.my || {})[c.id] || d.note[c.id] || c.say["보완"]).trim().slice(0, 300)]), ...((d.kept || []).filter(([id]) => !F.checks.some((c) => c.id === id) && (d.fix || {})[id] === "아직"))];
  // 양식 앞에 지난 보완 항목을 붙임 (사진만 넣는 칸 + 조치됨 · 아직)
  function withOld(F, prev) { const olds = (prev ? prev.list : []).map((o) => Object.assign({}, o, { id: "old-" + o.src, q: "지난 지적: " + o.was, need: 0, ph: true, old: true })); return Object.assign({}, F, { olds, items: [...olds, ...F.items], tabs: olds.length ? [[`지난 회차(${prev.r}) 보완 항목`, olds], ...F.tabs] : F.tabs }); }
  const FIX = ["조치됨", "아직"];
  // 조치됨 = 이번 항목을 양호로, 아직 = 보완으로 (이미 고른 평가가 있으면 그대로). 모두 고르면 '이전 지적사항 조치' 항목도 채움
  function setFix(x, v) {
    if (mut((d) => {
      const same = d.fix[x.src] === v; if (same) delete d.fix[x.src]; else d.fix[x.src] = v; d.kept = R.F.olds.map((o) => [o.src, o.n, o.was]);
      const put = (id, r, note) => { const c = R.F.checks.find((k) => k.id === id), was = d.auto[id]; if (!c || (d.rate[id] && d.rate[id] !== was)) return; if (!r) { delete d.rate[id]; delete d.auto[id]; } else { d.rate[id] = d.auto[id] = r; delete d.my[id]; if (r === "보완" && note && (!d.note[id] || id === "bs-8")) d.note[id] = note; } };
      put(x.src, same ? "" : v === "아직" ? "보완" : "양호", x.was);
      const all = R.F.olds.map((o) => d.fix[o.src]); put("bs-8", all.every(Boolean) ? (all.includes("아직") ? "보완" : "양호") : "", R.F.olds.filter((o) => d.fix[o.src] === "아직").map((o) => o.n).join(", ") + " 조치가 남아 있음");
    })) paint();
  }
  // 다음 회차가 이어받도록 이번 보완 항목을 회차 자료에 남김 (평가를 시작한 뒤, 바뀌었을 때만)
  function share() { const x = round(); if (!x || x.sup || locked() || !Object.keys(R.d.rate).length || !(S.mode === "demo" || STR.canWork())) return; const L = badOf(R.F, R.d); if (JSON.stringify(L) !== JSON.stringify(x.data.bad)) T.edit(R.id, { data: { bad: L } }); }
  function setStage(k) { if (!mut((d) => { d.stage = k; })) { paint(); return; } R.F = withOld(formOf(round(), R.d), R.prev); if (!item(R.cur)) R.cur = R.F.checks[0].id; if (!R.oc.startsWith("c:") && !R.F.checks.some((c) => c.id === R.oc)) R.oc = R.F.checks[0].id; paint(); toast(`점검 시기: ${R.F.stageN} · 점검 항목 ${R.F.checks.length}개`); }
  const stageIn = (after) => h("div", { class: "stg" }, h("label", { for: "stgSel" }, "점검 시기"), h("select", { class: "in", id: "stgSel", disabled: locked(), onchange: (e) => { setStage(e.target.value); if (after) after(); } }, R.F.stages.map(([k, n]) => h("option", { value: k, selected: k === R.F.stage }, n))));
  const con = (k) => (R.d.con[k] != null ? R.d.con[k] : conAuto(k));
  const round = () => S.items.get(R.id), owner = (id) => (S.mode === "demo" ? "demo" : S.uid) + "|" + id;
  const locked = () => { const x = round(); return !x || x.data.rep >= 2 || !!x.data.del; };                // 검토 요청 뒤에는 보기만

  // ------------------------------------------------------------------ 열기 · 닫기 · 저장
  // cam = 열자마자 촬영 (업무홈의 [사진 찍기])
  async function open(id, cam) {
    const x = S.items.get(id), ok = x && IFORM.of(x.data.l); if (!ok) { if (x) toast("이 공종은 아직 사진 보고서 양식이 없습니다"); return; }
    const own = owner(id); let ph, d, prev;
    try { [ph, d, prev] = await Promise.all([PST.photos(own), PST.draft(own), prevOf(x)]); } catch (e) { toast("이 기기의 사진 저장소를 열지 못했습니다"); return; }
    if (R) close(); for (const k of ["con", "rep", "inf", "fix", "auto"]) d[k] = d[k] || {}; d.stage = stageOf(x, d); const F = withOld(formOf(x, d), prev), todo = [...F.olds.filter((i) => !d.fix[i.src]), ...F.checks.filter((i) => !d.rate[i.id])];
    R = { id, own, F, d, ph, prev, view: todo.length ? "put" : "draft", cur: (todo[0] || F.checks[0]).id, oc: F.checks[0].id, tray: "un", tab: "pv", hist: [], url: new Map(), img: new Map(), busy: 0 };
    box = h("div", { class: "pr", role: "dialog", "aria-modal": "true", "aria-label": "현장 사진 보고서" }); document.body.append(box); paint();
    for (const p of ph) if (p.raw) queue(() => settle(p));                                                    // 지난번에 다 줄이지 못한 사진
    if ((cam || !ph.length) && !locked()) shoot(); else if (F.olds.some((i) => !d.fix[i.src])) toast(`${prev.r}에서 보완 ${F.olds.length}건을 가져왔습니다`);
  }
  function close() { if (!R) return; flush(); share(); for (const u of R.url.values()) URL.revokeObjectURL(u); box.remove(); R = box = null; TU.draw(); }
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
  const lead1 = (x, p) => { if (mut((d) => { d.rep[x.id] = p.id; })) paint(); };                              // 대표사진 바꾸기
  const rate = (x, r) => { if (mut((d) => { if (d.rate[x.id] === r) delete d.rate[x.id]; else d.rate[x.id] = r; delete d.my[x.id]; delete d.auto[x.id]; })) paint(); };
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
    const files = await STR.camera({ title: to ? item(to).n : "현장 사진", need: to ? null : r.F.items.filter((x) => x.need && r.d.rate[x.id] !== "해당 없음" && !shots(x.id).length).map((x) => x.n),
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
      h("header", { class: "pr-top" }, h("button", { class: "bk", onclick: close }, "← 닫기"), h("div", { class: "g1" }, h("b", { class: "el" }, (T.jobOf(x) || { data: {} }).data.s || ""), h("small", { class: "el" }, T.rName(x.data) + " · " + R.F.stageN, " ", h("span", { class: "pr-busy", role: "status" }))),
        R.view === "draft" ? h("button", { class: "bt p mk", "aria-label": "보고서 파일 만들기", onclick: outSheet }, h("span", { class: "mkl" }, "보고서 "), "파일 만들기") : "",
        h("div", { class: "seg" }, [["shoot", "1 사진 찍기"], ["put", "2 사진 · 평가"], ["draft", "3 초안 확인"]].map(([k, t]) => h("button", { class: R.view === k ? "on" : "", "aria-pressed": String(R.view === k), onclick: () => (k === "shoot" ? shoot() : k === "draft" && R.view === "put" ? toDraft(R.cur) : go(k)) }, t)))),
      ro ? h("div", { class: "net" }, "검토를 요청했거나 끝난 보고서입니다. 볼 수만 있습니다.") : "",
      R.view === "put" ? putView() : draftView());
    box.querySelectorAll("[data-k]").forEach((e) => { const v = pos[e.dataset.k]; if (v) { e.scrollTop = v[0]; e.scrollLeft = v[1]; } });
    if (fk) { const n = box.querySelector(`[data-f="${fk}"]`); if (n) n.focus(); } tick();
  }
  // 사진 크게 보기 (넘기기 · 지우기)
  function big(list, i) {
    const old = box.querySelector(".pr-big"); if (old) old.remove(); if (!list.length) return; i = Math.max(0, Math.min(i, list.length - 1)); const p = list[i], nav = (d, t, c) => h("button", { class: "nav " + c, "aria-label": t, onclick: () => big(list, i + d) }, d < 0 ? "‹" : "›");
    const im = h("img", { src: src(p, true), alt: "현장 사진" }), it = item(R.d.m[p.id]); let x0 = null;
    const v = h("div", { class: "pr-big" }, h("div", { class: "row" }, h("button", { class: "bt", onclick: () => v.remove() }, "닫기"), h("div", { class: "g1" }, h("b", {}, `${i + 1} / ${list.length}`), h("small", {}, `${p.own !== R.own ? "지난 회차 사진" : hm(p.at)}${it ? " · " + it.n : ""}`)), it && !locked() && inIt(it.id)[0] !== p ? h("button", { class: "bt", onclick: () => { lead1(it, p); v.remove(); toast("대표사진으로 바꿨습니다"); } }, "대표사진으로") : "", locked() || p.own !== R.own ? "" : h("button", { class: "bt x", onclick: () => { if (!can() || !confirm("이 사진을 지울까요? 되돌릴 수 없습니다.")) return; mut((d) => { delete d.m[p.id]; }); drop(Object.assign(R, { drop: R.drop || new Set() }), p.id).then(() => { if (R) { paint(); const L = list.filter((q) => q !== p); if (L.length) big(L, i); } }); } }, "사진 지우기")), h("div", { class: "im" }, im, i ? nav(-1, "앞 사진", "l") : "", i < list.length - 1 ? nav(1, "다음 사진", "r") : ""));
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
  const rates = (x) => x.ph ? "" : h("div", { class: "rt", role: "group", "aria-label": x.n + " 평가" }, RT.map((r) => { const on = R.d.rate[x.id] === r; return h("button", { class: on ? "on c-" + RC[r] : "", "aria-pressed": String(on), onclick: () => rate(x, r) }, r); }));
  // 지난 보완 항목: 지난 사진 · 지적 내용 → 조치됐는지 고르기
  const oldCard = (x) => [h("div", { class: "old" }, x.pic ? h("button", { "aria-label": "지난 사진 크게 보기", onclick: () => big([x.pic], 0) }, pic(x.pic, "q")) : h("span", { class: "no" }, "지난 사진이", h("br"), "이 기기에 없음"), h("div", { class: "g1" }, h("small", { class: "mu" }, `${R.prev.r} 지적`), h("div", {}, x.was))), h("div", { class: "rt two", role: "group", "aria-label": x.n + " 조치 여부" }, FIX.map((v) => { const on = R.d.fix[x.src] === v; return h("button", { class: on ? "on c-" + (v === "아직" ? "r" : "g") : "", "aria-pressed": String(on), onclick: () => setFix(x, v) }, v === "아직" ? "아직 안 됨" : v); }))];
  // 자주 쓰는 지적 문구: {항목 id: [글, …]}. 이 기기에 사람마다 저장
  const SAY = { key: () => "insp.say." + (S.mode === "demo" ? "demo" : S.uid), get() { try { return JSON.parse(localStorage.getItem(this.key()) || "{}") || {}; } catch (e) { return {}; } }, set(o) { try { localStorage.setItem(this.key(), JSON.stringify(o)); return true; } catch (e) { fail(e); return false; } },
    add(id, t) { const o = this.get(), L = o[id] || (o[id] = []); if (L.includes(t)) { toast("이미 저장한 문구입니다"); return; } L.unshift(t); L.length = Math.min(L.length, 30); if (this.set(o)) toast("문구를 저장했습니다"); }, del(id, t) { const o = this.get(); o[id] = (o[id] || []).filter((y) => y !== t); if (!o[id].length) delete o[id]; this.set(o); } };
  // 고른 문구를 보완할 내용에 넣음 (이미 적은 글이 있으면 뒤에 이어서)
  const say = (x, t) => { if (mut((d) => { const n = (d.note[x.id] || "").trim(); d.note[x.id] = (!n ? t : n.includes(t) ? n : n.replace(/[.\s]*$/, "") + ". " + t).slice(0, 300); delete d.my[x.id]; })) paint(); };
  function saySheet(x) {
    sheet("자주 쓰는 지적 문구", ({ close: c, paint: again }) => {
      const O = SAY.get(), mine = O[x.id] || [], names = new Map(IFORM.FORMS.flatMap((f) => f.secs.flatMap((s) => s.rows.map((r) => [r[0], r[1]])))), others = Object.entries(O).filter(([k]) => k !== x.id).flatMap(([k, L]) => L.map((t) => [k, t])), now = (R.d.note[x.id] || "").trim();
      const li = (t, sub, id) => h("div", { class: "it" }, h("button", { class: "g1 sy", onclick: () => { c(); say(x, t); } }, h("b", {}, t), sub ? h("small", { class: "mu" }, sub) : ""), id ? h("button", { class: "bt x", "aria-label": t + " 문구 지우기", onclick: () => { SAY.del(id, t); again(); paint(); } }, "✕") : "");
      return { foot: h("button", { class: "bt", onclick: c }, "닫기"), body: [h("b", { style: "font-size:17px" }, x.n), now && !mine.includes(now) ? h("button", { class: "bt", style: "white-space:normal;text-align:left;padding:10px 14px", onclick: () => { SAY.add(x.id, now); again(); paint(); } }, `지금 적은 글 저장: ${now}`) : "",
        mine.length ? h("section", { class: "cd" }, h("h3", {}, "이 항목에서 저장한 문구"), mine.map((t) => li(t, "", x.id))) : h("div", { class: "mu" }, "보완할 내용을 적고 [문구 저장]을 누르면 다음부터 여기서 골라 넣을 수 있습니다."),
        h("section", { class: "cd" }, h("h3", {}, "기본 문구"), li(x.say["보완"])), others.length ? h("section", { class: "cd" }, h("h3", {}, "다른 항목에서 저장한 문구"), others.map(([k, t]) => li(t, names.get(k) || "", k))) : ""] };
    });
  }
  const sayRow = (x) => { const L = SAY.get()[x.id] || [], now = (R.d.note[x.id] || "").trim(); return h("div", { class: "says" }, L.slice(0, 4).filter((t) => !now.includes(t)).map((t) => h("button", { class: "bt", onclick: () => say(x, t) }, h("span", { class: "el" }, t))), h("button", { class: "bt", onclick: () => saySheet(x) }, "문구 고르기"), h("button", { class: "bt sv", style: now && !L.includes(now) ? "" : "display:none", onclick: () => { SAY.add(x.id, (R.d.note[x.id] || "").trim()); paint(); } }, "문구 저장")); };
  const noteIn = (x, k) => (R.d.rate[x.id] === "보완" ? [h("input", { class: "in", "data-f": k + x.id, "aria-label": x.n + " 보완할 내용", placeholder: "보완할 내용 (나중에 적어도 됩니다)", maxlength: 300, readonly: locked(), value: R.d.note[x.id] || "", oninput: (e) => { const v = e.target.value; mut((d) => { d.note[x.id] = v; delete d.my[x.id]; }, true); const b = e.target.parentNode.querySelector(".sv"); if (b) b.style.display = v.trim() && !(SAY.get()[x.id] || []).includes(v.trim()) ? "" : "none"; live(x); }, onblur: () => { if (R) flush(); } }), locked() ? "" : sayRow(x)] : "");
  const put1 = (x) => { const L = inIt(x.id); return h("div", { class: "pr-in", "data-k": "in" + x.id }, L.length ? L.map((p, i) => h("div", { class: "p1" }, h("button", { "aria-label": "사진 크게 보기", onclick: () => big(L, i) }, pic(p, "i")), !i && L.length > 1 ? h("span", { class: "rp" }, "대표") : "", h("button", { class: "rm", "aria-label": "이 항목에서 빼기", onclick: () => move([p.id], "") }, "×"))) : h("div", { class: "no" }, wide() ? "왼쪽 사진을 누르면 여기에 들어갑니다" : "아래 사진을 누르면 여기에 들어갑니다")); };
  const step = (n) => { const L = R.F.items, i = (L.indexOf(item(R.cur)) + n + L.length) % L.length; R.cur = L[i].id; paint(); show(); };
  const show = () => { const e = box.querySelector(".it2.on"); if (e) e.scrollIntoView({ block: "nearest" }); };      // 고른 항목이 화면 안에 다 보이게
  const tags = (x) => { const n = shots(x.id).length, r = R.d.rate[x.id], v = R.d.fix[x.src]; if (x.old) return v ? tag(v === "아직" ? "아직 안 됨" : v, v === "아직" ? "r" : "g") : tag("조치 확인 전", "y"); return [tag(`${n}장`, n ? "g" : x.need && r !== "해당 없음" ? "r" : "w"), x.ph ? "" : r ? tag(r, RC[r]) : tag("평가 전", "y")]; };
  function itemCard(x) {
    const on = x.id === R.cur;
    return h("div", { class: "it2" + (on ? " on" : "") }, h("button", { class: "hd2", "aria-expanded": String(on), onclick: () => { R.cur = x.id; paint(); show(); } }, h("span", { class: "g1" }, h("b", { class: "el" }, x.n), h("small", { class: "el mu" }, x.q)), tags(x)),
      on ? h("div", { class: "bd2" }, x.old ? oldCard(x) : "", put1(x), rates(x), noteIn(x, "n"), h("div", { class: "row" }, h("button", { class: "bt", onclick: () => shoot(x.id) }, "여기 바로 찍기"), h("span", { class: "sp" }), h("button", { class: "bt p", onclick: () => step(1) }, "다음 항목"))) : "");
  }
  function putView() {
    const a = noPhoto().length, b = noRate().length, x = item(R.cur);
    const foot = h("footer", { class: "pr-ft" }, tag(`사진 빠짐 ${a}`, a ? "r" : "g"), tag(`평가 전 ${b}`, b ? "y" : "g"), h("span", { class: "sp" }), h("button", { class: "bt", disabled: !R.hist.length, onclick: () => { const m = R.hist.pop(); if (mut((d) => { d.m = JSON.parse(m); for (const i of Object.keys(d.m)) if (!R.ph.some((p) => p.id === i)) delete d.m[i]; })) paint(); } }, "되돌리기"), h("button", { class: "bt p", onclick: () => toDraft(R.cur) }, "초안 보기"));
    if (!wide()) return h("div", { class: "pr-b col" }, h("section", { class: "pr-cur" }, h("div", { class: "row" }, h("button", { class: "bt sq", "aria-label": "앞 항목", onclick: () => step(-1) }, "‹"), h("button", { class: "g1 nm2", "aria-label": "항목 고르기", onclick: pickItem }, h("small", { class: "mu" }, x.old ? `지난 보완 ${R.F.items.indexOf(x) + 1} / ${R.F.olds.length} ▾` : `보고서 항목 ${R.F.items.indexOf(x) - R.F.olds.length + 1} / ${R.F.items.length - R.F.olds.length} ▾`), h("b", { class: "el" }, x.n)), h("button", { class: "bt p", onclick: () => step(1) }, "다음 ›")), x.old ? oldCard(x) : "", put1(x), rates(x), noteIn(x, "n")), tray(), foot);
    return h("div", { class: "pr-b" }, tray(), h("div", { class: "pr-r" }, h("div", { class: "pr-sc", "data-k": "items" }, stageIn(), R.F.tabs.map(([sec, L]) => [h("h3", {}, sec), L.map(itemCard)])), foot));
  }
  // 휴대폰: 항목 이름을 누르면 전체 목록
  function pickItem() { sheet("보고서 항목", ({ close: c, paint: again }) => ({ foot: [h("button", { class: "bt", onclick: () => { c(); shoot(R.cur); } }, "지금 항목 바로 찍기")], body: [stageIn(again), h("section", { class: "cd" }, R.F.items.map((x) => h("button", { class: "it", onclick: () => { R.cur = x.id; c(); paint(); } }, h("span", { class: "g1" }, h("b", {}, x.n)), tags(x))))] })); }

  // ------------------------------------------------------------------ 3 초안 확인
  const info = () => { const x = round(), d = x.data, j = (T.jobOf(x) || { data: {} }).data; return [["현장명", j.s || ""], ["점검 대상", [d.l, d.t].filter(Boolean).join(" ")], ["점검 회차", d.r || ""], ["점검일", d.act || d.plan || T.today()], ["작성자", (d.au || [])[1] || S.me.name]]; };
  const pics = () => R.F.items.flatMap((x) => inIt(x.id).map((p, i) => ({ p, cap: x.n, id: x.id, i })));
  // 보고서에 넣을 내용 → report.js
  function data() {
    const x = round(), d = x.data, j = (T.jobOf(x) || { data: {} }).data, boss = S.people.find((p) => p.lead), au = (d.au || [])[1] || S.me.name, mon = (m) => (m ? `${+m.slice(0, 4)}. ${+m.slice(5, 7)}.` : "");
    return { F: R.F, secs: R.F.secs.map((s) => ({ id: s.id, n: s.n, h: s.h, items: CK().filter((c) => c.sec === s.id) })), checks: CK(), con_: con, inf: Object.assign({ addr: j.addr || "", term: j.a ? `${mon(j.a)} ~ ${mon(j.b)}` : "" }, org(), R.d.inf),
      site: j.s || "", con: j.con || "", obj: [d.l, d.t].filter(Boolean).join(" "), r: d.r || "", when: R.F.when, act: d.act || d.plan || "", org: S.org && S.mode !== "demo" ? S.org : org().org || "", lead: boss ? boss.name : "", men: [au, ...T.names(d.w).filter((y) => y !== au && !(boss && y === boss.name))], view: inIt("x-view")[0], map: inIt("x-map")[0],
      prev: R.F.olds.length ? { r: R.prev.r, act: R.prev.act, list: R.F.olds.map((o) => ({ id: o.id, n: o.n, was: o.was, fix: R.d.fix[o.src] || "", before: o.pic, after: inIt(o.id)[0] || inIt(o.src)[0] })) } : null };
  }
  const CK = () => R.F.checks.map((c) => ({ id: c.id, no: c.no, n: c.n, sec: c.sec, fix: c.fix, rate: R.d.rate[c.id] || "", text: text(c), ph: R.d.rate[c.id] === "해당 없음" ? [] : shots(c.id) }));
  // 보고서에서 그 항목(또는 결론)이 있는 자리로 가서 잠깐 표시함
  function toDraft(id) {
    if (!/^(x|old)-/.test(id)) R.oc = id; go("draft", { tab: "pv" });
    const e = box.querySelector(`.pp [data-at="${id}"]`) || box.querySelector(`.pp [data-go="${id}"]`); if (!e) return;
    e.scrollIntoView({ block: "center" }); e.classList.add("here"); setTimeout(() => e.classList.remove("here"), 1800);
  }
  const pickRow = (id) => { if (/^(x|old)-/.test(id)) { go("put", { cur: id }); show(); return; } R.oc = id; R.tab = "op"; paint(); };
  function paper() {
    const M = REPORT.build(data()), ST = REPORT.ST, all = [...pics().map((v) => v.p), ...R.F.olds.map((o) => o.pic).filter(Boolean)], sty = (k) => { const [z, b, c, al, pre, post] = ST[k]; return `font-size:${(z / 10).toFixed(2)}em;font-weight:${b ? 700 : 400};${c ? `color:${c};` : ""}text-align:${al.toLowerCase()};margin:${pre}mm 0 ${post}mm`; };
    const cnt = new Map(), once = (q) => { const n = cnt.get(q) || 0; cnt.set(q, n + 1); return "p" + (n || ""); };                 // 같은 사진이 두 군데 나오면 <img> 도 따로
    const tap = (id) => (id ? { "data-go": id, class: id === R.oc ? "on" : "", onclick: (e) => { e.stopPropagation(); pickRow(id); } } : {});
    return h("div", { class: "pp" }, M.pages.map((P, i) => h("section", { "aria-label": `${i + 1}쪽` }, P.map((b) => b.k === "g" ? h("div", { style: `height:${b.h * (b.h > 10 ? 1.6 : 2.4)}px` }) : b.k === "p" ? h("div", Object.assign({ style: sty(b.s) }, tap(b.go)), b.x)
      : h("table", { class: b.line ? "" : "nl" }, h("colgroup", {}, b.W.map((w) => h("col", { style: `width:${w / REPORT.TW * 100}%` }))), h("tbody", {}, b.rows.map((r) => h("tr", Object.assign(tap(r.go), r.at ? { "data-at": r.at } : {}), r.c.map((c) => h("td", { "data-at": c.at || null, class: (c.bg ? (c.s === "ph" ? "sf" : "hb") : "") + (c.s === "tc" ? " nc" : "") + (c.img || (c.s === "ph" && c.h) ? " im" : ""), style: c.img || c.s === "ph" ? (c.h ? `height:${Math.round(c.h * 2.1)}px;text-align:center` : "") : sty(c.s || "td") + ";margin:0", onclick: c.go && !c.img ? (e) => { e.stopPropagation(); pickRow(c.go); } : null }, c.img ? h("button", { "aria-label": "사진 크게 보기", style: `height:${Math.round(c.h * 2.1)}px`, onclick: (e) => { e.stopPropagation(); big(all, all.indexOf(c.img)); } }, pic(c.img, once(c.img))) : c.x))))))), i ? h("div", { class: "pn" }, String(i + 1)) : "")));
  }
  // 글을 치는 동안에는 화면 전체를 다시 그리지 않고 미리보기만 잠시 뒤에 바꿈
  let lt = null; function live(x) { const a = x && box.querySelector(`[data-f="o${x.id}"]`); if (a && a !== document.activeElement) a.value = text(x); clearTimeout(lt); lt = setTimeout(() => { const p = R && box.querySelector(".pp"); if (p) p.replaceWith(paper()); }, 300); }
  const order = () => [...R.F.secs.flatMap((s) => [...s.items.map((x) => x.id), "c:" + s.id]), "c:all", "c:care"];
  function opinion() {
    const O = order(), at = Math.max(0, O.indexOf(R.oc)), id = O[at], ck = id.startsWith("c:") ? id.slice(2) : "", x = ck ? null : item(id), L = x ? shots(id) : [], mv = (n) => () => { R.oc = O[(at + n + O.length) % O.length]; paint(); }, bag = ck ? "con" : "my", key = ck || id, my = R.d[bag][key] != null, lab = ck ? "결론" : "조사 결과";
    return h("section", { class: "cd op2" }, h("div", { class: "row" }, h("button", { class: "bt sq", "aria-label": "앞 항목", onclick: mv(-1) }, "‹"), h("div", { class: "g1", style: "text-align:center" }, h("small", { class: "mu" }, x ? `점검 항목 ${x.no} / ${R.F.checks.length}` : "표 아래에 들어가는 글"), h("b", { class: "el", style: "display:block;font-size:17px" }, x ? x.n : secN(ck))), h("button", { class: "bt sq", "aria-label": "다음 항목", onclick: mv(1) }, "›")),
      x ? [L.length ? h("div", { class: "pr-in", "data-k": "op" + x.id }, L.map((p, i) => h("div", { class: "p1" }, h("button", { "aria-label": "사진 크게 보기", onclick: () => big(L, i) }, pic(p, "o")), !i && L.length > 1 ? h("span", { class: "rp" }, "대표") : ""))) : h("div", { class: "mu", style: "padding:9px 0 0" }, "넣은 사진이 없습니다."), rates(x), noteIn(x, "m")] : "",
      h("div", { class: "row", style: "min-height:44px;margin-top:8px" }, h("b", { id: "opl" }, lab), h("span", { class: "sp" }), my && !locked() ? h("button", { class: "bt", onclick: () => { if (mut((d) => { delete d[bag][key]; })) paint(); } }, "자동 문구로") : ""),
      h("textarea", { class: "in", "data-f": "o" + id, "aria-labelledby": "opl", rows: ck ? 8 : 3, maxlength: 1000, readonly: locked(), placeholder: "평가를 고르면 문구가 채워집니다. 직접 고칠 수도 있습니다", value: ck ? con(ck) : text(x), oninput: (e) => { const v = e.target.value, was = my || R.d[bag][key] != null; if (!mut((d) => { d[bag][key] = v; }, true)) return; live(); if (!was) paint(); }, onblur: () => { if (R) flush(); } }));
  }
  // ------------------------------------------------------------------ 보고서 정보: 표지 · 제출문 · 개요에 들어갈 값. 회사 값은 이 기기가 기억해 다음 보고서에도 씀
  const ORG = [["org", "점검기관 이름"], ["orgNo", "점검기관 등록번호"], ["orgAddr", "점검기관 주소"], ["ceo", "대표자"], ["licLead", "책임기술자 자격"], ["licAu", "작성자 자격"]], okey = () => "insp.org." + (S.mode === "demo" ? "demo" : S.uid);
  function org() { try { return JSON.parse(localStorage.getItem(okey()) || "{}") || {}; } catch (e) { return {}; } }
  const fields = () => [["date", "제출일", "date"], ["addr", "공사 위치"], ["client", "발주자"], ["term", "공사 기간"], ...R.F.spec, ...R.F.meas];
  const orgF = () => (S.org && S.mode !== "demo" ? ORG.slice(1) : ORG);
  const blanks = () => { const D = data().inf; return [...fields(), ...orgF()].filter(([k]) => !(D[k] || "").trim()).length; };
  function infoSheet() {
    const ro = locked(), D = data().inf, O = org(), f = ([k, l, ty], set) => TU.field(l, h("input", { class: "in", type: ty || "text", maxlength: 100, readonly: ro, value: D[k] || "", oninput: (e) => set(k, e.target.value) }));
    sheet("보고서 정보", ({ close: c }) => ({ submit: () => done(c), foot: h("button", { class: "bt p", type: "submit" }, "확인"), body: [h("div", { class: "nt" }, "비워 두면 보고서에 ○○○○로 나오고, 한글이나 워드에서 채울 수 있습니다."),
      h("b", {}, "이 보고서"), h("div", { class: "g2 one" }, fields().map((x) => f(x, (k, v) => mut((d) => { d.inf[k] = v; }, true)))), h("b", {}, "우리 회사 (다음 보고서에도 씁니다)"), h("div", { class: "g2 one" }, orgF().map((x) => f(x, (k, v) => { if (!can()) return; O[k] = v; try { localStorage.setItem(okey(), JSON.stringify(O)); } catch (e) { fail(e); } })))] }));
    const done = (c) => { c(); flush(); paint(); };
  }
  function draftView() {
    const A = noPhoto(), B = noRate(), old1 = (x) => x.old && B.includes(x), miss = R.F.items.filter((x) => A.includes(x) || B.includes(x));
    const chk = !miss.length ? h("div", { class: "nt c-g", style: "background:var(--cb);color:var(--ci)" }, "사진과 평가가 모두 들어갔습니다.") : h("section", { class: "cd miss" }, h("b", {}, `현장을 떠나기 전에 채워 주세요 (${miss.length})`), h("div", { class: "ml", "data-k": "miss" }, miss.map((x) => h("button", { class: "it", onclick: () => { go("put", { cur: x.id }); show(); } }, h("b", { class: "g1" }, x.n), h("span", { class: "tag c-r" }, old1(x) ? "조치 확인 전" : [A.includes(x) ? "사진" : "", B.includes(x) ? "평가" : ""].filter(Boolean).join(" · ") + " 없음"), h("span", { class: "go" }, "›")))));
    const un = left().length, rest = un ? h("div", { class: "mu" }, `넣지 않은 사진 ${un}장은 보고서에 나오지 않고 이 기기에 남아 있습니다.`) : "", n0 = blanks(), inf = h("button", { class: "bt inf0", onclick: infoSheet }, "보고서 정보", n0 ? tag(`빈칸 ${n0}`, "y") : tag("다 채움", "g")), to = h("button", { class: "bt p big2", onclick: () => toDraft(order().includes(R.oc) ? R.oc : order()[0]) }, "보고서 이동");
    if (!wide()) return h("div", { class: "pr-b col" }, h("div", { class: "pr-sc", "data-k": "dr" }, chk, inf, chips([["pv", "보고서 미리보기"], ["op", "조사 결과 · 결론"]], R.tab, (k) => { R.tab = k; paint(); }), R.tab === "pv" ? paper() : opinion(), rest), R.tab === "op" ? h("footer", { class: "pr-ft" }, to) : "");
    return h("div", { class: "pr-b" }, h("div", { class: "pr-l" }, h("div", { class: "row lh" }, h("b", {}, "보고서 미리보기"), h("span", { class: "mu" }, "줄을 누르면 오른쪽에서 고칩니다")), h("div", { class: "pr-sc", "data-k": "pp" }, paper())), h("div", { class: "pr-s" }, h("div", { class: "pr-sc", "data-k": "side" }, opinion(), inf, chk, rest), to));
  }

  // ------------------------------------------------------------------ 파일 만들기
  // 보고서 내용 + 사진을 보고서 크기로 줄인 것 {bytes, w, h, key}
  async function model(note) {
    const M = REPORT.build(data()), m = new Map(); let i = 0; for (const p of M.imgs) { note(`사진 ${++i} / ${M.imgs.length}`); const tall = p.h > p.w * 1.15, a = await PST.shrink(p.blob, tall ? 1600 : 1280, 0.85); m.set(p, { bytes: new Uint8Array(await a.blob.arrayBuffer()), w: a.w, h: a.h, key: p }); }
    return Object.assign(M, { pics: m });
  }
  // PC 프로그램(정기점검 최종보고서)용 자료: report.json + photos/.  받는 쪽 = inspection_report/draft.py (칸 이름을 바꾸면 거기도)
  //   v 3: 이 회차의 사진 전부(넣지 않은 사진 · 지난 회차 사진도) + 양식(항목 · 문구) + 평가와 직접 쓴 글.  PC 는 양식을 따로 갖지 않고 여기 담긴 것을 씀
  async function pcFiles(note) {
    const x = round(), D = data(), F = R.F, f = [], names = new Map(), L = [...R.ph, ...F.olds.map((o) => o.pic).filter((p) => p && !R.ph.includes(p))], pick = (o, ks) => Object.fromEntries(ks.map((k) => [k, o[k] == null ? "" : o[k]]));
    const photos = []; for (const p of L) { if (names.has(p.id)) continue; const n = `photos/${String(names.size + 1).padStart(3, "0")}.jpg`; names.set(p.id, n); if (note) note(`사진 ${names.size} / ${L.length}`); f.push([n, new Uint8Array(await p.blob.arrayBuffer())]); photos.push({ file: n, at: new Date(p.at).toISOString(), old: p.own !== R.own }); }
    const of = (id) => inIt(id).map((p) => names.get(p.id));
    const j = { format: "strcad-insp-report", v: 3, key: R.id, job: x.job || "", demo: S.mode === "demo", at: new Date().toISOString(), by: S.me.name, info: Object.fromEntries(info()),
      report: Object.assign(pick(D, ["site", "con", "obj", "r", "when", "act", "org", "lead"]), { men: D.men }), inf: D.inf,
      form: Object.assign(pick(F, ["id", "name", "stage", "stageN", "why", "basic"]), { spec: F.spec, meas: F.meas, sheets: F.sheets, temp: F.temp, care: F.care, refs: F.refs }),
      secs: F.secs.map((s) => ({ id: s.id, n: s.n, h: s.h })), checks: F.checks.map((c) => ({ id: c.id, no: c.no, sec: c.sec, n: c.n, q: c.q, fix: c.fix, say: c.say })),
      rate: R.d.rate, note: R.d.note, my: R.d.my, con: R.d.con, photos, put: Object.fromEntries(F.items.map((i) => [i.id, of(i.id)]).filter(([, a]) => a.length)),
      prev: D.prev ? { r: D.prev.r, act: D.prev.act, list: F.olds.map((o) => ({ id: o.src, n: o.n, was: o.was, fix: R.d.fix[o.src] || "", before: o.pic ? names.get(o.pic.id) : "" })) } : null };
    return [["report.json", new TextEncoder().encode(JSON.stringify(j, null, 1))], ...f];
  }
  function outSheet() {
    flush(); share(); let msg = "", busy = false; const miss = noPhoto().length + noRate().length;
    sheet("어떤 파일로 만들까요", ({ close: c, paint: again, fail: err }) => {
      const make = (ext, mime, fn) => async () => {
        if (busy) return; busy = true; msg = "만드는 중"; again(); const say = (t) => { msg = t; const e = document.getElementById("omsg"); if (e) e.textContent = t; };
        try { await job; const I = Object.fromEntries(info()), name = [I["현장명"], I["점검 대상"], I["점검 회차"], ext === "zip" ? "PC자료" : "보고서"].filter(Boolean).join("_").replace(/[\\/:*?"<>|]/g, "·") + "." + ext, bytes = await fn(say); say("파일을 여는 중"); await save(name, bytes, mime); busy = false; c(); }
        catch (e) { busy = false; msg = ""; again(); if (!/cancel/i.test((e && e.message) || "")) err("파일을 만들지 못했습니다: " + ((e && e.message) || e)); }
      };
      const o = (t, s, fn) => h("button", { class: "op o3", disabled: busy, onclick: fn }, h("span", {}, h("b", {}, t), h("small", { class: "mu" }, s)));
      return { body: [miss ? h("div", { class: "nt y" }, "빈 항목이 있습니다. 그대로 만들어도 됩니다.") : "",
        o("한글 파일", ".hwpx · 한글에서 이어서 고치기", make("hwpx", "application/hwp+zip", async (s) => IOUT.hwpx(await model(s)))),
        o("워드 파일", ".docx · 워드에서 이어서 고치기", make("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", async (s) => IOUT.docx(await model(s)))),
        o("PC 프로그램용 자료", ".zip · PC의 정기점검에서 최종보고서로 마무리하기", make("zip", "application/zip", async (s) => IOUT.zip(await pcFiles(s)))),
        h("div", { id: "omsg", role: "status", class: "mu" }, msg)], foot: h("button", { class: "bt", disabled: busy, onclick: c }, "닫기") };
    });
  }
  async function save(name, bytes, mime) { if (STR.saveFile) return STR.saveFile(name, bytes, mime); const a = h("a", { href: URL.createObjectURL(new Blob([bytes], { type: mime })), download: name.replace(/[\\/:*?"<>|]/g, "_") }); document.body.append(a); a.click(); a.remove(); }

  // ------------------------------------------------------------------ 보고서 창(app.js repSheet)에 들어가는 칸
  function card(x, go2) {
    const own = owner(x.id), s = h("small", { class: "mu" }, "사진은 이 기기에만 저장됩니다"), e = h("section", { class: "cd" }, h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, "현장 사진 보고서"), s), h("button", { class: "bt" + ((x.data.rep || 0) < 2 && !x.data.del ? " p" : ""), onclick: go2 }, (x.data.rep || 0) < 2 && !x.data.del ? "사진으로 쓰기" : "보기")));
    Promise.all([PST.count(own), PST.draft(own)]).then(([n, d]) => { if (!n) return; const F = formOf(x, d); s.textContent = `이 기기에 사진 ${n}장 · 평가 ${F.checks.filter((i) => d.rate[i.id]).length} / ${F.checks.length}`;
      if (x.data.del) e.append(h("button", { class: "more", onclick: () => { if (can() && confirm(`이 기기에 남은 사진 ${n}장을 지울까요?\n되돌릴 수 없습니다. 보고서 파일을 먼저 챙겨 두세요.`)) PST.wipe(own).then(() => { e.querySelector(".more").remove(); s.textContent = "이 기기에 사진이 없습니다"; toast("사진을 지웠습니다"); }).catch(fail); } }, "이 기기에서 사진 지우기")); }).catch(() => {});
    return e;
  }
  let w0 = wide(); window.addEventListener("resize", () => { if (R && wide() !== w0) paint(); w0 = wide(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && R && !document.querySelector(".sh")) back(); });
  return { open, back, card, get state() { return R; } };
})();
