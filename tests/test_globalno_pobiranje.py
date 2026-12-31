"""Sve vezano uz jedno pobiranje (ADR 0032)."""
import os
KORIJEN = os.path.join(os.path.dirname(__file__), "..")
def _citaj(*dijelovi):
    return open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8").read()

def test_migracija_tvrdnje_pobiranje():
    sql = _citaj("migracije", "011_tvrdnje_pobiranje.sql")
    assert "ADD COLUMN IF NOT EXISTS crawling_id" in sql
    assert "DELETE FROM claim WHERE crawling_id IS NULL" in sql
    assert "SET NOT NULL" in sql

def test_globalni_odabir_u_okviru():
    app = _citaj("tvrdnje", "app.py")
    assert "/odabir-pobiranja" in app
    assert "pobiranje_odabir" in app
    assert "tvrdnje(self._pid)" in app
    assert "snapshot_svi(self._pid)" in app
    assert "EKRANI[url.path](par, lang, self._pid)" in app
    assert "javna_stranica(podaci" in app and "pobiranja, pid" in app

def test_zadano_pobiranje():
    import sys
    sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
    import app
    pob = [{"id": 10, "status": "active"}, {"id": 7, "status": "done"}]
    assert app.zadano_pobiranje(pob) == 10
    assert app.zadano_pobiranje(pob[1:]) == 7
    assert app.zadano_pobiranje([]) is None

def test_api_filtri_po_pobiranju():
    api = _citaj("api", "upravljanje.py")
    for fn in ("list_domains", "list_pages", "list_documents",
               "list_claims", "list_w3c_results", "live_status"):
        assert f"def {fn}(" in api
    assert api.count("wave_id") >= 20
    assert "cl.crawling_id = %s" in api

def test_nove_tvrdnje_s_pobiranjem():
    assert "crawling_id" in _citaj("scripts", "vision_ocr_dokumenata.py")
    assert "crawling_id" in _citaj("scripts", "migracija_tvrdnji.py")

def test_i18n_hr_en():
    i18n = _citaj("tvrdnje", "i18n.py")
    for kljuc in ("pobiranje_odabir", "red_odabrano", "poslovi_samo_odabrano"):
        assert f'"{kljuc}"' in i18n
