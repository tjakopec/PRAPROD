# ADR 0053: Ukupno trajanje na panelu pobiranja

Datum: 2026-12-31. Odluka vlasnika: „Na panelu svakog pobiranja
stavi uz ovo Početak: 2026-12-31 07:24 · Kraj: 2026-12-31 09:05 i
koliko je ukupno trajalo, npr. 2d 12:45 znači dva dana, 12 sati i
45 minuta. Ako je trajalo kraće od dana onda samo sate i minute.“

## Odluka

Panel pobiranja u Podacima u bazi uz početak i kraj prikazuje
ukupno trajanje hr/en („Trajanje“ / „Duration“): dan i više kao
`2d 12:45` (dani, sati:minute), kraće od dana samo sati i minute
(`1:41`). Trajanje se računa iz `crawling.startdate` i
`crawling.enddate` na minute (sekunde se odbacuju). Pobiranje bez
kraja (u tijeku, pauzirano, nacrt) trajanje ne prikazuje jer
ukupno još nije poznato; neispravni datumi također se ne
prikazuju.
