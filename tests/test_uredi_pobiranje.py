"""Uređivanje pobiranja samo pauzirano/nacrt (ADR 0021)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402

POBIRANJE = {"id": 7, "name": "Test", "description": "opis",
             "levels_crawling": 2, "job_crawl": True,
             "job_embedding": False, "job_ocr": False,
             "job_screenshots": False, "job_lighthouse": False,
             "screenshot_scope": "naslovnice",
             "lighthouse_scope": "naslovnice"}


def test_provjeri_uredanje():
    api.provjeri_uredanje("draft")
    api.provjeri_uredanje("paused")
    for status in ("active", "done"):
        with pytest.raises(ValueError):
            api.provjeri_uredanje(status)


def test_obrazac_samo_pauzirano_nacrt_hr_en():
    for status in ("draft", "paused"):
        html = ui.obrazac_uredi_pobiranje(
            dict(POBIRANJE, status=status), "hr")
        assert 'action="/upravljanje/val-uredi"' in html
        assert 'value="Test"' in html and 'value="2"' in html
        assert "Spremi promjene" in html
    en = ui.prikazi_uredi_pobiranje(dict(POBIRANJE, status="paused"), "en")
    assert "Edit crawling" in en and "Save changes" in en
    assert 'href="/podaci/pobiranje/7"' in en  # Odustani na detalje
    for status in ("active", "done"):
        html = ui.obrazac_uredi_pobiranje(
            dict(POBIRANJE, status=status), "hr")
        assert "val-uredi" not in html and "pauzirajte" in html


def test_akcije_uredi_samo_pauzirano_nacrt():
    for status in ("draft", "paused"):
        assert "/podaci/pobiranje/7/uredi" in ui.akcije_pobiranja(
            dict(POBIRANJE, status=status), "hr", "/podaci")
    for status in ("active", "done"):
        assert "/uredi" not in ui.akcije_pobiranja(
            dict(POBIRANJE, status=status), "hr", "/podaci")


def test_detalji_pobiranja_bez_dijela_uredi():
    """Detalji pobiranja nemaju dio Uredi pobiranje (odluka 2026-12-31);
    uređivanje je na zasebnom zaslonu iza opcije u akcijama."""
    pobiranje = dict(POBIRANJE, status="paused", startdate=None,
                     enddate=None)
    rez = {"items": [], "page": 1, "pages": 1, "total": 0}
    for lang in ("hr", "en"):
        html = ui.prikazi_domene({}, lang, pobiranje, rez)
        assert "val-uredi" not in html
        assert "spremi_promjene" not in html
        assert "/podaci/pobiranje/7/uredi" in html  # opcija u akcijama
    zaslon = ui.prikazi_uredi_pobiranje(pobiranje, "hr")
    assert 'action="/upravljanje/val-uredi"' in zaslon


def test_detalji_pobiranja_bez_uvoza_domena():
    """Detalji pobiranja nemaju Uvoz domena (odluka 2026-12-31);
    uvoz je u Novo pobiranje i na zaslonu Uredi pobiranje."""
    pobiranje = dict(POBIRANJE, status="paused", startdate=None,
                     enddate=None)
    rez = {"items": [], "page": 1, "pages": 1, "total": 0}
    for lang in ("hr", "en"):
        html = ui.prikazi_domene({}, lang, pobiranje, rez)
        assert "val-uvoz" not in html
    zaslon = ui.prikazi_uredi_pobiranje(pobiranje, "hr")
    assert 'action="/upravljanje/val-uvoz"' in zaslon
    assert "Uvoz domena (jedna po retku)" in zaslon
    novo = ui.obrazac_novo_pobiranje("hr")
    assert 'name="domene"' in novo and 'name="datoteka"' in novo
    aktivno = ui.prikazi_uredi_pobiranje(
        dict(POBIRANJE, status="active"), "hr")
    assert "val-uvoz" not in aktivno
