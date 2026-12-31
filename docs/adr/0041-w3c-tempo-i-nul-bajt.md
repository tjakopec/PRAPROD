# ADR 0041: W3C tempo, procjena i NUL bajt u isječku

Datum: 2026-12-31. Nalaz vlasnika: ploča poslova za W3C valjanost
HTML i CSS pokazivala je 10 u redu, tempo 1/sat i procjenu ~10,0 h,
iako provjeru rade lokalni validatori.

Uzrok nije brzina validatora nego pad workera: vnu isječak
(`extract`) junk stranice sadrži NUL bajt (U+0000), PostgreSQL ga ne
prima u text polje, upis cijelog batcha padao je i poništavao se, a
trajni worker rušio se u restart krug uvijek na istim stranicama.
Zato je u zadnjem satu bila gotova samo 1 stranica i procjena
10 poslova / 1 na sat = 10 h bila je aritmetički točna, ali lažna.

Izmjereno na ffosaiju: lokalni vnu provjeri 10 naslovnica (HTML) za
2,9 s i 22 CSS datoteke za 5,1 s.

Odluka:

- Tekst poruka/isječaka čisti se od NUL bajta prije upisa.
- Commit po stranici i `executemany` za detalje: jedna loša stranica
  ne poništava batch; greška ciklusa ne ruši trajni worker.
- Batch workera 5 → 25 stranica (pokretanje vnu JVM-a amortizira se).
- Tempo W3C-a na ploči: max(mjerenje zadnjeg sata, ekstrapolacija
  zadnjih 10 minuta ×6, izmjereni minimum 120 stranica/sat), kao što
  embedding ima izmjereni tempo dok mjerenje ne skupi uzorak.
