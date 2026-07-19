"""Vector tiles (MVT) generate direct din PostGIS cu ST_AsMVT."""
from fastapi import APIRouter, HTTPException, Response

from .db import pool

router = APIRouter()

# Coloanele expuse în tile, per strat.
LAYERS = {
    "uat": {
        "table": "uat",
        "columns": "siruta, nume, tip, judet_cod, populatie, densitate, clasa_dens",
    },
    "hex": {
        "table": "hex_400m",
        "columns": "h3, populatie, densitate, clasa_dens",
    },
}


@router.get("/tiles/{layer}/{z}/{x}/{y}.pbf")
async def get_tile(layer: str, z: int, x: int, y: int) -> Response:
    if layer not in LAYERS:
        raise HTTPException(status_code=404, detail=f"Strat necunoscut: {layer}")

    cfg = LAYERS[layer]
    # ST_TileEnvelope produce anvelopa tile-ului în EPSG:3857 (același ca geometriile).
    sql = f"""
        WITH bounds AS (
            SELECT ST_TileEnvelope($1, $2, $3) AS geom
        ),
        mvtgeom AS (
            SELECT
                ST_AsMVTGeom(t.geom, bounds.geom, 4096, 64, true) AS geom,
                {cfg['columns']}
            FROM {cfg['table']} t, bounds
            WHERE t.geom && bounds.geom
        )
        SELECT ST_AsMVT(mvtgeom.*, $4) FROM mvtgeom;
    """
    async with pool().acquire() as conn:
        tile = await conn.fetchval(sql, z, x, y, layer)

    if tile is None:
        # Tile gol — 204, harta nu desenează nimic acolo.
        return Response(status_code=204)

    return Response(
        content=bytes(tile),
        media_type="application/vnd.mapbox-vector-tile",
        headers={"Cache-Control": "public, max-age=86400"},
    )
