"""Tvrdnje se tijekom pobiranja ne kreiraju (ADR 0107)."""
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _citaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_ocr_worker_ne_kreira_tvrdnje():
    kod = _citaj("scripts", "vision_ocr_dokumenata.py")
    assert "INSERT INTO claim" not in kod
    assert "tvrdnja_za_dokument" not in kod
    for jedinica in ("praprod-vision-ocr.service",
                     "praprod-vision-ocr@.service"):
        assert "--tvrdnje" not in _citaj("ops", "systemd", jedinica)


def test_brisanje_datoteka_ne_ceka_tvrdnje():
    kod = _citaj("scripts", "brisanje_datoteka.py")
    assert "claims_generated_at" not in kod
    assert "FROM claim" not in kod
