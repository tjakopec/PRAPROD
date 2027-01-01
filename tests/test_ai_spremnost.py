"""Spremnost za AI i strojno čitanje (ADR 0124): vrsta posla
zadano isključena, botovi/llms.txt, boilerplate, strukturirani
podaci, jezik/hreflang, obrazac i panel hr/en."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api import upravljanje as api  # noqa: E402
import dodatne_analize as da  # noqa: E402
import podaci_ui as ui  # noqa: E402

HR_TEKST = ("Ovo je hrvatski tekst o domeni i sadržaju koji se "
            "pobire za istraživanje promjena na mrežnim mjestima. "
            "Sadržaj je važan za strojno čitanje i za modele koji "
            "uče iz teksta, a jezik se mora točno prepoznati. ")
HTML = f"""<html lang="hr"><head>
<meta property="og:title" content="Primjer">
<meta property="og:type" content="website">
<meta property="og:image" content="https://primjer.hr/slika.jpg">
<meta property="og:url" content="https://primjer.hr/">
<meta property="og:description" content="Opis primjera">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" hreflang="hr" href="https://primjer.hr/">
<link rel="alternate" hreflang="en" href="https://primjer.hr/en">
<script type="application/ld+json">
{{"@context": "https://schema.org", "@type": "WebSite",
  "name": "Primjer"}}</script>
</head><body>
<nav>Početna O nama Kontakt</nav>
<main><p>{HR_TEKST * 4}</p></main>
<footer>Podnožje primjera</footer>
</body></html>"""

ROBOTS = """User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
User-agent: CCBot
Allow: /

User-agent: *
Disallow: /admin
"""


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_vrsta_zadano_iskljucena():
    assert api.VRSTE_POSLOVA["ai"] == "job_ai_readiness"
    assert api.normaliziraj_vrste()["ai"] is False
    assert api.normaliziraj_vrste({"ai": True})["ai"] is True
    assert da.VRSTE["ai"] == ("job_ai_readiness",
                              "ai_readiness_checked_at",
                              "ai_readiness_error")
    assert "ai" in api._UPITI_ZAVRSETKA


def test_obrazac_hr_en_bez_oznake():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert 'name="vrsta_ai" value="1" checked' not in hr
    assert "Spremnost za AI i strojno čitanje" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "AI and machine-reading readiness" in en


def test_botovi_blokirani_dopusteni_llms():
    nalazi = {(n["code"], n["value"]) for n in da.analiziraj_botove(
        ROBOTS, 200, 200, 200, 456)}
    assert ("ai-bot-blokiran", "GPTBot") in nalazi
    assert ("ai-bot-dopusten", "ClaudeBot") in nalazi
    assert ("ai-bot-dopusten", "CCBot") in nalazi
    assert ("llms-txt", "456") in nalazi
    assert ("ai-txt", "") in nalazi


def test_botovi_opca_zabrana_i_bez_pravila():
    blokirani = {n["value"] for n in da.analiziraj_botove(
        "User-agent: *\nDisallow: /\n", 200, 404, 404)
        if n["code"] == "ai-bot-blokiran"}
    assert blokirani == set(da.AI_BOTOVI)
    kodovi = {n["code"] for n in da.analiziraj_botove(
        "User-agent: *\nDisallow: /admin\n", 200, 404, 404)}
    assert "robots-bez-ai-pravila" in kodovi
    assert "llms-txt-nema" in kodovi
    kodovi = {n["code"] for n in da.analiziraj_botove(
        None, 404, None, None)}
    assert kodovi == {"robots-nema"}


def test_omjer_sadrzaja():
    udio, sadrzaj, ukupno = da.omjer_sadrzaja(HTML)
    assert udio > 80 and 0 < sadrzaj <= ukupno
    sum_html = ("<html><body><nav>" + "izbornik " * 100 + "</nav>"
                "<p>Kratak sadržaj.</p><footer>" + "podnožje " * 100
                + "</footer></body></html>")
    udio2, _, _ = da.omjer_sadrzaja(sum_html)
    assert udio2 < 30
    assert da.omjer_sadrzaja("") == (None, 0, 0)


def test_struktura_ispravna_i_neispravna():
    nalazi = {(n["code"], n["value"])
              for n in da.analiziraj_strukturu(HTML)}
    assert ("json-ld", "WebSite") in nalazi
    assert ("og-potpun", "") in nalazi
    assert ("twitter-card", "summary_large_image") in nalazi
    los = ('<html><head><script type="application/ld+json">'
           '{nije json}</script>'
           '<meta property="og:title" content="x"></head></html>')
    nalazi = {(n["code"], n["value"])
              for n in da.analiziraj_strukturu(los)}
    assert ("json-ld-neispravan", "1") in nalazi
    djelomican = [v for k, v in nalazi if k == "og-djelomican"]
    assert djelomican and "og:image" in djelomican[0]
    kodovi = {n["code"] for n in da.analiziraj_strukturu(
        "<html><body>tekst</body></html>")}
    assert "bez-strukturiranih-podataka" in kodovi
    assert "bez-og" in kodovi


def test_jezik_hr_en_lang_hreflang():
    nalazi = {(n["code"], n["value"]): n
              for n in da.analiziraj_jezik(HTML)}
    assert nalazi[("jezik-sadrzaja", "hr")]["value_num"] > 90
    assert ("lang-atribut", "hr") in nalazi
    assert ("hreflang", "en, hr") in nalazi
    en_html = ('<html lang="hr"><body><p>'
               + "This is the English content of the site and it "
                 "is written for the readers of the domain. " * 6
               + "</p></body></html>")
    kodovi = {(n["code"], n["value"])
              for n in da.analiziraj_jezik(en_html)}
    assert ("jezik-sadrzaja", "en") in kodovi
    assert ("lang-nesklad", "hr / en") in kodovi
    kodovi = {n["code"] for n in da.analiziraj_jezik(
        "<html><body>kratko</body></html>")}
    assert "lang-nedostaje" in kodovi


def test_svi_nalazi_zajedno():
    nalazi = da.analiziraj_ai(HTML, ROBOTS, 200, 404, 200, 456)
    kodovi = {n["code"] for n in nalazi}
    assert {"ai-bot-blokiran", "llms-txt", "omjer-sadrzaja",
            "json-ld", "og-potpun", "jezik-sadrzaja",
            "hreflang"} <= kodovi
    omjer = [n for n in nalazi if n["code"] == "omjer-sadrzaja"][0]
    assert omjer["value_num"] > 80


def test_migracija_i_panel():
    sql = _sadrzaj("migracije", "038_ai_spremnost.sql")
    assert "job_ai_readiness" in sql
    assert "ai_finding_type" in sql and "domain_ai_finding" in sql
    assert "llms-txt" in sql and "omjer-sadrzaja" in sql
    domena = {"ai": [{"code": "llms-txt", "category": "botovi",
                      "name_hr": "Ima llms.txt", "name_en": "Has llms.txt",
                      "description_hr": "Opis", "description_en": "Desc",
                      "value": "456", "evidence": "llms.txt HTTP 200",
                      "severity": "dobro", "solution_hr": None,
                      "solution_en": None}]}
    html = ui._statistika_domene_html(domena, "hr") \
        if hasattr(ui, "_statistika_domene_html") else None
    if html is not None:
        assert "Spremnost za AI" in html and "Ima llms.txt" in html
