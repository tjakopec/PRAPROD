import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
import poslovi_ploca as pp

def test_procjena():
    assert pp.procjena_sati(0, 0) == 0
    assert pp.procjena_sati(100, 0) is None
    assert pp.procjena_sati(100, 50) == 2

def test_sazetak_usporedo():
    vrste = [{"ceka": 10, "procjena_sati": 2.0},
             {"ceka": 5, "procjena_sati": None},
             {"ceka": 0, "procjena_sati": 0.0}]
    uk = pp.sazetak(vrste)
    assert uk["ukupno"] == 15 and uk["procjena_sati"] == 2.0
    assert uk["ima_nepoznato"] is True

def test_panel_hr_en():
    vrste = [{"kljuc": "pobiranje", "ceka": 120, "radi": 10,
              "tempo_sat": 60, "procjena_sati": 2.0},
             {"kljuc": "embedding", "ceka": 252000, "radi": 0,
              "tempo_sat": 126000, "procjena_sati": 2.0}]
    for lang, rijec in (("hr", "Poslovi u redu"), ("en", "Jobs in queue")):
        html = pp.panel(lang, vrste, [("14:00", 12), ("15:00", 20)])
        assert rijec in html and "252.000" in html and "<svg" not in html

def test_pauza_vrijedi_za_sve_vrste_poslova():
    # Pauzirano/nacrt pobiranje ne ulazi u red ni u workere svih vrsta;
    # završeno smije dovršiti embedding/OCR/snimke/Lighthouse.
    korijen = os.path.join(os.path.dirname(__file__), "..")
    for put in ("scripts/embedding_chunkova.py",
                "scripts/vision_ocr_dokumenata.py", "scripts/red_stranica.py"):
        sadrzaj = open(os.path.join(korijen, put)).read()
        assert "c.status NOT IN ('paused','draft')" in sadrzaj, put

def test_panel_samo_aktivno_hide_paneli():
    vrste = [{"kljuc": "pobiranje", "ceka": 10, "radi": 2,
              "tempo_sat": 5, "procjena_sati": 2.0}]
    dodatno = {"pauzirano": [{"kljuc": "pobiranje", "ceka": 1494,
                              "radi": 0, "tempo_sat": 0,
                              "procjena_sati": None}],
               "gotovo": [{"kljuc": "embedding", "ceka": 300,
                           "radi": 0, "tempo_sat": 0,
                           "procjena_sati": None}]}
    for lang, pauza, gotovo in (("hr", "Pauzirano pobiranje (1.494)",
                                 "Gotovo pobiranje (300)"),
                                ("en", "Paused crawling (1.494)",
                                 "Finished crawling (300)")):
        # ADR 0129: pri otvaranju samo prvi panel i poveznice;
        # pauzirano/gotovo učitavaju se tek klikom, svaki zasebno.
        html = pp.panel(lang, vrste, [], dodatno)
        assert 'href="/?panel=pauzirano"' in html
        assert 'href="/?panel=gotovo"' in html
        assert pauza not in html and gotovo not in html
        assert "1.494" not in html
        html_pauza = pp.panel(lang, vrste, [], dodatno,
                              par={"panel": "pauzirano"})
        assert pauza in html_pauza and gotovo not in html_pauza
        html_gotovo = pp.panel(lang, vrste, [], dodatno,
                               par={"panel": "gotovo"})
        assert gotovo in html_gotovo and pauza not in html_gotovo

def test_ploca_upiti_samo_aktivno():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    sadrzaj = open(os.path.join(korijen, "tvrdnje/poslovi_ploca.py")).read()
    assert '_vrste_za_status(cur, "active")' in sadrzaj
    assert "wave_id=wave_id" not in sadrzaj
    assert "iskljuci_id=wave_id" not in sadrzaj
    assert "c.status NOT IN" not in sadrzaj

