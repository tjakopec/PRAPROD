-- ADR 0095: šifrarnik vrsta W3C grešaka.
-- Svaka greška validatora pripada jednoj vrsti (normalizirani
-- predložak poruke) s nazivom, opisom kada se događa i najčešćim
-- rješenjem na hr/en (edukativna komponenta). Nova vrsta upisuje
-- se automatski (api/w3c_greske.py), opis se dopunjuje u
-- Šifrarnicima. Idempotentno, bez DROP-a podataka.
CREATE TABLE IF NOT EXISTS w3c_error_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(120) NOT NULL UNIQUE,
    kind VARCHAR(10) NOT NULL CHECK (kind IN ('html','css')),
    type VARCHAR(20) NOT NULL CHECK (type IN ('error','warning','info')),
    message_template TEXT NOT NULL,
    name_hr TEXT,
    name_en TEXT,
    description_hr TEXT,
    description_en TEXT,
    solution_hr TEXT,
    solution_en TEXT,
    description_status VARCHAR(20) NOT NULL DEFAULT 'ceka-opis'
        CHECK (description_status IN ('potpun','ceka-opis')),
    first_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS idx_w3c_error_type_kind_type
    ON w3c_error_type (kind, type);

ALTER TABLE page_w3c_error
    ADD COLUMN IF NOT EXISTS error_type_id BIGINT
    REFERENCES w3c_error_type(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_w3c_error_type
    ON page_w3c_error (error_type_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON w3c_error_type TO praprod;
GRANT USAGE, SELECT ON SEQUENCE w3c_error_type_id_seq TO praprod;
