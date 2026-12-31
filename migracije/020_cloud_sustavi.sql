-- Cloud sustavi (ADR 0070): domena iza CDN/cloud sustava (npr.
-- Cloudflare) ima anycast IP rubnog poslužitelja, pa geolokacija
-- tog IP-a (npr. San Francisco) nije lokacija poslužitelja
-- ustanove. Takva domena dobiva oznaku cloud sustava iz
-- šifrarnika, a na karti poslužitelja se ne crta kao točka nego
-- se navodi u popisu ispod karte. Izvorni poslužitelj iza cloud
-- sustava ne može se pouzdano znati i ne nagađa se.
CREATE TABLE IF NOT EXISTS cloud_system (
    id             SERIAL PRIMARY KEY,
    code           VARCHAR(50) NOT NULL UNIQUE,
    name_hr        VARCHAR(150) NOT NULL,
    name_en        VARCHAR(150),
    description_hr TEXT,
    description_en TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Početno punjenje; ON CONFLICT DO NOTHING da ponovna primjena
-- migracije ne pregazi vlasnikove izmjene u šifrarniku.
INSERT INTO cloud_system (code, name_hr, name_en, description_hr,
                          description_en, sort_order) VALUES
    ('cloudflare', 'Cloudflare', 'Cloudflare',
     'CDN i zaštita; anycast IP rubnog poslužitelja.',
     'CDN and protection; anycast edge server IP.', 10),
    ('fastly', 'Fastly', 'Fastly',
     'CDN; anycast IP rubnog poslužitelja.',
     'CDN; anycast edge server IP.', 20),
    ('cloudfront', 'Amazon CloudFront', 'Amazon CloudFront',
     'CDN; IP rubnog poslužitelja.',
     'CDN; edge server IP.', 30),
    ('akamai', 'Akamai', 'Akamai',
     'CDN; IP rubnog poslužitelja.',
     'CDN; edge server IP.', 40),
    ('azure_front_door', 'Azure Front Door', 'Azure Front Door',
     'CDN i usmjeravanje; IP rubnog poslužitelja.',
     'CDN and routing; edge server IP.', 50),
    ('imperva', 'Imperva', 'Imperva',
     'Zaštita i CDN; IP rubnog poslužitelja.',
     'Protection and CDN; edge server IP.', 60),
    ('sucuri', 'Sucuri', 'Sucuri',
     'Zaštita i CDN; IP rubnog poslužitelja.',
     'Protection and CDN; edge server IP.', 70),
    ('bunnycdn', 'BunnyCDN', 'BunnyCDN',
     'CDN; IP rubnog poslužitelja.',
     'CDN; edge server IP.', 80),
    ('wordpress', 'WordPress.com (Automattic)',
     'WordPress.com (Automattic)',
     'Hosting na Automattic infrastrukturi; IP nije poslužitelj ustanove.',
     'Hosting on Automattic infrastructure; the IP is not the institution server.', 90)
ON CONFLICT (code) DO NOTHING;

-- Oznaka na domeni (poslu pobiranja): sustav, izvor detekcije
-- ('zaglavlje' iz HTTP zaglavlja ili 'ip-raspon' iz službenih
-- IP raspona pružatelja) i vrijeme provjere.
ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS cloud_system_id INTEGER
        REFERENCES cloud_system (id),
    ADD COLUMN IF NOT EXISTS cloud_detection_source VARCHAR(30),
    ADD COLUMN IF NOT EXISTS cloud_checked_at TIMESTAMPTZ;

-- Isto jednom po IP-u uz geolokaciju (ADR 0059): puno domena
-- dijeli isti rubni IP.
ALTER TABLE ip_geolocation
    ADD COLUMN IF NOT EXISTS cloud_system_id INTEGER
        REFERENCES cloud_system (id),
    ADD COLUMN IF NOT EXISTS cloud_detection_source VARCHAR(30),
    ADD COLUMN IF NOT EXISTS cloud_checked_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_crawling_domain_cloud
    ON crawling_domain (cloud_system_id)
    WHERE cloud_system_id IS NOT NULL;

GRANT SELECT, INSERT, UPDATE, DELETE ON cloud_system TO praprod;
GRANT USAGE, SELECT ON SEQUENCE cloud_system_id_seq TO praprod;
