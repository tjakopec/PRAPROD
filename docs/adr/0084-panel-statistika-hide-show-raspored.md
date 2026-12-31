# ADR 0084 — Paneli statistike hide/show, niži panel pobiranja

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Paneli statistike pune širine (ADR 0083) učinili su panel
pobiranja previsokim.

## Odluka

- Svaki panel statistike (Domene, Poddomene, Stranice,
  Dokumenti, Resursi, Razine, Zauzeće diska) ide u hide/show
  panel (`details` bez `open`) kao vrste poslova, inicijalno
  zatvoren; broj se vidi otvaranjem.
- Opis „Pregled pobranih podataka od pobiranja prema domeni i
  stranici.“ stoji desno od naslova „Podaci u bazi“; tekst
  „Pobiranja“ se briše.
- Indikator napretka i tekst „N gotove · N u redu · N pale
  (N%)“ stoje desno od poveznice „Karta poslužitelja“; dodatak
  „— otvori na širokom zaslonu“ briše se iz teksta poveznice
  (poveznica i dalje otvara široki zaslon u novoj kartici).

## Posljedice

- Panel pobiranja je niži; statistika se otvara klikom.
