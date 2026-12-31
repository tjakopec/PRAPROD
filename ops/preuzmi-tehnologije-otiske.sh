#!/bin/bash
# Preuzima otiske tehnologija enthec/webappanalyzer (GPL-3.0) lokalno
# na ffosai (ADR 0078). Otisci se ne commitaju u javni MIT repozitorij.
# Odredisna mapa: /opt/praprod/tehnologije-otisci (TEH_OTISCI_DIR).
set -euo pipefail
ODREDISTE="${TEH_OTISCI_DIR:-/opt/praprod/tehnologije-otisci}"
PRIVREMENO="$(mktemp -d)"
trap 'rm -rf "$PRIVREMENO"' EXIT
curl -sL --fail --max-time 180 \
  https://codeload.github.com/enthec/webappanalyzer/tar.gz/refs/heads/main \
  -o "$PRIVREMENO/webappanalyzer.tgz"
sudo mkdir -p "$ODREDISTE"
sudo tar xzf "$PRIVREMENO/webappanalyzer.tgz" -C "$ODREDISTE" \
  --strip-components=3 webappanalyzer-main/src/technologies
sudo tar xzf "$PRIVREMENO/webappanalyzer.tgz" -C "$ODREDISTE" \
  --strip-components=2 webappanalyzer-main/src/categories.json \
  webappanalyzer-main/LICENSE
echo "Otisci: $ODREDISTE ($(ls "$ODREDISTE"/*.json | wc -l) JSON datoteka)"
echo "Izvor: enthec/webappanalyzer, GPL-3.0, preuzeto $(date -I)"
