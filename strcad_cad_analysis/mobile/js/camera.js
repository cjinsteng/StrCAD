// StrCAD — 앱 안 연속 촬영 카메라 (v2.94)
//  · 기본 카메라 앱은 한 장 찍을 때마다 앱으로 돌아와 사진을 처리해야 해서 빠르게 연속으로 찍기 어려움
//    → 앱 안에서 카메라 화면을 띄워 셔터만 계속 누르고, [완료] 때 한꺼번에 저장 (찍는 동안 처리 없음)
//  · 동작: 앱의 모든 '촬영' 단추(input type=file capture)를 누르면 이 화면이 대신 열림 (HTMLInputElement.click 을 감쌈)
//      찍은 사진은 그 input 에 넣고 change 이벤트를 보냄 → 원래 사진 저장 코드(addPhotoFiles 등)가 그대로 처리
//      multiple 이 있는 input = 연속 촬영, 없는 input(도면 사진 등) = 한 장 찍으면 바로 끝
//  · 카메라를 못 쓰면(권한 거부 · 지원 안 함) 또는 [기본 카메라] 를 누르면 예전처럼 기본 카메라 앱
//  · 원본 해상도 = 카메라 영상 크기(보통 긴 변 1920~4000px). 더 큰 원본이 필요하면 [기본 카메라]
"use strict";

