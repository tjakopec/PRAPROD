import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
from utils.dokumenti import dekodiraj_tekst, izvuci_tekst, popravi_mojibake


def test_mojibake_pdf():
    tekst, broj = popravi_mojibake(
        "RadiÊ Æedno more ZaviËajni Stogodiπnjica izloæba IZLOÆBA "
        "DRU©TVENA meunarodni")
    assert tekst == ("Radić Žedno more Zavičajni Stogodišnjica izložba "
                     "IZLOŽBA DRUŠTVENA međunarodni")
    assert broj == 8


def test_pravi_znakovi_se_ne_diraju():
    tekst = "Bærum, Sægrova, © 2026, čćžšđ"
    assert popravi_mojibake(tekst) == (tekst, 0)


def test_dekodiraj_cp1250_i_iso8859_2():
    for kodiranje in ("windows-1250", "iso8859-2", "utf-8"):
        assert dekodiraj_tekst(
            "čćžšđ ČĆŽŠĐ".encode(kodiranje)) == "čćžšđ ČĆŽŠĐ"


def test_txt_cp1250():
    assert izvuci_tekst("žćčšđ".encode("windows-1250"), "txt")[0] == "žćčšđ"
