# PRAPROD — Praćenje i analiza promjena na .hr domeni

Javni repozitorij koda projekta **PRAPROD** (581-UNIOS-66) koji se provodi
na **Filozofskom fakultetu u Osijeku** od 1. listopada 2025. do
30. rujna 2029. Voditelj projekta je izv. prof. dr. sc. Tomislav Jakopec.
Projekt financira Europska unija – NextGenerationEU.

PRAPROD longitudinalno prati .hr domenski prostor: tehničke i sadržajne
karakteristike mrežnih mjesta te aspekte digitalnog kontinuiteta. Sustav
je upravljački informacijski sustav u kojem čovjek zadaje i vodi svako
pobiranje, a rezultati se pohranjuju u bazu s dokazima (hashovima,
statusima, zaglavljima i snimkama) pa se mogu uspoređivati kroz vrijeme.
Cilj je da sustav radi i na kompletnoj .hr domeni (cca 150.000 domena),
ne samo na uzorcima.

Suradnici na projektu: prof. dr. sc. Damir Hasenay, prof. dr. sc. Zoran
Velagić, prof. dr. sc. Gordana Dukić, izv. prof. dr. sc. Josipa
Selthofer, izv. prof. dr. sc. Hrvoje Volner, Ines Hocenski, Ines Horvat,
Nikolina Begović i Bruno Eržić (administrativna podrška).

## Radni paketi

- **RP1** Kontinuirano pobiranje i pohrana podataka
- **RP2** Tehnička analiza (W3C, WCAG, brzina, PWA)
- **RP3** Sadržajna analiza (SEO, vizualni elementi, kulturna baština)
- **RP4** Analiza elemenata digitalnog kontinuiteta (privatnost, sigurnost,
  digitalna trulež, otvoreni obrazovni sadržaji)

Radni paketi ažurirat će se kasnije, nakon što se sustav tvrdnji pomnije
osmisli kao priprema za kreiranje vlastitih modela na SUPEK-u. Za sada se
tijekom pobiranja **ne kreiraju nove tvrdnje**; postojeće tvrdnje i ocjene
stručnjaka ostaju u sustavu.

## Što sustav radi

### Upravljanje pobiranjima

- **Pobiranje** je temeljna jedinica rada: čovjek ga stvara, pokreće,
  pauzira, nastavlja, završava i briše iz sučelja. Nema poslova na razini
  sustava koji se samostalno izvode niti zakazanih automatskih provjera;
  sve se radi pod kapom pobiranja koje čovjek odabere.
- Novo pobiranje: naziv i opis, razine pobiranja (zadano 1), početne
  domene pojedinačno ili uvozom CSV/JSON datoteke (s predlošcima),
  **broj niti** (domena istodobno, zadano 10, najviše 128 prema fizičkom
  stropu poslužitelja) i odabir vrsta poslova s opsegom (naslovnice / sve
  stranice) gdje je primjenjivo.
- Uređivanje je moguće dok je pobiranje u nacrtu ili pauzirano.
  **Novi nacrt** kopira postavke, vrste poslova, niti, opsege, opis i
  početne domene postojećeg pobiranja u novo pobiranje u statusu nacrt
  (naslov „Kopija …“); podaci samog pobiranja ne kopiraju se, a u nacrtu
  se svaka početna domena može obrisati.
- **Završi** je moguće samo na pauziranom pobiranju (gumb je inače
  onemogućen, potvrda modalnim panelom); neodrađene domene tada
  dobivaju datum završetka i napomenu da je obrada domene
  prekinuta od strane čovjeka. Jednom završeno pobiranje ne može se
  više pokrenuti (gumb Pokreni onemogućen); za novu provjeru radi se
  Novi nacrt i pokreće njega, a promjene se prate između dvaju
  pobiranja.
- Pauza vrijedi za sve vrste poslova. Red poslova je FIFO: novo pobiranje
  ide na kraj reda, a pauzirano starije pobiranje ne blokira novije.
