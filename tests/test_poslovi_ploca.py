import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
import poslovi_ploca as pp

def test_procjena():
    assert pp.procjena_sati(0, 0) == 0
    assert pp.procjena_sati(100, 0) is None
    assert pp.procjena_sati(100, 50) == 2

def test_sazetak_usporedo():
    vrste = [{"ceka": 10, "procjena_sati": 2.0},
             {"ceka": 5, "procjena_sati": None},
             {"ceka": 0, "procjena_sati": 0.0}]
    uk = pp.sazetak(vrste)
    assert uk["ukupno"] == 15 and uk["procjena_sati"] == 2.0
    assert uk["ima_nepoznato"] is True

def test_panel_hr_en():
    vrste = [{"kljuc": "pobiranje", "ceka": 120, "radi": 10,
              "tempo_sat": 60, "procjena_sati": 2.0},
             {"kljuc": "embedding", "ceka": 252000, "radi": 0,
              "tempo_sat": 126000, "procjena_sati": 2.0}]
    for lang, rijec in (("hr", "Poslovi u redu"), ("en", "Jobs in queue")):
        html = pp.panel(lang, vrste, [("14:00", 12), ("15:00", 20)])
        assert rijec in html and "252.000" in html and "<svg" not in html

def test_pauza_vrijedi_za_sve_vrste_poslova():
    # Pauzirano/nacrt pobiranje ne ulazi u red ni u workere svih vrsta;
    # završeno smije dovršiti embedding/OCR/snimke/Lighthouse.
    korijen = os.path.join(os.path.dirname(__file__), "..")
    for put in ("tvrdnje/poslovi_ploca.py", "scripts/embedding_chunkova.py",
                "scripts/vision_ocr_dokumenata.py", "scripts/snimke.py",
                "scripts/lighthouse.py"):
        sadrzaj = open(os.path.join(korijen, put)).read()
        assert "c.status NOT IN ('paused','draft')" in sadrzaj, put
