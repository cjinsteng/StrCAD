// StrCAD 부재검토 — 직사각형 판(2방향 슬래브) 유한요소 해석 (화면과 무관한 순수 계산)
// 네 변의 조건을 따로 줄 수 있게 앱에서 새로 만든 것 (PC 의 slab_fem.py 와는 요소가 다름 — 값 확인 필요).
//   요소: 4절점 직사각형 얇은 판 요소 (ACM, 절점 자유도 w · ∂w/∂x · ∂w/∂y, 12항 다항식).  격자 N × N (기본 12)
//   변 조건 edge = {k: "fix" 고정 | "part" 고정률 | "pin" 핀 | "free" 자유, r}
//     핀: w = 0,   고정: w = 0 + 변에 직각인 기울기 = 0,   자유: 구속 없음
//     고정률 γ: 변에 직각인 기울기에 회전 스프링 k = 3·D·γ / ((1 − γ)·경간)  [경간 = 그 변에 직각인 길이]  (보의 고정도 계수와 같은 정의)
//   모멘트 (아래 인장 +): Mx = −D(w,xx + ν·w,yy),  My = −D(w,yy + ν·w,xx),  Mxy = −D(1 − ν)·w,xy     ν = 0.2
//   설계 모멘트 (Wood–Armer): 하부 Mx + |Mxy|,  상부 −Mx + |Mxy|   (My 도 같음)
//   전단: 받침 변의 절점 반력 / 분담 길이 중 가장 큰 값 (모서리에 몰리는 반력을 빼려고 변의 양 끝 2개 절점은 제외)
// 좌표: x = 가로(Lx, 0 = 왼쪽), y = 세로(Ly, 0 = 아래).  edges = {t 위(y = Ly), b 아래(y = 0), l 왼쪽(x = 0), r 오른쪽(x = Lx)}
// 단위: 길이 m, 하중 q kN/m², 모멘트 kN·m/m, 전단 kN/m.  D = 1 로 풀어서 처짐은 w·D (실제 처짐 = wD / D)
"use strict";
const PLATE = (function () {
  const NU = 0.2;
  const POW = [[0, 0], [1, 0], [0, 1], [2, 0], [1, 1], [0, 2], [3, 0], [2, 1], [1, 2], [0, 3], [3, 1], [1, 3]];      // x^i·y^j 12항
  const pw = (v, k) => (k <= 0 ? (k === 0 ? 1 : 0) : Math.pow(v, k));
  const val = (x, y) => POW.map(([i, j]) => pw(x, i) * pw(y, j));
  const dx = (x, y) => POW.map(([i, j]) => i * pw(x, i - 1) * pw(y, j));
  const dy = (x, y) => POW.map(([i, j]) => j * pw(x, i) * pw(y, j - 1));
  const dxx = (x, y) => POW.map(([i, j]) => i * (i - 1) * pw(x, i - 2) * pw(y, j));
  const dyy = (x, y) => POW.map(([i, j]) => j * (j - 1) * pw(x, i) * pw(y, j - 2));
  const dxy = (x, y) => POW.map(([i, j]) => i * j * pw(x, i - 1) * pw(y, j - 1));
  function inverse(A) {
    const n = A.length, M = A.map((r, i) => r.concat(Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))));
    for (let c = 0; c < n; c++) {
      let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      [M[c], M[p]] = [M[p], M[c]]; const d = M[c][c];
      for (let k = 0; k < 2 * n; k++) M[c][k] /= d;
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) for (let k = 0; k < 2 * n; k++) M[r][k] -= f * M[c][k]; }
    }
    return M.map((r) => r.slice(n));
  }
  // 요소 (a × b): 강성 12×12 (D = 1), 등분포 하중 벡터 (q = 1), 꼭짓점 곡률 행렬
  function element(a, b) {
    const corners = [[0, 0], [a, 0], [a, b], [0, b]], C = [];
    for (const [x, y] of corners) C.push(val(x, y), dx(x, y), dy(x, y));
    const Ci = inverse(C), shape = (row) => Ci[0].map((_, k) => row.reduce((s, v, i) => s + v * Ci[i][k], 0));      // 다항식 값 → 절점 자유도 기준
    const G = [[-Math.sqrt(0.6), 5 / 9], [0, 8 / 9], [Math.sqrt(0.6), 5 / 9]], K = Array.from({ length: 12 }, () => new Array(12).fill(0)), F = new Array(12).fill(0);
    for (const [gx, wx] of G) for (const [gy, wy] of G) {
      const x = a / 2 * (1 + gx), y = b / 2 * (1 + gy), wt = wx * wy * a * b / 4, kx = shape(dxx(x, y)), ky = shape(dyy(x, y)), kt = shape(dxy(x, y)), N = shape(val(x, y));
      for (let i = 0; i < 12; i++) { F[i] += wt * N[i]; for (let j = 0; j < 12; j++) K[i][j] += wt * (kx[i] * kx[j] + ky[i] * ky[j] + NU * (kx[i] * ky[j] + ky[i] * kx[j]) + 2 * (1 - NU) * kt[i] * kt[j]); }
    }
    return { K, F, curv: corners.map(([x, y]) => [shape(dxx(x, y)), shape(dyy(x, y)), shape(dxy(x, y))]) };
  }
  // o = {lx, ly, q, edges:{t,b,l,r}, n}
  function solve(o) {
    const n = o.n || 12, { lx, ly, q } = o, E = o.edges, a = lx / n, b = ly / n, el = element(a, b), nn = (n + 1) * (n + 1), nd = 3 * nn, id = (i, j) => j * (n + 1) + i;
    const K = Array.from({ length: nd }, () => new Float64Array(nd)), F = new Float64Array(nd), fix = new Uint8Array(nd);
    for (let ej = 0; ej < n; ej++) for (let ei = 0; ei < n; ei++) {
      const nodes = [id(ei, ej), id(ei + 1, ej), id(ei + 1, ej + 1), id(ei, ej + 1)], dof = nodes.flatMap((k) => [3 * k, 3 * k + 1, 3 * k + 2]);
      for (let i = 0; i < 12; i++) { F[dof[i]] += q * el.F[i]; for (let j = 0; j < 12; j++) K[dof[i]][dof[j]] += el.K[i][j]; }
    }
    const spring = (e, span) => { const g = Math.min(Math.max(+e.r || 0, 0), 1); return g >= 0.999 ? Infinity : 3 * g / ((1 - g) * span); };
    const edge = (e, list, tanDof, norDof, trib, span) => {
      if (e.k === "free") return;
      const ks = e.k === "part" ? spring(e, span) : 0;
      list.forEach((k, idx) => {
        fix[3 * k] = 1; fix[3 * k + tanDof] = 1;
        if (e.k === "fix" || ks === Infinity) fix[3 * k + norDof] = 1;
        else if (ks > 0) K[3 * k + norDof][3 * k + norDof] += ks * trib * (idx === 0 || idx === n ? 0.5 : 1);
      });
    };
    const row = (j) => Array.from({ length: n + 1 }, (_, i) => id(i, j)), col = (i) => Array.from({ length: n + 1 }, (_, j) => id(i, j));
    edge(E.b, row(0), 1, 2, a, ly); edge(E.t, row(n), 1, 2, a, ly); edge(E.l, col(0), 2, 1, b, lx); edge(E.r, col(n), 2, 1, b, lx);
    // 풀이 (구속 자유도 제외, 가우스 소거)
    const free = []; for (let i = 0; i < nd; i++) if (!fix[i]) free.push(i);
    const m = free.length, A = free.map((i) => { const r = new Float64Array(m + 1); for (let j = 0; j < m; j++) r[j] = K[i][free[j]]; r[m] = F[i]; return r; });
    let dmax = 0; for (let i = 0; i < m; i++) dmax = Math.max(dmax, Math.abs(A[i][i]));
    for (let c = 0; c < m; c++) {
      const pv = A[c][c];
      if (!(pv > 1e-10 * dmax)) { const e = new Error("슬래브를 받치는 변이 모자랍니다 (불안정). 자유인 변을 줄이거나 고정인 변을 넣어 주세요."); e.input = true; throw e; }
      for (let r = c + 1; r < m; r++) { const f = A[r][c] / pv; if (f) { const Ar = A[r], Ac = A[c]; for (let k = c; k <= m; k++) Ar[k] -= f * Ac[k]; } }
    }
    const u = new Float64Array(nd);
    for (let c = m - 1; c >= 0; c--) { let s = A[c][m]; for (let k = c + 1; k < m; k++) s -= A[c][k] * u[free[k]]; u[free[c]] = s / A[c][c]; }
    // 절점 모멘트 (요소 꼭짓점 값 평균)
    const mx = new Float64Array(nn), my = new Float64Array(nn), mxy = new Float64Array(nn), cnt = new Uint8Array(nn);
    for (let ej = 0; ej < n; ej++) for (let ei = 0; ei < n; ei++) {
      const nodes = [id(ei, ej), id(ei + 1, ej), id(ei + 1, ej + 1), id(ei, ej + 1)], ue = nodes.flatMap((k) => [u[3 * k], u[3 * k + 1], u[3 * k + 2]]);
      nodes.forEach((k, c) => { const [bx, by, bt] = el.curv[c], kx = bx.reduce((s, v, i) => s + v * ue[i], 0), ky = by.reduce((s, v, i) => s + v * ue[i], 0), kt = bt.reduce((s, v, i) => s + v * ue[i], 0);
        mx[k] -= kx + NU * ky; my[k] -= ky + NU * kx; mxy[k] -= (1 - NU) * kt; cnt[k]++; });
    }
    const res = { n, wMax: 0, xBot: 0, xTop: 0, yBot: 0, yTop: 0, xBotPure: 0, yBotPure: 0, xTopPure: 0, yTopPure: 0, vx: 0, vy: 0 };
    for (let k = 0; k < nn; k++) {
      const X = mx[k] / cnt[k], Y = my[k] / cnt[k], T = Math.abs(mxy[k] / cnt[k]);
      res.xBot = Math.max(res.xBot, X + T); res.xTop = Math.max(res.xTop, -X + T); res.yBot = Math.max(res.yBot, Y + T); res.yTop = Math.max(res.yTop, -Y + T);
      res.xBotPure = Math.max(res.xBotPure, X); res.yBotPure = Math.max(res.yBotPure, Y); res.xTopPure = Math.max(res.xTopPure, -X); res.yTopPure = Math.max(res.yTopPure, -Y);
      res.wMax = Math.max(res.wMax, Math.abs(u[3 * k]));
    }
    // 받침 반력 → 변의 전단 (양 끝 2개 절점 제외)
    const react = (k) => { let s = -F[3 * k]; const Kr = K[3 * k]; for (let j = 0; j < nd; j++) if (Kr[j]) s += Kr[j] * u[j]; return -s; };
    const shear = (e, list, trib) => (e.k === "free" ? 0 : Math.max(0, ...list.slice(2, n - 1).map((k) => react(k) / trib)));
    res.vy = Math.max(shear(E.b, row(0), a), shear(E.t, row(n), a)); res.vx = Math.max(shear(E.l, col(0), b), shear(E.r, col(n), b));
    return res;
  }
  return { NU, solve };
})();
if (typeof module !== "undefined") module.exports = PLATE;
