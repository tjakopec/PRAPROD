-- PRAPROD: upravljanje iz sučelja (korak 6 priprema u koracima 1-2).
-- Valovi: status draft/active/paused/done (pokretanje i pauza iz UI-ja).
-- Poslovi: dodatni statusi paused/cancelled uz queued/running/done/failed.
-- Revizijski trag upravljačkih radnji. Idempotentno, bez brisanja podataka.

BEGIN;

ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'draft';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_crawling_status') THEN
        ALTER TABLE crawling ADD CONSTRAINT ck_crawling_status
            CHECK (status IN ('draft','active','paused','done'));
    END IF;
END $$;

UPDATE crawling SET status = CASE
    WHEN enddate IS NOT NULL THEN 'done'
    WHEN is_active THEN 'active'
    ELSE 'draft' END
WHERE status = 'draft';

-- Poslovi: proširi dopuštene statuse (pauza i otkazivanje iz sučelja)
ALTER TABLE crawling_domain DROP CONSTRAINT IF EXISTS ck_crawling_domain_status;
ALTER TABLE crawling_domain ADD CONSTRAINT ck_crawling_domain_status
    CHECK (status IN ('queued','running','paused','done','failed',
                      'blocked_robots','skipped','cancelled'));

CREATE TABLE IF NOT EXISTS upravljanje_log (
    id BIGSERIAL PRIMARY KEY,
    actor VARCHAR(100) NOT NULL DEFAULT 'sustav',
    action VARCHAR(50) NOT NULL,
    entity VARCHAR(50) NOT NULL,
    entity_id BIGINT,
    details JSONB,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_upravljanje_log_entity
    ON upravljanje_log (entity, entity_id, created_at DESC);

GRANT SELECT, INSERT, UPDATE, DELETE ON upravljanje_log TO praprod;
GRANT USAGE, SELECT ON SEQUENCE upravljanje_log_id_seq TO praprod;


-- Ekran Poslužitelj (korak 6): povijest mjerenja fizičkog stanja ffosaija.
-- Jedan red = jedno mjerenje; detalji po particijama/direktorijima, GPU-ovima,
-- modelima, servisima, cronu i mreži idu u JSONB (oblik se može širiti bez
-- nove migracije), ključne brojke su stupci za grafove i alarme.
CREATE TABLE IF NOT EXISTS server_metric (
    id BIGSERIAL PRIMARY KEY,
    measured_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    hostname VARCHAR(100) NOT NULL,
    uptime_s BIGINT,
    cpu_percent NUMERIC(5,2),
    load1 NUMERIC(8,2), load5 NUMERIC(8,2), load15 NUMERIC(8,2),
    ram_total_bytes BIGINT, ram_used_bytes BIGINT,
    swap_total_bytes BIGINT, swap_used_bytes BIGINT,
    disk JSONB,        -- [{mount,total,used,free,percent}], direktoriji pobiranja
    gpu JSONB,         -- [{index,name,util_percent,vram_total,vram_used,temp_c,power_w}]
    models JSONB,      -- {ollama:[...ucitani], vllm:[...]}
    ai_activity JSONB, -- {ollama_ucitani, vllm_zahtjevi_u_tijeku, ...}
    services JSONB,    -- {naziv: active/inactive/failed}
    cron JSONB,        -- [{izvor, linija}] bez tajni
    network JSONB,     -- {sučelja:[{name,rx_bytes,tx_bytes}], adrese:[...]}
    raw JSONB
);
CREATE INDEX IF NOT EXISTS idx_server_metric_time
    ON server_metric (measured_at DESC);
CREATE INDEX IF NOT EXISTS idx_server_metric_host_time
    ON server_metric (hostname, measured_at DESC);
GRANT SELECT, INSERT, UPDATE, DELETE ON server_metric TO praprod;
GRANT USAGE, SELECT ON SEQUENCE server_metric_id_seq TO praprod;

INSERT INTO schema_migracija (name) VALUES ('002_upravljanje.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
