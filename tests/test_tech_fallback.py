import os
def test_fallback_u_kodu():
    kod = open(os.path.join(os.path.dirname(__file__), "..",
                            "tech_analyzer.py"), encoding="utf-8").read()
    assert "lokalni fallback" in kod and "WordPress" in kod
