-- ADR 0093: pravi red poslova embeddinga chunkova.
-- Prije je svaki od dva workera u svakom ciklusu radio deduplikaciju
-- DISTINCT ON (chunk_text) preko svih chunkova s embeddingom i zatim
-- tražio kandidate spajanjem page/document_text/page_resource. Na
-- 1,09 milijuna chunkova sam izvor deduplikacije trajao je 8,5 s, a
-- ciklus s malim brojem novih chunkova još je spavao 30 s; ploča je
-- zato stalno pokazivala nekoliko desetaka chunkova iako su workeri
-- radili. Na kompletnoj .hr domeni (cca 150.000 domena) puni prolaz
-- kroz text_chunk u svakom ciklusu nije održiv.
CREATE TABLE IF NOT EXISTS embedding_job(
    id bigserial PRIMARY KEY,
    text_chunk_id bigint NOT NULL UNIQUE
        REFERENCES text_chunk(id) ON DELETE CASCADE,
    crawling_id bigint NOT NULL,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','failed')),
    attempts int NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz,
    last_error text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS embedding_job_red_idx
    ON embedding_job(crawling_id, text_chunk_id)
    WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS embedding_job_ploca_idx
    ON embedding_job(crawling_id, status, next_attempt_at);
CREATE INDEX IF NOT EXISTS embedding_job_running_idx
    ON embedding_job(heartbeat_at) WHERE status = 'running';

-- Deduplikacija se radi samo za hashove preuzete stranice kandidata,
-- ne za cijelu tablicu. Na postojećoj velikoj bazi indeks se prije
-- migracije stvara CONCURRENTLY; ovdje je idempotentan za nove baze.
-- convert_to nije immutable, pa hash ide kroz funkciju s fiksnim
-- UTF-8 (baza je UTF8; isti hash racuna i worker u Pythonu).
CREATE OR REPLACE FUNCTION praprod_chunk_hash(text) RETURNS bytea
    LANGUAGE sql IMMUTABLE STRICT
    AS $$ SELECT sha256(convert_to($1, 'UTF8')) $$;
GRANT EXECUTE ON FUNCTION praprod_chunk_hash(text) TO praprod;
CREATE INDEX IF NOT EXISTS idx_text_chunk_text_hash_embedding
    ON text_chunk ((praprod_chunk_hash(chunk_text)))
    WHERE embedding IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_text_chunk_embedded_at
    ON text_chunk(embedded_at) WHERE embedded_at IS NOT NULL;

-- Posao nastaje čim nastane chunk bez embeddinga. Uključena vrsta i
-- pauza pobiranja provjeravaju se pri preuzimanju, pa promjena postavki
-- ne traži punjenje reda. Kad embedding nastane bilo kojim putem,
-- posao se uklanja; kad se tekst promijeni i embedding nestane,
-- završna greška se vraća u red jer je sadržaj nov.
CREATE OR REPLACE FUNCTION embedding_job_stvori() RETURNS trigger AS $$
DECLARE
    v_crawling_id bigint;
BEGIN
    IF NEW.embedding IS NOT NULL THEN
        DELETE FROM embedding_job WHERE text_chunk_id = NEW.id;
        RETURN NEW;
    END IF;

    SELECT cd.crawling_id INTO v_crawling_id
    FROM page p
    JOIN crawling_domain cd ON cd.id = p.crawling_domain_id
    WHERE p.id = NEW.page_id;
    IF v_crawling_id IS NULL THEN
        SELECT cd.crawling_id INTO v_crawling_id
        FROM document_text dt
        JOIN page_resource pr ON pr.id = dt.page_resource_id
        JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id
        WHERE dt.id = NEW.document_text_id;
    END IF;

    IF v_crawling_id IS NOT NULL THEN
        INSERT INTO embedding_job(text_chunk_id, crawling_id)
        VALUES (NEW.id, v_crawling_id)
        ON CONFLICT (text_chunk_id) DO UPDATE SET
            crawling_id = EXCLUDED.crawling_id,
            status = CASE
                WHEN TG_OP = 'UPDATE'
                     AND OLD.chunk_text IS DISTINCT FROM NEW.chunk_text
                THEN 'queued' ELSE embedding_job.status END,
            attempts = CASE
                WHEN TG_OP = 'UPDATE'
                     AND OLD.chunk_text IS DISTINCT FROM NEW.chunk_text
                THEN 0 ELSE embedding_job.attempts END,
            next_attempt_at = CASE
                WHEN TG_OP = 'UPDATE'
                     AND OLD.chunk_text IS DISTINCT FROM NEW.chunk_text
                THEN now() ELSE embedding_job.next_attempt_at END,
            heartbeat_at = CASE
                WHEN TG_OP = 'UPDATE'
                     AND OLD.chunk_text IS DISTINCT FROM NEW.chunk_text
                THEN NULL ELSE embedding_job.heartbeat_at END,
            last_error = CASE
                WHEN TG_OP = 'UPDATE'
                     AND OLD.chunk_text IS DISTINCT FROM NEW.chunk_text
                THEN '' ELSE embedding_job.last_error END,
            updated_at = now();
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS embedding_job_stvori_trg ON text_chunk;
CREATE TRIGGER embedding_job_stvori_trg
    AFTER INSERT OR UPDATE OF page_id, document_text_id, chunk_text,
        embedding ON text_chunk
    FOR EACH ROW EXECUTE FUNCTION embedding_job_stvori();

-- Postojeći chunkovi bez embeddinga (uključujući isključenu vrstu i
-- završena pobiranja; worker ih uzima tek kad vrsta i status dopuste).
INSERT INTO embedding_job(text_chunk_id, crawling_id)
SELECT tc.id, cd.crawling_id
FROM text_chunk tc
LEFT JOIN page p ON p.id = tc.page_id
LEFT JOIN document_text dt ON dt.id = tc.document_text_id
LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id
JOIN crawling_domain cd
  ON cd.id = coalesce(p.crawling_domain_id, pr.crawling_domain_id)
WHERE tc.embedding IS NULL
ON CONFLICT (text_chunk_id) DO UPDATE SET
    crawling_id = EXCLUDED.crawling_id, updated_at = now();

GRANT SELECT, INSERT, UPDATE, DELETE ON embedding_job TO praprod;
GRANT USAGE, SELECT ON SEQUENCE embedding_job_id_seq TO praprod;
