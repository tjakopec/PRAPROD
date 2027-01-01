-- ADR 0126: održivost i performanse (Green Web) kao vrsta posla
-- pobiranja, zadano isključena. Težina naslovnice iz već pobranih
-- resursa (bez dodatnog dohvata, cilj 150.000 domena), procjena
-- CO2 po Sustainable Web Design Modelu v4 (0,300 kWh/GB x 494 g
-- CO2e/kWh, ocjena A+..F; zeleni hosting 0,245 kWh/GB), moderni
-- formati (WebP/AVIF, WOFF2), kompresija (Brotli/Zstd/gzip) i
-- zeleni hosting iz lokalnog Green Web Foundation skupa ako
-- postoji na stroju (bez API poziva po domeni; bez skupa
-- rezultat je „nepoznato“, nikad lažno fosilni hosting).
-- Procjena, ne mjerenje. Šifrarnik nalaza hr/en, nova vrijednost
-- automatski „čeka opis“. Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_green_web BOOLEAN NOT NULL
        DEFAULT FALSE;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS green_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS green_error TEXT;

CREATE TABLE IF NOT EXISTS green_finding_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(80) NOT NULL UNIQUE,
    category VARCHAR(30) NOT NULL DEFAULT 'tezina'
        CHECK (category IN ('tezina','formati','kompresija',
                            'hosting','ostalo')),
    severity VARCHAR(20) NOT NULL DEFAULT 'info'
        CHECK (severity IN ('kritično','upozorenje','dobro','info')),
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

