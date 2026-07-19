"""Faza 2c — extrage POI-urile (magazine) din OSM în tabelul `poi` din DuckDB.
Sursă: extract Geofabrik România (data/romania.osm.pbf), citit cu DuckDB ST_ReadOSM.
Doar noduri (majoritatea magazinelor sunt mapate ca noduri)."""
import duckdb

import config as C


def build_poi() -> None:
    if not C.OSM_PBF.exists():
        raise FileNotFoundError(
            f"Lipsește {C.OSM_PBF.name}. Descarcă extract-ul RO:\n"
            "  curl -L https://download.geofabrik.de/europe/romania-latest.osm.pbf "
            f"-o {C.OSM_PBF}"
        )
    tipuri = "(" + ",".join(f"'{t}'" for t in C.POI_SHOP_TYPES) + ")"
    con = duckdb.connect(str(C.DUCKDB_FILE))
    con.execute("INSTALL spatial; LOAD spatial;")
    print("POI: extrag magazine din OSM...")
    con.execute(f"""
        CREATE OR REPLACE TABLE poi AS
        SELECT
            id,
            list_extract(tags['name'], 1) AS nume,
            list_extract(tags['shop'], 1) AS tip,
            lat, lon,
            ST_Point(lon, lat) AS geom
        FROM ST_ReadOSM('{C.OSM_PBF}')
        WHERE kind = 'node' AND list_extract(tags['shop'], 1) IN {tipuri};
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_poi_geom ON poi USING RTREE (geom)")
    n = con.sql("SELECT count(*) FROM poi").fetchone()[0]
    print(f"  → {n} POI-uri în tabelul `poi`")
    con.close()


if __name__ == "__main__":
    build_poi()
