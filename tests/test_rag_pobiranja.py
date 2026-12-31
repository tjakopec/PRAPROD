import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)

from api import upravljanje as api  # noqa: E402


class _Stupac:
    def __init__(self, name):
        self.name = name


class _Kursor:
    """Lažni kursor: bilježi SQL, vraća zadane retke po upitu."""

    def __init__(self, veza):
        self.veza = veza
        self.description = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, parametri=None):
        self.veza.upiti.append((sql, parametri))
        if "FROM crawling c" in sql:
            self.description = [_Stupac("id"), _Stupac("name"),
                                _Stupac("enddate")]
            self._redovi = [(7, "Gotovo", None), (3, "Starije", None)]
        elif "count(*)" in sql:
            self.description = [_Stupac("count")]
            self._redovi = [(0,)]
        else:
            self.description = [_Stupac("id"), _Stupac("isjecak"),
                                _Stupac("slicnost")]
            self._redovi = []

    def fetchall(self):
        return self._redovi

    def fetchone(self):
        return self._redovi[0]


class _Veza:
    def __init__(self):
        self.upiti = []

    def cursor(self):
        return _Kursor(self)


def test_rag_pobiranja_samo_zavrsena_sa_zavrsenim_embeddingom():
    veza = _Veza()
    rez = api.rag_pobiranja(veza)
    assert [r["id"] for r in rez] == [7, 3]
    sql = veza.upiti[0][0]
    assert "c.status = 'done'" in sql
    assert "tc.embedding IS NULL AS bez" in sql
    assert "a.ima_s AND NOT a.ima_bez" in sql


def test_rag_sva_pobiranja_znaci_sva_dostupna():
    veza = _Veza()
    api.search_chunks_vector(veza, [0.1, 0.2])
    sql, parametri = veza.upiti[-1]
    assert "cd.crawling_id = ANY(%s)" in sql
    assert [7, 3] in parametri


def test_rag_jedno_pobiranje():
    veza = _Veza()
    api.search_chunks_vector(veza, [0.1], crawling_id=3)
    _, parametri = veza.upiti[-1]
    assert [3] in parametri and [7, 3] not in parametri


def test_rag_nedostupno_pobiranje_bez_rezultata():
    veza = _Veza()
    assert api.search_chunks_vector(veza, [0.1], crawling_id=99) == []
    assert api.search_chunks(veza, "upit", crawling_id=99)["items"] == []
    # nijedan upit nad chunkovima nije izvršen
    assert all("FROM text_chunk tc" not in sql or "bool_or" in sql
               for sql, _ in veza.upiti)


def test_rag_sucelje_odabir_pobiranja_hr_en():
    ui = open(os.path.join(KORIJEN, "tvrdnje/upravljanje_ui.py"),
              encoding="utf-8").read()
    assert "rag_pobiranja" in ui and '"pobiranje"' in ui
    assert "rag_sva_pobiranja" not in ui  # ADR 0032: samo odabrano
    i18n = open(os.path.join(KORIJEN, "tvrdnje/i18n.py"),
                encoding="utf-8").read()
    for kljuc in ("rag_pobiranje", "rag_sva_pobiranja", "rag_opseg",
                  "rag_nema_pobiranja", "rag_nije_dostupno"):
        assert f'"{kljuc}"' in i18n
    assert "All crawlings" in i18n and "Sva pobiranja" in i18n
