# ADR 0042: Trajni OCR/vision worker i tempo ploče

Datum: 2026-12-31.

## Kontekst

Na nadzornoj ploči OCR/vision je pokazivao 75 poslova u redu, tempo 0
i nepoznatu procjenu. Servis `praprod-vision-ocr` bio je jednokratan
(`Type=oneshot`, bez timera) i neaktivan, pa nove dokumente aktivnog
pobiranja nitko nije preuzimao. Ploča i worker uz to nisu brojili iste
kandidate: ploča je isključivala svaki dokument s gotovim tekstom,
worker samo onaj s više od 20 znakova, pa je worker stvarno vidio 126
kandidata. Tempo se računao iz `document_text.created_at`, iako OCR
često ažurira postojeći redak i ne mijenja taj datum.

## Odluka

- `praprod-vision-ocr` je trajni worker (`Type=simple`,
  `Restart=always`, predložak u `ops/systemd/`), kao ostale vrste
  poslova. Provjerava red svakih 30 sekundi; pun batch od 12 odmah
  nastavlja, inače čeka.
- Obrađuje samo pobiranja s uključenom vrstom OCR/vision koja nisu
  pauzirana ni u nacrtu; završeno pobiranje smije dovršiti obradu.
  Dokumenti idu prije slika. Dokumenti prolaze puni lanac
  Tesseract → vision modeli i dobivaju tvrdnju stručnjaku, slike samo
  Tesseract da prazne slike ne troše GPU.
- Svaki pokušaj bilježi se na resursu (`page_resource.ocr_checked_at`,
  `ocr_status`, `ocr_error`, migracija 015). Rezultat `ok` i
  `bez-teksta` ne ponavlja se automatski; prolazne greške
  (`ne-moze-renderirati`, `nema-datoteke`, `greska`) ponavljaju se tek
  nakon 24 sata. Tako se isti neuspjeli dokument ne vrti u krug.
- Gotovi rezultati batcha upisuju se čim završe, ne tek kad završi
  najsporiji dokument batcha.
- Ploča poslova za dokumente broji isti uvjet kao worker i tempo
  računa iz `ocr_checked_at` zadnjeg sata, uz ekstrapolaciju zadnjih
  10 minuta. Bez izmišljenog minimuma: trajanje ovisi o broju stranica
  i vision fallbacku, pa je procjena do prvog završenog pokušaja i
  dalje pošteno nepoznata.

## Posljedice

- Novo pobiranje s uključenim OCR/vision više ne čeka ručno
  pokretanje servisa.
- Broj u redu može porasti u odnosu na staru ploču jer uključuje i
  dokumente čiji je klasično izvučeni tekst prekratak (≤20 znakova).
- Nakon prvih završenih pokušaja tempo i procjena postaju vidljivi;
  dokumenti bez teksta izlaze iz reda umjesto da ga trajno pune.
