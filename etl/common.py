"""Utilitare partajate ETL (pure Python — fără dependențe grele)."""
import re
import unicodedata

_PREFIXE = ("MUNICIPIUL", "MUNICIPIU", "ORASUL", "ORAS", "COMUNA", "SECTORUL", "SECTOR")
_RE_SECTOR = re.compile(r"SECTOR(?:UL)?\s*([1-6])")

# Praguri clase densitate (loc/km²), aceleași peste tot.
_PRAGURI = [10, 50, 100, 500, 1500, 5000]


def _fara_diacritice(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def norm_nume(s: str, strip_prefix: bool = False) -> str:
    """Normalizează un nume: fără diacritice, majuscule, fără punctuație.
    strip_prefix=True elimină prefixul de tip (MUNICIPIUL/COMUNA/…)."""
    if s is None:
        return ""
    s = _fara_diacritice(str(s)).upper()
    s = re.sub(r"[-.]", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if strip_prefix:
        parts = s.split(" ", 1)
        if parts[0] in _PREFIXE and len(parts) > 1:
            s = parts[1].strip()
    return s


def cheie(judet: str, nume: str, strip_prefix: bool) -> str:
    """Cheie de matching (județ|nume). Sectoarele Bucureștiului canonizate separat."""
    m = _RE_SECTOR.search(norm_nume(nume))
    if m:
        return "BUCURESTI|SECTOR " + m.group(1)
    return norm_nume(judet) + "|" + norm_nume(nume, strip_prefix=strip_prefix)


def clasa_densitate(d) -> int | None:
    if d is None:
        return None
    for i, prag in enumerate(_PRAGURI):
        if d < prag:
            return i
    return 6


def titlu_ro(s: str) -> str:
    """Curăță capitalizarea neregulată din sursă (ex. „NăSturelu" → „Năsturelu")."""
    return str(s).title() if s else ""
