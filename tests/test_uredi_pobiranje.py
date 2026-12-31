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
    en = ui.obrazac_uredi_pobiranje(dict(POBIRANJE, status="paused"), "en")
    assert "Edit crawling" in en and "Save changes" in en
    for status in ("active", "done"):
        html = ui.obrazac_uredi_pobiranje(
            dict(POBIRANJE, status=status), "hr")
        assert "val-uredi" not in html and "pauzirajte" in html


def test_akcije_uredi_samo_pauzirano_nacrt():
    for status in ("draft", "paused"):
        assert "#uredi" in ui.akcije_pobiranja(
            dict(POBIRANJE, status=status), "hr", "/podaci")
    for status in ("active", "done"):
        assert "#uredi" not in ui.akcije_pobiranja(
            dict(POBIRANJE, status=status), "hr", "/podaci")
