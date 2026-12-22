/* DiaGraph: giao diện chat + đồ thị tri thức + xem nguồn.
   Server gửi về từng sự kiện (mỗi dòng 1 JSON): buoc, dieu_phoi, goi, do_thi, chu, viet_lai, xong, loi. */

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------- Màu và hình theo loại nút (một màu một loại, hình là kênh thứ hai) ----------
const LOAI = {
  CauHoi:         { ten: "Câu hỏi",       mau: "#0ea5e9", hinh: "round-diamond", co: 46 },
  BenhNhan:       { ten: "Bệnh nhân",     mau: "#0f1b2d", hinh: "round-rectangle", co: 44 },
  Test:           { ten: "Xét nghiệm",    mau: "#14b8a6", hinh: "ellipse", co: 38 },
  Threshold:      { ten: "Ngưỡng",        mau: "#f59e0b", hinh: "round-hexagon", co: 40 },
  Disease:        { ten: "Bệnh",          mau: "#e11d48", hinh: "ellipse", co: 52 },
  RiskFactor:     { ten: "Yếu tố nguy cơ", mau: "#f97316", hinh: "ellipse", co: 40 },
  Complication:   { ten: "Biến chứng",    mau: "#7c3aed", hinh: "ellipse", co: 40 },
  Symptom:        { ten: "Triệu chứng",   mau: "#ec4899", hinh: "ellipse", co: 36 },
  Food:           { ten: "Thực phẩm",     mau: "#16a34a", hinh: "ellipse", co: 36 },
  Exercise:       { ten: "Vận động",      mau: "#84cc16", hinh: "ellipse", co: 36 },
  Recommendation: { ten: "Khuyến nghị",   mau: "#6366f1", hinh: "ellipse", co: 36 },
  Drug:           { ten: "Thuốc",         mau: "#a16207", hinh: "ellipse", co: 36 },
  MoHinh:         { ten: "Mô hình ML",    mau: "#0284c7", hinh: "star", co: 46 },
  Chunk:          { ten: "Đoạn văn (RAG)", mau: "#64748b", hinh: "round-rectangle", co: 30 },
};
const MAU_CANH = {
  LIMIT_FOR: "#f59e0b", CONTRAINDICATED_FOR: "#e11d48", CAUTION_WITH: "#f97316", RECOMMENDED_FOR: "#16a34a",
  SUBSTITUTE_FOR: "#14b8a6", MAY_CAUSE: "#7c3aed", INCREASES_RISK: "#ea580c", SYMPTOM_OF: "#ec4899",
  INDICATES: "#f59e0b", HAS_THRESHOLD: "#14b8a6", NGUY_CO: "#0284c7", SAME_AS: "#94a3b8",
};
const loai = (l) => LOAI[l] || { ten: l, mau: "#94a3b8", hinh: "ellipse", co: 36 };
const ngan = (s, n = 26) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");

// ---------- Trạng thái ----------
let phienId;
try { phienId = sessionStorage.getItem("phien") || crypto.randomUUID(); sessionStorage.setItem("phien", phienId); }
catch { phienId = String(Date.now()); }
let dangChay = false;
let luotHienTai = null;     // lượt hỏi đang chạy
let doThiCuoi = null;       // dữ liệu đồ thị câu trả lời gần nhất
let goiCuoi = null;         // gói bằng chứng gần nhất

// ---------- Cytoscape: kiểu dáng kiểu Neo4j ----------
const KIEU_DO_THI = [
  { selector: "node", style: {
      "background-color": (n) => loai(n.data("loai")).mau, shape: (n) => loai(n.data("loai")).hinh,
      width: (n) => loai(n.data("loai")).co, height: (n) => loai(n.data("loai")).co,
      label: "data(nhan)", "font-family": "Be Vietnam Pro, sans-serif", "font-size": 10.5, color: "#0f1b2d",
      "text-valign": "bottom", "text-margin-y": 5, "text-wrap": "wrap", "text-max-width": 110,
      "text-background-color": "#ffffff", "text-background-opacity": 0.85, "text-background-padding": 2,
      "text-background-shape": "roundrectangle", "border-width": 3, "border-color": "#ffffff",
      "underlay-color": (n) => loai(n.data("loai")).mau, "underlay-opacity": 0, "underlay-padding": 7,
      "transition-property": "opacity, underlay-opacity, border-color", "transition-duration": "300ms" } },
  { selector: 'node[loai="Chunk"]', style: { width: 46, height: 30, "background-color": "#f1f5f9", "border-color": "#94a3b8",
      "border-width": 1.5, "font-family": "JetBrains Mono, monospace", "font-size": 9.5 } },
  { selector: 'node[loai="CauHoi"]', style: { "font-weight": 600 } },
  { selector: "edge", style: {
      width: 1.6, "curve-style": "bezier", "line-color": (e) => MAU_CANH[e.data("kieu")] || "#cbd5e1",
      "target-arrow-shape": "triangle", "target-arrow-color": (e) => MAU_CANH[e.data("kieu")] || "#cbd5e1",
      "arrow-scale": 0.8, label: "", "font-size": 8.5, "font-family": "JetBrains Mono, monospace", color: "#334155",
      "text-rotation": "autorotate", "text-background-color": "#ffffff", "text-background-opacity": 0.95,
      "text-background-padding": 2, "transition-property": "opacity, width", "transition-duration": "300ms" } },
  { selector: 'edge[kieu="MENTIONS"], edge[kieu="TRA_LOI"]', style: { "line-style": "dashed", "line-dash-pattern": [3, 3], width: 1, "line-color": "#cbd5e1", "target-arrow-color": "#cbd5e1" } },
  { selector: 'edge[kieu="NHAC_TOI"], edge[kieu="DO"], edge[kieu="CO_YEU_TO"], edge[kieu="DU_DOAN"]', style: { "line-color": "#7dd3fc", "target-arrow-color": "#7dd3fc" } },
  { selector: "edge.hien-nhan, edge:selected, edge.dung", style: { label: "data(nhan)" } },
  { selector: "node.dung", style: { "underlay-opacity": 0.22 } },
  { selector: "edge.dung", style: { width: 3.2, "line-style": "dashed", "line-dash-pattern": [7, 5] } },
  { selector: ".mo", style: { opacity: 0.22 } },
  { selector: ".chua-dung", style: { opacity: 0.6 } },
  { selector: "edge.chua-dung", style: { width: 1.4, "line-style": "solid" } },
  { selector: ".an", style: { display: "none" } },
  { selector: "node.moi", style: { "underlay-opacity": 0.35 } },
  { selector: "node:selected", style: { "border-color": "#0ea5e9", "border-width": 4, "underlay-opacity": 0.3 } },
];

function taoCy(id) {
  return cytoscape({ container: document.getElementById(id), style: KIEU_DO_THI, wheelSensitivity: 0.25,
    minZoom: 0.25, maxZoom: 3, boxSelectionEnabled: false });
}
const cyA = taoCy("cy-answer");
const cyE = taoCy("cy-explore");
let cyHien = cyE;

function bo_tri(cy, xong) {
  const l = cy.layout({ name: "cose", animate: "end", animationDuration: 550, randomize: false, fit: true, padding: 40,
    nodeRepulsion: () => 9000, idealEdgeLength: () => 95, edgeElasticity: () => 80, gravity: 0.3, numIter: 1200,
    nodeDimensionsIncludeLabels: true });
  if (xong) l.one("layoutstop", xong);
  l.run();
}

function vaoDoThi(cy, nut, canh, goc) {
  // nút mới mọc ra cạnh nút đã có mà nó nối tới → nhìn như đồ thị đang "mọc"
  nut.forEach((n) => {
    if (cy.getElementById(n.id).length) return;
    const ke = canh.find((c) => (c.source === n.id && cy.getElementById(c.target).length) || (c.target === n.id && cy.getElementById(c.source).length));
    const neo = ke ? cy.getElementById(ke.source === n.id ? ke.target : ke.source) : (goc || null);
    const p = neo && neo.length ? neo.position() : { x: cy.width() / 2, y: cy.height() / 2 };
    const goc_quay = Math.random() * Math.PI * 2;
    cy.add({ group: "nodes", data: { ...n, nhan: ngan(n.ten) }, position: { x: p.x + Math.cos(goc_quay) * 60, y: p.y + Math.sin(goc_quay) * 60 }, classes: "moi" });
  });
  canh.forEach((c) => {
    if (cy.getElementById(c.id).length || !cy.getElementById(c.source).length || !cy.getElementById(c.target).length) return;
    cy.add({ group: "edges", data: { ...c } });
  });
  setTimeout(() => cy.nodes(".moi").removeClass("moi"), 900);
}

// đường bằng chứng "chạy chấm" (marching ants) trên các cạnh đã dùng
let lechNet = 0;
setInterval(() => {
  lechNet = (lechNet - 1) % 120;
  const e = cyHien.edges(".dung");
  if (e.length) e.style("line-dash-offset", lechNet);
}, 45);

