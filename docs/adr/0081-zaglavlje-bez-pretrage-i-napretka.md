# ADR 0081 — Zaglavlje bez pretraživanja i napretka tvrdnji

Datum: 2026-12-31. Status: prihvaćeno (odluka vlasnika).

## Kontekst

Na vrhu svake stranice sustava stajali su globalno polje
„Pretražite tvrdnje, domene, dokaze…“ i prikaz koliko je tvrdnji
obrađeno (broj i traka napretka). Vlasnik ih ne treba u zaglavlju;
pretraživanja unutar pojedinih ekrana ostaju.

## Odluka

Iz zaglavlja okvira sustava (`Handler._okvir`) uklanjaju se obrazac
globalnog pretraživanja i prikaz obrađenih tvrdnji s trakom napretka,
na hr i en. U zaglavlju ostaju odabir pobiranja, operater s ulogom,
prekidač jezika i odjava. Mrtvi CSS (`.napredak-omot`, stil
pretraživačkog polja u zaglavlju) i i18n ključ `obradeno` uklanjaju
se; traka `.napredak` ostaje jer je koriste paneli pobiranja.

## Posljedice

- Popis tvrdnji i dalje ima vlastite filtre unutar ekrana.
- Broj neobrađenih tvrdnji i dalje stoji uz stavku Tvrdnje u
  bočnom izborniku.
