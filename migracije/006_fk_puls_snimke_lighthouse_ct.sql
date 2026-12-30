-- 006: FK povezivanje dnevnog pulsa, snimki, Lighthousea i CT-a (korak 5)
-- praprod_snapshot ostaje arhiva dnevnog pulsa; uz nju se pocetne
-- stranice vode i u istim tablicama kao pobiranje (crawling val
-- 'Dnevni puls' -> crawling_domain -> page), a snimke/Lighthouse
-- dobivaju page_id. CT domene ulaze u domains s izvorom 'ct'.
ALTER TABLE domains
    ADD COLUMN IF NOT EXISTS source VARCHAR(50);
ALTER TABLE praprod_snapshot
    ADD COLUMN IF NOT EXISTS page_id INT REFERENCES page(id);
ALTER TABLE praprod_snimka
    ADD COLUMN IF NOT EXISTS page_id INT REFERENCES page(id);
ALTER TABLE praprod_lighthouse
    ADD COLUMN IF NOT EXISTS page_id INT REFERENCES page(id);
CREATE INDEX IF NOT EXISTS idx_snapshot_page ON praprod_snapshot(page_id);
CREATE INDEX IF NOT EXISTS idx_snimka_page ON praprod_snimka(page_id);
CREATE INDEX IF NOT EXISTS idx_lighthouse_page ON praprod_lighthouse(page_id);

-- CT: domene prvi put videne u certifikatima ulaze u katalog domena
INSERT INTO domains (domainname, source)
SELECT domena, 'ct' FROM praprod_nova_domena
ON CONFLICT (domainname) DO UPDATE
    SET source = COALESCE(domains.source, EXCLUDED.source);

-- Domene uzorka/valova bez izvora: izvor iz posla pobiranja
UPDATE domains d SET source = cd.source
FROM domain_history dh
JOIN crawling_domain cd ON cd.domain_history_id = dh.id
WHERE dh.domain_id = d.id AND d.source IS NULL AND cd.source IS NOT NULL;
