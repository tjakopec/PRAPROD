# ADR 0064 — Poslužitelj: gumb „Izmjeri sada“

Datum: 2026-12-31. Odluka vlasnika: na programu Poslužitelj uz
zadnje mjerenje treba gumb „Izmjeri sada“, da sam može vidjeti
trenutno stanje kad poželi, bez čekanja crona.

## Odluka

- Ekran Poslužitelj ima gumb „Izmjeri sada“ / „Measure now“ uz
  zadnje mjerenje (i kad mjerenja još nema). Klik onemogućuje gumb
  i prikazuje „Mjerenje u tijeku…“ / „Measuring…“, da se ne pokrene
  dvaput.
- Akcija `POST /upravljanje/posluzitelj-izmjeri` dostupna je samo
  voditelju (admin), kao ostale upravljačke akcije. Mjerenje je
  sinkrono: isto `scripts/mjerenje_servera.py:izmjeri()` kao cron
  (CPU/RAM/disk/GPU/modeli/servisi/mreža), pa preusmjeravanje natrag
  na Poslužitelj s novim zadnjim mjerenjem.
- Upis je jedan za cron i gumb:
  `api/upravljanje.py:spremi_mjerenje_servera()` upisuje u
  `server_metric` i bilježi akciju u `upravljanje_log`
  (actor = `cron` za automatsko, slug voditelja za ručno).
- Cron svakih 5 min ostaje nepromijenjen; ručno mjerenje samo
  dodaje redak u povijest.
