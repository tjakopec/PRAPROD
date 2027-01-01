"""Cloud sustavi (ADR 0070): šifrarnik, oznaka na domeni,
izuzimanje s karte poslužitelja i popis ispod karte."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api import podaci as api_podaci
from api import upravljanje as api
import podaci_ui as ui
import statistika_domene as stat


def test_detekcija_cloudflare_zaglavlja_i_raspon():
    # stvarni primjeri: index.hr / slobodnadalmacija.hr iza
    # Cloudflarea, geolokacija IP-a San Francisco
    kod, izvor = stat.detektiraj_cloud(
        {"CF-RAY": "abc-ZAG", "server": "cloudflare"}, "104.17.27.26")
    assert (kod, izvor) == ("cloudflare", "zaglavlje")
    # bez zaglavlja hvata službeni IP raspon
    kod, izvor = stat.detektiraj_cloud({}, "104.19.215.82")
    assert (kod, izvor) == ("cloudflare", "ip-raspon")
    kod, izvor = stat.detektiraj_cloud(None, "2606:4700::6810:1")
    assert (kod, izvor) == ("cloudflare", "ip-raspon")
    # zaglavlja kao JSON tekst iz baze
    kod, _ = stat.detektiraj_cloud('{"Server": "cloudflare"}', None)
    assert kod == "cloudflare"


def test_detekcija_ostalih_sustava_zaglavlja():
    slucajevi = [
        ({"x-amz-cf-id": "x"}, "cloudfront"),
        ({"x-served-by": "cache-zag123"}, "fastly"),
        ({"Server": "AkamaiGHost"}, "akamai"),
        ({"x-azure-ref": "x"}, "azure_front_door"),
        ({"x-iinfo": "x"}, "imperva"),
        ({"x-sucuri-id": "x"}, "sucuri"),
        ({"cdn-pullzone": "x"}, "bunnycdn"),
        ({"X-ac": "1.dca _dca", "Server": "nginx"}, "wordpress"),
    ]
    for zaglavlja, ocekivano in slucajevi:
        assert stat.cloud_iz_zaglavlja(zaglavlja) == ocekivano
    # optilab.unidu.hr: Automattic raspon
    assert stat.cloud_iz_ipa("192.0.78.24") == "wordpress"


def test_carnet_ip_nije_cloud():
    # ffos Osijek / unidu Dubrovnik ostaju na karti
    assert stat.detektiraj_cloud(
        {"Server": "Apache"}, "161.53.204.20") == (None, None)
    assert stat.detektiraj_cloud({}, "161.53.23.9") == (None, None)
    assert stat.cloud_iz_ipa("ne-ip") is None
    assert stat.cloud_iz_zaglavlja(None) is None


def test_migracija_sifrarnik_i_oznake():
    kod = open(os.path.join(KORIJEN, "migracije",
                            "020_cloud_sustavi.sql"),
               encoding="utf-8").read()
    assert "CREATE TABLE IF NOT EXISTS cloud_system" in kod
    for sustav in ("cloudflare", "fastly", "cloudfront", "akamai",
                   "azure_front_door", "imperva", "sucuri",
                   "bunnycdn", "wordpress"):
        assert f"'{sustav}'" in kod
    assert "ON CONFLICT (code) DO NOTHING" in kod
    assert kod.count("cloud_system_id") >= 3
    assert "cloud_detection_source" in kod
    assert "cloud_checked_at" in kod
    assert "REFERENCES cloud_system (id)" in kod


def test_lokacije_izuzimaju_cloud_sql():
    upiti = []

    class _Cur:
        description = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri=()):
            upiti.append(sql)

        def fetchall(self):
            return []

    class _Conn:
        def cursor(self):
            return _Cur()

    api_podaci.lokacije_pobiranja(_Conn(), [16])
    assert "cd.cloud_system_id IS NULL" in upiti[0]
    assert "geo.cloud_system_id IS NULL" in upiti[0]
    upiti.clear()
    api_podaci.cloud_domene_pobiranja(_Conn(), [16])
    assert "JOIN cloud_system cs" in upiti[0]
    assert "COALESCE(cd.cloud_system_id, geo.cloud_system_id)" \
        in upiti[0]
    assert "cd.alias_of_id IS NULL" in upiti[0]


def test_karta_cloud_popis_ispod_karte_hr_en():
    lokacije = [{"latitude": "45.55107", "longitude": "18.69422",
                 "city_name": "Osijek", "country_code": "HR",
                 "country_name": "Croatia", "posluzitelja": 4,
                 "domena": 20, "domene_popis": ["ffos.hr"]}]
    cloud = [{"cloud_code": "cloudflare",
              "cloud_name_hr": "Cloudflare",
              "cloud_name_en": "Cloudflare", "domena": 2,
              "domene_popis": ["index.hr", "slobodnadalmacija.hr"]}]
    pobiranje = {"id": 16, "name": "Sva HR sveučilišta"}
    hr = ui.prikazi_kartu("hr", pobiranje, lokacije, cloud)
    assert "Osijek, HR · 20" in hr
    assert "San Francisco" not in hr
    assert "Preko cloud sustava (nije na karti)" in hr
    assert "Cloudflare" in hr and "index.hr" in hr
    assert "slobodnadalmacija.hr" in hr
    en = ui.prikazi_kartu("en", pobiranje, lokacije, cloud)
    assert "Via a cloud system (not on the map)" in en
    # samo cloud, bez lokacija: popis se i dalje vidi
    hr = ui.prikazi_kartu("hr", pobiranje, [], cloud)
    assert "Još nema geolokacija" in hr and "index.hr" in hr


def test_statistika_domene_cloud_bez_grada_hr_en():
    domena = {"id": 7, "crawling_id": 16, "pobiranje": "Test",
              "domainname": "index.hr", "host": "index.hr",
              "realurl": "https://index.hr/", "status": "done",
              "stranice": 1, "dokumenti": 0, "resursi": 10,
              "status_code": 200, "server_header": "cloudflare",
              "geo_ip": "104.17.27.26", "geo_latitude": "37.77490",
              "geo_longitude": "-122.41940",
              "geo_city_name": "San Francisco",
              "geo_country_name": "United States",
              "geo_country_code": "US",
              "cloud_code": "cloudflare",
              "cloud_name_hr": "Cloudflare",
              "cloud_name_en": "Cloudflare",
              "cloud_detection_source": "zaglavlje",
              "cloud_checked_at": "2026-12-31 16:30"}
    hr = ui.prikazi_domenu({}, "hr", domena, _rez(), _rez())
    assert "Cloud sustav" in hr and "Cloudflare" in hr
    assert "HTTP zaglavlja odgovora" in hr
    assert "ne može se pouzdano znati" in hr
    assert "San Francisco" not in hr
    en = ui.prikazi_domenu({}, "en", domena, _rez(), _rez())
    assert "Cloud system" in en
    assert "cannot be known" in en
    assert "San Francisco" not in en


def _rez():
    return {"items": [], "total": 0, "page": 1, "per_page": 10,
            "pages": 1}


def test_upsert_cloud_sustava_sql_i_log():
    upiti = []

    class _Cur:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri=()):
            upiti.append((sql, parametri))

        def fetchone(self):
            return (5,)

    class _Conn:
        def cursor(self):
            return _Cur()

        def commit(self):
            pass

    rez = api.upsert_cloud_system(
        _Conn(), "cloudflare", "Cloudflare", "Cloudflare",
        "opis hr", "desc en", sort_order=10, actor="tjakopec")
    assert rez == {"id": 5, "code": "cloudflare"}
    assert "INSERT INTO cloud_system" in upiti[0][0]
    assert "ON CONFLICT (code) DO UPDATE" in upiti[0][0]
    assert any("upravljanje_log" in sql for sql, _ in upiti)


def test_sifrarnici_ekran_i_akcija_cloud():
    kod = open(os.path.join(KORIJEN, "tvrdnje", "upravljanje_ui.py"),
               encoding="utf-8").read()
    assert "list_cloud_systems" in kod
    assert 'action="/upravljanje/cloud-sustav"' in kod
    assert 'akcija == "cloud-sustav"' in kod
    assert "upsert_cloud_system" in kod


def test_nedostupne_lokacije_panel_zatvoren_prije_domena_hr_en():
    pobiranje = {"id": 17, "name": "Top 100", "status": "active",
                 "levels_crawling": 1, "startdate": "2026-12-31",
                 "enddate": None}
    rez = {"items": [], "total": 0, "page": 1, "pages": 1}
    nedostupne = [
        {"host": "index.hr", "ip_address": "104.17.27.26",
         "cloud_code": "cloudflare", "cloud_name_hr": "Cloudflare",
         "cloud_name_en": "Cloudflare"},
        {"host": "slobodnadalmacija.hr",
         "ip_address": "104.19.215.82",
         "cloud_code": "cloudflare", "cloud_name_hr": "Cloudflare",
         "cloud_name_en": "Cloudflare"}]
    hr = ui.prikazi_domene({}, "hr", pobiranje, rez, nedostupne)
    assert "Nedostupne lokacije (2)" in hr
    assert "index.hr" in hr and "104.17.27.26" in hr
    assert "slobodnadalmacija.hr" in hr and "Cloudflare" in hr
    # panel zatvoren na pocetku i prije naslova Domena
    panel = hr.index("Nedostupne lokacije")
    assert "<details" in hr[:panel]
    assert "open" not in hr[hr.rindex("<details", 0, panel):panel]
    assert panel < hr.index("<h2>Domene</h2>")
    en = ui.prikazi_domene({}, "en", pobiranje, rez, nedostupne)
    assert "Unavailable locations (2)" in en
    assert "IP address" in en and "Cloud system" in en
    # bez cloud domena panel ostaje, s porukom i nulom
    hr = ui.prikazi_domene({}, "hr", pobiranje, rez, [])
    assert "Nedostupne lokacije (0)" in hr
    assert "nema domena na cloud sustavu" in hr


def test_nedostupne_lokacije_sql():
    upiti = []

    class _Cur:
        description = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri=()):
            upiti.append((sql, parametri))

        def fetchall(self):
            return []

    class _Conn:
        def cursor(self):
            return _Cur()

    api_podaci.nedostupne_lokacije_pobiranja(_Conn(), 17)
    sql, parametri = upiti[0]
    assert "JOIN cloud_system cs" in sql
    assert "COALESCE(cd.cloud_system_id, geo.cloud_system_id)" in sql
    assert "cd.alias_of_id IS NULL" in sql
    assert "host(COALESCE(cd.ipv4_address" in sql
    assert parametri == (17,)
