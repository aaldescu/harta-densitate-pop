import maplibregl from "maplibre-gl";
import { Protocol } from "pmtiles";
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";

// Înregistrează protocolul pmtiles:// (MapLibre citește fișierul prin cereri Range).
const protocol = new Protocol();
maplibregl.addProtocol("pmtiles", protocol.tile);

// --- Clase de densitate (aceleași praguri ca backend/DB) --------------------
const CLASE = [
  { culoare: "#f7fbff", eticheta: "0–10" },
  { culoare: "#d0e1f2", eticheta: "10–50" },
  { culoare: "#94c4df", eticheta: "50–100" },
  { culoare: "#4a98c9", eticheta: "100–500" },
  { culoare: "#2166ac", eticheta: "500–1.500" },
  { culoare: "#f4a582", eticheta: "1.500–5.000" },
  { culoare: "#b2182b", eticheta: "5.000+" },
];

// Expresie MapLibre: culoare după proprietatea clasa_dens.
const culoareFill = [
  "match",
  ["get", "clasa_dens"],
  ...CLASE.flatMap((c, i) => [i, c.culoare]),
  "#cccccc", // fallback (fără date)
];

// --- Hartă ------------------------------------------------------------------
const map = new maplibregl.Map({
  container: "map",
  style: {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "© OpenStreetMap contributors",
      },
    },
    layers: [{ id: "osm", type: "raster", source: "osm" }],
  },
  center: [25.0, 45.9], // România
  zoom: 6,
});

map.addControl(new maplibregl.NavigationControl(), "bottom-right");

map.on("load", () => {
  // Un singur PMTiles cu două straturi (uat, hex), servit de backend.
  map.addSource("harta", { type: "vector", url: `pmtiles://${location.origin}/tiles.pmtiles` });

  map.addLayer({
    id: "uat-fill", type: "fill", source: "harta", "source-layer": "uat",
    paint: { "fill-color": culoareFill, "fill-opacity": 0.65, "fill-outline-color": "rgba(0,0,0,0.25)" },
  });
  map.addLayer({
    id: "hex-fill", type: "fill", source: "harta", "source-layer": "hex",
    paint: { "fill-color": culoareFill, "fill-opacity": 0.75 },
  });

  // Contur de evidențiere pentru elementele din comparator.
  map.addLayer({
    id: "uat-hi", type: "line", source: "harta", "source-layer": "uat",
    paint: { "line-color": "#111", "line-width": 3 }, filter: ["in", ["get", "siruta"], ["literal", []]],
  });
  map.addLayer({
    id: "hex-hi", type: "line", source: "harta", "source-layer": "hex",
    paint: { "line-color": "#111", "line-width": 3 }, filter: ["in", ["get", "h3"], ["literal", []]],
  });

  // Cercul de catchment (Faza 2a).
  map.addSource("catchment", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({
    id: "catchment-fill", type: "fill", source: "catchment",
    paint: { "fill-color": "#b2182b", "fill-opacity": 0.12 },
  });
  map.addLayer({
    id: "catchment-line", type: "line", source: "catchment",
    paint: { "line-color": "#b2182b", "line-width": 2, "line-dasharray": [2, 1] },
  });

  // Concurenți (POI) pentru modelul Huff (Faza 2c).
  map.addSource("poi", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({
    id: "poi-pct", type: "circle", source: "poi",
    paint: {
      "circle-radius": 4, "circle-color": "#6a51a3",
      "circle-stroke-width": 1, "circle-stroke-color": "#fff",
    },
  });

  aplicaMod();
  interactiuniStrat();
});

// --- Comutator strat: Auto / Comună / Hexagon -------------------------------
let mod = "auto";
const ZOOM_PRAG = 11; // sub prag = comună, peste = hexagon (în modul auto)

function aplicaMod() {
  if (!map.getLayer("uat-fill")) return;
  let aratUat, aratHex;
  if (mod === "uat") { aratUat = true; aratHex = false; }
  else if (mod === "hex") { aratUat = false; aratHex = true; }
  else { aratUat = map.getZoom() < ZOOM_PRAG; aratHex = !aratUat; }
  map.setLayoutProperty("uat-fill", "visibility", aratUat ? "visible" : "none");
  map.setLayoutProperty("hex-fill", "visibility", aratHex ? "visible" : "none");
}

map.on("zoom", () => { if (mod === "auto") aplicaMod(); });

document.querySelectorAll("#layer-toggle button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#layer-toggle button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    mod = btn.dataset.mode;
    aplicaMod();
  });
});