- **Bez ponovnih pokušaja**: ako nešto ne uspije, ishod i razlog zapišu se
  u bazu i ide se dalje — stanje je snimka u trenutku pobiranja, a nova
  provjera dolazi s novim pobiranjem. Jedina iznimka je prolazni DNS pad:
  domena se odgađa na kraj reda, najviše 3 pokušaja u 15 minuta, zatim je
  greška završna. Nadzor zaglavljenih poslova posao bez napretka dulje od
  20 minuta zaustavlja, razlog zapisuje u bazu i posao se ne pokreće ponovno.
- Cijela aplikacija vezana je uz jedno globalno odabrano pobiranje
  (tvrdnje, red poslova, RAG, statistika, W3C, postkvantna spremnost…).
  Iznimke su Podaci u bazi (upravljanje svim pobiranjima), Poslužitelj,
  Šifrarnici, nadzorna ploča poslova (zbraja sva aktivna pobiranja) i
  javni dio (pokazuje dovršena pobiranja).
- **Podaci u bazi** top-down: pobiranja kao paneli (opis, vrijeme,
  napredak, zauzeće diska, statistika, vrste poslova) → domene →
  poddomene → stranica s detaljima i snimkom. Svaki zaslon ima
  pretraživanje, filtriranje i straničenje po 10.
- **Nadzorna ploča poslova**: po vrsti posla čeka / u tijeku / tempo /
  procjena završetka (Čeka su samo poslovi u redu, U tijeku samo oni koji
  rade) te hide/show popis poslova svih pobiranja s nazivom pobiranja,
  straničenjem po 10 i detaljima pojedinog posla (domena, status,
  početak, trajanje, greška, pokušaji).

### Vrste poslova pobiranja

Svako pobiranje uključuje/isključuje vrste poslova. Zadano su uključeni
samo pobiranje domena i tehnologije; ostale vrste uključuje voditelj
prema potrebi i trošku.

| Vrsta posla | Što radi |
| --- | --- |
| Pobiranje domena | Pobire stranice, resurse i dokumente .hr domena i poddomena |
| Tehnologije | Prepoznaje tehnologije naslovnice s dokazom i pouzdanošću |
| Embedding | Chunkovi teksta i embedding vektori (pgvector) za RAG |
| OCR/vision | Tekst iz dokumenata i slika (Tesseract → vision modeli) |
| Snimke | Snimke zaslona naslovnica (headless Chromium) |
| Lighthouse/WCAG | Performanse, pristupačnost, najbolje prakse, SEO, WCAG nalazi |
| W3C | Validacija HTML-a i CSS-a, greške po vrsti u šifrarniku |
| Postkvantna spremnost | TLS i postkvantna razmjena ključeva, ocjena i slabe točke |
| Semantika i licence | Strukturirani podaci, autori, datumi, licence, identifikatori |
| Sigurnost i privatnost | Pasivna analiza zaglavlja, kolačića i trećih usluga |
| Graf poveznica | Bridovi domena → host, top izvori i ciljevi poveznica |
| Skeniranje portova | Otvoreni TCP/UDP portovi poslužitelja, šifrarnik portova |
| Sigurnost preglednika | Crvena Safe Browsing obavijest (virus) u pravom pregledniku + URLhaus lokalni popis, opseg naslovnice/sve |
| Spremnost za AI i strojno čitanje | Upravljanje AI botovima (robots.txt, ai.txt, llms.txt), omjer sadržaja i šuma, strukturirani podaci, jezik i hreflang |
| Mrežna i DNS infrastruktura | DNSSEC/SPF/DKIM/DMARC, IPv6, ASN/pružatelj i cloud koncentracija, HTTP/2 i HTTP/3 najava |
| Održivost i performanse (Green Web) | Težina naslovnice, CO2 procjena po SWD v4 i ocjena A+..F, WebP/AVIF i WOFF2, Brotli/Zstd kompresija, zeleni hosting |

### Pobiranje

- Pobiru se samo .hr domene; vanjske poveznice bilježe se kao resursi.
  Poštuje se `robots.txt`, razmak je 2 sekunde po hostu, a alat se
  identificira informativnim User-Agent zaglavljem.
