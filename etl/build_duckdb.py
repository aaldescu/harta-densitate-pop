"""Construiește baza DuckDB (căutare + interogări spațiale) și exportă GeoJSON
pentru tiles. Fără server — totul în fișiere.

Reproiectarea se face cu ogr2ogr (GDAL, robust). DuckDB nu face ST_Transform
(instabil pe Stereo70). Aria se calculează pe geometria în metri (Stereo70/EPSG:3844);
geometria de afișare e în EPSG:4326.

Ieșiri: data/harta.duckdb, data/uat.geojson, data/hex.geojson
"""
import subprocess

import duckdb

import config as C
from common import cheie, titlu_ro
from populatie import parse_rpl, parse_tempo

_CLASA_SQL = """
  CASE WHEN densitate IS NULL THEN NULL
       WHEN densitate < 10   THEN 0
       WHEN densitate < 50   THEN 1
       WHEN densitate < 100  THEN 2
       WHEN densitate < 500  THEN 3
       WHEN densitate < 1500 THEN 4
       WHEN densitate < 5000 THEN 5
       ELSE 6 END
"""

_TIP_MAP = {
    "Comuna": "comuna",
    "Oras": "oras",
    "Municipiu, altul decat resedinta de judet": "municipiu",
    "Municipiu resedinta de judet": "municipiu",
    "Sectoarele municipiului Bucuresti": "sector",
}


def _ogr(src, dst, srs: str) -> None:
    if dst.exists():
        return
    print(f"  ogr2ogr {src.name} → {dst.name} ({srs})")
    subprocess.run(
        ["ogr2ogr", "-f", "GPKG", "-t_srs", srs, str(dst), str(src)],
        check=True, capture_output=True,
    )


def reproject() -> None:
    print("Reproiectare (ogr2ogr)...")
    _ogr(C.UAT_FILE, C.UAT_4326, "EPSG:4326")
    _ogr(C.JUDET_FILE, C.JUDET_4326, "EPSG:4326")
    _ogr(C.KONTUR_FILE, C.KONTUR_4326, "EPSG:4326")
    _ogr(C.KONTUR_FILE, C.KONTUR_3844, "EPSG:3844")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(C.DUCKDB_FILE))
    con.execute("INSTALL spatial; LOAD spatial;")
    con.create_function("key_geo", lambda j, n: cheie(j or "", n or "", False), ["VARCHAR", "VARCHAR"], "VARCHAR")
    con.create_function("titlu", lambda s: titlu_ro(s), ["VARCHAR"], "VARCHAR")
    con.create_function("tipmap", lambda s: _TIP_MAP.get(s, "uat"), ["VARCHAR"], "VARCHAR")
    return con


def build_judet(con) -> None:
    print("Județe...")
    con.execute(f"""
        CREATE OR REPLACE TABLE judet AS
        WITH disp AS (SELECT countyId, name, mnemonic, geometry AS geom FROM st_read('{C.JUDET_4326}')),
             area AS (SELECT countyId, ST_Area(geometry)/1e6 AS suprafata_kmp FROM st_read('{C.JUDET_FILE}'))
        SELECT disp.mnemonic AS cod, disp.name AS nume, area.suprafata_kmp,
               CAST(NULL AS INTEGER) AS populatie, CAST(NULL AS DOUBLE) AS densitate,
               disp.geom AS geom
        FROM disp JOIN area USING (countyId);
    """)
    print("  →", con.sql("SELECT count(*) FROM judet").fetchone()[0], "județe")


def build_uat(con) -> None:
    print("UAT...")
    con.execute(f"""
        CREATE OR REPLACE TABLE uat AS
        WITH disp AS (SELECT natCode, name, natLevName, countyMn, county, geometry AS geom FROM st_read('{C.UAT_4326}')),
             area AS (SELECT natCode, ST_Area(geometry)/1e6 AS suprafata_kmp FROM st_read('{C.UAT_FILE}'))
        SELECT
            CAST(disp.natCode AS VARCHAR) AS siruta,
            titlu(disp.name) AS nume,
            tipmap(disp.natLevName) AS tip,
            disp.countyMn AS judet_cod,
            key_geo(disp.county, disp.name) AS _key,
            area.suprafata_kmp,
            CAST(NULL AS BIGINT) AS populatie,
            CAST(NULL AS VARCHAR) AS sursa,
            CAST(NULL AS SMALLINT) AS an_sursa,
            CAST(NULL AS BIGINT) AS populatie_domiciliu,
            CAST(NULL AS SMALLINT) AS an_domiciliu,
            CAST(NULL AS DOUBLE) AS densitate,
            CAST(NULL AS SMALLINT) AS clasa_dens,
            disp.geom AS geom
        FROM disp JOIN area USING (natCode);
    """)
    _atribuie_populatie(con)  # populație oficială (RPL/TEMPO) dacă e disponibilă
    n = con.sql("SELECT count(*) FROM uat").fetchone()[0]
    ofic = con.sql("SELECT count(*) FROM uat WHERE populatie IS NOT NULL").fetchone()[0]
    print(f"  → {n} UAT ({ofic} cu populație oficială)")


