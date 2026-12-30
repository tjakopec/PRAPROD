-- Spremnost servera domena za postkvantnu kriptografiju: mjerenje po
-- domeni u valu (FK crawling_domain), povijest po valovima/mjerenjima.
-- Mjeri se TLS podrška za postkvantne grupe (X25519MLKEM768 i dr.),
-- TLS verzija/cipher, certifikat i algoritmi. Idempotentno.

BEGIN;

CREATE TABLE IF NOT EXISTS domain_pq_tls (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    hostname VARCHAR(255) NOT NULL,
    port INT NOT NULL DEFAULT 443,
    measured_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tls_version VARCHAR(20),
    cipher VARCHAR(100),
    negotiated_group VARCHAR(50),
    pq_supported BOOLEAN NOT NULL DEFAULT FALSE,
    pq_groups TEXT[] NOT NULL DEFAULT '{}',
    probed_groups TEXT[] NOT NULL DEFAULT '{}',
    cert_subject TEXT,
    cert_issuer TEXT,
    cert_not_before TIMESTAMP WITH TIME ZONE,
    cert_not_after TIMESTAMP WITH TIME ZONE,
    cert_signature_algorithm VARCHAR(100),
    cert_public_key_algorithm VARCHAR(50),
    cert_key_size INT,
    cert_san TEXT[],
    error TEXT,
    raw JSONB
);
CREATE INDEX IF NOT EXISTS idx_domain_pq_tls_domain_time
    ON domain_pq_tls (crawling_domain_id, measured_at DESC);
CREATE INDEX IF NOT EXISTS idx_domain_pq_tls_supported
    ON domain_pq_tls (pq_supported);

GRANT SELECT, INSERT, UPDATE, DELETE ON domain_pq_tls TO praprod;
GRANT USAGE, SELECT ON SEQUENCE domain_pq_tls_id_seq TO praprod;

INSERT INTO schema_migracija (name) VALUES ('004_postkvantna.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
