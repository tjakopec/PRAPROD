import importlib.util
import os
import sys

PUT = os.path.join(os.path.dirname(__file__), "..", "scripts",
                   "vision_ocr_dokumenata.py")
spec = importlib.util.spec_from_file_location("vision_ocr", PUT)
vision = importlib.util.module_from_spec(spec)
sys.modules["vision_ocr"] = vision
spec.loader.exec_module(vision)


def test_odaberi_prvi_s_tekstom():
    alat, tekst = vision.odaberi_tekst([
        ("vision:deepseek-ocr:3b", ""),
        ("vision:qwen3-vl:8b", "Ovo je dovoljno dugačak tekst stranice."),
        ("ocr:tesseract-hrv-eng", "drugi tekst koji je također dugačak"),
    ])
    assert alat == "vision:qwen3-vl:8b"
    assert tekst.startswith("Ovo je")


def test_odaberi_najdulji_ispod_praga():
    alat, tekst = vision.odaberi_tekst([
        ("vision:deepseek-ocr:3b", "kratko"),
        ("ocr:tesseract-hrv-eng", "malo dulje"),
    ])
    assert alat == "ocr:tesseract-hrv-eng"


def test_odaberi_nista():
    assert vision.odaberi_tekst([("a", ""), ("b", "  ")]) == (None, "")


def test_ekstenzija():
    assert vision.ekstenzija("https://x.hr/a.PDF?v=1") == "pdf"
    assert vision.ekstenzija("https://x.hr/a", "/p/b.docx") == "docx"
