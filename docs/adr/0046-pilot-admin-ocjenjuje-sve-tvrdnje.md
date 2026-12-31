# ADR 0046: Pilot (admin) vidi i ocjenjuje sve tvrdnje

Datum: 2026-12-31.

## Kontekst

Tvrdnje nastale OCR/vision obradom dodjeljuju se stručnjaku za sadržaj,
pa pilot (voditelj projekta, admin) u svom paketu nema nijednu tvrdnju
za testiranje toka potvrde. Admin je sve pakete vidio u popisu, ali
tuđu tvrdnju nije mogao ocijeniti: detalj je nudio samo pregled, a
odgovor je vraćao 403.

## Odluka

- Admin vidi sve pakete tvrdnji (kao i dosad) i kao pilot smije
  ocijeniti svaku tvrdnju.
- Pilot ocjena bilježi se pod adminom (`claim_answer` po paru
  tvrdnja + stručnjak), zasebno od ocjene dodijeljenog stručnjaka;
  ne mijenja njegovu ocjenu i ne postavlja status tvrdnje u
  `answered` — tvrdnja stručnjaku ostaje neobrađena.
- Na detalju tvrdnje admin vidi napomenu da je ocjena pilot ocjena
  (hr/en), oznaku ocjene stručnjaka i svoju pilot ocjenu; u popisu
  se pilot ocjena prikazuje uz ime stručnjaka.
- Navigacija „sljedeća“ i nadzorna ploča adminu ne nude tvrdnju koju
  je kao pilot već ocijenio.
- Stručnjak i dalje vidi i ocjenjuje samo svoj paket.
