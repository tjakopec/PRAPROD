"""Sigurnost preglednika kao vrsta posla (ADR 0112): zadano
isključena, opseg kao W3C, crvena Safe Browsing obavijest,
nalaz na stranici + flag na domeni, šifrarnik virusa, snimka
dokaza samo za nalaz, potvrda voditelja, javno samo naziv
virusa i agregati."""
import io
import json
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api import upravljanje as api  # noqa: E402
import podaci_ui as ui  # noqa: E402
import sigurnost_preglednika as sp  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi),
              encoding="utf-8") as f:
        return f.read()


def test_vrsta_zadano_iskljucena_i_opseg():
    assert api.VRSTE_POSLOVA["preglednik"] == \
        "job_browser_security"
    assert api.normaliziraj_vrste()["preglednik"] is False
    assert api.normaliziraj_vrste(
        {"preglednik": True})["preglednik"] is True
    assert "preglednik" in api._UPITI_ZAVRSETKA
    assert "browser_security_scope" in \
        api._UPITI_ZAVRSETKA["preglednik"][0]


def test_obrazac_hr_en_s_opsegom():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert 'name="vrsta_preglednik" value="1" checked' not in hr
    assert "Sigurnost preglednika" in hr
    assert 'name="preglednik_opseg"' in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Browser security" in en
    assert "Browser security scope" in en


def test_prepoznaj_crvenu_obavijest():
    vrsta, _ = sp.prepoznaj_obavijest(
        "Deceptive site ahead\nAttackers on this site may "
        "trick you\nBack to safety", "chrome-error://chromewebdata/")
    assert vrsta == "phishing"
    vrsta, _ = sp.prepoznaj_obavijest(
        "The site ahead contains malware\nBack to safety",
        "chrome-error://chromewebdata/")
    assert vrsta == "malware"
    vrsta, _ = sp.prepoznaj_obavijest(
        "Mrežno mjesto je opasno\nNatrag na sigurnost",
        "chrome-error://chromewebdata/")
    assert vrsta == "unknown"
    # Obična stranica o malwareu nije nalaz.
    vrsta, _ = sp.prepoznaj_obavijest(
        "Članak o tome kako malware radi i kako se zaštititi.",
        "https://primjer.hr/clanak")
    assert vrsta is None


def test_safe_browsing_api_bez_kljuca_i_s_kljucem(monkeypatch):
    monkeypatch.delenv("SAFE_BROWSING_API_KEY", raising=False)
    assert sp.safe_browsing_api("https://primjer.hr/") is None

    class Odgovor(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def otvori(zahtjev, timeout=0):
        tijelo = json.loads(zahtjev.data.decode())
        assert tijelo["threatInfo"]["threatEntries"] == \
            [{"url": "https://primjer.hr/"}]
        return Odgovor(json.dumps({"matches": [
            {"threatType": "MALWARE"}]}).encode())

    assert sp.safe_browsing_api(
        "https://primjer.hr/", kljuc="test",
        otvori=otvori) == "malware"


def test_panel_nalaz_i_potvrda_hr_en():
    domena = {"id": 7, "preglednik_provjereno": 12,
              "preglednik_nalazi": [{
                  "id": 3, "status": "nalaz",
                  "threat_name": "malware", "method": "chrome",
                  "evidence": "contains malware",
                  "screenshot_path":
                      "sigurnost-preglednika/stranica-9.jpg",
                  "confirmation_status": "ceka",
                  "url": "https://primjer.hr/zlo",
                  "name_hr": "Zlonamjerni softver (malware)",
                  "name_en": "Malware",
                  "description_hr": "Opis hr.",
                  "description_en": "Description en."}]}
    hr = ui._preglednik_panel_html(domena, "hr")
    assert "<details" in hr and "Sigurnost preglednika" in hr
    assert "Zlonamjerni softver" in hr
    assert "Potvrdi nalaz" in hr and "Odbij nalaz" in hr
    assert 'action="/upravljanje/preglednik-nalaz"' in hr
    en = ui._preglednik_panel_html(domena, "en")
    assert "Browser security" in en and "Confirm finding" in en
    prazno = ui._preglednik_panel_html({}, "hr")
    assert "Nema zapisa sigurnosti preglednika" in prazno


def test_migracija_sifrarnik_worker():
    sql = _sadrzaj("migracije", "034_sigurnost_preglednika.sql")
    assert "job_browser_security" in sql
    assert "DEFAULT FALSE" in sql
    assert "browser_security_scope" in sql
    assert "browser_security_flag" in sql
    assert "browser_security_finding_type" in sql
    assert "page_browser_security" in sql
    assert "'malware'" in sql and "'phishing'" in sql
    assert api.SIFRARNICI_ANALIZA[
        "browser_security_finding_type"][0] == \
        "page_browser_security"
    worker = _sadrzaj("scripts", "sigurnost_preglednika.py")
    assert "job_browser_security" in worker
    assert "browser_security_scope" in worker
    assert "browser_security_flag" in worker
    assert "SAFE_BROWSING_API_KEY" in worker
    assert os.path.exists(os.path.join(
        KORIJEN, "ops", "systemd",
        "praprod-sigurnost-preglednika.service"))
    assert os.path.exists(os.path.join(
        KORIJEN, "ops", "instaliraj-chrome.sh"))


def test_javno_samo_potvrdjeni_naziv_virusa():
    app = _sadrzaj("tvrdnje", "app.py")
    assert "page_browser_security" in app
    assert "confirmation_status='potvrdjeno'" in app
    assert '"preglednik": {"provjereno"' in app
    ploca = _sadrzaj("tvrdnje", "poslovi_ploca.py")
    assert '"kljuc": "preglednik"' in ploca
    assert 'kljuc == "preglednik"' in ploca
