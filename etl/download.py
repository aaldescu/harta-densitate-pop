"""Descarcă sursele de date în data/.

Unele surse au URL direct (Kontur pe HDX), altele necesită pași manuali
(geo-spatial.org, INS TEMPO, recensământ). Scriptul le automatizează pe cele
posibile și afișează instrucțiuni pentru restul.
"""
import gzip
import shutil
import sys

import requests

import config as C

# Limite administrative — geo-spatial.org (URL direct, fără auth).
GEO_BASE = "https://services.geo-spatial.org/data/administrative_boundaries"
UAT_URL = f"{GEO_BASE}/lau/ro_admin_lau_polygon.gpkg"
JUDET_URL = f"{GEO_BASE}/county/ro_admin_county_polygon.gpkg"

# Kontur România — URL-ul conține data ediției; verifică ultima ediție pe HDX:
# https://data.humdata.org/dataset/kontur-population-romania
# (ediția 20231101 confirmată disponibilă)
KONTUR_URL = (
    "https://geodata-eu-central-1-kontur-public.s3.eu-central-1.amazonaws.com/"
    "kontur_datasets/kontur_population_RO_20231101.gpkg.gz"
)


def _download(url: str, dest, decompress_gz: bool = False) -> None:
    print(f"Descarc {url} ...")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    if decompress_gz:
        with gzip.open(tmp, "rb") as fi, open(dest, "wb") as fo:
            shutil.copyfileobj(fi, fo)
        tmp.unlink()
    else:
        tmp.rename(dest)
    print(f"  → {dest}")


def download_boundaries() -> None:
    _download(UAT_URL, C.UAT_FILE)
    _download(JUDET_URL, C.JUDET_FILE)


def download_kontur() -> None:
    _download(KONTUR_URL, C.KONTUR_FILE, decompress_gz=True)


OSM_URL = "https://download.geofabrik.de/europe/romania-latest.osm.pbf"


def download_osm() -> None:
    _download(OSM_URL, C.OSM_PBF)


MANUAL = """
Surse rămase cu descărcare MANUALĂ (portaluri interactive — salvează în data/):

1. Populație anuală pe UAT — INS TEMPO-Online, seria POP107
   http://statistici.insse.ro:8077/tempo-online/  → Populație și structură demografică
   → matricea POP107D „Populația după domiciliu, pe localități"
   → selectează: toate localitățile + ultimul an → Export CSV ca data/pop107.csv
   Coloane așteptate în config: siruta, populatie, an (ajustează COL_TEMPO_* dacă diferă)

2. Recensământ 2021 (referință) — recensamantromania.ro / INS
   https://www.recensamantromania.ro/rezultate-rpl-2021/rezultate-definitive/
   → tabelul cu populația rezidentă pe UAT → salvează ca data/rpl2021.xlsx
   Coloane așteptate: siruta, populatie_rezidenta (ajustează COL_RPL_*)
"""


if __name__ == "__main__":
    args = sys.argv[1:]
    do_all = not args
    if do_all or "--boundaries" in args:
        download_boundaries()
    if do_all or "--kontur" in args:
        try:
            download_kontur()
        except Exception as e:  # noqa: BLE001
            print(f"Kontur eșuat ({e}). Verifică ediția curentă pe HDX.")
    if do_all or "--osm" in args:
        try:
            download_osm()
        except Exception as e:  # noqa: BLE001
            print(f"OSM eșuat ({e}).")
    print(MANUAL)