// --- Click pe hartă → catchment (mod Vad) sau comparator --------------------
function interactiuniStrat() {
  map.on("click", (e) => {
    if (vadMode) { plaseazaVad(e.lngLat); return; }
    const straturi = ["uat-fill", "hex-fill"].filter(
      (l) => map.getLayoutProperty(l, "visibility") !== "none"
    );
    const feats = map.queryRenderedFeatures(e.point, { layers: straturi });
    if (feats.length) adaugaDinFeature(feats[0]);
  });

  for (const lyr of ["uat-fill", "hex-fill"]) {
    map.on("mouseenter", lyr, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", lyr, () => (map.getCanvas().style.cursor = ""));
  }

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false });
  map.on("mousemove", "hex-fill", (e) => {
    if (vadMode) return;
    const p = e.features[0].properties;
    popup.setLngLat(e.lngLat)
      .setHTML(`<b>${Math.round(p.densitate)}</b> loc/km²<br>${Math.round(p.populatie)} locuitori`)
      .addTo(map);
  });
  map.on("mouseleave", "hex-fill", () => popup.remove());
}

async function adaugaDinFeature(f) {
  const p = f.properties;
  if (f.sourceLayer === "uat" && p.siruta) {
    let supr = null;
    try { supr = (await fetch(`/area/uat/${p.siruta}`).then((x) => x.json())).suprafata_kmp; } catch {}
    adaugaInComparator({
      kind: "uat", id: String(p.siruta), nume: p.nume,
      subtitlu: `${p.tip ?? ""} · ${p.judet_cod ?? ""}`,
      populatie: p.populatie, densitate: p.densitate, suprafata: supr,
    });
  } else if (f.sourceLayer === "hex") {
    adaugaInComparator({
      kind: "hex", id: String(p.h3), nume: "Hexagon 400m",
      subtitlu: p.h3, populatie: p.populatie, densitate: p.densitate, suprafata: null,
    });
  }
}

// --- Comparator (max 4 elemente) --------------------------------------------
const MAX_COMP = 4;
let comparator = [];

function adaugaInComparator(item) {
  const idx = comparator.findIndex((x) => x.kind === item.kind && x.id === item.id);
  if (idx >= 0) { comparator.splice(idx, 1); }        // click din nou = scoate
  else if (comparator.length < MAX_COMP) { comparator.push(item); }
  else { flashComparator(); return; }                  // deja 4 → ignoră
  randeazaComparator();
}

function scoateDinComparator(kind, id) {
  comparator = comparator.filter((x) => !(x.kind === kind && x.id === id));
  randeazaComparator();
}

function actualizeazaEvidentiere() {
  if (!map.getLayer("uat-hi")) return;
  const uatIds = comparator.filter((x) => x.kind === "uat").map((x) => x.id);
  const hexIds = comparator.filter((x) => x.kind === "hex").map((x) => x.id);
  map.setFilter("uat-hi", ["in", ["get", "siruta"], ["literal", uatIds]]);
  map.setFilter("hex-hi", ["in", ["get", "h3"], ["literal", hexIds]]);
}

