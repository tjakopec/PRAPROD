"""Vanjski CSS umjesto inline <style> (ADR 0025)."""
import hashlib
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

import app  # noqa: E402


def test_css_datoteka_i_hash():
    put = os.path.join(KORIJEN, "tvrdnje", "static", "praprod.css")
    sadrzaj = open(put, "rb").read()
    assert sadrzaj == app.CSS_SADRZAJ
    assert app.CSS_HASH == hashlib.sha256(sadrzaj).hexdigest()[:12]
    assert f'href="/static/praprod.css?v={app.CSS_HASH}"' in app.CSS_LINK
    css = sadrzaj.decode("utf-8")
    for pravilo in ("*{box-sizing:border-box}", ".eu-vidljivost{",
                    ".javni-vrh{", ".preskoci{", ".paneli-pobiranja{"):
        assert pravilo in css, pravilo


def test_stranice_bez_inline_stila():
    izvor = open(os.path.join(KORIJEN, "tvrdnje", "app.py"),
                 encoding="utf-8").read()
    assert "<style" not in izvor
    assert izvor.count("{CSS_LINK}") == 3
    prijava = app.Handler._prijava_stranica.__wrapped__ \
        if hasattr(app.Handler._prijava_stranica, "__wrapped__") else None
    assert prijava is None  # samo izvorna provjera, bez poslužitelja
