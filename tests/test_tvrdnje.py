import importlib.util, json, os, sys, tempfile
os.environ.setdefault("TVRDNJE_KOD", "test")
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

def _snap(domena, ts, status=200, kat="mediji", teh=None, robots=True,
          naslov="Naslov", hash_="abc", embedding=None, tls="TLSv1.3"):
    emb = [0.1] * 4 if embedding is None else embedding
    return {"domena": domena, "ts": ts, "status": status, "kategorija": kat,
            "url": f"https://{domena}", "naslov": naslov, "opis": "", "jezik": "hr",
            "tls": tls, "cert": "", "server": "", "tehnologije": teh or [],
            "dns": {}, "whois": "", "sadrzaj_hash": hash_, "tekst_anon": "tekst",
            "embedding": emb, "embedding_dim": len(emb) if emb else 0,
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


def test_kosinusna_udaljenost():
    assert app.kosinusna_udaljenost([1, 0], [1, 0]) == 0
    assert app.kosinusna_udaljenost([1, 0], [0, 1]) == 1
    assert app.kosinusna_udaljenost([1, 0], [-1, 0]) == 2
    assert app.kosinusna_udaljenost(None, [1]) is None
    assert app.kosinusna_udaljenost([1, 0], [1]) is None
    assert app.kosinusna_udaljenost([0, 0], [1, 0]) is None

def _promjene_primjer():
    dan1, dan2 = "2026-12-28 03:15", "2026-12-29 03:15"
    svi = [
        _snap("nestala.hr", dan1), _snap("nestala.hr", dan2, status=503, hash_=""),
        _snap("bez-odgovora.hr", dan1, status=301),
        _snap("bez-odgovora.hr", dan2, status=None, hash_=""),
        _snap("vratila.hr", dan1, status=None, hash_=""), _snap("vratila.hr", dan2),
        _snap("drift.hr", dan1, embedding=[1, 0, 0, 0]),
        _snap("drift.hr", dan2, hash_="xyz", embedding=[0, 1, 0, 0], naslov="Novi naslov"),
        _snap("ista.hr", dan1), _snap("ista.hr", dan2),
        _snap("tehnicka.hr", dan1, teh=["WordPress"]),
        _snap("tehnicka.hr", dan2, teh=["WordPress", "React"], tls="TLSv1.2",
              robots=False, naslov="Drugi naslov", kat="sport"),
        # zadnji snapshot dana pobjeđuje: raniji tog dana je bio 503
        _snap("zadnji.hr", "2026-12-29 01:00", status=503, hash_=""),
        _snap("zadnji.hr", dan1), _snap("zadnji.hr", dan2),
    ]
    return app.promjene_iz_snapshota(svi)

def test_promjene_vrste_i_detalji():
    promjene, parovi, dani = _promjene_primjer()
    assert dani == ["2026-12-28", "2026-12-29"]
    assert len(parovi) == 1 and parovi[0]["domena"] == 7 and not parovi[0]["isti_dan"]
    po_domeni = {p["domena"]: p for p in promjene}
    assert "ista.hr" not in po_domeni and "zadnji.hr" not in po_domeni
    assert po_domeni["nestala.hr"]["vrste"] == ["nestala"]
    assert po_domeni["bez-odgovora.hr"]["vrste"] == ["nestala"]
    assert po_domeni["vratila.hr"]["vrste"] == ["vratila-se"]
    assert po_domeni["drift.hr"]["vrste"] == ["promijenjena", "drift"]
    assert po_domeni["drift.hr"]["drift"] == 1
    assert po_domeni["tehnicka.hr"]["vrste"] == ["promijenjena"]
    polja = {d["polje"] for d in po_domeni["tehnicka.hr"]["detalji"]}
    assert {"naslov", "tehnologije", "tls", "robots_dopusteno"} <= polja
    # nestale prve u popisu
    assert promjene[0]["vrste"] == ["nestala"]
    st = app.statistika_promjena(promjene, parovi[0])
    assert st == {"domena": 7, "promjena": 5, "nestala": 2, "vratila-se": 1,
                  "promijenjena": 2, "drift": 1, "nova": 0, "bez_promjene": 2}

def test_promjene_filtri():
    promjene, parovi, _ = _promjene_primjer()
    dan = parovi[0]["kljuc_poslije"]
    assert len(app.filtriraj_promjene(promjene, dan=dan, vrsta="nestala")) == 2
    assert [p["domena"] for p in app.filtriraj_promjene(promjene, kategorija="sport")] == ["tehnicka.hr"]
    assert [p["domena"] for p in app.filtriraj_promjene(promjene, q="novi naslov")] == ["drift.hr"]
    assert [p["domena"] for p in app.filtriraj_promjene(promjene, min_drift=0.5)] == ["drift.hr"]
    assert app.filtriraj_promjene(promjene, dan="2026-01-01") == []

def test_promjene_jedan_dan():
    # jedno pobiranje: nema usporedbe (prazno stanje)
    promjene, parovi, dani = app.promjene_iz_snapshota([_snap("a.hr", "2026-12-29 03:15")])
    assert promjene == [] and parovi == [] and dani == ["2026-12-29"]
    # dva pobiranja istog dana: prijelazna usporedba označena isti_dan
    svi = [_snap("a.hr", "2026-12-29 03:15"),
           _snap("a.hr", "2026-12-29 19:15", status=None, hash_="")]
    promjene, parovi, dani = app.promjene_iz_snapshota(svi)
    assert len(parovi) == 1 and parovi[0]["isti_dan"]
    assert promjene[0]["vrste"] == ["nestala"] and promjene[0]["isti_dan"]

def test_promjene_nova_domena_i_prag():
    svi = [_snap("a.hr", "2026-12-28"), _snap("a.hr", "2026-12-29"),
           _snap("nova.hr", "2026-12-29"),
           _snap("mali-drift.hr", "2026-12-28", embedding=[1, 0]),
           _snap("mali-drift.hr", "2026-12-29", hash_="xyz", embedding=[1, 0.01])]
    promjene, _, _ = app.promjene_iz_snapshota(svi)
    po_domeni = {p["domena"]: p for p in promjene}
    assert po_domeni["nova.hr"]["vrste"] == ["nova"]
    # drift ispod praga: vrijednost postoji, ali vrsta nije drift
    assert po_domeni["mali-drift.hr"]["vrste"] == ["promijenjena"]
    assert 0 < po_domeni["mali-drift.hr"]["drift"] < app.DRIFT_PRAG
