# ADR 0127: Otpornost workera — zapinjanja aktivnog pobiranja

Datum: 2027-01-01. Povod: provjera aktivnog pobiranja 22
(„Kopija Top 1M sve vrste poslova 3 razine #2“, sve vrste
poslova, 100 niti, pokrenuto 15:00) na zahtjev vlasnika:
analizirati gdje zapinje, zapisati razloge i odluke te otkloniti
da ubuduće ne zapne.

## Nalazi (15:38–15:42)

- Pobiranje radi: 103 domene gotove, 97 u tijeku, 1.178 čeka
  (od toga 284 poddomene); 171.069 stranica, oko 2.000
  stranica/min. CPU oko 24 %, disk 17 %, RAM slobodan.
- **Mrežna i DNS infrastruktura u restart-petlji:** 226 restarta.
  `resolved_ips` je `inet[]`, psycopg vraća `IPv4Address`
  objekte; `":" not in ip` baca `TypeError`. Zapis greške zatim
  pada na NOT NULL stupcima popisa, worker umire, domena ostaje
  neoznačena i sljedeći ciklus opet udara na istu domenu.
  Vrsta je ipak napredovala (99 domena) jer paralelni batch
  prije pada odradi ostale.
- **Postkvantna idle-in-transaction:** prazan batch ostavlja
  otvorenu transakciju; držala je lock i blokirala migracije
  038–040.
- **Embedding red raste brže od obrade:** 630.417 poslova čeka,
  8.192 u tijeku; chunkova nastaje oko 19.000/min, ugrađeno
  oko 5.300/min. Uzrok nije kvar nego opseg: 3 razine velikih
  trgovina (najveća domena 12.643 stranice) hrane chunkove
  brže nego što dvije L40 mogu ugraditi.
- **Pravednost niti:** prvih ~100 velikih domena drži svih 100
  niti od 15:00; 892 početne domene još nisu krenule. Velike
  domene napreduju (zadnja aktivnost svježa), ali male čekaju
  iza njih.
- **Portovi:** 32 završena, 16 u tijeku; val od 16 traje oko
  11 min, pa je za cijelo pobiranje to red veličine 16 sati.
  Radi, ali je najsporija vrsta.
- Ostale vrste (tehnologije, statistika, semantika, sigurnost,
  graf, AI spremnost, Green Web, W3C, snimke, Lighthouse,
  sigurnost preglednika, OCR) drže korak sa završenim domenama,
  bez restarta.

## Odluke i popravci

- IP adrese iz baze normaliziraju se u string prije obrade;
  zapis greške popunjava NOT NULL popise praznim popisom.
- **Izolacija greške:** jedna domena ne ruši batch ni trajni
  worker; ni neuspješan zapis ne ruši worker — domena se
  označi završnom greškom s razlogom (ADR 0105) i ide se dalje.
  Ciklus workera hvata iznimku i nastavlja nakon pauze.
- Prazan batch postkvantne zatvara transakciju (rollback).
- Regresijski testovi za `inet[]` objekte i zapis greške.
- **Nije mijenjano bez odluke vlasnika** (metodologija/opseg):
  strop stranica po domeni (`PRAPROD_MAX_PAGES`, sada bez
  stropa), opseg embeddinga (sve stranice ili samo naslovnice/
  dokumenti) i pravedno raspoređivanje niti (round-robin po
  domeni). To su odluke za cilj od 150.000 domena: uz sadašnji
  tempo embedding i portovi, ne pobiranje, određuju trajanje.
