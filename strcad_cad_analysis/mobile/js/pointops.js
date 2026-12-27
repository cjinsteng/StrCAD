// StrCAD 현장조사 — 검측점 왼쪽 도구 (v2.105) · 기울기/부동침하도 같이 씀 (v2.125 — 그때는 기울기 · 부동침하만 고름)
//  ⬚ 영역선택 · ⌫ 지우기 · ↶ 되돌리기 · ↷ 앞으로 · ⊾ 직교   (스케치 도구창 #skOps 와 같은 자리 · 같은 모양)
//  되돌리기 대상 = 추가 · 이동 · 번호 위치 · 복사 · 배치 · 삭제 (사진까지 되살림). 입력창에서 고친 값은 [저장]/[취소] 로 정하므로 넣지 않음.
//  목록은 도면을 바꾸면 비움. 지운 검측점의 원본 사진 파일은 목록에서 빠질 때 기기에서 지움.
"use strict";

const PO = (() => {
  const MAX = 50, ls = (k) => { try { return localStorage.getItem(k) === "1"; } catch (e) { return false; } };
  const st = { op: null, sel: null, rect: null, act: null, pend: null, ghosts: null, undo: [], redo: [], ortho: ls("ptOrtho"), folded: ls("ptOpsHidden") };
  const keep = (k, v) => { try { localStorage.setItem(k, v ? "1" : "0"); } catch (e) { /* ignore */ } };
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const find = (u) => S.recs.find((r) => r.uid === u);
  const canWork = () => { if (window.ACC && !ACC.canWork()) { ACC.lockedPrompt(); return false; } return true; };

  // ------------------------------------------------------------------ 되돌리기 목록  {name, items: [{uid, prev, next, ph}]}  prev 없음 = 추가, next 없음 = 삭제
  const LN = () => S.mode === "tilt", on = () => S.mode === "point" || LN();                   // 도구창을 쓰는 메뉴
  const NM = () => (LN() ? "조사" : "검측점"), isLn = (r) => !!(window.TLS && TLS.isLine(r));
  const busy = () => !!(window.TLS && TLS.rec);    // 부동침하 점을 찍는 중
  let depth = 0;
  function track(name, fn) {                       // fn 이 바꾼 기록을 앞뒤로 비교해 한 번에 되돌릴 묶음으로
    if (depth) return fn();
    const before = new Map(S.recs.map((r) => [r.uid, JSON.stringify(r)]));
    depth++; let out; try { out = fn(); } finally { depth--; }
    const items = [];
    for (const r of S.recs) { const b = before.get(r.uid), n = JSON.stringify(r); if (b !== n) items.push({ uid: r.uid, prev: b ? JSON.parse(b) : null, next: JSON.parse(n) }); }
    push(name, items); return out;
  }
  function push(name, items) {
    if (!items.length) return;
    st.redo.forEach(purge); st.redo = [];
    st.undo.push({ name, items }); if (st.undo.length > MAX) purge(st.undo.shift());
  }
  // 목록에서 빠지는 삭제 = 더는 되살릴 수 없음 → 기기의 원본 사진 파일도 지움
  function purge(a) { for (const it of a.items) for (const o of (it.ph && it.ph.orig) || []) if (NATIVE) deleteOnDevice(o.path, o.dir); }
  function reset() { for (const a of [...st.undo, ...st.redo]) purge(a); st.undo = []; st.redo = []; st.sel = st.rect = st.act = st.pend = st.ghosts = null; }

  function takePhotos(rec) {                        // 지우기 전에 사진 · 원본 위치를 담아 둠
    const ids = [...new Set([...recPhotoIds(rec), ...q("SELECT uid FROM photos WHERE survey_uid=?", [rec.uid]).map((r) => r.uid)])];
    return { rows: ids.flatMap((id) => q("SELECT uid, survey_uid, name, mime, data, created FROM photos WHERE uid=?", [id])),
      orig: ids.flatMap((id) => q("SELECT uid, path, dir, size, sent FROM orig WHERE uid=?", [id])) };
  }
  function drop(rec) {                             // 기록 하나 지움 → 되살릴 때 쓸 사진
    const ph = takePhotos(rec); deleteRec(rec, true);
    const gone = (r) => !q("SELECT 1 FROM photos WHERE uid=?", [r.uid]).length;      // 다른 기록이 같이 쓰는 사진은 남아 있음
    return { rows: ph.rows.filter(gone), orig: ph.orig.filter(gone) };
  }
  function revive(rec, ph) {
    for (const p of (ph && ph.rows) || []) { run("INSERT OR IGNORE INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,?,?)", [p.uid, p.survey_uid, p.name, p.mime, p.data, p.created]); if (window.CO) CO.mark("ph", p.uid); PHQ.revive(p.uid); }
    for (const o of (ph && ph.orig) || []) run("INSERT OR IGNORE INTO orig (uid, path, dir, size, sent) VALUES (?,?,?,?,?)", [o.uid, o.path, o.dir, o.size, o.sent]);
    saveRec(clone(rec));
  }
  function removeRecs(list) { push("삭제", list.map((r) => { const prev = clone(find(r.uid) || r); return { uid: r.uid, prev, next: null, ph: drop(r) }; })); }

  // from → to 로 바뀐 칸만 되돌림 (그 뒤에 입력창에서 고친 내용은 그대로)
  function patch(cur, from, to) {
    const o = clone(cur);
    for (const k of new Set([...Object.keys(from), ...Object.keys(to)])) {
      if (k === "updated" || JSON.stringify(from[k]) === JSON.stringify(to[k]) || JSON.stringify(cur[k]) !== JSON.stringify(from[k])) continue;
      if (to[k] === undefined) delete o[k]; else o[k] = clone(to[k]);
    }
    return o;
  }
  function step(back) {
    const src = back ? st.undo : st.redo, dst = back ? st.redo : st.undo;
    if (!src.length) { toast(back ? "되돌릴 것이 없습니다" : "앞으로 갈 것이 없습니다"); return; }
    if (!canWork() || !guardEdit()) return;
    const a = src[src.length - 1], goes = (it) => (back ? !it.prev : !it.next);      // 이번에 도면에서 없어지는 것
    const n = a.items.filter(goes).map((it) => find(it.uid)).filter(Boolean).reduce((s, r) => s + recPhotoIds(r).size, 0);
    if (n && !confirm(`${back ? `'${a.name}' 되돌리기` : `'${a.name}' 다시 하기`} — 그 검측점에 찍은 사진 ${n}장도 같이 없어집니다. 계속할까요?\n(${back ? "↷ 앞으로" : "↶ 되돌리기"} 로 되살릴 수 있습니다)`)) return;
    src.pop();
    for (const it of a.items) {
      const cur = find(it.uid), to = back ? it.prev : it.next, from = back ? it.next : it.prev;
      if (goes(it)) { if (!cur) continue; if (back) it.next = clone(cur); else it.prev = clone(cur); it.ph = drop(cur); }
      else if (!from) { if (!cur) { revive(to, it.ph); it.ph = null; } }
      else if (cur) saveRec(patch(cur, from, to));
    }
    dst.push(a); st.sel = null; S.sel = null; closePanel();
    if (S.leadAct) { if (!find(S.leadAct.rec.uid)) { S.leadAct = null; hint(""); } buildPointOpts(); }
    renderList(); draw(); toast(`${a.name} ${back ? "되돌림" : "다시 함"}${a.items.length > 1 ? ` (${a.items.length}개)` : ""}`, 1500);
  }

  // ------------------------------------------------------------------ 영역선택 · 지우기 (한 손가락 / 펜)
  const active = () => on() && !busy() && !!st.op && !!S.sheet && !S.viewOnly && !S.leadAct && !S.placing && !S.areaPending && !S.polyDraft && !S.pvPlace;
  const seen = (r) => (!LN() || isLn(r)) && recVisible(r) && ownerVisible(r) && isPlaced(r);
  const selRecs = () => (st.sel ? S.recs.filter((r) => st.sel.has(r.uid) && seen(r)) : []);
  function boxOf(list) {                           // 점 + 번호를 모두 감싸는 네모 (화면 px)
    const p = list.flatMap((r) => [w2s(...anchor(r)), w2s(...bubble(r)), ...(isLn(r) ? TLS.pts(r).map((v) => w2s(...v)) : [])]); if (!p.length) return null;
    const xs = p.map((v) => v[0]), ys = p.map((v) => v[1]); return [Math.min(...xs) - 24, Math.min(...ys) - 24, Math.max(...xs) + 24, Math.max(...ys) + 24];
  }
  function hitAt(x, y) {                           // 번호 또는 점
    const h = bubbleHit(x, y); if (h && seen(h)) return h;
    let best = null, bd = 16 / S.view.s;
    for (const r of S.recs) if (seen(r) && r.mark !== "none") { const a = anchor(r), d = Math.hypot(a[0] - x, a[1] - y); if (d < bd) { bd = d; best = r; } }
    if (!best) best = S.recs.find((r) => isLn(r) && seen(r) && TLS.near(r, x, y, 16 / S.view.s)) || null;      // 기울기 화살표 · 부동침하 선
    return best;
  }
  const orthoPt = (a, p) => (!st.ortho || !a ? p : Math.abs(p[0] - a[0]) >= Math.abs(p[1] - a[1]) ? [p[0], a[1]] : [a[0], p[1]]);
  function down(sx, sy) {
    const [x, y] = s2w(sx, sy), p = st.pend = { sx, sy, x, y, moved: false, mode: st.op === "erase" ? "erase" : "rect" };
    if (st.op !== "area" || !st.sel) return;
    const b = boxOf(selRecs());
    if (st.act === "copy") { p.mode = "copy"; return; }
    if (!b || sx < b[0] || sx > b[2] || sy < b[1] || sy > b[3]) return;
    p.mode = "move";
    p.lp = setTimeout(() => { if (st.pend !== p || p.moved) return; st.pend = null; try { navigator.vibrate && navigator.vibrate(30); } catch (e) { /* ignore */ } areaMenu(); }, 450);
  }
  function move(sx, sy) {
    const p = st.pend; if (!p) return;
    if (!p.moved && Math.hypot(sx - p.sx, sy - p.sy) < 8) return;
    p.moved = true; clearTimeout(p.lp);
    const [x, y] = s2w(sx, sy);
    if (p.mode === "erase") return;
    if (p.mode === "rect") { st.rect = [p.x, p.y, x, y]; draw(); return; }
    const q1 = orthoPt([p.x, p.y], [x, y]); p.d = [q1[0] - p.x, q1[1] - p.y];
    st.ghosts = movable(p.mode).map((r) => ghost(r, p.d));
    hint(`${p.mode === "move" ? "이동" : "복사"} ${st.ghosts.length}개 · ${Math.round(Math.hypot(...p.d)).toLocaleString()} mm`); draw();
  }
  function cancel() { const p = st.pend; if (p) clearTimeout(p.lp); st.pend = st.rect = st.ghosts = null; hint(""); draw(); }
  function up(sx, sy, cancelled) {
    const p = st.pend; if (!p) return;
    const r = st.rect; cancel(); if (cancelled) return;
    if (p.mode === "erase") { if (!p.moved) erase([hitAt(p.x, p.y)].filter(Boolean)); return; }
    if (p.mode === "rect") {
      if (!p.moved || !r) { if (st.sel) { st.sel = null; draw(); } else flash(`끌어서 네모를 그리면 그 안의 ${LN() ? "조사를" : "검측점을"} 고릅니다`); return; }
      const inR = ([x, y]) => x >= Math.min(r[0], r[2]) && x <= Math.max(r[0], r[2]) && y >= Math.min(r[1], r[3]) && y <= Math.max(r[1], r[3]);
      const got = S.recs.filter((o) => seen(o) && ((o.mark !== "none" && inR(anchor(o))) || inR(bubble(o)) || (isLn(o) && TLS.pts(o).some(inR))));
      st.sel = got.length ? new Set(got.map((o) => o.uid)) : null; st.act = null; S.sel = null; closePanel(); renderList(); draw();
      toast(got.length ? `${got.length}개 선택 — 끌어서 이동 · 꾹 눌러 복사/지우기` : `고른 ${LN() ? "조사가" : "검측점이"} 없습니다`, 2200); return;
    }
    if (!p.moved || !p.d || !canWork()) { if (!p.moved) flash(p.mode === "copy" ? "복사: 끌어서 놓을 곳까지 옮기세요" : "끌면 이동 · 꾹 누르면 복사/지우기"); return; }
    const L = movable(p.mode), [dx, dy] = p.d; if (!L.length) { toast(`옮길 수 있는 ${LN() ? "조사가" : "검측점이"} 없습니다 (다른 사람 기록 · 구간 기록 제외)`); return; }
    if (p.mode === "move") {
      track("이동", () => { for (const o of L) { const rec = clone(o), a = anchor(o); placeAtPoint(rec, [a[0] + dx, a[1] + dy], null, true); saveRec(rec); } });
      toast(`${L.length}개 이동 — ↶ 되돌리기 가능`, 1600);
    } else {
      const made = track("복사", () => L.map((o) => { const a = anchor(o), b = bubble(o); return copyRecTo(o, [a[0] + dx, a[1] + dy], [b[0] + dx, b[1] + dy], { quiet: true }); }).filter(Boolean));
      st.act = null; st.sel = new Set(made.map((o) => o.uid)); toast(`${made.length}개 복사 — ↶ 되돌리기 가능`, 1600);
    }
    renderList(); draw();
  }
  const movable = (mode) => selRecs().filter((r) => geom(r).type !== "span" && (mode === "copy" || isMine(r)));
  function ghost(r, [dx, dy]) {                    // 옮길 자리 미리보기
    const a = anchor(r), o = clone(r);
    if (o.area) o.area = [o.area[0] + dx, o.area[1] + dy, o.area[2] + dx, o.area[3] + dy];
    if (o.line) o.line = o.line.map((v, i) => v + (i % 2 ? dy : dx));
    if (o.poly) o.poly = o.poly.map((v, i) => v + (i % 2 ? dy : dx));
    [o.x, o.y] = A(a[0] + dx, a[1] + dy); o.member = null; o.t0 = o.t1 = null; return o;
  }
  function erase(list) {
    if (!list.length) { flash(LN() ? "지울 번호나 선을 누르세요" : "지울 번호나 점을 누르세요"); return false; }
    if (!canWork()) return false;
    const L = list.filter(isMine); if (!L.length) { notMineToast(list[0]); return false; }
    if (!guardEdit()) return false;
    const n = L.reduce((s, r) => s + recPhotoIds(r).size, 0), nm = L.length === 1 ? (isLn(L[0]) ? `${L[0].purpose} ${listNo(L[0])}` : `${listNo(L[0])}번 검측점`) : `${NM()} ${L.length}개`;
    if (n && !confirm(`${nm} · 사진 ${n}장을 지울까요?`)) return false;
    removeRecs(L); S.sel = null; closePanel(); renderList(); draw(); toast(`${nm} 지움 — ↶ 되돌리기 가능`); return true;
  }
  function areaMenu() {
    const L = selRecs(); if (!L.length) return;
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      b.append(el("h3", {}, `고른 ${NM()} ${L.length}개`), el("div", { class: "sk-presets col" },
        el("button", { onclick: () => { close(); st.act = "copy"; hint("복사: 끌어서 놓을 곳까지 옮기세요"); draw(); } }, "⧉ 복사 — 끌어서 놓기"),
        el("button", { class: "danger", onclick: () => { close(); if (erase(L)) { st.sel = null; draw(); } } }, `⌫ 지우기 (${L.length}개)`),
        el("button", { onclick: () => { close(); st.sel = st.act = null; draw(); } }, "선택 해제")),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }
  function drawOps() {
    if (!on()) return;
    if (st.rect) { const a = w2s(st.rect[0], st.rect[1]), b = w2s(st.rect[2], st.rect[3]);
      ctx.save(); ctx.setLineDash([6, 4]); ctx.lineWidth = 1.5; ctx.strokeStyle = "#2563eb"; ctx.fillStyle = "rgba(37,99,235,.08)";
      ctx.fillRect(a[0], a[1], b[0] - a[0], b[1] - a[1]); ctx.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]); ctx.restore(); }
    if (st.ghosts) { ctx.save(); ctx.globalAlpha = 0.55; for (const g of st.ghosts) drawRec(g, g, false); ctx.restore(); }
    const b = st.op === "area" && st.sel && boxOf(selRecs());
    if (b) { ctx.save(); ctx.setLineDash([4, 4]); ctx.lineWidth = 1.5; ctx.strokeStyle = st.act === "copy" ? "#16a34a" : "#f97316"; ctx.strokeRect(b[0], b[1], b[2] - b[0], b[3] - b[1]); ctx.restore(); }
  }

  // ------------------------------------------------------------------ 왼쪽 도구창
  let flashT = 0;
  function flash(t) { hint(t); clearTimeout(flashT); flashT = setTimeout(() => hint(""), 2200); }
  function setOp(k) {
    if (busy()) { toast("찍고 있는 부동침하를 먼저 [✔ 완료] 하거나 [✕ 취소] 하세요", 2400); return; }
    if (S.leadAct || S.placing) { S.leadAct = null; S.placing = null; S.placingRec = null; S.placingAdd = false; hint(""); buildPointOpts(); }
    st.op = st.op === k ? null : k; st.sel = st.act = null; build(); draw();
    flash(st.op === "area" ? (LN() ? "끌어서 네모로 기울기 · 부동침하를 고르세요" : "끌어서 네모로 검측점을 고르세요") : st.op === "erase" ? (LN() ? "지울 번호나 선을 누르세요" : "지울 번호나 점을 누르세요") : LN() ? TLS.hint() : "검측점: 점을 누른 채 끌어서 번호 위치에 놓으세요");
  }
  function clearOp() { if (!st.op) return false; st.op = null; cancel(); st.sel = st.act = null; build(); draw(); return true; }
  function build() {
    const box = $("#skOps"); if (!box || S.mode === "sketch") return;
    const show = on() && !!S.db; box.classList.toggle("hidden", !show); box.innerHTML = ""; if (!show) return;
    const ic = (icon, title, act, fn) => el("button", { class: "ic" + (act ? " on" : ""), title, "aria-label": title, onclick: fn }, icon);
    box.classList.toggle("folded", st.folded);
    const fold = (v) => () => { st.folded = v; keep("ptOpsHidden", v); if (v) clearOp(); build(); };
    if (st.folded) { box.append(ic("▶", "도구", false, fold(false))); return; }
    box.append(ic("◀", "숨기기", false, fold(true)), ic("⬚", "영역선택", st.op === "area", () => setOp("area")), ic("⌫", "지우기", st.op === "erase", () => setOp("erase")),
      ic("↶", "되돌리기", false, undo), ic("↷", "앞으로", false, redo),
      ic("⊾", "직교", st.ortho, () => { st.ortho = !st.ortho; keep("ptOrtho", st.ortho); build(); toast(st.ortho ? LN() ? "직교 켬 — 화살표 · 다음 점이 가로/세로로만" : "직교 켬 — 지시선 · 영역 이동이 가로/세로로만" : "직교 끔", 1700); }));
  }
  // 부동침하 점을 찍는 중에는 점 하나씩, 아니면 조사(검측점) 하나씩
  const undo = () => (busy() ? TLS.undoPt() : step(true)), redo = () => (busy() ? TLS.redoPt() : step(false));
  let was = null;
  function mode() { const box = $("#skOps"); if (box) box.classList.toggle("pt", S.mode !== "sketch"); if (!on() || (was !== null && was !== S.mode)) { st.op = st.sel = st.act = null; } was = S.mode; build(); }
  return { track, removeRecs, reset, active, down, move, up, cancel, clearOp, orthoPt, draw: drawOps, mode, undo, redo, get op() { return st.op; }, get selSet() { return st.sel; } };
})();
window.PO = PO;
PO.mode();
