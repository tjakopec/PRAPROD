-- ADR 0130: optimizacija za 150.000 domena.
-- Kanonski dokument po pobiranju i hashu sadrzaja (bez datuma u
-- dokumentu), vezna tablica dokument-stranica s vremenom pronalaska,
-- opcija zadnje razine samo za trazenje poddomena i indeksi za
-- brisanje pobiranja u serijama. Idempotentno, bez brisanja podataka.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS last_level_subdomains_only BOOLEAN
        NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS crawling_document (
    id BIGSERIAL PRIMARY KEY,
    crawling_id INT NOT NULL REFERENCES crawling(id) ON DELETE CASCADE,
    content_hash_sha256 CHAR(64) NOT NULL,
    local_path TEXT,
    file_size_bytes BIGINT,
    mime_type VARCHAR(100),
    file_type VARCHAR(100),
    file_deleted_at TIMESTAMP WITH TIME ZONE,
    UNIQUE (crawling_id, content_hash_sha256)
);
CREATE INDEX IF NOT EXISTS idx_crawling_document_hash
    ON crawling_document (content_hash_sha256);

ALTER TABLE page_resource
    ADD COLUMN IF NOT EXISTS document_id BIGINT
        REFERENCES crawling_document(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_resource_document_id
    ON page_resource (document_id) WHERE document_id IS NOT NULL;

ALTER TABLE document_text
    ADD COLUMN IF NOT EXISTS document_id BIGINT
        REFERENCES crawling_document(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_document_text_document_id
    ON document_text (document_id) WHERE document_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS document_page (
    id BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL
        REFERENCES crawling_document(id) ON DELETE CASCADE,
    page_id BIGINT NOT NULL REFERENCES page(id) ON DELETE CASCADE,
    page_resource_id BIGINT NOT NULL UNIQUE
        REFERENCES page_resource(id) ON DELETE CASCADE,
    resource_url TEXT NOT NULL,
    found_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (document_id, page_id, resource_url)
);
CREATE INDEX IF NOT EXISTS idx_document_page_document
    ON document_page (document_id, found_at);
CREATE INDEX IF NOT EXISTS idx_document_page_page
    ON document_page (page_id);

-- Indeksi za brisanje u serijama (isti nazivi kao rucno stvoreni pri
-- brisanju pobiranja 22, ADR 0130): bez njih FK provjere i trazenje
-- putanja skeniraju velike tablice.
CREATE INDEX IF NOT EXISTS idx_page_html_local_path
    ON page (html_local_path) WHERE html_local_path IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_page_screenshot_path
    ON page (screenshot_path) WHERE screenshot_path IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_snimka_datoteka
    ON praprod_snimka (datoteka) WHERE datoteka <> '';
CREATE INDEX IF NOT EXISTS idx_claim_evidence_cd
    ON claim_evidence (crawling_domain_id)
    WHERE crawling_domain_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_claim_evidence_page
    ON claim_evidence (page_id) WHERE page_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_claim_evidence_document_text
    ON claim_evidence (document_text_id)
    WHERE document_text_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_claim_evidence_text_chunk
    ON claim_evidence (text_chunk_id) WHERE text_chunk_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_resource_local_path
    ON page_resource (local_path) WHERE local_path IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_resource_crawling_domain
    ON page_resource (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_port_scan_source
    ON domain_port_scan (source_domain_id)
    WHERE source_domain_id IS NOT NULL;

-- Backfill: kanonski dokumenti iz postojecih pojavljivanja.
INSERT INTO crawling_document
    (crawling_id, content_hash_sha256, local_path, file_size_bytes,
     mime_type, file_type)
SELECT cd.crawling_id, pr.content_hash_sha256,
       (array_agg(pr.local_path ORDER BY pr.id)
            FILTER (WHERE pr.local_path IS NOT NULL))[1],
       max(pr.file_size_bytes),
       (array_agg(pr.mime_type ORDER BY pr.id)
            FILTER (WHERE pr.mime_type IS NOT NULL))[1],
       (array_agg(pr.file_type ORDER BY pr.id)
            FILTER (WHERE pr.file_type IS NOT NULL))[1]
FROM page_resource pr
JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id
WHERE pr.is_document AND pr.content_hash_sha256 IS NOT NULL
GROUP BY cd.crawling_id, pr.content_hash_sha256
ON CONFLICT (crawling_id, content_hash_sha256) DO NOTHING;

UPDATE page_resource pr SET document_id = d.id
FROM crawling_domain cd, crawling_document d
WHERE cd.id = pr.crawling_domain_id
  AND d.crawling_id = cd.crawling_id
  AND d.content_hash_sha256 = pr.content_hash_sha256
  AND pr.is_document AND pr.document_id IS NULL;

INSERT INTO document_page
    (document_id, page_id, page_resource_id, resource_url, found_at)
SELECT pr.document_id, pr.page_id, pr.id, pr.resource_url,
       coalesce(pr.created_at, CURRENT_TIMESTAMP)
FROM page_resource pr
WHERE pr.document_id IS NOT NULL
ON CONFLICT (page_resource_id) DO NOTHING;

UPDATE document_text dt SET document_id = pr.document_id
FROM page_resource pr
WHERE pr.id = dt.page_resource_id
  AND pr.document_id IS NOT NULL AND dt.document_id IS NULL;

GRANT SELECT, INSERT, UPDATE, DELETE ON crawling_document,
    document_page TO praprod;
GRANT USAGE, SELECT ON SEQUENCE crawling_document_id_seq,
    document_page_id_seq TO praprod;
