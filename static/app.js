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
    `<button class="region" style="--i:${i}" data-id="${esc(r.id)}" title="${esc(r.name)} — ${esc(r.forest)}">` +
    `<span class="idx">${String(i + 1).padStart(2, "0")} · ${esc(r.country)}</span>` +
    `<b>${esc(r.name.split("—")[0].trim())}</b>` +
    `<span class="meta">${esc(r.forest.split("/")[0].trim())} · ${r.patch_area_ha.toLocaleString("en-IN")} ha</span></button>`).join("");
  document.querySelectorAll(".region").forEach(b => b.onclick = () => selectRegion(b.dataset.id));
  for (const y of d.sample_years) { $("beforeYear").add(new Option(y, y)); $("afterYear").add(new Option(y, y)); }
  $("beforeYear").value = 2018; $("afterYear").value = 2026;
  selectRegion("western-ghats"); loadHistory(); runSample();
}
function selectRegion(id) {
  current = regions.find(r => r.id === id);
  document.querySelectorAll(".region").forEach(b => b.classList.toggle("active", b.dataset.id === id));
  $("patchArea").value = current.patch_area_ha;
  $("mapBadgeText").textContent =
    `Real satellite imagery · Esri World Imagery · ${current.name} · ${current.lat.toFixed(3)}°, ${current.lon.toFixed(3)}°`;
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
function togglePanels(force) {
  const hidden = force !== undefined ? force : !document.body.classList.contains("panels-hidden");
  document.body.classList.toggle("panels-hidden", hidden);
  $("panelToggle").setAttribute("aria-pressed", String(hidden));
  $("panelToggleLabel").textContent = hidden ? "Show panels" : "Full map";
  setTimeout(() => map.invalidateSize(), 380);
}
$("panelToggle").onclick = () => togglePanels();
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { $("drawer").classList.remove("open"); return; }
  const t = e.target;
  if (e.metaKey || e.ctrlKey || e.altKey || t.isContentEditable ||
      /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === "r" && !$("runSample").disabled) runSample();
  else if (k === "h") togglePanels();
  else if (k === "m") $("drawer").classList.toggle("open");
  else if (/^[1-6]$/.test(k) && regions[+k - 1]) selectRegion(regions[+k - 1].id);
});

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
  document.body.classList.add("scanning-map", "analysing");
  $("metrics").setAttribute("aria-busy", "true");
  $("runSample").disabled = true; $("runUpload").disabled = true;
  $("runSample").classList.add("loading");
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
    document.body.classList.remove("scanning-map", "analysing");
    $("metrics").setAttribute("aria-busy", "false");
    $("runSample").disabled = false; $("runUpload").disabled = false;
    $("runSample").classList.remove("loading");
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
/* Display-only texture grade: multi-scale value noise + grain + deep-forest
   colour grade so synthetic patches read as canopy, not flat cartoon green.
   Deterministic (seeded) so before/after share the same terrain shading.
   The analysis itself ran server-side on the raw pixels — stated in the UI. */
