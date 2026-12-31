-- Napredak pobiranja domene (ADR 0073): crawler pri preuzimanju
-- posla i tijekom rada upisuje last_progress_at (heartbeat). Posao
-- u statusu 'running' bez napretka dulje od praga nadzora znači da
-- je worker nestao (restart servisa, pad procesa) i posao se smije
-- vratiti u red, umjesto da čeka zastarijevanje zaključavanja od
-- nekoliko sati. Prije ovoga restart crawlera ostavljao je domene
-- u 'running' bez vlasnika i pobiranje je stajalo satima.
ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS last_progress_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_crawling_domain_running_progress
    ON crawling_domain (last_progress_at)
    WHERE status = 'running';
