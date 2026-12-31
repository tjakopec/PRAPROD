"""LDAP prijava suradnika preko ldap.ffos.hr (ADR 0071).

Svi suradnici projekta su s institucije ffos.hr, čiji LDAP ide na
AAI@EduHr, pa zasebna AAI/SAML registracija resursa ne treba.
Algoritam je vlasnikov PHP primjer, prenesen na tehnologije PRAPROD-a
(Python, samo standardna biblioteka, bez nove ovisnosti):

  korisničko ime / e-pošta -> uid (dio prije @) i DN iz domene
  (pero@ffos.hr -> uid=pero,dc=ffos,dc=hr; bez domene zadano ffos.hr),
  bind lozinkom, pretraga (uid=...) i atributi cn/displayName, mail,
  hrEduPersonPrimaryAffiliation, hrEduPersonGroupMember.

Sigurnosno iznad PHP primjera (koji je išao bez TLS-a):
  - prvo LDAPS (636) s provjerom certifikata poslužitelja; ldap.ffos.hr
    LDAPS ni StartTLS ne nudi (provjereno 2026-12-31: 636 zatvara
    vezu na TLS ClientHello, supportedExtension bez StartTLS OID-a),
    pa se tada pada na običan LDAP 389 kao u vlasnikovom PHP-u
    (ista fakultetska mreža); env LDAP_PORT izričito bira jedan
    port (636 = samo LDAPS, ostalo = običan LDAP),
  - prazna lozinka se odbija (LDAP "unauthenticated bind" zamka),
  - uid se escapea za DN i za filtar (LDAP injection),
  - dopuštene samo domene iz env LDAP_DOMENE (zadano ffos.hr),
  - pristup dobiva samo suradnik projekta: mapiranje env
    LDAP_MAPIRANJE (JSON uid/e-pošta -> slug, živi u /etc/praprod)
    ili puno ime iz cn/displayName; ostali zaposlenici odbijeni,
  - lozinka se nikad ne bilježi ni sprema.

Konfiguracija iz okruženja:
  LDAP_POSLUZITELJ  zadano ldap.ffos.hr
  LDAP_PORT         zadano 636 (LDAPS)
  LDAP_DOMENE       zadano ffos.hr (zarezom odvojene)
  LDAP_MAPIRANJE    JSON {uid ili e-pošta: slug stručnjaka}
"""
import json, os, re, socket, ssl, sys, unicodedata

ZADANI_POSLUZITELJ = "ldap.ffos.hr"
ZADANI_PORT = 636
PRICUVNI_PORT = 389
ZADANE_DOMENE = "ffos.hr"
ATRIBUTI = ["cn", "displayName", "mail",
            "hrEduPersonPrimaryAffiliation", "hrEduPersonGroupMember"]

# puno ime -> slug (rezervno mapiranje kad nema LDAP_MAPIRANJE)
PUNA_IMENA = {
    "tomislav jakopec": "jakopec",
    "damir hasenay": "hasenay",
    "zoran velagic": "velagic",
    "gordana dukic": "dukic",
    "josipa selthofer": "selthofer",
    "ines hocenski": "hocenski",
    "ines horvat": "horvat",
    "hrvoje volner": "volner",
    "nikolina begovic": "begovic",
    "bruno erzic": "erzic",
}

_UID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_DOMENA_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?"
                        r"(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")


def _env(naziv, zadano=""):
    return os.environ.get(naziv, zadano).strip()


def dopustene_domene():
    return [d.strip().lower() for d in
            _env("LDAP_DOMENE", ZADANE_DOMENE).split(",") if d.strip()]


def escape_dn(vrijednost):
    """Escapeanje vrijednosti za DN (RFC 4514)."""
    rez = []
    for i, c in enumerate(vrijednost):
        if c in ',=+<>#;\\"':
            rez.append("\\" + c)
        elif c == " " and (i == 0 or i == len(vrijednost) - 1):
            rez.append("\\ ")
        elif ord(c) < 0x20:
            rez.append("\\%02x" % ord(c))
        else:
            rez.append(c)
    return "".join(rez)


