"""Tvrdnje po stručnjaku: generator paketa, prijava kodom, izolacija."""
import importlib.util, json, os, tempfile

# izricito (ne setdefault): drugi test modul moze prije postaviti TVRDNJE_KOD
os.environ["TVRDNJE_KOD"] = "admin-kod"
os.environ["TVRDNJE_KODOVI"] = "selthofer:sel-kod,dukic:duk-kod"

def _ucitaj(ime, putanja):
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul

gen = _ucitaj("generiraj_tvrdnje", "scripts/generiraj_tvrdnje.py")

tmp = tempfile.mkdtemp()
dat = os.path.join(tmp, "sve.jsonl")
with open(dat, "w", encoding="utf-8") as f:
    for t in [
        {"id": 1, "strucnjak": "jakopec", "podrucje": "Pilot",
         "kategorija": "mediji", "domena": "a.hr", "url": "https://a.hr",
         "tvrdnja": "Pilot tvrdnja", "dokaz": "dokaz"},
        {"id": 4001, "strucnjak": "selthofer", "podrucje": "Vizualno",
         "kategorija": "mediji", "domena": "b.hr", "url": "https://b.hr",
         "tvrdnja": "Vizualna tvrdnja", "dokaz": "vision opis",
         "snimka_id": 7, "upitna": True},
        {"id": 7001, "strucnjak": "dukic", "podrucje": "Statistika",
         "kategorija": "sve", "domena": "uzorak (100 domena)", "url": "",
         "tvrdnja": "Statistička tvrdnja", "dokaz": "brojke"},
    ]:
        f.write(json.dumps(t, ensure_ascii=False) + "\n")
os.environ["TVRDNJE_DATOTEKA"] = dat
os.environ["TVRDNJE_BAZA"] = os.path.join(tmp, "o.db")
app = _ucitaj("app_strucnjaci", "tvrdnje/app.py")


def _snap(domena, ts="2026-12-29 18:17", status=200, kat="kultura",
          naslov="Naslov", opis="Opis", jezik="hr", tls="TLSv1.3",
          teh=None, tekst="Novosti kontakt English arhiv © 2026. "
                           "privatnost kolačići pristupačnost izdavač",
          hash_="a" * 64, robots=True, whois="", dns=None):
    return {"id": abs(hash((domena, ts))) % 100000, "ts": ts, "domena": domena,
            "kategorija": kat, "url": f"https://{domena}/", "status": status,
            "naslov": naslov, "opis": opis, "jezik": jezik, "tls": tls,
            "cert": "Feb 25 17:55:19 2027 GMT", "server": "Apache",
            "tehnologije": teh or ["WordPress", "Google Analytics"],
            "dns": dns or {"A": ["1.2.3.4"], "MX": ["mx." + domena]},
            "whois": whois, "sadrzaj_hash": hash_, "tekst_anon": tekst,
            "embedding": [0.1] * 4, "robots_dopusteno": robots, "greska": ""}


def _podaci(n=30):
    snapshotovi, snimke = [], []
    kategorije = ["kultura", "mediji", "obrazovanje", "drzava", "sport"]
    for i in range(n):
        domena = f"primjer{i}.hr"
        whois = ("Domain Name: x\nCreation Date: 2001-12-12T23:00:00Z\n"
                 "Updated Date: 2025-02-19T23:00:00Z\n"
                 "Registrar Registration Expiration Date: 2050-11-15T23:00:00Z\n"
                 "Registrar: CARNET") if i == 0 else ""
        snapshotovi.append(_snap(domena, "2026-12-29 16:45",
                                 kat=kategorije[i % len(kategorije)],
                                 naslov=f"Naslov {i}", whois=whois))
        snapshotovi.append(_snap(domena, "2026-12-29 18:17",
                                 kat=kategorije[i % len(kategorije)],
                                 naslov=f"Naslov {i}", whois=whois,
                                 hash_=("a" * 64 if i % 2 else "b" * 64)))
        snimke.append({
            "id": 100 + i, "snapshot_id": snapshotovi[-1]["id"],
            "ts": "2026-12-29 19:17", "domena": domena,
            "url": f"https://{domena}/", "status": "ok",
            "datoteka": f"2026-12-29/{domena}.jpg", "hash": "c" * 64,
            "velicina": 1000, "sirina": 1280, "visina": 800,
            "model": "gemma4:31b", "greska": "",
            "opis": ("**Tipografija:** Sans-serif font broj %d. Drugi red.\n\n"
                     "**Boje:** Dominira boja broj %d. Ostalo.\n\n"
                     "**Raspored:** Kolone broj %d. Ostalo.\n\n"
                     "**Slikovni elementi:** Fotografije broj %d. Ostalo.\n\n"
                     "**Gestalt i ukupni dojam:** Cjelina broj %d. Ostalo."
                     % (i, i, i, i, i))})
    pilot = [{"id": i + 1, "domena": f"pilot{i}.hr", "url": "https://x.hr",
              "tvrdnja": f"Pilot {i}", "dokaz": "dokaz"} for i in range(5)]
    return snapshotovi, snimke, pilot


