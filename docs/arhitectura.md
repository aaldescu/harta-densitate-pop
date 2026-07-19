# Hartă densitate populație România — Document de arhitectură

**Scop:** platformă web de *location intelligence* pentru retail. Faza 1 = harta densității populației cu căutare pe județ / comună / stradă. Fazele următoare adaugă analiză de vad comercial și profil de locuitori.

> **⚠️ Actualizare implementare (Faza 1):** stack-ul de date a fost schimbat de la PostGIS la o arhitectură **bazată pe fișiere — DuckDB + PMTiles**, pentru a elimina serverul de bază de date (și problemele de conectare aferente). Secțiunile de mai jos care descriu PostGIS/`ST_AsMVT`/tile server reflectă planul inițial; implementarea reală:
> - **DuckDB** (`data/harta.duckdb`) — tabele `judet`, `uat`, `hex_400m`; căutare + point-in-polygon + agregări.
> - **PMTiles** (`data/tiles.pmtiles`, generat cu tippecanoe) — vector tiles citite direct de MapLibre.
> - **Reproiectare cu ogr2ogr** (GDAL); suprafețe în Stereo70; geometrie de afișare în 4326.
> - **Populația UAT** = suma hexagoanelor Kontur per comună (modelată; ~19,9 mil. total), până la integrarea tabelelor oficiale RPL/TEMPO pe localități.
> - Formulele de densitate (secțiunea 6) rămân valabile; se schimbă doar *unde* se stochează rezultatul. PostGIS redevine opțiune la Faza 2 dacă e nevoie.

---

## 1. Principii de proiectare

- **Două rezoluții, comutabile în UI:** la zoom mic afișăm hexagoane fine (400m); la zoom mare / vedere de ansamblu afișăm agregat pe comună (UAT). Utilizatorul poate forța nivelul dintr-un toggle.
- **Date pre-procesate, servite ca vector tiles.** Nu calculăm densitatea la fiecare request — o pre-calculăm în pipeline-ul ETL și o servim rapid.
- **Separăm „geometria" de „indicatori".** Geometriile (limite, hexagoane) se schimbă rar; indicatorii (populație, densitate, mai târziu venit) se pot actualiza independent.
- **Sursele rămân trasabile.** Fiecare cifră afișată știe din ce sursă și din ce an vine.

---

## 2. Surse de date

