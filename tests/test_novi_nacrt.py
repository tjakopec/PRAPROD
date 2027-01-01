"""Novi nacrt: kopija pobiranja u nacrt (ADR 0106)."""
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


def test_kopiraj_wave_nacrt_postavke_domene():
    vrste = [True] + [False] * 10
    conn = _Conn([("Top 100", "opis", 2, 100, *vrste,
                   "sve", "naslovnice", "sve"), (42,)])
    rez = api.kopiraj_wave(conn, 7, actor="tjakopec")
    assert rez == {"id": 42, "status": "draft",
                   "name": "Kopija Top 100", "domena": 1}
    sqlovi = [s for s, _ in conn.upiti]
    assert "'draft'" in sqlovi[1] and "thread_count" in sqlovi[1]
    assert conn.upiti[1][1][:4] == ("Kopija Top 100", "opis", 2, 100)
    # kopiraju se samo pocetne domene, bez poddomena/aliasa/podataka
    assert "is_subdomain = FALSE" in sqlovi[2]
    assert "alias_of_id IS NULL" in sqlovi[2]
    assert "'queued'" in sqlovi[2]
    assert "kopija_nacrt" in str(conn.upiti[3][1])
    assert conn.commitano


def test_kopiraj_wave_ne_postoji():
    with pytest.raises(ValueError):
        api.kopiraj_wave(_Conn([None]), 999)


def test_obrisi_domenu_samo_nacrt():
    conn = _Conn([("draft",)])
    assert api.obrisi_domenu_iz_nacrta(conn, 42, 5)["obrisano"] == 1
    assert "DELETE FROM crawling_domain" in conn.upiti[1][0]
    for status in ("active", "paused", "done"):
        with pytest.raises(ValueError):
            api.obrisi_domenu_iz_nacrta(_Conn([(status,)]), 42, 5)


def test_gumb_novi_nacrt_desno_od_zavrsi_hr_en():
    aktivno = {"id": 4, "status": "active"}
    hr = ui.akcije_pobiranja(aktivno, "hr", "/podaci")
    assert hr.index("Završi") < hr.index("Novi nacrt")
    assert 'action="/upravljanje/val-novi-nacrt"' in hr
    en = ui.akcije_pobiranja({"id": 4, "status": "done"}, "en", "/podaci")
    assert "New draft" in en and "Finish" not in en


def test_uredi_nacrt_popis_domena_brisanje_hr_en():
    pobiranje = {"id": 42, "name": "Kopija Top 100", "status": "draft",
                 "description": "opis", "levels_crawling": 2,
                 "thread_count": 100, "job_crawl": True}
    domene = {"items": [{"id": 5, "domainname": "ffos.hr",
                         "kategorija": "skola"}],
              "page": 1, "pages": 1, "total": 1, "per_page": 10}
    hr = ui.prikazi_uredi_pobiranje(pobiranje, "hr", domene=domene)
    assert "ffos.hr" in hr and "Obriši domenu" in hr
    assert 'action="/upravljanje/val-domena-brisi"' in hr
    assert 'name="q_domene"' in hr
    en = ui.prikazi_uredi_pobiranje(pobiranje, "en", domene=domene)
    assert "Delete domain" in en
    # pauzirano: popis/brisanje se ne prikazuje
    pauzirano = ui.prikazi_uredi_pobiranje(
        dict(pobiranje, status="paused"), "hr", domene=domene)
    assert "val-domena-brisi" not in pauzirano
