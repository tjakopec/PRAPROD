# ADR 0017 — Uklanjanje programa Valovi, upravljanje na pobiranju

Datum: 2026-12-31. Odluka vlasnika: „može“ (ukloniti Valove).

Val je bilo drugo ime za isto pobiranje (tablica `crawling`). Program
Valovi uklanja se iz navigacije i ruta; upravljanje pobiranjem —
pokretanje, pauziranje, nastavak, završetak, novo pobiranje i uvoz
domena — živi u programu Podaci u bazi, na samom pobiranju (popis
pobiranja i ekran domena pobiranja). Pauzirano pobiranje nastavlja se
gumbom Nastavi; dodavanje domene u pauzirano pobiranje ne poništava
pauzu vlasnika (posao čeka u redu). Red poslova zadržava filtar po
pobiranju.
