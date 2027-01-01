# ADR 0108 — Karta poslužitelja: checkbox „Naziv lokacije“

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Na karti poslužitelja nazivi lokacija uz krugove bili su trajno
vidljivi, s brojem poslužitelja. Kod većeg broja lokacija oznake
zaklanjaju kartu.

## Odluka

- Na vrhu karte opcija (checkbox) „Naziv lokacije“ /
  „Location name“ (hr/en).
- Početno stanje: checkbox isključen, nazivi lokacija s brojem
  domena ne vide se.
- Uključivanjem se uz krugove prikazuju nazivi lokacija s brojem
  domena (npr. „Zagreb, HR · 30“), isključivanjem se skrivaju.
- Krugovi se vide cijelo vrijeme; klik na krug (popup s domenama
  i „Vidi sve“ modal) radi neovisno o checkboxu.
- Popis lokacija ispod karte ostaje kao dosad (radi i bez
  JavaScripta).

## Posljedice

- Oznaka uz krug sada nosi broj domena, ne broj poslužitelja;
  broj poslužitelja i dalje je u popupu i popisu ispod karte te
  određuje boju i veličinu kruga.
