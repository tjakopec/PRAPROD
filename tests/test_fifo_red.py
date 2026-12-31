"""Red poslova FIFO po pobiranju: novo na kraj (ADR 0072)."""
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _kod(putanja):
    with open(os.path.join(KORIJEN, putanja), encoding="utf-8") as f:
        return f.read()


def test_crawler_najstarije_pobiranje_prvo():
    kod = _kod("crawler/core/engine.py")
    assert "ORDER BY cd2.crawling_id, cd2.priority DESC, cd2.id" in kod
    assert "ORDER BY cd2.priority DESC, cd2.id" not in kod


def test_workeri_po_domeni_fifo_pobiranja():
    for putanja in ("scripts/tehnologije.py",
                    "scripts/statistika_domene.py",
                    "scripts/postkvantna_provjera.py"):
        kod = _kod(putanja)
        assert "ORDER BY cd.crawling_id, cd.id" in kod, putanja
        assert "ORDER BY cd.id" not in kod, putanja


def test_workeri_po_stranici_fifo_pobiranja():
    for putanja in ("scripts/snimke.py", "scripts/lighthouse.py",
                    "scripts/w3c_validacija.py"):
        kod = _kod(putanja)
        assert "ORDER BY cd.crawling_id, p.id" in kod, putanja


def test_ocr_fifo_pobiranja_dokumenti_prije_slika():
    kod = _kod("scripts/vision_ocr_dokumenata.py")
    assert ("ORDER BY cd.crawling_id, pr.is_document DESC, pr.id"
            in kod)
