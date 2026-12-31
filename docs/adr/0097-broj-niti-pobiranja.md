# ADR 0097: Broj niti kao postavka pobiranja

Status: prihvaćena (2026-12-31, odluka vlasnika)

## Odluka

Svako pobiranje ima postavku **Broj niti** (`crawling.thread_count`,
migracija 029): koliko domena/poddomena tog pobiranja smije raditi
istodobno. Zadano 10, najviše **128**. Postavka se uređuje u
obrascima Novo pobiranje i Uredi pobiranje (hr/en), promjena samo
kad je pobiranje u nacrtu ili pauzirano, kao i ostali podaci
pobiranja; vrijednost se vidi na panelu i detalju pobiranja.

## Zašto najviše 128 (fizički strop poslužitelja)

Mjereno na ffosaiju 2026-12-31: 32 jezgre, 512 GB RAM-a, crawler
instanca ~50–60 MB RSS-a i jedna PostgreSQL veza, posao je mrežno
vezan (razmak 2 s po hostu, ADR o etici pobiranja). 128 instanci
troši ~7,7 GB RAM-a; CPU štite batch slice kvota (26/32 jezgre) i
upravljač opterećenja (bez rasta iznad 88 % CPU-a, gašenje iznad
94 %, ADR 0063). Jedino usko grlo bio je PostgreSQL
`max_connections = 100`, podignut na 400 (`ops/postgres-niti.sh`,
restart samo PostgreSQL-a, ne stroja).

## Provedba

- Crawler pri preuzimanju posla provjerava strop: pobiranje čiji je
  broj svježih `running` poslova dosegao `thread_count` preskače se
  i uzima se posao sljedećeg pobiranja (FIFO red se ne blokira).
  Preuzimanje je serijalizirano advisory lockom, pa dva workera
  istodobno ne mogu probiti strop. Zastarjeli `running` poslovi
  (bez napretka > 20 min, ADR 0073) ne broje se u strop.
- Upravljač opterećenja drži onoliko crawler instanci koliki je
  zbroj postavki niti aktivnih pobiranja, ograničeno redom koji
  čeka/radi i stropom 128, uz postojeće CPU zaštite.
- Razmak 2 s po hostu i robots.txt pravila ne mijenjaju se: više
  niti znači više različitih hostova istodobno, ne brže po hostu.
