-- ADR 0122: prolazni DNS pad odgađa domenu na kraj reda
-- (najviše 3 pokušaja u 15 minuta), umjesto da naslovnica
-- završi kao 999 i poddomene se nikad ne otkriju.
-- Idempotentno, aditivno, bez brisanja podataka. Pokreće se
-- kao postgres; aplikacijska rola dobiva prava na sekvencu.

BEGIN;

CREATE SEQUENCE IF NOT EXISTS crawling_domain_queue_order_seq;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS queue_order BIGINT,
    ADD COLUMN IF NOT EXISTS dns_attempts INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS dns_first_failed_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS dns_next_attempt_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS dns_last_error TEXT;

-- Postojeći red zadržava dosadašnji poredak po id-u.
UPDATE crawling_domain SET queue_order = id
 WHERE queue_order IS NULL;

ALTER TABLE crawling_domain
    ALTER COLUMN queue_order
        SET DEFAULT nextval('crawling_domain_queue_order_seq'),
    ALTER COLUMN queue_order SET NOT NULL;

DO $$
DECLARE
    najveci BIGINT;
    zadnji BIGINT;
BEGIN
    SELECT COALESCE(max(queue_order), 1) INTO najveci
      FROM crawling_domain;
    SELECT last_value INTO zadnji
      FROM crawling_domain_queue_order_seq;
    IF zadnji < najveci THEN
        PERFORM setval('crawling_domain_queue_order_seq',
                       najveci, TRUE);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'ck_crawling_domain_dns_attempts') THEN
        ALTER TABLE crawling_domain
            ADD CONSTRAINT ck_crawling_domain_dns_attempts
            CHECK (dns_attempts BETWEEN 0 AND 3);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_crawling_domain_dns_red
    ON crawling_domain (crawling_id, priority DESC, queue_order, id)
    WHERE status = 'queued';

GRANT USAGE, SELECT ON SEQUENCE crawling_domain_queue_order_seq
    TO praprod;

INSERT INTO schema_migracija (name) VALUES ('037_dns_odgoda.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
