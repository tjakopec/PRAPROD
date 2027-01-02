# ADR 0130 — Optimizacija za 150.000 domena

Datum: 2027-01-02. Odluke vlasnika iz rasprave nakon mjerenja
pobiranja 22 (3 razine, sve vrste poslova).

## Kontekst

Mjerenje je pokazalo: duplih domena i stranica nema, ali isti
dokument pojavljuje se na više URL-ova unutar iste domene (oko
dvostruko), OCR/embedding radili su po pojavljivanju, embedding
dokumenta kretao je prije OCR-a, prvih stotinjak velikih domena
držalo je sve niti, puni UDP opseg portova na 50.000 IP adresa
trajao bi oko 24 dana, a brisanje pobiranja jednom transakcijom s
OR uvjetima skeniralo je velike tablice satima.

## Odluke

1. **Kanonski dokument i vezna tablica.** `crawling_document` po
   pobiranju i SHA-256 hashu sadržaja, bez datuma u dokumentu;
   `document_page` bilježi na kojoj je stranici dokument pronađen i
   kada (`found_at`). `page_resource.document_id` i
   `document_text.document_id` vežu pojavljivanje i tekst na
   kanonski dokument. Ekstrakcija, chunkovi, OCR i embedding rade
   se jednom po sadržaju, ne po pojavljivanju. Pojavljivanja se ne
   brišu (provenijencija, graf, promjene).
2. **Faze izvođenja.** OCR i embedding kreću tek kad pobiranje
   nema queued/running domena (ili je završeno); embedding
   dokumenta dodatno čeka OCR tog dokumenta. Datoteka dokumenta
   briše se nakon OCR-a i embeddinga; hash i veze ostaju, pa se
   duplikat prepoznaje i bez datoteke.
3. **Round-robin domena.** Velika domena nakon kvote (200 stranica
   ili 10 minuta) vraća se na kraj reda ako ima drugih domena u
   redu; zadani broj niti uvijek radi na različitim domenama,
   polite 2 s/host nepromijenjen, stranice se ne pobiru dvaput.
4. **Zadnja razina samo traženje poddomena.** Opcija pobiranja
   (`last_level_subdomains_only`, zadano isključena): na zadnjoj
   razini stranica se dohvaća i poveznice parsiraju samo za
   otkrivanje novih poddomena; bez chunkova, resursa, dokumenata
   i poslova po stranici na toj razini. Isključena = kao do sada.
5. **Portovi na kraju, UDP poznati.** Skeniranje kreće tek kad su
   sve domene pobiranja završene (sve IP adrese poznate, grupiranje
   po IP-u ostaje); UDP samo poznati portovi iz šifrarnika
   `port_type`, TCP puni opseg masscanom/nmapom polite tempom.
6. **Nadzorna ploča redom izvođenja.** Vrste poslova prikazuju se
   redom kako se izvode: pobiranje, analize, OCR, embedding,
   portovi na kraju.
7. **Brisanje u serijama.** `delete_wave` briše u serijama od
   5.000 stranica s commitom po seriji, svaki stupac zasebnim
   indeksiranim upitom (bez OR preko stupaca, bez učitavanja svih
   ID-eva u memoriju); datoteke serije uklanjaju se nakon commita
   ako nemaju preostalu referencu. Migracija 041 dodaje indekse
   za brisanje.
8. **Bez stropa stranica po domeni** — mjeri se koliko ih ima.

Migracija: `migracije/041_optimizacija_150k.sql` (idempotentna,
backfill kanonskih dokumenata i vezne tablice bez brisanja
podataka).