function randeazaComparator() {
  const box = document.getElementById("comparator");
  actualizeazaEvidentiere();
  if (!comparator.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  box.classList.remove("hidden");
  const nr = (v) => (v != null ? Math.round(Number(v)).toLocaleString("ro-RO") : "—");
  const maxDens = Math.max(...comparator.map((x) => x.densitate ?? 0));
  const carduri = comparator.map((x) => {
    const top = x.densitate != null && x.densitate === maxDens && comparator.length > 1;
    return `
      <div class="c-card">
        <button class="c-x" data-kind="${x.kind}" data-id="${x.id}">×</button>
        <div class="c-nume">${x.nume}</div>
        <div class="c-sub">${x.subtitlu ?? ""}</div>
        <div class="c-metric"><span>Densitate</span><b class="${top ? "c-top" : ""}">${nr(x.densitate)} loc/km²</b></div>
        <div class="c-metric"><span>Populație</span><b>${nr(x.populatie)}</b></div>
        <div class="c-metric"><span>Suprafață</span><b>${x.suprafata != null ? Number(x.suprafata).toFixed(1) + " km²" : "—"}</b></div>
      </div>`;
  }).join("");
  box.innerHTML = `
    <div class="c-head"><b>Comparator</b> <span>${comparator.length}/${MAX_COMP}</span>
      <button id="c-clear">Golește</button></div>
    <div class="c-carduri">${carduri}</div>`;
  box.querySelectorAll(".c-x").forEach((b) =>
    (b.onclick = () => scoateDinComparator(b.dataset.kind, b.dataset.id)));
  document.getElementById("c-clear").onclick = () => { comparator = []; randeazaComparator(); };
}

function flashComparator() {
  const box = document.getElementById("comparator");
  box.classList.add("c-flash");
  setTimeout(() => box.classList.remove("c-flash"), 300);
}

// --- Faza 2a: analiză vad (catchment pe rază) -------------------------------
let vadMode = false;
let vadPunct = null;              // [lon, lat]
let vadTip = "cerc";             // "cerc" | "izocrona"
let vadRaza = 2;                  // km (cerc)
let vadMin = 10;                 // minute (izocronă)
let vadMod = "pedestrian";       // izocronă: pedestrian | auto | bicycle
let vadMarker = null;

const vadBtn = document.getElementById("vad-btn");
vadBtn.addEventListener("click", () => {
  vadMode = !vadMode;
  vadBtn.classList.toggle("active", vadMode);
  map.getCanvas().style.cursor = vadMode ? "crosshair" : "";
  if (!vadMode) inchideVad();
});

function inchideVad() {
  vadMode = false;
  vadBtn.classList.remove("active");
  map.getCanvas().style.cursor = "";
  vadPunct = null;
  if (vadMarker) { vadMarker.remove(); vadMarker = null; }
  map.getSource("catchment")?.setData({ type: "FeatureCollection", features: [] });
  map.getSource("poi")?.setData({ type: "FeatureCollection", features: [] });
  document.getElementById("vad-panel").classList.add("hidden");
}

function cercPoligon(lon, lat, km, steps = 72) {
  const R = 6371, coords = [];
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * 2 * Math.PI;
    const dx = ((km / R) * Math.cos(a)) / Math.cos((lat * Math.PI) / 180) * (180 / Math.PI);
    const dy = (km / R) * Math.sin(a) * (180 / Math.PI);
    coords.push([lon + dx, lat + dy]);
  }
  return { type: "Feature", geometry: { type: "Polygon", coordinates: [coords] } };
}

function plaseazaVad(lngLat) {
  vadPunct = [lngLat.lng, lngLat.lat];
  if (!vadMarker) vadMarker = new maplibregl.Marker({ color: "#b2182b" });
  vadMarker.setLngLat(vadPunct).addTo(map);
  actualizeazaVad();
}

const nr = (v) => Number(v).toLocaleString("ro-RO");

