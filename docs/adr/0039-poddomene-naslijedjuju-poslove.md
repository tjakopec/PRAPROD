# ADR 0039: Poddomene nasljeđuju postavke i vrste poslova domene

Datum: 2026-12-31. Odluka vlasnika: „Svi poslovi po vrstama kako su
postavljeni na domeni trebaju se preslikati i na poddomene."

Vrste poslova (pobiranje, embedding, OCR/vision, snimke,
Lighthouse/WCAG, tehnologije, W3C, statistika domene) postavljene su
na razini pobiranja, pa vrijede jednako za domene i poddomene: nijedan
worker ni ploča poslova ne filtrira poddomene van, a trajni crawler
worker ih ne preskače (preskakanje ostaje samo ručna opcija
jednokratnog workera `--bez-poddomena`).

Pri otkrivanju poddomene novi posao u redu nasljeđuje od roditeljske
domene istog pobiranja: prioritet, kategoriju, tip domene i TLD.
Dosad je prioritet padao na 0, kategorija se prisilno postavljala na
„nepoznata", a tip domene i TLD bili su tvrdo upisani. Razina
pobiranja i opsezi vrsta poslova i dalje dolaze iz pobiranja, a pauza
pobiranja vrijedi i za poddomene (ADR 0022).
