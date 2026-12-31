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
    ('application/font-woff', 'woff', 'WOFF font', 'WOFF font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 20),
    ('application/font-woff2', 'woff2', 'WOFF2 font', 'WOFF2 font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 30),
    ('application/gzip', 'gz', 'gzip arhiva', 'gzip archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 40),
    ('application/javascript', 'js', 'JavaScript', 'JavaScript', 'ostalo', 'resurs stranice, ne dokument', 'djelomicno', 50),
    ('application/json', 'json', 'JSON podaci', 'JSON data', 'ostalo', 'izravno čitanje teksta', 'djelomicno', 60),
    ('application/manifest+json', 'webmanifest', 'Web manifest', 'Web manifest', 'ostalo', 'resurs stranice, ne dokument', 'djelomicno', 70),
    ('application/msword', 'doc', 'Word dokument (stari)', 'Word document (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 80),
    ('application/octet-stream', 'bin', 'Nepoznata binarna datoteka', 'Unknown binary file', 'ostalo', 'nepoznato', 'ceka-podrsku', 90),
    ('application/pdf', 'pdf', 'PDF dokument', 'PDF document', 'dokument', 'pypdf tekst; PyMuPDF render + Tesseract/vision OCR', 'podrzan', 100),
    ('application/rar', 'rar', 'RAR arhiva', 'RAR archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 110),
    ('application/rss+xml', 'rss', 'RSS kanal', 'RSS feed', 'dokument', 'izravno čitanje teksta', 'djelomicno', 120),
    ('application/rtf', 'rtf', 'RTF dokument', 'RTF document', 'dokument', 'stdlib RTF tekst; LibreOffice u PDF + OCR', 'podrzan', 130),
    ('application/vnd.ms-excel', 'xls', 'Excel tablica (stara)', 'Excel spreadsheet (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 140),
    ('application/vnd.ms-powerpoint', 'ppt', 'PowerPoint prezentacija (stara)', 'PowerPoint presentation (legacy)', 'dokument', 'LibreOffice u PDF + OCR', 'podrzan', 150),
    ('application/vnd.oasis.opendocument.presentation', 'odp', 'OpenDocument prezentacija', 'OpenDocument presentation', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 160),
    ('application/vnd.oasis.opendocument.spreadsheet', 'ods', 'OpenDocument tablica', 'OpenDocument spreadsheet', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 170),
    ('application/vnd.oasis.opendocument.text', 'odt', 'OpenDocument tekst', 'OpenDocument text', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 180),
    ('application/vnd.openxmlformats-officedocument.presentationml.presentation', 'pptx', 'PowerPoint prezentacija', 'PowerPoint presentation', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 190),
    ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xlsx', 'Excel tablica', 'Excel spreadsheet', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 200),
    ('application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'docx', 'Word dokument', 'Word document', 'dokument', 'zip-XML tekst; LibreOffice u PDF + OCR', 'podrzan', 210),
    ('application/vnd.rar', 'rar', 'RAR arhiva', 'RAR archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 220),
    ('application/x-7z-compressed', '7z', '7z arhiva', '7z archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 230),
    ('application/x-javascript', 'js', 'JavaScript', 'JavaScript', 'ostalo', 'resurs stranice, ne dokument', 'djelomicno', 240),
    ('application/x-rar-compressed', 'rar', 'RAR arhiva', 'RAR archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 250),
    ('application/x-shockwave-flash', 'swf', 'Flash (zastarjelo)', 'Flash (obsolete)', 'ostalo', 'zastarjela tehnologija, bez čitača', 'nepodrzan', 260),
    ('application/xml', 'xml', 'XML dokument', 'XML document', 'dokument', 'izravno čitanje teksta', 'djelomicno', 270),
    ('application/zip', 'zip', 'ZIP arhiva', 'ZIP archive', 'arhiva', 'raspakiravanje arhive', 'ceka-podrsku', 280),
    ('audio/mpeg', 'mp3', 'MP3 zvuk', 'MP3 audio', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 290),
    ('font/ttf', 'ttf', 'TrueType font', 'TrueType font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 300),
    ('font/woff', 'woff', 'WOFF font', 'WOFF font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 310),
    ('font/woff2', 'woff2', 'WOFF2 font', 'WOFF2 font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 320),
    ('image/avif', 'avif', 'AVIF slika', 'AVIF image', 'slika', 'Tesseract OCR (ovisno o PIL podršci)', 'djelomicno', 330),
    ('image/bmp', 'bmp', 'BMP slika', 'BMP image', 'slika', 'Tesseract OCR', 'podrzan', 340),
    ('image/gif', 'gif', 'GIF slika', 'GIF image', 'slika', 'Tesseract OCR', 'podrzan', 350),
    ('image/jpeg', 'jpg jpeg', 'JPEG slika', 'JPEG image', 'slika', 'Tesseract OCR', 'podrzan', 360),
    ('image/jpg', 'jpg', 'JPEG slika', 'JPEG image', 'slika', 'Tesseract OCR', 'podrzan', 370),
    ('image/png', 'png', 'PNG slika', 'PNG image', 'slika', 'Tesseract OCR', 'podrzan', 380),
    ('image/svg+xml', 'svg', 'SVG slika', 'SVG image', 'slika', 'tekst iz <text> elemenata, bez OCR-a', 'podrzan', 390),
    ('image/tiff', 'tif tiff', 'TIFF slika', 'TIFF image', 'slika', 'Tesseract OCR', 'podrzan', 400),
    ('image/vnd.microsoft.icon', 'ico', 'Ikona', 'Icon', 'slika', 'Tesseract OCR', 'podrzan', 410),
    ('image/webp', 'webp', 'WebP slika', 'WebP image', 'slika', 'Tesseract OCR', 'podrzan', 420),
    ('image/x-icon', 'ico', 'Ikona', 'Icon', 'slika', 'Tesseract OCR', 'podrzan', 430),
    ('text/css', 'css', 'CSS stil', 'CSS stylesheet', 'ostalo', 'resurs stranice, ne dokument', 'djelomicno', 440),
    ('text/csv', 'csv', 'CSV tablica', 'CSV table', 'dokument', 'izravno čitanje teksta', 'podrzan', 450),
    ('text/html', 'html htm', 'HTML stranica', 'HTML page', 'dokument', 'HTML ekstrakcija teksta', 'podrzan', 460),
    ('text/javascript', 'js', 'JavaScript', 'JavaScript', 'ostalo', 'resurs stranice, ne dokument', 'djelomicno', 470),
    ('text/plain', 'txt', 'Običan tekst', 'Plain text', 'dokument', 'izravno čitanje teksta', 'podrzan', 480),
    ('text/xml', 'xml', 'XML dokument', 'XML document', 'dokument', 'izravno čitanje teksta', 'djelomicno', 490),
    ('video/mp4', 'mp4', 'MP4 video', 'MP4 video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 500),
    ('video/ogg', 'ogv', 'Ogg video', 'Ogg video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 510),
    ('video/quicktime', 'mov', 'QuickTime video', 'QuickTime video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 520),
    ('video/webm', 'webm', 'WebM video', 'WebM video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 530),
    ('video/x-matroska', 'mkv', 'Matroska video', 'Matroska video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 540),
    ('video/x-msvideo', 'avi', 'AVI video', 'AVI video', 'ostalo', 'transkripcija govora (buduća podrška)', 'ceka-podrsku', 550),
    ('x-font/woff', 'woff', 'WOFF font', 'WOFF font', 'ostalo', 'font, ne obrađuje se', 'nepodrzan', 560)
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
