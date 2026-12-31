# ADR 0059 — Geolokacija IP-a u posebnoj tablici

Datum: 2026-12-31. Odluka vlasnika: lon/lat za IP zapisati u bazu,
u posebnu tablicu jednom po IP-u jer puno domena dijeli isti IP.

- Tablica `ip_geolocation` (migracija 018): PK `ip_address` (inet),
  latitude/longitude, država, grad, vremenska zona, izvor, checked_at.
  Domene je dijele preko `crawling_domain.ipv4_address/ipv6_address`;
  prikaz u statistici domene JOIN-om (IPv4 pa IPv6).
- Izvor poznatih podataka: DB-IP City Lite (CC BY 4.0), lokalna
  `.mmdb` datoteka `/opt/praprod/geo/dbip-city-lite.mmdb`
  (`ops/preuzmi-geo-bazu.sh`, mjesečno osvježavanje), čita je
  `maxminddb` u venv-u. Bez vanjskog API-ja po upitu i bez ključa.
- Worker statistike domene upisuje geo zapis kad obradi domenu i
  dopunjuje postojeće IP-ove bez zapisa (ne pauzirano/nacrt, ADR 0022).
  Poznat IP se ne dira; nepoznat IP dobiva prazan zapis s vremenom
  provjere da se ne vrti svaki ciklus.
- Prije ovoga lat/lon nisu postojali u živoj bazi (samo nepopunjeni
  stupci stare `page_network_http_telemetry` sheme); 53 domene
  dijelile su 23 jedinstvene IPv4 adrese.