def _atribuie_populatie(con) -> None:
    rpl = parse_rpl()
    tempo = parse_tempo()
    if rpl is not None:
        con.register("rpl_df", rpl)
        con.execute("""
            UPDATE uat SET populatie = r.populatie, sursa = 'RPL2021', an_sursa = 2021
            FROM rpl_df r WHERE uat._key = r._key
        """)
    if tempo is not None:
        con.register("tempo_df", tempo)
        con.execute("""
            UPDATE uat SET populatie_domiciliu = t.populatie_domiciliu, an_domiciliu = t.an_domiciliu
            FROM tempo_df t WHERE uat._key = t._key
        """)


def build_hex(con) -> None:
    print("Hexagoane Kontur...")
    con.execute(f"""
        CREATE OR REPLACE TABLE hex_400m AS
        WITH disp AS (SELECT h3, population AS populatie, geom FROM st_read('{C.KONTUR_4326}')),
             area AS (SELECT h3, ST_Area(geom)/1e6 AS arie_kmp FROM st_read('{C.KONTUR_3844}'))
        SELECT disp.h3, disp.populatie, area.arie_kmp,
               disp.populatie / area.arie_kmp AS densitate,
               CAST(NULL AS VARCHAR) AS uat_siruta,
               disp.geom AS geom
        FROM disp JOIN area USING (h3);
    """)
    con.execute("ALTER TABLE hex_400m ADD COLUMN clasa_dens SMALLINT")
    con.execute(f"UPDATE hex_400m SET clasa_dens = ({_CLASA_SQL})")
    n = con.sql("SELECT count(*) FROM hex_400m").fetchone()[0]
    mx = con.sql("SELECT max(densitate) FROM hex_400m").fetchone()[0]
    print(f"  → {n} hexagoane, densitate max {mx:,.0f} loc/km²")


def fill_from_kontur(con) -> None:
    """Atribuie fiecărui hexagon UAT-ul care îl conține și, pentru UAT-urile fără
    populație oficială, estimează populația = suma hexagoanelor Kontur din interior."""
    print("Agregare hexagon → UAT (point-in-polygon)...")
    con.execute("CREATE INDEX IF NOT EXISTS idx_uat_geom ON uat USING RTREE (geom)")
    con.execute("""
        CREATE TEMP TABLE hex_map AS
        SELECT h.h3, u.siruta
        FROM hex_400m h JOIN uat u ON ST_Contains(u.geom, ST_Centroid(h.geom))
    """)
    con.execute("UPDATE hex_400m h SET uat_siruta = m.siruta FROM hex_map m WHERE h.h3 = m.h3")
    # Populație UAT din Kontur, doar unde nu avem cifră oficială.
    con.execute("""
        UPDATE uat SET populatie = k.pop, sursa = 'KONTUR', an_sursa = 2023
        FROM (SELECT uat_siruta, ROUND(SUM(populatie)) AS pop FROM hex_400m
              WHERE uat_siruta IS NOT NULL GROUP BY uat_siruta) k
        WHERE uat.siruta = k.uat_siruta AND uat.populatie IS NULL
    """)
    con.execute("UPDATE uat SET densitate = populatie / suprafata_kmp WHERE populatie IS NOT NULL")
    con.execute(f"UPDATE uat SET clasa_dens = ({_CLASA_SQL})")
    k = con.sql("SELECT count(*) FROM uat WHERE sursa='KONTUR'").fetchone()[0]
    tot = con.sql("SELECT SUM(populatie) FROM uat").fetchone()[0]
    print(f"  → {k} UAT cu populație modelată Kontur; total țară {tot:,.0f}")


def export_geojson(con) -> None:
    print("Export GeoJSON pentru tiles...")
    con.execute(f"""
        COPY (SELECT siruta, nume, tip, judet_cod, populatie, densitate, clasa_dens, geom FROM uat)
        TO '{C.UAT_GEOJSON}' WITH (FORMAT GDAL, DRIVER 'GeoJSON');
    """)
    con.execute(f"""
        COPY (SELECT h3, populatie, densitate, clasa_dens, geom FROM hex_400m)
        TO '{C.HEX_GEOJSON}' WITH (FORMAT GDAL, DRIVER 'GeoJSON');
    """)
    print(f"  → {C.UAT_GEOJSON.name}, {C.HEX_GEOJSON.name}")


def main() -> None:
    reproject()
    con = _connect()
    build_judet(con)
    build_uat(con)
    build_hex(con)
    fill_from_kontur(con)
    export_geojson(con)
    con.close()
    print("Gata: harta.duckdb + GeoJSON.")


if __name__ == "__main__":
    main()
