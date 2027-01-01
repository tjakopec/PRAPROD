# ADR 0110 — Ploča: hide/show poslova otvara cijeli redak vrste

Datum: 2027-01-01. Vlasnik je prijavio da na nadzornoj ploči u
„Popisu poslova po vrsti“ klik na show ne otvara detalje.

## Uzrok

Vanjska vrsta posla bila je nativni `<details>` čiji je `<summary>`
sadržavao poveznicu samo na tekstu naziva. Popis poslova učitava se
tek odabirom vrste (`?poslovi_vrsta=...`), pa je klik na trokutić
ili dio retka izvan teksta poveznice nativno otvorio prazan panel.

## Odluka

- Cijeli redak vrste je poveznica pune širine (`vrsta-poslovi-red`,
  `display:block`, `cursor:pointer`, `aria-expanded`, strelica
  ▸/▾); klik bilo gdje na redak otvara popis te vrste, klik na
  otvorenu vrstu vraća zatvoreno stanje.
- Nativni `<details>` za vanjsku vrstu se ne koristi; učitava se i
  dalje samo odabrana vrsta (ADR 0101), samo vrste s više od 0
  poslova (ADR 0104), straničenje po 10.
- Unutarnji posao ostaje `<details>` s klikabilnim `summary`
  (`cursor:pointer`, veći klikabilni redak) koji otvara detalje:
  domena, pobiranje, status, početak, trajanje, greška, pokušaji.
- hr/en nepromijenjeno (oznake iste), test
  `test_hide_show_cijeli_redak_otvara_detalje`.
