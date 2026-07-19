"""Construiește tabelul `hex_400m`: hexagoane Kontur H3 cu densitate + UAT-ul care le conține."""
import geopandas as gpd

import config as C
from common import area_kmp, clasa_densitate, engine, write_table


def build_hex() -> None:
    print("Hex: încarc Kontur H3 400m...")
    gdf = gpd.read_file(C.KONTUR_FILE)
    gdf = gdf.rename(columns={C.COL_KONTUR_POP: "populatie"})

    # Indexul H3: unele exporturi îl au ca 'h3', altele îl generăm din index.
    if "h3" not in gdf.columns:
        gdf["h3"] = [f"h{i}" for i in range(len(gdf))]

    gdf["arie_kmp"] = area_kmp(gdf)
    gdf["densitate"] = gdf["populatie"] / gdf["arie_kmp"]
    gdf["clasa_dens"] = gdf["densitate"].apply(clasa_densitate)
    gdf["uat_siruta"] = None  # completat mai jos, în DB (spatial join eficient)
    gdf = gdf[["h3", "populatie", "arie_kmp", "densitate", "clasa_dens", "uat_siruta", "geometry"]]

    write_table(gdf, "hex_400m")
    _atribuie_uat()


def _atribuie_uat() -> None:
    """Atribuie fiecărui hexagon UAT-ul care îi conține centroidul (spatial join în PostGIS)."""
    print("Hex: atribui UAT prin spatial join...")
    from sqlalchemy import text

    sql = text(
        """
        UPDATE hex_400m h
        SET uat_siruta = u.siruta
        FROM uat u
        WHERE ST_Contains(u.geom, ST_Centroid(h.geom));
        """
    )
    with engine().begin() as conn:
        conn.execute(sql)
    print("  → uat_siruta completat.")


if __name__ == "__main__":
    build_hex()
    print("Gata: hex_400m.")