// ---------- Chế độ đồ thị ----------
function cheDo(m) {
  const traLoi = m === "answer";
  $("#m-answer").setAttribute("aria-pressed", traLoi);
  $("#m-explore").setAttribute("aria-pressed", !traLoi);
  $("#cy-answer").hidden = !traLoi;
  $("#cy-explore").hidden = traLoi;
  $("#g-empty").hidden = !(traLoi && cyA.elements().length === 0);
  $("#ghint").textContent = traLoi ? "Bấm cạnh hoặc đoạn văn để xem nguồn · cuộn để phóng to" : "Bấm đúp vào nút để mở rộng · cuộn để phóng to";
  $("#search-box").hidden = traLoi;
  $("#g-info").hidden = !traLoi || !$("#g-info").innerHTML.trim();
  cyHien = traLoi ? cyA : cyE;
  $("#inspector").hidden = true;
  cyHien.resize();
  veChuGiai();
}
$("#m-answer").onclick = () => cheDo("answer");
$("#m-explore").onclick = () => cheDo("explore");
$("#btn-fit").onclick = () => cyHien.animate({ fit: { padding: 40 }, duration: 350 });
$("#btn-replay").onclick = () => { if (doThiCuoi) { cheDo("answer"); dungDoThiTraLoi(doThiCuoi, luotHienTai?.daTrich); } };

function veChuGiai() {
  const co = new Set(cyHien.nodes().map((n) => n.data("loai")));
  const el = $("#legend");
  el.innerHTML = "";
  [...co].forEach((l) => {
    const b = document.createElement("button");
    b.className = "lg"; b.type = "button"; b.setAttribute("aria-pressed", "true");
    b.innerHTML = `<i style="background:${loai(l).mau}"></i>${esc(loai(l).ten)}`;
    b.onclick = () => {
      const bat = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", bat);
      cyHien.nodes(`[loai="${l}"]`).toggleClass("an", !bat);
    };
    el.appendChild(b);
  });
}

// Dựng đồ thị câu trả lời theo từng giai đoạn truy xuất
function dungDoThiTraLoi(dt, daTrich) {
  cyA.elements().remove();
  $("#g-info").innerHTML = ""; $("#g-info").hidden = true;
  $("#g-empty").hidden = true;
  const tre = [0, 1, 2, 3, 4];
  tre.forEach((gd, i) => setTimeout(() => {
    const nut = dt.nut.filter((n) => n.giai_doan === gd);
    const canh = dt.canh.filter((c) => c.giai_doan <= gd);
    if (!nut.length && !canh.length) return;
    vaoDoThi(cyA, nut, canh, cyA.getElementById("q"));
    bo_tri(cyA, () => { if (gd === 4 && daTrich) lamNoiDuongDung(daTrich); });
    veChuGiai();
  }, i * 420));
}

function lamNoiDuongDung(daTrich) {
  if (!daTrich || !daTrich.size) return;
  cyA.elements().removeClass("dung mo chua-dung");
  const dung = cyA.collection();
  cyA.edges().forEach((e) => { if (e.data("ma") && daTrich.has(e.data("ma"))) dung.merge(e).merge(e.connectedNodes()); });
  cyA.nodes('[loai="Chunk"]').forEach((n) => { if (daTrich.has(n.data("ma"))) dung.merge(n).merge(n.connectedEdges()).merge(n.neighborhood("node")); });
  // nối ngược về câu hỏi / bệnh nhân để thấy trọn đường đi
  const goc = cyA.nodes("#q, #p");
  dung.nodes().forEach((n) => {
    const dj = cyA.elements().dijkstra({ root: n, directed: false });
    goc.forEach((g) => { const p = dj.pathTo(g); if (p.length && p.length < 8) dung.merge(p); });
  });
  dung.addClass("dung");
  // 3 mức: được trích (đậm, chạy) · đã tra nhưng không trích (nét liền, hơi nhạt) · ngữ cảnh phụ (mờ)
  const chuaDung = cyA.collection();
  cyA.edges().not(dung).forEach((e) => { if (e.data("ma")) chuaDung.merge(e).merge(e.connectedNodes().not(dung)); });
  cyA.nodes('[loai="Chunk"]').not(dung).forEach((n) => chuaDung.merge(n));
  chuaDung.addClass("chua-dung");
  cyA.elements().not(dung).not(chuaDung).addClass("mo");
  // thống kê: câu trả lời trích bao nhiêu phần bằng chứng
  const canh = cyA.edges().filter((e) => /^[GN]/.test(e.data("ma") || ""));
  const doan = cyA.nodes('[loai="Chunk"]');
  const soCanh = canh.filter((e) => daTrich.has(e.data("ma"))).length;
  const soDoan = doan.filter((n) => daTrich.has(n.data("ma"))).length;
  $("#g-info").innerHTML = `Câu trả lời trích <b>${soCanh}/${canh.length}</b> cạnh · <b>${soDoan}/${doan.length}</b> đoạn văn
    <span class="lg-line dung-mau"></span>được trích <span class="lg-line chua-mau"></span>đã tra, không trích`;
  $("#g-info").hidden = false;
}

// ---------- Bấm vào nút / cạnh: bảng thuộc tính kiểu Neo4j ----------
function moTaNut(d) {
  const l = loai(d.loai);
  let html = `<button class="close" type="button" aria-label="Đóng">×</button>
    <span class="badge"><i style="background:${l.mau}"></i>${esc(l.ten)}</span><h3>${esc(d.ten)}</h3><dl>`;
  if (d.id && !["q", "p", "ml"].includes(d.id)) html += `<dt>id</dt><dd class="mono">${esc(d.id)}</dd>`;
  if (d.chi_tiet) Object.entries(d.chi_tiet).forEach(([k, v]) => {
    if (k === "yeu_to") v = v.map((y) => `${y.ten} ${y.anh_huong} ×${y.gap_lan}`).join("; ");
    html += `<dt>${esc(k)}</dt><dd>${esc(typeof v === "boolean" ? (v ? "có" : "không") : v)}</dd>`;
  });
  if (d.loai === "Chunk") html += `<dt>tài liệu</dt><dd>${esc(d.tai_lieu)}</dd><dt>trang</dt><dd>${d.trang}</dd><dt>rerank</dt><dd>${d.diem_rerank}</dd>`;
  html += "</dl>";
  if (d.noi_dung) html += `<blockquote>${esc(ngan(d.noi_dung, 320))}</blockquote>`;
  if (d.loai === "Chunk") html += `<button class="btn btn-primary" type="button" data-xem>Xem nguồn PDF</button>`;
  if (cyHien === cyE && d.id) html += `<button class="btn" type="button" data-mo>Mở rộng nút này</button>`;
  return html;
}
function moTaCanh(d, s, t) {
  let html = `<button class="close" type="button" aria-label="Đóng">×</button>
    <span class="badge">Quan hệ · <span class="mono">${esc(d.kieu)}</span></span>
    <h3>${esc(s.ten)} → <span style="color:var(--accent-strong)">${esc(d.nhan)}</span> → ${esc(t.ten)}</h3><dl>`;
  if (d.ma) html += `<dt>mã</dt><dd class="mono">${esc(d.ma)}</dd>`;
  if (d.ly_do) html += `<dt>lý do</dt><dd>${esc(d.ly_do)}</dd>`;
  if (d.tai_lieu) html += `<dt>tài liệu</dt><dd>${esc(d.tai_lieu)}</dd><dt>trang</dt><dd>${esc(d.trang)}</dd>`;
  html += "</dl>";
  if (d.trich_dan) html += `<blockquote>“${esc(d.trich_dan)}”</blockquote><button class="btn btn-primary" type="button" data-xem>Xem câu gốc trong PDF</button>`;
  return html;
}
function ganThanhPhan(cy) {
  cy.on("tap", "node", (ev) => {
    const d = ev.target.data();
    const ins = $("#inspector");
    ins.innerHTML = moTaNut(d); ins.hidden = false;
    ins.querySelector(".close").onclick = () => (ins.hidden = true);
    const xem = ins.querySelector("[data-xem]");
    if (xem) xem.onclick = () => moNguon({ ma: d.ma, nguon: d.nguon, trang: d.trang, url: d.url, tim: d.noi_dung, tai_lieu: d.tai_lieu, van_ban: d.noi_dung, kieu: "Đoạn văn RAG" });
    const mo = ins.querySelector("[data-mo]");
    if (mo) mo.onclick = () => moRong(d.id);
  });
  cy.on("tap", "edge", (ev) => {
    const d = ev.target.data();
    const ins = $("#inspector");
    ins.innerHTML = moTaCanh(d, ev.target.source().data(), ev.target.target().data()); ins.hidden = false;
    ins.querySelector(".close").onclick = () => (ins.hidden = true);
    const xem = ins.querySelector("[data-xem]");
    if (xem) xem.onclick = () => moNguon({ ma: d.ma, nguon: d.nguon, trang: d.trang, tim: d.trich_dan, tai_lieu: d.tai_lieu, van_ban: d.trich_dan, ly_do: d.ly_do, kieu: "Cạnh đồ thị" });
  });
  cy.on("tap", (ev) => { if (ev.target === cy) $("#inspector").hidden = true; });
  cy.on("mouseover", "edge", (ev) => ev.target.addClass("hien-nhan"));
  cy.on("mouseout", "edge", (ev) => ev.target.removeClass("hien-nhan"));
  cy.on("mouseover", "node", (ev) => ev.target.connectedEdges().addClass("hien-nhan"));
  cy.on("mouseout", "node", (ev) => ev.target.connectedEdges().removeClass("hien-nhan"));
}
ganThanhPhan(cyA);
ganThanhPhan(cyE);

