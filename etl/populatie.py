"""Parsare surse de populație (RPL rezidentă, TEMPO după domiciliu).
Ambele fără SIRUTA → întorc DataFrame cu cheia de matching `_key`."""
import pandas as pd

import config as C
from common import cheie

_PREFIXE_UAT = ("MUNICIPIUL", "MUNICIPIU", "ORASUL", "ORAS", "COMUNA", "SECTORUL", "SECTOR")


def _to_int(v):
    try:
        return int(float(str(v).replace(" ", "").replace(".", "").replace(",", "")))
    except (ValueError, TypeError):
        return None


def parse_rpl() -> pd.DataFrame | None:
    """XLSX cu antet multi-rând, fără SIRUTA. Rânduri-UAT au prefix de tip;
    rândurile fără prefix = totaluri de județ (dau contextul)."""
    if not C.RPL_FILE.exists():
        print("  (recensământ lipsește — sar peste RPL)")
        return None
    from common import norm_nume
    df = pd.read_excel(C.RPL_FILE, header=None, dtype=str)
    judet = None
    rows = []
    for _, r in df.iterrows():
        nume = str(r[C.RPL_COL_NUME]).strip() if pd.notna(r[C.RPL_COL_NUME]) else ""
        if not nume or nume.upper() in ("A", "NAN"):
            continue
        pop = _to_int(r[C.RPL_COL_POP])
        if norm_nume(nume).split(" ")[0] in _PREFIXE_UAT:
            if pop is not None and judet:
                rows.append({"_key": cheie(judet, nume, True), "populatie": pop})
        elif pop is not None:
            judet = nume
    out = pd.DataFrame(rows).drop_duplicates("_key")
    if len(out) < 100:
        print(f"  RPL: doar {len(out)} rânduri-UAT — fișierul pare la nivel de JUDEȚ "
              "(tabel greșit). Îmi trebuie tabelul RPL pe localități. Sar peste RPL.")
        return None
    print(f"  RPL: {len(out)} UAT-uri cu populație rezidentă.")
    return out


def parse_tempo() -> pd.DataFrame | None:
    if not C.TEMPO_FILE.exists():
        print("  (POP107 lipsește — sar peste TEMPO)")
        return None
    df = pd.read_csv(C.TEMPO_FILE, sep=None, engine="python", dtype=str)
    df.columns = df.columns.str.strip()  # TEMPO pune spații în antet (" Sexe", " Judete"…)
    if df[C.COL_TEMPO_LOC].str.strip().str.upper().nunique() <= 1:
        print("  TEMPO: exportat doar la nivel de JUDEȚ (dimensiunea Localități "
              "neselectată). Sar peste TEMPO.")
        return None
    df = df[
        (df[C.COL_TEMPO_SEXE].str.strip().str.upper() == "TOTAL")
        & (df[C.COL_TEMPO_VARSTA].str.strip().str.upper() == "TOTAL")
        & (df[C.COL_TEMPO_LOC].str.strip().str.upper() != "TOTAL")
        & (df[C.COL_TEMPO_JUDET].str.strip().str.upper() != "TOTAL")
    ].copy()
    df["an"] = df[C.COL_TEMPO_AN].str.extract(r"(\d{4})").astype("Int64")
    df["populatie_domiciliu"] = df[C.COL_TEMPO_VAL].apply(_to_int)
    df = df.sort_values("an").groupby(
        [C.COL_TEMPO_JUDET, C.COL_TEMPO_LOC], as_index=False
    ).last()
    df["_key"] = df.apply(
        lambda x: cheie(x[C.COL_TEMPO_JUDET], x[C.COL_TEMPO_LOC], True), axis=1
    )
    out = df[["_key", "populatie_domiciliu", "an"]].rename(columns={"an": "an_domiciliu"})
    out = out.drop_duplicates("_key")
    print(f"  TEMPO: {len(out)} localități (an {out['an_domiciliu'].max()}).")
    return out
