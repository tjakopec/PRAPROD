import pathlib

KORIJEN = pathlib.Path(__file__).resolve().parent.parent
SQL = (KORIJEN / "migracije" / "001_shema_korak1.sql").read_text(encoding="utf-8")


def test_migracija_je_idempotentna_i_bez_brisanja():
    assert "CREATE EXTENSION IF NOT EXISTS vector" in SQL
    assert SQL.count("IF NOT EXISTS") >= 20
    assert "DROP TABLE" not in SQL
    assert "DROP DATABASE" not in SQL.upper().replace("DROP TABLE", "")
    assert "DELETE FROM" not in SQL


def test_kljucni_objekti_koraka_1():
    for objekt in [
        "page_digital_continuity_security",
        "domain_category",
        "document_text",
        "text_chunk",
        "expert",
        "claim_evidence",
        "claim_answer",
        "uq_page_crawling_domain_url",
        "vector(1024)",
        "USING hnsw",
        "robots_allowed",
        "category_id",
        "GRANT SELECT, INSERT, UPDATE, DELETE",
    ]:
        assert objekt in SQL, objekt


def test_pokretac_migracija_postoji():
    tekst = (KORIJEN / "scripts" / "primijeni_migracije.py").read_text(encoding="utf-8")
    assert "DATABASE_URL" in tekst
    assert "schema_migracija" in tekst
