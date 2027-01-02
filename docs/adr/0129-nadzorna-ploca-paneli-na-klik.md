# ADR 0129: Nadzorna ploča — samo prvi panel, ostalo na poveznice

Datum: 2027-01-02. Odluka vlasnika: nadzorna ploča je tijekom
vremena postala preglomazna (podatkovno zahtjevna) kad ima puno
podataka u bazi. Ostaje samo prvi panel na stranici, sve ostalo
ide na poveznice (svaka za sebe) i učitava se iz baze tek kad se
na njih klikne, ne pri učitavanju programa Nadzorna ploča. Ništa
se ne miče; podatkovno je dobro, radi se organizacija i
optimizacija učitavanja.

## Nalaz

Pri svakom otvaranju nadzorne ploče `podaci_iz_baze` računao je
brojke po vrsti posla za sva tri statusa pobiranja (aktivno,
pauzirano, gotovo) — svaki status je pedesetak upita nad velikim
tablicama (stranice, resursi, chunkovi) — plus graf završenog
pobiranja po satu, iako su pauzirano i gotovo bili samo zatvoreni
sklopivi paneli, a grafovi ispod tablice.

## Odluka

- Pri otvaranju programa Nadzorna ploča učitava se samo prvi
  panel: „Poslovi u redu čekanja“ (sva aktivna pobiranja
  zajedno, ADR 0075), s istim podacima kao prije.
- Svaki ostali panel zasebna je poveznica (`?panel=...`):
  Popis poslova po vrsti, Preostalo po vrsti (graf), Završeno
  pobiranje po satu (graf), Pauzirano pobiranje, Gotovo
  pobiranje i Tvrdnje (kartice, nastavi, tablice po području i
  kategoriji, admin panel). Podaci panela dohvaćaju se iz baze
  tek na klik poveznice, i to samo podaci tog panela (npr.
  pauzirano računa samo status `paused`, graf po satu samo svoj
  upit, popis poslova i dalje samo odabranu vrstu, ADR 0101).
- Klik na poveznicu već otvorenog panela vraća samo prvi panel.
  Stare poveznice popisa poslova (`?poslovi_vrsta=...`) i dalje
  rade i otvaraju panel popisa.
- Podaci, brojke i redoslijed panela isti su kao prije; mijenja
  se samo organizacija i trenutak učitavanja. Hr/en kao i dosad.
- Regresijski test: početno učitavanje ne pokreće upite ostalih
  panela, svaka poveznica učitava samo svoj panel
  (`test_ploca_ucitava_samo_odabrani_panel`).
