#!/bin/bash
# Geolokacija IP-a (ADR 0067): IP2Location LITE DB11 (CC BY-SA 4.0,
# https://www.ip2location.com) primarni izvor, ažuriranje 1. i 15.
# u mjesecu; DB-IP City Lite (CC BY 4.0) pričuva. Bez ključa.
# Atribucija u sučelju: karta poslužitelja i statistika domene.
# Pokretanje: bash ops/preuzmi-geo-bazu.sh [ciljni-direktorij]
set -euo pipefail
CILJ="${1:-/opt/praprod/geo}"
mkdir -p "$CILJ"
curl -fsSL \
  "https://download.ip2location.com/lite/ip2location/db11/IP2LOCATION-LITE-DB11.MMDB.ZIP" \
  -o "$CILJ/IP2LOCATION-LITE-DB11.MMDB.ZIP"
python3 - "$CILJ" <<'PY'
import os, sys, zipfile
cilj = sys.argv[1]
with zipfile.ZipFile(os.path.join(
        cilj, "IP2LOCATION-LITE-DB11.MMDB.ZIP")) as z:
    for ime in z.namelist():
        if ime.upper().endswith(".MMDB"):
            ciljna = os.path.join(cilj, "IP2LOCATION-LITE-DB11.mmdb")
        elif ime.upper().startswith(("LICENSE", "README")):
            ciljna = os.path.join(cilj, "IP2LOCATION-" + ime)
        else:
            continue
        with z.open(ime) as izvor, open(ciljna + ".tmp", "wb") as izlaz:
            izlaz.write(izvor.read())
        os.replace(ciljna + ".tmp", ciljna)
PY
echo "geo baza: $CILJ/IP2LOCATION-LITE-DB11.mmdb (IP2Location LITE DB11)"
for MJESEC in "$(date +%Y-%m)" "$(date -d 'last month' +%Y-%m)"; do
  URL="https://download.db-ip.com/free/dbip-city-lite-${MJESEC}.mmdb.gz"
  if curl -fsSL "$URL" -o "$CILJ/dbip-city-lite.mmdb.gz"; then
    gunzip -f "$CILJ/dbip-city-lite.mmdb.gz"
    echo "geo pričuva: $CILJ/dbip-city-lite.mmdb ($MJESEC)"
    exit 0
  fi
done
echo "preuzimanje DB-IP pričuve nije uspjelo" >&2
exit 1
