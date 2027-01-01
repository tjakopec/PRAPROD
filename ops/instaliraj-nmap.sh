#!/bin/bash
# Instalira nmap na ffosai za skeniranje portova (ADR 0109),
# reproducibilno i bez tajni. Worker scripts/skeniranje_portova.py
# bez nmapa ne troši domene (čeka instalaciju), jer greška bez
# ponovnog pokušaja (ADR 0105) ne smije nastati zbog alata.
set -euo pipefail
if command -v nmap && command -v masscan >/dev/null 2>&1; then
  echo "nmap je već instaliran: $(nmap --version | head -1)"
  exit 0
fi
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y nmap masscan
echo "Instalirano: $(nmap --version | head -1)"
