/* TerraWatch AI frontend. All API strings are HTML-escaped before they
   reach innerHTML (history labels are user-supplied and stored). */
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ICON_ALERT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/></svg>';
let regions = [], current = null, markers = [];
/* Motion system (animation-reel techniques, vanilla — see docs/TASTE.md).
   GSAP-style stagger/spring, Lenis-style smooth panels (CSS), Vanta-style
   contour parallax, React Bits counters/micro-interactions, scroll reveals,
   subtle 3D stage tilt. No CDN libs: CSP stays default-src 'self'. */
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)");
const FINE_POINTER = matchMedia("(hover: hover) and (pointer: fine)");
const motionOK = () => !REDUCED.matches;
function animateCounter(el) {
  const target = Number(el.dataset.count), suffix = el.dataset.suffix || "";
  const decimals = Number(el.dataset.decimals || 0);
  const fmtN = v => v.toLocaleString("en-IN",
    {minimumFractionDigits: decimals, maximumFractionDigits: decimals}) + suffix;
  if (!motionOK() || !isFinite(target)) { el.textContent = fmtN(target); return; }
  const t0 = performance.now(), dur = 750;
  (function tick(t) {
    const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 3);
    el.textContent = fmtN(target * eased);
    if (p < 1) requestAnimationFrame(tick);
  })(t0);
}
const revealObserver = ("IntersectionObserver" in window && motionOK())
  ? new IntersectionObserver(entries => entries.forEach(en => {
      if (en.isIntersecting) { en.target.classList.add("revealed");
        revealObserver.unobserve(en.target); }
    }), {root: document.getElementById("results"), threshold: 0.08})
  : null;
function armReveals(scope) {
  scope.querySelectorAll(".alert, tr.hot").forEach((el, i) => {
    el.style.setProperty("--i", i % 8);
    if (revealObserver) { el.classList.add("reveal"); revealObserver.observe(el); }
  });
}
if (typeof L === "undefined") {
  document.getElementById("status").textContent =
    "Map library failed to load — check your connection and refresh.";
  throw new Error("Leaflet failed to load");
}

const map = L.map("map", {zoomControl: false}).setView([12.4244, 75.7382], 11);
L.control.zoom({position: "bottomright"}).addTo(map);
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
  {attribution: "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics", maxZoom: 18}).addTo(map);
