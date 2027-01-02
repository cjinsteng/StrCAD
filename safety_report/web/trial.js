"use strict";
/* 두 모습을 나란히 견주는 창.  AI 의 제안을 [적용] 하기 전에(아래), 그리고 보낸 기록의 [비교](diff.js)
   AI 의 제안: 왼쪽 목록 · 가운데 '지금' · 오른쪽 '바뀐 뒤'.  자료는 trial.py show().  지울 글은 빨강, 넣을 글은 초록
   trialView(자료 또는 null(닫기), 누른 제안 번호, {do(일, 값) 적용 · 안 씀, again(번호) 다시 만들기})
   비교: 셋째 값 {title, sub, a · b: [칸 이름, 설명, 색의 뜻], back 이 파일로 되돌리기 또는 null, close 닫을 때} */
const trialView = (() => {
  const E = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])), $ = s => box?.querySelector(s);
  let box = null, R = null, F = null, at = 0, step = 0, lead = null, busy = false;
  const cols = () => [$("#ta"), $("#tb")], eye = c => new IntersectionObserver(L => { for (const x of L) if (x.isIntersecting) fit(x.target); }, { root: c, rootMargin: "900px 0px" });
  const rest = () => [document.querySelector("header.top"), document.querySelector(".st"), document.getElementById("mn")];
  function close() { if (!box) return; box.remove(); box = R = null; rest().forEach(x => { if (x) x.inert = false; }); CSS.highlights?.delete("was"); CSS.highlights?.delete("now"); document.getElementById("aib")?.focus(); F.close?.(); }

  /* ---------------- 글 견주기 */
  const nodes = e => { const L = []; (function w(n) { for (const c of n.childNodes) c.nodeType == 3 ? L.push(c) : c.classList?.contains("e") || w(c); })(e); return L; };
  const cells = b => b ? [...(b.matches(".e") ? [b] : []), ...b.querySelectorAll(".e")].map(e => { const N = nodes(e); return { N, t: N.map(x => x.data).join("") }; }) : [];
  /* 두 목록에서 다른 구간들 [[a1, a2, b1, b2]] */
  function parts(A, B) {
    let i = 0, n = A.length, m = B.length; while (i < n && i < m && A[i] == B[i]) i++; while (n > i && m > i && A[n - 1] == B[m - 1]) { n--; m--; }
    if (n == i && m == i) return []; const w = m - i + 1; if (n == i || m == i || (n - i) * w > 2e6) return [[i, n, i, m]];
    const T = new Uint16Array((n - i + 1) * w), at = (x, y) => (x - i) * w + y - i; for (let x = n - 1; x >= i; x--) for (let y = m - 1; y >= i; y--) T[at(x, y)] = A[x] == B[y] ? T[at(x + 1, y + 1)] + 1 : Math.max(T[at(x + 1, y)], T[at(x, y + 1)]);
    const out = []; let x = i, y = i, p = i, q = i; while (x < n && y < m) if (A[x] == B[y]) { if (x > p || y > q) out.push([p, x, q, y]); p = ++x; q = ++y; } else T[at(x + 1, y)] >= T[at(x, y + 1)] ? x++ : y++;
    if (n > p || m > q) out.push([p, n, q, m]); return out;
  }
  function range(c, a, b, H) { let n = 0; for (const x of c.N) { const s = Math.max(a - n, 0), e = Math.min(b - n, x.length); if (s < e) { const r = new Range(); r.setStart(x, s); r.setEnd(x, e); H.add(r); } n += x.length; } }
  const words = t => [...t.matchAll(/\S+/g)].map(m => [m[0], m.index, m.index + m[0].length]);
  function mark(x, y, Hw, Hn) {
    const A = cells(x), B = cells(y); let n = 0;
    for (const [a, b, c, d] of parts(A.map(z => z.t), B.map(z => z.t))) {
      if (b - a != d - c) { A.slice(a, b).forEach(z => range(z, 0, 1e9, Hw)); B.slice(c, d).forEach(z => range(z, 0, 1e9, Hn)); n += [...A.slice(a, b), ...B.slice(c, d)].some(z => z.t.trim()); continue; }
      for (let i = 0; i < b - a; i++) { const P = A[a + i], Q = B[c + i], U = words(P.t), V = words(Q.t); for (const [e, f, g, h] of parts(U.map(z => z[0]), V.map(z => z[0]))) { if (f > e) range(P, U[e][1], U[f - 1][2], Hw); if (h > g) range(Q, V[g][1], V[h - 1][2], Hn); n++; } }
    }
    return n;
  }
  function paint() {
    const [a, b] = cols(), Hw = new Highlight(), Hn = new Highlight(), get = (c, i) => c.querySelector(`[data-b="${i}"]`);
    for (const x of R.edits) {
      for (const i of x.gone) get(a, i)?.classList.add("t-go"); for (const i of x.new) get(b, i)?.classList.add("t-nu");
      for (const i of x.chg) { const p = get(a, i), q = get(b, i); if (p?.dataset.t) continue; if (p) p.dataset.t = 1; if (p && q && !mark(p, q, Hw, Hn)) { p.classList.add("t-ch"); q.classList.add("t-ch"); } }      // 글은 같고 모양만 바뀜: 테두리
    }
    CSS.highlights.set("was", Hw); CSS.highlights.set("now", Hn);
  }

  /* ---------------- 옮겨 다니기 */
  const top = (c, e) => e.getBoundingClientRect().top - c.getBoundingClientRect().top;
  function show(i, k = 0) {
    at = i; step = k; lead = null; const g = R.edits[i].go[k]; list();
    cols().forEach((c, s) => { c.querySelectorAll(".t-on").forEach(x => x.classList.remove("t-on")); const e = g && g[s] && c.querySelector(`[data-b="${g[s]}"]`); if (!e) return; e.classList.add("t-on"); for (let n = 0; n < 2; n++) c.scrollTop += top(c, e) - Math.max(40, (c.clientHeight - e.getBoundingClientRect().height) / 2.5); });
  }
  /* 한쪽을 굴리면 다른 쪽도 같은 문단으로 */
  function follow(c) {
    const o = cols().find(x => x != c), mid = c.clientHeight / 3; let e = null;
    for (const D of c.children) { const r = top(c, D); if (r > c.clientHeight || r + D.getBoundingClientRect().height < 0) continue; for (const x of D.children[1].children) { const y = top(c, x), z = o.querySelector(`[data-b="${x.dataset.b}"]`); if (z && (!e || Math.abs(y - mid) < Math.abs(e[1] - mid))) e = [z, y]; } }
    if (e) o.scrollTop += top(o, e[0]) - e[1];
  }
  function list() {
    const ok = R.edits.filter(x => !x.bad);
    $(".tl2").innerHTML = R.edits.map((x, i) => `<div class="ti2${i == at ? " on" : ""}"><button data-t="go:${i}"${i == at ? ' aria-current="true"' : ""}><b><span class="tag">${E(x.what)}</span> ${E(x.where)}</b>${x.why ? `<small>${E(x.why)}</small>` : ""}${x.late ? `<small class="ng">${E(x.late)} 바뀐 글 대신 이 제안이 들어갑니다.</small>` : ""}${x.bad ? `<small class="ng">넣을 수 없습니다. ${E(x.bad)}</small>` : ""}</button>${x.go.length > 1 ? `<button class="al2" data-t="more:${i}">함께 바뀌는 곳 ${x.go.length - 1}군데${i == at && step ? ` (${step} / ${x.go.length - 1})` : ""}</button>` : ""}${F.a ? "" : `<div class="bt">${x.bad ? "" : `<button class="p" data-t="ok:${i}">${x.late ? "그래도 적용" : "이것 적용"}</button>`}<button data-t="no:${i}">안 씀</button></div>`}</div>`).join("");
    $("#tn").textContent = `${at + 1} / ${R.edits.length}`; $('[data-t="prev"]').disabled = !at; $('[data-t="next"]').disabled = at == R.edits.length - 1; const a = $('[data-t="all"]'); a.hidden = F.a || ok.length < 2 || !ok.some(x => !x.late); a.textContent = `${ok.filter(x => !x.late).length}개 모두 적용`; $(".tl2 .on")?.scrollIntoView({ block: "nearest" }); if (!box.contains(document.activeElement)) box.focus({ preventScroll: true });
  }
  async function done(k, q) { if (busy) return; busy = true; box.classList.add("wait"); const n = R.edits[Math.min(at + 1, R.edits.length - 1)].n, left = q.n == `all:${R.m}` ? R.edits.filter(x => x.late || x.bad) : R.edits.filter(x => x.n != q.n); await F.do(k, q); busy = false; if (!left.length) return close(); await F.again(left.some(x => x.n == n) ? n : left[0].n); }
  function click(e) {
    const b = e.target.closest("[data-t]"); if (!b || busy) return; const [k, i] = b.dataset.t.split(":"), x = R.edits[i];
    if (k == "x") close(); if (k == "back") F.back(); if (k == "go") show(+i); if (k == "prev") show(at - 1); if (k == "next") show(at + 1); if (k == "more") show(+i, +i == at ? step % (x.go.length - 1) + 1 : 1);
    if (k == "ok") done("apply", x.late ? { n: String(x.n), force: 1 } : { n: String(x.n) }); if (k == "no") done("skip", { n: String(x.n) }); if (k == "all") done("apply", { n: `all:${R.m}` });
  }
  const size = () => { if (box) cols().forEach((c, i) => fitZoom(c, i ? R.b : R.a, 0)); };
  addEventListener("resize", size);
  addEventListener("keydown", e => { if (!box) return; e.stopImmediatePropagation(); lead = e.target.closest?.("#tv .cv") || lead; if (e.key == "Escape") { e.preventDefault(); close(); } }, true);      // 뒤에 있는 편집 창의 글쇠(되돌리기 등)는 막음
  return (r, n, f) => {
    if (!r) return close(); close(); R = r; F = f; busy = false;
    box = document.createElement("div"); box.id = "tv"; box.tabIndex = -1; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", F.title || "AI가 바꾸려는 곳"); const H = (L, c) => `<h3>${E(L[0])} <small>${E(L[1])}</small><small><i class="${c}"></i>${E(L[2])}</small></h3>`;
    box.innerHTML = `<style></style><div class="th"><b>${E(F.title || "AI가 바꾸려는 곳")}</b><small>${E(F.sub || "아직 보고서에 들어가지 않았습니다")}</small><span class="g"></span><button data-t="prev">앞</button><span id="tn"></span><button data-t="next">다음</button><button class="p" data-t="all"></button>${F.back ? `<button class="p" data-t="back">그때 파일로 되돌리기</button>` : ""}<button data-t="x">닫기</button></div>
<div class="tm2"><div class="tl2"></div><section>${H(F.a || ["지금", "", "없어질 글"], "w")}<div class="cv" id="ta"></div></section><section>${H(F.b || ["바뀐 뒤", "", "새로 들어갈 글"], "n")}<div class="cv" id="tb"></div></section></div>`;
    document.body.append(box); rest().forEach(x => { if (x) x.inert = true; }); box.querySelector("style").textContent = `:where(#ta){${R.a.css}}:where(#tb){${R.b.css}}`;
    cols().forEach((c, i) => { sheets(c, i ? R.b : R.a); const y = eye(c); [...c.children].forEach(D => y.observe(D)); for (const k of ["pointerdown", "wheel"]) c.addEventListener(k, () => { lead = c; }, { passive: true }); let w = 0; c.addEventListener("scroll", () => { if (lead == c) w ||= requestAnimationFrame(() => { w = 0; if (box && lead == c) follow(c); }); }, { passive: true }); c.tabIndex = 0; });
    size(); paint(); box.addEventListener("click", click); box.focus(); show(Math.max(0, R.edits.findIndex(x => String(x.n) == n)));
  };
})();
