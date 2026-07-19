"""Configurare ETL: căi, DB, proiecții, maparea coloanelor din sursele reale.

IMPORTANT: numele exacte ale coloanelor din fișierele descărcate (UAT, TEMPO, Kontur)
trebuie confirmate DUPĂ descărcare — vezi COL_* mai jos și ajustează dacă e nevoie.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

load_dotenv(ROOT / ".env")

# --- Arhitectură bazată pe fișiere (fără server DB) ------------------------
DUCKDB_FILE = DATA_DIR / "harta.duckdb"        # date pt. căutare + interogări spațiale
PMTILES_FILE = DATA_DIR / "tiles.pmtiles"      # harta (vector tiles) pt. MapLibre
UAT_GEOJSON = DATA_DIR / "uat.geojson"         # intermediar pt. tippecanoe
HEX_GEOJSON = DATA_DIR / "hex.geojson"

# Fișiere reproiectate cu ogr2ogr (GDAL e robust; ST_Transform din DuckDB e instabil
# pe Stereo70). _4326 = geometrie de afișare; kontur_3844 = pt. calculul ariei.
UAT_4326 = DATA_DIR / "uat_4326.gpkg"
JUDET_4326 = DATA_DIR / "judete_4326.gpkg"
KONTUR_4326 = DATA_DIR / "kontur_4326.gpkg"
KONTUR_3844 = DATA_DIR / "kontur_3844.gpkg"

# OSM pentru POI-uri (concurență, Faza 2c) — extract Geofabrik România.
OSM_PBF = DATA_DIR / "romania.osm.pbf"
POI_SHOP_TYPES = ("supermarket", "convenience", "mall", "department_store")

# CRS-uri. Pentru Stereo70 folosim proj4 EXPLICIT cu +towgs84 (7 parametri) ca să
# evităm descărcarea intermitentă de grile PROJ peste rețea (transformare deterministă).
PROJ4_STEREO70 = (
    "+proj=sterea +lat_0=46 +lon_0=25 +k=0.99975 +x_0=500000 +y_0=500000 "
    "+ellps=krass +towgs84=2.329,-147.042,-92.08,-0.309,0.325,0.497,5.69 +units=m +no_defs"
)
SRID_UAT = PROJ4_STEREO70   # sursa limitelor UAT/județe
SRID_KONTUR = "EPSG:3857"   # Web Mercator (sursa Kontur)
SRID_AREA = PROJ4_STEREO70  # proiecție pt. calculul suprafeței (m²)
SRID_WGS84 = "EPSG:4326"    # stocare + tiles

# Proiecții
SRID_STORAGE = 3857   # stocare + tiles (Web Mercator)
SRID_AREA = 3844      # Stereo 70 — proiecție egal-arie oficială RO, pt. km²
SRID_WGS84 = 4326

# --- Fișiere sursă locale (după descărcare în data/) -----------------------
UAT_FILE = DATA_DIR / "uat.gpkg"              # limite UAT (geo-spatial.org)
JUDET_FILE = DATA_DIR / "judete.gpkg"         # limite județe (geo-spatial.org)
TEMPO_FILE = DATA_DIR / "pop107.csv"          # populație pe UAT (INS TEMPO POP107)
# Recensământ: acceptă .xls (BIFF vechi) sau .xlsx.
RPL_FILE = next(
    (DATA_DIR / f"rpl2021{ext}" for ext in (".xls", ".xlsx") if (DATA_DIR / f"rpl2021{ext}").exists()),
    DATA_DIR / "rpl2021.xlsx",
)
KONTUR_FILE = DATA_DIR / "kontur_romania.gpkg"  # hexagoane H3 400m

# --- Maparea coloanelor (confirmate din fișierele reale geo-spatial.org) ----
# Geometrie UAT (ro_admin_lau_polygon) — CRS: Stereo70 (EPSG:3844)
COL_UAT_SIRUTA = "natCode"      # cod SIRUTA (Integer, ex. 153400)
COL_UAT_NUME = "name"
COL_UAT_TIP = "natLevName"      # Comuna / Municipiu / Oras
COL_UAT_JUDET = "countyMn"      # mnemonic județ, ex. TR

# TEMPO POP107D (CSV, export flat) — cheie pe NUME (nu SIRUTA).
# Coloane reale: "Varste si grupe de varsta", "Sexe", "Judete", "Localitati", "Ani", "UM", "Valoare"
COL_TEMPO_JUDET = "Judete"
COL_TEMPO_LOC = "Localitati"
COL_TEMPO_AN = "Ani"          # ex. "Anul 2025"
COL_TEMPO_VAL = "Valoare"
COL_TEMPO_SEXE = "Sexe"       # filtrăm "Total"
COL_TEMPO_VARSTA = "Varste si grupe de varsta"  # filtrăm "Total"

# Recensământ 2021 (XLSX) — antet pe mai multe rânduri, fără SIRUTA.
# Parsat POZIȚIONAL: col 0 = nume (JUDET / MUNICIPIU/ORAS/COMUNA), col 1 = populația rezidentă.
RPL_COL_NUME = 0
RPL_COL_POP = 1

# Kontur (GeoPackage) — confirmat.
COL_KONTUR_POP = "population"
