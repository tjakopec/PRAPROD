"""PRAPROD domena: nagrada za najbolju domenu (ADR 0094)."""
import datetime
import os
import sys

KORIJEN = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, KORIJEN)
sys.path.insert(0, os.path.join(KORIJEN, "tvrdnje"))

os.environ.pop("DATABASE_URL", None)
import i18n  # noqa: E402
from api import praprod_domena as nagrada  # noqa: E402


def _kriteriji():
    return [{"code": kod, "name_hr": v[0], "name_en": v[1],
             "description_hr": v[2], "description_en": v[3],
             "weight": float(v[4]), "sort_order": v[5],
             "config": dict(v[6]), "is_active": True}
            for kod, v in nagrada.ZADANI_KRITERIJI.items()]


def _domena(host="primjer.hr", **izmjene):
    red = {
        "host": host, "crawling_domain_id": 1,
        "status_code": 200, "response_time_ms": 100,
        "pq_measured_at": datetime.datetime(
            2026, 12, 31, tzinfo=datetime.timezone.utc),
        "pq_tls_version": "TLSv1.3",
        "pq_cipher": "TLS_AES_256_GCM_SHA384",
        "pq_groups": ["X25519MLKEM768"],
        "pq_cert_signature_algorithm": "sha256WithRSAEncryption",
        "pq_cert_public_key_algorithm": "rsaEncryption",
        "pq_cert_key_size": 2048,
        "pq_cert_not_after": datetime.datetime(
            2027, 12, 31, tzinfo=datetime.timezone.utc),
        "pq_error": None,
        "lh_performance": 90, "lh_accessibility": 95,
        "lh_best_practices": 100, "lh_seo": 100,
        "w3c_checked_at": datetime.datetime(
            2026, 12, 31, tzinfo=datetime.timezone.utc),
        "w3c_html_errors": 0, "w3c_html_warnings": 0,
        "w3c_css_errors": 0, "w3c_css_warnings": 0,
        "country_code": "HR", "country_name": "Croatia",
        "city_name": "Osijek", "cloud_system_id": None,
        "geo_cloud_system_id": None,
        "technologies_checked_at": datetime.datetime(
            2026, 12, 31, tzinfo=datetime.timezone.utc),
        "tehnologija_broj": 8, "tehnologija_kategorija": 4,
        "tehnologija_pouzdanost": 100,
    }
    red.update(izmjene)
    return red


def test_potpun_red_i_tezine_zbroj_100():
    kriteriji = _kriteriji()
    assert sum(k["weight"] for k in kriteriji) == 100
    top, izostavljeno, ukupno = nagrada.poredak(
        [_domena()], kriteriji,
        sada=datetime.datetime(2026, 12, 31,
                                tzinfo=datetime.timezone.utc))
    assert (len(top), izostavljeno, ukupno) == (1, 0, 1)
    # TLS: 50 PQ + 20 TLS1.3 + 15 cipher + 10 klasični cert = 95.
    assert top[0]["ocjene"]["tls_postkvantna"] == 95
    assert top[0]["ocjene"]["lokacija"] == 100
    assert top[0]["ukupno"] > 95


def test_nepotpuna_domena_se_izostavlja():
    kriteriji = _kriteriji()
    bez_lighthousea = _domena("bez.hr", lh_performance=None)
    bez_pq = _domena("bezpq.hr", pq_measured_at=None)
    top, izostavljeno, ukupno = nagrada.poredak(
        [_domena(), bez_lighthousea, bez_pq], kriteriji)
    assert [r["host"] for r in top] == ["primjer.hr"]
    assert (izostavljeno, ukupno) == (2, 3)
    # Deaktiviran kriterij više ne izostavlja domenu.
    for k in kriteriji:
        if k["code"] == "lighthouse_performanse":
            k["is_active"] = False
    top, izostavljeno, _ = nagrada.poredak(
        [bez_lighthousea], kriteriji)
    assert len(top) == 1 and izostavljeno == 0


