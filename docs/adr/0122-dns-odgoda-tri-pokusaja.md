# ADR 0122 — Prolazni DNS pad: odgoda domene, 3 pokušaja u 15 minuta

Datum: 2027-01-01. Odluka vlasnika nakon pobiranja „Top 1M sve
vrste poslova 3 razine“: fakultetski DNS u prvih šest minuta
odbijao je upite, samo 111 naslovnica prošlo je s HTTP 200,
1013 palo je na „Temporary failure in name resolution“, pa se
poddomene velikih domena nisu otkrile (71 umjesto 677 u
prethodnom pobiranju istog skupa). Vlasnik je prihvatio
prijedlog odgode bez beskrajnog čekanja.

## Odluka

- Prolazni pad DNS razrješenja (EAI_AGAIN / Temporary failure,
  SERVFAIL, odbijen DNS upit) ne završava stranicu ni domenu.
  Stranica ostaje nepobrana, domena se vraća u `queued` na
  **kraj reda** (`queue_order` iz sekvence, migracija 037) i
  ne uzima se prije `dns_next_attempt_at`. Ostale domene rade
  dalje; odgođena domena nikoga ne blokira.
- Najviše **3 pokušaja ukupno unutar 15 minuta** od prvog
  pada: drugi ciljano nakon 5, treći nakon 10, najkasnije na
  roku od 15 minuta. Nakon trećeg pada, ili pada nakon roka,
  domena je `failed`, stranica 999, razlog u bazi — bez daljnjeg
  ponavljanja. Pauza/nacrt pobiranja poštuje se kao i inače;
  pauza/otkazivanje posla i nadzor zaglavljenih imaju prednost
  pred odgodom.
- Ovo je jedina iznimka od ADR 0105 (bez ponovnih pokušaja) i
  vrijedi samo za prolazni DNS pad pobiranja domena. Trajno
  nepostojeća domena (NXDOMAIN), odbijena veza, timeout, SSL,
  HTTP status i sve ostale vrste poslova i dalje završavaju
  bez ponavljanja; nova provjera ide s novim pobiranjem.
- Broj pokušaja, prvi pad, sljedeći pokušaj i zadnja greška
  (`dns_attempts`, `dns_first_failed_at`,
  `dns_next_attempt_at`, `dns_last_error`) vidljivi su u
  Statistici domene, redu poslova i nadzornoj ploči, hr/en.
  Ručno ponovno pokretanje završne greške čovjekova je odluka
  i resetira DNS brojač.
- Javni DNS fallback (ADR 0118) ostaje prva obrana; odgoda je
  druga, za pad resolvera koji se ipak dogodi.

## Posljedice

- Pobiranje s prolaznim DNS padom traje najviše oko 15 minuta
  dulje zbog odgođenih domena, ali ne gubi naslovnice ni
  poddomene. U velikom redu pokušaj može krenuti kasnije od
  ciljanog vremena (kraj reda), no rok od 15 minuta i strop
  od 3 pokušaja i dalje završavaju domenu.
- Migracija 037 aditivna je (stupci, sekvenca, indeks);
  postojeći red zadržava poredak po id-u.
