#!/bin/bash
# NVML pričuva za GPU mjerenje (ADR 0069): nakon ažuriranja NVIDIA
# drivera bez restarta stroja korisničke biblioteke mogu biti novije
# od učitanog kernel modula i nvidia-smi pada s „Driver/library
# version mismatch“. Ova skripta iz službenog Ubuntu paketa iste
# verzije kao učitani modul izdvaja samo libnvidia-ml i stavlja je
# izvan sustava u /opt/praprod/nvml-<verzija>; mjerenje
# (scripts/mjerenje_servera.py) koristi je preko LD_LIBRARY_PATH
# samo kad obični nvidia-smi padne. Ništa se ne instalira u sustav.
# Nakon restarta stroja prvi pokušaj prolazi sam i pričuva se ne
# koristi. Pokretanje: bash ops/preuzmi-nvml.sh [ciljni-direktorij]
set -euo pipefail
VERZIJA="$(grep -oE '[0-9]+\.[0-9]+\.[0-9]+' \
  /proc/driver/nvidia/version | head -1)"
if [ -z "$VERZIJA" ]; then
  echo "ne mogu pročitati verziju učitanog NVIDIA modula" >&2
  exit 1
fi
CILJ="${1:-/opt/praprod/nvml-$VERZIJA}"
RAD="$(mktemp -d)"
trap 'rm -rf "$RAD"' EXIT
cd "$RAD"
# Paket iste verzije kao modul; Ubuntu sufiks ovisi o izdanju.
if ! apt-get download \
    "libnvidia-compute-580-server=${VERZIJA}-0ubuntu0.24.04.1" \
    2>/dev/null; then
  apt-get download "libnvidia-compute-580-server=${VERZIJA}-*"
fi
dpkg-deb -x libnvidia-compute-580-server_*.deb extract
IZVOR="$(find extract -name "libnvidia-ml.so.$VERZIJA" | head -1)"
if [ -z "$IZVOR" ]; then
  echo "libnvidia-ml.so.$VERZIJA nije u paketu" >&2
  exit 1
fi
mkdir -p "$CILJ"
cp "$IZVOR" "$CILJ/libnvidia-ml.so.$VERZIJA"
ln -sf "libnvidia-ml.so.$VERZIJA" "$CILJ/libnvidia-ml.so.1"
ln -sf "libnvidia-ml.so.$VERZIJA" "$CILJ/libnvidia-ml.so"
echo "NVML pričuva: $CILJ (modul $VERZIJA)"
LD_LIBRARY_PATH="$CILJ" nvidia-smi \
  --query-gpu=index,name,utilization.gpu,memory.total,memory.used,\
temperature.gpu,power.draw --format=csv,noheader,nounits
