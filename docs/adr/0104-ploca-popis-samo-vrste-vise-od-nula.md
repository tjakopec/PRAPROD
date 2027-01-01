# ADR 0104 — Ploča: u popisu poslova samo vrste s više od 0 poslova

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Popis poslova po vrsti (ADR 0101) pokazivao je hide/show za svih
11 vrsta, i onih bez ijednog posla, pa je dio ploče bio dug i
prazan.

## Odluka

- U dijelu „Popis poslova po vrsti“ prikazuju se samo vrste koje
  imaju više od 0 poslova (čeka + u tijeku, ADR 0098).
- Vrsta s odgođenim/završnim greškama i trenutačno odabrana vrsta
  ostaju vidljive i s 0 preostalih poslova, da se greške i otvoreni
  popis ne izgube.
- Ako nijedna vrsta nema poslova, ispod naslova piše da nema
  poslova (hr/en).
- Glavna tablica vrsta (Čeka / U tijeku / tempo / procjena) ostaje
  kakva je, sa svim vrstama.

## Posljedice

Ploča je kraća i pokazuje samo vrste na kojima se nešto događa;
brojanje se ne mijenja.
