"""Brisanje pobiranja mora ukloniti i snimke s relativnom putanjom."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api import upravljanje


def test_relativna_snimka_se_rjesava_ispod_snimke_dir():
    puna = upravljanje.putanja_za_brisanje("2026-12-31/stranica-1.jpg")
    assert puna == os.path.join(
        os.path.realpath(upravljanje.SNIMKE_DIR),
        "2026-12-31", "stranica-1.jpg")


def test_apsolutni_podaci_ostaju():
    putanja = os.path.join(upravljanje.PODACI_DIR, "html", "ab", "x.html")
    assert upravljanje.putanja_za_brisanje(putanja) == os.path.realpath(putanja)


def test_izlazak_iz_direktorija_se_odbija():
    assert upravljanje.putanja_za_brisanje("../tajna.txt") is None
    assert upravljanje.putanja_za_brisanje("/etc/passwd") is None
    assert upravljanje.putanja_za_brisanje("") is None
