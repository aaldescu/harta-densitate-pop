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

// --- Click pe hartă → adaugă în comparator ----------------------------------
function interactiuniStrat() {
  map.on("click", "uat-fill", async (e) => {
    const p = e.features[0].properties;
    if (!p.siruta) return;
    // completează suprafața din backend (nu e în tile).
    let supr = null;
    try { supr = (await fetch(`/area/uat/${p.siruta}`).then((x) => x.json())).suprafata_kmp; } catch {}
    adaugaInComparator({
      kind: "uat", id: String(p.siruta), nume: p.nume,
      subtitlu: `${p.tip ?? ""} · ${p.judet_cod ?? ""}`,
      populatie: p.populatie, densitate: p.densitate, suprafata: supr,
    });
  });
  map.on("click", "hex-fill", (e) => {
    const p = e.features[0].properties;
    adaugaInComparator({
      kind: "hex", id: String(p.h3), nume: "Hexagon 400m",
      subtitlu: p.h3, populatie: p.populatie, densitate: p.densitate, suprafata: null,
    });
  });

  for (const lyr of ["uat-fill", "hex-fill"]) {
    map.on("mouseenter", lyr, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", lyr, () => (map.getCanvas().style.cursor = ""));
  }

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false });
  map.on("mousemove", "hex-fill", (e) => {
    const p = e.features[0].properties;
    popup.setLngLat(e.lngLat)
      .setHTML(`<b>${Math.round(p.densitate)}</b> loc/km²<br>${Math.round(p.populatie)} locuitori`)
      .addTo(map);
  });
  map.on("mouseleave", "hex-fill", () => popup.remove());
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
