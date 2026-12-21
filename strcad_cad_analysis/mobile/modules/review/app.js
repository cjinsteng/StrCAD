// StrCAD 모듈 — 부재검토 (review) · 화면 틀과 동작 (모든 부재 종류가 같이 씀)
// 부재 종류별 화면 · 입력창 · 검토서는 t_beam.js · t_slab.js · t_col.js · t_wall.js · t_found.js, 계산은 calc_*.js, PDF 는 report.js, 공용 도구는 rv.js.
// 앱 기능은 STR (../_shared/host.js).
// 순서: ① 재료 ② 형식 ③ 배근 ④ 하중 → 결과.  입력 방식: 표의 칸을 누르면 입력창이 뜨고, 그 안에서 좌우로 밀어 찾은 뒤 값을 눌러 넣는다.
// 저장: localStorage "review.project.v1" (이 기기에 자동 저장)
"use strict";
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const { esc, f2 } = RV;
  const KEY = "review.project.v1";
  const STEPS = ["① 재료", "② 형식", "③ 배근", "④ 하중", "결과"];
  // 부재 종류가 T.steps (단계 이름 목록)를 주면 그 단계를 씀 (예: 철골 = 재료 · 단면 · 길이 · 하중, 철골부재 LIST = 종류 · 단면). 마지막은 늘 "결과"
  const stepsOf = (T) => (T && T.steps ? T.steps.concat(["결과"]) : STEPS), lastOf = (T) => stepsOf(T).length - 1;
  const NAME_RE = /^(.*?)(\d+)$/;

  // ── 상태 ──────────────────────────────────────────────
  let P = load();                 // {members:[…], cur:id}
  let view = "home", step = 0, pop = null, detOpen = false, homeTab = "rc";
  const undo = [], memo = new Map();

  function load() {
    try {
      const p = JSON.parse(localStorage.getItem(KEY));
      if (p && Array.isArray(p.members)) {
        p.members = p.members.filter((m) => { if (!m.type) m.type = "beam"; const T = RV.types[m.type]; if (!T) return false; T.norm(m); return true; });
        return p;
      }
    } catch (e) { /* 처음 */ }
    return { members: [], cur: null };
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(P)); } catch (e) { STR.toast("저장 공간이 부족합니다"); } }
  function snap() { const s = JSON.stringify(P); if (undo[undo.length - 1] !== s) { undo.push(s); if (undo.length > 40) undo.shift(); } }
  function canEdit() { if (STR.canWork()) return true; STR.toast("뷰어 상태입니다"); return false; }
  const cur = () => P.members.find((m) => m.id === P.cur) || null;
  // 계산 (같은 값이면 다시 계산하지 않음)
  function calcOf(m) {
    const k = JSON.stringify(m), c = memo.get(m.id);
    if (c && c.k === k) return c.R;
    let R;
    try { R = RV.of(m).calc(m); } catch (e) { if (!e.input) console.error(e); R = { ok: false, maxRatio: 0, error: true, checks: [], warn: [e.input ? e.message : "계산하지 못했습니다. 넣은 값을 확인해 주세요."] }; }
    memo.set(m.id, { k, R });
    return R;
  }

  // 이름 번호: "B3" → 머리글 "B" + 번호 3.  같은 머리글끼리 빈 번호(gap) · 마지막 다음 번호(next)를 찾음
  function numbering(name) {
    const mt = NAME_RE.exec(name), pre = mt ? mt[1] : name;
    const used = new Set();
    P.members.forEach((m) => { const x = NAME_RE.exec(m.name); if (x && x[1] === pre) used.add(+x[2]); });
    const max = used.size ? Math.max(...used) : 0;
    let gap = 0;
    for (let n = 1; n < max; n++) if (!used.has(n)) { gap = n; break; }
    return { pre, gap, next: max + 1 };
  }
  // 부재 추가. base 가 있으면 그 부재를 복사. num = 붙일 번호(빈 번호) — 없으면 마지막 다음 번호로 맨 끝에
  function addMember(type, base, num) {
    if (!canEdit()) return;
    snap();
    const T = RV.types[type], nb = numbering(base ? base.name : T.prefix + "1");
    const m = base ? JSON.parse(JSON.stringify(base)) : Object.assign({ type }, T.create());
    m.id = "m" + Date.now().toString(36) + Math.floor(Math.random() * 1e4).toString(36);
    m.name = nb.pre + (num || nb.next);
    const at = num ? P.members.findIndex((x) => { const q = NAME_RE.exec(x.name); return q && q[1] === nb.pre && +q[2] > num; }) : -1;
    if (at >= 0) P.members.splice(at, 0, m); else P.members.push(m);
    P.cur = m.id; save();
    STR.toast(base ? `${m.name} 추가 (${base.name} 복사)` : `${m.name} 추가`);
    view = "work"; render();
  }

  // ── 화면 그리기 ────────────────────────────────────────
  const app = $("#app");
  function render() {
    closePop(true);
    const wk = view === "work" && cur();
    $("#btnList").classList.toggle("rv-hide", !wk); $("#btnUndo").classList.toggle("rv-hide", !wk); $("#btnMenu").classList.toggle("rv-hide", !wk);
    if (!wk) { view = "home"; app.innerHTML = homeHtml(); return; }
    app.innerHTML = `<div class="rv-wk"><nav class="rv-list" aria-label="부재 목록"></nav><div class="rv-res" id="res" aria-label="검토 결과"></div>`
      + `<div class="rv-steps" role="tablist" aria-label="입력 단계"></div><section class="rv-panel" id="panel" aria-label="입력"></section><div class="rv-nav"></div></div>`;
    refresh();
  }
  const pill = (m, r) => { const T = RV.of(m), l = T.hasLoad(m); return { l, t: l ? f2(r.maxRatio) : "–", c: !l ? "#5F6B80" : !r.ok ? "#C2362B" : r.maxRatio > 0.9 ? "#B45309" : "#166534" }; };
  function refresh() {      // 값이 바뀔 때마다: 목록 · 단계 · 입력 · 결과를 다시 그림 (입력창은 그대로 둠)
    const m = cur(); if (!m || view !== "work") return;
    const T = RV.of(m), R = calcOf(m), ld = T.hasLoad(m);
    $(".rv-list").innerHTML = `<div class="rv-list-in">` + P.members.map((x) => {
      const p = pill(x, calcOf(x));
      return `<button class="rv-li${x.id === m.id ? " on" : ""}" data-open="${x.id}"><b>${esc(x.name)}</b><i style="color:${p.c}">${p.t}</i></button>`;
    }).join("") + `</div><button class="rv-add" data-act="add">＋ 추가</button>`;
    const SN = stepsOf(T), last = SN.length - 1; if (step > last) step = last;
    const sum = R.error ? SN.slice(0, last).map(() => "") : T.sums(m, R).slice(0, last); sum.push(ld ? `${R.ok ? "O.K" : "N.G"} ${f2(R.maxRatio)}` : T.none ? T.none[0] : "하중 없음");
    $(".rv-steps").innerHTML = SN.map((l, i) => `<button class="rv-step${i === step ? " on" : ""}" role="tab" aria-selected="${i === step}" data-step="${i}"><span class="l">${l}</span><span class="v">${sum[i]}</span></button>`).join("");
    const pn = $("#panel"), st = pn.scrollTop, D = R.error ? null : T.report(m, R);
    if (D) D.warns = D.warns.concat(ngOf(m, R));
    RV.selKey = pop ? pop.key : null;
    pn.innerHTML = step === last ? (D ? reportHtml(D, R) : `<ul class="rv-warn"><li>${R.warn[0]}</li></ul>`) : T.panels[step](m, R, pop ? pop.key : null);
    pn.scrollTop = st;
    $(".rv-nav").innerHTML = (step > 0 ? `<button class="rv-btn" data-step="${step - 1}">← ${SN[step - 1]}</button>` : "")
      + (step < last - 1 ? `<button class="rv-btn pri" data-step="${step + 1}">${SN[step + 1]} →</button>` : step === last - 1 ? `<button class="rv-btn pri" data-step="${last}">결과 보기 →</button>` : `<button class="rv-btn pri" data-act="pdf">PDF로 저장</button>`);
    $("#res").innerHTML = D ? resHtml(m, R, D) : "";
  }

  function homeHtml() {
    const list = P.members.map((x) => {
      const T = RV.of(x), r = calcOf(x), l = T.hasLoad(x);
      return `<button class="rv-mrow" data-open="${x.id}"><b>${esc(x.name)}</b><span>${T.name} · ${T.size(x)}</span><i class="rv-pill ${!l ? "none" : r.ok ? "" : "ng"}" style="font-style:normal">${!l ? (T.none ? T.none[0] : "하중 없음") : (r.ok ? "O.K " : "N.G ") + f2(r.maxRatio)}</i></button>`;
    }).join("");
    const tab = RV.menu.find((t) => t.id === homeTab) || RV.menu[0];
    const groups = tab.groups.map((g) => `<div class="rv-grp"><b class="rv-gname">${g.name}</b><div class="rv-types">${g.items.map(([id, n, d]) => (RV.types[id] ? `<button class="rv-type" data-new="${id}"><b>${n}</b><span>${d}</span></button>`
      : `<button class="rv-type soon" data-soon="${esc(n)}" aria-disabled="true"><b>${n}<i>준비 중</i></b><span>${d}</span></button>`)).join("")}</div></div>`).join("");
    return `<div class="rv-home">
      <div class="rv-tabs" role="tablist" aria-label="구조 종류">${RV.menu.map((t) => `<button role="tab" aria-selected="${t.id === tab.id}" data-tab="${t.id}"><b>${t.name}</b><span>${t.sub}</span></button>`).join("")}</div>
      ${tab.groups.length ? groups : `<div class="rv-empty"><b>${tab.name} 부재 검토는 준비 중입니다</b><span>다음 업데이트에서 넣을 예정입니다.</span></div>`}
      ${list ? `<div class="rv-h2">이어서 하기</div><div class="rv-mlist">${list}</div>` : ""}
      <div class="rv-note">넣은 값은 이 기기에 자동으로 저장됩니다. 인터넷이 없어도 됩니다.<br>보 · 깊은보 · 슬래브 · 기둥 · 철골보 / 기둥은 PC 프로그램 Basic Design 과 같은 식이고, 벽체 · 기초 · 보 보강 · 처짐은 기준을 보고 앱에서 새로 만든 식입니다.</div>
    </div>`;
  }

  // ── 결과 ──────────────────────────────────────────────
  const chkText = (c) => `${c.sec ? `[${c.sec}] ` : ""}${c.name}: ${c.val} (기준 ${c.lim})`;
  const notesOf = (R) => (R.checks || []).filter((c) => c.st === "chk").map(chkText);            // "확인" 항목 (판정에는 안 들어감)
  const ngOf = (m, R) => (RV.of(m).listNg ? (R.checks || []).filter((c) => c.st === "ng").map(chkText) : []);   // 기준 검토 표의 N.G 항목 (보는 계산이 이미 알림 글로 줌)
  const cellHtml = (c, tag, cls) => { const o = typeof c === "object" && c ? c : { t: c }; return `<${tag} class="${cls || ""} ${o.st || ""}">${o.t}${o.sub ? `<small>${o.sub}</small>` : ""}</${tag}>`; };
  // 결과 화면 (검토서 모양). PDF 는 같은 내용(D)을 report.js 가 그림
  function reportHtml(D, R) {
    const notes = notesOf(R);
    let n = 1;
    const tables = D.tables.map((tb) => {
      const left = tb.left === undefined ? 1 : tb.left, k = tb.head.length;
      const w = tb.w || [100 - 20 * (k - 1)].concat(Array(k - 1).fill(20));
      return `<h3>${++n}. ${tb.title}</h3><table class="rv-rp${tb.wrap ? " wrap" : ""}"><thead><tr>${tb.head.map((h, i) => `<th scope="col" style="width:${w[i]}%${i < left ? ";text-align:left" : ""}">${h}</th>`).join("")}</tr></thead><tbody>`
        + tb.rows.map((r) => (r ? `<tr>${r.map((c, i) => cellHtml(c, i === 0 ? "th" : "td", i < left ? "l" : "")).join("")}</tr>` : `<tr class="gap"><td></td></tr>`)).join("") + `</tbody></table>`;
    }).join("");
    return `<div class="rv-rpt">
      <div class="rv-ban${!D.loaded ? " none" : D.ok ? "" : " ng"}"><b class="k">${!D.loaded ? "–" : D.ok ? "✓ O.K" : "✕ N.G"}</b><span class="d"><b>${esc(D.name)} · ${D.kind} ${D.size}</b><span>${D.loaded ? `가장 큰 비 ${f2(D.maxRatio)}` : (D.none ? D.none[1] : "하중을 넣으면 판정합니다")}</span></span></div>
      <h3>1. 설계 정보</h3>
      <div class="rv-info">${D.info.map(([k, v]) => `<span>${k}</span><b>${v}</b>`).join("")}</div>
      ${RV.pics(D.figs.map((f) => ({ svg: f.svg, title: f.label, lines: f.lines })), false, D.figCol)}
      ${D.wide ? `<div class="rv-wide">${D.wide.svg}</div>` : ""}
      ${tables}
      ${D.warns.length || notes.length ? `<h3>확인할 것</h3><ul class="rv-warn">${D.warns.map((w) => `<li>${esc(w)}</li>`).join("")}${notes.map((w) => `<li class="chk">${esc(w)}</li>`).join("")}</ul>` : ""}
      <div class="rv-hint">${D.foot || ""}</div>
    </div>`;
  }
  // 오른쪽(탭 가로) · 위쪽 띠(좁은 화면)의 짧은 결과
  function resHtml(m, R, D) {
    const Q = RV.of(m).quick(m, R), notes = notesOf(R);
    const ban = !D.loaded ? `<button class="rv-ban none" data-step="res"><b class="k">–</b><span class="d"><b>${D.none ? D.none[1] : "하중을 넣으면 판정합니다"}</b><span>${D.none ? D.none[2] : "지금은 설계강도만 보여 줍니다"}</span></span><span class="tg">›</span></button>`
      : `<button class="rv-ban${D.ok ? "" : " ng"}" data-step="res"><b class="k">${D.ok ? "✓ O.K" : "✕ N.G"}</b><span class="d"><b>${D.ok ? "모두 만족" : "만족하지 못함"}</b><span>가장 큰 비 ${f2(D.maxRatio)}</span></span><span class="tg">›</span></button>`;
    const boxes = Q.tables.map((tb) => {
      const k = tb.head.length, cw = k === 1 ? 42 : Math.min(22, 62 / k);
      return `<div class="rv-box"><h3>${tb.title}</h3><table class="rv-rt"><thead><tr><th scope="col" style="width:${100 - cw * k}%"></th>${tb.head.map((h) => `<th scope="col" style="width:${cw}%">${h}</th>`).join("")}</tr></thead><tbody>`
        + tb.rows.map((r) => `<tr><th scope="row">${r[0]}</th>${r.slice(1).map((c) => cellHtml(c, "td")).join("")}</tr>`).join("") + `</tbody></table>${tb.note ? `<span class="rv-hint">${tb.note}</span>` : ""}</div>`;
    }).join("");
    return ban + boxes
      + (D.warns.length || notes.length ? `<div class="rv-box"><h3>확인할 것</h3><ul class="rv-warn">${D.warns.map((w) => `<li>${esc(w)}</li>`).join("")}${notes.map((w) => `<li class="chk">${esc(w)}</li>`).join("")}</ul></div>` : "")
      + (Q.detail ? `<button class="rv-btn" data-act="det" style="text-align:left">${detOpen ? "계산 과정 접기 ▴" : "계산 과정 보기 ▾"}</button>` + (detOpen ? `<div class="rv-det">${Q.detail}</div>` : "") : "");
  }

  // ── PDF ──────────────────────────────────────────────
  async function savePdf() {
    const m = cur(); if (!m) return;
    if (!STR.canWork()) return STR.toast("뷰어 상태입니다");
    const R = calcOf(m); if (R.error) return STR.toast("계산이 되지 않아 PDF 를 만들 수 없습니다");
    STR.toast("PDF 를 만드는 중…");
    try {
      const D = RV.of(m).report(m, R, true); D.warns = D.warns.concat(ngOf(m, R)); D.notes = notesOf(R); D.date = new Date().toISOString().slice(0, 10);
      const bytes = await REPORT.pdf(D);
      const name = `부재검토_${m.name}.pdf`;
      if (typeof STR.saveFile === "function") {                                                                        // 앱: 공유 창으로 내보내기 (js/home.js STRHOST.saveFile)
        try { await STR.saveFile(name, bytes, "application/pdf"); }
        catch (e) { if (!/cancel|abort/i.test(String((e && e.message) || e))) { console.error(e); STR.toast("PDF 를 내보내지 못했습니다"); } }
        return;
      }
      const a = document.createElement("a");                                                                           // 브라우저: 내려받기
      a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" })); a.download = name;
      document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
      STR.toast(STR.standalone ? `${name} 저장` : "저장을 요청했습니다. 파일이 안 보이면 앱 업데이트가 필요합니다.", 3500);
    } catch (e) { console.error(e); STR.toast("PDF 를 만들지 못했습니다"); }
  }

  // ── 입력창 ────────────────────────────────────────────
  // 칸 이름(key) → 입력창 내용 {title, eds:[편집기], btns:[{t, fn, show}], plain}
  //   편집기: {t:"rail", label, vals, get, set, fmt, lock, note, wide, direct:{unit, max}} | {t:"num", label, unit, get, set} | {t:"text", get, set}
  function specFor(key) {
    const m = cur();
    if (key === "name") return { title: "부재 이름", eds: [{ t: "text", get: () => m.name, set: (v) => { m.name = v.trim().slice(0, 12) || m.name; } }] };
    return RV.of(m).spec(m, key);
  }
  function openPop(key, anchor) {
    if (!canEdit()) return;
    const spec = specFor(key); if (!spec) return;
    closePop(true); snap();
    pop = { key, spec, anchor: anchor ? anchor.getBoundingClientRect() : null };
    refresh(); drawPop();
  }
  function menuPop(title, items) { closePop(true); pop = { key: "menu", spec: { title, menu: items } }; drawPop(); }
  function openMenu() {
    const m = cur(); if (!m) return;
    let sure = false;
    menuPop(m.name, [
      { t: "이름 바꾸기", fn: () => { openPop("name"); return true; } },
      { t: "PDF로 저장", fn: () => { closePop(); savePdf(); return true; } },
      { t: "현장조사 자료 가져오기 (준비 중)", fn: () => { STR.toast("다음 업데이트에서 넣을 예정입니다"); return true; } },
      { t: "이 부재 삭제", fn: (b) => { if (!canEdit()) return true; if (!sure) { sure = true; b.textContent = "한 번 더 누르면 삭제합니다"; b.style.color = "#C2362B"; return true; } snap(); P.members = P.members.filter((x) => x.id !== m.id); P.cur = P.members[0] ? P.members[0].id : null; save(); return false; } },
    ]);
  }
  function askAdd() {          // [＋ 추가]: 지금 부재를 복사. 번호가 비어 있으면 어느 번호로 넣을지 물음
    const m = cur(), nb = numbering(m.name);
    if (!nb.gap) return addMember(m.type, m);
    menuPop(`${m.name} 복사해서 추가`, [
      { t: `빈 번호로 추가 (${nb.pre}${nb.gap})`, fn: () => { addMember(m.type, m, nb.gap); return true; } },
      { t: `마지막 번호로 추가 (${nb.pre}${nb.next})`, fn: () => { addMember(m.type, m); return true; } },
    ]);
  }
  function closePop(quiet) {
    if (!pop) return false;
    pop = null;
    const b = $(".rv-back"), p = $(".rv-pop"); if (b) b.remove(); if (p) p.remove();
    const pn = $("#panel"); if (pn) pn.style.paddingBottom = "";
    if (!quiet) refresh();
    return true;
  }
  function commit() { save(); refresh(); syncPop(); }

  function drawPop() {
    const old = $(".rv-pop"); if (old) old.remove();
    let back = $(".rv-back");
    if (!back) { back = document.createElement("div"); back.className = "rv-back"; app.append(back); }
    const el = document.createElement("div"); el.className = "rv-pop"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", pop.spec.title + " 입력창");
    const sp = pop.spec, hasRail = (sp.eds || []).some((e) => e.t === "rail");
    let h = `<div class="hd"><b>${esc(sp.title)}</b>${hasRail ? `<span>좌우로 밀어 찾고, 눌러서 선택</span>` : ""}</div>`;
    if (sp.menu) h += `<div class="mn">${sp.menu.map((x, i) => `<button class="rv-btn" data-menu="${i}">${x.t}</button>`).join("")}</div>`;
    (sp.eds || []).forEach((e, i) => {
      if (e.t === "rail") {
        h += `<div class="rv-ed"><div class="lb"><span>${e.label} <em data-note="${i}"></em></span>${e.direct ? `<button class="rv-mini" data-direct="${i}">직접 입력</button>` : ""}</div>`
          + `<div class="rv-rail${e.wide ? " wide" : ""}${e.xwide ? " xwide" : ""}" data-rail="${i}">${e.vals.map((v, j) => `<button data-j="${j}">${e.fmt ? e.fmt(v) : v}</button>`).join("")}</div></div>`;
      } else if (e.t === "num") {
        h += `<div class="rv-ed">${e.label ? `<div class="lb"><span>${e.label}</span></div>` : ""}<div class="rv-num" data-num="${i}"><input class="rv-numin" type="text" inputmode="${e.neg ? "text" : "decimal"}" autocomplete="off" maxlength="9" aria-label="${esc(sp.title)} 값 (눌러서 직접 입력)"><small>${e.unit || ""}</small></div><div class="rv-numhint">값 칸을 누르면 자판으로 직접 넣을 수 있습니다</div>`
          + `<div class="rv-keys" data-keys="${i}">${["7", "8", "9", "4", "5", "6", "1", "2", "3", ".", "0", "⌫"].concat(e.neg ? ["±"] : []).map((c) => `<button data-c="${c}"${c === "⌫" ? ' aria-label="지우기"' : ""}>${c}</button>`).join("")}</div></div>`;
      } else if (e.t === "text") {
        h += `<div class="rv-ed"><input class="rv-text" data-text="${i}" maxlength="12" value="${esc(e.get())}" aria-label="${esc(sp.title)}"></div>`;
      }
    });
    if (!sp.menu) h += `<div class="bt">${(sp.btns || []).map((b, i) => `<button class="rv-btn" data-pbtn="${i}">${b.t}</button>`).join("")}<button class="rv-btn pri" data-done>완료 ✓</button></div>`;
    el.innerHTML = h; app.append(el);
    // 자리: 넓은 화면 = 누른 칸 바로 아래 (자리가 없으면 옆), 좁은 화면 = 아래에서 올라오는 판 (CSS)
    const ar = app.getBoundingClientRect(), a = pop.anchor;
    if (a && window.innerWidth >= 720) {
      const w = el.offsetWidth, hh = el.offsetHeight;
      let left = Math.max(8, Math.min(a.left + a.width / 2 - w / 2 - ar.left, ar.width - w - 8));
      let top = a.bottom - ar.top + 8;
      if (top + hh > ar.height - 8) {      // 아래에 자리가 없으면: 칸 옆(오른쪽, 안 되면 왼쪽)에 바닥을 맞춰 띄움 — 위 그림과 누른 칸을 가리지 않게
        top = Math.max(8, ar.height - hh - 8);
        left = a.right - ar.left + 10 + w <= ar.width - 8 ? a.right - ar.left + 10 : Math.max(8, a.left - ar.left - w - 10);
      }
      el.style.left = left + "px"; el.style.top = top + "px";
    } else if (window.innerWidth >= 720) { el.style.right = "12px"; el.style.top = "8px"; }
    else { const pn = $("#panel"); if (pn) { pn.style.paddingBottom = el.offsetHeight + "px"; const c = $(".rv-cell.sel"); if (c) c.scrollIntoView({ block: "nearest" }); } }
    // 레일: 지금 값을 가운데에 보여 줌. 좌우로 밀면 움직이기만 하고, 값을 눌러야 들어감
    el.querySelectorAll(".rv-rail").forEach((rail) => {
      const e = sp.eds[+rail.dataset.rail];
      const center = (j, smooth) => { const b = rail.children[j]; if (b) rail.scrollTo({ left: b.offsetLeft - (rail.clientWidth - b.offsetWidth) / 2, behavior: smooth ? "smooth" : "auto" }); };
      center(nearest(e.vals, e.get()), false);
      rail.addEventListener("click", (ev) => {
        const b = ev.target.closest("button"); if (!b) return;
        const j = +b.dataset.j;
        if (e.vals[j] !== e.get()) { e.set(e.vals[j]); try { if (navigator.vibrate) navigator.vibrate(8); } catch (x) { /* 진동 없음 */ } commit(); }
        center(j, true);
      });
    });
    el.querySelectorAll("[data-num]").forEach((box) => {
      const e = sp.eds[+box.dataset.num], inp = box.firstElementChild; e.str = String(e.get() || 0); e.fresh = true;
      // 직접 입력: 값 칸을 눌러 기기 자판(또는 키보드)으로 넣음. 숫자와 점만 받음
      inp.addEventListener("focus", () => inp.select());
      inp.addEventListener("input", () => {
        const ng = e.neg && inp.value.trim()[0] === "-";
        let v = inp.value.replace(/[^0-9.]/g, ""); const k = v.indexOf("."); if (k >= 0) v = v.slice(0, k + 1) + v.slice(k + 1).replace(/\./g, "");
        if (ng) v = "-" + v;
        if (v !== inp.value) inp.value = v;
        e.str = v && v !== "-" ? v : "0"; e.fresh = false; e.set(parseFloat(v) || 0); save(); refresh();
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { inp.blur(); closePop(); } });
    });
    const tx = $(".rv-text", el);
    if (tx) { tx.addEventListener("input", () => { sp.eds[+tx.dataset.text].set(tx.value); save(); }); tx.addEventListener("keydown", (ev) => { if (ev.key === "Enter") closePop(); }); tx.focus(); tx.select(); }
    syncPop();
  }
  const nearest = (vals, v) => { let b = 0; if (typeof v !== "number") return Math.max(0, vals.indexOf(v)); vals.forEach((x, j) => { if (Math.abs(x - v) < Math.abs(vals[b] - v)) b = j; }); return b; };
  function syncPop() {       // 입력창 안의 표시(고른 값 · 넘는 값 · 안내 글 · 버튼)를 지금 값에 맞춤
    const el = $(".rv-pop"); if (!el || !pop) return;
    const sp = pop.spec;
    el.querySelectorAll(".rv-rail").forEach((rail) => {
      const i = +rail.dataset.rail, e = sp.eds[i], v = e.get();
      for (const b of rail.children) { const x = e.vals[+b.dataset.j]; b.setAttribute("aria-pressed", x === v); b.classList.toggle("lock", !!(e.lock && e.lock(x))); }
      const nt = $(`[data-note="${i}"]`, el); if (nt) nt.textContent = e.note ? "· " + e.note() : e.vals.includes(v) ? "" : `· 지금 ${e.fmt ? e.fmt(v) : v}`;
    });
    el.querySelectorAll("[data-num]").forEach((box) => { const inp = box.firstElementChild; if (document.activeElement !== inp) inp.value = sp.eds[+box.dataset.num].str; });
    el.querySelectorAll("[data-pbtn]").forEach((b) => { const x = sp.btns[+b.dataset.pbtn]; b.classList.toggle("rv-hide", !!(x.show && !x.show())); });
  }

  // ── 누르기 ────────────────────────────────────────────
  app.addEventListener("click", (ev) => {
    const t = ev.target;
    if (t.classList.contains("rv-back")) {        // 입력창 바깥: 닫고, 그 자리에 다른 칸이 있으면 바로 그 칸을 엶
      t.style.display = "none";
      const under = document.elementFromPoint(ev.clientX, ev.clientY), cell = under && under.closest(".rv-cell"), k = cell && cell.dataset.k;
      closePop();
      if (k) { const c = $(`.rv-cell[data-k="${k}"]`); if (c) openPop(k, c); }
      return;
    }
    const inPop = t.closest(".rv-pop");
    if (inPop) {
      const sp = pop.spec, key = t.closest("[data-c]"), done = t.closest("[data-done]"), pb = t.closest("[data-pbtn]"), mb = t.closest("[data-menu]"), dr = t.closest("[data-direct]");
      if (key) {
        const e = sp.eds[+key.parentElement.dataset.keys], c = key.dataset.c;
        if (c === "±") { e.str = e.str[0] === "-" ? e.str.slice(1) : "-" + e.str; e.set(parseFloat(e.str) || 0); e.fresh = false; return commit(); }      // 부호 바꾸기 (e.neg 인 칸만)
        if (c === "⌫") e.str = e.fresh ? "0" : e.str.slice(0, -1) || "0";
        else if (c === ".") e.str = e.fresh ? "0." : e.str.includes(".") ? e.str : e.str + ".";
        else e.str = e.fresh || e.str === "0" ? c : (e.str.replace(".", "").length < 6 ? e.str + c : e.str);
        e.fresh = false; e.set(parseFloat(e.str) || 0); if (document.activeElement && document.activeElement.classList.contains("rv-numin")) document.activeElement.blur(); commit();
      } else if (dr) {
        const e = sp.eds[+dr.dataset.direct], mx = e.direct.max || 1e9;
        pop.spec = { title: sp.title, eds: [{ t: "num", unit: e.direct.unit, get: e.get, set: (v) => { if (v > 0 && v <= mx) e.set(v); } }], btns: [] };
        drawPop();
      } else if (pb) { sp.btns[+pb.dataset.pbtn].fn(); commit(); if (pop) drawPop(); }
      else if (mb) { const keep = sp.menu[+mb.dataset.menu].fn(mb); if (!keep) render(); }
      else if (done) closePop();
      return;
    }
    const b = t.closest("button"); if (!b) return;
    const d = b.dataset;
    if (d.k) return openPop(d.k, b);
    if (d.new) { step = 0; return addMember(d.new, null); }
    if (d.tab) { homeTab = d.tab; return render(); }
    if (d.soon) return STR.toast(`${d.soon} 은(는) 준비 중입니다`);
    if (d.open) { P.cur = d.open; save(); view = "work"; step = 0; return render(); }
    if (d.step) { step = d.step === "res" ? lastOf(RV.of(cur())) : +d.step; closePop(true); $("#panel").scrollTop = 0; return refresh(); }
    if (d.pop) return openPop(d.pop, b);
    if (d.act === "add") return askAdd();
    if (d.act === "pdf") return savePdf();
    if (d.act === "det") { detOpen = !detOpen; return refresh(); }
    if (d.set) {        // 부재 종류가 만든 고르기 버튼 (예: 단면 구성, 슬래브 1방향 · 2방향)
      if (!canEdit()) return; snap();
      if (RV.of(cur()).act(cur(), d)) commit();
    }
  });
  $("#btnList").addEventListener("click", () => { view = "home"; render(); });
  $("#btnMenu").addEventListener("click", openMenu);
  $("#btnUndo").addEventListener("click", () => {
    if (!undo.length) return STR.toast("되돌릴 것이 없습니다");
    let s = undo.pop(); if (s === JSON.stringify(P) && undo.length) s = undo.pop();
    P = JSON.parse(s); save(); if (!cur()) view = "home"; render(); STR.toast("되돌렸습니다");
  });
  // 안드로이드 뒤로 버튼: 입력창 닫기 → 결과에서 하중으로 → 부재 목록 → 홈
  STR.onBack(() => {
    if (closePop()) return true;
    if (view === "work" && cur() && step === lastOf(RV.of(cur()))) { step -= 1; refresh(); return true; }
    if (view === "work") { view = "home"; render(); return true; }
    return false;
  });
  let rz = 0;
  window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (pop && pop.key !== "name") closePop(); }, 150); });

  const u = STR.user();
  $("#who").textContent = u ? `${u.name} · ${STR.planText()}` : "";
  if (STR.standalone) document.body.insertAdjacentHTML("beforeend", '<div class="m-dev">개발 모드 (브라우저)</div>');
  // 부재검토를 열면 늘 홈(부재 종류 · 이어서 하기 목록)부터 보여 줌
  render();
})();
