# ADR 0088 — HTTP statusi dokumenata i šifrarnik tipova dokumenata

Datum: 2026-12-31. Odluka vlasnika.

## Kontekst

OCR greške (ponavljanje za 24 h) narasle su na 658: 594 dokumenta
jednog hosta vraćala su HTTP 500 (datoteke na poslužitelju ustanove
pokvarene, naslovnica radi), uz 118 HTTP 403 i ostale statuse.
Greška nastaje pri preuzimanju, prije OCR-a; nije hardver (GPU/CPU/
RAM) nego odgovor tuđeg poslužitelja. Vlasnik: „takve dokumente za
koje piše da su tamo a zapravo dobe 500 treba staviti status 500 i
to je to. Isto je i za druge statuse… ako se to zapiše i ide se
dalje.“ Uz to: svaki novi format treba dobiti podršku i zapisano
pravilo, a MIME tip dokumenta treba biti u bazi sa šifrarnikom
tipova i čime se koji obrađuje.

## Odluka

- **HTTP status = nalaz, ne greška.** Dokument koji pri dohvaćanju
  vrati HTTP status greške (bilo koji, uključujući 500/403/404/429)
  dobiva zabilježen `status_code` na resursu i završni OCR status
  `nedostupno`, uz razred razloga: 404/410 mrežna trulež, 401/403
  pravo pristupa, 5xx greška poslužitelja. Bez ponavljanja za 24 h,
  bez brojanja u OCR greške na ploči. Ako je crawler status već
  zabilježio i datoteke nema, OCR ne preuzima ponovno. Timeout, SSL
  i mrežne greške bez HTTP odgovora ostaju prolazne (ponavljanje),
  mrtav host završan (ADR 0086). Postojeće OCR greške s HTTP
  statusom preoznačuju se u `nedostupno` uz očuvan status.
- **MIME tip u bazi.** Deklarirani tip već postoji
  (`page_resource.mime_type` iz Content-Type). Migracija 024 dodaje
  `detected_mime_type` (stvarni tip iz magic bajtova sadržaja, jer
  poslužitelji često šalju krivi tip) i vezu `document_type_id`.
- **Šifrarnik `document_type`**: MIME tip (jedinstven), ekstenzije,
  naziv/opis hr/en, kategorija (dokument/slika/arhiva/ostalo),
  **čime se obrađuje**, status podrške (podržan / djelomično / čeka
  podršku / nepodržan), prvi/zadnji viđen, aktivan, redoslijed.
  Uređuje se u Šifrarnicima (pretraga, filtar podrške, straničenje
  po 10, broj dokumenata po tipu), promjene u `upravljanje_log`.
- **Novi format**: OCR worker ga automatski upisuje u šifrarnik kao
  „čeka podršku“, dokument dobiva status `ceka-podrsku` (ne vrti se
  u krug). Kad se podrška doda i status postavi na „podržan“,
  dokumenti tog tipa vraćaju se u red da sljedeći put prođu.
  Pravilo je zapisano i u `AGENTS.md`.
- **Rutiranje po stvarnom tipu**: ekstrakcija/renderiranje biraju se
  prema prepoznatom MIME tipu kad se razlikuje od ekstenzije URL-a
  (npr. PDF koji je zapravo HTML).

## Posljedice

- OCR greške padaju s ~760 na prolazne (timeout/SSL/renderiranje);
  HTTP statusi ostaju vidljivi na resursu kao nalaz o .hr domeni.
- Sadržaj nedostupnih dokumenata nije izgubljen našom greškom:
  izvor je nedostupan; novo pobiranje ih ponovno provjerava.
