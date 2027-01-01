-- ADR 0112: Sigurnost preglednika kao vrsta posla pobiranja.
-- Zadano isključena; opseg kao W3C (naslovnice / sve stranice),
-- jer virus ne mora biti na početnoj stranici. Stranica se otvara
-- pravim preglednikom i prepoznaje crvena Safe Browsing obavijest;
-- uz to Safe Browsing Lookup API kad je ključ u okruženju.
-- Nalaz se označava na stranici, domena dobiva flag za brzu
-- statistiku, snimka dokaza čuva se samo za stranice s nalazom.
-- Nalaz potvrđuje voditelj prije javnog objavljivanja; javno samo
-- naziv virusa/kategorija i agregati, bez naziva domene.
-- Bez ponovnih provjera izvan pobiranja (ADR 0105). Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_browser_security BOOLEAN NOT NULL
        DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS browser_security_scope VARCHAR(20)
        NOT NULL DEFAULT 'naslovnice'
        CHECK (browser_security_scope IN ('naslovnice','sve'));

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS browser_security_flag BOOLEAN NOT NULL
        DEFAULT FALSE;

-- Šifrarnik vrsta nalaza/virusa hr/en; nova vrijednost upisuje se
-- automatski kao „čeka opis“ (obrazac ADR 0100).
CREATE TABLE IF NOT EXISTS browser_security_finding_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(60) NOT NULL UNIQUE,
    category VARCHAR(60) NOT NULL DEFAULT 'virus',
    name_hr TEXT,
    name_en TEXT,
    description_hr TEXT,
    description_en TEXT,
    description_status VARCHAR(20) NOT NULL DEFAULT 'ceka-opis'
        CHECK (description_status IN ('potpun','ceka-opis')),
    first_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    sort_order INT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- Jedan zapis provjere po stranici pobiranja. status: ok (bez
-- nalaza), nalaz, greska (završna, bez ponovnog pokušaja).
-- confirmation_status: ceka / potvrdjeno / odbijeno (voditelj).
CREATE TABLE IF NOT EXISTS page_browser_security (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL UNIQUE
        REFERENCES page(id) ON DELETE CASCADE,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'ok'
        CHECK (status IN ('ok','nalaz','greska')),
    finding_type_id BIGINT
        REFERENCES browser_security_finding_type(id)
        ON DELETE SET NULL,
    threat_name TEXT,
    method VARCHAR(40),
    evidence TEXT,
    screenshot_path TEXT,
    screenshot_hash CHAR(64),
    error TEXT,
    confirmation_status VARCHAR(20) NOT NULL DEFAULT 'ceka'
        CHECK (confirmation_status IN
               ('ceka','potvrdjeno','odbijeno')),
    confirmed_by TEXT,
    confirmed_at TIMESTAMP WITH TIME ZONE,
    checked_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_page_browser_security_cd
    ON page_browser_security (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_page_browser_security_status
    ON page_browser_security (status, confirmation_status);

INSERT INTO browser_security_finding_type
    (code, category, name_hr, name_en, description_hr,
     description_en, description_status, sort_order)
VALUES
 ('malware','virus','Zlonamjerni softver (malware)',
  'Malware',
  'Stranica sadrži ili nudi zlonamjerni softver; preglednik '
  'prikazuje crvenu obavijest o opasnosti.',
  'The page contains or offers malware; the browser shows a '
  'red danger warning.','potpun',10),
 ('phishing','virus','Krađa podataka (phishing)','Phishing',
  'Stranica oponaša poznatu uslugu i traži lozinke ili druge '
  'osjetljive podatke.',
  'The page imitates a known service and asks for passwords '
  'or other sensitive data.','potpun',20),
 ('unwanted_software','virus','Neželjeni softver',
  'Unwanted software',
  'Stranica nudi softver koji mijenja postavke ili se '
  'ponaša neočekivano.',
  'The page offers software that changes settings or '
  'behaves unexpectedly.','potpun',30),
 ('social_engineering','virus','Društveni inženjering',
  'Social engineering',
  'Stranica zavarava posjetitelja da preuzme softver ili '
  'otkrije podatke.',
  'The page tricks visitors into downloading software or '
  'revealing data.','potpun',40),
 ('harmful_download','virus','Štetno preuzimanje',
  'Harmful download',
  'Preuzimanje sa stranice preglednik označava kao opasno.',
  'A download from the page is flagged as dangerous by '
  'the browser.','potpun',50),
 ('deceptive','virus','Zavaravajuća stranica','Deceptive site',
  'Preglednik stranicu označava kao zavaravajuću.',
  'The browser flags the site as deceptive.','potpun',60),
 ('unknown','virus','Nepoznata prijetnja','Unknown threat',
  'Preglednik je prikazao obavijest o opasnosti, ali vrsta '
  'prijetnje nije prepoznata.',
  'The browser showed a danger warning, but the threat '
  'type was not recognised.','potpun',90)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    browser_security_finding_type, page_browser_security
    TO praprod;
GRANT USAGE, SELECT ON SEQUENCE
    browser_security_finding_type_id_seq,
    page_browser_security_id_seq TO praprod;
