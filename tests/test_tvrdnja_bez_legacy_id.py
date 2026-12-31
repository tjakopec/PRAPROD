"""Tvrdnje nastale u sustavu (OCR/vision) nemaju legacy_id.

Popis ih je prikazivao s id=None, poveznica /tvrdnja/None vraćala je
golo "Nema" na praznom zaslonu. Identifikator je COALESCE(legacy_id, id)
u popisu, odgovorima i upisu odgovora, a nepostojeća tvrdnja prikazuje
se unutar okvira aplikacije (hr/en), ne kao goli tekst.
"""
import pathlib

KORIJEN = pathlib.Path(__file__).resolve().parent.parent
APP = (KORIJEN / "tvrdnje" / "app.py").read_text(encoding="utf-8")
I18N = (KORIJEN / "tvrdnje" / "i18n.py").read_text(encoding="utf-8")


def test_id_tvrdnje_je_coalesce_legacy_i_id():
    assert "COALESCE(cl.legacy_id, cl.id) AS id" in APP
    assert "ORDER BY COALESCE(cl.legacy_id, cl.id)" in APP
    # odgovori se vežu na isti identifikator
    assert "SELECT COALESCE(cl.legacy_id, cl.id), e.slug" in APP


def test_odgovor_radi_i_bez_legacy_id():
    assert "(cl.legacy_id = %s OR (cl.legacy_id IS NULL" in APP
    assert "WHERE legacy_id = %s OR (legacy_id IS NULL" in APP


def test_nema_tvrdnje_u_okviru_hr_en():
    assert '"tvrdnja_nema"' in I18N
    assert "No such claim" in I18N
    dio = APP.split("def _tvrdnja")[1].split("def _pobiranje_filtri")[0]
    assert 'self._posalji("Nema", 404)' not in dio
    assert "tvrdnja_nema_opis" in dio
