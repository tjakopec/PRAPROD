"""Bot zaštita i fallback preglednikom (ADR 0090): 403 Cloudflare
challenge nije pravo pristupa; stranica se jednom dohvati pravim
preglednikom s poštenim User-Agentom, interaktivna provjera se
ne rješava automatski nego se bilježi nalaz."""
import gzip
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from utils.dohvat import (Odgovor, _raspakiraj, dohvati_s_fallbackom,
                          je_bot_zastita)

CHALLENGE = b"<html><head><title>Just a moment...</title></head></html>"


def test_detekcija_cloudflare_challengea():
    assert je_bot_zastita(403, {"Cf-Mitigated": "challenge"}, b"")
    assert je_bot_zastita(403, {"Server": "cloudflare"}, CHALLENGE)
    assert je_bot_zastita(503, {}, b"challenge-platform script")
    # Običan 403 (pravo pristupa) i 200 nisu bot zaštita.
    assert not je_bot_zastita(403, {}, b"<html>Forbidden</html>")
    assert not je_bot_zastita(200, {}, CHALLENGE)
    assert not je_bot_zastita(404, {}, CHALLENGE)


def test_gzip_raspakiranje():
    tijelo = gzip.compress(b"<html>pozdrav</html>")
    assert _raspakiraj({"Content-Encoding": "gzip"}, tijelo) == \
        b"<html>pozdrav</html>"
    assert _raspakiraj({}, b"sirovo") == b"sirovo"


def _lazni_http(monkeypatch, odgovor):
    import utils.dohvat as dohvat
    monkeypatch.setattr(dohvat, "dohvati",
                        lambda *a, **k: odgovor)


def test_fallback_prihvaca_preglednik(monkeypatch):
    _lazni_http(monkeypatch, Odgovor(
        403, "https://www.057info.hr/", {"Cf-Mitigated": "challenge"},
        CHALLENGE, bot_zastita=True))
    pozivi = []

    def preglednik(url, ua, timeout, max_bytes):
        pozivi.append((url, ua))
        return Odgovor(200, url, {"Content-Type": "text/html"},
                       b"<html>naslovnica</html>", nacin="preglednik")

    odg = dohvati_s_fallbackom("https://www.057info.hr/",
                               "PRAPROD/1.0", preglednik=preglednik)
    assert odg.status == 200 and odg.nacin == "preglednik"
    assert pozivi == [("https://www.057info.hr/", "PRAPROD/1.0")]


def test_fallback_ne_rjesava_captchu(monkeypatch):
    _lazni_http(monkeypatch, Odgovor(
        403, "https://primjer.hr/", {}, CHALLENGE, bot_zastita=True))

    def preglednik(url, ua, timeout, max_bytes):
        return Odgovor(403, url, {}, CHALLENGE, bot_zastita=True,
                       nacin="preglednik")

    odg = dohvati_s_fallbackom("https://primjer.hr/", "PRAPROD/1.0",
                               preglednik=preglednik)
    assert odg.status == 403 and odg.bot_zastita


def test_bez_bot_zastite_nema_fallbacka(monkeypatch):
    _lazni_http(monkeypatch, Odgovor(200, "https://ffos.hr/", {},
                                     b"<html>ok</html>"))

    def preglednik(*a):
        raise AssertionError("preglednik se ne smije zvati")

    odg = dohvati_s_fallbackom("https://ffos.hr/", "PRAPROD/1.0",
                               preglednik=preglednik)
    assert odg.status == 200 and odg.nacin == "http"


def test_statistika_objasnjava_bot_zastitu():
    import statistika_domene as stat
    napomena = stat._napomena_statusa(
        403, {"Cf-Mitigated": "challenge"}, CHALLENGE)
    assert "bot zaštita" in napomena
    assert "nije pravo pristupa" in napomena
    assert stat._napomena_statusa(403, {}, b"Forbidden") == \
        "Status Code: 403"
    assert stat._napomena_statusa(200, {}, b"") == "Status Code: 200"
