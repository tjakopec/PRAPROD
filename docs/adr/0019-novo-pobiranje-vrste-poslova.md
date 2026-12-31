# ADR 0019 — Novo pobiranje: domene i vrste poslova

Datum: 2026-12-31. Odluka vlasnika u raspravi o novom pobiranju.

Novo pobiranje stvara se u programu Podaci u bazi: naziv, razina
(zadano 1), opis, domene pojedinačno (jedna po retku) i uvozom
CSV/JSON datoteke; predlošci datoteka preuzimaju se iz sučelja
(`/podaci/predlozak.csv`, `/podaci/predlozak.json`).

Svako pobiranje ima odabir vrsta poslova: pobiranje domena, embedding
chunkova, OCR/vision dokumenata, snimke i Lighthouse/WCAG. Zadano je
uključeno samo pobiranje domena; skupe vrste vlasnik uključuje pri
kreiranju ili naknadno na ekranu pobiranja. Workeri poštuju odabir:
crawler ne uzima poslove pobiranja bez uključenog pobiranja, embedding
i OCR obrađuju samo sadržaj pobiranja s uključenom vrstom, snimke i
Lighthouse rade u načinu `--iz-pobiranja` nad stranicama pobiranja s
uključenom vrstom. Snimke i Lighthouse imaju opseg: samo naslovnice
(razina 1) ili sve stranice. Postojeća pobiranja zadržavaju sve vrste
uključene (migracija 010).
