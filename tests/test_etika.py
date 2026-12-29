import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
from utils.etika import EtikaPobiranja

def test_rate_limit():
    e = EtikaPobiranja(min_razmak_s=0.2)
    e.cekaj_red("https://primjer.hr/")
    t = time.monotonic()
    e.cekaj_red("https://primjer.hr/druga")
    assert time.monotonic() - t >= 0.15

def test_razliciti_hostovi_ne_cekaju():
    e = EtikaPobiranja(min_razmak_s=5)
    e.cekaj_red("https://a.hr/")
    t = time.monotonic()
    e.cekaj_red("https://b.hr/")
    assert time.monotonic() - t < 1
