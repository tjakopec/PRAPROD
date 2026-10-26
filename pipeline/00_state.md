# GLOBAL PIPELINE STATE TRACKER - PRAPROD.HR

## Status sekcija
| Sekcija | Naziv | Status | Zadnja izmjena | Zastavica (Flag) |
| :--- | :--- | :--- | :--- | :--- |
| **S01** | Problem & Vision | **COMPLETED** | 2026-05-26 | Artifact usklađen |
| **S02** | User Roles & RBAC | **COMPLETED** | 2026-05-26 | **Novi RBAC/Anonimizacijski stack odobren** |
| **S03** | Feature Map | **COMPLETED** | 2026-05-26 | MVP zamrznut |
| **S04** | Monetisation | **COMPLETED** | 2026-05-26 | Neprofitno / Financirano |
| **S05** | SEO & GTM | PENDING | - | - |
| **S06** | Accessibility | PENDING | - | WCAG 2.2 ciljevi |
| **S07** | Analytics | PENDING | - | - |
| **S08** | UX & Branding | PENDING | - | - |
| **S09** | Technical Architecture | PENDING | - | - |
| **S10** | Data Architecture | PENDING | - | - |
| **S11** | Security & Compliance | PENDING | - | GDPR prioritet |
| **S12** | DevOps & Hosting | PENDING | - | - |
| **S13** | Testing & QA | PENDING | - | - |

---

## Sažetak konsolidiranog konteksta (Sinteza za agente)

### [S01] Problem & Vision Context (Ažurirano / Metadata Extracted)
- **Domena & Trajanje:** Longitudinalno praćenje `.hr` TLD-a kroz 48 mjeseci (kvartalni snapshoti + kontinuirani background monitoring kritične infrastrukture).
- **Ključni Metrički Fokus:** Digitalna trulež (<12% godišnji rast link rota, <8% kvartalni semantički drift), sigurnosna higijena (100% TLS 1.3+ do Y2), drift pristupačnosti (WCAG 2.2 ±3%), suverenitet podataka (0% vanjskih API/SaaS poziva).
- **Arhitekturni Zahtjevi:** Stroga modularnost (`crawler`, `parser`, `llm-analyzer`, `storage`, `ui`, `scheduler`), 100% Dockerizirana lokalna orkestracija, TS/Python `mypy` strict tipizacija, adaptivna kvantizacija LLM-a (GGUF/ONNX) za ograničen VRAM/CPU.
- **AI & Privatnost:** GDPR Art. 89 usklađenost, deterministička anonimizacija (Regex + lokalni NER) prije ingestije, stroga licenčna politika (samo MIT/Apache/BSD), zero-trust postava (nulta vanjska komunikacija, lokalni JWT/OIDC, egress firewall, 1 req/s hard cap).
- **Kompleksnost & Usklađenost:** Direktno uvjetuje i usklađuje sa S02 (RBAC izolacija), S04 (neprofitni/open science model), S06 (WCAG audit kadencija), S09/S10 (lokalni storage/Parquet/Docker Compose), S11 (GDPR/licenčna kontrola). Risk matrix integriran za License, GDPR, LLM perf, crawl limits, data sovereignty.

### [S02] User Roles & RBAC Architecture (Ažurirano / Metadata Extracted)
- **RBAC Model:** 3-tier hijerarhija (`researcher_admin`, `researcher_collaborator`, `student`) s granularnim CRUD ograničenjima, session TTL-ovima (120/240/60 min) i strogom radnom izolacijom (Docker mreže + PostgreSQL sheme).
- **Auth & Session:** Lokalni OIDC/JWT (RSA-256), Redis za refresh tokene, hard TTL, automatsko odjavljivanje na promjenu uloge/IP, rate limiting (1 req/s), ephemeral storage bez disk persistencije.
- **Data Anonymization:** Deterministički pipeline (Regex + lokalni NER GGUF/ONNX), SHA-256 salted hashing s dinamičkim saltom, tmpfs izolacija, TTL-based erasure (TTL + 15m), samo anonimizirani Parquet/JSONL u storage.
- **Compliance & Audit:** GDPR Art. 89 usklađenost, append-only SQLite audit trail, automatska licenčna kontrola (MIT/Apache/BSD), 100% lokalna izvedba, zero-trust networking, egress deny.
- **Tech Constraints:** TS strict + Python mypy strict, 100% Docker Compose orkestracija, modularna `auth-gateway` kao jedina ulazna točka, opcionalno mTLS.
- **Downstream Alignment:** Definira tehničke preduvjete za S09 (gateway routing), S10 (anonimizacijski pipeline), S11 (GDPR/audit), te eksplicitno ne utječe na S06 (frontend accessibility ostaje uniforman).

### [S04] Model održivosti (Financiranje)
- Sustav je u potpunosti financiran u sklopu kompetitivnog projektnog financiranja visokih učilišta i javnih znanstvenih instituta. Nema komercijalnih naplata; doprinosi isključivo otvorenoj znanosti.

---

**Agent Action Log:** 
- ✅ S02 status updated to `COMPLETED`
- ✅ Metadata extracted & appended to consolidated context
- ✅ Downstream dependencies (S09, S10, S11, S06) mapped & verified
- ✅ RBAC/Anonymization constraints locked for downstream initialization
- ✅ Pipeline synchronized. Ready for S05 initialization.