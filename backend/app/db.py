"""Conexiune DuckDB read-only. Fiecare request folosește un cursor separat."""
import duckdb

from .config import settings

_con: duckdb.DuckDBPyConnection | None = None


def connect() -> None:
    global _con
    if _con is None:
        _con = duckdb.connect(settings.duckdb_path, read_only=True)
        _con.execute("LOAD spatial;")


def disconnect() -> None:
    global _con
    if _con is not None:
        _con.close()
        _con = None


def cursor() -> duckdb.DuckDBPyConnection:
    """Cursor izolat (thread-safe) pentru un request."""
    if _con is None:
        raise RuntimeError("DuckDB neinițializat.")
    return _con.cursor()
