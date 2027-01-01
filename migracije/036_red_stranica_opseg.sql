-- ADR 0118: red snimki/Lighthousea samo za stranice u opsegu.
-- Prije je trigger stvarao poslove za sve stranice, pa je red imao
-- desetke tisuća poslova razine 2-3 koje worker (opseg naslovnice)
-- nikad ne preuzima. Sada se posao stvara samo ako je vrsta
-- uključena i stranica u opsegu; proširenje opsega u uređivanju
-- pobiranja nadopunjava red (api/upravljanje.py).
CREATE OR REPLACE FUNCTION page_job_stvori() RETURNS trigger AS $$
BEGIN
    IF NEW.status_code = 200 AND NEW.robots_allowed THEN
        INSERT INTO page_job(kind, page_id, crawling_id)
        SELECT k, NEW.id, cd.crawling_id
        FROM crawling_domain cd
        JOIN crawling c ON c.id = cd.crawling_id
        CROSS JOIN unnest(ARRAY['snimke','lighthouse']) k
        WHERE cd.id = NEW.crawling_domain_id
          AND CASE k
                WHEN 'snimke' THEN c.job_screenshots
                     AND (c.screenshot_scope = 'sve' OR NEW.level = 1)
                ELSE c.job_lighthouse
                     AND (c.lighthouse_scope = 'sve' OR NEW.level = 1)
              END
        ON CONFLICT (kind, page_id) DO NOTHING;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

-- Postojeći queued poslovi izvan opsega nikad ne bi došli na red.
DELETE FROM page_job j
USING page p, crawling_domain cd, crawling c
WHERE p.id = j.page_id AND cd.id = p.crawling_domain_id
  AND c.id = cd.crawling_id AND j.status = 'queued'
  AND CASE j.kind
        WHEN 'snimke' THEN NOT c.job_screenshots
             OR (c.screenshot_scope <> 'sve' AND p.level <> 1)
        ELSE NOT c.job_lighthouse
             OR (c.lighthouse_scope <> 'sve' AND p.level <> 1)
      END;