def escape_filtar(vrijednost):
    """Escapeanje vrijednosti za filtar pretrage (RFC 4515)."""
    return (vrijednost.replace("\\", "\\5c").replace("*", "\\2a")
            .replace("(", "\\28").replace(")", "\\29")
            .replace("\x00", "\\00"))


def uid_i_dn(korisnicko_ime):
    """(uid, base_dn) iz korisničkog imena ili e-pošte, ili ('', '').

    pero -> (pero, dc=ffos,dc=hr); pero@ffos.hr -> isto;
    domena izvan dopuštenih ili neispravan uid -> ('', '').
    """
    ime = (korisnicko_ime or "").strip().lower()
    if not ime or ime.count("@") > 1:
        return "", ""
    if "@" in ime:
        uid, domena = ime.split("@", 1)
    else:
        uid = ime
        domene = dopustene_domene()
        domena = domene[0] if domene else ""
    if not _UID_RE.match(uid) or not _DOMENA_RE.match(domena):
        return "", ""
    if domena not in dopustene_domene():
        return "", ""
    base_dn = ",".join("dc=" + escape_dn(dio) for dio in domena.split("."))
    return uid, base_dn


# --- minimalni LDAP BER (samo bind + pretraga, standardna biblioteka) ---

def _duljina(n):
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, sadrzaj):
    return bytes([tag]) + _duljina(len(sadrzaj)) + sadrzaj


def _integer(n):
    b = n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big")
    return _tlv(0x02, b)


def _enumerated(n):
    return _tlv(0x0A, bytes([n]))


def _octet(tekst):
    return _tlv(0x04, tekst.encode("utf-8"))


def _procitaj_tlv(podaci, pos):
    """(tag, sadrzaj_bytes, novi_pos) ili ValueError."""
    if pos + 2 > len(podaci):
        raise ValueError("kratak LDAP odgovor")
    tag = podaci[pos]
    pos += 1
    if tag & 0x1F == 0x1F:  # višebajtni tag ne očekujemo
        raise ValueError("neočekivan LDAP tag")
    prvi = podaci[pos]
    pos += 1
    if prvi & 0x80:
        broj = prvi & 0x7F
        if broj == 0 or broj > 4 or pos + broj > len(podaci):
            raise ValueError("loša LDAP duljina")
        duljina = int.from_bytes(podaci[pos:pos + broj], "big")
        pos += broj
    else:
        duljina = prvi
    if pos + duljina > len(podaci):
        raise ValueError("kratak LDAP odgovor")
    return tag, podaci[pos:pos + duljina], pos + duljina


def _poruka(msg_id, operacija):
    return _tlv(0x30, _integer(msg_id) + operacija)


def bind_zahtjev(msg_id, dn, lozinka):
    # BindRequest [APPLICATION 0]: version, name, simple [0] password
    tijelo = _integer(3) + _octet(dn) + _tlv(0x80, lozinka.encode("utf-8"))
    return _poruka(msg_id, _tlv(0x60, tijelo))


def pretraga_zahtjev(msg_id, base_dn, uid):
    # SearchRequest [APPLICATION 3]: base, scope=subtree(2), deref=0,
    # sizeLimit, timeLimit, typesOnly, filter (uid=...), attributes
    filtar = _tlv(0xA3, _octet("uid") + _octet(escape_filtar(uid)))
    atributi = _tlv(0x30, b"".join(_octet(a) for a in ATRIBUTI))
    tijelo = (_octet(base_dn) + _enumerated(2) + _enumerated(0)
              + _integer(2) + _integer(10) + _tlv(0x01, b"\x00")
              + filtar + atributi)
    return _poruka(msg_id, _tlv(0x63, tijelo))


