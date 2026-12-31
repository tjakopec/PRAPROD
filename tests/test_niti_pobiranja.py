"""Broj niti pobiranja (ADR 0097): postavka, strop, obrazac hr/en."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tvrdnje"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))

import upravljanje as api
import upravljac_opterecenja as uo
import podaci_ui as ui


def test_normaliziraj_niti():
    assert api.normaliziraj_niti(None) == 10
    assert api.normaliziraj_niti("100") == 100
    assert api.normaliziraj_niti(128) == 128
    assert api.normaliziraj_niti(500) == 128  # fizički strop
    assert api.normaliziraj_niti(0) == 1
    assert api.normaliziraj_niti("abc") == 10
    assert api.MAX_NITI == 128


def test_obrazac_novo_i_uredi_hr_en():
    hr = ui.obrazac_novo_pobiranje("hr")
    assert "Broj niti" in hr and 'name="niti"' in hr
    assert 'value="10"' in hr and 'max="128"' in hr
    en = ui.obrazac_novo_pobiranje("en")
    assert "Threads (domains at once, max 128)" in en
    pobiranje = {"id": 1, "status": "paused", "name": "Test",
                 "levels_crawling": 1, "thread_count": 100,
                 "description": ""}
    hr2 = ui.obrazac_uredi_pobiranje(pobiranje, "hr")
    assert 'name="niti"' in hr2 and 'value="100"' in hr2
    en2 = ui.obrazac_uredi_pobiranje(pobiranje, "en")
    assert "Threads" in en2


def test_autoscaler_prati_zbroj_niti():
    # Zbroj niti 110 (100 + 10), velik red: 110 instanci.
    assert uo.zeljene_instance("pobiranje", 5000, 10, 4, niti=110) == 110
    # Strop 128 i kad postavke zbroje više.
    assert uo.zeljene_instance("pobiranje", 5000, 10, 4, niti=300) == 128
    # Malen red: ne diže instance bez posla.
    assert uo.zeljene_instance("pobiranje", 3, 10, 4, niti=100) == 4
    # CPU zaštita i dalje vrijedi.
    assert uo.zeljene_instance("pobiranje", 5000, 90, 20, niti=110) == 20
    assert uo.zeljene_instance("pobiranje", 5000, 96, 20, niti=110) == 16
    assert uo.VRSTE["pobiranje"]["max"] == 128


def test_crawler_strop_u_upitu():
    izvor = open(os.path.join(os.path.dirname(__file__), "..",
                              "crawler", "core", "engine.py"),
                 encoding="utf-8").read()
    assert "c2.thread_count" in izvor
    assert "pg_advisory_xact_lock" in izvor


def test_migracija_029():
    sql = open(os.path.join(os.path.dirname(__file__), "..",
                            "migracije", "029_broj_niti_pobiranja.sql"),
               encoding="utf-8").read()
    assert "thread_count" in sql and "BETWEEN 1 AND 128" in sql
    assert "DEFAULT 10" in sql
