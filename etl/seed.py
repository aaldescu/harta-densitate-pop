"""Populează DB cu date SINTETICE de test — ca stack-ul (DB→backend→frontend)
să meargă end-to-end înainte de a descărca sursele reale (sute de MB).

NU sunt date reale. Rulează după ce DB e pornit:  python seed.py
"""
import geopandas as gpd
import numpy as np
from shapely.geometry import Polygon, box

from common import area_kmp, clasa_densitate, engine, write_table
from config import SRID_WGS84

# Câteva orașe reale (lon, lat, populație, densitate țintă mare).
ORASE = [
    ("179132", "București", "municipiu", "B", 26.10, 44.43, 1_716_961),
    ("54975", "Cluj-Napoca", "municipiu", "CJ", 23.60, 46.77, 286_598),
    ("54247", "Timișoara", "municipiu", "TM", 21.23, 45.75, 250_849),
    ("38394", "Iași", "municipiu", "IS", 27.60, 47.16, 271_692),
    ("54150", "Constanța", "municipiu", "CT", 28.65, 44.18, 263_707),
]


def _square(lon: float, lat: float, half: float = 0.05) -> Polygon:
    return box(lon - half, lat - half, lon + half, lat + half)


def seed_judet() -> None:
    rows = []
    for _, _, _, cod, lon, lat, _ in ORASE:
        rows.append({"cod": cod, "nume": f"Județ {cod}", "geometry": _square(lon, lat, 0.25)})
    gdf = gpd.GeoDataFrame(rows, crs=SRID_WGS84)
    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf["populatie"] = None
    gdf["densitate"] = None
    write_table(gdf, "judet")


def seed_uat() -> None:
    rows = []
    for siruta, nume, tip, cod, lon, lat, pop in ORASE:
        rows.append(
            {
                "siruta": siruta,
                "nume": nume,
                "tip": tip,
                "judet_cod": cod,
                "populatie": pop,
                "sursa": "SEED",
                "an_sursa": 2021,
                "populatie_domiciliu": int(pop * 1.14),
                "an_domiciliu": 2025,
                "geometry": _square(lon, lat, 0.05),
            }
        )
    gdf = gpd.GeoDataFrame(rows, crs=SRID_WGS84)
    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf["densitate"] = gdf["populatie"] / gdf["suprafata_kmp"]
    gdf["clasa_dens"] = gdf["densitate"].apply(clasa_densitate)
    write_table(gdf, "uat")


def seed_hex() -> None:
    """Grilă de pătrățele în jurul fiecărui oraș, cu populație descrescătoare de la centru."""
    rng = np.random.default_rng(42)
    rows = []
    step = 0.01
    for siruta, _, _, _, lon0, lat0, pop in ORASE:
        for i in range(-6, 7):
            for j in range(-6, 7):
                lon, lat = lon0 + i * step, lat0 + j * step
                dist = np.hypot(i, j)
                base = max(0.0, pop / 20000 * np.exp(-dist / 3))
                p = float(base * (0.7 + 0.6 * rng.random()))
                rows.append(
                    {
                        "h3": f"{siruta}_{i}_{j}",
                        "populatie": round(p, 1),
                        "uat_siruta": siruta,
                        "geometry": box(lon, lat, lon + step, lat + step),
                    }
                )
    gdf = gpd.GeoDataFrame(rows, crs=SRID_WGS84)
    gdf["arie_kmp"] = area_kmp(gdf)
    gdf["densitate"] = gdf["populatie"] / gdf["arie_kmp"]
    gdf["clasa_dens"] = gdf["densitate"].apply(clasa_densitate)
    gdf = gdf[["h3", "populatie", "arie_kmp", "densitate", "clasa_dens", "uat_siruta", "geometry"]]
    write_table(gdf, "hex_400m")


if __name__ == "__main__":
    print("Seed (date sintetice de test)...")
    seed_judet()
    seed_uat()
    seed_hex()
    print("Gata. Stack-ul poate fi testat end-to-end.")
