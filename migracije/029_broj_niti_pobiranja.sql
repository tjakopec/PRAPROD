-- ADR 0097: broj niti (domena istodobno) kao postavka pobiranja.
-- Zadano 10, najviše 128 (fizički strop ffosaija: 32 jezgre,
-- mrežno vezan posao uz razmak 2 s/host, ~60 MB RSS po instanci,
-- PostgreSQL max_connections podignut na 400, ops/postgres-niti.sh).
-- Idempotentno, bez DROP-a podataka.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS thread_count INTEGER NOT NULL DEFAULT 10;
ALTER TABLE crawling DROP CONSTRAINT IF EXISTS crawling_thread_count_check;
ALTER TABLE crawling ADD CONSTRAINT crawling_thread_count_check
    CHECK (thread_count BETWEEN 1 AND 128);
