# PRAPROD — Praćenje i analiza promjena na .hr domeni

Javni repozitorij koda projekta **PRAPROD** (581-UNIOS-66), Filozofski fakultet
Osijek, voditelj Tomislav Jakopec. Projekt od 2025. do 2029. longitudinalno
prati .hr domenski prostor: tehničke, sadržajne i aspekte digitalnog
kontinuiteta, uz lokalnu analizu velikim jezičnim modelima.

## Radni paketi

- **RP1** Kontinuirano pobiranje i pohrana podataka
- **RP2** Tehnička analiza (W3C, WCAG, brzina, PWA)
- **RP3** Sadržajna analiza (SEO, vizualni elementi, kulturna baština)
- **RP4** Analiza elemenata digitalnog kontinuiteta (privatnost, sigurnost,
  digitalna trulež, otvoreni obrazovni sadržaji)

## Struktura

- `crawler/` — pobiranje stranica i resursa
- `domain_data_crawler.py` — DNS i WHOIS podaci o domeni
- `tech_analyzer.py` — prepoznavanje tehnologija
- `database.sql` — shema relacijske baze (PostgreSQL)
- `uzorak/uzorak-100.csv` — razvojni uzorak od 100 .hr URL-ova po kategorijama
- `pipeline/`, `planner/` — projektna dokumentacija i planiranje
- `tvrdnje/` — informacijski sustav (port 3100): **tvrdnje po stručnjaku**
  (svaki stručnjak svoj paket po području i svoj kod za prijavu; admin vidi
  sve i statistiku po stručnjaku), pobiranje, **Promjene**
  (link rot i semantički drift iz dnevnih snapshotova, `/promjene`); u detalju
  domene (Pobiranje i Promjene) prikazuje **snimku naslovnice i vision opis
  dizajna**; **javni dashboard** bez prijave na `/javno`
  (hrvatski, `?lang=en` engleski) i `/javno.json`: samo agregati uzorka
  (statusi, kategorije, tehnologije, TLS, prosjeci Lighthouse/WCAG, trend
  dostupnosti, link rota i drifta), serverski SVG grafovi bez vanjskih
  CDN-a, bez imena domena, tvrdnji i osobnih podataka; **Nove domene**
  (`/nove-domene`, iza prijave): .hr domene prvi put viđene u CT logovima,
  filtri po danu/uzorku, pretraga, statistika po danu i izdavatelju, izvoz;
  na javnom dashboardu samo agregat po danu, bez imena
- `scripts/generiraj_tvrdnje.py` — idempotentno generiranje paketa tvrdnji po
  stručnjaku iz snapshotova, snimki s vision opisima i pilot paketa
  (Hasenay/Horvat kontinuitet i baština, Velagić sadržaj/nakladništvo,
  Selthofer vizualno, Hocenski tehničko/autorska prava, Volner povijest,
  Dukić statistika, Jakopec pilot); svaka tvrdnja s dokazom, otprilike svaka
  četvrta namjerno upitna (oznaka samo na poslužitelju)
- `scripts/snapshot.py` — snapshot uzorka, samo ručno pokretanje
  (ADR 0105: bez samostalnih zakazanih poslova)
- `scripts/snimke.py` — snimke naslovnica (headless Chromium/Playwright,
  1280×800 JPEG, datoteke u `SNIMKE_DIR`, zapis i hash u tablici
  `praprod_snimka`) i vision opis dizajna na hrvatskom lokalnim modelom na
  Ollami (zadano `gemma4:31b`, pričuva `qwen3-vl:8b`); vrsta posla
  pobiranja. Domene kojima `robots.txt` zabranjuje pobiranje ne snimaju se.
- `scripts/lighthouse.py` — Lighthouse audit naslovnica (Node LTS u
  `/opt/praprod/node`, paket u `/opt/praprod/lighthouse`, Chromium iz
  Playwright instalacije preko `CHROME_PATH`): ocjene performance /
  accessibility / best-practices / SEO, metrike LCP/CLS/TBT/FCP/SI/TTI i
  WCAG prekršaji iz axe audita u tablici `praprod_lighthouse` vezanoj uz
  snapshot; vrsta posla pobiranja. Robots-zabrana se poštuje (samo
  zapis, bez audita). U informacijskom sustavu: panel u detalju Pobiranja,
  prosjeci/najbolji/najgori u Statistici pobiranja i filtar najmanje
  Lighthouse ocjene u popisu Pobiranja.
- `scripts/nove_domene_ct.py` — nove .hr domene iz Certificate
  Transparency logova preko vlastitog CertStream poslužitelja na ffosaiju
  (certstream-server-rust, samo localhost, SSE tok filtriran na "hr";
  crt.sh upit za cijeli .hr vraća 502/timeout, provjereno 2026-12-29).
  Sakupljač radi samo ručnim pokretanjem (ADR 0105 ukida stalno
  sakupljanje i dnevni cron izvještaj);
  deduplikacija na registrabilnu domenu i SHA-256 otisak certifikata,
  oznaka domena iz uzorka, tablice `praprod_nova_domena`,
  `praprod_ct_certifikat` i `praprod_ct_dohvat`. "Nova" znači prvi put
  viđena u našem praćenju, ne nužno tek registrirana (obnova certifikata)
- `tests/` — testovi

Popis svih .hr domena (CARNET) ne objavljuje se u ovom repozitoriju.

## Etika pobiranja

Pobiranje poštuje `robots.txt`, ograničava učestalost zahtjeva prema istom
poslužitelju i anonimizira osobne podatke (OIB, e-pošta, telefon) prije
pohrane. Alat se identificira informativnim User-Agent zaglavljem.

## Pokretanje testova

```bash
python -m pytest tests/
```

## Licenca

MIT, vidi [LICENSE](LICENSE).
