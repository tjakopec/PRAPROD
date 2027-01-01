SELECT pg_terminate_backend(pg_stat_activity.pid)
FROM pg_stat_activity
WHERE pg_stat_activity.datname = 'praprod_db'  -- Ime baze koju želiš očistiti
  AND pid <> pg_backend_pid();

drop database if exists praprod_db;


CREATE DATABASE praprod_db 
WITH TEMPLATE template0 
ENCODING 'UTF8' 
LC_COLLATE 'hr_HR.UTF-8' 
LC_CTYPE 'hr_HR.UTF-8';



-- =========================================================================
-- 1. AKTIVACIJA EKSTENZIJA
-- =========================================================================
-- pgvector je nužan za pohranu vektora i lokalni AI RAG sustav u Fazi 2
CREATE EXTENSION IF NOT EXISTS vector;

-- =========================================================================
-- 2. KREIRANJE TEMELJNIH TABLICA (RP1 - Struktura i Vremenske Serije)
-- =========================================================================

-- Sadrži jedinstveni popis svih .hr domena dobivenih od CARNET-a
CREATE TABLE domains (
    id BIGSERIAL PRIMARY KEY,
    domainname VARCHAR(255) NOT NULL UNIQUE
);

-- Bilježi povijest svake domene kroz vrijeme, uključujući datum dobivanja podataka od CARNET-a
CREATE TABLE domain_history (
    id BIGSERIAL PRIMARY KEY, -- Jedinstveni identifikator za svaki zapis povijesti domene
    domain_id BIGINT NOT NULL, -- Veza na tablicu domena
    date_obtained DATE NOT NULL, -- Datum kada su podaci o domeni dobiveni od CARNET-a
    CONSTRAINT fk_domain_history_domain FOREIGN KEY (domain_id) REFERENCES domains(id) 
);

-- Definira pojedinačne godišnje valove pobiranja (npr. "Pobiranje 2026", "Pobiranje 2027")
CREATE TABLE crawling (
    id SERIAL PRIMARY KEY,  -- Jedinstveni identifikator pobiranja
    name VARCHAR(100) NOT NULL, -- Npr. "Pobiranje 2026"
    description TEXT, -- Detalji o fokusu i opsegu pobiranja
    startdate TIMESTAMP WITH TIME ZONE NOT NULL, -- Datum početka pobiranja
    enddate TIMESTAMP WITH TIME ZONE, -- Ostaviti NULL dok se pobiranje ne završi
    levels_crawling INT NOT NULL, -- Dubina pobiranja (npr. 3)
    thread_count INT NOT NULL DEFAULT 10 CHECK (thread_count BETWEEN 1 AND 128), -- Niti: domena istodobno (ADR 0097)
    user_agent VARCHAR(255) DEFAULT 'PRAPROD-Bot/1.0 (Educational/Scientific Crawler)', -- User-Agent string koji će se koristiti tijekom pobiranja
    is_active BOOLEAN DEFAULT TRUE -- Oznaka da je pobiranje trenutno aktivno
);

