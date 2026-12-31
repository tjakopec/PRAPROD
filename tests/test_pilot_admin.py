"""Admin (pilot) vidi sve pakete i smije ocijeniti tuđu tvrdnju zasebno."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
os.environ.setdefault("TVRDNJE_KOD", "admin-kod")
import app  # noqa: E402
import i18n  # noqa: E402

SVE = [
    {"id": 1, "strucnjak": "velagic", "podrucje": "Sadržaj i nakladništvo"},
    {"id": 2, "strucnjak": "dukic", "podrucje": "Statistika"},
    {"id": 3, "strucnjak": "jakopec", "podrucje": "Pilot"},
]


def test_admin_vidi_sve_pakete():
    assert [t["id"] for t in app.moje_tvrdnje(SVE, "jakopec")] == [1, 2, 3]
    assert [t["id"] for t in app.moje_tvrdnje(SVE, "velagic")] == [1]


def test_pilot_smije_ocjenjivati_tudje_strucnjak_ne():
    assert app.smije_ocjenjivati("jakopec", SVE[0])  # pilot na Velagićevoj
    assert app.smije_ocjenjivati("velagic", SVE[0])  # vlasnik paketa
    assert not app.smije_ocjenjivati("dukic", SVE[0])  # drugi stručnjak ne
    assert not app.smije_ocjenjivati("", SVE[0])


def test_pilot_napomena_hr_en():
    for lang in ("hr", "en"):
        tekst = i18n.t("pilot_ocjena_napomena", lang).format(
            ime="Zoran Velagić")
        assert "Zoran Velagić" in tekst
        assert i18n.t("vasa_pilot_ocjena", lang)
        assert i18n.t("ocjena_strucnjaka", lang)
