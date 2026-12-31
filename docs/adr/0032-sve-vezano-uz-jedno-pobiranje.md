# ADR 0032 — Sve vezano uz jedno pobiranje

Datum: 2026-12-31. Odluka vlasnika: „Sve u aplikaciji mora biti vezano
za jedno pobiranje. Možda ćemo kasnije raditi kombiniranje pobiranja ali
za sada sve prebaci na jedno pobiranje.“

## Odluka

- Globalni odabir pobiranja na vrhu aplikacije (kolačić `pobiranje`,
  zadano aktivno, pa završeno, pa najnovije). Svi programi rade na
  odabranom pobiranju: nadzorna ploča i ploča poslova, tvrdnje (popis,
  detalj, statistika, izvoz), pregled pobiranja, promjene, nove domene,
  statistika, W3C, postkvantna, domene, red poslova, stranice,
  dokumenti i RAG.
- Tvrdnje pripadaju točno jednom pobiranju: `claim.crawling_id`
  (migracija 011, NOT NULL, FK). Stare tvrdnje bez pobiranja obrisane su
  u migraciji (vlasnik: „obrisati ih, još smo u razvoju“). Nove tvrdnje
  (vision/OCR, uvoz) dobivaju pobiranje iz dokaza; bez pobiranja se ne
  stvaraju.
- Stručnjak vidi samo tvrdnje odabranog pobiranja (i dalje samo svoj
  paket; admin sve pakete tog pobiranja).
- RAG pretražuje samo odabrano pobiranje, i to kad je završeno i
  embedding mu je završen (ADR 0029); opcija „sva pobiranja“ uklonjena.
- Red poslova i ploča: glavno odabrano pobiranje, ostalo pauzirano i
  gotovo u hide panelima (ADR 0027 prilagođen).
- Javni dashboard je po pobiranju: odabir `?pobiranje=`, zadano
  završeno pobiranje s najviše snapshotova; JSON nosi pobiranje.
- Iznimke po prirodi stvari: Podaci u bazi upravljaju svim pobiranjima
  (stvaranje, pauza, uređivanje, brisanje), a Poslužitelj i Šifrarnici
  su sustavski, ne pripadaju pobiranju.

## Posljedice

- Pregled pobiranja/promjene čitaju snapshot arhivu, pa za pobiranje bez
  snapshotova (sve osim dnevnog pulsa) pokazuju prazno; podaci tog
  pobiranja vide se u Podacima u bazi, stranicama i dokumentima.
- Kombiniranje pobiranja ostaje moguća buduća odluka; shema je za to
  spremna (svaki podatak ima put do `crawling_id`).