def _rezultat_kod(tijelo):
    """resultCode iz LDAPResult tijela."""
    tag, sadrzaj, _ = _procitaj_tlv(tijelo, 0)
    if tag != 0x0A or not sadrzaj:
        raise ValueError("loš LDAP rezultat")
    return sadrzaj[0]


def _parsiraj_zapis(tijelo):
    """SearchResultEntry tijelo -> {atribut_lower: [vrijednosti]}."""
    _tag, _dn, pos = _procitaj_tlv(tijelo, 0)
    tag, atributi, _ = _procitaj_tlv(tijelo, pos)
    if tag != 0x30:
        raise ValueError("loš LDAP zapis")
    rez = {}
    p = 0
    while p < len(atributi):
        _t, jedan, p = _procitaj_tlv(atributi, p)
        _t, naziv, q = _procitaj_tlv(jedan, 0)
        _t, vrijednosti, _ = _procitaj_tlv(jedan, q)
        popis = []
        r = 0
        while r < len(vrijednosti):
            _t, v, r = _procitaj_tlv(vrijednosti, r)
            popis.append(v.decode("utf-8", "replace"))
        rez[naziv.decode("utf-8", "replace").lower()] = popis
    return rez


class _Veza:
    """LDAPS veza s čitanjem cijelih LDAP poruka."""

    def __init__(self, posluzitelj, port, timeout=10, tls=True):
        sirova = socket.create_connection((posluzitelj, port), timeout)
        if tls:
            kontekst = ssl.create_default_context()
            try:
                self.sock = kontekst.wrap_socket(
                    sirova, server_hostname=posluzitelj)
            except Exception:
                sirova.close()
                raise
        else:
            self.sock = sirova
        self.sock.settimeout(timeout)
        self._buf = b""

    def posalji(self, podaci):
        self.sock.sendall(podaci)

    def primi_poruku(self):
        """(msg_id, tag_operacije, tijelo_operacije)."""
        while True:
            try:
                tag, tijelo, kraj = _procitaj_tlv(self._buf, 0)
                break
            except ValueError:
                komad = self.sock.recv(65536)
                if not komad:
                    raise ValueError("LDAP veza zatvorena")
                self._buf += komad
        self._buf = self._buf[kraj:]
        if tag != 0x30:
            raise ValueError("loša LDAP poruka")
        _t, id_bajtovi, pos = _procitaj_tlv(tijelo, 0)
        msg_id = int.from_bytes(id_bajtovi, "big") if id_bajtovi else 0
        op_tag, op_tijelo, _ = _procitaj_tlv(tijelo, pos)
        return msg_id, op_tag, op_tijelo

    def zatvori(self):
        try:
            self.sock.close()
        except OSError:
            pass


def _bez_dijakritika(tekst):
    return "".join(c for c in unicodedata.normalize("NFKD", tekst.lower())
                   if not unicodedata.combining(c)).strip()


def slug_iz_ldap(korisnik, strucnjaci):
    """Slug suradnika iz LDAP korisnika ili '' ako nije suradnik.

    Redoslijed: LDAP_MAPIRANJE (uid/e-pošta), pa puno ime iz
    cn/displayName. Zaposlenik ffos.hr koji nije suradnik projekta
    ne dobiva pristup.
    """
    if not korisnik:
        return ""
    try:
        mapiranje = json.loads(_env("LDAP_MAPIRANJE", "{}") or "{}")
    except ValueError:
        mapiranje = {}
    if isinstance(mapiranje, dict):
        for kljuc in (korisnik.get("uid", ""), korisnik.get("mail", "")):
            slug = mapiranje.get(kljuc) or mapiranje.get(kljuc.lower())
            if slug in strucnjaci:
                return slug
    ime = _bez_dijakritika(korisnik.get("fullname", ""))
    slug = PUNA_IMENA.get(ime, "")
    if not slug:
        # cn zna biti "Prezime, Ime" ili s titulama: usporedi skup
        # riječi bez titula, neovisno o redoslijedu
        titule = {"prof", "dr", "sc", "izv", "red", "doc", "mr", "ing"}
        rijeci = {r.strip(".,") for r in ime.split()} - titule
        for puno, kandidat in PUNA_IMENA.items():
            if set(puno.split()) == rijeci:
                slug = kandidat
                break
    return slug if slug in strucnjaci else ""


