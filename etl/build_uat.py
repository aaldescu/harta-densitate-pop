"""Construiește tabelele `judet` și `uat`: geometrie + populație + densitate.

Sursele de populație (RPL, TEMPO) nu au cod SIRUTA — matching pe (județ, nume normalizat).
Densitatea = populația REZIDENTĂ (recensământ). „După domiciliu" (TEMPO) e stocată separat.
"""
import re

import geopandas as gpd
import pandas as pd

import config as C
from common import area_kmp, clasa_densitate, norm_nume, write_table

# Prefixe de nume care marchează un rând-UAT în RPL (restul sunt totaluri de județ).
_RPL_PREFIXE_UAT = ("MUNICIPIUL", "MUNICIPIU", "ORASUL", "ORAS", "COMUNA", "SECTORUL", "SECTOR")

_RE_SECTOR = re.compile(r"SECTOR(?:UL)?\s*([1-6])")


def _cheie(judet: str, nume: str, strip_prefix: bool) -> str:
    # Sectoarele Bucureștiului: apar diferit în geometrie ("București Sectorul 1")
    # față de sursele de populație ("SECTORUL 1"). Le canonizăm indiferent de context.
    m = _RE_SECTOR.search(norm_nume(nume))
    if m:
        return "BUCURESTI|SECTOR " + m.group(1)
    return norm_nume(judet) + "|" + norm_nume(nume, strip_prefix=strip_prefix)


def _to_int(v) -> int | None:
    try:
        return int(float(str(v).replace(" ", "").replace(".", "").replace(",", "")))
    except (ValueError, TypeError):
        return None


# --- Recensământ 2021 (rezidentă) ------------------------------------------
def parse_rpl() -> pd.DataFrame | None:
    """XLSX cu antet multi-rând, fără SIRUTA. Rânduri-UAT au prefix de tip;
    rândurile fără prefix sunt totaluri de județ (dau contextul județului)."""
    if not C.RPL_FILE.exists():
        print("  (recensământ lipsește — sar peste RPL)")
        return None
    df = pd.read_excel(C.RPL_FILE, header=None, dtype=str)

    judet_curent = None
    randuri = []
    for _, r in df.iterrows():
        nume = str(r[C.RPL_COL_NUME]).strip() if pd.notna(r[C.RPL_COL_NUME]) else ""
        if not nume or nume.upper() in ("A", "NAN"):
            continue
        pop = _to_int(r[C.RPL_COL_POP])
        primul = norm_nume(nume).split(" ")[0]
        if primul in _RPL_PREFIXE_UAT:
            if pop is not None and judet_curent:
                randuri.append({"_key": _cheie(judet_curent, nume, True), "populatie": pop})
        elif pop is not None:
            # Rând fără prefix și cu populație numerică = total județ → context.
            judet_curent = nume
    out = pd.DataFrame(randuri).drop_duplicates("_key")
    print(f"  RPL: {len(out)} UAT-uri cu populație rezidentă.")
    return out


# --- TEMPO POP107D (după domiciliu) ----------------------------------------
def parse_tempo() -> pd.DataFrame | None:
    if not C.TEMPO_FILE.exists():
        print("  (POP107 lipsește — sar peste TEMPO)")
        return None
    # Separator auto (TEMPO poate exporta cu , sau ;).
    df = pd.read_csv(C.TEMPO_FILE, sep=None, engine="python", dtype=str)
    df = df[
        (df[C.COL_TEMPO_SEXE].str.strip().str.upper() == "TOTAL")
        & (df[C.COL_TEMPO_VARSTA].str.strip().str.upper() == "TOTAL")
        & (df[C.COL_TEMPO_LOC].str.strip().str.upper() != "TOTAL")
        & (df[C.COL_TEMPO_JUDET].str.strip().str.upper() != "TOTAL")
    ].copy()
    df["an"] = df[C.COL_TEMPO_AN].str.extract(r"(\d{4})").astype("Int64")
    df["populatie_domiciliu"] = df[C.COL_TEMPO_VAL].apply(_to_int)
    # Cel mai recent an per localitate.
    df = df.sort_values("an").groupby(
        [C.COL_TEMPO_JUDET, C.COL_TEMPO_LOC], as_index=False
    ).last()
    df["_key"] = df.apply(lambda x: _cheie(x[C.COL_TEMPO_JUDET], x[C.COL_TEMPO_LOC], True), axis=1)
    out = df[["_key", "populatie_domiciliu", "an"]].rename(columns={"an": "an_domiciliu"})
    out = out.drop_duplicates("_key")
    print(f"  TEMPO: {len(out)} localități după domiciliu (an {out['an_domiciliu'].max()}).")
    return out


