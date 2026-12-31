-- ADR 0100: dodatne analize kao vrste poslova pobiranja:
-- semantika i licence, sigurnost i privatnost, graf poveznica.
-- Sve tri su opcije na pobiranju (zadano isključene), analiza je
-- lokalna nad već pobranim HTML-om/zaglavljima/resursima/poveznicama
-- bez novog dohvata i bez arhiviranja sadržaja (bez WARC-a; dokaz su
-- hashovi i metapodaci). Šifrarnici hr/en, nova vrijednost upisuje
-- se automatski i dopunjuje u Šifrarnicima. Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_semantics BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS job_security_privacy BOOLEAN NOT NULL
        DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS job_link_graph BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS semantics_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS security_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS link_graph_checked_at
        TIMESTAMP WITH TIME ZONE;

-- Šifrarnik semantičkih tipova i licenci: kategorija razlikuje
-- Schema.org tip, licencu, trajni identifikator, jezik, feed i API.
CREATE TABLE IF NOT EXISTS semantic_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(160) NOT NULL UNIQUE,
    category VARCHAR(30) NOT NULL DEFAULT 'tip'
        CHECK (category IN ('tip','licenca','identifikator','jezik',
                            'feed','api','ostalo')),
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

CREATE TABLE IF NOT EXISTS domain_semantic_finding (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    semantic_type_id BIGINT NOT NULL
        REFERENCES semantic_type(id) ON DELETE CASCADE,
    value TEXT NOT NULL DEFAULT '',
    evidence TEXT,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, semantic_type_id, value)
);
CREATE INDEX IF NOT EXISTS idx_domain_semantic_finding_cd
    ON domain_semantic_finding (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_semantic_finding_type
    ON domain_semantic_finding (semantic_type_id);

-- Šifrarnik vrsta sigurnosnih/privatnosnih nalaza: opis kada se
-- događa i najčešće rješenje hr/en (edukativno, kao W3C ADR 0095).
CREATE TABLE IF NOT EXISTS security_finding_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(80) NOT NULL UNIQUE,
    category VARCHAR(30) NOT NULL DEFAULT 'zaglavlje'
        CHECK (category IN ('zaglavlje','kolacic','sadrzaj','obrazac',
                            'biblioteka','privatnost','ostalo')),
    severity VARCHAR(20) NOT NULL DEFAULT 'upozorenje'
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

CREATE TABLE IF NOT EXISTS domain_security_finding (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    finding_type_id BIGINT NOT NULL
        REFERENCES security_finding_type(id) ON DELETE CASCADE,
    value TEXT NOT NULL DEFAULT '',
    evidence TEXT,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, finding_type_id, value)
);
CREATE INDEX IF NOT EXISTS idx_domain_security_finding_cd
    ON domain_security_finding (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_security_finding_type
    ON domain_security_finding (finding_type_id);

-- Šifrarnik trećih usluga (analitika, oglasi, karte, video...).
CREATE TABLE IF NOT EXISTS third_party_service (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(80) NOT NULL UNIQUE,
    name_hr TEXT,
    name_en TEXT,
    category VARCHAR(40) NOT NULL DEFAULT 'ostalo',
    host_pattern TEXT,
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

CREATE TABLE IF NOT EXISTS domain_third_party (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    service_id BIGINT NOT NULL
        REFERENCES third_party_service(id) ON DELETE CASCADE,
    host TEXT NOT NULL DEFAULT '',
    resource_count INT NOT NULL DEFAULT 1,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, service_id, host)
);
CREATE INDEX IF NOT EXISTS idx_domain_third_party_cd
    ON domain_third_party (crawling_domain_id);

-- Šifrarnik relacija poveznica i bridovi grafa poveznica.
-- Čvor je domena/poddomena pobiranja ili vanjski host; brid je
-- agregat poveznica s brojem. Nazivi domena samo u sustavu, javno
-- samo agregati bez naziva (odluka vlasnika 2026-12-31).
CREATE TABLE IF NOT EXISTS link_relation (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(60) NOT NULL UNIQUE,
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

CREATE TABLE IF NOT EXISTS domain_link_edge (
    id BIGSERIAL PRIMARY KEY,
    crawling_id INT NOT NULL
        REFERENCES crawling(id) ON DELETE CASCADE,
    source_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    target_host TEXT NOT NULL,
    target_domain_id BIGINT
        REFERENCES crawling_domain(id) ON DELETE SET NULL,
    relation_id BIGINT
        REFERENCES link_relation(id) ON DELETE SET NULL,
    link_count INT NOT NULL DEFAULT 1,
    is_external BOOLEAN NOT NULL DEFAULT TRUE,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source_domain_id, target_host, relation_id)
);
CREATE INDEX IF NOT EXISTS idx_domain_link_edge_crawling
    ON domain_link_edge (crawling_id);
CREATE INDEX IF NOT EXISTS idx_domain_link_edge_source
    ON domain_link_edge (source_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_link_edge_target
    ON domain_link_edge (target_host);

-- Početni šifrarnik sigurnosnih nalaza (ručni opisi hr/en).
INSERT INTO security_finding_type
    (code, category, severity, name_hr, name_en, description_hr,
     description_en, solution_hr, solution_en, description_status,
     sort_order)
VALUES
 ('bez-hsts','zaglavlje','upozorenje','Nema HSTS zaglavlja',
  'Missing HSTS header',
  'Poslužitelj ne šalje Strict-Transport-Security, pa preglednik prvi posjet može napraviti preko HTTP-a.',
  'The server sends no Strict-Transport-Security, so the first visit may go over HTTP.',
  'Dodati Strict-Transport-Security s dugim max-age i includeSubDomains.',
  'Add Strict-Transport-Security with a long max-age and includeSubDomains.',
  'potpun',10),
 ('bez-csp','zaglavlje','upozorenje','Nema CSP zaglavlja',
  'Missing CSP header',
  'Bez Content-Security-Policy preglednik ne ograničava izvore skripti i stilova.',
  'Without Content-Security-Policy the browser does not restrict script and style sources.',
  'Uvesti CSP, prvo u report-only načinu, pa pooštriti.',
  'Introduce CSP, first in report-only mode, then tighten it.',
  'potpun',20),
 ('bez-x-content-type-options','zaglavlje','info',
  'Nema X-Content-Type-Options','Missing X-Content-Type-Options',
  'Preglednik može nagađati MIME tip resursa.',
  'The browser may sniff the MIME type of resources.',
  'Dodati X-Content-Type-Options: nosniff.',
  'Add X-Content-Type-Options: nosniff.','potpun',30),
 ('bez-referrer-policy','zaglavlje','info','Nema Referrer-Policy',
  'Missing Referrer-Policy',
  'Puni URL stranice može curiti trećim stranama u Referer zaglavlju.',
  'The full page URL may leak to third parties in the Referer header.',
  'Dodati Referrer-Policy: strict-origin-when-cross-origin.',
  'Add Referrer-Policy: strict-origin-when-cross-origin.','potpun',40),
 ('bez-permissions-policy','zaglavlje','info',
  'Nema Permissions-Policy','Missing Permissions-Policy',
  'Značajke preglednika (kamera, mikrofon, lokacija) nisu ograničene.',
  'Browser features (camera, microphone, location) are not restricted.',
  'Dodati Permissions-Policy s onemogućenim nepotrebnim značajkama.',
  'Add Permissions-Policy disabling unneeded features.','potpun',50),
 ('bez-zastite-okvira','zaglavlje','upozorenje',
  'Nema zaštite od učitavanja u okvir','No framing protection',
  'Stranica se može ugraditi u tuđi okvir (clickjacking).',
  'The page can be embedded in a foreign frame (clickjacking).',
  'Dodati X-Frame-Options ili CSP frame-ancestors.',
  'Add X-Frame-Options or CSP frame-ancestors.','potpun',60),
 ('mijesani-sadrzaj','sadrzaj','kritično','Miješani sadržaj',
  'Mixed content',
  'HTTPS stranica učitava resurse preko HTTP-a.',
  'An HTTPS page loads resources over HTTP.',
  'Sve resurse poslužiti preko HTTPS-a.',
  'Serve all resources over HTTPS.','potpun',70),
 ('bez-sri','sadrzaj','info','Vanjski resurs bez SRI-ja',
  'External resource without SRI',
  'Skripta ili stil s tuđeg hosta učitava se bez Subresource Integrity provjere.',
  'A script or style from a foreign host loads without Subresource Integrity.',
  'Dodati integrity i crossorigin atribute ili resurs poslužiti lokalno.',
  'Add integrity and crossorigin attributes or serve the resource locally.',
  'potpun',80),
 ('kolacic-bez-secure','kolacic','upozorenje',
  'Kolačić bez Secure oznake','Cookie without Secure flag',
  'Kolačić se može poslati i preko HTTP-a. Vrijednost kolačića se ne pohranjuje.',
  'The cookie may also be sent over HTTP. The cookie value is not stored.',
  'Postaviti Secure oznaku na kolačić.',
  'Set the Secure flag on the cookie.','potpun',90),
 ('kolacic-bez-httponly','kolacic','info',
  'Kolačić bez HttpOnly oznake','Cookie without HttpOnly flag',
  'Kolačiću može pristupiti JavaScript. Vrijednost kolačića se ne pohranjuje.',
  'JavaScript can access the cookie. The cookie value is not stored.',
  'Za sesijske kolačiće postaviti HttpOnly.',
  'Set HttpOnly on session cookies.','potpun',100),
 ('kolacic-bez-samesite','kolacic','info',
  'Kolačić bez SameSite oznake','Cookie without SameSite flag',
  'Kolačić se šalje i u zahtjevima s drugih mrežnih mjesta.',
  'The cookie is also sent in cross-site requests.',
  'Postaviti SameSite=Lax ili Strict.',
  'Set SameSite=Lax or Strict.','potpun',110),
 ('obrazac-prijava-http','obrazac','kritično',
  'Obrazac prijave preko HTTP-a','Login form over HTTP',
  'Obrazac s poljem lozinke šalje se na HTTP adresu.',
  'A form with a password field submits to an HTTP address.',
  'Obrazac i stranicu poslužiti samo preko HTTPS-a.',
  'Serve the form and the page over HTTPS only.','potpun',120),
 ('zastarjela-biblioteka','biblioteka','upozorenje',
  'Zastarjela JavaScript biblioteka','Outdated JavaScript library',
  'Naslovnica učitava staru verziju poznate biblioteke bez sigurnosne podrške.',
  'The homepage loads an old version of a known library without security support.',
  'Nadograditi biblioteku na podržanu verziju.',
  'Upgrade the library to a supported version.','potpun',130),
 ('bez-obavijesti-kolacica','privatnost','info',
  'Nema obavijesti o kolačićima','No cookie notice',
  'Na naslovnici nije pronađena obavijest o kolačićima ni mogućnost odbijanja.',
  'No cookie notice or refusal option was found on the homepage.',
  'Dodati obavijest s ravnopravnim odbijanjem, ako se koriste ne nužni kolačići.',
  'Add a notice with an equal refusal option if non-essential cookies are used.',
  'potpun',140)
ON CONFLICT (code) DO NOTHING;

INSERT INTO link_relation
    (code, name_hr, name_en, description_hr, description_en,
     description_status, sort_order)
VALUES
 ('vanjska','Vanjska poveznica','External link',
  'Poveznica na host izvan domene pobiranja.',
  'Link to a host outside the crawled domain.','potpun',10),
 ('poddomena','Poddomena','Subdomain',
  'Poveznica na poddomenu iste registrirane domene.',
  'Link to a subdomain of the same registered domain.','potpun',20),
 ('drustvena-mreza','Društvena mreža','Social network',
  'Poveznica na profil na društvenoj mreži.',
  'Link to a social network profile.','potpun',30),
 ('repozitorij','Repozitorij koda','Code repository',
  'Poveznica na repozitorij koda ili podataka.',
  'Link to a code or data repository.','potpun',40),
 ('otvoreni-podaci','Otvoreni podaci','Open data',
  'Poveznica na katalog ili skup otvorenih podataka.',
  'Link to an open data catalogue or dataset.','potpun',50)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON semantic_type,
    domain_semantic_finding, security_finding_type,
    domain_security_finding, third_party_service, domain_third_party,
    link_relation, domain_link_edge TO praprod;
GRANT USAGE, SELECT ON SEQUENCE semantic_type_id_seq,
    domain_semantic_finding_id_seq, security_finding_type_id_seq,
    domain_security_finding_id_seq, third_party_service_id_seq,
    domain_third_party_id_seq, link_relation_id_seq,
    domain_link_edge_id_seq TO praprod;
