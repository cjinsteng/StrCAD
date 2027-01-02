"use strict";
/* 보낸 기록의 [비교]: 왼쪽 그때 파일 · 오른쪽 지금 파일.  자료는 diff.py, 그리기는 trial.js.  닫기와 되돌리기는 보고서 창(book.js)에 알림 */
(async () => {
  const P = new URLSearchParams(location.search), id = P.get("id"), v = +P.get("v"), send = d => parent.postMessage({ id, ...d }, location.origin);
  const stop = t => { const e = document.getElementById("ld"); e.textContent = t; const b = document.createElement("button"); b.textContent = "닫기"; b.style.cssText = "display:block;margin:16px auto"; b.onclick = () => send({}); e.append(b); b.focus(); };
  addEventListener("keydown", e => { if (e.key == "Escape") send({}); });
  try {
    const r = await fetch(`/diff/state?id=${encodeURIComponent(id)}&v=${v}`), j = await r.json(); if (!r.ok) return stop(j.error);
    if (!j.edits.length) return stop("글, 표, 그림, 모양에서 다른 곳이 없습니다.");
    trialView(j, "0", { close: () => send({}), back: j.last ? null : () => send({ back: v }), title: j.name, sub: `다른 곳 ${j.edits.length}군데`, a: ["그때 파일", j.was, "지금은 없는 글"], b: ["지금 파일", j.now, "그 뒤에 들어간 글"] });
  } catch { stop("견주지 못했습니다. 다시 눌러 주세요."); }
})();
