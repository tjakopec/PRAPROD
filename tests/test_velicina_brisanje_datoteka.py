import importlib.util
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "crawler"))

from api import podaci as api
import podaci_ui as ui
from utils.dohvat import Odgovor

spec = importlib.util.spec_from_file_location(
    "brisanje_datoteka",
    os.path.join(KORIJEN, "scripts", "brisanje_datoteka.py"))
brisanje = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brisanje)


def _rez(items):
    return {"items": items, "total": len(items), "page": 1,
            "per_page": 10, "pages": 1}


def test_velicina_iz_zaglavlja_i_tijela():
    # Prevelika datoteka: veličina je metapodatak iz Content-Length.
    odg = Odgovor(200, "https://x.hr/a.pdf",
                  {"content-length": "123456"}, b"x" * 10, prevelik=True)
    assert odg.velicina == 123456
    odg = Odgovor(200, "https://x.hr/", {}, b"abc")
    assert odg.velicina == 3
    odg = Odgovor(200, "https://x.hr/a.pdf", {}, b"x", prevelik=True)
    assert odg.velicina is None


def test_slike_se_ne_brisu():
    assert brisanje.je_slika("image", None, "png")
    assert brisanje.je_slika("other", "image/jpeg", "bin")
    assert brisanje.je_slika("other", None, "webp")
    assert not brisanje.je_slika("document", "application/pdf", "pdf")
    assert not brisanje.je_slika("stylesheet", "text/css", "css")
    assert not brisanje.je_slika("script", None, "js")


def test_sigurna_putanja_samo_podaci():
    assert brisanje.sigurna_putanja("/opt/praprod/podaci/html/ab/x.html")
    assert brisanje.sigurna_putanja("/opt/praprod/snimke/x.jpg") is None
    assert brisanje.sigurna_putanja("../../etc/passwd") is None
    assert brisanje.sigurna_putanja("") is None


def test_uvjet_spremnosti_sve_faze():
    sql = brisanje.SQL_SPREMNA
    assert "c.status = 'done'" in sql
    # ADR 0107: brisanje datoteka ne ceka tvrdnje.
    assert "claims_generated_at" not in sql and "FROM claim" not in sql
    assert "tc.embedding IS NULL" in sql
    assert "ocr_status" in sql and "bez-teksta" in sql
    assert "technologies_checked_at" in sql
    assert "page_w3c_result" in sql


def test_migracija_i_rucna_provjera():
    migracija = open(os.path.join(
        KORIJEN, "migracije/017_velicina_brisanje_datoteka.sql"),
        encoding="utf-8").read()
    for objekt in ("file_deleted_at", "claims_generated_at",
                   "content-length", "char_count"):
        assert objekt in migracija
    # ADR 0105: automatsko brisanje kao servis ukinuto, skripta je
    # ručna provjera bez trajne petlje.
    assert not os.path.exists(os.path.join(
        KORIJEN, "ops/systemd/praprod-brisanje-datoteka.service"))
    skripta = open(os.path.join(
        KORIJEN, "scripts/brisanje_datoteka.py"),
        encoding="utf-8").read()
    assert "--trajni" not in skripta


def test_naznaka_obrisano_hr_en():
    stranica = {"id": 1, "crawling_id": 4, "pobiranje": "Test",
                "crawling_domain_id": 9, "host": "ffos.hr",
                "url": "https://ffos.hr/", "title": "FFOS", "level": 1,
                "status_code": 200, "html_bytes": 1234,
                "file_deleted_at": "2026-12-31 10:00", "lang": "hr",
                "dokumenti": 1, "resursi": 1, "timestamp": None,
                "tehnologije": [], "w3c": None, "lighthouse": None,
                "snimka": None}
    dokumenti = _rez([{"resource_url": "https://ffos.hr/a.pdf",
                       "file_type": "pdf", "file_size_bytes": 2048,
                       "tekst_status": "done", "char_count": 100,
                       "file_deleted_at": "2026-12-31 10:00"}])
    resursi = _rez([{"resource_url": "https://ffos.hr/a.css",
                     "resource_type": "stylesheet", "file_type": "css",
                     "file_size_bytes": 512, "status_code": 200,
                     "file_deleted_at": "2026-12-31 10:00"}])
    hr = ui.prikazi_stranicu({}, "hr", stranica, dokumenti, resursi)
    assert hr.count("Datoteka obrisana") == 3
    en = ui.prikazi_stranicu({}, "en", stranica, dokumenti, resursi)
    assert en.count("File deleted") == 3


def test_disk_ne_broji_obrisane():
    kod = open(os.path.join(KORIJEN, "api/podaci.py"),
               encoding="utf-8").read()
    assert kod.count("file_deleted_at IS NULL") >= 2