def test_ploca_sva_aktivna_bez_obzira_na_odabrano():
    # ADR 0075: uz odabrano završeno pobiranje ploča je pokazivala 0
    # iako su dva aktivna pobiranja imala poslove u redu.
    import contextlib
    pozivi = []
    upiti = []
    class LazniKursor:
        def execute(self, sql, parametri=()):
            upiti.append(sql)
        def fetchall(self):
            return []
    class LaznaVeza:
        def cursor(self):
            return contextlib.nullcontext(LazniKursor())
    izvorno = pp._vrste_za_status
    pp._vrste_za_status = lambda cur, status, wave_id=None, iskljuci_id=None: (
        pozivi.append((status, wave_id, iskljuci_id)) or [])
    try:
        vrste, po_satu, dodatno = pp.podaci_iz_baze(LaznaVeza(), wave_id=14)
    finally:
        pp._vrste_za_status = izvorno
    assert pozivi == [("active", None, None), ("paused", None, None),
                      ("done", None, None)]
    assert upiti and "c.status='active'" in upiti[0]
    for lang, napomena in (("hr", "sva aktivna pobiranja"),
                           ("en", "All active crawlings")):
        html = pp.panel(lang, [{"kljuc": "pobiranje", "ceka": 326,
                                "radi": 21, "tempo_sat": 60,
                                "procjena_sati": 5.0}], [])
        assert napomena in html and "326" in html

def test_ekran_red_samo_odabrano_glavno():
    import contextlib
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import upravljanje_ui as ui
    pozivi = []
    def posao(naziv, val):
        return {"id": 1, "domainname": naziv, "val": val, "source": "",
                "last_error": None, "status": "queued",
                "stranice_gotove": 0, "stranice": 0, "resursi": 0,
                "dokumenti": 0, "priority": 0}
    def list_jobs(conn, wave_status="", page=1, wave_id=None, **kw):
        pozivi.append(wave_status or "odabrano")
        naziv = {"odabrano": "aktivna.hr", "paused": "pauzirana.hr",
                 "done": "gotova.hr"}[wave_status or "odabrano"]
        return {"items": [posao(naziv, wave_status)], "total": 1,
                "page": 1, "pages": 1}
    ui._spoji = lambda: contextlib.nullcontext(object())
    ui.api.live_status = lambda conn, wave_id=None: {
        "poslovi_po_statusu": {"queued": 3, "running": 1},
        "pauzirano_po_statusu": {"queued": 1494},
        "gotovo_po_statusu": {"done": 649},
        "u_tijeku": [], "ukupno": {"stranice": 123}}
    ui.api.list_jobs = list_jobs
    ui.api.list_waves = lambda conn, per_page=100: {"items": []}
    ui._kategorije = lambda conn: []
    for lang, pauza, gotovo in (("hr", "Pauzirano (1)", "Gotovo (1)"),
                                ("en", "Paused (1)", "Finished (1)")):
        pozivi.clear()
        html = ui.ekran_red({}, lang, 10)
        assert pozivi == ["odabrano", "paused", "done"]
        glavno, ostatak = html.split("<details", 1)
        assert "aktivna.hr" in glavno
        assert "pauzirana.hr" not in glavno and "gotova.hr" not in glavno
        assert pauza in html and gotovo in html
        assert html.count('<details class="panel">') == 2

