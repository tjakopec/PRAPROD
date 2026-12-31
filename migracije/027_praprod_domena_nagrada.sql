-- PRAPROD domena: nagrada za najbolju domenu (ADR 0094).
-- Šifrarnik kriterija s težinama koje voditelj može mijenjati u
-- programu; poredak se preračunava pri prikazu, pa se rezultati ne
-- pohranjuju. Sadržaj se ne ocjenjuje, samo tehničke karakteristike.
-- Idempotentno; početno punjenje ne pregazi vlasnikove izmjene.
BEGIN;

CREATE TABLE IF NOT EXISTS award_criterion (
    id             SERIAL PRIMARY KEY,
    code           VARCHAR(60) NOT NULL UNIQUE,
    name_hr        VARCHAR(200) NOT NULL,
    name_en        VARCHAR(200),
    description_hr TEXT,
    description_en TEXT,
    weight         NUMERIC(8,2) NOT NULL DEFAULT 0
                   CHECK (weight >= 0 AND weight <= 1000),
    config         JSONB NOT NULL DEFAULT '{}'::jsonb,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO award_criterion
    (code, name_hr, name_en, description_hr, description_en,
     weight, config, sort_order) VALUES
    ('tls_postkvantna',
     'Sigurnost TLS-a i postkvantna spremnost',
     'TLS security and post-quantum readiness',
     'Hibridna ML-KEM razmjena ključa, TLS verzija, cipher i certifikat iz zadnjeg postkvantnog mjerenja.',
     'Hybrid ML-KEM key exchange, TLS version, cipher and certificate from the latest post-quantum measurement.',
     20, '{}'::jsonb, 10),
    ('dostupnost_brzina',
     'Dostupnost i brzina odgovora',
     'Availability and response speed',
     'HTTP status naslovnice i vrijeme odgovora poslužitelja.',
     'Homepage HTTP status and server response time.',
     15, '{}'::jsonb, 20),
    ('lighthouse_performanse',
     'Lighthouse performanse', 'Lighthouse performance',
     'Lighthouse ocjena performansi naslovnice (0–100).',
     'Lighthouse performance score of the homepage (0–100).',
     15, '{}'::jsonb, 30),
    ('pristupacnost',
     'Pristupačnost / WCAG', 'Accessibility / WCAG',
     'Lighthouse ocjena pristupačnosti naslovnice (0–100).',
     'Lighthouse accessibility score of the homepage (0–100).',
     15, '{}'::jsonb, 40),
    ('najbolje_prakse_seo',
     'Najbolje prakse i SEO', 'Best practices and SEO',
     'Prosjek Lighthouse ocjena najboljih praksi i SEO-a.',
     'Average of Lighthouse best-practices and SEO scores.',
     10, '{}'::jsonb, 50),
    ('w3c',
     'W3C valjanost', 'W3C validity',
     'HTML i CSS greške i upozorenja naslovnice (W3C validator).',
     'Homepage HTML and CSS errors and warnings (W3C validator).',
     10, '{}'::jsonb, 60),
    ('lokacija',
     'Lokacija poslužitelja', 'Server location',
     'Hrvatska najviše, Europa manje, ostatak svijeta najmanje. Lokacija iza cloud sustava je nepoznata.',
     'Croatia highest, Europe lower, rest of the world lowest. Location behind a cloud system is unknown.',
     10, '{"hrvatska": 100, "europa": 60, "svijet": 25}'::jsonb, 70),
    ('tehnologije',
     'Tehnologije naslovnice', 'Homepage technologies',
     'Prepoznate tehnologije naslovnice: pouzdanost prepoznavanja i pokrivenost kategorija (bez ocjene sadržaja).',
     'Detected homepage technologies: detection confidence and category coverage (content is not assessed).',
     5, '{}'::jsonb, 80)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON award_criterion TO praprod;
GRANT USAGE, SELECT ON SEQUENCE award_criterion_id_seq TO praprod;

INSERT INTO schema_migracija (name)
VALUES ('027_praprod_domena_nagrada.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
