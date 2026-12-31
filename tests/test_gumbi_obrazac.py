"""Veći gumbi akcija i raspored obrasca pobiranja (ADR 0023)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))

import app  # noqa: E402
import podaci_ui as ui  # noqa: E402


def test_globalni_stil_gumba():
    css = app.CSS_SADRZAJ.decode("utf-8")
    assert "button{font:inherit;font-size:1.15rem" in css
    assert "min-height:3.5rem" in css
    assert "button[type=submit]{background:#cc2229" in css
    assert ".gumb-opasni{" in css
    assert ".obrazac-raspored{display:grid" in css


def test_novo_pobiranje_lijevo_vrste_desno_podaci():
    for lang in ("hr", "en"):
        html = ui.obrazac_novo_pobiranje(lang)
        assert html.index('class="vrste-poslova"') < html.index(
            'name="naziv"')
        assert '<textarea name="opis" rows="3"></textarea>' in html
        assert html.count('class="obrazac-stupac"') == 2


def test_uredi_pobiranje_raspored_i_textarea():
    pobiranje = {"id": 7, "status": "paused", "name": "Test",
                 "description": "Opis <b>", "levels_crawling": 2,
                 "job_crawl": 1, "job_embedding": 0, "job_ocr": 0,
                 "job_screenshots": 0, "job_lighthouse": 0,
                 "screenshot_scope": "naslovnice",
                 "lighthouse_scope": "naslovnice"}
    html = ui.obrazac_uredi_pobiranje(pobiranje, "hr")
    assert html.index('class="vrste-poslova"') < html.index('name="naziv"')
    assert '<textarea name="opis" rows="3">Opis &lt;b&gt;</textarea>' in html
    assert 'class="gumb-primarni"' in html


def test_brisanje_opasni_gumb():
    pobiranje = {"id": 7, "status": "done", "name": "Test"}
    html = ui.akcije_pobiranja(pobiranje, "hr", "/podaci")
    assert 'class="gumb-opasni"' in html
