# ADR 0076 — OCR greške: LibreOffice profil po konverziji, trajno nedostupno

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova primjedba:
„Sva HR sveučilišta“ OCR/vision greške 211, ponavljanje za 24 h).

## Kontekst

Greške su bile dvije vrste, nijedna prolazna u smislu ponavljanja
za 24 h:

1. `ne-moze-renderirati` (122): uglavnom stari uredski formati
   (.doc 62, .xls 53) i SVG slike (5). Uredski dokumenti idu kroz
   LibreOffice, a sve paralelne konverzije (8 OCR procesa × 8 niti)
   dijelile su isti LibreOffice korisnički profil i padale na
   zaključavanju profila. Mjereno: pojedinačna konverzija radi,
   od 8 paralelnih s istim profilom 4 padaju. Razlog se nije
   bilježio (`ocr_error` prazan), pa se uzrok nije vidio iz baze.
2. `greska` (98): resursi bez lokalne datoteke koje worker ponovno
   preuzima; većina je HTTP 404 (69), zatim SSL, timeout i
   nepostojeći host. Dokumenta na poslužitelju više nema, pa
   ponavljanje za 24 h samo napuhuje broj grešaka na ploči.

## Odluka

- Svaka LibreOffice konverzija dobiva vlastiti profil
  (`-env:UserInstallation` u privremenom direktoriju), pa
  paralelne konverzije ne padaju.
- Razlog neuspjelog renderiranja bilježi se u `ocr_error`.
- Trajno nedostupan dokument (HTTP 404/410, nepostojeći host)
  dobiva završni status `nedostupno`: ne ponavlja se, ne broji
  se kao greška na ploči i za brisanje datoteka vrijedi kao
  završen OCR. Timeout, 5xx, 429 i SSL ostaju prolazne greške
  s ponavljanjem za 24 h.
- SVG je vektorski tekst: tekst se izvlači iz `<text>` elemenata
  bez OCR-a; SVG bez teksta je `bez-teksta`.
- Postojeći `ne-moze-renderirati` vraćaju se u red odmah nakon
  deploya (ne čekaju 24 h), a postojeće 404/DNS greške
  preoznačuju se u `nedostupno`.
