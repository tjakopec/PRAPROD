import importlib.util, os

def _ucitaj(ime, putanja):
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul

lh = _ucitaj("lighthouse", "scripts/lighthouse.py")
os.environ.setdefault("TVRDNJE_KOD", "test")
app = _ucitaj("app_lighthouse", "tvrdnje/app.py")

LHR = {
    "lighthouseVersion": "13.9.1",
    "finalUrl": "https://a.hr/",
    "categories": {
        "performance": {"score": 0.42},
        "accessibility": {"score": 0.87, "auditRefs": [
            {"id": "color-contrast", "group": "a11y-color-contrast"},
            {"id": "landmark-one-main", "group": "a11y-best-practices"},
            {"id": "image-alt", "group": "a11y-names-labels"},
            {"id": "logical-tab-order"},
        ]},
        "best-practices": {"score": 1},
        "seo": {"score": 0.9},
    },
    "audits": {
        "largest-contentful-paint": {"numericValue": 4321.5},
        "cumulative-layout-shift": {"numericValue": 0.123},
        "total-blocking-time": {"numericValue": 250},
        "first-contentful-paint": {"numericValue": 1800},
        "speed-index": {"numericValue": 3000},
        "interactive": {"numericValue": 6500},
        "color-contrast": {"score": 0, "scoreDisplayMode": "binary",
                           "title": "Background and foreground colors",
                           "details": {"items": [{}, {}, {}]}},
        "landmark-one-main": {"score": 0, "scoreDisplayMode": "binary",
                              "title": "Document does not have a main landmark",
                              "details": {"items": [{}]}},
        "image-alt": {"score": 1, "scoreDisplayMode": "binary",
                      "title": "Image elements have [alt] attributes"},
        "logical-tab-order": {"score": None, "scoreDisplayMode": "manual",
                              "title": "The page has a logical tab order"},
    },
}

def test_izvuci_rezultate():
    rez = lh.izvuci_rezultate(LHR)
    assert rez["performance"] == 42
    assert rez["accessibility"] == 87
    assert rez["best_practices"] == 100
    assert rez["seo"] == 90
    assert rez["lcp_ms"] == 4321.5 and rez["cls"] == 0.123
    assert rez["tbt_ms"] == 250 and rez["tti_ms"] == 6500
    assert rez["lighthouse_verzija"] == "13.9.1"
    assert rez["runtime_greska"] == ""

def test_wcag_preksaji_samo_neuspjeli_bez_rucnih():
    preksaji = lh.wcag_preksaji(LHR)
    assert [p["id"] for p in preksaji] == ["color-contrast",
                                           "landmark-one-main"]
    assert preksaji[0]["broj_elemenata"] == 3
    # wcag_broj ne broji axe best-practices skupinu
    assert lh.izvuci_rezultate(LHR)["wcag_broj"] == 1

def test_odaberi_mete_robots_i_idempotentnost():
    redovi = [
        {"id": 1, "domena": "zabranjena.hr", "robots_dopusteno": False},
        {"id": 2, "domena": "nova.hr", "robots_dopusteno": True},
        {"id": 3, "domena": "gotova.hr", "robots_dopusteno": True},
        {"id": 4, "domena": "pala.hr", "robots_dopusteno": True},
    ]
    postojece = {3: {"status": "ok"}, 4: {"status": "greska"}}
    akcije = {r["domena"]: a for r, a in lh.odaberi_mete(redovi, postojece)}
    assert akcije == {"zabranjena.hr": "robots", "nova.hr": "audit",
                      "gotova.hr": "preskoci", "pala.hr": "audit"}
    akcije2 = {r["domena"]: a for r, a in
               lh.odaberi_mete(redovi, postojece, ponovno=True)}
    assert akcije2["gotova.hr"] == "audit"
    assert akcije2["zabranjena.hr"] == "robots"  # robots uvijek vrijedi

