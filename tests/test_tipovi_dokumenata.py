"""HTTP statusi dokumenata i šifrarnik tipova dokumenata (ADR 0088)."""
import importlib.util
import io
import os
import sys
import urllib.error
import zipfile

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "crawler"))


def _vision():
    put = os.path.join(KORIJEN, "scripts", "vision_ocr_dokumenata.py")
    spec = importlib.util.spec_from_file_location("vision_ocr_mime", put)
    modul = importlib.util.module_from_spec(spec)
    sys.modules["vision_ocr_mime"] = modul
    spec.loader.exec_module(modul)
    return modul


def test_http_status_je_zavrsan_ne_greska():
    vision = _vision()
    for kod in (400, 401, 403, 404, 410, 429, 500, 503, 522):
        greska = urllib.error.HTTPError("u", kod, "x", None, None)
        assert vision.trajno_nedostupno(greska), kod
        assert vision.http_status_greske(greska) == kod
    assert not vision.trajno_nedostupno(Exception("timed out"))
    assert vision.razred_http_statusa(404) == "mrežna trulež"
    assert vision.razred_http_statusa(403) == "pravo pristupa"
    assert vision.razred_http_statusa(500) == "greška poslužitelja"


def test_crawler_status_bez_preuzimanja():
    vision = _vision()
    for kod, razred in ((500, "greška poslužitelja"),
                        (403, "pravo pristupa"),
                        (404, "mrežna trulež")):
        red = (1, "https://x.hr/a.pdf", None, "application/pdf",
               True, None, kod)
        rezultat = vision.obradi_jedan(red, "/tmp", True)
        assert rezultat[5] == "nedostupno"
        assert f"HTTP {kod}" in rezultat[7] and razred in rezultat[7]
        assert rezultat[9] == kod


def test_prepoznaj_mime_iz_sadrzaja():
    from utils.tipovi_dokumenata import prepoznaj_mime
    assert prepoznaj_mime(b"%PDF-1.7 ...", "text/html", "html") == \
        "application/pdf"
    assert prepoznaj_mime(b"\x89PNG\r\n\x1a\n...", None, "jpg") == \
        "image/png"
    assert prepoznaj_mime(b"<html><body>greska", "application/pdf",
                          "pdf") == "text/html"
    assert prepoznaj_mime(b'<?xml?><svg xmlns="x"></svg>', None, "") == \
        "image/svg+xml"
    assert prepoznaj_mime(b"{\\rtf1 ...", None, "doc") == \
        "application/rtf"
    # OOXML po unutarnjim imenima, ODF/EPUB po mimetype zapisu
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<x/>")
    assert prepoznaj_mime(buf.getvalue(), None, "zip").endswith(
        "wordprocessingml.document")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", "<x/>")
    assert prepoznaj_mime(buf.getvalue(), None, "zip") == \
        "application/vnd.oasis.opendocument.text"
    # OLE: ekstenzija odlučuje doc/xls/ppt
    ole = bytes.fromhex("d0cf11e0a1b11ae1") + b"\x00" * 64
    assert prepoznaj_mime(ole, None, "xls") == "application/vnd.ms-excel"
    # nepoznato se ne nagađa
    assert prepoznaj_mime(b"\x01\x02\x03", None, "") is None


def test_novi_format_ceka_podrsku():
    vision = _vision()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        putanja = os.path.join(tmp, "a.xyz")
        with open(putanja, "wb") as f:
            f.write(b"\x01\x02\x03\x04" * 100)
        red = (2, "https://x.hr/a.xyz", putanja,
               "application/x-xyz", True, None, 200)
        rezultat = vision.obradi_jedan(red, tmp, False)
        assert rezultat[5] == "ceka-podrsku"
        assert rezultat[8] == "application/x-xyz"


def test_migracija_i_sifrarnik_hr_en():
    sql = open(os.path.join(KORIJEN, "migracije/024_tipovi_dokumenata.sql"),
               encoding="utf-8").read()
    assert "CREATE TABLE IF NOT EXISTS document_type" in sql
    assert "detected_mime_type" in sql and "document_type_id" in sql
    assert "application/pdf" in sql and "ceka-podrsku" in sql
    assert "processor" in sql
    import i18n
    for lang in ("hr", "en"):
        for kljuc in ("tipovi_dokumenata", "mime_tip", "obradjivac",
                      "status_podrske", "podrska_ceka-podrsku",
                      "podrska_podrzan"):
            assert i18n.t(kljuc, lang), (kljuc, lang)
    api_kod = open(os.path.join(KORIJEN, "api/upravljanje.py"),
                   encoding="utf-8").read()
    assert "list_document_types" in api_kod
    assert "ceka-podrsku" in api_kod  # vraćanje u red kad podrška dođe
    ui_kod = open(os.path.join(KORIJEN, "tvrdnje/upravljanje_ui.py"),
                  encoding="utf-8").read()
    assert "tipovi_dokumenata" in ui_kod and "tip-dokumenta" in ui_kod
    agents = open(os.path.join(KORIJEN, "AGENTS.md"),
                  encoding="utf-8").read()
    assert "Novi format dokumenta" in agents
