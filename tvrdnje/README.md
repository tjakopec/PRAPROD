# Potvrda tvrdnji — informacijski sustav

Web aplikacija za stručnjake projekta PRAPROD: lijevi izbornik, nadzorna
ploča sa statistikom, popis tvrdnji s pretragom i filtrima (status,
područje, kategorija), trenutna tvrdnja s dokazom, prethodna/sljedeća,
veliki gumbi Točno / Netočno / Ispravi, tipkovnički prečaci (1, 2, 3,
strelice), statistika po području i stručnjaku, izvoz JSONL.
Samo Python standardna biblioteka, responzivno i pristupačno.

Pokretanje: `TVRDNJE_KOD=<kod> python3 tvrdnje/app.py` (port 3100).
Tvrdnje se čitaju iz `tvrdnje/tvrdnje-pilot.jsonl`, odgovori u SQLite
`tvrdnje/odgovori.db`, izvoz JSONL na `/izvoz` (samo prijavljeni).

Prijava je privremeno kodom. Za AAI@EduHr treba registrirati pružatelja
usluge (SP) kod Srca (SAML/OIDC, metadata, atributi ime i e-pošta) pa
provjeru koda zamijeniti federiranom prijavom.
