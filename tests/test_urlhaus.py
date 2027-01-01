"""URLhaus lokalni popis u Sigurnosti preglednika (ADR 0115,
endpoint ADR 0117): otvorena alternativa Google usluzi,
provjera lokalno bez kvote, popis se osvježava najviše
svakih 5 minuta u okviru pobiranja, bez ključa provjera se
ne radi i to se bilježi. Novi export endpoint nosi ključ u
putanji URL-a; ključ se ne smije pojaviti u grešci/logu."""
import io
import os
import sys
import time

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

import sigurnost_preglednika as sp  # noqa: E402

CSV = """# URLhaus CSV recent
# id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter
"1","2027-01-01 00:00:00","http://zlo.primjer.hr/virus.exe","online","2027-01-01","malware_download","Emotet,exe","https://urlhaus.abuse.ch/url/1/","netko"
"2","2027-01-01 00:00:00","http://ugaseno.primjer.hr/x","offline","","malware_download","","https://urlhaus.abuse.ch/url/2/","netko"
"3","2027-01-01 00:00:00","https://drugo.primjer.hr/","online","","nova_prijetnja","","https://urlhaus.abuse.ch/url/3/","netko"
"""


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi),
              encoding="utf-8") as f:
        return f.read()


def test_parsiranje_samo_online_i_vrste():
    po_urlu, po_hostu = sp.parsiraj_urlhaus_csv(CSV)
    assert "zlo.primjer.hr/virus.exe" in po_urlu
    assert "ugaseno.primjer.hr" not in po_hostu
    nalaz = po_urlu["zlo.primjer.hr/virus.exe"]
    assert nalaz["vrsta"] == "malware"
    assert nalaz["naziv"] == "Emotet"
    # Nepoznata vrsta ostaje sama (šifrarnik: čeka opis).
    assert po_hostu["drugo.primjer.hr"]["vrsta"] == \
        "nova_prijetnja"


def test_provjera_tocan_url_host_i_cisto():
    popis = (*sp.parsiraj_urlhaus_csv(CSV), None)
    vrsta, dokaz, naziv = sp.urlhaus_provjera(
        "https://www.zlo.primjer.hr/virus.exe", popis)
    assert vrsta == "malware" and naziv == "Emotet"
    assert "točan URL" in dokaz
    vrsta, dokaz, _ = sp.urlhaus_provjera(
        "https://zlo.primjer.hr/druga-stranica", popis)
    assert vrsta == "malware" and "host na popisu" in dokaz
    assert sp.urlhaus_provjera(
        "https://cisto.primjer.hr/", popis) is None


def test_dohvat_bez_kljuca_i_s_kljucem(monkeypatch):
    monkeypatch.delenv("URLHAUS_AUTH_KEY", raising=False)
    assert sp.dohvati_urlhaus() is None

    class Odgovor(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def otvori(zahtjev, timeout=0):
        # Novi export endpoint (ADR 0117): ključ u putanji,
        # ne u zaglavlju; stari csv_recent je ukinut (410).
        assert zahtjev.full_url == (
            "https://urlhaus-api.abuse.ch/v2/files/exports/"
            "test/recent.csv")
        assert "Auth-key" not in zahtjev.headers
        return Odgovor(CSV.encode())

    assert "zlo.primjer.hr" in sp.dohvati_urlhaus(
        kljuc="test", otvori=otvori)


def test_dohvat_greska_bez_kljuca_u_poruci():
    def otvori(zahtjev, timeout=0):
        raise OSError(f"ne mogu dohvatiti {zahtjev.full_url}")

    try:
        sp.dohvati_urlhaus(kljuc="tajni-kljuc", otvori=otvori)
        raise AssertionError("greška se mora dignuti")
    except RuntimeError as e:
        assert "tajni-kljuc" not in str(e)
        assert "urlhaus-api" not in str(e)
        assert "***" in str(e)


def test_popis_bez_kljuca_napomena(tmp_path):
    po_urlu, po_hostu, napomena = sp.urlhaus_popis(
        dohvati=lambda: None, direktorij=str(tmp_path))
    assert po_urlu == {} and po_hostu == {}
    assert "ključ nije postavljen" in napomena


def test_popis_osvjezava_najvise_svakih_5_minuta(tmp_path):
    pozivi = []

    def dohvati():
        pozivi.append(1)
        return CSV

    sada = time.time()
    popis = sp.urlhaus_popis(sada=sada, dohvati=dohvati,
                             direktorij=str(tmp_path))
    assert popis[2] is None and len(pozivi) == 1
    # Unutar 5 minuta popis se ne dohvaća ponovno.
    sp.urlhaus_popis(sada=sada + 60, dohvati=dohvati,
                     direktorij=str(tmp_path))
    assert len(pozivi) == 1
    # Nakon 5 minuta osvježava se.
    sp.urlhaus_popis(sada=sada + 301, dohvati=dohvati,
                     direktorij=str(tmp_path))
    assert len(pozivi) == 2


def test_popis_greska_dohvata_stari_popis_vrijedi(tmp_path):
    sada = time.time()
    sp.urlhaus_popis(sada=sada, dohvati=lambda: CSV,
                     direktorij=str(tmp_path))

    def pada():
        raise OSError("mreza")

    po_urlu, _, napomena = sp.urlhaus_popis(
        sada=sada + 600, dohvati=pada,
        direktorij=str(tmp_path))
    assert "zlo.primjer.hr/virus.exe" in po_urlu
    assert napomena is None


def test_worker_i_dokumentacija():
    worker = _sadrzaj("scripts", "sigurnost_preglednika.py")
    assert "URLHAUS_AUTH_KEY" in worker
    assert "urlhaus-api.abuse.ch/v2/files/exports/" in worker
    assert "downloads/csv_recent" not in worker
    assert '"urlhaus"' in worker
    adr = _sadrzaj("docs", "adr",
                   "0115-urlhaus-lokalni-popis.md")
    assert "URLhaus" in adr and "Auth-Key" in adr
    adr2 = _sadrzaj("docs", "adr",
                    "0117-urlhaus-novi-export-endpoint.md")
    assert "410" in adr2 and "recent.csv" in adr2
    assert "URLhaus" in _sadrzaj("AGENTS.md")
    assert "URLhaus" in _sadrzaj("README.md")
