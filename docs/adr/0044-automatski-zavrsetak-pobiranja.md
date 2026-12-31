# ADR 0044: Automatski završetak pobiranja

Datum: 2026-12-31.

## Kontekst

Pobiranje je ostajalo u statusu aktivno i kad su svi zadani poslovi
bili gotovi, dok ga vlasnik ručno ne završi. Time se aktivno i gotovo
miješalo na ploči poslova, u redu poslova i kod RAG pretrage, koja
traži završeno pobiranje sa završenim embeddingom.

## Odluka

- Trajni worker `praprod-zavrsetak`
  (`scripts/zavrsetak_pobiranja.py --trajni`, predložak u
  `ops/systemd/`) svakih 60 sekundi provjerava aktivna pobiranja.
- Pobiranje završava samo kad nema preostalih poslova **uključenih**
  vrsta (pobiranje, embedding, OCR/vision, snimke, Lighthouse/WCAG,
  tehnologije, W3C), po uvjetima workera pojedine vrste: i
  pojedinačno pauziran posao pobiranja čeka, OCR čeka dokumente i
  slike uključujući prolaznu grešku kojoj ponavljanje tek slijedi,
  snimke/Lighthouse čekaju stranicu bez uspješnog zapisa.
- Prazno pobiranje bez domena ne završava samo od sebe. Pauzirano i
  nacrt se ne diraju; ručno završavanje ostaje.
- Datum završetka (`crawling.enddate`) je datum zadnjeg posla
  uključenih vrsta, ne trenutak provjere; bez zabilježenog posla
  uzima se trenutak provjere. Prijelaz se bilježi u
  `upravljanje_log` (`status:done:auto`).

## Posljedice

- Pobiranje samo prelazi u završeno čim zadnji zadani posao završi,
  pa RAG i ploča poslova odmah vide pravo stanje.
- Vrsta posla čiji posao trajno pada s ponavljanjem (snimka,
  Lighthouse, OCR greška) drži pobiranje aktivnim dok ne uspije ili
  dok vlasnik vrstu ne isključi (pauza pa uredi) ili pobiranje ručno
  ne završi.
