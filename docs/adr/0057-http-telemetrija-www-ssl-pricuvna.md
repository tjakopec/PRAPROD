# ADR 0057 — HTTP telemetrija: www host, SSL pričuva, ponovna provjera

Status: prihvaćena (2026-12-31, vlasnikova odluka nakon nalaza da je
telemetrija za unidu.hr prazna).

## Kontekst

Worker statistike domene (ADR 0038) HTTP telemetriju dohvaćao je s
gole domene. Gola domena često nema A zapis (unidu.hr — postoji samo
www.unidu.hr), certifikat vrijedi samo za www (unizg.hr) ili je
certifikatni lanac nepotpun (unizd.hr), pa je telemetrija ostajala
prazna, a oznaka provjere sprječavala novi pokušaj.

## Odluka

- Kandidati za HTTP dohvat redom: host iz `realurl`-a, pa
  `www.<domena>`, pa gola domena (bez duplikata); prvi s HTTP
  statusom pobjeđuje. DNS i WHOIS ostaju na registriranoj domeni,
  IPv4/IPv6 uzimaju se s hosta koji se stvarno dohvaća.
- Kod SSL greške drugi pokušaj bez provjere certifikata samo radi
  telemetrije, uz napomenu o SSL grešci u `remarks`.
- `remarks` se pri svakoj obradi prepisuje, stara greška se ne
  zadržava; greška dohvata vidljiva je u HTTP grupi panela
  statistike domene (hr/en).
- Domene s praznim `status_code` ponovno se provjeravaju nakon
  24 h od zadnje provjere (ne u krug), pa se prolazne greške same
  popune.
