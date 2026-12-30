-- PRAPROD korak 1: shema prema vlasnikovom database.sql + proširenja.
-- Idempotentno: smije se pokrenuti više puta. Pokreće se kao vlasnik baze
-- (postgres), jer su izvorne tablice u njegovu vlasništvu; rola praprod
-- na kraju dobiva DML prava. Bez DROP-a i bez brisanja podataka.
-- Rollback: vidi migracije/README.md (nove tablice/stupci se ne brišu
-- automatski jer mogu sadržavati podatke).

BEGIN;

-- 1. pgvector (paket postgresql-16-pgvector; ekstenzija u bazi)
CREATE EXTENSION IF NOT EXISTS vector;

-- Evidencija primijenjenih migracija
CREATE TABLE IF NOT EXISTS schema_migracija (
    name TEXT PRIMARY KEY,
    checksum_sha256 CHAR(64),
    applied_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Šifrarnik kategorija domena (odluka vlasnika: kategorije u bazi)
CREATE TABLE IF NOT EXISTS domain_category (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    name_hr VARCHAR(100) NOT NULL,
    name_en VARCHAR(100),
    name_uk VARCHAR(100),
    description TEXT,
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO domain_category (code, name_hr, name_en, name_uk, sort_order) VALUES
    ('nepoznata',     'Nepoznata',     'Unknown',        'Невідома',       0),
    ('obrazovanje',   'Obrazovanje',   'Education',      'Освіта',        10),
    ('znanost',       'Znanost',       'Science',        'Наука',         20),
    ('javna-uprava',  'Javna uprava',  'Public administration', 'Державне управління', 30),
    ('gospodarstvo',  'Gospodarstvo',  'Business',       'Бізнес',        40),
    ('mediji',        'Mediji',        'Media',          'Медіа',         50),
    ('kultura',       'Kultura',       'Culture',        'Культура',      60),
    ('bastina',       'Baština',       'Heritage',       'Спадщина',      70),
    ('sport',         'Sport',         'Sport',          'Спорт',         80),
    ('udruge',        'Udruge',        'Associations',   'Громадські організації', 90),
    ('zdravstvo',     'Zdravstvo',     'Health',         'Охорона здоров’я', 100),
    ('turizam',       'Turizam',       'Tourism',        'Туризм',       110),
    ('ostalo',        'Ostalo',        'Other',          'Інше',         120)
ON CONFLICT (code) DO NOTHING;

-- 3. Red poslova i klasifikacija na crawling_domain
ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS status VARCHAR(30) NOT NULL DEFAULT 'queued',
    ADD COLUMN IF NOT EXISTS category_id INT REFERENCES domain_category(id),
    ADD COLUMN IF NOT EXISTS source VARCHAR(50),
    ADD COLUMN IF NOT EXISTS priority INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS attempts INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS locked_by VARCHAR(100),
    ADD COLUMN IF NOT EXISTS locked_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS last_error TEXT;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ck_crawling_domain_status') THEN
        ALTER TABLE crawling_domain ADD CONSTRAINT ck_crawling_domain_status
            CHECK (status IN ('queued','running','done','failed','blocked_robots','skipped'));
    END IF;
END $$;

-- Postojeći redovi: završeni valovi su 'done', započeti bez kraja 'running'
UPDATE crawling_domain SET status = 'done'
 WHERE enddate IS NOT NULL AND status = 'queued';
UPDATE crawling_domain SET status = 'running'
 WHERE enddate IS NULL AND startdate IS NOT NULL AND status = 'queued';
UPDATE crawling_domain SET category_id = (SELECT id FROM domain_category WHERE code = 'nepoznata')
 WHERE category_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_crawling_domain_queue
    ON crawling_domain (status, priority DESC, id);
CREATE INDEX IF NOT EXISTS idx_crawling_domain_category
    ON crawling_domain (category_id);

-- 4. Stranica: naslov, opis, jezik, konačni URL, robots, sirovi HTML na disku
ALTER TABLE page
    ADD COLUMN IF NOT EXISTS title TEXT,
    ADD COLUMN IF NOT EXISTS meta_description TEXT,
    ADD COLUMN IF NOT EXISTS lang VARCHAR(20),
    ADD COLUMN IF NOT EXISTS final_url TEXT,
    ADD COLUMN IF NOT EXISTS robots_allowed BOOLEAN,
    ADD COLUMN IF NOT EXISTS html_local_path TEXT,
    ADD COLUMN IF NOT EXISTS html_bytes BIGINT;

-- Jedinstvenost stranice unutar vala (preduvjet: nema duplikata; provjereno)
CREATE UNIQUE INDEX IF NOT EXISTS uq_page_crawling_domain_url
    ON page (crawling_domain_id, url);

-- 5. Resursi: veza na val (deduplikacija unutar vala), dokumenti, jedinstvenost
ALTER TABLE page_resource
    ADD COLUMN IF NOT EXISTS crawling_domain_id BIGINT REFERENCES crawling_domain(id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS is_document BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS downloaded_at TIMESTAMP WITH TIME ZONE;

UPDATE page_resource r SET crawling_domain_id = p.crawling_domain_id
  FROM page p WHERE p.id = r.page_id AND r.crawling_domain_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_page_resource_page_url
    ON page_resource (page_id, resource_url);
CREATE INDEX IF NOT EXISTS idx_resource_wave_url
    ON page_resource (crawling_domain_id, resource_url);
CREATE INDEX IF NOT EXISTS idx_resource_document
    ON page_resource (is_document) WHERE is_document = TRUE;
CREATE INDEX IF NOT EXISTS idx_resource_hash
    ON page_resource (content_hash_sha256) WHERE content_hash_sha256 IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_external_link_page_url
    ON external_link (page_id, external_url);

-- 6. page_digital_continuity_security prema database.sql (nedostajala je)
CREATE TABLE IF NOT EXISTS page_digital_continuity_security (
    page_id BIGINT PRIMARY KEY,
    ssl_valid BOOLEAN,
    tls_version VARCHAR(20),
    hsts_active BOOLEAN DEFAULT FALSE,
    header_csp TEXT,
    header_x_frame VARCHAR(50),
    header_x_content VARCHAR(50),
    header_referrer_policy VARCHAR(100),
    header_permissions_policy TEXT,
    total_links_count INT,
    broken_links_count INT,
    link_rot_ratio NUMERIC(5,2),
    broken_links_log JSONB,
    content_drift_score NUMERIC(5,2),
    tech_obsolescence_flags TEXT[],
    page_text_vector vector(1024),
    is_open_educational_resource BOOLEAN DEFAULT FALSE,
    cultural_heritage_indicator BOOLEAN DEFAULT FALSE,
    pilot_analysis_summary TEXT,
    CONSTRAINT fk_security_continuity_page
        FOREIGN KEY (page_id) REFERENCES page(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_security_pilots
    ON page_digital_continuity_security (is_open_educational_resource, cultural_heritage_indicator)
    WHERE is_open_educational_resource = TRUE OR cultural_heritage_indicator = TRUE;
CREATE INDEX IF NOT EXISTS idx_page_vector_cosine
    ON page_digital_continuity_security USING hnsw (page_text_vector vector_cosine_ops);

-- 7. Izvučeni tekst dokumenata (PDF/DOCX/...), anonimiziran prije pohrane
CREATE TABLE IF NOT EXISTS document_text (
    id BIGSERIAL PRIMARY KEY,
    page_resource_id BIGINT NOT NULL REFERENCES page_resource(id) ON DELETE CASCADE,
    extracted_text TEXT,
    tool VARCHAR(100) NOT NULL,
    tool_version VARCHAR(50) NOT NULL DEFAULT '',
    page_count INT,
    char_count INT,
    text_hash_sha256 CHAR(64),
    anonymized BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(30) NOT NULL DEFAULT 'done'
        CHECK (status IN ('pending','done','failed','unsupported')),
    error TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_document_text_tool UNIQUE (page_resource_id, tool, tool_version)
);
CREATE INDEX IF NOT EXISTS idx_document_text_resource ON document_text (page_resource_id);

-- 8. Dijelovi teksta s embeddingom (stranica ili dokument, točno jedno)
CREATE TABLE IF NOT EXISTS text_chunk (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT REFERENCES page(id) ON DELETE CASCADE,
    document_text_id BIGINT REFERENCES document_text(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    chunk_text TEXT NOT NULL,
    char_count INT,
    embedding vector(1024),
    embedding_model VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_text_chunk_source CHECK (
        (page_id IS NOT NULL AND document_text_id IS NULL) OR
        (page_id IS NULL AND document_text_id IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_text_chunk_page
    ON text_chunk (page_id, chunk_index) WHERE page_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_text_chunk_document
    ON text_chunk (document_text_id, chunk_index) WHERE document_text_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_text_chunk_embedding
    ON text_chunk USING hnsw (embedding vector_cosine_ops);

-- 9. Tvrdnje stručnjaka u bazi (dosad JSONL + SQLite odgovori)
CREATE TABLE IF NOT EXISTS expert (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(50) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    area VARCHAR(150),
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO expert (slug, full_name, area, is_admin) VALUES
    ('hasenay',   'Damir Hasenay',   'Kontinuitet i baština', FALSE),
    ('horvat',    'Ines Horvat',     'Kontinuitet i baština', FALSE),
    ('velagic',   'Zoran Velagić',   'Sadržaj i nakladništvo', FALSE),
    ('selthofer', 'Josipa Selthofer','Vizualno', FALSE),
    ('hocenski',  'Ines Hocenski',   'Tehničko i autorska prava', FALSE),
    ('volner',    'Hrvoje Volner',   'Povijest', FALSE),
    ('dukic',     'Gordana Dukić',   'Statistika', FALSE),
    ('jakopec',   'Tomislav Jakopec','Pilot', TRUE)
ON CONFLICT (slug) DO NOTHING;

CREATE TABLE IF NOT EXISTS claim (
    id BIGSERIAL PRIMARY KEY,
    legacy_id BIGINT UNIQUE,
    expert_id INT REFERENCES expert(id),
    area VARCHAR(100),
    domain_name VARCHAR(255),
    url TEXT,
    claim_text TEXT NOT NULL,
    evidence_text TEXT,
    source VARCHAR(100),
    status VARCHAR(30) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','answered','withdrawn')),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_claim_expert ON claim (expert_id, status);
CREATE INDEX IF NOT EXISTS idx_claim_domain ON claim (domain_name);

CREATE TABLE IF NOT EXISTS claim_evidence (
    id BIGSERIAL PRIMARY KEY,
    claim_id BIGINT NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
    page_id BIGINT REFERENCES page(id) ON DELETE SET NULL,
    document_text_id BIGINT REFERENCES document_text(id) ON DELETE SET NULL,
    text_chunk_id BIGINT REFERENCES text_chunk(id) ON DELETE SET NULL,
    crawling_domain_id BIGINT REFERENCES crawling_domain(id) ON DELETE SET NULL,
    evidence_text TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_claim_evidence_target CHECK (
        page_id IS NOT NULL OR document_text_id IS NOT NULL OR
        text_chunk_id IS NOT NULL OR crawling_domain_id IS NOT NULL OR
        evidence_text IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_claim_evidence_claim ON claim_evidence (claim_id);

CREATE TABLE IF NOT EXISTS claim_answer (
    id BIGSERIAL PRIMARY KEY,
    claim_id BIGINT NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
    expert_id INT NOT NULL REFERENCES expert(id),
    decision VARCHAR(20) NOT NULL CHECK (decision IN ('tocno','netocno','ispravak')),
    correction_text TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_claim_answer UNIQUE (claim_id, expert_id)
);

-- 10. Prava: aplikacijska rola praprod smije pisati (dosad samo SELECT)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO praprod;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO praprod;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO praprod;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO praprod;

INSERT INTO schema_migracija (name) VALUES ('001_shema_korak1.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
