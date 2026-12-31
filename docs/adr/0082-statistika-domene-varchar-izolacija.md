# ADR 0082 — Statistika domene: skraćivanje varchar polja i izolacija greške

Datum: 2026-12-31. Status: prihvaćeno (popravak kvara).

## Kontekst

Worker `praprod-statistika-domene` pao je u restart petlju
(257 restarta): domena `shop.gradri.uniri.hr` radi beskonačnu
petlju preusmjeravanja, pa urllib kao razlog HTTP statusa vraća
poruku dulju od `status_reason VARCHAR(100)`. Upis je padao s
`value too long for type character varying(100)`, transakcija se
nije committa, domena je ostajala prva u redu i worker je nakon
restarta padao na istoj domeni. Statistika svih domena iza nje
stajala je.

## Odluka

- Sva ograničena varchar polja koja worker puni iz vanjskih
  podataka skraćuju se na duljinu stupca prije upisa
  (`skraceno()`): `status_reason` (100), `detected_encoding` (50),
  `server_header` i `content_type_header` (255), `whois_server`
  i `registrar_url` (255), `registrant_type` i `domain_type`
  (50), `tld` (20), `cloud_detection_source` (30) te geolokacija
  `country_code` (2), `country_name` (100), `city_name` (150),
  `time_zone` (64) i `source` (100). Puna zaglavlja i dalje
  ostaju u `response_headers_jsonb`.
- Greška na jednoj domeni u batchu bilježi se u log i domena se
  preskače (rollback samo te domene); ostale domene u batchu
  obrađuju se dalje, a domena se ponovno pokuša u sljedećem
  ciklusu. Isto vrijedi za dopunu geolokacija i cloud provjeru.
- Trajni worker ne pada zbog prolazne greške ciklusa (baza,
  mreža): čeka poll i pokuša ponovno umjesto restart petlje.

## Posljedice

- Jedna domena s neobičnim poslužiteljem više ne blokira
  statistiku ostalih domena ni ne ruši worker.
- Skraćeni `status_reason` i dalje nosi početak poruke, a status
  302 i lanac preusmjeravanja vide se u statistici domene.
