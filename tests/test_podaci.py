import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

from api import podaci as api
import podaci_ui as ui


def _rez(items, total=None, page=1):
    total = len(items) if total is None else total
    return {"items": items, "total": total, "page": page,
            "per_page": 10, "pages": max(1, -(-total // 10))}


def test_host_i_poddomena():
    assert api.host_iz_url("https://www.naklada.ffos.hr/x") == "naklada.ffos.hr"
    assert api.prikazni_host("ffos.hr", "https://naklada.ffos.hr/", True) \
        == "naklada.ffos.hr"
    assert api.prikazni_host("ffos.hr", "https://www.ffos.unios.hr/", False) \
        == "ffos.hr"
    assert api.je_poddomena("naklada.ffos.hr", "ffos.hr")
    assert not api.je_poddomena("ffos.hr", "ffos.hr")
    assert not api.je_poddomena("lazni-ffos.hr", "ffos.hr")


def test_klik_samo_hr_poddomena_koju_pobiremo():
    assert api.klikabilna_poddomena("naklada.ffos.hr", 12)
    assert not api.klikabilna_poddomena("sub.example.com", 12)
    assert not api.klikabilna_poddomena("naklada.ffos.hr", None)


def test_stranicenje_10():
    assert api.PO_STRANICI == 10
    assert api._stranica(0) == (1, 10)
    assert api._rezultat([], 25, 1, 10)["pages"] == 3


def test_pobiranja_hr_en_i_statistika():
    rez = _rez([{"id": 4, "name": "Uzorak 2026", "description": "opis",
                 "status": "active", "levels_crawling": 2,
                 "startdate": "2026-12-30 05:49", "enddate": None,
                 "domene": 2230, "poddomene": 2130, "stranice": 25244,
                 "dokumenti": 23679, "resursi": 1118451,
                 "gotove": 662, "u_redu": 1505, "pale": 89}], total=25)
    hr = ui.prikazi_pobiranja({}, "hr", rez)
    assert "Podaci u bazi" in hr and "Uzorak 2026" in hr
    assert "/podaci/pobiranje/4" in hr and "2.230" in hr
    assert "Traje:" in hr and "u tijeku" not in hr and "Sljedeća" in hr
    en = ui.prikazi_pobiranja({}, "en", rez)
    assert "Data in the database" in en and "2,230" in en
    assert "Running for:" in en and "in progress" not in en


def test_domene_s_nulama():
    pobiranje = {"id": 4, "name": "Uzorak 2026", "status": "active",
                 "levels_crawling": 2, "startdate": "2026-12-30",
                 "enddate": None}
    rez = _rez([{"id": 9, "host": "prazna.hr", "realurl": "https://prazna.hr/",
                 "status": "queued", "source": "poddomena", "stranice": 0,
                 "poddomene": 0, "dokumenti": 0, "resursi": 0}])
    html = ui.prikazi_domene({}, "hr", pobiranje, rez)
    assert "prazna.hr" in html and "/podaci/domena/9" in html
    assert html.count(">0<") >= 4


def test_domena_paneli_i_klik_poddomene():
    domena = {"id": 3, "crawling_id": 3, "pobiranje": "Pilot ffos.hr razina 2",
              "host": "ffos.hr", "realurl": "https://www.ffos.unios.hr/",
              "status": "done", "stranice": 150, "dokumenti": 10,
              "resursi": 100}
    stranice = _rez([{"id": 1, "url": "https://ffos.hr/", "title": "Naslovna",
                      "level": 1, "status_code": 200, "dokumenti": 2,
                      "lh_performance": 51, "lh_accessibility": 92,
                      "lh_best_practices": 96, "lh_seo": 100,
                      "w3c_valjano": False, "w3c_greske": 12,
                      "w3c_upozorenja": 3}])
    poddomene = _rez([
        {"host": "naklada.ffos.hr", "crawling_domain_id": 4,
         "status": "done", "nalaza": 295, "klikabilna": True},
        {"host": "sub.example.com", "crawling_domain_id": None,
         "status": None, "nalaza": 1, "klikabilna": False}])
    html = ui.prikazi_domenu({}, "hr", domena, stranice, poddomene)
    assert html.count("<details") == 6  # statistika (+ portovi + preglednik + mrezna) + stranice + poddomene
    assert "/podaci/stranica/1" in html and "51 / 92 / 96 / 100" in html
    assert "nije valjano" in html
    assert "/podaci/domena/4" in html and "naklada.ffos.hr" in html
    assert "sub.example.com" in html and "ne pobire se" in html
    assert 'href="/podaci/domena/None"' not in html


def test_stranica_snimka_lijevo_detalji_desno():
    stranica = {"id": 763, "crawling_id": 7, "pobiranje": "Dnevni puls",
                "crawling_domain_id": 700, "host": "24sata.hr",
                "url": "https://24sata.hr/", "title": "24sata",
                "level": 1, "status_code": 200, "html_bytes": 123456,
                "lang": "hr", "dokumenti": 0, "resursi": 50,
                "timestamp": "2026-12-30 05:52",
                "tehnologije": [{"technology_name": "WordPress",
                                 "category_name": "CMS", "version": "6.8"}],
                "w3c": {"html_valid": False, "html_errors": 5,
                        "html_warnings": 2, "css_errors": 1,
                        "css_warnings": 0},
                "lighthouse": {"performance": 51, "accessibility": 92,
                               "best_practices": 96, "seo": 100,
                               "lcp_ms": 2500},
                "snimka": {"id": 42, "status": "ok", "ts": "2026-12-30"}}
    html = ui.prikazi_stranicu({}, "hr", stranica, _rez([]))
    assert "/snimka/42" in html
    assert '<a href="https://24sata.hr/" target="_blank" rel="noopener noreferrer">' in html
    assert html.index("Snimka stranice") < html.index("Detalji stranice")
    for tekst in ("24sata", "200", "120,6 kB", "WordPress", "W3C",
                  "Performance 51"):
        assert tekst in html, tekst


def test_stranica_bez_snimke_poruka():
    stranica = {"id": 1, "crawling_id": 4, "pobiranje": "Uzorak 2026",
                "crawling_domain_id": 9, "host": "prazna.hr",
                "url": "https://prazna.hr/x", "title": None, "level": 2,
                "status_code": 404, "html_bytes": None, "lang": None,
                "dokumenti": 0, "resursi": 0, "timestamp": None,
                "tehnologije": [], "w3c": None, "lighthouse": None,
                "snimka": None}
    hr = ui.prikazi_stranicu({}, "hr", stranica, _rez([]))
    assert "Nema snimke ove stranice." in hr
    en = ui.prikazi_stranicu({}, "en", stranica, _rez([]))
    assert "There is no screenshot of this page." in en


def test_stranica_panel_poveznice_razina_roditelj_grupe_duplikati():
    stranica = {"id": 5, "crawling_id": 4, "pobiranje": "Uzorak 2026",
                "crawling_domain_id": 9, "host": "ffos.hr",
                "url": "https://www.ffos.hr/o-nama", "title": "O nama",
                "level": 2, "status_code": 200, "html_bytes": 123,
                "lang": "hr", "dokumenti": 0, "resursi": 0,
                "timestamp": None, "tehnologije": [], "w3c": None,
                "lighthouse": None, "snimka": None,
                "roditelj": {"id": 1, "url": "https://www.ffos.hr/",
                             "title": "FFOS", "level": 1},
                "poveznice": [
                    {"url": "https://www.ffos.hr/kontakt",
                     "host": "www.ffos.hr", "link_text": "Kontakt",
                     "occurrences": 3},
                    {"url": "https://unios.hr/",
                     "host": "unios.hr", "link_text": None,
                     "occurrences": 1},
                    {"url": "https://example.com/a",
                     "host": "example.com", "link_text": None,
                     "occurrences": 1},
                    {"url": "https://www.wikipedia.org/",
                     "host": "www.wikipedia.org", "link_text": None,
                     "occurrences": 2},
                    {"url": "https://example.com/b",
                     "host": "example.com", "link_text": None,
                     "occurrences": 1}]}
    hr, ostale = ui.grupiraj_poveznice(stranica["poveznice"])
    assert len(hr) == 2
    assert {k: len(v) for k, v in ostale.items()} == {"com": 2, "org": 1}
    html = ui.prikazi_stranicu({}, "hr", stranica, _rez([]))
    assert "Poveznice (5)" in html
    assert "<strong>Razina:</strong> 2" in html
    assert "Došlo se s poveznice" in html
    assert 'href="https://www.ffos.hr/"' in html
    assert ".hr domena (2)" in html
    assert "Ostale poveznice (3)" in html
    assert ".com (2)" in html and ".org (1)" in html
    # duplikati jednom, uz broj pojavljivanja; klikabilni URL-ovi
    assert html.count("https://www.ffos.hr/kontakt") == 2  # href + tekst
    assert "3× pojavljivanja" in html and "2× pojavljivanja" in html
    assert 'href="https://example.com/a" target="_blank"' in html
    en = ui.prikazi_stranicu({}, "en", stranica, _rez([]))
    assert "Links (5)" in en and "Reached from link" in en
    assert ".hr domain (2)" in en and "Other links (3)" in en
    # razina 1: nema roditelja ni poruke odakle se došlo
    stranica["level"] = 1
    stranica["roditelj"] = None
    html1 = ui.prikazi_stranicu({}, "hr", stranica, _rez([]))
    assert "Došlo se s poveznice" not in html1


def test_stranica_snimka_iz_screenshot_path_ispod_slike():
    stranica = {"id": 763, "timestamp": "2026-12-31 07:50",
                "screenshot_path": "2026-12-31/stranica-763.jpg"}
    snimka = api.snimka_za_stranicu(stranica, None)
    assert snimka["status"] == "ok"
    assert snimka["url"] == "/snimka-stranice/763"
    # zapis snimke ima prednost kad ima datoteku
    zapis = {"id": 42, "status": "ok", "datoteka": "2026-12-31/a.jpg"}
    assert api.snimka_za_stranicu(stranica, zapis)["url"] == "/snimka/42"

    stranica.update({"crawling_id": 7, "pobiranje": "Test",
                     "crawling_domain_id": 700, "host": "ffos.hr",
                     "url": "https://www.ffos.hr/", "title": "FFOS",
                     "level": 1, "status_code": 200, "html_bytes": 123,
                     "lang": "hr", "dokumenti": 0, "resursi": 0,
                     "tehnologije": [], "w3c": None, "lighthouse": None,
                     "snimka": {**snimka, "sirina": 1280, "visina": 800,
                                "velicina": 224256}})
    html = ui.prikazi_stranicu({}, "hr", stranica, _rez([]))
    assert 'src="/snimka-stranice/763"' in html
    assert html.index('src="/snimka-stranice/763"') < \
        html.index("2026-12-31 07:50 · 1280×800 · 219,0 kB")


def test_navigacija_ispod_nadzorne():
    app = open(os.path.join(KORIJEN, "tvrdnje/app.py"), encoding="utf-8").read()
    assert app.index('"/podaci"') > app.index('nav_nadzorna')
    assert app.index('nav_podaci') < app.index('nav_tvrdnje')
    assert '"/podaci/pobiranje/"' not in app  # rute su u podaci_ui


def test_akcije_pobiranja_hr_en():
    aktivno = {"id": 4, "status": "active"}
    hr = ui.akcije_pobiranja(aktivno, "hr", "/podaci")
    assert "Pauziraj" in hr and "Završi" in hr and "Pokreni" not in hr
    pauzirano = {"id": 4, "status": "paused"}
    hr = ui.akcije_pobiranja(pauzirano, "hr", "/podaci/pobiranje/4")
    assert "Nastavi" in hr and "Pauziraj" not in hr
    assert 'value="/podaci/pobiranje/4"' in hr
    en = ui.akcije_pobiranja(pauzirano, "en", "/podaci")
    assert "Resume" in en
    assert "Novo pobiranje" in ui.ekran_novo_pobiranje("hr")
    assert "New crawling" in ui.ekran_novo_pobiranje("en")


def test_pobiranja_paneli_umjesto_tablice():
    rez = _rez([
        {"id": 4, "name": "Uzorak 2026", "description": "opis",
         "status": "active", "levels_crawling": 2,
         "startdate": "2026-12-30 05:49", "enddate": None,
         "job_crawl": True, "job_embedding": False,
         "domene": 2230, "poddomene": 2130, "stranice": 25244,
         "dokumenti": 23679, "resursi": 1118451,
         "disk_bajtova": 1610612736,
         "gotove": 662, "u_redu": 1505, "u_tijeku": 10, "pale": 89},
        {"id": 3, "name": "Pilot", "description": None,
         "status": "paused", "levels_crawling": 2,
         "startdate": "2026-12-29", "enddate": None,
         "domene": 28, "poddomene": 23, "stranice": 373,
         "dokumenti": 10, "resursi": 100,
         "gotove": 25, "u_redu": 1, "u_tijeku": 0, "pale": 2}])
    hr = ui.prikazi_pobiranja({}, "hr", rez)
    assert hr.count('class="panel panel-pobiranje"') == 2
    assert "<table" not in hr
    assert "s-pobiranje-active" in hr and "s-pobiranje-paused" in hr
    assert 'class="napredak"' in hr and "29%" in hr
    assert "Pauziraj" in hr and "Nastavi" in hr
    paneli = hr
    assert "Pobiranje domena" in paneli and "Embedding chunkova" not in paneli
    # zauzeće diska na panelu (ADR 0036), formatirano hr/en
    assert "Zauzeće diska" in paneli and "1,5 GB" in paneli
    assert "0 B" in paneli  # pobiranje bez podatka o disku
    en = ui.prikazi_pobiranja({}, "en", rez)
    assert "Domain crawling" in en and "Pause" in en and "Resume" in en
    assert "Disk usage" in en and "1.5 GB" in en
    prazno = ui.prikazi_pobiranja({}, "hr", _rez([]))
    assert "panel-pobiranje" not in prazno


def test_trajanje_format():
    # kraće od dana: samo sati i minute (primjer vlasnika)
    assert ui.trajanje("2026-12-31 07:24", "2026-12-31 09:05") == "1:41"
    assert ui.trajanje("2026-12-31 07:24:30", "2026-12-31 07:24:50") == "0:00"
    assert ui.trajanje("2026-12-31 00:00", "2026-12-31 23:59") == "23:59"
    # dan i više: dani pa sati:minute
    assert ui.trajanje("2026-12-29 07:24", "2026-12-31 20:09") == "2d 12:45"
    assert ui.trajanje("2026-12-30 07:24", "2026-12-31 07:24") == "1d 0:00"
    # bez kraja / neispravno: ukupno nije poznato
    assert ui.trajanje("2026-12-31 07:24", None) == ""
    assert ui.trajanje(None, "2026-12-31 09:05") == ""
    assert ui.trajanje("2026-12-31 09:05", "2026-12-31 07:24") == ""
    assert ui.trajanje("nije datum", "2026-12-31 09:05") == ""


def test_panel_pobiranja_trajanje_hr_en():
    rez = _rez([{"id": 5, "name": "FFOS test #1", "description": None,
                 "status": "done", "levels_crawling": 2,
                 "startdate": "2026-12-31 07:24",
                 "enddate": "2026-12-31 09:05",
                 "domene": 1, "poddomene": 10, "stranice": 362,
                 "dokumenti": 5, "resursi": 100, "disk_bajtova": 0,
                 "gotove": 11, "u_redu": 0, "u_tijeku": 0, "pale": 0}])
    hr = ui.prikazi_pobiranja({}, "hr", rez)
    assert "Početak: 2026-12-31 07:24" in hr
    assert "Kraj: 2026-12-31 09:05" in hr
    assert "Trajanje: 1:41" in hr
    en = ui.prikazi_pobiranja({}, "en", rez)
    assert "Duration: 1:41" in en
    # u tijeku: umjesto "u tijeku" koliko dugo do sada radi (ADR 0054)
    rez["items"][0]["enddate"] = None
    rez["items"][0]["status"] = "active"
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 08:01")
    assert "Traje: 0:37" in hr and "u tijeku" not in hr
    assert "Kraj:" not in hr and "Trajanje:" not in hr
    en = ui.prikazi_pobiranja({}, "en", rez, sada="2027-01-02 20:09")
    assert "Running for: 2d 12:45" in en and "in progress" not in en
    # pauzirano/nacrt bez kraja: i dalje "u tijeku"
    rez["items"][0]["status"] = "paused"
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 08:01")
    assert "Kraj: u tijeku" in hr and "Traje:" not in hr


def test_domene_i_poddomene_broje_se_odvojeno():
    # ADR 0055: "Domene" samo početne domene, "Poddomene" ukupno
    # poddomene bez domena (1 domena + 25 poddomena = 1 i 25, ne 26 i 25).
    upiti = []

    class _Cur:
        description = []

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, parametri=()):
            upiti.append(sql)

        def fetchone(self):
            return (0,)

        def fetchall(self):
            return []

    class _Conn:
        def cursor(self):
            return _Cur()

    api.list_crawlings(_Conn())
    sql = " ".join(upiti)
    assert "FILTER (WHERE NOT cd.is_subdomain AND cd.alias_of_id IS NULL) AS domene" in sql
    assert "FILTER (WHERE cd.is_subdomain AND cd.alias_of_id IS NULL) AS poddomene" in sql


def test_karta_posluzitelja_siroki_zaslon_hr_en():
    # ADR 0061/0062: panel ima poveznicu na kartu u novom programu
    # (nova kartica, siroki zaslon); karta je Leaflet iz lokalnih
    # asseta, oznake gradova, boje prema broju.
    lokacije = [
        {"latitude": "45.79240", "longitude": "15.96940",
         "city_name": "Zagreb", "country_code": "HR",
         "country_name": "Croatia", "posluzitelja": 12, "domena": 30,
         "domene_popis": ["ffos.hr", "naklada.ffos.hr", "sokrat.ffos.hr",
                          "unidu.hr", "www.unizg.hr"]},
        {"latitude": "45.32710", "longitude": "14.44220",
         "city_name": "Rijeka", "country_code": "HR",
         "country_name": "Croatia", "posluzitelja": 2, "domena": 3,
         "domene_popis": ["uniri.hr", "medri.uniri.hr"]}]
    rez = _rez([{"id": 16, "name": "Sva HR sveučilišta", "description": None,
                 "status": "active", "levels_crawling": 2,
                 "startdate": "2026-12-31 09:21", "enddate": None,
                 "domene": 9, "poddomene": 40, "stranice": 500,
                 "dokumenti": 10, "resursi": 100, "disk_bajtova": 0,
                 "gotove": 9, "u_redu": 40, "u_tijeku": 0, "pale": 0,
                 "lokacije": lokacije}])
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 10:21")
    # poveznica ispod statistike, otvara novu karticu; karte u panelu nema
    assert 'href="/podaci/pobiranje/16/karta" target="_blank"' in hr
    assert ">Karta poslužitelja</a>" in hr
    assert "otvori na širokom zaslonu" not in hr
    assert hr.index("panel-statistika") < hr.index("karta-panel")
    assert "<svg" not in hr
    en = ui.prikazi_pobiranja({}, "en", rez, sada="2026-12-31 10:21")
    assert ">Server map</a>" in en
    assert "open on a wide screen" not in en
    # siroki zaslon: Leaflet karta iz lokalnih asseta s oznakama
    pobiranje = {"id": 16, "name": "Sva HR sveučilišta"}
    hr = ui.prikazi_kartu("hr", pobiranje, lokacije)
    assert "Karta poslužitelja — Sva HR sveučilišta" in hr
    assert 'id="karta-leaflet" class="karta karta-siroka"' in hr
    assert 'href="/static/leaflet-1.9.4/leaflet.css"' in hr
    assert 'src="/static/leaflet-1.9.4/leaflet.js"' in hr
    assert 'src="/static/karta-posluzitelja.js?v=' in hr
    assert "unpkg" not in hr and "cdn" not in hr
    # ADR 0108: oznaka uz krug je naziv lokacije s brojem domena
    assert "Zagreb, HR · 30" in hr and "Rijeka, HR · 3" in hr
    assert "12 poslužitelja" in hr and "manje" in hr and "više" in hr
    # najvise posluzitelja = najtamnija boja, manje = svjetlija
    assert "#8f161c" in hr and "#e88a8d" in hr
    # ADR 0066: klik na krug -> domene lokacije; vise od tri ima
    # "Vidi sve" i modalni panel s nazivom lokacije u zaglavlju
    assert '"naziv": "Zagreb, Croatia"' in hr
    assert '"domene": ["ffos.hr", "naklada.ffos.hr"' in hr
    assert '"vidi_sve": "Vidi sve"' in hr
    assert 'id="karta-modal"' in hr and 'role="dialog"' in hr
    assert 'id="karta-modal-naziv"' in hr
    assert 'id="karta-modal-popis"' in hr
    assert 'aria-label="Zatvori"' in hr
    js = open("tvrdnje/static/karta-posluzitelja.js",
              encoding="utf-8").read()
    assert "domene.slice(0, 3)" in js and "domene.length > 3" in js
    assert "otvoriModal" in js and "el.naziv.textContent" in js
    # ADR 0068: modalni HTML mora biti prije skripte karte (skripta
    # se izvrsava odmah), a JS modal trazi lijeno pri kliku; inace
    # klik na "Vidi sve" ne radi nista
    assert hr.index('id="karta-modal"') < \
        hr.index("/static/karta-posluzitelja.js")
    assert "function modalElementi()" in js
    assert js.count('getElementById("karta-modal")') >= 2
    en = ui.prikazi_kartu("en", pobiranje, lokacije)
    assert "Server map" in en and "12 servers" in en
    assert '"vidi_sve": "See all"' in en
    assert 'aria-label="Close"' in en
    # bez lokacija: poruka na zaslonu
    hr = ui.prikazi_kartu("hr", pobiranje, [])
    assert "Još nema geolokacija" in hr


def test_karta_naziv_lokacije_checkbox_pocetno_iskljucen():
    # ADR 0108: na vrhu karte checkbox "Naziv lokacije", pocetno
    # iskljucen (nazivi s brojem domena se ne vide); ukljucivanjem
    # se prikazuju, krugovi se vide cijelo vrijeme.
    lokacije = [
        {"latitude": "45.79240", "longitude": "15.96940",
         "city_name": "Zagreb", "country_code": "HR",
         "country_name": "Croatia", "posluzitelja": 12, "domena": 30,
         "domene_popis": ["ffos.hr"]}]
    pobiranje = {"id": 16, "name": "Sva HR sveučilišta"}
    for lang, oznaka in (("hr", "Naziv lokacije"),
                         ("en", "Location name")):
        html = ui.prikazi_kartu(lang, pobiranje, lokacije)
        assert '<input type="checkbox" id="karta-naziv-lokacije">' \
            in html
        assert "checked" not in html.split(
            'id="karta-naziv-lokacije"')[1].split(">")[0]
        assert oznaka in html
        # checkbox je na vrhu, prije karte
        assert html.index('id="karta-naziv-lokacije"') < \
            html.index('id="karta-leaflet"')
        # oznaka lokacije nosi naziv i broj domena
        assert "Zagreb, HR · 30" in html
    js = open("tvrdnje/static/karta-posluzitelja.js",
              encoding="utf-8").read()
    assert 'getElementById("karta-naziv-lokacije")' in js
    assert "openTooltip" in js and "closeTooltip" in js
    assert "primijeniNazive" in js
    css = open("tvrdnje/static/praprod.css", encoding="utf-8").read()
    assert ".karta-opcije label" in css


def test_karta_filtar_po_dijelu_naziva_domene():
    # ADR 0112: trazilica na vrhu karte; upis dijela naziva domene
    # i klik "Filtriraj" ostavlja samo lokacije s domenom koja
    # sadrzi uneseni dio naziva; prazan upis vraca sve.
    lokacije = [
        {"latitude": "45.79240", "longitude": "15.96940",
         "city_name": "Zagreb", "country_code": "HR",
         "country_name": "Croatia", "posluzitelja": 12, "domena": 2,
         "domene_popis": ["ffos.hr", "naklada.ffos.hr"]},
        {"latitude": "45.32710", "longitude": "14.44220",
         "city_name": "Rijeka", "country_code": "HR",
         "country_name": "Croatia", "posluzitelja": 2, "domena": 1,
         "domene_popis": ["uniri.hr"]}]
    pobiranje = {"id": 16, "name": "Sva HR sveučilišta"}
    for lang, oznaka, gumb, nema in (
            ("hr", "Dio naziva domene", "Filtriraj",
             "Nema lokacija s domenom"),
            ("en", "Part of domain name", "Filter",
             "No locations with a domain")):
        html = ui.prikazi_kartu(lang, pobiranje, lokacije)
        assert 'id="karta-filtar-domene"' in html
        assert 'id="karta-filtriraj"' in html
        assert oznaka in html and gumb in html and nema in html
        # trazilica je na vrhu, prije karte
        assert html.index('id="karta-filtar-domene"') < \
            html.index('id="karta-leaflet"')
        # redovi popisa vezani su indeksom uz tocke karte
        assert 'data-karta-indeks="0"' in html
        assert 'data-karta-indeks="1"' in html
        assert '"mjesto": "Zagreb, HR"' in html
    js = open("tvrdnje/static/karta-posluzitelja.js",
              encoding="utf-8").read()
    assert 'getElementById("karta-filtar-domene")' in js
    assert 'getElementById("karta-filtriraj")' in js
    assert "primijeniFiltar" in js
    assert "toLowerCase().indexOf(upit)" in js
    assert "karta.removeLayer" in js and "red.hidden" in js
    css = open("tvrdnje/static/praprod.css", encoding="utf-8").read()
    assert ".karta-filtar input[type=search]" in css


def test_panel_pobiranja_vrste_poslova_skrivene_i_statistika_puna_sirina():
    # ADR 0083: vrste poslova u hide/show panelu inicijalno
    # skrivene (details bez open); paneli statistike (Domene,
    # Poddomene, Stranice, ...) jedan ispod drugoga, svaki
    # sirine 100% roditelja.
    rez = _rez([{"id": 16, "name": "Sva HR sveučilišta",
                 "description": None, "status": "active",
                 "levels_crawling": 2,
                 "startdate": "2026-12-31 09:21", "enddate": None,
                 "job_crawl": True, "job_embedding": True,
                 "domene": 9, "poddomene": 449, "stranice": 9068,
                 "dokumenti": 10, "resursi": 100, "disk_bajtova": 0,
                 "gotove": 9, "u_redu": 40, "u_tijeku": 6, "pale": 0}])
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 10:21")
    assert '<details class="vrste-poslova-panel">' in hr
    assert '<details class="vrste-poslova-panel" open' not in hr
    assert "<summary>Vrste poslova</summary>" in hr
    assert hr.index("vrste-poslova-panel") < hr.index("panel-statistika")
    en = ui.prikazi_pobiranja({}, "en", rez, sada="2026-12-31 10:21")
    assert "<summary>Job types</summary>" in en
    css = open(os.path.join(KORIJEN, "tvrdnje", "static",
                            "praprod.css"), encoding="utf-8").read()
    assert ".paneli-pobiranja{display:grid;grid-template-columns:1fr;" in css
    assert ".panel-statistika{display:grid;grid-template-columns:1fr;" in css
    assert ".panel-statistika .stat{" in css and "width:100%" in css
    assert ".raspored-stupac>.panel{width:100%}" in css


def test_panel_statistika_hide_show_i_raspored_visine():
    # ADR 0084/0085: sva statistika u jednom hide/show panelu
    # "Statistika" zatvorenom kao vrste poslova; opis desno od
    # naslova, bez teksta Pobiranja; napredak desno od poveznice
    # Karta poslužitelja.
    rez = _rez([{"id": 16, "name": "Sva HR sveučilišta",
                 "description": None, "status": "active",
                 "levels_crawling": 2,
                 "startdate": "2026-12-31 09:21", "enddate": None,
                 "job_crawl": True,
                 "domene": 9, "poddomene": 449, "stranice": 9068,
                 "dokumenti": 10, "resursi": 100, "disk_bajtova": 0,
                 "gotove": 319, "u_redu": 15, "u_tijeku": 0,
                 "pale": 7}])
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 10:21")
    assert hr.count('<details class="statistika-panel">') == 1
    assert '<details class="statistika-panel" open' not in hr
    assert '<details class="stat">' not in hr
    assert "<summary>Statistika</summary>" in hr
    assert hr.count('<div class="stat">') == 8  # + Niti (ADR 0097)
    for naziv in ("Domene", "Poddomene", "Stranice", "Dokumenti",
                  "Resursi", "Razine", "Niti", "Zauzeće diska"):
        assert f'<span class="stat-naziv">{naziv}</span>' in hr
    assert '<div class="naslov-red"><h1>Podaci u bazi</h1>' in hr
    assert hr.index("Podaci u bazi") < hr.index(
        "Pregled pobranih podataka")
    assert "<h2>Pobiranja</h2>" not in hr
    assert hr.index("karta-napredak-red") < hr.index("karta-panel") \
        < hr.index('class="napredak"') < hr.index("319 gotove")
    en = ui.prikazi_pobiranja({}, "en", rez, sada="2026-12-31 10:21")
    assert en.count('<details class="statistika-panel">') == 1
    assert "<summary>Statistics</summary>" in en
    assert '<span class="stat-naziv">Domains</span>' in en
    assert "<h2>Crawlings</h2>" not in en
    css = open(os.path.join(KORIJEN, "tvrdnje", "static",
                            "praprod.css"), encoding="utf-8").read()
    assert ".naslov-red{display:flex" in css
    assert ".karta-napredak-red{display:flex" in css


def test_panel_raspored_opis_vrijeme_karta_poveznica_gumbi_desno():
    # ADR 0102: opis desno od naziva, vrijeme desno u zaglavlju,
    # Karta poslužitelja obična poveznica (ne gumb), Pauziraj i
    # Završi u istom redu s kartom i napretkom, skroz desno.
    rez = _rez([{"id": 16, "name": "Sva HR sveučilišta",
                 "description": "opis pobiranja", "status": "active",
                 "levels_crawling": 2,
                 "startdate": "2026-12-31 09:21", "enddate": None,
                 "job_crawl": True,
                 "domene": 9, "poddomene": 449, "stranice": 9068,
                 "dokumenti": 10, "resursi": 100, "disk_bajtova": 0,
                 "gotove": 319, "u_redu": 15, "u_tijeku": 0,
                 "pale": 7}])
    hr = ui.prikazi_pobiranja({}, "hr", rez, sada="2026-12-31 10:21")
    hr = hr[hr.index("panel-pobiranje"):]
    # zaglavlje: naziv pa opis pa vrijeme pa status
    assert hr.index("Sva HR sveučilišta") < hr.index("panel-opis") \
        < hr.index("opis pobiranja") < hr.index("panel-vrijeme") \
        < hr.index("Početak: 2026-12-31 09:21") \
        < hr.index("s-pobiranje-active")
    # karta je poveznica, bez klase gumba
    assert '<a class="karta-poveznica" ' \
        'href="/podaci/pobiranje/16/karta" target="_blank"' in hr
    assert "karta-gumb" not in hr and "gumb-odustani" not in hr
    # red: karta, napredak, brojevi, akcije skroz desno; bez podnožja
    assert hr.index("karta-napredak-red") < hr.index("karta-poveznica") \
        < hr.index('class="napredak"') < hr.index("319 gotove") \
        < hr.index("panel-akcije-red") < hr.index("Pauziraj") \
        < hr.index("Završi")
    assert "panel-podnozje" not in hr
    en = ui.prikazi_pobiranja({}, "en", rez, sada="2026-12-31 10:21")
    en = en[en.index("panel-pobiranje"):]
    assert "Server map" in en and "Pause" in en and "Finish" in en
    assert en.index("panel-akcije-red") < en.index("Pause")
    css = open(os.path.join(KORIJEN, "tvrdnje", "static",
                            "praprod.css"), encoding="utf-8").read()
    assert ".panel-vrijeme{margin:0 0 0 auto;text-align:right}" in css
    assert ".panel-akcije-red{margin-left:auto" in css
    assert ".karta-napredak-red .napredak{flex:1 1 12rem" in css


def test_vrh_podataka_trazi_novo_ukupno():
    # ADR 0103: gumb filtra „Traži“ (ne „Pretraga tvrdnji“),
    # „Novo pobiranje“ desno od njega gore (ne na dnu), ukupan
    # broj pobiranja skroz gore desno od opisa. Ukupno je broj
    # svih pobiranja, ne samo filtriranih (total).
    rez = _rez([], total=2)
    rez["ukupno_sve"] = 1234
    hr = ui.prikazi_pobiranja({"q": "x"}, "hr", rez)
    assert '<button type="submit">Traži</button>' in hr
    assert "Pretraga tvrdnji" not in hr
    assert hr.index("Pregled pobranih podataka") \
        < hr.index("Ukupno pobiranja: 1.234") \
        < hr.index(">Traži</button>") \
        < hr.index('href="/podaci/novo"') \
        < hr.index("Novo pobiranje")
    assert hr.count('href="/podaci/novo"') == 1
    assert 'class="ukupno-pobiranja' in hr
    assert "novo-pobiranje-gumb" in hr
    en = ui.prikazi_pobiranja({}, "en", rez)
    assert '<button type="submit">Search</button>' in en
    assert "Search claims" not in en
    assert "Total crawlings: 1,234" in en and "New crawling" in en
    css = open(os.path.join(KORIJEN, "tvrdnje", "static",
                            "praprod.css"), encoding="utf-8").read()
    assert ".ukupno-pobiranja{margin-left:auto" in css
    assert ".novo-pobiranje-gumb{margin-left:auto}" in css
