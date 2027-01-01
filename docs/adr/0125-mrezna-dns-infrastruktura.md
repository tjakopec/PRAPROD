# ADR 0125: Mrežna i DNS infrastruktura kao vrsta posla

Datum: 2027-01-01. Odluka vlasnika: nova vrsta posla pobiranja
„Mrežna i DNS infrastruktura“, zadano isključena, objedinjena s
dosadašnjim DNS mjerenjem pod novim nazivom.

## Odluka

- Vrsta posla `job_network_dns`, zadano isključena; vlasnik je
  uključuje u postavkama pobiranja (Novo/Uredi/Novi nacrt).
- Objedinjuje DNS sigurnost pošte (ADR 0099: DNSSEC, SPF, DKIM
  selektori, DMARC, MTA-STS, TLS-RPT, BIMI, CAA) — isti kod kao
  statistika domene, već izmjereno u istom pobiranju ponovno se
  koristi umjesto ponovnih DNS upita — s novim mjerenjima:
  - IPv6 spremnost: AAAA zapis i stvarna dostupnost (TLS na
    IPv6:443). Bez IPv6 izlaza stroja dostupnost je nepoznata
    (NULL), ne lažno „ne radi“.
  - ASN i pružatelj preko Team Cymru DNS TXT upita, bez vanjskog
    API ključa; priručna memorija po IP-u i ASN-u u batchu
    (cilj 150.000 domena, mnoge dijele IP/pružatelja). Cloud
    sustav iz postojeće detekcije (ADR 0070) kad je poznat.
    Time se vidi koncentracija na pružatelje i single point of
    failure ekosustava.
  - HTTP/2 preko ALPN pregovaranja (h2); HTTP/3 preko najave
    (Alt-Svc zaglavlje i/ili HTTPS/SVCB zapis alpn=h3). Dokaz je
    najava, ne puni QUIC dohvat — metoda se zapisuje.
- Zapis po domeni u `domain_network_dns`, hide/show panel u
  Statistici domene, nadzorna ploča poslova (čeka/u tijeku/
  greške + popis), završetak pobiranja broji vrstu.
- Bez ponovnih pokušaja (ADR 0105); pauzirano/nacrt se ne
  obrađuje, FIFO po pobiranju, worker 16 paralelno.
- Javno samo agregati: udjeli IPv6/DNSSEC/SPF/DMARC/HTTP/2/
  HTTP/3 i koncentracija po ASN-u i cloud sustavu, bez naziva
  domena.