- Poddomene nasljeđuju postavke i vrste poslova roditelja, a razina
  pobiranja računa se od početne stranice svake poddomene. Dokumenti se
  preuzimaju bez obzira na razinu.
- Aliasi i `www` inačice prepoznaju se automatski (preusmjeravanje,
  canonical, korijenska .hr provjera) i ne pobiru se dvaput.
- Bot zaštita (npr. Cloudflare JS provjera) ne tretira se kao pravo
  pristupa: stranica se jednom dohvati pravim preglednikom s istim
  User-Agentom; interaktivna provjera (CAPTCHA/Turnstile) ne rješava se
  automatski, nego se nalaz zapiše i ide se dalje.
- HTTP status dokumenta (404/410 mrežna trulež, 401/403 pravo pristupa,
  5xx greška poslužitelja) zapisuje se kao nalaz, ne kao greška obrade.
- Osobni podaci (OIB, e-pošta, telefon) anonimiziraju se prije pohrane.
  HTML i datoteke pohranjuju se na disk po hashu sadržaja; slike i snimke
  ostaju trajno, ostale datoteke mogu se nakon obrade obrisati uz
  naznaku „Datoteka obrisana“ u bazi.

### Analize i podaci

- **Stranice, resursi, dokumenti i slike** s metapodacima, hashovima,
  veličinama i statusima. Šifrarnik tipova dokumenata (deklarirani i
  detektirani MIME tip, čime se obrađuje, status podrške); novi format
  automatski se upisuje kao „čeka podršku“.
- **OCR/vision**: Tesseract (hrv+eng), zatim lokalni vision modeli;
  deduplikacija po hashu sadržaja, mrtvi hostovi i HTTP statusi završni
  su nalazi, ne greške.
- **Embedding i RAG**: bge-m3 embedding chunkova na GPU-u, pravi red
  poslova u bazi; RAG pretraživanje radi samo nad odabranim završenim
  pobiranjem sa završenim embeddingom.
- **Tehnologije**: vlastiti motor nad javnim otiscima tehnologija,
  šifrarnik tehnologija i vezna tablica s verzijom, pouzdanošću i
  dokazom (ključni sažetak lokalnog modela).
- **Snimke i Lighthouse/WCAG**: red poslova po stranici, ocjene i
  metrike, WCAG prekršaji; snimka je vidljiva na detalju stranice.
- **W3C**: greške validatora grupirane po vrsti u šifrarniku s opisom
  kada se greška događa i najčešćim rješenjem (hr/en, edukativna
  komponenta); prikaz domena top-down od najmanje ukupnih grešaka.
- **Postkvantna spremnost**: mjeri ML-KEM razmjenu ključeva, TLS verziju,
  cipher, certifikat i slabe točke; ocjena spremna / djelomično / nije /
  nepoznato s razlozima, konkretnim koracima i izvorima (NSA, NIST,
  ENISA) na hrvatskom i engleskom. Cilj je pomoći .hr domeni da se
  pripremi, ne samo je ocijeniti.
- **DNS sigurnost pošte**: MX, SPF, DKIM selektori, DMARC, MTA-STS,
  TLS-RPT, BIMI, DNSSEC i CAA, s ocjenom i slabim točkama.
- **Semantika i licence**: JSON-LD/microdata/RDFa tipovi, autori i
  datumi, licence, trajni identifikatori (DOI, Handle, URN, ORCID,
  ROR), hreflang, feedovi i javni API-ji.
- **Sigurnost i privatnost**: pasivno — sigurnosna zaglavlja, kolačići
  samo naziv i oznake (vrijednost se nikad ne pohranjuje), treće usluge,
  miješani sadržaj, zastarjele biblioteke. Bez aktivnog traženja
  ranjivosti.
- **Graf poveznica**: čvor je domena/poddomena, strelica poveznica;
  nazivi domena vide se samo u sustavu, javno samo agregati.
  Cosmograph pregled (lokalno, bez CDN-a) otvara se gumbima
  domene/poddomene i stranice u novoj kartici pune širine.
