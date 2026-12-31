"""Testovi ubrzanog embeddinga (ADR 0050): dedupe, bulk, trajni."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import embedding_chunkova as ec  # noqa: E402


class LazniCursor:
    def __init__(self, conn):
        self.conn = conn
        self.rowcount = 0
        self._redovi = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=None):
        self.conn.sqlovi.append(sql)
        if sql.startswith("UPDATE text_chunk tc SET embedding = src"):
            self.rowcount = self.conn.kopirano
        elif "SELECT tc.id" in sql:
            limit = parametri[-1]
            self._redovi = self.conn.redovi[:limit]
            self.conn.redovi = self.conn.redovi[limit:]

    def executemany(self, sql, upis):
        self.conn.upis.extend(upis)

    def fetchall(self):
        return self._redovi


class LaznaVeza:
    def __init__(self, redovi, kopirano=0):
        self.redovi = list(redovi)
        self.kopirano = kopirano
        self.upis = []
        self.sqlovi = []
        self.commitova = 0

    def cursor(self):
        return LazniCursor(self)

    def commit(self):
        self.commitova += 1

    def rollback(self):
        pass


def test_deduplikacija_i_bulk_upis():
    redovi = [(1, "isti tekst"), (2, "isti tekst"), (3, "drugi tekst")]
    conn = LaznaVeza(redovi, kopirano=5)
    pozivi = []

    def embed(tekstovi):
        pozivi.append(list(tekstovi))
        return [[0.1] * 1024 for _ in tekstovi]

    statistika = ec.obradjuj(conn, batch=256, embed=embed)
    # Jedinstveni tekstovi embeddaju se jednom, vektor ide svima.
    assert sum(len(p) for p in pozivi) == 2
    assert statistika["jedinstvenih"] == 2
    assert statistika["kopirano"] == 5
    assert statistika["upisano"] == 5 + 3
    assert len(conn.upis) == 3
    assert {u[2] for u in conn.upis} == {1, 2, 3}


def test_stranicenje_i_sortiranje_po_duljini():
    redovi = [(i, "x" * (100 - i)) for i in range(10)]
    conn = LaznaVeza(redovi)
    duljine = []

    def embed(tekstovi):
        duljine.extend(len(t) for t in tekstovi)
        return [[0.2] * 1024 for _ in tekstovi]

    statistika = ec.obradjuj(conn, batch=4, embed=embed, stranica=6)
    assert statistika["upisano"] == 10
    assert duljine[:6] == sorted(duljine[:6])


def test_trajni_worker_nastavlja_punu_stranicu():
    pozivi = []
    spavanja = []

    def obradi():
        pozivi.append(1)
        return 8192 if len(pozivi) == 1 else 0

    ukupno = ec.run_trajan(limit=8192, max_ciklusa=2,
                           spavaj=spavanja.append, obradi=obradi)
    assert ukupno == 8192
    # Puna stranica nastavlja odmah, bez spavanja izmedju ciklusa.
    assert spavanja == []


def test_uvjet_pauze_i_ukljucene_vrste():
    uvjet, _ = ec._uvjet(None)
    assert "c.job_embedding" in uvjet
    assert "NOT IN ('paused','draft')" in uvjet


def test_systemd_predlozak():
    putanja = os.path.join(os.path.dirname(__file__), "..", "ops",
                           "systemd", "praprod-embedding@.service")
    sadrzaj = open(putanja, encoding="utf-8").read()
    assert "venv-embedding" in sadrzaj
    assert "--trajni" in sadrzaj
    assert "cuda:%i" in sadrzaj
