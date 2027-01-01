-- ADR 0124: spremnost za AI i strojno čitanje (LLM-readiness)
-- kao vrsta posla pobiranja, zadano isključena. Mjeri upravljanje
-- AI botovima (robots.txt pravila za AI crawlere, ai.txt, llms.txt),
-- omjer sadržaja i šuma naslovnice (boilerplate), strukturirane
-- podatke za strojeve (Schema.org JSON-LD/microdata/RDFa, OpenGraph,
-- Twitter Card) i jezik/višejezičnost (lang, hreflang, udio
-- hrvatskog). Analiza naslovnice je lokalna nad pobranim HTML-om;
-- robots.txt, ai.txt i llms.txt dohvaćaju se pristojno (PRAPROD
-- User-Agent, razmak po hostu, bez ponovnog pokušaja, ADR 0105).
-- Šifrarnik nalaza hr/en, nova vrijednost automatski „čeka opis“.
-- Idempotentno.
ALTER TABLE crawling
    ADD COLUMN IF NOT EXISTS job_ai_readiness BOOLEAN NOT NULL
        DEFAULT FALSE;

ALTER TABLE crawling_domain
    ADD COLUMN IF NOT EXISTS ai_readiness_checked_at
        TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS ai_readiness_error TEXT;

-- Šifrarnik vrsta nalaza spremnosti za AI: opis kada se događa i
-- najčešće rješenje hr/en (edukativno, kao W3C ADR 0095).
CREATE TABLE IF NOT EXISTS ai_finding_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(80) NOT NULL UNIQUE,
    category VARCHAR(30) NOT NULL DEFAULT 'botovi'
        CHECK (category IN ('botovi','tekst','struktura','jezik',
                            'ostalo')),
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

CREATE TABLE IF NOT EXISTS domain_ai_finding (
    id BIGSERIAL PRIMARY KEY,
    crawling_domain_id BIGINT NOT NULL
        REFERENCES crawling_domain(id) ON DELETE CASCADE,
    finding_type_id BIGINT NOT NULL
        REFERENCES ai_finding_type(id) ON DELETE CASCADE,
    value TEXT NOT NULL DEFAULT '',
    value_num DOUBLE PRECISION,
    evidence TEXT,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (crawling_domain_id, finding_type_id, value)
);
CREATE INDEX IF NOT EXISTS idx_domain_ai_finding_cd
    ON domain_ai_finding (crawling_domain_id);
CREATE INDEX IF NOT EXISTS idx_domain_ai_finding_type
    ON domain_ai_finding (finding_type_id);

-- Početni šifrarnik nalaza (ručni opisi hr/en).
INSERT INTO ai_finding_type
    (code, category, severity, name_hr, name_en, description_hr,
     description_en, solution_hr, solution_en, description_status,
     sort_order)
