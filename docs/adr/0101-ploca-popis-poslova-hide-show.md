# ADR 0101 — Nadzorna ploča: popis poslova po vrsti (hide/show)

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Nadzorna ploča pokazivala je samo brojke po vrsti posla (Čeka /
U tijeku / tempo / procjena). Vlasnik je tražio da se za svaku vrstu
može vidjeti koji su to poslovi.

## Odluka

- Svaka vrsta posla na ploči je hide/show panel, u početku skriven.
- Otvaranjem vrste vidi se popis poslova s općim podacima: poslovi
  svih aktivnosti i svih pobiranja, uz naziv pobiranja na kojem je
  posao. Straničenje po 10 poslova.
- Klik na posao (hide/show) otvara sve detalje: domena, pobiranje,
  status, početak, trajanje, greška, pokušaji i dodatni podatak
  (URL/chunk).
- Završeni poslovi se ne listaju (popis bi narastao na milijune);
  listaju se čekanje, u tijeku, pauzirano i greške. Za vrste bez
  reda poslova (tehnologije, W3C, postkvantna, semantika,
  sigurnost, graf, OCR) posao je zapis domene/stranice/resursa koji
  čeka provjeru.
- Učitava se samo odabrana vrsta
  (`?poslovi_vrsta=...&poslovi_stranica=...`), ostale ostaju
  zatvorene — ploča se ne usporava upitima za sve vrste.
- hr/en oznake.

## Posljedice

Ploča ostaje operativni pregled svih aktivnih pobiranja (ADR 0075),
a popis poslova je izuzetak koji obuhvaća i pauzirana/završena
pobiranja jer vlasnik želi vidjeti sve poslove. Brojanje Čeka /
U tijeku ne mijenja se (ADR 0098).
