#!/bin/bash
# Cosmograph lokalni bundle (ADR 0119): @cosmograph/cosmograph
# 2.6.1 (CC-BY-NC-4.0, nekomercijalna istrazivacka uporaba,
# licenca uz bundle) spakiran esbuildom u jedan IIFE
# tvrdnje/static/cosmograph-2.6.1/cosmograph.js koji izlaze
# window.Cosmograph i window.prepareCosmographData. Bez CDN-a.
set -euo pipefail
VERZIJA=2.6.1
RADNI="$(mktemp -d)"
trap 'rm -rf "$RADNI"' EXIT
cd "$RADNI"
npm init -y >/dev/null
npm i -s "@cosmograph/cosmograph@$VERZIJA" esbuild
cat > entry.js <<'EOF'
import { Cosmograph, prepareCosmographData } from '@cosmograph/cosmograph'
window.Cosmograph = Cosmograph
window.prepareCosmographData = prepareCosmographData
EOF
npx esbuild entry.js --bundle --minify --format=iife \
  --outfile=cosmograph.js --log-level=warning
CILJ="$(cd "$(dirname "$0")/.." && pwd)/tvrdnje/static/cosmograph-$VERZIJA"
mkdir -p "$CILJ"
cp cosmograph.js "$CILJ/"
cp node_modules/@cosmograph/cosmograph/LICENSE "$CILJ/"
ls -lh "$CILJ"
