// StrCAD UI 체험판 — 화면 부품 (캔버스 시안 base.py 를 그대로 옮김). data-a = 누르면 할 일, data-v = 값
const P = { bg: "#EEF0F4", top: "#14213D", bar2: "#1B2A4A", line: "#DCE1EA", ink: "#1C2433", muted: "#5F6B80", accent: "#2F5BEA",
  onBg: "#EAF0FF", onInk: "#1D3FB8", onLine: "#B7C8FA", chip: "#F5F7FA", thumb: "#F1F3F7", danger: "#C2362B", green: "#15803D" };
const M = "'Roboto Mono', ui-monospace, Menlo, monospace";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const A = (a, v) => ` data-a="${a}"${v !== undefined ? ` data-v="${esc(v)}"` : ""}`;
const IC = {
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', chev: '<path d="m9 6 6 6-6 6"/>', chevl: '<path d="m15 6-6 6 6 6"/>', chevd: '<path d="m6 9 6 6 6-6"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>', fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>', pen: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  hand: '<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V12m0-6.5a1.5 1.5 0 0 1 3 0V12m0-5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-.5A6.5 6.5 0 0 1 4 15l-1-3.5a1.5 1.5 0 0 1 2.8-1L8 13"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13 7 4 4"/>', pin: '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
  span: '<path d="M3 12h18M3 12l4-4M3 12l4 4M21 12l-4-4M21 12l-4 4"/>', cam: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  img: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 8"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
  dock: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>', search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>', save: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3M8 21v-7h8v7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', ruler: '<path d="m3 17 14-14 4 4L7 21z"/><path d="m7 13 2 2M10 10l2 2M13 7l2 2"/>', axis: '<circle cx="12" cy="12" r="8"/><path d="M12 2v20M2 12h20"/>',
  users: '<path d="M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1"/><circle cx="9.5" cy="7" r="3.5"/><path d="M21 19v-1a4 4 0 0 0-3-3.9M15.5 3.6a3.5 3.5 0 0 1 0 6.8"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>', logout: '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h11"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>', move: '<path d="M12 3v18M3 12h18M12 3 9 6M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3"/>',
  erase: '<path d="M20 20H9l-5-5 10-10 7 7-6 6"/><path d="m8 10 7 7"/>', undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  ortho: '<path d="M5 4v15h15"/>', snap: '<circle cx="12" cy="12" r="3"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>', grid: '<path d="M4 4h16v16H4zM4 10h16M4 15h16M10 4v16M15 4v16"/>',
  share: '<path d="M4 12a8 8 0 0 1 14-5.3M20 12a8 8 0 0 1-14 5.3"/><path d="M18 3v4h-4M6 21v-4h4"/>', csv: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>', trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  check: '<path d="m5 12 5 5 9-10"/>', pdf: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/>',
  wifi: '<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/>', lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0"/>',
};
const ic = (n, s = 18, c = "currentColor", w = 1.8) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="flex:none;pointer-events:none">${IC[n] || ""}</svg>`;
const BTN = {
  sec: `border:1px solid ${P.line};background:#fff;color:${P.ink}`, pri: `border:0;background:${P.accent};color:#fff;font-weight:700`,
  on: `border:1px solid ${P.onLine};background:${P.onBg};color:${P.onInk};font-weight:700`, danger: `border:1px solid #F3C9C5;background:#FDF3F2;color:${P.danger};font-weight:600`,
  ghost: `border:0;background:transparent;color:${P.muted}`, navy: `border:0;background:${P.top};color:#fff;font-weight:700`, dash: `border:1px dashed #AEB7C6;background:#fff;color:${P.muted}`,
};
function btn(t, kind, a, v, h = 44, extra = "", fs = 14) {
  return `<button${a ? A(a, v) : ""} style="height:${h}px;padding:0 14px;border-radius:10px;${BTN[kind || "sec"]};font-size:${fs}px;display:inline-flex;align-items:center;justify-content:center;gap:6px;white-space:nowrap;${extra}">${t}</button>`;
}
function seg(items, on, a, h = 44, fs = 14, w) {
  // items: [[value, label]] or [label]
  return `<div style="display:flex;gap:2px;padding:3px;height:${h}px;box-sizing:border-box;border-radius:11px;background:#E3E7EE;${w ? `width:${w}px;` : ""}flex:none">` + items.map((it) => {
    const [v, t] = Array.isArray(it) ? it : [it, it], o = v === on;
    return `<button${A(a, v)} style="flex:1;white-space:nowrap;padding:0 12px;border:0;border-radius:8px;background:${o ? "#fff" : "transparent"};color:${o ? P.onInk : P.muted};font-size:${fs}px;font-weight:${o ? 700 : 500};box-shadow:${o ? "0 0 0 1px " + P.onLine : "none"}">${t}</button>`;
  }).join("") + "</div>";
}
function chipBtn(t, on, a, v, h = 44, fs = 14, w, mono) {
  return `<button${A(a, v)} style="height:${h}px;${w ? `min-width:${w}px;` : ""}padding:0 12px;border-radius:10px;border:1px solid ${on ? P.onLine : P.line};background:${on ? P.onBg : P.chip};color:${on ? P.onInk : P.ink};${mono ? `font-family:${M};` : ""}font-size:${fs}px;font-weight:${on ? 700 : 400};flex:none">${t}</button>`;
}
const sec = (t) => `<div style="font-size:12.5px;font-weight:700;color:${P.muted};margin-bottom:-4px">${t}</div>`;
const badge = (t, c) => `<span style="padding:3px 8px;border-radius:7px;background:${c};color:#fff;font-family:${M};font-size:12px;font-weight:700;white-space:nowrap">${esc(t)}</span>`;
const frow = (label, ...vals) => `<div style="display:flex;align-items:stretch;gap:6px"><div style="width:62px;flex:none;display:flex;align-items:center;justify-content:center;border-radius:8px;background:#EEF1F6;font-size:12.5px;font-weight:700;color:${P.muted};text-align:center;line-height:1.2;white-space:pre-line;min-height:44px">${label}</div>${vals.join("")}</div>`;
const frow2 = (l1, v1, l2, v2) => `<div style="display:flex;gap:8px"><div style="flex:1;min-width:0;display:flex;flex-direction:column">${frow(l1, v1)}</div><div style="flex:1;min-width:0;display:flex;flex-direction:column">${frow(l2, v2)}</div></div>`;
function vb(t, editing, a, v, { ph = false, mono = false, w } = {}) {
  const st = ph ? `border:1px dashed #AEB7C6;background:#fff;color:${P.muted};font-weight:400` : editing ? `border:1px solid ${P.onLine};background:${P.onBg};color:${P.onInk};font-weight:700` : `border:1px solid ${P.line};background:#F7F8FA;color:${P.ink};font-weight:600`;
  return `<button${a ? A(a, v) : ""} style="${w ? `width:${w}px;flex:none` : "flex:1"};min-width:0;min-height:44px;padding:0 8px;border-radius:9px;${st};${mono ? `font-family:${M};` : ""}font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(t)}</button>`;
}
const dimBg = () => `<div${A("closeModal")} style="position:fixed;inset:0;background:rgba(20,33,61,.40);z-index:40"></div>`;
function modal(title, body, foot = "", w = 600, { icon, top } = {}) {
  const pos = top != null ? `left:50%;top:${top}px;transform:translateX(-50%)` : "left:50%;top:50%;transform:translate(-50%,-50%)";
  return dimBg() + `<div role="dialog" aria-label="${esc(title)}" style="position:fixed;${pos};width:min(${w}px,calc(100vw - 24px));max-height:calc(100vh - 24px);display:flex;flex-direction:column;background:#fff;border-radius:18px;box-shadow:0 18px 50px rgba(20,33,61,.30);overflow:hidden;z-index:41">
<div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid ${P.line};flex:none">${icon ? ic(icon, 20, P.onInk, 2) : ""}<b style="font-size:17px;flex:1">${title}</b><button${A("closeModal")} aria-label="닫기" style="width:40px;height:40px;border:0;border-radius:8px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("x", 18, P.muted, 2)}</button></div>
<div class="scroll" style="padding:14px 18px;display:flex;flex-direction:column;gap:12px;min-height:0">${body}</div>
${foot ? `<div style="display:flex;gap:8px;align-items:center;padding:12px 18px;border-top:1px solid ${P.line};flex:none;flex-wrap:wrap">${foot}</div>` : ""}</div>`;
}
function onoff(t, on, col, n, a, v) {
  col = col || P.accent;
  return `<button${A(a, v)} style="display:flex;align-items:center;gap:10px;min-height:46px;padding:0 14px;border-radius:10px;border:1px solid ${on ? col : P.line};background:#fff;color:${P.ink};font-size:14px;font-weight:${on ? 600 : 400};text-align:left"><span style="width:18px;height:18px;border-radius:5px;flex:none;border:2px solid ${col};background:${on ? col : "#fff"};display:flex;align-items:center;justify-content:center">${on ? ic("check", 12, "#fff", 3) : ""}</span><span style="flex:1">${t}</span>${n != null ? `<span style="font-family:${M};font-size:12.5px;color:${P.muted}">${n}</span>` : ""}</button>`;
}
// 목록 한 줄
function lrow(cells, { kind = "item", lv = 0, sel = false, dot, col, a, v, open } = {}) {
  const [no, name, cont, ea] = cells;
  if (kind === "grp") return `<div${A(a, v)} style="display:flex;align-items:center;gap:6px;min-height:40px;padding:0 10px 0 ${8 + lv * 14}px;background:${lv === 0 ? "#F1F4F9" : "#F7F9FC"};border-bottom:1px solid ${P.line};font-size:13px;font-weight:700">${ic(open ? "chevd" : "chev", 14, P.muted, 2)}<span style="flex:1">${name}</span><span style="font-weight:400;color:${P.muted};font-size:12px">${cont}</span></div>`;
  const d = dot ? `<span style="width:7px;height:7px;border-radius:50%;background:${dot};display:inline-block;margin-left:4px"></span>` : "";
  const nm = kind === "sec" ? `<b style="color:${col || P.ink}">${esc(name)}</b>` : esc(name);
  const bg = sel ? P.onBg : kind === "sec" ? "#FBFCFE" : "#fff";
  return `<div${A(a, v)} data-long="${a === "rec" ? v : ""}" style="display:flex;align-items:center;gap:8px;min-height:44px;padding:0 10px 0 ${10 + lv * 14}px;border-bottom:1px solid ${P.line};background:${bg};box-shadow:${sel ? "inset 3px 0 0 " + P.accent : "none"};font-size:13px"><span style="width:48px;font-family:${M};font-weight:700;color:${sel ? P.onInk : P.ink};white-space:nowrap">${esc(no)}</span><span style="width:70px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${nm}${d}</span><span style="flex:1;min-width:0;font-family:${M};font-size:12px;color:${P.muted};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(cont)}</span><span style="display:flex;align-items:center;gap:4px;font-family:${M};font-size:12px;color:${P.muted}">${ea || ""}</span></div>`;
}
const eaCtl = (n, a, v) => `<span style="display:flex;align-items:center;border:1px solid ${P.line};border-radius:8px;overflow:hidden;background:#fff"><button${A(a, v + "|-1")} aria-label="개소 줄이기" style="width:34px;height:34px;border:0;background:${P.chip};font-size:16px;color:${P.ink}">−</button><b style="width:26px;text-align:center;color:${P.ink}">${n}</b><button${A(a, v + "|1")} aria-label="개소 늘리기" style="width:34px;height:34px;border:0;background:${P.chip};font-size:16px;color:${P.ink}">+</button></span>`;
const addPin = (label) => `<button${A("addPin", label)} aria-label="같은 번호 위치 추가" style="height:34px;padding:0 8px;border-radius:8px;border:1px solid ${P.onLine};background:${P.onBg};color:${P.onInk};font-size:12px;font-weight:700">📍＋</button>`;
// 배근 표
function tbl(head, rows) {
  let h = `<div style="display:grid;grid-template-columns:54px repeat(${head.length - 1},minmax(0,1fr));gap:4px">`;
  h += head.map((x) => `<div style="height:30px;display:flex;align-items:center;justify-content:center;background:${P.top};color:#fff;font-size:12.5px;font-weight:700;border-radius:6px">${x}</div>`).join("");
  for (const r of rows) {
    h += `<div style="min-height:38px;display:flex;align-items:center;justify-content:center;background:#EEF1F6;font-size:12.5px;font-weight:700;color:${P.muted};border-radius:6px">${r[0]}</div>`;
    for (const c of r.slice(1)) {
      const [val, des, red] = Array.isArray(c) ? c : [c, "", false];
      h += `<div style="min-height:38px;display:flex;flex-direction:column;align-items:center;justify-content:center;background:${red ? "#FDECEC" : "#fff"};border:1px solid ${red ? "#F3B4AE" : P.line};border-radius:6px;font-family:${M};font-size:13px;font-weight:700;color:${red ? P.danger : val ? P.ink : "#C9D0DC"}">${esc(val || "-")}${des ? `<small style="font-size:10.5px;font-weight:400;color:${P.muted}">설계 ${esc(des)}</small>` : ""}</div>`;
    }
  }
  return h + "</div>";
}