- **Skeniranje portova** (zadano isključeno): svih 65535 TCP i UDP
  portova polite tempom (nmap), domena/poddomena zasebno samo uz
  različit IP; šifrarnik portova s opisima, filtered/vatrozid zapisuje
  se kao podatak, ne greška. Prikaz u hide/show panelu statistike
  domene, javno samo agregati bez naziva domena i IP adresa.
- **Sigurnost preglednika** (zadano isključeno): stranice se otvaraju
  pravim preglednikom (Chrome/Chromium) i prepoznaje se crvena Safe
  Browsing obavijest o opasnoj stranici (virus) i provjerava se
  lokalno nad URLhaus popisom zlonamjernih URL-ova (abuse.ch, bez
  kvote po upitu), opseg naslovnice ili sve stranice; nalaz se
  označava na stranici, domena dobiva flag,
  snimka dokaza čuva se samo za nalaz, voditelj potvrđuje nalaz prije
  javnog objavljivanja, javno samo naziv virusa i agregati.
- **Spremnost za AI i strojno čitanje** (zadano isključeno):
  koliko domena eksplicitno blokira ili dopušta AI crawlere
  (GPTBot, ClaudeBot, CCBot i dr.) u robots.txt te usvaja li
  ai.txt i llms.txt; omjer stvarnog teksta i šuma naslovnice
  (kvaliteta chunkova); prisutnost i ispravnost Schema.org
  JSON-LD/microdata/RDFa, OpenGraph i Twitter Card oznaka;
  otkriveni jezik, udio hrvatskog, lang atribut i hreflang.
  Šifrarnik nalaza hr/en, panel u statistici domene, javno samo
  agregati bez naziva domena.
- **Mrežna i DNS infrastruktura** (zadano isključeno): objedinjuje
  DNS sigurnost pošte (DNSSEC, SPF, DKIM, DMARC, MTA-STS, TLS-RPT,
  BIMI, CAA) s IPv6 spremnošću (AAAA + stvarna dostupnost), ASN-om
  i pružateljem (Team Cymru DNS, koncentracija i single point of
  failure), cloud sustavom te HTTP/2 (ALPN) i HTTP/3 najavom
  (Alt-Svc / HTTPS zapis). Panel u statistici domene, javno samo
  agregati i koncentracija bez naziva domena.
- **Održivost i performanse (Green Web)** (zadano isključeno):
  težina naslovnice i broj zahtjeva iz već pobranih resursa,
  procjena CO2 po posjeti po Sustainable Web Design Modelu v4
  (0,300 kWh/GB x 494 g CO2e/kWh, ocjena A+..F; procjena, ne
  mjerenje), udio WebP/AVIF slika i WOFF2 fontova, kompresija
  Brotli/Zstd/gzip te zeleni hosting iz lokalnog Green Web
  Foundation skupa po ASN-u (bez skupa nepoznato). Panel u
  statistici domene, javno samo agregati bez naziva domena.
- **Statistika domene**: HTTP telemetrija, DNS/WHOIS, IP adrese,
  geolokacija (IP2Location), cloud sustavi (šifrarnik; origin iza
  Cloudflarea ne nagađa se) i svi nalazi vrsta poslova na jednom mjestu.
- **Karta poslužitelja**: lokacije poslužitelja na karti (Leaflet,
  lokalni asseti), krugovi prema broju poslužitelja, popis domena po
  lokaciji, cloud domene odvojeno jer nisu točka na karti.
- **PRAPROD domena**: poredak prvih 10 domena/poddomena po pobiranju
  prema tehničkim kriterijima (bez sadržaja), težine uređuje voditelj u
  bazi; domena bez mjerenja aktivnog kriterija izostavlja se, a bez
  standardne ML-KEM razmjene ukupna ocjena ograničena je na 80. Zasad
  samo interno u sustavu.
- **Nove domene**: .hr domene prvi put viđene u Certificate Transparency
  logovima (ručno pokretanje, bez stalnog sakupljanja); „nova“ znači prvi
  put viđena u našem praćenju, ne nužno tek registrirana.
- **Promjene**: pregled promjena između pobiranja (link rot i sadržajni
  drift). Model promjene kao zasebnog događaja u backlogu je nakon prvog
  uspješnog pobiranja.
