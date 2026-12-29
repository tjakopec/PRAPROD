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
