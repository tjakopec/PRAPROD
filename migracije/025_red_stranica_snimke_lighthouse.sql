-- ADR 0092: pravi red poslova snimki/Lighthousea po stranici.
-- Prije se kandidat tražio skeniranjem page + NOT EXISTS, a greška se
-- ponavljala zauvijek svaki sat (ploča je visila na 2/5 i pobiranje se
-- nije moglo automatski završiti). Sada: status, pokušaji, odgoda
-- 1 h -> 6 h, nakon 3. pokušaja završno 'failed' s razlogom.
CREATE TABLE IF NOT EXISTS page_job(
    id bigserial PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('snimke','lighthouse')),
    page_id bigint NOT NULL REFERENCES page(id) ON DELETE CASCADE,
    crawling_id bigint NOT NULL,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','done','failed')),
    attempts int NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    heartbeat_at timestamptz,
    last_error text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(kind, page_id));
CREATE INDEX IF NOT EXISTS page_job_red_idx
    ON page_job(kind, crawling_id, page_id)
    WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS page_job_running_idx
    ON page_job(kind, heartbeat_at) WHERE status = 'running';
CREATE INDEX IF NOT EXISTS page_job_pobiranje_idx
    ON page_job(crawling_id, kind, status);

-- Posao nastaje kad stranica postane podobna (200 + robots dopušta);
-- uključena vrsta/opseg provjeravaju se pri preuzimanju, pa promjena
-- postavki pobiranja ne traži punjenje reda.
CREATE OR REPLACE FUNCTION page_job_stvori() RETURNS trigger AS $$
BEGIN
    IF NEW.status_code = 200 AND NEW.robots_allowed THEN
        INSERT INTO page_job(kind, page_id, crawling_id)
        SELECT k, NEW.id, cd.crawling_id
        FROM crawling_domain cd, unnest(ARRAY['snimke','lighthouse']) k
        WHERE cd.id = NEW.crawling_domain_id
        ON CONFLICT (kind, page_id) DO NOTHING;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS page_job_stvori_trg ON page;
CREATE TRIGGER page_job_stvori_trg
    AFTER INSERT OR UPDATE OF status_code, robots_allowed,
        crawling_domain_id ON page
    FOR EACH ROW EXECUTE FUNCTION page_job_stvori();

-- Postojeće stranice i dosadašnji rezultati.
INSERT INTO page_job(kind, page_id, crawling_id)
SELECT k, p.id, cd.crawling_id
FROM page p JOIN crawling_domain cd ON cd.id = p.crawling_domain_id,
     unnest(ARRAY['snimke','lighthouse']) k
WHERE p.status_code = 200 AND p.robots_allowed
ON CONFLICT (kind, page_id) DO NOTHING;

DO $$
DECLARE vrsta text; tablica text;
BEGIN
    FOREACH vrsta IN ARRAY ARRAY['snimke','lighthouse'] LOOP
        tablica := CASE vrsta WHEN 'snimke' THEN 'praprod_snimka'
                              ELSE 'praprod_lighthouse' END;
        EXECUTE format($q$
            UPDATE page_job j SET
              attempts = r.greske + (CASE WHEN r.ok THEN 1 ELSE 0 END),
              status = CASE WHEN r.ok THEN 'done'
                            WHEN r.greske >= 3 THEN 'failed'
                            ELSE 'queued' END,
              next_attempt_at = CASE
                  WHEN r.ok OR r.greske = 0 THEN j.next_attempt_at
                  WHEN r.greske = 1 THEN r.zadnja + interval '1 hour'
                  WHEN r.greske = 2 THEN r.zadnja + interval '6 hours'
                  ELSE r.zadnja END,
              last_error = coalesce(r.razlog, ''),
              updated_at = coalesce(r.zadnja, j.updated_at)
            FROM (SELECT page_id, bool_or(status='ok') AS ok,
                         count(*) FILTER (WHERE status='greska') AS greske,
                         max(ts) FILTER (WHERE status='greska') AS zadnja,
                         (array_agg(greska ORDER BY ts DESC)
                          FILTER (WHERE status='greska'))[1] AS razlog
                  FROM %I WHERE page_id IS NOT NULL GROUP BY page_id) r
            WHERE j.kind = %L AND j.page_id = r.page_id$q$,
            tablica, vrsta);
    END LOOP;
END $$;
