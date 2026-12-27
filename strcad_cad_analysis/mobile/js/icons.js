// 선 아이콘 (디자인 E) — PC 리본 아이콘(tools/make_icons.py)과 같은 모양.
// HTML 에서는 <button data-ic="eye"> 처럼 쓰면 글자 앞에 아이콘이 붙고, JS 에서는 ic("pen") 으로 만듭니다.
const ICONS = {
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', chev: '<path d="m9 6 6 6-6 6"/>', chevl: '<path d="m15 6-6 6 6 6"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  pen: '<path d="M4 20h4L19 9l-4-4L4 16z"/>', edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13 7 4 4"/>',
  hand: '<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V12m0-6.5a1.5 1.5 0 0 1 3 0V12m0-5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-.5A6.5 6.5 0 0 1 4 15l-1-3.5a1.5 1.5 0 0 1 2.8-1L8 13"/>',
  pin: '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
  load: '<path d="M3 20h18"/><path d="M7 4v11M12 4v11M17 4v11M5 13l2 2 2-2M10 13l2 2 2-2M15 13l2 2 2-2"/>',
  dev: '<rect x="5" y="8" width="14" height="9" stroke="#dc2626"/><path d="M5 3v19M19 3v19M2 8h20M2 17h20" stroke-dasharray="2.5 2"/>',
  tilt: '<path d="M3 21h18"/><path d="M8 21V5M8 5h.01" stroke-dasharray="2.5 2"/><path d="M8 21 12 4h7l-4 17"/>',
  span: '<path d="M3 12h18M3 12l4-4M3 12l4 4M21 12l-4-4M21 12l-4 4"/>',
  sketch: '<path d="M3 17c3-6 5-6 7-2s4 4 7-2"/><path d="M14 4l6 6"/>',
  share: '<path d="M4 12a8 8 0 0 1 14-5.3M20 12a8 8 0 0 1-14 5.3"/><path d="M18 3v4h-4M6 21v-4h4"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  save: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3M8 21v-7h8v7"/>',
  img: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 8"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', cam: '<path d="M3 8h4l2-3h6l2 3h4v12H3z"/><circle cx="12" cy="13.5" r="3.5"/>', swap: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>', ruler: '<path d="m3 17 14-14 4 4L7 21z"/><path d="m7 13 2 2M10 10l2 2M13 7l2 2"/>',
  axis: '<circle cx="12" cy="12" r="8"/><path d="M12 2v20M2 12h20"/>',
  users: '<path d="M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1"/><circle cx="9.5" cy="7" r="3.5"/><path d="M21 19v-1a4 4 0 0 0-3-3.9M15.5 3.6a3.5 3.5 0 0 1 0 6.8"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  dock: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
  logout: '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h11"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
};
function ic(name, size = 18, w = 1.9) {
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", size); s.setAttribute("height", size);
  s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", w);
  s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); s.setAttribute("aria-hidden", "true");
  s.classList.add("ic"); s.innerHTML = ICONS[name] || "";
  return s;
}
// <… data-ic="이름"> → 맨 앞에 아이콘 (글자는 그대로)
function paintIcons(root) {
  (root || document).querySelectorAll("[data-ic]").forEach((b) => {
    if (b.querySelector(":scope > svg.ic")) return;
    b.prepend(ic(b.dataset.ic, +(b.dataset.icSize || 18)));
  });
}
document.addEventListener("DOMContentLoaded", () => paintIcons());
