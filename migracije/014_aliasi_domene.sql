-- 014: aliasi domene u pobiranju (ADR 0040).
-- Alias (npr. ffos.hr uz ffos.unios.hr) otkriva se automatski
-- preusmjeravanjem/canonicalom; poddomene aliasa ulaze u isto
-- pobiranje, isti sadržaj se ne pobire dvaput.
CREATE TABLE IF NOT EXISTS crawling_domain_alias (
    id BIGSERIAL PRIMARY KEY,
    crawling_id INT NOT NULL REFERENCES crawling(id) ON DELETE CASCADE,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    alias_domain TEXT NOT NULL,
    izvor TEXT NOT NULL,
    canonical_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_id, alias_domain)
);
CREATE INDEX IF NOT EXISTS idx_crawling_domain_alias_cd
    ON crawling_domain_alias (crawling_domain_id);
