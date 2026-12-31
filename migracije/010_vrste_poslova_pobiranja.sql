-- 010: vrste poslova po pobiranju (ADR 0019).
-- Novo pobiranje zadano radi samo pobiranje domena; skupe vrste
-- (embedding, OCR/vision, snimke, Lighthouse/WCAG) vlasnik uključuje
-- pri kreiranju ili naknadno. Postojeća pobiranja zadržavaju sve vrste.
-- Idempotentno, bez brisanja podataka.

BEGIN;

ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_crawl BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_embedding BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_ocr BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_screenshots BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS job_lighthouse BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS screenshot_scope TEXT NOT NULL DEFAULT 'naslovnice';
ALTER TABLE crawling ADD COLUMN IF NOT EXISTS lighthouse_scope TEXT NOT NULL DEFAULT 'naslovnice';

-- Postojeća pobiranja nastala su prije odabira: sve vrste uključene
-- (samo pri prvoj primjeni, da ponovna primjena ne poništi odabir).
UPDATE crawling SET job_crawl = TRUE, job_embedding = TRUE, job_ocr = TRUE,
    job_screenshots = TRUE, job_lighthouse = TRUE
WHERE NOT EXISTS (SELECT 1 FROM schema_migracija
                  WHERE name = '010_vrste_poslova_pobiranja.sql');

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'crawling_screenshot_scope_check') THEN
        ALTER TABLE crawling ADD CONSTRAINT crawling_screenshot_scope_check
            CHECK (screenshot_scope IN ('naslovnice', 'sve'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'crawling_lighthouse_scope_check') THEN
        ALTER TABLE crawling ADD CONSTRAINT crawling_lighthouse_scope_check
            CHECK (lighthouse_scope IN ('naslovnice', 'sve'));
    END IF;
END $$;

INSERT INTO schema_migracija (name) VALUES ('010_vrste_poslova_pobiranja.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
