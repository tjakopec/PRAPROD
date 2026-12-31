# ADR 0089: Popravak 502 na stranici postkvantne spremnosti

Datum: 2026-12-31

## Kontekst

Stranica `/sustav/postkvantna` prijavljena je s 502 Bad Gateway.
Panel „Najčešće slabe točke“ iz ADR 0087 bio je zalijepljen u W3C
stranicu umjesto u postkvantnu, pa je postkvantna stranica koristila
nedefiniranu varijablu `slabe_html` i veza se prekidala prije odgovora.

## Odluka

Agregat slabih točaka računa se i prikazuje na postkvantnoj stranici,
iz postkvantnih mjerenja. Dodan je regresijski test koji renderira
postkvantnu stranicu na hr i en i provjerava da panel nije na W3C
stranici.
