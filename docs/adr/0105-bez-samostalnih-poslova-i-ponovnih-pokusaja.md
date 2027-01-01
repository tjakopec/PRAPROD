# ADR 0105: Bez samostalnih zakazanih provjera i bez ponovnih pokušaja

Datum: 2027-01-01. Odluka vlasnika (potvrđena unatoč upozorenju o
posljedicama).

## Odluka

- Nema poslova na razini sustava koji se samostalno izvode iz ovog
  ili onog razloga. Čovjek u sustavu upravlja svim poslovima:
  pobiranje i njegove vrste poslova pokreće čovjek.
- Nema odgode ponovnog pokušaja (retry) ni u jednoj vrsti posla.
  PRAPROD u jednoj točki vremena utvrđuje stanje; ponovna provjera
  dolazi s novim pobiranjem.
- Ako nešto nije uspjelo, razlog se zapiše u bazu i ide se dalje.
  Greška je završan ishod tog pobiranja, vidljiva na ploči poslova
  kao „greške (završne)“ s razlogom u detaljima posla.
- Zakazane samostalne automatske provjere sustava ukidaju se.
- Jedina kontinuirana iznimka je nadzor zaglavljenih poslova: kad
  posao 20 minuta ne pokazuje napredak, nadzor ga zaustavlja,
  u bazu zapisuje razlog da je bio zaglavljen i prekinut, bez
  ponovnog pokušaja pokretanja. Ljudi u analizi odlučuju što će s
  takvim poslovima (npr. ručni „Nastavi“ za domenu pobiranja).

## Posljedice po vrstama poslova

- Pobiranje domena: crawler samostalno uzima samo `queued`;
  zastarjeli `running` ne preuzima se. Ručno pokretanje pojedine
  domene (uključujući `failed`) čovjekova je radnja i ostaje.
- Snimke/Lighthouse (`page_job`) i embedding (`embedding_job`):
  ukinute odgode 1 h/6 h i najviše 3 pokušaja; greška je odmah
  `failed` s razlogom. Postojeći odgođeni poslovi migracijom 032
  postaju završne greške s razlogom.
- OCR/vision: dokument/slika pokušava se jednom po pobiranju;
  statusi greške ne ponavljaju se nakon 24 sata. Preuzimanje je
  jedan pokušaj; pričuvna metoda bez provjere certifikata kod
  pogreške certifikata ostaje kao druga metoda dohvata, ne retry.
  Vision model bez pauze osigurača: greška se zapisuje kao ishod.
- Statistika domene: bez ponovne provjere prazne HTTP telemetrije
  nakon 24 sata i bez osvježavanja geolokacije/cloud provjere po
  starosti; dopunjava se samo što nedostaje, izuzetak se zapiše u
  `remarks` i ide se dalje.
- Tehnologije, semantika/licence, sigurnost/privatnost i graf
  poveznica: izuzetak po domeni zapisuje vrijeme provjere i razlog
  (`*_error`, migracija 032), bez ponavljanja u sljedećem ciklusu.
- W3C: pad validatora ili upisa zapisuje se kao završna greška
  stranice (`page_w3c_result.error`), bez ponavljanja.
- Postkvantna spremnost: izuzetak po domeni uvijek upisuje
  `domain_pq_tls.error` kao završan ishod.
- Nadzor (`scripts/nadzor_oporavak.py`): više ne vraća poslove u
  red i ne restartira pale servise; samo zaustavlja zaglavljene
  (pobiranje domena, `page_job`, `embedding_job`) kao `failed` s
  razlogom i zapisom u `upravljanje_log`. Pauzirano/nacrt
  pobiranje ne dira.

## Ukinuti samostalni poslovi

`ops/ukini-samostalne-poslove.sh` (idempotentno) na poslužitelju:

- zaustavlja i onemogućuje sakupljač novih domena iz CT logova i
  CertStream poslužitelj (stalno prikupljanje izvan pobiranja),
  automatski završetak pobiranja i automatsko brisanje datoteka
  nakon obrade (predlošci jedinica uklonjeni iz repozitorija;
  skripte ostaju za ručnu provjeru),
- uklanja cron mjerenja poslužitelja (svakih 5 min), dnevni CT
  izvještaj/restart (05:00) i pauzirani dnevni snapshot (03:15),
- zadržava nadzor zaglavljenih poslova.

Mjerenje poslužitelja radi se gumbom „Izmjeri sada“ ili ručnom
skriptom. Nove domene iz CT logova sakupljaju se samo ručnim
pokretanjem; prekid toka ne spaja se ponovno.

## Što ostaje infrastruktura, ne samostalna provjera

- Workeri vrsta poslova pobiranja (polling reda) izvršavaju ono
  što je čovjek odabrao u pobiranju; pauza/nacrt ih zaustavlja.
- Upravljač opterećenja drži broj crawler instanci prema zbroju
  niti aktivnih pobiranja uz CPU zaštite; ne prikuplja podatke.
- systemd `Restart=always` diže pali worker iste vrste posla;
  posao koji je radio ne ponavlja se samostalno (zaglavljenog
  zaustavlja nadzor s razlogom).
- Sinkronizacija repozitorija na GitHub svakih 15 minuta
  infrastruktura je repozitorija koju je vlasnik izričito tražio
  redovito, ne podatkovni posao pobiranja.

## Odnos prema ranijim ADR-ovima

Ova odluka nadjačava dijelove ADR 0042 (OCR ponavljanje nakon
24 h), 0044 (automatski završetak), 0048 (svježa OCR greška čeka
ponavljanje), 0057 (stalno CT sakupljanje i dnevni izvještaj),
0073 (nadzor vraća u red i restartira servise), 0092 (snimke/
Lighthouse 3 pokušaja s odgodom) i 0093 (embedding odgoda).
Ostali dijelovi tih ADR-ova ostaju na snazi.
