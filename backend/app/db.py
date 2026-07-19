"""Conexiune DuckDB read-only. Tolerantă dacă fișierul lipsește (se urcă via upload)."""
import os

import duckdb

from .config import settings

_con: duckdb.DuckDBPyConnection | None = None


def connect() -> None:
    """Conectează dacă fișierul există; altfel rămâne neconectat (fără crash)."""
    global _con
    if _con is None and os.path.exists(settings.duckdb_path):
        _con = duckdb.connect(settings.duckdb_path, read_only=True)
        # INSTALL (nu doar LOAD) — containerul poate să nu aibă extensia în cache.
        _con.execute("INSTALL spatial; LOAD spatial;")


def reconnect() -> None:
    """Reîncarcă baza (după un upload nou al fișierului)."""
    global _con
    if _con is not None:
        _con.close()
        _con = None
    connect()


def disconnect() -> None:
    global _con
    if _con is not None:
        _con.close()
        _con = None


def is_connected() -> bool:
    return _con is not None


def cursor() -> duckdb.DuckDBPyConnection:
    if _con is None:
        raise RuntimeError("Baza de date nu e încărcată (urcă harta.duckdb via /admin/upload).")
    return _con.cursor()