-- Vezna tablica: bilježi status pojedine domene unutar određenog vala pobiranja
CREATE TABLE crawling_domain (
    id BIGSERIAL PRIMARY KEY, -- Jedinstveni identifikator za svaki par domena-val
    domain_history_id BIGINT NOT NULL, -- Veza na tablicu domena
    crawling_id INT NOT NULL, -- Veza na tablicu pobiranja
    realurl TEXT, -- Konačni URL nakon eventualnih preusmjeravanja (npr. https://domena.hr)
    startdate TIMESTAMP WITH TIME ZONE, -- Datum početka pobiranja za ovu domenu (NULL dok se ne pokrene)
    enddate TIMESTAMP WITH TIME ZONE, -- Datum završetka pobiranja za ovu domenu (NULL dok se ne završi)
    remarks TEXT, -- Logovi grešaka s mreže (npr. "Timeout", "Robots.txt Blocked")
    domain_type VARCHAR(50) DEFAULT 'free_hr', -- 'free_hr', 'paid_hr', 'com_hr', 'from_hr'
    tld VARCHAR(20) DEFAULT 'hr',                -- Za analizu poddomena
    registered_at_carnet DATE,                  -- Povijesni datum prve registracije (izvučen iz creation_date)
    registrant_type VARCHAR(50),                 -- Tip vlasnika (pravna osoba, fizička osoba, udruga)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP, -- Automatski bilježi vrijeme unosa
    is_subdomain BOOLEAN DEFAULT FALSE, -- Oznaka je li u pitanju poddomena (korisno ako želiš filtrirati npr. 'knjiznica.ffos.hr' s 'ffos.hr')
    -- =========================================================================
    -- PROŠIRENJE: HTTP & MREŽNA TELEMETRIJA (requests)
    -- =========================================================================
    status_code INT,                             -- npr. 200
    status_reason VARCHAR(100),                  -- npr. 'OK'
    response_time_ms NUMERIC(8,2),               -- Vrijeme odziva (npr. 37.21)
    detected_encoding VARCHAR(50),               -- Detektirano kodiranje (npr. 'UTF-8')
    content_length_bytes BIGINT,                 -- Veličina odgovora (npr. 402810)
    redirect_chain TEXT[],                        -- Lanac preusmjeravanja, npr. ARRAY['302 -> http://ffos.hr/']
    
    -- Najvažnija izdvojena zaglavlja (za brže indekse i statistiku)
    server_header VARCHAR(255),                  -- npr. 'Apache'
    content_type_header VARCHAR(255),            -- npr. 'text/html; charset=UTF-8'
    
    -- Kompletan dump mrežnih podataka za kasnija naknadna rudarenja
    response_headers_jsonb JSONB,                -- Sva zaglavlja u ključ-vrijednost formatu
    cookies_jsonb JSONB,                         -- Popis svih kolačića ako ih poslužitelj pošalje
    ipv4_address INET,                            -- Ako je domena usmjerena na IPv4 adresu
    ipv6_address INET,                            -- Ako je domena usmjerena na IPv6 adresu

    -- =========================================================================
    -- PROŠIRENJE: INFRASTRUKTURA & SVI WHOIS PODACI (whois)
    -- =========================================================================
    
    whois_server VARCHAR(255),                   -- npr. 'whois.dns.hr'
    registrar_url VARCHAR(255),                  -- npr. 'http://whois.dns.hr'
    whois_updated_at TIMESTAMP WITH TIME ZONE,   -- npr. '2026-04-21 22:00:00+00'
    whois_expiration_at TIMESTAMP WITH TIME ZONE,-- npr. '2027-04-21 22:00:00+00'
    registrant_name TEXT,                        -- npr. 'Sveučilište u Osijeku, Filozofski fakultet'
    registrant_address TEXT,                     -- Adresa ako je dostupna (ovdje je null)
    name_servers TEXT[],                         -- Niz poslužitelja imena, npr. ARRAY['po.os.carnet.hr', 'knjiga.ffos.hr']
    
    whois_full_dump_jsonb JSONB,                 -- Kompletan strukturirani JSON ispis koji je vratio tvoj program
    ns_records TEXT[],                                  -- Name Serveri
    mx_records TEXT[],                                  -- Mail Serveri
    txt_records TEXT[],                                 -- TXT zapisi (SPF, DMARC verifikacije)
    spf_record TEXT,                                    -- SPF sigurnosni zapis
    dmarc_record TEXT,                                  -- DMARC sigurnosni protokol
    dnssec_enabled BOOLEAN DEFAULT FALSE,               -- Kriptografska zaštita DNS-a
    resolved_ips INET[],                                -- Sve IP adrese na koje domena usmjerava
    
    -- Ograničenja integriteta baze podataka
    CONSTRAINT fk_crawling_domain_domains_history FOREIGN KEY (domain_history_id) REFERENCES domain_history(id) ON DELETE CASCADE,
    CONSTRAINT fk_crawling_domain_crawling FOREIGN KEY (crawling_id) REFERENCES crawling(id) ON DELETE CASCADE
);

-- Glavna tablica za stranice: Sadrži osnovne podatke o dohvatu, tekst, otiske i GDPR status
CREATE TABLE page (
    id BIGSERIAL PRIMARY KEY, -- Jedinstveni identifikator stranice
    crawling_domain_id BIGINT NOT NULL, -- Veza na specifičan par domena-val
    url TEXT NOT NULL, -- Puni URL stranice (npr. https://domena.hr/podstranica)
    
    -- PROMJENA: parent_id zamjenjuje parenturl i pokazuje na id unutar iste tablice.
    -- Ostaje NULL za početne stranice (Level 1 / root stranice domene).
    parent_id BIGINT, 
    level INT NOT NULL, -- Dubina stranice u odnosu na početnu (1, 2, 3...)
    is_crawled BOOLEAN DEFAULT FALSE, -- Oznaka je li stranica uspješno dohvaćena i obrađena
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP, -- Vrijeme dohvata stranice
    status_code INT, -- HTTP statusni kod (npr. 200, 404, 503)
    content_type VARCHAR(100), -- MIME tip (npr. text/html; charset=utf-8)
    textcontent TEXT, -- Sirovi/inicijalni tekst
    textcontent_clean TEXT, -- Očišćeni tekst (bez HTML oznaka)
    gdpr_anonymized BOOLEAN DEFAULT FALSE, -- Zastavica da je tekst prošao GDPR regex filter
    screenshot_path TEXT, -- Putanja do gowitness vizualne snimke na NVMe disku
    html_dom_element_count INT,                  -- Ukupan broj HTML elemenata (kompleksnost koda)
    page_hash_sha256 CHAR(64),                  -- Kriptografski otisak cijele stranice (detekcija promjena koda/dizajna)
    text_hash_sha256 CHAR(64),                  -- Otisak čistog teksta (brza provjera je li se mijenjao tekstualni sadržaj)
    inline_js_bytes INT,                        -- Količina JS koda ugrađenog direktno u HTML
    inline_css_bytes INT,                       -- Količina CSS koda ugrađenog direktno u HTML
    content_modified_at TIMESTAMP WITH TIME ZONE, -- Datum zadnje izmjene HTML sadržaja (izvlači se iz HTTP Last-Modified zaglavlja ili article:modified_time meta oznake)
    remarks TEXT, -- Dodatne bilješke o stranici (npr. "Blocked by robots.txt", "Failed to render")
    -- Vanjski ključevi
    CONSTRAINT fk_page_crawling_domain FOREIGN KEY (crawling_domain_id) REFERENCES crawling_domain(id) ON DELETE CASCADE,
    CONSTRAINT fk_page_parent FOREIGN KEY (parent_id) REFERENCES page(id) ON DELETE SET NULL
);


-- Tablica za praćenje vanjskih poveznica (outbound links) pronađenih tijekom pobiranja
CREATE TABLE external_link (
    id BIGSERIAL PRIMARY KEY, -- Jedinstveni identifikator vanjskog linka
    page_id BIGINT NOT NULL, -- Veza na tablicu 'page' (izvorna stranica gdje je link pronađen)
    external_domain VARCHAR(255) NOT NULL, -- Samo domena vanjskog linka (npr. wikipedia.org, facebook.com) zbog lakšeg grupiranja
    external_url TEXT NOT NULL, -- Puni URL vanjske poveznice (npr. https://en.wikipedia.org/wiki/Open_science)
    link_text TEXT, -- Tekstualni sidreni natpis (Anchor text) linka (npr. "Otvorena znanost")
    is_subdomain BOOLEAN DEFAULT FALSE, -- Oznaka je li u pitanju poddomena (korisno ako želiš filtrirati npr. 'knjiznica.ffos.hr' s 'ffos.hr')
    status_code INT, -- HTTP statusni kod vanjskog linka ako ga odlučiš provjeriti (npr. 200, 404)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP, -- Vrijeme kada je link pronađen i zapisan
    content_modified_at TIMESTAMP WITH TIME ZONE, -- Naslijeđeni datum izmjene stranice domaćina u trenutku pronalaska linka
    -- Vanjski ključ: ako se obriše stranica, brišu se i njezini vanjski linkovi
    CONSTRAINT fk_external_link_page FOREIGN KEY (page_id) REFERENCES page(id) ON DELETE CASCADE
);

-- Sve poveznice na stranici (ADR 0113): jedan redak po ciljnom URL-u
-- s brojem pojavljivanja (duplikati jednom, uz broj); panel
-- Poveznice grupira .hr domenu i ostale prema vršnoj domeni.
CREATE TABLE page_link (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL, -- Stranica na kojoj je poveznica pronađena
    target_url TEXT NOT NULL, -- Puni ciljni URL poveznice
    target_host VARCHAR(255) NOT NULL, -- Host cilja, za grupiranje
    link_text TEXT, -- Tekst poveznice (anonimiziran)
    occurrences INT NOT NULL DEFAULT 1, -- Broj pojavljivanja na stranici
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_page_link_page FOREIGN KEY (page_id) REFERENCES page(id) ON DELETE CASCADE,
    UNIQUE (page_id, target_url)
);






-- =========================================================================
-- 4. MODUL: STATIČKI I MEDIJSKI RESURSI STRANICE (RP3 i RP4)
-- =========================================================================

-- Pohranjuje podatke o svim pronađenim elementima koji nisu HTML poveznice na druge stranice
CREATE TABLE page_resource (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL, -- Stranica na kojoj je resurs prvi put pronađen
    resource_url TEXT NOT NULL, -- Puni URL resursa (npr. https://ffos.hr/css/main.css)
    resource_type VARCHAR(50), -- 'image', 'script', 'stylesheet', 'font', 'other'
    file_type VARCHAR(100), -- Detaljniji tip datoteke (npr. 'png', 'js', 'css', 'woff2')
    file_size_bytes BIGINT, -- Veličina resursa u bajtovima
    mime_type VARCHAR(100), -- npr. image/png, text/css
    content_length_bytes BIGINT, -- Veličina u bajtovima
    content_hash_sha256 CHAR(64), -- Ključno za deduplikaciju sadržaja
    local_path TEXT, -- NULL ako je isključeno lokalno spremanje, inače putanja na NVMe disku
    status_code INT, -- HTTP status dohvata resursa (npr. 200, 404)
    response_headers_jsonb JSONB, -- Zaglavlja resursa (korisno za cache/expires analizu)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    remarks TEXT, -- Dodatne bilješke (npr. "Failed to download", "Blocked by CORS policy"),
    content_modified_at TIMESTAMP WITH TIME ZONE, -- Točan datum izmjene datoteke na poslužitelju (izvlači se iz HTTP Last-Modified zaglavlja)
    CONSTRAINT fk_resource_page FOREIGN KEY (page_id) REFERENCES page(id) ON DELETE CASCADE
);



CREATE TABLE domain_technology (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL,
    technology_name VARCHAR(150) NOT NULL, -- npr. 'WordPress', 'DSpace', 'React', 'Nginx'
    category_name VARCHAR(100) NOT NULL,   -- 'CMS', 'LMS', 'Repository', 'Web Server', 'Analytics'
    version VARCHAR(50),                   -- Ako se uspije izolirati iz regexa
    confidence_score INT DEFAULT 100,      -- Postotak pouzdanosti (Wappalyzer koristi 0-100)
    detected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT fk_tech_crawling_domain FOREIGN KEY (crawling_domain_id) REFERENCES crawling_domain(id) ON DELETE CASCADE,
    CONSTRAINT uq_domain_tech_unique UNIQUE (crawling_domain_id, technology_name)
);





-- =========================================================================
-- 5. MODUL: LIGHTHOUSE STRUKTURA (RP2 & RP3 Integracija)
-- =========================================================================

-- Šifrarnik krovnih Lighthouse kategorija
CREATE TABLE lighthouse_category (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,          -- 'performance', 'accessibility', etc.
    description TEXT                           
);

-- Šifrarnik pojedinačnih Lighthouse indikatora / audita
CREATE TABLE lighthouse_indicator (
    id SERIAL PRIMARY KEY,
    lighthouse_category_id INT NOT NULL,       
    name VARCHAR(100) NOT NULL UNIQUE,         -- Lighthouse ID audita
    description TEXT,                          
    
    CONSTRAINT fk_indicator_category FOREIGN KEY (lighthouse_category_id) REFERENCES lighthouse_category(id) 
);

-- Vezna tablica rezultata: Bilježi izmjerenu vrijednost za svaki indikator na svakoj stranici
CREATE TABLE page_lighthouse_result (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL,                   
    lighthouse_indicator_id INT NOT NULL,      
    score NUMERIC(3,2),                        -- Ocjena (0.00 do 1.00)
    numeric_value NUMERIC(12,3),               -- Sirova vrijednost (npr. milisekunde)
    display_value VARCHAR(100),                -- Tekstualni ispis (npr. "1.5 s")
    details JSONB,                             -- Detaljni JSON podaci o propustu
    
    CONSTRAINT fk_lh_result_page FOREIGN KEY (page_id) REFERENCES page(id) ,
    CONSTRAINT fk_lh_result_indicator FOREIGN KEY (lighthouse_indicator_id) REFERENCES lighthouse_indicator(id) ,
    CONSTRAINT uq_page_indicator UNIQUE (page_id, lighthouse_indicator_id)
);

-- =========================================================================
-- 6. KREIRANJE OSTALIH ANALITIČKIH TABLICA (Custom Parsers & W3C)
-- =========================================================================

-- Tablica: page_technical_metrics (W3C i PWA specifičnosti izvan Lighthousea)
CREATE TABLE page_technical_metrics (
    page_id BIGINT PRIMARY KEY,                        
    w3c_html_valid BOOLEAN,                            
    w3c_html_errors INT,                               
    w3c_css_errors INT,                                
    pwa_service_worker BOOLEAN DEFAULT FALSE,          
    pwa_manifest_valid BOOLEAN DEFAULT FALSE,
    pwa_offline_fallback BOOLEAN DEFAULT FALSE,
    
    CONSTRAINT fk_tech_metrics_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- Tablica: page_seo_content_analysis (Custom SEO i tehnički indikatori brzine poslužitelja)
CREATE TABLE page_seo_content_analysis (
    page_id BIGINT PRIMARY KEY,                        
    font_size_readable BOOLEAN,                        
    img_optimized BOOLEAN,                             
    lazy_loading_enabled BOOLEAN,                      
    unused_css_js_detected BOOLEAN,                    
    text_compression_active BOOLEAN,                   
    
    CONSTRAINT fk_seo_analysis_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- =========================================================================
-- 7. MODUL: KVALITATIVNA VIZUALNO-SADRŽAJNA I KOMPARATIVNA ANALIZA (RP3.3 & RP3.4)
-- =========================================================================

-- Bilježi elemente grafičkog oblikovanja, kompozicije i usporedbu s tiskom na uzorcima
CREATE TABLE page_visual_gestalt_analysis (
    page_id BIGINT PRIMARY KEY,                        
    primary_font_family VARCHAR(100),                  -- Primarna obitelj fonta
    font_type_category VARCHAR(50),                    -- Serif, Sans-Serif, Display, Monospace
    typography_contrast_score NUMERIC(3,2),            -- Hijerarhija i naglašavanje
    has_hero_image BOOLEAN DEFAULT FALSE,              
    image_types_present VARCHAR(50)[],                 -- npr. ['fotografija', 'ilustracija']
    gestalt_alignment_rating INT,                      -- Poravnanje i grupiranje (1-5)
    uses_golden_ratio BOOLEAN DEFAULT FALSE,           -- Zlatni rez / grid raspored
    visual_identity_elements VARCHAR(50)[],            -- npr. ['logotip', 'grb', 'simbol']
    has_print_equivalent BOOLEAN DEFAULT FALSE,        -- Postoji li tiskani ekvivalent
    print_media_name VARCHAR(255),                     -- Naziv časopisa/monografije/knjige
    comparison_notes TEXT,                             -- Rezultati kvalitativne komparativne analize
    
    CONSTRAINT fk_visual_analysis_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- =========================================================================
-- 8. MODUL: KONTINUITET, SIGURNOST, PROTOKOLI I GEOLOKACIJA POSLUŽITELJA (RP4)
-- =========================================================================

-- Duboka mrežna telemetrija s integriranim geografskim koordinatama poslužitelja
CREATE TABLE page_network_http_telemetry (
    page_id BIGINT PRIMARY KEY,
    server_header VARCHAR(150),                         -- Naziv web servera (nginx, Apache...)
    powered_by_header VARCHAR(150),                     -- Pozadinska tehnologija (PHP, ASP.NET...)
    http_version VARCHAR(20),                           -- Korišteni protokol (HTTP/2, HTTP/3)
    ip_address INET,                                    -- Točna IP adresa poslužitelja
    asn_number INT,                                     -- Autonomous System Number
    asn_organization VARCHAR(255),                      -- Naziv pružatelja hostinga (HT, Hetzner, AWS...)
    country_code CHAR(2),                               -- Geografska lokacija države (npr. 'HR', 'DE')
    latitude NUMERIC(8,5),                              -- Geografska širina poslužitelja (preciznost unutar 1.1 m)
    longitude NUMERIC(8,5),                             -- Geografska dužina poslužitelja (preciznost unutar 1.1 m)
    redirect_count INT DEFAULT 0,                       -- Broj preusmjeravanja
    redirect_chain TEXT[],                              -- Cijeli lanac preusmjeravanja
    request_duration_ms INT,                            -- Ukupno vrijeme trajanja cijelog mrežnog zahtjeva
    
    CONSTRAINT fk_network_telemetry_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- Detaljna kriptografska telemetrija o SSL/TLS certifikatima
CREATE TABLE page_ssl_cert_details (
    page_id BIGINT PRIMARY KEY,
    issuer_common_name VARCHAR(255) NOT NULL,           -- Tko je izdao certifikat (Let's Encrypt, DigiCert...)
    issuer_organization VARCHAR(255),
    cert_algorithm VARCHAR(100),                        -- Kriptografski algoritam (npr. sha256WithRSA)
    key_size_bits INT,                                  -- Veličina ključa (npr. 2048, 4096)
    valid_from TIMESTAMP WITH TIME ZONE NOT NULL,       -- Datum izdavanja
    valid_to TIMESTAMP WITH TIME ZONE NOT NULL,         -- Datum isteka
    is_expired_at_crawl BOOLEAN DEFAULT FALSE,          -- Je li certifikat bio nevažeći u trenutku pobiranja
    subject_alternative_names TEXT[],                   -- Sve poddomene pokrivene ovim certifikatom (SANs)
    ocsp_stapling_enabled BOOLEAN DEFAULT FALSE,        -- Koristi li poslužitelj OCSP stapling
    
    CONSTRAINT fk_ssl_details_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- Glavna analitička tablica digitalnog kontinuiteta, Link Rot-a i AI RAG-a
CREATE TABLE page_digital_continuity_security (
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
    broken_links_count INT,                            -- Kvantifikacija Link Rot-a
    link_rot_ratio NUMERIC(5,2),                       -- Omjer digitalne truleži
    broken_links_log JSONB,                            -- JSON pregled neispravnih linkova i grešaka
    content_drift_score NUMERIC(5,2),                  -- Omjer promjene teksta kroz vrijeme
    tech_obsolescence_flags TEXT[],                    -- Zastarjele tehnologije (npr. ['flash'])
    
    -- Lokalni AI RAG sloj (Vektor od 1024 dimenzije, optimalan za bge-m3 / nomic-embed-text)
    page_text_vector vector(1024),                     
    
    -- Kategorizacije unutar pilot projekata (Otvorena znanost / Baština)
    is_open_educational_resource BOOLEAN DEFAULT FALSE,
    cultural_heritage_indicator BOOLEAN DEFAULT FALSE,
    pilot_analysis_summary TEXT,                       -- Sažetak lokalne LLM evaluacije
    
    CONSTRAINT fk_security_continuity_page FOREIGN KEY (page_id) REFERENCES page(id) 
);

-- =========================================================================
-- 9. OPTIMIZACIJA PERFORMANSI: INDEKSI
-- =========================================================================
CREATE INDEX idx_domains_name ON domains(domainname);
CREATE INDEX idx_domains_type ON crawling_domain(domain_type);
CREATE INDEX idx_crawling_domain_status ON crawling_domain(status_code);
CREATE INDEX idx_crawling_domain_server ON crawling_domain(server_header) WHERE server_header IS NOT NULL;
CREATE INDEX idx_crawling_domain_registrant ON crawling_domain(registrant_name) WHERE registrant_name IS NOT NULL;
CREATE INDEX idx_crawling_domain_lookup ON crawling_domain(crawling_id, domain_history_id);
CREATE UNIQUE INDEX uq_realurl_per_crawl ON crawling_domain (crawling_id, realurl) WHERE realurl IS NOT NULL;

CREATE INDEX idx_page_crawling_domain ON page(crawling_domain_id);
CREATE INDEX idx_page_timestamp ON page(timestamp);
CREATE INDEX idx_page_hash ON page(page_hash_sha256);
-- Indeks na parent_id za brzu rekurzivnu rekonstrukciju stabla pobiranja
CREATE INDEX idx_page_parent_id ON page(parent_id) WHERE parent_id IS NOT NULL;

-- =========================================================================
-- INDEKSI ZA BRZU STATISTIKU I GRAFOVE POVEZANOSTI
-- =========================================================================
-- Za brzo brojanje i grupiranje: "Koje su top 50 vanjske domene na koje linkaju naši fakulteti?"
CREATE INDEX idx_external_link_domain ON external_link(external_domain);

-- Za brzu provjeru i dohvat svih vanjskih linkova s jedne specifične stranice
CREATE INDEX idx_external_link_page_id ON external_link(page_id);

-- Indeksi za resurse i medije
CREATE INDEX idx_resource_page ON page_resource(page_id);
CREATE INDEX idx_resource_type ON page_resource(file_type);
CREATE INDEX idx_resource_status ON page_resource(status_code);
CREATE INDEX idx_resource_size ON page_resource(file_size_bytes);
CREATE INDEX idx_resource_url_safe ON page_resource(resource_url) WHERE length(resource_url) <= 2000;

CREATE INDEX idx_tech_domain ON domain_technology(crawling_domain_id);
CREATE INDEX idx_tech_name ON domain_technology(technology_name);

-- Indeksi za Lighthouse rezultate
CREATE INDEX idx_lh_result_page ON page_lighthouse_result(page_id);
CREATE INDEX idx_lh_result_indicator ON page_lighthouse_result(lighthouse_indicator_id);
CREATE INDEX idx_lh_result_score ON page_lighthouse_result(score);

-- Indeks za vizualne/tiskane komparativne analize
CREATE INDEX idx_visual_print_equiv ON page_visual_gestalt_analysis(has_print_equivalent) WHERE has_print_equivalent = TRUE;

-- Indeksi za mrežnu i kriptografsku telemetriju
CREATE INDEX idx_network_asn ON page_network_http_telemetry(asn_number);
CREATE INDEX idx_network_country ON page_network_http_telemetry(country_code);
CREATE INDEX idx_network_geo_coords ON page_network_http_telemetry(latitude, longitude) WHERE latitude IS NOT NULL AND longitude IS NOT NULL;
CREATE INDEX idx_ssl_issuer ON page_ssl_cert_details(issuer_common_name);
CREATE INDEX idx_ssl_valid_to ON page_ssl_cert_details(valid_to);

-- Indeks za brzu filtraciju znanstvenih pilot korpusa
CREATE INDEX idx_security_pilots ON page_digital_continuity_security(is_open_educational_resource, cultural_heritage_indicator) 
WHERE is_open_educational_resource = TRUE OR cultural_heritage_indicator = TRUE;

-- HNSW indeks unutar pgvector-a za brzu pretragu semantike i kosinusne sličnosti tekstova
CREATE INDEX idx_page_vector_cosine ON page_digital_continuity_security USING hnsw (page_text_vector vector_cosine_ops);

-- =========================================================================
-- 10. INICIJALNO PUNJENJE ŠIFRARNIKA KATEGORIJA
-- =========================================================================
INSERT INTO lighthouse_category (name, description) VALUES
('performance', 'Metrike koje mjere brzinu učitavanja, odzivnost i stabilnost vizualnih elemenata stranice.'),
('accessibility', 'Provjere koje utvrđuju digitalnu pristupačnost mrežnog mjesta za osobe s invaliditetom (WCAG preporuke).'),
('best-practices', 'Usklađenost koda s modernim sigurnosnim standardima i općim dobrim praksama web razvoja.'),
('seo', 'Provjere koje utvrđuju optimiziranost stranice za internetske tražilice i lakše indeksiranje.');




-- 2. Ubacujemo domenu ffos.hr
INSERT INTO domains (domainname) 
VALUES ('ffos.hr');

-- unosimo kada smo pribavili domenu
insert into domain_history (domain_id,date_obtained)
values (1,'2025-05-02 10:00:00+02');



-- 3. Kreiramo povijesni val (2025.) i najnoviji trenutni val (2026.)
-- treba ići na level 4 da bi se došlo do npr. datoteka proračuna fakulteta koje su često na 4. razini dubine
INSERT INTO crawling (name, description, startdate, enddate, levels_crawling, is_active)
VALUES 
('Pobiranje 2025', 'Prošlogodišnje staro pobiranje', '2025-05-01 08:00:00+02', '2025-05-15 20:00:00+02', 4, FALSE),
('Pobiranje 2026', 'Najnoviji aktivni val pobiranja', '2026-05-20 09:00:00+02', NULL, 4, TRUE);




-- 4. Povezujemo domenu s oba vala u crawling_domain
-- Za 2025. simuliramo da je već uspješno odrađena u prošlosti
INSERT INTO crawling_domain (domain_history_id, crawling_id, realurl, startdate, enddate, remarks, domain_type, tld)
VALUES (
    1,
    1,
    'https://www.ffos.hr',
    '2025-05-02 10:00:00+02',
    '2025-05-02 10:05:00+02',
    'Status Code: 200',
    'free_hr',
    'hr'
);

-- Za 2026. ostavljamo startdate na NULL -> ovo je meta našeg novog crawlere
INSERT INTO crawling_domain (domain_history_id, crawling_id, realurl, startdate, enddate, remarks, domain_type, tld)
VALUES (
    1,
    2,
    NULL,
    NULL,  -- NULL signalizira red čekanja
    NULL,
    NULL,
    'free_hr',
    'hr'
);



