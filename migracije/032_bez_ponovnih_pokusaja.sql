-- ADR 0105: bez samostalnih zakazanih provjera i bez ponovnih
-- pokušaja. Greška posla završan je ishod pobiranja i zapisuje se;
-- nova provjera ide s novim pobiranjem. Idempotentno.
BEGIN;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS technologies_error TEXT,
    ADD COLUMN IF NOT EXISTS semantics_error TEXT,
    ADD COLUMN IF NOT EXISTS security_error TEXT,
    ADD COLUMN IF NOT EXISTS link_graph_error TEXT;

ALTER TABLE page_w3c_result
    ADD COLUMN IF NOT EXISTS error TEXT;

-- Poslovi koji su čekali odgođeno ponavljanje (next_attempt_at u
-- budućnosti) postaju završne greške s razlogom, ne čekaju retry.
UPDATE page_job
   SET status = 'failed',
       last_error = 'odgođeno ponavljanje ukinuto (ADR 0105): '
                    || coalesce(nullif(last_error, ''), 'greška posla'),
       heartbeat_at = NULL,
       updated_at = CURRENT_TIMESTAMP
 WHERE status = 'queued' AND next_attempt_at > CURRENT_TIMESTAMP;

UPDATE embedding_job
   SET status = 'failed',
       last_error = 'odgođeno ponavljanje ukinuto (ADR 0105): '
                    || coalesce(nullif(last_error, ''), 'greška posla'),
       heartbeat_at = NULL,
       updated_at = CURRENT_TIMESTAMP
 WHERE status = 'queued' AND next_attempt_at > CURRENT_TIMESTAMP;

INSERT INTO schema_migracija (name)
VALUES ('032_bez_ponovnih_pokusaja.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
