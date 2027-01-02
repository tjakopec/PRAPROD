# AGENTS.md — pravila rada AI agenata na PRAPROD-u

PRAPROD: Praćenje i analiza promjena na .hr domeni (581-UNIOS-66),
EU projekt (NextGenerationEU). Vlasnik: Tomislav Jakopec. Sustav na
ffosai stroju (praprod.ffos.hr), baza `praprod_db`, tvrdnje port 3100.

## Prije rada pročitaj

1. `docs/knjiga-grafickih-standarda.md` — kanonski izgled, boje, logotipovi, EU vidljivost.
2. `docs/adr/` — odluke vlasnika; ne mijenjaj ih bez njegove riječi, novu odluku dodaj kao ADR.
3. `migracije/README.md`, `crawler/README.md`, `api/README.md`.

## Pravila

- **Shema je vlasnikova**: `database.sql` izvor istine; promjene samo
  idempotentnim migracijama u `migracije/` (redom, bez DROP-a podataka),
  primjena kao postgres, rola `praprod` za aplikaciju. `praprod_snapshot`
  je arhiva dnevnog pulsa — ne dira se, dnevni puls ostaje.
- **Pobiranje**: robots.txt + 2 s/host, anonimizacija prije pohrane,
  sirovi HTML i datoteke uvijek na disk (content-addressed); nakon
  embeddinga, OCR-a i tvrdnji datoteke dokumenata/stranica/resursa
  brišu se uz naznaku u bazi, slike i snimke ostaju (ADR 0043).
  Dokumenti se preuzimaju bez obzira na razinu i domenu, deduplikacija resursa
  unutar vala, red poslova sa statusima i pauzom/otkazivanjem iz sučelja.
- **Upravljanje, ne samo pregled**: svaki ekran mora podržati radnju
  (CRUD, pokretanje/pauza, uvoz), search/filter/pagination; API u
  `api/upravljanje.py`, mutacije se bilježe u `upravljanje_log`.
- **i18n hr/en od početka**: svaka oznaka/poruka/izvoz na oba jezika
  (`tvrdnje/i18n.py`), prekidač jezika, EU logotip prema jeziku.
- **EU vidljivost obavezna**: amblem barem jednako istaknut kao PRAPROD
  logotip, zaseban blok sa zaštitnim prostorom, obavezan tekst
  financiranja — prijava, sustav, javni dashboard, izvozi/izvještaji.
- **Grafički standardi**: crvena `#cc2229` / sive iz logotipa; EU plava
  samo za EU oznake. Svi ekrani prema Knjizi.
- **Tajne nikad u repo/chat/log**: `/etc/praprod/*.env` (600) i kodovi
  stručnjaka žive samo na poslužitelju. Konfiguracija iz okoline.
- **ffosai**: bez restarta stroja bez fizičkog pristupa vlasnika; ne
  dirati Ollamu/Open WebUI/vLLM osim mjerenja; radni klonovi na disku
  (`/opt/praprod/...`, lokalno `~/workspace/tmp`), ne u `/tmp`.