VALUES
 ('robots-nema','botovi','info','Nema robots.txt datoteke',
  'No robots.txt file',
  'Domena nema robots.txt ili nije dostupan, pa upravljanje botovima nije izraženo.',
  'The domain has no reachable robots.txt, so bot management is not expressed.',
  'Dodati robots.txt s izričitim pravilima za botove koje želite dopustiti ili blokirati.',
  'Add a robots.txt with explicit rules for the bots you want to allow or block.',
  'potpun',10),
 ('ai-bot-blokiran','botovi','info','AI bot blokiran u robots.txt',
  'AI bot blocked in robots.txt',
  'robots.txt zabranjuje pobiranje navedenom AI crawleru (Disallow: /).',
  'robots.txt disallows the named AI crawler (Disallow: /).',
  'Odluka vlasnika mrežnog mjesta; provjeriti je li blokada namjerna i za sve AI botove jednaka.',
  'A decision of the site owner; check whether the block is intentional and equal for all AI bots.',
  'potpun',20),
 ('ai-bot-dopusten','botovi','dobro','AI bot izričito dopušten',
  'AI bot explicitly allowed',
  'robots.txt ima zasebnu grupu za navedeni AI crawler bez zabrane korijena.',
  'robots.txt has a dedicated group for the named AI crawler without a root disallow.',
  'Nije potrebna radnja; pravilo je izričito.',
  'No action needed; the rule is explicit.','potpun',30),
 ('robots-bez-ai-pravila','botovi','info',
  'robots.txt bez pravila za AI botove',
  'robots.txt without AI bot rules',
  'Nijedan poznati AI crawler nije spomenut u robots.txt, pa vrijede opća pravila.',
  'No known AI crawler is mentioned in robots.txt, so the general rules apply.',
  'Dodati zasebne grupe za AI botove (GPTBot, ClaudeBot, CCBot i dr.) prema željenoj politici.',
  'Add dedicated groups for AI bots (GPTBot, ClaudeBot, CCBot, etc.) according to the desired policy.',
  'potpun',40),
 ('llms-txt','botovi','dobro','Ima llms.txt','Has llms.txt',
  'Domena objavljuje llms.txt — sažetak sadržaja za velike jezične modele.',
  'The domain publishes llms.txt — a content summary for large language models.',
  'Održavati llms.txt ažurnim s ključnim stranicama.',
  'Keep llms.txt up to date with the key pages.','potpun',50),
 ('llms-txt-nema','botovi','info','Nema llms.txt','No llms.txt',
  'Domena ne objavljuje llms.txt, pa modeli sadržaj moraju izvoditi iz HTML-a.',
  'The domain does not publish llms.txt, so models must derive content from HTML.',
  'Dodati llms.txt s naslovom, sažetkom i poveznicama na ključne stranice.',
  'Add llms.txt with a title, summary and links to key pages.',
  'potpun',60),
 ('ai-txt','botovi','dobro','Ima ai.txt','Has ai.txt',
  'Domena objavljuje ai.txt s pravilima uporabe sadržaja za AI sustave.',
  'The domain publishes ai.txt with content-use rules for AI systems.',
  'Održavati pravila u ai.txt usklađenima s robots.txt.',
  'Keep ai.txt rules consistent with robots.txt.','potpun',70),
 ('meta-robots-noai','botovi','info','Meta robots zabranjuje AI uporabu',
  'Meta robots forbids AI use',
  'Naslovnica ima meta robots noai/noimageai oznaku.',
  'The homepage carries a meta robots noai/noimageai directive.',
  'Provjeriti je li zabrana namjerna za cijelo mrežno mjesto.',
  'Check whether the prohibition is intended site-wide.','potpun',80),
 ('omjer-sadrzaja','tekst','info','Omjer sadržaja i šuma',
  'Content-to-boilerplate ratio',
  'Udio stvarnog teksta naslovnice u ukupnom vidljivom tekstu; navigacija, podnožje i skripte su šum koji smanjuje kvalitetu chunkova.',
  'Share of real homepage text in total visible text; navigation, footer and scripts are noise that lowers chunk quality.',
  'Istaknuti glavni sadržaj semantičkim oznakama main/article i smanjiti ponavljajući šum.',
  'Mark up the main content with main/article elements and reduce repeating noise.',
  'potpun',90),
 ('boilerplate-visok','tekst','upozorenje','Visok udio šuma',
  'High boilerplate share',
  'Stvarni tekst čini manje od 30 % vidljivog teksta naslovnice.',
  'Real text makes up less than 30% of the visible homepage text.',
  'Smanjiti navigaciju/podnožje/oglase oko sadržaja ili sadržaj označiti s main/article.',
  'Reduce navigation/footer/ads around the content or mark the content with main/article.',
  'potpun',100),
 ('json-ld','struktura','dobro','JSON-LD strukturirani podaci',
  'JSON-LD structured data',
  'Naslovnica ima ispravan JSON-LD blok (Schema.org tipovi u vrijednosti nalaza).',
  'The homepage has a valid JSON-LD block (Schema.org types in the finding value).',
  'Održavati tipove i svojstva potpunima (naziv, autor, datum, licenca).',
  'Keep types and properties complete (name, author, date, licence).',
  'potpun',110),
 ('json-ld-neispravan','struktura','upozorenje',
  'Neispravan JSON-LD','Invalid JSON-LD',
  'JSON-LD blok postoji, ali se ne može parsirati kao JSON, pa ga strojevi preskaču.',
  'A JSON-LD block exists but cannot be parsed as JSON, so machines skip it.',
  'Popraviti sintaksu JSON-LD bloka i provjeriti validatorom strukturiranih podataka.',
  'Fix the JSON-LD syntax and check it with a structured data validator.',
  'potpun',120),
 ('microdata-rdfa','struktura','dobro','Microdata/RDFa oznake',
  'Microdata/RDFa markup',
  'Naslovnica nosi Schema.org tipove kroz microdata (itemtype) ili RDFa (typeof).',
  'The homepage carries Schema.org types via microdata (itemtype) or RDFa (typeof).',
  'Nije potrebna radnja; po mogućnosti dopuniti JSON-LD-om.',
  'No action needed; complement with JSON-LD if possible.','potpun',130),
 ('bez-strukturiranih-podataka','struktura','upozorenje',
  'Bez strukturiranih podataka','No structured data',
  'Na naslovnici nema JSON-LD, microdata ni RDFa oznaka, pa strojevi značenje izvode samo iz teksta.',
  'The homepage has no JSON-LD, microdata or RDFa markup, so machines derive meaning from text only.',
  'Dodati JSON-LD s tipom organizacije/mrežnog mjesta i ključnim svojstvima.',
  'Add JSON-LD with the organisation/website type and key properties.',
  'potpun',140),
 ('og-potpun','struktura','dobro','OpenGraph potpun',
  'Complete OpenGraph',
  'Naslovnica ima og:title, og:type, og:image, og:url i og:description.',
  'The homepage has og:title, og:type, og:image, og:url and og:description.',
  'Nije potrebna radnja.','No action needed.','potpun',150),
 ('og-djelomican','struktura','info','OpenGraph djelomičan',
  'Partial OpenGraph',
  'Dio OpenGraph oznaka nedostaje (popis u vrijednosti nalaza), pa dijeljenje i strojno čitanje gube podatke.',
  'Some OpenGraph tags are missing (listed in the finding value), so sharing and machine reading lose data.',
  'Dodati nedostajuće og: oznake, osobito og:image i og:description.',
  'Add the missing og: tags, especially og:image and og:description.',
  'potpun',160),
 ('bez-og','struktura','upozorenje','Bez OpenGraph oznaka',
  'No OpenGraph tags',
  'Naslovnica nema OpenGraph metapodatke.',
  'The homepage has no OpenGraph metadata.',
  'Dodati og:title, og:type, og:image, og:url i og:description.',
  'Add og:title, og:type, og:image, og:url and og:description.',
  'potpun',170),
 ('twitter-card','struktura','dobro','Twitter Card oznake',
  'Twitter Card tags',
  'Naslovnica ima twitter:card metapodatke.',
  'The homepage has twitter:card metadata.',
  'Nije potrebna radnja.','No action needed.','potpun',180),
 ('jezik-sadrzaja','jezik','info','Otkriveni jezik sadržaja',
  'Detected content language',
  'Jezik naslovnice procijenjen iz teksta (stop-riječi i dijakritici); broj je udio hrvatskog u postocima.',
  'Homepage language estimated from text (stop words and diacritics); the number is the Croatian share in percent.',
  'Nije potrebna radnja; služi za mjerenje udjela hrvatskog sadržaja.',
  'No action needed; it measures the Croatian content share.',
  'potpun',190),
 ('lang-atribut','jezik','info','lang atribut',
  'lang attribute',
  'Vrijednost lang atributa html elementa naslovnice.',
  'The lang attribute value of the homepage html element.',
  'Postaviti lang na stvarni jezik sadržaja (npr. hr).',
  'Set lang to the actual content language (e.g. hr).','potpun',200),
 ('lang-nedostaje','jezik','upozorenje','Nema lang atributa',
  'Missing lang attribute',
  'html element naslovnice nema lang atribut, pa strojevi i čitači zaslona jezik nagađaju.',
  'The homepage html element has no lang attribute, so machines and screen readers guess the language.',
  'Dodati lang atribut (npr. <html lang="hr">).',
  'Add a lang attribute (e.g. <html lang="hr">).','potpun',210),
 ('lang-nesklad','jezik','upozorenje','lang ne odgovara sadržaju',
  'lang does not match content',
  'lang atribut navodi drugi jezik od otkrivenog jezika teksta naslovnice.',
  'The lang attribute states a different language than the detected homepage text language.',
  'Uskladiti lang atribut sa stvarnim jezikom sadržaja.',
  'Align the lang attribute with the actual content language.',
  'potpun',220),
 ('hreflang','jezik','dobro','hreflang jezične verzije',
  'hreflang language versions',
  'Naslovnica povezuje jezične verzije hreflang oznakama (popis u vrijednosti).',
  'The homepage links language versions with hreflang tags (listed in the value).',
  'Održavati hreflang popise uzajamnima i potpunima.',
  'Keep hreflang sets reciprocal and complete.','potpun',230),
 ('visejezicno-bez-hreflang','jezik','info',
  'Višejezičan sadržaj bez hreflang oznaka',
  'Multilingual content without hreflang tags',
  'Tekst naslovnice miješa hrvatski i engleski, ali hreflang oznaka nema.',
  'Homepage text mixes Croatian and English but there are no hreflang tags.',
  'Dodati hreflang poveznice na jezične verzije ili razdvojiti jezike po stranicama.',
  'Add hreflang links to language versions or separate languages by page.',
  'potpun',240)
ON CONFLICT (code) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON ai_finding_type,
    domain_ai_finding TO praprod;
GRANT USAGE, SELECT ON SEQUENCE ai_finding_type_id_seq,
    domain_ai_finding_id_seq TO praprod;