function capVad(corp) {
  const tab = (t, et) => `<button class="v-tab ${vadTip === t ? "activ" : ""}" data-tip="${t}">${et}</button>`;
  return `<button id="vad-close">×</button>
    <h2>Vad în zonă</h2>
    <div class="v-tabs">${tab("cerc", "Cerc")}${tab("izocrona", "Izocronă")}${tab("huff", "Concurență")}</div>
    ${corp}`;
}

function curataPoi() {
  map.getSource("poi")?.setData({ type: "FeatureCollection", features: [] });
}

function leagaVad(panel) {
  document.getElementById("vad-close").onclick = inchideVad;
  panel.querySelectorAll(".v-tab").forEach((b) => (b.onclick = () => {
    vadTip = b.dataset.tip; actualizeazaVad();
  }));
}

async function actualizeazaVad() {
  if (!vadPunct) return;
  const panel = document.getElementById("vad-panel");
  panel.classList.remove("hidden");
  panel.innerHTML = capVad(`<div class="v-load">Calculez…</div>`);
  leagaVad(panel);
  if (vadTip !== "huff") curataPoi();
  if (vadTip === "cerc") await vadCerc(panel);
  else if (vadTip === "izocrona") await vadIzocrona(panel);
  else await vadHuff(panel);
}

let huffRaza = 8;
async function vadHuff(panel) {
  const [lon, lat] = vadPunct;
  map.getSource("catchment").setData(cercPoligon(lon, lat, huffRaza));
  let d;
  try { d = await fetch(`/huff?lat=${lat}&lon=${lon}&radius_km=${huffRaza}`).then((x) => x.json()); }
  catch { panel.innerHTML = capVad(`<div class="v-load">Eroare la calcul.</div>`); leagaVad(panel); return; }
  // desenează concurenții
  map.getSource("poi").setData({
    type: "FeatureCollection",
    features: d.concurenti.map((c) => ({
      type: "Feature", geometry: { type: "Point", coordinates: [c.lon, c.lat] },
      properties: { nume: c.nume, tip: c.tip },
    })),
  });
  const cotaPct = (d.cota_medie * 100).toFixed(1);
  panel.innerHTML = capVad(`
    <div class="tip">rază ${d.raza_km} km · <span style="color:#6a51a3">${d.nr_concurenti} concurenți</span></div>
    <label class="v-slider">Rază: <b>${huffRaza} km</b>
      <input id="huff-raza" type="range" min="1" max="20" step="1" value="${huffRaza}"></label>
    <dl>
      <dt>Clienți estimați</dt><dd>${nr(d.clienti_estimati)}</dd>
      <dt>Cotă medie de piață</dt><dd>${cotaPct}%</dd>
      <dt>Populație în zonă</dt><dd>${nr(d.populatie_totala)}</dd>
    </dl>
    <div class="v-nota">Model Huff: cota unui magazin nou aici, ținând cont de cei
      ${d.nr_concurenti} concurenți (puncte mov). Mai puțină concurență → cotă mai mare.</div>`);
  leagaVad(panel);
  const slider = document.getElementById("huff-raza");
  slider.oninput = (e) => { huffRaza = parseInt(e.target.value); panel.querySelector(".v-slider b").textContent = `${huffRaza} km`; };
  slider.onchange = () => vadHuff(panel);
}

