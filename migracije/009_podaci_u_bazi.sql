-- 009: indeksi za program Podaci u bazi (top-down pregled, ADR 0016).
-- Idempotentno, bez brisanja podataka.

BEGIN;

CREATE INDEX IF NOT EXISTS idx_resource_cd_document
    ON page_resource (crawling_domain_id) WHERE is_document = TRUE;
CREATE INDEX IF NOT EXISTS idx_resource_page_document
    ON page_resource (page_id) WHERE is_document = TRUE;
CREATE INDEX IF NOT EXISTS idx_external_link_page_domain
    ON external_link (page_id, external_domain);
CREATE INDEX IF NOT EXISTS idx_crawling_domain_crawling_sub
    ON crawling_domain (crawling_id, is_subdomain);

INSERT INTO schema_migracija (name) VALUES ('009_podaci_u_bazi.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
