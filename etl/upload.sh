#!/usr/bin/env bash
# Trimite datele construite local (harta.duckdb + tiles.pmtiles) către backend-ul din prod.
#
#   URL=https://densitatepop.previewrun.de TOKEN=parola-ta ./upload.sh
#
# URL = domeniul public (proxy-ul trimite /admin la backend) sau http://host:8000 direct.
# TOKEN = UPLOAD_TOKEN setat pe server (în .env).
set -euo pipefail

# Încarcă .env din rădăcina proiectului (dacă există) — poți pune acolo URL și UPLOAD_TOKEN.
ENV_FILE="$(cd "$(dirname "$0")/.." && pwd)/.env"
[ -f "$ENV_FILE" ] && set -a && . "$ENV_FILE" && set +a

# UPLOAD_URL = direct la backend-ul expus (ex: http://IP:8000). Fallback pe URL.
URL="${UPLOAD_URL:-${URL:?Setează UPLOAD_URL în .env (ex: UPLOAD_URL=http://IP:8000)}}"
TOKEN="${TOKEN:-${UPLOAD_TOKEN:?Setează TOKEN sau UPLOAD_TOKEN (în .env sau în comandă)}}"
DATA="$(cd "$(dirname "$0")/../data" && pwd)"

# Întâi tiles (mai mic), apoi baza (declanșează reconectarea).
for f in tiles.pmtiles harta.duckdb; do
  [ -f "$DATA/$f" ] || { echo "Lipsește $DATA/$f — rulează 'make all' întâi."; exit 1; }
  echo "Trimit $f ($(du -h "$DATA/$f" | cut -f1))..."
  curl -f --progress-bar -X POST "$URL/admin/upload/$f" \
    -H "X-Upload-Token: $TOKEN" \
    -F "file=@$DATA/$f" -o /tmp/upload_resp.json
  echo "  → $(cat /tmp/upload_resp.json)"
done

echo "Gata. Verifică:  curl $URL/health"
