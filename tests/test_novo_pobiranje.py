"""Novo pobiranje: domene CSV/JSON/tekst, vrste poslova (ADR 0019)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402


def test_zadane_vrste_samo_pobiranje():
    vrste = api.normaliziraj_vrste()
    assert vrste == {"pobiranje": True, "embedding": False, "ocr": False,
                     "snimke": False, "lighthouse": False,
                     "tehnologije": True, "w3c": False, "postkvantna": False,
                     "semantika": False, "sigurnost": False, "graf": False,
                     "portovi": False, "preglednik": False, "ai": False,
                     "mrezna": False, "odrzivost": False}
    vrste = api.normaliziraj_vrste({"embedding": True, "nepoznato": True})
    assert vrste["embedding"] is True and vrste["pobiranje"] is True
    assert api.normaliziraj_opseg("sve") == "sve"
    assert api.normaliziraj_opseg("x") == "naslovnice"


def test_parsiraj_tekst_csv_json():
    assert api.parsiraj_domene("a.hr\nb.hr\n") == [
        ("a.hr", "nepoznata"), ("b.hr", "nepoznata")]
    assert api.parsiraj_domene(
        "domena,kategorija\na.hr,skola\nb.hr,\n", "x.csv") == [
        ("a.hr", "skola"), ("b.hr", "nepoznata")]
    assert api.parsiraj_domene("a.hr;skola\nb.hr;firma", "x.csv") == [
        ("a.hr", "skola"), ("b.hr", "firma")]
    assert api.parsiraj_domene('["a.hr", {"domena": "b.hr",'
                                ' "kategorija": "skola"}]', "x.json") == [
        ("a.hr", "nepoznata"), ("b.hr", "skola")]
    assert api.parsiraj_domene(
        '{"domene": [{"domain": "a.hr"}]}') == [("a.hr", "nepoznata")]
    assert api.parsiraj_domene("") == []


def test_predlosci_se_parsiraju():
    assert api.parsiraj_domene(api.PREDLOZAK_CSV, "predlozak.csv")[0][0] \
        == "primjer.hr"
    podaci = json.loads(api.PREDLOZAK_JSON)
    assert podaci["domene"][0]["domena"] == "primjer.hr"
    assert api.parsiraj_domene(api.PREDLOZAK_JSON, "predlozak.json")


def test_obrazac_novo_pobiranje_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert "Odustani" in hr and 'value="1"' in hr
    assert 'name="vrsta_pobiranje" value="1" checked' in hr
    assert 'name="vrsta_embedding" value="1" checked' not in hr
    assert 'name="vrsta_ocr" value="1" checked' not in hr
    assert 'enctype="multipart/form-data"' in hr
    assert "/podaci/predlozak.csv" in hr
    assert "/podaci/predlozak.json" in hr
    assert "Samo naslovnice" in hr and "Sve stranice" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Cancel" in en and "Job types" in en
    assert "Homepages only" in en


def test_obrazac_vrste_naknadno():
    pobiranje = {"id": 7, "name": "Test", "description": "",
                 "levels_crawling": 1, "status": "paused",
                 "job_crawl": True, "job_embedding": True,
                 "job_ocr": False, "job_screenshots": False,
                 "job_lighthouse": True, "screenshot_scope": "sve",
                 "lighthouse_scope": "naslovnice"}
    html = ui.obrazac_uredi_pobiranje(pobiranje, "hr")
    assert 'action="/upravljanje/val-uredi"' in html
    assert 'name="vrsta_embedding" value="1" checked' in html
    assert 'name="vrsta_ocr" value="1" checked' not in html
    assert '<option value="sve" selected>' in html


def test_workeri_postuju_vrste():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    def sadrzaj(putanja):
        with open(os.path.join(korijen, putanja), encoding="utf-8") as f:
            return f.read()
    assert "c2.job_crawl" in sadrzaj("crawler/core/engine.py")
    assert "c.job_embedding" in sadrzaj("scripts/embedding_chunkova.py")
    assert "c.job_ocr" in sadrzaj("scripts/vision_ocr_dokumenata.py")
    red = sadrzaj("scripts/red_stranica.py")  # ADR 0092
    assert "job_screenshots" in red and "screenshot_scope" in red
    assert "job_lighthouse" in red and "lighthouse_scope" in red
    migracija = sadrzaj("migracije/010_vrste_poslova_pobiranja.sql")
    assert "job_embedding BOOLEAN NOT NULL DEFAULT FALSE" in migracija


def test_multipart_parsiranje():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                    "tvrdnje"))
    import app as tvrdnje_app
    granica = "----testgranica"
    tijelo = (
        f"--{granica}\r\nContent-Disposition: form-data; "
        f'name="naziv"\r\n\r\nTest\r\n'
        f"--{granica}\r\nContent-Disposition: form-data; "
        f'name="datoteka"; filename="domene.csv"\r\n'
        "Content-Type: text/csv\r\n\r\ndomena\na.hr\n"
        f"--{granica}--\r\n").encode()
    podaci, datoteka = tvrdnje_app.parsiraj_multipart(
        tijelo, f"multipart/form-data; boundary={granica}")
    assert podaci["naziv"] == ["Test"]
    assert datoteka[0] == "domene.csv" and "a.hr" in datoteka[1]


def test_novo_pobiranje_zaseban_zaslon_s_odustankom():
    hr = ui.ekran_novo_pobiranje("hr")
    assert "Novo pobiranje" in hr and "Odustani" in hr
    assert 'href="/podaci"' in hr and 'class="gumb-odustani"' in hr
    en = ui.ekran_novo_pobiranje("en")
    assert "New crawling" in en and "Cancel" in en
    popis = ui.prikazi_pobiranja({}, "hr",
                                 {"items": [], "page": 1, "pages": 1,
                                  "total": 0})
    assert 'href="/podaci/novo"' in popis
    assert 'action="/upravljanje/val-novi"' not in popis


def test_unosna_polja_veci_stil():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(korijen, "tvrdnje/app.py"), encoding="utf-8") as f:
        app = f.read()
    with open(os.path.join(korijen, "tvrdnje/static/praprod.css"),
              encoding="utf-8") as f:
        css = f.read()
    assert "input,select,textarea{font:inherit;font-size:1.15rem" in css
    assert "min-height:3.4rem" in css
    assert 'dijelovi == ["podaci", "novo"]' in app


def test_domena_upisana_kao_url_normalizira_se():
    assert api.normaliziraj_domenu("https://www.ffos.unios.hr/") == \
        "ffos.unios.hr"
    assert api.parsiraj_domene("https://www.ffos.unios.hr/\n") == [
        ("ffos.unios.hr", "nepoznata")]
    assert api.parsiraj_domene(
        "domena,kategorija\nhttp://www.primjer.hr/stranica,skola", "x.csv") == [
        ("primjer.hr", "skola")]
