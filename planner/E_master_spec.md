# PLANNER: MASTER ENGINEERING SPECIFICATION

> **Verzija:** 1.0.0 (PRAPROD.HR FROZEN SPEC)
> **Status:** READY FOR LOCAL EXECUTION

## 1. Sažetak sustava (Executive Technical Summary)
Sustav se sastoji od modularnog Python cjevovoda koji jednom godišnje u fiksno definiranom razdoblju obavlja prikupljanje strukture i sadržaja `.hr` domenskog prostora. Svi podaci se drže unutar lokalnog okruženja, a napredne tekstualne i sadržajne analize (prepoznavanje autorskih prava, citiranje izvora kod kulturne baštine, identifikacija otvorenih obrazovnih sadržaja) vrše se lokalno.

## 2. Detaljna specifikacija komponenti
### 2.1. Scraper Modul (Etički sakupljač)
- Provjerava lokalni cache `robots.txt` za svaku pojedinu domenu.
- Identificira se kao `praprod.hr` istraživački alat.
- Sprema sirovi HTML, filtrirani tekstualni sadržaj i vizualni snimak zaslona.

### 2.2. GDPR Anonymization Engine
- Koristi regularne izraze i lagane lokalne NLP filtere za prepoznavanje osjetljivih osobnih entiteta.
- Obavlja zamjenu podataka (pseudonimizaciju) prije slanja podataka u bazu za analizu vremenskih serija.

### 2.3. AI Analitičko Sučelje
- Kroz `open-webui` osigurava znanstvenicima i studentima postavljanje upita nad korpusom tekstova kroz domenske "system prompte" (SEO ekspert, WCAG evaluator, povjesničar umjetnosti za vizualnu analizu kompozicije).