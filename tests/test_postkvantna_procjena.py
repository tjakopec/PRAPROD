"""Procjena postkvantne spremnosti: ocjena, razlozi, slabe točke
hr/en (ADR 0087)."""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
import postkvantna_procjena as pq  # noqa: E402
import podaci_ui  # noqa: E402

SADA = datetime.datetime(2026, 12, 31, tzinfo=datetime.timezone.utc)


def _mjerenje(**kw):
    m = {"pq_measured_at": "2026-12-31T10:00:00+00:00",
         "pq_hostname": "www.primjer.hr",
         "pq_groups": ["X25519MLKEM768"], "pq_supported": True,
         "pq_tls_version": "TLSv1.3",
         "pq_cipher": "TLS_AES_256_GCM_SHA384",
         "pq_cert_signature_algorithm": "sha256WithRSAEncryption",
         "pq_cert_public_key_algorithm": "rsaEncryption",
         "pq_cert_key_size": 3072,
         "pq_cert_not_after": "2027-06-01T00:00:00+00:00",
         "pq_cert_san": ["www.primjer.hr", "primjer.hr"],
         "pq_error": None}
    m.update(kw)
    return m


def _kodovi(p):
    return [n["kod"] for n in p["nalazi"]]


def test_spremna_domena():
    p = pq.procjeni(_mjerenje(), "hr", SADA)
    assert p["ocjena"] == "spremna"
    assert "pq_standard" in _kodovi(p) and "tls13" in _kodovi(p)
    # klasični potpis ostaje upozorenje s korakom što napraviti
    nalaz = [n for n in p["nalazi"] if n["kod"] == "cert_klasicni"][0]
    assert nalaz["razina"] == "upozorenje" and "ML-DSA" in nalaz["sto"]
    assert "kvantno" in nalaz["zasto"]


def test_klasicna_domena_nije_spremna():
    p = pq.procjeni(_mjerenje(pq_groups=[], pq_supported=False,
                              pq_tls_version="TLSv1.2",
                              pq_cipher="ECDHE-RSA-AES128-GCM-SHA256",
                              pq_cert_key_size=2048), "hr", SADA)
    assert p["ocjena"] == "nije"
    assert _kodovi(p)[0] == "pq_nema"  # kritično prvo
    assert "tls12" in _kodovi(p) and "cipher_aes128" in _kodovi(p)
    assert "harvest-now-decrypt-later" in p["nalazi"][0]["zasto"]


def test_draft_kyber_djelomicno():
    p = pq.procjeni(_mjerenje(pq_groups=["X25519Kyber768Draft00"]),
                    "en", SADA)
    assert p["ocjena"] == "djelomicno"
    assert "pq_draft" in _kodovi(p)
    assert p["ocjena_tekst"] == "Partially ready"


def test_dsa_sha1_mali_kljuc_kriticno():
    p = pq.procjeni(_mjerenje(
        pq_cert_signature_algorithm="dsa_with_SHA1",
        pq_cert_public_key_algorithm="dsaEncryption",
        pq_cert_key_size=1024), "hr", SADA)
    assert "cert_dsa" in _kodovi(p)


def test_p256_krivulja_upozorenje():
    p = pq.procjeni(_mjerenje(
        pq_cert_signature_algorithm="ecdsa-with-SHA256",
        pq_cert_public_key_algorithm="id-ecPublicKey",
        pq_cert_key_size=256), "hr", SADA)
    assert "kljuc_krivulja_mala" in _kodovi(p)
    assert "cert_dsa" not in _kodovi(p)  # ECDSA nije DSA


def test_istekao_certifikat_i_san():
    p = pq.procjeni(_mjerenje(
        pq_cert_not_after="2026-01-01T00:00:00+00:00",
        pq_cert_san=["druga.hr"]), "hr", SADA)
    assert "cert_istekao" in _kodovi(p) and "cert_san" in _kodovi(p)


def test_bez_mjerenja_i_greska():
    p = pq.procjeni({}, "hr", SADA)
    assert p["ocjena"] == "nepoznato"
    assert _kodovi(p) == ["nema_mjerenja"]
    p = pq.procjeni({"pq_measured_at": "2026-12-31",
                     "pq_error": "timeout", "pq_groups": []}, "en", SADA)
    assert p["ocjena"] == "nepoznato"
    assert "greska_mjerenja" in _kodovi(p)
    assert "pq_nema" not in _kodovi(p)  # bez odgovora se ne zna


def test_svi_nalazi_hr_en():
    for kod, (razina, izvor, hr, en) in pq.NALAZI.items():
        assert all(hr) and all(en), kod
        assert razina in pq.RAZINE and izvor in pq.IZVORI


def test_agregat_slabih_tocaka():
    a = pq.agregat([_mjerenje(),
                    _mjerenje(pq_groups=[], pq_supported=False)])
    assert a["ocjene"] == {"spremna": 1, "nije": 1}
    slabe = {s["kod"]: s["n"] for s in a["slabe_tocke"]}
    assert slabe["pq_nema"] == 1 and slabe["cert_klasicni"] == 2


