-- 017: veličina kao metapodatak i brisanje datoteka nakon obrade
-- (ADR 0043). Baza ostaje relevantna i nakon uklanjanja datoteke s
-- diska: putanja, veličina i hash ostaju, a file_deleted_at je naznaka
-- da fizičke datoteke više nema. Slike i snimke se ne brišu.
-- Idempotentno, aditivno.

BEGIN;

ALTER TABLE page
    ADD COLUMN IF NOT EXISTS file_deleted_at TIMESTAMPTZ;
ALTER TABLE page_resource
    ADD COLUMN IF NOT EXISTS file_deleted_at TIMESTAMPTZ;
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS claims_generated_at TIMESTAMPTZ;

-- Veličina resursa/dokumenta vodi se u oba stupca (file_size_bytes je
-- stvarna veličina datoteke, content_length_bytes veličina odgovora);
-- dopuni jedan iz drugoga gdje drugi postoji.
UPDATE page_resource
SET file_size_bytes = content_length_bytes
WHERE file_size_bytes IS NULL AND content_length_bytes IS NOT NULL;
UPDATE page_resource
SET content_length_bytes = file_size_bytes
WHERE content_length_bytes IS NULL AND file_size_bytes IS NOT NULL;

-- Veličina iz Content-Length zaglavlja za zapise bez preuzete datoteke
-- (npr. prevelika datoteka): zaglavlja su spremljena u JSONB.
UPDATE page_resource r
SET file_size_bytes = v.velicina,
    content_length_bytes = v.velicina
FROM (
    SELECT id,
           max((value)::bigint) AS velicina
    FROM page_resource,
         LATERAL jsonb_each_text(coalesce(response_headers_jsonb, '{}'::jsonb))
    WHERE file_size_bytes IS NULL
      AND lower(key) = 'content-length'
      AND value ~ '^[0-9]+$'
    GROUP BY id
) v
WHERE r.id = v.id AND r.file_size_bytes IS NULL;

-- Broj znakova izvučenog teksta dokumenta je metapodatak dokumenta.
UPDATE document_text
SET char_count = length(extracted_text)
WHERE char_count IS NULL AND extracted_text IS NOT NULL;

-- Tvrdnje završenih pobiranja već postoje: zabilježi fazu tvrdnji.
-- Aktivna pobiranja se ne označavaju, tvrdnje još nastaju.
UPDATE crawling c
SET claims_generated_at = t.zadnja
FROM (SELECT crawling_id, max(created_at) AS zadnja
      FROM claim GROUP BY crawling_id) t
WHERE c.id = t.crawling_id AND c.status = 'done'
  AND c.claims_generated_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_page_file_deleted
    ON page (file_deleted_at) WHERE file_deleted_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_page_resource_file_deleted
    ON page_resource (file_deleted_at) WHERE file_deleted_at IS NOT NULL;

INSERT INTO schema_migracija (name)
VALUES ('017_velicina_brisanje_datoteka.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
