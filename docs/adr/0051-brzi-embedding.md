# ADR 0051: Brzi embedding chunkova (sentence-transformers na L40)

Datum: 2026-12-31.

## Kontekst

Embedding chunkova modelom bge-m3 preko Ollame (`/api/embed`, batch 32,
jedan sekvencijalni proces, `fetchall` svih kandidata, upis red po red)
trajao je predugo za velika pobiranja: izmjereno 2026-12-31 na ffosaiju
na pravim chunkovima (prosječno 1.445 znakova) ~2.473/min s batchom 32.
Veći batch (128: ~2.608/min, 256: ~2.717/min), četiri paralelna
workera na istu Ollamu (~2.739/min) i dvije Ollama instance na dvije
L40 (~3.210/min) gotovo ne pomažu: jedan llama.cpp runner je usko
grlo, ne batch ni paralelizacija zahtjeva. Za pobiranje od ~2.000
domena (~2 milijuna chunkova) to je ~13 sati samo embeddinga.

Namjenski vLLM/TEI poslužitelj u novom Docker kontejneru trenutačno
nije moguć: NVML biblioteka (580.196.11) ne slaže se s kernel
modulom (580.196.07) nakon ažuriranja paketa, pa stvaranje novog GPU
kontejnera pada; stroj se ne restartira bez fizičkog pristupa
vlasnika. Glavni vLLM model drži obje L40 (tensor-parallel 2,
gpu-memory-utilization 0,75), pa se jedna GPU ne oduzima.

## Odluka

- Zadani backend embeddinga je sentence-transformers
  (`BAAI/bge-m3`, FP16) izravno na L40, u zasebnom venvu
  `/opt/praprod/venv-embedding`, batch 8 sortiran po duljini
  (izmjereno: batch 8 ~14.324/min po GPU, 16 ~13.073/min,
  64 ~9.973/min, 256 ~5.675/min; dva workera na dvije GPU zajedno
  ~28.937/min, ~11,7× stari put; vršna GPU memorija ~2 GB po
  workeru s batchom 8). Model se ne mijenja (bge-m3, 1024 dimenzije,
  dobar za hrvatski; kosinus prema Ollama vektoru istog teksta
  0,994); mijenja se samo posluživanje. Normalizacija uključena.
- Trajni workeri `praprod-embedding@0` i `@1` (predložak u
  `ops/systemd/`, `Restart=always`, Nice/CPUWeight kao ostali batch
  workeri), po jedan na svakoj L40, provjeravaju red svakih 30
  sekundi; puna stranica odmah nastavlja. Kandidati se zaključavaju
  `FOR UPDATE SKIP LOCKED` dok se embeddaju, pa workeri ne rade isti
  chunk dvaput. Obrađuje samo
  pobiranja s uključenom vrstom embedding koja nisu pauzirana ni u
  nacrtu; završeno pobiranje smije dovršiti obradu (ADR 0019/0022).
- Deduplikacija po hashu teksta: isti chunk embedda se jednom unutar
  stranice, a vektor istog teksta koji već postoji u bazi kopira se
  bez računanja.
- Kandidati se dohvaćaju u stranicama (4.096), upis je bulk
  (`executemany`), commit po stranici.
- Ollama ostaje pričuvni backend
  (`PRAPROD_EMBEDDING_BACKEND=ollama`), s više endpointova
  (`PRAPROD_OLLAMA_URLS`) i paralelnim workerima po endpointovima.
- Tempo ploče poslova ažurira se na novo izmjereni tempo.

## Posljedice

- Embedding više ne čeka ručno pokretanje; novo pobiranje s
  uključenim embeddingom obrađuje se samo.
- Obje GPU dijele se s glavnim modelom i Ollamom; embedding
  worker troši ~2 GB GPU memorije i batch posao ima nisku CPU
  težinu, pa web i AI korisnici zadržavaju prednost. Pobiranje od
  ~2 milijuna chunkova sada je ~1,2 sata embeddinga umjesto ~13.
- Nakon restarta stroja i usklađivanja NVIDIA drivera može se
  razmotriti namjenski TEI/vLLM embedding poslužitelj; sučelje
  workera (backend odabir) to već dopušta.
