-- Uloge operatera (ADR 0080): voditelj projekta ima sve ovlasti i
-- upravlja ostalim operaterima; ostali su predmetni stručnjaci,
-- asistenti i administrativno osoblje. Uloga je šifrarnik s popisom
-- ovlasti (permissions, JSON popis kodova ovlasti), operater je
-- postojeća tablica expert proširena ulogom i podacima za prijavu.
-- Program „Operateri“ u sustavu uređuje oboje; promjene se bilježe
-- u upravljanje_log.
CREATE TABLE IF NOT EXISTS operator_role (
    id             SERIAL PRIMARY KEY,
    code           VARCHAR(50) NOT NULL UNIQUE,
    name_hr        VARCHAR(150) NOT NULL,
    name_en        VARCHAR(150),
    description_hr TEXT,
    description_en TEXT,
    permissions    JSONB NOT NULL DEFAULT '[]'::jsonb,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Početne uloge i ovlasti (odluka vlasnika 2026-12-31). ON CONFLICT
-- DO NOTHING da ponovna primjena ne pregazi vlasnikove izmjene.
INSERT INTO operator_role (code, name_hr, name_en, description_hr,
                           description_en, permissions, sort_order) VALUES
    ('voditelj', 'Voditelj projekta', 'Project lead',
     'Sve ovlasti: upravljanje operaterima i ulogama, pobiranja, '
     'brisanje, šifrarnici, poslužitelj.',
     'All permissions: managing operators and roles, crawlings, '
     'deletion, code lists, server.',
     '["sve"]'::jsonb, 10),
    ('strucnjak', 'Predmetni stručnjak', 'Subject expert',
     'Tvrdnje svog područja, pregled podataka, RAG pretraga, izvoz.',
     'Claims in their area, data overview, RAG search, export.',
     '["pregled", "tvrdnje", "rag", "izvoz"]'::jsonb, 20),
    ('asistent', 'Asistent', 'Assistant',
     'Pregled, tvrdnje po dodjeli, priprema pobiranja (nacrt) bez '
     'pokretanja i brisanja.',
     'Overview, assigned claims, preparing crawlings (draft) without '
     'starting or deleting them.',
     '["pregled", "tvrdnje", "priprema_pobiranja"]'::jsonb, 30),
    ('administrativno', 'Administrativno osoblje', 'Administrative staff',
     'Pregled, statistika i izvještaji, izvoz, javni dio; bez '
     'tehničkih postavki.',
     'Overview, statistics and reports, export, public part; no '
     'technical settings.',
     '["pregled", "izvjestaji", "izvoz"]'::jsonb, 40)
ON CONFLICT (code) DO NOTHING;

ALTER TABLE expert
    ADD COLUMN IF NOT EXISTS role_code VARCHAR(50)
        REFERENCES operator_role (code),
    ADD COLUMN IF NOT EXISTS title VARCHAR(150),
    ADD COLUMN IF NOT EXISTS email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS ldap_uid VARCHAR(100);

-- Suradnici koji dosad nisu bili operateri sustava (popis na
-- početnoj stranici): asistentica i administrativna podrška.
INSERT INTO expert (slug, full_name, area, is_admin, role_code) VALUES
    ('begovic', 'Nikolina Begović', 'Asistentica', FALSE, 'asistent'),
    ('erzic', 'Bruno Eržić', 'Administrativna podrška', FALSE,
     'administrativno')
ON CONFLICT (slug) DO NOTHING;

-- Postojeći operateri dobivaju ulogu samo ako je još nemaju, da
-- ponovna primjena migracije ne pregazi vlasnikove izmjene.
UPDATE expert SET role_code = 'voditelj'
WHERE slug = 'jakopec' AND role_code IS NULL;
UPDATE expert SET role_code = 'strucnjak'
WHERE slug IN ('hasenay', 'horvat', 'velagic', 'selthofer', 'hocenski',
               'volner', 'dukic')
  AND role_code IS NULL;
UPDATE expert SET role_code = 'strucnjak' WHERE role_code IS NULL;

-- is_admin ostaje usklađen s ulogom voditelja (stari kod ga čita).
UPDATE expert SET is_admin = (role_code = 'voditelj');

GRANT SELECT, INSERT, UPDATE, DELETE ON operator_role TO praprod;
GRANT USAGE, SELECT ON SEQUENCE operator_role_id_seq TO praprod;
