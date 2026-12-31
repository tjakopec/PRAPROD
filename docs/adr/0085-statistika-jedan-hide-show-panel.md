# ADR 0085 — Statistika u jednom hide/show panelu

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

ADR 0084 stavio je svaku stavku statistike pobiranja u zaseban
hide/show panel. Vlasnik je pojasnio da sve stavke trebaju biti
u jednoj kategoriji, a ne svaka pojedinačno.

## Odluka

- Domene, Poddomene, Stranice, Dokumenti, Resursi, Razine i
  Zauzeće diska zajedno su u jednom hide/show panelu
  „Statistika“ / „Statistics“ (`details` bez `open`),
  inicijalno zatvorenom, kao vrste poslova.
- Unutar panela stavke ostaju jedan ispod drugoga pune širine
  roditelja, s nazivom i brojem.

## Posljedice

- Panel pobiranja je niži; sva statistika otvara se jednim
  klikom na „Statistika“.
