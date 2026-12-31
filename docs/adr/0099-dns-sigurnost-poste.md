# ADR 0099: DNS sigurnost pošte

Datum: 2026-12-31. Odluka vlasnika: „može DNS pošte i sigurnost“,
uz backlog stavku da se model promjene kao zasebnog događaja radi
tek nakon prvog uspješnog pobiranja (docs/backlog.md).

## Odluka

Statistika domene (postojeći trajni worker, bez nove vrste posla)
uz MX, SPF, DMARC i DNSSEC prikuplja i:

- DKIM selektore među uobičajenim nazivima velikih pružatelja
  (`<selektor>._domainkey`, RFC 6376) — selektor se izvana ne može
  otkriti, pa nepostojanje među ispitanima nije dokaz da DKIM
  ne postoji i tako se i prikazuje;
- MTA-STS zapis (`_mta-sts`, RFC 8461) i policy datoteku
  `https://mta-sts.<domena>/.well-known/mta-sts.txt` (samo kad
  zapis postoji, najviše 4 kB);
- TLS-RPT (`_smtp._tls`, RFC 8460), BIMI (`default._bimi`) i
  CAA zapise (RFC 8659);
- DMARC se nasljeđuje s registrirane domene kad poddomena nema
  vlastiti zapis (RFC 7489).

Sirovi zapisi i vrijeme mjerenja (`mail_security_checked_at`)
čuvaju se u `crawling_domain` (migracija 030) kao dokaz.
Tumačenje je čista funkcija `tvrdnje/dns_posta_procjena.py`:
ocjena (dobra / djelomična / slaba / nepoznato) i nalazi
kritično / upozorenje / dobro s razlogom, korakom što napraviti
i izvorom (RFC), hr/en — edukativna komponenta kao postkvantna
spremnost (ADR 0087). Prikaz u panelu Statistika domene, grupa
„DNS sigurnost pošte“; javni dio samo agregati (ocjene i najčešće
slabe točke) bez naziva domena.

Worker poštuje pauzu pobiranja (ADR 0022), FIFO po pobiranju i
izolaciju greške po domeni (ADR 0082); domene bez mjerenja
sigurnosti pošte ulaze u mete i kad im je ostala statistika
svježa. Cilj skala cca 150.000 domena: jeftini DNS upiti,
policy datoteka samo uz MTA-STS zapis.

## Posljedice

- Nova migracija 030, bez DROP-a; postojeće domene dopunjuju se
  u sljedećim ciklusima workera statistike domene.
- Ocjena ne ulazi u kriterije nagrade PRAPROD domena (ADR 0094)
  dok vlasnik ne odluči drugačije.