- **Poslužitelj**: CPU, RAM, disk, GPU i servisi, mjerenje na zahtjev
  („Izmjeri sada“), upravljač opterećenja drži batch poslove prema
  ciljanom opterećenju uz prednost web/AI korisnika.

### Javni dio

Javno dostupni podaci praćenja pokazuju samo **dovršena pobiranja** i
samo **agregate bez naziva domena**: KPI s udjelima, ključni nalazi,
metodologija iz stvarnog pobiranja, na hrvatskom i engleskom, uz EU
vidljivost. Usporedbe više pobiranja zasad nema.

### Pristup i uloge

- Prijava suradnika LDAP-om ustanove (ffos.hr); pristup imaju samo
  suradnici projekta. Kod stručnjaka ostaje kao rezerva.
- Program **Operateri** (samo voditelj): uloge voditelj projekta,
  predmetni stručnjak, asistent i administrativno osoblje, s ovlastima
  po ekranu i zapisom promjena u `upravljanje_log`.
- Sučelje je dvojezično (hr/en), svaka oznaka i poruka postoji na oba
  jezika, a EU vidljivost obavezna je na svim ekranima i izvozima.
- Šifrarnici (tehnologije, tipovi dokumenata, W3C vrste grešaka, cloud
  sustavi, semantički tipovi, sigurnosni nalazi, treće usluge, relacije
  poveznica, kriteriji nagrade, portovi…) uređuju se u sustavu s pretragom,
  filtriranjem i straničenjem; nova vrijednost automatski se upisuje kao
  „čeka opis“.

## Arhitektura

Modularni monolit u Pythonu, PostgreSQL s pgvector proširenjem,
server-renderirano sučelje (HTMX), redovi poslova u bazi i trajni
workeri (systemd), datoteke na disku po hashu. Shema vlasnika
(`database.sql`) izvor je istine; promjene idu idempotentnim migracijama
u `migracije/`. Odluke se zapisuju kao ADR-ovi u `docs/adr/`, izgled
propisuje Knjiga grafičkih standarda. Razvoj je na Gitei na poslužitelju
projekta, a GitHub `main` sinkronizira se nakon zelenih testova
(fast-forward, bez forcea).

## Struktura repozitorija

- `crawler/` — pobiranje stranica i resursa
- `tvrdnje/` — informacijski sustav (sučelje, i18n hr/en, LDAP prijava,
  Podaci u bazi, nadzorna ploča, javni dio)
- `api/` — servisni sloj upravljanja (pobiranja, domene, šifrarnici)
- `scripts/` — workeri i alati (OCR/vision, embedding, snimke,
  Lighthouse, W3C, tehnologije, postkvantna provjera, statistika
  domene, dodatne analize, nadzor zaglavljenih poslova, upravljač
  opterećenja, nove domene iz CT logova)
- `database.sql`, `migracije/` — shema baze i migracije
- `domain_data_crawler.py` — DNS i WHOIS podaci o domeni
- `tech_analyzer.py` — prepoznavanje tehnologija
- `docs/` — ADR-ovi, Knjiga grafičkih standarda, backlog
- `ops/` — reproducibilne instalacijske i operativne skripte
- `uzorak/uzorak-100.csv` — razvojni uzorak od 100 .hr URL-ova po
  kategorijama
- `tests/` — testovi

Popis svih .hr domena (CARNET) ne objavljuje se u ovom repozitoriju.

## Etika pobiranja

Pobiranje poštuje `robots.txt`, ograničava učestalost zahtjeva prema
istom poslužitelju i anonimizira osobne podatke prije pohrane. Alat se
identificira informativnim User-Agent zaglavljem. Javno se objavljuju
samo agregati bez naziva domena. Sustav je mjerenje i praćenje
karakteristika .hr domene, ne arhiviranje (bez WARC-a; dokaz su hashovi
i metapodaci) i ne skener ranjivosti.

## Pokretanje testova

```bash
python -m pytest tests/
```

## Licenca

MIT, vidi [LICENSE](LICENSE).
