"""Zaglavlje bez globalnog pretraživanja i napretka tvrdnji (ADR 0081)."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

import app


def _zaglavlje(lang):
    handler = app.Handler.__new__(app.Handler)
    handler._jezik = lambda: lang
    handler._pobiranja = []
    handler._pid = None
    html = handler._okvir("tjakopec", "Naslov", "<p>sadržaj</p>", "/", [], {})
    return html.split("<header>", 1)[1].split("</header>", 1)[0]


def test_zaglavlje_bez_pretrage_i_napretka_hr_en():
    for lang, placeholder in (
            ("hr", "Pretražite tvrdnje, domene, dokaze…"),
            ("en", "Search claims, domains, evidence…")):
        zaglavlje = _zaglavlje(lang)
        assert 'role="search"' not in zaglavlje
        assert 'type="search"' not in zaglavlje
        assert placeholder not in zaglavlje
        assert "napredak-omot" not in zaglavlje
        assert "progressbar" not in zaglavlje
        # ostali elementi zaglavlja ostaju
        assert "/odjava" in zaglavlje
        assert "/jezik/" in zaglavlje
