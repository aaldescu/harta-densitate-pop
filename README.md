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

## ETL — cum construiești datele (local)

Tot ETL-ul rulează **local** (nu pe server) și produce 2 fișiere în `data/`:
`harta.duckdb` (căutare + spatial) și `tiles.pmtiles` (harta). Apoi le urci în prod (vezi Deploy).

```bash
cd etl
pip install -r requirements.txt          # duckdb, pandas, requests…  (+ brew install gdal tippecanoe)

# 1. Descarcă sursele în data/  (limite UAT+județe, Kontur; adaugă --osm pentru POI/Huff)
python download.py --boundaries --kontur --osm
#    → data/uat.gpkg, judete.gpkg, kontur_romania.gpkg, romania.osm.pbf

# 2. Construiește baza DuckDB + GeoJSON-uri  (reproiectare ogr2ogr, densitate, populație Kontur)
python build_duckdb.py                   # → data/harta.duckdb (+ uat.geojson, hex.geojson)

# 3. Generează vector tiles
./build_tiles.sh                         # → data/tiles.pmtiles  (tippecanoe)

# 4. (opțional, Faza 2c) POI concurență din OSM
python build_poi.py                      # → tabelul `poi` în harta.duckdb (~12k magazine)

# scurtătură pentru pașii 2+3:
make all
```

**Ce trebuie să știi:**
- Populația pe comună = **suma hexagoanelor Kontur** (total ~19,9 mil.). Fișierele oficiale RPL/TEMPO
  descărcate erau la nivel de **județ**, nu localitate — de-aia folosim Kontur. Pentru cifre oficiale
  pe comună trebuie tabelul RPL/TEMPO **pe localități** (alt export), apoi rulezi din nou.
- `ST_Transform` din DuckDB e instabil pe Stereo70 → reproiectarea o face **ogr2ogr** (GDAL).
- `download.py` mai afișează și pașii manuali pentru RPL/TEMPO (dacă vrei să-i integrezi).

## Rulare local (după ETL)

```bash
cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000
cd ../frontend && npm install && npm run dev      # → localhost:5173
```

## Surse de date

- Limite administrative: [geo-spatial.org (ANCPI)](https://geo-spatial.org/ghiduri/procesari-etl/administrative-boundaries/ro-admin-lau-polygon/)
- Densitate fină H3 400m + populație modelată: [Kontur Population România (HDX)](https://data.humdata.org/dataset/kontur-population-romania)
- Populație oficială (opțional): INS TEMPO POP107D, recensământ 2021 — **la nivel de localitate**
- Geocoding stradă: OpenStreetMap (Nominatim / Photon)

## Deploy (server / Dokploy)

Datele (harta.duckdb ~107MB + tiles.pmtiles ~47MB) sunt prea mari pentru git și
containerele sunt **efemere** (se resetează la redeploy). De aceea `/data` e un
**named volume persistent** (`harta_data` în docker-compose) — supraviețuiește redeploy-urilor.

Backend-ul pornește și fără date (`date_incarcate:false`), deci deploy-ul nu crapă.
Pui datele **o singură dată** (persistă apoi în volum):

**Varianta A — `docker cp` (cea mai sigură, ocolește orice proxy):**
```bash
# local: copiază pe server
scp data/tiles.pmtiles data/harta.duckdb USER@SERVER:/tmp/
# pe server: găsește containerul și copiază în volum
docker ps | grep backend                       # ex. harta_backend
docker cp /tmp/tiles.pmtiles harta_backend:/data/
docker cp /tmp/harta.duckdb  harta_backend:/data/
docker restart harta_backend                    # reîncarcă baza
```

**Varianta B — upload HTTP** (necesită backend accesibil pe domeniu propriu în Dokploy;
prin proxy-ul vite se poate împotmoli la fișiere mari):
```bash
cd etl && URL=https://api.densitatepop.previewrun.de ./upload.sh   # UPLOAD_TOKEN din .env
```

Verifici: `curl .../health` → `date_incarcate:true`. Datele rămân după orice redeploy.

## Faza 2 — analiză vad (buton „📍 Vad zonă")

Pui un punct pe hartă și analizezi zona, în 3 moduri:

- **Cerc (2a)** — populația într-o rază, ponderată gravitațional `Σ pop·e^(−0.5·d)`, cu breakdown pe inele de 1 km. *Funcționează din cutie* (doar DuckDB).
- **Izocronă (2b)** — populația care ajunge la punct în X minute (pe jos/mașină/bicicletă). Necesită **Valhalla**, pornit separat (nu blochează deploy-ul aplicației):
  ```bash
  docker compose --profile routing up -d valhalla   # prima pornire: descarcă OSM RO + build tiles (durează, dar persistă)
  ```
  Fără el, tab-ul „Izocronă" primește 503 grațios; restul aplicației merge.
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
