"use strict";
/* 위에 뜨는 알림: 누가 장을 고쳐 보냄 · 나에게 남긴 메모.   newsBar({seen(번호들) 봤음, go(알림) 보기, can(알림) 보기 단추를 둘지, hide 몇 ms 뒤 감출지(0 = 누를 때까지)}) → 새 목록을 받을 때마다 부를 것 */
function newsBar(o) {
  const box = document.createElement("div"), E = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])), off = new Set(), met = new Set();
  let L = []; box.id = "nw"; box.setAttribute("role", "status"); document.body.append(box);
  const title = x => x.kind == "edit" ? (x.ref == "put" ? `${x.who} 님이 파일을 넣었습니다` : x.ref == "list" ? `${x.who} 님이 장 목록을 바꿨습니다` : `${x.part || "보고서"} · ${x.who} 님이 수정했습니다`) : x.kind == "talk" ? `${x.who} 님이 알림을 남겼습니다${x.part ? ` · ${x.part}` : ""}` : x.kind == "ask" ? `${x.who} 님의 요청` : `${x.part || "장"} · ${x.who} 님이 대신 수정합니다`;
  function draw() {
    const A = L.filter(x => !off.has(x.id)), M = A.slice(0, 3);
    box.innerHTML = M.map(x => `<div class="nw"><div><b>${E(title(x))}</b><span>${E(x.text)}</span><small>${E(x.at.slice(5))}</small></div>${o.can(x) ? `<button data-n="go" data-i="${E(x.id)}">보기</button>` : ""}<button data-n="ok" data-i="${E(x.id)}">확인</button></div>`).join("") + (A.length > 1 ? `<div class="nw al"><span>${A.length > 3 ? `외 ${A.length - 3}건 더` : ""}</span><button data-n="all">모두 확인</button></div>` : "");
  }
  const done = ids => { ids.forEach(i => off.add(i)); draw(); o.seen(ids); };
  box.addEventListener("click", e => {
    const b = e.target.closest("[data-n]"); if (!b) return; const x = L.find(x => x.id == b.dataset.i);
    if (b.dataset.n == "all") return done(L.filter(x => !off.has(x.id)).map(x => x.id));
    if (b.dataset.n == "go") o.go(x); done([x.id]);
  });
  return N => {
    if (!N) return; const nu = N.filter(x => !met.has(x.id)); if (!nu.length && N.length == L.length) return; L = N; draw();
    nu.forEach(x => met.add(x.id)); if (o.hide && nu.length) setTimeout(() => { nu.forEach(x => off.add(x.id)); draw(); }, o.hide);
  };
}
