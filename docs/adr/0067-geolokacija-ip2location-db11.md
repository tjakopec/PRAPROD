# ADR 0067 — Geolokacija IP-a: IP2Location LITE DB11 primarni izvor

Datum: 2026-12-31. Odluka vlasnika nakon provjere: DB-IP City Lite
(ADR 0059) cijeli CARNet prostor 161.53.0.0/16 veže uz sjedište u
Zagrebu — ffos (161.53.204.20, Osijek) i unidu (161.53.23.9,
Dubrovnik) prikazani su kao Zagreb. IP2Location LITE DB11 i MaxMind
GeoLite2 za oba IP-a daju točan grad; RIPE RDAP potvrđuje Osijek.

- Primarni izvor: IP2Location LITE DB11 MMDB (CC BY-SA 4.0),
  `/opt/praprod/geo/IP2LOCATION-LITE-DB11.mmdb`, ažuriranje 1. i 15.
  u mjesecu (`ops/preuzmi-geo-bazu.sh`), bez ključa, ista MMDB shema
  i isti `maxminddb` čitač. DB-IP City Lite ostaje pričuva samo kad
  DB11 nema zapis; izvor se bilježi u `ip_geolocation.source`.
- Postojeći zapisi ponovno se razrješavaju pri zamjeni izvora;
  worker statistike domene sam osvježava zapise sa starim DB-IP
  izvorom i zapise starije od 30 dana (IP se može preseliti).
- Atribucija (CC BY-SA 4.0): karta poslužitelja nosi napomenu da
  PRAPROD koristi IP2Location LITE bazu za geolokaciju IP-a, s
  poveznicom; statistika domene prikazuje izvor po zapisu.
- MaxMind GeoLite2 nije uzet: službeno preuzimanje traži račun i
  licencni ključ, a točnost je usporediva (za 161.53.208.183 daje
  Zagreb, DB11 Osijek).
