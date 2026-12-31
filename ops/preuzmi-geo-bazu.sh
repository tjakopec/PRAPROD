#!/bin/bash
# DB-IP City Lite (CC BY 4.0, https://db-ip.com) — besplatna mjesečna
# baza geolokacije IP-a (lat/lon, država, grad). Bez ključa.
# Pokretanje: bash ops/preuzmi-geo-bazu.sh [ciljni-direktorij]
set -euo pipefail
CILJ="${1:-/opt/praprod/geo}"
mkdir -p "$CILJ"
for MJESEC in "$(date +%Y-%m)" "$(date -d 'last month' +%Y-%m)"; do
  URL="https://download.db-ip.com/free/dbip-city-lite-${MJESEC}.mmdb.gz"
  if curl -fsSL "$URL" -o "$CILJ/dbip-city-lite.mmdb.gz"; then
    gunzip -f "$CILJ/dbip-city-lite.mmdb.gz"
    echo "geo baza: $CILJ/dbip-city-lite.mmdb ($MJESEC)"
    exit 0
  fi
done
echo "preuzimanje geo baze nije uspjelo" >&2
exit 1
