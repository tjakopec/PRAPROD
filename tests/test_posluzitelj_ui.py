"""Poslužitelj UI (ADR 0047): grupirani paneli umjesto sirovog JSON-a."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import upravljanje_ui as ui  # noqa: E402

ZADNJE = {
    "hostname": "ffosai", "measured_at": "2026-12-31 10:05:00",
    "uptime_s": 90061, "cpu_percent": 82.5,
    "load1": 20.1, "load5": 18.0, "load15": 15.5,
    "ram_total_bytes": 512 * 2**30, "ram_used_bytes": 300 * 2**30,
    "swap_total_bytes": 8 * 2**30, "swap_used_bytes": 0,
    "disk": {"particije": [
        {"mount": "/", "total": 3500 * 2**30, "used": 402 * 2**30,
         "free": 3098 * 2**30, "percent": 11.5},
        {"mount": "/boot", "total": 2 * 2**30, "used": 1 * 2**30,
         "free": 1 * 2**30, "percent": 50.0}],
        "direktoriji": [
            {"path": "/opt/praprod/podaci", "bytes": 10 * 2**30, "files": 123},
            {"path": "/opt/praprod/snimke", "bytes": 2**30, "files": 7}]},
    "gpu": [
        {"index": 0, "name": "NVIDIA L40", "util_percent": 95,
         "vram_total_mib": 49152, "vram_used_mib": 40000,
         "temp_c": 61, "power_w": 210},
        {"index": 1, "name": "NVIDIA L40", "util_percent": 40,
         "vram_total_mib": 49152, "vram_used_mib": 20000,
         "temp_c": 55, "power_w": 150}],
    "models": {"vllm": ["qwen3-coder:30b"],
               "ollama_ucitani": [{"name": "bge-m3", "size_vram": 2**30}],
               "ollama_dostupni": ["bge-m3", "qwen3-vl"]},
    "ai_activity": {"vllm_zahtjevi_u_tijeku": 3, "vllm_zahtjevi_u_redu": 1},
    "services": {"praprod-tvrdnje": "active", "ollama": "active",
                 "praprod-w3c": "failed"},
    "cron": [{"izvor": "crontab", "linija": "*/5 * * * * mjerenje"}],
    "network": {"sucelja": [{"name": "eno1", "rx_bytes": 5 * 2**30,
                             "tx_bytes": 2 * 2**30}]},
}
POVIJEST = {"items": [dict(ZADNJE)], "page": 1, "pages": 3, "total": 25}


def test_hr_paneli_i_vrijednosti():
    html = ui.prikaz_posluzitelja(ZADNJE, POVIJEST, {}, "hr")
    for tekst in ("ffosai", "82,5 %", "Procesor i memorija", "Disk",
                  "/opt/praprod/podaci", "GPU 0", "NVIDIA L40", "61 °C",
                  "AI modeli i aktivnost", "qwen3-coder:30b", "bge-m3",
                  "Servisi", "2/3", "praprod-w3c", "Mreža", "eno1",
                  "Povijest mjerenja", "1 dana 1 h 1 min"):
        assert tekst in html, tekst
    # sirovi ključevi i JSON više se ne ispisuju
    for sirovo in ("cpu_percent", "ram_used_bytes", "ollama_ucitani",
                   "{&quot;", "measured_at"):
        assert sirovo not in html, sirovo


def test_en_oznake():
    html = ui.prikaz_posluzitelja(ZADNJE, POVIJEST, {}, "en")
    for tekst in ("Processor and memory", "AI models and activity",
                  "Services", "Network", "Measurement history", "Uptime"):
        assert tekst in html, tekst


def test_trake_boje_po_zauzecu():
    assert "srv-ok" in ui._srv_traka(11.5, "hr")
    assert "srv-upozorenje" in ui._srv_traka(82.5, "hr")
    assert "srv-lose" in ui._srv_traka(95, "hr")
    assert "nema podatka" in ui._srv_traka(None, "hr")


def test_bez_mjerenja_i_json_string():
    assert "Još nema mjerenja" in ui.prikaz_posluzitelja({}, POVIJEST, {}, "hr")
    zadnje = dict(ZADNJE, disk='{"particije": [], "direktoriji": []}',
                  gpu="[]", services="{}")
    html = ui.prikaz_posluzitelja(zadnje, POVIJEST, {}, "hr")
    assert "nema podatka" in html


def test_greske_samo_bez_podatka():
    zadnje = dict(ZADNJE, gpu={"greska": "nvidia-smi nedostupan"},
                  models=dict(ZADNJE["models"], vllm_greska="prvi kandidat pao"))
    html = ui.prikaz_posluzitelja(zadnje, POVIJEST, {}, "hr")
    assert "nvidia-smi nedostupan" in html
    assert "prvi kandidat pao" not in html  # vLLM popis postoji
    assert "nema podatka" in html


def test_gumb_izmjeri_sada_hr_en_i_bez_mjerenja():
    hr = ui.prikaz_posluzitelja(ZADNJE, POVIJEST, {}, "hr")
    assert 'action="/upravljanje/posluzitelj-izmjeri"' in hr
    assert "Izmjeri sada" in hr and "Mjerenje u tijeku" in hr
    en = ui.prikaz_posluzitelja(ZADNJE, POVIJEST, {}, "en")
    assert "Measure now" in en and "Measuring" in en
    bez = ui.prikaz_posluzitelja({}, POVIJEST, {}, "hr")
    assert "Izmjeri sada" in bez


def test_izmjeri_sada_mjeri_pa_sprema_s_actorom(monkeypatch):
    spremljeno = {}

    class Spoj:
        def __enter__(self):
            return "veza"

        def __exit__(self, *args):
            return False

    def spremi(conn, mjerenje, actor):
        spremljeno.update(conn=conn, mjerenje=mjerenje, actor=actor)
        return {"id": 7, "measured_at": "2026-12-31 15:35:00"}

    monkeypatch.setattr(ui.api, "spremi_mjerenje_servera", spremi)
    rez = ui.izmjeri_posluzitelj_sada(
        "jakopec", spoj=Spoj, izmjeri=lambda: {"hostname": "ffosai"})
    assert rez["id"] == 7
    assert spremljeno == {"conn": "veza", "mjerenje": {"hostname": "ffosai"},
                          "actor": "jakopec"}


def test_akcija_izmjeri_vraca_na_posluzitelj(monkeypatch):
    pozvano = []
    monkeypatch.setattr(ui, "izmjeri_posluzitelj_sada",
                        lambda actor: pozvano.append(actor))
    assert ui.obradi_akciju("posluzitelj-izmjeri", {}, "jakopec") == \
        "/posluzitelj"
    assert pozvano == ["jakopec"]