def test_tempo_stvaran_i_u_koraku_kad_red_prazan():
    # ADR 0128: vrsta bez posla u redu uz nezavršene domene
    # aktivnog pobiranja nije gotova nego u koraku, a tempo je
    # stvarno završeno zadnji sat (ne gasi se na 0). Vlasnik je
    # vidio 0 i „gotovo“ za vrste koje su obradile sve završene
    # domene dok je preko 1.300 domena još nezavršeno.
    vrste = [{"kljuc": "tehnologije", "ceka": 0, "radi": 0,
              "tempo_sat": 106},
             {"kljuc": "embedding", "ceka": 5, "radi": 0,
              "tempo_sat": 1000},
             {"kljuc": "w3c", "ceka": 0, "radi": 0,
              "tempo_sat": 144}]
    pp._primijeni_u_koraku(vrste, {"tehnologije", "embedding"})
    teh, emb, w3c = vrste
    assert teh["u_koraku"] is True and teh["tempo_sat"] == 106
    assert teh["procjena_sati"] == 0
    # vrsta s preostalim poslom nije u koraku
    assert emb["u_koraku"] is False and emb["procjena_sati"] == 0.005
    # bez nezavršenih domena vrsta je stvarno gotova
    assert w3c["u_koraku"] is False
    for lang, u_koraku, gotovo in (
            ("hr", "u koraku (čeka pobiranje)", "gotovo"),
            ("en", "caught up (waiting for crawling)", "done")):
        assert pp.oblikuj_trajanje(0, lang, True) == u_koraku
        assert pp.oblikuj_trajanje(0, lang) == gotovo
        html = pp.panel(lang, [dict(v) for v in vrste], [])
        assert u_koraku in html and ">106</td>" in html
    # ukupna procjena: u koraku samo kad nijedna vrsta nema
    # procjenu dulju od nule
    uk = pp.sazetak([dict(teh), dict(w3c)])
    assert uk["u_koraku"] is True and uk["procjena_sati"] == 0
    uk = pp.sazetak([dict(v) for v in vrste])
    assert uk["u_koraku"] is False
    korijen = os.path.join(os.path.dirname(__file__), "..")
    sadrzaj = open(os.path.join(korijen, "tvrdnje/poslovi_ploca.py")).read()
    assert 'v["tempo_sat"] = 0' not in sadrzaj
    # izmišljeni minimumi samo dok ima preostalog posla
    assert "if status == \"active\" and ceka_emb + radi_emb" in sadrzaj
    assert "w3c_tempo(sat_w3c, deset_w3c)" in sadrzaj
    assert "if ceka_w3c else sat_w3c" in sadrzaj
    assert "TEMPO_MIN[kljuc] if ceka + radi else 0" in sadrzaj

def test_nedovrsene_vrste_jedan_upit():
    # Nezavršene domene (queued/running/paused) aktivnog
    # pobiranja po uključenoj vrsti, jednim upitom (cilj
    # 150.000 domena); pauzirano/gotovo ne daje u-koraku skup.
    class LazniKursor:
        def __init__(self):
            self.sql = ""
            self.parametri = ()
        def execute(self, sql, parametri=()):
            self.sql, self.parametri = sql, parametri
        def fetchone(self):
            # tehnologije (6. vrsta) ima nezavršenih, ostale ne
            return tuple(3 if i == 5 else 0
                         for i in range(len(pp._STUPAC_VRSTE)))
    cur = LazniKursor()
    u = ("active", None, None, None, None)
    assert pp._nedovrsene_vrste(cur, "active", u) == {"tehnologije"}
    assert "cd.status IN ('queued','running','paused')" in cur.sql
    assert "c.job_technologies" in cur.sql
    assert cur.sql.count("%s") == len(cur.parametri)
    assert pp._nedovrsene_vrste(cur, "paused", u) == set()
    assert pp._nedovrsene_vrste(cur, "done", u) == set()

