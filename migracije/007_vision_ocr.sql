-- 007: oznaka kako je tekst dokumenta dobiven (vision/OCR)
-- Idempotentno, aditivno. Primjena kao postgres na praprod_db.
BEGIN;

ALTER TABLE document_text
    ADD COLUMN IF NOT EXISTS extraction_method VARCHAR(50);

-- postojeći redci: metoda prema alatu
UPDATE document_text
SET extraction_method = CASE
    WHEN tool LIKE 'vision:%' OR tool LIKE 'ocr:%' THEN 'vision-ocr'
    WHEN status = 'done' THEN 'ekstrakcija'
    ELSE extraction_method END
WHERE extraction_method IS NULL;

CREATE INDEX IF NOT EXISTS idx_document_text_method
    ON document_text (extraction_method, status);

INSERT INTO schema_migracija (name) VALUES ('007_vision_ocr.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