# --- UAT --------------------------------------------------------------------
_TIP_MAP = {
    "Comuna": "comuna",
    "Oras": "oras",
    "Municipiu, altul decat resedinta de judet": "municipiu",
    "Municipiu resedinta de judet": "municipiu",
    "Sectoarele municipiului Bucuresti": "sector",
}


def build_uat() -> None:
    print("UAT: încarc geometrii...")
    gdf = gpd.read_file(C.UAT_FILE)
    gdf = gdf.rename(
        columns={
            C.COL_UAT_SIRUTA: "siruta",
            C.COL_UAT_NUME: "nume_raw",
            C.COL_UAT_TIP: "natlev",
            C.COL_UAT_JUDET: "judet_cod",
        }
    )
    gdf["siruta"] = gdf["siruta"].astype("Int64").astype(str)
    gdf["nume"] = gdf["nume_raw"].astype(str).str.title()  # display curat
    gdf["tip"] = gdf["natlev"].map(_TIP_MAP).fillna("uat")
    # Cheia de matching folosește NUMELE județului (coloana 'county'), nu mnemonicul.
    gdf["_key"] = gdf.apply(lambda x: _cheie(x["county"], x["nume_raw"], False), axis=1)

    print("UAT: încarc populația (RPL rezidentă + TEMPO domiciliu)...")
    rpl = parse_rpl()
    tempo = parse_tempo()
    if rpl is None and tempo is None:
        raise FileNotFoundError("Lipsesc ambele surse de populație. Vezi download.py.")

    if rpl is not None:
        gdf = gdf.merge(rpl, on="_key", how="left")
        gdf["sursa"] = "RPL2021"
        gdf["an_sursa"] = 2021
    else:
        gdf["populatie"] = pd.NA
        gdf["sursa"] = None
        gdf["an_sursa"] = pd.NA

    if tempo is not None:
        gdf = gdf.merge(tempo, on="_key", how="left")
    else:
        gdf["populatie_domiciliu"] = pd.NA
        gdf["an_domiciliu"] = pd.NA

    _raporteaza_matching(gdf)

    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf["densitate"] = gdf["populatie"] / gdf["suprafata_kmp"]
    gdf["clasa_dens"] = gdf["densitate"].apply(clasa_densitate)
    for c in ["populatie", "an_sursa", "populatie_domiciliu", "an_domiciliu"]:
        gdf[c] = gdf[c].astype("Int64")

    gdf = gdf[
        ["siruta", "nume", "tip", "judet_cod", "populatie", "sursa", "an_sursa",
         "populatie_domiciliu", "an_domiciliu", "suprafata_kmp", "densitate",
         "clasa_dens", "geometry"]
    ]
    write_table(gdf, "uat")


def build_judet() -> None:
    print("Județe: încarc geometrii...")
    gdf = gpd.read_file(C.JUDET_FILE)
    gdf = gdf.rename(columns={"name": "nume", "mnemonic": "cod"})
    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf = gdf[["cod", "nume", "suprafata_kmp", "geometry"]]
    write_table(gdf, "judet")


def _raporteaza_matching(gdf: gpd.GeoDataFrame) -> None:
    total = len(gdf)
    fara = int(gdf["populatie"].isna().sum())
    print(f"  matching (județ+nume): {total} UAT, {fara} fără populație rezidentă.")
    if fara:
        exemple = gdf.loc[gdf["populatie"].isna(), ["nume", "judet_cod"]].head(8)
        print("  exemple nematchate:")
        for _, r in exemple.iterrows():
            print(f"    - {r['nume']} ({r['judet_cod']})")


if __name__ == "__main__":
    build_judet()
    build_uat()
    print("Gata: judet + uat.")
