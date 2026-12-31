"""W3C valjanost HTML i CSS kao vrsta posla pobiranja (ADR 0034)."""
import importlib.util
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def _modul():
    putanja = os.path.join(KORIJEN, "scripts", "w3c_validacija.py")
    spec = importlib.util.spec_from_file_location("w3c_validacija", putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_w3c_vrsta_zadano_iskljucena():
    assert api.VRSTE_POSLOVA["w3c"] == "job_w3c"
    assert api.normaliziraj_vrste()["w3c"] is False
    assert api.normaliziraj_vrste({"w3c": True})["w3c"] is True


def test_obrazac_w3c_i_opseg_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert 'name="vrsta_w3c" value="1" checked' not in hr
    assert "W3C valjanost HTML i CSS" in hr
    assert 'name="w3c_opseg"' in hr and "W3C: opseg" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "W3C HTML and CSS validity" in en and "W3C: scope" in en
    pobiranje = {"id": 7, "name": "Test", "description": "",
                 "levels_crawling": 1, "status": "paused",
                 "job_crawl": True, "job_w3c": True,
                 "w3c_scope": "sve"}
    uredi = ui.obrazac_uredi_pobiranje(pobiranje, "hr")
    assert 'name="vrsta_w3c" value="1" checked' in uredi


def test_migracija_i_worker_pauza_opseg():
    migracija = _sadrzaj("migracije", "012_w3c_vrsta_posla.sql")
    assert "job_w3c BOOLEAN NOT NULL DEFAULT FALSE" in migracija
    assert "w3c_scope" in migracija and "DROP" not in migracija
    skripta = _sadrzaj("scripts", "w3c_validacija.py")
    assert "c.job_w3c" in skripta
    assert "c.status NOT IN ('paused','draft')" in skripta
    assert "c.w3c_scope = 'sve' OR p.level = 1" in skripta
    assert "page_w3c_error" in skripta and "--trajni" in skripta
    jedinica = _sadrzaj("ops/systemd", "praprod-w3c.service")
    assert "w3c_validacija.py" in jedinica and "--trajni" in jedinica
    assert "Restart=always" in jedinica


def test_trajni_krug_i_obradivo():
    modul = _modul()
    redoslijed = iter([0, 5, 1])
    spavanja = []
    ukupno = modul.run_trajan(limit=5, poll_s=7, max_ciklusa=3,
                              spavaj=spavanja.append,
                              obradi=lambda: next(redoslijed))
    assert ukupno == 6 and spavanja == [7]

    class Cur:
        def __init__(self, red):
            self.red = red
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def execute(self, sql, parametri=()):
            assert "job_w3c" in sql
        def fetchone(self):
            return self.red

    class Conn:
        def __init__(self, red):
            self.red = red
        def cursor(self):
            return Cur(self.red)

    assert modul.pobiranje_obradivo(Conn(("active", True)), 1)
    assert modul.pobiranje_obradivo(Conn(("done", True)), 1)
    assert not modul.pobiranje_obradivo(Conn(("paused", True)), 1)
    assert not modul.pobiranje_obradivo(Conn(("draft", True)), 1)
    assert not modul.pobiranje_obradivo(Conn(("active", False)), 1)


def test_ploca_i_detalji_stranice_w3c():
    ploca = _sadrzaj("tvrdnje", "poslovi_ploca.py")
    assert '"kljuc": "w3c"' in ploca and "c.job_w3c" in ploca
    assert "c.w3c_scope='sve' OR p.level=1" in ploca
    podaci = _sadrzaj("api", "podaci.py")
    assert "w3c_greske_detalji" in podaci and "page_w3c_error" in podaci


def test_cisti_tekst_uklanja_nul():
    modul = _modul()
    assert modul.cisti_tekst("a\x00b\x00") == "a\ufffdb\ufffd"
    assert modul.cisti_tekst(None) is None
    assert modul.cisti_tekst("čćž") == "čćž"
    skripta = _sadrzaj("scripts", "w3c_validacija.py")
    assert "executemany" in skripta and "conn.commit()" in skripta
    assert "--limit 25" in _sadrzaj("ops/systemd", "praprod-w3c.service")


def test_trajni_worker_ne_pada_na_gresku():
    modul = _modul()
    pozivi = []

    def obradi():
        pozivi.append(1)
        if len(pozivi) == 1:
            raise RuntimeError("NUL")
        return 2

    ukupno = modul.run_trajan(limit=25, poll_s=7, max_ciklusa=2,
                              spavaj=lambda s: None, obradi=obradi)
    assert ukupno == 2 and len(pozivi) == 2


def test_w3c_tempo_procjena():
    sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
    import poslovi_ploca as ploca
    # 1 gotova u satu ne smije dati 10 h za 10 poslova (ADR 0041).
    assert ploca.w3c_tempo(1, 0) == ploca.W3C_TEMPO_SAT_MIN
    assert ploca.procjena_sati(10, ploca.w3c_tempo(1, 0)) < 0.1
    assert ploca.w3c_tempo(30, 30) == 180
    assert ploca.w3c_tempo(500, 10) == 500
