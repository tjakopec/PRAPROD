import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
import poslovi_ploca as pp


class LazniKursor:
    def __init__(self):
        self.upiti = []

    def execute(self, sql, parametri=()):
        self.upiti.append((sql, parametri))

    def fetchone(self):
        return (0,)


def test_ploca_ocr_broji_dokumente_slike_i_greske():
    # Ploča mora brojiti isti skup kao worker (dokumenti i slike) i
    # zasebno svježe greške; prije je brojila samo dokumente pa je
    # pokazivala 0 dok je pobiranje ostajalo aktivno (ADR 0048).
    cur = LazniKursor()
    vrste = pp._vrste_za_status(cur, "active", wave_id=14)
    ocr = [v for v in vrste if v["kljuc"] == "ocr"][0]
    assert ocr["greske"] == 0
    ocr_upiti = [sql for sql, _ in cur.upiti if "job_ocr" in sql]
    assert len(ocr_upiti) == 4  # čeka, greške, tempo sat, tempo 10 min
    for sql in ocr_upiti:
        assert "image/%%" in sql
        assert "pr.is_document AND" not in sql
    assert any("pr.ocr_checked_at >= " in sql for sql in ocr_upiti)


def test_panel_prikazuje_ocr_greske_hr_en():
    vrste = [{"kljuc": "ocr", "ceka": 0, "radi": 0, "tempo_sat": 0,
              "procjena_sati": 0.0, "greske": 30}]
    for lang, naziv, greske in (
            ("hr", "OCR/vision dokumenata i slika",
             "greške (ponavljanje za 24 h): 30"),
            ("en", "Document and image OCR/vision",
             "errors (retry after 24 h): 30")):
        html = pp.panel(lang, vrste, [])
        assert naziv in html and greske in html
