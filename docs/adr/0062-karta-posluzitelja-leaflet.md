# ADR 0062 — Karta poslužitelja: Leaflet iz lokalnih asseta

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Karta poslužitelja na širokom zaslonu (ADR 0061) bila je vlastiti
SVG s pojednostavljenim obrisima kopna. Vlasnik je tražio pravu
kartu: „Pa zar ne možeš uzeti za kartu leaflet?“

## Odluka

- Leaflet 1.9.4 (BSD-2-Clause) vendorizan lokalno u
  `tvrdnje/static/leaflet-1.9.4/` (JS, CSS, slike, LICENSE) —
  bez CDN-a, verzija u putanji, cache immutable. Poslužuje ga
  `tvrdnje/app.py` samo ispod `tvrdnje/static` (bez izlaska iz
  direktorija).
- Inicijalizacija u `tvrdnje/static/karta-posluzitelja.js`, podaci
  lokacija kao JSON u stranici. Pločice OpenStreetMap
  (`tile.openstreetmap.org`) s obaveznom atribucijom
  „© OpenStreetMap contributors“.
- Točke: `circleMarker`, boja svjetlija → tamnija crvena i
  veličina prema broju poslužitelja na lokaciji (ADR 0060),
  stalna oznaka grad · broj, popup s detaljima, `fitBounds`
  na sve lokacije (jedna lokacija: zoom 8).
- Legenda manje/više i popis lokacija ispod karte ostaju
  (hr/en) i vidljivi su i bez JavaScripta ili pločica.
- Vlastiti SVG i obrisi kopna uklonjeni.

## Posljedice

Pločice dolaze s OpenStreetMap poslužitelja (preglednik ih
dohvaća izravno); bez mreže karta je prazna pozadina s točkama,
popis lokacija i dalje radi. Leaflet se ažurira ručnom zamjenom
direktorija verzije.
