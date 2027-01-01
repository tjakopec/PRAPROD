#!/bin/bash
# Google Chrome za Sigurnost preglednika (ADR 0112): Safe
# Browsing crvena obavijest postoji u Chromeu, ne u otvorenom
# Chromiumu. Reproducibilna instalacija, bez tajni.
set -euo pipefail
if command -v google-chrome >/dev/null 2>&1; then
  google-chrome --version
  exit 0
fi
curl -fsSL https://dl.google.com/linux/linux_signing_key.pub \
  | gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main" \
  > /etc/apt/sources.list.d/google-chrome.list
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  google-chrome-stable
google-chrome --version
