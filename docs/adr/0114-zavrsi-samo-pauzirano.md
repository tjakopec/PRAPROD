# ADR 0114 — Završi samo na pauziranom pobiranju

Datum: 2027-01-01. Odluka vlasnika.

## Odluka

Akcija **Završi** omogućena je samo ako je pobiranje **pauzirano**.
Pauziranje zaustavlja sve vrste poslova; tek tada čovjek odlučuje
završiti li pobiranje.

- Gumb „Završi“ vidljiv je uvijek (osim na završenom pobiranju), ali
  je u aktivnom i nacrtu stanju **onemogućen**, s objašnjenjem da je
  završetak moguć samo na pauziranom pobiranju.
- Na pauziranom pobiranju klik otvara **modalni panel potvrde**
  (hr/en) koji navodi broj neodrađenih domena i posljedicu.
- Završetak svim **neodrađenim domenama** (`queued`/`running`/
  `paused`) stavlja datum završetka (`enddate`), status `cancelled`
  i napomenu „Obrada domene prekinuta od strane čovjeka.“ (prikaz
  hr/en u Statistici domene). Nije greška i ne ponavlja se —
  nova provjera ide s novim pobiranjem (ADR 0105).
- Backend (`api/upravljanje.py:set_wave_status`) također odbija
  završetak pobiranja koje nije pauzirano; završetak i broj
  prekinutih domena bilježe se u `upravljanje_log`.
