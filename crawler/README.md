# PRAPROD crawler (korak 2)

BFS pobiranje domena iz reda poslova u bazi. Standardna biblioteka +
`psycopg` + `pypdf` (vidi `requirements.txt`); bez requests/BeautifulSoup.

## Pravila (odluke vlasnika)

- Konfiguracija iz okoline: `DATABASE_URL` (obavezno),
  `PRAPROD_DATA_DIR` (zadano `/opt/praprod/podaci`),
  `PRAPROD_RATE_LIMIT_S` (zadano `2.0`), `PRAPROD_USER_AGENT`,
  `PRAPROD_MAX_FILE_BYTES` (zadano 100 MB), `PRAPROD_TIMEOUT_S`,
  `PRAPROD_MAX_PAGES` (sigurnosni strop, 0 = bez stropa).
- `robots.txt` se poštuje (uključujući `Crawl-delay` ako je veći od 2 s);
  najmanji razmak zahtjeva 2 s po hostu, i za stranice i za datoteke.
- Tekst se anonimizira (OIB, e-pošta, telefon) prije pohrane u bazu;
  `gdpr_anonymized = TRUE`.
- Sirovi HTML i datoteke uvijek na disk, content-addressed po SHA-256:
  `<PRAPROD_DATA_DIR>/html/<hash[:2]>/<hash>.html`,
  `<PRAPROD_DATA_DIR>/resursi/<hash[:2]>/<hash>.<ext>`.
  Isti sadržaj fizički postoji jednom.
- Dokumenti (pdf/doc/docx/xls/xlsx/ppt/pptx/odt/ods/odp/rtf/txt/csv/epub)
  i ostale datoteke preuzimaju se **uvijek**, bez obzira na razinu
  pobiranja i bez obzira na domenu. Stranice izvan razine se ne pobiraju.
- Deduplikacija resursa unutar vala: isti URL resursa preuzima se jednom;
  pojavljivanje na svakoj stranici upisuje se kao red `page_resource`
  (jedinstveno `(page_id, resource_url)`).
- Iz dokumenata se izvlači tekst u `document_text` (alat/verzija,
  stranice/znakovi, hash, anonimizirano), a tekst stranica i dokumenata
  dijeli se u `text_chunk` (embedding se puni u sljedećem koraku).
- Red poslova: `crawling_domain.status`
  (queued/running/done/failed/blocked_robots/skipped), worker uzima posao
  s `FOR UPDATE SKIP LOCKED`; zaglavljeni `running` ne preuzima se
  (nadzor ga zaustavlja kao završnu grešku, ADR 0105). Prolazni DNS
  pad odgađa domenu na kraj reda, najviše 3 pokušaja u 15 minuta
  (ADR 0122), ostale greške završne su bez ponavljanja. Poddomene otkrivene tijekom pobiranja idu u red kao
  zasebni poslovi (`source='poddomena'`) i nasljeđuju od roditeljske
  domene prioritet, kategoriju, tip domene i TLD; vrste poslova,
  razine i opsezi postavljeni na pobiranju vrijede jednako za domene
  i poddomene (ADR 0039).
- Aliasi domene (ADR 0040): otkrivaju se automatski preusmjeravanjem
  i canonical poveznicom početne stranice te provjerom korijenske
  .hr poveznice (npr. ffos.hr uz ffos.unios.hr); poddomene aliasa
  ulaze u isto pobiranje, više aliasa je dopušteno, a isti sadržaj
  ne pobire se dvaput (konačni URL + hash preko cijelog pobiranja).
- Veličina stranice/resursa/dokumenta bilježi se kao metapodatak
  (`html_bytes`, `file_size_bytes`/`content_length_bytes`, kod prevelike
  datoteke iz `Content-Length`). Nakon završenog pobiranja i obrade
  (embedding, OCR/vision, tvrdnje, tehnologije/W3C ako su uključene)
  ručna provjera (`scripts/brisanje_datoteka.py`, ADR 0043, 0105)
  briše datoteke
  dokumenata, stranica i resursa uz naznaku `file_deleted_at` u bazi;
  slike i snimke zaslona ostaju.
- Dnevni puls početnih stranica (`praprod_snapshot`) ostaje odvojen i
  ovaj crawler ga ne dira.

## Pokretanje (ffosai)

```sh
cd /opt/praprod/repo/crawler
set -a; . /etc/praprod/praprod.env; set +a   # DATABASE_URL, bez ispisa tajne
/opt/praprod/venv/bin/python main.py --enqueue ffos.hr \
  --val "Pilot ffos.hr razina 2" --razine 2 \
  --kategorija obrazovanje --izvor pilot
/opt/praprod/venv/bin/python main.py --worker --max-jobs 1
```

Trajni worker (ADR 0024) radi kao systemd predložak
`ops/systemd/praprod-crawler@.service` (instance 1–4): uzima poslove
samo aktivnih pobiranja s uključenom vrstom Pobiranje, poštuje pauzu
i razinu, a na praznom redu čeka 10 s. Instalacija na ffosaiju:

```sh
sudo cp ops/systemd/praprod-crawler@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now praprod-crawler@1 praprod-crawler@2 \
  praprod-crawler@3 praprod-crawler@4
```

Provjera lanca u bazi:

```sql
SELECT c.name, cd.status, d.domainname, cd.realurl,
       count(DISTINCT p.id) AS stranice,
       count(DISTINCT r.id) AS resursi,
       count(DISTINCT r.id) FILTER (WHERE r.is_document) AS dokumenti
FROM crawling c
JOIN crawling_domain cd ON cd.crawling_id = c.id
JOIN domain_history dh ON dh.id = cd.domain_history_id
JOIN domains d ON d.id = dh.domain_id
LEFT JOIN page p ON p.crawling_domain_id = cd.id
LEFT JOIN page_resource r ON r.crawling_domain_id = cd.id
GROUP BY c.name, cd.status, d.domainname, cd.realurl;
```

## Rollback

Kod se vraća prethodnim commitom; podaci pobiranja ostaju u bazi i na
disku (arhiva). Posao se za ponovno pobiranje vraća u red:
`UPDATE crawling_domain SET status='queued' WHERE id=<id>;`
