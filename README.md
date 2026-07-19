# Harta densității populației — România

Platformă web de *location intelligence* pentru retail. **Faza 1:** harta densității
populației cu căutare pe județ / comună / stradă.

Arhitectură **bazată pe fișiere, fără server de bază de date**:
- **DuckDB** (un fișier) — căutare + interogări spațiale
- **PMTiles** (un fișier) — harta (vector tiles), citit direct de MapLibre
- **FastAPI** — API subțire (căutare, detalii, geocoding)
- **MapLibre GL** — frontend

Detalii: [docs/arhitectura.md](docs/arhitectura.md).

## Structură

```
etl/           pipeline de date (Python + ogr2ogr + tippecanoe)
  build_duckdb.py   → data/harta.duckdb + GeoJSON-uri
  build_tiles.sh    → data/tiles.pmtiles
backend/       API FastAPI (DuckDB + servire PMTiles)
frontend/      hartă MapLibre + căutare (Vite)
data/          fișierele de date (gitignored)
```

## Cerințe

- Python 3.12+
- GDAL/ogr2ogr — `brew install gdal`
- tippecanoe — `brew install tippecanoe`
- Node 18+ (frontend)

## Pornire

```bash
# 1. Surse de date (limite UAT/județe + Kontur; TEMPO/RPL opțional — vezi output)
cd etl && pip install -r requirements.txt
python download.py

# 2. Construiește DuckDB + PMTiles
make all                 # = build_duckdb.py + build_tiles.sh

# 3. Backend
cd ../backend && pip install -r requirements.txt
uvicorn app.main:app --port 8000        # → localhost:8000

# 4. Frontend
cd ../frontend && npm install && npm run dev   # → localhost:5173
```

## Surse de date

- Limite administrative: [geo-spatial.org (ANCPI)](https://geo-spatial.org/ghiduri/procesari-etl/administrative-boundaries/ro-admin-lau-polygon/)
- Densitate fină H3 400m + populație modelată: [Kontur Population România (HDX)](https://data.humdata.org/dataset/kontur-population-romania)
- Populație oficială (opțional): INS TEMPO POP107D, recensământ 2021 — **la nivel de localitate**
- Geocoding stradă: OpenStreetMap (Nominatim / Photon)

## Deploy (server)

Datele (harta.duckdb ~107MB + tiles.pmtiles ~47MB) sunt prea mari pentru git.
Le construiești **local** și le urci în prod prin backend:

```bash
# pe server: pune UPLOAD_TOKEN în .env, apoi pornește
docker compose up -d          # backend pornește chiar fără date (date_incarcate:false)

# local: construiește datele și urcă-le
cd etl && make all            # → data/harta.duckdb + data/tiles.pmtiles
URL=https://densitatepop.previewrun.de TOKEN=<UPLOAD_TOKEN> ./upload.sh
```

Backend-ul primește fișierele (`/admin/upload/{name}`, protejat cu token), le scrie în
`/data` și reîncarcă baza automat. Verifici cu `curl $URL/health` → `date_incarcate:true`.

## Faza 2 — analiză vad (buton „📍 Vad zonă")

Pui un punct pe hartă și analizezi zona, în 3 moduri:

- **Cerc (2a)** — populația într-o rază, ponderată gravitațional `Σ pop·e^(−0.5·d)`, cu breakdown pe inele de 1 km. *Funcționează din cutie* (doar DuckDB).
- **Izocronă (2b)** — populația care ajunge la punct în X minute (pe jos/mașină/bicicletă). Necesită **Valhalla**:
  ```bash
  docker compose up -d valhalla   # prima pornire: descarcă OSM RO + build tiles (durează)
  ```
- **Concurență (2c)** — model Huff: cota de piață a unui magazin nou vs. concurența din OSM. Necesită tabelul `poi`:
  ```bash
  cd etl && python build_poi.py   # extrage magazinele din data/romania.osm.pbf
  # (descarcă întâi: curl -L https://download.geofabrik.de/europe/romania-latest.osm.pbf -o data/romania.osm.pbf)
  ```

Endpoint-uri: `/catchment`, `/catchment/isochrone`, `/huff`.

## Note

- **Populația UAT** e estimată prin însumarea hexagoanelor Kontur din fiecare comună
  (total țară ~19,9 mil., aproape de recensământ). Pentru cifre oficiale de recensământ,
  descarcă tabelul RPL/TEMPO **pe localități** (nu pe județ) și rulează din nou.
- Suprafețele se calculează în Stereo70 (EPSG:3844); reproiectarea la 4326 se face cu ogr2ogr.
- Căutarea e insensibilă la diacritice („brasov" găsește „Brașov").
- **Faza 2** (vad comercial: catchment, model Huff) folosește aceleași funcții spațiale DuckDB.
