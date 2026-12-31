# ADR 0028: Tempo poslova samo kad posao čeka

Datum: 2026-12-31. Odluka vlasnika.

Ploča poslova glavno prikazuje samo aktivno pobiranje (ADR 0027).
Vrsta posla koja je na aktivnom pobiranju isključena, ili za koju
ništa ne čeka, prikazuje tempo 0: ne smije izgledati da radi.
Tempo se broji samo za pobiranja s uključenom tom vrstom posla.

Završeno pobiranje i dalje smije dovršiti obradu (ADR 0022), npr.
embedding preostalih chunkova, ali to se vidi samo u hide panelu
gotovog pobiranja, ne u glavnom redu aktivnog.
