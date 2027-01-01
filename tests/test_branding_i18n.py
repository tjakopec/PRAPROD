import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

import branding
import i18n


def test_logotip_i_boje():
    assert branding.LOGO_PNG[:8] == b"\x89PNG\r\n\x1a\n"
    assert branding.FAVICON_PNG[:8] == b"\x89PNG\r\n\x1a\n"
    assert branding.CRVENA == "#cc2229"
    assert branding.SIVA == "#929496"
    assert "/static/praprod_logo.png" in branding.LOGO_HTML


def test_eu_vidljivost_hr_en():
    for lang in ("hr", "en"):
        assert branding.EU_LOGO_PNG[lang][:8] == b"\x89PNG\r\n\x1a\n"
        footer = branding.eu_footer(lang)
        assert branding.EU_LOGO_URL[lang] in footer
        assert branding.EU_ALT[lang] in footer
        assert "NextGenerationEU" in footer or "Next Generation EU" in footer
    assert "Financira Europska unija" in branding.EU_ALT["hr"]
    assert "Funded by the European Union" in branding.EU_ALT["en"]
    # zaštitni prostor i minimalna istaknutost u vanjskom CSS-u (ADR 0025)
    css = open(os.path.join(KORIJEN, "tvrdnje", "static", "praprod.css"),
               encoding="utf-8").read()
    assert ".eu-vidljivost{" in css
    assert "padding:1rem" in css
    assert "min-width:230px" in css


def test_i18n_svi_kljucevi_na_oba_jezika():
    for kljuc, zapis in i18n.PRIJEVODI.items():
        assert zapis.get("hr"), kljuc
        assert zapis.get("en"), kljuc
    assert i18n.t("nav_posluzitelj", "hr") == "Poslužitelj"
    assert i18n.t("nav_posluzitelj", "en") == "Server"
    assert i18n.t("status_paused", "en") == "Paused"
    assert i18n.jezik_iz_kolacica("en") == "en"
    assert i18n.jezik_iz_kolacica("de") == "hr"
    prekidac = i18n.prekidac("en")
    assert "/jezik/hr" in prekidac and "/jezik/en" in prekidac


def test_app_koristi_logo_eu_i_jezik():
    tekst = open(os.path.join(KORIJEN, "tvrdnje/app.py"),
                 encoding="utf-8").read()
    for dio in ("branding.LOGO_HTML", "branding.eu_footer",
                "branding.FAVICON_LINK", "i18n.prekidac",
                "/static/eu-financira-hr.png", "/static/eu-funded-en.png",
                "#cc2229"):
        assert dio in tekst, dio
    assert "#37c8a3" not in tekst  # stara tirkizna uklonjena


def test_nema_teksta_ispod_loga():
    # Vlasnikova odluka 2026-12-31: ispod loga u bocnoj traci nema teksta
    # "Potvrda tvrdnji o .hr domeni" ni engleske inacice.
    assert "podlogo" not in i18n.PRIJEVODI
    for put in ("tvrdnje/app.py", "tvrdnje/static/praprod.css"):
        tekst = open(os.path.join(KORIJEN, put), encoding="utf-8").read()
        assert "podlogo" not in tekst, put


def test_i18n_kljucevi_koristeni_u_kodu_postoje():
    # Sirovi kljuc (npr. "novi_nacrt") ne smije se prikazati korisniku:
    # svaki i18n.t("kljuc") u tvrdnje/ mora imati hr i en poruku.
    import glob
    import re
    assert i18n.t("novi_nacrt", "hr") == "Novi nacrt"
    assert i18n.t("novi_nacrt", "en") == "New draft"
    nedostaju = set()
    for put in glob.glob(os.path.join(KORIJEN, "tvrdnje", "*.py")):
        tekst = open(put, encoding="utf-8").read()
        for kljuc in re.findall(r"i18n\.t\([\"\x27]([a-z0-9_]+)[\"\x27]", tekst):
            # kljuc s _ na kraju je prefiks dinamickog kljuca (f"status_{x}")
            if not kljuc.endswith("_") and kljuc not in i18n.PRIJEVODI:
                nedostaju.add(kljuc)
    assert not nedostaju, sorted(nedostaju)
