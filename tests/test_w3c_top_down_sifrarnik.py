"""W3C top-down pregled i šifrarnik vrsta grešaka (ADR 0095)."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)

from api import w3c_greske  # noqa: E402


def _citaj(*dijelovi):
    return open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8").read()


def test_normalizacija_poruke():
    a = w3c_greske.normaliziraj_poruku(
        "Duplicate ID “glavni”.")
    b = w3c_greske.normaliziraj_poruku(
        "Duplicate ID “sadrzaj”.")
    assert a == b == "Duplicate ID “…”."
    assert w3c_greske.normaliziraj_poruku(
        "Forbidden code point U+0018.") == \
        "Forbidden code point U+…."
    assert w3c_greske.normaliziraj_poruku(
        "Malformed byte sequence: “f6”.") == \
        w3c_greske.normaliziraj_poruku(
            "Malformed byte sequence: “fe”.")


def test_kod_vrste_stabilan():
    predlozak = "Duplicate ID “…”."
    assert w3c_greske.kod_vrste("html", "error", predlozak) == \
        w3c_greske.kod_vrste("html", "error", predlozak)
    assert w3c_greske.kod_vrste("html", "error", predlozak) != \
        w3c_greske.kod_vrste("html", "warning", predlozak)


def test_poznata_vrsta_ima_opis_i_rjesenje_hr_en():
    for poruka in (
            "An “img” element must have an “alt” attribute, except "
            "under certain conditions. For details, consult guidance "
            "on providing text alternatives for images.",
            "Malformed byte sequence: “f6”.",
            "CSS: Parse Error.",
            "Duplicate ID “x”."):
        naziv_hr, naziv_en, opis_hr, opis_en, rj_hr, rj_en, status = \
            w3c_greske.opis_vrste(
                w3c_greske.normaliziraj_poruku(poruka))
        assert status == "potpun", poruka
        assert naziv_hr and naziv_en and opis_hr and opis_en
        assert rj_hr and rj_en
        assert naziv_hr != naziv_en


def test_nepoznata_vrsta_ceka_opis():
    *_, status = w3c_greske.opis_vrste("Neka sasvim nova poruka.")
    assert status == "ceka-opis"


def test_migracija_sifrarnika():
    sql = _citaj("migracije", "028_w3c_sifrarnik_gresaka.sql")
    for objekt in ("w3c_error_type", "message_template",
                   "description_hr", "description_en", "solution_hr",
                   "solution_en", "error_type_id",
                   "REFERENCES w3c_error_type(id)"):
        assert objekt in sql, objekt
    assert "DROP TABLE" not in sql


def test_worker_veze_gresku_na_vrstu():
    skripta = _citaj("scripts", "w3c_validacija.py")
    assert "w3c_greske.osiguraj_vrstu" in skripta
    assert "error_type_id" in skripta


def test_stranica_top_down():
    app = _citaj("tvrdnje", "app.py")
    assert "ORDER BY greske ASC" in app
    assert "w3c-domena" in app
    assert "w3c_kada_se_dogadja" in app
    assert "w3c_rjesenje" in app
    # stari donji popis svake greške (LIMIT 200) je uklonjen
    assert "ORDER BY e.page_id, e.kind, e.line_no LIMIT 200" not in app


def test_sifrarnik_u_sucelju_i_api():
    api = _citaj("api", "upravljanje.py")
    assert "def list_w3c_error_types" in api
    assert "def upsert_w3c_error_type" in api
    ui = _citaj("tvrdnje", "upravljanje_ui.py")
    assert "w3c_sifrarnik" in ui
    assert "w3c-vrsta-greske" in ui
    i18n = _citaj("tvrdnje", "i18n.py")
    for kljuc in ("w3c_domene_najmanje", "w3c_kada_se_dogadja",
                  "w3c_rjesenje", "w3c_sifrarnik"):
        assert kljuc in i18n, kljuc
