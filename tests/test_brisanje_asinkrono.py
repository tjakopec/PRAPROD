"""Asinkrono brisanje pobiranja sa spinnerom (ADR 0035).

Brisanje velikog pobiranja traje minutama; POST ga samo pokrene u
pozadini i vodi na zaslon stanja, umjesto da zahtjev padne na
proxy timeoutu (504 Gateway Time-out).
"""
import os
import sys
import threading
import time

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

import upravljanje_ui  # noqa: E402
from api import upravljanje as api  # noqa: E402


class _Kursor:
    def __init__(self, red):
        self._red = red

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a):
        pass

    def fetchone(self):
        return self._red


class _Veza:
    def __init__(self, red=("Veliko pobiranje", "paused")):
        self._red = red

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return _Kursor(self._red)


def _cekaj_stanje(wave_id, stanje, rok=5):
    kraj = time.time() + rok
    while time.time() < kraj:
        trenutno = upravljanje_ui.stanje_brisanja(wave_id)
        if trenutno and trenutno["stanje"] == stanje:
            return trenutno
        time.sleep(0.02)
    raise AssertionError(f"stanje nije {stanje}: {trenutno}")


def test_provjera_brisanja_prije_pozadine():
    assert api.provjeri_brisanje_pobiranja(
        _Veza(), 7, "Veliko pobiranje") == "Veliko pobiranje"
    import pytest
    with pytest.raises(ValueError):
        api.provjeri_brisanje_pobiranja(_Veza(), 7, "krivo")
    with pytest.raises(ValueError):
        api.provjeri_brisanje_pobiranja(
            _Veza(("Aktivno", "active")), 7, "Aktivno")
    with pytest.raises(ValueError):
        api.provjeri_brisanje_pobiranja(_Veza(None), 7, "x")


def test_brisanje_radi_u_pozadini_sa_spinnerom():
    otpusti = threading.Event()
    pozivi = []

    def sporo_brisanje(conn, wave_id, potvrda, actor="sustav"):
        pozivi.append(wave_id)
        assert otpusti.wait(5)
        return {"id": wave_id, "name": "Veliko pobiranje", "poslovi": 3,
                "stranice": 10, "datoteke": 4}

    stanje = upravljanje_ui.pokreni_brisanje(
        71, "Veliko pobiranje", "test",
        spoj=lambda: _Veza(), brisi=sporo_brisanje)
    assert stanje["stanje"] == "radi"
    # drugo pokretanje dok radi ne pokrece novo brisanje
    opet = upravljanje_ui.pokreni_brisanje(
        71, "Veliko pobiranje", "test",
        spoj=lambda: _Veza(), brisi=sporo_brisanje)
    assert opet["stanje"] == "radi" and len(pozivi) == 1

    ekran = upravljanje_ui.ekran_brisanje("hr", 71)
    assert 'class="spinner spinner-veliki"' in ekran
    assert "Brisanje pobiranja je u tijeku" in ekran
    assert "location.reload" in ekran
    ekran_en = upravljanje_ui.ekran_brisanje("en", 71)
    assert "Deleting the crawling" in ekran_en

    otpusti.set()
    gotovo = _cekaj_stanje(71, "gotovo")
    assert gotovo["rezultat"]["stranice"] == 10
    ekran = upravljanje_ui.ekran_brisanje("hr", 71)
    assert "Pobiranje je obrisano." in ekran and "stranice: 10" in ekran
    assert 'href="/podaci"' in ekran


def test_greska_brisanja_se_prikazuje():
    def pada(conn, wave_id, potvrda, actor="sustav"):
        raise ValueError("baza nedostupna")

    upravljanje_ui.pokreni_brisanje(
        72, "Veliko pobiranje", "test", spoj=lambda: _Veza(), brisi=pada)
    _cekaj_stanje(72, "greska")
    ekran = upravljanje_ui.ekran_brisanje("hr", 72)
    assert "Brisanje nije uspjelo:" in ekran and "baza nedostupna" in ekran


def test_ekran_bez_brisanja():
    ekran = upravljanje_ui.ekran_brisanje("hr", 999999)
    assert "nema brisanja u tijeku" in ekran


def test_obrazac_i_css_imaju_spinner():
    podaci = open(os.path.join(KORIJEN, "tvrdnje/podaci_ui.py"),
                  encoding="utf-8").read()
    assert 'class="spinner"' in podaci and "onsubmit" in podaci
    assert "brise_se" in podaci
    css = open(os.path.join(KORIJEN, "tvrdnje/static/praprod.css"),
               encoding="utf-8").read()
    assert ".spinner{" in css and "@keyframes vrti" in css
    assert "prefers-reduced-motion" in css


def test_proxy_timeout_za_tvrdnje():
    conf = open(os.path.join(KORIJEN, "ops/proxy/nginx.conf"),
                encoding="utf-8").read()
    dio = conf.split("location /tvrdnje/")[1].split("location / {")[0]
    assert "proxy_read_timeout 600s" in dio
    assert "proxy_send_timeout 600s" in dio
