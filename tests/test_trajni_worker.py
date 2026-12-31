"""Trajni crawler worker (ADR 0022): ceka aktivna pobiranja, ne gasi se."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from core import engine  # noqa: E402


def test_trajni_worker_spava_na_praznom_redu_i_nastavlja():
    redoslijed = [[], [{"crawling_domain_id": 1}], []]
    spavanja = []
    obradjeno = engine.run_trajan_worker(
        poll_s=7, settings=SimpleNamespace(worker_id="test-w"),
        max_ciklusa=3, spavaj=spavanja.append,
        obradi=lambda: redoslijed.pop(0))
    assert obradjeno == 1
    assert spavanja == [7, 7]


def test_trajni_worker_uzima_samo_aktivna_s_vrstom_pobiranje():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    with open(os.path.join(korijen, "crawler/core/engine.py"),
              encoding="utf-8") as f:
        kod = f.read()
    # Uzimanje posla filtrira status i vrstu; pauza se provjerava u tijeku.
    assert "c2.status = 'active' AND c2.job_crawl" in kod
    assert 'status_vala == "paused"' in kod
    assert "run_worker(max_jobs=1" in kod
    with open(os.path.join(korijen, "ops/systemd/praprod-crawler@.service"),
              encoding="utf-8") as f:
        jedinica = f.read()
    assert "--trajni" in jedinica and "Restart=always" in jedinica
    with open(os.path.join(korijen, "crawler/main.py"),
              encoding="utf-8") as f:
        assert '"--trajni"' in f.read()
