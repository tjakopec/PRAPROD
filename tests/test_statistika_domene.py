import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

import podaci_ui as ui
import statistika_domene as stat


def _rez(items):
    return {"items": items, "total": len(items), "page": 1,
            "per_page": 10, "pages": 1}


def test_panel_statistike_zatvoren_hr_en():
    domena = {"id": 3, "crawling_id": 3, "pobiranje": "FFOS",
              "domainname": "ffos.hr", "host": "ffos.hr",
              "realurl": "https://www.ffos.unios.hr/", "status": "done",
              "stranice": 1, "dokumenti": 0, "resursi": 65,
              "status_code": 200, "server_header": "Apache",
              "registrant_name": "Filozofski fakultet",
              "ns_records": ["knjiga.ffos.hr"], "dnssec_enabled": True,
              "resolved_ips": ["161.53.0.1"],
              "response_headers_jsonb": {"Server": "Apache"}}
    hr = ui.prikazi_domenu({}, "hr", domena, _rez([]), _rez([]))
    assert "Statistika domene" in hr and "Filozofski fakultet" in hr
    assert "knjiga.ffos.hr" in hr and "161.53.0.1" in hr
    panel = hr.split("Statistika domene")[0].rsplit("<details", 1)[1]
    assert "open" not in panel
    en = ui.prikazi_domenu({}, "en", domena, _rez([]), _rez([]))
    assert "Domain statistics" in en and "All IP addresses" in en


def test_host_i_tld():
    assert stat.host_domene("ffos.hr", "https://www.ffos.unios.hr/", True) \
        == "ffos.unios.hr"
    assert stat.host_domene("www.ffos.hr", None, False) == "ffos.hr"
    assert stat.tld_i_tip("x.com.hr") == ("com.hr", "com_hr")


def test_parsiraj_whois():
    tekst = ("Domain Name: ffos.hr\nRegistrar URL: http://whois.dns.hr\n"
             "Updated Date: 2026-04-21T22:00:00Z\n"
             "Creation Date: 2004-06-29T22:00:00Z\n"
             "Registrar Registration Expiration Date: 2027-04-21T22:00:00Z\n"
             "Registrant Name: Sveučilište u Osijeku, Filozofski fakultet\n"
             "Name Server: knjiga.ffos.hr\n")
    w = stat.parsiraj_whois(tekst, "whois.dns.hr")
    assert str(w["registered_at_carnet"]) == "2004-06-29"
    assert w["registrant_type"] == "pravna osoba"
    assert w["name_servers"] == ["knjiga.ffos.hr"]


def test_mete_pauza_i_oznaka():
    kod = open(os.path.join(KORIJEN, "scripts", "statistika_domene.py"),
               encoding="utf-8").read()
    assert "c.status NOT IN ('paused','draft')" in kod
    assert "domain_stats_checked_at" in kod
    migracija = open(os.path.join(
        KORIJEN, "migracije", "013_statistika_domene.sql"),
        encoding="utf-8").read()
    assert "domain_stats_checked_at" in migracija
