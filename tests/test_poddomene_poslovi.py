"""Poddomene nasljeđuju postavke domene, vrste poslova jednake (ADR 0039)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

from core.page_processor import postavke_poddomene  # noqa: E402

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _kod(putanja):
    with open(os.path.join(KORIJEN, putanja), encoding="utf-8") as f:
        return f.read()


def test_poddomena_naslijedjuje_prioritet_kategoriju_tip_tld():
    ctx = {"priority": 10, "category_id": 7, "domain_type": "paid_hr",
           "tld": "hr"}
    assert postavke_poddomene(ctx) == {
        "priority": 10, "category_id": 7, "domain_type": "paid_hr",
        "tld": "hr"}


def test_poddomena_bez_postavki_roditelja_ima_zadane():
    assert postavke_poddomene({}) == {
        "priority": 0, "category_id": None, "domain_type": "free_hr",
        "tld": "hr"}


def test_upis_poddomene_koristi_naslijedjene_postavke():
    kod = _kod("crawler/core/page_processor.py")
    assert "postavke_poddomene(ctx)" in kod
    assert "status, source, priority, category_id" in kod
    assert "naslijedjeno[\"priority\"]" in kod
    assert "naslijedjeno[\"category_id\"]" in kod
    # Kategorija se više ne prisiljava na nepoznatu.
    assert "code='nepoznata'))\"," not in kod
    motor = _kod("crawler/core/engine.py")
    for polje in ("cd.priority", "cd.category_id", "cd.domain_type",
                  "cd.tld"):
        assert polje in motor


def test_vrste_poslova_ne_iskljucuju_poddomene():
    # Vrste poslova vrijede na razini pobiranja; nijedan worker ni ploča
    # ne smiju filtrirati poddomene van.
    for putanja in ("scripts/embedding_chunkova.py",
                    "scripts/vision_ocr_dokumenata.py",
                    "scripts/snimke.py",
                    "scripts/lighthouse.py",
                    "scripts/tehnologije.py",
                    "scripts/w3c_validacija.py",
                    "scripts/statistika_domene.py",
                    "tvrdnje/poslovi_ploca.py"):
        kod = _kod(putanja)
        assert "is_subdomain = FALSE" not in kod, putanja
        assert "is_subdomain=FALSE" not in kod, putanja
        assert "source <> 'poddomena'" not in kod, putanja
        assert 'source <> "poddomena"' not in kod, putanja


def test_trajni_crawler_ne_preskace_poddomene():
    motor = _kod("crawler/core/engine.py")
    # Preskakanje je samo ručna opcija jednokratnog workera; trajni
    # worker (run_trajan_worker -> run_worker) je ne uključuje.
    assert "bez_poddomena=False" in motor
    assert "bez_poddomena=True" not in motor
    glavni = _kod("crawler/main.py")
    trajni_dio = glavni.split("if args.trajni:")[1].split("if args.worker")[0]
    assert "bez_poddomena" not in trajni_dio
