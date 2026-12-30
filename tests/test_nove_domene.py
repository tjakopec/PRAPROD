import importlib.util, json, os
from datetime import datetime, timezone

def _ucitaj(ime, putanja):
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul

ct = _ucitaj("nove_domene_ct", "scripts/nove_domene_ct.py")
os.environ.setdefault("TVRDNJE_KOD", "test")
app = _ucitaj("app_nove", "tvrdnje/app.py")

def ts(dan, sat=10):
    return datetime(2026, 12, dan, sat, tzinfo=timezone.utc)

def test_registrabilna_domena():
    assert ct.registrabilna_domena("www.primjer.hr") == "primjer.hr"
    assert ct.registrabilna_domena("*.primjer.hr") == "primjer.hr"
    assert ct.registrabilna_domena("PRIMJER.HR.") == "primjer.hr"
    assert ct.registrabilna_domena("mup.gov.hr") == "mup.gov.hr"
    assert ct.registrabilna_domena("a.b.tvrtka.com.hr") == "tvrtka.com.hr"
    assert ct.registrabilna_domena("xn--primjer-2ya.hr") == "xn--primjer-2ya.hr"
    for lose in ("primjer.com", "hr", "", "a_b.hr", "-a.hr", "a..hr",
                 "primjer.hr.evil.com", None):
        assert ct.registrabilna_domena(lose) == ""

def test_sazmi_deduplikacija_i_uzorak():
    redovi = [
        {"host": "www.nova.hr", "cert_kljuc": 1, "entry_timestamp": ts(28),
         "not_before": ts(28), "not_after": ts(28), "izdavatelj": "LE"},
        {"host": "nova.hr", "cert_kljuc": 1, "entry_timestamp": ts(28),
         "not_before": ts(28), "not_after": ts(28), "izdavatelj": "LE"},
        {"host": "nova.hr", "cert_kljuc": 2, "entry_timestamp": ts(29),
         "not_before": ts(29), "not_after": ts(29), "izdavatelj": "LE"},
        {"host": "www.gov.hr", "cert_kljuc": 3, "entry_timestamp": ts(29),
         "not_before": ts(29), "not_after": ts(29), "izdavatelj": "DigiCert"},
        {"host": "strana.com", "cert_kljuc": 4, "entry_timestamp": ts(29),
         "not_before": ts(29), "not_after": ts(29), "izdavatelj": "LE"},
    ]
    s = ct.sazmi_zapise(redovi, domene_uzorka=["gov.hr"])
    assert set(s) == {"nova.hr", "gov.hr"}
    assert s["nova.hr"]["prvi_put_videno"] == ts(28)
    assert s["nova.hr"]["zadnji_put_videno"] == ts(29)
    assert s["nova.hr"]["primjer_host"] == "nova.hr"
    assert len(s["nova.hr"]["certifikati"]) == 2
    assert s["nova.hr"]["u_uzorku"] is False
    assert s["gov.hr"]["u_uzorku"] is True

NOVE = [
    {"domena": "nova.hr", "prvi_put_videno": ts(28), "zadnji_put_videno": ts(29),
     "izvor": "CertStream (CT logovi)", "primjer_host": "www.nova.hr",
     "u_uzorku": False, "broj_certifikata": 2, "izdavatelji": ["Let's Encrypt"]},
    {"domena": "druga.hr", "prvi_put_videno": ts(29), "zadnji_put_videno": ts(29),
     "izvor": "CertStream (CT logovi)", "primjer_host": "druga.hr",
     "u_uzorku": False, "broj_certifikata": 1, "izdavatelji": ["DigiCert"]},
    {"domena": "gov.hr", "prvi_put_videno": ts(29), "zadnji_put_videno": ts(29),
     "izvor": "CertStream (CT logovi)", "primjer_host": "gov.hr",
     "u_uzorku": True, "broj_certifikata": 3, "izdavatelji": ["DigiCert"]},
]

def test_filtri_i_statistika():
    assert [r["domena"] for r in app.filtriraj_nove_domene(NOVE, dan="2026-12-29")] \
        == ["druga.hr", "gov.hr"]
    assert [r["domena"] for r in app.filtriraj_nove_domene(NOVE, uzorak="ne")] \
        == ["nova.hr", "druga.hr"]
    assert [r["domena"] for r in app.filtriraj_nove_domene(NOVE, q="digicert")] \
        == ["druga.hr", "gov.hr"]
    assert [r["domena"] for r in app.filtriraj_nove_domene(NOVE, q="NOVA")] \
        == ["nova.hr"]
    st = app.statistika_novih_domena(NOVE)
    assert st["ukupno"] == 3 and st["izvan_uzorka"] == 2 and st["u_uzorku"] == 1
    assert st["certifikata"] == 6 and st["dana"] == 2
    assert st["po_danu"] == [
        {"dan": "2026-12-28", "ukupno": 1, "izvan_uzorka": 1},
        {"dan": "2026-12-29", "ukupno": 2, "izvan_uzorka": 1}]

def test_javni_agregat_bez_imena():
    p = app.javni_podaci([], [], NOVE)
    assert p["nove_domene_ct"]["ukupno"] == 3
    assert p["nove_domene_ct"]["izvan_uzorka"] == 2
    assert p["nove_domene_ct"]["po_danu"][1]["dan"] == "2026-12-29"
    tekst = json.dumps(p, ensure_ascii=False) + app.javna_stranica(p) \
        + app.javna_stranica(p, "en")
    for zabranjeno in ("nova.hr", "druga.hr", "gov.hr", "www.nova"):
        assert zabranjeno not in tekst
    assert "CT logova" in app.javna_stranica(p)
    assert "CT logs" in app.javna_stranica(p, "en")
    # bez CT podataka stranica i dalje radi
    assert app.javni_podaci([], [])["nove_domene_ct"]["ukupno"] == 0

def test_zapisi_iz_certstream_poruke():
    poruka = {"message_type": "certificate_update", "data": {
        "submission_timestamp": 1798585250.995, "seen": 1798585252.2,
        "leaf_cert": {"sha256": "56:8B:A1", "not_before": 1798581739,
                      "not_after": 1806357738,
                      "issuer": {"O": "Let's Encrypt", "CN": "YR1"},
                      "all_domains": ["*.fema.hr", "fema.hr", "strana.com"]}}}
    redovi = ct.zapisi_iz_poruke(poruka)
    assert [r["host"] for r in redovi] == ["*.fema.hr", "fema.hr"]
    assert redovi[0]["cert_kljuc"] == "568ba1"
    assert redovi[0]["izdavatelj"] == "Let's Encrypt"
    assert redovi[0]["entry_timestamp"].year == 2026
    assert ct.zapisi_iz_poruke({"message_type": "heartbeat"}) == []
    assert ct.zapisi_iz_poruke({"message_type": "gap", "dropped": 3}) == []
