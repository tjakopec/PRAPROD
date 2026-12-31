# ADR 0056: Javni dio prikazuje dovršena pobiranja

Datum: 2026-12-31. Odluka vlasnika: na javnom dijelu vide se podaci
dovršenih pobiranja.

- `/javno` i `/javno.json` nude samo pobiranja u statusu `done`;
  zadano je najnovije dovršeno. Aktivno, pauzirano i nacrt javno
  se ne prikazuju ni odabirom parametra.
- Agregati se računaju iz stvarnih tablica dovršenog pobiranja
  (`crawling_domain`, `page`, `domain_technology`, `domain_pq_tls`,
  Lighthouse auditi, CT nove domene), ne iz snapshot arhive.
- Kartice: domene (bez poddomena), poddomene, stranice, dani,
  HTTP 200, TLS 1.3, robots zabrana; ostali agregati kao prije.
- Javno i dalje samo agregati, bez imena domena i sadržaja.
