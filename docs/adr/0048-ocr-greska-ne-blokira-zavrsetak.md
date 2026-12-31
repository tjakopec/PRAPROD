# ADR 0048: OCR greška ne blokira završetak, ploča prikazuje slike i greške

Datum: 2026-12-31.

## Kontekst

Pobiranje „FFOS test #1“ ostalo je aktivno iako red poslova nije
pokazivao nijedan posao. Uzrok je bio nesklad triju uvjeta:

- OCR worker obrađuje dokumente i slike veće od 20 kB; greška
  (`ne-moze-renderirati`, `nema-datoteke`, `greska`) ponavlja se tek
  nakon 24 sata (ADR 0042).
- Automatski završetak (ADR 0044) brojio je svaki resurs bez statusa
  `ok`/`bez-teksta`, pa je 30 svježih grešaka (17 dokumenata i 13
  slika) držalo pobiranje aktivnim najmanje 24 sata, a kod trajnog
  pada zauvijek.
- Ploča poslova brojila je samo dokumente i to nepokušane ili grešku
  stariju od 24 sata, pa je pokazivala 0.

## Odluka

- Preostali OCR poslovi za završetak su točno kandidati koje bi
  worker uzeo sada: dokumenti i slike bez gotovog teksta duljeg od
  praga, nepokušani ili s greškom starijom od 24 sata. Svježa greška
  ne blokira završetak; ponavljanje nakon 24 sata i dalje radi jer
  završeno pobiranje smije dovršiti obradu.
- Ploča poslova broji isti skup (dokumenti i slike, i u tempu), a
  svježe greške prikazuje zasebno uz naziv vrste („greške,
  ponavljanje za 24 h: N“, hr/en), i u glavnom panelu i u sklopivim
  panelima pauzirano/gotovo.
- Oznaka vrste je „OCR/vision dokumenata i slika“.

Ovo mijenja posljedicu ADR-a 0044 da OCR greška drži pobiranje
aktivnim dok ne uspije.

## Posljedice

- Pobiranje završava čim su svi zadani poslovi pokušani, iako dio
  OCR-a čeka ponavljanje; greške ostaju vidljive na ploči i u
  `page_resource.ocr_status`/`ocr_error`.
- Ako ponavljanje uspije na završenom pobiranju, tekst i tvrdnje
  nastaju naknadno, kao i kod ostalih vrsta koje smiju dovršiti
  obradu.
