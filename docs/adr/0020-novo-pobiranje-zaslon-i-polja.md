# ADR 0020: Novo pobiranje na zasebnom zaslonu, veća unosna polja

Datum: 2026-12-31. Odluka vlasnika.

## Odluka

- Obrazac novog pobiranja nije više ispod popisa pobiranja u programu
  Podaci u bazi, nego na zasebnom zaslonu `/podaci/novo`, s gumbom
  Odustani koji vraća na popis bez stvaranja pobiranja.
- Na popisu pobiranja ostaje gumb Novo pobiranje koji vodi na taj zaslon.
- Unosna polja u cijeloj aplikaciji su veća i ujednačeno stilizirana
  (font 1,15 rem, visina najmanje 3,4 rem, radijus 14 px, crveni fokus),
  prema Knjizi grafičkih standarda.

## Posljedice

- Stvaranje pobiranja i dalje ide istom akcijom i istim poljima
  (naziv, razine, opis, vrste poslova, domene, datoteka, predlošci).
- Svi obrasci (filtri, prijava, upravljanje, tvrdnje) nasljeđuju isti
  stil polja iz globalnog CSS-a.
