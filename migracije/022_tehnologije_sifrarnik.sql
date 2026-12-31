-- Tehnologije: šifrarnik i vezna tablica s dokazom (ADR 0078).
-- Jedna domena pobiranja može koristiti više tehnologija, a ista
-- tehnologija može biti na više domena. Za svaki par domena <->
-- tehnologija bilježe se signali prepoznavanja (JSON) i tekst
-- dokaza: ključni sažetak zašto i kako je tehnologija prepoznata
-- na tom poslužitelju (samo naslovnica). Sažetak piše lokalni
-- model na ffosaiju, strogo vezan uz signale; naziv modela se
-- bilježi, a deterministički predložak je pričuva.
CREATE TABLE IF NOT EXISTS technology (
    id             SERIAL PRIMARY KEY,
    code           VARCHAR(120) NOT NULL UNIQUE,
    name           VARCHAR(200) NOT NULL,
    category_code  VARCHAR(60),
    category_hr    VARCHAR(150),
    category_en    VARCHAR(150),
    website        TEXT,
    description_hr TEXT,
    description_en TEXT,
    source         VARCHAR(60) NOT NULL DEFAULT 'webappanalyzer',
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crawling_domain_technology (
    crawling_domain_id INTEGER NOT NULL
        REFERENCES crawling_domain (id) ON DELETE CASCADE,
    technology_id      INTEGER NOT NULL
        REFERENCES technology (id) ON DELETE CASCADE,
    version            VARCHAR(60),
    confidence_score   INTEGER NOT NULL DEFAULT 100,
    signals_jsonb      JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence_text      TEXT,
    evidence_model     VARCHAR(80),
    tool_source        VARCHAR(60) NOT NULL DEFAULT 'webappanalyzer',
    detected_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (crawling_domain_id, technology_id)
);

CREATE INDEX IF NOT EXISTS idx_cdt_technology
    ON crawling_domain_technology (technology_id);
CREATE INDEX IF NOT EXISTS idx_technology_category
    ON technology (category_code);

-- Prebacivanje postojećih plosnatih nalaza (domain_technology)
-- u šifrarnik i veznu tablicu; domain_technology ostaje kao
-- kompatibilni prikaz za javni dio i ploče.
INSERT INTO technology (code, name, category_en, category_hr, source)
SELECT DISTINCT
    trim(both '-' from regexp_replace(lower(technology_name),
                                      '[^a-z0-9]+', '-', 'g')),
    technology_name, category_name, category_name, 'vlastita-detekcija'
FROM domain_technology
ON CONFLICT (code) DO NOTHING;

INSERT INTO crawling_domain_technology
    (crawling_domain_id, technology_id, version, confidence_score,
     signals_jsonb, evidence_text, tool_source, detected_at)
SELECT dt.crawling_domain_id, t.id, dt.version, dt.confidence_score,
       '[]'::jsonb, NULL, 'vlastita-detekcija', dt.detected_at
FROM domain_technology dt
JOIN technology t ON t.name = dt.technology_name
ON CONFLICT (crawling_domain_id, technology_id) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON technology TO praprod;
GRANT SELECT, INSERT, UPDATE, DELETE
    ON crawling_domain_technology TO praprod;
GRANT USAGE, SELECT ON SEQUENCE technology_id_seq TO praprod;
