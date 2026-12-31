# ADR 0086 — OCR optimizacija: deduplikacija, mrtvi hostovi, vision spori red

Datum: 2026-12-31. Status: prihvaćeno (vlasnik odobrio nakon
dijagnoze reda od 11.851 dokumenata + 41.003 slike i 196 grešaka).

## Dijagnoza (živa baza, 19:17)

- 196 grešaka: 174 dokumenta istog mrtvog hosta
  (`arhiva.fthm.hr`, No route to host), svaki pokušan zasebno,
  prolazna greška s ponavljanjem za 24 h.
- Od 11.850 kandidata dokumenata 4.077 (34 %) već ima gotov tekst
  za isti `content_hash_sha256` na drugom resursu; 8.094 lokalnih
  kandidata ima samo 2.711 različitih hashova. Slike: 41.003
  kandidata, 20.031 različitih hashova.
- 3.756 kandidata bez datoteke, od toga 604 već ima zabilježen
  HTTP 404 od crawlera, a OCR ih ipak preuzima.
- Vision: deepseek-ocr 48× HTTP 500 (CUDA OOM) i qwen3-vl 16×
  timeout od 15 min u zadnjem satu, 1 uspješan dokument, naspram
  518 Tesseract. Vision se pozivao po stranici čim Tesseract da
  manje od 20 znakova, pa je prazna/naslovna stranica velikog
  dokumenta blokirala nit.
- Preuzimanje: 3 pokušaja × 300 s timeout po mrtvom hostu.

## Odluka

1. **Deduplikacija po hashu.** Kandidat s gotovim tekstom istog
   `content_hash_sha256` na drugom resursu kopira tekst/chunkove
   bez OCR-a. Advisory lock je po hashu kad postoji, pa paralelni
   procesi ne OCR-aju isti sadržaj. Unutar batcha isti hash i isti
   URL obrađuju se jednom, sljedbenici kopiraju rezultat.
2. **Mrtvi hostovi završno.** No route to host / connection
   refused / network unreachable = `nedostupno` za ovo pobiranje
   (kao 404/DNS, ADR 0076), bez ponavljanja za 24 h. Resurs s
   crawlerovim statusom 404/410 ne preuzima se ponovno.
   Preuzimanja s istog hosta najviše 2 paralelno po batchu i
   procesu; ako vođa javi nedostupno, sljedbenici se označavaju
   bez pokušaja (circuit breaker). Preuzimanje 60 s, najviše 2
   pokušaja, trajne greške bez ponavljanja.
3. **Vision spori red.** Tesseract prvo za cijeli dokument;
   vision samo ako ukupan tekst ne prolazi prag, samo na
   neprazne stranice, najviše 30 stranica po dokumentu
   (`OCR_VISION_MAKS_STRANICA`), timeout 180 s
   (`OCR_VISION_TIMEOUT`), najviše 3 paralelna vision poziva
   globalno preko file-lock slotova u data direktoriju
   (`OCR_VISION_PARALELNO`), osigurač: 3 uzastopne greške =
   pauza visiona 10 min u tom procesu. Tesseract timeout 120 s.
4. **Kvota.** Autoscaler: velik OCR red (> 2.000) i CPU < 70 %
   daje ukupnu kvotu 2600 % (puna batch kvota) umjesto 2000 %.

Postojeće greške mrtvog hosta u bazi preoznačavaju se u
`nedostupno` pri deployu, da ploča odmah pokaže stvarno stanje.
