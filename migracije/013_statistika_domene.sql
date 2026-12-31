-- 013: statistika domene (ADR 0038). Oznaka provjere na domeni
-- sprječava vrtenje workera; noviji enddate traži novu provjeru.
-- Idempotentno.

BEGIN;

ALTER TABLE crawling_domain ADD COLUMN IF NOT EXISTS domain_stats_checked_at TIMESTAMPTZ;

INSERT INTO schema_migracija (name) VALUES ('013_statistika_domene.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
