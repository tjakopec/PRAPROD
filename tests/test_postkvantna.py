import os, sys
KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(KORIJEN, "scripts"))
from postkvantna_provjera import client_hello, parse_server_hello, PQ_GRUPE

def test_client_hello_i_parse():
    hello = client_hello("primjer.hr", PQ_GRUPE["X25519MLKEM768"])
    assert hello[0] == 0x16 and len(hello) > 1200
    assert parse_server_hello(b"\x15\x03\x03\x00\x02\x02\x28") is None

def test_shema_i_api():
    sql = open(os.path.join(KORIJEN, "migracije/004_postkvantna.sql"),
               encoding="utf-8").read()
    assert "domain_pq_tls" in sql and "crawling_domain" in sql
    assert "pq_supported" in sql and "pq_groups" in sql
    api = open(os.path.join(KORIJEN, "api/upravljanje.py"),
               encoding="utf-8").read()
    assert "def list_pq_tls" in api and "def pq_aggregates" in api
    app = open(os.path.join(KORIJEN, "tvrdnje/app.py"), encoding="utf-8").read()
    assert '"/postkvantna"' in app
