-- 011: tehnologije kao vrsta posla pobiranja (ADR 0033).
-- Zadano uključeno (jeftina lokalna analiza pobranih podataka);
-- postojeća pobiranja dobivaju je uključenu. Oznaka provjere na domeni
-- sprječava vrtenje domena bez nalaza; ponovno pobiranje domene
-- (noviji enddate) traži novu analizu. Idempotentno.

BEGIN;

ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_technologies BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE crawling_domain ADD COLUMN IF NOT EXISTS technologies_checked_at TIMESTAMPTZ;

INSERT INTO schema_migracija (name) VALUES ('011_tehnologije_pobiranja.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
