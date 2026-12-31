# ADR 0070 — Cloud sustavi: šifrarnik, oznaka na domeni, izuzimanje s karte

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova odluka: „stavi na
domenu oznaku da je na cloud sustavu, napravi šifrarnik cloud
sustava (kao cloudflare)“ i cloud domene ne stavljati na kartu).

## Kontekst

Karta poslužitelja pokazivala je točku u San Franciscu za domene
iza Cloudflarea (index.hr, slobodnadalmacija.hr). Cloudflare IP je
anycast adresa rubnog poslužitelja, pa geolokacija tog IP-a nije
lokacija poslužitelja ustanove. Isto vrijedi za druge CDN/cloud
sustave. Izvorni (origin) poslužitelj iza cloud sustava namjerno je
skriven i ne može se pouzdano znati; naziranje iz curenja podataka
(stari DNS, poddomene izvan proxyja, certifikati) nije pouzdano i
ne radi se kao metoda.

## Odluka

- Šifrarnik `cloud_system` (migracija 020): kod, naziv hr/en, opis
  hr/en, redoslijed, aktivan; početno Cloudflare, Fastly, Amazon
  CloudFront, Akamai, Azure Front Door, Imperva, Sucuri,
  BunnyCDN i WordPress.com (Automattic). Vidljiv i urediv u
  programu Šifrarnici (popis + obrazac, kao kategorije), hr/en.
  Deaktiviran sustav ne dobiva nove oznake.
- Oznaka na domeni: `crawling_domain.cloud_system_id` (FK na
  šifrarnik) + izvor detekcije (`zaglavlje` / `ip-raspon`) +
  vrijeme provjere. Isto jednom po IP-u u `ip_geolocation`
  (ADR 0059), jer puno domena dijeli isti rubni IP.
- Detekcija u workeru statistike domene: HTTP zaglavlja odgovora
  (`cf-ray`, `x-amz-cf-id`, `x-served-by: cache-…`,
  Akamai/Azure/Imperva/Sucuri/Bunny/WordPress zaglavlja) i službeni
  IP rasponi pružatelja iz lokalne datoteke
  `/opt/praprod/geo/cloud-rasponi.json`
  (`ops/preuzmi-cloud-raspone.sh`: Cloudflare, Fastly, CloudFront;
  ugrađeni Cloudflare rasponi pričuva su dok datoteke nema).
  Bez vanjskog API-ja po IP-u. Postojeće domene/IP-ovi provjere se
  naknadno iz spremljenih zaglavlja i raspona; pauzirano/nacrt se
  ne obrađuje (ADR 0022).
- Karta poslužitelja: domene na cloud sustavu ne crtaju se kao
  točke; ispod karte popis „Preko cloud sustava (nije na karti)“
  po sustavu s nazivima domena/poddomena, hr/en. Spojeni alias
  poslovi i dalje se ne broje (ADR 0065).
- Statistika domene: grupa „Cloud sustav“ (sustav, izvor
  detekcije, provjereno, napomena da se izvorni poslužitelj ne
  može pouzdano znati); varljiv grad/koordinate geolokacije se
  za cloud domenu ne prikazuju, hr/en.

## Posljedice

Nema više točke u San Franciscu ni varljivog grada za cloud
domene; umjesto nagađanja lokacije bilježi se da je domena na
cloud sustavu i da lokacija poslužitelja ustanove nije poznata.
Obični poslužitelji (npr. CARNet: Osijek, Dubrovnik, Zagreb)
ostaju na karti kao i prije.
