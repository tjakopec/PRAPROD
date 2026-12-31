"""Postkvantna spremnost kao vrsta posla pobiranja (ADR 0049)."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_postkvantna_vrsta_zadano_iskljucena():
    assert api.VRSTE_POSLOVA["postkvantna"] == "job_post_quantum"
    assert api.normaliziraj_vrste()["postkvantna"] is False
    assert api.normaliziraj_vrste({"postkvantna": True})["postkvantna"] is True


def test_obrazac_postkvantna_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert 'name="vrsta_postkvantna" value="1" checked' not in hr
    assert "Spremnost servera domena za postkvantnu kriptografiju" in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Domain server readiness for post-quantum cryptography" in en
    pobiranje = {"id": 7, "name": "Test", "description": "",
                 "levels_crawling": 1, "status": "paused",
                 "job_crawl": True, "job_post_quantum": True}
    uredi = ui.obrazac_uredi_pobiranje(pobiranje, "hr")
    assert 'name="vrsta_postkvantna" value="1" checked' in uredi


def test_checkbox_u_istom_redu_kao_labela():
    css = _sadrzaj("tvrdnje", "static", "praprod.css")
    assert ".obrazac fieldset.vrste-poslova label{flex-direction:row;" \
           "flex-wrap:nowrap" in css
    assert ".obrazac fieldset.vrste-poslova input[type=checkbox]" \
           "{width:1.5rem" in css


def test_migracija_worker_ploca_zavrsetak():
    migracija = _sadrzaj("migracije", "016_postkvantna_vrsta_posla.sql")
    assert "job_post_quantum BOOLEAN NOT NULL DEFAULT FALSE" in migracija
    assert "DROP" not in migracija
    skripta = _sadrzaj("scripts", "postkvantna_provjera.py")
    assert "c.job_post_quantum" in skripta
    assert "c.status IN ('active','done')" in skripta
    assert "--trajni" in skripta and "domain_pq_tls" in skripta
    jedinica = _sadrzaj("ops/systemd", "praprod-postkvantna.service")
    assert "postkvantna_provjera.py" in jedinica and "--trajni" in jedinica
    assert "Restart=always" in jedinica
    ploca = _sadrzaj("tvrdnje", "poslovi_ploca.py")
    assert '"kljuc": "postkvantna"' in ploca
    assert "c.job_post_quantum" in ploca
    # automatski završetak čeka i postkvantnu kad je uključena
    assert "postkvantna" in api._UPITI_ZAVRSETKA
