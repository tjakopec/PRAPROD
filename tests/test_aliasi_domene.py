"""Aliasi domene: automatsko otkrivanje, poddomene aliasa u istom
pobiranju, bez dvostrukog pobiranja (ADR 0040)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from utils.aliasi import (aliasi_iz_pocetne, je_kandidat_za_provjeru,  # noqa: E402
                          potvrdjen_alias)
from utils.url_tools import is_actual_subdomain, is_internal_link  # noqa: E402

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
ROOT = "ffos.unios.hr"
BASE = "www.ffos.unios.hr"
ALIASI = {"ffos.hr"}


def _kod(putanja):
    with open(os.path.join(KORIJEN, putanja), encoding="utf-8") as f:
        return f.read()


def test_alias_iz_preusmjeravanja_i_canonicala():
    assert aliasi_iz_pocetne(ROOT, BASE, "https://www.ffos.hr/",
                             "") == {"ffos.hr": "preusmjeravanje"}
    assert aliasi_iz_pocetne(ROOT, BASE, "https://www.ffos.unios.hr/",
                             "https://www.ffos.hr/") == {
        "ffos.hr": "canonical"}
    # Isti host i roditelj nisu alias.
    assert aliasi_iz_pocetne(ROOT, BASE, "https://www.ffos.unios.hr/",
                             "https://www.ffos.unios.hr/") == {}
    assert aliasi_iz_pocetne(ROOT, BASE, "https://unios.hr/", "") == {}
    # Poddomena i strana domena izvan .hr nisu alias.
    assert aliasi_iz_pocetne(ROOT, BASE, "https://x.ffos.unios.hr/",
                             "https://example.com/") == {}


def test_kandidat_za_provjeru_samo_korijenska_hr():
    assert je_kandidat_za_provjeru("www.ffos.hr", ROOT, BASE, set())
    assert not je_kandidat_za_provjeru("naklada.ffos.hr", ROOT, BASE, set())
    assert not je_kandidat_za_provjeru("ffos.hr", ROOT, BASE, ALIASI)
    assert not je_kandidat_za_provjeru("unios.hr", ROOT, BASE, set())
    assert not je_kandidat_za_provjeru("example.com", ROOT, BASE, set())


def test_potvrdjen_alias_preusmjeravanje_canonical_hash():
    # ffos.hr preusmjerava na ffos.unios.hr.
    assert potvrdjen_alias(ROOT, BASE, "http://www.ffos.unios.hr/", "",
                           "a", "b")
    assert potvrdjen_alias(ROOT, BASE, "https://www.ffos.hr/",
                           "https://www.ffos.unios.hr/", "a", "b")
    assert potvrdjen_alias(ROOT, BASE, "https://www.ffos.hr/", "",
                           "isti", "isti")
    assert not potvrdjen_alias(ROOT, BASE, "https://www.ffos.hr/", "",
                               "a", "b")


def test_poddomene_aliasa_interne_i_u_red():
    assert is_internal_link("naklada.ffos.hr", BASE, ROOT, ALIASI)
    assert is_actual_subdomain("naklada.ffos.hr", BASE, ROOT, ALIASI)
    # Sam alias je ista domena, ne poddomena.
    assert is_internal_link("www.ffos.hr", BASE, ROOT, ALIASI)
    assert not is_actual_subdomain("www.ffos.hr", BASE, ROOT, ALIASI)
    # Bez aliasa ostaje vanjska poveznica.
    assert not is_internal_link("naklada.ffos.hr", BASE, ROOT)


def test_integracija_u_crawleru_i_bazi():
    kod = _kod("crawler/core/page_processor.py")
    assert "aliasi_iz_pocetne" in kod
    assert "_provjeri_kandidata_aliasa" in kod
    assert "crawling_domain_alias" in kod
    # Promocija već viđenih vanjskih poveznica poddomena aliasa.
    assert "external_domain LIKE" in kod
    # Dedupe preko cijelog pobiranja: hash ili konačni URL.
    assert "cd.crawling_id = %s" in kod
    assert "pg.final_url = %s" in kod
    motor = _kod("crawler/core/engine.py")
    assert "FROM crawling_domain_alias" in motor
    migracija = _kod("migracije/014_aliasi_domene.sql")
    assert "CREATE TABLE IF NOT EXISTS crawling_domain_alias" in migracija
    assert "ON DELETE CASCADE" in migracija


def test_prikaz_aliasa_hr_en():
    podaci = _kod("api/podaci.py")
    assert "AS aliasi" in podaci
    assert "host LIKE ANY(%s)" in podaci
    ui = _kod("tvrdnje/podaci_ui.py")
    assert "stat_aliasi" in ui
    i18n = _kod("tvrdnje/i18n.py")
    assert '"stat_aliasi": {"hr": "Aliasi domene"' in i18n
    assert '"en": "Domain aliases"' in i18n


def test_normalizirani_host_www_ili_bez():
    from utils.aliasi import normalizirani_host
    # Netko ima www, netko nema — ista domena (ADR 0065).
    assert normalizirani_host("https://www.ffos.hr/") == "ffos.hr"
    assert normalizirani_host("https://ffos.hr/") == "ffos.hr"
    assert normalizirani_host("www.ffos.unios.hr") == "ffos.unios.hr"
    assert normalizirani_host("ffos.unios.hr") == "ffos.unios.hr"
    assert normalizirani_host("https://naklada.ffos.hr:443/x") == \
        "naklada.ffos.hr"


def test_spajanje_alias_poslova_integracija():
    kod = _kod("crawler/core/page_processor.py")
    assert "_spoji_alias_poslove" in kod
    assert "alias_of_id" in kod
    assert "normalized_host" in kod
    motor = _kod("crawler/core/engine.py")
    assert "cd.alias_of_id IS NULL" in motor
    assert "normalized_host" in motor
    api = _kod("api/upravljanje.py")
    assert "normalized_host" in api
    assert "crawling_domain_alias" in api
    migracija = _kod("migracije/019_alias_spajanje_poslova.sql")
    assert "uq_crawling_domain_normalized_host" in migracija
    assert "alias_of_id" in migracija
    assert "'^www\\.'" in migracija
