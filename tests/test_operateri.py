"""Uloge operatera i program Operateri (ADR 0080)."""
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

os.environ.pop("DATABASE_URL", None)
import uloge  # noqa: E402
import i18n  # noqa: E402
from api import upravljanje as api  # noqa: E402


def test_voditelj_sve_ostali_po_ulogama():
    uloge.osvjezi()
    assert uloge.je_voditelj("jakopec")
    for ovlast in api.OVLASTI:
        assert uloge.smije("jakopec", ovlast)
    # stručnjak: tvrdnje, RAG, izvoz; ne operateri/poslužitelj
    assert uloge.smije("velagic", "tvrdnje")
    assert uloge.smije("velagic", "rag")
    assert not uloge.smije("velagic", "operateri")
    assert not uloge.smije("velagic", "posluzitelj")
    # asistent: priprema pobiranja, bez upravljanja pobiranjima
    assert uloge.smije("begovic", "priprema_pobiranja")
    assert not uloge.smije("begovic", "upravljanje_pobiranjima")
    assert not uloge.smije("begovic", "rag")
    # administrativno: izvještaji i izvoz, bez tehničkih postavki
    assert uloge.smije("erzic", "izvjestaji")
    assert uloge.smije("erzic", "izvoz")
    assert not uloge.smije("erzic", "sifrarnici")
    assert not uloge.smije("nepoznat", "pregled")


def test_migracija_uloge_i_suradnici():
    kod = open(os.path.join(KORIJEN, "migracije",
                            "023_uloge_operatera.sql"),
               encoding="utf-8").read()
    for dio in ("operator_role", "'voditelj'", "'strucnjak'",
                "'asistent'", "'administrativno'", "Nikolina Begović",
                "Bruno Eržić", "role_code", "permissions",
                "ON CONFLICT (code) DO NOTHING"):
        assert dio in kod, dio
    assert "DROP TABLE" not in kod


def test_i18n_operateri_hr_en():
    for kljuc in ("nav_operateri", "uloge_operatera", "ovlasti",
                  "ovlast_sve", "ovlast_priprema_pobiranja"):
        assert i18n.t(kljuc, "hr") != kljuc
        assert i18n.t(kljuc, "en") != kljuc
    assert i18n.t("nav_operateri", "hr") == "Operateri"
    assert i18n.t("nav_operateri", "en") == "Operators"


class _Cur:
    def __init__(self, conn):
        self.conn = conn
        self.description = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, par=()):
        self.conn.upiti.append((sql, par))
        self.conn.zadnji = (sql, par)

    def fetchone(self):
        sql, par = self.conn.zadnji
        if "FROM operator_role" in sql:
            return (1,)
        if "FROM expert" in sql and "role_code, is_active" in sql:
            return self.conn.postojeci
        if "count(*)" in sql:
            return (self.conn.voditelja,)
        return (7,)


class _Conn:
    def __init__(self, postojeci=None, voditelja=0):
        self.upiti = []
        self.zadnji = ("", ())
        self.postojeci = postojeci
        self.voditelja = voditelja

    def cursor(self):
        return _Cur(self)

    def commit(self):
        pass


def test_zastita_zadnjeg_voditelja_i_samog_sebe():
    # degradacija jedinog voditelja odbija se
    conn = _Conn(postojeci=("voditelj", True), voditelja=0)
    try:
        api.upsert_operator(conn, "jakopec", "Tomislav Jakopec",
                            "strucnjak", actor="drugi")
        raise AssertionError("moralo je odbiti")
    except ValueError as ex:
        assert "bez aktivnog voditelja" in str(ex)
    # vlastita uloga se ne mijenja
    conn = _Conn(postojeci=("voditelj", True), voditelja=1)
    try:
        api.upsert_operator(conn, "jakopec", "Tomislav Jakopec",
                            "strucnjak", actor="jakopec")
        raise AssertionError("moralo je odbiti")
    except ValueError as ex:
        assert "sami sebi" in str(ex)
    # običan upis prolazi i bilježi se
    conn = _Conn(postojeci=None)
    rez = api.upsert_operator(conn, "begovic", "Nikolina Begović",
                              "asistent", actor="jakopec")
    assert rez["role_code"] == "asistent"
    assert any("upravljanje_log" in sql for sql, _ in conn.upiti)
