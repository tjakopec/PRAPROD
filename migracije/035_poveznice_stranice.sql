-- ADR 0113: Poveznice na stranici (hide/show panel u Podacima u bazi).
-- Svaka poveznica pronađena na stranici bilježi se jednom s brojem
-- pojavljivanja (duplikati jednom, uz broj). Panel prvo pokazuje
-- razinu na pobiranju i s koje se poveznice došlo (page.parent_id,
-- razina > 1), zatim poveznice grupirane: .hr domena i ostale
-- grupirane prema vršnoj domeni, s brojem po grupi, klikabilne.
-- Idempotentno, bez DROP-a podataka.
CREATE TABLE IF NOT EXISTS page_link (
    id BIGSERIAL PRIMARY KEY,
    page_id BIGINT NOT NULL REFERENCES page(id) ON DELETE CASCADE,
    target_url TEXT NOT NULL,
    target_host VARCHAR(255) NOT NULL,
    link_text TEXT,
    occurrences INT NOT NULL DEFAULT 1,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (page_id, target_url)
);
CREATE INDEX IF NOT EXISTS idx_page_link_page ON page_link (page_id);

-- Backfill za već pobrane stranice: vanjske poveznice iz
-- external_link i unutarnje iz podstranica (parent_id). Broj
-- pojavljivanja za stare podatke nije zabilježen, pa je 1.
INSERT INTO page_link (page_id, target_url, target_host, link_text,
                       occurrences)
SELECT el.page_id, el.external_url, lower(el.external_domain),
       el.link_text, 1
FROM external_link el
ON CONFLICT (page_id, target_url) DO NOTHING;

INSERT INTO page_link (page_id, target_url, target_host, link_text,
                       occurrences)
SELECT p.parent_id, p.url,
       lower(split_part(split_part(p.url, '://', 2), '/', 1)),
       p.title, 1
FROM page p
WHERE p.parent_id IS NOT NULL
ON CONFLICT (page_id, target_url) DO NOTHING;
