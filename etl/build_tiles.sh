#!/usr/bin/env bash
# Generează tiles.pmtiles din GeoJSON-urile produse de build_duckdb.py.
# Necesită tippecanoe (brew install tippecanoe).
set -euo pipefail

DATA="$(cd "$(dirname "$0")/../data" && pwd)"

echo "Strat UAT (z4-12)..."
tippecanoe -o /tmp/uat.pmtiles -l uat -Z4 -z12 \
  --coalesce-smallest-as-needed --simplification=10 --force "$DATA/uat.geojson"

echo "Strat HEX (z7-13)..."
tippecanoe -o /tmp/hex.pmtiles -l hex -Z7 -z13 \
  --drop-densest-as-needed --force "$DATA/hex.geojson"

echo "Combin în tiles.pmtiles..."
tile-join -o "$DATA/tiles.pmtiles" --force /tmp/uat.pmtiles /tmp/hex.pmtiles
rm -f /tmp/uat.pmtiles /tmp/hex.pmtiles

echo "Gata: $DATA/tiles.pmtiles"
