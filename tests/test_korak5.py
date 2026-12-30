"""Testovi koraka 5: FK puls/snimke/lighthouse/CT."""
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _citaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_migracija_fk():
    sql = _citaj("migracije", "006_fk_puls_snimke_lighthouse_ct.sql")
    for dio in ("domains", "source", "praprod_snapshot", "praprod_snimka",
                "praprod_lighthouse", "page_id", "'ct'"):
        assert dio in sql


def test_povezi_puls():
    kod = _citaj("scripts", "povezi_puls.py")
    assert "Dnevni puls" in kod
    assert "page_lighthouse_result" in kod
    assert "screenshot_path" in kod


def test_upisi_page_id():
    assert "page_id" in _citaj("scripts", "snimke.py")
    assert "page_id" in _citaj("scripts", "lighthouse.py")
    assert "'ct'" in _citaj("scripts", "nove_domene_ct.py")
    assert "povezi_puls" in _citaj("scripts", "snapshot.py")
