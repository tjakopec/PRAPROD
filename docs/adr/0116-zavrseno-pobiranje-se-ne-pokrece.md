# ADR 0116 — Završeno pobiranje ne može se više pokrenuti

Datum: 2027-01-01. Odluka vlasnika.

## Kontekst

Završeno pobiranje je zapis stanja .hr domene u tom trenutku.
Ponovno pokretanje istog pobiranja pomiješalo bi podatke dvaju
razdoblja i onemogućilo praćenje promjena između pobiranja.

## Odluka

- Jednom završeno (`done`) pobiranje ne može se više pokrenuti
  niti mu se status može mijenjati. Backend
  (`api/upravljanje.py:set_wave_status`) odbija svaki prijelaz
  iz `done`, ne samo onemogućen gumb u sučelju.
- U sučelju je na završenom pobiranju gumb „Pokreni“ vidljiv ali
  onemogućen, s objašnjenjem hr/en da se napravi **Novi nacrt**
  (ADR 0106, kopija postavki i domena) i pokrene njega.
- Promjene će se kasnije pratiti između dvaju pobiranja
  (završenog i novog), ne unutar istog.
- Završeno pobiranje i dalje smije dovršiti obradu već
  prikupljenih podataka (workeri), to nije ponovno pokretanje.
