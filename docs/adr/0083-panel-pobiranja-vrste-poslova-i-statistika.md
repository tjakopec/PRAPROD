# ADR 0083 — Panel pobiranja: vrste poslova skrivene, statistika puna širina

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Na panelu pobiranja vrste poslova koje se rade stajale su kao
oznake uvijek vidljive, a paneli statistike (Domene, Poddomene,
Stranice, Dokumenti, Resursi, Razine, Zauzeće diska) bili su u
mreži od tri stupca unutar panela pobiranja koji su i sami bili
u više stupaca.

## Odluka

- Vrste poslova na panelu pobiranja idu u hide/show panel
  (`details` bez `open`, naslov „Vrste poslova“ / „Job types“),
  inicijalno skrivene.
- Paneli pobiranja slažu se jedan ispod drugoga, svaki širine
  100 % roditelja.
- Paneli statistike pobiranja (Domene, Poddomene, Stranice,
  Dokumenti, Resursi, Razine, Zauzeće diska) slažu se jedan
  ispod drugoga, svaki širine 100 % roditelja.
- Paneli Stranice/Poddomene na detalju domene također su jedan
  ispod drugoga širine 100 % roditelja.

## Posljedice

- Panel pobiranja je pregledniji; vrste poslova otvaraju se
  klikom na naslov panela.
- Brojke statistike čitaju se u jednom stupcu pune širine.
