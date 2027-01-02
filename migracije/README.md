# Migracije baze

Vlasnikova shema je `database.sql` (izvor istine za izvorne tablice).
`praprod_snapshot` je arhiva dnevnog pulsa početnih stranica i ne dira se.
Promjene sheme idu kao idempotentne SQL datoteke u ovoj mapi, redom po broju.

## Pokretanje (ffosai)

Migracije se pokreću kao vlasnik baze (`postgres`), jer su izvorne tablice
u njegovu vlasništvu. Aplikacijska rola `praprod` dobiva DML prava u migraciji.

```sh
cd /opt/praprod/repo
sudo -u postgres psql -d praprod_db -v ON_ERROR_STOP=1 -f migracije/001_shema_korak1.sql
```

Ili pokretač koji primjenjuje sve migracije redom i bilježi ih u
`schema_migracija` (treba `DATABASE_URL` vlasnika baze u okolini):

```sh
DATABASE_URL=postgresql://postgres@localhost/praprod_db \
  /opt/praprod/venv/bin/python scripts/primijeni_migracije.py
```

Provjera:

```sh
sudo -u postgres psql -d praprod_db -c "\dx" -c "\dt"
sudo -u postgres psql -d praprod_db -Atc "select name, applied_at from schema_migracija order by name;"
```

## 001_shema_korak1.sql

- `vector` ekstenzija (paket `postgresql-16-pgvector`).
- `page_digital_continuity_security` prema `database.sql` (nedostajala je)
  s HNSW indeksom na `page_text_vector vector(1024)`.
- `page`: `title`, `meta_description`, `lang`, `final_url`,
  `robots_allowed`, `html_local_path`, `html_bytes`;
  jedinstveno `(crawling_domain_id, url)`.
- `crawling_domain`: `status` (red poslova: queued/running/done/failed/
  blocked_robots/skipped), `category_id` (FK na šifrarnik), `source`,
  `priority`, `attempts`, `locked_by`, `locked_at`, `last_error`.
- `domain_category`: šifrarnik kategorija (hr/en/uk), početno punjenje.
- `page_resource`: `crawling_domain_id` (deduplikacija unutar vala),
  `is_document`, `downloaded_at`; jedinstveno `(page_id, resource_url)`.
- `external_link`: jedinstveno `(page_id, external_url)`.
- `document_text`: izvučeni (anonimizirani) tekst dokumenta, alat i verzija,
  broj stranica/znakova, hash; jedinstveno po resursu, alatu i verziji.
- `text_chunk`: dio teksta stranice ili dokumenta (točno jedno),
  `embedding vector(1024)` + HNSW indeks.
- Tvrdnje u bazi: `expert` (početno punjenje stručnjaka), `claim`,
  `claim_evidence` (FK na page/document_text/text_chunk/crawling_domain),
  `claim_answer` (tocno/netocno/ispravak, jedinstveno po tvrdnji i stručnjaku).
- Prava: rola `praprod` SELECT/INSERT/UPDATE/DELETE + sekvence,
  i default privileges za buduće tablice.

## Rollback

Migracija je aditivna (nove tablice/stupci/indeksi, bez brisanja podataka),
pa je siguran rollback: ne koristiti nove objekte. Fizičko uklanjanje samo
ručno i tek nakon provjere da u novim tablicama nema podataka, npr.:

```sql
-- oprezno, samo ako su tablice prazne:
-- DROP TABLE claim_answer, claim_evidence, claim, expert,
--            text_chunk, document_text, page_digital_continuity_security;
-- ALTER TABLE page DROP COLUMN title, DROP COLUMN meta_description, ...;
```

Ekstenzija `vector` se ne uklanja (koriste je i budući embeddingi).

## 017_velicina_brisanje_datoteka.sql

- `page.file_deleted_at`, `page_resource.file_deleted_at`: naznaka da je
  fizička datoteka obrisana nakon obrade (ADR 0043); putanja, veličina
  i hash ostaju kao metapodaci. Slike i snimke se ne brišu.
- `crawling.claims_generated_at`: faza tvrdnji pobiranja završena.
- Dopuna veličine resursa/dokumenata iz drugog stupca i iz
  `Content-Length` zaglavlja; `document_text.char_count` iz teksta.

## 032_bez_ponovnih_pokusaja.sql

- ADR 0105: `crawling_domain.technologies_error`,
  `semantics_error`, `security_error`, `link_graph_error` i
  `page_w3c_result.error` za završne greške s razlogom.
- Queued `page_job`/`embedding_job` s budućim `next_attempt_at`
  (odgođeno ponavljanje) postaju `failed` s razlogom.

## 033_skeniranje_portova.sql

- ADR 0109: `crawling.job_port_scan` (zadano isključeno),
  `crawling_domain.ports_checked_at`/`ports_error`, šifrarnik
  `port_type` (broj + opis hr/en, početni IANA opisi),
  `domain_port_scan` (ishod i sažetak po domeni) i
  `domain_open_port` (otvoreni portovi).

## 034_sigurnost_preglednika.sql

- ADR 0112: `crawling.job_browser_security` (zadano isključeno) i
  `browser_security_scope` (naslovnice/sve),
  `crawling_domain.browser_security_flag`, šifrarnik
  `browser_security_finding_type` hr/en i
  `page_browser_security` (nalaz po stranici, snimka dokaza samo
  za nalaz, potvrda voditelja).

## 037_dns_odgoda.sql

- ADR 0122: `crawling_domain.queue_order` (sekvenca
  `crawling_domain_queue_order_seq`, postojeći red po id-u),
  `dns_attempts` (0–3), `dns_first_failed_at`,
  `dns_next_attempt_at`, `dns_last_error` i indeks reda.
  Prolazni DNS pad odgađa domenu na kraj reda, najviše
  3 pokušaja u 15 minuta.

## 038_ai_spremnost.sql

- ADR 0124: `crawling.job_ai_readiness` (zadano isključeno),
  `crawling_domain.ai_readiness_checked_at`/`ai_readiness_error`,
  šifrarnik `ai_finding_type` hr/en i `domain_ai_finding`
  (s `value_num` za omjer sadržaja i udio hrvatskog).

## 039_mrezna_dns_infrastruktura.sql

- ADR 0125: `crawling.job_network_dns` (zadano isključeno),
  `crawling_domain.network_dns_checked_at`/`network_dns_error` i
  `domain_network_dns` (DNS sigurnost pošte objedinjena s IPv6,
  ASN/pružateljem, cloud sustavom i HTTP/2 + HTTP/3 najavom).

## 040_odrzivost_green_web.sql

- ADR 0126: `crawling.job_green_web` (zadano isključeno),
  `crawling_domain.green_checked_at`/`green_error`, šifrarnik
  `green_finding_type` hr/en i `domain_green_finding`
  (s `value_num` za težinu, CO2 i udjele formata).

## 041_optimizacija_150k.sql

- ADR 0130: `crawling.last_level_subdomains_only` (zadano
  isključeno), kanonski `crawling_document` po pobiranju+hashu
  bez datuma, vezna tablica `document_page` s vremenom
  pronalaska, `page_resource.document_id`,
  `document_text.document_id`, indeksi za brisanje u serijama,
  backfill bez brisanja podataka.
