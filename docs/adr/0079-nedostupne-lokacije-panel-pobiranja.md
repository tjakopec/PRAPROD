# ADR 0079 — Panel „Nedostupne lokacije“ na pregledu pobiranja

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Domene na cloud sustavu (Cloudflare i dr., ADR 0070) ne crtaju se
na karti poslužitelja jer je IP adresa rubnog poslužitelja, a
izvorni poslužitelj namjerno je skriven. Popis tih domena bio je
samo ispod karte na širokom zaslonu; na pregledu pobiranja nije
se vidjelo koje domene nemaju poznatu lokaciju ni na koji IP
upućuju.

## Odluka

Na pregledu pobiranja (Podaci u bazi → pobiranje), prije popisa
„Domene“, stoji show/hide panel „Nedostupne lokacije“ s brojem
domena. Panel je na početku zatvoren. U njemu je tablica: naziv
domene/poddomene, IP adresa na koju upućuje i cloud sustav iz
šifrarnika, uz objašnjenje zašto se lokacija ne može znati.
Oznaka cloud sustava vrijedi s domene ili s IP-a (jednom po
IP-u), spojeni alias poslovi ne navode se. Bez cloud domena
panel ostaje s nulom i porukom. Hr/en.

## Posljedice

- Nova funkcija `nedostupne_lokacije_pobiranja` u `api/podaci.py`;
  bez migracije, podaci već postoje (ADR 0070).
- Karta poslužitelja i popis ispod karte ne mijenjaju se.
