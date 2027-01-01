# ADR 0112 — Sigurnost preglednika kao vrsta posla

Datum: 2027-01-01. Odluka vlasnika (rasprava i potvrda
„Odobravam unatoč upozorenju“).

## Kontekst

Vlasnik je ovakav sustav dvaput radio ručno: stranice su se
učitavale u Chromeu (Selenium) i Chrome bi crvenom obavijesti
javio da je stranica potencijalno opasna jer sadrži virus. Na
više od 100.000 domena tako se našlo 3–4 domene s virusom —
igla u plastu sijena. Isti mehanizam ulazi u PRAPROD, ali
sustav sam prepoznaje nalaz i označava ga u bazi.

## Odluka

- **Sigurnost preglednika** nova je vrsta posla na pobiranju,
  zadano isključena, uključivo/isključivo u postavkama
  pobiranja, s opsegom kao W3C: naslovnice / sve stranice.
  Virus ne mora biti na početnoj stranici.
- Stranica se otvara pravim preglednikom (Chrome kad je
  instaliran, inače Chromium iz Playwright instalacije) i
  prepoznaje se crvena Safe Browsing obavijest o opasnoj
  stranici (hr/en tekstovi obavijesti). Uz to, kad je u
  okruženju ključ `SAFE_BROWSING_API_KEY`, provjerava se i
  Safe Browsing Lookup API. Bez ključa i bez Chromea
  Chromium obavijest možda ne prikaže — to je ograničenje
  metode i zapisuje se uz nalaz (metoda provjere).
- Nalaz se označava na stranici (`page_browser_security`),
  a domena dobiva flag `browser_security_flag` za brzu
  statistiku.
- Šifrarnik vrsta nalaza/virusa
  (`browser_security_finding_type`) hr/en; nova vrijednost
  automatski „čeka opis“.
- Snimka dokaza čuva se samo za stranice s nalazom
  (`/opt/praprod/snimke/sigurnost-preglednika/`), uz hash.
- Nalaz potvrđuje voditelj u Statistici domene prije javnog
  objavljivanja. Javno samo naziv virusa/kategorija i
  agregati potvrđenih nalaza, bez naziva domene.
- Bez ponovnih provjera izvan pobiranja i bez ponovnih
  pokušaja (ADR 0105): greška se zapisuje i ide se dalje,
  novo pobiranje donosi novu provjeru. Pauza pobiranja
  vrijedi, FIFO po pobiranju, nadzorna ploča i automatski
  završetak broje vrstu.
- Sadržaj se ne preuzima i ne izvršava izvan preglednika;
  preuzimanja u pregledniku se odbijaju. Robots.txt i
  razmak po hostu vrijede kao kod pobiranja (stranice su
  već pobrane po tim pravilima; provjera otvara samo
  pobrane stranice s `robots_allowed`).

## Posljedice

Migracija 034, worker `scripts/sigurnost_preglednika.py`,
servis `praprod-sigurnost-preglednika`, ops skripta za
Chrome (`ops/instaliraj-chrome.sh`). Za punu osjetljivost
kao nekadašnji ručni Chrome treba instaliran Google Chrome
(Safe Browsing) ili Safe Browsing API ključ u
`/etc/praprod/praprod.env`.
