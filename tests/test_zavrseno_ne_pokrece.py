"""Završeno pobiranje ne može se više pokrenuti (ADR 0116)."""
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
        self.rowcount = 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=None):
        self.conn.upiti.append((sql, parametri))

    def fetchone(self):
        return self.conn.odgovori.pop(0)


class _Conn:
    def __init__(self, odgovori):
        self.odgovori = list(odgovori)
        self.upiti = []
        self.commitano = False

    def cursor(self):
        return _Cur(self)

    def commit(self):
        self.commitano = True


@pytest.mark.parametrize("status", ["active", "paused", "draft", "done"])
def test_zavrseno_se_ne_pokrece(status):
    conn = _Conn([("done",)])
    with pytest.raises(ValueError, match="ne može se više pokrenuti"):
        api.set_wave_status(conn, 4, status, actor="tjakopec")
    assert not conn.commitano
    assert len(conn.upiti) == 1  # samo provjera, bez UPDATE-a


def test_nacrt_se_pokrece():
    conn = _Conn([("draft",)])
    rez = api.set_wave_status(conn, 4, "active", actor="tjakopec")
    assert rez["status"] == "active" and conn.commitano


def test_gumb_pokreni_onemogucen_zavrseno_hr_en():
    hr = ui.akcije_pobiranja({"id": 4, "status": "done", "name": "x"},
                             "hr", "/podaci")
    assert "disabled" in hr and "Pokreni" in hr
    assert "ne može se više pokrenuti" in hr
    assert "Novi nacrt" in hr  # kopija ostaje moguća
    assert 'value="active"' not in hr
    en = ui.akcije_pobiranja({"id": 4, "status": "done", "name": "x"},
                             "en", "/podaci")
    assert "cannot be started again" in en and "New draft" in en
