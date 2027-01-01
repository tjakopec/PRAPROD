# ADR 0106 — Novi nacrt: kopija pobiranja u nacrt

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Novo pobiranje s istim postavkama i domenama kao prijašnje
moralo se upisivati iznova.

## Odluka

- Na svakom pobiranju desno od gumba „Završi“ gumb je
  „Novi nacrt“ (hr/en).
- Klik kreira novo pobiranje u statusu nacrt s kopiranim
  osnovnim podacima/postavkama: opis, razine, broj niti,
  vrste poslova i opsezi; kopiraju se i početne domene s
  kategorijama. Podaci samog pobiranja (stranice, dokumenti,
  rezultati, otkrivene poddomene i aliasi) ne kopiraju se.
- Naslov novog pobiranja je „Kopija {naziv starog pobiranja}“.
- Po kopiranju otvara se zaslon uređivanja novog pobiranja.
- Na uređivanju pobiranja u nacrtu svaka početna domena može
  se obrisati s tog pobiranja (popis s pretragom i
  straničenjem po 10); izvan nacrta brisanje nije moguće.
- Kopiranje i brisanje domene bilježe se u `upravljanje_log`;
  priprema pobiranja (asistent) smije oboje, kao Novo/Uredi.

## Posljedice

Ponavljanje pobiranja s istim postavkama je jedan klik;
novo pobiranje kreće iz nacrta i čovjek odlučuje pokretanje.
