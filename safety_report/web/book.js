"use strict";
/* 보고서 창: 왼쪽 장 목록 list() · 오른쪽 고른 장 side() · 파일 넣기 put() · 명령 run() */
const $ = s => document.querySelector(s), STATES = ["작업 전", "작성 중", "완료"];
let S = null, cur = null, busy = "", looked = false, addTo = "", tm = 0;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const part = id => S.parts.find(p => p.id === id), found = id => S.found[id] || [];
const mb = n => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
const pdf = p => p.last && /\.pdf$/i.test(p.last.name), ed = p => p.last && /\.(hwpx|pdf)$/i.test(p.last.name);     // 편집 창에서 여는 파일 (PDF 는 보기만)
const can = p => p.last && /\.(hwpx|pdf)$/i.test(p.last.name);

function say(t) { const e = $("#say"); e.textContent = t; e.classList.add("on"); clearTimeout(tm); tm = setTimeout(() => e.classList.remove("on"), Math.max(2600, t.length * 90)); }
async function call(url, body, raw) {
  const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "X-Strcad": "1" }, body: raw ? body : JSON.stringify(body) });
  const j = await r.json().catch(() => ({ error: "StrCAD 와 연결이 끊어졌습니다. 창을 다시 열어 주세요." }));
  if (!r.ok || j.error) throw new Error(j.error || "처리하지 못했습니다.");
  return j;
}
/* 명령 보내기.  wait = 하는 동안 보일 글 */
async function run(j, wait) {
  if (busy) return null;
  busy = wait || "처리 중…"; draw();
  try { const r = await call("/api/do", j); S = r; if (j.op === "look" || j.op === "fix") looked = true; return r; }
  catch (e) { say(e.message); return null; }
  finally { busy = ""; draw(); }
}

