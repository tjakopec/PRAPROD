"""Tehnologije: šifrarnik, vezna tablica s dokazom, otisci (ADR 0078)."""
import importlib.util
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))


def _modul(ime):
    putanja = os.path.join(KORIJEN, "scripts", ime + ".py")
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


OTISCI = ({
    "WordPress": {
        "cats": [1], "website": "https://wordpress.org",
        "html": "wp-content",
        "meta": {"generator": r"WordPress ([\d.]+)\;version:\1"},
        "implies": ["PHP", "MySQL"]},
    "PHP": {"cats": [27]},
    "MySQL": {"cats": [34]},
    "Nginx": {"cats": [22], "headers": {"Server": "nginx"}},
}, {"1": {"name": "CMS"}, "27": {"name": "Programming languages"},
    "34": {"name": "Databases"}, "22": {"name": "Web servers"}})


def test_otisci_naslovnica_signali_i_implies():
    teh = _modul("tehnologije")
    html = ('<meta name="generator" content="WordPress 6.5.2">'
            '<link href="/wp-content/themes/x/style.css">')
    nalazi = {n["name"]: n for n in teh.detektiraj_otisci(
        html, [], {"Server": "nginx/1.24"}, {}, "https://primjer.hr/",
        OTISCI)}
    assert nalazi["WordPress"]["version"] == "6.5.2"
    assert nalazi["WordPress"]["category"] == "CMS"
    assert nalazi["WordPress"]["signals"]
    assert nalazi["Nginx"]["category_hr"] == "Web poslužitelji"
    # implies: zakljuceno, niza pouzdanost, signal to kaze
    assert nalazi["PHP"]["confidence"] == 50
    assert "zaključeno" in nalazi["PHP"]["signals"][0]["field"]
    assert nalazi["MySQL"]["category_hr"] == "Baze podataka"


def test_spajanje_i_sazetak_dokaza():
    teh = _modul("tehnologije")
    html = '<meta name="generator" content="WordPress 6.5.2">'
    spojeni = teh.spoji_nalaze(
        teh.detektiraj(html, [], {}, ""),
        teh.detektiraj_otisci(html, [], {}, {}, "", OTISCI))
    wp = [n for n in spojeni if n["name"] == "WordPress"][0]
    assert wp["source"] == "webappanalyzer"
    assert len(wp["signals"]) >= 2
    sazetak = teh.sazetak_dokaza(wp)
    assert "WordPress 6.5.2" in sazetak and "naslovnici" in sazetak
    assert teh.kod_tehnologije("Open Journal Systems") == \
        "open-journal-systems"


def test_migracija_sifrarnik_vezna_i_kod():
    sql = open(os.path.join(
        KORIJEN, "migracije/022_tehnologije_sifrarnik.sql"),
        encoding="utf-8").read()
    assert "CREATE TABLE IF NOT EXISTS technology" in sql
    assert "crawling_domain_technology" in sql
    assert "evidence_text" in sql and "signals_jsonb" in sql
    assert "PRIMARY KEY (crawling_domain_id, technology_id)" in sql
    kod = open(os.path.join(KORIJEN, "scripts/tehnologije.py"),
               encoding="utf-8").read()
    # samo naslovnica: resursi stranice, ne cijele domene
    assert "WHERE page_id = %s" in kod
    assert "crawling_domain_technology" in kod
    assert "TEH_DOKAZ_MODEL" in kod
    ops = open(os.path.join(
        KORIJEN, "ops/preuzmi-tehnologije-otiske.sh"),
        encoding="utf-8").read()
    assert "webappanalyzer" in ops and "GPL" in ops


def test_sifrarnik_i_statistika_hr_en():
    import i18n
    import podaci_ui
    import upravljanje_ui
    for lang in ("hr", "en"):
        assert i18n.t("tehnologije_sifrarnik", lang)
        assert i18n.t("stat_tehnologije", lang)
    domena = {
        "id": 1, "host": "primjer.hr", "domainname": "primjer.hr",
        "crawling_id": 1, "pobiranje": "Test", "realurl": "https://primjer.hr/",
        "status": "done", "stranice": 1, "dokumenti": 0, "resursi": 1,
        "tehnologije": [{
            "technology_name": "WordPress", "version": "6.5.2",
            "category_hr": "CMS", "category_en": "CMS",
            "confidence_score": 100,
            "evidence_text": "WordPress prepoznata na naslovnici."}],
    }
    for lang in ("hr", "en"):
        html = podaci_ui._panel_statistike_domene(domena, lang)
        assert "WordPress 6.5.2" in html
        assert "WordPress prepoznata na naslovnici." in html
    assert "list_technologies" in open(
        os.path.join(KORIJEN, "api/upravljanje.py"),
        encoding="utf-8").read()
    assert "tehnologija" in open(
        os.path.join(KORIJEN, "tvrdnje/upravljanje_ui.py"),
        encoding="utf-8").read()
