# ADR 0014: Vision/OCR za dokumente bez teksta

Datum: 2026-12-30. Odluka vlasnika: ako ekstrakcija ne nađe znakove,
upogoniti vision model na ffosaiju, za sve vrste dokumenata i slike,
sve stranice, plain tekst u bazu s oznakom kako je dobiven,
retroaktivno za postojeće.

## Odluka

- Lanac po stranici (mjereno 2026-12-30 na primjeru mzozt PDF-a):
  Tesseract `hrv+eng` (~0,8 s/stranica, dobra dijakritika) →
  `deepseek-ocr:3b` vision (~157 s/stranica pod opterećenjem) →
  `qwen3-vl:8b` vision. Vision se upogonjuje kad klasični OCR ne
  nađe znakove; obrnuti red bi 13.219 dokumenata bez teksta radio
  mjesecima. PaddleOCR se ne
  instalira: težak (paddle/torch), slabija hrvatska dijakritika od
  Tesseracta, a vision modeli već pokrivaju skenirane dokumente.
- Renderiranje: PDF PyMuPDF 150 dpi, uredski formati LibreOffice u
  PDF pa render, slike izravno (Pillow).
- Tekst svih stranica u `document_text.extracted_text` (plain,
  anonimiziran), `extraction_method='vision-ocr'`,
  `tool='vision:<model>'` ili `ocr:tesseract-hrv-eng` (migracija 007).
- Chunkovi u `text_chunk` (embedding postojećim servisom), tvrdnja
  stručnjaku za sadržaj s FK dokazom na document_text/text_chunk
  (`--tvrdnje`).
- Retroaktivno: servis `praprod-vision-ocr` prolazi postojeće
  dokumente bez teksta; dokumenti bez datoteke na disku preuzimaju se
  (`--preuzmi-nedostajuce`). Samostalne slike opcijom `--slike`.
- Bez novog pobiranja: OCR radi samo nad već pobranim/preuzetim
  sadržajem (vlasnikova pauza nakon poddomena ostaje).

## Posljedice

- Skenirani PDF-ovi i slike postaju pretraživi (RAG) i dokaz tvrdnji.
- OCR je spor (vision model po stranici); red se prazni u pozadini,
  nice prioritet da ne guši web/embedding.
