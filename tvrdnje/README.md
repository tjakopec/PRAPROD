# Potvrda tvrdnji — informacijski sustav

Web aplikacija za stručnjake projekta PRAPROD: lijevi izbornik, nadzorna
ploča sa statistikom, popis tvrdnji s pretragom i filtrima (status,
područje, kategorija; admin i stručnjak), trenutna tvrdnja s dokazom,
prethodna/sljedeća, veliki gumbi Točno / Netočno / Ispravi, tipkovnički
prečaci (1, 2, 3, strelice), statistika po području i stručnjaku, izvoz
JSONL. Stavka **Pobiranje** prikazuje sve podatke dnevnog
pobiranja iz PostgreSQL tablice `praprod_snapshot`: popis domena s
pretragom i filtrima (kategorija, HTTP status, robots, tehnologija),
detalj domene (DNS, WHOIS, TLS, naslov/opis/jezik, tehnologije,
anonimizirani tekst, hash, embedding, povijest snapshotova),
statistiku pobiranja i izvoz CSV/JSON. U detalju domene (Pobiranje, a i
Promjene prije/poslije) prikazuje se **snimka naslovnice** (1280×800,
`/snimka/<id>`, samo prijavljeni) i **vision opis dizajna** na hrvatskom
(tipografija, boje, raspored, slikovni elementi, gestalt) iz tablice
`praprod_snimka`; snimke i opise radi `scripts/snimke.py` (trajni worker
po vrsti posla pobiranja, datoteke u `SNIMKE_DIR`, zadano
`/opt/praprod/snimke`). U Podacima u bazi detalj stranice prikazuje
snimku u lijevom panelu, s datumom, dimenzijama i veličinom ispod slike;
datoteka se poslužuje po ID-u snimke (`/snimka/<id>`), a stariji zapis
samo s `page.screenshot_path` preko `/snimka-stranice/<page_id>`, neovisno
o globalno odabranom pobiranju.
Samo Python standardna biblioteka, responzivno i pristupačno.

## Tvrdnje po stručnjaku

Svaki stručnjak ima **svoj paket tvrdnji po području** i **svoj kod za
prijavu**; sustav po kodu prepoznaje stručnjaka (ime se ne upisuje).
Stručnjak vidi i ocjenjuje samo svoje tvrdnje i izvozi samo svoje
odgovore. **Admin/vlasnik (Jakopec)** vidi sve pakete, filtrira popis po
stručnjaku, na nadzornoj ploči i u Statistici vidi napredak po
stručnjaku, ali tuđe tvrdnje ne ocjenjuje umjesto stručnjaka (admin
pregled). Kolačić prijave potpisan je HMAC-om izvedenim iz kodova.

| Stručnjak | Područje | Izvor tvrdnji |
| --- | --- | --- |
| Hasenay | Kontinuitet i baština | hash/status/robots/snimka kroz pobiranja |
| Horvat | Kontinuitet i baština | kultura, obrazovanje, lokalna samouprava, država |
| Velagić | Sadržaj i nakladništvo | naslov, opis, jezik, novosti, kontakt, opseg teksta |
| Selthofer | Vizualno | vision opisi dizajna snimki (gemma4) + snimka |
| Hocenski | Tehničko i autorska prava | TLS, certifikat, tehnologije, DNS, ©, privatnost |
| Volner | Povijest | WHOIS datumi, godine i arhiv u tekstu |
| Dukić | Statistika | agregati uzorka od 100 domena |
| Tomislav Jakopec | Pilot | postojećih 100 pilot tvrdnji (admin) |

Svaka tvrdnja ima dokaz: izvor domenu, podatak iz kojeg je generirana,
poveznicu na stranicu i na detalj domene u Pobiranju te snimku gdje
postoji. Otprilike svaka četvrta tvrdnja u paketu **namjerno je upitna**
(vrijednost proturječi dokazu); oznaka `upitna` postoji samo u datoteci
na poslužitelju, stručnjaku se ne prikazuje, a admin u Statistici vidi
samo broj upitnih po paketu.

Generiranje (idempotentno: isti podaci → bajt-identičan izlaz):

```bash
set -a; . /etc/praprod/tvrdnje.env; set +a
/opt/praprod/venv/bin/python scripts/generiraj_tvrdnje.py
# -> tvrdnje/tvrdnje-sve.jsonl (pilot se čita iz tvrdnje/tvrdnje-pilot.jsonl)
```

Odgovori se vežu uz ID tvrdnje (blokovi po stručnjaku: pilot 1–100,
Hasenay 1001–, Horvat 2001–, Velagić 3001–, Selthofer 4001–,
Hocenski 5001–, Volner 6001–, Dukić 7001–), pa se paket ne regenerira
preko već prikupljenih odgovora bez dogovora.

Pokretanje: `TVRDNJE_KODOVI=<slug:kod,...> DATABASE_URL=<postgres> python3 tvrdnje/app.py`
(port 3100, treba `psycopg` za pregled pobiranja). Stari zajednički
`TVRDNJE_KOD` i dalje vrijedi kao admin kod. Kodovi žive samo u
`/etc/praprod/` na poslužitelju (`chmod 600`), nikad u repozitoriju.
Tvrdnje se čitaju iz `tvrdnje/tvrdnje-sve.jsonl` (pričuva: pilot datoteka),
odgovori u SQLite `tvrdnje/odgovori.db` (stručnjak = slug), izvoz JSONL
na `/izvoz` (samo prijavljeni; stručnjak svoje, admin sve).

## Prijava preko AAI@EduHr

SAML SP prijava je implementirana (`tvrdnje/saml_prijava.py`, biblioteka
`python3-saml`): gumb „Prijava preko AAI@EduHr“ na `/prijava/aai`,
metadata na `/saml/metadata`, ACS na `/saml/acs` s validacijom potpisa.
Stručnjak se prepoznaje po `SAML_MAPIRANJE` (JSON: e-pošta /
eduPersonPrincipalName / hrEduPersonUniqueID / OIB → slug) ili po punom
imenu iz `displayName`; nepoznat AAI@EduHr korisnik nema pristup.
Konfiguracija je u `/etc/praprod/tvrdnje.env` (`SAML_BASE_URL`,
`SAML_IDP_X509CERT`, po potrebi `SAML_SP_X509CERT`,
`SAML_SP_PRIVATE_KEY`, `SAML_MAPIRANJE`). Dok SP nije registriran u
Registru resursa AAI@EduHr i sustav nema javnu HTTPS adresu, radi
prijava kodom kao rezerva. Koraci i podaci za registraciju:
`tvrdnje/AAI-REGISTRACIJA.md`.
