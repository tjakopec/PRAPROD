# ADR 0109 — Skeniranje portova kao vrsta posla pobiranja

Datum: 2027-01-01. Odluka vlasnika (potvrđena unatoč upozorenju).

## Kontekst

Vlasnik je ovakav sustav radio ručno dva puta i preglednikom
(Selenium/Chrome) nalazio rijetke opasne stranice na više od
100.000 domena. Za praćenje karakteristika .hr domene želi znati
koji su portovi poslužitelja otvoreni prema van. Upozoreno je da
je puno skeniranje svih portova sporo i može izgledati kao napad;
vlasnik je odlučio da je to opcija pobiranja koju sam uključuje.

## Odluka

- **Skeniranje portova** nova je vrsta posla na pobiranju
  (`crawling.job_port_scan`), **zadano isključena**; vlasnik je
  uključuje/isključuje u postavkama pobiranja (Novo/Uredi).
- Skenira se **svih 65535 TCP i UDP portova**, tempo **polite**
  (nmap `-T2`, SYN + UDP, bez `-sV` aktivnog sondiranja verzija).
- Domena i poddomena skeniraju se zasebno **samo ako imaju
  različit IP**; isti IP u istom pobiranju ne skenira se dvaput,
  rezultat se kopira uz naznaku izvora (`status = kopija`).
- **Šifrarnik portova** (`port_type`): broj + protokol + naziv i
  opis hr/en iz standardnih javnih (IANA) opisa, uređiv u
  Šifrarnicima; nepoznat otvoreni port upisuje se automatski kao
  „čeka opis“, ručno dopunjeni opis se ne prepisuje.
- Rezultat po domeni: `domain_port_scan` (IP, ishod, sažetak
  otvoreni/filtrirani/zatvoreni po protokolu, trajanje, alat,
  napomena) i `domain_open_port` (otvoreni i UDP open|filtered
  portovi s uslugom i razlogom).
- Ako poslužitelj/vatrozid **zabranjuje čitanje portova**
  (filtered, odbijanje, blokada), to se zapisuje u bazu kao
  podatak (`status = filtered`, broj filtriranih portova), ne
  kao greška koja se ponavlja (ADR 0105): zapiše se i ide se
  dalje, novo pobiranje donosi novu provjeru. Bez ponovnih
  pokušaja i bez ponovnih provjera izvan pobiranja.
- Skenira se samo javna IP adresa .hr domene iz pobiranja;
  privatne/rezervirane adrese i domene bez IP-a zapisuju se kao
  nalaz (`privatna-ip` / `bez-ip`), ne skeniraju se.
- Prikaz: **hide/show panel** u Statistici domene, zasad bez
  filtriranja; nadzorna ploča poslova (čeka/u tijeku/završne
  greške, popis poslova po vrsti) i završetak pobiranja broje
  novu vrstu; pauza pobiranja vrijedi.
- **Javno samo agregati** (skenirano domena, udio filtered,
  najčešće otvoreni portovi), bez naziva domena i IP adresa.
- Alat je nmap, reproducibilno instaliran na ffosaiju
  (`ops/instaliraj-nmap.sh`); bez nmapa worker ne troši domene
  nego čeka instalaciju. Trajni worker
  `praprod-skeniranje-portova` (systemd, batch slice).

## Posljedice

- Polite puno TCP+UDP skeniranje po IP-u traje dugo (UDP
  filtrirani portovi čekaju isteke); ovo je vrsta posla za
  odabrane uzorke, ne za cijelu .hr domenu odjednom. Strop
  jednog skeniranja je 6 sati, nakon toga ishod je završna
  greška s razlogom (ADR 0105).
- Migracija `033_skeniranje_portova.sql` (idempotentna, aditivna).
