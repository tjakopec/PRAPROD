-- 015: oznaka OCR/vision pokušaja na resursu (ADR 0042).
-- Trajni worker ne vrti dokument/sliku bez teksta u krug, prolazna
-- greška ponavlja se tek nakon 24 sata, a ploča poslova iz
-- ocr_checked_at računa tempo. Idempotentno, aditivno.

BEGIN;

ALTER TABLE page_resource
    ADD COLUMN IF NOT EXISTS ocr_checked_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS ocr_status VARCHAR(40),
    ADD COLUMN IF NOT EXISTS ocr_error TEXT;

CREATE INDEX IF NOT EXISTS idx_page_resource_ocr_checked
    ON page_resource (ocr_checked_at)
    WHERE ocr_checked_at IS NOT NULL;

INSERT INTO schema_migracija (name) VALUES ('015_ocr_pokusaj.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
