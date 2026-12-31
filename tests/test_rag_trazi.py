import os
import sys
from contextlib import contextmanager

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))
sys.path.insert(0, KORIJEN)

import upravljanje_ui as ui  # noqa: E402


def _ekran(lang, monkeypatch):
    @contextmanager
    def lazna_veza():
        yield object()

    monkeypatch.setattr(ui, "_spoji", lazna_veza)
    monkeypatch.setattr(ui.api, "rag_pobiranja",
                        lambda conn: [{"id": 7, "name": "Gotovo"}])
    return ui.ekran_rag({}, lang)


def test_rag_gumb_trazi_polje_upit_hr(monkeypatch):
    html = _ekran("hr", monkeypatch)
    assert '<button type="submit">Traži</button>' in html
    assert "Upit <input" in html
    assert "Upit za semantičku pretragu sadržaja stranica i dokumenata" in html
    assert "Pretraga tvrdnji" not in html


def test_rag_gumb_search_polje_query_en(monkeypatch):
    html = _ekran("en", monkeypatch)
    assert '<button type="submit">Search</button>' in html
    assert "Query <input" in html
    assert "Search claims" not in html


def test_ostali_filtri_zadrzavaju_natpis():
    html = ui._filtri("/stranice", [("q", "Oznaka", "", None)], "hr")
    assert '<button type="submit">Pretraga tvrdnji</button>' in html
