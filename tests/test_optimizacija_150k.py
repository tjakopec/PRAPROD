"""Optimizacija za 150.000 domena (ADR 0130): kanonski dokument,
faze OCR/embedding/portovi, round-robin, zadnja razina samo
poddomene, ploča redom izvođenja, brisanje u serijama."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))

import poslovi_ploca as pp  # noqa: E402
import skeniranje_portova as sp  # noqa: E402


def _sadrzaj(*dijelovi):
    with open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8") as f:
        return f.read()


def test_migracija_041():
    sql = _sadrzaj("migracije", "041_optimizacija_150k.sql")
    assert "last_level_subdomains_only" in sql
    assert "CREATE TABLE IF NOT EXISTS crawling_document" in sql
    assert "CREATE TABLE IF NOT EXISTS document_page" in sql
    assert "found_at" in sql
    # dokument bez datuma: vrijeme je samo u veznoj tablici
    dokument = sql.split("CREATE TABLE IF NOT EXISTS crawling_document")[1]
    dokument = dokument.split(");")[0]
    assert "found_at" not in dokument and "created_at" not in dokument
    assert "idx_resource_crawling_domain" in sql
    assert "DROP" not in sql.upper().replace("ON DELETE", "")


def test_udp_samo_poznati_portovi():
    naredba = sp.nmap_naredba("192.0.2.1", "udp", udp_portovi=[53, 123])
    assert "U:53,123" in naredba
    assert "U:1-65535" not in naredba
    zadana = sp.nmap_naredba("192.0.2.1", "udp")
    assert "U:1-65535" not in " ".join(zadana)
    tcp = sp.nmap_naredba("192.0.2.1", "tcp")
    assert "T:1-65535" in tcp


def test_ploca_redom_izvodjenja():
    vrste = [{"kljuc": k} for k in (
        "portovi", "embedding", "ocr", "mrezna", "pobiranje",
        "tehnologije", "snimke")]
    poredane = [v["kljuc"] for v in pp.poredaj_vrste(vrste)]
    assert poredane == ["pobiranje", "tehnologije", "snimke",
                        "mrezna", "ocr", "embedding", "portovi"]


def test_faze_nakon_pobiranja():
    ocr = _sadrzaj("scripts", "vision_ocr_dokumenata.py")
    emb = _sadrzaj("scripts", "embedding_chunkova.py")
    portovi = _sadrzaj("scripts", "skeniranje_portova.py")
    for tekst in (ocr, emb, portovi):
        assert "q.status IN ('queued','running')" in tekst
    # embedding dokumenta čeka OCR
    assert "pr.ocr_checked_at IS NULL" in emb
    # OCR jednom po kanonskom dokumentu (predstavnik)
    assert "o.document_id = pr.document_id AND o.id < pr.id" in ocr


def test_round_robin_i_zadnja_razina():
    engine = _sadrzaj("crawler", "core", "engine.py")
    assert "ROUND_ROBIN_STRANICA" in engine
    assert "round_robin" in engine
    assert "last_level_subdomains_only" in engine
    procesor = _sadrzaj("crawler", "core", "page_processor.py")
    assert "last_level_subdomains_only" in procesor
    resursi = _sadrzaj("crawler", "core", "resource_handler.py")
    assert "_vezi_dokument" in resursi
    assert "document_page" in resursi


def test_brisanje_u_serijama_bez_or():
    api = _sadrzaj("api", "upravljanje.py")
    brisanje = api.split("def delete_wave")[1]
    assert "VELICINA_SERIJE_BRISANJA" in api
    assert "OR document_text_id" not in brisanje
    assert "OR page_id" not in brisanje
    assert brisanje.count("conn.commit()") >= 3


def test_opcija_u_sucelju_hr_en():
    import i18n
    for lang in ("hr", "en"):
        assert i18n.t("zadnja_razina_samo_poddomene", lang)
        assert i18n.t("dokument_pronaden", lang)
        assert i18n.t("dokument_pojavljivanja", lang)
    ui = _sadrzaj("tvrdnje", "podaci_ui.py")
    assert ui.count("zadnja_razina_samo_poddomene") >= 2
