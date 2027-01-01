"""Testovi embedding reda (ADR 0051/0093): dedupe, bulk, trajni."""
import hashlib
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
        if "WITH kandidati AS" in sql:
            limit = parametri[-1]
            uzeti, self.conn.redovi = (self.conn.redovi[:limit],
                                       self.conn.redovi[limit:])
            self._redovi = [(1000 + chunk_id, 16, chunk_id, 1, tekst)
                            for chunk_id, tekst in uzeti]
        elif "SELECT DISTINCT ON" in sql:
            self._redovi = self.conn.postojeci
        elif sql.startswith("DELETE FROM embedding_job"):
            self.conn.obrisani_jobovi.extend(parametri[0])

    def executemany(self, sql, upis):
        self.conn.upis.extend(upis)

    def fetchall(self):
        return self._redovi


class LaznaVeza:
    def __init__(self, redovi, postojeci=None):
        self.redovi = list(redovi)
        self.postojeci = postojeci or []
        self.upis = []
        self.sqlovi = []
        self.obrisani_jobovi = []
        self.commitova = 0

    def cursor(self):
        return LazniCursor(self)

    def commit(self):
        self.commitova += 1

    def rollback(self):
        pass


def test_deduplikacija_i_bulk_upis():
    redovi = [(1, "isti tekst"), (2, "isti tekst"), (3, "drugi tekst"),
              (4, "vec postoji")]
    postojeci = [(hashlib.sha256(b"vec postoji").digest(),
                  "[0.3]", "bge-m3")]
    conn = LaznaVeza(redovi, postojeci=postojeci)
    pozivi = []

    def embed(tekstovi):
        pozivi.append(list(tekstovi))
        return [[0.1] * 1024 for _ in tekstovi]

    statistika = ec.obradjuj(conn, batch=256, embed=embed)
    # Jedinstveni novi tekstovi embeddaju se jednom, vektor ide svima;
    # postojeci se kopira hash indeksom samo za ovu stranicu.
    assert sum(len(p) for p in pozivi) == 2
    assert statistika["jedinstvenih"] == 2
    assert statistika["kopirano"] == 1
    assert statistika["upisano"] == 4
    assert len(conn.upis) == 4
    assert {u[2] for u in conn.upis} == {1, 2, 3, 4}
    assert set(conn.obrisani_jobovi) == {1001, 1002, 1003, 1004}
    assert not any("DISTINCT ON (chunk_text)" in sql
                   for sql in conn.sqlovi)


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


def test_greska_backenda_zavrsna_bez_odgode():
    conn = LaznaVeza([(1, "tekst")])

    def embed(tekstovi):
        raise RuntimeError("GPU nedostupan")

    statistika = ec.obradjuj(conn, embed=embed)
    assert statistika["greske"] == 1
    assert statistika["upisano"] == 0
    # ADR 0105: greška je odmah failed, bez odgode/ponavljanja.
    assert any("status = 'failed'" in sql for sql in conn.sqlovi)
    assert not any("next_attempt_at" in sql for sql in conn.sqlovi)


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


def test_trajni_worker_mali_red_ne_spava_30_sekundi():
    rezultati = iter([42, 0])
    spavanja = []
    ukupno = ec.run_trajan(limit=8192, poll_s=30, max_ciklusa=2,
                           spavaj=spavanja.append,
                           obradi=lambda: next(rezultati))
    assert ukupno == 42
    # 42 nova chunka: kratka pauza, ne puni poll; prazan red: poll.
    assert spavanja == [2]


def test_red_fifo_pauza_i_migracija():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    skripta = open(os.path.join(
        korijen, "scripts/embedding_chunkova.py"), encoding="utf-8").read()
    assert "FROM embedding_job j" in skripta
    assert "c.job_embedding" in skripta
    assert "c.status NOT IN ('paused','draft')" in skripta
    assert "ORDER BY j.crawling_id, j.text_chunk_id" in skripta
    assert "FOR UPDATE OF j SKIP LOCKED" in skripta
    migracija = open(os.path.join(
        korijen, "migracije/026_red_embeddinga.sql"),
        encoding="utf-8").read()
    assert "CREATE TABLE IF NOT EXISTS embedding_job" in migracija
    assert "idx_text_chunk_text_hash_embedding" in migracija
    assert "praprod_chunk_hash" in migracija
    assert "praprod_chunk_hash(chunk_text)" in skripta
    assert "embedding_job_stvori_trg" in migracija


def test_systemd_predlozak():
    putanja = os.path.join(os.path.dirname(__file__), "..", "ops",
                           "systemd", "praprod-embedding@.service")
    sadrzaj = open(putanja, encoding="utf-8").read()
    assert "venv-embedding" in sadrzaj
    assert "--trajni" in sadrzaj
    assert "cuda:%i" in sadrzaj
