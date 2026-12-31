"""LDAP prijava suradnika (ADR 0071): algoritam, sigurnost, mapiranje."""
import importlib.util, os, sys

sys.path.insert(0, "tvrdnje")
spec = importlib.util.spec_from_file_location(
    "ldap_prijava", "tvrdnje/ldap_prijava.py")
ldap = importlib.util.module_from_spec(spec); spec.loader.exec_module(ldap)
spec2 = importlib.util.spec_from_file_location("app_ldap", "tvrdnje/app.py")
app = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(app)


def test_uid_i_dn_algoritam():
    assert ldap.uid_i_dn("pero") == ("pero", "dc=ffos,dc=hr")
    assert ldap.uid_i_dn("pero@ffos.hr") == ("pero", "dc=ffos,dc=hr")
    assert ldap.uid_i_dn(" Pero@FFOS.HR ") == ("pero", "dc=ffos,dc=hr")
    # nedopuštena domena i neispravan uid
    assert ldap.uid_i_dn("pero@pero.com") == ("", "")
    assert ldap.uid_i_dn("pero@ffos.hr.evil.com") == ("", "")
    assert ldap.uid_i_dn("a,b@ffos.hr") == ("", "")
    assert ldap.uid_i_dn("*@ffos.hr") == ("", "")
    assert ldap.uid_i_dn("") == ("", "")


def test_escapeanje_dn_i_filtra():
    assert ldap.escape_dn("a,b=c") == "a\\,b\\=c"
    assert ldap.escape_dn(" a ") == "\\ a\\ "
    assert ldap.escape_filtar("a*(b)\\c") == "a\\2a\\28b\\29\\5cc"


def test_prazna_lozinka_se_odbija_bez_veze():
    def factory():
        raise AssertionError("veza se ne smije otvarati")
    assert ldap.autenticiraj("pero", "", veza_factory=factory) is None
    assert ldap.autenticiraj("pero@evil.com", "x",
                              veza_factory=factory) is None


class LaznaVeza:
    """Lažni LDAP: bind uspjeh po lozinci, pretraga vraća zapis."""

    def __init__(self, lozinka="tocna", zapis=None):
        self.lozinka = lozinka
        self.zapis = zapis or {
            "cn": ["Tomislav Jakopec"], "mail": ["tjakopec@ffos.hr"],
            "hrEduPersonPrimaryAffiliation": ["faculty"],
            "hrEduPersonGroupMember": ["cn=nastavnici,dc=ffos,dc=hr"]}
        self.poslano = []
        self._odgovori = []

    def posalji(self, podaci):
        self.poslano.append(podaci)
        tag, tijelo, _ = ldap._procitaj_tlv(podaci, 0)
        _t, _id, pos = ldap._procitaj_tlv(tijelo, 0)
        op_tag, op_tijelo, _ = ldap._procitaj_tlv(tijelo, pos)
        if op_tag == 0x60:  # BindRequest
            _t, _v, q = ldap._procitaj_tlv(op_tijelo, 0)
            _t, dn, q = ldap._procitaj_tlv(op_tijelo, q)
            _t, pw, _ = ldap._procitaj_tlv(op_tijelo, q)
            self.dn = dn.decode()
            kod = 0 if pw.decode() == self.lozinka else 49
            self._odgovori.append(ldap._poruka(
                1, ldap._tlv(0x61, ldap._enumerated(kod)
                             + ldap._octet("") + ldap._octet(""))))
        elif op_tag == 0x63:  # SearchRequest
            atributi = ldap._tlv(0x30, b"".join(
                ldap._tlv(0x30, ldap._octet(n) + ldap._tlv(
                    0x31, b"".join(ldap._octet(v) for v in vs)))
                for n, vs in self.zapis.items()))
            self._odgovori.append(ldap._poruka(
                2, ldap._tlv(0x64, ldap._octet(self.dn) + atributi)))
            self._odgovori.append(ldap._poruka(
                2, ldap._tlv(0x65, ldap._enumerated(0)
                             + ldap._octet("") + ldap._octet(""))))

    def primi_poruku(self):
        podaci = self._odgovori.pop(0)
        _tag, tijelo, _ = ldap._procitaj_tlv(podaci, 0)
        _t, id_b, pos = ldap._procitaj_tlv(tijelo, 0)
        op_tag, op_tijelo, _ = ldap._procitaj_tlv(tijelo, pos)
        return int.from_bytes(id_b, "big"), op_tag, op_tijelo

    def zatvori(self):
        pass


