import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import upravljanje as api

ZADNJI = datetime(2026, 12, 31, 8, 30, tzinfo=timezone.utc)
RANIJI = datetime(2026, 12, 31, 8, 0, tzinfo=timezone.utc)


class LazniKursor:
    """Aktivna pobiranja + redoslijed (preostalo, zadnji) po vrsti."""

    def __init__(self, aktivna, stanja):
        self.aktivna = aktivna
        self.stanja = list(stanja)
        self.upiti = []
        self.rowcount = 0
        self._red = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=()):
        self.upiti.append((sql, parametri))
        if "FROM crawling" in sql and "status = 'active'" in sql:
            self._red = None
        elif sql.startswith("SELECT count(*)"):
            self._red = (self.stanja.pop(0),)
        elif sql.startswith("SELECT max("):
            self._red = (self.stanja.pop(0),)
        elif sql.startswith("UPDATE crawling SET status = 'done'"):
            self.rowcount = 1
        else:
            self.rowcount = 1

    def fetchall(self):
        return self.aktivna

    def fetchone(self):
        return self._red


class LaznaVeza:
    def __init__(self, aktivna, stanja):
        self.kursor = LazniKursor(aktivna, stanja)
        self.commitova = 0

    def cursor(self):
        return self.kursor

    def commit(self):
        self.commitova += 1


def _aktivno(vrste):
    return [(7, "Test", *(vrste.get(k, False) for k in api.VRSTE_POSLOVA))]


def test_zavrsi_kad_su_svi_zadani_poslovi_gotovi():
    # Uključeni pobiranje, embedding i OCR; datum je zadnji od njihovih
    # poslova, ne trenutak provjere. Isključene vrste se ne pitaju.
    conn = LaznaVeza(
        _aktivno({"pobiranje": True, "embedding": True, "ocr": True}),
        [0, RANIJI, 0, ZADNJI, 0, RANIJI])
    zavrsena = api.zavrsi_gotova_pobiranja(conn)
    assert [p["id"] for p in zavrsena] == [7]
    assert zavrsena[0]["zadnji_posao"] == ZADNJI
    update = [p for s, p in conn.kursor.upiti
              if s.startswith("UPDATE crawling SET status = 'done'")]
    assert update == [(ZADNJI, 7)]
    assert any("status:done:auto" in str(p) for _, p in conn.kursor.upiti)
    assert conn.commitova == 1


def test_ne_zavrsi_dok_bilo_koji_zadani_posao_ceka():
    conn = LaznaVeza(_aktivno({"pobiranje": True, "w3c": True}),
                     [0, RANIJI, 3, None])
    assert api.zavrsi_gotova_pobiranja(conn) == []
    assert not any(s.startswith("UPDATE crawling")
                   for s, _ in conn.kursor.upiti)


def test_prazno_pobiranje_ne_zavrsi_samo():
    # Bez domena pobiranje se ne bira za provjeru (EXISTS u upitu).
    conn = LaznaVeza([], [])
    assert api.zavrsi_gotova_pobiranja(conn) == []
    sql = conn.kursor.upiti[0][0]
    assert "status = 'active'" in sql and "EXISTS" in sql
    assert "crawling_domain" in sql


def test_uvjeti_prate_workere_vrsta():
    # OCR čeka dokumente i slike koje bi worker uzeo sada: nepokušane
    # ili grešku stariju od 24 sata. Svježa greška čeka ponavljanje i
    # ne blokira završetak (ADR 0048); pobiranje čeka i pauziran posao.
    ocr_upit = api._UPITI_ZAVRSETKA["ocr"][0]
    assert "image/%%" in ocr_upit
    assert "pr.ocr_checked_at IS NULL" in ocr_upit
    assert "'ne-moze-renderirati','nema-datoteke','greska'" in ocr_upit
    assert "now() - interval '24 hours'" in ocr_upit
    assert "NOT IN ('ok','bez-teksta')" not in ocr_upit
    assert "'queued','running','paused'" in \
        api._UPITI_ZAVRSETKA["pobiranje"][0]
    korijen = os.path.join(os.path.dirname(__file__), "..")
    unit = open(os.path.join(
        korijen, "ops/systemd/praprod-zavrsetak.service")).read()
    assert "zavrsetak_pobiranja.py --trajni" in unit
    assert "Restart=always" in unit
