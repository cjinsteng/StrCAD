"use strict";
/* 전차도면의 색 표시(손상 번호 · 균열 · 범위) 숨기기 — v2.130
   PC 의 survey/mono.py 와 같은 규칙. 점 색만 지우면 번호 밑 도면선이 끊기므로, PDF 가 있으면 PDF 를 그릴 때
   색 있는 선 · 면 · 글자와 그 밑의 흰 바탕을 아예 안 그림 → 가려졌던 도면선이 보임. PDF 가 없는 그림은 색 있는 점을 흰색으로.
   도면선과 같은 회색 번호는 PC 가 보낸 자리(sheet_marks)가 있을 때만 뺌. */
(function () {
  const SAT = 40, MO = { on: false }, LONG = 3000;
  try { MO.on = localStorage.getItem("hideColor") === "1"; } catch (e) { MO.on = false; }
  const isOn = (sh) => MO.on && !!sh && sh === S.sheet && !!window.PV && PV.isPrevSheet();
  MO.active = (sh) => isOn(sh) && !!sh.mono;           // 숨긴 그림이 준비됐나

  function rgb(st) {                                     // "#rrggbb" · "rgba(…)" → [r, g, b] · 무늬면 null
    if (typeof st !== "string") return null;
    if (st[0] === "#") return [parseInt(st.slice(1, 3), 16), parseInt(st.slice(3, 5), 16), parseInt(st.slice(5, 7), 16)];
    const m = st.match(/[\d.]+/g); return m ? m.slice(0, 3).map(Number) : null;
  }
  const colored = (c) => !!c && Math.max(...c) - Math.min(...c) > SAT;

  /* 그리기 명령을 가로챔. paint(색, 범위 함수 → PDF 좌표 [x0,y0,x1,y1], 종류 "f" 면 · "s" 선 · "t" 글자) 가 true 면 그 명령은 안 그림.
     화면 밖은 pdf.js 가 건너뛰므로 순서로는 못 찾고 자리로 찾음 */
  function hook(g, vp, paint) {
    let M = null, x0, y0, x1, y1;
    const pt = (x, y) => { if (!M) { M = g.getTransform(); x0 = x1 = x; y0 = y1 = y; } else { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } };
    const toPdf = (m, pts) => { const xs = [], ys = [];
      for (const [x, y] of pts) { const [u, v] = vp.convertToPdfPoint(m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f); xs.push(u); ys.push(v); }
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
    const box = () => (M ? toPdf(M, [[x0, y0], [x1, y0], [x0, y1], [x1, y1]]) : null);
    const wrap = (name, fn) => { const o = g[name].bind(g); g[name] = (...a) => fn(o, a); };
    wrap("beginPath", (o) => { M = null; o(); });
    const P = { moveTo: (a) => pt(a[0], a[1]), lineTo: (a) => pt(a[0], a[1]), bezierCurveTo: (a) => { pt(a[0], a[1]); pt(a[2], a[3]); pt(a[4], a[5]); },
      quadraticCurveTo: (a) => { pt(a[0], a[1]); pt(a[2], a[3]); }, rect: (a) => { pt(a[0], a[1]); pt(a[0] + a[2], a[1] + a[3]); } };
    for (const k of Object.keys(P)) wrap(k, (o, a) => { P[k](a); o(...a); });
    wrap("fill", (o, a) => { if (!paint(rgb(g.fillStyle), box, "f")) o(...a); });
    wrap("stroke", (o, a) => { if (!paint(rgb(g.strokeStyle), box, "s")) o(...a); });
    for (const [name, style] of [["fillText", "fillStyle"], ["strokeText", "strokeStyle"]])
      wrap(name, (o, a) => { if (!paint(rgb(g[style]), () => toPdf(g.getTransform(), [[a[1], a[2]]]), "t")) o(...a); });
  }

  // 그 쪽을 한 번 훑어 안 그릴 흰 바탕 · 회색 번호의 자리를 정함 → has(종류, 범위) (색 있는 것은 그릴 때 바로 거름)
  async function plan(sh) {
    const doc = await pdfDocOf(sh.pdf), pg = await doc.getPage(sh.pdf.page || 1), vp = pg.getViewport({ scale: 1, rotation: pg.rotate || 0 });
    let gray = null;
    try { const r = q("SELECT data FROM sheet_marks WHERE sheet_id=?", [sh.id])[0]; gray = r && JSON.parse(r.data); } catch (e) { gray = null; }
    // PC 가 보낸 자리 = 보이는 쪽의 왼쪽 아래가 0 → PDF 좌표로
    const conv = (b) => { const [x0, y0] = vp.convertToPdfPoint(b[0], vp.height - b[1]), [x1, y1] = vp.convertToPdfPoint(b[2], vp.height - b[3]); return [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)]; };
    const rings = ((gray && gray.rings) || []).map(([x, y, r]) => { const c = conv([x, y, x, y]); return [c[0], c[1], r]; }), bars = ((gray && gray.bars) || []).map(conv), areas = ((gray && gray.areas) || []).map(conv);
    const put = (m, x, y, v) => { const k = Math.floor(x / 30) + "," + Math.floor(y / 30); if (!m.has(k)) m.set(k, []); m.get(k).push(v); };
    const near = (m, x, y, f) => { const gx = Math.floor(x / 30), gy = Math.floor(y / 30);
      for (let u = -1; u <= 1; u++) for (let v = -1; v <= 1; v++) if ((m.get((gx + u) + "," + (gy + v)) || []).some(f)) return true;
      return false; };
    const spots = new Map(), white = [], skip = new Map(), same = (a, b, t) => a.every((v, i) => Math.abs(v - b[i]) < t);
    rings.forEach((r) => put(spots, r[0], r[1], r));
    const c = document.createElement("canvas"); c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
    hook(c.getContext("2d"), vp, (col, box, kind) => {
      if (!col) return true;
      const isCol = colored(col), isWhite = Math.min(...col) > 250;
      if (!isCol && !isWhite && (!rings.length || Math.max(...col) < 50)) return true;      // 검은 도면선 — 대부분
      const b = box(); if (!b) return true;
      const w = b[2] - b[0], h = b[3] - b[1], x = (b[0] + b[2]) / 2, y = (b[1] + b[3]) / 2, half = Math.max(w, h) / 2;
      if (isCol) { if (w < 60 && h < 60) put(spots, x, y, [x, y]); return true; }
      if (isWhite) { if (w <= 60 && h <= 60) white.push([kind, b, x, y]); return true; }
      const hit = rings.some(([cx, cy, r]) => { const d = Math.hypot(x - cx, y - cy);
        return kind === "t" ? d < r : (d < 1 && Math.abs(half - r) < 1.5) || (half < 0.35 * r && Math.abs(d - r) < 0.12 * r) || (kind === "f" && d < 0.5 * r && half < r); })
        || (kind !== "t" && bars.some((v) => same(v, b, 1.2)))
        || (kind === "f" && areas.some((v) => b[0] > v[0] - 1.2 && b[1] > v[1] - 1.2 && b[2] < v[2] + 1.2 && b[3] < v[3] + 1.2));
      if (hit) put(skip, x, y, [kind, b]);
      return true;
    });
    await pg.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
    for (const [kind, b, x, y] of white)                 // 번호 밑에 깔린 흰 바탕
      if (near(spots, x, y, ([u, v]) => b[0] <= u && u <= b[2] && b[1] <= v && v <= b[3])) put(skip, x, y, [kind, b]);
    return (kind, b) => near(skip, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (v) => v[0] === kind && same(v[1], b, 0.3));
  }

  // 색 있는 점 → 흰색 (가장자리는 부드럽게)
  function wipe(c) {
    const g = c.getContext("2d"), d = g.getImageData(0, 0, c.width, c.height), p = d.data;
    for (let i = 0; i < p.length; i += 4) {
      const r = p[i], gg = p[i + 1], b = p[i + 2], s = Math.max(r, gg, b) - Math.min(r, gg, b);
      if (s <= SAT / 2) continue;
      const k = Math.min(1, (s - SAT / 2) / (SAT / 2));
      p[i] = r + (255 - r) * k; p[i + 1] = gg + (255 - gg) * k; p[i + 2] = b + (255 - b) * k;
    }
    g.putImageData(d, 0, 0);
    return c;
  }

  // 확대했을 때의 선명한 부분 (app.js pdfTileSoon 이 부름) · 전체 그림도 이것으로
  MO.region = async function (sh, a, b, vis, dpr) {
    if (!sh.monoPlan) sh.monoPlan = plan(sh);
    const has = await sh.monoPlan;
    const c = await pdfRegion(sh.pdf, a, b, vis, dpr, (g, vp) => hook(g, vp, (col, box, kind) => {
      if (!col) return false;
      if (colored(col)) return true;
      if (Math.max(...col) < 50) return false;
      const b = box(); return !!b && has(kind, b);
    }));
    return c && wipe(c);
  };

  async function make(sh) {
    const im = sh.img, k = Math.min(1, LONG / Math.max(im.naturalWidth, im.naturalHeight)), w = Math.round(im.naturalWidth * k), h = Math.round(im.naturalHeight * k);
    if (sh.pdf) { try { const c = await MO.region(sh, [0, 0], [w, h], [0, 0, w, h], 1); if (c) return c; } catch (e) { console.warn("색 표시 빼기(PDF) 실패", e); } }
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    c.getContext("2d").drawImage(im, 0, 0, w, h);
    return wipe(c);
  }

  // 숨기기를 켠 전차도면이면 숨긴 그림을 만들어 둠 (도면마다 처음 한 번)
  MO.ready = async function (sh) {
    if (!isOn(sh) || !sh.img || sh.mono || sh.monoBusy) return;
    sh.monoBusy = true; toast("색 표시를 빼는 중…", 1500);
    const im = sh.img;
    try {                                                // 캔버스 → 그림: 작게 볼 때 선이 안 끊기고 메모리도 적게
      const c = await make(sh), blob = await new Promise((res) => c.toBlob(res, "image/png")), m = new Image(), u = URL.createObjectURL(blob);
      c.width = c.height = 0; m.src = u; await m.decode(); URL.revokeObjectURL(u);
      if (sh.img === im) sh.mono = m;
    } catch (e) { console.warn("색 표시 빼기 실패", e); toast("색 표시를 빼지 못했습니다"); }
    sh.monoBusy = false;
    if (S.sheet === sh) draw();
  };
  MO.reset = (sh) => { sh.mono = null; sh.monoPlan = null; };

  MO.paint = function () {
    const b = document.getElementById("btnNoCol"); if (!b) return;
    b.classList.toggle("hidden", !(S.sheet && window.PV && PV.isPrevSheet())); b.classList.toggle("off", MO.on);
    b.title = MO.on ? "전차도면 색 표시 보이기" : "전차도면 색 표시(번호 · 균열) 숨기기";
  };
  MO.toggle = function () {
    MO.on = !MO.on; try { localStorage.setItem("hideColor", MO.on ? "1" : "0"); } catch (e) { /* ignore */ }
    MO.paint(); draw(); toast(MO.on ? "색 표시 숨김 — 도면만 보임" : "색 표시 보임", 1300);
    MO.ready(S.sheet);
  };
  window.MONO = MO;
})();
