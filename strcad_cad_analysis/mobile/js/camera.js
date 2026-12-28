// StrCAD — 앱 안 연속 촬영 카메라 (v2.94 · v2.96 정사각 1:1 · v2.100 비율 1:1 / 3:4 고르기 · v2.120 한글 사진첩 칸 비율 · 플래시 · 확대/축소 · 찍은 사진 크게 보기)
//  · 기본 카메라 앱은 한 장 찍을 때마다 앱으로 돌아와 사진을 처리해야 해서 빠르게 연속으로 찍기 어려움
//    → 앱 안에서 카메라 화면을 띄워 셔터만 계속 누르고, [완료] 때 한꺼번에 저장 (찍는 동안 처리 없음)
//  · 동작: 앱의 모든 '촬영' 단추(input type=file capture)를 누르면 이 화면이 대신 열림 (HTMLInputElement.click 을 감쌈)
//      찍은 사진은 그 input 에 넣고 change 이벤트를 보냄 → 원래 사진 저장 코드(addPhotoFiles 등)가 그대로 처리
//      multiple 이 있는 input = 연속 촬영, 없는 input(도면 사진 등) = 한 장 찍으면 바로 끝
//  · 카메라를 못 쓰면(권한 거부 · 지원 안 함) 또는 [기본 카메라] 를 누르면 예전처럼 기본 카메라 앱
//  · (다음 버전) 모듈용: burst({ need:[꼭 찍을 것], onShot(사진 약속, 번호, 찍은 시각), onDrop(번호) }) — 찍는 즉시 하나씩 넘겨줘서 앱이 꺼져도 남음 (정기점검 보고서)
//  · 원본 해상도 = 카메라 영상 크기(보통 긴 변 1920~4000px). 더 큰 원본이 필요하면 [기본 카메라]
"use strict";

