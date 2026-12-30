import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api.upravljanje import STATUSI_POSLA, STATUSI_VALA, _rezultat, _stranica
from mjerenje_servera import parse_nvidia_smi


def test_statusi_za_upravljanje_iz_sucelja():
    assert STATUSI_VALA == ("draft", "active", "paused", "done")
    for status in ("queued", "running", "paused", "done", "failed",
                   "cancelled"):
        assert status in STATUSI_POSLA


def test_pagination():
    assert _stranica(0, 0) == (1, 20)
    assert _stranica(2, 500) == (2, 200)
    rez = _rezultat([1, 2], total=45, page=2, per_page=20)
    assert rez["pages"] == 3 and rez["total"] == 45


def test_migracija_002_upravljanje_i_server():
    sql = open(os.path.join(KORIJEN, "migracije/002_upravljanje.sql"),
               encoding="utf-8").read()
    for objekt in ("crawling", "'paused'", "'cancelled'", "upravljanje_log",
                   "server_metric", "idx_server_metric_time"):
        assert objekt in sql, objekt
    assert "DROP TABLE" not in sql


def test_parse_nvidia_smi_dvije_gpu():
    gpu = parse_nvidia_smi(
        "0, NVIDIA L40, 87, 46068, 40123, 71, 285.50\n"
        "1, NVIDIA L40, 3, 46068, 1024, 42, 60.10\n")
    assert len(gpu) == 2
    assert gpu[0]["util_percent"] == 87
    assert gpu[0]["vram_used_mib"] == 40123
    assert gpu[1]["temp_c"] == 42
    assert parse_nvidia_smi("") == []


def test_api_pokriva_upravljanje():
    tekst = open(os.path.join(KORIJEN, "api/upravljanje.py"),
                 encoding="utf-8").read()
    for funkcija in ("list_waves", "create_wave", "set_wave_status",
                     "list_domains", "import_domains", "list_jobs",
                     "set_job_status", "live_status", "list_pages",
                     "list_documents", "search_chunks", "list_claims",
                     "answer_claim", "list_categories", "upsert_category",
                     "list_experts", "latest_server_metric",
                     "list_server_metrics"):
        assert f"def {funkcija}" in tekst, funkcija
