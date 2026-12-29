import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
from utils.anonimizator import anonimiziraj

def test_oib():
    assert anonimiziraj("OIB: 12345678901") == "OIB: [OIB]"

def test_email():
    assert anonimiziraj("pisi na ime.prezime@ffos.hr danas") == "pisi na [EMAIL] danas"

def test_telefon():
    assert "[TELEFON]" in anonimiziraj("tel +385 31 123 4567")
    assert "[TELEFON]" in anonimiziraj("mob 098 123 4567")

def test_prazno():
    assert anonimiziraj("") == ""
    assert anonimiziraj("obicna recenica bez podataka") == "obicna recenica bez podataka"