def test_lokacija_hrvatska_europa_svijet_i_cloud():
    kriteriji = _kriteriji()
    ocjene = lambda red: nagrada.ocjene_kriterija(  # noqa: E731
        red, kriteriji)["lokacija"]
    assert ocjene(_domena(country_code="HR")) == 100
    assert ocjene(_domena(country_code="DE")) == 60
    assert ocjene(_domena(country_code="US")) == 25
    # Cloud anycast: lokacija nepoznata, domena se izostavlja.
    assert ocjene(_domena(cloud_system_id=1)) is None
    top, izostavljeno, _ = nagrada.poredak(
        [_domena(cloud_system_id=1)], kriteriji)
    assert top == [] and izostavljeno == 1


def test_top10_i_normalizacija_tezina():
    kriteriji = _kriteriji()
    for k in kriteriji:
        k["weight"] *= 3  # zbroj 300, normalizacija daje isto
    redovi = [_domena(f"d{i:02d}.hr", lh_performance=i)
              for i in range(15)]
    top, izostavljeno, ukupno = nagrada.poredak(redovi, kriteriji)
    assert len(top) == 10 and ukupno == 15 and izostavljeno == 0
    assert top[0]["host"] == "d14.hr"
    assert top[0]["ukupno"] > top[-1]["ukupno"]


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


class _Conn:
    def __init__(self):
        self.upiti = []
        self.committed = False

    def cursor(self):
        return _Cur(self)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass


def test_spremi_kriterije_validacija_i_audit():
    # Bez baze kriteriji() pada na zadane; spremanje ipak piše sve.
    conn = _Conn()
    try:
        nagrada.spremi_kriterije(
            conn, {"lokacija": {"config": {"hrvatska": 10,
                                           "europa": 60,
                                           "svijet": 25}}},
            actor="jakopec")
        raise AssertionError("moralo je odbiti redoslijed bodova")
    except ValueError as ex:
        assert "Hrvatska" in str(ex)
    conn = _Conn()
    nagrada.spremi_kriterije(
        conn, {"lokacija": {"weight": 30,
                            "config": {"hrvatska": 100,
                                       "europa": 50,
                                       "svijet": 10}}},
        actor="jakopec")
    assert conn.committed
    assert any("award_criterion" in sql for sql, _ in conn.upiti)
    assert any("upravljanje_log" in sql for sql, _ in conn.upiti)


def test_migracija_i_i18n():
    kod = open(os.path.join(
        KORIJEN, "migracije", "027_praprod_domena_nagrada.sql"),
        encoding="utf-8").read()
    for dio in ("award_criterion", "'tls_postkvantna'", "'lokacija'",
                '"hrvatska": 100', "ON CONFLICT (code) DO NOTHING",
                "027_praprod_domena_nagrada.sql"):
        assert dio in kod, dio
    assert "DROP TABLE" not in kod
    for kljuc in ("nav_praprod_domena", "praprod_domena_opis",
                  "praprod_domena_metodologija",
                  "praprod_domena_izostavljeno",
                  "praprod_domena_kriteriji"):
        assert i18n.t(kljuc, "hr") != kljuc
        assert i18n.t(kljuc, "en") != kljuc
    assert i18n.t("nav_praprod_domena", "hr") == "PRAPROD domena"


def test_ekran_hr_en_s_laznim_podacima(monkeypatch):
    import upravljanje_ui
    kriteriji = _kriteriji()
    monkeypatch.setattr(upravljanje_ui, "_spoji",
                        lambda: _ConnCtx())
    monkeypatch.setattr(upravljanje_ui.api_nagrada, "kriteriji",
                        lambda conn: kriteriji)
    monkeypatch.setattr(upravljanje_ui.api_nagrada, "kandidati",
                        lambda conn, pid: [_domena(),
                                           _domena("bez.hr",
                                                   lh_seo=None)])
    for lang, naslov in (("hr", "PRAPROD domena"),
                         ("en", "PRAPROD domain")):
        html = upravljanje_ui.ekran_praprod_domena(
            {}, lang, pobiranje_id=16, voditelj=True)
        assert naslov in html
        assert "primjer.hr" in html
        assert "bez.hr" not in html  # nepotpuna izostavljena
        assert "tezina_lokacija" in html
        assert "lokacija_hrvatska" in html
    # Operater bez ovlasti voditelja ne vidi obrazac težina.
    html = upravljanje_ui.ekran_praprod_domena(
        {}, "hr", pobiranje_id=16, voditelj=False)
    assert "tezina_lokacija" not in html


class _ConnCtx(_Conn):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False