def test_ploca_parametri_tipizirani_kad_nema_pobiranja():
    # Bez odabranog/isključenog pobiranja parametar je None; netipiziran
    # "%s IS NULL" PostgreSQL odbija ("could not determine data type of
    # parameter $4") pa ploča na nadzornoj ploči pokaže grešku.
    import re
    korijen = os.path.join(os.path.dirname(__file__), "..")
    for put in ("tvrdnje/poslovi_ploca.py", "tvrdnje/app.py",
                "api/upravljanje.py"):
        sadrzaj = open(os.path.join(korijen, put)).read()
        assert not re.search(r"%s IS (NOT )?NULL", sadrzaj), put
        assert "%s::int IS NULL" in sadrzaj, put

    class LazniKursor:
        def __init__(self):
            self.upiti = []
        def execute(self, sql, parametri=()):
            self.upiti.append((sql, parametri))
        def fetchone(self):
            return (0,)
    for wave_id, iskljuci_id in ((13, None), (None, None), (None, 13)):
        cur = LazniKursor()
        vrste = pp._vrste_za_status(cur, "active", wave_id=wave_id,
                                    iskljuci_id=iskljuci_id)
        assert vrste and all(v["ceka"] == 0 for v in vrste)
        for sql, parametri in cur.upiti:
            assert "%s IS NULL" not in sql
            assert sql.count("%s") == len(parametri)

def test_ocr_tempo_i_uvjet_cekanja():
    # Prvi batch od 12 u 10 minuta nije tempo 12/sat nego ekstrapolirano
    # 72/sat; bez završenog pokušaja tempo ostaje pošteno 0.
    assert pp.ocr_tempo(0, 0) == 0
    assert pp.ocr_tempo(12, 12) == 72
    assert pp.ocr_tempo(100, 12) == 100
    korijen = os.path.join(os.path.dirname(__file__), "..")
    sadrzaj = open(os.path.join(korijen, "tvrdnje/poslovi_ploca.py")).read()
    assert "coalesce(dt.char_count,0) > 20" in sadrzaj
    assert "pr.ocr_checked_at >" in sadrzaj
    assert "dt.created_at > now() - interval '1 hour'" not in sadrzaj

def test_ceka_ne_ukljucuje_u_tijeku():
    # ADR 0098: vlasnik je vidio Pobiranje domena 27 / 27 — čeka je
    # uključivalo i running. Čeka je samo queued, u tijeku running,
    # a procjena gleda preostali posao (čeka + u tijeku).
    class LazniKursor:
        def __init__(self):
            self.sql = ""
        def execute(self, sql, parametri=()):
            self.sql = sql
        def fetchone(self):
            if "cd.status='queued'" in self.sql:
                return (0,)
            if "cd.status='running'" in self.sql:
                return (27,)
            if "cd.status='done'" in self.sql:
                return (54,)
            return (0,)
    vrste = pp._vrste_za_status(LazniKursor(), "active")
    pobiranje = vrste[0]
    assert pobiranje["kljuc"] == "pobiranje"
    assert pobiranje["ceka"] == 0 and pobiranje["radi"] == 27
    assert pobiranje["tempo_sat"] == 54
    assert pobiranje["procjena_sati"] == 0.5
    korijen = os.path.join(os.path.dirname(__file__), "..")
    sadrzaj = open(os.path.join(korijen, "tvrdnje/poslovi_ploca.py")).read()
    assert "cd.status IN ('queued','running')" not in sadrzaj
    for lang in ("hr", "en"):
        html = pp.panel(lang, [dict(pobiranje)], [])
        assert ">0</strong>" in html and ">27</td>" in html

def test_vrste_hide_show_zatvoreno_zadano():
    # ADR 0101: svaka vrsta hide/show, u početku skriveno; otvaranje
    # učitava popis poslova svih pobiranja, 10 po stranici.
    vrste = [{"kljuc": "pobiranje", "ceka": 0, "radi": 27,
              "tempo_sat": 60, "procjena_sati": 0.5},
             {"kljuc": "embedding", "ceka": 100, "radi": 2,
              "tempo_sat": 1000, "procjena_sati": 0.1}]
    for lang, popis in (("hr", "Popis poslova po vrsti"),
                        ("en", "Jobs by kind")):
        # ADR 0129: popis je poveznica, sadržaj tek na klik.
        html = pp.panel(lang, vrste, [])
        assert 'href="/?panel=popis"' in html
        assert '<div class="vrsta-poslovi"' not in html
        html = pp.panel(lang, vrste, [], par={"panel": "popis"})
        assert popis in html
        assert html.count('<div class="vrsta-poslovi"') == 2
        assert '<details class="vrsta-poslovi"' not in html
        assert 'class="vrsta-poslovi-red" href="/?panel=popis&poslovi_vrsta=pobiranje#poslovi-pobiranje" aria-expanded="false"' in html
        assert "/?panel=popis&poslovi_vrsta=embedding#poslovi-embedding" in html

