-- 012: W3C valjanost HTML i CSS kao vrsta posla pobiranja (ADR 0034).
-- Zadano isključeno; vlasnik uključuje pri kreiranju ili naknadno
-- (pauzirano/nacrt), s opsegom samo naslovnice ili sve stranice.
-- Detalji grešaka/upozorenja već se zapisuju (migracija 003).
-- Idempotentno, bez brisanja podataka.

BEGIN;

ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_w3c BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS w3c_scope TEXT NOT NULL DEFAULT 'naslovnice';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'crawling_w3c_scope_check') THEN
        ALTER TABLE crawling ADD CONSTRAINT crawling_w3c_scope_check
            CHECK (w3c_scope IN ('naslovnice', 'sve'));
    END IF;
END $$;

INSERT INTO schema_migracija (name) VALUES ('012_w3c_vrsta_posla.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
