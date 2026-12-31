# ADR 0040: Aliasi domene u istom pobiranju

Datum: 2026-12-31. Odluka vlasnika: „Puno domena ima takvo pravilo.
Trebalo bi uzeti u obzir i alias-e" — alias se otkriva automatski,
poddomene aliasa ulaze u isto pobiranje, više aliasa po domeni je
dopušteno, ali se isti sadržaj ne smije pobirati dvaput.

Primjer: pobiranje kreće od ffos.unios.hr, a poddomene (naklada,
moodle, repozitorij...) žive pod ffos.hr, koji preusmjerava na
ffos.unios.hr. Bez aliasa te su poddomene bile vanjske poveznice.

Alias se otkriva automatski, bez ručnog upisa:

- konačni URL početne stranice nakon preusmjeravanja vodi na drugi
  .hr host,
- canonical poveznica početne stranice vodi na drugi .hr host,
- poveznica na korijensku .hr domenu (www.ffos.hr) provjeri se
  jednom po pobiranju (robots.txt + razmak po hostu): alias je ako
  njezin konačni URL ili canonical vodi na domenu pobiranja ili je
  hash sadržaja jednak početnoj stranici.

Roditeljska domena (unios.hr uz ffos.unios.hr) nikad nije alias, da
pobiranje ne povuče cijelu nadređenu obitelj. Aliasi se zapisuju u
`crawling_domain_alias` (migracija 014) po pobiranju i prikazuju u
statistici domene; popis poddomena domene obuhvaća i poddomene aliasa.

Poddomene aliasa ulaze u red istog pobiranja s naslijeđenim
postavkama i vrstama poslova kao ostale poddomene (ADR 0039), a već
viđene vanjske poveznice na njih promoviraju se pri otkrivanju aliasa.
Sam alias je ista domena: poveznice na njega interne su stranice.

Isti sadržaj ne pobire se dvaput: duplikat se prepoznaje po konačnom
URL-u i hashu sadržaja preko cijelog pobiranja (ne samo unutar jedne
domene), pa se stablo ne širi ni resursi ne preuzimaju ponovno.
Resursi su i dalje content-addressed po hashu.
