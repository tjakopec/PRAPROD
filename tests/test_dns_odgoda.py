"""ADR 0122: prolazni DNS pad odgađa domenu na kraj reda,
najviše 3 pokušaja u 15 minuta, bez blokiranja ostalih."""
import os
import socket
import sys
import urllib.error
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from core import engine
from core.page_processor import ProlaznaDnsGreska
from utils.dohvat import je_prolazna_dns_greska

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
SADA = datetime(2027, 1, 1, 10, 10, tzinfo=timezone.utc)


def _kod(putanja):
    with open(os.path.join(KORIJEN, putanja), encoding="utf-8") as f:
        return f.read()


def test_prolazna_dns_greska_samo_privremena():
    privremena = socket.gaierror(
        socket.EAI_AGAIN, "Temporary failure in name resolution")
    assert je_prolazna_dns_greska(privremena)
    assert je_prolazna_dns_greska(urllib.error.URLError(privremena))
    assert je_prolazna_dns_greska(Exception("SERVFAIL"))
    # Trajno nepostojeća domena i ostale greške ne odgađaju se.
    assert not je_prolazna_dns_greska(socket.gaierror(
        socket.EAI_NONAME, "Name or service not known"))
    assert not je_prolazna_dns_greska(
        urllib.error.URLError(ConnectionRefusedError(111, "refused")))
    assert not je_prolazna_dns_greska(TimeoutError("timed out"))
    assert not je_prolazna_dns_greska(Exception("SSL certificate verify failed"))


def test_dns_odluka_tri_pokusaja_u_15_minuta():
    pokusaj, prvi, rok, sljedeci, zavrsno = engine.dns_odluka(0, None, SADA)
    assert (pokusaj, prvi, zavrsno) == (1, SADA, False)
    assert sljedeci == SADA + timedelta(minutes=5)
    assert rok == SADA + timedelta(minutes=15)

    pokusaj, prvi, rok, sljedeci, zavrsno = engine.dns_odluka(
        1, SADA, SADA + timedelta(minutes=5))
    assert pokusaj == 2 and not zavrsno
    assert sljedeci == SADA + timedelta(minutes=10)

    # Drugi pad kasno u prozoru: treći pokušaj najkasnije na roku.
    pokusaj, _, rok, sljedeci, zavrsno = engine.dns_odluka(
        1, SADA, SADA + timedelta(minutes=12))
    assert pokusaj == 2 and not zavrsno and sljedeci == rok

    # Treći pad i pad nakon roka završni su.
    assert engine.dns_odluka(2, SADA, SADA + timedelta(minutes=10))[4]
    assert engine.dns_odluka(1, SADA, SADA + timedelta(minutes=15))[4]


class _Cursor:
    def __init__(self, red):
        self.red = red
        self.upiti = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, parametri=()):
        self.upiti.append((sql, parametri))

    def fetchone(self):
        return self.red


class _Conn:
    def __init__(self, red):
        self.cur = _Cursor(red)
        self.commitova = 0
        self.rollbackova = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commitova += 1

    def rollback(self):
        self.rollbackova += 1


def _greska():
    return ProlaznaDnsGreska(
        42, "https://primjer.hr/",
        urllib.error.URLError(socket.gaierror(
            socket.EAI_AGAIN,
            "Temporary failure in name resolution")))


def test_dns_pad_odgada_na_kraj_reda():
    conn = _Conn(("running", "crawler-w1", 0, None, SADA))
    ishod = engine.zabiljezi_dns_pad(conn, 7, "crawler-w1", _greska())
    assert ishod["zaustavljeno"] == "dns_odgodeno"
    assert ishod["dns_pokusaj"] == 1
    sql = " ".join(u for u, _ in conn.cur.upiti)
    assert "status = 'queued'" in sql
    assert "queue_order = nextval(" in sql
    assert "dns_next_attempt_at = %s" in sql
    assert "is_crawled = FALSE" in sql
    assert conn.commitova == 1


def test_treci_dns_pad_je_zavrsna_greska():
    conn = _Conn(("running", "crawler-w1", 2, SADA,
                  SADA + timedelta(minutes=10)))
    ishod = engine.zabiljezi_dns_pad(conn, 7, "crawler-w1", _greska())
    assert ishod["zaustavljeno"] == "dns_zavrsna_greska"
    assert ishod["dns_pokusaj"] == 3
    sql = " ".join(u for u, _ in conn.cur.upiti)
    assert "status = 'failed'" in sql
    assert "status_code = 999" in sql
    assert "queue_order" not in sql


def test_dns_pad_ne_prepisuje_pauzu_covjeka():
    conn = _Conn(("paused", "crawler-w1", 0, None, SADA))
    ishod = engine.zabiljezi_dns_pad(conn, 7, "crawler-w1", _greska())
    assert ishod["zaustavljeno"] == "dns_pad_prekinut"
    assert len(conn.cur.upiti) == 1  # samo SELECT
    assert conn.rollbackova == 1


def test_red_preskace_odgodjenu_domenu_do_vremena():
    kod = _kod("crawler/core/engine.py")
    assert "dns_next_attempt_at <= CURRENT_TIMESTAMP" in kod
    assert "ORDER BY cd2.crawling_id, cd2.priority DESC, " in kod
    assert "cd2.queue_order, cd2.id" in kod
    # Pauza pobiranja i dalje vrijedi: uzima se samo active.
    assert "c2.status = 'active'" in kod


def test_migracija_037_i_prikaz_hr_en():
    migracija = _kod("migracije/037_dns_odgoda.sql")
    for stupac in ("queue_order", "dns_attempts",
                   "dns_first_failed_at", "dns_next_attempt_at",
                   "dns_last_error"):
        assert stupac in migracija
    assert "037_dns_odgoda.sql" in migracija
    i18n = _kod("tvrdnje/i18n.py")
    assert "DNS pokušaji (od 3)" in i18n
    assert "DNS attempts (of 3)" in i18n
    assert "Sljedeći DNS pokušaj" in i18n
    assert "Next DNS attempt" in i18n
    panel = _kod("tvrdnje/podaci_ui.py")
    assert "stat_dns_pokusaji" in panel
    assert "stat_dns_sljedeci" in panel
