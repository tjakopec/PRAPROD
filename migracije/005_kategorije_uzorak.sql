-- 005: kategorije uzorka 100 domena u sifrarnik (korak 3, 2026-12-30)
-- uzorak/uzorak-100.csv ima kategorije drzava/lokalna-samouprava/tvrtke
-- koje nisu bile u sifrarniku; dodaju se da se klasifikacija uzorka
-- sacuva kakva jest (odluka vlasnika: kategorije su sifrarnik u bazi).
INSERT INTO domain_category (code, name_hr, name_en, name_uk, sort_order) VALUES
    ('drzava',            'Država',            'State',             'Держава',        32),
    ('lokalna-samouprava','Lokalna samouprava','Local government',  'Місцеве самоврядування', 34),
    ('tvrtke',            'Tvrtke',            'Companies',         'Компанії',       42)
ON CONFLICT (code) DO NOTHING;
