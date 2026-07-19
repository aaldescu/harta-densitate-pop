from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .search import router as search_router
from .tiles import router as tiles_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.disconnect()


app = FastAPI(title="Harta densitate populație — API", version="0.1", lifespan=lifespan)

# În dezvoltare frontend-ul rulează pe alt port (Vite). În producție se restrânge.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(tiles_router)
app.include_router(search_router)


@app.get("/health")
async def health() -> dict:
    async with db.pool().acquire() as conn:
        await conn.fetchval("SELECT 1")
    return {"status": "ok"}


@app.get("/area/uat/{siruta}")
async def area_uat(siruta: str) -> dict:
    """Detalii complete despre o comună (panoul lateral)."""
    sql = """
        SELECT siruta, nume, tip, judet_cod, populatie, sursa, an_sursa,
               populatie_domiciliu, an_domiciliu, suprafata_kmp, densitate, clasa_dens,
               ST_AsGeoJSON(ST_Envelope(ST_Transform(geom, 4326)))::json AS bbox
        FROM uat WHERE siruta = $1;
    """
    async with db.pool().acquire() as conn:
        row = await conn.fetchrow(sql, siruta)
    if row is None:
        raise HTTPException(status_code=404, detail="UAT inexistent")
    return dict(row)


@app.get("/stats/judet/{cod}")
async def stats_judet(cod: str) -> dict:
    """Sumar pe județ: totaluri + top comune după densitate."""
    async with db.pool().acquire() as conn:
        jud = await conn.fetchrow(
            "SELECT cod, nume, populatie, suprafata_kmp, densitate FROM judet WHERE cod = $1",
            cod,
        )
        if jud is None:
            raise HTTPException(status_code=404, detail="Județ inexistent")
        top = await conn.fetch(
            """
            SELECT siruta, nume, tip, populatie, densitate
            FROM uat WHERE judet_cod = $1
            ORDER BY densitate DESC NULLS LAST LIMIT 10
            """,
            cod,
        )
    return {"judet": dict(jud), "top_comune": [dict(r) for r in top]}
