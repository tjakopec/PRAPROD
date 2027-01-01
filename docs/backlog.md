# Backlog

Stavke koje čekaju vlasnikovu riječ ili uvjet. Ne rade se bez
njegove odluke.

## Promjena kao zaseban događaj

Odluka vlasnika 2026-12-31: „Promjenu ćemo nakon prvog uspješnog
pobiranja — stavi u backlog.“

Kad prvo pobiranje uspješno završi, uvesti jedinstveni model
događaja promjene (domena/poddomena, stranica, resurs/dokument,
vanjska poveznica, tehnologija i verzija, DNS zapis, IP/ASN/
hosting/cloud, certifikat i TLS/postkvantna spremnost, status
dostupnosti, sadržaj/tekst/vizualni izgled): vrsta promjene
(dodano, uklonjeno, promijenjeno, vraćeno, nedostupno), staro i
novo stanje, prvo i zadnje viđenje, pobiranje otkrivanja,
veličina promjene, pouzdanost i dokaz (hash, status, zaglavlje,
snimka, izvorni zapis). Cilj: vjerodostojno pokazati kako se
.hr prostor mijenja kroz vrijeme, uz razlikovanje stvarne
promjene od promjene metode mjerenja.

## Faza tvrdnji: kvaliteta sadržaja i vizualna analiza

Odluka vlasnika 2027-01-01: sljedeće dvije skupine rade se kad
se počnemo baviti tvrdnjama (sustav tvrdnji osmislit će se
puno pomnije, ADR 0107), ne prije bez vlasnikove riječi.

### 4. Kvaliteta sadržaja i dinamika weba

- Svježina i „truljenje“ poveznica (link rot): mrtve interne i
  eksterne poveznice (4xx/5xx), datum zadnje izmjene
  (Last-Modified, sitemap.xml, datumi u člancima), „napuštene“
  stranice.
- Detekcija kolačića i trackera (GDPR praksa): stvarno mjerenje
  koliko stranica postavlja kolačiće trećih strana prije
  korisnikove privole (headless preglednik); vrijednost
  kolačića nikad se ne pohranjuje.
- Čitljivost teksta (readability): indeks čitljivosti za
  hrvatske tekstove, posebno za javne ustanove, zdravstvo i
  akademske domene.

### 5. Vizualna i vremenska analiza (nadogradnja na snimke)

- Visual diff / evolucija kroz vrijeme: kod ponovljenog
  pobiranja mjerenje promjena izgleda (perceptual hashing /
  SSIM), vezano uz promjenu kao događaj i usporedbu dvaju
  pobiranja.
- Detekcija „dark patterna“ i skočnih prozora: koliki dio
  prvog ekrana (above the fold) zauzimaju banneri za kolačiće,
  newsletter modali i oglasi.
