-- W3C provjera valjanosti stranica lokalnim validatorom (Nu Html Checker,
-- bez vanjskog W3C servisa): rezultat po stranici + svaka greška zasebno
-- (vrsta html/css, tip, poruka, redak/stupac). Idempotentno.
-- page_technical_metrics.w3c_* puni se iz ovih tablica (sukladnost sheme).

BEGIN;

CREATE TABLE IF NOT EXISTS page_w3c_result (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL REFERENCES page(id) ON DELETE CASCADE,
    tool VARCHAR(100) NOT NULL DEFAULT 'vnu',
    tool_version VARCHAR(50) NOT NULL DEFAULT '',
    html_valid BOOLEAN,
    html_errors INT NOT NULL DEFAULT 0,
    html_warnings INT NOT NULL DEFAULT 0,
    css_valid BOOLEAN,
    css_errors INT NOT NULL DEFAULT 0,
    css_warnings INT NOT NULL DEFAULT 0,
    css_files INT NOT NULL DEFAULT 0,
    checked_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_page_w3c_result UNIQUE (page_id, tool, tool_version)
);
CREATE INDEX IF NOT EXISTS idx_w3c_result_valid
    ON page_w3c_result (html_valid, css_valid);

CREATE TABLE IF NOT EXISTS page_w3c_error (
    id BIGSERIAL PRIMARY KEY,
    page_w3c_result_id BIGINT NOT NULL
        REFERENCES page_w3c_result(id) ON DELETE CASCADE,
    page_id BIGINT NOT NULL REFERENCES page(id) ON DELETE CASCADE,
    kind VARCHAR(10) NOT NULL CHECK (kind IN ('html','css')),
    type VARCHAR(20) NOT NULL CHECK (type IN ('error','warning','info')),
    subtype VARCHAR(50),
    message TEXT NOT NULL,
    line_no INT,
    column_no INT,
    extract TEXT,
    resource_url TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_w3c_error_page ON page_w3c_error (page_id);
CREATE INDEX IF NOT EXISTS idx_w3c_error_kind_type
    ON page_w3c_error (kind, type);
CREATE INDEX IF NOT EXISTS idx_w3c_error_message
    ON page_w3c_error (left(message, 120));

GRANT SELECT, INSERT, UPDATE, DELETE ON page_w3c_result, page_w3c_error TO praprod;
GRANT USAGE, SELECT ON SEQUENCE page_w3c_result_id_seq,
    page_w3c_error_id_seq TO praprod;

INSERT INTO schema_migracija (name) VALUES ('003_w3c.sql')
ON CONFLICT (name) DO UPDATE SET applied_at = CURRENT_TIMESTAMP;

COMMIT;
