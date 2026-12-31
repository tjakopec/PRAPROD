# ADR — odluke (Architecture Decision Records)

Kratke odluke vlasnika i razlozi. Nova odluka = nova datoteka, stara se
ne prepisuje (status: prihvaćena / zamijenjena ADR-om N).
- 0001 Shema baze: vlasnikov database.sql izvor istine, migracije
- 0002 Razina pobiranja i dokumenti izuzeti od razine
- 0003 Sirovi HTML i datoteke uvijek na disk (content-addressed)
- 0004 Dnevni puls početnih stranica ostaje (praprod_snapshot arhiva)
- 0005 Kategorije domena: šifrarnik u bazi
- 0006 Upravljački sustav i red poslova sa statusima/pauzom
- 0007 Ekran Poslužitelj: mjerenja ffosaija u bazi
- 0008 i18n hr/en od početka, prekidač jezika
- 0009 EU vidljivost i Knjiga grafičkih standarda
- 0010 W3C valjanost lokalnim validatorom, svaka greška u bazi
- 0011 Postkvantna spremnost servera domena (MLKEM proba)
- 0043 Veličina kao metapodatak i brisanje datoteka nakon obrade
- 0049 Postkvantna spremnost kao vrsta posla pobiranja; checkbox u redu labele
- 0053 Ukupno trajanje na panelu pobiranja
- 0054 Koliko pobiranje u tijeku do sada radi na panelu
- 0057 HTTP telemetrija: www host, SSL pričuva, ponovna provjera
- 0060 Karta poslužitelja na panelu pobiranja (show/hide, skrivena)
- 0061 Karta poslužitelja u novom programu na širokom zaslonu
- 0062 Karta poslužitelja: Leaflet iz lokalnih asseta
- 0063 Upravljač opterećenja (autoscaler, cilj ~80 % CPU)
- 0064 Poslužitelj: gumb „Izmjeri sada“
- 0065 Alias se ne pobire dvaput u istom pobiranju (spajanje poslova, normalizacija bez www)
- 0066 Karta poslužitelja: popis domena lokacije i modal „Vidi sve“
- 0067 Geolokacija IP-a: IP2Location LITE DB11 primarni izvor, DB-IP pričuva
- 0068 Karta poslužitelja: „Vidi sve“ otvara modal (modal prije skripti, lijeno traženje)
- 0068 Javni dio: novi UI/UX, metodologija iz odabranog pobiranja
- 0069 GPU mjerenje: NVML pričuva bez restarta stroja
- 0070 Cloud sustavi: šifrarnik, oznaka na domeni, izuzimanje s karte poslužitelja
- 0071 LDAP prijava suradnika preko ldap.ffos.hr (LDAPS, mapiranje na suradnike, kod rezerva)
- 0072 Red poslova FIFO: novo pobiranje na kraj, najstarije prvo
- 0073 Nadzor i samostalni oporavak kad sustav zapne (heartbeat napretka, vraćanje u red, restart palih servisa)
- 0074 Ikona oka za prikaz lozinke na LDAP prijavi
- 0075 Nadzorna ploča prikazuje sva aktivna pobiranja zajedno (izuzetak od globalnog odabira)
- 0076 OCR greške: LibreOffice profil po konverziji, trajno nedostupno, SVG tekst
- 0077 LDAP prijava: ldap.ffos.hr nema LDAPS ni StartTLS, pričuva običan LDAP 389
- 0078 Tehnologije: šifrarnik, vezna tablica s dokazom, otisci webappanalyzer, samo naslovnica
