# S02: User Roles & RBAC Architecture

## 2.1 Role Hierarchy & Access Matrix
| Role | Scope | CRUD Permissions | Session TTL | Workspace Isolation |
| :--- | :--- | :--- | :--- | :--- |
| `researcher_admin` | Global / System | Full CRUD on datasets, pipeline config, RBAC, audit logs, scheduler | 120 min | Shared admin namespace + dedicated `admin` PostgreSQL schema |
| `researcher_collaborator` | Assigned Datasets | Read/Write on mapped datasets, analysis execution, anonymized export | 240 min | Isolated Docker network namespace + `collab_<id>` schema |
| `student` | Curated Datasets | Read-only, sandboxed analysis execution, no raw export | 60 min | Read-only Docker network namespace + `student_<id>` schema |

- **Enforcement Layer:** API Gateway middleware intercepts all inbound requests. RBAC claims are validated against a local policy engine before routing to `crawler`, `parser`, `llm-analyzer`, or `storage`.
- **Granularity:** Row-level security (RLS) enforced at the PostgreSQL layer. Dataset metadata tags (`public`, `restricted`, `ephemeral`) dictate access boundaries.

## 2.2 Authentication & Session Management
- **Provider:** Local OIDC/JWT stack (e.g., minimal Keycloak or custom `node-oauth2-server`/`python-jose`) deployed via Docker Compose. Zero external auth/SaaS dependencies.
- **Token Structure:** JWT contains `sub`, `role`, `workspace_id`, `exp`, `iat`. Claims are cryptographically signed with a locally managed RSA-256 key pair.
- **Session Lifecycle:** 
  - Hard TTL enforcement via `redis` (local) for refresh token revocation.
  - Automatic logout on role change or IP mismatch.
  - Rate limiting: 1 req/s hard cap per endpoint to mitigate credential stuffing and brute-force attacks.
- **Session Storage:** Ephemeral `redis` container with `maxmemory-policy allkeys-lru`. No disk persistence.

## 2.3 Data Anonymization & Isolation Pipeline
- **Pre-Ingestion Processing:** 
  - Regex-based PII pattern matching → Local NER model (GGUF/ONNX quantized, <2GB VRAM) → SHA-256 salted hashing.
  - Salt is dynamically generated per session and rotated on TTL expiry.
- **Raw Data Handling:** 
  - Ingested data flows through `tmpfs` volumes only. Zero disk persistence.
  - TTL-based erasure: Raw data auto-deleted after session TTL + 15m grace period.
- **Workspace Isolation:** 
  - Per-user Docker network namespaces prevent lateral movement.
  - Storage layer receives only anonymized Parquet/JSONL artifacts. Raw payloads never touch persistent volumes.

## 2.4 Compliance & Audit Trail
- **GDPR Alignment:** Baseline compliance with Art. 89 (Research Exemption). Data minimization and purpose limitation enforced at ingestion.
- **Audit Mechanism:** Append-only SQLite database (`audit.db`) logs:
  - Role assignments/revocations
  - Data access events (dataset_id, user_id, timestamp, action)
  - Anonymization pipeline triggers & outputs
  - License scan results (dependency verification)
- **License Control:** Automated `npm audit`/`pip audit` integration enforced at build time. Only MIT, Apache 2.0, and BSD-3-Clause licenses are permitted. Non-compliant dependencies block deployment.
- **Data Sovereignty:** 100% local execution. No external API/SaaS calls. All logs and artifacts remain within the Docker Compose topology.

## 2.5 Technical Implementation Constraints
- **Typing & Validation:** 
  - TypeScript (strict mode) for `auth-gateway` and RBAC routing.
  - Python (`mypy` strict) for anonymization pipeline and audit logger.
  - Full interface contracts for claims, session payloads, and anonymization outputs.
- **Infrastructure:** 100% Docker Compose orchestration. Local PostgreSQL, SQLite, Redis. No cloud-native managed services.
- **Security Posture:** Zero-trust internal networking. Mutual TLS (mTLS) optional but recommended for inter-service communication. Egress firewall rules explicitly deny all outbound traffic.

## 2.6 Downstream Dependencies & Alignment
- **S09 (Technical Architecture):** RBAC claims injected into request context for gateway routing. `auth-gateway` acts as the sole ingress point for `crawler`, `parser`, `llm-analyzer`, and `storage`.
- **S10 (Data Architecture):** Anonymization pipeline feeds sanitized Parquet/JSONL to `storage`. Raw data never reaches the persistence layer. Schema evolution managed via versioned migration scripts.
- **S11 (Security & Compliance):** Audit trail feeds compliance dashboard. License scan results integrate with S04 funding model (open science verification). GDPR Art. 89 documentation auto-generated from audit logs.
- **S06 (Accessibility):** Explicitly decoupled. WCAG 2.2 compliance applies uniformly across all RBAC tiers. Frontend routing respects role-based UI visibility but does not alter accessibility markup or ARIA attributes.
- **S02 State Alignment:** Pipeline state reflects `COMPLETED`. This documentation serves as the authoritative reference for downstream initialization and audit verification.