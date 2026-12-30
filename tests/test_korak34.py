"""Testovi koraka 3-4: uvoz uzorka, embedding, re-ekstrakcija, worker."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

import embedding_chunkova  # noqa: E402
import ekstrakcija_dokumenata  # noqa: E402


def test_vektor_literal():
    assert embedding_chunkova.vektor_literal([0.5, -1]) == "[0.5,-1.0]"


def test_ekstenzija():
    assert ekstrakcija_dokumenata.ekstenzija(
        "https://x.hr/a.PDF?v=1") == "pdf"
    assert ekstrakcija_dokumenata.ekstenzija(
        "https://x.hr/bez", "/podaci/resursi/ab/hash.docx") == "docx"


def test_worker_filteri_u_kodu():
    putanja = os.path.join(os.path.dirname(__file__), "..", "crawler",
                           "core", "engine.py")
    kod = open(putanja, encoding="utf-8").read()
    assert "bez_poddomena" in kod and "source, '') <> 'poddomena'" in kod
    assert "crawling_id" in kod


def test_migracija_kategorije():
    putanja = os.path.join(os.path.dirname(__file__), "..", "migracije",
                           "005_kategorije_uzorak.sql")
    sql = open(putanja, encoding="utf-8").read()
    for kod in ("drzava", "lokalna-samouprava", "tvrtke"):
        assert kod in sql
