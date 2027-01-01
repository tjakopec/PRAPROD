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


def test_panel_postkvantni_rezultati_hr_en():
    import datetime
    domena = {"id": 3, "crawling_id": 3, "pobiranje": "FFOS",
              "domainname": "ffos.hr", "host": "ffos.hr", "status": "done",
              "realurl": "https://ffos.hr/",
              "stranice": 1, "dokumenti": 0, "resursi": 65,
              "pq_supported": True, "pq_groups": ["X25519MLKEM768"],
              "pq_negotiated_group": "X25519MLKEM768",
              "pq_probed_groups": ["X25519MLKEM768", "X25519"],
              "pq_tls_version": "TLSv1.3", "pq_cipher": "TLS_AES_256_GCM_SHA384",
              "pq_hostname": "ffos.hr", "pq_port": 443,
              "pq_measured_at": datetime.datetime(2026, 12, 31, 9, 30),
              "pq_mjerenja": 2, "pq_cert_issuer": "CARNet CA",
              "pq_cert_public_key_algorithm": "RSA", "pq_cert_key_size": 2048}
    hr = ui.prikazi_domenu({}, "hr", domena, _rez([]), _rez([]))
    assert "Postkvantna spremnost (zadnje mjerenje)" in hr
    assert "Podržano" in hr and "X25519MLKEM768" in hr
    assert "TLSv1.3" in hr and "2026-12-31 09:30" in hr
    assert "CARNet CA" in hr and "2048" in hr
    en = ui.prikazi_domenu({}, "en", domena, _rez([]), _rez([]))
    assert "Post-quantum readiness (latest measurement)" in en
    assert "Supported" in en and "Supported post-quantum groups" in en


def test_panel_postkvantna_bez_mjerenja():
    domena = {"id": 3, "crawling_id": 3, "pobiranje": "FFOS",
              "domainname": "ffos.hr", "host": "ffos.hr", "status": "done",
              "realurl": "https://ffos.hr/",
              "stranice": 1, "dokumenti": 0, "resursi": 65, "pq_mjerenja": 0}
    hr = ui.prikazi_domenu({}, "hr", domena, _rez([]), _rez([]))
    assert "Postkvantna spremnost" in hr and "Nema mjerenja" in hr
    en = ui.prikazi_domenu({}, "en", domena, _rez([]), _rez([]))
    assert "No measurement" in en
    api_kod = open(os.path.join(KORIJEN, "api", "podaci.py"),
                   encoding="utf-8").read()
    assert "LEFT JOIN LATERAL" in api_kod and "domain_pq_tls" in api_kod
    assert "pq_mjerenja" in api_kod


def test_host_kandidati_www_prije_gole_domene():
    # unidu.hr: gola domena nema A zapis, postoji samo www
    assert stat.host_kandidati("unidu.hr", "https://www.unidu.hr/", False) \
        == ["www.unidu.hr", "unidu.hr"]
    assert stat.host_kandidati("unidu.hr", None, False) \
        == ["www.unidu.hr", "unidu.hr"]
    assert stat.host_kandidati("www.unidu.hr", "https://unidu.hr/", False) \
        == ["unidu.hr", "www.unidu.hr"]
    assert stat.host_kandidati("ffos.hr", "https://naklada.ffos.hr/", True) \
        == ["naklada.ffos.hr"]


def test_http_telemetrija_pada_na_www():
    def dohvat(host, ua, provjeri=True):
        if host == "www.unidu.hr":
            return {"status_code": 200, "remarks": "Status Code: 200",
                    "host": host}
        return {"status_code": None, "remarks": "Greška: nema adrese",
                "host": host}
    rez = stat.http_telemetrija(["unidu.hr", "www.unidu.hr"], dohvat=dohvat)
    assert rez["status_code"] == 200 and rez["host"] == "www.unidu.hr"