// ---------- Khám phá KG: bấm đúp để mở rộng, giống Neo4j Browser ----------
async function moRong(id) {
  const r = await fetch(`/api/kg/lan_can?id=${encodeURIComponent(id)}`).then((x) => x.json());
  vaoDoThi(cyE, r.nut, r.canh, cyE.getElementById(id));
  bo_tri(cyE);
  veChuGiai();
}
cyE.on("dbltap", "node", (ev) => moRong(ev.target.id()));
$("#btn-all").onclick = async () => {
  cheDo("explore");
  const b = $("#btn-all");
  b.disabled = true; b.textContent = "Đang tải…";
  try {
    const r = await fetch("/api/kg/toan_bo").then((x) => x.json());
    vaoDoThi(cyE, r.nut, r.canh, cyE.getElementById("type2_diabetes"));
    bo_tri(cyE);
    veChuGiai();
    $("#ghint").textContent = `Toàn bộ KG: ${r.nut.length} nút · ${r.canh.length} cạnh · bấm cạnh để xem nguồn`;
  } finally { b.disabled = false; b.textContent = "Toàn bộ KG"; }
};
let henTim;
$("#kg-search").addEventListener("input", (ev) => {
  clearTimeout(henTim);
  const q = ev.target.value.trim();
  const ul = $("#kg-results");
  if (q.length < 2) { ul.hidden = true; return; }
  henTim = setTimeout(async () => {
    const kq = await fetch(`/api/kg/tim?q=${encodeURIComponent(q)}`).then((x) => x.json());
    ul.innerHTML = kq.map((n) => `<li><button type="button" data-id="${esc(n.id)}"><i style="width:9px;height:9px;border-radius:50%;background:${loai(n.loai).mau}"></i>${esc(n.ten)}</button></li>`).join("") || `<li class="empty" style="padding:8px">Không thấy</li>`;
    ul.hidden = false;
    ul.querySelectorAll("button").forEach((b) => (b.onclick = async () => {
      ul.hidden = true; ev.target.value = "";
      await moRong(b.dataset.id);
      const n = cyE.getElementById(b.dataset.id);
      cyE.nodes().unselect(); n.select();
      cyE.animate({ center: { eles: n }, zoom: 1.2, duration: 400 });
    }));
  }, 220);
});

// ---------- Tab ----------
document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => moTab(t.dataset.tab)));
function moTab(ten) {
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", t.dataset.tab === ten));
  ["graph", "evidence", "agents"].forEach((k) => ($(`#tab-${k}`).hidden = k !== ten));
  if (ten === "graph") { cyHien.resize(); cyHien.fit(undefined, 40); }
}

// ---------- Mở rộng toàn màn hình / thu lại ----------
const BIEU_TUONG_MO = '<path d="M10 2h4v4M6 14H2v-4M14 2 9.5 6.5M2 14l4.5-4.5"/>';
const BIEU_TUONG_THU = '<path d="M14 6h-4V2M2 10h4v4M10 6l4.5-4.5M6 10l-4.5 4.5"/>';
function phongTo(bat) {
  document.querySelector(".panel").classList.toggle("phong-to", bat);
  const nut = $("#btn-expand");
  nut.setAttribute("aria-pressed", bat);
  nut.title = bat ? "Thu lại về vị trí cũ (Esc)" : "Mở rộng toàn màn hình (Esc để thu lại)";
  nut.querySelector("span").textContent = bat ? "Thu lại" : "Mở rộng";
  nut.querySelector("svg").innerHTML = bat ? BIEU_TUONG_THU : BIEU_TUONG_MO;
  // đợi trình duyệt vẽ khung mới rồi mới căn lại đồ thị
  requestAnimationFrame(() => requestAnimationFrame(() => { cyHien.resize(); cyHien.fit(undefined, 40); }));
}
$("#btn-expand").onclick = () => phongTo(!document.querySelector(".panel").classList.contains("phong-to"));
// Esc: đóng cửa sổ con trước; không còn cửa sổ nào thì mới thu bảng lại
window.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape") return;
  const coCuaSo = !$("#viewer").hidden || !$("#amodal").hidden;
  if (!coCuaSo && document.querySelector(".panel").classList.contains("phong-to")) phongTo(false);
}, true);

// ---------- Form chỉ số ----------
let benhNhanMau = [];
$("#f-ma").onchange = () => {
  const bn = benhNhanMau.find((b) => b.ma_ho_so === $("#f-ma").value);
  if (!bn) return;
  $("#f-gioi").value = bn.gioi_tinh || ""; $("#f-tuoi").value = Math.round(bn.tuoi);
  $("#f-bmi").value = bn.bmi ?? ""; $("#f-hba1c").value = bn.hba1c ?? "";
  $("#f-can").value = ""; $("#f-cao").value = ""; $("#f-fpg").value = ""; $("#f-ogtt").value = "";
  $("#f-tha").checked = !!bn.tang_huyet_ap; $("#f-tim").checked = !!bn.benh_tim; $("#f-thuoc").checked = !!bn.hut_thuoc;
};
$("#ho-so-form").onsubmit = (ev) => {
  ev.preventDefault();
  const so = (id) => { const v = $(id).value.trim(); return v === "" ? null : Number(v); };
  const hs = {
    ma_ho_so: $("#f-ma").value || null, gioi_tinh: $("#f-gioi").value || null, tuoi: so("#f-tuoi"),
    can_nang: so("#f-can"), chieu_cao: so("#f-cao"), bmi: so("#f-bmi"), hba1c: so("#f-hba1c"),
    duong_huyet_doi: so("#f-fpg"), duong_huyet_2h: so("#f-ogtt"), huyet_ap_tam_thu: so("#f-hatt"), huyet_ap_tam_truong: so("#f-hatr"),
  };
  const coDien = Object.values(hs).some((v) => v !== null);
  if (coDien || $("#f-tha").checked || $("#f-tim").checked || $("#f-thuoc").checked) {
    hs.tang_huyet_ap = $("#f-tha").checked; hs.benh_tim = $("#f-tim").checked; hs.hut_thuoc = $("#f-thuoc").checked;
  }
  Object.keys(hs).forEach((k) => hs[k] === null && delete hs[k]);
  const phan = [];
  if (hs.ma_ho_so) phan.push(`Mã hồ sơ ${hs.ma_ho_so}`);
  if (hs.gioi_tinh) phan.push(hs.gioi_tinh);
  if (hs.tuoi) phan.push(`${hs.tuoi} tuổi`);
  if (hs.can_nang) phan.push(`${hs.can_nang} kg`);
  if (hs.chieu_cao) phan.push(`${hs.chieu_cao} cm`);
  if (hs.bmi) phan.push(`BMI ${hs.bmi}`);
  if (hs.hba1c) phan.push(`HbA1c ${hs.hba1c}%`);
  if (hs.duong_huyet_doi) phan.push(`đường huyết đói ${hs.duong_huyet_doi} mg/dL`);
  if (hs.duong_huyet_2h) phan.push(`đường huyết 2 giờ ${hs.duong_huyet_2h} mg/dL`);
  if (hs.huyet_ap_tam_thu) phan.push(`huyết áp ${hs.huyet_ap_tam_thu}/${hs.huyet_ap_tam_truong ?? "?"} mmHg`);
  if ("tang_huyet_ap" in hs) phan.push(`tăng huyết áp: ${hs.tang_huyet_ap ? "có" : "không"}, bệnh tim: ${hs.benh_tim ? "có" : "không"}, hút thuốc: ${hs.hut_thuoc ? "có" : "không"}`);
  const cauHoi = $("#f-hoi").value.trim() || "Tôi nên làm gì?";
  const chu = (phan.length ? `Chỉ số của tôi: ${phan.join(", ")}.\n` : "") + cauHoi;
  gui(chu, Object.keys(hs).length ? hs : null);
};

// ---------- Chat ----------
const CAU_MAU = [
  "Người tiểu đường uống bia được không?",
  "Tiểu đường có những biến chứng gì?",
  "Tôi là KG-000120, tôi nên ăn uống thế nào?",
  "Tôi nữ 52 tuổi, nặng 68kg cao 1m55, HbA1c 6.8. Tôi có sao không?",
  "Tôi có nguy cơ bị tiểu đường không?",
  "Bị tiểu đường thì nên tập thể dục gì?",
];
$("#chips").innerHTML = CAU_MAU.map((c) => `<button class="chip" type="button">${esc(c)}</button>`).join("");
$("#chips").querySelectorAll(".chip").forEach((b) => (b.onclick = () => gui(b.textContent)));

const input = $("#input");
input.addEventListener("input", () => {
  input.style.height = "44px";
  const cao = Math.min(input.scrollHeight + 2, 140);
  input.style.height = cao + "px";
  input.style.overflowY = input.scrollHeight > 140 ? "auto" : "hidden";
});
input.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("#chat-form").requestSubmit(); } });
$("#chat-form").onsubmit = (ev) => { ev.preventDefault(); const t = input.value.trim(); if (t) { input.value = ""; input.style.height = ""; gui(t); } };