def autenticiraj(korisnicko_ime, lozinka, veza_factory=None):
    """LDAP bind + pretraga; vraća dict korisnika ili None.

    None za: praznu lozinku, nedopuštenu domenu, neispravan uid,
    odbijen bind, nedostupan poslužitelj, zapis koji nedostaje.
    Lozinka se ne bilježi.
    """
    if not lozinka:
        return None
    uid, base_dn = uid_i_dn(korisnicko_ime)
    if not uid:
        return None
    posluzitelj = _env("LDAP_POSLUZITELJ", ZADANI_POSLUZITELJ)
    port_env = _env("LDAP_PORT")
    if veza_factory is not None:
        pokusaji = [(None, True)]
    elif port_env:
        try:
            port = int(port_env)
        except ValueError:
            port = ZADANI_PORT
        pokusaji = [(port, port == ZADANI_PORT)]
    else:
        # LDAPS prvo; ldap.ffos.hr ga ne nudi pa pričuva 389 (PHP)
        pokusaji = [(ZADANI_PORT, True), (PRICUVNI_PORT, False)]
    veza = None
    zadnja_greska = None
    for port, tls in pokusaji:
        try:
            veza = (veza_factory() if veza_factory is not None
                    else _Veza(posluzitelj, port, tls=tls))
            break
        except (OSError, ssl.SSLError) as e:
            zadnja_greska = e
            veza = None
    if veza is None:
        print(f"ldap prijava: veza na {posluzitelj} nije uspjela: "
              f"{type(zadnja_greska).__name__}", file=sys.stderr)
        return None
    try:
        dn = f"uid={escape_dn(uid)},{base_dn}"
        veza.posalji(bind_zahtjev(1, dn, lozinka))
        _id, tag, tijelo = veza.primi_poruku()
        if tag != 0x61 or _rezultat_kod(tijelo) != 0:  # BindResponse
            print(f"ldap prijava: bind odbijen za uid={uid} "
                  f"kod={_rezultat_kod(tijelo) if tag == 0x61 else tag}",
                  file=sys.stderr)
            return None
        veza.posalji(pretraga_zahtjev(2, base_dn, uid))
        zapis = None
        while True:
            _id, tag, tijelo = veza.primi_poruku()
            if tag == 0x64:  # SearchResultEntry
                if zapis is None:
                    zapis = _parsiraj_zapis(tijelo)
            elif tag == 0x65:  # SearchResultDone
                if _rezultat_kod(tijelo) != 0:
                    return None
                break
            elif tag == 0x73:  # SearchResultReference: preskoči
                continue
            else:
                return None
    except (OSError, ssl.SSLError, ValueError) as e:
        print(f"ldap prijava: greška za uid={uid}: "
              f"{type(e).__name__}: {e}", file=sys.stderr)
        return None
    finally:
        if veza is not None:
            veza.zatvori()
    if zapis is None:
        print(f"ldap prijava: zapis za uid={uid} nije pronađen",
              file=sys.stderr)
        return None

    def prva(naziv):
        vrijednosti = zapis.get(naziv.lower()) or []
        return vrijednosti[0].strip() if vrijednosti else ""

    return {
        "uid": uid,
        "fullname": prva("cn") or prva("displayName"),
        "mail": prva("mail"),
        "role": prva("hrEduPersonPrimaryAffiliation"),
        "hredupersongroupmember":
            zapis.get("hredupersongroupmember") or [],
        "isAuth": True,
    }
