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

# Kontur România — URL-ul conține data ediției; verifică ultima ediție pe HDX:
# https://data.humdata.org/dataset/kontur-population-romania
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


def download_kontur() -> None:
    _download(KONTUR_URL, C.KONTUR_FILE, decompress_gz=True)


MANUAL = """
Surse cu descărcare manuală (salvează în data/ cu numele din config.py):

1. Limite UAT + județe — geo-spatial.org
   https://geo-spatial.org/ghiduri/procesari-etl/administrative-boundaries/ro-admin-lau-polygon/
   → salvează ca data/uat.gpkg și data/judete.gpkg

2. Populație anuală pe UAT — INS TEMPO-Online, seria POP107
   http://statistici.insse.ro:8077/tempo-online/  (Populație → POP107)
   → export CSV ca data/pop107.csv

3. Recensământ 2021 (referință) — INS / recensamantromania.ro
   https://www.recensamantromania.ro/rezultate-rpl-2021/rezultate-definitive/
   → salvează tabelul cu populația rezidentă pe UAT ca data/rpl2021.xlsx

După descărcare: verifică numele coloanelor și ajustează COL_* în etl/config.py.
"""


if __name__ == "__main__":
    if "--kontur" in sys.argv or len(sys.argv) == 1:
        try:
            download_kontur()
        except Exception as e:  # noqa: BLE001
            print(f"Kontur eșuat ({e}). Verifică ediția curentă pe HDX.")
    print(MANUAL)