$("#btn-new").onclick = async () => {
  if (dangChay) return;
  await fetch(`/api/phien_moi/${phienId}`, { method: "POST" });
  $("#messages").innerHTML = ""; chao();
  cyA.elements().remove(); doThiCuoi = null; goiCuoi = null;
  $("#g-info").innerHTML = ""; $("#g-info").hidden = true;
  $("#evidence").innerHTML = `<div class="empty">Bằng chứng của câu trả lời gần nhất sẽ hiện ở đây.</div>`; $("#ev-count").textContent = "0";
  lanChay = { cauHoi: "", buoc: [], react: [], dieuPhoi: null, traLoi: "", giay: null };
  archReset();
  archTrangThai("Chờ câu hỏi. Mỗi bước sẽ sáng lên trên sơ đồ khi agent thực hiện.", false);
  cheDo("explore");
};

function chao() {
  const el = document.createElement("div");
  el.className = "welcome";
  el.innerHTML = `<h1>Hỏi về đái tháo đường, mọi câu trả lời đều có nguồn</h1>
    <p>5 agent phối hợp: Supervisor hiểu câu hỏi, Knowledge tra đồ thị tri thức và tài liệu, Risk chạy mô hình ML, Advisor viết câu trả lời, Critic soát lỗi. Bấm vào mã như <span class="cite">G1</span> để mở đúng trang PDF gốc.</p>
    <div class="facts"><span class="pill">QĐ 5481/QĐ-BYT (2020)</span><span class="pill">ADA Standards of Care 2026</span><span class="pill">962.258 hồ sơ trong CSDL</span></div>`;
  $("#messages").appendChild(el);
}

function cuonXuong() { const m = $("#messages"); m.scrollTop = m.scrollHeight; }

function thamSo(ts) {
  if (!ts) return "";
  return Object.entries(ts).map(([k, v]) => {
    let s = Array.isArray(v) ? `[${v.map((x) => JSON.stringify(x)).join(", ")}]` : typeof v === "string" ? `"${v}"` : JSON.stringify(v);
    return `${k}=${ngan(s, 46)}`;
  }).join(", ");
}

function taoLuot(chu) {
  const u = document.createElement("div");
  u.className = "msg-user"; u.textContent = chu;
  $("#messages").appendChild(u);
  const b = document.createElement("div");
  b.className = "msg-bot";
  b.innerHTML = `<div class="bot-head"><span class="bot-avatar"><span class="cross"></span></span>DiaGraph</div>
    <div class="bot-card">
      <div class="activity">
        <div class="act-now"><span class="cross sm spin"></span><span class="act-label">Supervisor <b>đang nhận câu hỏi…</b></span>
          <button class="act-toggle" type="button" aria-expanded="true">Ẩn các bước</button></div>
        <ol class="steps"></ol>
      </div>
      <div class="answer"><span class="caret"></span></div>
    </div>`;
  $("#messages").appendChild(b);
  const tog = b.querySelector(".act-toggle");
  tog.onclick = () => { const s = b.querySelector(".steps"); s.hidden = !s.hidden; tog.textContent = s.hidden ? "Xem các bước" : "Ẩn các bước"; tog.setAttribute("aria-expanded", !s.hidden); };
  cuonXuong();
  return { el: b, chu: "", buoc: {}, batDau: performance.now(), goi: null, nguyCo: null, daTrich: null };
}

function datNhan(luot, html) { luot.el.querySelector(".act-label").innerHTML = html; }

function hangBuoc(luot, ev, handoff) {
  const li = document.createElement("li");
  li.className = "step" + (handoff ? " handoff" : "");
  if (handoff) {
    li.innerHTML = `<span class="ic"><span class="cross sm" style="--c:var(--accent)"></span></span><span class="ag">Supervisor</span>
      <span class="what">giao việc cho <b>${esc(ev.toi)}</b> · loại câu hỏi: <span class="mono">${esc(ev.loai_cau_hoi)}</span></span><span class="t"></span>`;
  } else {
    li.innerHTML = `<span class="ic"><span class="cross sm spin"></span></span><span class="ag">${esc(ev.agent)}</span>
      <span class="what"><span class="mono">${esc(ev.ham)}(${esc(thamSo(ev.tham_so))})</span><span class="kq"></span></span><span class="t">…</span>`;
  }
  luot.el.querySelector(".steps").appendChild(li);
  return li;
}

// ---------- Bản ghi lần chạy: dùng cho cửa sổ chi tiết khi bấm vào khối trên sơ đồ ----------
let lanChay = { cauHoi: "", buoc: [], react: [], dieuPhoi: null, traLoi: "", giay: null };
function ghiBuoc(ev) {
  const b = { agent: ev.agent, ham: ev.ham, tham_so: ev.tham_so, kieu: ev.kieu, ket_qua: null, giay: null };
  lanChay.buoc.push(b);
  return b;
}

const MO_TA = {
  "a-UI": ["Giao diện", "Người dùng · Web UI", "Nơi người dùng hỏi bằng chat hoặc điền form chỉ số. Nhận câu trả lời dạng stream, đồ thị bằng chứng và nguồn PDF để đối chiếu."],
  "a-Supervisor": ["Agent ReAct", "Supervisor (kiêm Intake)", "Vòng ReAct: đánh giá tin nhắn và hồ sơ hiện có → suy nghĩ cần gì → hành động (tra_ho_so, kiem_tra_chi_so) → quan sát → … → giao việc cho Knowledge/Risk hoặc từ chối. Có mã hồ sơ hoặc form thì tra/kiểm tra sẵn ngay từ đầu. Sau khi Risk xong, Supervisor đánh giá kết quả: thiếu thông tin thì hỏi lại người dùng."],
  "a-Knowledge": ["Agent ReAct", "Knowledge", "Quan sát đầu: 4 tool chạy song song (tìm thực thể, đối chiếu ngưỡng, đi theo cạnh, tìm đoạn văn). Mỗi vòng LLM đánh giá gói bằng chứng: đủ chưa, thiếu gì → tìm thêm đoạn văn với câu truy vấn mới / lấy thêm cạnh của khái niệm khác / kết thúc và bỏ bằng chứng lạc đề. Không tự viết Cypher: chỉ chọn tool có sẵn."],
  "a-Risk": ["Agent ReAct", "Risk", "Quan sát đầu: kiểm tra hồ sơ và chạy mạng nơ-ron MLP. Mỗi vòng LLM đánh giá kết quả → thử kịch bản cải thiện (vd BMI về 23, bỏ thuốc lá) bằng chính mô hình → kết thúc với nhận xét cho Advisor. Thiếu trường bắt buộc thì báo hỏi lại, không đoán bừa."],
  "a-Advisor": ["Agent ReAct", "Advisor", "Vòng ReAct: lập dàn ý (chọn bằng chứng liên quan nhất) → viết câu trả lời (stream) chỉ từ gói bằng chứng, trích mã sau mỗi ý → tự kiểm tra → đánh giá bản nháp → kết thúc hoặc viết lại. Critic trả về thì chạy lại vòng với góp ý."],
  "a-Critic": ["Agent ReAct", "Critic", "Quan sát đầu: 3 luật cứng (mã trích có thật, có trích nguồn, vượt ngưỡng ĐTĐ thì khuyên xét nghiệm lại). Mỗi vòng LLM đối chiếu từng ý với bằng chứng được trích; ý đáng ngờ thì tra_cau_goc đọc nguyên văn → kết luận đạt / trả về Advisor. Luật thắng LLM."],
  "t-tra_ho_so": ["Tool · Supervisor", "tra_ho_so", "Tra SQLite patients.db theo mã hồ sơ (KG-xxxxxx hoặc BR-…), đổi về tên trường tiếng Việt mà các agent dùng."],
  "t-kiem_tra_chi_so": ["Tool · Supervisor", "kiem_tra_chi_so", "Luật: đọc số dạng chữ (1m55, 6,8), đổi đơn vị (m → cm, mmol/L → mg/dL), bỏ số ngoài khoảng hợp lý, tự tính BMI."],
  "t-tim_thuc_the": ["Tool · Knowledge", "tim_thuc_the", "Trích xuất và chuẩn hoá từ khoá: dò tên và tên khác của các nút KG xuất hiện trong câu hỏi, cụm dài được ưu tiên, khớp nguyên từ (\"tiểu đường\" → Đái tháo đường típ 2)."],
  "t-lay_canh": ["Tool · Knowledge", "lay_canh", "Cypher mẫu: từ các nút xuất phát đi 1 bước theo cạnh (tính cả SAME_AS), lấy kèm nguồn, trang, câu gốc. Câu hỏi có chủ đề rõ thì chỉ giữ cạnh đúng chủ đề."],
  "t-doi_chieu_nguong": ["Tool · Knowledge", "doi_chieu_nguong", "Cypher mẫu: so chỉ số trong hồ sơ với các nút Ngưỡng (Xét nghiệm → Ngưỡng → gợi ý bệnh hoặc yếu tố nguy cơ). Đây là phần link_DB."],
  "t-tim_doan_van": ["Tool · Knowledge", "tim_doan_van (RAG)", "Embedding câu hỏi bằng Qwen3-Embedding-4B, vector index lấy 20 đoạn gần nghĩa nhất, Qwen3-Reranker-4B đọc lại từng đoạn và chấm điểm, giữ 5 đoạn tốt nhất."],
  "t-kiem_tra_ho_so": ["Tool · Risk", "kiem_tra_ho_so", "Hồ sơ đủ 6 trường mô hình cần chưa (giới, tuổi, BMI hoặc cân nặng + chiều cao, tăng huyết áp, bệnh tim, hút thuốc), tuổi có trong 18–100 không."],
  "t-predict_diabetes_risk": ["Tool · Risk", "predict_diabetes_risk", "Đưa 6 chỉ số vào mô hình .joblib, xếp nhóm theo ngưỡng 0,4 / 0,7 và tính mỗi yếu tố nhân nguy cơ lên bao nhiêu lần (tuổi, BMI so với mức trung bình; yếu tố có/không so với người không có)."],
  "t-thu_thay_doi": ["Tool · Risk", "thu_thay_doi", "Chạy lại mô hình với yếu tố thay đổi được (BMI, hút thuốc) để xem nhóm nguy cơ đổi thế nào. Con số do mô hình tính, không phải LLM đoán."],
  "t-viet_tra_loi": ["Tool · Advisor", "viet_tra_loi", "LLM viết câu trả lời theo dàn ý, chỉ từ gói bằng chứng, theo 10 luật an toàn; chữ về dần (stream) lên giao diện."],
  "t-tu_kiem_tra": ["Tool · Advisor", "tu_kiem_tra", "Luật: mã trích có thật, ý nào cũng có mã, đã trích đủ bằng chứng chính trong dàn ý, độ dài vừa phải."],
  "t-kiem_tra_luat": ["Tool · Critic", "kiem_tra_luat", "3 luật cứng chạy tức thì: mã trích phải có trong gói bằng chứng; phải có trích nguồn; chỉ số vượt ngưỡng ĐTĐ thì phải khuyên xét nghiệm lại / gặp bác sĩ."],
  "t-tra_cau_goc": ["Tool · Critic", "tra_cau_goc", "Mở nguyên văn một bằng chứng (câu gốc của cạnh, toàn văn đoạn văn) để đối chiếu kỹ một ý đáng ngờ."],
  "s-sqlite": ["Dữ liệu", "SQLite · patients.db", "962.258 hồ sơ bệnh nhân, bảng patients, index duy nhất trên ma_ho_so để tra một hồ sơ gần như tức thì."],
  "s-kg": ["Dữ liệu", "Neo4j · Đồ thị tri thức", "153 nút, 200 cạnh nạp từ rules.yaml, complications.yaml, thresholds.yaml. Mỗi cạnh mang nguồn, trang, câu gốc (đã kiểm tra 177/177 khớp PDF). Có fulltext index trên tên và tên khác."],
  "s-vec": ["Dữ liệu", "Neo4j · Chunk + vector index", "2.465 đoạn văn cắt từ PDF Bộ Y tế và ADA 2026. Mỗi đoạn là một nút Chunk có vector 2.560 chiều (HNSW, cosine) và cạnh MENTIONS tới các thực thể nó nhắc tới."],
  "s-lr": ["Mô hình", "MLP (Deep Learning)", "Mạng nơ-ron nhánh ②: 6 đầu vào → 64 → 32 → 16 → 1, ReLU, train bằng PyTorch với trọng số lớp cân bằng, lưu ở models/mlp_risk.joblib. Tỷ lệ mắc thật của từng nhóm nguy cơ: thấp 3,3% · trung bình 16,2% · cao 35,9%."],
  "s-llm": ["API", "LLM · Qwen3-Next-80B-A3B", "Gọi qua DeepInfra. Là \"bộ não\" cho bước suy nghĩ trong vòng ReAct của cả 5 agent, và là người viết câu trả lời (tool viet_tra_loi của Advisor)."],
  "s-emb": ["API", "Qwen3-Embedding-4B", "Biến câu hỏi (kèm lời dẫn) thành vector 2.560 số để tìm đoạn văn gần nghĩa."],
  "s-rr": ["API", "Qwen3-Reranker-4B", "Đọc câu hỏi và từng đoạn ứng viên cùng lúc, chấm mức liên quan 0–1. Đo trên 20 câu: đúng top 1 tăng từ 9 lên 14."],
};

