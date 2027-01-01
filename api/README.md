# API upravljanja (priprema za korak 6: puno UI/UX sučelje)

Vlasnikova odluka: PRAPROD informacijski sustav mora biti puni upravljački
sustav preko lijepo složenog UI/UX sučelja, ne samo pregled — pokretati
pobiranja, postavljati domene, sve. Zato statusi/red poslova i API od
koraka 1–2 podržavaju upravljanje iz sučelja.

`upravljanje.py` je servisni sloj koji sučelje poziva. U koraku 6 montira
se iza prijave u postojećoj aplikaciji (port 3100); ovdje se namjerno ne
otvara novi javni port. Svaka funkcija prima psycopg vezu, vraća JSON
spremne dict/list, a mutacije bilježi u `upravljanje_log` s actorom.

## Što API pokriva

| Područje | Funkcije |
|---|---|
| Valovi | `list_waves`, `create_wave`, `update_wave`, `set_wave_status` (draft/active/paused/done — pokretanje i pauza) |
| Domene | `list_domains`, `import_domains` (uvoz popisa u val, svaka domena = posao) |
| Red poslova | `list_jobs` (statusi, napredak stranica/resursa/dokumenata), `set_job_status` (paused/queued=cancelled/skipped), `set_job_priority`, `set_job_category` |
| Status uživo | `live_status` (poslovi/valovi po statusu, u tijeku s napretkom, ukupne brojke) |
| Stranice | `list_pages` |
| Dokumenti | `list_documents` (s statusom ekstrakcije teksta) |
| RAG | `search_chunks` (tekstualna; vektorska kad se napune embeddingi, HNSW već postoji) |
| Tvrdnje | `list_claims`, `answer_claim` (tocno/netocno/ispravak) |
| Šifrarnici | `list_categories`/`upsert_category`, `list_experts`/`upsert_expert` |

Sve liste: `search` + filteri + `page`/`per_page` (zadano 20, najviše 200),
odgovor `{items, total, page, per_page, pages}`.

## Statusi i upravljanje u tijeku

- Val: `draft → active ⇄ paused → done`. Worker uzima poslove samo iz
  aktivnih valova. Pauza vala vraća poslove u tijeku u `paused`;
  nastavak ih vraća u `queued`.
- Posao (`crawling_domain.status`): `queued → running → done | failed`,
  uz `paused`, `cancelled`, `blocked_robots`, `skipped` iz sučelja.
  Worker prije svake stranice provjerava status posla i vala, pa pauza/
  otkazivanje iz sučelja zaustavlja pobiranje na sljedećoj stranici,
  bez gubitka već pobranog (commit po stranici/resursu).
- Red: `FOR UPDATE SKIP LOCKED`, prioritet pa redoslijed; zaglavljeni
  `running` stariji od 6 h ponovno se uzima.

## Ekran Poslužitelj

Tablica `server_metric` (migracija 002) čuva povijest mjerenja ffosaija:
disk po particijama i direktorijima pobiranja, CPU/RAM/swap, obje GPU
(iskorištenost, VRAM, temperatura, snaga), učitani/dostupni modeli
Ollama/vLLM, aktivni AI zahtjevi (vLLM metrike), servisi, cron poslovi,
uptime, mreža. Mjerenje radi `scripts/mjerenje_servera.py` ručnim
pokretanjem (ADR 0105: bez cron zakazivanja; tolerantno na
nedostupne izvore, bez tajni), a voditelj ga na ekranu Poslužitelj
može pokrenuti odmah gumbom „Izmjeri sada“ (ADR 0064).

API: `spremi_mjerenje_servera` (upis + audit, ručna skripta i gumb),
`latest_server_metric` (uživo), `list_server_metrics` (povijest za
grafove, filter hostname/od/do + pagination).
