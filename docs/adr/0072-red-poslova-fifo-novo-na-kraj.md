# ADR 0072 — Red poslova FIFO: novo pobiranje na kraj

Datum: 2026-12-31. Status: prihvaćeno (vlasnikova odluka: „Red
poslova novi na kraj FIFO popravi ako nije“).

## Kontekst

Provjera 2026-12-31 pokazala je da red nije bio FIFO po pobiranju.
Crawler je poslove uzimao po `priority DESC, id`, a ostali workeri
po id-u domene/stranice/resursa. Svi prioriteti bili su 0, pa je
odlučivao id posla: početne domene novog pobiranja „Top 100“
(id 2745+) dobile su red prije poddomena starijeg pobiranja „Sva HR
sveučilišta“ otkrivenih nakon stvaranja novog pobiranja (id veći od
2984). Novo pobiranje imalo je 11 gotovih domena dok je starije
imalo 142 u redu, a najstarije aktivno „FFOS test #2“ još je
radilo. Novo pobiranje tako je preskakalo starija.

## Odluka

- Svi redovi poslova vezani uz pobiranje sortiraju prvo po
  `crawling_id` (najstarije pobiranje prvo), pa po id-u posla:
  pobiranje domena (unutar pobiranja i dalje `priority DESC` pa
  id), tehnologije, statistika domene, postkvantna provjera,
  snimke, Lighthouse/WCAG, W3C valjanost i OCR/vision (unutar
  pobiranja dokumenti i dalje prije slika).
- Novo pobiranje ide na kraj reda: njegovi poslovi uzimaju se tek
  kad starija aktivna pobiranja nemaju posla te vrste. Pauzirano i
  nacrt i dalje se ne obrađuju (ADR 0022), pa pauzirano starije
  pobiranje ne blokira novije.
- Embedding chunkova ostaje FIFO po id-u chunka (`tc.id`): chunkovi
  nastaju redoslijedom obrade pa novo pobiranje prirodno dolazi
  iza, a sortiranje po pobiranju nad milijunima chunkova usporilo
  bi dohvat stranice od 4096 (ADR 0051).
- Tekući poslovi se ne prekidaju; novi redoslijed vrijedi od
  sljedećeg preuzimanja posla nakon deploya.

## Posljedice

Starije pobiranje dovršava se prije novijeg u svakoj vrsti posla;
novo pobiranje čeka na kraju reda umjesto da preskače poddomene
starijeg otkrivene u međuvremenu. Kapacitet i paralelizam
(autoscaler, ADR 0063) ne mijenjaju se.
