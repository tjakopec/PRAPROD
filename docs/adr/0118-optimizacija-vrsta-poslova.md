# ADR 0118 — Audit vrsta poslova i optimizacija učinkovitosti

Datum: 2027-01-01. Vlasnik: analizirati zašto skeniranje portova
ne ide, audit ostalih vrsta poslova, optimizirati; testiranje na
različitim uzorcima i razinama do optimalne učinkovitosti.

## Audit (pobiranje 21 „Top 1M sve vrste poslova 3 razine“, 100 niti)

- **Skeniranje portova: 0 završenih.** Jedan worker, jedan nmap
  (TCP+UDP zajedno, -T2 polite) po IP-u; UDP na filtriranom hostu
  traje satima, TCP rezultat nevidljiv do kraja. 953 različita
  IP-a čekala su iza jednog skeniranja.
- **DNS je glavni uski grlo pobiranja:** 1013 od 1167 naslovnica
  palo je na „Temporary failure in name resolution“. Fakultetski
  DNS odbijao je upite (REFUSED/Blocked) pod opterećenjem;
  javni resolver (1.1.1.1) iste je upite rješavao. Zato su
  snimke/Lighthouse/W3C/Sigurnost preglednika imali samo 111
  naslovnica sa statusom 200.
- **Snimke/Lighthouse red:** 27.394 queued po vrsti, gotovo sve
  razina 2–3 izvan opsega naslovnice — poslovi koje worker nikad
  ne preuzima (trigger je stvarao poslove za sve stranice).
- **Brze vrste:** tehnologije, semantika, sigurnost/privatnost,
  graf poveznica, statistika domene i postkvantna završile su
  sve završene domene (1119/1119); embedding red mali i radi;
  OCR radi (8 workera), red je velik zbog dokumenata.

## Odluke

1. **Portovi paralelno po IP-u:** batch do 64 domene grupira se
   po (pobiranje, IP), 16 IP adresa skenira se istodobno; polite
   tempo (najviše 200 paketa/s po hostu, svih 65535 TCP+UDP, bez -sV) vrijedi po hostu.
   Isti IP u batchu skenira se jednom, ostale domene kopiraju.
2. **TCP prije UDP-a:** odvojena nmap pokretanja; otvoreni TCP
   portovi zapisuju se čim TCP završi („TCP završen, UDP u
   tijeku“), UDP dovršava zapis.
3. **DNS javni fallback:** `ops/dns-javni-fallback.sh` postavlja
   systemd-resolved na javne DNS poslužitelje (1.1.1.1, 9.9.9.9)
   uz lokalni cache; povratak brisanjem drop-ina. Bez toga
   veliko pobiranje gubi većinu naslovnica na razrješenju imena.
4. **Red stranica samo u opsegu:** migracija 036 — trigger
   stvara page_job samo za uključenu vrstu i stranicu u opsegu,
   postojeći queued izvan opsega brišu se; proširenje opsega u
   uređivanju pobiranja nadopunjava red za pobrane stranice.

Bez ponovnih pokušaja (ADR 0105) i bez samostalnih poslova:
paralelnost je unutar workera vrste, pod kapom pobiranja.

Mjerenje na vlastitom stroju: -T2 je serijski i za 65535
portova praktično ne završava; polite se zato izražava stopom
--max-rate 200 paketa/s po hostu (2000 portova u 10 s, puni
TCP opseg oko 5,5 min po hostu), uz 16 hostova istodobno.
TCP dio radi masscan (stateless, polite stopa 200/s) jer nmap
na filtriranim hostovima (npr. cloud) čeka retransmisijske
rokove i puni opseg ne završava u razumnom vremenu; UDP ostaje
nmap. Zatvoreni/filtrirani TCP portovi u masscanu se ne
razlikuju i bilježe se uz napomenu.
