## S01: Problem & Vision Architecture

### 1.1 Domain Definition & Scope
- **Primary Objective:** Longitudinal analysis of the `.hr` top-level domain across a 48-month horizon.
- **Core Investigation Vectors:** Digital decay (link rot, content drift), security hygiene (TLS versioning, cryptographic algorithm obsolescence), accessibility drift (WCAG 2.2 compliance degradation), and data sovereignty (local vs. external dependency mapping).
- **Temporal Scope:** Quarterly snapshot cycles with continuous background monitoring for critical infrastructure shifts.
- **Geographic/Network Scope:** `.hr` TLD exclusively. All crawling, parsing, and analysis must respect Croatian network topology and national data residency expectations.

### 1.2 Core Metrics & KPIs
| Metric Category | Measurement Standard | Target Threshold |
| :--- | :--- | :--- |
| **Link Rot Rate** | HTTP 4xx/5xx + DNS NXDOMAIN frequency per domain cohort | < 12% annual increase |
| **Content Drift** | Semantic divergence delta (local LLM embedding comparison) | < 8% quarterly drift |
| **Security Hygiene** | TLS 1.3 coverage, cipher suite strength, HSTS enforcement | 100% TLS 1.3+ by Y2 |
| **Accessibility Drift** | WCAG 2.2 AA compliance score (automated + manual audit) | Maintain baseline ± 3% |
| **Data Sovereignty** | % of external API/SaaS calls per crawl cycle | 0% (Zero-trust local stack) |

### 1.3 Architectural Constraints & Standards
- **Modularity:** Strict separation of concerns enforced at container and network levels. Components: `crawler`, `parser`, `llm-analyzer`, `storage`, `ui`, `scheduler`. Zero cross-component direct dependencies; communication via message queues or mounted volumes only.
- **Local Feasibility:** 100% Dockerized orchestration. All inference, parsing, and storage must operate offline or on isolated local networks. No cloud-native PaaS dependencies.
- **Typing & Code Quality:** TypeScript (strict mode) for frontend/gateway layers. Python with `mypy` strict mode for crawler/parser/llm-analyzer. Zero `any` types allowed. Static analysis via `eslint`/`pylint` pre-commit hooks.
- **Resource Constraints:** Local LLM inference bounded by available VRAM/CPU. Adaptive batch sizing and dynamic model quantization (GGUF/ONNX) required to maintain 1 req/s crawl rate without OOM.

### 1.4 Privacy, Security & Compliance Baseline
- **GDPR Alignment:** Processing governed by Art. 89 (Research/Archiving exemption). Raw data is ephemeral; only anonymized/aggregated metrics persist. Deterministic anonymization pipeline (Regex + local NER) runs pre-ingestion.
- **License Compliance:** Mandatory dependency scanning (FOSSA/SCA). Only MIT, Apache 2.0, and BSD-3-Clause licenses permitted. Proprietary, GPL, or SSPL libraries trigger immediate replacement.
- **Crawl Ethics:** Strict adherence to `robots.txt`. Rate limiting capped at 1 request/second per domain. User-Agent string must explicitly identify research purpose and contact vector.
- **Zero-Trust Posture:** No external telemetry, crash reporting, or analytics. Local JWT/OIDC for UI access. Network policies enforce egress blocking except for DNS resolution.

### 1.5 Downstream Alignment & Dependencies
- **S02 (RBAC):** Vision mandates 3-tier researcher access model. S01 defines the data isolation boundaries that S02 enforces.
- **S04 (Monetisation):** Non-profit/open science mandate aligns with zero-commercials, grant-funded operational model. No paywalls or tracking pixels permitted.
- **S06 (Accessibility):** WCAG 2.2 drift tracking requires baseline UI accessibility compliance (contrast, keyboard nav, ARIA). S01 defines the audit cadence.
- **S09 (Tech Arch) & S10 (Data Arch):** Vision dictates local-first storage (SQLite/Parquet), Docker Compose orchestration, and strict component boundaries.
- **S11 (Security & Compliance):** GDPR sovereignty and license scanning are foundational to S01's risk posture. S11 operationalizes these controls.

### 1.6 Risk & Mitigation Matrix
| Risk Vector | Probability | Impact | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **License Non-Compliance** | Medium | Critical | Automated SCA in CI/CD. Fallback to approved alternatives. |
| **GDPR Violation** | Low | Critical | Pre-ingestion anonymization. TTL-based ephemeral storage. Audit trail immutability. |
| **Local LLM Performance** | High | Medium | Dynamic quantization. Batch processing. Hardware profiling per cycle. |
| **Crawl Rate Limiting** | High | Low | Exponential backoff. Domain prioritization queue. 1 req/s hard cap. |
| **Data Sovereignty Breach** | Low | Critical | Egress firewall rules. Local DNS only. Zero external API calls. |

### 1.7 Validation Checklist
- [ ] Domain scope strictly limited to `.hr` TLD
- [ ] 48-month longitudinal cadence defined
- [ ] All metrics mapped to measurable, automatable standards
- [ ] 100% Dockerized, local-first architecture confirmed
- [ ] Strict typing enforced (TS/Python `mypy` strict)
- [ ] GDPR Art. 89 alignment documented
- [ ] License policy restricted to MIT/Apache/BSD
- [ ] Zero external communication policy enforced
- [ ] Downstream S02/S04/S06/S09/S10/S11 dependencies explicitly linked
- [ ] Risk matrix covers all critical vectors with actionable mitigations

**Status:** `READY FOR IMPLEMENTATION`
**Next Pipeline Stage:** `S02_User_Roles_RBAC` (Already completed; context aligned)
**Agent Flag:** `Artifact usklađen`