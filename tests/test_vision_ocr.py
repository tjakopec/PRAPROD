import importlib.util
import os
import sys

PUT = os.path.join(os.path.dirname(__file__), "..", "scripts",
                   "vision_ocr_dokumenata.py")
spec = importlib.util.spec_from_file_location("vision_ocr", PUT)
vision = importlib.util.module_from_spec(spec)
sys.modules["vision_ocr"] = vision
spec.loader.exec_module(vision)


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
    # ADR 0105: greška se ne ponavlja nakon 24 sata.
    assert "interval '24 hours'" not in sql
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
    # ADR 0088: svaki HTTP status greške je završan nalaz za ovo
    # pobiranje (status se zapiše i ide se dalje), i 503.
    assert vision.trajno_nedostupno(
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


def test_trajno_nedostupno_mrtav_host():
    assert vision.trajno_nedostupno(Exception(
        "<urlopen error [Errno 113] No route to host>"))
    assert vision.trajno_nedostupno(Exception(
        "<urlopen error [Errno 111] Connection refused>"))
    assert not vision.trajno_nedostupno(Exception("timed out"))


def test_preuzmi_ne_ponavlja_trajnu_gresku(monkeypatch):
    pozivi = []

    def urlopen(req, timeout=None, context=None):
        pozivi.append(timeout)
        raise Exception("[Errno 113] No route to host")

    monkeypatch.setattr(vision.urllib.request, "urlopen", urlopen)
    try:
        vision.preuzmi("https://mrtav.hr/a.pdf")
        assert False, "moralo je pasti"
    except Exception as e:
        assert "No route" in str(e)
    assert pozivi == [60]


def test_ocr_sve_stranice_vision_samo_bez_teksta(monkeypatch):
    monkeypatch.setattr(
        vision, "tesseract_ocr",
        lambda png: "Dovoljno teksta na prvoj stranici dokumenta."
        if png == b"a" else "")
    pozivi = []
    monkeypatch.setattr(vision, "vision_poziv",
                        lambda model, png: pozivi.append(png) or "")
    tekstovi, alati = vision.ocr_sve_stranice([b"a", b"b"])
    assert len(tekstovi) == 1 and pozivi == []


def test_ocr_sve_stranice_vision_preskace_praznu(monkeypatch):
    monkeypatch.setattr(vision, "tesseract_ocr", lambda png: "")
    monkeypatch.setattr(vision, "stranica_prazna",
                        lambda png: png == b"prazna")
    pozivi = []

    def vision_poziv(model, png):
        pozivi.append(png)
        return "Tekst koji je pročitao vision model dokumenta."

    monkeypatch.setattr(vision, "vision_poziv", vision_poziv)
    tekstovi, alati = vision.ocr_sve_stranice([b"prazna", b"sken"])
    assert pozivi == [b"sken"]
    assert alati == ["vision:deepseek-ocr:3b"]


def _args_batch():
    from types import SimpleNamespace
    return SimpleNamespace(workers=2, preuzmi_nedostajuce=True,
                           bez_vision=False, trajni=True, tvrdnje=False)


def _statistika():
    return {"kandidata": 0, "ocr": 0, "chunkova": 0, "tvrdnji": 0,
            "bez_teksta": 0, "ne_moze_renderirati": 0,
            "nema_datoteke": 0, "greska": 0}


def test_batch_dedup_hash_kopira_rezultat(monkeypatch):
    otisak = "a" * 64
    redovi = [
        (1, "https://x.hr/a.pdf", None, "application/pdf", True,
         otisak, 200, 1),
        (2, "https://y.hr/a.pdf", None, "application/pdf", True,
         otisak, 200, 2),
    ]
    monkeypatch.setattr(vision, "postojeci_tekst",
                        lambda conn, h, pr: None)
    pozivi = []

    def obradi_jedan(red, data_dir, preuzmi, bez_vision=False):
        pozivi.append(red[0])
        return (red[0], red[1], "Tekst dokumenta dovoljno dugačak.",
                "ocr:tesseract-hrv-eng", 3, "ok", None)

    monkeypatch.setattr(vision, "obradi_jedan", obradi_jedan)
    upisano = []
    monkeypatch.setattr(
        vision, "upisi",
        lambda conn, pr, tekst, alat, str_: upisano.append(pr) or (pr, 1))
    monkeypatch.setattr(vision, "oznaci_pokusaj",
                        lambda conn, pr, status, greska=None, **kw: None)
    statistika = _statistika()
    vision._obradi_redove(object(), redovi, _args_batch(), "/tmp",
                          statistika)
    assert pozivi == [1]
    assert sorted(upisano) == [1, 2]
    assert statistika["dedup"] == 1


def test_batch_mrtav_host_sljedbenici_nedostupno(monkeypatch):
    redovi = [
        (i, f"https://mrtav.hr/{i}.pdf", None, "application/pdf",
         True, None, 200, i) for i in (1, 2, 3, 4)]
    monkeypatch.setattr(vision, "postojeci_tekst",
                        lambda conn, h, pr: None)
    pozivi = []

    def obradi_jedan(red, data_dir, preuzmi, bez_vision=False):
        pozivi.append(red[0])
        return (red[0], red[1], None, "", 0, "nedostupno", None,
                "No route to host")

    monkeypatch.setattr(vision, "obradi_jedan", obradi_jedan)
    oznaceno = {}
    monkeypatch.setattr(
        vision, "oznaci_pokusaj",
        lambda conn, pr, status, greska=None, **kw: oznaceno.__setitem__(
            pr, status))
    statistika = _statistika()
    vision._obradi_redove(object(), redovi, _args_batch(), "/tmp",
                          statistika)
    # Najviše 2 pokušaja po hostu; ostali odmah nedostupno.
    assert len(pozivi) == 2
    assert oznaceno == {1: "nedostupno", 2: "nedostupno",
                         3: "nedostupno", 4: "nedostupno"}
