# ADR 0124 — Spremnost za AI i strojno čitanje (LLM-readiness)

Datum: 2027-01-01. Odluka vlasnika: nova vrsta posla pobiranja
„Spremnost za AI i strojno čitanje“, **zadano isključena**, prije
sljedećeg velikog pobiranja sa svim vrstama poslova. Nastavlja se
na embedding i OCR/vision: mjeri koliko je .hr domena spremna da
je AI sustavi čitaju i koliko njome upravlja.

## Što se mjeri (po domeni/poddomene, naslovnica)

1. **Upravljanje botovima** — robots.txt pravila za poznate AI
   crawlere (GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot,
   anthropic-ai, CCBot, Google-Extended, Applebot-Extended,
   Bytespider, PerplexityBot, Meta-ExternalAgent i dr.): blokiran
   (Disallow: / u zasebnoj grupi ili općoj grupi), izričito
   dopušten (zasebna grupa bez zabrane korijena) ili nespomenut
   (robots bez AI pravila). Uz to postojanje **ai.txt** i
   **llms.txt** (HTTP status, veličina llms.txt) i meta robots
   noai/noimageai oznaka naslovnice.
2. **Omjer sadržaja i šuma (boilerplate ratio)** — udio stvarnog
   teksta naslovnice u ukupnom vidljivom tekstu. Sadržaj je tekst
   `<main>`/`<article>` ako postoji, inače tijelo bez navigacije,
   zaglavlja, podnožja, bočnih stupaca, obrazaca i skripti.
   Ispod 30 % nalaz je „visok udio šuma“. Omjer izravno utječe na
   kvalitetu chunkova za embedding/RAG.
3. **Strukturirani podaci za strojeve** — prisutnost i ispravnost
   Schema.org JSON-LD (tipovi, neparsabilan blok je zaseban
   nalaz), microdata/RDFa, potpunost OpenGraph oznaka
   (og:title/type/image/url/description, popis nedostajućih) i
   Twitter Card. Semantika i licence (ADR 0100) i dalje bilježe
   tipove/licence/identifikatore; ova vrsta mjeri spremnost i
   ispravnost, ne ponavlja sadržaj.
4. **Jezik i višejezičnost** — lang atribut (postojanje, sklad s
   otkrivenim jezikom), hreflang popis, otkriveni jezik teksta i
   udio hrvatskog u postocima (rečenice po stop-riječima i
   dijakriticima), višejezičan sadržaj bez hreflang oznaka.

## Kako radi

- Vrsta posla `job_ai_readiness` na pobiranju, zadano isključena;
  uključuje je voditelj u Novo/Uredi pobiranje i Novi nacrt je
  kopira kao ostale vrste.
- Worker je postojeći trajni worker dodatnih analiza
  (`scripts/dodatne_analize.py`, četvrta vrsta „ai“): završene
  domene pobiranja s uključenom vrstom, pauzirano/nacrt se ne
  obrađuje, FIFO po pobiranju, greška je završna s razlogom
  (ADR 0105), bez samostalnih poslova.
- Naslovnica se analizira lokalno nad pobranim HTML-om.
  robots.txt, ai.txt i llms.txt sadržaj se ne pohranjuje u
  pobiranju, pa ih worker dohvaća pristojno: PRAPROD
  User-Agent, razmak 2 s po hostu između zahtjeva, timeout 10 s,
  najviše 512 KB, bez ponovnog pokušaja; HTTP status je nalaz,
  ne greška posla. To je jedini novi dohvat ove vrste.
- Nalazi u šifrarniku `ai_finding_type` (kategorije botovi /
  tekst / struktura / jezik, opis i rješenje hr/en, nova
  vrijednost automatski „čeka opis“) i veznoj tablici
  `domain_ai_finding` s brojčanom vrijednosti (`value_num`) za
  omjer sadržaja i udio hrvatskog. Migracija 038.
- Prikaz: panel „Spremnost za AI i strojno čitanje“ u Statistici
  domene, nadzorna ploča poslova (čeka/u tijeku/greške i popis
  poslova), Šifrarnici, brojanje završetka pobiranja.
- Javno samo agregati dovršenog pobiranja bez naziva domena:
  izmjereno, ima llms.txt/ai.txt, blokira AI bota, bez AI
  pravila, strukturirani podaci, OpenGraph potpun, prosječan
  omjer sadržaja i prosječan udio hrvatskog.

## Ograničenja

- Mjeri se naslovnica domene/poddomene, ne sve stranice.
- Otkrivanje jezika heurističko je (hr/en); kratak tekst daje
  „nepoznat“ i ne upisuje se kao nalaz jezika.
- Popis AI botova održava se u kodu workera (`AI_BOTOVI`);
  novi bot dodaje se izmjenom koda, nalazi ostaju u šifrarniku.
- Blokada AI bota nije greška nego odluka vlasnika mrežnog
  mjesta; nalaz je informativan (severity info).
