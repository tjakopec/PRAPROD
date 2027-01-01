# ADR 0113 — Poveznice na stranici: hide/show panel

Datum: 2027-01-01. Odluka vlasnika.

## Odluka

Na svakoj stranici u domeni na pobiranju (Podaci u bazi → domena →
stranica) hide/show panel **Poveznice**, početno zatvoren:

1. Prvo se vidi **razina** stranice na pobiranju.
2. Ako je razina veća od 1, vidi se **s koje se poveznice došlo**
   na ovu stranicu (`page.parent_id`), klikabilan URL.
3. Zatim sve poveznice koje se nalaze na toj stranici, grupirane:
   prva grupa **.hr domena** (poveznice na URL unutar .hr domene),
   druga grupa **ostale poveznice** grupirane prema vršnoj domeni
   (.com, .org, ...). Broj poveznica po grupi (i po vršnoj domeni).
4. Poveznice su klikabilni URL-ovi (nova kartica). Duplikati se
   prikazuju jednom, uz navođenje broja pojavljivanja.

## Provedba

- Nova tablica `page_link` (migracija 035): jedan redak po ciljnom
  URL-u na stranici, `occurrences` broji pojavljivanja. Crawler pri
  obradi stranice bilježi svaku http/https poveznicu (uključivo
  dokumente, poddomene i poveznice izvan razine pobiranja);
  ponovna obrada iste stranice kreće od nule.
- Migracija radi backfill za već pobrane stranice iz
  `external_link` (vanjske) i podstranica (`parent_id`, unutarnje);
  broj pojavljivanja za stare podatke nije zabilježen, pa je 1.
  API ima i pričuvu istim izvorima ako `page_link` za stranicu
  nema redaka.
- `api/podaci.py:get_page` vraća `roditelj` i `poveznice`;
  grupiranje je čista funkcija `grupiraj_poveznice` u
  `tvrdnje/podaci_ui.py`, panel `_panel_poveznica`, hr/en oznake u
  `tvrdnje/i18n.py`.
- Samo u sustavu (prijavljeni); javno se ništa ne mijenja.
