"""ADR 0105: bez samostalnih zakazanih provjera i bez retryja."""
import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _kod(put):
    with open(os.path.join(KORIJEN, put), encoding="utf-8") as f:
        return f.read()


def test_migracija_032_zavrsne_greske():
    kod = _kod("migracije/032_bez_ponovnih_pokusaja.sql")
    for stupac in ("technologies_error", "semantics_error",
                   "security_error", "link_graph_error"):
        assert stupac in kod
    assert "page_w3c_result" in kod and "error" in kod
    # Odgođeni poslovi postaju završne greške s razlogom.
    assert kod.count("status = 'failed'") == 2
    assert "odgođeno ponavljanje ukinuto (ADR 0105)" in kod
    assert "032_bez_ponovnih_pokusaja.sql" in kod


def test_ops_skripta_ukida_samostalne_poslove():
    kod = _kod("ops/ukini-samostalne-poslove.sh")
    for servis in ("praprod-ct-sakupljac", "praprod-certstream",
                   "praprod-zavrsetak", "praprod-brisanje-datoteka"):
        assert servis in kod
    for cron in ("praprod-mjerenje-servera", "praprod-nove-domene",
                 "praprod-snapshot"):
        assert cron in kod
    # Jedina kontinuirana iznimka ostaje.
    assert "enable --now praprod-nadzor-oporavak" in kod
    # Sinkronizacija repozitorija se ne uklanja.
    assert "praprod-gitea-sync" not in kod.replace(
        "sinkronizacija", "")


def test_radnici_zapisuju_zavrsnu_gresku():
    teh = _kod("scripts/tehnologije.py")
    assert "technologies_error = %s" in teh
    assert "_model_iskljucen_do" not in teh  # bez pauze osigurača
    dod = _kod("scripts/dodatne_analize.py")
    assert "semantics_error" in dod and "security_error" in dod
    assert "link_graph_error" in dod
    w3c = _kod("scripts/w3c_validacija.py")
    assert "page_w3c_result" in w3c and "error" in w3c
    assert "greška zapisana" in w3c
    pq = _kod("scripts/postkvantna_provjera.py")
    assert '"error": str(e)[:500]' in pq


def test_ct_bez_ponovnog_spajanja():
    kod = _kod("scripts/nove_domene_ct.py")
    assert "ponovno spajanje" not in kod
    assert "bez ponovnog" in kod
    assert "cekanje(cekaj)" not in kod


def test_ui_ne_tvrdi_dnevne_samostalne_poslove():
    app = _kod("tvrdnje/app.py")
    assert "dnevno nakon pobiranja (04:00)" not in app
    assert "dnevno nakon snimki (04:30)" not in app
    assert "Dnevno pobiranje pokreće se u 03:15" not in app
    assert "cronom u 05:00" not in app
    assert "Sakupljanje je\nstalno" not in app


def test_ploca_greske_zavrsne_hr_en():
    i18n = _kod("tvrdnje/i18n.py")
    assert "greške (završne)" in i18n
    assert "errors (final)" in i18n
    ploca = _kod("tvrdnje/poslovi_ploca.py")
    # Samo DNS odgoda (ADR 0122) ima sljedeći pokušaj; ostale
    # vrste nemaju odgođeno ponavljanje (ADR 0105).
    assert ploca.count("next_attempt_at") == \
        ploca.count("dns_next_attempt_at")
    for stupac in ("technologies_error", "semantics_error",
                   "security_error", "link_graph_error"):
        assert stupac in ploca