def test_http_telemetrija_ssl_pricuvni_dohvat():
    pozivi = []

    def dohvat(host, ua, provjeri=True):
        pozivi.append((host, provjeri))
        if provjeri:
            return {"status_code": None, "host": host,
                    "ssl_greska": "CERTIFICATE_VERIFY_FAILED",
                    "remarks": "Greška: SSL"}
        return {"status_code": 200, "host": host,
                "remarks": "Status Code: 200"}
    rez = stat.http_telemetrija(["www.unizd.hr"], dohvat=dohvat)
    assert rez["status_code"] == 200
    assert "SSL greška" in rez["remarks"]
    assert "bez provjere certifikata" in rez["remarks"]
    assert pozivi == [("www.unizd.hr", True), ("www.unizd.hr", False)]


def test_mete_bez_ponovne_provjere_prazne_telemetrije():
    # ADR 0105: prazna telemetrija ne provjerava se ponovno nakon
    # 24 sata; mete su samo neprovjerene domene pobiranja.
    kod = open(os.path.join(KORIJEN, "scripts", "statistika_domene.py"),
               encoding="utf-8").read()
    assert "cd.domain_stats_checked_at IS NULL" in kod
    assert "interval '24 hours'" not in kod
    assert "remarks = %s" in kod


def test_panel_http_greska_vidljiva_hr_en():
    domena = {"id": 3, "crawling_id": 3, "pobiranje": "Sva HR sveučilišta",
              "domainname": "arhiva.ffos.hr", "host": "arhiva.ffos.hr",
              "status": "done", "realurl": "https://arhiva.ffos.hr/",
              "stranice": 0, "dokumenti": 0, "resursi": 0,
              "status_code": None,
              "remarks": "Greška: No address associated with hostname"}
    hr = ui.prikazi_domenu({}, "hr", domena, _rez([]), _rez([]))
    http_dio = hr.split("HTTP telemetrija")[1].split("WHOIS")[0]
    assert "Greška dohvata" in http_dio
    assert "No address associated" in http_dio
    en = ui.prikazi_domenu({}, "en", domena, _rez([]), _rez([]))
    assert "Fetch error" in en.split("HTTP telemetry")[1].split("WHOIS")[0]


def test_detektirano_kodiranje():
    # charset u zaglavlju
    assert stat._detektirano_kodiranje(
        "text/html; charset=iso-8859-1", b"<html>") == "iso-8859-1"
    # bez charseta u zaglavlju: meta oznaka
    assert stat._detektirano_kodiranje(
        "text/html", b'<meta charset="windows-1250"><p>x') == "windows-1250"
    assert stat._detektirano_kodiranje(
        "text/html",
        b'<meta http-equiv="Content-Type" content="text/html; charset=UTF-8">'
    ) == "UTF-8"
    # bez ikakve oznake: valjan UTF-8 tekst
    assert stat._detektirano_kodiranje(
        "text/html", "<p>čćžšđ</p>".encode("utf-8")) == "UTF-8"
    assert stat._detektirano_kodiranje("", b"\xef\xbb\xbf<html>") == "UTF-8"
    # binarni sadržaj bez oznake ostaje nepoznat
    assert stat._detektirano_kodiranje(
        "application/octet-stream", b"\xff\xd8\xff\x00\x01") is None


def test_http_greska_puni_sva_polja(monkeypatch):
    import email.message
    import io
    import urllib.error
    import urllib.request
    zaglavlja = email.message.Message()
    zaglavlja["Content-Type"] = "text/html; charset=us-ascii"
    zaglavlja["Server"] = "Apache"
    tijelo = b"Service Unavailable"
    greska = urllib.error.HTTPError(
        "https://primjer.hr/", 503, "Service Unavailable",
        zaglavlja, io.BytesIO(tijelo))

    class Otvarac:
        def open(self, zahtjev, timeout=None):
            raise greska
    monkeypatch.setattr(urllib.request, "build_opener",
                        lambda *a, **k: Otvarac())
    rez = stat.http_podaci("primjer.hr")
    assert rez["status_code"] == 503
    assert rez["status_reason"] == "Service Unavailable"
    assert rez["response_time_ms"] is not None
    assert rez["detected_encoding"] == "us-ascii"
    assert rez["content_length_bytes"] == len(tijelo)


