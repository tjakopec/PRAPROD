"""Uloge i ovlasti operatera (ADR 0080).

Voditelj projekta ima sve ovlasti i upravlja ostalim operaterima u
programu „Operateri“; ostali su predmetni stručnjaci, asistenti i
administrativno osoblje. Izvor istine je baza (operator_role +
expert.role_code, migracija 023); kad baza nije dostupna (testovi,
pričuva), vrijede zadane uloge iz ovog modula. Učitavanje se
predmemorira 30 s da provjera ovlasti ne opterećuje bazu.
"""
import json
import os
import time

# kod uloge: (naziv hr, naziv en, ovlasti)
ZADANE_ULOGE = {
    "voditelj": ("Voditelj projekta", "Project lead", ("sve",)),
    "strucnjak": ("Predmetni stručnjak", "Subject expert",
                  ("pregled", "tvrdnje", "rag", "izvoz")),
    "asistent": ("Asistent", "Assistant",
                 ("pregled", "tvrdnje", "priprema_pobiranja")),
    "administrativno": ("Administrativno osoblje",
                        "Administrative staff",
                        ("pregled", "izvjestaji", "izvoz")),
}

# slug: zadana uloga (pričuva dok se baza ne učita)
ZADANE_ULOGE_OPERATERA = {
    "jakopec": "voditelj",
    "hasenay": "strucnjak", "horvat": "strucnjak",
    "velagic": "strucnjak", "selthofer": "strucnjak",
    "hocenski": "strucnjak", "volner": "strucnjak",
    "dukic": "strucnjak",
    "begovic": "asistent",
    "erzic": "administrativno",
}

_PREDMEMORIJA = {"vrijeme": 0.0, "operateri": None, "uloge": None}
TRAJANJE_S = 30


def _iz_baze():
    """({slug: {role_code, is_active, ...}}, {kod: ovlasti}) ili None."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        return None
    try:
        import psycopg
        with psycopg.connect(url, connect_timeout=3) as conn:
            uloge = {}
            for kod, ovlasti in conn.execute(
                    "SELECT code, permissions FROM operator_role "
                    "WHERE is_active").fetchall():
                if isinstance(ovlasti, str):
                    ovlasti = json.loads(ovlasti or "[]")
                uloge[kod] = tuple(ovlasti or ())
            operateri = {}
            for slug, role_code, is_active, full_name, area in \
                    conn.execute(
                        "SELECT slug, role_code, is_active, full_name, "
                        "area FROM expert").fetchall():
                operateri[slug] = {"role_code": role_code or "strucnjak",
                                   "is_active": bool(is_active),
                                   "full_name": full_name,
                                   "area": area or ""}
            return operateri, uloge
    except Exception:
        return None


def _ucitaj(sada=None):
    sada = time.time() if sada is None else sada
    if _PREDMEMORIJA["operateri"] is not None and \
            sada - _PREDMEMORIJA["vrijeme"] < TRAJANJE_S:
        return _PREDMEMORIJA["operateri"], _PREDMEMORIJA["uloge"]
    iz_baze = _iz_baze()
    if iz_baze is None:
        operateri = {slug: {"role_code": uloga, "is_active": True,
                            "full_name": "", "area": ""}
                     for slug, uloga in ZADANE_ULOGE_OPERATERA.items()}
        uloge = {kod: ovlasti
                 for kod, (_hr, _en, ovlasti) in ZADANE_ULOGE.items()}
    else:
        operateri, uloge = iz_baze
        for kod, (_hr, _en, ovlasti) in ZADANE_ULOGE.items():
            uloge.setdefault(kod, ovlasti)
    _PREDMEMORIJA.update(vrijeme=sada, operateri=operateri, uloge=uloge)
    return operateri, uloge


def osvjezi():
    """Zaboravi predmemoriju (nakon izmjene u programu Operateri)."""
    _PREDMEMORIJA.update(vrijeme=0.0, operateri=None, uloge=None)


def uloga_operatera(slug):
    operateri, _uloge = _ucitaj()
    op = operateri.get(slug)
    if op:
        return op["role_code"]
    return ZADANE_ULOGE_OPERATERA.get(slug, "")


def je_aktivan(slug):
    operateri, _uloge = _ucitaj()
    op = operateri.get(slug)
    return bool(op and op["is_active"]) if op else \
        slug in ZADANE_ULOGE_OPERATERA


def smije(slug, ovlast):
    """Ima li operater ovlast (voditeljeva 'sve' pokriva sve)."""
    if not slug or not je_aktivan(slug):
        return False
    _operateri, uloge = _ucitaj()
    ovlasti = uloge.get(uloga_operatera(slug), ())
    return "sve" in ovlasti or ovlast in ovlasti


def je_voditelj(slug):
    return uloga_operatera(slug) == "voditelj" and je_aktivan(slug)


def operatori():
    """{slug: {role_code, is_active, full_name, area}} iz baze/pričuve."""
    return dict(_ucitaj()[0])
