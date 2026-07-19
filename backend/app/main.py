from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import db
from .admin import router as admin_router
from .catchment import router as catchment_router
from .config import settings
from .search import router as search_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    yield
    db.disconnect()


app = FastAPI(title="Harta densitate populație — API", version="0.2", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"]
)

app.include_router(search_router)
app.include_router(catchment_router)
app.include_router(admin_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "date_incarcate": db.is_connected()}


@app.get("/tiles.pmtiles")
async def pmtiles():
    """Fișierul PMTiles (MapLibre îl citește prin cereri HTTP Range)."""
    return FileResponse(settings.pmtiles_path, media_type="application/octet-stream")


@app.get("/area/uat/{siruta}")
async def area_uat(siruta: str) -> dict:
    cur = db.cursor()
    row = cur.execute(
        """
        SELECT siruta, nume, tip, judet_cod, populatie, sursa, an_sursa,
               populatie_domiciliu, an_domiciliu, suprafata_kmp, densitate, clasa_dens
        FROM uat WHERE siruta = ?
        """,
        [siruta],
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="UAT inexistent")
    keys = ["siruta", "nume", "tip", "judet_cod", "populatie", "sursa", "an_sursa",
            "populatie_domiciliu", "an_domiciliu", "suprafata_kmp", "densitate", "clasa_dens"]
    return dict(zip(keys, row))


@app.get("/stats/judet/{cod}")
async def stats_judet(cod: str) -> dict:
    cur = db.cursor()
    jud = cur.execute(
        "SELECT cod, nume, populatie, suprafata_kmp, densitate FROM judet WHERE cod = ?",
        [cod],
    ).fetchone()
    if jud is None:
        raise HTTPException(status_code=404, detail="Județ inexistent")
    top = cur.execute(
        """SELECT siruta, nume, tip, populatie, densitate FROM uat WHERE judet_cod = ?
           ORDER BY densitate DESC NULLS LAST LIMIT 10""",
        [cod],
    ).fetchall()
    jk = ["cod", "nume", "populatie", "suprafata_kmp", "densitate"]
    tk = ["siruta", "nume", "tip", "populatie", "densitate"]
    return {"judet": dict(zip(jk, jud)), "top_comune": [dict(zip(tk, r)) for r in top]}
