"""Faza 2 — analiză vad.
  2a: catchment pe rază + scor gravitațional (Σ pop·e^(−β·d)).
  2b: izocrone reale (X minute) via Valhalla → populație în interiorul izocronei.
"""
import json
import math

import httpx
from fastapi import APIRouter, HTTPException, Query

from . import db
from .config import settings

router = APIRouter()


@router.get("/catchment")
async def catchment(
    lat: float,
    lon: float,
    radius_km: float = Query(2.0, gt=0, le=30),
    beta: float = Query(0.5, ge=0, le=5),
) -> dict:
    radius_m = radius_km * 1000.0
    # Prefiltru bounding-box (ieftin) → apoi distanță sferică precisă.
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(0.2, math.cos(math.radians(lat))))

    sql = """
        WITH pt AS (SELECT ST_Point(?, ?) AS g),
        d AS (
            SELECT populatie,
                   ST_Distance_Sphere(ST_Centroid(geom), (SELECT g FROM pt)) / 1000.0 AS km
            FROM hex_400m
            WHERE ST_XMax(geom) >= ? AND ST_XMin(geom) <= ?
              AND ST_YMax(geom) >= ? AND ST_YMin(geom) <= ?
        )
        SELECT km, populatie FROM d
        WHERE km * 1000.0 <= ?
    """
    cur = db.cursor()
    rows = cur.execute(
        sql,
        [lon, lat, lon - dlon, lon + dlon, lat - dlat, lat + dlat, radius_m],
    ).fetchall()

    pop_total = 0.0
    scor = 0.0
    ring_pop: dict[int, float] = {}
    for km, pop in rows:
        p = pop or 0.0
        pop_total += p
        scor += p * math.exp(-beta * km)
        r = int(km)  # inel de 1 km
        ring_pop[r] = ring_pop.get(r, 0.0) + p

    rings = [
        {"de_la": r, "pana_la": r + 1, "populatie": round(ring_pop[r])}
        for r in sorted(ring_pop)
    ]
    return {
        "centru": {"lat": lat, "lon": lon},
        "raza_km": radius_km,
        "beta": beta,
        "populatie": round(pop_total),
        "scor_gravitational": round(scor),
        "nr_hexagoane": len(rows),
        "inele": rings,
    }


def _populatie_in_poligon(poligon_geojson: dict) -> tuple[float, int]:
    """Sumă populație Kontur pentru hexagoanele al căror centroid cade în poligon."""
    cur = db.cursor()
    row = cur.execute(
        """
        WITH poly AS (SELECT ST_GeomFromGeoJSON(?) AS g)
        SELECT COALESCE(SUM(populatie), 0), COUNT(*)
        FROM hex_400m, poly
        WHERE ST_Contains(poly.g, ST_Centroid(geom))
        """,
        [json.dumps(poligon_geojson)],
    ).fetchone()
    return float(row[0]), int(row[1])


@router.get("/catchment/isochrone")
async def catchment_isochrone(
    lat: float,
    lon: float,
    minutes: int = Query(10, gt=0, le=60),
    mode: str = Query("pedestrian", pattern="^(pedestrian|auto|bicycle)$"),
) -> dict:
    """Izocronă (X minute) via Valhalla + populația din interior."""
    payload = {
        "locations": [{"lat": lat, "lon": lon}],
        "costing": mode,
        "contours": [{"time": minutes}],
        "polygons": True,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            # POST cu body JSON (GET cu ?json= codează spațiile ca '+' → 400 la Valhalla).
            resp = await client.post(
                f"{settings.valhalla_url.rstrip('/')}/isochrone", json=payload
            )
    except httpx.HTTPError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Valhalla inaccesibil ({e}). Pornește-l: docker compose --profile routing up -d valhalla",
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502, detail=f"Valhalla a respins cererea ({resp.status_code}): {resp.text[:300]}"
        )
    fc = resp.json()

    feat = fc["features"][0]
    poly = feat["geometry"]
    populatie, nr = _populatie_in_poligon(poly)
    return {
        "centru": {"lat": lat, "lon": lon},
        "minute": minutes,
        "mod": mode,
        "populatie": round(populatie),
        "nr_hexagoane": nr,
        "izocrona": feat,  # GeoJSON pentru desenare pe hartă
    }


def _dist_km(lat1, lon1, lat2, lon2) -> float:
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return math.hypot(x, y) * 6371.0


@router.get("/huff")
async def huff(
    lat: float,
    lon: float,
    radius_km: float = Query(8.0, gt=0, le=30),
    beta: float = Query(2.0, ge=0.5, le=4),
    attractiveness: float = Query(1.0, gt=0),
) -> dict:
    """Model Huff — clienți estimați pentru un magazin nou la (lat,lon), ținând cont
    de concurența din OSM. Cota_i = (A_j/d_ij^β) / (A_j/d_ij^β + Σ_k A_k/d_ik^β)."""
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(0.2, math.cos(math.radians(lat))))
    cur = db.cursor()

    # Hexagoane (cerere de populație) în rază.
    hexe = cur.execute(
        """
        SELECT populatie, ST_Y(ST_Centroid(geom)), ST_X(ST_Centroid(geom))
        FROM hex_400m
        WHERE ST_XMax(geom) >= ? AND ST_XMin(geom) <= ?
          AND ST_YMax(geom) >= ? AND ST_YMin(geom) <= ?
        """,
        [lon - dlon, lon + dlon, lat - dlat, lat + dlat],
    ).fetchall()

    # Concurenți (POI) într-o rază puțin mai mare.
    m = 1.5
    comp = cur.execute(
        "SELECT lat, lon, nume, tip FROM poi WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
        [lat - dlat * m, lat + dlat * m, lon - dlon * m, lon + dlon * m],
    ).fetchall()
    competitori = [(c[0], c[1]) for c in comp]

    DMIN = 0.05  # km, evită împărțirea la zero
    clienti = 0.0
    pop_total = 0.0
    for pop, hlat, hlon in hexe:
        d_j = max(DMIN, _dist_km(lat, lon, hlat, hlon))
        if d_j > radius_km:
            continue
        p = pop or 0.0
        pop_total += p
        attr_j = attractiveness / (d_j ** beta)
        attr_conc = 0.0
        for clat, clon in competitori:
            dk = max(DMIN, _dist_km(clat, clon, hlat, hlon))
            attr_conc += 1.0 / (dk ** beta)
        cota = attr_j / (attr_j + attr_conc)
        clienti += p * cota

    return {
        "centru": {"lat": lat, "lon": lon},
        "raza_km": radius_km,
        "beta": beta,
        "clienti_estimati": round(clienti),
        "populatie_totala": round(pop_total),
        "cota_medie": round(clienti / pop_total, 3) if pop_total else 0,
        "nr_concurenti": len(competitori),
        "concurenti": [
            {"lat": c[0], "lon": c[1], "nume": c[2], "tip": c[3]} for c in comp
        ],
    }
