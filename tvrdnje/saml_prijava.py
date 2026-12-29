"""AAI@EduHr SAML SP prijava za PRAPROD informacijski sustav.

Konfiguracija iz okruženja (tajne samo u /etc/praprod, nikad u repo):
  SAML_BASE_URL        javna bazna adresa sustava, npr. https://praprod.ffos.hr/tvrdnje
  SAML_SP_ENTITY_ID    zadano <SAML_BASE_URL>/saml/metadata
  SAML_IDP_ENTITY_ID   zadano AAI@EduHr eduGAIN IdP
  SAML_IDP_SSO_URL     zadano AAI@EduHr SSO (HTTP-Redirect)
  SAML_IDP_X509CERT    certifikat IdP-a (PEM bez zaglavlja ili s njima)
  SAML_SP_X509CERT     certifikat SP-a (neobavezno, za potpis/šifriranje)
  SAML_SP_PRIVATE_KEY  privatni ključ SP-a (neobavezno)
  SAML_MAPIRANJE       JSON {vrijednost atributa: slug stručnjaka}
                       ključevi: e-pošta, eduPersonPrincipalName,
                       hrEduPersonUniqueID ili OIB

Validaciju SAML odgovora radi OneLogin python3-saml (potpis, uvjeti,
audijencija, vremenski okvir). Bez biblioteke ili bez IdP certifikata
ACS odbija prijavu; prijava kodom ostaje rezerva dok SP nije
registriran u Registru resursa AAI@EduHr (https://registar.aaiedu.hr/).
"""
import html, json, os, unicodedata

IDP_ENTITY = "https://login.aaiedu.hr/edugain/saml2/idp/metadata.php"
IDP_SSO = "https://login.aaiedu.hr/edugain/saml2/idp/SSOService.php"

# atributi koje SP traži: (naziv, OID, obavezan, namjena)
ATRIBUTI = [
    ("hrEduPersonUniqueID", "urn:oid:1.3.6.1.4.1.16161.1.1.1", True,
     "Jedinstveni identifikator korisnika za prepoznavanje stručnjaka"),
    ("eduPersonPrincipalName", "urn:oid:1.3.6.1.4.1.5923.1.1.1.6", False,
     "Prepoznavanje stručnjaka projekta"),
    ("mail", "urn:oid:0.9.2342.19200300.100.1.3", True,
     "Prepoznavanje stručnjaka projekta i kontakt"),
    ("displayName", "urn:oid:2.16.840.1.113730.3.1.241", False,
     "Prikaz imena prijavljenog stručnjaka"),
    ("givenName", "urn:oid:2.5.4.42", False, "Prikaz imena"),
    ("sn", "urn:oid:2.5.4.4", False, "Prikaz prezimena"),
    ("hrEduPersonOIB", "urn:oid:1.3.6.1.4.1.16161.1.1.5", False,
     "Jednoznačno prepoznavanje stručnjaka projekta"),
]

# puno ime -> slug (rezervno mapiranje kad nema SAML_MAPIRANJE)
PUNA_IMENA = {
    "tomislav jakopec": "jakopec",
    "damir hasenay": "hasenay",
    "zoran velagic": "velagic",
    "gordana dukic": "dukic",
    "josipa selthofer": "selthofer",
    "ines hocenski": "hocenski",
    "ines horvat": "horvat",
    "hrvoje volner": "volner",
}

def _env(naziv, zadano=""):
    return os.environ.get(naziv, zadano).strip()

def bazna_adresa():
    return _env("SAML_BASE_URL", "https://praprod.ffos.hr/tvrdnje").rstrip("/")

def entity_id():
    return _env("SAML_SP_ENTITY_ID", bazna_adresa() + "/saml/metadata")

def acs_url():
    return bazna_adresa() + "/saml/acs"

def _bez_dijakritika(tekst):
    return "".join(c for c in unicodedata.normalize("NFKD", tekst.lower())
                   if not unicodedata.combining(c)).strip()

def _prva(atributi, *nazivi):
    for naziv in nazivi:
        vrijednosti = atributi.get(naziv) or []
        if vrijednosti:
            return str(vrijednosti[0]).strip()
    return ""

def slug_iz_atributa(atributi, strucnjaci):
    """Slug stručnjaka iz SAML atributa ili '' ako nije na popisu.

    Redoslijed: SAML_MAPIRANJE (e-pošta/eppn/uniqueID/OIB), pa puno ime
    iz displayName ili givenName+sn. Nepoznat korisnik se ne prijavljuje.
    """
    try:
        mapiranje = json.loads(_env("SAML_MAPIRANJE", "{}"))
    except json.JSONDecodeError:
        mapiranje = {}
    kandidati = [
        _prva(atributi, "mail", "urn:oid:0.9.2342.19200300.100.1.3").lower(),
        _prva(atributi, "eduPersonPrincipalName",
              "urn:oid:1.3.6.1.4.1.5923.1.1.1.6").lower(),
        _prva(atributi, "hrEduPersonUniqueID",
              "urn:oid:1.3.6.1.4.1.16161.1.1.1").lower(),
        _prva(atributi, "hrEduPersonOIB", "urn:oid:1.3.6.1.4.1.16161.1.1.5"),
    ]
    for kandidat in kandidati:
        slug = mapiranje.get(kandidat, "")
        if slug in strucnjaci:
            return slug
    ime = _prva(atributi, "displayName", "urn:oid:2.16.840.1.113730.3.1.241")
    if not ime:
        ime = (_prva(atributi, "givenName", "urn:oid:2.5.4.42") + " " +
               _prva(atributi, "sn", "urn:oid:2.5.4.4")).strip()
    slug = PUNA_IMENA.get(_bez_dijakritika(ime), "")
    return slug if slug in strucnjaci else ""

