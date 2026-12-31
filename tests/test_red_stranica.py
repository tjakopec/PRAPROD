"""Red snimki/Lighthousea: završna greška i skala (ADR 0092)."""
import importlib.util
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _modul():
    putanja = os.path.join(KORIJEN, "scripts", "red_stranica.py")
    spec = importlib.util.spec_from_file_location("red_stranica", putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _kod(put):
    with open(os.path.join(KORIJEN, put), encoding="utf-8") as f:
        return f.read()


def test_odgoda_i_zavrsna_greska():
    red = _modul()
    assert red.odgoda_sati(1) == 1
    assert red.odgoda_sati(2) == 6
    assert red.odgoda_sati(3) is None  # 3. pokušaj = završno failed
    assert red.odgoda_sati(9) is None


def test_preuzimanje_skip_locked_fifo_heartbeat():
    kod = _kod("scripts/red_stranica.py")
    assert "FOR UPDATE OF j2 SKIP LOCKED" in kod
    assert "ORDER BY j2.crawling_id, j2.page_id" in kod  # FIFO
    assert "heartbeat_at < now() - interval '20 minutes'" in kod
    assert "c.status NOT IN ('paused','draft')" in kod


def test_migracija_red_indeksi_okidac_backfill():
    kod = _kod("migracije/025_red_stranica_snimke_lighthouse.sql")
    assert "CREATE TABLE IF NOT EXISTS page_job" in kod
    assert "UNIQUE(kind, page_id)" in kod
    assert "WHERE status = 'queued'" in kod  # parcijalni indeks reda
    assert "CREATE TRIGGER page_job_stvori_trg" in kod
    assert "greske >= 3 THEN 'failed'" in kod  # postojećih 7 odmah završno


def test_ploca_i_zavrsetak_citaju_red():
    ploca = _kod("tvrdnje/poslovi_ploca.py")
    assert "FROM page_job j" in ploca
    assert "j.next_attempt_at <= now()" in ploca  # ceka = spremno sada
    assert "j.status='running'" in ploca
    assert "TEMPO_MIN" in ploca
    api = _kod("api/upravljanje.py")
    assert api.count("FROM page_job j") == 2  # snimke + lighthouse
    assert "j.status IN ('queued','running')" in api
