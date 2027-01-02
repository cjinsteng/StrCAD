"use strict";
/* 보고서 창: 작업자 줄 people() · 왼쪽 장 목록 list() · 오른쪽 고른 장 side() · 파일 넣기 put() · 명령 run() · 장 넣기 addPart() · 팀원 요청 invite() */
const $ = s => document.querySelector(s), STATES = ["작업 전", "작성 중", "완료"];
let gone = false, S = null, cur = null, busy = "", looked = false, addTo = "", tm = 0;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const part = id => S.parts.find(p => p.id === id), found = id => S.found[id] || [];
const mb = n => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
const pdf = p => p.last && /\.pdf$/i.test(p.last.name), ed = p => p.last && /\.(hwpx|pdf)$/i.test(p.last.name);     // 편집 창에서 여는 파일 (PDF 는 보기만)
const can = p => p.last && /\.(hwpx|pdf)$/i.test(p.last.name);

function say(t, ms) { const e = $("#say"); e.textContent = t; e.classList.add("on"); clearTimeout(tm); tm = setTimeout(() => e.classList.remove("on"), ms || Math.max(2600, t.length * 90)); }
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
function draw() { if (!S) return; top_(); people(); list(); side(); news(S.news.filter(x => x.kind !== "ask")); }
const news = newsBar({ hide: 0, can: x => x.k && part(x.k), go: x => { cur = x.k; draw(); $(`.r[data-id="${x.k}"]`)?.scrollIntoView({ block: "nearest" }); }, seen: async ids => { try { const r = await call("/api/do", { op: "seen", ids }); if (!busy) { S = r; draw(); } } catch (e) { say(e.message); } } });
const held = p => p.lock && !p.lock.me ? p.lock : null, mineTalk = p => p.talk.filter(t => !t.done && S.me.includes(t.to.id));       // 다른 사람이 수정 중 · 내가 아직 안 본 알림
function people() {
  const L = S.people, i = L.find(x => S.me.includes(x.id)), on = x => S.parts.filter(p => p.lock && p.lock.who === x.name).map(p => p.name);
  $("#pp").innerHTML = `<b>작업자</b>` + (L.length ? L.map(x => `<span class="ch${x.state === "in" ? "" : " q"}" title="${esc(x.state === "in" ? (on(x).length ? on(x).join(", ") + " 수정 중" : "참여 중") : x.by + " 님이 요청함")}">${esc(x.name)}${x.state === "in" ? "" : " · 요청함"}${x.state !== "in" && !S.me.includes(x.id) ? `<button data-a="uninvite" data-p="${esc(x.id)}" aria-label="${esc(x.name)} 요청 취소">×</button>` : ""}</span>`).join("") : "<small>아직 참여한 사람이 없습니다</small>")
    + `<span class="g"></span>${i && i.state === "asked" ? `<small>${esc(i.by)} 님이 함께 만들자고 요청했습니다</small>` : ""}${i && i.state === "in" ? `<button data-a="quit">나가기</button>` : `<button class="p" data-a="join">참여</button>`}<button data-a="invite">요청</button>`;
}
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
<small class="w${held(p) ? " lk" : ""}">${p.lock ? esc(p.lock.me ? "내가 수정 중" : `${p.lock.who} 님 수정 중`) : p.last ? esc(p.last.who + " · " + p.last.at.slice(5)) : ""}</small><span class="cs">${mineTalk(p).length ? `<span class="cnt b">알림 ${mineTalk(p).length}</span>` : ""}${p.asks.length ? `<span class="cnt a">반영할 것 ${p.asks.length}</span>` : ""}${count(p)}</span>
<span class="bt">${b}${p.last ? `<button data-a="${ed(p) ? "edit" : "open"}" data-id="${p.id}"${held(p) && !pdf(p) ? ` disabled title="${esc(p.lock.who)} 님이 수정 중입니다"` : ""}>${held(p) && !pdf(p) ? "수정 중" : "열기"}</button>` : `<button data-a="add" data-id="${p.id}">파일 넣기</button>`}</span></div>`;
}
function list() {
  const y = $("#ls").scrollTop, f = document.activeElement, k = f && f.matches("#ls select.s") ? f.dataset.id : "";
  $("#ls").innerHTML = ["본보고서", "부록"].map(g => { const L = S.parts.filter(p => p.kind === g); return `<section><h2>${g}<small>${L.filter(p => p.state === "완료").length} / ${L.length} 완료</small><span class="g"></span><button data-a="addpart" data-k="${g}">${g === "부록" ? "부록 넣기" : "장 넣기"}</button></h2>${L.map(row).join("")}</section>`; }).join("")
    + (S.gone.length ? `<details class="gn"${gone ? " open" : ""}><summary>지운 것 ${S.gone.length}개</summary>${S.gone.map(g => `<div class="v"><div>${esc(g[2])}</div><button data-a="restore" data-id="${g[0]}">되살리기</button></div>`).join("")}</details>` : "");
  $("#ls .gn")?.addEventListener("toggle", e => { gone = e.target.open; });
  $("#ls").scrollTop = y;
  if (k) $(`#ls select.s[data-id="${k}"]`)?.focus();
}
function side() {
  const p = cur && part(cur), e = $("#sd");
  if (!p) { e.innerHTML = `<div class="emp">왼쪽에서 장을 고르면<br>검사 결과와 보낸 기록이 여기에 보입니다.</div>`; return; }
  if (document.activeElement && ["note", "tk"].includes(document.activeElement.id)) return;            // 메모를 쓰는 중
  const L = found(p.id), fx = L.map((x, n) => x.fix ? n : -1).filter(n => n >= 0);
  const o = held(p), busyNow = o && !pdf(p), K = ($("#tk") || {}).value || "", to = ($("#to") || {}).value || "";
  let h = `<h2>${esc(p.name)}</h2>`;
  if (o) h += `<div class="nt"><b>${esc(o.who)} 님이 수정 중입니다.</b> ${esc(o.at.slice(5))}부터${o.same ? " (다른 PC)" : ""}. 끝나면 열 수 있습니다. 마지막으로 보낸 파일은 [보기만 하기]로 볼 수 있습니다.${o.old ? `<div class="act"><button data-a="instead">대신 수정하기</button><small>오래 소식이 없습니다</small></div>` : ""}</div>`;
  h += `<div class="act">`;
  if (p.last && busyNow && can(p)) h += `<button class="p" data-a="view">보기만 하기</button>`;
  if (p.last && busyNow) h += `<a class="b" href="/file?id=${encodeURIComponent(p.id)}">파일 받기</a>`;
  else if (p.last) h += `${ed(p) ? `<button class="${p.mine === "edit" ? "" : "p"}" data-a="edit">${pdf(p) ? "이 창에서 보기" : "편집 창에서 고치기"}</button><button data-a="open">${pdf(p) ? "PDF 프로그램으로 열기" : "한글에서 열기"}</button>` : `<button class="${p.mine === "edit" ? "" : "p"}" data-a="open">열어서 고치기</button>`}${p.mine === "edit" ? `<button class="p" data-a="send">보내기</button>` : ""}<a class="b" href="/file?id=${encodeURIComponent(p.id)}">파일 받기</a>`;
  if (!busyNow) h += `<button data-a="add" data-id="${p.id}">${p.last ? "다른 파일로 바꾸기" : "파일 넣기"}</button>`;
  h += `<button data-a="rename">이름 바꾸기</button><button data-a="remove">목록에서 지우기</button></div>`;
  if (p.lock && p.lock.me && p.mine !== "edit") h += `<div class="nt">내가 수정 중이라 다른 사람은 열 수 없습니다.<div class="act"><button data-a="free">수정 끝내기</button></div></div>`;
  if (p.mine === "edit") h += `<div class="nt">고친 내용이 이 PC에만 있습니다. 다 고쳤으면 [보내기]를 누르세요. 한글에서 열어 두었으면 저장하고 닫은 뒤에 누르세요.<div class="act"><button data-a="drop">고친 것 버리기</button></div></div>`;
  if (p.asks.length) {
    const X = p.asks.filter(x => x.fix);
    h += `<h3>다른 장과 견줘 고칠 것</h3>` + (X.length > 1 && !busyNow ? `<div class="act" style="margin:0 0 8px"><button data-a="take" data-n="${X.map(x => x.id).join()}">${X.length}건 모두 반영</button></div>` : "")
      + p.asks.map(x => `<div class="f ak"><div class="h"><span class="k">${esc(x.src && part(x.src) ? part(x.src).name : "장 목록")}</span><small>${esc(x.who)} · ${esc(x.at.slice(5))}</small></div><dl><dt>지금</dt><dd>${esc(x.now)}</dd><dt>제안</dt><dd class="w">${esc(x.want)}</dd></dl><p class="n">${esc(x.why)}</p><div class="act">${x.fix && !busyNow ? `<button class="p" data-a="take" data-n="${x.id}">반영</button>` : ""}<button data-a="skip" data-n="${x.id}">${x.fix ? "안 함" : "확인"}</button></div></div>`).join("");
  }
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
  const P = S.people.filter(x => !S.me.includes(x.id));
  h += `<h3>특정 사람에게 알림 남기기</h3>` + (P.length ? `<div class="tk"><select id="to" aria-label="알릴 사람"><option value="">누구에게</option>${P.map(x => `<option value="${esc(x.id)}"${x.id === to ? " selected" : ""}>${esc(x.name)}</option>`).join("")}</select><textarea id="tk" aria-label="알릴 내용" placeholder="예: 3.2절 사진 번호를 확인해 주세요">${esc(K)}</textarea><button data-a="talk">알림 남기기</button></div>` : `<p class="n">함께 작업하는 사람이 아직 없습니다. 위의 [요청]으로 팀원을 부르면 그 사람에게 알림을 남길 수 있습니다.</p>`)
    + p.talk.map(t => `<div class="v${!t.done && S.me.includes(t.to.id) ? " me" : ""}"><div><b>${esc(t.from.name)} → ${esc(t.to.name)}</b> <small>${esc(t.at.slice(5))}${t.done ? " · 확인함" : ""}</small><br>${esc(t.text)}</div>${!t.done && S.me.includes(t.to.id) ? `<button data-a="ack" data-n="${t.id}">확인</button>` : ""}</div>`).join("");
  if (p.files.length) h += `<h3>보낸 기록</h3>` + p.files.map((f, i) => `<div class="v"><div>${esc(f.who)} · ${esc(f.at)}<br><small>${esc(f.why)} · ${mb(f.size)}</small></div><a class="b" href="/file?id=${encodeURIComponent(p.id)}&v=${f.v}">받기</a>${/\.hwpx$/i.test(f.name) && can(p) && (i || p.mine === "edit") ? `<button data-a="diff" data-v="${f.v}">비교</button>` : ""}${i ? `<button data-a="back" data-v="${f.v}">되돌리기</button>` : ""}</div>`).join("");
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
  if (r) { say("보냈습니다. " + told(r)); await look(); await both(r, id); }
}
const told = r => (r.toc || "") + (r.asks && r.asks.length ? ` 다른 장에도 반영할 것이 있습니다: ${r.asks.map(x => x[1]).join(", ")}` : "");
/* 목차에 적은 절 · 장을 본문에도 */
async function both(r, id) {
  const L = S.parts.flatMap(p => p.asks.filter(x => x.src === id && x.fix && ["sec", "part"].includes(x.fix.do)).map(x => [p, x]));
  if (!r.asks || !r.asks.length || !L.length) return;
  if (await ask(`<h2>본문에도 넣을까요?</h2><p style="margin-top:8px">목차에 넣은 것이 본문에는 없습니다.</p><ul>${L.map(([, x]) => `<li>${esc(x.want)}</li>`).join("")}</ul>`, [["", "나중에"], ["y", "본문에도 넣기", "p"]]) !== "y") return;
  for (const p of new Set(L.map(x => x[0]))) { const t = await run({ op: "take", id: p.id, ids: L.filter(x => x[0] === p).map(x => x[1].id) }, "본문에 넣는 중…"); if (t) say(t.say, 5000); }
}
/* 새로 넣거나 처음 여는 장: 이미 고친 장들과 견줘 먼저 고칠 것을 알림.   ids = 장들 */
async function first(ids) {
  const r = ids.length && await run({ op: "meet", ids }, "이미 고친 장들과 견주는 중…"); if (!r) return;
  const L = ids.map(part).filter(p => p && !held(p) && p.asks.length), n = L.reduce((a, p) => a + p.asks.length, 0); if (!n) return;
  $("#dlg").classList.add("wd");
  const a = await ask(`<h2>먼저 고칠 것 ${n}건</h2><p style="margin-top:8px">다른 장과 견줘 보니 아래가 다릅니다. 맞는 것만 골라 반영하세요.</p><div class="fs">${L.map(p => `<h3>${esc(p.name)}</h3>` + p.asks.map(x => `<label class="c fk">${x.fix ? `<input type="checkbox" checked data-k="${esc(p.id)}" value="${x.id}">` : "<i>직접</i>"}<span><s>${esc(x.now)}</s><b>${esc(x.want)}</b><small>${esc(x.why)}</small></span></label>`).join("")).join("")}</div>`, [["", "나중에"], ["y", "고른 것 반영", "p"]]);
  const C = [...document.querySelectorAll("#dlg .fs input:checked")]; $("#dlg").classList.remove("wd");
  if (a !== "y" || !C.length) return;
  const T = []; for (const k of new Set(C.map(x => x.dataset.k))) { const t = await run({ op: "take", id: k, ids: C.filter(x => x.dataset.k === k).map(x => x.value) }, "반영하는 중…"); if (t) T.push(t.say); }
  if (T.length) { say(T.join(". ") + ".", 5000); await look(); }
}
async function addPart(kind) {
  const L = S.parts.filter(p => p.kind === kind), app = kind === "부록", sel = part(cur);
  const o = L.filter(p => app || p.chap || !/^제1편/.test(p.name)), last = (app ? o : o.filter(p => p.chap)).at(-1), on = sel && o.includes(sel) ? sel : last;
  const a = await ask(`<h2>${app ? "부록 넣기" : "장 넣기"}</h2><label>이름<input id="an" placeholder="${app ? "예: 열화상 조사자료" : "예: 추가 조사 결과"}"></label><label>넣을 자리<select id="aw">${o.map(p => `<option value="${esc(p.id)}"${p === on ? " selected" : ""}>${esc(p.name)} 뒤</option>`).join("")}</select></label>`
    + (app ? `<label class="c"><input type="checkbox" id="ag"> 그 부록과 같은 묶음에 넣기 (부록 5-4 뒤에 5-5)</label>` : `<label class="c"><input type="checkbox" id="am" checked> 다른 장의 모양을 본떠 빈 장 파일도 만들기</label>`)
    + `<p class="n" style="margin-top:10px">뒤의 번호와 목차가 함께 바뀝니다.</p>`, [["", "취소"], ["y", "넣기", "p"]]);
  if (a !== "y") return;
  const r = await run({ op: "add", kind, name: $("#an").value, after: $("#aw").value, make: !!$("#am")?.checked, group: !!$("#ag")?.checked }, "넣는 중…");
  if (r) { say("넣었습니다. " + r.say, 6000); await look(); }
}
async function invite() {
  let T = []; try { T = (await call("/api/do", { op: "team" })).team; } catch (e) { /* 이름을 적어 부름 */ }
  const had = new Set(S.people.map(x => x.id)), L = T.filter(x => !had.has(x.id)), G = [...new Set(L.map(x => x.team))];
  const a = await ask(`<h2>팀원에게 요청</h2>` + (L.length ? `<div class="tm">${G.map(g => (g ? `<small>${esc(g)}</small>` : "") + L.filter(x => x.team === g).map(x => `<label class="c"><input type="checkbox" value="${esc(x.id)}" data-n="${esc(x.name)}"> ${esc(x.name)}</label>`).join("")).join("")}</div>` : `<p class="n" style="margin-top:8px">${T.length ? "팀원이 모두 들어 있습니다." : "회사 팀원 목록을 받지 못했습니다. StrCAD에서 쓰는 이름을 적어 주세요."}</p>`)
    + `<label>목록에 없으면 이름으로<input id="iv" placeholder="StrCAD에서 쓰는 이름"></label><p class="n" style="margin-top:10px">상대방 PC도 같은 회사 공유 폴더를 쓰고 있어야 알림이 보입니다.</p>`, [["", "취소"], ["y", "요청", "p"]]);
  if (a !== "y") return;
  const who = [...document.querySelectorAll("#dlg .tm input:checked")].map(x => ({ id: x.value, name: x.dataset.n })), n = $("#iv").value.trim(); if (n) who.push({ id: "", name: n });
  if (!who.length) return say("부를 사람을 골라 주세요.");
  if (await run({ op: "invite", who })) say(`${who.map(x => x.name).join(", ")} 님에게 요청했습니다.`);
}
async function put(files, id) {
  const left = [], ids = []; let n = 0;
  if (busy || !files.length) return;
  for (const f of files) {
    busy = `넣는 중 ${++n} / ${files.length}: ${f.name}`; draw();
    try { const r = await call(`/api/upload?name=${encodeURIComponent(f.name)}&id=${encodeURIComponent(id || "")}`, f, true); if (r.unknown) left.push(f); else { ids.push(r.id); if (told(r)) say(told(r)); } } catch (e) { say(e.message); }
  }
  busy = ""; S = await call("/api/state"); draw();
  if (left.length) {
    const a = await ask(`<h2>어느 장의 파일인가요?</h2>` + left.map((f, i) => `<label>${esc(f.name)}<select id="w${i}"><option value="">넣지 않음</option>${S.parts.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select></label>`).join(""), [["", "취소"], ["y", "넣기", "p"]]);
    if (a === "y") for (const [f, k] of left.map((f, i) => [f, $("#w" + i).value])) if (k) { try { await call(`/api/upload?name=${encodeURIComponent(f.name)}&id=${encodeURIComponent(k)}`, f, true); ids.push(k); } catch (e) { say(e.message); } }
  }
  await look(); await first(ids);
}
document.addEventListener("click", async ev => {
  const b = ev.target.closest("[data-a]"); if (!b || ev.target.closest("select")) return;
  const a = b.dataset.a, id = b.dataset.id || cur;
  if (a === "pick") { cur = id; return draw(); }
  if (a === "look") return look();
  if (a === "add") { addTo = b.dataset.id || ""; $("#fi").multiple = !addTo; return $("#fi").click(); }
  if (a === "edit") { cur = id; draw(); const w = window.open("/edit?id=" + encodeURIComponent(id), "ed_" + id.replace(/\W/g, "_"), `popup,width=${Math.min(1600, screen.availWidth - 60)},height=${screen.availHeight - 80}`); if (w) w.focus(); else location.href = "/edit?id=" + encodeURIComponent(id); return; }
  if (a === "view") { window.open("/view?id=" + encodeURIComponent(id), "vw_" + id.replace(/\W/g, "_"), `popup,width=${Math.min(1000, screen.availWidth - 60)},height=${screen.availHeight - 80}`); return; }
  if (a === "open") { cur = id; if (!pdf(part(id))) await first([id]); if (await run({ op: "open", id }, "여는 중…")) say("한글에서 고치고 저장한 뒤, 이 창에서 [보내기]를 누르세요."); }
  if (a === "send") return send(id);
  if (a === "addpart") return addPart(b.dataset.k);
  if (a === "invite") return invite();
  if (a === "pics") { const r = await run({ op: a }, "그림을 모으는 중…"); if (r) say(r.say, 9000); return; }
  if (a === "join" && await run({ op: "join" })) say("보고서 작업에 참여했습니다.");
  if (a === "quit" || a === "free") await run({ op: a, id });
  if (a === "uninvite") await run({ op: a, pid: b.dataset.p });
  if (a === "instead" && await ask(`<h2>대신 수정할까요?</h2><p style="margin-top:8px">${esc(part(id).lock?.who)} 님의 PC에서 오래 소식이 없습니다. 보내지 않은 내용이 그 PC에 있을 수 있으니 먼저 물어보는 것이 좋습니다.</p>`, [["", "취소"], ["y", "대신 수정하기", "p"]]) === "y") await run({ op: a, id });
  if (a === "ack") await run({ op: a, n: b.dataset.n });
  if (a === "talk") { const to = $("#to").value, v = $("#tk").value; if (!to || !v.trim()) return say(to ? "알릴 내용을 적어 주세요." : "알릴 사람을 골라 주세요."); $("#tk").value = ""; if (await run({ op: a, id, to, v })) say("알림을 남겼습니다."); else if ($("#tk")) $("#tk").value = v; }
  if (a === "take" || a === "skip") { const r = await run({ op: a, id, ids: b.dataset.n.split(",") }, a === "take" ? "반영하는 중…" : ""); if (r && r.say) { say(r.say + "."); await look(); } }
  if (a === "restore") { const r = await run({ op: a, id }, "되살리는 중…"); if (r) { say("되살렸습니다. " + r.say, 6000); await look(); } }
  if (a === "remove" && await ask(`<h2>'${esc(part(id).name)}'을(를) 목록에서 지울까요?</h2><p style="margin-top:8px">뒤의 번호와 목차가 함께 바뀝니다. 파일은 남아 있어 목록 아래 [지운 것]에서 되살릴 수 있습니다.</p>`, [["", "취소"], ["y", "지우기", "p"]]) === "y") { const r = await run({ op: a, id }, "지우는 중…"); if (r) { cur = null; draw(); say("지웠습니다. " + r.say, 6000); await look(); } }
  if (a === "rename") { const p = part(id), old = p.name.replace(/^제2편 \d+장\. |^부록 [\d-]+\. /, ""); if (await ask(`<h2>이름 바꾸기</h2><label>이름<input id="an" value="${esc(old)}"></label>`, [["", "취소"], ["y", "바꾸기", "p"]]) === "y") { const r = await run({ op: a, id, name: $("#an").value }, "바꾸는 중…"); if (r) { say(r.say || "이름을 바꿨습니다.", 5000); await look(); } } }
  if (a === "drop") { if (await ask(`<h2>고친 것을 버릴까요?</h2><p style="margin-top:8px">보내지 않은 내용은 없어지고, 마지막으로 보낸 파일로 돌아갑니다.</p>`, [["", "취소"], ["y", "버리기", "p"]]) === "y") await run({ op: "drop", id }); }
  if (a === "diff") { const f = document.createElement("iframe"); f.id = "df"; f.title = "비교"; f.src = `/diff?id=${encodeURIComponent(id)}&v=${b.dataset.v}`; document.body.append(f); f.onload = () => f.contentWindow.focus(); }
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
/* 비교 창(diff.html)에서 온 것: 닫기 · 그 파일로 되돌리기 */
addEventListener("message", async e => { const f = $("#df"); if (!f || e.source !== f.contentWindow) return; f.remove(); if (e.data.back && await run({ op: "back", id: e.data.id, v: e.data.back })) { say("되돌렸습니다."); await look(); } });
addEventListener("pagehide", () => navigator.sendBeacon("/api/bye"));
call("/api/state").then(r => { S = r; draw(); if (S.parts.some(can)) look(); }).catch(e => say(e.message));
