/* StrCAD 현장조사 — 전차비교 (PC 에서 분석한 전차 정밀안전진단 보고서: 외관조사망도 손상 · 현장조사 사진첩)
   · 목록 탭 '전차비교' : 층별 손상(번호 · 부재 · 손상내용 · 규모) + 다시 조사한 기록(전차번호 그대로) · 외관사진(위치 · 내용)
   · 눌러서 = 전차도면에서 그 위치 · 길게 = 사진보기 / 위치 찍기 / 닫기
   · 균열·손상 종류 창 '전차보고서 내용 ›' → 전차 손상 고르기 → 입력창 (부재 · B/D mm · 개소 · 전차비교 · 전차사진/현재사진)
   기록 = 균열검토 (fields.prev_key = 전차 손상 key) — 조사목록에는 안 보이고 전차비교 탭에만 */
(function () {
  "use strict";
  const PV = {};
  let cache = null, cacheSrc;
  function data() {
    const m = (S.meta || {}).prev_report;
    if (m !== cacheSrc) { cacheSrc = m; try { cache = JSON.parse(m || "null"); } catch (e) { cache = null; } }
    return cache || { floors: [], items: [], photos: [] };
  }
  PV.data = data;
  PV.has = () => { const d = data(); return (d.items || []).length > 0 || (d.photos || []).length > 0; };
  PV.isPrev = (r) => !!(r && r.fields && r.fields.prev_key);
  const CMP0 = ["변화없음", "범위확대", "보수완료"];
  function cmpOpts() { let a = []; try { a = JSON.parse((S.meta || {}).prev_cmp_opts || "[]") || []; } catch (e) { a = []; } return [...CMP0, ...a.filter((x) => !CMP0.includes(x))]; }
  const urls = new Map();
  function phURL(uid) {
    if (urls.has(uid)) return urls.get(uid);
    let r = null; try { r = q("SELECT data, mime FROM prev_photos WHERE uid=?", [uid])[0]; } catch (e) { r = null; }
    const u = r ? URL.createObjectURL(new Blob([r.data], { type: r.mime || "image/jpeg" })) : null;
    urls.set(uid, u); return u;
  }
  PV.phURL = phURL;
  function photoOf(uid) { return (data().photos || []).find((p) => p.uid === uid) || null; }
  function itemOf(key) { return (data().items || []).find((it) => it.key === key) || null; }
  PV.itemOf = itemOf;
  function curSheet() { return (S.sheets || [])[S.sheetIdx] || null; }
  function curAid() { const s = curSheet(); return s ? s.analysis_id : null; }
  function idxOfAid(aid) { return (S.sheets || []).findIndex((s) => s.analysis_id === aid); }
  PV.isPrevSheet = () => { const s = curSheet(); return !!(s && s.cat === "전차도면"); };

  // ---- 층 이름 맞추기 (지하층 ↔ B1 · 1층 ↔ 1F · 지붕층 ↔ RF)
  function normSt(s) {
    s = String(s || "").replace(/\s/g, "");
    let m = /지하(\d*)층?/.exec(s); if (m) return "B" + (m[1] || "1");
    m = /^B(\d+)F?/i.exec(s) || /[-_ ]B(\d+)F?/i.exec(s); if (m) return "B" + m[1];
    if (/지붕|옥상|^RF|Roof|PH/i.test(s)) return "RF";
    m = /(\d+)층/.exec(s) || /^(\d+)F/i.exec(s) || /(\d+)F$/i.exec(s); if (m) return m[1] + "F";
    return s;
  }
  function curStory() {
    const s = curSheet(); if (!s) return "";
    if (s.cat === "전차도면") return normSt(String(s.lv || "").replace(/-\d+$/, ""));
    return normSt(s.lv || s.name || "");
  }
  PV.normSt = normSt;
  function sizeShort(it) {
    const m = (v) => (v === "" || v == null ? "?" : String(+(Number(v) / 1000).toFixed(3)));
    if (it.skind === "A") return `${m(it.b)}x${m(it.d)}`;
    if (it.skind === "cw") return `${it.cw || it.b || "?"}/${m(it.d)}`;
    if (it.skind === "L") return `L${m(it.d)}`;
    return "";
  }
  PV.sizeShort = sizeShort;

  // ---- 다시 조사한 기록 (모든 도면)
  function cmpRecs() {
    const out = [], seen = new Set();
    for (const r of S.recs || []) if (PV.isPrev(r)) { out.push({ r, si: S.sheetIdx }); seen.add(r.uid); }
    let rows = []; try { rows = q("SELECT uid, sheet_id, rec FROM surveys WHERE deleted=0"); } catch (e) { rows = []; }
    for (const row of rows) {
      if (seen.has(row.uid)) continue;
      let o = null; try { o = JSON.parse(row.rec); } catch (e) { o = null; }
      if (PV.isPrev(o)) out.push({ r: o, si: (S.sheets || []).findIndex((s) => s.id === row.sheet_id) });
    }
    return out;
  }
  function recsOf(key, all) { return (all || cmpRecs()).filter((x) => x.r.fields.prev_key === key); }
  // 상태: 검측 완료 = 초록 · 범위확대 = 빨강 · 아직 = 회색
  function statusOf(rs) { if (!rs.length) return ""; return rs.some((x) => /확대/.test((x.r.fields || {}).prev_cmp || "")) ? "grow" : "done"; }
  PV.recColor = (r) => (/확대/.test((r.fields || {}).prev_cmp || "") ? "#dc2626" : "#16a34a");
  PV.countFor = () => { const cs = curStory(), its = data().items || []; const n = its.filter((it) => normSt(it.story) === cs).length; return n || its.length; };

  // ---- 외관사진 위치 (어플에서 찍음) — meta prev_marks {uid: {aid, x, y}}
  function marks() { try { return JSON.parse((S.meta || {}).prev_marks || "{}") || {}; } catch (e) { return {}; } }

  // ================================================================ 목록 탭
  const st = { shut: new Set(), sel: null, menu: null, inited: false };
  PV.render = function () {
    const d = data(), tb = $("#lt-b"); if (!tb) return;
    $("#listBody").classList.remove("memtbl", "hide-chk"); $("#listBody").classList.add("trtbl");
    $("#lt-h").innerHTML = "";
    $("#lt-h").append(el("tr", {}, el("th", { colspan: "4" }, "전차 손상 — 줄 = 도면에서 보기 · 정보보기 = 입력 · 위치지정 = 도면에 놓기")));
    tb.innerHTML = "";
    if (!PV.has()) { tb.append(el("tr", {}, el("td", { colspan: "4", class: "empty" }, "PC 'BDOI › 현장조사 전 › 전차보고서' 에서 외관조사망도 · 사진첩을 분석한 뒤 다시 내보내면 여기에 나옵니다"))); return; }
    const all = cmpRecs(), items = d.items || [], floors = [...new Set(items.map((it) => it.story))];
    // 층 고르기 (전체 / 층)
    const sel = $("#ltFilter");
    if (sel) {
      sel.innerHTML = ""; for (const f of ["(전체)", ...floors, "외관사진"]) sel.append(el("option", { value: f }, f));
      const cs = curStory();
      if (!st.inited) { st.inited = true; const mf = floors.find((f) => normSt(f) === cs); S.pvFloor = PV.isPrevSheet() && mf ? mf : "(전체)"; }
      sel.value = S.pvFloor || "(전체)"; sel.onchange = () => { S.pvFloor = sel.value; PV.render(); };
      sel.classList.remove("hidden");
    }
    const fsel = S.pvFloor || "(전체)";
    const done = items.filter((it) => recsOf(it.key, all).length).length;
    $("#listCount").textContent = `총 ${items.length} / 조사 ${done}`;
    const grp = (id, title, open, all) => {
      const tr = el("tr", { class: "pv-grp" + (open ? " open" : "") }, el("td", { colspan: "4" }, el("b", {}, `${open ? "▾" : "▸"} ${title}`),
        all ? el("button", { class: "pv-all", onclick: (e) => { e.stopPropagation(); all(); } }, "🖼 전체보기") : ""));
      tr.addEventListener("click", () => { if (st.shut.has(id)) st.shut.delete(id); else st.shut.add(id); PV.render(); });
      tb.append(tr);
    };
    tb.append(el("tr", { class: "pv-top" }, el("td", { colspan: "4" }, `Story (총 ${items.length})`)));
    for (const f of floors) {
      if (fsel !== "(전체)" && fsel !== f) continue;
      const its = items.filter((it) => it.story === f), dn = its.filter((it) => recsOf(it.key, all).length).length;
      const open = !st.shut.has("F:" + f);
      grp("F:" + f, `${f} (총 ${its.length} / 조사 ${dn})`, open);
      if (!open) continue;
      for (const it of its) {
        const rs = recsOf(it.key, all), on = st.sel === it.key;
        const stt = statusOf(rs), cmp = rs.length ? ((rs[0].r.fields || {}).prev_cmp || "확인") : "미확인";
        // 카드 한 줄: 사진 · [번호] [상태] (📍미배치) · 부재명 + B×D · [정보보기] [위치지정]  (체험판 '전차비교' 모양)
        const ph = (it.ph || []).map((u) => phURL(u)).find(Boolean);
        const thumb = el("span", { class: "pv-th" }, ph ? el("img", { src: ph, alt: "" }) : ic("img", 18));
        const stop = (fn) => (e) => { e.stopPropagation(); st.menu = null; fn(); };
        const card = el("div", { class: "pv-card" }, thumb,
          el("div", { class: "pv-txt" },
            el("span", { class: "pv-l1" }, el("b", { class: "pv-no" }, it.no || "-"), el("span", { class: "pv-st " + (stt || "none") }, cmp),
              it.pts && it.pts.length ? "" : el("span", { class: "pv-nopos" }, "📍미배치")),
            el("span", { class: "pv-l2" }, [it.member || "", it.ctype || "", sizeShort(it).replace("x", "×")].filter(Boolean).join("  "))),     // 부재명 + 손상(균열)종류 + B×D
          el("div", { class: "pv-btns" },
            el("button", { class: "pv-b on", onclick: stop(() => infoItem(it)) }, "정보보기"),
            el("button", { class: "pv-b", onclick: stop(() => placeMenu(it)) }, "위치지정")));
        const tr = el("tr", { class: "pv-row pv-cardrow" + (on ? " sel" : "") + (stt ? " " + stt : "") + (it.pts && it.pts.length ? "" : " nopos") },
          el("td", { colspan: "4" }, card));
        rowGestures(tr, () => { st.sel = on ? null : it.key; st.menu = null; if (!on) PV.focusItem(it); else { PV.render(); draw(); } }, () => { st.sel = it.key; st.menu = it.key; PV.render(); draw(); });
        tb.append(tr);
        if (!on) continue;                                     // 다시 조사한 기록은 그 줄을 눌렀을 때만 (목록이 길어지지 않게)
        for (const { r, si } of rs) {
          const sh = (S.sheets || [])[si], fl = r.fields || {};
          const sub = el("tr", { class: "pv-sub" }, el("td", { class: "c-no" }, "↳"), el("td", { class: "c-nm" }, r.label || ""),
            el("td", { class: "c-ct" }, el("b", { class: "pv-tag" + (/확대/.test(fl.prev_cmp || "") ? " grow" : "") }, fl.prev_cmp || "비교 안함"), ` ${[fl.cmem, fl.cx_b && fl.cx_d ? fl.cx_b + "×" + fl.cx_d : ""].filter(Boolean).join(" ")}`),
            el("td", { class: "c-ea" }, sh ? sheetLabel(sh.name) : ""));
          sub.addEventListener("click", () => openRec(r, si));
          tb.append(sub);
        }
        if (st.menu === it.key) tb.append(menuRow("📋 정보보기", () => infoItem(it), () => placeMenu(it)));
      }
    }
    const phs = (d.photos || []).filter((p) => p.no == null);
    if (phs.length && (fsel === "(전체)" || fsel === "외관사진")) {
      const open = !st.shut.has("P");
      grp("P", `외관사진 (총 ${phs.length})`, open, () => gallery(phs));
      if (open) {
        const mk = marks();
        for (const p of phs) {
          const on = st.sel === p.uid, m = mk[p.uid];
          const tr = el("tr", { class: "pv-row pv-photo" + (on ? " sel" : "") + (m ? " done" : "") },
            el("td", { class: "c-no" }, "위치"), el("td", { class: "c-nm" }, p.loc || ""), el("td", { class: "c-ct" }, p.content || ""),
            el("td", { class: "c-ea" }, m ? "📍" : ""));
          rowGestures(tr, () => { st.sel = on ? null : p.uid; st.menu = null; if (!on && m) PV.focusMark(p.uid); else { PV.render(); draw(); } },
            () => { st.sel = p.uid; st.menu = p.uid; PV.render(); draw(); });
          tb.append(tr);
          if (st.menu === p.uid) tb.append(menuRow("🖼 사진보기", () => showPhotoCard(p, phs), () => placePhoto(p)));
        }
      }
    }
  };
  function menuRow(lab1, onInfo, onPlace) {
    return el("tr", { class: "sk-rowmenu" }, el("td", { colspan: "4" },
      el("button", { class: "b edit pv-info", onclick: (e) => { e.stopPropagation(); st.menu = null; onInfo(); } }, lab1),
      el("button", { class: "b ok", onclick: (e) => { e.stopPropagation(); st.menu = null; onPlace(); } }, "📍 위치지정"),
      el("button", { class: "b gray", onclick: (e) => { e.stopPropagation(); st.menu = null; PV.render(); } }, "닫기")));
  }
  function openRec(r, si) {
    const go = () => { const x = S.recs.find((y) => y.uid === r.uid); if (x) { S.listTab = "prev"; selectRec(x.uid, true); } };
    if (si >= 0 && si !== S.sheetIdx) { loadSheet(si); setTimeout(go, 60); } else go();
  }

  // ---- 도면에서 위치 보기
  function center(x, y) {
    const r = cv.getBoundingClientRect(), [px, py] = P(x, y);
    // (v2.70) 확대는 그대로 — 위치만 화면 가운데로 옮김
    S.view.ox = px - r.width / 2 / S.view.s; S.view.oy = py + r.height / 2 / S.view.s;
  }
  PV.focusItem = function (it) {
    const pts = it.pts || [];
    const here = pts.find((p) => p[4] === curAid());
    const p = here || pts[0];
    if (!p) { PV.render(); draw(); toast(`${it.story} ${it.no}번 — 전차도면에서 위치를 못 찾았습니다`); return; }
    const go = () => { center(p[0], p[1]); renderList(); draw(); };
    if (!here) { const i = idxOfAid(p[4]); if (i >= 0) { S.listTab = "prev"; loadSheet(i); S.listTab = "prev"; setTimeout(go, 60); return; } }
    go();
  };
  PV.focusMark = function (uid) {
    const m = marks()[uid]; if (!m) return;
    const go = () => { center(m.x, m.y); renderList(); draw(); };
    if (m.aid !== curAid()) { const i = idxOfAid(m.aid); if (i >= 0) { loadSheet(i); S.listTab = "prev"; setTimeout(go, 60); return; } }
    go();
  };

  // ---- 도면 위 표시 (고른 전차 손상 · 외관사진 위치)
  PV.draw = function (c) {
    if (!S.sheet || !PV.has() || S.noPrevOv) return;
    const aid = curAid(), d = data();
    const sel = st.sel && itemOf(st.sel);
    c.save();
    if (sel) for (const p of sel.pts || []) {
      if (p[4] !== aid) continue;
      const [sx, sy] = w2s(...P(p[0], p[1]));
      c.strokeStyle = "#2563eb"; c.lineWidth = 3; c.beginPath(); c.arc(sx, sy, 16, 0, 7); c.stroke();
      c.fillStyle = "rgba(37,99,235,.15)"; c.fill();
      c.font = "bold 13px sans-serif"; c.fillStyle = "#1e3a8a"; c.fillText(`${sel.story} ${sel.no}`, sx + 18, sy - 12);
    }
    const mk = marks();
    for (const p of d.photos || []) {
      const m = mk[p.uid]; if (!m || m.aid !== aid) continue;
      const [px, py] = w2s(...P(m.x, m.y)), on = st.sel === p.uid;
      const [sx, sy] = m.bx != null ? w2s(...P(m.bx, m.by)) : [px, py];
      const col = on ? "#2563eb" : "#0f766e";
      if (m.bx != null) { c.strokeStyle = col; c.lineWidth = 1.6; c.beginPath(); c.moveTo(px, py); c.lineTo(sx, sy); c.stroke();
        c.fillStyle = col; c.beginPath(); c.arc(px, py, 3.5, 0, 7); c.fill(); }
      c.fillStyle = col; c.beginPath(); c.arc(sx, sy, on ? 12 : 10, 0, 7); c.fill();
      c.font = "11px sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillStyle = "#fff"; c.fillText("📷", sx, sy + 1);
      c.textAlign = "start"; c.textBaseline = "alphabetic";
    }
    c.restore();
  };

  // ---- 사진 보기
  // 사진 보기 — 좌우로 넘기면 이전/다음 사진 · [외관사진 전체보기] [위치지정] [닫기]
  function showPhotoCard(p, list) {
    if (!p) { toast("사진없음"); return; }
    list = list && list.length ? list : [p];
    let i = Math.max(0, list.findIndex((x) => x.uid === p.uid));
    overlay((b, close) => {
      const paint = () => {
        const q2 = list[i], u = phURL(q2.uid);
        b.innerHTML = "";
        const img = u ? el("img", { src: u, class: "pv-big", draggable: "false", onclick: () => { if (!moved) zoomPhoto(u); } }) : el("div", { class: "pv-none big" }, "사진없음");
        const box = el("div", { class: "pv-swipe" }, img,
          list.length > 1 ? el("button", { class: "pv-nav l", onclick: () => go(-1) }, "‹") : "",
          list.length > 1 ? el("button", { class: "pv-nav r", onclick: () => go(1) }, "›") : "",
          list.length > 1 ? el("div", { class: "pv-cnt" }, `${i + 1} / ${list.length}`) : "");
        let x0 = null, moved = false;
        box.addEventListener("pointerdown", (e) => { x0 = e.clientX; moved = false; });
        box.addEventListener("pointermove", (e) => { if (x0 != null && Math.abs(e.clientX - x0) > 12) moved = true; });
        box.addEventListener("pointerup", (e) => { if (x0 == null) return; const dx = e.clientX - x0; x0 = null; if (Math.abs(dx) > 40) go(dx < 0 ? 1 : -1); });
        box.addEventListener("pointercancel", () => { x0 = null; });
        const mk = marks()[q2.uid];
        b.append(box,
          el("table", { class: "pv-cap" }, el("tr", {}, el("th", {}, q2.no != null ? `No.${q2.no}` : "위 치"), el("td", {}, q2.loc || "")),
            el("tr", {}, el("th", {}, "내 용"), el("td", {}, q2.content || ""))),
          el("div", { class: "btns" },
            q2.no == null ? el("button", { class: "b edit", onclick: () => { close(); gallery(outerPhotos()); } }, "외관사진\n전체보기") : "",
            el("span", { class: "sp" }),
            el("button", { class: "b ok", onclick: () => { document.querySelectorAll(".ov2").forEach((o) => o.remove()); placePhoto(q2); } }, mk ? "📍 위치 다시" : "📍 위치지정"),
            el("button", { class: "b gray", onclick: close }, "닫기")));
      };
      const go = (d) => { i = (i + d + list.length) % list.length; paint(); };
      paint();
    });
  }
  function outerPhotos() { return (data().photos || []).filter((p) => p.no == null); }
  // 외관사진 전체보기 — 미리보기처럼 목록 (누르면 크게 · 좌우로 넘기기)
  function gallery(list) {
    list = list || outerPhotos();
    if (!list.length) { toast("외관사진 없음"); return; }
    overlay((b, close) => {
      const mk = marks();
      b.append(el("h3", {}, `외관사진 전체보기 (${list.length}장)`),
        el("div", { class: "pv-gal" }, list.map((p, k) => { const u = phURL(p.uid);
          return el("button", { class: "pv-gi" + (mk[p.uid] ? " done" : ""), onclick: () => showPhotoCard(p, list) },
            u ? el("img", { src: u, loading: "lazy" }) : el("div", { class: "pv-none" }, "사진없음"),
            el("small", {}, `${k + 1}. ${p.content || p.loc || ""}`), mk[p.uid] ? el("i", {}, "📍") : ""); })),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }
  PV.gallery = gallery;
  function zoomPhoto(u) { overlay((b, close) => b.append(el("img", { src: u, style: "width:100%;border-radius:8px", onclick: close }), el("button", { class: "bigbtn ghost", onclick: close }, "닫기"))); }
  function showItemPhoto(it) {
    const p = (it.ph || []).map(photoOf).find(Boolean);
    if (!p) { toast(`${it.story} ${it.no}번 — 전차 사진 없음`); return; }
    showPhotoCard(p, (it.ph || []).map(photoOf).filter(Boolean));
  }
  PV.showPhotoCard = showPhotoCard;

  // ---- 정보보기 · 위치지정 (현재위치 / 위치변경)
  function ptOf(it) { const pts = it.pts || []; return pts.find((p) => p[4] === curAid()) || pts[0] || null; }
  function onSheetOf(aid, fn) {                  // 그 도면으로 가서 fn
    if (aid == null || aid === curAid()) { fn(); return; }
    const i = idxOfAid(aid); if (i < 0) { fn(); return; }
    loadSheet(i); S.listTab = "prev"; renderList(); setTimeout(fn, 80);
  }
  function recAt(it) { const rs = recsOf(it.key); return rs[0] || null; }
  function openExisting(x) {
    const go = () => { const r = S.recs.find((y) => y.uid === x.r.uid); if (r) { S.listTab = "prev"; selectRec(r.uid, true); } };
    if (x.si >= 0 && x.si !== S.sheetIdx) { loadSheet(x.si); S.listTab = "prev"; setTimeout(go, 80); } else go();
  }
  function atRecog(it) {                         // 인식된 위치 → 검측점 자리 (점 + 번호 동그라미 쪽 지시선)
    const p = ptOf(it); if (!p) return null;
    const a = P(p[0], p[1]); let bb = P(p[2], p[3]);
    if (Math.hypot(bb[0] - a[0], bb[1] - a[1]) < 1) bb = [a[0] + 26 / S.view.s, a[1] + 30 / S.view.s];
    return Object.assign({}, locate(a[0], a[1]), { lead: { bub: bb, mark: "dot" } });
  }
  function infoItem(it) {                        // 정보보기 = 입력창 (저장 = 검측 완료)
    const x = recAt(it);
    if (x) { openExisting(x); return; }
    const p = ptOf(it);
    onSheetOf(p ? p[4] : null, () => { if (p) { center(p[0], p[1]); draw(); } crackAdd(atRecog(it), { prev: it }); });
  }
  function placeMenu(it) {
    overlay((b, close) => {
      const x = recAt(it), p = ptOf(it);
      b.append(el("h3", {}, `${it.story} ${it.no}번 — 위치지정`),
        el("p", { class: "small" }, x ? `${x.r.label} 의 위치를 바꿉니다.` : "위치를 정하면 바로 입력창이 열립니다 (저장 = 검측 완료)."),
        el("div", { class: "pv-place" },
          el("button", { class: "bigbtn" + (p ? "" : " dis"), onclick: () => { if (!p) { toast("인식된 위치가 없습니다 — 위치변경으로 찍으세요"); return; } close(); placeRecog(it, x); } },
            el("b", {}, "📍 현재위치"), el("small", {}, "지금 인식된 위치에")),
          el("button", { class: "bigbtn ghost", onclick: () => { close(); placeDrag(it, x); } }, el("b", {}, "✋ 위치변경"), el("small", {}, "도면에서 끌어서"))),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }
  function placeRecog(it, x) {
    const p = ptOf(it);
    onSheetOf(p[4], () => {
      center(p[0], p[1]);
      if (!x) { crackAdd(atRecog(it), { prev: it }); draw(); return; }
      const r = S.recs.find((y) => y.uid === x.r.uid);
      if (!r) { toast(`${x.r.label} 은 다른 도면에 있습니다 — 위치변경을 쓰세요`); return; }
      if (!guardEdit()) return;
      const a = atRecog(it), [ax, ay] = A(...a.p);
      r.x = ax; r.y = ay; r.member = a.m ? a.m.i : r.member; applyLead(r, a.lead); r.updated = nowIso(); saveRec(r);
      st.sel = it.key; renderList(); draw(); toast(`${r.label} — 인식된 위치로 옮겼습니다`);
    });
  }
  function placeDrag(it, x) {
    if (x) {
      const go = () => { const r = S.recs.find((y) => y.uid === x.r.uid); if (r) startPlacing(r); };
      if (x.si >= 0 && x.si !== S.sheetIdx) { loadSheet(x.si); S.listTab = "prev"; setTimeout(go, 80); } else go();
      return;
    }
    if (S.mode !== "point" && typeof setMode === "function") { setMode("point"); S.listTab = "prev"; }
    S.pvPlace = { item: it }; renderList(); draw();
    hint(`${it.story} ${it.no}번(${it.content}) — 도면에서 누른 채 끌어서 위치를 정하세요`);
  }
  function placePhoto(p) {
    if (S.mode !== "point" && typeof setMode === "function") { setMode("point"); S.listTab = "prev"; }
    S.pvPlace = { photo: p }; renderList(); draw();
    hint(`외관사진 '${p.content || p.loc}' — 찍은 자리를 누른 채 끌어서 사진 표시 위치에 놓으세요`);
  }
  PV.placeAt = function (a, b) {
    const pl = S.pvPlace; S.pvPlace = null; hint("");
    if (!pl) return false;
    if (pl.photo) {
      const mk = marks(), [x, y] = A(a[0], a[1]), bb = b ? A(b[0], b[1]) : null;
      mk[pl.photo.uid] = Object.assign({ aid: curAid(), x: +x.toFixed(1), y: +y.toFixed(1) }, bb ? { bx: +bb[0].toFixed(1), by: +bb[1].toFixed(1) } : {});
      saveMeta("prev_marks", JSON.stringify(mk)); st.sel = pl.photo.uid; renderList(); draw();
      toast(`외관사진 위치 저장 — ${pl.photo.content || pl.photo.loc}`); return true;
    }
    const L = locate(a[0], a[1]);
    const lead = { bub: b || [a[0] + 26 / S.view.s, a[1] + 30 / S.view.s], mark: "dot" };
    crackAdd(Object.assign({}, L, { lead }), { prev: pl.item });
    return true;
  };

  // ================================================================ 균열·손상 창: 전차보고서 내용
  PV.pickPage = function (b, o) {
    const d = data(), cs = curStory(), all = cmpRecs();
    const floors = [...new Set((d.items || []).map((it) => it.story))].sort((x, y) => (normSt(y) === cs) - (normSt(x) === cs));
    b.append(el("h3", {}, "전차보고서 내용 — 손상 고르기"));
    const box = el("div", { class: "pv-pick" });
    for (const f of floors) {
      const its = d.items.filter((it) => it.story === f);
      box.append(el("div", { class: "grp" }, `${f}${normSt(f) === cs ? " (지금 도면 층)" : ""} — ${its.length}개`));
      for (const it of its) {
        const n = recsOf(it.key, all).length;
        box.append(el("button", { class: "opt pv-opt" + (n ? " done" : ""), onclick: () => o.onPick(it) },
          el("b", {}, it.no || "-"), el("span", {}, `${it.member || ""} · ${it.content || ""}`), el("small", {}, sizeShort(it) + (n ? ` ✓${n}` : ""))));
      }
    }
    b.append(box, el("div", { class: "btns" }, el("button", { class: "b gray", onclick: o.onBack }, "‹ 종류"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: o.onClose }, "취소")));
  };
  // 전차 손상의 번호 — '1 기둥+벽체' · '지하 6.2 2층' 처럼 옆 칸 글자가 섞여도 번호만 (PC prev_report.place_items 와 같음)
  PV.noOf = (it) => { const m = /(?<![\d.])\d+(?:\.\d+)*(?![\d.]|\s*층)/.exec(String((it && it.no) || "")); return m ? m[0] : ""; };
  // 그 도면(전차도면)에 그려진 전차번호 (정수만)
  PV.sheetNos = (sid) => {
    const sh = (S.sheets || []).find((s) => s.id === sid), out = new Set(); if (!sh || sh.analysis_id == null) return out;
    for (const it of data().items || []) if ((it.pts || []).some((p) => p[4] === sh.analysis_id)) { const n = PV.noOf(it); if (/^\d+$/.test(n)) out.add(+n); }
    return out;
  };
  PV.openRec = (r) => openRec(r, S.sheetIdx);
  PV.initRec = function (rec, it) {
    const t = CRACK_BY[it.ctype] ? it.ctype : "기타", code = "O" + (CRACK_BY[t] || { code: "ET" }).code;
    rec.label = PV.noOf(it) || code + crackNextNo(code);      // (v2.131) 전차번호 그대로 (번호를 못 읽은 손상만 ORB1 …)
    rec.no = parseInt(rec.label) || rec.no;
    rec.fields = { ctype: t, cmem: it.cmem || it.member || "", cx_b: it.b || "", cx_d: it.d || "", prev_key: it.key, prev_txt: it.content || "",
      prev_skind: it.skind || "", prev_cmp: "" };
    if (it.ea && it.ea !== "1") rec.fields.ea = String(it.ea);
    return t;
  };
  const CHIPS = { A: [100, 200, 300, 400, 500, 1000, 1500, 2000], cwB: [0.1, 0.2, 0.3, 0.5, 1.0, 2.0], cwD: [300, 500, 1000, 1500, 2000, 3000] };
  function numRow(lab, val, chips, can, set) {
    const inp = el("input", { type: "number", class: "sk-num", inputmode: "decimal", step: "any", value: val ?? "" });
    if (!can) inp.disabled = true;
    inp.onchange = () => set(inp.value, false);
    return el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, lab), inp,
      el("div", { class: "sk-chips" }, chips.map((c) => el("button", { class: String(c) === String(val) ? "on" : "", onclick: () => { if (can) set(String(c), true); } }, String(c)))));
  }
  function cmpRow(cur, can, set) {
    const row = el("div", { class: "pv-cmp" }, el("span", { class: "pv-lab" }, "전차\n비교"));
    for (const t of cmpOpts()) row.append(el("button", { class: "pv-cb" + (cur === t ? " on" : "") + (can ? "" : " dim"), onclick: () => { if (can) set(cur === t ? "" : t); } }, t));
    row.append(el("button", { class: "pv-cb add" + (can ? "" : " dim"), onclick: () => {
      if (!can) return;
      overlay((b, close) => { const inp = el("input", { type: "text", class: "sk-input", placeholder: "예: 일부 보수, 진행 중" });
        b.append(el("h3", {}, "전차비교 — 추가"), inp, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
          el("button", { class: "b ok", onclick: () => { const v = inp.value.trim(); close(); if (!v) return;
            let a = []; try { a = JSON.parse(S.meta.prev_cmp_opts || "[]") || []; } catch (e) { a = []; }
            if (!a.includes(v) && !CMP0.includes(v)) { a.push(v); saveMeta("prev_cmp_opts", JSON.stringify(a)); }
            set(v); } }, "확인")));
        setTimeout(() => inp.focus(), 50); });
    } }, "+추가"));
    return row;
  }
  function photoRow(it, rec, can, onFiles, getT, after) {
    const old = (it && it.ph || []).map(photoOf).filter(Boolean);
    const ou = old.length ? phURL(old[0].uid) : null;
    const cur = el("div", { class: "pv-cur" });
    for (const id of rec.photos || []) cur.append(photoCell(rec, id, can, getT, after));
    const cam = el("input", { type: "file", accept: "image/*", capture: "environment", multiple: "", hidden: "" });
    const gal = el("input", { type: "file", accept: "image/*", multiple: "", hidden: "" });
    cam.onchange = gal.onchange = (ev) => onFiles([...ev.target.files], ev.target);
    if (!(rec.photos || []).length) cur.append(el("div", { class: "pv-none" }, "아직 없음"));
    return el("div", { class: "pv-phrow" },
      el("span", { class: "pv-lab" }, "전차\n사진"),
      el("div", { class: "pv-old" }, ou ? el("img", { src: ou, onclick: () => showPhotoCard(old[0]) }) : el("div", { class: "pv-none" }, "사진없음"),
        old.length > 1 ? el("small", {}, `+${old.length - 1}장`) : ""),
      el("span", { class: "pv-lab" }, "현재\n사진"), cur,
      can ? el("div", { class: "pv-cambtns" }, el("button", { class: "pv-shot", onclick: () => cam.click() }, "촬\n영"), el("button", { class: "pv-alb", onclick: () => gal.click() }, "앨범")) : "",
      cam, gal);
  }
  // 입력 칸 (새로 만들기 창 · 오른쪽 기록 창 공통) — set(k, v, rerender)
  function fields(box, rec, it, can, set, rerender) {
    const fl = rec.fields || {}, sk = fl.prev_skind || (it && it.skind) || "A";
    box.append(el("div", { class: "pv-old-info" }, it ? `전차 ${it.story} ${it.no}번 · ${it.member || ""} · ${it.size || "규모 없음"}${it.ea ? ` · ${it.ea}개소` : ""}${it.cmp ? ` · ${it.cmp}` : ""}` : "전차 손상 (PC 자료 없음)"),
      el("div", { class: "lab8" }, "부재"), memGrid(fl.cmem, can, (v) => set("cmem", v, true)),
      numRow(sk === "cw" ? "B (mm) 폭" : "B (mm)", fl.cx_b, sk === "cw" ? CHIPS.cwB : CHIPS.A, can, (v, r) => set("cx_b", v, r)),
      numRow(sk === "cw" ? "D (mm) 길이" : "D (mm)", fl.cx_d, sk === "cw" ? CHIPS.cwD : CHIPS.A, can, (v, r) => set("cx_d", v, r)),
      eaInput(fl.ea, can, (v) => set("ea", v, false)),
      cmpRow(fl.prev_cmp, can, (v) => set("prev_cmp", v, true)));
    void rerender;
  }
  PV.oldForm = function (b, rec, it, o) {
    b.append(el("h3", { class: "pv-title" }, `${/^\d/.test(rec.label) ? rec.label + "번" : rec.label} · (OLD)${it.content || ""}`));
    if (o.onNo && crackDups(rec.label, rec).length) b.append(el("div", { class: "ck-dupnote" }, el("span", {}, `⚠ ${rec.label}번은 이 도면에 또 있습니다`), el("button", { class: "val", onclick: o.onNo }, "번호 바꾸기")));
    fields(b, rec, it, true, (k, v, r) => { rec.fields[k] = v; if (r) o.render(); }, o.render);
    b.append(photoRow(it, rec, true, async (files, inp) => { const ids = await addPhotoFiles(files, rec); rec.photos.push(...ids); inp.value = ""; o.render(); },
      () => rec, o.render));
    b.append(el("p", { class: "small" }, `사진 이름: ${sheetPart()}${stemOf(rec)} · 두 장부터 …-01, …-02`), notesBox(rec, true, () => rec, o.render));
    b.append(el("div", { class: "btns" }, el("button", { class: "b gray", onclick: o.onBack }, "‹ 종류"), el("span", { class: "sp" }),
      el("button", { class: "b gray", onclick: o.onCancel }, "취소"),
      o.at ? el("button", { class: "b ok", onclick: () => o.onSave(false) }, "💾 저장") :
        [el("button", { class: "b edit", onclick: () => o.onSave(false) }, "저장"), el("button", { class: "b ok", onclick: () => o.onSave(true) }, "저장 후 도면에 배치")]));
  };
  // 오른쪽 기록 창 (도면의 ORB1 … 을 열었을 때)
  PV.panel = function (f, rec, editing, ro) {
    const it = itemOf(rec.fields.prev_key);
    f.append(el("div", { class: "pv-title2" }, `(OLD)${(it && it.content) || rec.fields.prev_txt || ""}`));
    fields(f, rec, it, editing && !ro, (k, v, r) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields[k] = v; if (r) renderForm(); }, renderForm);
    f.append(photoRow(it, rec, !ro, async (files, inp) => { if (!beginEdit()) return; const ids = await addPhotoFiles(files, S.edit); S.edit.photos.push(...ids); inp.value = ""; renderForm(); toast(`사진 ${ids.length}장 — 저장을 누르세요`); },
      () => (beginEdit() ? S.edit : null), renderForm));
    if (!ro && isPlaced(rec)) f.append(el("button", { class: "val wide", onclick: () => startPlacing(rec) }, "↻ 이 위치 다시 지정"));
  };

  // ---- 전차도면 겹치기 (PC '평면도에 겹치기' — 색 있는 부분만 투명 그림) · '전차' 버튼으로 켬/끔
  const ovImgs = new Map();
  function ovsHere() { const a = curAid(); return (data().overlays || []).filter((o) => o.dst === a && o.rect); }
  PV.hasOverlay = () => ovsHere().length > 0;
  PV.drawOverlay = function (c) {
    if (S.noPrevOv) return;
    for (const o of ovsHere()) {
      let im = ovImgs.get(o.uid);
      if (!im) { const u = phURL(o.uid); if (!u) continue; im = new Image(); im.onload = () => draw(); im.src = u; ovImgs.set(o.uid, im); }
      if (!im.complete || !im.naturalWidth) continue;
      const [x0, y0, x1, y1] = o.rect, a = w2s(...P(x0, y1)), b = w2s(...P(x1, y0));
      const iw = im.naturalWidth, ih = im.naturalHeight, kx = iw / (b[0] - a[0]), ky = ih / (b[1] - a[1]);
      const vx0 = Math.max(0, a[0]), vy0 = Math.max(0, a[1]), vx1 = Math.min(VW, b[0]), vy1 = Math.min(VH, b[1]);
      if (vx1 <= vx0 || vy1 <= vy0) continue;
      c.drawImage(im, (vx0 - a[0]) * kx, (vy0 - a[1]) * ky, (vx1 - vx0) * kx, (vy1 - vy0) * ky, vx0, vy0, vx1 - vx0, vy1 - vy0);
    }
  };
  try { S.noPrevOv = localStorage.getItem("noPrevOv") === "1"; } catch (e) { S.noPrevOv = false; }
  PV.paintOvBtn = function () {
    const b = document.getElementById("btnPrevOv"); if (!b) return;
    b.classList.toggle("hidden", !PV.has() && !PV.hasOverlay()); b.classList.toggle("off", !!S.noPrevOv);   // 전차보고서가 있으면 늘 보임
    b.title = S.noPrevOv ? "전차 표시 켜기" : "전차 표시 끄기";
  };
  PV.toggleOverlay = function () {
    S.noPrevOv = !S.noPrevOv; try { localStorage.setItem("noPrevOv", S.noPrevOv ? "1" : "0"); } catch (e) { /* ignore */ }
    PV.paintOvBtn(); draw(); toast(S.noPrevOv ? "전차 표시 끔 — 겹친 전차도면 · 전차 손상 위치" : "전차 표시 켬", 1300);
  };

  // ---- 도면 바뀜 → 전차도면이면 목록 = 전차비교
  PV.onSheet = function () {
    const b = document.querySelector('#listTabs [data-t="prev"]');
    if (b) b.classList.toggle("hidden", !PV.has());
    PV.paintOvBtn(); if (window.MONO) MONO.paint();
    // 전차도면이면 목록 = 전차비교 — 단, 내가 조사목록 · 스케치목록 · 일람표를 골라 둔 때는 그대로 (조사목록 줄을 눌러 도면이 바뀌어도)
    if (PV.isPrevSheet() && PV.has() && (!S.listTab || S.listTab === "prev")) { S.listTab = "prev"; st.inited = false; }
    else if (S.listTab === "prev" && !PV.has()) S.listTab = null;
  };
  PV.clearSel = () => { st.sel = null; st.menu = null; };
  window.PV = PV;
})();
