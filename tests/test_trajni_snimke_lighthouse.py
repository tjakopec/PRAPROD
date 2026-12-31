"""Trajni workeri snimki i Lighthousea (ADR 0031)."""
import importlib.util
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _modul(ime):
    putanja = os.path.join(KORIJEN, "scripts", ime + ".py")
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _kod(ime):
    with open(os.path.join(KORIJEN, "scripts", ime + ".py"),
              encoding="utf-8") as f:
        return f.read()


def test_trajni_krug_spava_na_praznom_i_nastavlja_na_punom_batchu():
    for ime, limit in (("snimke", 20), ("lighthouse", 5)):
        modul = _modul(ime)
        redoslijed = iter([0, limit, 1])
        spavanja = []
        ukupno = modul.run_trajan(
            limit=limit, poll_s=7, max_ciklusa=3,
            spavaj=spavanja.append, obradi=lambda: next(redoslijed))
        assert ukupno == limit + 1, ime
        assert spavanja == [7], ime  # pun batch ne spava


def test_mete_pauza_vrsta_opseg_i_odgoda_greske():
    snimke = _kod("snimke")
    assert "c.job_screenshots AND c.status NOT IN ('paused','draft')" in snimke
    assert "c.screenshot_scope = 'sve' OR p.level = 1" in snimke
    assert "s.status = 'greska'" in snimke and "interval '1 hour'" in snimke
    assert "pobiranje_obradivo(conn, r[\"crawling_id\"])" in snimke
    lh = _kod("lighthouse")
    assert "c.job_lighthouse AND c.status NOT IN ('paused','draft')" in lh
    assert "c.lighthouse_scope = 'sve' OR p.level = 1" in lh
    assert "l.status = 'greska'" in lh and "interval '1 hour'" in lh
    assert "pobiranje_obradivo(conn, r[\"crawling_id\"])" in lh


def test_systemd_jedinice_trajne():
    for jedinica, skripta in (("praprod-snimke.service", "snimke.py"),
                              ("praprod-lighthouse.service",
                               "lighthouse.py")):
        with open(os.path.join(KORIJEN, "ops/systemd", jedinica),
                  encoding="utf-8") as f:
            sadrzaj = f.read()
        assert skripta in sadrzaj and "--trajni" in sadrzaj
        assert "Restart=always" in sadrzaj
