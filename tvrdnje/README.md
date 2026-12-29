# Potvrda tvrdnji — informacijski sustav

Web aplikacija za stručnjake projekta PRAPROD: lijevi izbornik, nadzorna
ploča sa statistikom, popis tvrdnji s pretragom i filtrima (status,
područje, kategorija), trenutna tvrdnja s dokazom, prethodna/sljedeća,
veliki gumbi Točno / Netočno / Ispravi, tipkovnički prečaci (1, 2, 3,
strelice), statistika po području i stručnjaku, izvoz JSONL. Stavka **Pobiranje** prikazuje sve podatke dnevnog
pobiranja iz PostgreSQL tablice `praprod_snapshot`: popis domena s
pretragom i filtrima (kategorija, HTTP status, robots, tehnologija),
detalj domene (DNS, WHOIS, TLS, naslov/opis/jezik, tehnologije,
anonimizirani tekst, hash, embedding, povijest snapshotova),
statistiku pobiranja i izvoz CSV/JSON. U detalju domene (Pobiranje, a i
Promjene prije/poslije) prikazuje se **snimka naslovnice** (1280×800,
`/snimka/<id>`, samo prijavljeni) i **vision opis dizajna** na hrvatskom
(tipografija, boje, raspored, slikovni elementi, gestalt) iz tablice
`praprod_snimka`; snimke i opise radi `scripts/snimke.py` (cron 04:00,
datoteke u `SNIMKE_DIR`, zadano `/opt/praprod/snimke`).
Samo Python standardna biblioteka, responzivno i pristupačno.

Pokretanje: `TVRDNJE_KOD=<kod> DATABASE_URL=<postgres> python3 tvrdnje/app.py`
(port 3100, treba `psycopg` za pregled pobiranja).
Tvrdnje se čitaju iz `tvrdnje/tvrdnje-pilot.jsonl`, odgovori u SQLite
`tvrdnje/odgovori.db`, izvoz JSONL na `/izvoz` (samo prijavljeni).

Prijava je privremeno kodom. Za AAI@EduHr treba registrirati pružatelja
usluge (SP) kod Srca (SAML/OIDC, metadata, atributi ime i e-pošta) pa
provjeru koda zamijeniti federiranom prijavom.
