"""Red snimki/Lighthousea: završna greška i skala (ADR 0092, 0105)."""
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


def test_greska_je_odmah_zavrsna_bez_odgode():
    # ADR 0105: nema odgode ni ponovnog pokušaja.
    kod = _kod("scripts/red_stranica.py")
    assert "odgoda" not in kod.replace("bez odgode", "")
    assert "next_attempt_at" not in kod
    assert "status='failed'" in kod


def test_preuzimanje_skip_locked_fifo_heartbeat():
    kod = _kod("scripts/red_stranica.py")
    assert "FOR UPDATE OF j2 SKIP LOCKED" in kod
    assert "ORDER BY j2.crawling_id, j2.page_id" in kod  # FIFO
    assert "j2.status='queued'" in kod  # running ne preuzima se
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
    # DNS odgoda (ADR 0122) smije imati sljedeći pokušaj;
    # page_job/embedding odgode i dalje nema (ADR 0105).
    assert ploca.count("next_attempt_at") == \
        ploca.count("dns_next_attempt_at")
    assert "j.status='failed'" in ploca  # greške su završne
    assert "j.status='running'" in ploca
    assert "TEMPO_MIN" in ploca
    api = _kod("api/upravljanje.py")
    assert api.count("FROM page_job j") == 2  # snimke + lighthouse
    assert "j.status IN ('queued','running')" in api


def test_red_samo_u_opsegu_migracija_036():
    # ADR 0118: trigger stvara poslove samo u opsegu, red izvan
    # opsega se čisti, uređivanje nadopunjava red.
    from pathlib import Path
    korijen = Path(__file__).resolve().parents[1]
    migracija = (korijen / "migracije" /
                 "036_red_stranica_opseg.sql").read_text()
    assert "c.screenshot_scope = 'sve' OR NEW.level = 1" in migracija
    assert "DELETE FROM page_job" in migracija
    api = (korijen / "api" / "upravljanje.py").read_text()
    assert "_nadopuni_red_stranica" in api