def metadata_xml():
    cert = _env("SAML_SP_X509CERT").replace(
        "-----BEGIN CERTIFICATE-----", "").replace(
        "-----END CERTIFICATE-----", "").replace("\n", "").strip()
    kljuc = (f'<md:KeyDescriptor use="signing"><ds:KeyInfo><ds:X509Data>'
             f'<ds:X509Certificate>{html.escape(cert)}</ds:X509Certificate>'
             f'</ds:X509Data></ds:KeyInfo></md:KeyDescriptor>') if cert else ""
    atributi = "".join(
        f'<md:RequestedAttribute Name="{oid}" FriendlyName="{naziv}" '
        f'NameFormat="urn:oasis:names:tc:SAML:2.0:attrname-format:uri" '
        f'isRequired="{"true" if obavezan else "false"}"/>'
        for naziv, oid, obavezan, _ in ATRIBUTI)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata"
 xmlns:ds="http://www.w3.org/2000/09/xmldsig#"
 xmlns:mdui="urn:oasis:names:tc:SAML:metadata:ui"
 entityID="{html.escape(entity_id())}">
 <md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true"
  protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
  <md:Extensions><mdui:UIInfo>
   <mdui:DisplayName xml:lang="hr">PRAPROD — potvrda tvrdnji o .hr domeni</mdui:DisplayName>
   <mdui:Description xml:lang="hr">Informacijski sustav projekta PRAPROD (581-UNIOS-66) za stručnjake: potvrda tvrdnji, pregled pobiranja i promjena na .hr domeni.</mdui:Description>
   <mdui:InformationURL xml:lang="hr">{html.escape(bazna_adresa())}/</mdui:InformationURL>
  </mdui:UIInfo></md:Extensions>
  {kljuc}
  <md:NameIDFormat>urn:oasis:names:tc:SAML:2.0:nameid-format:persistent</md:NameIDFormat>
  <md:NameIDFormat>urn:oasis:names:tc:SAML:2.0:nameid-format:transient</md:NameIDFormat>
  <md:AssertionConsumerService
   Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
   Location="{html.escape(acs_url())}" index="0" isDefault="true"/>
  <md:AttributeConsumingService index="0">
   <md:ServiceName xml:lang="hr">PRAPROD potvrda tvrdnji</md:ServiceName>
   {atributi}
  </md:AttributeConsumingService>
 </md:SPSSODescriptor>
 <md:Organization>
  <md:OrganizationName xml:lang="hr">Filozofski fakultet Osijek</md:OrganizationName>
  <md:OrganizationDisplayName xml:lang="hr">Filozofski fakultet Osijek, Sveučilište Josipa Jurja Strossmayera u Osijeku</md:OrganizationDisplayName>
  <md:OrganizationURL xml:lang="hr">https://www.ffos.unios.hr/</md:OrganizationURL>
 </md:Organization>
 <md:ContactPerson contactType="technical">
  <md:GivenName>Tomislav</md:GivenName><md:SurName>Jakopec</md:SurName>
 </md:ContactPerson>
</md:EntityDescriptor>
'''

def _postavke():
    return {
        "strict": True, "debug": False,
        "sp": {
            "entityId": entity_id(),
            "assertionConsumerService": {
                "url": acs_url(),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"},
            "NameIDFormat":
                "urn:oasis:names:tc:SAML:2.0:nameid-format:persistent",
            "x509cert": _env("SAML_SP_X509CERT"),
            "privateKey": _env("SAML_SP_PRIVATE_KEY"),
        },
        "idp": {
            "entityId": _env("SAML_IDP_ENTITY_ID", IDP_ENTITY),
            "singleSignOnService": {
                "url": _env("SAML_IDP_SSO_URL", IDP_SSO),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"},
            "x509cert": _env("SAML_IDP_X509CERT"),
        },
        "security": {
            "authnRequestsSigned": False,
            "wantAssertionsSigned": True,
            "wantMessagesSigned": False,
            "wantNameId": True,
            "requestedAuthnContext": False,
        },
    }

def _auth(zahtjev):
    from onelogin.saml2.auth import OneLogin_Saml2_Auth
    return OneLogin_Saml2_Auth(zahtjev, _postavke())

def url_prijave(host, putanja="/prijava/aai"):
    """URL preusmjeravanja na AAI@EduHr SSO ili '' ako nije konfigurirano."""
    if not _env("SAML_IDP_X509CERT"):
        return ""
    try:
        auth = _auth({"https": "on", "http_host": host,
                      "script_name": putanja, "get_data": {}, "post_data": {}})
        return auth.login()
    except Exception:
        return ""

def obradi_odgovor(host, putanja, post_podaci):
    """(atributi, greška) nakon validacije SAML odgovora na ACS-u."""
    if not _env("SAML_IDP_X509CERT"):
        return {}, "AAI@EduHr prijava još nije konfigurirana na poslužitelju."
    try:
        auth = _auth({"https": "on", "http_host": host,
                      "script_name": putanja, "get_data": {},
                      "post_data": post_podaci})
        auth.process_response()
    except ImportError:
        return {}, "SAML biblioteka nije instalirana na poslužitelju."
    except Exception as greska:
        return {}, f"SAML odgovor nije valjan: {greska}"
    if auth.get_errors() or not auth.is_authenticated():
        razlog = auth.get_last_error_reason() or ", ".join(auth.get_errors())
        return {}, f"AAI@EduHr prijava nije uspjela: {razlog}"
    return auth.get_attributes(), ""
