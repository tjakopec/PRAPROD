# PLANNER: ATOMIC ENGINEERING TASK LIST - PRAPROD.HR

## Faza 1: Inicijalizacija i Okruženje (Epic: Infra Setup)
- [ ] **TASK-001:** Inicijalizirati projektni repozitorij, postaviti `.gitignore` i Docker konfiguraciju za lokalni Ollama + open-webui + PostgreSQL vremensku bazu podataka.
  - *Zavisnosti:* Nema
  - *Očekivani izlaz:* Funkcionalno izolirano lokalno razvojno i analitičko okruženje.
- [ ] **TASK-002:** Postavljanje relacijske baze podataka i izvršavanje inicijalnih migracija za entitete `Domena`, `Pobiranje_Log` i `Tehnicki_Metrici`.
  - *Zavisnosti:* TASK-001

## Faza 2: Razvoj Core Scrapera i Animizatora (Epic: Crawler & Privacy)
- [ ] **TASK-003:** Razviti modul za dohvat CARNET-ovog popisa domena i implementirati etičko parsiranje `robots.txt` pravila s ugrađenim *rate-limitingom*.
  - *Zavisnosti:* TASK-002
- [ ] **TASK-004:** Implementacija Pydantic middleware sloja za automatsku detekciju i anonimizaciju e-mail adresa, imena i OIB-a iz dohvaćenog tekstualnog korpusa stranica prije pohrane.
  - *Zavisnosti:* TASK-003

## Faza 3: Ekstrakcija Metrika i Analitički Moduli (Epic: Analytics & LLM)
- [ ] **TASK-005:** Integracija `gowitness` alata za automatizirano generiranje vizualnih snimaka početnih mrežnih mjesta te integracija provjera za Core Web Vitals.
  - *Zavisnosti:* TASK-004
- [ ] **TASK-006:** Postavljanje RAG cjevovoda koji povezuje strukturirane podatke iz baze s lokalnim Qwen modelom za potrebe naprednih sadržajnih analiza u sklopu završnih i diplomskih radova.
  - *Zavisnosti:* TASK-005