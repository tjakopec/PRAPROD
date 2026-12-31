"""DNS sigurnost pošte (ADR 0099): prikupljanje, procjena hr/en,
agregat, migracija i prikaz u panelu statistike domene."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import dns_posta_procjena as procjena  # noqa: E402
import statistika_domene as stat  # noqa: E402

DOBRA = {
    "mx_records": ["10 mail.example.hr"],
    "spf_record": "v=spf1 mx -all",
    "dkim_selectors": ["google"],
    "dmarc_record": "v=DMARC1; p=reject; rua=mailto:dmarc@example.hr",
    "mta_sts_record": "v=STSv1; id=20261231",
    "mta_sts_policy": "version: STSv1\nmode: enforce\nmx: mail.example.hr\n",
    "tls_rpt_record": "v=TLSRPTv1; rua=mailto:tls@example.hr",
    "bimi_record": None,
    "caa_records": ['0 issue "letsencrypt.org"'],
    "dnssec_enabled": True,
    "mail_security_checked_at": "2026-12-31 23:00",
}


def kodovi(p):
    return [n["kod"] for n in p["nalazi"]]


def test_dobra_domena():
    for lang in ("hr", "en"):
        p = procjena.procjeni(DOBRA, lang)
        assert p["ocjena"] == "dobra", kodovi(p)
        assert "spf_ok" in kodovi(p) and "dmarc_reject" in kodovi(p)
        assert "mta_sts_ok" in kodovi(p) and "dkim_ok" in kodovi(p)


def test_slaba_domena_bez_spf_dmarc():
    p = procjena.procjeni({**DOBRA, "spf_record": None,
                           "dmarc_record": None}, "hr")
    assert p["ocjena"] == "slaba"
    assert "spf_nema" in kodovi(p) and "dmarc_nema" in kodovi(p)


def test_spf_plus_all_i_lookup():
    p = procjena.procjeni({**DOBRA, "spf_record": "v=spf1 +all"}, "en")
    assert "spf_plus_all" in kodovi(p) and p["ocjena"] == "slaba"
    spf = "v=spf1 " + " ".join(f"include:_spf{i}.example.hr"
                               for i in range(11)) + " -all"
    p = procjena.procjeni({**DOBRA, "spf_record": spf}, "hr")
    assert "spf_lookup" in kodovi(p)


def test_dmarc_none_pct_bez_rua():
    p = procjena.procjeni(
        {**DOBRA, "dmarc_record": "v=DMARC1; p=none; pct=50"}, "hr")
    assert {"dmarc_none", "dmarc_pct", "dmarc_bez_rua"} <= set(kodovi(p))
    assert p["ocjena"] == "djelomicna"


def test_mta_sts_testing_i_bez_policy():
    p = procjena.procjeni(
        {**DOBRA, "mta_sts_policy": "version: STSv1\nmode: testing\n"}, "hr")
    assert "mta_sts_testing" in kodovi(p)
    p = procjena.procjeni({**DOBRA, "mta_sts_policy": None}, "en")
    assert "mta_sts_bez_policy" in kodovi(p)


def test_bez_mjerenja():
    p = procjena.procjeni({}, "hr")
    assert p["ocjena"] == "nepoznato"
    assert kodovi(p) == ["nema_mjerenja"]


def test_null_mx_bez_dkim_mta_sts_upozorenja():
    p = procjena.procjeni({**DOBRA, "mx_records": ["0 ."],
                           "dkim_selectors": [], "mta_sts_record": None,
                           "mta_sts_policy": None,
                           "tls_rpt_record": None}, "hr")
    assert "mx_null" in kodovi(p)
    assert "dkim_nema" not in kodovi(p)
    assert "mta_sts_nema" not in kodovi(p)


def test_agregat_bez_naziva_domena():
    a = procjena.agregat([DOBRA, {**DOBRA, "spf_record": None}])
    assert a["mjereno"] == 2
    assert a["ocjene"] == {"dobra": 1, "slaba": 1}
    assert a["slabe_tocke"][0] == {"kod": "spf_nema", "n": 1}
    assert "example" not in str(a)


def test_prikupljanje_zapisa_i_dmarc_naslijedivanje():
    zapisi = {
        ("_dmarc.example.hr", "TXT"): ["v=DMARC1; p=reject"],
        ("google._domainkey.www.example.hr", "TXT"): ["v=DKIM1; p=abc"],
        ("_mta-sts.www.example.hr", "TXT"): ["v=STSv1; id=1"],
        ("_smtp._tls.www.example.hr", "TXT"): ["v=TLSRPTv1; rua=mailto:t@e.hr"],
        ("default._bimi.www.example.hr", "TXT"): ["v=BIMI1; l=https://e.hr/l.svg"],
        ("www.example.hr", "CAA"): ['0 issue "letsencrypt.org"'],
    }
    posta = stat.dns_posta_podaci(
        "www.example.hr", lambda ime, tip: zapisi.get((ime, tip), []),
        dohvat_policy=lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert posta["dmarc_record"] == "v=DMARC1; p=reject"
    assert posta["dkim_selectors"] == ["google"]
    assert posta["mta_sts_record"] and posta["mta_sts_policy"] is None
    assert posta["tls_rpt_record"] and posta["bimi_record"]
    assert posta["caa_records"] == ['0 issue "letsencrypt.org"']
    assert stat.nadredena_domena("a.b.example.com.hr") == "example.com.hr"
    assert stat.nadredena_domena("example.hr") == "example.hr"


def test_migracija_030_i_backlog():
    korijen = os.path.join(os.path.dirname(__file__), "..")
    sql = open(os.path.join(
        korijen, "migracije/030_dns_sigurnost_poste.sql")).read()
    for stupac in ("dkim_selectors", "mta_sts_record", "mta_sts_policy",
                   "tls_rpt_record", "bimi_record", "caa_records",
                   "mail_security_checked_at"):
        assert stupac in sql
    assert "DROP TABLE" not in sql.upper() and "DROP COLUMN" not in sql.upper()
    backlog = open(os.path.join(korijen, "docs/backlog.md")).read()
    assert "nakon prvog uspješnog" in backlog
    assert "Promjena kao zaseban događaj" in backlog


def test_panel_statistike_hr_en():
    import podaci_ui
    domena = {**DOBRA, "id": 1, "domainname": "example.hr"}
    for lang, naslov in (("hr", "DNS sigurnost pošte"),
                         ("en", "Mail DNS security")):
        html = podaci_ui._panel_statistike_domene(domena, lang)
        assert naslov in html
        assert "google" in html and "letsencrypt.org" in html