function theGoi(b) {
  return `<div class="acall"><div class="sig"><span class="who">${esc(b.agent)}</span><span class="mono">${esc(b.ham)}()</span>
    <span class="t">${b.giay != null ? b.giay.toFixed(2) + "s" : "đang chạy…"}</span></div>
    <pre>${esc(JSON.stringify(b.tham_so, null, 1))}</pre>
    ${b.ket_qua ? `<div class="res"><b>Kết quả</b>${esc(b.ket_qua)}</div>` : ""}</div>`;
}

function theReact(r) {
  const td = r.giai_doan === "quan_sat"
    ? `<div class="res"><span class="lbl">QUAN SÁT</span>${esc(r.noi_dung)}</div>`
    : `${r.danh_gia ? `<div class="res"><span class="lbl">ĐÁNH GIÁ</span>${esc(r.danh_gia)}</div>` : ""}
       ${r.suy_nghi ? `<div class="res"><span class="lbl">SUY NGHĨ</span>${esc(r.suy_nghi)}</div>` : ""}
       <div class="res"><span class="lbl">HÀNH ĐỘNG</span><span class="mono">${esc(r.hanh_dong)}(${esc(thamSo(r.tham_so))})</span></div>`;
  return `<div class="acall rv"><div class="sig"><span class="who">Vòng ${esc(r.vong)}</span>
    <span class="t">${r.giay != null ? r.giay + "s" : ""}</span></div>${td}</div>`;
}

function moChiTiet(id) {
  const [loaiKhoi, ten, moTa] = MO_TA[id] || ["", id, ""];
  let html = `<p class="desc">${esc(moTa)}</p>`;
  if (id.startsWith("a-") && id !== "a-UI") {
    const vet = lanChay.react.filter((r) => r.agent === id.slice(2));
    if (vet.length) html += `<h4>Vòng ReAct trong lần chạy này</h4>` + vet.map(theReact).join("");
  }
  let goi = [];
  if (id.startsWith("a-")) goi = lanChay.buoc.filter((b) => b.agent === id.slice(2));
  if (id.startsWith("t-")) goi = lanChay.buoc.filter((b) => b.ham === id.slice(2));
  if (id.startsWith("s-")) goi = lanChay.buoc.filter((b) => (KHO_CUA[b.ham] || []).includes(id.slice(2)));
  if (id === "a-UI") {
    html += `<h4>Trong lần chạy này</h4><div class="acall"><div class="res"><b>Câu hỏi</b>${esc(lanChay.cauHoi)}</div>
      ${lanChay.giay ? `<div class="res"><b>Tổng thời gian</b>${lanChay.giay}s · ${lanChay.buoc.length} bước</div>` : ""}</div>`;
  }
  if (id === "a-Supervisor" && lanChay.dieuPhoi) {
    const d = lanChay.dieuPhoi;
    html += `<h4>Quyết định điều phối</h4><div class="acall"><div class="res"><b>Loại câu hỏi</b><span class="mono">${esc(d.loai_cau_hoi)}</span></div>
      <div class="res"><b>Giao việc cho</b>${esc(d.toi)}</div>
      ${d.ho_so ? `<pre>${esc(JSON.stringify(d.ho_so, null, 1))}</pre>` : `<div class="res"><b>Hồ sơ</b>không cần</div>`}</div>`;
  }
  if (id === "s-llm") {
    const n = lanChay.react.filter((r) => r.giai_doan === "suy_nghi").length;
    if (n) html += `<h4>Trong lần chạy này</h4><div class="acall"><div class="res"><b>Số bước suy nghĩ</b>${n} (của ${[...new Set(lanChay.react.filter((r) => r.giai_doan === "suy_nghi").map((r) => r.agent))].join(", ")})</div></div>`;
  }
  if (goi.length) html += `<h4>${id.startsWith("s-") ? "Được dùng bởi" : "Các lần gọi tool trong lần chạy này"}</h4>` + goi.map(theGoi).join("");
  $("#am-type").textContent = loaiKhoi;
  $("#am-title").textContent = ten;
  $("#am-body").innerHTML = html;
  $("#amodal").hidden = false;
  $("#am-close").focus();
}
$("#am-close").onclick = () => ($("#amodal").hidden = true);
$("#amodal").addEventListener("click", (ev) => { if (ev.target.id === "amodal") $("#amodal").hidden = true; });
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") $("#amodal").hidden = true; });
$("#arch").addEventListener("click", (ev) => {
  const khoi = ev.target.closest(".tham-gia");
  if (khoi) moChiTiet(khoi.id);
});
function thamGia(...ids) { ids.forEach((i) => svg(i)?.classList.add("tham-gia")); }

