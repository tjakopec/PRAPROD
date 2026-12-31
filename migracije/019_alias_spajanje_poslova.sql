-- 019: alias se ne pobire dvaput u istom pobiranju (ADR 0065).
-- normalized_host: host bez www (netko ima www, netko nema — ista
-- domena). alias_of_id: posao spojen u čuvara, preskače se.
ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS normalized_host TEXT,
    ADD COLUMN IF NOT EXISTS alias_of_id BIGINT
        REFERENCES crawling_domain(id) ON DELETE SET NULL;

UPDATE crawling_domain SET normalized_host = regexp_replace(
    regexp_replace(
        split_part(regexp_replace(lower(coalesce(realurl, '')),
                                  '^[a-z]+://', ''), '/', 1),
        ':[0-9]+$', ''),
    '^www\.', '')
WHERE normalized_host IS NULL AND realurl IS NOT NULL;
UPDATE crawling_domain SET normalized_host = NULL
WHERE normalized_host = '';

-- Postojeći duplikati istog normaliziranog hosta u pobiranju:
-- čuvar je gotov, pa tekući, pa najstariji posao.
WITH rang AS (
    SELECT id, crawling_id, normalized_host,
           first_value(id) OVER (
               PARTITION BY crawling_id, normalized_host
               ORDER BY CASE status WHEN 'done' THEN 0
                        WHEN 'running' THEN 1 ELSE 2 END, id) AS cuvar
    FROM crawling_domain
    WHERE normalized_host IS NOT NULL AND alias_of_id IS NULL)
UPDATE crawling_domain cd
SET alias_of_id = rang.cuvar,
    status = CASE WHEN cd.status = 'done' THEN 'done'
                  ELSE 'skipped' END,
    locked_by = NULL, locked_at = NULL,
    remarks = 'Alias of crawling_domain ' || rang.cuvar
FROM rang
WHERE cd.id = rang.id AND rang.id <> rang.cuvar;

CREATE UNIQUE INDEX IF NOT EXISTS uq_crawling_domain_normalized_host
    ON crawling_domain (crawling_id, normalized_host)
    WHERE alias_of_id IS NULL AND normalized_host IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_crawling_domain_alias_of
    ON crawling_domain (alias_of_id);