def test_naredba_i_chrome():
    naredba = lh.naredba("https://a.hr/", "/tmp/lh.json")
    assert naredba[2] == "https://a.hr/"
    assert "--output-path=/tmp/lh.json" in naredba
    assert "--only-categories=performance,accessibility,best-practices,seo" \
        in naredba
    assert any("PRAPROD" in dio for dio in naredba)  # identifikacija UA
    assert lh.pronadi_chrome({"CHROME_PATH": "/x/chrome"}) == "/x/chrome"

def test_prikaz_lighthouse():
    assert "Još nema Lighthouse audita" in app.prikaz_lighthouse(None)
    assert "robots.txt zabranjuje" in app.prikaz_lighthouse(
        {"status": "robots-zabrana"})
    assert "nije uspio" in app.prikaz_lighthouse(
        {"status": "greska", "greska": "timeout <b>"})
    html = app.prikaz_lighthouse({
        "status": "ok", "performance": 42, "accessibility": 87,
        "best_practices": 100, "seo": 90, "lcp_ms": 4321, "cls": 0.123,
        "tbt_ms": 250, "fcp_ms": 1800, "si_ms": 3000, "tti_ms": 6500,
        "wcag_broj": 1, "lighthouse_verzija": "13.9.1",
        "wcag": [{"id": "color-contrast", "skupina": "a11y-color-contrast",
                  "naslov": "Kontrast <script>x</script>",
                  "broj_elemenata": 3}]})
    assert ">42<" in html and ">87<" in html and "4,3 s" in html
    assert "0,123" in html and "1 WCAG prekršaja" in html
    assert "<script>" not in html and "&lt;script&gt;" in html

def _audit(snapshot_id, domena, status="ok", performance=50, wcag_broj=2):
    return {"snapshot_id": snapshot_id, "domena": domena, "status": status,
            "performance": performance, "accessibility": 80,
            "best_practices": 90, "seo": 70, "wcag_broj": wcag_broj,
            "wcag": [{"id": "color-contrast", "naslov": "Kontrast",
                      "skupina": "a11y-color-contrast",
                      "broj_elemenata": 1}] if status == "ok" else []}

def test_statistika_lighthouse():
    svi = [_audit(3, "a.hr", performance=90, wcag_broj=0),
           _audit(2, "b.hr", performance=30, wcag_broj=4),
           _audit(1, "a.hr", performance=10),  # stariji, ne ulazi
           _audit(4, "c.hr", status="robots-zabrana"),
           _audit(5, "d.hr", status="greska")]
    st = app.statistika_lighthouse(svi)
    assert st["auditirano"] == 2
    assert st["robots_zabrana"] == 1 and st["greska"] == 1
    assert st["prosjeci"]["performance"] == 60.0
    assert st["najbolji"]["performance"] == (90, "a.hr")
    assert st["najgori"]["performance"] == (30, "b.hr")
    assert st["wcag_prosjek"] == 2.0 and st["wcag_bez_preksaja"] == 1
    assert st["najcesci_wcag"]["Kontrast"] == 2

def test_filtar_min_ocjena():
    redovi = [{"id": 1, "domena": "a.hr"}, {"id": 2, "domena": "b.hr"},
              {"id": 3, "domena": "c.hr"}]
    auditi = [_audit(1, "a.hr", performance=90),
              _audit(2, "b.hr", performance=30)]
    assert app.filtriraj_min_ocjena(redovi, auditi, "performance", None) \
        == redovi
    rez = app.filtriraj_min_ocjena(redovi, auditi, "performance", 50)
    assert [r["domena"] for r in rez] == ["a.hr"]  # bez audita ne prolazi
    rez = app.filtriraj_min_ocjena(redovi, auditi, "accessibility", 80)
    assert [r["domena"] for r in rez] == ["a.hr", "b.hr"]
    rez = app.filtriraj_min_ocjena(redovi, auditi, "nepoznata", 50)
    assert [r["domena"] for r in rez] == ["a.hr"]  # zadano performance
