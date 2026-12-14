/* StrCAD 현장조사 — 전차비교 (PC 에서 분석한 전차 정밀안전진단 보고서: 외관조사망도 손상 · 현장조사 사진첩)
   · 목록 탭 '전차비교' : 층별 손상(번호 · 부재 · 손상내용 · 규모) + 다시 조사한 기록(ORB1 …) · 외관사진(위치 · 내용)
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
  PV.countFor = () => { const cs = curStory(), its = data().items || []; const n = its.filter((it) => normSt(it.story) === cs).length; return n || its.length; };

  // ---- 외관사진 위치 (어플에서 찍음) — meta prev_marks {uid: {aid, x, y}}
  function marks() { try { return JSON.parse((S.meta || {}).prev_marks || "{}") || {}; } catch (e) { return {}; } }

  // ================================================================ 목록 탭
  const st = { shut: new Set(), sel: null, menu: null, inited: false };
  PV.render = function () {
    const d = data(), tb = $("#lt-b"); if (!tb) return;
    $("#listBody").classList.remove("memtbl", "hide-chk"); $("#listBody").classList.add("trtbl");
    $("#lt-h").innerHTML = "";
    $("#lt-h").append(el("tr", {}, ["번호", "부재명", "내용", "규모"].map((t, i) => el("th", { class: ["c-no", "c-nm", "c-ct", "c-ea"][i] }, t))));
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
    const grp = (id, title, open) => {
      const tr = el("tr", { class: "pv-grp" + (open ? " open" : "") }, el("td", { colspan: "4" }, el("b", {}, `${open ? "▾" : "▸"} ${title}`)));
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
        const tr = el("tr", { class: "pv-row" + (on ? " sel" : "") + (rs.length ? " done" : "") + (it.pts && it.pts.length ? "" : " nopos") },
          el("td", { class: "c-no" }, it.no || "-"), el("td", { class: "c-nm" }, it.member || ""),
          el("td", { class: "c-ct" }, it.content || "", it.ph && it.ph.length ? el("span", { class: "pv-cam" }, " 📷") : ""),
          el("td", { class: "c-ea" }, sizeShort(it)));
        rowGestures(tr, () => { st.sel = on ? null : it.key; st.menu = null; if (!on) PV.focusItem(it); else { PV.render(); draw(); } }, () => { st.sel = it.key; st.menu = it.key; PV.render(); draw(); });
        tb.append(tr);
        for (const { r, si } of rs) {
          const sh = (S.sheets || [])[si], fl = r.fields || {};
          const sub = el("tr", { class: "pv-sub" }, el("td", { class: "c-no" }, "↳"), el("td", { class: "c-nm" }, r.label || ""),
            el("td", { class: "c-ct" }, el("b", { class: "pv-tag" }, fl.prev_cmp || "비교 안함"), ` ${[fl.cmem, fl.cx_b && fl.cx_d ? fl.cx_b + "×" + fl.cx_d : ""].filter(Boolean).join(" ")}`),
            el("td", { class: "c-ea" }, sh ? sheetLabel(sh.name) : ""));
          sub.addEventListener("click", () => openRec(r, si));
          tb.append(sub);
        }
        if (st.menu === it.key) tb.append(menuRow(() => showItemPhoto(it), () => placeItem(it)));
      }
    }
    const phs = (d.photos || []).filter((p) => p.no == null);
    if (phs.length && (fsel === "(전체)" || fsel === "외관사진")) {
      const open = !st.shut.has("P");
      grp("P", `외관사진 (총 ${phs.length})`, open);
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
          if (st.menu === p.uid) tb.append(menuRow(() => showPhotoCard(p), () => placePhoto(p)));
        }
      }
    }
  };
  function menuRow(onPhoto, onPlace) {
    return el("tr", { class: "sk-rowmenu" }, el("td", { colspan: "4" },
      el("button", { class: "b edit", onclick: (e) => { e.stopPropagation(); onPhoto(); } }, "🖼 사진보기"),
      el("button", { class: "b ok", onclick: (e) => { e.stopPropagation(); st.menu = null; onPlace(); } }, "📍 위치 찍기"),
      el("button", { class: "b gray", onclick: (e) => { e.stopPropagation(); st.menu = null; PV.render(); } }, "닫기")));
  }
  function openRec(r, si) {
    const go = () => { const x = S.recs.find((y) => y.uid === r.uid); if (x) { S.listTab = "prev"; showRec(x.uid, true); } };
    if (si >= 0 && si !== S.sheetIdx) { loadSheet(si); setTimeout(go, 60); } else go();
  }

  // ---- 도면에서 위치 보기
  function center(x, y) {
    const r = cv.getBoundingClientRect(), [px, py] = P(x, y);
    S.view.s = Math.max(S.view.s, Math.min(r.width, r.height) / 9000);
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
    if (!S.sheet || !PV.has()) return;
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
      const [sx, sy] = w2s(...P(m.x, m.y)), on = st.sel === p.uid;
      c.fillStyle = on ? "#2563eb" : "#0f766e"; c.beginPath(); c.arc(sx, sy, on ? 11 : 9, 0, 7); c.fill();
      c.font = "11px sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillStyle = "#fff"; c.fillText("📷", sx, sy + 1);
      c.textAlign = "start"; c.textBaseline = "alphabetic";
    }
    c.restore();
  };

  // ---- 사진 보기
  function showPhotoCard(p) {
    if (!p) { toast("사진없음"); return; }
    const u = phURL(p.uid);
    overlay((b, close) => {
      b.append(u ? el("img", { src: u, class: "pv-big", onclick: () => zoomPhoto(u) }) : el("div", { class: "pv-none big" }, "사진없음"),
        el("table", { class: "pv-cap" }, el("tr", {}, el("th", {}, p.no != null ? `No.${p.no}` : "위 치"), el("td", {}, p.loc || "")),
          el("tr", {}, el("th", {}, "내 용"), el("td", {}, p.content || ""))),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }
  function zoomPhoto(u) { overlay((b, close) => b.append(el("img", { src: u, style: "width:100%;border-radius:8px", onclick: close }), el("button", { class: "bigbtn ghost", onclick: close }, "닫기"))); }
  function showItemPhoto(it) {
    const p = (it.ph || []).map(photoOf).find(Boolean);
    if (!p) { toast(`${it.story} ${it.no}번 — 전차 사진 없음`); return; }
    showPhotoCard(p);
  }
  PV.showPhotoCard = showPhotoCard;

  // ---- 위치 찍기
  function placeItem(it) {
    if (S.mode !== "point" && typeof setMode === "function") { setMode("point"); S.listTab = "prev"; }
    S.pvPlace = { item: it }; renderList(); draw();
    hint(`${it.story} ${it.no}번(${it.content}) — 지금 상태를 조사할 위치를 누르세요 (끌면 번호 위치)`);
  }
  function placePhoto(p) {
    if (S.mode !== "point" && typeof setMode === "function") { setMode("point"); S.listTab = "prev"; }
    S.pvPlace = { photo: p }; renderList(); draw();
    hint(`외관사진 '${p.content || p.loc}' — 찍은 위치를 누르세요`);
  }
  PV.placeAt = function (a, b) {
    const pl = S.pvPlace; S.pvPlace = null; hint("");
    if (!pl) return false;
    if (pl.photo) {
      const mk = marks(), [x, y] = A(a[0], a[1]);
      mk[pl.photo.uid] = { aid: curAid(), x: +x.toFixed(1), y: +y.toFixed(1) };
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
  PV.initRec = function (rec, it) {
    const t = CRACK_BY[it.ctype] ? it.ctype : "기타", code = "O" + (CRACK_BY[t] || { code: "ET" }).code;
    rec.label = code + crackNextNo(code);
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
  function photoRow(it, rec, can, onFiles, onDel) {
    const old = (it && it.ph || []).map(photoOf).filter(Boolean);
    const ou = old.length ? phURL(old[0].uid) : null;
    const cur = el("div", { class: "pv-cur" });
    for (const id of rec.photos || []) { const u = photoURL(id);
      cur.append(el("div", { class: "ph" }, u ? el("img", { src: u, onclick: () => zoomPhoto(u) }) : "?",
        can ? el("button", { class: "del", onclick: () => onDel(id) }, "✕") : "")); }
    const cam = el("input", { type: "file", accept: "image/*", capture: "environment", hidden: "" });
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
    b.append(el("h3", { class: "pv-title" }, `${rec.label} · (OLD)${it.content || ""}`));
    fields(b, rec, it, true, (k, v, r) => { rec.fields[k] = v; if (r) o.render(); }, o.render);
    b.append(photoRow(it, rec, true, async (files, inp) => { const ids = await addPhotoFiles(files, rec); rec.photos.push(...ids); inp.value = ""; o.render(); },
      (id) => { rec.photos = rec.photos.filter((x) => x !== id); run("DELETE FROM photos WHERE uid=?", [id]); o.render(); }));
    b.append(el("p", { class: "small" }, `사진 이름: crack_${rec.label}_01, _02 …`), notesBox(rec, true, () => rec, o.render));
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
      (id) => { if (!beginEdit()) return; S.edit.photos = S.edit.photos.filter((x) => x !== id); renderForm(); }));
    if (!ro && isPlaced(rec)) f.append(el("button", { class: "val wide", onclick: () => startPlacing(rec) }, "↻ 이 위치 다시 지정"));
  };

  // ---- 도면 바뀜 → 전차도면이면 목록 = 전차비교
  PV.onSheet = function () {
    const b = document.querySelector('#listTabs [data-t="prev"]');
    if (b) b.classList.toggle("hidden", !PV.has());
    if (PV.isPrevSheet() && PV.has()) { S.listTab = "prev"; st.inited = false; }
    else if (S.listTab === "prev" && !PV.has()) S.listTab = null;
  };
  PV.clearSel = () => { st.sel = null; st.menu = null; };
  window.PV = PV;
})();