def test_generator_paketi_idempotentno_i_upitne():
    snapshotovi, snimke, pilot = _podaci()
    sve1 = gen.generiraj(snapshotovi, snimke, pilot)
    sve2 = gen.generiraj(list(reversed(snapshotovi)),
                         list(reversed(snimke)), pilot)
    # idempotentno i neovisno o redoslijedu ulaza
    assert sve1 == sve2
    assert len({t["id"] for t in sve1}) == len(sve1)
    assert len({t["kljuc"] for t in sve1}) == len(sve1)
    po = {}
    for t in sve1:
        po.setdefault(t["strucnjak"], []).append(t)
    assert set(po) == {s for s, *_ in gen.STRUCNJACI}
    for slug, _ime, _pod, cilj, pocetni in gen.STRUCNJACI:
        paket = po[slug]
        assert paket, slug
        if slug == "jakopec":
            assert [t["id"] for t in paket] == [1, 2, 3, 4, 5]
            assert not any(t["upitna"] for t in paket)
        else:
            assert len(paket) <= cilj
            assert min(t["id"] for t in paket) == pocetni
            upitne = [t for t in paket if t["upitna"]]
            # mješavina: ima namjerno upitnih, ali manjina
            assert 0 < len(upitne) < len(paket) / 2, slug
        for t in paket:
            assert t["tvrdnja"] and t["dokaz"] and t["domena"]
            assert t["izvor_podatak"] and t["podrucje"]
    # Selthofer: svaka tvrdnja ima snimku i vision dokaz
    for t in po["selthofer"]:
        assert t["snimka_id"] and "Vision opis" in t["dokaz"]
        assert "gemma4:31b" in t["dokaz"]
    # Dukić: agregatna tvrdnja s brojkom iz podataka (30 domena, sve HTTP 200)
    tekstovi = [t["tvrdnja"] for t in po["dukic"] if not t["upitna"]]
    assert any("30 od 30 (100 %)" in x for x in tekstovi)
    # Volner: WHOIS datum registracije iz podataka
    assert any("12.12.2001." in t["tvrdnja"] for t in po["volner"]
               if not t["upitna"])


def test_generator_upitna_proturjeci_dokazu():
    snapshotovi, snimke, pilot = _podaci(12)
    sve = gen.generiraj(snapshotovi, snimke, pilot)
    # upitna tvrdnja nikad nije jednaka točnoj inačici istog kandidata:
    # provjera preko kandidata izravno
    for slug in ("hasenay", "dukic", "selthofer"):
        kandidati = gen.GENERATORI[slug](snapshotovi, snimke)
        for k in kandidati:
            if k["upitna_tvrdnja"]:
                assert k["upitna_tvrdnja"] != k["tvrdnja"]


def test_prijava_kodom_i_kolacic():
    assert app.korisnik_iz_koda("sel-kod") == "selthofer"
    assert app.korisnik_iz_koda("duk-kod") == "dukic"
    assert app.korisnik_iz_koda("admin-kod") == "jakopec"
    assert app.korisnik_iz_koda("krivi") == ""
    assert app.korisnik_iz_koda("") == ""
    kolacic = app.potpisani_kolacic("selthofer")
    assert app.slug_iz_kolacica(kolacic) == "selthofer"
    # krivotvoren / stari nepotpisani kolačić ne vrijedi
    assert app.slug_iz_kolacica("selthofer") == ""
    assert app.slug_iz_kolacica("jakopec." + kolacic.split(".")[1]) == ""
    assert app.slug_iz_kolacica("Tomislav Jakopec") == ""


def test_izolacija_paketa_i_admin_statistika():
    sve = app.tvrdnje()
    assert [t["id"] for t in app.moje_tvrdnje(sve, "selthofer")] == [4001]
    assert [t["id"] for t in app.moje_tvrdnje(sve, "dukic")] == [7001]
    assert len(app.moje_tvrdnje(sve, "jakopec")) == 3  # admin vidi sve
    odg_svi = {"selthofer": {4001: {"odluka": "tocno", "ispravak": "", "ts": ""}}}
    st = {x["slug"]: x for x in app.statistika_po_strucnjaku(sve, odg_svi)}
    assert st["selthofer"]["ukupno"] == 1
    assert st["selthofer"]["obradeno"] == 1
    assert st["selthofer"]["upitne"] == 1
    assert st["dukic"]["neobradeno"] == 1
    assert st["hasenay"]["ukupno"] == 0
    # admin prikaz statusa uzima odgovor vlasnika tvrdnje
    c = app.baza()
    c.execute("INSERT OR REPLACE INTO odgovori VALUES (4001,'selthofer','tocno','',CURRENT_TIMESTAMP)")
    c.commit()
    prikaz = app.odgovori_za_prikaz("jakopec", sve)
    assert prikaz[4001]["odluka"] == "tocno"
    # filter po stručnjaku
    rez = app.filtriraj(sve, {}, strucnjak="dukic")
    assert [t["id"] for t in rez] == [7001]
