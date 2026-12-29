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
- `tvrdnje/` — informacijski sustav (port 3100): tvrdnje, pobiranje, **Promjene**
  (link rot i semantički drift iz dnevnih snapshotova, `/promjene`)
- `scripts/snapshot.py` — dnevni snapshot uzorka (cron 03:15)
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
