# ADR 0060 — Karta poslužitelja na panelu pobiranja

Datum: 2026-12-31. Odluka vlasnika: na svakom pobiranju ispod
statistike show/hide panel „Karta poslužitelja“, na početku skriven,
s kartom na kojoj su bojama označeni poslužitelji na pojedinoj
lokaciji.

- Panel je `<details>` bez `open` unutar panela pobiranja, odmah
  ispod statistike; sadržaj se vidi tek otvaranjem.
- Lokacije dolaze iz `ip_geolocation` (ADR 0059) grupirane po
  koordinatama unutar pobiranja: broj poslužitelja = različitih IP
  adresa na lokaciji, uz broj domena/poddomena koje na nju pokazuju.
- Karta je inline SVG bez vanjskih pločica (lokalni sadržaj, CSP):
  okvir oko lokacija pobiranja, mreža lon/lat, točka po lokaciji;
  boja (svjetlija → tamnija crvena) i veličina točke prema broju
  poslužitelja, legenda manje/više i popis lokacija s brojevima.
- Bez geolokacija panel pokazuje poruku da ih još nema. Oznake hr/en.
