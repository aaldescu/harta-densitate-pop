"""Căutare unificată: județ + comună (DuckDB) și stradă (geocoder OSM)."""
import json

import httpx
from fastapi import APIRouter, Query

from . import db
from .config import settings

router = APIRouter()


def _bbox(geojson_str: str):
    return json.loads(geojson_str) if geojson_str else None


@router.get("/search")
async def search(q: str = Query(..., min_length=2), limit: int = 8) -> dict:
    q = q.strip()
    return {
        "judete": _search_judete(q, limit),
        "comune": _search_uat(q, limit),
        "strazi": await _search_strazi(q, limit),
    }


def _search_judete(q: str, limit: int) -> list[dict]:
    cur = db.cursor()
    rows = cur.execute(
        """
        SELECT cod, nume, populatie, densitate,
               ST_AsGeoJSON(ST_Envelope(geom))
        FROM judet
        WHERE strip_accents(nume) ILIKE '%' || strip_accents(?) || '%'
        ORDER BY length(nume), nume LIMIT ?
        """,
        [q, limit],
    ).fetchall()
    return [
        {"tip": "judet", "cod": r[0], "nume": r[1], "populatie": r[2],
         "densitate": r[3], "bbox": _bbox(r[4])}
        for r in rows
    ]


def _search_uat(q: str, limit: int) -> list[dict]:
    cur = db.cursor()
    rows = cur.execute(
        """
        SELECT siruta, nume, tip, judet_cod, populatie, densitate,
               ST_AsGeoJSON(ST_Envelope(geom))
        FROM uat
        WHERE strip_accents(nume) ILIKE '%' || strip_accents(?) || '%'
        ORDER BY (strip_accents(nume) ILIKE strip_accents(?) || '%') DESC,
                 populatie DESC NULLS LAST LIMIT ?
        """,
        [q, q, limit],
    ).fetchall()
    return [
        {"tip": "uat", "subtip": r[2], "siruta": r[0], "nume": r[1], "judet_cod": r[3],
         "populatie": r[4], "densitate": r[5], "bbox": _bbox(r[6])}
        for r in rows
    ]


async def _search_strazi(q: str, limit: int) -> list[dict]:
    url = f"{settings.geocoder_url.rstrip('/')}/search"
    params = {"q": q, "format": "jsonv2", "countrycodes": settings.geocoder_countrycodes,
              "limit": limit, "addressdetails": 1}
    headers = {"User-Agent": settings.geocoder_user_agent}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []
    out = []
    for item in data:
        cat = item.get("category") or item.get("class")
        if cat in ("highway", "place", "building") or item.get("addresstype") in (
            "road", "residential", "house_number"
        ):
            out.append({"tip": "strada", "nume": item.get("display_name"),
                        "lat": float(item["lat"]), "lon": float(item["lon"])})
    return out


@router.get("/area/at")
async def area_at(lat: float, lon: float) -> dict:
    cur = db.cursor()
    row = cur.execute(
        """
        SELECT siruta, nume, tip, judet_cod, populatie, densitate, sursa, an_sursa
        FROM uat WHERE ST_Contains(geom, ST_Point(?, ?)) LIMIT 1
        """,
        [lon, lat],
    ).fetchone()
    if row is None:
        return {"uat": None}
    keys = ["siruta", "nume", "tip", "judet_cod", "populatie", "densitate", "sursa", "an_sursa"]
    return {"uat": dict(zip(keys, row))}
