"""Cosmograph graf poveznica (ADR 0119): lokalni bundle, dva
gumba (domene/poddomene i stranice), nova kartica pune širine
bez izbornika, gore podaci o pobiranju, hr/en."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import i18n  # noqa: E402
import upravljanje_ui as ui  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


class _Stupac:
    def __init__(self, name):
        self.name = name


class _Kursor:
    """Lažni kursor: redom vraća pripremljene rezultate."""

    def __init__(self, rezultati):
        self.rezultati = rezultati
        self.description = []
        self._redovi = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, upit, parametri=None):
        stupci, redovi = self.rezultati.pop(0)
        self.description = [_Stupac(s) for s in stupci]
        self._redovi = redovi

    def fetchone(self):
        return self._redovi[0] if self._redovi else None

    def fetchall(self):
        return self._redovi


class _Veza:
    def __init__(self, rezultati):
        self.rezultati = rezultati

    def cursor(self):
        return _Kursor(self.rezultati)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_POBIRANJE = (["id", "name", "status", "startdate", "enddate",
               "levels_crawling", "thread_count"],
              [(21, "Top 1M sve vrste", "active",
                "2027-01-01 10:10:00+01", None, 3, 100)])


def test_cosmograph_domene_cvorovi_bridovi():
    veza = _Veza([_POBIRANJE, (["count"], [(2,)]),
                  (["izvor", "cilj", "tezina", "vanjski"],
                   [("ffos.hr", "unios.hr", 5, False),
                    ("ffos.hr", "google.com", 3, True)])])
    graf = api.graf_cosmograph(veza, 21, "domene")
    assert graf["pobiranje"]["name"] == "Top 1M sve vrste"
    assert graf["ukupno_bridova"] == 2 and not graf["skraceno"]
    nazivi = {c["naziv"]: c for c in graf["cvorovi"]}
    assert nazivi["ffos.hr"]["vrsta"] == "hr"
    assert nazivi["ffos.hr"]["tezina"] == 8
    assert nazivi["google.com"]["vrsta"] == "vanjski"
    assert len(graf["bridovi"]) == 2
    assert graf["bridovi"][0]["tezina"] == 5


def test_cosmograph_stranice_i_losa_vrsta():
    veza = _Veza([_POBIRANJE, (["count"], [(1,)]),
                  (["izvor", "cilj", "tezina", "vanjski"],
                   [("https://ffos.hr/", "https://ffos.hr/o-nama",
                     2, False)])])
    graf = api.graf_cosmograph(veza, 21, "stranice")
    assert graf["vrsta"] == "stranice"
    assert graf["cvorovi"][1]["naziv"] == "https://ffos.hr/o-nama"
    try:
        api.graf_cosmograph(_Veza([]), 21, "nesto")
        raise AssertionError("losa vrsta mora pasti")
    except ValueError:
        pass


def test_gumbi_i_stranica_pune_sirine_hr_en(monkeypatch):
    monkeypatch.setattr(ui, "_spoji", lambda: _Veza([
        _POBIRANJE, (["count"], [(0,)]),
        (["izvor", "cilj", "tezina", "vanjski"], [])]))
    # ekran grafa trazi sazetak; gumbi su na vrhu i bez bridova
    monkeypatch.setattr(api, "graf_poveznica", lambda *a, **k: {
        "sazetak": {"bridova": 0}, "bridovi": {"items": []},
        "top_ciljevi": [], "top_izvori": []})
    for lang, domene, stranice in (
            ("hr", "Cosmograph: domene/poddomene",
             "Cosmograph: stranice"),
            ("en", "Cosmograph: domains/subdomains",
             "Cosmograph: pages")):
        html = ui.ekran_graf_poveznica({}, lang, 21)
        assert domene in html and stranice in html
        assert html.count('target="_blank"') == 2
        assert "/graf-poveznica/cosmograph?vrsta=domene" in html
        assert "/graf-poveznica/cosmograph?vrsta=stranice" in html
        stranica = ui.ekran_cosmograph(lang, 21, "domene")
        assert "Top 1M sve vrste" in stranica
        assert "../static/cosmograph-2.6.1/cosmograph.js" in stranica
        assert "../static/cosmograph-analize.js" in stranica
        assert 'fetch("/' not in stranica
        for kontrola in ("trazilica", "filtar-hr", "filtar-vanjski",
                         "filtar-jacina", "gumb-filtar", "oznake",
                         "izvoz-png", "izvoz-csv", "izvoz-json",
                         "panel-sadrzaj"):
            assert f'id="{kontrola}"' in stranica
        assert "cdn" not in stranica.lower()
        # bez lijevog izbornika; aside je panel analize (ADR 0121)
        assert "<nav" not in stranica
        assert f'<aside aria-label="{i18n.t("graf_panel", lang)}">' \
            in stranica
        assert "100vw" in stranica


def test_bundle_lokalan_i_rute():
    bundle = os.path.join(KORIJEN, "tvrdnje", "static",
                          "cosmograph-2.6.1", "cosmograph.js")
    assert os.path.getsize(bundle) > 1000000
    assert os.path.exists(os.path.join(
        os.path.dirname(bundle), "LICENSE"))
    app = _sadrzaj("tvrdnje", "app.py")
    assert "/graf-poveznica/cosmograph" in app
    assert "/static/cosmograph-2.6.1/" in app
    for kljuc in ("graf_cosmograph_domene", "graf_cosmograph_stranice",
                  "graf_cosmograph_greska"):
        assert i18n.t(kljuc, "hr") != kljuc
        assert i18n.t(kljuc, "en") != kljuc


def test_analize_js_klik_filtri_izvoz():
    js = _sadrzaj("tvrdnje", "static", "cosmograph-analize.js")
    # relativni fetch (ADR 0120), klik istice susjede, panel, izvoz
    assert 'fetch("cosmograph.json?vrsta="' in js
    assert 'fetch("/' not in js
    for dio in ("selectPointOnClick: true", "onPointClick",
                "onBackgroundClick", "onLinkClick", "selectPoints",
                "resetSelection", "zoomToPoint", "fitView",
                "captureScreenshot", "izvozCsv", "izvozJson",
                "panelCvor", "primijeniFiltar", "trazi"):
        assert dio in js, dio
    app = _sadrzaj("tvrdnje", "app.py")
    assert "/static/cosmograph-analize.js" in app
    for kljuc in ("graf_trazi_cvor", "graf_min_jacina",
                  "graf_klik_uputa", "graf_najjaci", "graf_izlazne",
                  "graf_ulazne", "graf_izvoz_png", "graf_panel"):
        assert i18n.t(kljuc, "hr") != kljuc
        assert i18n.t(kljuc, "en") != kljuc
