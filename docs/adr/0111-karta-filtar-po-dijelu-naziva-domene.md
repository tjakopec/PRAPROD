# ADR 0111 — Karta poslužitelja: filtar po dijelu naziva domene

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Karta poslužitelja prikazuje sve lokacije pobiranja. Kod većeg
broja lokacija teško je pronaći gdje se nalazi određena domena.

## Odluka

- Na vrhu karte tražilica „Dio naziva domene“ / „Part of domain
  name“ (hr/en) i gumb „Filtriraj“ / „Filter“.
- Korisnik upiše dio naziva domene i klikne „Filtriraj“ (ili
  Enter); na karti ostaju samo lokacije na kojima se nalaze
  domene koje sadržavaju uneseni dio naziva, bez obzira na
  velika/mala slova.
- Popis lokacija ispod karte prati filtar; oznaka lokacije uz
  krug pokazuje broj odgovarajućih domena, a popup i modal
  „Vidi sve“ navode samo odgovarajuće domene.
- Prazan upis i klik „Filtriraj“ vraćaju sve lokacije.
- Ako nijedna lokacija ne odgovara, prikazuje se poruka hr/en.
- Filtar je klijentski, nad podacima koji su već na stranici;
  checkbox „Naziv lokacije“ (ADR 0108) radi neovisno o filtru.
  Domene na cloud sustavu i dalje se ne crtaju kao točke
  (ADR 0070).

## Posljedice

- Bez JavaScripta ostaje puni popis lokacija ispod karte.