// ---------- Sơ đồ kiến trúc: sáng lên theo sự kiện thật ----------
const KHO_CUA = {   // tool → kho dữ liệu / API mà nó dùng
  tra_ho_so: ["sqlite"], kiem_tra_chi_so: [], tim_thuc_the: ["kg"], lay_canh: ["kg"], doi_chieu_nguong: ["kg"],
  tim_doan_van: ["emb", "vec", "rr"], kiem_tra_ho_so: [], predict_diabetes_risk: ["lr"], thu_thay_doi: ["lr"],
  viet_tra_loi: ["llm"], tu_kiem_tra: [], kiem_tra_luat: [], tra_cau_goc: [],
};
const DUONG_CUA = { // tool → đường nối trên sơ đồ sẽ sáng lên
  tra_ho_so: ["c-sup-db"], tim_thuc_the: ["c-kb-neo"], lay_canh: ["c-kb-neo"], doi_chieu_nguong: ["c-kb-neo"],
  tim_doan_van: ["c-kb-neo", "c-kb-api"], predict_diabetes_risk: ["c-risk-lr"], thu_thay_doi: ["c-risk-lr"],
  viet_tra_loi: ["c-adv-api"],
};
const AGENT_CUA = {
  tra_ho_so: "Supervisor", kiem_tra_chi_so: "Supervisor", tim_thuc_the: "Knowledge", lay_canh: "Knowledge",
  doi_chieu_nguong: "Knowledge", tim_doan_van: "Knowledge", kiem_tra_ho_so: "Risk", predict_diabetes_risk: "Risk",
  thu_thay_doi: "Risk", viet_tra_loi: "Advisor", tu_kiem_tra: "Advisor", kiem_tra_luat: "Critic", tra_cau_goc: "Critic",
};
const dangChayHam = {};
const svg = (id) => document.getElementById(id);
const hop = (g) => { const r = g.querySelector("rect"); return { x: +r.getAttribute("x"), y: +r.getAttribute("y"), w: +r.getAttribute("width"), h: +r.getAttribute("height") }; };

function archReset() {
  document.querySelectorAll("#arch .on, #arch .ok, #arch .tham-gia, #arch .nghi").forEach((e) => e.classList.remove("on", "ok", "tham-gia", "nghi"));
  $("#conns").innerHTML = "";
  if (typeof dangNghi !== "undefined") dangNghi.clear();
  Object.keys(dangChayHam).forEach((k) => delete dangChayHam[k]);
}
function archFlow(id, giu = 1600) {
  const p = svg(id);
  if (!p) return;
  p.classList.add("on");
  clearTimeout(p._hen);
  p._hen = setTimeout(() => p.classList.remove("on"), giu);
}
function archTrangThai(html, quay) {
  $("#arch-status").firstElementChild.className = "cross sm" + (quay ? " spin" : "");
  $("#arch-status").firstElementChild.style.setProperty("--c", quay ? "var(--accent)" : "var(--ok)");
  $("#arch-now").innerHTML = html;
}
function archBat(ev) {
  const a = svg("a-" + ev.agent), t = svg("t-" + ev.ham);
  a?.classList.remove("ok"); a?.classList.add("on");
  if (t) { t.classList.remove("ok"); t.classList.add("on"); }
  dangChayHam[ev.ham] = (dangChayHam[ev.ham] || 0) + 1;
  thamGia("a-" + ev.agent, "t-" + ev.ham, ...(KHO_CUA[ev.ham] || []).map((s) => "s-" + s));
  (KHO_CUA[ev.ham] || []).forEach((s) => svg("s-" + s)?.classList.add("on"));
  (DUONG_CUA[ev.ham] || []).forEach((d) => svg(d)?.classList.add("on"));
  if (ev.agent === "Advisor") archFlow("f-grp-adv");
  if (ev.agent === "Critic") archFlow("f-adv-crit");
  archTrangThai(`<b>${esc(ev.agent)}</b> ${ev.kieu === "nghi" ? "đang suy nghĩ…" : "đang thực thi"} <span class="mono">${esc(ev.ham)}(${esc(thamSo(ev.tham_so))})</span>`, true);
}
// Agent đang suy nghĩ (gọi LLM trong vòng ReAct): sáng khối agent + nhãn LLM + thanh LLM
const dangNghi = new Set();
function archNghi(agent, bat) {
  const a = svg("a-" + agent);
  if (bat) {
    dangNghi.add(agent);
    a?.classList.remove("ok"); a?.classList.add("on", "nghi");
    thamGia("a-" + agent, "s-llm");
    svg("s-llm")?.classList.add("on");
  } else {
    dangNghi.delete(agent);
    a?.classList.remove("nghi");
    if (!dangNghi.size && !Object.values(dangChayHam).some(Boolean)) svg("s-llm")?.classList.remove("on");
    if (!dangNghi.size) svg("s-llm")?.classList.remove("on");
  }
}

function hangReact(luot, ev) {
  const li = document.createElement("li");
  li.className = "step react";
  const noiDung = ev.giai_doan === "quan_sat"
    ? `<span class="tag qs">quan sát</span>${esc(ngan(ev.noi_dung || "", 160))}`
    : `<span class="tag">vòng ${esc(ev.vong)}</span>${ev.danh_gia ? `${esc(ngan(ev.danh_gia, 110))} · ` : ""}<i>${esc(ngan(ev.suy_nghi || "", 110))}</i> → <span class="mono">${esc(ev.hanh_dong)}</span>`;
  li.innerHTML = `<span class="ic"><span class="tick" style="background:var(--accent)"></span></span><span class="ag">${esc(ev.agent)}</span>
    <span class="what">${noiDung}</span><span class="t">${ev.giay != null ? ev.giay.toFixed(2) + "s" : ""}</span>`;
  luot.el.querySelector(".steps").appendChild(li);
}

function archTat(ev) {
  dangChayHam[ev.ham] = Math.max(0, (dangChayHam[ev.ham] || 1) - 1);
  if (dangChayHam[ev.ham]) return;
  const t = svg("t-" + ev.ham);
  if (t) { t.classList.remove("on"); t.classList.add("ok"); }
  const dangChay = Object.keys(dangChayHam).filter((h) => dangChayHam[h]);
  (KHO_CUA[ev.ham] || []).forEach((s) => {
    if (!dangChay.some((h) => (KHO_CUA[h] || []).includes(s))) svg("s-" + s)?.classList.remove("on");
  });
  (DUONG_CUA[ev.ham] || []).forEach((d) => {
    if (!dangChay.some((h) => (DUONG_CUA[h] || []).includes(d))) svg(d)?.classList.remove("on");
  });
  if (!dangChay.some((h) => AGENT_CUA[h] === ev.agent)) {
    const a = svg("a-" + ev.agent);
    a?.classList.remove("on"); a?.classList.add("ok");
  }
  const con = dangChay[0];
  if (con) archTrangThai(`<b>${esc(AGENT_CUA[con])}</b> đang thực thi <span class="mono">${esc(con)}()</span>`, true);
}

function veTraLoi(chu, dangViet) {
  const dong = esc(chu).split(/\n+/).map((d) => d.trim()).filter(Boolean);
  let html = "", trongDs = false;
  dong.forEach((d) => {
    d = d.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
         .replace(/\[([NGDR]\d*)\]/g, (_, m) => `<button type="button" class="cite c-${m[0]}" data-ma="${m}">${m}</button>`);
    if (/^[-*•]\s+/.test(d)) { if (!trongDs) { html += "<ul>"; trongDs = true; } html += `<li>${d.replace(/^[-*•]\s+/, "")}</li>`; }
    else { if (trongDs) { html += "</ul>"; trongDs = false; } html += `<p>${d}</p>`; }
  });
  if (trongDs) html += "</ul>";
  return html + (dangViet ? '<span class="caret"></span>' : "");
}

function timBangChung(goi, nguyCo, ma) {
  if (!goi) return null;
  if (ma === "R") return { ma, kieu: "Mô hình ML", nguyCo };
  const n = goi.nguong.find((x) => x.ma === ma);
  if (n) return { ma, kieu: "Ngưỡng", nguon: n.nguon, trang: n.trang, tim: n.trich_dan, tai_lieu: n.tai_lieu, van_ban: n.trich_dan,
    ly_do: `${n.xet_nghiem} = ${n.gia_tri} ${n.don_vi} nằm trong ngưỡng "${n.nguong}" → gợi ý ${n.goi_y}` };
  const g = goi.su_that.find((x) => x.ma === ma);
  if (g) return { ma, kieu: "Cạnh đồ thị", nguon: g.nguon, trang: g.trang, tim: g.trich_dan, tai_lieu: g.tai_lieu, van_ban: g.trich_dan, ly_do: g.ly_do, cau: g.cau };
  const d = goi.doan_van.find((x) => x.ma === ma);
  if (d) return { ma, kieu: "Đoạn văn RAG", nguon: d.nguon, trang: d.trang, url: d.url, tim: d.noi_dung, tai_lieu: d.tai_lieu, van_ban: d.noi_dung, diem: d.diem_rerank };
  return null;
}

function moBangChung(goi, nguyCo, ma) {
  const bc = timBangChung(goi, nguyCo, ma);
  if (!bc) return;
  if (ma === "R") { moTab("evidence"); return; }
  moNguon(bc);
}

async function gui(chu, hoSoForm = null) {
  if (dangChay) return;
  dangChay = true;
  $("#btn-send").disabled = true;
  const luot = taoLuot(chu);
  luotHienTai = luot;
  archReset();
  svg("a-UI").classList.add("on");
  archFlow("f-ui-sup");
  archTrangThai("<b>Supervisor</b> đang nhận câu hỏi…", true);
  lanChay = { cauHoi: chu, buoc: [], react: [], dieuPhoi: null, traLoi: "", giay: null };
  thamGia("a-UI");
  $("#amodal").hidden = true;
  let soBuoc = 0;
  try {
    const res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phien_id: phienId, tin_nhan: chu, ho_so_form: hoSoForm }) });
    const doc = res.body.getReader();
    const giai = new TextDecoder();
    let dem = "";
    for (;;) {
      const { value, done } = await doc.read();
      if (done) break;
      dem += giai.decode(value, { stream: true });
      let i;
      while ((i = dem.indexOf("\n")) >= 0) {
        const dong = dem.slice(0, i); dem = dem.slice(i + 1);
        if (dong.trim()) xuLy(luot, JSON.parse(dong), () => soBuoc++);
      }
    }
  } catch (loi) {
    xuLy(luot, { loai: "loi", thong_bao: String(loi) });
  }
  dangChay = false;
  $("#btn-send").disabled = false;
}

