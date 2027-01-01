"""Dodatne analize kao vrste poslova (ADR 0100): semantika i
licence, sigurnost i privatnost, graf poveznica; šifrarnici,
statistika domene, bez WARC-a."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api import upravljanje as api  # noqa: E402
import dodatne_analize as da  # noqa: E402
import podaci_ui as ui  # noqa: E402

HTML = """<html lang="hr"><head>
<meta name="author" content="Ana Horvat">
<meta property="article:published_time" content="2026-01-02">
<link rel="alternate" hreflang="en" href="https://primjer.hr/en">
<link rel="alternate" type="application/rss+xml"
      href="https://primjer.hr/feed">
<script type="application/ld+json">
{"@type": "ScholarlyArticle", "license":
 "https://creativecommons.org/licenses/by/4.0/"}</script>
</head><body>
<a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC</a>
<a href="https://doi.org/10.1234/primjer.2026">DOI</a>
<p>ORCID https://orcid.org/0000-0002-1825-0097</p>
<script src="https://cdn.tudji.hr/jquery-1.12.4.min.js"></script>
<img src="http://primjer.hr/slika.png">
<form action="http://primjer.hr/prijava">
<input type="password" name="lozinka"></form>
</body></html>"""


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_vrste_zadano_iskljucene():
    assert api.VRSTE_POSLOVA["semantika"] == "job_semantics"
    assert api.VRSTE_POSLOVA["sigurnost"] == "job_security_privacy"
    assert api.VRSTE_POSLOVA["graf"] == "job_link_graph"
    zadane = api.normaliziraj_vrste()
    assert zadane["semantika"] is False
    assert zadane["sigurnost"] is False
    assert zadane["graf"] is False
    ukljucene = api.normaliziraj_vrste(
        {"semantika": True, "sigurnost": True, "graf": True})
    assert ukljucene["semantika"] and ukljucene["graf"]


def test_obrazac_nove_vrste_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    for kljuc in ("semantika", "sigurnost", "graf"):
        assert f'name="vrsta_{kljuc}" value="1" checked' not in hr
    assert "Semantika i licence" in hr
    assert "Sigurnost i privatnost" in hr
    assert "Graf poveznica" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Semantics and licences" in en
    assert "Security and privacy" in en
    assert "Link graph" in en


def test_semantika_nalazi():
    nalazi = {(n["code"], n["value"]) for n in da.analiziraj_semantiku(HTML)}
    kodovi = {k for k, _v in nalazi}
    assert "schema:scholarlyarticle" in kodovi
    assert "cc-by-4.0" in kodovi
    assert "doi" in kodovi and "orcid" in kodovi
    assert "hreflang:en" in kodovi and "jezik:hr" in kodovi
    assert "feed:rss" in kodovi
    assert ("autor", "Ana Horvat") in nalazi


def test_sigurnost_nalazi_bez_vrijednosti_kolacica():
    zaglavlja = {"Set-Cookie": "sesija=tajna-vrijednost; Path=/"}
    nalazi, trece = da.analiziraj_sigurnost(
        HTML, zaglavlja,
        ["https://www.googletagmanager.com/gtag/js?id=G-1",
         "http://primjer.hr/slika.png"],
        "https://primjer.hr/")
    kodovi = {n["code"] for n in nalazi}
    assert {"bez-hsts", "bez-csp", "bez-zastite-okvira",
            "mijesani-sadrzaj", "bez-sri", "obrazac-prijava-http",
            "zastarjela-biblioteka", "kolacic-bez-secure",
            "kolacic-bez-httponly", "kolacic-bez-samesite"} <= kodovi
    # vrijednost kolačića nikad se ne vraća ni pohranjuje
    assert "tajna-vrijednost" not in str(nalazi)
    assert trece and trece[0]["code"] == "google-analytics"


def test_graf_bridovi_i_relacije():
    bridovi = da.agregiraj_bridove(
        [("www.facebook.com", 3), ("github.com", 2),
         ("knjiznica.primjer.hr", 5), ("druga.hr", 1),
         ("druga.hr", 2)], "primjer.hr")
    po_cilju = {b["target_host"]: b for b in bridovi}
    assert po_cilju["facebook.com"]["relation"] == "drustvena-mreza"
    assert po_cilju["github.com"]["relation"] == "repozitorij"
    assert po_cilju["knjiznica.primjer.hr"]["relation"] == "poddomena"
    assert po_cilju["knjiznica.primjer.hr"]["is_external"] is False
    assert po_cilju["druga.hr"]["link_count"] == 3


def test_migracija_i_sifrarnici():
    migracija = _sadrzaj("migracije", "031_dodatne_analize.sql")
    for tablica in ("semantic_type", "domain_semantic_finding",
                    "security_finding_type", "domain_security_finding",
                    "third_party_service", "domain_third_party",
                    "link_relation", "domain_link_edge"):
        assert f"CREATE TABLE IF NOT EXISTS {tablica}" in migracija
    assert "job_semantics" in migracija
    assert "WARC" not in migracija.replace("bez WARC-a", "")
    # port_type je šifrarnik skeniranja portova (migracija 033),
    # browser_security_finding_type sigurnosti preglednika (034),
    # ai_finding_type spremnosti za AI (038),
        # green_finding_type održivosti (040)
    for tablica in api.SIFRARNICI_ANALIZA:
        if tablica not in ("port_type",
                           "browser_security_finding_type",
                           "ai_finding_type",
                               "green_finding_type"):
            assert tablica in migracija


def test_statistika_domene_prikazuje_analize_hr_en():
    domena = {
        "id": 1, "domainname": "primjer.hr", "tehnologije": [],
        "semantika": [{"code": "cc-by-4.0", "category": "licenca",
                       "name_hr": "CC BY 4.0", "name_en": "CC BY 4.0",
                       "value": "creativecommons.org/licenses/by/4.0",
                       "evidence": "rel=license"}],
        "sigurnost": [{"code": "bez-hsts", "category": "zaglavlje",
                       "severity": "upozorenje",
                       "name_hr": "Nema HSTS zaglavlja",
                       "name_en": "Missing HSTS header",
                       "description_hr": "Opis hr",
                       "description_en": "Description en",
                       "solution_hr": "Dodati HSTS",
                       "solution_en": "Add HSTS", "value": "",
                       "evidence": "zaglavlje"}],
        "trece_strane": [{"code": "google-analytics",
                          "name_hr": "Google Analytics",
                          "name_en": "Google Analytics",
                          "host": "www.googletagmanager.com",
                          "resource_count": 2}],
        "graf": [{"code": "vanjska", "name_hr": "Vanjska poveznica",
                  "name_en": "External link",
                  "target_host": "druga.hr", "link_count": 3}],
    }
    hr = ui._panel_statistike_domene(domena, "hr")
    assert "Semantika i licence" in hr and "CC BY 4.0" in hr
    assert "Nema HSTS zaglavlja" in hr and "Dodati HSTS" in hr
    assert "Treće usluge" in hr and "druga.hr" in hr
    en = ui._panel_statistike_domene(domena, "en")
    assert "Semantics and licences" in en
    assert "Missing HSTS header" in en and "Add HSTS" in en
