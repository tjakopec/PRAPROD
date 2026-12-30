import os

KORIJEN = os.path.join(os.path.dirname(__file__), "..")


def _citaj(*dijelovi):
    return open(os.path.join(KORIJEN, *dijelovi), encoding="utf-8").read()


def test_migracija_w3c():
    sql = _citaj("migracije", "003_w3c.sql")
    for objekt in ("page_w3c_result", "page_w3c_error", "REFERENCES page(id)",
                   "kind", "line_no", "column_no", "idx_w3c_error_kind_type"):
        assert objekt in sql, objekt
    assert "DROP TABLE" not in sql


def test_validator_lokalan_bez_vanjskog_servisa():
    skripta = _citaj("scripts", "w3c_validacija.py")
    assert "vnu" in skripta and "--css" in skripta
    assert "validator.w3.org" not in skripta
    assert "page_w3c_error" in skripta
    assert "page_technical_metrics" in skripta


def test_api_i_sucelje_w3c():
    api = _citaj("api", "upravljanje.py")
    for funkcija in ("list_w3c_results", "list_w3c_errors", "w3c_aggregates"):
        assert f"def {funkcija}" in api
    app = _citaj("tvrdnje", "app.py")
    assert '"/w3c"' in app and "_w3c_stranica" in app
    assert "nav_w3c" in app
