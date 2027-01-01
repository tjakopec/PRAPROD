"""Završi samo na pauziranom pobiranju (ADR 0114)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402


class _Cur:
    def __init__(self, conn):
        self.conn = conn
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=None):
        self.conn.upiti.append((sql, parametri))
        self.rowcount = self.conn.rowcounts.pop(0) if self.conn.rowcounts else 1

    def fetchone(self):
        return self.conn.odgovori.pop(0)


class _Conn:
    def __init__(self, odgovori, rowcounts=()):
        self.odgovori = list(odgovori)
        self.rowcounts = list(rowcounts)
        self.upiti = []
        self.commitano = False

    def cursor(self):
        return _Cur(self)

    def commit(self):
        self.commitano = True


@pytest.mark.parametrize("status", ["active", "draft", "done"])
def test_zavrsi_odbijeno_ako_nije_pauzirano(status):
    conn = _Conn([(status,)])
    with pytest.raises(ValueError, match="samo na pauziranom"):
        api.set_wave_status(conn, 4, "done", actor="tjakopec")
    assert not conn.commitano
    assert len(conn.upiti) == 1  # samo provjera statusa, bez UPDATE-a


def test_zavrsi_pauzirano_prekinute_domene():
    # rowcount: provjera, UPDATE crawling, UPDATE domena, log
    conn = _Conn([("paused",)], rowcounts=[1, 1, 7, 1])
    rez = api.set_wave_status(conn, 4, "done", actor="tjakopec")
    assert rez == {"id": 4, "status": "done", "prekinuto_domena": 7}
    assert conn.commitano
    sql_domene, parametri = conn.upiti[2]
    assert "status = 'cancelled'" in sql_domene
    assert "enddate = CURRENT_TIMESTAMP" in sql_domene
    assert "status IN ('queued', 'running', 'paused')" in sql_domene
    assert api.NAPOMENA_PREKINUTA in parametri
    assert "prekinuto_domena" in str(conn.upiti[3][1])


def test_gumb_zavrsi_onemogucen_aktivno_hr_en():
    hr = ui.akcije_pobiranja({"id": 4, "status": "active"}, "hr", "/podaci")
    assert "disabled" in hr and "Završi" in hr
    assert "samo na pauziranom" in hr
    assert "<dialog" not in hr
    en = ui.akcije_pobiranja({"id": 4, "status": "draft"}, "en", "/podaci")
    assert "disabled" in en and "Finish" in en
    assert "only on a paused crawling" in en


def test_gumb_zavrsi_modal_pauzirano_hr_en():
    pobiranje = {"id": 4, "status": "paused", "neodradene": 12}
    hr = ui.akcije_pobiranja(pobiranje, "hr", "/podaci/pobiranje/4")
    assert "<dialog" in hr and "showModal" in hr
    assert "Završiti pobiranje?" in hr
    assert "(12)" in hr and "prekinuta od strane čovjeka" in hr
    assert 'value="done"' in hr and "Odustani" in hr
    assert 'value="/podaci/pobiranje/4"' in hr
    en = ui.akcije_pobiranja(pobiranje, "en", "/podaci")
    assert "Finish the crawling?" in en
    assert "interrupted by a human" in en and "Cancel" in en
