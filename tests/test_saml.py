"""AAI@EduHr SAML SP: metadata, mapiranje stručnjaka, rezerva kodom."""
import importlib.util, os, sys
import xml.etree.ElementTree as ET

sys.path.insert(0, "tvrdnje")
spec = importlib.util.spec_from_file_location("saml_prijava", "tvrdnje/saml_prijava.py")
saml = importlib.util.module_from_spec(spec); spec.loader.exec_module(saml)
spec2 = importlib.util.spec_from_file_location("app_saml", "tvrdnje/app.py")
app = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(app)

def test_metadata_valjan_xml_s_acs_i_atributima():
    korijen = ET.fromstring(saml.metadata_xml())
    assert korijen.attrib["entityID"].endswith("/saml/metadata")
    tekst = saml.metadata_xml()
    assert "/saml/acs" in tekst and "HTTP-POST" in tekst
    for naziv in ("hrEduPersonUniqueID", "eduPersonPrincipalName", "mail",
                  "displayName", "hrEduPersonOIB"):
        assert naziv in tekst

def test_mapiranje_po_punom_imenu():
    assert saml.slug_iz_atributa(
        {"displayName": ["Zoran Velagić"]}, app.STRUCNJACI) == "velagic"
    assert saml.slug_iz_atributa(
        {"givenName": ["Gordana"], "sn": ["Dukić"]},
        app.STRUCNJACI) == "dukic"
    assert saml.slug_iz_atributa(
        {"displayName": ["Netko Nepoznat"]}, app.STRUCNJACI) == ""

def test_mapiranje_env_po_mailu_i_oibu(monkeypatch):
    monkeypatch.setenv("SAML_MAPIRANJE",
                       '{"tjakopec@ffos.hr": "jakopec", "12345678901": "volner"}')
    assert saml.slug_iz_atributa(
        {"mail": ["TJAKOPEC@ffos.hr"]}, app.STRUCNJACI) == "jakopec"
    assert saml.slug_iz_atributa(
        {"hrEduPersonOIB": ["12345678901"]}, app.STRUCNJACI) == "volner"

def test_bez_idp_certifikata_nema_prijave(monkeypatch):
    monkeypatch.delenv("SAML_IDP_X509CERT", raising=False)
    assert saml.url_prijave("praprod.ffos.hr") == ""
    atributi, greska = saml.obradi_odgovor("praprod.ffos.hr", "/saml/acs", {})
    assert atributi == {} and greska

def test_svi_strucnjaci_imaju_puno_ime_i_podrucje():
    # operateri sustava (ADR 0080): voditelj, stručnjaci, asistentica
    # i administrativna podrška
    assert set(app.STRUCNJACI) == {"jakopec", "hasenay", "velagic", "dukic",
                                    "selthofer", "hocenski", "horvat", "volner",
                                    "begovic", "erzic"}
    for ime, podrucje, _ in app.STRUCNJACI.values():
        assert " " in ime and podrucje