/* ---------------------------------------------- 그리기 */
function draw() { if (!S) return; top_(); list(); side(); }
function top_() {
  $("#task").textContent = S.task; $("#bld").textContent = S.building; document.title = "StrCAD 보고서 " + S.building;
  const n = STATES.map(s => S.parts.filter(p => p.state === s).length);
  $("#sum").innerHTML = `완료 <b>${n[2]}</b> · 작성 중 <b>${n[1]}</b> · 작업 전 <b>${n[0]}</b>`;
  $("#sv").textContent = busy || (S.bad.length ? S.bad[0] : ""); $("#look").disabled = !!busy; $("#zip").hidden = !S.parts.some(p => p.last);
}
function count(p) {
  if (!looked || !can(p)) return "";
  const n = found(p.id).length;
  return n ? `<span class="cnt">제안 ${n}건</span>` : `<span class="cnt z">찾은 것 없음</span>`;
}
function row(p) {
  const i = STATES.indexOf(p.state), b = p.mine === "edit" ? `<button class="p" data-a="send" data-id="${p.id}">보내기</button>` : "";
  return `<div class="r" data-a="pick" data-id="${p.id}"${cur === p.id ? " aria-current" : ""}><button class="nm" data-a="pick" data-id="${p.id}">${esc(p.name)}</button>
<select class="s s${i}" data-id="${p.id}" aria-label="${esc(p.name)} 상태">${STATES.map(s => `<option${s === p.state ? " selected" : ""}>${s}</option>`).join("")}</select>
<small class="w">${p.last ? esc(p.last.who + " · " + p.last.at.slice(5)) : ""}</small>${count(p) || "<span></span>"}
<span class="bt">${b}${p.last ? `<button data-a="${ed(p) ? "edit" : "open"}" data-id="${p.id}">열기</button>` : `<button data-a="add" data-id="${p.id}">파일 넣기</button>`}</span></div>`;
}
function list() {
  const y = $("#ls").scrollTop, f = document.activeElement, k = f && f.matches("#ls select.s") ? f.dataset.id : "";
  $("#ls").innerHTML = ["본보고서", "부록"].map(g => { const L = S.parts.filter(p => p.kind === g); return `<section><h2>${g}<small>${L.filter(p => p.state === "완료").length} / ${L.length} 완료</small></h2>${L.map(row).join("")}</section>`; }).join("");
  $("#ls").scrollTop = y;
  if (k) $(`#ls select.s[data-id="${k}"]`)?.focus();
}
function side() {
  const p = cur && part(cur), e = $("#sd");
  if (!p) { e.innerHTML = `<div class="emp">왼쪽에서 장을 고르면<br>검사 결과와 보낸 기록이 여기에 보입니다.</div>`; return; }
  if (document.activeElement && document.activeElement.id === "note") return;            // 메모를 쓰는 중
  const L = found(p.id), fx = L.map((x, n) => x.fix ? n : -1).filter(n => n >= 0);
  let h = `<h2>${esc(p.name)}</h2><div class="act">`;
  if (p.last) h += `${ed(p) ? `<button class="${p.mine === "edit" ? "" : "p"}" data-a="edit">${pdf(p) ? "이 창에서 보기" : "편집 창에서 고치기"}</button><button data-a="open">${pdf(p) ? "PDF 프로그램으로 열기" : "한글에서 열기"}</button>` : `<button class="${p.mine === "edit" ? "" : "p"}" data-a="open">열어서 고치기</button>`}${p.mine === "edit" ? `<button class="p" data-a="send">보내기</button>` : ""}<a class="b" href="/file?id=${encodeURIComponent(p.id)}">파일 받기</a>`;
  h += `<button data-a="add" data-id="${p.id}">${p.last ? "다른 파일로 바꾸기" : "파일 넣기"}</button></div>`;
  if (p.mine === "edit") h += `<div class="nt">고친 내용이 이 PC에만 있습니다. 다 고쳤으면 [보내기]를 누르세요. 한글에서 열어 두었으면 저장하고 닫은 뒤에 누르세요.<div class="act"><button data-a="drop">고친 것 버리기</button></div></div>`;
  if (can(p)) {
    h += `<h3>검사와 수정 제안</h3>`;
    if (!looked) h += `<p class="n">아직 검사하지 않았습니다.</p><div class="act"><button data-a="look">검사하기</button></div>`;
    else if (!L.length) h += `<p class="n">찾은 것이 없습니다. 문장의 뜻이나 공학적 판단은 검사하지 않습니다.</p>`;
    else {
      if (fx.length > 1) h += `<div class="act" style="margin:0 0 8px"><button data-a="fix" data-n="${fx.join()}">바로 고칠 수 있는 ${fx.length}건 모두 고치기</button></div>`;
      h += L.map((x, n) => `<div class="f"><div class="h"><span class="k">${esc(x.kind)}</span><small>${esc(x.at)}</small></div><dl><dt>지금</dt><dd>${esc(x.now)}</dd><dt>제안</dt><dd class="w">${esc(x.want)}</dd></dl><p class="n">${esc(x.why)}</p>${x.fix ? `<div class="act"><button data-a="fix" data-n="${n}">고치기</button></div>` : ""}</div>`).join("");
    }
  }
  h += `<h3>메모</h3><textarea id="note" aria-label="메모" placeholder="함께 작업하는 사람에게 남길 말">${esc(p.note)}</textarea>`;
  if (p.files.length) h += `<h3>보낸 기록</h3>` + p.files.map((f, i) => `<div class="v"><div>${esc(f.who)} · ${esc(f.at)}<br><small>${esc(f.why)} · ${mb(f.size)}</small></div><a class="b" href="/file?id=${encodeURIComponent(p.id)}&v=${f.v}">받기</a>${i ? `<button data-a="back" data-v="${f.v}">되돌리기</button>` : ""}</div>`).join("");
  e.innerHTML = h;
  e.querySelectorAll("button").forEach(b => { b.disabled = !!busy; });
}

/* ---------------------------------------------- 묻는 창 → 누른 단추의 값 */
function ask(html, btns) {
  const d = $("#dlg");
  d.innerHTML = html + `<div class="act">${btns.map(([v, t, c]) => `<button value="${v}" class="${c || ""}">${t}</button>`).join("")}</div>`;
  d.returnValue = ""; d.showModal();
  return new Promise(ok => { d.querySelectorAll(".act button").forEach(b => { b.onclick = () => d.close(b.value); }); d.onclose = () => ok(d.returnValue); });
}

