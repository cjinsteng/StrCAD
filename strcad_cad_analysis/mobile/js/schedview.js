/* StrCAD 현장조사 — 부재검측 '찾기' · 일람표 캡쳐본 보기 (v2.55)
 *
 *   부재검측 입력창 [찾기] → 일람표 인식 부재 (부재 SECTION › Girder · Beam · Column · Wall …)
 *       줄 누르기 = 이 기록에 부재명·치수·설계값 연결      [보기] = 일람표 캡쳐본
 *   캡쳐본 (PC 일람표 DXF 의 그 부재 칸 — 파일 전체 선이 같이 와서 옆으로 옮길 수 있음)
 *       [▾ 인식]          보이는 범위의 글자로 배근 읽기 → 아래에 단면 그림 · [수정] · [배근에 입히기]
 *       [캡쳐본위치이동]  → [완료] : 밀어서·확대축소로 위치 맞추고 고정 (meta sched_views)
 *       [스케치]          → [저장] : 그림 위에 그리기 (meta sched_sketch → PC 일람표 목록에 ● 빨간 점)
 *   키 = 부호|층 (PC story_ui.sched_key 와 같음)
 */
(function () {
  const KG = [["girder", "Girder", "거더"], ["beam", "Beam", "보"], ["column", "Column", "기둥"], ["wall", "Wall", "벽체"], ["slab", "Slab", "슬래브"]];
  const KG_KO = Object.fromEntries(KG.map(([k, , ko]) => [k, ko]));
  const KIND_TO_MEM = { girder: "큰보", beam: "작은보", column: "기둥", wall: "내력벽", masonry: "조적벽", slab: "슬래브" };
  const MEM_TO_KG = { 큰보: "girder", 거더: "girder", 작은보: "beam", 보: "beam", 기둥: "column", 내력벽: "wall", 벽체: "wall", 조적벽: "wall", 슬래브: "slab", 바닥: "slab" };
  const st = { open: new Set(["SEC"]), q: "", scope: null };

  // ------------------------------------------------------------------ 자료
  let dwgMeta = null, dwgCache = {};
  function dwgFiles() {
    const raw = (S.meta || {}).sched_dwg || "";
    if (raw !== dwgMeta) { dwgMeta = raw; try { dwgCache = raw ? JSON.parse(raw) : {}; } catch (e) { dwgCache = {}; } }
    return dwgCache;
  }
  const keyOf = (e) => `${e.code || e.name || ""}|${e.story || ""}`;
  function metaObj(k) { try { const v = JSON.parse((S.meta || {})[k] || "{}"); return v && typeof v === "object" ? v : {}; } catch (e) { return {}; } }
  function setMetaObj(k, v) { saveMeta(k, JSON.stringify(v)); }
  const sketches = () => metaObj("sched_sketch");
  const hasSketch = (e) => !!sketches()[keyOf(e)];
  function entries() { return (S.sched || []).filter((e) => e.src !== "section"); }
  function codeNum(e) {                               // 'G12' → ['G', '12'] (층 앞글자 -1G12 · 1G12 는 name 으로)
    const n = String(e.name || e.code || "").toUpperCase().replace(/\s/g, "");
    const m = /^([A-Z]+)(\d+[A-Z0-9\-]*)$/.exec(n) || /([A-Z]+)(\d+[A-Z0-9\-]*)$/.exec(n);
    return m ? [m[1], m[2]] : ["", n];
  }
  const sizeOf = (e) => (e.kind === "wall" || e.kind === "slab" ? (e.b ? `THK ${Math.round(e.b)}` : "") : (e.b ? `${Math.round(e.b)}X${e.h ? Math.round(e.h) : "?"}` : ""));
  function curStory() { return window.TR && TR.sheetStory ? TR.sheetStory() : ""; }
  function onStory(e, s0) { return window.TR && TR.storyList ? TR.storyList(e.story).includes(s0) : String(e.story || "") === s0; }
  function recCount(e) {
    const [c, n] = codeNum(e); if (!c) return 0;
    return S.recs.filter((r) => (S.purposes[r.purpose] || {}).size && typeof nameParts3 === "function" && (() => { const p = nameParts3(r); return p[1] === c && String(p[2]) === n; })()).length;
  }

  // ------------------------------------------------------------------ 찾기 (일람표 인식 부재)
  function openFind() {
    const rec = S.edit || S.sel;
    const all = entries();
    if (!all.length) { toast("일람표가 없습니다 — PC 에서 일람표를 가져온 뒤 휴대폰으로 내보내세요", 3500); return; }
    const s0 = curStory();
    if (st.scope == null) st.scope = s0 && all.some((e) => onStory(e, s0)) ? "story" : "all";
    if (rec) { const k = MEM_TO_KG[nameParts3(rec)[0]]; if (k) { st.open.add("SEC"); st.open.add("K:" + k); } }
    const close = sheet((b) => {
      const render = () => {
        b.innerHTML = "";
        const q = el("input", { type: "search", class: "sk-input fd-q", placeholder: "부재명 찾기 (예: G1, 2B3)", value: st.q });
        q.oninput = () => { st.q = q.value; paint(); };
        const seg = el("div", { class: "seg fd-scope" },
          el("button", { class: st.scope === "story" ? "on" : "", disabled: s0 ? null : "", onclick: () => { st.scope = "story"; render(); } }, s0 ? `${/^-\d/.test(s0) ? "B" + s0.slice(1) : s0 === "R" ? "지붕" : s0 + "F"} 일람표` : "층 일람표"),
          el("button", { class: st.scope === "all" ? "on" : "", onclick: () => { st.scope = "all"; render(); } }, "전체 일람표"));
        const tbl = el("table", { class: "fd-tbl" }), tb = el("tbody");
        tbl.append(el("thead", {}, el("tr", {}, el("th", {}, "번호"), el("th", {}, "부재명"), el("th", {}, "내용"), el("th", {}))), tb);
        b.append(el("h3", {}, "일람표 인식 부재"), el("div", { class: "fd-top" }, q, seg), el("div", { class: "fd-wrap" }, tbl),
          el("p", { class: "small" }, "줄을 누르면 이 기록에 부재명·치수·설계값 연결 · 길게 누르면 부재 복사(층·이름 바꿔 등록) · [보기] = 일람표 캡쳐본 · ● 초록 = 검측 기록 · ● 빨강 = 현장 스케치"),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => close() }, "닫기")));
        const paint = () => {
          tb.innerHTML = "";
          const qq = st.q.trim().toUpperCase().replace(/\s/g, "");
          let L = entries().filter((e) => !qq || String(e.code || "").toUpperCase().includes(qq) || String(e.name || "").toUpperCase().includes(qq));
          if (st.scope === "story" && s0) L = L.filter((e) => !e.story || onStory(e, s0));        // 이 층 + 층 미표기
          const grp = (key, text, cls) => { const open = st.open.has(key) || !!qq;
            const tr = el("tr", { class: "tg " + cls + (open ? " open" : "") }, el("td", { colspan: "4" }, `${open ? "▾" : "▸"} ${text}`));
            tr.onclick = () => { if (st.open.has(key)) st.open.delete(key); else st.open.add(key); paint(); }; tb.append(tr); return open; };
          if (!grp("SEC", `부재 SECTION (총 ${L.length})`, "tg-top")) return;
          for (const [k, en] of KG) {
            const ks = L.filter((e) => (e.kind === "masonry" ? "wall" : e.kind || "beam") === k)
              .sort((a, b) => String(a.code || a.name).localeCompare(String(b.code || b.name), "ko", { numeric: true }));
            if (!ks.length) continue;
            const nrec = ks.reduce((a, e) => a + (recCount(e) ? 1 : 0), 0);
            if (!grp("K:" + k, `${en}(총 ${ks.length} / 조사 ${nrec})`, "tg-kind")) continue;
            for (const e of ks.slice(0, qq ? 400 : 2000)) {
              const n = recCount(e), sk = hasSketch(e);
              const nm = el("b", {}, e.code || e.name, n ? el("i", { class: "fd-dot ok", title: "검측 기록" }, "●") : "", sk ? el("i", { class: "fd-dot sk", title: "현장 스케치" }, "●") : "");
              const tr = el("tr", { class: "fd-row" + (rec && rec.design && (rec.design.code === (e.code || e.name)) ? " sel" : "") },
                el("td", { class: "c-no" }, ""), el("td", { class: "c-nm" }, nm), el("td", { class: "c-ct" }, sizeOf(e)),
                el("td", { class: "c-bt" }, el("button", { class: "fd-view", onclick: (ev) => { ev.stopPropagation(); viewer(e); } }, "보기")));
              let lp = null, lpd = false;                 // 길게 누르기 = 부재 복사 (층·이름 바꿔 등록)
              tr.addEventListener("pointerdown", () => { lpd = false; lp = setTimeout(() => { lpd = true; if (window.TR && TR.copyAs) TR.copyAs(e, paint); }, 550); });
              for (const ev of ["pointerup", "pointercancel", "pointerleave"]) tr.addEventListener(ev, () => clearTimeout(lp));
              tr.oncontextmenu = (ev) => ev.preventDefault();
              tr.onclick = () => { if (lpd) { lpd = false; return; } if (applyBasic(e)) close(); };
              tb.append(tr);
            }
          }
        };
        paint();
      };
      render();
    });
  }

  // 줄 누르기: 이 기록에 부재명(종류·기호·번호) · 치수 · 설계값
  function applyBasic(e, quiet) {
    if (!S.edit) { if (!S.sel || !beginEdit()) { toast("검측 기록을 열고 ✎ 편집 상태에서 쓰세요"); return false; } }
    const ed = S.edit, [c, n] = codeNum(e);
    const mk = KIND_TO_MEM[e.kind] || nameParts3(ed)[0] || "";
    setNameParts(ed, mk, c, n);
    if (e.b) ed.size_b = String(Math.round(e.b));
    if (e.h) ed.size_h = String(Math.round(e.h));
    ed.design = { code: e.code || e.name, kind: e.kind, b: e.b, h: e.h, pos: e.pos || [] };
    const filled = quiet ? 0 : prefillRebar(ed, e);
    if (!quiet) { renderForm(); draw(); toast(`${e.code || e.name} ${sizeOf(e)} — 부재명·치수·설계값${filled ? `·배근 ${filled}칸` : ""}을 넣었습니다 (저장을 누르세요)`, 2600); }
    return true;
  }
  // 일람표에 배근이 있는 부재(PC Auto Table · 인식 단면 · 현장 확인)는 철근 칸을 미리 채움 — 비어 있을 때만
  function prefillRebar(ed, e) {
    if (!ed || !(e.pos || []).some((p) => p.top || p.bot || p.stir || p.main || p.hoop || p.vert || p.horz)) return 0;
    if (Object.values(ed.rebar || {}).some(Boolean)) return 0;
    const m = S.sheet && S.sheet.byId ? S.sheet.byId.get(ed.member) : null, k = memberKind(ed, m);
    if (k === "s") return 0;                         // (v2.105) 슬래브 = 단변 · 장변 칸 — 일람표 배근은 방향을 알 수 없어 직접 입력
    const mp = toMap({ pos: e.pos }, k);
    if (!Object.keys(mp).length) return 0;
    ed.rebar = mp;
    return Object.keys(mp).length;
  }

  // ------------------------------------------------------------------ 캡쳐본 보기
  // (v2.74) 이 부재가 인식된 일람표 도면 (PC '일람표 인식' 으로 찾은 부재 = aid) — 그 도면 위에서 보고 · 스케치
  function sheetOf(e) { if (e.aid == null) return null; return (S.sheets || []).find((s2) => +s2.analysis_id === +e.aid) || null; }
  function source(e) {                               // → {L, T, C, ox, oy, box} (그림 좌표 = 파일 기준 mm) · 없으면 null
    let base = null;
    if (e.dwgf != null && e.box) {
      const F = dwgFiles()[e.dwgf];
      if (F) base = { L: F.l || [], T: F.t || [], C: F.c || [], ox: F.ox || 0, oy: F.oy || 0, box: e.box, whole: true, recog: e.loc === "recog" };
    }
    const tg = sheetOf(e), bg = tg && typeof sheetBg === "function" ? sheetBg(tg.id) : null;
    if (tg && (bg || base) && (e.abox || base)) {      // 일람표 도면 모드: 그림 좌표 = 도면 좌표 − (ox, oy)
      const ox = base ? base.ox : 0, oy = base ? base.oy : 0;
      const box = base ? base.box : [e.abox[0] - ox, e.abox[1] - oy, e.abox[2] - ox, e.abox[3] - oy];
      return Object.assign(base || { L: [], T: [], C: [], whole: true }, { ox, oy, box, recog: true, sheet: tg, bg,
        imgRect: bg ? [bg.rect[0] - ox, bg.rect[1] - oy, bg.rect[2] - ox, bg.rect[3] - oy] : null });
    }
    if (base) return base;
    const d = e.dwg;
    if (d) return { L: d.l || [], T: d.t || [], C: d.c || [], ox: 0, oy: 0, box: [0, 0, d.w, d.h], whole: false, old: true };
    return null;
  }
  function frameOf(e, src) {                          // 저장해 둔 위치(캡쳐본위치이동) · 없으면 칸 범위 (조금 여유)
    const v = metaObj("sched_views")[keyOf(e)];
    if (v && v.f && !src.old) return [v.f[0] - src.ox, v.f[1] - src.oy, v.f[2] - src.ox, v.f[3] - src.oy];
    return boxFrame(src);
  }
  function svSize() { try { return JSON.parse(localStorage.getItem("sv_size") || "{}") || {}; } catch (e) { return {}; } }
  function setSvSize(v) { try { localStorage.setItem("sv_size", JSON.stringify(v)); } catch (e) { /* ignore */ } }
  function editedBox(e, src) {                     // 영역 수정 (meta sched_boxes, 키 = 부호|층, 파일 좌표) → 그림 좌표
    if (!src || src.old) return null;
    const b = (metaObj("sched_boxes")[keyOf(e)] || {}).box;
    return b ? [b[0] - src.ox, b[1] - src.oy, b[2] - src.ox, b[3] - src.oy] : null;
  }
  function saveBox(e, src, box) {
    const B = metaObj("sched_boxes"), k = keyOf(e);
    if (box) B[k] = { box: [box[0] + src.ox, box[1] + src.oy, box[2] + src.ox, box[3] + src.oy].map(Math.round), t: new Date().toISOString() };
    else delete B[k];
    setMetaObj("sched_boxes", B);
  }
  function boxFrame(src) {
    const [x0, y0, x1, y1] = src.box, kx = src.recog ? 0.9 : 0.04, ky = src.recog ? 1.3 : 0.02;     // PC '일람표 인식' 칸 = 둘레 넉넉히
    const mx = src.old ? 0 : (x1 - x0) * kx, my = src.old ? 0 : (y1 - y0) * ky;
    return [x0 - mx, y0 - my, x1 + mx, y1 + my];
  }

  function viewer(e) {
    const src = source(e);
    overlay((b, close) => {
      const title = `${e.code || e.name} · ${KG_KO[e.kind === "masonry" ? "wall" : e.kind] || ""}`;
      b.classList.add("sv-sheet");
      if (!src) {
        b.append(el("h3", {}, title), el("p", { class: "small" }, "이 부재의 일람표 캡쳐본이 없습니다. PC 에서 일람표 DXF 를 (다시) 가져온 뒤 휴대폰으로 내보내면 그 부재 칸이 여기에 나옵니다. 아래 [▾ 인식]은 PC 가 읽은 배근으로 보여 줍니다."));
      }
      const wrap = el("div", { class: "sv-wrap" }), c = el("canvas", {}); if (src) wrap.append(c);
      const hint = el("div", { class: "sv-hint" }, "");
      let fr = src ? frameOf(e, src) : null, v = null, mode = "", strokes = [], cur = null, recog = null, editRecog = false;
      const old = sketches()[keyOf(e)];
      if (old && src) strokes = (old.s || []).map((s) => ({ c: s.c || "#ef4444", p: (s.p || []).map((val, i) => val - (src.old || old.rel ? 0 : (i % 2 ? src.oy : src.ox))) }));
      // 일람표 도면 모드: 스케치는 그 도면(sketches 표)에 — 이 부재 것(schedKey)은 고칠 수 있게, 다른 스케치는 바탕으로
      let shSk = [];
      if (src && src.sheet) {
        const mine = [];
        try {
          for (const r of q("SELECT data FROM sketches WHERE sheet_id=? AND deleted=0", [src.sheet.id])) {
            const d = JSON.parse(r.data), p = (d.pts || []).map((val, i) => val - (i % 2 ? src.oy : src.ox));
            if (d.schedKey === keyOf(e)) mine.push({ c: d.color || "#ef4444", p, uid: d.uid }); else shSk.push({ c: d.color || "#64748b", p, closed: !!d.fill });
          }
        } catch (er) { /* ignore */ }
        if (mine.length) strokes = mine;
      }
      const bg = src && src.bg, ir = src && src.imgRect;
      let tile = null, tileT = null;
      if (bg && !bg.ok && bg.ready) bg.ready.then(() => paint());
      // 창 크기: 아래 손잡이로 키우기 · ⤢ = 화면 가득 — 기기마다 화면이 달라 다음 부재를 열어도 그대로 (localStorage sv_size)
      const size = () => { const W = wrap.clientWidth || 340, ss = svSize();
        const H = ss.h ? Math.round(Math.max(160, Math.min(window.innerHeight * 0.9, ss.h)))
          : Math.round(Math.min(window.innerHeight * 0.46, Math.max(180, W * (fr[3] - fr[1]) / Math.max(1, fr[2] - fr[0])))); return [W, H]; };
      let ebox = editedBox(e, src);                   // 영역 수정으로 다시 잡은 인식 영역 (없으면 null)
      const curBox = () => ebox || (src ? src.box : null);
      const fit = () => { const [W, H] = size(); v = { cx: (fr[0] + fr[2]) / 2, cy: (fr[1] + fr[3]) / 2, k: Math.min(W / Math.max(1, fr[2] - fr[0]), H / Math.max(1, fr[3] - fr[1])) * 0.98, W, H }; };
      const vis = () => [v.cx - v.W / 2 / v.k, v.cy - v.H / 2 / v.k, v.cx + v.W / 2 / v.k, v.cy + v.H / 2 / v.k];
      const toW = (sx, sy) => [v.cx + (sx - v.W / 2) / v.k, v.cy - (sy - v.H / 2) / v.k];
      const resize = () => { if (!v) return; const [W, H] = size(); v.W = W; v.H = H; paint(); };
      const zoomBox = () => { const bx = curBox(); if (!bx) return; const mx = (bx[2] - bx[0]) * 0.12, my = (bx[3] - bx[1]) * 0.12; fr = [bx[0] - mx, bx[1] - my, bx[2] + mx, bx[3] + my]; fit(); };
      const paint = () => {
        if (!src) return;
        if (!v) fit();
        const { W, H } = v, dpr = window.devicePixelRatio || 1;
        c.width = W * dpr; c.height = H * dpr; c.style.width = W + "px"; c.style.height = H + "px";
        const raster = !!(bg && !src.L.length);         // PDF·그림 일람표 도면 = 흰 바탕 + 도면 그림 (확대하면 PDF 에서 선명하게)
        const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.fillStyle = raster ? "#fff" : "#000"; g.fillRect(0, 0, W, H);
        const [x0, y0, x1, y1] = vis(), X = (x) => (x - v.cx) * v.k + W / 2, Y = (y) => H / 2 - (y - v.cy) * v.k, L = src.L;
        if (raster && bg.ok && ir) {
          const im = bg.img, iw = im.naturalWidth, ih = im.naturalHeight, kx = iw / (ir[2] - ir[0]), ky = ih / (ir[3] - ir[1]);
          const ix0 = Math.max(x0, ir[0]), ix1 = Math.min(x1, ir[2]), iy0 = Math.max(y0, ir[1]), iy1 = Math.min(y1, ir[3]);
          const key = [v.cx, v.cy, v.k, W, H].map((z) => Math.round(z * 1000)).join(",");
          if (ix1 > ix0 && iy1 > iy0) {
            if (tile && tile.key === key) g.drawImage(tile.c, 0, 0, W, H);
            else g.drawImage(im, (ix0 - ir[0]) * kx, (ir[3] - iy1) * ky, (ix1 - ix0) * kx, (iy1 - iy0) * ky, X(ix0), Y(iy1), (ix1 - ix0) * v.k, (iy1 - iy0) * v.k);
          }
          if (bg.pdf && kx < v.k * Math.min(dpr, 3) * 0.9 && !(tile && tile.key === key)) {
            clearTimeout(tileT);
            tileT = setTimeout(async () => {
              try { const cc = await pdfRegion(bg.pdf, [X(ir[0]), Y(ir[3])], [X(ir[2]), Y(ir[1])], [0, 0, W, H], Math.min(dpr, 3));
                if (cc) { tile = { key, c: cc }; paint(); } } catch (er) { console.warn("일람표 PDF", er); }
            }, 220);
          }
        }
        if (shSk.length) {                             // 그 도면의 다른 스케치 (바탕)
          g.lineWidth = 1.6; g.lineCap = "round"; g.lineJoin = "round";
          for (const s2 of shSk) { if (s2.p.length < 4) continue; g.strokeStyle = s2.c; g.beginPath(); g.moveTo(X(s2.p[0]), Y(s2.p[1]));
            for (let i = 2; i + 1 < s2.p.length; i += 2) g.lineTo(X(s2.p[i]), Y(s2.p[i + 1])); if (s2.closed) g.closePath(); g.stroke(); }
        }
        g.strokeStyle = "#cbd5e1"; g.lineWidth = 0.8; g.beginPath();
        for (let i = 0; i + 3 < L.length; i += 4) {
          const a = L[i], bb = L[i + 1], cc = L[i + 2], d = L[i + 3];
          if ((a < x0 && cc < x0) || (a > x1 && cc > x1) || (bb < y0 && d < y0) || (bb > y1 && d > y1)) continue;
          g.moveTo(X(a), Y(bb)); g.lineTo(X(cc), Y(d));
        }
        g.stroke();
        g.strokeStyle = "#f87171"; g.lineWidth = 1;
        for (const [x, y, r] of src.C) { if (x < x0 || x > x1 || y < y0 || y > y1) continue; g.beginPath(); g.arc(X(x), Y(y), Math.max(1.2, r * v.k), 0, 7); g.stroke(); }
        g.fillStyle = "#86efac";
        for (const [t, x, y, hh, rot, al] of raster ? [] : src.T) {
          if (x < x0 - hh * 8 || x > x1 + hh * 2 || y < y0 - hh || y > y1 + hh) continue;
          const fs = hh * v.k; if (fs < 4) continue;
          g.save(); g.translate(X(x), Y(y)); if (rot) g.rotate(-rot * Math.PI / 180);
          g.font = `${fs.toFixed(1)}px sans-serif`; g.textAlign = al === "c" ? "center" : al === "r" ? "right" : "left"; g.textBaseline = al === "c" ? "middle" : "alphabetic";
          g.fillText(t, 0, 0); g.restore();
        }
        if (mode === "move" || mode === "box") {      // 인식 영역 (노랑 점선) · 새로 잡는 영역 (하늘색)
          const [a, bb, cc, d] = curBox(); g.strokeStyle = "#facc15"; g.setLineDash([6, 4]); g.lineWidth = 1.5;
          g.strokeRect(X(a), Y(d), (cc - a) * v.k, (d - bb) * v.k); g.setLineDash([]);
          if (nbox) { const [p, q2, r2, t2] = nbox; g.strokeStyle = "#22d3ee"; g.lineWidth = 2; g.fillStyle = "rgba(34,211,238,.12)";
            g.fillRect(X(p), Y(t2), (r2 - p) * v.k, (t2 - q2) * v.k); g.strokeRect(X(p), Y(t2), (r2 - p) * v.k, (t2 - q2) * v.k); }
        }
        g.lineCap = "round"; g.lineJoin = "round";
        for (const s of strokes.concat(cur ? [cur] : [])) {
          if (s.p.length < 4) continue; g.strokeStyle = s.c; g.lineWidth = 2.6; g.beginPath(); g.moveTo(X(s.p[0]), Y(s.p[1]));
          for (let i = 2; i + 1 < s.p.length; i += 2) g.lineTo(X(s.p[i]), Y(s.p[i + 1])); g.stroke();
        }
      };
      // ---- 손가락: 이동 모드 = 밀기·두 손가락 확대 / 스케치 모드 = 그리기 / 보통 = 고정
      const pts = new Map(); let pinch = null, panS = null, boxS = null, nbox = null;
      c.style.touchAction = "none";
      c.addEventListener("pointerdown", (ev) => {
        if (!src) return; c.setPointerCapture(ev.pointerId); pts.set(ev.pointerId, [ev.offsetX, ev.offsetY]);     // 보통 = 둘러보기(고정 안 함)
        if (mode === "sketch") { const [x, y] = toW(ev.offsetX, ev.offsetY); cur = { c: "#ef4444", p: [x, y] }; return; }
        if (mode === "box" && pts.size === 1) { boxS = toW(ev.offsetX, ev.offsetY); nbox = null; return; }
        if (pts.size === 2) { const [p1, p2] = [...pts.values()]; pinch = { d: Math.hypot(p1[0] - p2[0], p1[1] - p2[1]), k: v.k }; panS = null; }
        else panS = [ev.offsetX, ev.offsetY, v.cx, v.cy];
      });
      c.addEventListener("pointermove", (ev) => {
        if (!pts.has(ev.pointerId)) return; pts.set(ev.pointerId, [ev.offsetX, ev.offsetY]);
        if (mode === "sketch") { if (cur) { const [x, y] = toW(ev.offsetX, ev.offsetY); cur.p.push(x, y); paint(); } return; }
        if (mode === "box" && boxS && pts.size === 1) { const [x, y] = toW(ev.offsetX, ev.offsetY);
          nbox = [Math.min(boxS[0], x), Math.min(boxS[1], y), Math.max(boxS[0], x), Math.max(boxS[1], y)]; paint(); return; }
        if (pinch && pts.size === 2) { const [p1, p2] = [...pts.values()]; v.k = Math.max(1e-4, pinch.k * Math.hypot(p1[0] - p2[0], p1[1] - p2[1]) / Math.max(1, pinch.d)); paint(); return; }
        if (panS) { v.cx = panS[2] - (ev.offsetX - panS[0]) / v.k; v.cy = panS[3] + (ev.offsetY - panS[1]) / v.k; paint(); }
      });
      const up = (ev) => { pts.delete(ev.pointerId); if (pts.size < 2) pinch = null; if (!pts.size) { panS = null; boxS = null; }
        if (mode === "sketch" && cur) { if (cur.p.length >= 4) strokes.push(cur); cur = null; paint(); } };
      c.addEventListener("pointerup", up); c.addEventListener("pointercancel", up);
      c.addEventListener("wheel", (ev) => { if (mode === "sketch") return; ev.preventDefault(); v.k *= ev.deltaY < 0 ? 1.2 : 1 / 1.2; paint(); }, { passive: false });

      // ---- 버튼
      const bRec = el("button", { class: "b gray sv-b" }, "▾ 인식"), bMove = el("button", { class: "b gray sv-b" }, "캡쳐본위치이동"),
        bSk = el("button", { class: "b gray sv-b" }, "스케치"), bClose = el("button", { class: "b ok sv-b" }, "닫기");
      const extra = el("div", { class: "sv-extra" });
      const recBox = el("div", { class: "sv-rec" });
      const setMode = (m) => {
        mode = m; extra.innerHTML = "";
        bMove.textContent = m === "move" ? "완료" : m === "box" ? "영역 저장" : "캡쳐본위치이동"; bMove.classList.toggle("on", m === "move" || m === "box");
        bSk.textContent = m === "sketch" ? "저장" : "스케치"; bSk.classList.toggle("on", m === "sketch");
        bRec.disabled = !!m; bClose.disabled = !!m; bSk.disabled = m === "move" || m === "box";
        if (m === "move") { hint.textContent = "인식된 위치(노란 점선)를 확대했습니다 · 밀기·두 손가락(휠)로 맞추기 · [완료] = 이 위치로 고정 · [▭ 영역 수정] = 인식 영역 다시 잡기";
          extra.append(el("button", { class: "b gray", onclick: () => { v.k *= 1.3; paint(); } }, "＋"), el("button", { class: "b gray", onclick: () => { v.k /= 1.3; paint(); } }, "－"),
            el("button", { class: "b gray", onclick: () => { zoomBox(); paint(); } }, "인식 위치로"),
            el("button", { class: "b edit", onclick: () => setMode("box") }, "▭ 영역 수정")); }
        else if (m === "box") { nbox = null; hint.textContent = "손가락으로 끌어 새 인식 영역(하늘색)을 그리세요 · 두 손가락 = 확대축소 · [영역 저장] = 이 영역으로 인식 (PC 에도 반영)";
          extra.append(el("button", { class: "b gray", onclick: () => { v.k *= 1.3; paint(); } }, "＋"), el("button", { class: "b gray", onclick: () => { v.k /= 1.3; paint(); } }, "－"),
            el("button", { class: "b gray", onclick: () => setMode("move") }, "취소"),
            ebox ? el("button", { class: "b gray", onclick: () => { saveBox(e, src, null); ebox = null; toast("처음 인식 영역으로 되돌렸습니다"); setMode("move"); zoomBox(); paint(); } }, "처음 영역") : ""); }
        else if (m === "sketch") { hint.textContent = src && src.sheet ? `그림 위에 손가락으로 그리세요 (빨강) — [저장] = 일람표 도면 '${src.sheet.name}' 에 스케치로 저장 (그 도면을 열어도 보임)`
          : "그림 위에 손가락으로 그리세요 (빨강) — [저장] = 현장 스케치로 저장 (PC 일람표 목록에 ● 표시)";
          extra.append(el("button", { class: "b gray", onclick: () => { strokes.pop(); paint(); } }, "↶ 되돌리기"),
            el("button", { class: "b gray", onclick: () => { if (strokes.length && confirm("스케치를 모두 지울까요?")) { strokes = []; paint(); } } }, "🗑 모두 지우기")); }
        else hint.textContent = (old || strokes.length ? `현장 스케치 있음${old && old.by ? " · " + old.by : ""}${old && old.t ? " · " + String(old.t).slice(0, 10) : ""} · ` : "")
          + "밀기·두 손가락 = 둘러보기 (이 위치로 고정 = 캡쳐본위치이동)";
        paint();
      };
      bMove.onclick = () => {
        if (!src) { toast("캡쳐본이 없습니다"); return; }
        if (mode === "box") {                         // 영역 저장
          if (!nbox || nbox[2] - nbox[0] < 1 || nbox[3] - nbox[1] < 1) { toast("손가락으로 끌어 영역을 그리세요"); return; }
          ebox = nbox.map(Math.round); saveBox(e, src, ebox); nbox = null;
          toast("인식 영역을 바꿨습니다 — [▾ 인식]은 이 영역 글자로 읽습니다 (PC 로 들여오면 일람표 칸도 바뀜)", 3000);
          setMode("move"); zoomBox(); paint();
          if (recog) { recog = recognize(e, src, ebox); paintRec(); }
          return;
        }
        if (mode !== "move") { setMode("move"); zoomBox(); paint(); return; }
        const r = vis(), V = metaObj("sched_views");
        V[keyOf(e)] = { f: src.old ? null : [Math.round(r[0] + src.ox), Math.round(r[1] + src.oy), Math.round(r[2] + src.ox), Math.round(r[3] + src.oy)], t: new Date().toISOString() };
        if (!src.old) setMetaObj("sched_views", V);
        fr = r; fit(); setMode(""); toast("캡쳐본 위치를 고정했습니다 — [▾ 인식]은 이 범위의 글자로 읽습니다", 2600);
        if (recog) { recog = recognize(e, src, ebox || fr); paintRec(); }
      };
      bSk.onclick = () => {
        if (!src) { toast("캡쳐본이 없습니다"); return; }
        if (mode !== "sketch") { setMode("sketch"); return; }
        const K = sketches(), key = keyOf(e);
        if (src.sheet) saveSheetSketch(e, src, strokes);   // 일람표 도면에 스케치 (나중에 그 도면을 봐도 그려져 있게)
        if (!strokes.length) { if (K[key]) { delete K[key]; setMetaObj("sched_sketch", K); toast("스케치를 지웠습니다"); } setMode(""); return; }
        const r = vis(), off = (val, i) => Math.round((val + (src.old ? 0 : (i % 2 ? src.oy : src.ox))) * 10) / 10;
        K[key] = { s: strokes.map((s) => ({ c: s.c, p: s.p.map(off) })), f: [r[0], r[1], r[2], r[3]].map(off), rel: src.old ? 1 : 0,
          by: typeof inspector === "function" ? inspector() : "", t: new Date().toISOString(), code: e.code || e.name, story: e.story || "" };
        if (src.sheet) K[key].sheet = src.sheet.name;
        setMetaObj("sched_sketch", K); setMode("");
        toast(src.sheet ? `스케치를 일람표 도면 '${src.sheet.name}' 에 저장했습니다 — 그 도면을 열어도 보입니다` : "현장 스케치를 저장했습니다 — PC 로 들여오면 일람표 목록 이름 옆에 ● 빨간 점", 3000);
        if (window.renderList) try { renderList(); } catch (er) { /* ignore */ }
      };
      bClose.onclick = () => close();
      bRec.onclick = async () => {
        if (recog) { recog = null; editRecog = false; bRec.textContent = "▾ 인식"; recBox.innerHTML = ""; return; }
        if (window.ACC && !ACC.need("일람표 인식")) return;          // (v2.82) 프로 기능
        if (src && bg && bg.pdf && !src.L.length && !src.T.length) {          // PDF 일람표 = PDF 글자로
          bRec.textContent = "⏳ 읽는 중";
          try { src.T = (await pdfTexts(bg.pdf, bg.rect)).map(([t, x, y, h, a]) => [t, x - src.ox, y - src.oy, h, a, "c"]); } catch (er) { src.T = []; }
        }
        recog = recognize(e, src, ebox || (mode ? fr : vis())); bRec.textContent = "▴ 인식"; paintRec();
      };
      const paintRec = () => {
        recBox.innerHTML = ""; if (!recog) return;
        const col = recog.kind === "column", wall = recog.kind === "wall";
        const grid = el("div", { class: "rebar-pop sv-pop" });
        const PN = { 단부: recog.pos.length === 2 ? "양단부" : "단부", 중앙: "중앙부" };
        recog.pos.forEach((p) => {
          const cv = el("canvas", { width: "170", height: "190" });
          const lines = col ? [["주근", "main"], ["대근", "hoop"]] : wall ? [["수직근", "vert"], ["수평근", "horz"]] : [["상부", "top"], ["하부", "bot"], ["늑근", "stir"]];
          const cell = el("div", { class: "rp-cell" }, el("b", {}, PN[p.pos] || p.pos || "단면"), cv);
          const pb = p.b || recog.b, ph = p.h || recog.h;
          if (pb || ph) cell.append(el("div", { class: "rp-l" }, el("span", {}, "B×H"), " ", `${pb ? Math.round(pb) : "?"}×${ph ? Math.round(ph) : "?"}`));
          for (const [t, k] of lines) cell.append(el("div", { class: "rp-l" }, el("span", {}, t), " ", p[k] || "-"));
          grid.append(cell);
          if (window.TR && TR.drawSec) requestAnimationFrame(() => TR.drawSec(cv, recog, p));
        });
        const kk = col ? "c" : wall ? "w" : "b";
        recBox.append(el("div", { class: "sv-rec-h" }, recog.from === "edit" ? "수정한 배근" : recog.from === "text" ? (ebox ? "수정한 인식 영역의 글자로 인식" : "보이는 범위의 글자로 인식")
          : recog.from === "pc" ? "PC 가 읽은 일람표 배근 (글자로는 못 읽음 — 위치·영역을 맞춘 뒤 다시 인식)" : "배근을 읽지 못했습니다 — [캡쳐본위치이동 › ▭ 영역 수정]으로 맞추거나 [수정]으로 직접"),
          grid, el("div", { class: "btns sv-recbtn" }, el("span", { class: "sp" }),
            el("button", { class: "b edit", onclick: () => rebarGrid({ overlay: true, kind: kk, title: `철근 — ${e.code || e.name} (일람표)`,
              rebar: recog.map || toMap(recog, kk), size: { b: recog.b, h: recog.h },
              onDone: (rb, _ok, sz) => { recog.map = rb; recog.pos = fromMap(rb, kk); if (sz) { recog.b = sz.b; recog.h = sz.h; } recog.from = "edit"; paintRec(); } }) }, "수정"),
            el("button", { class: "b ok", onclick: () => {
              if (!(recog.pos || []).some((p) => p.top || p.bot || p.stir || p.main || p.hoop || p.vert || p.horz)) { toast("입힐 배근이 없습니다 — [수정]으로 넣으세요"); return; }
              saveSchedRebar(e, recog);                 // 검측 기록이 없어도 일람표 부재 배근은 저장
              if (S.edit) { if (applyRebar(e, recog)) { close(); $("#modal").classList.remove("show"); if (typeof saveEdit === "function") saveEdit(); } return; }
              close(); toast(`${e.code || e.name} 일람표 배근을 저장했습니다 — PC 로 들여오면 프로젝트 일람표에도`, 2800);
              if (typeof renderList === "function") try { renderList(); } catch (er) { /* ignore */ }
            } }, "배근에 입히기")));
        recBox.scrollIntoView({ block: "nearest" });
      };
      const bFull = el("button", { class: "sv-full-b", title: "화면 가득 / 원래대로" }, "⤢");
      bFull.onclick = () => { const ss = svSize(); ss.full = !ss.full; if (!ss.full) delete ss.h; else ss.h = Math.round(window.innerHeight * 0.66); setSvSize(ss);
        b.classList.toggle("sv-full", !!ss.full); requestAnimationFrame(() => { resize(); }); };
      const grip = el("div", { class: "sv-grip", title: "끌어서 창 크기 바꾸기" }, el("span", {}));
      grip.style.touchAction = "none";
      grip.addEventListener("pointerdown", (ev) => { if (!v) return; grip.setPointerCapture(ev.pointerId); grip._s = [ev.clientY, v.H]; });
      grip.addEventListener("pointermove", (ev) => { if (!grip._s) return; const ss = svSize(); ss.h = Math.round(Math.max(160, Math.min(window.innerHeight * 0.9, grip._s[1] + ev.clientY - grip._s[0])));
        setSvSize(ss); resize(); });
      const gUp = () => { grip._s = null; }; grip.addEventListener("pointerup", gUp); grip.addEventListener("pointercancel", gUp);
      if (svSize().full) b.classList.add("sv-full");
      b.append(el("h3", { class: "sv-h" }, title, el("small", {}, sizeOf(e) + (src && src.sheet ? " · 📄 " + src.sheet.name : e.file ? " · " + e.file : "")), src ? bFull : ""), wrap, src ? grip : "", hint,
        el("div", { class: "sv-btns" }, bRec, bMove, bSk, bClose), extra, recBox);
      setMode("");
      requestAnimationFrame(() => { if (src) { fit(); paint(); } });
    });
  }

  // 일람표 확인 창 스케치 → 그 일람표 도면의 스케치(sketches 표, 자유선) — 이 부재 것(schedKey)만 바꿔 씀
  function saveSheetSketch(e, src, strokes) {
    const key = keyOf(e), sid = src.sheet.id, now = typeof nowIso === "function" ? nowIso() : new Date().toISOString();
    try {
      for (const r of q("SELECT uid, data FROM sketches WHERE sheet_id=? AND deleted=0", [sid])) {
        let d = null; try { d = JSON.parse(r.data); } catch (er) { d = null; }
        if (d && d.schedKey === key) { run("UPDATE sketches SET deleted=1, updated=? WHERE uid=?", [now, r.uid]); if (window.CO) CO.mark("sk", r.uid); }
      }
      for (const st2 of strokes) {
        if (!st2.p || st2.p.length < 4) continue;
        const u = uid(), d = { uid: u, kind: "free", color: st2.c || "#ef4444", pts: st2.p.map((val, i) => Math.round(val + (i % 2 ? src.oy : src.ox))),
          schedKey: key, inspector: typeof inspector === "function" ? inspector() : "", date: typeof today === "function" ? today() : "", updated: now };
        run("INSERT OR REPLACE INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,?,?)", [u, sid, now, 0, JSON.stringify(d)]);
        if (window.CO) CO.mark("sk", u);
        st2.uid = u;
      }
      if (typeof persistSoon === "function") persistSoon();
      if (S.sheet && S.sheet.id === sid && window.SK) { SK.load(); if (typeof draw === "function") draw(); }
    } catch (er) { console.warn("일람표 스케치 저장", er); }
  }

  // ------------------------------------------------------------------ 인식: 보이는 범위의 글자 → 배근
  const BAR_RE = /(\d+(?:\/\d+)?)\s*-\s*([A-Z]*D\d{2})(?!\s*@)((?:\s*\+\s*\d+(?:\/\d+)?\s*-\s*[A-Z]*D\d{2})*)/;
  const STIR_RE = /((?:\d+\s*-\s*)?[A-Z]*D\d{2}\s*@\s*\d{2,4})/;
  const SIZE_RE = /(\d{3,4})\s*[X×*]\s*(\d{3,4})/;
  function posName(s) {
    const u = s.toUpperCase().replace(/\s/g, "");
    if (/양단|BOTHEND|^END|^단부$|^단부/.test(u)) return "단부";
    if (/중앙|CENTER|CENT|MID|^CEN/.test(u)) return "중앙";
    if (/외단|^EXT|^I단|좌단|^I$/.test(u)) return "I단";
    if (/내단|^INT|^J단|우단|^J$/.test(u)) return "J단";
    if (/전단면|^ALL|전체/.test(u)) return "전단면";
    return null;
  }
  // (v2.77) 보 주근 단 나누기 — 1단 = 반올림(폭/100 + 1) 개, 넘치면 2단 (2단도 1단 개수까지), 그래도 남으면 1단에 더함
  //   '8-HD22' (폭 400 → 1단 5) → '5/3-HD22' · 일람표에 1단/2단이 따로 있으면('4/2-HD22') · 굵기가 다르면('3-HD22+2-HD19') 그대로
  function layerBars(v, b) {
    const m = /^(\d+)-([A-Z]*D\d{2})$/.exec(String(v || "").replace(/\s/g, "").toUpperCase());
    if (!m || !(+b > 0)) return v;
    const n = +m[1], cap = Math.max(1, Math.round(+b / 100 + 1));
    if (n <= cap) return v;
    let n1 = cap, n2 = Math.min(n - cap, cap); n1 += n - cap - n2;
    return `${n1}/${n2}-${m[2]}`;
  }
  function layerBeam(out, e) {
    if (out.kind === "column" || out.kind === "wall") return out;
    for (const p of out.pos || []) {
      const b = +(p.b || out.b || e.b || 0);
      if (p.top) p.top = layerBars(p.top, b);
      if (p.bot) p.bot = layerBars(p.bot, b);
    }
    return out;
  }
  function recognize(e, src, fr) { return layerBeam(recognize0(e, src, fr), e); }
  function recognize0(e, src, fr) {
    const kind = e.kind === "masonry" ? "wall" : (e.kind || "beam"), col = kind === "column";
    const out = { kind, b: e.b, h: e.h, pos: [], from: "" };
    if (src && fr) {
      const [x0, y0, x1, y1] = fr, its = [];
      const ROWLAB = /^(TOP|상부|상단|BOT|BOTTOM|하부|하단|1단|2단|1ST|2ND)/;
      for (const [t, x, y, hh, rot] of src.T) {
        if (y < y0 || y > y1) continue;
        const inX = x >= x0 && x <= x1, s1 = String(t).toUpperCase();
        // 상부근 · 하부근 · 1단 · 2단 줄 머리는 표 왼쪽 끝에 있어 보이는 범위 밖이어도 같은 높이면 씀
        if (inX || ROWLAB.test(s1.replace(/\s/g, ""))) its.push({ s: s1, x, y, hh, rot: +rot || 0, out: !inX });
      }
      const heads = [], bars = [], stirs = [], sizes = [], tops = [], bots = [], lvls = [], nums = [];
      for (const t of its) {
        const s = t.s.replace(/\s+/g, " ").trim(), s0 = s.replace(/\s/g, ""), pn = posName(s);
        if (pn && s.length <= 12) { if (!t.out) heads.push({ x: t.x, y: t.y, pos: pn }); continue; }
        // 상부/하부 줄 머리 (1단 · 2단 이 붙어 있거나 따로 있음: '상부근 1단' · 'TOP(2단)' · '2단')
        const lv = /2단|2ND|\(2\)|②/.test(s0) ? 2 : /1단|1ST|\(1\)|①/.test(s0) ? 1 : 0;
        if (s0.length <= 10 && /^(TOP|상부|상단|T(?=\d|\(|$))/.test(s0) && !/\d-/.test(s0)) { tops.push({ y: t.y, x: t.x, lv }); continue; }
        if (s0.length <= 10 && /^(BOT|BOTTOM|하부|하단|B(?=\d|\(|$))/.test(s0) && !/\d-/.test(s0)) { bots.push({ y: t.y, x: t.x, lv }); continue; }
        if (/^(1단|2단|1ST|2ND)$/.test(s0)) { lvls.push({ y: t.y, x: t.x, lv }); continue; }
        if (t.out) continue;                               // 보이는 범위 밖은 줄 머리만
        const sm = STIR_RE.exec(s); if (sm) { stirs.push({ x: t.x, y: t.y, v: sm[1].replace(/\s/g, "") }); continue; }
        const bm = BAR_RE.exec(s); if (bm) { bars.push({ x: t.x, y: t.y, v: (bm[1] + "-" + bm[2] + (bm[3] || "")).replace(/\s/g, "") }); continue; }
        const zm = SIZE_RE.exec(s); if (zm) { sizes.push({ x: t.x, y: t.y, b: +zm[1], h: +zm[2] }); continue; }
        const nm = /^(\d{3,4})$/.exec(s0);                 // 치수 글자 (폭 = 가로 글자, 높이 = 세로 글자)
        if (nm && +nm[1] >= 150 && +nm[1] <= 3000) nums.push({ x: t.x, y: t.y, v: +nm[1], vert: Math.abs(Math.abs(t.rot % 180) - 90) < 20 });
      }
      // 줄(상부1단·상부2단·하부1단·하부2단): 따로 쓴 '1단/2단' 은 가장 가까운 상부/하부 머리에 붙임
      const rows = [];
      const grpOf = (l) => [...tops.map((t) => ["top", t]), ...bots.map((t) => ["bot", t])].reduce((a, c3) => (!a || Math.abs(c3[1].y - l.y) < Math.abs(a[1].y - l.y) ? c3 : a), null);
      const used = new Set();
      for (const l of lvls) { const gq = grpOf(l); if (gq) { rows.push({ k: gq[0], lv: l.lv, y: l.y }); used.add(gq[1]); } }
      for (const [k, arr] of [["top", tops], ["bot", bots]]) for (const t of arr) if (!used.has(t)) rows.push({ k, lv: t.lv || 1, y: t.y });
      if (bars.length || stirs.length) {
        let cols = [];
        const hs = heads.sort((a, b) => a.x - b.x).filter((h, i, a) => !i || Math.abs(h.x - a[i - 1].x) > (x1 - x0) * 0.08 || h.pos !== a[i - 1].pos);
        if (hs.length) cols = hs.map((h) => ({ pos: h.pos, x: h.x, bars: [], stirs: [], size: null }));
        else cols = [{ pos: "전단면", x: (x0 + x1) / 2, bars: [], stirs: [], size: null }];
        const near = (x) => cols.reduce((a, c2) => (Math.abs(c2.x - x) < Math.abs(a.x - x) ? c2 : a), cols[0]);
        for (const t of bars) near(t.x).bars.push(t);
        for (const t of stirs) near(t.x).stirs.push(t);
        for (const t of sizes) { const c2 = near(t.x); if (!c2.size) c2.size = t; }
        for (const t of nums) { const c2 = near(t.x); (c2.nums || (c2.nums = [])).push(t); }
        // 단면마다 폭·높이: 'B×H' 글자가 없으면 치수 글자 — 세로 글자 = 높이, 가로 글자 = 폭 (둘 다 가로면 큰 값 = 높이)
        for (const c2 of cols) {
          if (c2.size || !(c2.nums || []).length) continue;
          const V = c2.nums.filter((n) => n.vert), Hn = c2.nums.filter((n) => !n.vert).sort((a, b) => Math.abs(a.x - c2.x) - Math.abs(b.x - c2.x));
          let bw = Hn[0] ? Hn[0].v : null, hh = V[0] ? V[0].v : null;
          if (hh == null && Hn.length > 1) { const vs = [...new Set(Hn.map((n) => n.v))].sort((a, b) => a - b); if (vs.length > 1) { bw = vs[0]; hh = vs[vs.length - 1]; } }
          if (bw || hh) c2.size = { b: bw || null, h: hh || (col ? bw : null) };
        }
        const topY = tops.length ? tops.reduce((a, v) => a + v.y, 0) / tops.length : null, botY = bots.length ? bots.reduce((a, v) => a + v.y, 0) / bots.length : null;
        for (const c2 of cols) {
          const p = { pos: c2.pos };
          if (c2.size) { p.b = c2.size.b; p.h = c2.size.h; }
          const bs = c2.bars.sort((a, b) => b.y - a.y);
          if (col) { if (bs[0]) p.main = bs[0].v; if (c2.stirs[0]) p.hoop = c2.stirs[0].v; }
          else if (kind === "wall") { if (bs[0]) p.vert = bs[0].v; if (bs[1]) p.horz = bs[1].v; if (c2.stirs[0] && !p.horz) p.horz = c2.stirs[0].v; }
          else {
            if (rows.some((r) => r.lv === 2)) {         // 1단 · 2단 줄이 있는 일람표 → 상부 '4/2-HD22' 처럼
              const got = {};
              for (const t of bs) { const r = rows.reduce((a, r2) => (!a || Math.abs(r2.y - t.y) < Math.abs(a.y - t.y) ? r2 : a), null);
                const k2 = r.k + r.lv; if (!got[k2]) got[k2] = t.v; }
              p.top = comb(got.top1, got.top2) || undefined; p.bot = comb(got.bot1, got.bot2) || undefined;
              if (!p.top) delete p.top; if (!p.bot) delete p.bot;
            } else if (topY != null && botY != null) { for (const t of bs) { if (Math.abs(t.y - topY) <= Math.abs(t.y - botY)) { if (!p.top) p.top = t.v; } else if (!p.bot) p.bot = t.v; } }
            else { if (bs[0]) p.top = bs[0].v; if (bs.length > 1) p.bot = bs[bs.length - 1].v; }
            if (c2.stirs[0]) p.stir = c2.stirs[0].v;
          }
          if (Object.keys(p).length > 1) out.pos.push(p);
        }
        if (!out.b && sizes[0]) { out.b = sizes[0].b; out.h = sizes[0].h; }
        const sz = out.pos.find((p) => p.b || p.h);      // 치수 글자로 읽은 폭·높이
        if (sz) { if (sz.b) out.b = sz.b; if (sz.h) out.h = sz.h; out.sizeFrom = "text"; }
        if (out.pos.length) { out.from = "text"; return out; }
      }
    }
    if ((e.pos || []).length) { out.pos = e.pos.map((p) => Object.assign({}, p)); out.from = "pc"; return out; }
    out.pos = [col ? { pos: "단부", main: "", hoop: "" } : kind === "wall" ? { pos: "전단면", vert: "", horz: "" } : { pos: "단부", top: "", bot: "", stir: "" }];
    if (!col && kind !== "wall") out.pos.push({ pos: "중앙", top: "", bot: "", stir: "" });
    out.from = "none";
    return out;
  }

  // ------------------------------------------------------------------ 배근에 입히기 (철근 입력 칸으로)
  function split2(t) {                               // '4/2-HD22' → ['4-HD22', '2-HD22'] · '3-HD22+2-HD19' → 그대로
    const m = /^(\d+)\/(\d+)-([A-Z]*D\d{2})$/.exec(String(t || "").replace(/\s/g, "").toUpperCase());
    return m ? [`${m[1]}-${m[3]}`, `${m[2]}-${m[3]}`] : [String(t || "").replace(/\s/g, "").toUpperCase(), ""];
  }
  // 배근에 입히기 = 조사 완료 → 이 일람표 부재의 배근도 그것으로 저장 (휴대폰 일람표 · PC 로 들여오면 프로젝트 일람표)
  function saveSchedRebar(e, recog) {
    if (!recog || !(recog.pos || []).length) return;
    const by = typeof inspector === "function" ? inspector() : "", at = new Date().toISOString();
    e.pos = JSON.parse(JSON.stringify(recog.pos));
    if (recog.b) e.b = Math.round(recog.b);
    if (recog.h) e.h = Math.round(recog.h);
    e.checked = { by, at };
    let eds = []; try { eds = JSON.parse((S.meta && S.meta.sched_edits) || "[]"); } catch (er) { eds = []; }
    eds = eds.filter((x) => !(x.op === "rebar" && x.code === e.code && String(x.story || "") === String(e.story || "")));
    eds.push({ op: "rebar", code: e.code, name: e.name, story: e.story || "", pos: e.pos, b: e.b || null, h: e.h || null, by, at });
    saveMeta("sched_edits", JSON.stringify(eds));
    saveMeta("schedule", JSON.stringify(S.sched || []));
  }
  function toMap(recog, k) {                       // 인식 단면 → 철근 칸 (부재검측과 같은 키: 상부근|I단 …)
    const rb = {};
    const colsOf = (pos) => (k === "c" ? (pos === "중앙" ? ["중앙"] : pos === "단부" ? ["단부"] : ["단부", "중앙"])
      : pos === "단부" ? ["I단", "J단"] : pos === "중앙" ? ["중앙"] : pos === "I단" ? ["I단"] : pos === "J단" ? ["J단"] : ["I단", "중앙", "J단"]);
    const put = (key, v) => { if (v) rb[key] = String(v).replace(/\s/g, "").toUpperCase(); };
    for (const p of recog.pos || []) {
      if (k === "w") { put("배근|수직근", p.vert); put("배근|수평근", p.horz); continue; }
      for (const c of colsOf(p.pos)) {
        if (k === "c") { put(`주근|${c}`, p.main); put(`띠철근|${c}`, p.hoop); continue; }
        if (p.top) { const [a, bb] = split2(p.top); put(`상부근|${c}`, a); put(`상부근2|${c}`, bb); }
        if (p.bot) { const [a, bb] = split2(p.bot); put(`하부근|${c}`, a); put(`하부근2|${c}`, bb); }
        put(`스터럽|${c}`, p.stir);
      }
    }
    return rb;
  }
  function comb(a, b) {                            // 1단 + 2단 → '4/2-HD22' (같은 철근) · 다르면 '4-HD22+2-HD19'
    if (!b) return a || ""; if (!a) return b;
    const A = /^(\d+)-([A-Z]*D)(\d{2})$/.exec(a), B = /^(\d+)-([A-Z]*D)(\d{2})$/.exec(b);
    return A && B && A[2] === B[2] && A[3] === B[3] ? `${A[1]}/${B[1]}-${A[2]}${A[3]}` : `${a}+${b}`;
  }
  function fromMap(rb, k) {                        // 철근 칸 → 단면 (I단·중앙·J단 최대 3개, I=J 면 양단부)
    const g = (r, c) => rb[`${r}|${c}`] || "";
    if (k === "w") return [{ pos: "전단면", vert: g("배근", "수직근"), horz: g("배근", "수평근") }];
    if (k === "c") return ["단부", "중앙"].map((c) => ({ pos: c, main: g("주근", c), hoop: g("띠철근", c) })).filter((p) => p.main || p.hoop);
    const P = ["I단", "중앙", "J단"].map((c) => ({ pos: c, top: comb(g("상부근", c), g("상부근2", c)), bot: comb(g("하부근", c), g("하부근2", c)), stir: g("스터럽", c) }))
      .filter((p) => p.top || p.bot || p.stir);
    const same = (a, b) => a && b && a.top === b.top && a.bot === b.bot && a.stir === b.stir;
    const I = P.find((p) => p.pos === "I단"), J = P.find((p) => p.pos === "J단"), C = P.find((p) => p.pos === "중앙");
    if (same(I, J)) { const out = [Object.assign({}, I, { pos: "단부" })]; if (C) out.push(C); return same(I, C) ? [Object.assign({}, I, { pos: "전단면" })] : out; }
    return P;
  }
  function applyRebar(e, recog) {
    if (!applyBasic(e, true)) return false;
    const ed = S.edit, m = S.sheet && S.sheet.byId ? S.sheet.byId.get(ed.member) : null;
    const k = memberKind(ed, m), rb = Object.assign({}, ed.rebar || {});
    if (k === "s") {                               // (v2.105) 슬래브: 두께 · 설계값만, 배근은 단변 · 장변 칸에 직접
      ed.design = { code: e.code || e.name, kind: e.kind, b: recog.b || e.b, h: recog.h || e.h, pos: recog.pos };
      renderForm(); draw(); toast(`${e.code || e.name} 부재명 · 설계값을 넣었습니다 — 슬래브 배근은 철근 칸(단변 · 장변)에 직접 입력`, 3200); return true;
    }
    if (recog.map) {                               // [수정]에서 고친 철근 칸 그대로
      const rk = recog.kind === "column" ? "c" : recog.kind === "wall" ? "w" : "b", mp = rk === k ? recog.map : toMap({ pos: fromMap(recog.map, rk) }, k);
      const [rows, cols] = rebarLayout(k);
      for (const r of rows) for (const c of cols) delete rb[`${r}|${c}`];
      Object.assign(rb, mp);
      ed.rebar = rb;
      if (recog.b) ed.size_b = String(Math.round(recog.b));
      if (recog.h && k !== "w") ed.size_h = String(Math.round(recog.h));
      ed.design = { code: e.code || e.name, kind: e.kind, b: recog.b || e.b, h: recog.h || e.h, pos: recog.pos };
      renderForm(); draw();
      toast(`${e.code || e.name} 배근 ${Object.keys(mp).length}칸을 철근에 넣었습니다 — 철근 칸에서 확인(초록) 후 저장`, 3200);
      return true;
    }
    const colsOf = (pos) => (k === "c" ? (pos === "중앙" ? ["중앙"] : pos === "단부" ? ["단부"] : ["단부", "중앙"])
      : pos === "단부" ? ["I단", "J단"] : pos === "중앙" ? ["중앙"] : pos === "I단" ? ["I단"] : pos === "J단" ? ["J단"] : ["I단", "중앙", "J단"]);
    let n = 0;
    const put = (key, v) => { if (v) { rb[key] = v; n++; } };
    for (const p of recog.pos) {
      if (k === "w") { put("배근|수직근", p.vert); put("배근|수평근", p.horz); continue; }
      for (const c of colsOf(p.pos)) {
        if (k === "c") { put(`주근|${c}`, (p.main || "").toUpperCase()); put(`띠철근|${c}`, (p.hoop || "").toUpperCase()); continue; }
        if (p.top) { const [a, bb] = split2(p.top); put(`상부근|${c}`, a); if (bb) put(`상부근2|${c}`, bb); }
        if (p.bot) { const [a, bb] = split2(p.bot); put(`하부근|${c}`, a); if (bb) put(`하부근2|${c}`, bb); }
        put(`스터럽|${c}`, (p.stir || "").toUpperCase());
      }
      if (p.b && !ed.size_b) ed.size_b = String(p.b);
      if (p.h && !ed.size_h) ed.size_h = String(p.h);
    }
    if (recog.b) ed.size_b = String(Math.round(recog.b));
    if (recog.h && k !== "w") ed.size_h = String(Math.round(recog.h));
    ed.rebar = rb;
    ed.design = { code: e.code || e.name, kind: e.kind, b: recog.b || e.b, h: recog.h || e.h, pos: recog.pos };
    renderForm(); draw();
    toast(n ? `${e.code || e.name} 배근 ${n}칸을 철근에 넣었습니다 — 철근 칸에서 확인(초록) 후 저장` : `${e.code || e.name} 부재명·치수만 넣었습니다 (읽은 배근 없음)`, 3200);
    return true;
  }

  window.SVW = { prefillRebar, openFind, viewer, recognize, applyBasic, applyRebar, keyOf, hasSketch, entries, codeNum };
})();
