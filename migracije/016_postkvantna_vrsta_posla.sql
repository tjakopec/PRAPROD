-- 016: Spremnost servera domena za postkvantnu kriptografiju kao
-- vrsta posla pobiranja (ADR 0049). Zadano isključeno; vlasnik
-- uključuje pri kreiranju ili naknadno (pauzirano/nacrt).
-- Mjerenja već postoje (migracija 004, domain_pq_tls).
-- Idempotentno, bez brisanja podataka.

BEGIN;

ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_post_quantum BOOLEAN NOT NULL DEFAULT FALSE;

INSERT INTO schema_migracija (name) VALUES ('016_postkvantna_vrsta_posla.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
