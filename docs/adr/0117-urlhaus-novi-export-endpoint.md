# ADR 0117 — URLhaus novi export endpoint

Datum: 2027-01-01. Popravak uz ADR 0115, potvrda vlasnika
„Odobravam unatoč upozorenju“.

## Kontekst

URLhaus popis (ADR 0115) dohvaćao se sa starog endpointa
`https://urlhaus.abuse.ch/downloads/csv_recent/` s
Auth-Keyem u zaglavlju. Taj je endpoint ukinut i vraća
HTTP 410 Gone, pa lokalni popis na poslužitelju nije
nastao i URLhaus provjera nije radila. Vlasnik je nabavio
besplatan Auth-Key; ručna provjera s novim endpointom
vratila je HTTP 200 i popis, dakle ključ radi.

## Odluka

- Popis se dohvaća s novog export endpointa
  `https://urlhaus-api.abuse.ch/v2/files/exports/{AUTH-KEY}/recent.csv`;
  ključ ide u putanju URL-a, ne u zaglavlje.
- Ključ živi samo u okruženju na poslužitelju
  (`URLHAUS_AUTH_KEY` u `/etc/praprod/praprod.env`).
  URL s ključem nikad se ne zapisuje u log, grešku posla
  ni bazu: greška dohvata sanitizira se (URL i ključ
  zamjenjuju se s `***`) prije zapisa.
- Sve ostalo iz ADR 0115 ostaje: dohvat samo u okviru
  pobiranja s uključenom Sigurnošću preglednika, najviše
  svakih 5 minuta, lokalni popis, bez ključa provjera se
  bilježi kao nerađena, greška uz stari popis koristi
  stari, bez ponovnih pokušaja (ADR 0105).
- Rok dohvata produžen je na 180 s jer je recent.csv
  velik (deseci MB).