- **Gitea na ffosaiju je radno mjesto** (ADR 0013,
  http://100.87.78.116:3001): grane, PR-ovi, spajanja i CI tamo, bez
  kartica dopuštenja. GitHub tjakopec/PRAPROD je ogledalo: main se
  nakon zelenih testova sinkronizira Gitea → GitHub (samo
  fast-forward, nikad force; razilaženje rješava čovjek).
  Deploy na ffosai bez restarta stroja; ne prepisivati necommitani rad
  u `/opt/praprod/repo` — primjenjivati ciljano.
- **Stručnjaci nisu IT ljudi**: jednostavnost potvrde tvrdnji je
  proizvod; velika slova, jasne odluke (točno/netočno/ispravak).
- **Podaci**: CARNET popis domena nikad u javni repo; javno samo
  agregati; osobni podaci anonimizirani; tvrdnje/odgovori u bazi.
- **Drugi projekti vlasnika** se u ovom repozitoriju i dokumentaciji
  ne spominju po imenu; odluke se obrazlažu generički.
- Završen posao = konkretno što vlasnik treba testirati, s brojkama.
- **Novi format dokumenta** (ADR 0088): svaki format na koji sustav
  naiđe upisuje se u šifrarnik tipova dokumenata (`document_type`,
  MIME tip + čime se obrađuje) kao „čeka podršku“. Zatim se podrška
  instalira/dodaje na ffosaiju reproducibilno (ops skripta, bez
  tajni), upisuje se obrađivač i status „podržan“, dodaje testni
  uzorak; pali dokumenti tog tipa prolaze tek s novim pobiranjem
  (ADR 0105, bez ponovnog pokušaja u istom pobiranju). Ako format stvarno ne može proći (šifriran, oštećen,
  vlasnički bez čitača), razlog se zapiše hr/en u šifrarnik i status
  je „nepodržan“, bez vrtenja u krug ponavljanja.
- **HTTP status dokumenta** (ADR 0088): dokument koji je povezan, a
  pri dohvaćanju vrati HTTP status greške, dobiva zabilježen taj
  status (mrežna trulež / pravo pristupa / greška poslužitelja) i
  time je za to pobiranje završen — status se zapiše i ide se dalje,
  bez ponavljanja za 24 h i bez brojanja kao OCR greška.
- **Bot zaštita** (ADR 0090): 403/429/503 s JS provjerom (npr.
  Cloudflare challenge) nije pravo pristupa. Stranica se jednom
  dohvati pravim preglednikom s poštenim PRAPROD User-Agentom
  (robots.txt + razmak vrijede); interaktivna provjera
  (CAPTCHA/Turnstile) ne rješava se automatski — nalaz se zapiše
  i ide se dalje.
- **Snimke/Lighthouse red** (ADR 0092, 0105): posao po stranici u
  `page_job`, jedan pokušaj; greška je odmah završna s razlogom,
  bez odgode i ponavljanja. Cilj je kompletna .hr domena
  (cca 150.000 domena).
- **Embedding red** (ADR 0093): posao po chunku u `embedding_job`,
  deduplikacija samo za hashove preuzete stranice (hash indeks), bez
  prolaza kroz cijelu tablicu chunkova u ciklusu; mali red ne čeka
  puni poll. Cilj je kompletna .hr domena (cca 150.000 domena).
- **PRAPROD domena** (ADR 0094): nagrada za najbolju domenu, top 10
  domena/poddomena po pobiranju, samo tehnički kriteriji bez
  sadržaja; težine i bodovi lokacije (Hrvatska > Europa > svijet) u
  bazi (`award_criterion`), uređuje voditelj; domena bez mjerenja
  aktivnog kriterija izostavlja se iz poretka. Zasad samo sustav,
  ne javno. Bez standardne ML-KEM razmjene (ili uz drugu kritičnu
  TLS slabu točku) ukupna ocjena najviše 80, samo draft grupa 85
  (ADR 0096) — ostali kriteriji ne nadoknađuju nespremnost.
- **W3C šifrarnik grešaka** (ADR 0095): svaka greška validatora
  pripada vrsti u `w3c_error_type` (normalizirani predložak poruke,
  naziv + opis kada se događa + najčešće rješenje hr/en, edukativna
  komponenta). Nova vrsta upisuje se automatski kao „čeka opis“ i
  opis se dopuni u Šifrarnicima; ručno dopunjeni opisi ne
  prepisuju se. W3C stranica je top-down: domene od najmanje
  ukupnih grešaka, klik otvara greške po vrsti s brojem. Javno
  kasnije bez naziva domena.
- **Broj niti pobiranja** (ADR 0097): postavka po pobiranju
  (`crawling.thread_count`, zadano 10, najviše 128 = fizički strop
  poslužitelja). Crawler pri preuzimanju posla poštuje strop po
  pobiranju (pobiranje na stropu preskače se, FIFO se ne blokira),
  upravljač opterećenja drži instance prema zbroju niti aktivnih
  pobiranja. Razmak 2 s/host se ne mijenja.
- **Ploča poslova** (ADR 0098): Čeka = samo `queued`, U tijeku =
  samo `running`, za sve vrste jednako; procjena, graf preostalog i
  zbrojevi računaju se iz preostalog posla (čeka + u tijeku), pa
  procjena ne pada na „gotovo“ dok poslovi još rade.
- **DNS sigurnost pošte** (ADR 0099): statistika domene prikuplja
  MX/SPF/DKIM selektore/DMARC/MTA-STS+policy/TLS-RPT/BIMI/DNSSEC/
  CAA, sirovi zapisi su dokaz, ocjena i slabe točke hr/en u panelu
  Statistika domene, javno samo agregati bez naziva domena. DKIM
  selektor se izvana ne otkriva — nepostojanje među uobičajenima
  nije dokaz da DKIM ne postoji. Model promjene kao zasebnog
  događaja je u backlogu (`docs/backlog.md`) nakon prvog
  uspješnog pobiranja (odluka vlasnika 2026-12-31).
- **Dodatne analize** (ADR 0100): semantika i licence, sigurnost i
  privatnost te graf poveznica opcije su pobiranja u vrstama
  poslova (zadano isključene), lokalna analiza već pobranog
  HTML-a/zaglavlja/resursa/poveznica bez novog dohvata; šifrarnici
  hr/en, nova vrijednost automatski „čeka opis“, nalazi u
  Statistici domene. Kolačići: samo naziv i oznake, vrijednost se
  nikad ne pohranjuje. Bez aktivnog traženja ranjivosti i bez
  WARC arhiviranja (dokaz hashovi i metapodaci); graf poveznica
  nazive domena pokazuje samo u sustavu, javno samo agregati.
  Promjena kao zaseban događaj: backlog nakon prvog uspješnog
  pobiranja.
- **Popis poslova na ploči** (ADR 0101): svaka vrsta posla hide/show,
  u početku skriveno; otvaranjem popis poslova svih aktivnosti i
  svih pobiranja s nazivom pobiranja, straničenje po 10, klik na
  posao otvara detalje (domena, pobiranje, status, početak,
  trajanje, greška, pokušaji). Završeni poslovi se ne listaju;
  učitava se samo odabrana vrsta.
- **Panel pobiranja** (ADR 0102): opis desno od naziva, vrijeme
  desno u zaglavlju, „Karta poslužitelja“ obična poveznica,
  Pauziraj/Završi u redu karte i napretka skroz desno.
- **Vrh Podataka u bazi** (ADR 0103): gumb filtra je „Traži“
  (ne „Pretraga tvrdnji“), „Novo pobiranje“ desno od njega na
  desnoj strani (ne na dnu), ukupan broj svih pobiranja skroz
  gore desno od opisa zaslona.
- **Popis poslova samo vrste > 0** (ADR 0104): u „Popisu poslova po
  vrsti“ na ploči hide/show imaju samo vrste s više od 0 poslova
  (čeka + u tijeku); vrsta s greškama i odabrana vrsta ostaju
  vidljive, glavna tablica vrsta ne mijenja se.
- **Bez samostalnih poslova i retryja** (ADR 0105, odluka vlasnika
  2027-01-01): nema zakazanih samostalnih provjera sustava ni
  odgode ponovnog pokušaja ni u jednoj vrsti posla. Čovjek
  upravlja svim poslovima kroz pobiranje; greška se zapiše u bazu
  kao završan ishod i ide se dalje, ponovna provjera ide s novim
  pobiranjem. Jedina kontinuirana iznimka je nadzor zaglavljenih
  poslova (20 min bez napretka): zaustavlja posao, zapisuje razlog
  da je bio zaglavljen i prekinut, bez ponovnog pokušaja; ljudi u
  analizi odlučuju dalje. Ukinuti: CT/CertStream stalno
  sakupljanje, cron mjerenja poslužitelja, dnevni CT izvještaj,
  dnevni snapshot, automatski završetak pobiranja i automatsko
  brisanje datoteka (ručne skripte ostaju). Workeri vrsta poslova,
  upravljač opterećenja, systemd restart workera i sinkronizacija
  repozitorija infrastruktura su, ne samostalne provjere podataka.

- **Tvrdnje isključene tijekom pobiranja** (ADR 0108, odluka
  vlasnika 2027-01-01): trenutni način kreiranja tvrdnji nije
  dobar i sustav tvrdnji osmislit će se puno pomnije kasnije;
  za sada se tijekom pobiranja ne kreiraju nove tvrdnje, a
  postojeće tvrdnje i ocjene ostaju.
- **Novi nacrt** (ADR 0106): gumb desno od „Završi“ na svakom
  pobiranju; kopija u nacrt (postavke, vrste, niti, opsezi, opis,
  početne domene), naslov „Kopija {naziv}“, otvara uređivanje;
  u nacrtu se svaka početna domena može obrisati.
- **Karta poslužitelja — naziv lokacije** (ADR 0108): na vrhu karte
  checkbox „Naziv lokacije“, početno isključen; nazivi lokacija s
  brojem domena uz krugove vide se samo kad je uključen, krugovi
  se vide cijelo vrijeme.

- **Jezične poruke**: svaki `i18n.t("kljuc")` u kodu mora imati hr i en
  poruku u `tvrdnje/i18n.py`; sirovi ključ (npr. `novi_nacrt`) ne smije
  se prikazati korisniku (test `test_i18n_kljucevi_koristeni_u_kodu_postoje`).
- **Skeniranje portova** (ADR 0109): vrsta posla pobiranja, zadano
  isključena; svih 65535 TCP+UDP polite tempom (nmap --max-rate 200, bez -sV),
  domena/poddomena zasebno samo uz različit IP (isti IP kopija
  rezultata), šifrarnik portova broj+opis hr/en (nepoznat port
  „čeka opis“), filtered/vatrozid zapisuje se kao podatak ne
  greška (bez ponovnih pokušaja, ADR 0105), samo javne IP .hr
  domena, hide/show panel u Statistici domene, javno samo
  agregati bez naziva domena i IP adresa.
- **Hide/show cijeli redak** (ADR 0110): u „Popisu poslova po
  vrsti“ cijeli redak vrste je poveznica koja otvara popis; ne
  koristiti nativni `<details>` s poveznicom samo na tekstu jer
  klik izvan teksta otvara prazan panel. Klik na posao otvara
  detalje (klikabilan `summary`).

- **Karta poslužitelja — filtar domene** (ADR 0112): na vrhu karte
  tražilica za dio naziva domene; klik „Filtriraj“ ostavlja samo
  lokacije s domenom koja sadrži uneseni dio naziva (bez obzira na
  velika/mala slova), popis ispod karte prati filtar, prazan upis
  vraća sve lokacije.
- **Sigurnost preglednika** (ADR 0112): vrsta posla pobiranja, zadano
  isključena, opseg kao W3C (naslovnice/sve stranice); stranica se
  otvara pravim preglednikom i prepoznaje crvena Safe Browsing
  obavijest, uz Safe Browsing Lookup API kad je ključ u okruženju.
  Nalaz na stranici + flag na domeni, šifrarnik vrsta nalaza hr/en,
  snimka dokaza samo za nalaz, voditelj potvrđuje prije javnog
  objavljivanja, javno samo naziv virusa i agregati bez naziva
  domene. Bez ponovnih provjera/pokušaja (ADR 0105).
- **Poveznice na stranici** (ADR 0113): svaka stranica u Podacima u
  bazi ima hide/show panel „Poveznice“ — razina, s koje se
  poveznice došlo (razina > 1, `parent_id`), poveznice na stranici
  grupirane .hr domena / ostale po vršnoj domeni s brojem po
  grupi, klikabilne; duplikati jednom uz broj pojavljivanja
  (`page_link.occurrences`, crawler bilježi svaku poveznicu).
- **Završi samo pauzirano** (ADR 0114): akcija Završi omogućena je
  samo na pauziranom pobiranju (gumb inače vidljiv ali onemogućen,
  backend odbija); klik otvara modalnu potvrdu s brojem neodrađenih
  domena. Završetak neodrađenim domenama stavlja datum završetka,
  status `cancelled` i napomenu da je obrada domene prekinuta od
  strane čovjeka (hr/en prikaz), bez ponovnog pokušaja.

- **Završeno se ne pokreće** (ADR 0116): jednom završeno
  pobiranje ne može se više pokrenuti ni mijenjati status
  (backend odbija, gumb Pokreni onemogućen s objašnjenjem
  hr/en); za novu provjeru radi se Novi nacrt i pokreće njega,
  promjene se kasnije prate između dvaju pobiranja.
- **URLhaus lokalni popis** (ADR 0115): Sigurnost preglednika
  stranicu provjerava i lokalno nad URLhaus popisom
  zlonamjernih URL-ova (abuse.ch) — otvorena alternativa
  Google usluzi bez kvote po upitu. Popis se dohvaća u okviru
  pobiranja s uključenom vrstom, najviše svakih 5 minuta, i
  čuva lokalno; Auth-Key samo u okruženju na poslužitelju
  (`URLHAUS_AUTH_KEY`), bez ključa provjera se ne radi i to
  se bilježi uz zapis. Točan URL/host, samo online zapisi,
  nalaz + flag na domeni, potvrda voditelja, javno agregati.
- **URLhaus endpoint** (ADR 0117): popis se dohvaća s novog
  export endpointa `urlhaus-api.abuse.ch/v2/files/exports/`
  `{kljuc}/recent.csv` (stari je ukinut, HTTP 410). Ključ ide
  u putanju URL-a, pa se URL s ključem nikad ne zapisuje u
  log, grešku posla ni bazu — greška dohvata sanitizira se.
- **Optimizacija vrsta poslova** (ADR 0118): skeniranje portova
  paralelno je po različitim IP adresama (16 istodobno, polite
  najviše 200 paketa/s po hostu, TCP rezultat zapisuje se prije UDP-a, isti IP
  jednom pa kopija). Fakultetski DNS pod opterećenjem odbija
  upite — systemd-resolved koristi javne DNS poslužitelje uz
  cache (`ops/dns-javni-fallback.sh`). page_job red stvara se
  samo za uključenu vrstu i stranicu u opsegu; proširenje
  opsega u uređivanju nadopunjava red.
- **Cosmograph graf** (ADR 0119): program Graf poveznica na vrhu
  ima dva gumba (domene/poddomene i stranice) koji otvaraju
  Cosmograph u novoj kartici pune širine bez lijevog izbornika,
  gore podaci o pobiranju. Cosmograph je lokalni bundle
  (`tvrdnje/static/cosmograph-2.6.1`, CC-BY-NC-4.0, obnova
  `ops/napravi-cosmograph-bundle.sh`), bez CDN-a; nazivi samo u
  sustavu, javno agregati; strop 200.000 najjačih bridova.
- **JS fetch samo relativno** (ADR 0120): sustav izvana radi iza
  `/sustav/` prefiksa, a nginx `sub_filter` ne prepisuje
  `fetch(...)` u JavaScriptu; apsolutna putanja u fetchu pogađa
  početnu stranicu i vraća HTML umjesto JSON-a.
- **Cosmograph analize** (ADR 0121): klik čvora ističe veze i
  susjede, panel analize s izlaznim/ulaznim susjedima po
  jačini, tražilica, filtri .hr/vanjski i najmanja jačina
  veze, izvoz PNG/CSV/JSON (odabrani čvor sa susjedima, inače
  filtrirano, inače cijeli graf); hr/en, relativni fetch
  (ADR 0120), lokalno bez CDN-a.
- **DNS odgoda** (ADR 0122): prolazni DNS pad (EAI_AGAIN/
  Temporary failure, SERVFAIL, odbijen upit) ne završava
  domenu nego je odgađa na kraj reda (`queue_order`,
  `dns_next_attempt_at`), najviše 3 pokušaja u 15 minuta,
  zatim završna greška. Jedina iznimka od ADR 0105; NXDOMAIN,
  timeout, SSL, HTTP i ostale vrste bez ponavljanja. Pauza/
  nacrt i čovjekova pauza/otkazivanje imaju prednost.
- **UDP portovi — stopa kao pod** (ADR 0123): polite 200
  paketa/s po hostu vrijedi i kao `--min-rate` i kao
  `--max-rate`; samo strop pušta nmapovu kontrolu zagušenja da
  na filtriranom UDP hostu spusti stopu i scan visi satima.
  UDP bez ponovnog pokušaja, RTT rokovi do 1 s, strop po
  protokolu 15 minuta pa zaglavljen scan završava greškom i
  oslobađa mjesto (ADR 0105).

- **Spremnost za AI** (ADR 0124): vrsta posla pobiranja, zadano
  isključena; upravljanje AI botovima (robots.txt pravila za AI
  crawlere, ai.txt, llms.txt), omjer sadržaja i šuma naslovnice,
  strukturirani podaci (JSON-LD ispravnost, microdata/RDFa,
  OpenGraph potpunost, Twitter Card) i jezik/višejezičnost (lang,
  hreflang, udio hrvatskog). Naslovnica lokalno, robots/ai/llms
  pristojan dohvat (razmak 2 s/host, bez ponovnog pokušaja);
  šifrarnik nalaza hr/en, panel u Statistici domene, javno samo
  agregati bez naziva domena.
- **Mrežna i DNS infrastruktura** (ADR 0125): vrsta posla
  pobiranja, zadano isključena; objedinjuje DNS sigurnost pošte
  (ADR 0099, već izmjereno se ponovno koristi) s IPv6
  spremnošću (bez IPv6 izlaza stroja dostupnost je nepoznata,
  ne „ne radi“), ASN/pružateljem preko Team Cymru DNS-a
  (memorija po IP-u/ASN-u, cilj 150.000 domena), cloud
  koncentracijom te HTTP/2 (ALPN) i HTTP/3 najavom (Alt-Svc /
  HTTPS zapis, metoda zapisana). Hide/show panel u Statistici
  domene, javno samo agregati i koncentracija bez naziva domena.

- **Održivost i performanse (Green Web)** (ADR 0126): vrsta posla
  pobiranja, zadano isključena; težina naslovnice iz već pobranih
  resursa bez dodatnog dohvata, CO2 procjena po Sustainable Web
  Design Modelu v4 (0,300 kWh/GB x 494 g CO2e/kWh, ocjena A+..F;
  zeleni hosting 0,245 kWh/GB) uz jasnu naznaku da je procjena,
  ne mjerenje; WebP/AVIF i WOFF2 udjeli, Brotli/Zstd/gzip
  kompresija; zeleni hosting samo iz lokalnog Green Web
  Foundation skupa po ASN-u (bez API poziva po domeni, bez skupa
  „nepoznato“, nikad lažno fosilni). Šifrarnik nalaza hr/en,
  panel u Statistici domene, javno samo agregati bez naziva domena.

- **Otpornost workera** (ADR 0127): jedna domena/posao ne ruši
  batch ni trajni worker; greška se zapiše kao završan ishod
  (ADR 0105) i ide se dalje, ni neuspješan zapis greške ne ruši
  worker. Vrijednosti iz baze nisu nužno stringovi (`inet[]` su
  `ipaddress` objekti) — normalizirati prije obrade; zapis
  greške popunjava NOT NULL stupce. Prazan batch zatvara
  transakciju (idle-in-transaction blokira migracije).
- **Ploča — tempo i u koraku** (ADR 0128): tempo na ploči
  poslova stvarno je završeno zadnji sat i ne gasi se na 0 kad
  je red prazan; izmišljeni minimumi tempa (rezerva embeddinga,
  W3C/snimke/Lighthouse minimumi) vrijede samo dok vrsta ima
  preostalog posla. Vrsta bez posla u redu uz nezavršene domene
  aktivnog pobiranja s uključenom tom vrstom nije „gotovo“
  nego „u koraku (čeka pobiranje)“ hr/en; „gotovo“ samo kad
  nema ni posla ni pobiranja u tijeku, i za ukupnu procjenu.
- **Nadzorna ploča — paneli na klik** (ADR 0129): pri otvaranju
  učitava se samo prvi panel (poslovi u redu čekanja, aktivna
  pobiranja); ostali paneli (popis poslova po vrsti, grafovi,
  pauzirano, gotovo, tvrdnje) zasebne su poveznice (`?panel=...`)
  i podaci im se iz baze učitavaju tek na klik, samo podaci tog
  panela. Ne vraćati računanje svih statusa pri otvaranju —
  s puno podataka u bazi to je podatkovno zahtjevno.
- **Optimizacija za 150.000 domena** (ADR 0130): dokument je
  kanonski po pobiranju+hashu (`crawling_document`, bez datuma),
  pojavljivanja su u `document_page` s vremenom pronalaska;
  ekstrakcija/chunkovi/OCR/embedding jednom po sadržaju, ne po
  pojavljivanju. OCR i embedding tek nakon pobiranja domena,
  embedding dokumenta nakon OCR-a; datoteka se briše nakon
  OCR-a i embeddinga, hash i veze ostaju. Round-robin: velika
  domena nakon kvote na kraj reda, polite 2 s/host ostaje.
  Opcija „Zadnja razina samo traženje poddomena“ zadano je
  isključena. Portovi na kraju kad su sve IP adrese poznate,
  UDP samo poznati portovi iz šifrarnika. Ploča poslova redom
  izvođenja. Brisanje pobiranja u serijama s commitom po
  seriji, bez OR preko stupaca i bez svih ID-eva u memoriji.
  Bez stropa stranica po domeni.
