# ADR 0045: Tvrdnje bez legacy_id

Datum: 2026-12-31.

## Kontekst

Tvrdnje uvezene migracijom imaju `legacy_id`, ali tvrdnje nastale u
sustavu (OCR/vision dokumenata) ga nemaju. Sučelje je kao identifikator
tvrdnje koristilo samo `legacy_id`, pa je popis prikazivao `None`, a
klik je vodio na `/tvrdnja/None` i golo „Nema“ na praznom bijelom
zaslonu. Isto je vrijedilo za vezanje odgovora stručnjaka.

## Odluka

- Identifikator tvrdnje u sučelju je `COALESCE(legacy_id, id)`:
  uvezene tvrdnje zadržavaju stari broj, nove koriste id iz baze.
- Odgovor stručnjaka upisuje se istim pravilom
  (`legacy_id = %s OR (legacy_id IS NULL AND id = %s)`).
- Nepostojeća tvrdnja prikazuje se unutar okvira aplikacije s
  objašnjenjem i poveznicom na popis (hr/en), ne kao goli tekst.
