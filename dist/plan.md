# EXECUTABLE DEVELOPMENT PLAN - PRAPROD.HR

## Phase 1: Environment, Base Core & Scraping Engine (RP1)
- [ ] TASK-001: Konfiguracija Docker Compose okruženja (PostgreSQL + Python Runtime + Local Ollama + Open-WebUI).
- [ ] TASK-002: Izrada baze podataka, postavljanje migracija za vremenske serije i indeksiranje vremenskih oznaka prema specifikaciji S10.
- [ ] TASK-003: Implementacija etičkog crawlera s podrškom za `robots.txt` restrikcije, `User-Agent` identifikaciju i `gowitness` screenshot modul.
- [ ] TASK-004: Implementacija cron/task-scheduler modula za godišnje automatizirano pobiranje unutar fiksno definiranog vremenskog prozora.

## Phase 2: Technical & SEO Extraction Pipelines (RP2 & RP3)
- [ ] TASK-005: Integracija validatora za W3C ispravnost koda i ekstrakcija Core Web Vitals metričkih pokazatelja (LCP, CLS, FCP).
- [ ] TASK-006: Razvoj SEO parsera (<meta> oznake, struktura naslova, canonical provjere) i provjera pristupačnosti (WCAG 2.1/2.2 smjernice).
- [ ] TASK-007: Izrada modula za vizualno-sadržajnu analizu elemenata grafičkog oblikovanja (tipografija, kompozicija, gestalt).

## Phase 3: Compliance, Security & AI Analytics (RP4)
- [ ] TASK-008: Implementacija modula za automatsku anonimizaciju i pseudonimizaciju teksta radi usklađenosti s GDPR-om.
- [ ] TASK-009: Implementacija pasivnog sigurnosnog skenera (provjera SSL/TLS verzija, HSTS, CSP i sigurnosnih HTTP zaglavlja).
- [ ] TASK-010: Razvoj Link-Rot i Content-Drift analizatora za praćenje "digitalne truleži" kroz vremensku distancu.
- [ ] TASK-011: Postavljanje RAG (Retrieval-Augmented Generation) cjevovoda nad bazom za potrebe pilot istraživanja kulturne baštine i otvorenog obrazovanja kroz lokalni Qwen/Llama model.