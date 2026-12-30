# Skill: rad na PRAPROD-u

Kad radiš na PRAPROD-u (pobiranje, tvrdnje, sučelje, ffosai):

1. Pročitaj `AGENTS.md`, `docs/knjiga-grafickih-standarda.md`, `docs/adr/`.
2. Shema: samo idempotentne migracije u `migracije/`, pg_dump prije,
   primjena kao postgres, drugi prolaz kao dokaz idempotentnosti.
3. Crawler: robots + 2 s/host + anonimizacija; HTML/datoteke na disk
   content-addressed; dokumenti uvijek; statusi reda poslova i pauza.
4. Sučelje/API: upravljanje (CRUD/pokretanje/pauza/uvoz), ne samo
   pregled; search/filter/pagination; i18n hr/en; EU vidljivost;
   boje iz Knjige (crvena/siva, EU plava samo za EU oznake).
5. ffosai: bez restarta, ne dirati Ollama/Open WebUI/vLLM, tajne samo
   `/etc/praprod/*.env`, radni klonovi na disku ne u /tmp, ne prepisivati
   necommitani rad u `/opt/praprod/repo`.
6. GitHub tjakopec/PRAPROD PR po PR, testovi zeleni, deploy + provjera
   uživo (curl/baza), izvještaj s brojkama i što vlasnik testira.
