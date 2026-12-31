"""Tehnologije trajni worker + popis resursa stranice (ADR 0033)."""
import importlib.util
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))


def _modul(ime):
    putanja = os.path.join(KORIJEN, "scripts", ime + ".py")
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_wordpress_iz_meta_generatora_i_resursa():
    teh = _modul("tehnologije")
    html = ('<meta name="generator" content="WordPress 6.5.2">'
            '<link href="/wp-content/themes/x/style.css">')
    nalazi = {n["name"]: n for n in teh.detektiraj(
        html, ["https://www.ffos.unios.hr/wp-includes/js/jquery.min.js"],
        {"Server": "nginx"}, "nginx")}
    assert nalazi["WordPress"]["version"] == "6.5.2"
    assert nalazi["WordPress"]["category"] == "CMS"
    assert "jQuery" in nalazi and "Nginx" in nalazi


def test_wordpress_samo_iz_resursa():
    teh = _modul("tehnologije")
    nalazi = teh.detektiraj("", ["https://primjer.hr/wp-content/a.css"])
    assert [n["name"] for n in nalazi] == ["WordPress"]


def test_trajni_krug_i_pauza_u_metama():
    teh = _modul("tehnologije")
    redoslijed = iter([0, 50, 1])
    spavanja = []
    ukupno = teh.run_trajan(limit=50, poll_s=7, max_ciklusa=3,
                            spavaj=spavanja.append,
                            obradi=lambda: next(redoslijed))
    assert ukupno == 51 and spavanja == [7]
    kod = open(os.path.join(KORIJEN, "scripts", "tehnologije.py"),
               encoding="utf-8").read()
    assert "c.job_technologies" in kod
    assert "c.status NOT IN ('paused','draft')" in kod
    assert "ORDER BY level, id LIMIT 1" in kod
    assert "DELETE FROM domain_technology" in kod
    jedinica = open(os.path.join(
        KORIJEN, "ops/systemd/praprod-tehnologije.service"),
        encoding="utf-8").read()
    assert "tehnologije.py" in jedinica and "--trajni" in jedinica
    assert "Restart=always" in jedinica


def test_vrsta_poslova_zadano_ukljucena():
    from api import upravljanje
    assert upravljanje.VRSTE_POSLOVA["tehnologije"] == "job_technologies"
    assert upravljanje.normaliziraj_vrste()["tehnologije"] is True
    assert upravljanje.normaliziraj_vrste(
        {"tehnologije": False})["tehnologije"] is False


def test_resursi_panel_i_poveznica_na_broj():
    import podaci_ui
    stranica = {"id": 7, "title": "Naslov", "url": "https://primjer.hr/",
                "crawling_id": 1, "pobiranje": "Test",
                "crawling_domain_id": 2, "host": "primjer.hr",
                "status_code": 200, "html_bytes": 10, "level": 1,
                "lang": "hr", "tehnologije": [{"technology_name": "WordPress",
                                               "version": "6.5",
                                               "category_name": "CMS"}],
                "w3c": None, "lighthouse": None, "dokumenti": 0,
                "resursi": 1, "timestamp": None, "snimka": None}
    prazno = {"items": [], "total": 0, "page": 1, "pages": 1}
    resursi = {"items": [{"resource_url": "https://primjer.hr/wp-content/a.css",
                          "resource_type": "stylesheet", "file_type": "css",
                          "file_size_bytes": 123, "status_code": 200}],
               "total": 1, "page": 1, "pages": 1}
    for lang, oznaka in (("hr", "Resursi"), ("en", "Resources")):
        html = podaci_ui.prikazi_stranicu({}, lang, stranica, prazno, resursi)
        assert 'href="#resursi"' in html
        assert "wp-content/a.css" in html and oznaka in html
        assert "WordPress 6.5" in html
