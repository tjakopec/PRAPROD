# ADR 0096 — PRAPROD domena: ograda ukupne ocjene za postkvantnu nespremnost

Datum: 2026-12-31. Odluka vlasnika (Tomislav Jakopec), nakon provjere
konkretnog slučaja u pobiranju Top 100.

## Problem

Ponderirani prosjek kriterija (ADR 0094) dopuštao je da domena koja
nije postkvantno spremna bude na postolju nagrade: 2025radovi.cuc.carnet.hr
bila je 3. u Top 100 s ukupno 87,30, iako stranica Postkvantna
spremnost za nju kaže „Nije spremna" (TLS 1.3, AES-256, bez ijedne
postkvantne grupe, certifikat RSA 2048). TLS/postkvantni kriterij
(težina 20) vrijedio je 45/100, pa je nedostatak ML-KEM razmjene
koštao samo 10 ukupnih bodova, a ostali kriteriji bili su gotovo
savršeni. Sama veća težina kriterija to načelno ne rješava: prosjek
uvijek dopušta nadoknadu kritične slabe točke ostalim kriterijima.

## Odluka

- **Razmjena ključa nosi TLS kriterij**: standardna hibridna
  X25519MLKEM768 grupa 60 bodova kriterija (bilo 50), zastarjela
  draft grupa 30 (bilo 25), TLS verzija 15, cipher 10, certifikat
  15. Bez ML-KEM-a kriterij vrijedi najviše 35 (bilo 45).
- **Ograda ukupne ocjene**: bez standardne ML-KEM razmjene ili s
  drugom kritičnom TLS slabom točkom (slab cipher, TLS stariji od
  1.2, DSA/SHA-1/MD5 certifikat, RSA ključ ispod 2048 bitova,
  istekao certifikat) ukupna ocjena najviše je **80**. Samo
  zastarjela draft grupa bez ostalih kritičnih nalaza: najviše
  **85**. Ograda vrijedi dok je kriterij tls_postkvantna aktivan;
  deaktivira li ga voditelj, ograde nema.
- **Oznaka u tablici**: uz domenu piše postkvantno spremna /
  djelomično (draft) / nije postkvantno spremna, a uz ukupnu
  ocjenu ograda i ocjena bez ograde, hr/en. Metodologija na
  ekranu objašnjava ogradu.

## Posljedice

- U Top 100 domena iz primjera pada s 87,30 na 80,00 i izlazi iz
  prvih 10; prvih 10 ostaju postkvantno spremne domene.
- Nagrada time potiče postkvantnu spremnost .hr domene: bez
  ML-KEM razmjene domena ne može na postolje, koliko god ostali
  kriteriji bili dobri.
- Regresijski test s točnim brojkama domene iz primjera čuva
  ponašanje.
