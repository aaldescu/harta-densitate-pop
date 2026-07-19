"""Configurare ETL: căi, DB, proiecții, maparea coloanelor din sursele reale.

IMPORTANT: numele exacte ale coloanelor din fișierele descărcate (UAT, TEMPO, Kontur)
trebuie confirmate DUPĂ descărcare — vezi COL_* mai jos și ajustează dacă e nevoie.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# Încarcă .env din rădăcina proiectului (conține DATABASE_URL-ul bazei online).
load_dotenv(ROOT / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL nu e setat. Completează-l în .env (vezi .env.example)."
    )

# Proiecții
SRID_STORAGE = 3857   # stocare + tiles (Web Mercator)
SRID_AREA = 3844      # Stereo 70 — proiecție egal-arie oficială RO, pt. km²
SRID_WGS84 = 4326

# --- Fișiere sursă locale (după descărcare în data/) -----------------------
UAT_FILE = DATA_DIR / "uat.gpkg"              # limite UAT (geo-spatial.org)
JUDET_FILE = DATA_DIR / "judete.gpkg"         # limite județe (geo-spatial.org)
TEMPO_FILE = DATA_DIR / "pop107.csv"          # populație pe UAT (INS TEMPO POP107)
RPL_FILE = DATA_DIR / "rpl2021.xlsx"          # recensământ 2021 (referință)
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
