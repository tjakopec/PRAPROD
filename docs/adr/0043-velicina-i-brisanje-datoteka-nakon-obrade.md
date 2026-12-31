# ADR 0043: Veličina kao metapodatak i brisanje datoteka nakon obrade

Datum: 2026-12-31.

## Kontekst

Vlasnik je odlučio da je baza s metapodacima relevantna, a datoteke
dokumenata, stranica i resursa mogu se obrisati nakon što su obrađene.
Slike se ne brišu. Provjera žive baze: svaki zapis s putanjom datoteke
ima veličinu (stranice `page.html_bytes`, resursi/dokumenti
`page_resource.file_size_bytes` i `content_length_bytes`); veličina
nedostaje samo zapisima bez preuzete datoteke (robots, greška dohvata),
gdje je pošteno nepoznata. Tvrdnje dosad nisu imale oznaku da je faza
tvrdnji za pobiranje završena.

## Odluka

- Veličina se bilježi za svaku preuzetu stranicu, resurs i dokument;
  kod prevelike datoteke iz `Content-Length` zaglavlja. Worker
  brisanja retroaktivno dopunjava veličinu s diska i iz zaglavlja.
- Trajni worker `praprod-brisanje-datoteka`
  (`scripts/brisanje_datoteka.py`, predložak u `ops/systemd/`)
  provjerava svakih 60 sekundi. Datoteke briše samo završenom
  pobiranju (`status='done'`) kad je sve uključeno završeno:
  embedding (nijedan chunk bez embeddinga), OCR/vision (svaki
  kandidat ima tekst ili završen OCR rezultat; prolazna greška čeka),
  tvrdnje (`crawling.claims_generated_at` ili postojeća tvrdnja), te
  tehnologije i W3C ako su uključene jer čitaju HTML/CSS s diska.
  Isključena vrsta posla nije prepreka: završeno pobiranje se ne
  uređuje, pa se vrsta više ne može uključiti.
- Brišu se HTML stranica i datoteke resursa/dokumenata. Slike
  (resursi vrste image / mime image/* / slikovna ekstenzija) i snimke
  zaslona nikad se ne brišu.
- U bazi ostaju putanja, veličina i hash; `file_deleted_at`
  (migracija 017) je naznaka „Datoteka obrisana“ u sučelju (hr/en).
  Zauzeće diska panela pobiranja broji samo neobrisane datoteke.
- Datoteke su content-addressed i mogu biti dijeljene: fizički se
  uklanja samo datoteka bez preostale neobrisane reference i bez
  reference slike/snimke. Zapis se označava obrisanim i kad fizička
  datoteka ostaje zbog drugog pobiranja.
- Brisanje se bilježi u `upravljanje_log` po pobiranju (broj zapisa,
  fizički uklonjenih datoteka).

## Posljedice

- Nakon brisanja nema ponovne obrade iz izvorne datoteke (novi OCR
  model, ponovni W3C); tekst, chunkovi, embeddingi, tvrdnje i
  metapodaci ostaju u bazi.
- Pobiranje bez ijedne tvrdnje i bez oznake faze tvrdnji ne briše
  datoteke dok se tvrdnje ne generiraju (oznaku postavljaju OCR
  tvrdnje i uvoz tvrdnji).