CREATE TABLE IF NOT EXISTS domain_green_finding (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    finding_type_id BIGINT NOT NULL
        REFERENCES green_finding_type(id) ON DELETE CASCADE,
    value TEXT NOT NULL DEFAULT '',
    value_num DOUBLE PRECISION,
    evidence TEXT,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, finding_type_id, value)
);
CREATE INDEX IF NOT EXISTS idx_domain_green_finding_cd
    ON domain_green_finding (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_green_finding_type
    ON domain_green_finding (finding_type_id);

INSERT INTO green_finding_type
    (code, category, severity, name_hr, name_en, description_hr,
     description_en, solution_hr, solution_en, description_status,
     sort_order)
VALUES
 ('tezina-stranice','tezina','info','Težina naslovnice',
  'Homepage weight',
  'Ukupno preneseni bajtovi naslovnice (HTML i resursi) pri prvom posjetu bez predmemorije, iz već pobranih podataka.',
  'Total transferred homepage bytes (HTML and resources) on a first uncached visit, from already crawled data.',
  'Smanjiti najteže resurse (slike, skripte, fontovi) i broj zahtjeva.',
  'Reduce the heaviest resources (images, scripts, fonts) and the number of requests.',
  'potpun',10),
 ('broj-zahtjeva','tezina','info','Broj zahtjeva','Number of requests',
  'Broj resursa naslovnice zajedno s HTML-om.',
  'Number of homepage resources including the HTML.',
  'Objediniti i ukloniti nepotrebne resurse.',
  'Bundle and remove unnecessary resources.','potpun',20),
 ('co2-procjena','tezina','info','Procjena CO2 po posjeti',
  'Estimated CO2 per visit',
  'Procjena po Sustainable Web Design Modelu v4: bajtovi / 1e9 x 0,300 kWh/GB x 494 g CO2e/kWh (zeleni hosting 0,245 kWh/GB). Procjena, ne mjerenje.',
  'Estimate by the Sustainable Web Design Model v4: bytes / 1e9 x 0.300 kWh/GB x 494 g CO2e/kWh (green hosting 0.245 kWh/GB). An estimate, not a measurement.',
  'Smanjiti težinu stranice; zeleni hosting poništava samo operativni dio podatkovnih centara.',
  'Reduce page weight; green hosting removes only the data-centre operational share.',
  'potpun',30),
 ('ocjena-ugljika','tezina','info','Ocjena ugljika (A+ do F)',
  'Carbon rating (A+ to F)',
  'SWD v4 digital carbon rating prema g CO2e po posjeti: A+ do 0,040, A do 0,079, B do 0,145, C do 0,209, D do 0,278, E do 0,359, F iznad.',
  'SWD v4 digital carbon rating by g CO2e per visit: A+ up to 0.040, A up to 0.079, B up to 0.145, C up to 0.209, D up to 0.278, E up to 0.359, F above.',
  'Ciljati barem ocjenu B (do oko 0,98 MB) smanjenjem težine.',
  'Aim for at least a B rating (up to about 0.98 MB) by reducing weight.',
  'potpun',40),
 ('tezina-velika','tezina','upozorenje','Naslovnica teža od polovice weba',
  'Homepage heavier than half the web',
  'Ocjena F po SWD v4: više od 0,359 g CO2e po posjeti, odnosno preko oko 2,42 MB.',
  'SWD v4 rating F: more than 0.359 g CO2e per visit, i.e. over about 2.42 MB.',
  'Optimizirati slike (WebP/AVIF, dimenzije), skripte i fontove; ukloniti nepotrebne resurse.',
  'Optimise images (WebP/AVIF, dimensions), scripts and fonts; remove unnecessary resources.',
  'potpun',50),
 ('resursi-html','tezina','info','HTML','HTML',
  'Broj i bajtovi HTML dokumenta naslovnice.',
  'Count and bytes of the homepage HTML document.',
  'Smanjiti ugrađeni CSS/JS i ponavljajući HTML šum.',
  'Reduce inline CSS/JS and repeating HTML noise.','potpun',60),
 ('resursi-js','tezina','info','JavaScript','JavaScript',
  'Broj i bajtovi skripti naslovnice.',
  'Count and bytes of homepage scripts.',
  'Ukloniti nepotrebne biblioteke, odgoditi učitavanje (defer/lazy).',
  'Remove unnecessary libraries, defer loading.','potpun',70),
 ('resursi-css','tezina','info','CSS','CSS',
  'Broj i bajtovi stilova naslovnice.',
  'Count and bytes of homepage stylesheets.',
  'Ukloniti nekorišteni CSS i objediniti datoteke.',
  'Remove unused CSS and bundle files.','potpun',80),
 ('resursi-slike','tezina','info','Slike','Images',
  'Broj i bajtovi slika naslovnice.',
  'Count and bytes of homepage images.',
  'WebP/AVIF, točne dimenzije i lijeno učitavanje.',
  'WebP/AVIF, exact dimensions and lazy loading.','potpun',90),
 ('resursi-fontovi','tezina','info','Fontovi','Fonts',
  'Broj i bajtovi fontova naslovnice.',
  'Count and bytes of homepage fonts.',
  'WOFF2, podskup znakova (subset) i manje rezova.',
  'WOFF2, character subsetting and fewer weights.','potpun',100),
 ('resursi-ostalo','tezina','info','Ostali resursi','Other resources',
  'Broj i bajtovi ostalih resursa naslovnice.',
  'Count and bytes of other homepage resources.',
  'Provjeriti jesu li svi potrebni na naslovnici.',
  'Check whether all are needed on the homepage.','potpun',110),
 ('slike-moderni-formati','formati','info',
  'Udio modernih formata slika','Modern image format share',
  'Udio WebP/AVIF slika naslovnice po broju i bajtovima (broj je postotak bajtova).',
  'Share of WebP/AVIF homepage images by count and bytes (the number is the byte percentage).',
  'Pretvoriti JPEG/PNG slike u WebP ili AVIF.',
  'Convert JPEG/PNG images to WebP or AVIF.','potpun',120),
 ('slike-bez-modernog-formata','formati','upozorenje',
  'Nijedna slika nije WebP/AVIF','No image is WebP/AVIF',
  'Sve slike naslovnice u starijim su formatima (JPEG/PNG/GIF).',
  'All homepage images use older formats (JPEG/PNG/GIF).',
  'Poslužiti slike kao WebP/AVIF uz pričuvu za starije preglednike.',
  'Serve images as WebP/AVIF with a fallback for older browsers.',
  'potpun',130),
 ('fontovi-woff2','formati','info','Udio WOFF2 fontova',
  'WOFF2 font share',
  'Udio WOFF2 fontova naslovnice po broju i bajtovima (broj je postotak bajtova).',
  'Share of WOFF2 homepage fonts by count and bytes (the number is the byte percentage).',
  'Poslužiti fontove kao WOFF2 s podskupom znakova.',
  'Serve fonts as WOFF2 with character subsetting.','potpun',140),
 ('kompresija-brotli','kompresija','dobro','Brotli kompresija',
  'Brotli compression',
  'Broj tekstualnih resursa posluženih s Brotli kompresijom (Content-Encoding: br).',
  'Number of text resources served with Brotli compression (Content-Encoding: br).',
  'Nije potrebna radnja.','No action needed.','potpun',150),
 ('kompresija-zstd','kompresija','dobro','Zstd kompresija',
  'Zstd compression',
  'Broj tekstualnih resursa posluženih sa Zstd kompresijom.',
  'Number of text resources served with Zstd compression.',
  'Nije potrebna radnja.','No action needed.','potpun',160),
 ('kompresija-gzip','kompresija','info','gzip kompresija',
  'gzip compression',
  'Broj tekstualnih resursa posluženih s gzip/deflate kompresijom.',
  'Number of text resources served with gzip/deflate compression.',
  'Po mogućnosti uključiti Brotli za manji prijenos.',
  'Enable Brotli where possible for smaller transfer.','potpun',170),
 ('kompresija-bez','kompresija','info','Bez kompresije',
  'No compression',
  'Broj tekstualnih resursa bez Content-Encoding kompresije.',
  'Number of text resources without Content-Encoding compression.',
  'Uključiti Brotli ili gzip na poslužitelju/CDN-u.',
  'Enable Brotli or gzip on the server/CDN.','potpun',180),
 ('kompresija-nepoznata','kompresija','info','Nepoznata kompresija',
  'Unknown compression',
  'Broj tekstualnih resursa s neprepoznatom Content-Encoding vrijednošću.',
  'Number of text resources with an unrecognised Content-Encoding value.',
  'Provjeriti konfiguraciju poslužitelja.',
  'Check the server configuration.','potpun',190),
 ('kompresija-nema','kompresija','upozorenje',
  'Nijedan tekstualni resurs nije komprimiran',
  'No text resource is compressed',
  'HTML, CSS i JS poslužuju se bez kompresije, pa se prenosi više bajtova nego što treba.',
  'HTML, CSS and JS are served uncompressed, transferring more bytes than needed.',
  'Uključiti Brotli (ili gzip) za tekstualne resurse.',
  'Enable Brotli (or gzip) for text resources.','potpun',200),
 ('zeleni-hosting','hosting','dobro','Zeleni hosting potvrđen',
  'Green hosting confirmed',
  'Pružatelj (ASN) nalazi se u lokalnom Green Web Foundation skupu podataka; CO2 procjena koristi stopu 0,245 kWh/GB.',
  'The provider (ASN) is in the local Green Web Foundation dataset; the CO2 estimate uses 0.245 kWh/GB.',
  'Nije potrebna radnja.','No action needed.','potpun',210),
 ('zeleni-hosting-nije-potvrdjen','hosting','info',
  'Zeleni hosting nije potvrđen','Green hosting not confirmed',
  'Pružatelj (ASN) nije pronađen u lokalnom zelenom skupu; to nije dokaz fosilnog hostinga.',
  'The provider (ASN) was not found in the local green dataset; this is not proof of fossil hosting.',
  'Provjeriti kod pružatelja i po potrebi ga prijaviti Green Web Foundationu.',
  'Check with the provider and submit it to the Green Web Foundation if applicable.',
  'potpun',220),
 ('zeleni-hosting-nepoznat','hosting','info',
  'Zeleni hosting nepoznat','Green hosting unknown',
  'Na stroju nema lokalnog Green Web Foundation skupa podataka, pa se zeleni hosting ne može utvrditi; ne prikazuje se kao fosilni.',
  'No local Green Web Foundation dataset is present on the machine, so green hosting cannot be determined; it is not shown as fossil.',
  'Staviti lokalni skup podataka na stroj (bez API poziva po domeni).',
  'Place the local dataset on the machine (no per-domain API calls).',
  'potpun',230)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON green_finding_type,
    domain_green_finding TO praprod;
GRANT USAGE, SELECT ON SEQUENCE green_finding_type_id_seq,
    domain_green_finding_id_seq TO praprod;