def test_prikaz_u_statistici_domene_hr_en():
    domena = dict(_mjerenje(pq_groups=[]), id=1, domainname="primjer.hr")
    for lang, tekst in (("hr", "Nije spremna"), ("en", "Not ready")):
        html = podaci_ui._pq_nalazi_html(domena, lang)
        assert tekst in html
        assert "X25519MLKEM768" in html



def test_stranica_postkvantna_render_hr_en(monkeypatch):
    """Regresija 502: panel slabih točaka pripada postkvantnoj
    stranici, ne W3C stranici; stranica se mora renderirati."""
    import inspect
    import types

    import app

    assert "slabe_html" in inspect.getsource(
        app.Handler._postkvantna_stranica)
    assert "slabe_html" not in inspect.getsource(
        app.Handler._w3c_stranica)

    red = {"domainname": "primjer.hr", "hostname": "www.primjer.hr",
           "measured_at": SADA, "tls_version": "TLSv1.2",
           "cipher": "ECDHE-RSA-AES128-GCM-SHA256",
           "pq_supported": False, "pq_groups": [],
           "cert_issuer": "Primjer CA",
           "cert_not_after": "2027-06-01T00:00:00+00:00",
           "cert_signature_algorithm": "sha256WithRSAEncryption",
           "cert_public_key_algorithm": "rsaEncryption",
           "cert_key_size": 2048, "cert_san": ["www.primjer.hr"],
           "error": None}

    class _Kursor:
        def __init__(self, sql):
            self._sql = sql

        def fetchone(self):
            return {"domene": 1, "spremne": 0, "mjerenja": 1}

        def fetchall(self):
            return [red]

    class _Veza:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri=None):
            return _Kursor(sql)

    lazni = types.ModuleType("psycopg")
    lazni.connect = lambda *a, **kw: _Veza()
    lazni_rows = types.ModuleType("psycopg.rows")
    lazni_rows.dict_row = object()
    lazni.rows = lazni_rows
    monkeypatch.setitem(sys.modules, "psycopg", lazni)
    monkeypatch.setitem(sys.modules, "psycopg.rows", lazni_rows)

    for lang, naslov, slabe in (
            ("hr", "Spremnost servera domena za postkvantnu "
                   "kriptografiju", "Najčešće slabe točke"),
            ("en", "Domain server readiness for post-quantum "
                   "cryptography", "Most common weak points")):
        handler = app.Handler.__new__(app.Handler)
        handler._jezik = lambda lang=lang: lang
        handler._pid = None
        handler._pobiranja = []
        poslano = []
        handler._posalji = lambda tijelo, *a, **kw: poslano.append(tijelo)
        handler._postkvantna_stranica("tjakopec", [], {}, {})
        assert len(poslano) == 1
        assert naslov in poslano[0]
        assert slabe in poslano[0]
        assert "primjer.hr" in poslano[0]
        # svaki kriterij je zatvoren hide/show podpanel s popisom domena
        assert '<details class="pq-podpanel"><summary>' in poslano[0]
        assert '<details class="pq-podpanel" open' not in poslano[0]
        assert "<li>www.primjer.hr</li>" in poslano[0]
        assert "()" not in poslano[0]


def test_domene_po_kriteriju_i_naslovi():
    redovi = [
        {"domainname": "a.hr", "hostname": "www.a.hr",
         "measured_at": SADA, "tls_version": "TLSv1.2",
         "cipher": "ECDHE-RSA-AES128-GCM-SHA256",
         "pq_supported": False, "pq_groups": [],
         "cert_not_after": "2027-06-01T00:00:00+00:00",
         "cert_signature_algorithm": "sha256WithRSAEncryption",
         "cert_public_key_algorithm": "EC",
         "cert_key_size": 256, "cert_san": ["www.a.hr"], "error": None},
        {"domainname": "b.hr", "hostname": "www.b.hr",
         "measured_at": SADA, "tls_version": "TLSv1.3",
         "cipher": "TLS_AES_256_GCM_SHA384",
         "pq_supported": True, "pq_groups": ["X25519MLKEM768"],
         "cert_not_after": "2027-06-01T00:00:00+00:00",
         "cert_signature_algorithm": "sha256WithRSAEncryption",
         "cert_public_key_algorithm": "rsaEncryption",
         "cert_key_size": 3072, "cert_san": ["www.b.hr"], "error": None},
    ]
    po = pq.domene_po_kriteriju(redovi, "hr")
    assert po["ocjene"]["nije"] == ["www.a.hr"]
    assert po["ocjene"]["spremna"] == ["www.b.hr"]
    assert po["slabe_tocke"]["pq_nema"] == ["www.a.hr"]
    assert po["slabe_tocke"]["cert_klasicni"] == ["www.a.hr", "www.b.hr"]
    assert pq.naslov_kriterija("cert_klasicni", "hr") == \
        "Klasični potpis certifikata"
    assert pq.naslov_kriterija("kljuc_krivulja_mala", "hr") == \
        "Krivulja manja od P-384"
    assert pq.naslov_kriterija("greska_mjerenja", "en") == \
        "Measurement failed"
    assert "()" not in pq.naslov_kriterija("cert_istice", "hr")
