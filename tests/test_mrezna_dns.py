"""Mrežna i DNS infrastruktura (ADR 0125): parsiranje Cymru
odgovora, HTTP/3 najava, mjerenje s lažnim izvorima, zadano
isključena vrsta posla."""
import errno
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "api"))
import mrezna_dns as md  # noqa: E402


def test_cymru_parsiranje():
    origin = md.parsiraj_cymru_origin(
        "13335 | 104.16.0.0/12 | US | arin | 2014-03-28")
    assert origin == {"asn": 13335, "ip_prefix": "104.16.0.0/12",
                      "asn_country": "US"}
    assert md.parsiraj_cymru_origin("nema") is None
    assert md.parsiraj_cymru_naziv(
        "13335 | US | arin | 2014-03-28 | CLOUDFLARENET, US") == \
        "CLOUDFLARENET, US"


def test_asn_za_ip_memorija():
    pozivi = []

    def upit(ime, tip):
        pozivi.append(ime)
        if ime.endswith("origin.asn.cymru.com"):
            assert ime == "1.2.0.192.origin.asn.cymru.com"
            return ["64500 | 192.0.2.0/24 | HR | ripencc | 2020-01-01"]
        return ["64500 | HR | ripencc | 2020-01-01 | PRIMJER-AS, HR"]

    md._asn_cache.clear()
    md._asn_naziv_cache.clear()
    prvi = md.asn_za_ip("192.0.2.1", upit=upit)
    drugi = md.asn_za_ip("192.0.2.1", upit=upit)
    assert prvi["asn"] == 64500 and prvi["asn_country"] == "HR"
    assert prvi["asn_name"] == "PRIMJER-AS, HR"
    assert drugi == prvi and len(pozivi) == 2  # drugi iz memorije


def test_http3_najava():
    assert md.http3_najava("primjer.hr", 'h3=":443"; ma=86400',
                           upit=lambda i, t: []) == \
        (True, "alt-svc")
    zapis = (b"\x00\x01\x01\x02h3").hex()
    assert md.http3_najava("primjer.hr", None,
                           upit=lambda i, t: [zapis]) == \
        (True, "https-zapis")
    assert md.http3_najava("primjer.hr", None,
                           upit=lambda i, t: []) == (False, None)


def test_ipv6_bez_izlaza_je_nepoznato():
    def spajanje(adresa, timeout=None):
        raise OSError(errno.ENETUNREACH, "Network is unreachable")
    dostupno, napomena = md.ipv6_dostupnost(
        "2001:db8::1", "primjer.hr", spajanje=spajanje)
    assert dostupno is None and "nema IPv6 izlaz" in napomena

    def odbijeno(adresa, timeout=None):
        raise OSError(errno.ECONNREFUSED, "refused")
    dostupno, _ = md.ipv6_dostupnost(
        "2001:db8::1", "primjer.hr", spajanje=odbijeno)
    assert dostupno is False


def test_izmjeri_objedinjuje_dns_i_novo():
    meta = {"domainname": "primjer.hr", "realurl": None,
            "is_subdomain": False,
            "mail_security_checked_at": "2027-01-01",
            "ns_records": ["ns1.primjer.hr"], "mx_records": [],
            "spf_record": "v=spf1 -all", "dmarc_record": None,
            "dnssec_enabled": True, "dkim_selectors": ["google"],
            "mta_sts_record": None, "tls_rpt_record": None,
            "bimi_record": None, "caa_records": [],
            "resolved_ips": ["192.0.2.1", "2001:db8::1"]}
    rez = md.izmjeri(
        meta,
        asn_fn=lambda ip: {"asn": 64500, "asn_name": "PRIMJER-AS",
                           "asn_country": "HR",
                           "ip_prefix": "192.0.2.0/24"},
        ipv6_fn=lambda ip, host: (True, None),
        http_fn=lambda host, ip: (True, "h2", 'h3=":443"'),
        http3_fn=lambda host, alt: (True, "alt-svc"))
    assert rez["status"] == "ok"
    assert rez["dnssec_enabled"] is True
    assert rez["spf_record"] == "v=spf1 -all"
    assert rez["dkim_selectors"] == ["google"]
    assert rez["ipv6_reachable"] is True
    assert rez["asn"] == 64500 and rez["http2"] is True
    assert rez["http3"] is True
    assert "statistika domene" in rez["note"]


def test_vrsta_zadano_iskljucena():
    import upravljanje
    assert upravljanje.VRSTE_POSLOVA["mrezna"] == "job_network_dns"
    assert upravljanje.ZADANE_VRSTE["mrezna"] is False
    assert "mrezna" in upravljanje._UPITI_ZAVRSETKA


def test_izmjeri_inet_objekti_iz_baze():
    # Regresija 2027-01-01: inet[] iz psycopga su ipaddress objekti.
    import ipaddress
    meta = {"domainname": "primjer.hr", "realurl": None,
            "is_subdomain": False,
            "mail_security_checked_at": "2027-01-01",
            "resolved_ips": [ipaddress.IPv4Address("192.0.2.1"),
                             ipaddress.IPv6Address("2001:db8::1")]}
    rez = md.izmjeri(meta, asn_fn=lambda ip: None,
                     ipv6_fn=lambda ip, host: (None, None),
                     http_fn=lambda host, ip: (None, None, None),
                     http3_fn=lambda host, alt: (False, None))
    assert rez["ipv4_addresses"] == ["192.0.2.1"]
    assert rez["ipv6_addresses"] == ["2001:db8::1"]


def test_zapis_greske_popunjava_not_null_popise():
    class Conn:
        def __init__(self):
            self.pozivi = []
        def execute(self, sql, parametri):
            self.pozivi.append(parametri)
    conn = Conn()
    md.zapisi(conn, {"crawling_domain_id": 1},
              {"status": "greska", "error": "x"})
    vrijednosti = conn.pozivi[0]
    # ipv4/ipv6 su 3./4. stupac nakon id i cloud_system_id
    assert vrijednosti[4] == [] and vrijednosti[5] == []
