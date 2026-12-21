// 기준확인 — 자주 쓰는 표 · 바로 계산 (정착길이)
//   ※ 표 값은 기준 요약입니다. 각 표 아래 "원문 확인" 표시 — 진 검수 뒤 표시를 지우면 됨 (CHECKED 에 표 key 추가)
"use strict";
window.CTAB = (function () {
  const CHECKED = new Set();   // 검수 끝난 표 key (예: "cover")
  const BARS = { D10: [9.53, 71.33], D13: [12.7, 126.7], D16: [15.9, 198.6], D19: [19.1, 286.5], D22: [22.2, 387.1], D25: [25.4, 506.7], D29: [28.6, 642.4], D32: [31.8, 794.2], D35: [34.9, 956.6] };

  const T = [
    { key: "cover", title: "최소 피복두께 (현장치기 콘크리트)", src: "KDS 14 20 50 (철근상세) 4.3", html: () => `
      <table class="c-tbl"><tr><th>조건</th><th>철근</th><th>최소 피복</th></tr>
      <tr><td>수중에서 치는 콘크리트</td><td>모든 철근</td><td><b>100</b></td></tr>
      <tr><td>흙에 접해 친 뒤 영구히 흙에 묻힘</td><td>모든 철근</td><td><b>75</b></td></tr>
      <tr><td rowspan="2">흙에 접하거나 옥외 공기에 직접 노출</td><td>D19 이상</td><td><b>50</b></td></tr>
      <tr><td>D16 이하</td><td><b>40</b></td></tr>
      <tr><td rowspan="3">옥외 공기 · 흙에 직접 접하지 않음</td><td>슬래브 · 벽체 · 장선: D35 초과</td><td><b>40</b></td></tr>
      <tr><td>슬래브 · 벽체 · 장선: D35 이하</td><td><b>20</b></td></tr>
      <tr><td>보 · 기둥 (fck ≥ 40 MPa 이면 10 mm 줄일 수 있음)</td><td><b>40</b></td></tr>
      </table><p class="m-muted">단위 mm. 프리캐스트 · 프리스트레스트는 따로 정함.</p>` },
    { key: "phi", title: "강도감소계수 φ — 판별 비교", src: "KDS 14 20 10 / 콘크리트구조설계기준 1999 · 2003 · 2007", html: () => `
      <table class="c-tbl"><tr><th>구분</th><th>1999 · 2003</th><th>2007 이후 · 현행</th></tr>
      <tr><td>휨 (인장지배)</td><td>0.85</td><td>0.85</td></tr>
      <tr><td>압축지배 — 띠철근</td><td>0.70</td><td>0.65</td></tr>
      <tr><td>압축지배 — 나선철근</td><td>0.75</td><td>0.70</td></tr>
      <tr><td>전단 · 비틀림</td><td>0.80</td><td>0.75</td></tr>
      <tr><td>지압</td><td>0.70</td><td>0.65</td></tr>
      <tr><td>무근콘크리트</td><td>0.65</td><td>0.55</td></tr>
      </table><p class="m-muted">2007 개정에서 하중계수(1.4D+1.7L → 1.2D+1.6L)와 함께 바뀜. 변화구간은 순인장변형률로 보간.</p>` },
    { key: "combo", title: "하중조합 (강도설계 — 기본형)", src: "현행 건축구조기준 KDS 41 (설계하중) / 콘크리트구조설계기준 2003", html: () => `
      <table class="c-tbl"><tr><th>현행 (2007 이후 콘크리트 · KBC)</th></tr>
      <tr><td>1.4D</td></tr><tr><td>1.2D + 1.6L + 0.5(Lr 또는 S 또는 R)</td></tr>
      <tr><td>1.2D + 1.6(Lr 또는 S 또는 R) + (1.0L 또는 0.65W)</td></tr>
      <tr><td>1.2D + 1.3W + 1.0L + 0.5(Lr 또는 S 또는 R)</td></tr>
      <tr><td>1.2D + 1.0E + 1.0L + 0.2S</td></tr>
      <tr><td>0.9D + 1.3W &nbsp;/&nbsp; 0.9D + 1.0E</td></tr></table>
      <table class="c-tbl" style="margin-top:8px"><tr><th>콘크리트구조설계기준 2003 이전</th></tr>
      <tr><td>1.4D + 1.7L</td></tr><tr><td>0.75(1.4D + 1.7L + 1.7W) &nbsp;/&nbsp; 0.9D + 1.3W</td></tr></table>
      <p class="m-muted">F · H · T 항은 생략한 기본형. 1.0L 은 공공집회 · 차고 제외, L ≤ 5 kN/㎡ 이면 0.5L 로 줄일 수 있음.</p>` },
    { key: "bars", title: "이형철근 공칭 지름 · 단면적", src: "KS D 3504", html: () => `
      <table class="c-tbl"><tr><th>호칭</th><th>지름 (mm)</th><th>단면적 (mm²)</th><th>2개</th><th>3개</th><th>4개</th></tr>
      ${Object.entries(BARS).map(([k, [d, a]]) => `<tr><td><b>${k}</b></td><td>${d}</td><td>${a}</td><td>${(a * 2).toFixed(0)}</td><td>${(a * 3).toFixed(0)}</td><td>${(a * 4).toFixed(0)}</td></tr>`).join("")}
      </table>` },
    { key: "ld", title: "정착 · 이음 길이 — 바로 계산", src: "KDS 14 20 52 (정착 및 이음) 4.1 · 4.5", calc: true },
  ];

  // ── 정착길이 계산 ──────────────────────────
  const S = { bar: "D22", fy: 400, fck: 27, top: false, coat: "none", light: false, good: true, mode: "simple", c: 50, ktr: 0 };
  function ld(s) {
    const db = BARS[s.bar][0], lam = s.light ? 0.75 : 1.0, sq = Math.min(Math.sqrt(s.fck), 8.4);   // √fck ≤ 8.4 MPa
    const a = s.top ? 1.3 : 1.0, b = s.coat === "none" ? 1.0 : s.coat === "thin" ? 1.5 : 1.2;
    const ab = Math.min(a * b, 1.7);
    const ldb = 0.6 * db * s.fy / (lam * sq);
    let ldt, how;
    if (s.mode === "simple") {
      const small = db <= 19.1;
      const k = s.good ? (small ? 0.8 : 1.0) : (small ? 1.2 : 1.5);
      ldt = k * ab * ldb; how = `${k} × αβ(${ab.toFixed(2)}) × l<sub>db</sub>`;
    } else {
      const g = db <= 19.1 ? 0.8 : 1.0, ck = Math.min((s.c + s.ktr) / db, 2.5);
      ldt = 0.9 * db * s.fy * a * b * g / (lam * sq * ck); how = `0.9·d<sub>b</sub>·f<sub>y</sub>·αβγ / (λ√f<sub>ck</sub>·(c+K<sub>tr</sub>)/d<sub>b</sub>), (c+K<sub>tr</sub>)/d<sub>b</sub> = ${ck.toFixed(2)}`;
    }
    ldt = Math.max(ldt, 300);
    const ldc = Math.max(0.25 * db * s.fy / (lam * sq), 0.043 * db * s.fy, 200);
    const ldh = Math.max(0.24 * (s.coat === "none" ? 1.0 : 1.2) * db * s.fy / (lam * sq), 8 * db, 150);
    return { db, ldb, ldt, how, ldc, ldh, spA: Math.max(ldt, 300), spB: Math.max(1.3 * ldt, 300) };
  }
  const chips = (k, opts) => `<div class="c-chips">${opts.map(([v, t]) => `<button class="c-chip${String(S[k]) === String(v) ? " on" : ""}" data-ld="${k}" data-v="${v}">${t}</button>`).join("")}</div>`;
  function calcHtml() {
    const r = ld(S), f = (x) => Math.ceil(x / 10) * 10;
    return `<div class="c-calc">
      <div class="c-row"><span>철근</span>${chips("bar", Object.keys(BARS).map((k) => [k, k]))}</div>
      <div class="c-row"><span>f<sub>y</sub> (MPa)</span>${chips("fy", [[400, "400"], [500, "500"], [600, "600"]])}</div>
      <div class="c-row"><span>f<sub>ck</sub> (MPa)</span>${chips("fck", [[21, "21"], [24, "24"], [27, "27"], [30, "30"], [35, "35"], [40, "40"]])}</div>
      <div class="c-row"><span>위치 α</span>${chips("top", [[false, "기타"], [true, "상부철근 (밑에 300 mm 넘게 침)"]])}</div>
      <div class="c-row"><span>도막 β</span>${chips("coat", [["none", "도막 없음"], ["thin", "에폭시: 피복 3d<sub>b</sub>↓ 또는 순간격 6d<sub>b</sub>↓"], ["epoxy", "에폭시: 기타"]])}</div>
      <div class="c-row"><span>콘크리트 λ</span>${chips("light", [[false, "보통중량"], [true, "경량 0.75"]])}</div>
      <div class="c-row"><span>계산</span>${chips("mode", [["simple", "간이식"], ["exact", "정밀식"]])}</div>
      ${S.mode === "simple" ? `<div class="c-row"><span>조건</span>${chips("good", [[true, "순간격 · 피복 d<sub>b</sub> 이상 + 최소 스터럽 (또는 순간격 2d<sub>b</sub>↑ · 피복 d<sub>b</sub>↑)"], [false, "기타"]])}</div>`
        : `<div class="c-row"><span>c (mm)</span>${chips("c", [[30, "30"], [40, "40"], [50, "50"], [60, "60"], [80, "80"]])}</div><div class="c-row"><span>K<sub>tr</sub></span>${chips("ktr", [[0, "0 (간단히)"], [10, "10"], [20, "20"]])}</div>`}
      <div class="c-res">
        <div><span>기본 l<sub>db</sub></span><b>${f(r.ldb)} mm</b><i>0.6·d<sub>b</sub>·f<sub>y</sub> / (λ√f<sub>ck</sub>)</i></div>
        <div class="big"><span>인장 정착 l<sub>d</sub></span><b>${f(r.ldt)} mm</b><i>${r.how}, ≥ 300 · ${(r.ldt / r.db).toFixed(0)} d<sub>b</sub></i></div>
        <div><span>인장 이음 A급 / B급</span><b>${f(r.spA)} / ${f(r.spB)} mm</b><i>1.0 l<sub>d</sub> / 1.3 l<sub>d</sub>, ≥ 300</i></div>
        <div><span>표준갈고리 l<sub>dh</sub></span><b>${f(r.ldh)} mm</b><i>0.24β·d<sub>b</sub>·f<sub>y</sub> / (λ√f<sub>ck</sub>), ≥ 8d<sub>b</sub> · 150</i></div>
        <div><span>압축 정착 l<sub>d</sub></span><b>${f(r.ldc)} mm</b><i>0.25·d<sub>b</sub>·f<sub>y</sub> / (λ√f<sub>ck</sub>) ≥ 0.043·d<sub>b</sub>·f<sub>y</sub>, ≥ 200</i></div>
      </div>
      <p class="m-muted">10 mm 올림. 철근량 여유(A<sub>s,소요</sub>/A<sub>s,배근</sub>) 감소는 넣지 않음.</p></div>`;
  }
  function onClick(e, rerender) {
    const b = e.target.closest("[data-ld]"); if (!b) return false;
    const k = b.dataset.ld, v = b.dataset.v;
    S[k] = v === "true" ? true : v === "false" ? false : isNaN(+v) ? v : +v;
    rerender(); return true;
  }
  function card(t) {
    const body = t.calc ? calcHtml() : t.html();
    return `<section class="m-card c-tcard" id="tab-${t.key}"><h3>${t.title}</h3><div class="c-src">${t.src}${CHECKED.has(t.key) ? "" : ' <span class="c-warn">원문 확인</span>'}</div>${body}</section>`;
  }
  return { T, card, calcHtml, onClick, ld, S };
})();