def test_mete_bez_ponovne_provjere_nedostajucih_polja():
    # ADR 0105: nedostajuća polja ne vraćaju domenu u mete po
    # starosti; checked_at je završan ishod pobiranja.
    kod = open(os.path.join(KORIJEN, "scripts", "statistika_domene.py"),
               encoding="utf-8").read()
    assert "cd.mail_security_checked_at IS NULL" in kod
    assert "interval '24 hours'" not in kod
    assert "interval '30 days'" not in kod


def test_geo_iz_zapisa():
    geo = stat.geo_iz_zapisa({
        "location": {"latitude": 45.55, "longitude": 18.68,
                     "time_zone": "Europe/Zagreb"},
        "country": {"iso_code": "HR", "names": {"en": "Croatia"}},
        "city": {"names": {"en": "Osijek"}}})
    assert geo["latitude"] == 45.55 and geo["longitude"] == 18.68
    assert geo["country_code"] == "HR" and geo["city_name"] == "Osijek"
    assert stat.geo_iz_zapisa(None) is None
    assert stat.geo_iz_zapisa({}) is None


def test_geo_tablica_jednom_po_ipu():
    kod = open(os.path.join(KORIJEN, "migracije",
                            "018_ip_geolokacija.sql"),
               encoding="utf-8").read()
    assert "ip_geolocation" in kod and "PRIMARY KEY" in kod
    skripta = open(os.path.join(KORIJEN, "scripts",
                                "statistika_domene.py"),
                   encoding="utf-8").read()
    assert "ON CONFLICT (ip_address) DO UPDATE" in skripta
    assert "IP2LOCATION-LITE-DB11" in skripta


def test_geo_ip2location_primarno_dbip_pricuva(monkeypatch):
    zapisi = {
        stat.GEO_BAZA: {"161.53.204.20": {
            "location": {"latitude": 45.551072, "longitude": 18.694223,
                         "time_zone": "Europe/Zagreb"},
            "country": {"iso_code": "HR", "names": {"en": "Croatia"}},
            "city": {"names": {"en": "Osijek"}}}},
        stat.GEO_PRICUVA: {"161.53.204.20": {
            "location": {"latitude": 45.7925, "longitude": 15.9694,
                         "time_zone": "Europe/Zagreb"},
            "country": {"iso_code": "HR", "names": {"en": "Croatia"}},
            "city": {"names": {"en": "Zagreb"}}},
            "10.0.0.1": {
            "location": {"latitude": 45.8, "longitude": 15.97,
                         "time_zone": "Europe/Zagreb"},
            "country": {"iso_code": "HR", "names": {"en": "Croatia"}},
            "city": {"names": {"en": "Zagreb"}}}}}

    class Citac:
        def __init__(self, putanja):
            self.putanja = putanja

        def get(self, ip):
            return zapisi[self.putanja].get(ip)

    monkeypatch.setattr(stat, "geo_citac",
                        lambda putanja=None: Citac(putanja or stat.GEO_BAZA))
    geo, izvor = stat._geo_lookup("161.53.204.20")
    assert geo["city_name"] == "Osijek"
    assert izvor == "IP2Location LITE DB11"
    geo, izvor = stat._geo_lookup("10.0.0.1")
    assert geo["city_name"] == "Zagreb"
    assert izvor == "DB-IP City Lite (pričuva)"