function xuLy(luot, ev, demBuoc) {
  const ans = luot.el.querySelector(".answer");
  switch (ev.loai) {
    case "buoc": {
      const khoa = ev.agent + ":" + ev.ham;
      if (!ev.xong) {
        demBuoc && demBuoc();
        luot.buoc[khoa] = { li: hangBuoc(luot, ev), rec: ghiBuoc(ev) };
        datNhan(luot, `${esc(ev.agent)} <b>${ev.kieu === "nghi" ? "đang suy nghĩ…" : "đang thực thi"}</b> <span class="mono">${esc(ev.ham)}(${esc(thamSo(ev.tham_so))})</span>`);
        archBat(ev);
      } else if (luot.buoc[khoa]) {
        const { li, rec } = luot.buoc[khoa];
        li.querySelector(".ic").innerHTML = '<span class="tick"></span>';
        li.querySelector(".kq").innerHTML = ev.ket_qua ? ` → ${esc(ev.ket_qua)}` : "";
        li.querySelector(".t").textContent = `${ev.giay.toFixed(2)}s`;
        rec.ket_qua = ev.ket_qua || "";
        rec.giay = ev.giay;
        archTat(ev);
        delete luot.buoc[khoa];
      }
      break;
    }
    case "react": {
      if (ev.giai_doan === "suy_nghi" && !ev.xong) {
        archNghi(ev.agent, true);
        if (ev.agent === "Advisor") archFlow("f-grp-adv");
        if (ev.agent === "Critic") archFlow("f-adv-crit");
        archTrangThai(`<b>${esc(ev.agent)}</b> · vòng ${esc(ev.vong)} · <b>đang suy nghĩ…</b> (đánh giá quan sát, chọn hành động)`, true);
        datNhan(luot, `${esc(ev.agent)} · vòng ${esc(ev.vong)} <b>đang suy nghĩ…</b>`);
        break;
      }
      if (ev.giai_doan === "suy_nghi") {
        archNghi(ev.agent, false);
        lanChay.react.push(ev);
        hangReact(luot, ev);
        archTrangThai(`<b>${esc(ev.agent)}</b> · vòng ${esc(ev.vong)} · ${esc(ngan(ev.suy_nghi || ev.danh_gia || "", 90))} → <span class="mono">${esc(ev.hanh_dong)}(${esc(thamSo(ev.tham_so))})</span>`, true);
        if (ev.hanh_dong === "ket_thuc" || ev.hanh_dong === "giao_viec" || ev.hanh_dong === "tu_choi") {
          const a = svg("a-" + ev.agent);
          if (!Object.keys(dangChayHam).some((h) => dangChayHam[h] && AGENT_CUA[h] === ev.agent)) { a?.classList.remove("on"); a?.classList.add("ok"); }
        }
        break;
      }
      lanChay.react.push(ev);
      hangReact(luot, ev);
      break;
    }
    case "tra_ve":
      archFlow("f-crit-adv", 2600);
      archTrangThai(`<b>Critic</b> trả bài về <b>Advisor</b>: <span class="mono">${esc(ngan((ev.gop_y || []).join("; "), 120))}</span>`, true);
      break;
    case "dieu_phoi":
      hangBuoc(luot, ev, true);
      lanChay.dieuPhoi = ev;
      svg("a-UI").classList.remove("on");
      archFlow("f-sup-grp", 2200);
      archTrangThai(`<b>Supervisor</b> giao việc cho <b>${esc(ev.toi)}</b> · loại câu hỏi <span class="mono">${esc(ev.loai_cau_hoi)}</span>`, true);
      datNhan(luot, `Supervisor <b>giao việc cho</b> ${esc(ev.toi)}`);
      break;
    case "goi":
      luot.goi = ev.goi; luot.nguyCo = ev.nguy_co; goiCuoi = ev.goi;
      veBangChung(ev.goi, ev.nguy_co, null);
      break;
    case "do_thi":
      doThiCuoi = ev;
      cheDo("answer");
      dungDoThiTraLoi(ev, null);
      break;
    case "viet_lai":
      luot.chu = "";
      ans.innerHTML = `<p class="warn-line" style="margin:0 0 8px">Advisor đang viết lại theo kết quả kiểm tra…</p>`;
      break;
    case "chu":
      luot.chu += ev.chu;
      ans.innerHTML = veTraLoi(luot.chu, true);
      cuonXuong();
      break;
    case "xong": {
      const giay = ((performance.now() - luot.batDau) / 1000).toFixed(1);
      luot.el.querySelector(".activity").classList.add("act-done");
      const sb = luot.el.querySelectorAll(".steps li").length;
      datNhan(luot, `<b style="color:var(--ok)">Hoàn tất</b> · ${sb} bước · ${giay}s`);
      luot.el.querySelector(".act-now .cross").outerHTML = '<span class="tick"></span>';
      const s = luot.el.querySelector(".steps"); s.hidden = true;
      const tog = luot.el.querySelector(".act-toggle"); tog.textContent = "Xem các bước"; tog.setAttribute("aria-expanded", "false");
      ans.innerHTML = veTraLoi(ev.tra_loi, false);
      const daTrich = new Set([...ev.tra_loi.matchAll(/\[([NGDR]\d*)\]/g)].map((m) => m[1]));
      luot.daTrich = daTrich;
      ans.querySelectorAll(".cite").forEach((c) => (c.onclick = () => moBangChung(luot.goi, luot.nguyCo, c.dataset.ma)));
      // danh sách nguồn đã trích
      const card = luot.el.querySelector(".bot-card");
      if (luot.goi && daTrich.size) {
        const src = document.createElement("div");
        src.className = "sources";
        src.innerHTML = `<span class="lbl">Nguồn</span>` + [...daTrich].sort().map((m) => {
          const bc = timBangChung(luot.goi, luot.nguyCo, m);
          if (!bc) return "";
          const tl = m === "R" ? "Mạng nơ-ron MLP" : (!bc.trang ? `${(bc.tai_lieu || "").split(":")[0]} · bài web` : `${bc.tai_lieu?.startsWith("QĐ") ? "Bộ Y tế 5481" : "ADA 2026 " + (bc.nguon || "").slice(-3).toUpperCase()} · tr.${bc.trang}`);
          return `<button class="src" type="button" data-ma="${m}"><b>${m}</b>${esc(tl)}</button>`;
        }).join("");
        src.querySelectorAll(".src").forEach((b) => (b.onclick = () => moBangChung(luot.goi, luot.nguyCo, b.dataset.ma)));
        card.appendChild(src);
      }
      (ev.canh_bao || []).forEach((c) => card.insertAdjacentHTML("beforeend", `<div class="warn-line">${esc(c)}</div>`));
      if (ev.loai_cau_hoi !== "ngoai_pham_vi") card.insertAdjacentHTML("beforeend", `<div class="note">Thông tin tham khảo từ hướng dẫn chuyên môn, không thay thế chẩn đoán của bác sĩ.</div>`);
      document.querySelectorAll("#arch .agent.on").forEach((n) => n.classList.replace("on", "ok"));
      document.querySelectorAll("#arch .link.on, #arch .store.on, #arch .tool.on").forEach((n) => n.classList.remove("on"));
      document.querySelectorAll("#arch .nghi").forEach((n) => n.classList.remove("nghi"));
      dangNghi.clear();
      svg("a-UI").classList.add("ok");
      archFlow("f-crit-ui", 2600);
      lanChay.giay = giay;
      lanChay.traLoi = ev.tra_loi;
      archTrangThai(`<b style="color:var(--ok)">Hoàn tất</b> · ${sb} bước · ${giay}s · ${ev.loi_con_lai?.length ? "Critic còn lỗi" : "Critic: đạt"}<span class="arch-hint">Bấm vào ô viền xanh lá để xem nó đã làm gì</span>`, false);
      if (luot.goi) veBangChung(luot.goi, luot.nguyCo, daTrich);
      if (doThiCuoi) setTimeout(() => lamNoiDuongDung(daTrich), 2300);
      cuonXuong();
      break;
    }
    case "loi":
      luot.el.querySelector(".act-now .cross")?.classList.remove("spin");
      datNhan(luot, `<b style="color:var(--bad)">Lỗi</b>`);
      archTrangThai(`<b style="color:var(--bad)">Lỗi</b> · ${esc(ev.thong_bao)}`, false);
      $("#conns").innerHTML = "";
      ans.innerHTML = `<p class="warn-line">Không xử lý được câu hỏi: ${esc(ev.thong_bao)}. Kiểm tra Neo4j và kết nối mạng rồi thử lại.</p>`;
      break;
  }
}

