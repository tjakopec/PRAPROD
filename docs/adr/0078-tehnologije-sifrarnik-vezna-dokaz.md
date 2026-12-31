# ADR 0078: Tehnologije — šifrarnik, vezna tablica s dokazom, otisci webappanalyzer

Datum: 2026-12-31
Status: prihvaćeno

## Kontekst

Vlasnik želi presjek što se koristi i u kojoj mjeri na hrvatskom
webu: identifikaciju IT tehnologija na domeni, samo s naslovnice,
sve kategorije. Jedna domena može koristiti više tehnologija, a
jedna tehnologija može biti na više domena. Traži šifrarnik
tehnologija i veznu tablicu, a u veznoj tablici za svaku domenu
pobiranja tekst dokaza zašto i kako je tehnologija prepoznata na
tom poslužitelju — ključni sažetak, tekst smije pisati lokalni
model na ffosaiju.

Dosadašnja detekcija (ADR 0033) bila je vlastita i uska (20-ak
uzoraka) s plosnatim nalazima u `domain_technology`, bez signala
i bez dokaza, a resursi su se gledali za cijelu domenu.

## Odluka

- **Alat/otisci:** enthec/webappanalyzer (community fork
  Wappalyzer otisaka, GPL-3.0, ~7.700 tehnologija, 109 kategorija)
  kao izvor otisaka; vlastiti Python motor nad otiscima, bez
  preglednika i bez dodatnog opterećenja tuđih poslužitelja.
  Otisci žive lokalno na ffosaiju
  (`/opt/praprod/tehnologije-otisci`, `TEH_OTISCI_DIR`,
  `ops/preuzmi-tehnologije-otiske.sh`) i **ne commitaju se** u
  javni MIT repozitorij zbog GPL-a; atribucija u sučelju i
  metodologiji javnog dijela. WhatWeb i komercijalni servisi
  (BuiltWith/W3Techs) nisu uzeti: agresivniji prema poslužiteljima,
  odnosno nisu za vlastito pobiranje.
- **Signali samo s naslovnice:** HTML, URL-ovi resursa naslovnice
  (scriptSrc), meta oznake, zaglavlja odgovora, kolačići i URL.
  JS varijable i DOM selektori ne vide se bez preglednika — to je
  ograničenje metodologije. `implies` zaključene tehnologije
  (npr. PHP/MySQL uz WordPress) bilježe se s pouzdanošću 50 i
  signalom da su zaključene, ne izravno viđene. Vlastita pravila
  (ADR 0033) ostaju i spajaju se s otiscima.
- **Šifrarnik `technology`** (migracija 022): kod, naziv,
  kategorija hr/en, web, opis, izvor, redoslijed, aktivan; puni
  se iz otisaka pri detekciji, urediv u Šifrarnicima kao cloud
  sustavi, s brojem domena.
- **Vezna tablica `crawling_domain_technology`**: domena
  pobiranja ↔ tehnologija, verzija, pouzdanost, signali (JSON),
  tekst dokaza, naziv modela i izvor alata. Postojeći nalazi iz
  `domain_technology` prebačeni su migracijom; `domain_technology`
  ostaje kompatibilni prikaz.
- **Tekst dokaza:** ključni sažetak (jedna rečenica) piše lokalni
  model na ffosaiju (`TEH_DOKAZ_MODEL`, zadano `qwen3.8:latest`,
  Ollama, temperatura 0), strogo vezan uz signale, bez
  izmišljanja; isti signali dijele dokaz iz baze (predmemorija),
  a deterministički predložak je pričuva kad model ne radi.
  Naziv modela bilježi se uz dokaz.
- **Prikaz:** statistika domene ima grupu „Tehnologije
  naslovnice“ s kategorijom, pouzdanošću i dokazom hr/en; javni
  dio agregati tehnologija i kategorija s udjelima (presjek
  hrvatskog weba), samo agregati bez imena domena, metodologija
  opisuje naslovnicu, otiske i ograničenje bez JavaScripta.
- Worker ostaje trajni (ADR 0033), FIFO po pobiranjima i pauza
  kao ostale vrste; postojeće domene ponovno se obrađuju
  poništavanjem `technologies_checked_at` pri deployu.

## Posljedice

- Presjek tehnologija hrvatskog weba po kategorijama i udjelima,
  s provjerljivim dokazom po domeni.
- Otiske treba povremeno osvježiti skriptom; bez otisaka worker
  radi samo vlastita pravila (ne pada).
- Dokaz modelom troši GPU; predmemorija po signalima drži broj
  poziva malim, a pričuvni predložak jamči tekst uvijek.
