import importlib.util, json, os
os.environ.setdefault("TVRDNJE_KOD", "test")
spec = importlib.util.spec_from_file_location("app_javni", "tvrdnje/app.py")
app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)

def snap(id, ts, domena, status=200, emb=None):
    return {"id": id, "ts": ts, "domena": domena, "kategorija": "javni sektor",
            "url": f"https://{domena}/", "status": status, "naslov": "Tajni naslov",
            "opis": "", "jezik": "hr", "tls": "TLSv1.3", "cert": "2027-01-01",
            "server": "nginx", "tehnologije": ["WordPress"], "dns": {},
            "whois": "osobni podatak", "sadrzaj_hash": "x", "tekst_anon": "tekst",
            "embedding": emb or [1.0, 0.0], "embedding_dim": 2,
            "robots_dopusteno": True, "greska": ""}

SNAP = [snap(1, "2026-12-28 03:15", "tajna-domena.hr"),
        snap(2, "2026-12-28 03:15", "druga.hr", status=None),
        snap(3, "2026-12-29 03:15", "tajna-domena.hr", emb=[0.0, 1.0]),
        snap(4, "2026-12-29 03:15", "druga.hr")]
AUD = [{"id": 1, "snapshot_id": 3, "ts": "2026-12-29 04:30",
        "domena": "tajna-domena.hr", "status": "ok", "performance": 60,
        "accessibility": 80, "best_practices": 90, "seo": 100,
        "wcag_broj": 2, "wcag": [{"id": "color-contrast", "naslov": "Contrast",
                                  "skupina": "a11y-color-contrast",
                                  "broj_elemenata": 3}]}]

def test_agregati_bez_identifikatora():
    p = app.javni_podaci(SNAP, AUD)
    assert p["domena"] == 2 and p["snapshotova"] == 4 and p["dana"] == 2
    assert p["http200"] == 2 and p["tls13"] == 2
    assert p["lighthouse"]["prosjeci"]["performance"] == 60.0
    assert p["trend_dostupnosti"][-1]["dostupnost_pct"] == 100.0
    assert p["trend_promjena"] and p["trend_promjena"][0]["drift"] >= 1
    tekst = json.dumps(p, ensure_ascii=False)
    for zabranjeno in ("tajna-domena", "druga.hr", "Tajni naslov",
                       "osobni podatak", "tekst_anon", "whois"):
        assert zabranjeno not in tekst

def test_stranica_hr_en_pristupacna_bez_cdn():
    p = app.javni_podaci(SNAP, AUD)
    hr, en = app.javna_stranica(p, "hr"), app.javna_stranica(p, "en")
    assert 'lang="hr"' in hr and "javni pregled" in hr
    assert 'lang="en"' in en and "public overview" in en
    for stranica in (hr, en):
        assert "<svg" in stranica and "<table>" in stranica
        assert "http://" not in stranica and "https://" not in stranica
        assert "tajna-domena" not in stranica
        assert 'href="#sadrzaj"' in stranica  # preskoci na sadržaj
    assert app.javna_stranica(p, "xx").count('lang="hr"') == 1

def test_prazno_stanje():
    p = app.javni_podaci([], [])
    assert p["domena"] == 0 and "Još nema dovršenog pobiranja" in app.javna_stranica(p)

def test_javno_samo_dovrsena():
    pob = [{"id": 16, "name": "Nacrt", "status": "draft"},
           {"id": 15, "name": "Aktivno", "status": "active"},
           {"id": 14, "name": "Dovršeno", "status": "done"},
           {"id": 13, "name": "Starije dovršeno", "status": "done"}]
    assert app.javno_zadano_pobiranje(pob) == 14
    assert app.javno_zadano_pobiranje(pob[:2]) is None

def test_javna_stranica_domene_poddomene_stranice():
    p = app.javni_podaci([], [])
    p.update({"domena": 1, "poddomena": 25, "stranice": 368,
              "snapshotova": 368, "http200": 24})
    hr = app.javna_stranica(p, "hr",
                            [{"id": 14, "name": "FFOS test #1",
                              "status": "done"}], 14)
    assert "Još nema dovršenog pobiranja" not in hr
    for oznaka in ("Domene", "Poddomene", "Stranice", ">25<", ">368<"):
        assert oznaka in hr
    en = app.javna_stranica(p, "en")
    assert "Subdomains" in en and "Pages" in en


def test_metodologija_iz_pobiranja_ne_fiksna():
    p = app.javni_podaci([], [])
    p.update({"domena": 9, "poddomena": 120, "stranice": 5432,
              "snapshotova": 5432, "http200": 110, "tls13": 80,
              "resursi": 20000, "dokumenti": 300,
              "tls": {"TLSv1.3": 80, "TLSv1.2": 20},
              "tehnologije": {"WordPress": 40},
              "pq": {"mjereno": 50, "podrzano": 5},
              "w3c": {"provjereno": 100, "html_valjano": 30,
                      "css_valjano": 60},
              "pobiranje_meta": {
                  "naziv": "Sva HR sveučilišta",
                  "pocetak": "2026-12-31 10:47", "kraj": "2027-01-02 08:00",
                  "razine": 1,
                  "vrste": ["pobiranje", "tehnologije", "lighthouse"],
                  "opsezi": {"lighthouse": "naslovnice"}}})
    hr, en = app.javna_stranica(p, "hr"), app.javna_stranica(p, "en")
    for stranica in (hr, en):
        assert "100 .hr domena" not in stranica
        assert "100 .hr domains" not in stranica
        assert "dnevno" not in stranica and "daily" not in stranica
    assert "Sva HR sveučilišta" in hr and "Ključni nalazi" in hr
    assert "WordPress" in hr and "do 1. razine" in hr
    assert "pobiranje domena" in hr and "samo naslovnice" in hr
    assert "Key findings" in en and "domain crawling" in en
    assert "homepages only" in en and "Methodology and limitations" in en