/* ---------------------------------------------- 하는 일 */
async function look() { await run({ op: "look" }, "파일을 검사하고 있습니다…"); }
async function send(id) {
  let r = await run({ op: "send", id }, "보내는 중…");
  if (r && r.clash) {
    const a = await ask(`<h2>다른 사람이 먼저 보냈습니다</h2><p style="margin-top:8px">${esc(r.clash)}. 그대로 보내면 내 파일이 마지막 파일이 됩니다. 먼저 보낸 파일도 보낸 기록에 남습니다.</p>`, [["", "취소"], ["y", "내 파일로 보내기", "p"]]);
    if (a !== "y") return;
    r = await run({ op: "send", id, force: true }, "보내는 중…");
  }
  if (r) { say("보냈습니다. " + (r.toc || "")); await look(); }
}
async function put(files, id) {
  const left = []; let n = 0;
  if (busy || !files.length) return;
  for (const f of files) {
    busy = `넣는 중 ${++n} / ${files.length}: ${f.name}`; draw();
    try { const r = await call(`/api/upload?name=${encodeURIComponent(f.name)}&id=${encodeURIComponent(id || "")}`, f, true); if (r.unknown) left.push(f); } catch (e) { say(e.message); }
  }
  busy = ""; S = await call("/api/state"); draw();
  if (left.length) {
    const a = await ask(`<h2>어느 장의 파일인가요?</h2>` + left.map((f, i) => `<label>${esc(f.name)}<select id="w${i}"><option value="">넣지 않음</option>${S.parts.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select></label>`).join(""), [["", "취소"], ["y", "넣기", "p"]]);
    if (a === "y") for (const [f, k] of left.map((f, i) => [f, $("#w" + i).value])) if (k) { try { await call(`/api/upload?name=${encodeURIComponent(f.name)}&id=${encodeURIComponent(k)}`, f, true); } catch (e) { say(e.message); } }
  }
  await look();
}
document.addEventListener("click", async ev => {
  const b = ev.target.closest("[data-a]"); if (!b || ev.target.closest("select")) return;
  const a = b.dataset.a, id = b.dataset.id || cur;
  if (a === "pick") { cur = id; return draw(); }
  if (a === "look") return look();
  if (a === "add") { addTo = b.dataset.id || ""; $("#fi").multiple = !addTo; return $("#fi").click(); }
  if (a === "edit") { cur = id; draw(); const w = window.open("/edit?id=" + encodeURIComponent(id), "ed_" + id.replace(/\W/g, "_"), `popup,width=${Math.min(1600, screen.availWidth - 60)},height=${screen.availHeight - 80}`); if (w) w.focus(); else location.href = "/edit?id=" + encodeURIComponent(id); return; }
  if (a === "open") { cur = id; if (await run({ op: "open", id }, "여는 중…")) say("한글에서 고치고 저장한 뒤, 이 창에서 [보내기]를 누르세요."); }
  if (a === "send") return send(id);
  if (a === "drop") { if (await ask(`<h2>고친 것을 버릴까요?</h2><p style="margin-top:8px">보내지 않은 내용은 없어지고, 마지막으로 보낸 파일로 돌아갑니다.</p>`, [["", "취소"], ["y", "버리기", "p"]]) === "y") await run({ op: "drop", id }); }
  if (a === "back") { if (await run({ op: "back", id, v: +b.dataset.v })) { say("되돌렸습니다."); await look(); } }
  if (a === "fix" && await run({ op: "fix", id, ns: b.dataset.n.split(",").map(Number) }, "고치는 중…")) say("고쳤습니다. 보낸 기록에서 되돌릴 수 있습니다.");
});
document.addEventListener("change", ev => {
  const t = ev.target;
  if (t.matches("select.s")) run({ op: "state", id: t.dataset.id, v: t.value });
  if (t.id === "note") { const id = cur; t.blur(); run({ op: "note", id, v: t.value }); }
  if (t.id === "fi") { const L = [...t.files]; t.value = ""; put(L, addTo); }
});
let deep = 0;
const hasFile = e => [...(e.dataTransfer?.types || [])].includes("Files");
addEventListener("dragenter", e => { if (hasFile(e)) { deep++; document.body.classList.add("drop"); } });
addEventListener("dragleave", e => { if (hasFile(e) && --deep <= 0) { deep = 0; document.body.classList.remove("drop"); } });
addEventListener("dragover", e => { if (hasFile(e)) e.preventDefault(); });
addEventListener("drop", e => { if (!hasFile(e)) return; e.preventDefault(); deep = 0; document.body.classList.remove("drop"); const r = e.target.closest(".r"), L = [...e.dataTransfer.files]; put(L, L.length === 1 && r ? r.dataset.id : ""); });
/* 다른 사람이 보낸 것 · 한글에서 저장한 것을 알아채기 */
async function fresh() { if (busy || $("#dlg").open || document.hidden) return; try { const r = await call("/api/state"); if (busy || JSON.stringify(r) === JSON.stringify(S)) return; const v = x => x.parts.map(p => p.last && p.last.v).join(), more = looked && v(r) !== v(S); S = r; draw(); if (more) await look(); } catch (e) { /* 다음에 다시 */ } }
setInterval(() => fetch("/api/ping").catch(() => { }), 5000); setInterval(fresh, 6000); addEventListener("focus", fresh);
addEventListener("pagehide", () => navigator.sendBeacon("/api/bye"));
call("/api/state").then(r => { S = r; draw(); if (S.parts.some(can)) look(); }).catch(e => say(e.message));
