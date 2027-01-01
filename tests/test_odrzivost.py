"""Održivost i performanse (Green Web, ADR 0126)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))

import dodatne_analize as da  # noqa: E402
from api import upravljanje as api  # noqa: E402


def _nalazi(html=0, enc=None, resursi=(), zeleni=None):
    return {n["code"]: n for n in da.analiziraj_odrzivost(
        html, enc, resursi, zeleni)}


def test_vrsta_posla_zadano_iskljucena():
    assert api.VRSTE_POSLOVA["odrzivost"] == "job_green_web"
    assert api.ZADANE_VRSTE["odrzivost"] is False
    assert da.VRSTE["odrzivost"] == ("job_green_web",
                                     "green_checked_at", "green_error")


def test_co2_swd_v4_i_ocjene():
    # 1 MB: 0,001 GB x 0,300 kWh/GB x 494 = 0,148 g, ocjena C.
    assert da.co2_procjena(1_000_000) == (0.148, "C")
    # Zeleni hosting: 0,245 kWh/GB -> 0,121 g, ocjena B.
    assert da.co2_procjena(1_000_000, True) == (0.121, "B")
    assert da.co2_procjena(100_000)[1] == "A+"
    assert da.co2_procjena(3_000_000)[1] == "F"
    assert da.co2_procjena(0) == (0.0, "A+")


def test_tezina_resursi_formati_kompresija():
    resursi = [
        {"resource_type": "script", "file_type": "js",
         "mime_type": "text/javascript", "bytes": 100_000,
         "encoding": "br"},
        {"resource_type": "stylesheet", "file_type": "css",
         "mime_type": "text/css", "bytes": 50_000,
         "encoding": "gzip"},
        {"resource_type": "image", "file_type": "webp",
         "mime_type": "image/webp", "bytes": 300_000,
         "encoding": None},
        {"resource_type": "image", "file_type": "jpg",
         "mime_type": "image/jpeg", "bytes": 100_000,
         "encoding": None},
        {"resource_type": "font", "file_type": "woff2",
         "mime_type": "font/woff2", "bytes": 40_000,
         "encoding": None},
    ]
    n = _nalazi(60_000, "br", resursi)
    assert n["tezina-stranice"]["value_num"] == 650_000
    assert n["broj-zahtjeva"]["value_num"] == 6
    assert n["resursi-slike"]["value_num"] == 400_000
    assert n["slike-moderni-formati"]["value_num"] == 75.0
    assert "slike-bez-modernog-formata" not in n
    assert n["fontovi-woff2"]["value_num"] == 100.0
    assert n["kompresija-brotli"]["value_num"] == 2  # HTML + JS
    assert n["kompresija-gzip"]["value_num"] == 1
    assert "kompresija-nema" not in n
    assert n["zeleni-hosting-nepoznat"]["code"]
    assert "SWD v4" in n["co2-procjena"]["evidence"]
    assert "procjena, ne mjerenje" in n["co2-procjena"]["evidence"]


def test_bez_kompresije_i_stari_formati():
    resursi = [{"resource_type": "image", "file_type": "png",
                "mime_type": "image/png", "bytes": 3_000_000,
                "encoding": None}]
    n = _nalazi(10_000, None, resursi, zeleni=False)
    assert "kompresija-nema" in n
    assert "slike-bez-modernog-formata" in n
    assert n["ocjena-ugljika"]["value"] == "F"
    assert "tezina-velika" in n
    assert "zeleni-hosting-nije-potvrdjen" in n


def test_zeleni_hosting_smanjuje_co2():
    obicni = _nalazi(1_000_000, "br", (), zeleni=None)
    zeleni = _nalazi(1_000_000, "br", (), zeleni=True)
    assert zeleni["co2-procjena"]["value_num"] < \
        obicni["co2-procjena"]["value_num"]
    assert "zeleni-hosting" in zeleni


def test_zeleni_skup_lokalno(tmp_path):
    datoteka = tmp_path / "providers.csv"
    datoteka.write_text("asn,provider\n12345,Zeleni hoster\nx,y\n")
    assert da.zeleni_pruzatelji(str(datoteka)) == {12345: "Zeleni hoster"}
    assert da.zeleni_pruzatelji(str(tmp_path / "nema.csv")) == {}


def test_migracija_i_panel():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(
            korijen, "migracije", "040_odrzivost_green_web.sql"),
            encoding="utf-8") as f:
        sql = f.read()
    assert "job_green_web" in sql
    assert "green_finding_type" in sql and "domain_green_finding" in sql
    assert "Sustainable Web Design" in sql
    import i18n
    assert i18n.t("poslovi_odrzivost", "hr").startswith("Održivost")
    assert "Green Web" in i18n.t("poslovi_odrzivost", "en")
    assert i18n.t("stat_odrzivost", "en") != "stat_odrzivost"
