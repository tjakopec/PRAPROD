import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import nadzor_oporavak as nadzor


class LazniKursor:
    """Tri upita nadzora: pobiranje, page_job, embedding_job."""

    def __init__(self, redovi_po_upitu):
        self.redovi = list(redovi_po_upitu)
        self.upiti = []
        self.rowcount = 1
        self._trenutni = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=()):
        self.upiti.append((sql, parametri))
        if sql.startswith("SELECT"):
            self._trenutni = self.redovi.pop(0) if self.redovi else []

    def fetchall(self):
        return self._trenutni


class LaznaVeza:
    def __init__(self, redovi_po_upitu):
        self.kursor = LazniKursor(redovi_po_upitu)
        self.commitova = 0

    def cursor(self):
        return self.kursor

    def commit(self):
        self.commitova += 1


def test_zaglavljeni_posao_zaustavlja_se_bez_ponovnog_pokusaja():
    # ADR 0105: zaglavljen posao ne vraća se u red nego pada kao
    # završna greška s razlogom; ljudi odlučuju dalje.
    conn = LaznaVeza([[(2485, 15, "dib.ffos.hr", "crawler-w13", 1)],
                      [], []])
    radnje = nadzor.zaustavi_zaglavljene(conn, prag_minuta=20)
    assert radnje == [{"vrsta": "pobiranje", "id": 2485,
                       "crawling_id": 15, "host": "dib.ffos.hr",
                       "prijasnji_worker": "crawler-w13",
                       "novi_status": "failed"}]
    select = conn.kursor.upiti[0]
    assert "last_progress_at" in select[0]
    assert "c.status = 'active'" in select[0]  # pauza se ne dira
    assert select[1] == ("20",)
    update = [(s, p) for s, p in conn.kursor.upiti
              if s.startswith("UPDATE crawling_domain")]
    assert "status = 'failed'" in update[0][0]
    assert "zaglavljen" in update[0][1][0]
    assert "prekinut bez ponovnog pokušaja" in update[0][1][0]
    assert "crawler-w13" in update[0][1][0]
    assert any("zaglavljen:failed" in str(p)
               for _, p in conn.kursor.upiti)
    assert any("nadzor-zaglavljeni" in str(p)
               for _, p in conn.kursor.upiti)
    assert not any("'queued'" in s for s, _ in conn.kursor.upiti)
    assert conn.commitova == 1


def test_zaglavljeni_page_i_embedding_poslovi():
    conn = LaznaVeza([[], [(9, 15, "snimke", 1, "https://x.hr/")],
                      [(3, 15, 1, 77)]])
    radnje = nadzor.zaustavi_zaglavljene(conn)
    assert [(r["vrsta"], r["id"], r["novi_status"]) for r in radnje] == [
        ("snimke", 9, "failed"), ("embedding", 3, "failed")]
    sqlovi = [s for s, _ in conn.kursor.upiti]
    assert any(s.startswith("UPDATE page_job SET status = 'failed'")
               for s in sqlovi)
    assert any(s.startswith("UPDATE embedding_job SET status = 'failed'")
               for s in sqlovi)
    # Pauzirano/nacrt pobiranje ne dira se ni u jednom upitu.
    assert all("paused" in s for s in sqlovi if s.startswith("SELECT")
               and "page_job" in s or s.startswith("SELECT")
               and "embedding_job" in s)


def test_bez_zaglavljenih_nema_radnji():
    conn = LaznaVeza([[], [], []])
    assert nadzor.zaustavi_zaglavljene(conn) == []
    assert conn.commitova == 1


def test_nadzor_ne_restartira_servise():
    kod = open(os.path.join(os.path.dirname(__file__), "..", "scripts",
                            "nadzor_oporavak.py"),
               encoding="utf-8").read()
    assert "systemctl" not in kod
    assert "ponovno_pokreni" not in kod
    assert "pali_servisi" not in kod


def test_engine_uzima_samo_queued():
    # Crawler samostalno ne preuzima zastarjeli running (ADR 0105);
    # claim upisuje last_progress_at za nadzor zaglavljenih.
    putanja = os.path.join(os.path.dirname(__file__), "..",
                           "crawler", "core", "engine.py")
    izvor = open(putanja, encoding="utf-8").read()
    assert "last_progress_at = CURRENT_TIMESTAMP" in izvor
    assert "zastarjeli_sati" not in izvor