| Strat | Sursă | Format | Rol |
|-------|-------|--------|-----|
| Limite administrative (județ, UAT, sat) | [geo-spatial.org UAT poligon](https://geo-spatial.org/ghiduri/procesari-etl/administrative-boundaries/ro-admin-lau-polygon/) (ANCPI, 2025) | GeoPackage / GeoJSON | Căutare + agregare pe comună |
| **Populație rezidentă pe UAT** | [RPL2021 rezultate definitive (INS)](https://www.recensamantromania.ro/rezultate-rpl-2021/rezultate-definitive/) | XLSX | **Sursa densității** — cine locuiește efectiv (vad real). ~19,05 mil. |
| Populație după domiciliu pe UAT | INS TEMPO-Online, seria **POP107D** | CSV | Strat secundar (trend anual). Include diaspora cu domiciliu → supraestimează prezența (~21,75 mil.) |
| Densitate mare rezoluție | [Kontur Population România, H3 400m](https://data.humdata.org/dataset/kontur-population-romania) | GeoPackage | Heatmap de densitate reală |
| (opțional) Populație raster | [GHS-POP 100m (JRC)](https://human-settlement.emergency.copernicus.eu/ghs_pop.php) | GeoTIFF | Calcule proprii fine |
| Străzi + geocoding | OpenStreetMap via Nominatim / Photon | API / self-host | Căutare pe stradă |

**Notă licențe:** geo-spatial.org, Kontur (HDX), GHS-POP, INS și OSM permit reutilizare cu atribuire. Trebuie afișat un credit „Surse: INS RPL2021, Kontur, © OpenStreetMap contributors, geo-spatial.org".

---

## 3. Pipeline de date (ETL)

Rulează offline (script Python + `make`), reîmprospătat manual sau pe cron. Pași:

```
1. INGEST
   - descarcă limite UAT (GeoPackage)
   - descarcă Kontur H3 400m (GeoPackage)
   - descarcă TEMPO POP107 (populația pe UAT, cel mai recent an) → sursa principală
   - descarcă XLSX recensământ 2021 → referință de validare + defalcări demografice

2. NORMALIZE / MATCH
   - cheia de legătură între geometrie UAT și populație = codul SIRUTA
   - populația „live" = TEMPO POP107 (an curent); recensământul e fallback/validare
   - flag „an_sursa" pe fiecare UAT (ex. 2025 din TEMPO vs. 2021 din RPL)
   - validează: fiecare UAT are populație; fiecare populație are geometrie
   - reproiectează tot în EPSG:3857 (pt. tiles) păstrând EPSG:4326 pentru calcule pe km²

3. COMPUTE (formulele din secțiunea 6)
   - densitate administrativă per UAT
   - densitate per hexagon (Kontur o dă direct; recalculăm pt. consistență)
   - clase (bucket-uri) pentru colorare — vezi 6.4

4. LOAD
   - scrie în PostGIS: tabelele uat, hex_400m, judet
   - generează vector tiles (MVT) cu tippecanoe → fișiere .mbtiles

5. PUBLISH
   - tiles servite din PostGIS (ST_AsMVT) sau dintr-un tile server (pmtiles/martin)
```

---

## 4. Schema bazei de date (PostGIS)

```sql
-- Județe
CREATE TABLE judet (
  id          serial PRIMARY KEY,
  cod         text UNIQUE,           -- cod județ
  nume        text NOT NULL,
  geom        geometry(MultiPolygon, 3857),
  populatie   integer,
  suprafata_kmp double precision,
  densitate   double precision       -- populatie / suprafata_kmp
);
CREATE INDEX idx_judet_geom ON judet USING GIST (geom);

-- Unități administrativ-teritoriale (comune, orașe, municipii)
CREATE TABLE uat (
  id            serial PRIMARY KEY,
  siruta        text UNIQUE,         -- cheia de legătură cu datele INS
  nume          text NOT NULL,
  tip           text,                -- comuna / oras / municipiu
  judet_cod     text REFERENCES judet(cod),
  geom          geometry(MultiPolygon, 3857),
  populatie     integer,             -- TEMPO POP107 (sursa principală)
  an_sursa      smallint,            -- anul cifrei (ex. 2025 TEMPO / 2021 RPL)
  sursa         text,                -- 'TEMPO' | 'RPL2021'
  populatie_rpl integer,             -- referință recensământ, pt. comparație
  suprafata_kmp double precision,
  densitate     double precision,
  clasa_dens    smallint             -- bucket 0..N pt. colorare
);
CREATE INDEX idx_uat_geom ON uat USING GIST (geom);
CREATE INDEX idx_uat_nume ON uat USING GIN (to_tsvector('simple', nume));

-- Hexagoane H3 400m (densitate fină)
CREATE TABLE hex_400m (
  h3          text PRIMARY KEY,      -- index H3
  geom        geometry(Polygon, 3857),
  populatie   double precision,      -- Kontur
  arie_kmp    double precision,
  densitate   double precision,
  clasa_dens  smallint,
  uat_siruta  text                   -- UAT în care cade (pt. agregare)
);
CREATE INDEX idx_hex_geom ON hex_400m USING GIST (geom);
```

Străzile nu le stocăm noi — le rezolvăm live prin geocoder (Nominatim/Photon). Stocăm doar rezultatul căutării ca punct + îl mapăm la UAT/hexagonul care îl conține.

---

## 5. Backend — API (FastAPI + GeoPandas/Shapely)

| Endpoint | Metodă | Rol |
|----------|--------|-----|
| `/tiles/hex/{z}/{x}/{y}.pbf` | GET | Vector tiles hexagoane (densitate fină) |
| `/tiles/uat/{z}/{x}/{y}.pbf` | GET | Vector tiles pe comună |
| `/search?q=...` | GET | Autocomplete: caută în județ+UAT (DB) și stradă (geocoder). Întoarce tip + geometrie/bbox |
| `/area/uat/{siruta}` | GET | Detalii comună: populație, densitate, suprafață, sursă |
| `/area/at?lat=&lon=` | GET | Ce UAT + ce hexagon conține punctul (după căutare pe stradă) |
| `/stats/judet/{cod}` | GET | Sumar pe județ |

Logica de tiles: `ST_AsMVT` direct din PostGIS, cu simplificare per nivel de zoom. Comutarea rezoluției în UI = pur și simplu ceri stratul `hex` sau `uat`.

**Căutarea (cerința cheie):** un singur câmp cu autocomplete care caută în paralel:
1. Județe și UAT-uri din DB (rapid, full-text index).
2. Străzi/adrese prin geocoder OSM.
Rezultatele se afișează grupat („Județe", „Comune", „Străzi"). La selectare, harta face zoom pe geometrie/bbox și se deschide panoul de detalii.

---

## 6. Formule

### 6.1 Densitate administrativă (per județ / UAT)
```
D = P / A        [locuitori / km²]
```
`A` calculat pe geometrie în proiecție egal-arie (EPSG:3844 – Stereo 70, pentru România) ca să fie corect în km².

### 6.2 Densitate fină (per hexagon)
```
D_cell = pop_cell / arie_cell
```
Kontur o oferă direct; o recalculăm pentru consistență și pentru a genera aceleași clase de culoare ca pe UAT.

### 6.3 Densitate netă (opțional, mai relevantă pentru vad)
```
D_net = P / A_construită        (A_construită din GHS-BUILT)
```
Elimină distorsiunea comunelor mari cu populație concentrată.

### 6.4 Clase de colorare (bucket-uri)
Praguri fixe, interpretabile (loc/km²), aceleași pe ambele straturi ca să fie comparabile:
```
0–10  |  10–50  |  50–100  |  100–500  |  500–1.500  |  1.500–5.000  |  5.000+
```
Alternativ, cuantile (Jenks natural breaks) dacă vrem contrast vizual maxim. Recomand praguri fixe pentru comparabilitate între zone.

### 6.5 Pregătit pentru Faza 2 (vad comercial) — nu se implementează acum
- **Populație în catchment** (izocronă X minute): `Pop = Σ_i pop_i · fracțiune_hex_i_în_izocronă`
- **Vad ponderat cu distanța (gravitațional):** `V = Σ_i pop_i · e^(−β·d_i)`
- **Model Huff (cotă de piață vs. concurență):** `P_ij = (A_j/d_ij^β) / Σ_k (A_k/d_ik^β)`

---

## 7. Frontend

- **MapLibre GL JS** — randare vector tiles, comutare straturi hex/UAT, hover cu popup (populație + densitate), legendă cu clasele de culoare.
- **Bară de căutare** cu autocomplete grupat (județ / comună / stradă).
- **Panou lateral de detalii** la selectarea unei zone: cifre + sursă + an.
- Comutator rezoluție: `Auto (după zoom) | Comună | Hexagon`.

Stack: framework ușor (vanilla + Vite, sau React dacă vrem panouri complexe). Pornim vanilla + Vite.

---

## 7bis. Deployment (țintă: cloud / server public)

Aplicația va rula pe un server public, deci arhitectura o proiectăm cloud-ready de la început, chiar dacă dezvoltăm local întâi.

**Componente în producție:**
| Componentă | Tehnologie | Note |
|-----------|-----------|------|
| Bază de date | PostGIS (managed sau container) | Backup + indexuri spațiale |
| Backend API | FastAPI în container | Stateless, scalabil orizontal |
| Tile server | `martin` sau PostGIS `ST_AsMVT` | Poate fi separat de API pentru cache |
| Geocoding stradă | **Photon self-host** | Public Nominatim are rate-limit — inacceptabil în producție |
| Frontend static | MapLibre build (Vite) | Servit din CDN / nginx |
| CDN / cache tiles | nginx sau Cloudflare | Tiles-urile sunt imutabile între rulări ETL → cache agresiv |

**Principii cloud:**
- Totul containerizat (`docker-compose` local → aceleași imagini în cloud).
- ETL rulează separat de aplicația live (job programat), scrie în DB; aplicația doar citește.
- Tiles pre-generate ca `.pmtiles` (un singur fișier, servit din object storage) e o alternativă mai ieftină decât tile server live — de evaluat la Faza 1.
- Secrete (DB, chei) prin variabile de mediu, nu în cod.
- Geocoderul self-host e obligatoriu pentru volumul de căutări pe stradă.

## 8. Structura repository-ului (propusă)

```
harta-densitate-pop/
├── docs/
│   └── arhitectura.md          # acest fișier
├── etl/                         # pipeline de date (Python)
│   ├── download.py
│   ├── build_uat.py
│   ├── build_hex.py
│   └── Makefile
├── backend/                     # FastAPI
│   ├── app/
│   │   ├── main.py
│   │   ├── tiles.py
│   │   ├── search.py
│   │   └── db.py
│   └── requirements.txt
├── frontend/                    # MapLibre + Vite
│   ├── index.html
│   └── src/
├── data/                        # date descărcate (gitignored)
└── docker-compose.yml           # PostGIS + backend + tile server
```

---

## 9. Roadmap

**Faza 0 — schelet** (docker-compose cu PostGIS, structura repo).
**Faza 1 — densitate (MVP):**
1. ETL: limite UAT + populație recensământ → tabelul `uat` cu densitate.
2. ETL: Kontur H3 → tabelul `hex_400m`.
3. Backend: endpoint-uri tiles (`hex`, `uat`) + `/search`.
4. Frontend: hartă, comutator rezoluție, căutare, legendă, panou detalii.
**Faza 2 — vad comercial:** izocrone, catchment, model gravitațional/Huff, plasare punct magazin.
**Faza 3 — profil locuitori:** venit, vârstă, structură gospodării (INS/Eurostat) pe aceleași zone.

---

## 10. Riscuri / decizii deschise

- **Matching pe NUME (nu SIRUTA):** sursele de populație (RPL, TEMPO) nu conțin cod SIRUTA, doar nume + județ. Legătura cu geometria (care are `natCode`=SIRUTA) se face pe cheia normalizată (județ + nume): fără diacritice, fără prefixe (MUNICIPIUL/COMUNA/…), majuscule. Validat pe cele 3.186 UAT reale: **0 coliziuni** de cheie. Sectoarele Bucureștiului sunt canonizate separat. `build_uat.py` raportează UAT-urile nematchate.
- **Rezidentă vs. domiciliu:** densitatea folosește populația *rezidentă* (recensământ), corectă pentru „cine e fizic în zonă". „După domiciliu" (TEMPO) supraestimează unde e emigrație — păstrată doar ca strat informativ.
- **Geocoding în producție = Photon self-host** (decis). Nominatim public are rate-limit inacceptabil pentru volumul de căutări pe stradă. Necesită resurse dedicate (index OSM România).
- **Volum hexagoane:** ~toată România la 400m = sute de mii de hexagoane. Vector tiles + simplificare pe zoom rezolvă performanța; nu servim raw GeoJSON.
- **Actualizare date:** sursa principală = TEMPO POP107 (anual), cu recensământul 2021 ca validare. Trebuie automatizat un job care reia POP107 când INS publică un an nou și recalculează densitățile.
- **Corespondență TEMPO ↔ geometrie:** TEMPO poate folosi o codificare a localităților ușor diferită de SIRUTA din geometrii — de verificat la primul import.