const CAM = (() => {
  const origClick = HTMLInputElement.prototype.click;
  const supported = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) && localStorage.getItem("camMode") !== "sys";
  let opening = false;
  // (v2.120) PC 한글 사진첩의 사진 칸 (mm) = 칸 85 × 62 에서 여백 2 를 뺀 크기 → 이 비율로 찍으면 빈 곳 없이 꽉 참
  //   사진첩 칸을 바꾸면 여기도 같이: cad_analysis/survey/report_out.py 의 write_album_docx (W_LAB · W_VAL · PH_H)
  const ALBUM_MM = [83, 60];
  const RATIOS = ["1:1", "3:4", "album"];

  function stamp() { const d = new Date(), p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`; }

  let seq = 0;                                             // 사진 번호 (onShot · onDrop 이 같은 사진을 가리키게)
  // burst({ multi, title, need, onShot, onDrop }) → File[] (빈 배열 = 취소) · 카메라를 못 열면 null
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
      let caps = (track && track.getCapabilities && track.getCapabilities()) || {};
      let torch = false, done = false;
      // (v2.96) 확대 · 축소: 카메라가 광학/기기 확대(zoom)를 지원하면 그것으로, 아니면 화면 확대(가운데를 잘라 씀 · 최대 8×)
      let zoom = 1;
      const zr = () => caps.zoom && caps.zoom.max > (caps.zoom.min || 1) ? { min: Math.max(caps.zoom.min || 1, 1), max: caps.zoom.max, hw: true } : { min: 1, max: 8, hw: false };
      const v = el("video", { class: "cam-video", autoplay: "", playsinline: "", muted: "" }); v.muted = true; v.srcObject = stream;
      const flash = el("div", { class: "cam-flash" });
      const strip = el("div", { class: "cam-strip" });
      const cnt = el("b", { class: "cam-cnt" }, "");
      const okBtn = el("button", { class: "cam-ok" }, "완료");
      const shutter = el("button", { class: "cam-shutter", "aria-label": "찍기" }, el("i"));
      const ov = el("div", { class: "cam-ov" });
      // (v2.96) 화면에 보이는 네모 그대로 저장 (가운데 기준) · (v2.100) 비율 1:1 / 3:4 — 고른 비율은 기기에 기억
      //   3:4 = 세로로 들면 가로 3 : 세로 4, 가로로 눕히면 4:3 (기본 카메라 앱과 같게)
      let ratio = "1:1"; try { const r0 = localStorage.getItem("camRatio"); if (RATIOS.includes(r0)) ratio = r0; } catch (e) { /* ignore */ }
      //   (v2.120) 사진첩 = 한글 사진첩 칸 비율. 칸이 가로로 길어서 기기를 세로로 들어도 늘 가로 사진
      const land = () => window.innerWidth > window.innerHeight;
      const aspect = () => (ratio === "1:1" ? 1 : ratio === "album" ? ALBUM_MM[0] / ALBUM_MM[1] : land() ? 4 / 3 : 3 / 4);          // 가로 ÷ 세로
      const sq = el("div", { class: "cam-sq" }, v, flash, el("i", { class: "cam-grid" }));
      const zLab = el("b", { class: "cam-zlab" }, "1.0×");
      const zIn = el("input", { type: "range", class: "cam-zr", min: "1", max: "8", step: "0.1", value: "1", "aria-label": "확대" });
      const paint = () => { cnt.textContent = multi ? (shots.length ? `${shots.length}장` : "연속 촬영") : "사진 찍기"; okBtn.textContent = shots.length ? `완료 (${shots.length}장)` : "완료"; okBtn.disabled = !shots.length; };
      const stop = () => { try { stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* ignore */ } };
      let zT = null;
      function setZoom(z) {
        const r = zr(); zoom = Math.min(r.max, Math.max(r.min, Math.round(z * 10) / 10));
        zLab.textContent = `${zoom.toFixed(1)}×`; zIn.min = String(r.min); zIn.max = String(r.max); zIn.value = String(zoom);
        zBtns.querySelectorAll("button[data-z]").forEach((b) => b.classList.toggle("on", Math.abs(+b.dataset.z - zoom) < 0.05));
        if (r.hw) { v.style.transform = ""; clearTimeout(zT); zT = setTimeout(() => { track.applyConstraints({ advanced: [{ zoom }] }).catch(() => {}); }, 30); }
        else v.style.transform = zoom > 1 ? `scale(${zoom})` : "";
      }
      async function finish(keep) {
        if (done) return; done = true;
        const blobs = keep ? await Promise.all(shots.map((s) => s.p)) : [];
        if (!keep && opts.onDrop) shots.forEach((s) => opts.onDrop(s.key));
        stop(); window.removeEventListener("resize", paintRatio); ov.remove(); viewer && viewer.remove(); shots.forEach((s) => URL.revokeObjectURL(s.url));
        const st = stamp();
        resolve(blobs.filter(Boolean).map((b, i) => new File([b], `IMG_${st}_${String(i + 1).padStart(2, "0")}.jpg`, { type: "image/jpeg", lastModified: Date.now() })));
      }
      function cancel() {
        if (viewer) { viewer.remove(); viewer = null; return; }
        if (needBox && needBox.isConnected) { needBox.remove(); return; }
        if (shots.length && !confirm(`찍은 사진 ${shots.length}장을 버릴까요?`)) return;
        finish(false);
      }
      function snap() {
        if (done || !v.videoWidth) return;
        // 고른 비율로 잘라내기: 영상에 들어가는 가장 큰 네모, 가운데 (화면 확대 중이면 그만큼 더 작게 잘라 확대한 모습 그대로)
        const W = v.videoWidth, H = v.videoHeight, dz = zr().hw ? 1 : zoom;
        const a = aspect(), fw = Math.min(W, H * a), cw = Math.round(fw / dz), ch = Math.round(fw / a / dz), sx = Math.round((W - cw) / 2), sy = Math.round((H - ch) / 2);
        const c = document.createElement("canvas"); c.width = cw; c.height = ch;
        c.getContext("2d").drawImage(v, sx, sy, cw, ch, 0, 0, cw, ch);
        flash.classList.remove("on"); void flash.offsetWidth; flash.classList.add("on");
        try { navigator.vibrate && navigator.vibrate(20); } catch (e) { /* ignore */ }
        const p = new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", 0.92));
        const shot = { p, url: "", big: "", key: `${Date.now().toString(36)}_${++seq}` };
        if (opts.onShot) opts.onShot(p, shot.key, Date.now());
        // 작은 그림은 따로 (화면 표시용, 빠름) · 크게 보기용 중간 크기
        const t = document.createElement("canvas"), k = 160 / Math.max(cw, ch); t.width = Math.round(cw * k); t.height = Math.round(ch * k);
        t.getContext("2d").drawImage(c, 0, 0, t.width, t.height); shot.url = t.toDataURL("image/jpeg", 0.7);
        p.then((b) => { if (b) shot.big = URL.createObjectURL(b); });
        shots.push(shot);
        const th = el("div", { class: "cam-th", onclick: () => showShot(shots.indexOf(shot)) }, el("img", { src: shot.url }),
          el("button", { class: "cam-x", "aria-label": "빼기", onclick: (e) => { e.stopPropagation(); removeShot(shot); } }, "✕"));
        shot.th = th;
        strip.append(th); strip.scrollLeft = strip.scrollWidth; paint();
        if (!multi) setTimeout(() => finish(true), 120);
      }
      function removeShot(shot) { const i = shots.indexOf(shot); if (i >= 0) shots.splice(i, 1); if (opts.onDrop) opts.onDrop(shot.key); if (shot.th) shot.th.remove(); if (shot.big) URL.revokeObjectURL(shot.big); paint(); }
      // (v2.96) 찍은 사진 크게 보기 — 작은 그림을 누르면 열림, ‹ › 로 넘기기 · 빼기
      let viewer = null;
      function showShot(i) {
        if (i < 0 || i >= shots.length) return;
        if (viewer) viewer.remove();
        const s0 = shots[i], img = el("img", { class: "cam-vimg", src: s0.big || s0.url });
        if (!s0.big) s0.p.then(() => { if (s0.big && img.isConnected) img.src = s0.big; });
        viewer = el("div", { class: "cam-view" },
          el("div", { class: "cam-vtop" }, el("button", { class: "cam-tool txt", onclick: () => { viewer.remove(); viewer = null; } }, "‹ 카메라로"),
            el("b", {}, `${i + 1} / ${shots.length}`), el("span", { class: "sp" }),
            el("button", { class: "cam-tool txt", onclick: () => { removeShot(s0); if (!shots.length) { viewer.remove(); viewer = null; } else showShot(Math.min(i, shots.length - 1)); } }, "🗑 빼기")),
          el("div", { class: "cam-vbox" }, img,
            i > 0 ? el("button", { class: "cam-nav l", "aria-label": "앞 사진", onclick: () => showShot(i - 1) }, "‹") : "",
            i < shots.length - 1 ? el("button", { class: "cam-nav r", "aria-label": "다음 사진", onclick: () => showShot(i + 1) }, "›") : ""));
        let x0 = null;
        viewer.addEventListener("pointerdown", (e) => { x0 = e.clientX; });
        viewer.addEventListener("pointerup", (e) => { if (x0 == null) return; const dx = e.clientX - x0; x0 = null; if (Math.abs(dx) > 60) showShot(i + (dx < 0 ? 1 : -1)); });
        ov.append(viewer);
      }
      shutter.onclick = snap;
      okBtn.onclick = () => finish(true);
      const tools = el("div", { class: "cam-tools" });
      // (v2.96) 플래시(손전등) — 늘 보이게. 기기가 앱 안 카메라에서 플래시를 지원하지 않으면 안내
      const torchBtn = el("button", { class: "cam-tool", "aria-label": "플래시", title: "플래시", onclick: async () => {
        caps = (track.getCapabilities && track.getCapabilities()) || caps;
        if (!caps.torch) { toast("이 기기는 앱 안 카메라에서 플래시를 켤 수 없습니다 — [기본 카메라] 를 쓰세요", 3000); return; }
        torch = !torch; try { await track.applyConstraints({ advanced: [{ torch }] }); } catch (x) { torch = false; toast("플래시를 켜지 못했습니다", 2000); }
        torchBtn.classList.toggle("on", torch); torchBtn.textContent = torch ? "⚡ 켬" : "⚡ 끔"; } }, "⚡ 끔");
      // 꼭 찍을 사진 목록 (opts.need) — 눌러서 펴고 접음
      let needBox = null;
      if (opts.need && opts.need.length) {
        needBox = el("div", { class: "cam-need" }, el("b", {}, "이 보고서에 꼭 필요한 사진"), ...opts.need.map((t) => el("span", {}, t)));
        needBox.onclick = () => needBox.remove();
        tools.append(el("button", { class: "cam-tool txt", onclick: () => { if (needBox.isConnected) needBox.remove(); else ov.append(needBox); } }, "꼭 찍을 사진"));
      }
      tools.append(torchBtn,
        el("button", { class: "cam-tool txt", onclick: () => { finish(!!opts.onShot); if (opts.onSys) opts.onSys(); } }, "기본 카메라"));
      // 확대 · 축소 단추 줄: [−] 1× 2× 4× [+] · 밀대
      const zBtns = el("div", { class: "cam-zbtns" });
      const paintZBtns = () => {
        const r = zr(), pre = [1, 2, 4].filter((z) => z >= r.min && z <= r.max);
        zBtns.replaceChildren(el("button", { class: "cam-tool", "aria-label": "축소", onclick: () => setZoom(zoom / 1.25) }, "−"),
          ...pre.map((z) => el("button", { class: "cam-tool z", "data-z": String(z), onclick: () => setZoom(z) }, `${z}×`)),
          el("button", { class: "cam-tool", "aria-label": "확대", onclick: () => setZoom(zoom * 1.25) }, "+"));
      };
      paintZBtns();
      zIn.addEventListener("input", () => setZoom(+zIn.value));
      // 두 손가락 벌리기/모으기 = 확대/축소
      const pts = new Map(); let pinch = null;
      sq.addEventListener("pointerdown", (e) => { pts.set(e.pointerId, [e.clientX, e.clientY]); try { sq.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
        if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, z: zoom }; } });
      sq.addEventListener("pointermove", (e) => { if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, [e.clientX, e.clientY]);
        if (pinch && pts.size === 2) { const [a, b] = [...pts.values()]; setZoom(pinch.z * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d); } });
      const up = (e) => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; };
      sq.addEventListener("pointerup", up); sq.addEventListener("pointercancel", up);
      // (v2.100) 비율 고르기 [1:1] [3:4] · (v2.120) [사진첩]
      const rBtns = el("div", { class: "cam-ratio", role: "group", "aria-label": "사진 비율" });
      function paintRatio() {
        sq.style.setProperty("--ar", String(aspect()));
        rBtns.replaceChildren(...RATIOS.map((r) => el("button", { class: ratio === r ? "on" : "", "aria-pressed": String(ratio === r), "data-r": r,
          onclick: () => { ratio = r; try { localStorage.setItem("camRatio", r); } catch (e) { /* ignore */ } paintRatio();
            if (r === "album") toast("한글 사진첩 칸에 꽉 차는 가로 사진으로 찍습니다", 2000); } }, r === "album" ? "사진첩" : r === "3:4" && land() ? "4:3" : r)));
      }
      paintRatio(); window.addEventListener("resize", paintRatio);
      ov.append(el("div", { class: "cam-stage" }, sq),
        el("div", { class: "cam-top" }, el("button", { class: "cam-tool txt", onclick: cancel }, "✕ 취소"), el("div", { class: "cam-title" }, el("b", {}, opts.title || "📷 촬영"), cnt), el("span", { class: "sp" }), tools),
        el("div", { class: "cam-bot" }, el("div", { class: "cam-zoom" }, zBtns, zIn, zLab), strip,
          el("div", { class: "cam-row" }, el("div", { class: "cam-left" }, rBtns, multi ? el("span", { class: "cam-hint" }, "작은 사진을 누르면 크게 보기") : ""), shutter, okBtn)));
      ov._back = cancel;
      document.body.append(ov); paint(); setZoom(zr().min);
      v.play().catch(() => {});
      // 카메라가 켜진 뒤에야 확대 · 플래시 지원 여부가 나오는 기기가 있어 한 번 더 확인
      v.addEventListener("loadedmetadata", () => { const c2 = (track.getCapabilities && track.getCapabilities()) || {}; if (!!c2.zoom !== !!caps.zoom) { caps = c2; paintZBtns(); setZoom(zr().min); } else caps = c2; }, { once: true });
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
