"""Testovi koraka 6-7: upravljačko sučelje, tvrdnje u bazi."""
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _citaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_ekrani_postojeci():
    kod = _citaj("tvrdnje", "upravljanje_ui.py")
    for ekran in ("/domene", "/red", "/stranice", "/dokumenti",
                  "/rag", "/posluzitelj", "/sifrarnici"):
        assert ekran in kod
    for akcija in ("val-novi", "val-status", "val-uvoz", "posao-status",
                   "posao-prioritet", "kategorija", "strucnjak"):
        assert akcija in kod


def test_app_rute_i_admin():
    kod = _citaj("tvrdnje", "app.py")
    assert "upravljanje_ui.EKRANI" in kod
    assert "/upravljanje/" in kod
    assert "tvrdnje_iz_baze" in kod
    assert "claim_answer" in kod


def test_i18n_kljucevi():
    kod = _citaj("tvrdnje", "i18n.py")
    for kljuc in ("nav_rag", "nav_nove_domene", "upravljanje", "samo_admin",
                  "pokreni", "pauziraj", "posluzitelj_uzivo"):
        assert f'"{kljuc}"' in kod


def test_migracija_tvrdnji():
    kod = _citaj("scripts", "migracija_tvrdnji.py")
    assert "claim_evidence" in kod and "claim_answer" in kod
    assert "legacy_id" in kod


def test_rag_vektor():
    kod = _citaj("api", "upravljanje.py")
    assert "search_chunks_vector" in kod and "<=>" in kod


def test_nema_programa_valovi():
    # ADR 0017: Valovi uklonjeni, upravljanje je na pobiranju u Podacima.
    assert "/valovi" not in _citaj("tvrdnje", "upravljanje_ui.py")
    assert "/valovi" not in _citaj("tvrdnje", "app.py")
    podaci = _citaj("tvrdnje", "podaci_ui.py")
    for dio in ("akcije_pobiranja", "obrazac_novo_pobiranje",
                "obrazac_uvoz_domena", "val-status"):
        assert dio in podaci
    engine = _citaj("crawler", "core", "engine.py")
    assert "status = 'paused' THEN 'paused'" in engine
