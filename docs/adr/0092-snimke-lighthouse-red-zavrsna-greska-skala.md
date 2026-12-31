# ADR 0092 — Snimke/Lighthouse: red poslova, završna greška, skala

Datum: 2026-12-31. Odluka vlasnika: testne domene moraju raditi tako
da kompletna .hr domena (cca 150.000 domena) radi kad se pusti.

## Problem

Ploča je visila na Snimke 2 / Lighthouse 5 (~1 h / ~50 min): workeri
rade, ali stranica s greškom (timeout, NO_FCP, FAILED_DOCUMENT_REQUEST)
ponavljala se svaki sat zauvijek, bez najvećeg broja pokušaja. Isti
broj držao je automatski završetak pobiranja. Kandidat se tražio
skeniranjem `page` + NOT EXISTS svakih 30 s po instanci — na milijunima
stranica usko grlo baze prije preglednika.

Izmjereno: snimka ~3,64 s (~990/sat/worker, 150k ≈ 25 h uz 6
instanci), Lighthouse ~13,85 s (~260/sat, 150k ≈ 96 h uz 6 instanci;
paralelni Lighthouse na opterećenom stroju kvari mjerene performanse,
granica 6 se ne diže bez benchmarka utjecaja na rezultate).

## Odluka

- Tablica `page_job` (migracija 025): vrsta (snimke/lighthouse),
  stranica, pobiranje, status queued/running/done/failed, pokušaji,
  sljedeći pokušaj, heartbeat, razlog. Okidač na `page` stvara posao
  kad stranica postane podobna (200 + robots); vrsta/opseg/pauza
  provjeravaju se pri preuzimanju. Parcijalni indeksi za red.
- Preuzimanje `FOR UPDATE SKIP LOCKED`, FIFO po pobiranju pa stranici,
  heartbeat; zaglavljeni running bez heartbeat-a 20 min vraća se u red.
- Greška: najviše 3 pokušaja, odgoda 1 h pa 6 h, zatim završno
  `failed` s razlogom — nalaz se zapiše i ide se dalje (kao ADR 0088).
  Postojeće stranice s 3+ grešaka migracija odmah označava završnima.
- Ploča: „čeka“ = spremno sada, „radi“ = running, odgođene greške
  zasebno (hr/en); tempo iz ok rezultata zadnjeg sata uz izmjereni
  minimum (snimke 900/sat, Lighthouse 240/sat).
- Automatski završetak broji queued+running iz reda; završna greška
  ne blokira završetak pobiranja.
