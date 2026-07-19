"""Utilitare partajate ETL."""
import re
import unicodedata

import geopandas as gpd
from sqlalchemy import create_engine, text

from config import DATABASE_URL, SRID_AREA, SRID_STORAGE

# Prefixe de tip UAT care apar în sursele de populație (RPL, TEMPO), nu în geometrie.
_PREFIXE = ("MUNICIPIUL", "MUNICIPIU", "ORASUL", "ORAS", "COMUNA", "SECTORUL", "SECTOR")


def _fara_diacritice(s: str) -> str:
    # ă/â→a, î→i, ș/ş→s, ț/ţ→t prin descompunere Unicode + eliminarea semnelor.
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def norm_nume(s: str, strip_prefix: bool = False) -> str:
    """Normalizează un nume pentru matching: fără diacritice, majuscule, fără punctuație.

    strip_prefix=True elimină prefixul de tip (MUNICIPIUL/COMUNA/…) din sursele de populație.
    """
    if s is None:
        return ""
    s = _fara_diacritice(str(s)).upper()
    s = re.sub(r"[-.]", " ", s)          # cratime/puncte → spațiu
    s = re.sub(r"[^A-Z0-9 ]", "", s)     # restul punctuației
    s = re.sub(r"\s+", " ", s).strip()
    if strip_prefix:
        parts = s.split(" ", 1)
        if parts[0] in _PREFIXE and len(parts) > 1:
            s = parts[1].strip()
    return s


def engine():
    return create_engine(DATABASE_URL)


def area_kmp(gdf: gpd.GeoDataFrame) -> "gpd.GeoSeries":
    """Suprafață în km² calculată în proiecție egal-arie (Stereo 70)."""
    return gdf.to_crs(SRID_AREA).geometry.area / 1_000_000.0


def clasa_densitate(d: float) -> int | None:
    """Aceleași praguri ca funcția SQL clasa_densitate() — vezi db/init.sql."""
    if d is None:
        return None
    for i, prag in enumerate([10, 50, 100, 500, 1500, 5000]):
        if d < prag:
            return i
    return 6


def write_table(gdf: gpd.GeoDataFrame, table: str) -> None:
    """Scrie un GeoDataFrame în PostGIS (geometrie reproiectată la SRID_STORAGE)."""
    gdf = gdf.to_crs(SRID_STORAGE)
    eng = engine()
    with eng.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
    gdf.to_postgis(table, eng, if_exists="append", index=False)
    print(f"  → scris {len(gdf)} rânduri în {table}")
