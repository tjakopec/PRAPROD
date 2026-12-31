-- 011: svaka tvrdnja pripada tocno jednom pobiranju (ADR 0032).
-- Stare tvrdnje bez pobiranja brisu se (odluka vlasnika 2026-12-31,
-- sustav je jos u razvoju). Idempotentno.
BEGIN;
ALTER TABLE claim ADD COLUMN IF NOT EXISTS crawling_id INT
    REFERENCES crawling(id) ON DELETE CASCADE;
UPDATE claim cl SET crawling_id = cd.crawling_id
FROM claim_evidence ev
JOIN crawling_domain cd ON cd.id = ev.crawling_domain_id
WHERE ev.claim_id = cl.id AND cl.crawling_id IS NULL;
DELETE FROM claim WHERE crawling_id IS NULL;
ALTER TABLE claim ALTER COLUMN crawling_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS idx_claim_crawling ON claim (crawling_id, status);
INSERT INTO schema_migracija (name) VALUES ('011_tvrdnje_pobiranje.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;
COMMIT;
