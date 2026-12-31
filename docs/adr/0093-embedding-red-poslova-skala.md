# ADR 0093 — Embedding: red poslova, deduplikacija po stranici, skala

Datum: 2026-12-31. Vlasnik je primijetio da na nadzornoj ploči visi
`Embedding chunkova 42 · 0 · 68.397 · ~1 min` i traži da sustav radi
i kad se pusti kompletna .hr domena (cca 150.000 domena).

## Dijagnoza

Workeri `praprod-embedding@0/1` radili su i upisivali chunkove, ali
42 nije bio istih 42 chunkova: novi chunkovi stalno nastaju
pobiranjem i OCR-om. Red je izgledao kao da visi jer je svaki ciklus
imao tri skupa koraka:

- deduplikacija je radila `DISTINCT ON (chunk_text)` preko svih
  chunkova s embeddingom; na 1.089.644 chunkova (tablica 14 GB) sam
  izvor deduplikacije trajao je 8,5 s, a radila su ga oba workera u
  svakom ciklusu;
- kandidati su se tražili spajanjem `text_chunk` sa stranicama,
  dokumentima i resursima (1,3 s za stranicu), bez indeksa na
  chunkove bez embeddinga;
- nakon obrade manje od pune stranice worker je spavao punih 30 s,
  pa je i 42 nova chunka čekalo sljedeći poll. Ploča je uz to
  `radi` uvijek prikazivala kao 0.

Na 150.000 domena puni prolaz kroz `text_chunk` u svakom ciklusu
postaje usko grlo baze prije GPU-a, iako GPU može ~28.900
chunkova/min (ADR 0051).

## Odluka

- Tablica `embedding_job` (migracija 026): posao po chunku bez
  embeddinga, pobiranje, status queued/running/failed, pokušaji,
  sljedeći pokušaj, heartbeat i razlog. Okidač na `text_chunk`
  stvara posao čim nastane chunk bez embeddinga i uklanja ga kad
  embedding nastane bilo kojim putem; promjena teksta vraća i
  završnu grešku u red. Uključena vrsta i pauza provjeravaju se pri
  preuzimanju.
- Preuzimanje je FIFO po pobiranju pa chunku (ADR 0072),
  `FOR UPDATE SKIP LOCKED`, status running i heartbeat; zaglavljeni
  running bez heartbeat-a 20 minuta vraća se u red, nakon trećeg
  pokušaja završno `failed` s razlogom.
- Deduplikacija se radi samo za hashove preuzete stranice:
  hash indeks `idx_text_chunk_text_hash_embedding` na
  `sha256(chunk_text)` za chunkove s embeddingom. Na postojećoj bazi
  indeks se stvara `CONCURRENTLY` prije migracije da pobiranje i OCR
  ne stanu. Indeks na `embedded_at` ubrzava tempo ploče.
- Greška backenda (GPU/Ollama) vraća poslove u red s odgodom 60 s i
  ne broji pokušaj jer uzrok nije chunk; neispravan vektor broji
  pokušaj, odgoda 1 h pa 6 h, zatim završna greška.
- Trajni worker nakon obrade spava najviše 2 s (skuplja sljedeći
  mali batch), puni poll od 30 s vrijedi samo kad nema posla.
- Ploča broji iz reda: čeka = spremno sada, radi = running, greške
  = odgođeno ponavljanje i završne greške (hr/en). Automatski
  završetak pobiranja broji queued+running iz reda; završna greška
  ne blokira završetak, ali ostaje vidljiva na ploči.

## Posljedice

- Ciklus košta proporcionalno preuzetoj stranici, ne cijeloj
  tablici chunkova; mali red od nekoliko desetaka chunkova obrađuje
  se u sekundama umjesto poll + puni prolaz baze.
- Red sadrži samo chunkove bez embeddinga (gotovi se uklanjaju), pa
  ne raste s ukupnim brojem chunkova pobiranja.