setInterval(() => { $("clock").textContent = "IST " + new Date().toLocaleTimeString(
  "en-IN", {timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", second: "2-digit"}); }, 1000);

async function init() {
  const d = await (await fetch("/api/regions")).json(); regions = d.regions;
  $("regions").innerHTML = regions.map((r, i) =>
    `<button class="region" style="--i:${i}" data-id="${esc(r.id)}"><span class="idx">${String(i + 1).padStart(2, "0")}</span>` +
    `<span><b>${esc(r.name)}</b><span>${esc(r.country)} · ${esc(r.forest)} · patch ${r.patch_area_ha.toLocaleString("en-IN")} ha</span></span></button>`).join("");
  document.querySelectorAll(".region").forEach(b => b.onclick = () => selectRegion(b.dataset.id));
  for (const y of d.sample_years) { $("beforeYear").add(new Option(y, y)); $("afterYear").add(new Option(y, y)); }
  $("beforeYear").value = 2018; $("afterYear").value = 2026;
  selectRegion("western-ghats"); loadHistory(); runSample();
}
function selectRegion(id) {
  current = regions.find(r => r.id === id);
  document.querySelectorAll(".region").forEach(b => b.classList.toggle("active", b.dataset.id === id));
  $("patchArea").value = current.patch_area_ha;
  map.flyTo([current.lat, current.lon], current.zoom, {duration: 1.2});
  $("status").textContent = current.note;
}
$("scrub").oninput = e => { $("afterYear").value = e.target.value; $("scrubLabel").textContent = e.target.value; };
$("afterYear").onchange = e => { $("scrub").value = e.target.value; $("scrubLabel").textContent = e.target.value; };
$("sensitivity").oninput = e => $("sensLabel").textContent = Number(e.target.value).toFixed(2);
$("slider").oninput = e => { const v = e.target.value;
  $("afterWrap").style.clipPath = `inset(0 0 0 ${v}%)`; $("divider").style.left = v + "%"; };
$("overlayToggle").onchange = e => $("overlayImg").style.display = e.target.checked ? "block" : "none";
$("methodBtn").onclick = () => $("drawer").classList.add("open");
$("closeDrawer").onclick = () => $("drawer").classList.remove("open");
document.addEventListener("keydown", e => { if (e.key === "Escape") $("drawer").classList.remove("open"); });

async function apiError(r) {
  try {
    const d = (await r.json()).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map(x => x.msg || "invalid input").join("; ");
  } catch (e) { /* fall through */ }
  return "request failed (" + r.status + ")";
}
async function busy(fn) {
  $("viewer").classList.add("scanning");
  $("runSample").disabled = true; $("runUpload").disabled = true;
  $("status").textContent = "Scanning vegetation indices…";
  const t = Date.now();
  try {
    const r = await fn();
    const wait = Math.max(0, 950 - (Date.now() - t));
    await new Promise(s => setTimeout(s, wait));
    render(r);
  } catch (e) { $("status").textContent = "Error: " + e.message; }
  finally {
    $("viewer").classList.remove("scanning");
    $("runSample").disabled = false; $("runUpload").disabled = false;
  }
}
async function runSample() { busy(async () => {
  const r = await fetch("/api/analyze/sample", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({region_id: current.id, before_year: +$("beforeYear").value,
      after_year: +$("afterYear").value, sensitivity: +$("sensitivity").value})});
  if (!r.ok) throw new Error(await apiError(r));
  return r.json();
}); }
$("runSample").onclick = runSample;
$("runUpload").onclick = () => busy(async () => {
  if (!$("beforeFile").files[0] || !$("afterFile").files[0])
    throw new Error("Choose both before and after images first.");
  const fd = new FormData();
  fd.append("before", $("beforeFile").files[0]); fd.append("after", $("afterFile").files[0]);
  fd.append("region_id", current.id); fd.append("patch_area_ha", $("patchArea").value);
  fd.append("sensitivity", $("sensitivity").value);
  fd.append("before_label", "Uploaded before"); fd.append("after_label", "Uploaded after");
  const r = await fetch("/api/analyze/upload", {method: "POST", body: fd});
  if (!r.ok) throw new Error(await apiError(r));
  return r.json();
});

const fmt = n => Number(n).toLocaleString("en-IN", {maximumFractionDigits: 1});
function render(r) {
  $("beforeImg").src = r.images.before; $("afterImg").src = r.images.after;
  $("overlayImg").src = r.images.overlay;
  $("beforeTag").textContent = r.before_label; $("afterTag").textContent = r.after_label;
  $("stageTitle").textContent = (r.region ? r.region.name : "Uploaded pair") +
    " · " + r.before_label + " → " + r.after_label;
  $("provenance").innerHTML =
    `<b class="${r.source === "synthetic_sample" ? "amber" : "gain"}">` +
    `${r.source === "synthetic_sample" ? "SYNTHETIC SAMPLE" : "USER UPLOAD"}</b> · ` +
    `${esc(r.data_provenance)} Runtime ${r.runtime_ms} ms.`;
  const counter = (v, suffix, decimals) =>
    `data-count="${Number(v)}" data-suffix="${suffix}" data-decimals="${decimals}"`;
  $("metrics").innerHTML = [
    ["Forest lost", `<b class="loss" ${counter(r.loss_ha, " ha", 1)}>0 ha</b>`],
    ["Forest gained", `<b class="gain" ${counter(r.gain_ha, " ha", 1)}>0 ha</b>`],
    ["Vegetation", `<b>${esc(r.vegetation_before_pct + "% → " + r.vegetation_after_pct + "%")}</b>`],
    ["Loss of original forest", `<b class="loss" ${counter(r.loss_pct_of_original_forest, "%", 2)}>0%</b>`],
    ["Carbon estimate", `<b class="amber" ${counter(r.carbon_estimate_tco2e, " tCO₂e", 1)}>0 tCO₂e</b>`],
    ["Carbon band", `<b class="amber">${esc(fmt(r.carbon_range_tco2e[0]) + "–" + fmt(r.carbon_range_tco2e[1]))}</b>`],
    ["Mean ExG", `<b>${esc(r.mean_exg_before + " → " + r.mean_exg_after)}</b>`],
    ["Hotspots", `<b class="loss" ${counter(r.hotspots.length, "", 0)}>0</b>`],
  ].map((m, i) => `<div class="metric" style="--i:${i}">${m[1]}<span>${esc(m[0])}</span></div>`).join("");
  document.querySelectorAll("#metrics b[data-count]").forEach(animateCounter);
  const alerts = [];
  r.hotspots.filter(h => h.severity >= 50).slice(0, 3).forEach(h =>
    alerts.push(`<div class="alert">${ICON_ALERT}<div><b>${esc(h.severity_label.toUpperCase())}</b> ` +
      `hotspot #${h.rank}: ${fmt(h.area_ha)} ha, severity ${h.severity}/100.</div></div>`));
  r.quality_flags.forEach(f =>
    alerts.push(`<div class="alert warn">${ICON_ALERT}<div>${esc(f.message)}</div></div>`));
  $("alerts").innerHTML = alerts.length ? alerts.join("")
    : '<p class="small muted">No high-severity hotspots or quality warnings.</p>';
  $("hotspots").innerHTML = r.hotspots.length ? r.hotspots.slice(0, 12).map(h =>
    `<tr class="hot" data-x="${h.centroid.x}" data-y="${h.centroid.y}"><td>#${h.rank}</td>` +
    `<td>${fmt(h.area_ha)} ha</td>` +
    `<td class="sev ${h.severity >= 50 ? "loss" : "amber"}">${h.severity} ${esc(h.severity_label)}</td>` +
    `<td>${h.mean_index_delta}</td></tr>`).join("")
    : '<tr><td colspan="4">No loss hotspots above minimum size.</td></tr>';
  armReveals($("results"));
  markers.forEach(m => map.removeLayer(m)); markers = [];
  if (r.region) {
    const sideKm = Math.sqrt(r.assumptions.patch_area_ha / 100);
    const dLat = sideKm / 111.32,
          dLon = sideKm / (111.32 * Math.max(.2, Math.cos(r.region.lat * Math.PI / 180)));
    r.hotspots.slice(0, 12).forEach(h => {
      const lat = r.region.lat + (0.5 - h.centroid.y) * dLat,
            lon = r.region.lon + (h.centroid.x - 0.5) * dLon;
      const m = L.circleMarker([lat, lon], {radius: 6 + h.severity / 9, color: "#e63b2e",
          weight: 2, fillColor: "#f5a623", fillOpacity: .75})
        .addTo(map).bindPopup(`<b>Hotspot #${h.rank}</b><br>${fmt(h.area_ha)} ha · severity ` +
          `${h.severity} (${esc(h.severity_label)})<br>` +
          `<small>Approximate location around region centre.</small>`);
      markers.push(m); h._lat = lat; h._lon = lon;
    });
    document.querySelectorAll("tr.hot").forEach((tr, i) =>
      tr.onclick = () => { const h = r.hotspots[i]; if (h._lat) map.flyTo([h._lat, h._lon], 13); });
  }
  $("expGeo").href = `/api/export/${r.analysis_id}.geojson`;
  $("expCsv").href = `/api/export/${r.analysis_id}.csv`;
  $("expJson").href = `/api/export/${r.analysis_id}.json`;
  $("status").textContent = `Done — ${fmt(r.loss_ha)} ha loss flagged across ${r.hotspots.length} hotspots.`;
  loadHistory();
}
async function loadHistory() {
  try {
    const d = await (await fetch("/api/history?limit=6")).json();
    $("history").innerHTML = d.analyses.length ? d.analyses.map(a =>
      `${esc(a.region_name || "Upload")} ${esc(a.before_label)}→${esc(a.after_label)}: ` +
      `<b class="loss">${fmt(a.loss_ha)} ha</b> ` +
      `<span class="muted">(${a.source === "synthetic_sample" ? "synthetic" : "upload"})</span>`
    ).join("<br>") : "—";
  } catch (e) { $("history").textContent = "History unavailable."; }
}
/* Vanta-style contour parallax + subtle 3D stage tilt (transform only,
   rAF-throttled; off for reduced-motion, touch and small screens). */
(function pointerMotion() {
  const topo = document.querySelector(".topo"), stage = $("stage");
  setTimeout(() => stage.classList.add("tilt-ready"), 650);
  let raf = null, nx = 0, ny = 0;
  const enabled = () => motionOK() && FINE_POINTER.matches && innerWidth > 1240;
  function apply() {
    raf = null;
    topo.style.transform =
      `translate3d(${(-nx * 14).toFixed(1)}px, ${(-ny * 10).toFixed(1)}px, 0) scale(1.02)`;
    stage.style.setProperty("--tilt-y", (nx * 2).toFixed(2) + "deg");
    stage.style.setProperty("--tilt-x", (-ny * 2).toFixed(2) + "deg");
  }
  addEventListener("pointermove", e => {
    if (!enabled()) return;
    nx = e.clientX / innerWidth - 0.5; ny = e.clientY / innerHeight - 0.5;
    if (!raf) raf = requestAnimationFrame(apply);
  }, {passive: true});
  document.documentElement.addEventListener("pointerleave", () => {
    nx = 0; ny = 0; if (!raf) raf = requestAnimationFrame(apply);
  });
})();
init();
