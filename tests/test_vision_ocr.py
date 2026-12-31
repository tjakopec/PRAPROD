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


def test_trajni_worker_pun_batch_i_spavanje():
    from types import SimpleNamespace
    args = SimpleNamespace(limit=12, poll_seconds=30)
    rezultati = iter([12, 3, 0])
    spavanja = []
    ukupno = vision.run_trajan(
        args, max_ciklusa=3, spavaj=spavanja.append,
        obradi=lambda: next(rezultati))
    assert ukupno == 15
    # Pun batch odmah nastavlja; nepotpun čeka poll razmak.
    assert spavanja == [30]


def test_trajni_worker_ne_pada_na_gresci_ciklusa():
    from types import SimpleNamespace
    args = SimpleNamespace(limit=12, poll_seconds=30)
    pozivi = []

    def obradi():
        pozivi.append(1)
        if len(pozivi) == 1:
            raise RuntimeError("baza nedostupna")
        return 2

    spavanja = []
    assert vision.run_trajan(args, max_ciklusa=2,
                             spavaj=spavanja.append,
                             obradi=obradi) == 2
    assert spavanja == [30]


def test_kandidati_oznaka_pokusaja_i_dokumenti_prvi():
    class Kursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri):
            self.sql = sql
            self.parametri = parametri

        def fetchall(self):
            return []

    class Veza:
        def __init__(self):
            self.kursor = Kursor()

        def cursor(self):
            return self.kursor

    conn = Veza()
    assert vision.kandidati(conn, limit=12, slike=True,
                            preuzmi_nedostajuce=True) == []
    sql = conn.kursor.sql
    assert "c.job_ocr" in sql
    assert "c.status NOT IN ('paused','draft')" in sql
    assert "coalesce(dt.char_count, 0) > %s" in sql
    assert "pr.ocr_checked_at IS NULL" in sql
    assert "interval '24 hours'" in sql
    assert ("ORDER BY cd.crawling_id, pr.is_document DESC, pr.id"
            in sql)
    assert conn.kursor.parametri == [vision.MIN_ZNAKOVA]


def test_systemd_trajni_ocr_worker():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    unit = open(os.path.join(
        korijen, "ops/systemd/praprod-vision-ocr.service")).read()
    assert "Type=simple" in unit
    assert "Restart=always" in unit
    assert "--trajni --limit 32 --poll-seconds 30" in unit
    assert "--preuzmi-nedostajuce --tvrdnje --slike --workers 8" in unit
    migracija = open(os.path.join(
        korijen, "migracije/015_ocr_pokusaj.sql")).read()
    assert "ocr_checked_at" in migracija
    assert "ocr_status" in migracija


def test_libreoffice_vlastiti_profil_po_konverziji():
    izvor = open(PUT).read()
    assert "-env:UserInstallation=" in izvor


def test_trajno_nedostupno_404_dns():
    import urllib.error
    assert vision.trajno_nedostupno(
        urllib.error.HTTPError("u", 404, "Not Found", None, None))
    assert vision.trajno_nedostupno(
        urllib.error.HTTPError("u", 410, "Gone", None, None))
    assert not vision.trajno_nedostupno(
        urllib.error.HTTPError("u", 503, "Unavailable", None, None))
    assert vision.trajno_nedostupno(Exception(
        "<urlopen error [Errno -2] Name or service not known>"))
    assert not vision.trajno_nedostupno(Exception("timed out"))


def test_svg_tekst_bez_ocr():
    svg = (b'<svg><text x="1">Sveuciliste</text>'
           b'<text>u <tspan>Osijeku</tspan></text></svg>')
    assert vision.svg_tekst(svg) == "Sveuciliste u Osijeku"
    assert vision.svg_tekst(b"<svg><rect/></svg>") == ""


def test_renderiraj_vraca_razlog():
    stranice, razlog = vision.renderiraj(b"nista", "xyz")
    assert stranice == [] and "xyz" in razlog
