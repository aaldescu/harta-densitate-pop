"""Configurare ETL: căi, DB, proiecții, maparea coloanelor din sursele reale.

IMPORTANT: numele exacte ale coloanelor din fișierele descărcate (UAT, TEMPO, Kontur)
trebuie confirmate DUPĂ descărcare — vezi COL_* mai jos și ajustează dacă e nevoie.
"""
import os
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Conexiune DB (aceleași credențiale ca docker-compose).
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://harta:harta_dev@localhost:5432/harta"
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

# --- Maparea coloanelor (AJUSTEAZĂ după inspectarea fișierelor reale) -------
# Geometrie UAT
COL_UAT_SIRUTA = "natcode"     # cod SIRUTA în fișierul de geometrie
COL_UAT_NUME = "name"
COL_UAT_TIP = "type"
COL_UAT_JUDET = "countyMn"

# TEMPO POP107 (CSV)
COL_TEMPO_SIRUTA = "siruta"
COL_TEMPO_POP = "populatie"
COL_TEMPO_AN = "an"

# Recensământ 2021 (XLSX)
COL_RPL_SIRUTA = "siruta"
COL_RPL_POP = "populatie_rezidenta"

# Kontur (GeoPackage)
COL_KONTUR_POP = "population"
