"""Utilitare partajate ETL."""
import geopandas as gpd
from sqlalchemy import create_engine, text

from config import DATABASE_URL, SRID_AREA, SRID_STORAGE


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
