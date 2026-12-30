import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from utils.dokumenti import chunkovi, izvuci_tekst
from utils.dohvat import spremi_content_addressed
from utils.etika import EtikaPobiranja
from utils.html_tools import parse_html
from utils.url_tools import (is_actual_subdomain, is_internal_link,
                             je_datoteka, je_dokument, normalize_url)


def test_normalize_url():
    assert normalize_url("HTTPS://WWW.FFOS.HR/stranica/#odlomak") == \
        "https://www.ffos.hr/stranica"
    assert normalize_url("https://ffos.hr") == "https://ffos.hr/"
    assert normalize_url("https://ffos.hr:443/a?x=1") == "https://ffos.hr/a?x=1"


def test_dokumenti_i_datoteke():
    assert je_dokument("https://ffos.hr/proracun.PDF?ver=2")
    assert je_dokument("https://druga.hr/obrazac.docx")
    assert je_datoteka("https://ffos.hr/slika.jpg")
    assert not je_datoteka("https://ffos.hr/novosti/clanak")
    assert not je_dokument("https://ffos.hr/novosti/clanak")


def test_interne_poveznice_i_poddomene():
    base, root = "www.ffos.unios.hr", "ffos.hr"
    assert is_internal_link("www.ffos.unios.hr", base, root)
    assert is_internal_link("knjiznica.ffos.hr", base, root)
    assert not is_internal_link("gradri.unios.hr", base, root)
    assert is_actual_subdomain("knjiznica.ffos.hr", base, root)
    assert not is_actual_subdomain("www.ffos.hr", base, root)
    assert not is_actual_subdomain("www.ffos.unios.hr", base, root)


def test_parse_html():
    p = parse_html(
        '<html lang="hr"><head><title> Naslov </title>'
        '<meta name="description" content="Opis">'
        '<link rel="stylesheet" href="/stil.css"></head><body>'
        '<a href="/novosti">Novosti</a><a href="/doc.pdf">Dokument</a>'
        '<img src="/slika.png"><script>var x=1;</script>'
        '<p>Tekst stranice</p></body></html>')
    assert p.title == "Naslov"
    assert p.meta_description == "Opis"
    assert p.lang == "hr"
    assert ("/novosti", "Novosti") in p.links
    assert ("/stil.css", "link") in p.resources
    assert ("/slika.png", "img") in p.resources
    assert "Tekst stranice" in p.text
    assert "var x" not in p.text


def test_robots_i_crawl_delay():
    e = EtikaPobiranja(min_razmak_s=2.0, robots_loader=lambda baza:
                       "User-agent: *\nDisallow: /admin/\nCrawl-delay: 5\n")
    assert e.smije_pobirati("https://primjer.hr/novosti")
    assert not e.smije_pobirati("https://primjer.hr/admin/prijava")
    assert e._razmak["primjer.hr"] == 5.0


def test_content_addressed(tmp_path):
    putanja, otisak, novo = spremi_content_addressed(
        str(tmp_path), "html", b"<html>bok</html>", "html")
    assert novo and os.path.exists(putanja)
    assert otisak in putanja and putanja.endswith(".html")
    _, _, novo2 = spremi_content_addressed(
        str(tmp_path), "html", b"<html>bok</html>", "html")
    assert not novo2


def test_izvlacenje_docx_i_chunkovi():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml",
                   "<w:document xmlns:w='urn:x'><w:body><w:p>"
                   "<w:r><w:t>Pozdrav iz dokumenta</w:t></w:r>"
                   "</w:p></w:body></w:document>")
    tekst, alat, verzija, stranice, status, greska = izvuci_tekst(
        buf.getvalue(), "docx")
    assert status == "done" and "Pozdrav iz dokumenta" in tekst
    dijelovi = chunkovi("Recenica. " * 400)
    assert len(dijelovi) > 1
    assert all(len(d) <= 1600 for d in dijelovi)
    assert chunkovi("") == []


def test_red_poslova_skip_locked():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    engine = open(os.path.join(korijen, "crawler/core/engine.py"),
                  encoding="utf-8").read()
    assert "FOR UPDATE SKIP LOCKED" in engine
    assert "DATABASE_URL" in open(
        os.path.join(korijen, "crawler/config/settings.py"),
        encoding="utf-8").read()
    # placeholder konfiguracija je uklonjena
    assert "user:pass" not in engine
