-- Tipovi dokumenata (ADR 0088): MIME tip dokumenta u bazi i
-- šifrarnik što se čime obrađuje. Deklarirani MIME već postoji
-- (page_resource.mime_type iz Content-Type zaglavlja); dodaje se
-- stvarno prepoznati MIME iz sadržaja datoteke (magic bajtovi, jer
-- poslužitelji često šalju krivi tip) i veza na šifrarnik.
-- Novi format upisuje se kao 'ceka-podrsku' dok mu se ne doda
-- podrška; tada se pali dokumenti tog tipa vraćaju u red.
CREATE TABLE IF NOT EXISTS document_type (
    id             SERIAL PRIMARY KEY,
    mime_type      VARCHAR(150) NOT NULL UNIQUE,
    extensions     VARCHAR(200),
    name_hr        VARCHAR(200),
    name_en        VARCHAR(200),
    description_hr TEXT,
    description_en TEXT,
    category       VARCHAR(50) NOT NULL DEFAULT 'ostalo',
    processor      VARCHAR(300),
    support_status VARCHAR(30) NOT NULL DEFAULT 'ceka-podrsku',
    first_seen_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE
);

-- Početni tipovi i čime se obrađuju (izvor:
-- crawler/utils/tipovi_dokumenata.py POZNATI). ON CONFLICT DO
-- NOTHING da ponovna primjena ne pregazi vlasnikove izmjene.
INSERT INTO document_type (mime_type, extensions, name_hr, name_en,
                           category, processor, support_status,
                           sort_order) VALUES
    ('application/epub+zip', 'epub', 'EPUB knjiga', 'EPUB book', 'dokument', 'zip-XML tekst', 'podrzan', 10),
    ('application/gzip', 'gz', 'gzip arhiva', 'gzip archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 20),
    ('application/msword', 'doc', 'Word dokument (stari)', 'Word document (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 30),
    ('application/octet-stream', 'bin', 'Nepoznata binarna datoteka', 'Unknown binary file', 'ostalo', 'nepoznato', 'ceka-podrsku', 40),
    ('application/pdf', 'pdf', 'PDF dokument', 'PDF document', 'dokument', 'pypdf tekst; PyMuPDF render + Tesseract/vision OCR', 'podrzan', 50),
    ('application/rtf', 'rtf', 'RTF dokument', 'RTF document', 'dokument', 'stdlib RTF tekst; LibreOffice u PDF + OCR', 'podrzan', 60),
    ('application/vnd.ms-excel', 'xls', 'Excel tablica (stara)', 'Excel spreadsheet (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 70),
    ('application/vnd.ms-powerpoint', 'ppt', 'PowerPoint prezentacija (stara)', 'PowerPoint presentation (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 80),
    ('application/vnd.oasis.opendocument.presentation', 'odp', 'OpenDocument prezentacija', 'OpenDocument presentation', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 90),
    ('application/vnd.oasis.opendocument.spreadsheet', 'ods', 'OpenDocument tablica', 'OpenDocument spreadsheet', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 100),
    ('application/vnd.oasis.opendocument.text', 'odt', 'OpenDocument tekst', 'OpenDocument text', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 110),
    ('application/vnd.openxmlformats-officedocument.presentationml.presentation', 'pptx', 'PowerPoint prezentacija', 'PowerPoint presentation', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 120),
    ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xlsx', 'Excel tablica', 'Excel spreadsheet', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 130),
    ('application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'docx', 'Word dokument', 'Word document', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 140),
    ('application/x-7z-compressed', '7z', '7z arhiva', '7z archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 150),
    ('application/x-rar-compressed', 'rar', 'RAR arhiva', 'RAR archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 160),
    ('application/xml', 'xml', 'XML dokument', 'XML document', 'dokument', 'izravno čitanje teksta', 'djelomicno', 170),
    ('application/zip', 'zip', 'ZIP arhiva', 'ZIP archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 180),
    ('image/bmp', 'bmp', 'BMP slika', 'BMP image', 'slika', 'Tesseract OCR', 'podrzan', 190),
    ('image/gif', 'gif', 'GIF slika', 'GIF image', 'slika', 'Tesseract OCR', 'podrzan', 200),
    ('image/jpeg', 'jpg jpeg', 'JPEG slika', 'JPEG image', 'slika', 'Tesseract OCR', 'podrzan', 210),
    ('image/png', 'png', 'PNG slika', 'PNG image', 'slika', 'Tesseract OCR', 'podrzan', 220),
    ('image/svg+xml', 'svg', 'SVG slika', 'SVG image', 'slika', 'tekst iz <text> elemenata, bez OCR-a', 'podrzan', 230),
    ('image/tiff', 'tif tiff', 'TIFF slika', 'TIFF image', 'slika', 'Tesseract OCR', 'podrzan', 240),
    ('image/webp', 'webp', 'WebP slika', 'WebP image', 'slika', 'Tesseract OCR', 'podrzan', 250),
    ('image/x-icon', 'ico', 'Ikona', 'Icon', 'slika', 'Tesseract OCR', 'podrzan', 260),
    ('text/csv', 'csv', 'CSV tablica', 'CSV table', 'dokument', 'izravno čitanje teksta', 'podrzan', 270),
    ('text/html', 'html htm', 'HTML stranica', 'HTML page', 'dokument', 'HTML ekstrakcija teksta', 'podrzan', 280),
    ('text/plain', 'txt', 'Običan tekst', 'Plain text', 'dokument', 'izravno čitanje teksta', 'podrzan', 290),
    ('text/xml', 'xml', 'XML dokument', 'XML document', 'dokument', 'izravno čitanje teksta', 'djelomicno', 300)
ON CONFLICT (mime_type) DO NOTHING;

ALTER TABLE page_resource
    ADD COLUMN IF NOT EXISTS detected_mime_type VARCHAR(150),
    ADD COLUMN IF NOT EXISTS document_type_id INTEGER
        REFERENCES document_type (id);

-- Postojeći deklarirani MIME tipovi koji nisu u početnom popisu
-- ulaze u šifrarnik kao 'ceka-podrsku' (ne nagađa se obrada).
INSERT INTO document_type (mime_type, category, support_status)
SELECT DISTINCT split_part(lower(mime_type), ';', 1), 'ostalo',
       'ceka-podrsku'
FROM page_resource
WHERE mime_type IS NOT NULL AND btrim(mime_type) <> ''
ON CONFLICT (mime_type) DO NOTHING;

-- Veza resursa na šifrarnik po deklariranom tipu (stvarni tip iz
-- sadržaja upisuje OCR worker pri obradi).
UPDATE page_resource pr SET document_type_id = dt.id
FROM document_type dt
WHERE pr.document_type_id IS NULL
  AND dt.mime_type = split_part(lower(pr.mime_type), ';', 1);

CREATE INDEX IF NOT EXISTS idx_page_resource_document_type
    ON page_resource (document_type_id);

GRANT SELECT, INSERT, UPDATE, DELETE ON document_type TO praprod;
GRANT USAGE, SELECT ON SEQUENCE document_type_id_seq TO praprod;