async function vadCerc(panel) {
  const [lon, lat] = vadPunct;
  map.getSource("catchment").setData(cercPoligon(lon, lat, vadRaza));
  let d;
  try { d = await fetch(`/catchment?lat=${lat}&lon=${lon}&radius_km=${vadRaza}`).then((x) => x.json()); }
  catch { panel.innerHTML = capVad(`<div class="v-load">Eroare la calcul.</div>`); leagaVad(panel); return; }
  const maxRing = Math.max(1, ...d.inele.map((r) => r.populatie));
  const bare = d.inele.map((r) =>
    `<div class="v-ring"><span>${r.de_la}–${r.pana_la} km</span>
       <div class="v-bar"><i style="width:${(r.populatie / maxRing) * 100}%"></i></div>
       <b>${nr(r.populatie)}</b></div>`).join("");
  panel.innerHTML = capVad(`
    <div class="tip">rază ${d.raza_km} km · ${d.nr_hexagoane} hexagoane</div>
    <label class="v-slider">Rază: <b>${d.raza_km} km</b>
      <input id="vad-raza" type="range" min="0.5" max="15" step="0.5" value="${vadRaza}"></label>
    <dl><dt>Populație în zonă</dt><dd>${nr(d.populatie)}</dd>
        <dt>Scor vad (gravitațional)</dt><dd>${nr(d.scor_gravitational)}</dd></dl>
    <div class="v-inele"><div class="v-titlu">Populație pe inele</div>${bare}</div>
    <div class="v-nota">Scor = Σ populație·e^(−0.5·d[km]).</div>`);
  leagaVad(panel);
  const slider = document.getElementById("vad-raza");
  slider.oninput = (e) => {
    vadRaza = parseFloat(e.target.value);
    map.getSource("catchment").setData(cercPoligon(vadPunct[0], vadPunct[1], vadRaza));
    panel.querySelector(".v-slider b").textContent = `${vadRaza} km`;
  };
  slider.onchange = () => vadCerc(panel);
}

async function vadIzocrona(panel) {
  const [lon, lat] = vadPunct;
  let d;
  try {
    const r = await fetch(`/catchment/isochrone?lat=${lat}&lon=${lon}&minutes=${vadMin}&mode=${vadMod}`);
    if (!r.ok) throw new Error((await r.json()).detail || r.status);
    d = await r.json();
  } catch (e) {
    map.getSource("catchment").setData({ type: "FeatureCollection", features: [] });
    panel.innerHTML = capVad(`<div class="v-eroare">Izocrone indisponibile.<br><small>${e.message}</small></div>`);
    leagaVad(panel);
    reataseazaControale(panel);
    return;
  }
  map.getSource("catchment").setData(d.izocrona);
  panel.innerHTML = capVad(`
    <div class="tip">${d.minute} min · ${d.mod === "pedestrian" ? "pe jos" : d.mod === "auto" ? "cu mașina" : "cu bicicleta"} · ${d.nr_hexagoane} hexagoane</div>
    ${controaleIzocrona()}
    <dl><dt>Populație în izocronă</dt><dd>${nr(d.populatie)}</dd></dl>
    <div class="v-nota">Populația care ajunge la punct în ${d.minute} minute.</div>`);
  leagaVad(panel);
  reataseazaControale(panel);
}

function controaleIzocrona() {
  const opt = (m, et) => `<option value="${m}" ${vadMod === m ? "selected" : ""}>${et}</option>`;
  return `<label class="v-slider">Timp: <b>${vadMin} min</b>
      <input id="vad-min" type="range" min="5" max="30" step="5" value="${vadMin}"></label>
    <select id="vad-mod" class="v-select">${opt("pedestrian", "🚶 Pe jos")}${opt("auto", "🚗 Cu mașina")}${opt("bicycle", "🚲 Bicicletă")}</select>`;
}

function reataseazaControale(panel) {
  const sl = document.getElementById("vad-min");
  if (sl) {
    sl.oninput = (e) => { vadMin = parseInt(e.target.value); panel.querySelector(".v-slider b").textContent = `${vadMin} min`; };
    sl.onchange = () => vadIzocrona(panel);
  }
  const sel = document.getElementById("vad-mod");
  if (sel) sel.onchange = (e) => { vadMod = e.target.value; vadIzocrona(panel); };
}