def test_geo_osvjezi_postojeci_zapis(monkeypatch):
    upiti = []

    class Rezultat:
        def fetchone(self):
            return (1,)

    class Conn:
        def execute(self, sql, parametri=()):
            upiti.append((sql, parametri))
            return Rezultat()

    monkeypatch.setattr(stat, "geo_citac", lambda putanja=None: object())
    monkeypatch.setattr(stat, "_geo_lookup", lambda ip: ({
        "latitude": 42.64807, "longitude": 18.09216,
        "country_code": "HR", "country_name": "Croatia",
        "city_name": "Dubrovnik", "time_zone": "Europe/Zagreb"},
        "IP2Location LITE DB11"))
    assert stat.upisi_geolokaciju(Conn(), "161.53.23.9", osvjezi=True)
    assert len(upiti) == 1 and "DO UPDATE" in upiti[0][0]
    assert upiti[0][1][-1] == "IP2Location LITE DB11"
    # bez osvjezi postojeci zapis se ne dira
    upiti.clear()
    assert not stat.upisi_geolokaciju(Conn(), "161.53.23.9")
    assert len(upiti) == 1 and "SELECT 1" in upiti[0][0]


def test_skraceno_varchar():
    # urllib razlog beskonačne petlje preusmjeravanja dulji je od
    # status_reason VARCHAR(100) i srušio je worker u restart petlju
    razlog = ("The HTTP server returned a redirect error that would "
              "lead to an infinite loop. The last 30x error message was:")
    assert len(razlog) > 100
    assert len(stat.skraceno(razlog, 100)) == 100
    assert stat.skraceno("OK", 100) == "OK"
    assert stat.skraceno(None, 100) is None
    assert len(stat.skraceno("Apache/" + "x" * 300, 255)) == 255


def test_obradi_domenu_skracuje_duga_polja(monkeypatch):
    upiti = []

    class Conn:
        def execute(self, sql, parametri=()):
            upiti.append((sql, parametri))
            return self

        def fetchone(self):
            return None

    monkeypatch.setattr(stat, "http_telemetrija", lambda kandidati, ua=None: {
        "host": "shop.example.hr", "realurl": "https://shop.example.hr/",
        "status_code": 302,
        "status_reason": "The HTTP server returned a redirect error "
                         "that would lead to an infinite loop. " * 3,
        "response_time_ms": 12.3, "detected_encoding": "x" * 80,
        "content_length_bytes": 0, "redirect_chain": [],
        "server_header": "S" * 300, "content_type_header": "C" * 300,
        "response_headers_jsonb": "{}", "cookies_jsonb": "[]",
        "remarks": "Status Code: 302"})
    monkeypatch.setattr(stat, "dns_podaci", lambda host: {
        "ns_records": [], "mx_records": [], "txt_records": [],
        "spf_record": None, "dmarc_record": None,
        "dnssec_enabled": False, "resolved_ips": []})
    monkeypatch.setattr(stat, "whois_podaci", lambda host: {
        "whois_server": "w" * 300, "registrar_url": "u" * 300,
        "registrant_type": "t" * 80})
    monkeypatch.setattr(stat, "upisi_geolokaciju", lambda conn, ip: False)
    meta = {"id": 2845, "crawling_id": 16, "domainname": "example.hr",
            "realurl": "https://shop.example.hr/", "is_subdomain": True,
            "user_agent": "PRAPROD"}
    assert stat.obradi_domenu(Conn(), meta) == "shop.example.hr"
    parametri = upiti[0][1]
    # status_reason (100), detected_encoding (50), server/content-type
    # (255), registrant_type (50), whois_server/registrar_url (255)
    assert len(parametri[7]) == 100
    assert len(parametri[9]) == 50
    assert len(parametri[12]) == 255 and len(parametri[13]) == 255
    assert len(parametri[19]) == 50
    assert len(parametri[20]) == 255 and len(parametri[21]) == 255


def test_run_trajan_ne_pada_na_gresku_ciklusa():
    pokusaji = []

    def obradi():
        pokusaji.append(1)
        if len(pokusaji) == 1:
            raise RuntimeError("baza nedostupna")
        return 3

    assert stat.run_trajan(limit=20, poll_s=0, max_ciklusa=2,
                           spavaj=lambda s: None, obradi=obradi) == 3
    assert len(pokusaji) == 2
