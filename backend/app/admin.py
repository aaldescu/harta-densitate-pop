"""Upload date din local → prod. Protejat cu token (UPLOAD_TOKEN)."""
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, UploadFile

from . import db
from .config import settings

router = APIRouter()

# Doar aceste fișiere pot fi urcate (evită path traversal).
FISIERE_PERMISE = {"harta.duckdb", "tiles.pmtiles"}


def _verifica_token(token: str | None) -> None:
    if not settings.upload_token:
        raise HTTPException(status_code=403, detail="Upload dezactivat (UPLOAD_TOKEN nesetat).")
    if token != settings.upload_token:
        raise HTTPException(status_code=401, detail="Token invalid.")


@router.post("/admin/upload/{name}")
async def upload(name: str, file: UploadFile, x_upload_token: str = Header(default=None)) -> dict:
    _verifica_token(x_upload_token)
    if name not in FISIERE_PERMISE:
        raise HTTPException(status_code=400, detail=f"Fișier nepermis: {name}")

    dest = Path(settings.data_dir) / name
    tmp = dest.with_suffix(dest.suffix + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)

    total = 0
    with open(tmp, "wb") as f:
        while chunk := await file.read(1 << 20):  # 1 MB
            f.write(chunk)
            total += len(chunk)
    tmp.replace(dest)  # atomic

    # Dacă am înlocuit baza, reîncarc conexiunea DuckDB.
    if name == "harta.duckdb":
        db.reconnect()

    return {"ok": True, "fisier": name, "bytes": total, "date_incarcate": db.is_connected()}