function seededNoise(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
function noiseGrid(rand, cells) {
  const g = new Float32Array((cells + 1) * (cells + 1));
  for (let i = 0; i < g.length; i++) g[i] = rand();
  return (x, y) => {
    const gx = x * cells, gy = y * cells;
    const x0 = Math.floor(gx), y0 = Math.floor(gy);
    const fx = gx - x0, fy = gy - y0;
    const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
    const at = (i, j) => g[j * (cells + 1) + i];
    return at(x0, y0) * (1 - sx) * (1 - sy) + at(x0 + 1, y0) * sx * (1 - sy) +
           at(x0, y0 + 1) * (1 - sx) * sy + at(x0 + 1, y0 + 1) * sx * sy;
  };
}
function textureGrade(src, seed) {
  return new Promise(resolve => {
    const img = new Image();
    img.onload = () => {
      try {
        const w = img.naturalWidth, h = img.naturalHeight;
        const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
        const ctx = cv.getContext("2d"); ctx.drawImage(img, 0, 0);
        const data = ctx.getImageData(0, 0, w, h), px = data.data;
        const rand = seededNoise(seed);
        const coarse = noiseGrid(rand, 9), mid = noiseGrid(rand, 34), fine = noiseGrid(rand, 110);
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
          const i = (y * w + x) * 4, u = x / w, v = y / h;
          const shade = 0.60 + coarse(u, v) * 0.42 + mid(u, v) * 0.26 + fine(u, v) * 0.16;
          const grain = (rand() - 0.5) * 17;
          let r = px[i], g = px[i + 1], b = px[i + 2];
          if (g > r && g >= b) { r *= 0.48; g *= 0.62; b *= 0.54; }   // deepen canopy
          else if (r > g) { r *= 0.90; g *= 0.76; b *= 0.62; }        // warm bare earth
          else { r *= 0.55; g *= 0.72; b *= 0.74; }                  // river -> dark teal
          px[i]     = Math.max(0, Math.min(255, r * shade + grain));
          px[i + 1] = Math.max(0, Math.min(255, g * shade + grain));
          px[i + 2] = Math.max(0, Math.min(255, b * shade + grain * 0.7));
        }
        ctx.putImageData(data, 0, 0);
        resolve(cv.toDataURL("image/png"));
      } catch (e) { resolve(src); }
    };
    img.onerror = () => resolve(src);
    img.src = src;
  });
}
async function render(r) {
  $("overlayImg").src = r.images.overlay;
  $("syntheticTag").style.display = r.source === "synthetic_sample" ? "block" : "none";
  const seed = r.region ? r.region.lat * 1000 + r.region.lon : 42;
  const [before, after] = await Promise.all([
    textureGrade(r.images.before, seed), textureGrade(r.images.after, seed)]);
  $("beforeImg").src = before; $("afterImg").src = after;
  $("stripLoss").textContent = fmt(r.loss_ha) + " ha";
  $("stripHotspots").textContent = r.hotspots.length;
  $("stripCarbon").textContent = (r.carbon_estimate_tco2e >= 10000
    ? (r.carbon_estimate_tco2e / 1000).toLocaleString("en-IN", {maximumFractionDigits: 1}) + "k tCO₂e"
    : fmt(r.carbon_estimate_tco2e) + " tCO₂e");
  $("stripVeg").textContent = r.vegetation_before_pct + "% → " + r.vegetation_after_pct + "%";
  $("beforeTag").textContent = r.before_label; $("afterTag").textContent = r.after_label;
  $("stageTitle").textContent = (r.region ? r.region.name.split("—")[0].trim() : "Uploaded pair") +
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
    : '<div class="empty-state"><b>All clear</b><span>No high-severity hotspots or quality warnings in this run.</span></div>';
  $("hotspots").innerHTML = r.hotspots.length ? r.hotspots.slice(0, 12).map(h =>
    `<tr class="hot" tabindex="0" role="button" aria-label="Fly to hotspot ${h.rank}" data-x="${h.centroid.x}" data-y="${h.centroid.y}"><td>#${h.rank}</td>` +
    `<td>${fmt(h.area_ha)} ha</td>` +
    `<td class="sev ${h.severity >= 50 ? "loss" : "amber"}">${h.severity} ${esc(h.severity_label)}</td>` +
    `<td>${h.mean_index_delta}</td></tr>`).join("")
    : '<tr><td colspan="4"><div class="empty-state compact"><b>No loss hotspots</b><span>Nothing above the minimum size at this sensitivity.</span></div></td></tr>';
  armReveals($("results"));
  markers.forEach(m => map.removeLayer(m)); markers = [];
  if (r.region) {
    const sideKm = Math.sqrt(r.assumptions.patch_area_ha / 100);
    const dLat = sideKm / 111.32,
          dLon = sideKm / (111.32 * Math.max(.2, Math.cos(r.region.lat * Math.PI / 180)));
    const toLatLon = (x, y) => [r.region.lat + (0.5 - y) * dLat,
                                r.region.lon + (x - 0.5) * dLon];
    // Analysis footprint on the real imagery — approximate, stated in popup.
    const footprint = L.rectangle([toLatLon(0, 1), toLatLon(1, 0)],
      {color: "#f5a623", weight: 1.5, dashArray: "7 7", fill: false, opacity: .9})
      .addTo(map).bindPopup(`<b>${esc(r.region.name)}</b><br>Approximate analysis footprint ` +
        `(${fmt(r.assumptions.patch_area_ha)} ha patch). Hotspot positions are mapped ` +
        `around the region centre for triage — not cadastral boundaries.`);
    markers.push(footprint);
    r.hotspots.slice(0, 12).forEach(h => {
      const [lat, lon] = toLatLon(h.centroid.x, h.centroid.y);
      const bb = h.bbox;
      const poly = L.polygon([toLatLon(bb.x_min, bb.y_min), toLatLon(bb.x_max, bb.y_min),
                              toLatLon(bb.x_max, bb.y_max), toLatLon(bb.x_min, bb.y_max)],
        {color: "#ffb93e", weight: 1.6, fillColor: "#e63b2e", fillOpacity: .30})
        .addTo(map);
      const size = Math.round(26 + h.severity * 0.34);
      const ring = L.marker([lat, lon], {icon: L.divIcon({className: "",
          html: `<div class="hotspot-ring"><span class="ring"></span>` +
                `<span class="rank">${h.rank}</span></div>`,
          iconSize: [size, size], iconAnchor: [size / 2, size / 2]})})
        .addTo(map).bindPopup(`<b>Hotspot #${h.rank}</b><br>${fmt(h.area_ha)} ha · severity ` +
          `${h.severity} (${esc(h.severity_label)})<br>` +
          `<small>Approximate location around region centre.</small>`);
      markers.push(poly, ring); h._lat = lat; h._lon = lon; h._ring = ring;
    });
    document.querySelectorAll("tr.hot").forEach((tr, i) => {
      tr.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tr.click(); } };
      tr.onclick = () => {
        document.querySelectorAll("tr.hot").forEach(t => t.classList.remove("active"));
        tr.classList.add("active");
        const h = r.hotspots[i];
        if (h._lat) { map.flyTo([h._lat, h._lon], 13, {duration: 1.1});
          setTimeout(() => h._ring && h._ring.openPopup(), 1150); }
      }; });
    if (r.hotspots.length)
      map.flyTo([r.region.lat, r.region.lon], 12, {duration: 1.1});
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
    ).join("<br>") : '<div class="empty-state compact"><b>No analyses yet</b><span>Your recent runs will appear here.</span></div>';
  } catch (e) { $("history").textContent = "History unavailable."; }
}
init();