def test_bind_i_pretraga_vracaju_korisnika():
    veza = LaznaVeza()
    korisnik = ldap.autenticiraj("tjakopec@ffos.hr", "tocna",
                                 veza_factory=lambda: veza)
    assert veza.dn == "uid=tjakopec,dc=ffos,dc=hr"
    assert korisnik["fullname"] == "Tomislav Jakopec"
    assert korisnik["mail"] == "tjakopec@ffos.hr"
    assert korisnik["role"] == "faculty"
    assert korisnik["hredupersongroupmember"]
    assert ldap.slug_iz_ldap(korisnik, app.STRUCNJACI) == "jakopec"


def test_pogresna_lozinka_odbijena():
    veza = LaznaVeza()
    assert ldap.autenticiraj("tjakopec", "kriva",
                             veza_factory=lambda: veza) is None


def test_mapiranje_env_i_nepoznat_zaposlenik(monkeypatch):
    monkeypatch.setenv("LDAP_MAPIRANJE", '{"pero": "velagic"}')
    assert ldap.slug_iz_ldap(
        {"uid": "pero", "mail": "pero@ffos.hr", "fullname": "Pero Perić"},
        app.STRUCNJACI) == "velagic"
    # zaposlenik koji nije suradnik ne dobiva pristup
    assert ldap.slug_iz_ldap(
        {"uid": "netko", "mail": "netko@ffos.hr",
         "fullname": "Netko Nepoznat"}, app.STRUCNJACI) == ""
    assert ldap.slug_iz_ldap(None, app.STRUCNJACI) == ""


def test_prijavna_stranica_ldap_obrazac_hr_en():
    class Zahtjev(app.Handler):
        def __init__(self, lang):
            self._lang = lang
        def _jezik(self):
            return self._lang
    hr = Zahtjev("hr")._prijava_stranica()
    en = Zahtjev("en")._prijava_stranica()
    assert 'action="/prijava/ldap"' in hr and "ffos.hr" in hr
    assert 'name="korisnicko_ime"' in hr and 'name="lozinka"' in hr
    assert 'action="/prijava"' in hr  # kod ostaje rezerva
    assert "/prijava/aai" not in hr  # AAI gumb uklonjen
    assert "institutional" in en
    # oko za prikaz lozinke (ADR 0074): gumb ne šalje obrazac, hr/en oznake
    assert 'class="oko-lozinka"' in hr and 'type="button"' in hr
    assert 'aria-label="Prikaži lozinku"' in hr
    assert 'aria-label="Show password"' in en
    assert "Sakrij lozinku" in hr and "Hide password" in en
    assert 'id="lozinka"' in hr and "autofocus" in hr


def test_ogranicenje_pokusaja():
    kljuc = ("1.2.3.4", "pero")
    app._LDAP_POKUSAJI.pop(kljuc, None)
    for i in range(app.LDAP_MAX_POKUSAJA):
        assert app.ldap_pokusaj_dopusten(kljuc, sada=1000 + i)
        app.ldap_zabiljezi_neuspjeh(kljuc, sada=1000 + i)
    assert not app.ldap_pokusaj_dopusten(kljuc, sada=1010)
    assert app.ldap_pokusaj_dopusten(
        kljuc, sada=1000 + app.LDAP_PROZOR_S + 20)
    app._LDAP_POKUSAJI.pop(kljuc, None)


def test_ldaps_pad_pada_na_obican_ldap(monkeypatch):
    # ldap.ffos.hr ne nudi LDAPS ni StartTLS: TLS veza pada, pa se
    # mora pokušati običan LDAP 389 kao u vlasnikovom PHP-u
    monkeypatch.delenv("LDAP_PORT", raising=False)
    pokusaji = []

    def lazna_veza(posluzitelj, port, timeout=10, tls=True):
        pokusaji.append((port, tls))
        if tls:
            raise ldap.ssl.SSLEOFError("EOF")
        return LaznaVeza()

    monkeypatch.setattr(ldap, "_Veza", lazna_veza)
    korisnik = ldap.autenticiraj("tjakopec", "tocna")
    assert pokusaji == [(636, True), (389, False)]
    assert korisnik["fullname"] == "Tomislav Jakopec"


def test_slug_obrnuto_ime_i_titule():
    for ime in ("Jakopec, Tomislav", "izv. prof. dr. sc. Tomislav Jakopec"):
        assert ldap.slug_iz_ldap(
            {"uid": "tjakopec", "mail": "tjakopec@ffos.hr",
             "fullname": ime}, app.STRUCNJACI) == "jakopec"