// --- Panou lateral ----------------------------------------------------------
function afiseazaPanou(d) {
  const panel = document.getElementById("panel");
  const nr = (v) => (v != null ? Number(v).toLocaleString("ro-RO") : "—");
  const dens = d.densitate != null ? Math.round(d.densitate).toLocaleString("ro-RO") : "—";
  const dom = d.populatie_domiciliu != null
    ? `${nr(d.populatie_domiciliu)} <span class="an">(${d.an_domiciliu ?? ""})</span>`
    : "—";
  panel.innerHTML = `
    <button id="panel-close">×</button>
    <h2>${d.nume ?? "—"}</h2>
    <div class="tip">${d.tip ?? ""} · ${d.judet_cod ?? ""}</div>
    <dl>
      <dt>Populație rezidentă</dt><dd>${nr(d.populatie)}</dd>
      <dt>Densitate</dt><dd>${dens} loc/km²</dd>
      <dt>Suprafață</dt><dd>${d.suprafata_kmp ? d.suprafata_kmp.toFixed(1) + " km²" : "—"}</dd>
      <dt>După domiciliu</dt><dd>${dom}</dd>
      <dt>Sursă</dt><dd>${d.sursa ?? "—"} ${d.an_sursa ?? ""}</dd>
    </dl>`;
  panel.classList.remove("hidden");
  document.getElementById("panel-close").onclick = () => panel.classList.add("hidden");
}

// --- Căutare ----------------------------------------------------------------
const input = document.getElementById("search");
const results = document.getElementById("results");
let debounce;

input.addEventListener("input", () => {
  clearTimeout(debounce);
  const q = input.value.trim();
  if (q.length < 2) { results.classList.add("hidden"); return; }
  debounce = setTimeout(() => cauta(q), 250);
});

async function cauta(q) {
  const r = await fetch(`/search?q=${encodeURIComponent(q)}`).then((x) => x.json());
  const grupuri = [
    ["Județe", r.judete, (it) => selecteazaBbox(it)],
    ["Comune", r.comune, (it) => selecteazaUat(it)],
    ["Străzi", r.strazi, (it) => selecteazaPunct(it)],
  ];
  results.innerHTML = "";
  let gol = true;
  for (const [titlu, lista, onClick] of grupuri) {
    if (!lista || !lista.length) continue;
    gol = false;
    const h = document.createElement("div");
    h.className = "grup-titlu";
    h.textContent = titlu;
    results.appendChild(h);
    for (const it of lista) {
      const el = document.createElement("div");
      el.className = "rezultat";
      el.textContent = it.nume;
      el.onclick = () => { onClick(it); results.classList.add("hidden"); input.value = it.nume; };
      results.appendChild(el);
    }
  }
  results.classList.toggle("hidden", gol);
}

function zoomBbox(bbox) {
  // bbox = GeoJSON Polygon (ST_Envelope) — extragem colțurile.
  const coords = bbox.coordinates[0];
  const lons = coords.map((c) => c[0]), lats = coords.map((c) => c[1]);
  map.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], { padding: 60 });
}

function selecteazaBbox(it) { if (it.bbox) zoomBbox(it.bbox); }

async function selecteazaUat(it) {
  if (it.bbox) zoomBbox(it.bbox);
  const d = await fetch(`/area/uat/${it.siruta}`).then((x) => x.json());
  afiseazaPanou(d);
}

async function selecteazaPunct(it) {
  map.flyTo({ center: [it.lon, it.lat], zoom: 14 });
  new maplibregl.Marker().setLngLat([it.lon, it.lat]).addTo(map);
  const d = await fetch(`/area/at?lat=${it.lat}&lon=${it.lon}`).then((x) => x.json());
  if (d.uat) afiseazaPanou(d.uat);
}

document.addEventListener("click", (e) => {
  if (!document.getElementById("search-wrap").contains(e.target)) results.classList.add("hidden");
});

// --- Legendă ----------------------------------------------------------------
const legend = document.getElementById("legend");
legend.innerHTML = "<b>Densitate (loc/km²)</b>" +
  CLASE.map((c) => `<div class="l-rand"><span class="l-culoare" style="background:${c.culoare}"></span>${c.eticheta}</div>`).join("");
