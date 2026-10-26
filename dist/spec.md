# PRODUCT ENGINEERING SPECIFICATION (FROZEN) - PRAPROD.HR

## 1. System Overview & Tech Stack
Sustav za četverogodišnje kontinuirano longitudinalno praćenje i analizu mrežnog prostora nacionalne `.hr` domene.
- **Infrastruktura za pobiranje:** Kontejnerizirani Python crawler/scraper, pokretan lokalno ili kroz SRCE Napredno računanje.
- **Pohrana podataka:** Relacijski sustav (PostgreSQL) optimiziran za vremenske serije (Time-Series) s ugrađenim indeksiranjem vremenskih oznaka.
- **AI Infrastruktura:** Lokalna instanca Ollama (Qwen/Llama modeli) s Open-WebUI sučeljem za offline analizu teksta bez odljeva podataka na vanjske cloud servise.
- **Alati za ekstrakciju i snimanje:** `gowitness` (vizualni snimci), W3C/WCAG validator CLI alati, `robots-txt` parseri.

## 2. Architecture & Data Schema
Sustav je strogo izoliran u 4 radna paketa (RP1 - RP4) koji se izvršavaju kroz 13 sekvencijalnih faza (`S01` do `S13`).
- **Pravilo izolacije faza:** Svaka sekcija nasljeđuje globalno stanje (`00_state.md`), ali ne smije prepisivati ili kontaminirati podatke drugih aktivnih faza.
- **Glavni entiteti baze podataka:**
  - `Domena` (ID, naziv, carnet_status, datum_registracije)
  - `Pobiranje_Log` (ID, domena_id, timestamp, http_status, user_agent, robots_status)
  - `Tehnicki_Metrici` (ID, pobiranje_log_id, lcp, cls, tbt, fcp, w3c_valid, pwa_ready)
  - `SEO_Sadrzaj` (ID, pobiranje_log_id, meta_viewport, title, description, h_headers, open_data_valid)
  - `Digitalni_Kontinitet` (ID, pobiranje_log_id, ssl_valid, tls_version, security_headers, link_rot_ratio, link_rot_log, tech_obsolescence_flags)
  - `Kulturna_Bastina_Pilot` (ID, pobiranje_log_id, open_edu_category, culture_tech_type, content_quality_score, copyright_status)

## 3. Strict Compliance & Security Requirements
- **Etičko pobiranje:** Obavezno i strogo poštivanje `robots.txt`, implementiran *rate limiting* i konzervativni *delay* mehanizmi. Transparentni `User-Agent: praprod.hr/v1.0 (kontakt: info@praprod.hr)`.
- **GDPR & Privatnost:** Obavezna automatska anonimizacija i pseudonimizacija osobnih podataka (OIB, e-mailovi, imena) unutar prikupljenog teksta prije upisa u bazu ili slanja lokalnom LLM-u.
- **Tipizacija:** Python kod mora imati `100%` pokrivenost tipovima kroz `mypy` i `pydantic` validacijske sheme.