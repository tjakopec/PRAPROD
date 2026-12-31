# ADR 0016: Program Podaci u bazi (top-down pregled)

Odluka vlasnika 2026-12-31: u zaštićenom dijelu, ispod Nadzorne
ploče, program **Podaci u bazi** s top-down pregledom pobranih
podataka:

1. Pobiranja iz tablice `crawling` sa sumarnom statistikom (domene,
   poddomene, stranice, dokumenti, resursi, poslovi po statusu),
   datumom pokretanja i kraja.
2. Klik na pobiranje: sve domene tog pobiranja sa statistikom
   (stranice, poddomene, dokumenti); domene bez stranica prikazuju se
   s nulama.
3. Klik na domenu: dva hide/show panela — stranice (statistika:
   broj dokumenata, Lighthouse rezultat, W3C rezultat) i pronađene
   poddomene.
4. Klik na stranicu: snimka u trenutku pobiranja lijevo, detalji
   desno (naslov, status, veličina, tehnologije, W3C, Lighthouse);
   bez snimke poruka da snimke nema. Ispod dokumenti stranice.
5. .hr poddomena klikom vodi na isti pregled domene; ne-.hr domene
   nemaju klik jer se za njih podaci ne pobiru.

Svaki zaslon ima smisleno pretraživanje i straničenje s 10 stavaka.
Hr/en, Knjiga grafičkih standarda, EU vidljivost kao ostali ekrani.

Poddomena se u bazi vodi pod roditeljskom domenom
(`crawling_domain.is_subdomain`, pravi host u `realurl`), pa se
prikazni host izvodi iz `realurl`. Pronađene poddomene spajaju
poslove poddomena istog pobiranja, vanjske poveznice
(`external_link`) i hostove stranica ispod roditeljske domene;
klikabilna je samo .hr poddomena koja ima `crawling_domain`.
