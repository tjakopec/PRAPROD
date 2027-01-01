# ADR 0123 — UDP skeniranje portova: stopa kao pod, strop 15 minuta

Datum: 2027-01-01. Odluka vlasnika potvrđena unatoč upozorenju
nakon pobiranja „Top 1M sve vrste poslova 3 razine“: skeniranje
portova visjelo je — svih 16 paralelnih mjesta držali su UDP
nmapovi, najstariji 2 h 23 min, završeno samo 21 domena, u redu
967 različitih IP adresa. TCP (masscan) završavao je u minutama.

## Uzrok

`--max-rate 200` je strop, ne pod. Kod UDP skeniranja
filtriranog hosta nema odgovora ni ICMP unreachable poruka (ili
ih host ograničava), pa nmapova kontrola zagušenja spušta
stvarnu stopu daleko ispod 200 paketa/s i čeka RTT rokove uz
`--max-retries 1`. Mjerenje na crnoj rupi: 2.000 UDP portova
prijašnjim postavkama nije završilo ni za 180 s (teoretski
20 s), što za punih 65.535 daje sate po hostu. Strop po
protokolu bio je 6 sati, a nadzor zaglavljenih poslova (20 min)
skeniranje portova ne pokriva, pa su mjesta ostajala blokirana.
Prinos UDP-a malen je: kod završenih hostova 99,7 % UDP portova
je `open|filtered`, ukupno 3 otvorena UDP porta — svojstvo UDP
skeniranja bez odgovora, ne greška.

## Odluka

- Polite stopa ostaje 200 paketa/s po hostu, ali i kao pod i
  kao strop: `--min-rate 200 --max-rate 200`.
- UDP: `--max-retries 0`, RTT rokovi `--initial-rtt-timeout
  500ms` i `--max-rtt-timeout 1000ms`. Izmjereno: 2.000 portova
  za 10,3 s, 10.000 za 50,3 s, dakle puni opseg najviše oko
  5,5 min po hostu i na filtriranom hostu; uz 16 paralelno red
  od 967 IP adresa završava za oko 5,5 sati umjesto dana.
- TCP nmap rezerva (kad nema masscana) isti min-rate i RTT
  rokovi, `--max-retries 1` ostaje.
- Strop po protokolu 6 h → 15 min (`TIMEOUT_S` zadano 900 s):
  zaglavljen scan postaje završna greška s razlogom i oslobađa
  mjesto (ADR 0105), bez ponovnog pokušaja.
- Cijena UDP-a bez ponovnog pokušaja: izgubljen paket može
  sakriti otvoren UDP port, odnosno zatvoren prikazati kao
  `open|filtered` — što je ionako 99,7 % ishoda. S jednim
  ponovnim pokušajem bilo bi oko 11 min po hostu i oko 11 sati
  za red; vlasnik je odabrao bržu varijantu.

## Posljedice

- Restart workera `praprod-skeniranje-portova` prekida 16
  scanova u tijeku; kreću ispočetka (TCP masscan + UDP, oko
  11 min) umjesto da vise satima. Završeni zapisi ostaju.
- Za kompletnu .hr domenu (cca 150.000 domena) skeniranje
  portova i dalje je vrsta za odabrane uzorke: 16 paralelno po
  oko 5,5 min daje oko 175 IP adresa na sat.
