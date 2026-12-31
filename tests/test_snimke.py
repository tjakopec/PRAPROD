import hashlib, importlib.util, os

def _ucitaj(ime, putanja):
    spec = importlib.util.spec_from_file_location(ime, putanja)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul

snimke = _ucitaj("snimke", "scripts/snimke.py")
os.environ.setdefault("TVRDNJE_KOD", "test")
app = _ucitaj("app_snimke", "tvrdnje/app.py")

def test_sigurno_ime_i_putanja():
    assert snimke.sigurno_ime("FFOS.hr") == "ffos.hr"
    assert snimke.sigurno_ime("../etc/passwd") == ".._etc_passwd"
    assert snimke.relativna_putanja("a.hr", "2026-12-29") == \
        os.path.join("2026-12-29", "a.hr.jpg")

def test_hash():
    assert snimke.hash_datoteke(b"abc") == hashlib.sha256(b"abc").hexdigest()

def test_prompt_odjeljci():
    for odjeljak in ("Tipografija", "Boje", "Raspored", "Slikovni elementi",
                     "Gestalt"):
        assert odjeljak in snimke.PROMPT
    assert "hrvatskom" in snimke.PROMPT

def test_odaberi_mete_robots_i_idempotentnost():
    redovi = [
        {"id": 1, "domena": "zabranjena.hr", "robots_dopusteno": False},
        {"id": 2, "domena": "nova.hr", "robots_dopusteno": True},
        {"id": 3, "domena": "gotova.hr", "robots_dopusteno": True},
        {"id": 4, "domena": "bez-opisa.hr", "robots_dopusteno": True},
        {"id": 5, "domena": "pala.hr", "robots_dopusteno": True},
    ]
    postojece = {
        3: {"status": "ok", "opis": "Tipografija: ..."},
        4: {"status": "ok", "opis": ""},
        5: {"status": "greska", "opis": ""},
    }
    akcije = {r["domena"]: a for r, a in snimke.odaberi_mete(redovi, postojece)}
    assert akcije == {"zabranjena.hr": "robots", "nova.hr": "snimi",
                      "gotova.hr": "preskoci", "bez-opisa.hr": "opis",
                      "pala.hr": "snimi"}
    akcije2 = {r["domena"]: a for r, a in
               snimke.odaberi_mete(redovi, postojece, ponovno=True)}
    assert akcije2["gotova.hr"] == "snimi"
    assert akcije2["zabranjena.hr"] == "robots"  # robots uvijek vrijedi

def test_izvuci_opis():
    assert snimke.izvuci_opis(
        {"message": {"content": "  Tipografija: x ", "thinking": "y"}}) == \
        "Tipografija: x"
    assert snimke.izvuci_opis({"message": {"content": ""}}) == ""
    assert snimke.izvuci_opis({}) == ""

def test_prikaz_snimke():
    assert "Još nema snimke" in app.prikaz_snimke(None)
    assert "robots.txt zabranjuje" in app.prikaz_snimke(
        {"status": "robots-zabrana"})
    assert "Snimka nije uspjela" in app.prikaz_snimke(
        {"status": "greska", "greska": "timeout <b>"})
    html = app.prikaz_snimke({
        "id": 7, "status": "ok", "domena": "a.hr", "model": "gemma4:31b",
        "sirina": 1280, "visina": 800, "velicina": 204800,
        "hash": "abcdef0123456789ff",
        "opis": "Tipografija: <script>x</script>\nBoje: plava"})
    assert 'src="/snimka/7"' in html
    assert "gemma4:31b" in html and "1280×800" in html
    assert "<script>" not in html and "&lt;script&gt;" in html

def test_snimka_mapiranje_i_putanja():
    sve = [{"id": 1, "snapshot_id": 10, "domena": "a.hr"},
           {"id": 2, "snapshot_id": 11, "domena": "a.hr"}]
    assert app.snimka_za_snapshot(sve, 11)["id"] == 2
    assert app.snimka_za_snapshot(sve, 99) is None
    assert app.najnovija_snimka(sve, "a.hr")["id"] == 1
    assert app.putanja_snimke("../tajna.txt") is None
    assert app.putanja_snimke("/etc/passwd") is None
    assert app.putanja_snimke("") is None
    assert app.putanja_snimke("2026-12-29/a.hr.jpg").endswith(
        os.path.join("2026-12-29", "a.hr.jpg"))
    assert app.putanja_snimke("snimke/2026-12-29/a.hr.jpg").endswith(
        os.path.join("snimke", "2026-12-29", "a.hr.jpg"))
    assert app.putanja_snimke(
        "/opt/praprod/podaci/snimke/a.jpg") == \
        "/opt/praprod/podaci/snimke/a.jpg"
    kod = open("tvrdnje/app.py", encoding="utf-8").read()
    assert "snimke_sve(self._pid)" not in kod.split(
        "def _snimka_datoteka", 1)[1].split("def _nadzorna", 1)[0]
    assert '"/snimka-stranice/"' in kod

def test_pripremi_sliku_bez_pillowa_ili_mala():
    # neispravni podaci / bez Pillowa: vraća original, ne puca
    assert snimke.pripremi_sliku(b"nije slika") == b"nije slika"
