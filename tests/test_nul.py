import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
from utils.anonimizator import anonimiziraj

def test_nul_uklonjen():
    assert anonimiziraj("a\x00b") == "ab"