const CAM = (() => {
  const origClick = HTMLInputElement.prototype.click;
  const supported = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) && localStorage.getItem("camMode") !== "sys";
  let opening = false;

  function stamp() { const d = new Date(), p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`; }

  // burst({ multi, title }) → File[] (빈 배열 = 취소) · 카메라를 못 열면 null
  async function burst(opts = {}) {
    let stream = null;
    try {
      const gum = navigator.mediaDevices.getUserMedia({ audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 3840 }, height: { ideal: 2160 } } });
      // 권한 창에 답이 없거나 카메라가 안 열리면 20초 뒤 기본 카메라로
      stream = await Promise.race([gum, new Promise((_, rej) => setTimeout(() => rej(new Error("시간 초과")), 20000))]);
      gum.then((s2) => { if (s2 !== stream) s2.getTracks().forEach((t) => t.stop()); }).catch(() => {});
    } catch (e) { console.warn("앱 안 카메라를 열 수 없음", e); return null; }
    return new Promise((resolve) => {
      const multi = opts.multi !== false;
      const shots = [];                                   // { p: Promise<Blob>, url }
      const track = stream.getVideoTracks()[0];
      const caps = (track && track.getCapabilities && track.getCapabilities()) || {};
      let torch = false, zoom = caps.zoom ? Math.max(caps.zoom.min || 1, 1) : 1, done = false;
      const v = el("video", { class: "cam-video", autoplay: "", playsinline: "", muted: "" }); v.muted = true; v.srcObject = stream;
      const flash = el("div", { class: "cam-flash" });
      const strip = el("div", { class: "cam-strip" });
      const cnt = el("b", { class: "cam-cnt" }, "");
      const okBtn = el("button", { class: "cam-ok" }, "완료");
      const shutter = el("button", { class: "cam-shutter", "aria-label": "찍기" }, el("i"));
      const ov = el("div", { class: "cam-ov" });
      const paint = () => { cnt.textContent = multi ? (shots.length ? `${shots.length}장` : "연속 촬영") : "사진 찍기"; okBtn.textContent = shots.length ? `완료 (${shots.length}장)` : "완료"; okBtn.disabled = !shots.length; };
      const stop = () => { try { stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* ignore */ } };
      async function finish(keep) {
        if (done) return; done = true;
        const blobs = keep ? await Promise.all(shots.map((s) => s.p)) : [];
        stop(); ov.remove(); shots.forEach((s) => URL.revokeObjectURL(s.url));
        const st = stamp();
        resolve(blobs.filter(Boolean).map((b, i) => new File([b], `IMG_${st}_${String(i + 1).padStart(2, "0")}.jpg`, { type: "image/jpeg", lastModified: Date.now() })));
      }
      function cancel() {
        if (shots.length && !confirm(`찍은 사진 ${shots.length}장을 버릴까요?`)) return;
        finish(false);
      }
      function snap() {
        if (done || !v.videoWidth) return;
        const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight;
        c.getContext("2d").drawImage(v, 0, 0);
        flash.classList.remove("on"); void flash.offsetWidth; flash.classList.add("on");
        try { navigator.vibrate && navigator.vibrate(20); } catch (e) { /* ignore */ }
        const p = new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", 0.92));
        const shot = { p, url: "" };
        // 작은 그림은 따로 (화면 표시용, 빠름)
        const t = document.createElement("canvas"), k = 160 / Math.max(c.width, c.height); t.width = Math.round(c.width * k); t.height = Math.round(c.height * k);
        t.getContext("2d").drawImage(c, 0, 0, t.width, t.height); shot.url = t.toDataURL("image/jpeg", 0.7);
        shots.push(shot);
        const th = el("div", { class: "cam-th" }, el("img", { src: shot.url }),
          el("button", { class: "cam-x", "aria-label": "빼기", onclick: (e) => { e.stopPropagation(); const i = shots.indexOf(shot); if (i >= 0) shots.splice(i, 1); th.remove(); paint(); } }, "✕"));
        strip.append(th); strip.scrollLeft = strip.scrollWidth; paint();
        if (!multi) setTimeout(() => finish(true), 120);
      }
      shutter.onclick = snap;
      okBtn.onclick = () => finish(true);
      const tools = el("div", { class: "cam-tools" });
      if (caps.torch) tools.append(el("button", { class: "cam-tool", onclick: async (e) => { torch = !torch; try { await track.applyConstraints({ advanced: [{ torch }] }); } catch (x) { torch = false; } e.currentTarget.classList.toggle("on", torch); } }, "🔦"));
      if (caps.zoom && caps.zoom.max > 1.5) {
        const zs = [1, 2, Math.min(4, caps.zoom.max)].filter((z, i, a) => z >= (caps.zoom.min || 1) && z <= caps.zoom.max && a.indexOf(z) === i);
        for (const z of zs) tools.append(el("button", { class: "cam-tool z" + (z === zoom ? " on" : ""), onclick: async (e) => { zoom = z; try { await track.applyConstraints({ advanced: [{ zoom: z }] }); } catch (x) { /* ignore */ }
          tools.querySelectorAll(".z").forEach((b) => b.classList.toggle("on", b === e.currentTarget)); } }, `${z}×`));
      }
      tools.append(el("button", { class: "cam-tool txt", onclick: () => { finish(false); if (opts.onSys) opts.onSys(); } }, "기본 카메라"));
      ov.append(v, flash,
        el("div", { class: "cam-top" }, el("button", { class: "cam-tool txt", onclick: cancel }, "✕ 취소"), el("div", { class: "cam-title" }, el("b", {}, opts.title || "📷 촬영"), cnt), el("span", { class: "sp" }), tools),
        el("div", { class: "cam-bot" }, strip, el("div", { class: "cam-row" }, el("span", { class: "cam-hint" }, multi ? "셔터를 계속 누르세요 — 저장은 [완료] 때 한 번에" : ""), shutter, okBtn)));
      ov._back = cancel;
      document.body.append(ov); paint();
      v.play().catch(() => {});
    });
  }

  // 앱의 '촬영' 단추 → 앱 안 카메라. 찍은 사진을 그 input 에 넣고 change
  HTMLInputElement.prototype.click = function () {
    if (this.type !== "file" || !this.hasAttribute("capture") || !supported() || opening) return origClick.call(this);
    const inp = this; opening = true;
    const sys = () => { opening = false; origClick.call(inp); };
    burst({ multi: inp.multiple, title: inp.dataset.camTitle || (inp.multiple ? "📷 연속 촬영" : "📷 촬영"), onSys: sys }).then((files) => {
      opening = false;
      if (files === null) { toast("앱 안 카메라를 열 수 없어 기본 카메라로 엽니다", 2200); sys(); return; }
      if (!files.length) return;
      const dt = new DataTransfer(); files.forEach((f) => dt.items.add(f));
      inp.files = dt.files;
      inp.dispatchEvent(new Event("change", { bubbles: true }));
    });
  };
  // 메뉴 › 촬영 방식: 앱 안 연속 촬영 ↔ 기본 카메라 앱
  const mi = document.getElementById("miCamMode");
  const paintMi = () => { if (!mi) return; const sm = mi.querySelector("small"); if (sm) sm.textContent = localStorage.getItem("camMode") === "sys" ? "기본 카메라 앱 (한 장씩) — 누르면 앱 안 연속 촬영" : "앱 안 연속 촬영 — 누르면 기본 카메라 앱"; };
  if (mi) mi.onclick = () => { document.getElementById("menu").classList.remove("show"); const sys = localStorage.getItem("camMode") !== "sys"; try { localStorage.setItem("camMode", sys ? "sys" : "app"); } catch (e) { /* ignore */ } paintMi();
    toast(sys ? "촬영 = 기본 카메라 앱 (한 장씩, 원본 화질 높음)" : "촬영 = 앱 안 연속 촬영 (셔터 계속 · 완료 때 한 번에 저장)", 2600); };
  paintMi();
  return { burst, supported, useSystem(on) { try { localStorage.setItem("camMode", on ? "sys" : "app"); } catch (e) { /* ignore */ } } };
})();
window.CAM = CAM;