// ---------- Tab Nguồn & bằng chứng ----------
function veBangChung(goi, nguyCo, daTrich) {
  const dung = (m) => (daTrich && daTrich.has(m) ? " used" : "");
  const nhom = [];
  if (nguyCo && nguyCo.trang_thai === "ok") {
    nhom.push(`<div><h4>Mô hình ML <span class="cite c-R">R</span></h4><div class="ev-list"><div class="ev-card${dung("R")}"><span class="code">R</span>
      <div class="txt">Nhóm nguy cơ <b>${esc(nguyCo.nhom)}</b>: trong dữ liệu kiểm tra, ${nguyCo.ty_le_mac_that_cua_nhom}% người thuộc nhóm này mắc tiểu đường.</div>
      <div class="meta">${dung("R") ? '<span class="used-tag">đã trích</span>' : ""}${nguyCo.yeu_to.slice(0, 5).map((y) => `${esc(y.ten)} ${y.anh_huong} ×${y.gap_lan}`).join(" · ")}</div></div></div></div>`);
  }
  const nhan = (ma) => (dung(ma) ? '<span class="used-tag">đã trích</span>' : "");
  const the = (ma, txt, meta, extra = "") => `<button type="button" class="ev-card${dung(ma)}" data-ma="${ma}"><span class="code">${ma}</span><div class="txt">${txt}</div><div class="meta">${nhan(ma)}${meta}${extra}</div></button>`;
  const tl = (x) => !x.trang ? `${esc((x.tai_lieu || "").split(":")[0])} · bài web` : `${esc(x.tai_lieu?.startsWith("QĐ") ? "QĐ 5481/QĐ-BYT" : x.tai_lieu?.replace("ADA Standards of Care in Diabetes 2026, ", "ADA 2026 "))} · tr.${x.trang}`;
  if (goi.nguong.length) nhom.push(`<div><h4>Đối chiếu ngưỡng (link_DB)</h4><div class="ev-list">${goi.nguong.map((n) =>
    the(n.ma, `${esc(n.xet_nghiem)} = <b>${n.gia_tri}</b> ${esc(n.don_vi)} → ngưỡng “${esc(n.nguong)}” → gợi ý <b>${esc(n.goi_y)}</b>`, tl(n))).join("")}</div></div>`);
  if (goi.su_that.length) nhom.push(`<div><h4>Cạnh đồ thị tri thức</h4><div class="ev-list">${goi.su_that.map((g) =>
    the(g.ma, esc(g.cau), tl(g))).join("")}</div></div>`);
  if (goi.doan_van.length) nhom.push(`<div><h4>Đoạn văn RAG (vector → rerank)</h4><div class="ev-list">${goi.doan_van.map((d) =>
    the(d.ma, `<span class="clip">${esc(d.noi_dung)}</span>`, tl(d), ` · rerank ${(d.diem_rerank ?? 0).toFixed(2)} <span class="bar"><i style="width:${Math.round((d.diem_rerank ?? 0) * 100)}%"></i></span>`)).join("")}</div></div>`);
  $("#evidence").innerHTML = nhom.join("") || `<div class="empty">Câu hỏi này không cần tra cứu bằng chứng.</div>`;
  $("#ev-count").textContent = goi.nguong.length + goi.su_that.length + goi.doan_van.length + (nguyCo?.trang_thai === "ok" ? 1 : 0);
  $("#evidence").querySelectorAll(".ev-card[data-ma]").forEach((b) => (b.onclick = () => moBangChung(goi, nguyCo, b.dataset.ma)));
}

// ---------- Xem nguồn: trang PDF có tô vàng + văn bản đối chiếu ----------
let nguonDangXem = null;
async function moNguon(bc) {
  if (!bc || !bc.nguon) return;
  nguonDangXem = { ...bc, trangGoc: bc.trang };
  $("#viewer").hidden = false;
  if (!$("#v-img")) $("#v-pagebox").innerHTML = '<div class="loading" id="v-loading"><span class="cross spin"></span>Đang mở trang PDF…</div><img id="v-img" alt="Trang PDF nguồn">';
  $("#v-code").textContent = bc.ma || "•";
  $("#v-title").textContent = bc.tai_lieu || bc.nguon;
  const laWeb = !bc.trang && bc.url;
  $("#v-pdf").textContent = laWeb ? "Mở bài gốc" : "Mở PDF gốc";
  $("#v-img").hidden = laWeb;
  $("#v-prev").hidden = laWeb; $("#v-next").hidden = laWeb; $("#v-page").hidden = laWeb;
  $("#v-side").innerHTML = `
    <span class="lbl">${esc(bc.kieu || "Bằng chứng")}</span>
    ${bc.cau ? `<div><b>${esc(bc.cau)}</b></div>` : ""}
    <dl class="kv"><dt>Tài liệu</dt><dd>${esc(bc.tai_lieu)}</dd>${laWeb ? `<dt>Nguồn</dt><dd>bài web</dd>` : `<dt>Trang</dt><dd>${bc.trang}</dd>`}
      ${bc.diem != null ? `<dt>Điểm rerank</dt><dd>${Number(bc.diem).toFixed(3)}</dd>` : ""}</dl>
    ${bc.ly_do ? `<div><span class="lbl">Diễn giải</span><div>${esc(bc.ly_do)}</div></div>` : ""}
    <div><span class="lbl">${bc.kieu === "Đoạn văn RAG" ? "Đoạn văn đã truy xuất" : "Câu gốc trích từ tài liệu"}</span><blockquote>${esc(bc.van_ban)}</blockquote></div>
    <div class="match" id="v-match">Đang dò vị trí trên trang…</div>`;
  if (laWeb) {
    $("#v-pdf").href = bc.url;
    $("#v-loading").hidden = true;
    $("#v-pagebox").innerHTML = `<div style="max-width:720px;background:#fff;padding:22px;border-radius:4px;line-height:1.7"><div class="mono" style="color:var(--muted);margin-bottom:8px">${esc(bc.url)}</div>${esc(bc.van_ban)}</div>`;
    const m = $("#v-match"); if (m) { m.className = "match ok"; m.textContent = "Nguồn web: đoạn văn trên được trích từ bài viết gốc. Bấm \"Mở bài gốc\" để đối chiếu."; }
    $("#v-close").focus();
    return;
  }
  await veTrang(bc.trang);
  $("#v-close").focus();
}
async function veTrang(trang) {
  const bc = nguonDangXem;
  bc.trang = trang;
  $("#v-page").textContent = `tr. ${trang}`;
  $("#v-pdf").href = `/api/nguon/pdf/${bc.nguon}#page=${trang}`;
  $("#v-loading").hidden = false;
  const tim = trang === bc.trangGoc ? (bc.tim || "") : "";
  const res = await fetch(`/api/nguon/trang?nguon=${encodeURIComponent(bc.nguon)}&trang=${trang}&tim=${encodeURIComponent(tim.slice(0, 600))}`);
  if (!res.ok) { $("#v-loading").hidden = true; return; }
  const khop = Number(res.headers.get("X-So-Khop") || 0);
  bc.soTrang = Number(res.headers.get("X-So-Trang") || 999);
  const anh = URL.createObjectURL(await res.blob());
  const img = $("#v-img");
  if (img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
  img.src = anh;
  $("#v-loading").hidden = true;
  $("#v-prev").disabled = trang <= 1;
  $("#v-next").disabled = trang >= bc.soTrang;
  const m = $("#v-match");
  if (m && trang === bc.trangGoc) {
    m.className = "match " + (khop ? "ok" : "no");
    m.textContent = khop ? `Đã tô vàng ${khop} vị trí khớp với bằng chứng trên trang ${trang}.` : `Không dò được vị trí chính xác trên ảnh trang (PDF tách chữ khác). Đối chiếu bằng văn bản ở trên.`;
  }
  $("#v-pagebox").scrollTop = 0;
}
$("#v-prev").onclick = () => nguonDangXem && veTrang(nguonDangXem.trang - 1);
$("#v-next").onclick = () => nguonDangXem && veTrang(nguonDangXem.trang + 1);
$("#v-close").onclick = () => ($("#viewer").hidden = true);
$("#viewer").addEventListener("click", (ev) => { if (ev.target.id === "viewer") $("#viewer").hidden = true; });
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") $("#viewer").hidden = true; });

// ---------- Khởi động ----------
(async function batDau() {
  chao();
  try {
    const tq = await fetch("/api/kg/tong_quan").then((x) => x.json());
    const tong = tq.nut.reduce((a, b) => a + b.so, 0);
    const chunk = tq.nut.find((n) => n.loai === "Chunk")?.so || 0;
    $("#kg-stat").textContent = `${tong - chunk} nút tri thức · ${chunk} đoạn văn`;
  } catch { $("#kg-stat").textContent = "Chưa kết nối được Neo4j"; }
  try {
    benhNhanMau = await fetch("/api/benh_nhan_mau").then((x) => x.json());
    $("#f-ma").innerHTML += benhNhanMau.map((b) => `<option value="${esc(b.ma_ho_so)}">${esc(b.ma_ho_so)} · ${esc(b.gioi_tinh)}, ${Math.round(b.tuoi)} tuổi, HbA1c ${b.hba1c}</option>`).join("");
  } catch {}
  cheDo("explore");
  await moRong("type2_diabetes");
  cyE.getElementById("type2_diabetes").select();
})();
