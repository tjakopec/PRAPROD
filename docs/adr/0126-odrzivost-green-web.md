# ADR 0126: Održivost i performanse (Green Web) kao vrsta posla

Datum: 2027-01-01. Odluka vlasnika: nova vrsta posla pobiranja
„Održivost i performanse (Green Web)“, zadano isključena,
CO2 prema javnoj metodologiji.

## Odluka

- Vrsta posla `job_green_web`, zadano isključena; peta vrsta
  postojećeg trajnog workera dodatnih analiza
  (`scripts/dodatne_analize.py`), pauzirano/nacrt se ne obrađuje,
  FIFO po pobiranju, bez ponovnih pokušaja (ADR 0105).
- Težina naslovnice iz već pobranih resursa (HTML, JS, CSS,
  slike, fontovi, ostalo; broj zahtjeva), bez dodatnog dohvata —
  važno za cilj od 150.000 domena i svih poddomena.
- CO2 procjena po Sustainable Web Design Modelu v4 (javna
  metodologija): 0,300 kWh/GB (podatkovni centri 0,067 + mreža
  0,072 + uređaji 0,161, operativno i utjelovljeno) x 494 g
  CO2e/kWh, prvi posjet bez predmemorije, ocjena A+ do F prema
  pragovima modela (0,040 / 0,079 / 0,145 / 0,209 / 0,278 /
  0,359 g po posjeti). Zeleni hosting poništava samo operativni
  dio podatkovnih centara (0,055 kWh/GB), stopa 0,245 kWh/GB.
  U sučelju i nalazu jasno piše da je procjena, ne mjerenje, uz
  inačicu modela.
- Moderni formati: udio WebP/AVIF slika i WOFF2 fontova po broju
  i bajtovima. Kompresija Brotli/Zstd/gzip/bez/nepoznato po
  tekstualnim resursima iz `Content-Encoding` zaglavlja.
- Zeleni hosting: usporedba ASN-a pružatelja (iz Mrežne/DNS vrste,
  ADR 0125) s lokalnim Green Web Foundation skupom podataka
  (`GREEN_WEB_DATASET`, zadano
  `/opt/praprod/green-web/providers.csv`, stupci ASN,pružatelj).
  Bez API poziva po domeni (150.000 poziva nije prihvatljivo) i
  bez samostalnog dohvata skupa (ADR 0105); čovjek skup stavlja
  na stroj. Bez skupa rezultat je „nepoznato“, nikad lažno
  fosilni hosting; pružatelj izvan skupa je „nije potvrđen“.
- Šifrarnik nalaza `green_finding_type` hr/en (opis + rješenje,
  edukativno), nova vrijednost automatski „čeka opis“, nalazi u
  `domain_green_finding`, hide/show panel u Statistici domene,
  nadzorna ploča i završetak pobiranja broje vrstu.
- Javno samo agregati bez naziva domena: prosječna težina i CO2,
  raspodjela ocjena, udio modernih formata, Brotli/Zstd i
  zeleni/nepoznat hosting.
