import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import nadzor_oporavak as nadzor


class LazniKursor:
    def __init__(self, zaglavljeni):
        self.zaglavljeni = zaglavljeni
        self.upiti = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=()):
        self.upiti.append((sql, parametri))

    def fetchall(self):
        return self.zaglavljeni


class LaznaVeza:
    def __init__(self, zaglavljeni):
        self.kursor = LazniKursor(zaglavljeni)
        self.commitova = 0

    def cursor(self):
        return self.kursor

    def commit(self):
        self.commitova += 1


def test_zaglavljeni_posao_vraca_se_u_red():
    # Worker nestao (restart pri deployu): posao 'running' bez
    # napretka vraća se u red uz razlog i zapis u log.
    conn = LaznaVeza([(2485, 15, "dib.ffos.hr", "crawler-w13", 1,
                       "active")])
    radnje = nadzor.vrati_zaglavljene(conn, prag_minuta=20)
    assert radnje == [{"id": 2485, "crawling_id": 15,
                       "host": "dib.ffos.hr",
                       "prijasnji_worker": "crawler-w13",
                       "novi_status": "queued"}]
    select = conn.kursor.upiti[0]
    assert "last_progress_at" in select[0]
    assert select[1] == ("20",)
    update = [p for s, p in conn.kursor.upiti
              if s.startswith("UPDATE crawling_domain")]
    assert update[0][0] == "queued"
    assert "crawler-w13" in update[0][1]
    assert any("watchdog:queued" in str(p)
               for _, p in conn.kursor.upiti)
    assert conn.commitova == 1


def test_pauzirano_pobiranje_posao_ceka_pauziran():
    conn = LaznaVeza([(1, 15, "x.hr", "crawler-w1", 1, "paused")])
    radnje = nadzor.vrati_zaglavljene(conn)
    assert radnje[0]["novi_status"] == "paused"


def test_previse_pokusaja_posao_pada_s_razlogom():
    conn = LaznaVeza([(1, 15, "x.hr", "crawler-w1", 10, "active")])
    radnje = nadzor.vrati_zaglavljene(conn, max_pokusaja=10)
    assert radnje[0]["novi_status"] == "failed"


def test_bez_zaglavljenih_nema_radnji():
    conn = LaznaVeza([])
    assert nadzor.vrati_zaglavljene(conn) == []
    assert conn.commitova == 1


class LazniRun:
    def __init__(self, stdout=""):
        self.stdout = stdout
        self.pozivi = []

    def __call__(self, naredba, **kwargs):
        self.pozivi.append(naredba)

        class Rezultat:
            pass
        r = Rezultat()
        r.stdout = self.stdout
        return r


def test_pali_servisi_samo_dopusteni():
    run = LazniRun(
        "praprod-crawler@13.service loaded failed failed x\n"
        "praprod-crawler-poddomene@1.service loaded failed failed x\n"
        "praprod-tvrdnje.service loaded failed failed x\n"
        "neki-drugi.service loaded failed failed x\n")
    assert nadzor.pali_servisi(run=run) == [
        "praprod-crawler@13.service", "praprod-tvrdnje.service"]


def test_restart_uz_hladjenje():
    run = LazniRun()
    zadnji = {}
    pokrenuti = nadzor.ponovno_pokreni(
        ["praprod-w3c.service"], zadnji, sada=1000.0, run=run)
    assert pokrenuti == ["praprod-w3c.service"]
    # Odmah ponovno: hlađenje sprječava restart petlju.
    assert nadzor.ponovno_pokreni(
        ["praprod-w3c.service"], zadnji, sada=1100.0, run=run) == []
    # Nakon hlađenja smije opet.
    assert nadzor.ponovno_pokreni(
        ["praprod-w3c.service"], zadnji, sada=2000.0, run=run) == [
        "praprod-w3c.service"]
    assert run.pozivi == [
        ["systemctl", "restart", "praprod-w3c.service"]] * 2


def test_engine_preuzima_samo_posao_bez_napretka():
    # Preuzimanje u uzmi_posao gleda napredak (heartbeat), ne starost
    # zaključavanja, a claim upisuje last_progress_at.
    putanja = os.path.join(os.path.dirname(__file__), "..",
                           "crawler", "core", "engine.py")
    izvor = open(putanja, encoding="utf-8").read()
    assert "COALESCE(cd.last_progress_at, cd.locked_at)" in izvor
    assert "last_progress_at = CURRENT_TIMESTAMP" in izvor
    assert "zastarjeli_sati" not in izvor
