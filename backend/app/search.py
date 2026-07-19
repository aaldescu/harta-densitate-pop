"""Căutare unificată: județ + comună (din DB) și stradă (prin geocoder OSM)."""
import httpx
from fastapi import APIRouter, Query

from .config import settings
from .db import pool

router = APIRouter()


@router.get("/search")
async def search(q: str = Query(..., min_length=2), limit: int = 8) -> dict:
    """Autocomplete grupat. Caută în paralel conceptual: județe, UAT, străzi."""
    q = q.strip()
    judete = await _search_judete(q, limit)
    uaturi = await _search_uat(q, limit)
    strazi = await _search_strazi(q, limit)
    return {"judete": judete, "comune": uaturi, "strazi": strazi}


async def _search_judete(q: str, limit: int) -> list[dict]:
    sql = """
        SELECT cod, nume, populatie, densitate,
               ST_AsGeoJSON(ST_Envelope(ST_Transform(geom, 4326)))::json AS bbox
        FROM judet
        WHERE nume ILIKE '%' || $1 || '%'
        ORDER BY similarity(nume, $1) DESC, nume
        LIMIT $2;
    """
    async with pool().acquire() as conn:
        rows = await conn.fetch(sql, q, limit)
    return [
        {
            "tip": "judet",
            "cod": r["cod"],
            "nume": r["nume"],
            "populatie": r["populatie"],
            "densitate": r["densitate"],
            "bbox": r["bbox"],
        }
        for r in rows
    ]


async def _search_uat(q: str, limit: int) -> list[dict]:
    sql = """
        SELECT siruta, nume, tip, judet_cod, populatie, densitate,
               ST_AsGeoJSON(ST_Envelope(ST_Transform(geom, 4326)))::json AS bbox
        FROM uat
        WHERE nume ILIKE '%' || $1 || '%'
        ORDER BY similarity(nume, $1) DESC, populatie DESC NULLS LAST
        LIMIT $2;
    """
    async with pool().acquire() as conn:
        rows = await conn.fetch(sql, q, limit)
    return [
        {
            "tip": "uat",
            "subtip": r["tip"],
            "siruta": r["siruta"],
            "nume": r["nume"],
            "judet_cod": r["judet_cod"],
            "populatie": r["populatie"],
            "densitate": r["densitate"],
            "bbox": r["bbox"],
        }
        for r in rows
    ]


async def _search_strazi(q: str, limit: int) -> list[dict]:
    """Geocoding prin Nominatim/Photon. Întoarce puncte (lat/lon) pentru străzi/adrese."""
    url = f"{settings.geocoder_url.rstrip('/')}/search"
    params = {
        "q": q,
        "format": "jsonv2",
        "countrycodes": settings.geocoder_countrycodes,
        "limit": limit,
        "addressdetails": 1,
    }
    headers = {"User-Agent": settings.geocoder_user_agent}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        # Geocoderul indisponibil nu trebuie să pice toată căutarea.
        return []

    rezultate = []
    for item in data:
        cat = item.get("category") or item.get("class")
        # Ne interesează străzi și adrese, nu granițe administrative (le avem deja din DB).
        if cat in ("highway", "place", "building") or item.get("addresstype") in (
            "road",
            "residential",
            "house_number",
        ):
            rezultate.append(
                {
                    "tip": "strada",
                    "nume": item.get("display_name"),
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                }
            )
    return rezultate


@router.get("/area/at")
async def area_at(lat: float, lon: float) -> dict:
    """Ce UAT + ce hexagon conține punctul (după selectarea unei străzi)."""
    sql = """
        SELECT siruta, nume, tip, judet_cod, populatie, densitate, an_sursa, sursa
        FROM uat
        WHERE ST_Contains(geom, ST_Transform(ST_SetSRID(ST_MakePoint($1, $2), 4326), 3857))
        LIMIT 1;
    """
    async with pool().acquire() as conn:
        row = await conn.fetchrow(sql, lon, lat)
    if row is None:
        return {"uat": None}
    return {"uat": dict(row)}
