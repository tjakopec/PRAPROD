# ADR 0063 — Upravljač opterećenja (autoscaler, cilj ~80 % CPU)

Datum: 2026-12-31. Odluka vlasnika: stroj sam, kad ima poslova, radi
što više — dogovorenih oko 80 % CPU-a; prijedlog upravljača odobren.

## Zašto je stroj „spavao"

- Paralelizam premalen za 32 jezgre: crawler 4 instance, embedding 2
  (GPU), snimke/Lighthouse/W3C/tehnologije/statistika/postkvantna po
  jedna sekvencijalna instanca.
- OCR tvrdno ograničen na `CPUQuota=800%` (8/32 jezgre), batch 12
  čekao je najsporiji dokument (mrežni timeouti, veliki PDF-ovi);
  red OCR-a 16.105 dokumenata uz tempo ~216/sat, CPU idle ~89 %.

## Odluka

- `scripts/upravljac_opterecenja.py` (`praprod-upravljac-opterecenja`,
  ciklus 60 s): CPU iz `/proc/stat`, redovi aktivnih + završenih
  pobiranja istim brojenjem kao ploča poslova.
- Crawler instance `praprod-crawler@1..N`, baza 4, najviše 24, po
  dubini reda (posao se uzima s `FOR UPDATE SKIP LOCKED`); razmak
  2 s/host ne mijenja se — paralelno se radi više hostova, tuđi
  poslužitelji se ne opterećuju više.
- OCR/vision: do 8 procesa (GIL: jedan proces ~1 jezgra za ekstrakciju), po procesu 8 niti/batch 32, OMP_THREAD_LIMIT=1, preuzimanje advisory lockom, `CPUQuota` dinamički
  800/1600/2000 % prema redu i CPU-u (`set-property --runtime`, bez
  restarta workera).
- Snimke/Lighthouse/W3C: dodatne template instance `@2..@N`
  (snimke i Lighthouse do 6, W3C do 4); posao se preuzima advisory
  lockom po stranici (`pg_try_advisory_lock`, prozor kandidata pa
  lock pa limit), pa nema dvostrukog rada.
- Batch slice `praprod-batch.slice`, `CPUQuota=2600%` (26/32 jezgre
  ≈ 80 %): batch poslovi ukupno ne prelaze cilj, web i AI korisnici
  izvan slicea zadržavaju prednost (uz dosadašnji `CPUWeight=20`).
- Histereza: rast odmah, gašenje dodatnih instanci tek nakon 3
  ciklusa; iznad 88 % CPU-a nema rasta, iznad 94 % dodatne instance
  se gase. Bazne instance upravljač nikad ne gasi.
- Tehnologije/statistika domene/postkvantna ostaju jedna instanca
  (mrežno vezane, malo CPU-a); embedding ostaje 2 GPU workera.

## Granice

- Kad je posao mrežno vezan na malo hostova, CPU ostaje ispod cilja —
  to je pristojnost prema tuđim poslužiteljima, ne kvar.
- Deploy bez restarta stroja; crawler@1..4 i embedding se ne
  restartaju (stale lock crawlera je 6 h), u slice ulaze pri
  sljedećem prirodnom restartu, nove instance odmah.
