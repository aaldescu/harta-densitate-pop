"""Construiește tabelele `judet` și `uat`: geometrie + populație + densitate."""
import geopandas as gpd
import pandas as pd

import config as C
from common import area_kmp, clasa_densitate, write_table


def load_populatie() -> pd.DataFrame:
    """Populația pe UAT: TEMPO POP107 ca sursă principală, RPL2021 ca fallback."""
    tempo = pd.read_csv(C.TEMPO_FILE, dtype={C.COL_TEMPO_SIRUTA: str})
    tempo = tempo.rename(
        columns={
            C.COL_TEMPO_SIRUTA: "siruta",
            C.COL_TEMPO_POP: "populatie",
            C.COL_TEMPO_AN: "an_sursa",
        }
    )
    # Cel mai recent an per SIRUTA.
    tempo = tempo.sort_values("an_sursa").groupby("siruta", as_index=False).last()
    tempo["sursa"] = "TEMPO"

    rpl = pd.read_excel(C.RPL_FILE, dtype={C.COL_RPL_SIRUTA: str})
    rpl = rpl.rename(
        columns={C.COL_RPL_SIRUTA: "siruta", C.COL_RPL_POP: "populatie_rpl"}
    )[["siruta", "populatie_rpl"]]

    pop = tempo.merge(rpl, on="siruta", how="outer")
    # Fallback: dacă lipsește TEMPO, folosește recensământul.
    lipsa = pop["populatie"].isna()
    pop.loc[lipsa, "populatie"] = pop.loc[lipsa, "populatie_rpl"]
    pop.loc[lipsa, "sursa"] = "RPL2021"
    pop.loc[lipsa, "an_sursa"] = 2021
    return pop


def build_uat() -> None:
    print("UAT: încarc geometrii...")
    gdf = gpd.read_file(C.UAT_FILE)
    gdf = gdf.rename(
        columns={
            C.COL_UAT_SIRUTA: "siruta",
            C.COL_UAT_NUME: "nume",
            C.COL_UAT_TIP: "tip",
            C.COL_UAT_JUDET: "judet_cod",
        }
    )
    gdf["siruta"] = gdf["siruta"].astype(str)
    gdf = gdf[["siruta", "nume", "tip", "judet_cod", "geometry"]]

    print("UAT: încarc populația (TEMPO + RPL)...")
    pop = load_populatie()

    gdf = gdf.merge(pop, on="siruta", how="left")
    _raporteaza_matching(gdf)

    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf["densitate"] = gdf["populatie"] / gdf["suprafata_kmp"]
    gdf["clasa_dens"] = gdf["densitate"].apply(clasa_densitate)
    gdf["populatie"] = gdf["populatie"].astype("Int64")
    gdf["populatie_rpl"] = gdf["populatie_rpl"].astype("Int64")
    gdf["an_sursa"] = gdf["an_sursa"].astype("Int64")

    write_table(gdf, "uat")


def build_judet() -> None:
    print("Județe: încarc geometrii...")
    gdf = gpd.read_file(C.JUDET_FILE)
    # Presupune coloane 'name'/'mnemonic'; ajustează după fișierul real.
    cols = {c.lower(): c for c in gdf.columns}
    gdf = gdf.rename(columns={cols.get("name", "name"): "nume"})
    if "cod" not in gdf.columns:
        gdf["cod"] = gdf.get("mnemonic", gdf["nume"].str[:2].str.upper())
    gdf["suprafata_kmp"] = area_kmp(gdf)
    gdf = gdf[["cod", "nume", "suprafata_kmp", "geometry"]]
    write_table(gdf, "judet")


def _raporteaza_matching(gdf: gpd.GeoDataFrame) -> None:
    total = len(gdf)
    fara_pop = int(gdf["populatie"].isna().sum())
    print(f"  matching SIRUTA: {total} UAT, {fara_pop} fără populație.")
    if fara_pop:
        exemple = gdf.loc[gdf["populatie"].isna(), "nume"].head(5).tolist()
        print(f"  exemple fără populație: {exemple}")


if __name__ == "__main__":
    build_judet()
    build_uat()
    print("Gata: judet + uat.")
