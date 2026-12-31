import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

from api.upravljanje import STATUSI_POSLA, STATUSI_VALA, _rezultat, _stranica
from mjerenje_servera import gpu, parse_nvidia_smi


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


def test_gpu_greska_nikad_prazna_i_nvml_pricuva(monkeypatch, tmp_path):
    # ADR 0069: nvidia-smi pada zbog neusklađenog NVML-a, poruka na
    # stdout; pričuvna biblioteka preko LD_LIBRARY_PATH spašava mjerenje.
    import subprocess as sp

    import mjerenje_servera

    pozivi = []

    def lazni_run(naredba, **kwargs):
        okolina = kwargs.get("env") or {}
        pozivi.append(okolina.get("LD_LIBRARY_PATH"))
        if okolina.get("LD_LIBRARY_PATH"):
            return sp.CompletedProcess(
                naredba, 0,
                stdout="0, NVIDIA L40, 15, 46068, 42115, 49, 110.80\n"
                       "1, NVIDIA L40, 14, 46068, 44565, 40, 116.83\n",
                stderr="")
        return sp.CompletedProcess(
            naredba, 18,
            stdout="Failed to initialize NVML: "
                   "Driver/library version mismatch\n",
            stderr="")

    monkeypatch.setattr(mjerenje_servera.subprocess, "run", lazni_run)
    monkeypatch.setenv("PRAPROD_NVML_DIR", str(tmp_path))
    rezultat = gpu()
    assert [g["name"] for g in rezultat] == ["NVIDIA L40", "NVIDIA L40"]
    assert pozivi[0] is None
    assert pozivi[1].startswith(str(tmp_path))

    # Bez pričuve greška nosi poruku sa stdout, nikad praznu.
    monkeypatch.setenv("PRAPROD_NVML_DIR", str(tmp_path / "nema"))
    rezultat = gpu()
    assert "Driver/library version mismatch" in rezultat["greska"]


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


def test_brisanje_pobiranja_provjera():
    from api.upravljanje import provjeri_brisanje
    import pytest
    provjeri_brisanje("paused", "Uzorak 2026", "Uzorak 2026")
    provjeri_brisanje("done", "Uzorak 2026", " Uzorak 2026 ")
    provjeri_brisanje("draft", "Test", "Test")
    with pytest.raises(ValueError):
        provjeri_brisanje("active", "Uzorak 2026", "Uzorak 2026")
    with pytest.raises(ValueError):
        provjeri_brisanje("done", "Uzorak 2026", "krivo")
    with pytest.raises(ValueError):
        provjeri_brisanje("done", "Uzorak 2026", "")


def test_brisanje_pobiranja_u_sucelju():
    podaci = open(os.path.join(KORIJEN, "tvrdnje/podaci_ui.py"),
                  encoding="utf-8").read()
    assert "val-brisi" in podaci and "obrisi_potvrda" in podaci
    api_tekst = open(os.path.join(KORIJEN, "api/upravljanje.py"),
                     encoding="utf-8").read()
    assert "def delete_wave" in api_tekst
    for tablica in ("crawling_domain", "page", "page_resource",
                    "document_text", "text_chunk", "claim_evidence",
                    "upravljanje_log"):
        assert tablica in api_tekst


def test_spremi_mjerenje_servera_upis_i_log():
    import json

    from api.upravljanje import spremi_mjerenje_servera

    izvrseno = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, parametri):
            izvrseno.append((sql, parametri))

        def fetchone(self):
            return (42, "2026-12-31 15:35:00")

    class Veza:
        committed = False

        def cursor(self):
            return Cursor()

        def commit(self):
            self.committed = True

    veza = Veza()
    rez = spremi_mjerenje_servera(
        veza, {"hostname": "ffosai", "cpu_percent": 81.5,
               "disk": {"particije": []}, "gpu": []}, actor="jakopec")
    assert rez == {"id": 42, "measured_at": "2026-12-31 15:35:00"}
    assert veza.committed
    sql, parametri = izvrseno[0]
    assert "INSERT INTO server_metric" in sql
    assert parametri["hostname"] == "ffosai"
    assert json.loads(parametri["disk"]) == {"particije": []}
    log_sql, log_parametri = izvrseno[1]
    assert "upravljanje_log" in log_sql
    assert log_parametri[:4] == ("jakopec", "measure", "server_metric", 42)
