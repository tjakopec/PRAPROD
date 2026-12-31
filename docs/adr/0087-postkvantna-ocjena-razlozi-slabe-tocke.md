# ADR 0087 — Postkvantna spremnost: ocjena, razlozi i slabe točke

Datum: 2026-12-31. Vlasnikova odluka: sustav mora na hrvatskom
detaljno objasniti zašto je domena spremna ili nije spremna za
postkvantnu kriptografiju i što treba napraviti, da PRAPROD pomogne
.hr domeni identificiranjem slabih točaka. Povod: zajednička izjava
američkih agencija (ODNI, ONCD, NSA, CISA, NIST, prosinac 2026.) o
ubrzanju migracije — najhitnije ukloniti DSA, zastarjele DH grupe i
pairing ECC, brzo prijeći i s krivulja manjih od P-384/P-521.

## Odluka

- Novi modul `tvrdnje/postkvantna_procjena.py`: čista funkcija nad
  zadnjim mjerenjem `domain_pq_tls` (ADR 0049/0052), bez mreže i
  bez nove tablice. Ocjena: spremna / djelomično spremna / nije
  spremna / nepoznato.
- Nalazi po razinama kritično / upozorenje / dobro, svaki s
  naslovom, objašnjenjem zašto je to slaba točka (harvest-now-
  decrypt-later za razmjenu ključa, krivotvorenje potpisa za
  certifikat), konkretnim korakom što napraviti i izvorom
  (NSA/USG izjava, NIST FIPS 203/204/205 i IR 8547, ENISA/ECCG),
  na hrvatskom i engleskom.
- Pokriveno: standardna hibridna grupa X25519MLKEM768 vs zastarjeli
  Kyber draft vs bez postkvantne razmjene, TLS verzija, simetrični
  cipher (AES-256/ChaCha20, AES-128, slabi cipheri), potpis
  certifikata (ML-DSA/SLH-DSA, klasični, SHA-1/MD5, DSA), veličina
  ključa (RSA < 2048, krivulja < P-384), istek certifikata, SAN
  pokrivenost hosta, cloud rub vs izvorni poslužitelj, greška i
  nedostatak mjerenja.
- Prikaz: statistika domene (Podaci u bazi) ispod postkvantnih
  polja — ocjena + nalazi jedan ispod drugoga hr/en. Stranica
  Postkvantna spremnost: ocjena po domeni + agregat ocjena i
  najčešćih slabih točaka. Javni dio: samo agregati ocjena i
  slabih točaka, bez imena domena.
- Mjerenje se ne mijenja; dogovorena klasična grupa i
  SecP384r1MLKEM1024 ostaju moguće proširenje mjerenja.
