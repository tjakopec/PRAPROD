# ADR 0058: HTTP telemetrija statistike domene bez praznih polja

Datum: 2026-12-31. Vlasnik je primijetio da u statistici domene
nedostaju `response_time_ms`, `detected_encoding`,
`content_length_bytes` i `status_reason`.

## Uzrok

Provjera baze: od 53 provjerene domene 49 ima status, a sva četiri
polja popunjena su samo kod dijela. `detected_encoding` čitao se
samo iz `charset` u Content-Type zaglavlju, pa je ostajao prazan
kod poslužitelja koji šalju samo `text/html`. Kod HTTP greške
(403/503) tijelo se nije čitalo pa su `detected_encoding` i
`content_length_bytes` ostajali prazni i kad je charset bio u
zaglavlju. Redci bez ikakvog odgovora (dohvat nije uspio) nemaju
nijedno polje i rješava ADR 0057 (www host, SSL pričuva,
ponovna provjera).

## Odluka

Worker statistike domene istu telemetriju puni za uspješan
odgovor i HTTP grešku. Kodiranje se detektira redom: charset iz
zaglavlja, BOM, meta oznaka u HTML-u, pa provjera je li tekst
valjan UTF-8. Veličina je Content-Length zaglavlje kad postoji,
inače duljina pročitanog tijela. Domene kojima uz postojeći
status nedostaje bilo koje od četiri polja ponovno se provjeravaju
nakon 24 sata, da se postojeći redci dopune bez vrtenja u krug.
