#!/bin/bash
# ADR 0097: PostgreSQL mora podnijeti do 128 crawler instanci
# (svaka drži jednu vezu) + ostale workere i sučelje.
# max_connections 100 -> 400. Zahtijeva restart PostgreSQL-a
# (ne stroja); workeri se sami ponovno spoje/restarteju preko
# systemd-a, poslovi u tijeku nastavljaju se iz reda.
set -euo pipefail
sudo -u postgres psql -d praprod_db -v ON_ERROR_STOP=1 \
  -c "ALTER SYSTEM SET max_connections = 400"
sudo systemctl restart postgresql
sudo -u postgres psql -d praprod_db -tAc "show max_connections"
