#!/usr/bin/env bash
# ADR 0105: ukidanje samostalnih zakazanih provjera na ffosaiju.
# Idempotentno, bez tajni. Pokrenuti kao root (sudo) na poslužitelju.
# Zadržava se samo nadzor zaglavljenih poslova i sinkronizacija
# repozitorija na GitHub (infrastruktura repozitorija, ne podatkovni
# posao pobiranja).
set -euo pipefail

# Servisi koji samostalno prikupljaju/mijenjaju podatke izvan
# pobiranja koje čovjek pokrene.
servisi=(
  praprod-nove-domene-ct.service
  praprod-certstream.service
  praprod-zavrsetak.service
  praprod-brisanje-datoteka.service
)
for servis in "${servisi[@]}"; do
  systemctl disable --now "$servis" 2>/dev/null || true
done

# Cron zakazane provjere (mjerenje poslužitelja, dnevni CT
# izvještaj/restart, pauzirani dnevni snapshot).
rm -f /etc/cron.d/praprod-mjerenje-servera \
      /etc/cron.d/praprod-nove-domene \
      /etc/cron.d/praprod-snapshot \
      /etc/cron.d/praprod-snapshot.pauza-20261230

# Uklonjeni predlošci jedinica automatskog završetka i brisanja.
rm -f /etc/systemd/system/praprod-zavrsetak.service \
      /etc/systemd/system/praprod-brisanje-datoteka.service
systemctl daemon-reload

# Jedina kontinuirana iznimka: nadzor zaglavljenih poslova.
systemctl enable --now praprod-nadzor-oporavak.service

echo "Samostalni zakazani poslovi ukinuti (ADR 0105)."
echo "Preostali praprod cron:"
ls -1 /etc/cron.d/praprod-* 2>/dev/null || echo "  (nema)"