def test_popis_poslova_stranicenje_i_detalji():
    poslovi = [{"id": i, "pobiranje": "Top 100 dvije razine",
                "domena": f"domena{i}.hr", "status": "running",
                "pocetak": "2027-01-01 08:00:00+01",
                "trajanje_s": 3661, "greska": "", "pokusaji": 2,
                "dodatno": "https://domena.hr/"} for i in range(10)]
    for lang, pocetak, pokusaji in (("hr", "Početak", "Pokušaji"),
                                    ("en", "Start", "Attempts")):
        html = pp._popis_poslova_html(lang, "pobiranje", 25, poslovi, 2)
        assert html.count('<details class="posao">') == 10
        assert "Top 100 dvije razine" in html
        assert pocetak in html and pokusaji in html
        assert "1/3" not in html and "2/3" in html
        assert "poslovi_stranica=1" in html
        assert "poslovi_stranica=3" in html
    assert pp.POSLOVI_PO_STRANICI == 10
    assert pp._trajanje_posla(3661, "hr") == "1 h 1 min"

def test_upiti_poslova_sve_vrste_sva_pobiranja():
    # Svaka vrsta s ploče ima upit; popis nije sužen na odabrano ni
    # aktivno pobiranje, ali završeni poslovi se ne listaju.
    for kljuc in ("pobiranje", "embedding", "ocr", "snimke",
                  "lighthouse", "tehnologije", "w3c", "postkvantna",
                  "semantika", "sigurnost", "graf"):
        osnovni, poredak = pp._upit_poslova(kljuc)
        assert "c.name" in osnovni and "domainname" in osnovni, kljuc
        assert "c.status=" not in osnovni, kljuc
        assert "'done'" not in osnovni.split("WHERE")[-1] or \
            kljuc in ("ocr", "tehnologije", "semantika", "sigurnost",
                      "graf"), kljuc
    assert pp._upit_poslova("nepoznata") is None

def test_popis_vrsta_samo_vise_od_nula():
    vrste = [{"kljuc": "pobiranje", "ceka": 0, "radi": 3,
              "tempo_sat": 5, "procjena_sati": 1.0},
             {"kljuc": "embedding", "ceka": 0, "radi": 0,
              "tempo_sat": 0, "procjena_sati": 0.0},
             {"kljuc": "w3c", "ceka": 0, "radi": 0, "greske": 2,
              "tempo_sat": 0, "procjena_sati": 0.0}]
    for lang in ("hr", "en"):
        html = pp.panel(lang, vrste, [], par={"panel": "popis"})
        popis = html.split('id="poslovi-')[1:]
        assert any(p.startswith('pobiranje"') for p in popis)
        assert not any(p.startswith('embedding"') for p in popis)
        # vrsta s greškama ostaje vidljiva i bez preostalih poslova
        assert any(p.startswith('w3c"') for p in popis)
        # glavna tablica i dalje ima sve vrste
        assert html.count("<tr><td>") == 3
    # odabrana vrsta s 0 poslova ostaje vidljiva
    html = pp.panel("hr", vrste, [], par={"poslovi_vrsta": "embedding"})
    assert 'id="poslovi-embedding"' in html
    # sve nula: poruka hr/en, bez hide/show vrsta
    nula = [dict(v, radi=0, greske=0) for v in vrste]
    for lang, poruka in (("hr", "Nema poslova ove vrste."),
                         ("en", "No jobs of this kind.")):
        html = pp.panel(lang, nula, [], par={"panel": "popis"})
        assert poruka in html and 'class="vrsta-poslovi"' not in html


