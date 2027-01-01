# ADR 0115 — URLhaus lokalni popis u Sigurnosti preglednika

Datum: 2027-01-01. Odluka vlasnika (rasprava i potvrda
„Odobravam unatoč upozorenju“; ključ se nabavlja kasnije).

## Kontekst

Sigurnost preglednika (ADR 0112) uz crvenu Safe Browsing
obavijest u pregledniku može provjeravati Safe Browsing
Lookup API, ali taj API ima kvotu od 10.000 upita dnevno —
za uzorke dovoljno, za kompletnu .hr domenu (cca 150.000
domena, sve stranice) nije. Vlasnik je tražio otvorenu
alternativu Google usluzi. Odabrana je URLhaus (abuse.ch):
popis zlonamjernih URL-ova koji se skida lokalno, pa
provjera nema kvote po upitu. URLhaus pokriva malware
URL-ove, ne phishing — uže od Google usluge, ali uz
preglednikovu obavijest daje osjetljivost i bez Chrome
interstitiala u automatizaciji. Od listopada 2026. popis
se ne daje bez besplatnog Auth-Keya (auth.abuse.ch);
besplatna uporaba je za neprofitne svrhe uz ograničenja
volumena, istraživački projekt u to se uklapa. Popis se
obnavlja svakih 5 minuta i ne smije se dohvaćati češće.

## Odluka

- Sigurnost preglednika ostaje vrsta posla pobiranja
  (zadano isključena, opseg naslovnice/sve, ADR 0112), a
  stranica se uz preglednik provjerava **lokalno nad
  URLhaus popisom** (recent.csv).
- Popis se dohvaća **u okviru pobiranja** s uključenom
  vrstom, najviše svakih 5 minuta, i čuva lokalno na
  poslužitelju (`URLHAUS_DIR`, zadano `/opt/praprod/urlhaus`).
  Nema samostalnih zakazanih poslova (ADR 0105).
- Auth-Key živi samo u okruženju na poslužitelju
  (`URLHAUS_AUTH_KEY` u `/etc/praprod/praprod.env`), nikad
  u repozitoriju ni zapisima. **Bez ključa** URLhaus
  provjera se ne radi i to se bilježi uz zapis stranice;
  preglednikova provjera i dalje radi. Ključ vlasnik
  nabavlja kasnije.
- Usporedba: točan URL (bez sheme/www) jači je dokaz,
  host na popisu označava domenu; samo aktivni (online)
  zapisi popisa. Nalaz na stranici + flag na domeni,
  šifrarnik vrsta hr/en (nepoznata vrsta „čeka opis“),
  naziv obitelji iz oznaka popisa kad postoji, snimka
  dokaza samo za nalaz (preglednik i dalje otvara
  stranicu), voditelj potvrđuje prije javne objave, javno
  samo naziv/kategorija i agregati bez naziva domene.
- Bez ponovnih pokušaja (ADR 0105): greška dohvata popisa
  uz postojeći lokalni popis koristi stari popis; bez
  lokalnog popisa stranice batcha dobivaju završnu grešku
  s razlogom i ide se dalje — novo pobiranje donosi novu
  provjeru. Pauza/FIFO/nadzorna ploča kao ostale vrste.
- Safe Browsing Lookup API ostaje opcionalan kad je ključ
  u okruženju; URLhaus je glavna provjera popisa.
