import importlib.util, json, os, sys, tempfile
os.environ["TVRDNJE_KOD"] = "test"
tmp = tempfile.mkdtemp()
dat = os.path.join(tmp, "t.jsonl")
with open(dat, "w", encoding="utf-8") as f:
    for i in range(1, 4):
        f.write(json.dumps({"id": i, "podrucje": "tehnicka-analiza", "kategorija": "mediji",
                            "domena": f"primjer{i}.hr", "url": f"https://primjer{i}.hr",
                            "tvrdnja": f"Tvrdnja {i}", "dokaz": "dokaz"}) + "\n")
os.environ["TVRDNJE_DATOTEKA"] = dat
os.environ["TVRDNJE_BAZA"] = os.path.join(tmp, "o.db")
spec = importlib.util.spec_from_file_location("app", "tvrdnje/app.py")
app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)

def test_filtri_i_statistika():
    sve = app.tvrdnje(); odg = {1: {"odluka": "tocno", "ispravak": "", "ts": ""}}
    assert len(sve) == 3
    assert [t["id"] for t in app.filtriraj(sve, odg, st="neobradeno")] == [2, 3]
    assert [t["id"] for t in app.filtriraj(sve, odg, q="primjer2")] == [2]
    assert [t["id"] for t in app.filtriraj(sve, odg, kategorija="mediji")] == [1, 2, 3]
    st = app.statistika(sve, odg)
    assert st == {"ukupno": 3, "obradeno": 1, "tocno": 1, "netocno": 0,
                  "ispravak": 0, "neobradeno": 2}

def _snap(domena, ts, status=200, kat="mediji", teh=None, robots=True):
    return {"domena": domena, "ts": ts, "status": status, "kategorija": kat,
            "url": f"https://{domena}", "naslov": "Naslov", "opis": "", "jezik": "hr",
            "tls": "TLSv1.3", "cert": "", "server": "", "tehnologije": teh or [],
            "dns": {}, "whois": "", "sadrzaj_hash": "abc", "tekst_anon": "tekst",
            "embedding": [0.1] * 4, "embedding_dim": 4,
            "robots_dopusteno": robots, "greska": ""}

def test_pobiranje_filtri_i_statistika():
    svi = [_snap("a.hr", "2026-12-29", teh=["WordPress"]),
           _snap("a.hr", "2026-12-28", status=None),
           _snap("b.hr", "2026-12-29", status=None, kat="sport", robots=False)]
    najnoviji = app.najnoviji_po_domeni(svi)
    assert [r["domena"] for r in najnoviji] == ["a.hr", "b.hr"]
    assert [r["domena"] for r in app.filtriraj_pobiranje(najnoviji, status="bez")] == ["b.hr"]
    assert [r["domena"] for r in app.filtriraj_pobiranje(najnoviji, robots="ne")] == ["b.hr"]
    assert [r["domena"] for r in app.filtriraj_pobiranje(najnoviji, tehnologija="WordPress")] == ["a.hr"]
    st = app.statistika_pobiranja(svi, najnoviji)
    assert st["domena"] == 2 and st["snapshotova"] == 3 and st["dana"] == 2
    assert st["http200"] == 1 and st["robots_zabrana"] == 1 and st["tls13"] == 2
