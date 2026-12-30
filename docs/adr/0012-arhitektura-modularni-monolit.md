# ADR 0012: Arhitektura informacijskog sustava — modularni monolit

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

PRAPROD nije veliki poslovni sustav (Java/Spring Boot + Expo/React) i ne
treba tu težinu: jedan poslužitelj (ffosai), istraživački sustav,
stručnjaci koji nisu IT ljudi, podaci su proizvod. Postojeći kod je
Python: web sučelje na standardnoj biblioteci (`http.server`,
ThreadingHTTPServer, poslužiteljski renderirane stranice, SAML, logo/EU,
i18n), crawler i skripte na standardnoj biblioteci + `psycopg` +
`pypdf`, baza PostgreSQL + pgvector. U venv-u nema FastAPI-ja ni
drugog web okvira.

## Odluka

Modularni monolit u Pythonu, jedan repozitorij, jasni moduli:

- `tvrdnje/` — web sučelje (poslužiteljski renderirano, postojeći
  stdlib okvir; FastAPI se ne uvodi jer bi zamjena radnog sučelja
  donijela novu ovisnost i prepisivanje bez dobitka za ovaj opseg —
  ako jednog dana zatreba pravi API za vanjske klijente, odluka se
  revidira novim ADR-om). Upravljački ekrani rade progresivnim
  poboljšanjem (HTMX/Alpine stil: djelomična osvježavanja i živi red
  poslova malim lokalnim JS-om, bez SPA i bez CDN-a; knjižnica se
  po potrebi vendora lokalno, ne učitava izvana).
- `api/upravljanje.py` — servisni sloj (CRUD, search/filter/pagination,
  revizijski trag); web ga poziva, ne piše SQL po ekranima.
- `crawler/` — worker pobiranja; `scripts/` — workeri ekstrakcije,
  embeddinga, snimki, Lighthousea, W3C, postkvantne, CT-a, mjerenja
  poslužitelja. Red poslova je u bazi (`crawling_domain.status`,
  FOR UPDATE SKIP LOCKED), bez vanjskog brokera.
- PostgreSQL + pgvector (vector 1024, HNSW) jedina baza; shema
  vlasnikova, promjene idempotentnim migracijama.
- Datoteke na disku content-addressed po SHA-256; baza drži putanje
  i hashove.
- i18n hr/en od početka (`tvrdnje/i18n.py`), EU vidljivost i Knjiga
  grafičkih standarda obavezni na svakom ekranu i izvozu.
- Pogon: systemd servisi (tvrdnje, CertStream, CT sakupljač) + cron
  za dnevne poslove; bez restarta stroja, Ollama/Open WebUI/vLLM se
  ne diraju (samo se mjere/čitaju).
- Testovi pytest, CI na Gitea-i na ffosaiju (main se sinkronizira s
  GitHuba), PR po PR na GitHubu tjakopec/PRAPROD.

Bez nepotrebnog SPA, microservices, vanjskih redova i novih okvira.
Svaki modul mora biti razumljiv i objašnjiv (istraživački sustav,
izvještaj projektu).
