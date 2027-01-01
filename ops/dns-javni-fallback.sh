#!/bin/bash
# ADR 0118: fakultetski DNS (192.168.124.209) pri velikom pobiranju
# (100 niti) počeo je odbijati upite (REFUSED/Blocked) — 1013 od
# 1167 naslovnica pobiranja 21 palo je na razrješenju imena.
# systemd-resolved dobiva javne DNS poslužitelje kao globalne, uz
# lokalni cache; fakultetska imena (ffos.hr, ldap.ffos.hr) javno se
# razrješavaju. Povratak: obrisati drop-in i restartati resolved.
set -euo pipefail
mkdir -p /etc/systemd/resolved.conf.d
cat > /etc/systemd/resolved.conf.d/praprod-dns.conf <<'EOF'
[Resolve]
DNS=1.1.1.1 9.9.9.9
Domains=~.
Cache=yes
EOF
systemctl restart systemd-resolved
sleep 2
getent hosts www.ffos.hr
getent hosts ldap.ffos.hr