def test_hide_show_cijeli_redak_otvara_detalje():
    # ADR 0110: klik bilo gdje na redak vrste otvara popis (cijeli
    # redak je poveznica), nema praznog <details>; posao ima
    # klikabilan summary s detaljima.
    vrste = [{"kljuc": "pobiranje", "ceka": 0, "radi": 27,
              "tempo_sat": 60, "procjena_sati": 0.5}]
    for lang in ("hr", "en"):
        html = pp.panel(lang, vrste, [], par={"panel": "popis"})
        assert '<details class="vrsta-poslovi"' not in html
        assert ('<a class="vrsta-poslovi-red" '
                'href="/?panel=popis&poslovi_vrsta=pobiranje#poslovi-pobiranje" '
                'aria-expanded="false">') in html
        otvoreno = pp.panel(
            lang, vrste, [], par={"poslovi_vrsta": "pobiranje"},
            popis=pp._popis_poslova_html(lang, "pobiranje", 1, [{
                "id": 1, "pobiranje": "Top 100", "domena": "domena.hr",
                "status": "running", "pocetak": "2027-01-01 08:00:00+01",
                "trajanje_s": 60, "greska": "", "pokusaji": 1,
                "dodatno": ""}], 1))
        assert 'aria-expanded="true"' in otvoreno
        assert '<details class="posao"><summary>' in otvoreno
        assert "domena.hr" in otvoreno
    korijen = os.path.join(os.path.dirname(__file__), "..")
    css = open(os.path.join(
        korijen, "tvrdnje/static/praprod.css")).read()
    assert ".vrsta-poslovi-red{display:block;cursor:pointer" in css
    assert "details.posao>summary{cursor:pointer" in css


def test_ploca_ucitava_samo_odabrani_panel():
    # ADR 0129: otvaranje nadzorne ploče učitava samo prvi panel
    # (aktivna pobiranja); pauzirano/gotovo i graf po satu iz baze
    # tek klikom na poveznicu tog panela, svaki zasebno.
    import contextlib
    pozivi = []
    class LazniKursor:
        def execute(self, sql, parametri=()):
            pozivi.append("po_satu")
        def fetchall(self):
            return []
    class LaznaVeza:
        def cursor(self):
            return contextlib.nullcontext(LazniKursor())
    izvorno = pp._vrste_za_status
    pp._vrste_za_status = lambda cur, status, wave_id=None, iskljuci_id=None: (
        pozivi.append(status) or [{"kljuc": "pobiranje", "ceka": 1,
                                   "radi": 0, "tempo_sat": 1,
                                   "procjena_sati": 1.0}])
    try:
        for par, ocekivano in (
                ({}, ["active"]),
                ({"panel": "popis"}, ["active"]),
                ({"panel": "graf-preostalo"}, ["active"]),
                ({"panel": "graf-sat"}, ["active", "po_satu"]),
                ({"panel": "pauzirano"}, ["active", "paused"]),
                ({"panel": "gotovo"}, ["active", "done"]),
                ({"panel": "tvrdnje"}, ["active"]),
                ({"panel": "nepoznat"}, ["active"])):
            pozivi.clear()
            html = pp.panel("hr", par=par, conn=LaznaVeza())
            assert pozivi == ocekivano, (par, pozivi)
            # poveznice svih ostalih panela uvijek su tu, hr/en
            for kljuc, _ in pp.PANELI:
                assert f"panel={kljuc}" in html or par.get("panel") == kljuc
        html_en = pp.panel("en", par={}, conn=LaznaVeza())
        assert "Jobs by kind" in html_en and "Paused crawling" in html_en
        assert "Claims" in html_en
    finally:
        pp._vrste_za_status = izvorno
