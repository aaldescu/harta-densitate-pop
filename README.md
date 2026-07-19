# Harta densității populației — România

Platformă web de *location intelligence* pentru retail. **Faza 1:** harta densității
populației cu căutare pe județ / comună / stradă.

Backend Python (FastAPI) + PostGIS + vector tiles, frontend MapLibre GL.
Arhitectura completă: [docs/arhitectura.md](docs/arhitectura.md).

## Structură

```
db/            schema PostGIS (init.sql)
etl/           pipeline de date (Python): descărcare, procesare, încărcare
backend/       API FastAPI: vector tiles + căutare
frontend/      hartă MapLibre + căutare (Vite)
docker-compose.yml   PostGIS + backend
```

## Pornire rapidă (cu date de test)

Cel mai rapid mod de a vedea stack-ul funcțional, fără descărcările mari:

```bash
# 1. Pornește PostGIS + backend
docker compose up -d db backend

# 2. Populează cu date SINTETICE de test
cd etl
pip install -r requirements.txt
python seed.py            # câteva orașe + hexagoane de test

# 3. Pornește frontend-ul
cd ../frontend
npm install
npm run dev               # http://localhost:5173
```

## Cu date reale

```bash
cd etl
python download.py        # descarcă Kontur + afișează pașii manuali (UAT, TEMPO, RPL)
# → descarcă manual limitele UAT/județe, TEMPO POP107, recensământ (vezi output)
# → verifică numele coloanelor și ajustează COL_* în etl/config.py
make all                  # build_uat + build_hex → PostGIS
```

## Surse de date

- Limite administrative: [geo-spatial.org (ANCPI)](https://geo-spatial.org/ghiduri/procesari-etl/administrative-boundaries/ro-admin-lau-polygon/)
- Populație anuală UAT: INS TEMPO-Online, seria POP107
- Recensământ 2021 (referință): [recensamantromania.ro](https://www.recensamantromania.ro/rezultate-rpl-2021/rezultate-definitive/)
- Densitate fină H3 400m: [Kontur Population România (HDX)](https://data.humdata.org/dataset/kontur-population-romania)
- Geocoding stradă: OpenStreetMap (Nominatim / Photon)

## Note

- Densitatea se calculează în EPSG:3844 (Stereo 70), proiecția egal-arie a României.
- Geometriile se stochează în EPSG:3857 pentru vector tiles (ST_AsMVT).
- În producție: geocoder **Photon self-host** (Nominatim public are rate-limit).
- **Faza 2** (vad comercial: catchment, model Huff) folosește aceeași bază PostGIS.
