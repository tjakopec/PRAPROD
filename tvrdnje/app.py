"""PRAPROD informacijski sustav za potvrdu tvrdnji stručnjaka.

Lijevi izbornik, nadzorna ploča, popis tvrdnji s filtrima i pretragom,
trenutna tvrdnja s dokazom, prethodna/sljedeća, statistika, izvoz JSONL.
Promjene: link rot i semantički drift iz dnevnih snapshotova pobiranja.
Snimke: snimka naslovnice i vision opis dizajna uz snapshot (praprod_snimka,
datoteke u SNIMKE_DIR, prikaz u detalju Pobiranja i Promjena).
Javni dashboard: agregati bez prijave na /javno i /javno.json
(bez imena domena, tvrdnji i osobnih podataka), hr/en, SVG grafovi.
Nove domene: .hr domene prvi put viđene u Certificate Transparency
logovima (vlastiti CertStream poslužitelj, scripts/nove_domene_ct.py, tablice praprod_nova_domena
i praprod_ct_certifikat) na /nove-domene iza prijave; na /javno samo
agregat po danu, bez imena. "Nova" znači prvi put viđena u našem
praćenju, ne nužno tek registrirana (certifikat može biti obnova).
Lighthouse: ocjene, metrike i WCAG prekršaji uz snapshot
(praprod_lighthouse, panel u detalju Pobiranja, prosjeci/najbolji/najgori
u Statistici pobiranja, filtar najmanje ocjene u popisu Pobiranja).
Tvrdnje po stručnjaku: svaki stručnjak ima svoj paket i svoj kod za
prijavu (env TVRDNJE_KODOVI="slug:kod,slug:kod"; kodovi žive samo u
/etc/praprod na poslužitelju, ne u repozitoriju). Kod određuje tko je
prijavljen — stručnjak vidi i ocjenjuje samo svoje tvrdnje, admin
(vlasnik, Jakopec) vidi sve pakete i statistiku po stručnjaku te kao
pilot može ocijeniti svaku tvrdnju; pilot ocjena bilježi se pod adminom
i ne mijenja ocjenu ni status dodijeljenog stručnjaka (ADR 0046).
Stari zajednički
kod (env TVRDNJE_KOD) i dalje vrijedi kao admin kod. Kolačić prijave
potpisan je HMAC-om izvedenim iz kodova, pa se identitet ne može
krivotvoriti uređivanjem kolačića.
Prijava suradnika je LDAP preko ldap.ffos.hr (tvrdnje/ldap_prijava.py,
ADR 0071): svi suradnici su s institucije ffos.hr, čiji LDAP ide na
AAI@EduHr, pa registracija SAML resursa ne treba. SAML kod
(tvrdnje/saml_prijava.py) ostaje u repozitoriju neaktivan, bez gumba.
Prijava kodom ostaje rezerva.
Odgovori: SQLite (strucnjak = slug).
"""
import csv, hashlib, hmac, html, io, json, math, os, re, sqlite3, time, urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
try:
    import saml_prijava
    import ldap_prijava
    import branding
    import i18n
    import upravljanje_ui
    import poslovi_ploca
    import podaci_ui
    import uloge
    import dns_posta_procjena
    import postkvantna_procjena
except ImportError:  # pokretanje iz korijena repozitorija (testovi)
    from tvrdnje import (saml_prijava, ldap_prijava, branding, i18n,
                         upravljanje_ui,
                         poslovi_ploca, podaci_ui, uloge,
                         dns_posta_procjena, postkvantna_procjena)

# Stil sucelja je vanjska datoteka (ADR 0025); hash u poveznici znaci
# da promjena sadrzaja automatski daje novi URL, pa cache smije biti dug.
CSS_PUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "static", "praprod.css")
with open(CSS_PUT, "rb") as _f:
    CSS_SADRZAJ = _f.read()
CSS_HASH = hashlib.sha256(CSS_SADRZAJ).hexdigest()[:12]
CSS_LINK = (f'<link rel="stylesheet" '
            f'href="/static/praprod.css?v={CSS_HASH}">')

KOD = os.environ.get("TVRDNJE_KOD", "")
KODOVI_ENV = os.environ.get("TVRDNJE_KODOVI", "")
DATOTEKA = os.environ.get("TVRDNJE_DATOTEKA", "tvrdnje/tvrdnje-sve.jsonl")
PILOT_DATOTEKA = "tvrdnje/tvrdnje-pilot.jsonl"
BAZA = os.environ.get("TVRDNJE_BAZA", "tvrdnje/odgovori.db")
PORT = int(os.environ.get("TVRDNJE_PORT", "3100"))
SNIMKE_DIR = os.environ.get("SNIMKE_DIR", "/opt/praprod/snimke")
PODACI_DIR = os.environ.get("PRAPROD_DATA_DIR", "/opt/praprod/podaci")
DATABASE_URL = os.environ.get("DATABASE_URL", "")

ODLUKE = {"tocno": "Točno", "netocno": "Netočno", "ispravak": "Ispravak"}

# slug: (ime za prikaz, područje, admin?)
STRUCNJACI = {
    "hasenay": ("Damir Hasenay", "Kontinuitet i baština", False),
    "horvat": ("Ines Horvat", "Kontinuitet i baština", False),
    "velagic": ("Zoran Velagić", "Sadržaj i nakladništvo", False),
    "selthofer": ("Josipa Selthofer", "Vizualno", False),
    "hocenski": ("Ines Hocenski", "Tehničko i autorska prava", False),
    "volner": ("Hrvoje Volner", "Povijest", False),
    "dukic": ("Gordana Dukić", "Statistika", False),
    "jakopec": ("Tomislav Jakopec", "Pilot", True),
    "begovic": ("Nikolina Begović", "Asistentica", False),
    "erzic": ("Bruno Eržić", "Administrativna podrška", False),
}

def ime_strucnjaka(slug):
    if slug in STRUCNJACI:
        return STRUCNJACI[slug][0]
    return uloge.operatori().get(slug, {}).get("full_name") or slug

def je_admin(slug):
    """Voditelj projekta (uloga voditelj, ADR 0080) ima sve ovlasti."""
    return uloge.je_voditelj(slug)

def kodovi():
    """{slug: kod} iz okruženja; TVRDNJE_KOD je admin (jakopec) kod."""
    rez = {}
    for dio in KODOVI_ENV.split(","):
        if ":" in dio:
            slug, kod = dio.split(":", 1)
            slug, kod = slug.strip(), kod.strip()
            if slug in STRUCNJACI and kod:
                rez[slug] = kod
    if KOD:
        rez.setdefault("jakopec", KOD)
    return rez

def korisnik_iz_koda(kod):
    """Slug stručnjaka za upisani kod ili '' (usporedba u stalnom vremenu)."""
    if not kod:
        return ""
    for slug, pravi in kodovi().items():
        if hmac.compare_digest(kod, pravi):
            return slug
    return ""

def _tajna():
    return hashlib.sha256(
        ("praprod-tvrdnje|" + "|".join(
            f"{s}:{k}" for s, k in sorted(kodovi().items()))).encode()).digest()

def potpisani_kolacic(slug):
    potpis = hmac.new(_tajna(), slug.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{slug}.{potpis}"

def slug_iz_kolacica(vrijednost):
    if not vrijednost or "." not in vrijednost:
        return ""
    slug, potpis = vrijednost.rsplit(".", 1)
    if slug not in STRUCNJACI and not uloge.je_aktivan(slug):
        return ""
    if not uloge.je_aktivan(slug):
        return ""
    ocekivani = hmac.new(_tajna(), slug.encode(),
                         hashlib.sha256).hexdigest()[:32]
    return slug if hmac.compare_digest(potpis, ocekivani) else ""

# ograničenje neuspjelih LDAP prijava po (IP, korisničko ime)
_LDAP_POKUSAJI = {}
LDAP_MAX_POKUSAJA = 10
LDAP_PROZOR_S = 600

def ldap_pokusaj_dopusten(kljuc, sada=None):
    sada = time.time() if sada is None else sada
    pokusaji = [t for t in _LDAP_POKUSAJI.get(kljuc, [])
                if sada - t < LDAP_PROZOR_S]
    _LDAP_POKUSAJI[kljuc] = pokusaji
    return len(pokusaji) < LDAP_MAX_POKUSAJA

def ldap_zabiljezi_neuspjeh(kljuc, sada=None):
    sada = time.time() if sada is None else sada
    _LDAP_POKUSAJI.setdefault(kljuc, []).append(sada)

def pobiranja_sva():
    """Sva pobiranja za globalni odabir (ADR 0032), najnovija prva."""
    if not DATABASE_URL:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            return conn.execute(
                "SELECT id, name, status FROM crawling ORDER BY id DESC"
            ).fetchall()
    except Exception:
        return []


def zadano_pobiranje(pobiranja):
    """Zadano: aktivno, pa završeno, pa najnovije."""
    for status in ("active", "done", "paused", "draft"):
        for p in pobiranja:
            if p["status"] == status:
                return p["id"]
    return pobiranja[0]["id"] if pobiranja else None


def javno_zadano_pobiranje(pobiranja):
    """Najnovije dovršeno pobiranje (javni dashboard, ADR 0056).

    Javno se vide samo dovršena pobiranja; aktivno/pauzirano/nacrt
    nikad. Popis je najnoviji prvi, pa je prvo dovršeno zadano.
    """
    for p in pobiranja:
        if p["status"] == "done":
            return p["id"]
    return None


def tvrdnje_iz_baze(pobiranje_id=None):
    """Tvrdnje iz baze (claim + expert + dokaz FK), korak 7."""
    if not DATABASE_URL:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            redovi = conn.execute(
                "SELECT COALESCE(cl.legacy_id, cl.id) AS id, cl.area AS podrucje, "
                "cl.domain_name AS domena, cl.url, cl.claim_text AS tvrdnja, "
                "cl.evidence_text AS dokaz, cl.source AS izvor_tip, "
                "e.slug AS strucnjak, e.full_name AS strucnjak_ime, "
                "kat.code AS kategorija, ev.page_id, ev.crawling_domain_id, "
                "cl.crawling_id "
                "FROM claim cl JOIN expert e ON e.id = cl.expert_id "
                "LEFT JOIN claim_evidence ev ON ev.claim_id = cl.id "
                "LEFT JOIN crawling_domain cd ON cd.id = ev.crawling_domain_id "
                "LEFT JOIN domain_category kat ON kat.id = cd.category_id "
                "WHERE cl.status <> 'withdrawn' "
                "AND (%s::int IS NULL OR cl.crawling_id = %s) "
                "ORDER BY COALESCE(cl.legacy_id, cl.id)", (pobiranje_id, pobiranje_id)).fetchall()
        return [dict(r) for r in redovi]
    except Exception:
        return []

def tvrdnje(pobiranje_id=None):
    iz_baze = tvrdnje_iz_baze(pobiranje_id)
    if DATABASE_URL:
        return iz_baze
    for datoteka in (DATOTEKA, PILOT_DATOTEKA):
        try:
            with open(datoteka, encoding="utf-8") as f:
                rez = [json.loads(r) for r in f if r.strip()]
        except FileNotFoundError:
            continue
        for t in rez:  # stare pilot tvrdnje nemaju stručnjaka -> Jakopec
            t.setdefault("strucnjak", "jakopec")
            t.setdefault("strucnjak_ime", ime_strucnjaka(t["strucnjak"]))
        return rez
    return []

def moje_tvrdnje(sve, slug):
    """Admin vidi sve; stručnjak samo svoj paket."""
    if je_admin(slug):
        return list(sve)
    return [t for t in sve if t.get("strucnjak") == slug]

def smije_ocjenjivati(slug, tvrdnja):
    """Vlasnik paketa ocjenjuje svoje; admin (pilot) smije ocijeniti svaku
    tvrdnju, ali se ocjena bilježi pod adminom, ne pod stručnjakom."""
    return bool(slug) and (tvrdnja.get("strucnjak") == slug
                           or je_admin(slug))

def baza():
    c = sqlite3.connect(BAZA)
    c.execute("""CREATE TABLE IF NOT EXISTS odgovori(
        tvrdnja_id int, strucnjak text, odluka text, ispravak text,
        ts datetime DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(tvrdnja_id, strucnjak))""")
    # migracija: odgovori prije paketa po stručnjaku bili su pod punim imenom
    c.execute("UPDATE odgovori SET strucnjak='jakopec' "
              "WHERE strucnjak='Tomislav Jakopec'")
    c.commit()
    return c

def odgovori_iz_baze():
    """{slug: {legacy_id: odgovor}} iz claim_answer (korak 7)."""
    if not DATABASE_URL:
        return {}
    try:
        import psycopg
        rez = {}
        with psycopg.connect(DATABASE_URL) as conn:
            for tid, slug, odluka, ispravak, ts in conn.execute(
                    "SELECT COALESCE(cl.legacy_id, cl.id), e.slug, ca.decision, "
                    "ca.correction_text, ca.updated_at FROM claim_answer ca "
                    "JOIN claim cl ON cl.id = ca.claim_id "
                    "JOIN expert e ON e.id = ca.expert_id"):
                rez.setdefault(slug, {})[tid] = {
                    "odluka": odluka, "ispravak": ispravak or "",
                    "ts": str(ts)}
        return rez
    except Exception:
        return {}

def odgovori(slug):
    iz_baze = odgovori_iz_baze()
    if iz_baze:
        return iz_baze.get(slug, {})
    c = baza()
    return {r[0]: {"odluka": r[1], "ispravak": r[2] or "", "ts": r[3]}
            for r in c.execute(
                "SELECT tvrdnja_id,odluka,ispravak,ts FROM odgovori WHERE strucnjak=?", (slug,))}

def odgovori_svi():
    """{slug: {tvrdnja_id: odgovor}} za sve stručnjake (admin statistika)."""
    iz_baze = odgovori_iz_baze()
    if iz_baze:
        return iz_baze
    c = baza()
    rez = {}
    for tid, slug, odluka, ispravak, ts in c.execute(
            "SELECT tvrdnja_id,strucnjak,odluka,ispravak,ts FROM odgovori"):
        rez.setdefault(slug, {})[tid] = {"odluka": odluka,
                                         "ispravak": ispravak or "", "ts": ts}
    return rez

def odgovori_za_prikaz(slug, sve):
    """Odgovori za prikaz statusa: stručnjak svoji; admin odgovor vlasnika
    svake tvrdnje (svaka tvrdnja ima jednog dodijeljenog stručnjaka)."""
    if not je_admin(slug):
        return odgovori(slug)
    svi = odgovori_svi()
    return {t["id"]: svi[t["strucnjak"]][t["id"]] for t in sve
            if t["id"] in svi.get(t.get("strucnjak"), {})}

def status(t, odg):
    o = odg.get(t["id"])
    return o["odluka"] if o else "neobradeno"

def filtriraj(sve, odg, q="", st="", podrucje="", kategorija="", strucnjak=""):
    q = q.strip().lower()
    rez = []
    for t in sve:
        if st and status(t, odg) != st:
            continue
        if podrucje and t.get("podrucje", "") != podrucje:
            continue
        if kategorija and t.get("kategorija", "") != kategorija:
            continue
        if strucnjak and t.get("strucnjak", "") != strucnjak:
            continue
        if q and q not in (t.get("tvrdnja", "") + " " + t.get("domena", "") + " " +
                           t.get("dokaz", "")).lower():
            continue
        rez.append(t)
    return rez

def statistika(sve, odg):
    broj = Counter(status(t, odg) for t in sve)
    return {"ukupno": len(sve), "obradeno": len(sve) - broj["neobradeno"],
            "tocno": broj["tocno"], "netocno": broj["netocno"],
            "ispravak": broj["ispravak"], "neobradeno": broj["neobradeno"]}

def statistika_po_strucnjaku(sve, odg_svi):
    """Red po stručnjaku: paket, obrađeno, odluke, preostalo, postotak,
    broj namjerno upitnih tvrdnji u paketu (samo za admin prikaz)."""
    rez = []
    for slug, (ime, podrucje, _admin) in STRUCNJACI.items():
        paket = [t for t in sve if t.get("strucnjak") == slug]
        st = statistika(paket, odg_svi.get(slug, {}))
        st.update({"slug": slug, "ime": ime, "podrucje": podrucje,
                   "upitne": sum(1 for t in paket if t.get("upitna")),
                   "postotak": int(100 * st["obradeno"] / max(st["ukupno"], 1))})
        rez.append(st)
    return rez


# --- Pregled pobiranja (PostgreSQL praprod_snapshot) ---

def snapshot_svi(pobiranje_id=None):
    """Svi snapshotovi, najnoviji prvi. Vraća (redovi, greška)."""
    if not DATABASE_URL:
        return [], "DATABASE_URL nije podešen."
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            redovi = conn.execute(
                "SELECT s.id,s.ts,s.domena,s.kategorija,s.url,s.status,s.naslov,"
                "s.opis,s.jezik,s.tls,s.cert,s.server,s.tehnologije,s.dns,s.whois,"
                "s.sadrzaj_hash,s.tekst_anon,s.embedding,s.robots_dopusteno,s.greska,"
                "cd.crawling_id FROM praprod_snapshot s "
                "LEFT JOIN page p ON p.id=s.page_id "
                "LEFT JOIN crawling_domain cd ON cd.id=p.crawling_domain_id "
                "WHERE (%s::int IS NULL OR cd.crawling_id=%s) "
                "ORDER BY s.ts DESC,s.id DESC",
                (pobiranje_id, pobiranje_id)).fetchall()
        for r in redovi:
            r["tehnologije"] = r["tehnologije"] or []
            r["dns"] = r["dns"] or {}
            r["embedding_dim"] = len(r["embedding"]) if r["embedding"] else 0
        return redovi, ""
    except Exception as ex:
        return [], f"Baza pobiranja nije dostupna: {ex}"

def najnoviji_po_domeni(redovi):
    videno, rez = set(), []
    for r in redovi:  # redovi su najnoviji prvi
        if r["domena"] not in videno:
            videno.add(r["domena"]); rez.append(r)
    return sorted(rez, key=lambda r: (r["kategorija"] or "", r["domena"] or ""))

def filtriraj_pobiranje(redovi, q="", kategorija="", status="", robots="", tehnologija=""):
    q = q.strip().lower(); rez = []
    for r in redovi:
        if kategorija and r["kategorija"] != kategorija:
            continue
        if status == "bez" and r["status"] is not None:
            continue
        if status and status != "bez" and str(r["status"]) != status:
            continue
        if robots == "da" and not r["robots_dopusteno"]:
            continue
        if robots == "ne" and r["robots_dopusteno"]:
            continue
        if tehnologija and tehnologija not in (r["tehnologije"] or []):
            continue
        if q and q not in " ".join(str(r.get(k) or "") for k in
                ("domena","url","naslov","opis","kategorija","server","jezik")).lower():
            continue
        rez.append(r)
    return rez

def statistika_pobiranja(svi, najnoviji):
    return {
        "domena": len(najnoviji), "snapshotova": len(svi),
        "dana": len({str(r["ts"])[:10] for r in svi}),
        "http200": sum(1 for r in najnoviji if r["status"] == 200),
        "bez_odgovora": sum(1 for r in najnoviji if r["status"] is None),
        "robots_zabrana": sum(1 for r in najnoviji if not r["robots_dopusteno"]),
        "embedding": sum(1 for r in najnoviji if r["embedding_dim"]),
        "tls13": sum(1 for r in najnoviji if r["tls"] == "TLSv1.3"),
        "kategorije": Counter(r["kategorija"] or "—" for r in najnoviji),
        "tehnologije": Counter(t for r in najnoviji for t in (r["tehnologije"] or [])),
        "jezici": Counter(r["jezik"] or "—" for r in najnoviji),
        "statusi": Counter(str(r["status"]) if r["status"] else "bez odgovora" for r in najnoviji),
        "po_danu": Counter(str(r["ts"])[:10] for r in svi),
    }

# --- Promjene: link rot i semantički drift (usporedba dnevnih snapshotova) ---

# Prag kosinusne udaljenosti embeddinga (bge-m3) iznad kojeg sadržaj
# smatramo semantički promijenjenim. Vrijednost drifta uvijek se prikazuje,
# prag samo određuje vrstu "drift" i isticanje u tablici.
DRIFT_PRAG = 0.05

VRSTE_PROMJENA = {"nestala": "Nestala", "vratila-se": "Vratila se",
                  "promijenjena": "Promijenjena", "drift": "Semantički drift",
                  "nova": "Nova u uzorku"}

def _u_zagrebu(ts):
    """Datetime u Europe/Zagreb; ostalo vraća nepromijenjeno."""
    try:
        from zoneinfo import ZoneInfo
        if getattr(ts, "tzinfo", None) is not None:
            return ts.astimezone(ZoneInfo("Europe/Zagreb"))
    except Exception:
        pass
    return ts

def dan_snapshota(r):
    ts = _u_zagrebu(r.get("ts"))
    return ts.date().isoformat() if hasattr(ts, "date") else str(ts or "")[:10]

def oznaka_vremena(ts):
    ts = _u_zagrebu(ts)
    if hasattr(ts, "strftime"):
        return ts.strftime("%d.%m.%Y. %H:%M")
    return str(ts or "")[:16]

def oznaka_dana(dan):
    try:
        g, m, d = dan.split("-")
        return f"{d}.{m}.{g}."
    except Exception:
        return dan

def kosinusna_udaljenost(a, b):
    """1 - kosinusna sličnost; None ako embedding nedostaje ili se dimenzije ne slažu."""
    if not a or not b or len(a) != len(b):
        return None
    umnozak = sum(x * y for x, y in zip(a, b))
    norma = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if not norma:
        return None
    return max(0.0, min(2.0, 1.0 - umnozak / norma))

def _dostupna(r):
    return r is not None and r.get("status") is not None and r["status"] < 400

def _prikaz_vrijednosti(polje, r):
    if r is None:
        return "— (nema snapshota)"
    if polje == "status":
        return str(r["status"]) if r.get("status") is not None else "bez odgovora"
    if polje == "tehnologije":
        return ", ".join(r.get("tehnologije") or []) or "—"
    if polje == "robots_dopusteno":
        return "dopušta" if r.get("robots_dopusteno") else "zabranjuje"
    if polje == "sadrzaj_hash":
        return (r.get("sadrzaj_hash") or "—")[:16]
    return str(r.get(polje) or "—")

# Polja čije se promjene prikazuju u detalju prije/poslije.
POLJA_DETALJA = [("status", "HTTP status"), ("naslov", "Naslov"),
                 ("tehnologije", "Tehnologije"), ("tls", "TLS"),
                 ("cert", "Certifikat do"), ("robots_dopusteno", "Robots"),
                 ("server", "Poslužitelj"), ("jezik", "Jezik"),
                 ("sadrzaj_hash", "Hash sadržaja (početak)")]

def detalji_promjene(prije, poslije):
    rez = []
    for polje, naziv in POLJA_DETALJA:
        a, b = _prikaz_vrijednosti(polje, prije), _prikaz_vrijednosti(polje, poslije)
        if a != b:
            rez.append({"polje": polje, "naziv": naziv, "prije": a, "poslije": b})
    return rez

def vrste_promjene(prije, poslije, drift, detalji, prag=DRIFT_PRAG):
    vrste = []
    if prije is None and poslije is not None:
        vrste.append("nova")
    elif _dostupna(prije) and not _dostupna(poslije):
        # Prije < 400, poslije 4xx/5xx, bez odgovora ili bez snapshota: link rot.
        vrste.append("nestala")
    elif prije is not None and not _dostupna(prije) and _dostupna(poslije):
        vrste.append("vratila-se")
    if (prije and poslije and prije.get("sadrzaj_hash") and poslije.get("sadrzaj_hash")
            and prije["sadrzaj_hash"] != poslije["sadrzaj_hash"]):
        vrste.append("promijenjena")
    if drift is not None and drift >= prag:
        vrste.append("drift")
    if not vrste and detalji:
        # Samo tehnička promjena (naslov/tehnologije/TLS/robots i sl.).
        vrste.append("promijenjena")
    return vrste

def promjene_iz_snapshota(svi, prag=DRIFT_PRAG):
    """Usporedba zadnjeg snapshota dana po domeni, uzastopni dani pobiranja.

    Vraća (promjene, parovi, dani). Dok postoji samo jedan dan, a više
    pobiranja tog dana, uspoređuju se uzastopna pobiranja istog dana
    (prijelazno, dok ne dođe drugi dan); par je tada označen isti_dan.
    """
    poredani = sorted(svi, key=lambda r: (str(r.get("ts") or ""), r.get("id") or 0))
    dani = sorted({dan_snapshota(r) for r in poredani if dan_snapshota(r)})
    razdoblja = []  # (kljuc, oznaka, {domena: zadnji snapshot razdoblja})
    isti_dan = False
    if len(dani) >= 2:
        for dan in dani:
            po_domeni = {}
            for r in poredani:
                if dan_snapshota(r) == dan:
                    po_domeni[r["domena"]] = r  # poredani uzlazno: zadnji pobjeđuje
            razdoblja.append((dan, oznaka_dana(dan), po_domeni))
    else:
        pobiranja = sorted({str(r.get("ts") or "") for r in poredani if r.get("ts")})
        isti_dan = len(pobiranja) >= 2
        for kljuc in pobiranja:
            po_domeni = {r["domena"]: r for r in poredani if str(r.get("ts") or "") == kljuc}
            prvi = next(iter(po_domeni.values()), None)
            razdoblja.append((kljuc, oznaka_vremena(prvi["ts"]) if prvi else kljuc, po_domeni))
    promjene, parovi = [], []
    for (kljuc_a, oznaka_a, prije_po), (kljuc_b, oznaka_b, poslije_po) in zip(razdoblja, razdoblja[1:]):
        domene = sorted(set(prije_po) | set(poslije_po))
        parovi.append({"kljuc_prije": kljuc_a, "kljuc_poslije": kljuc_b,
                       "oznaka_prije": oznaka_a, "oznaka_poslije": oznaka_b,
                       "domena": len(domene), "isti_dan": isti_dan})
        for domena in domene:
            prije, poslije = prije_po.get(domena), poslije_po.get(domena)
            drift = kosinusna_udaljenost((prije or {}).get("embedding"),
                                         (poslije or {}).get("embedding"))
            detalji = detalji_promjene(prije, poslije)
            vrste = vrste_promjene(prije, poslije, drift, detalji, prag)
            if not vrste:
                continue
            promjene.append({
                "domena": domena,
                "kategorija": (poslije or prije or {}).get("kategorija") or "",
                "kljuc_prije": kljuc_a, "kljuc_poslije": kljuc_b,
                "oznaka_prije": oznaka_a, "oznaka_poslije": oznaka_b,
                "isti_dan": isti_dan, "vrste": vrste, "drift": drift,
                "detalji": detalji, "prije": prije, "poslije": poslije})
    promjene.sort(key=lambda p: (p["kljuc_poslije"],
                                 0 if "nestala" in p["vrste"] else 1,
                                 -(p["drift"] if p["drift"] is not None else -1),
                                 p["domena"]), reverse=False)
    promjene.sort(key=lambda p: p["kljuc_poslije"], reverse=True)
    return promjene, parovi, dani

def filtriraj_promjene(promjene, dan="", vrsta="", kategorija="", q="", min_drift=None):
    q = q.strip().lower(); rez = []
    for p in promjene:
        if dan and p["kljuc_poslije"] != dan:
            continue
        if vrsta and vrsta not in p["vrste"]:
            continue
        if kategorija and p["kategorija"] != kategorija:
            continue
        if min_drift is not None and (p["drift"] is None or p["drift"] < min_drift):
            continue
        if q and q not in " ".join([p["domena"], p["kategorija"],
                (p["prije"] or {}).get("naslov") or "",
                (p["poslije"] or {}).get("naslov") or ""]).lower():
            continue
        rez.append(p)
    return rez

def statistika_promjena(promjene_para, par):
    broj = Counter(v for p in promjene_para for v in p["vrste"])
    return {"domena": par["domena"] if par else 0, "promjena": len(promjene_para),
            "nestala": broj["nestala"], "vratila-se": broj["vratila-se"],
            "promijenjena": broj["promijenjena"], "drift": broj["drift"],
            "nova": broj["nova"],
            "bez_promjene": (par["domena"] - len(promjene_para)) if par else 0}



# --- Snimke stranica i vision opis dizajna (praprod_snimka) ---

def snimke_sve(pobiranje_id=None):
    """Sve snimke iz baze; prazno ako tablice još nema. Vraća popis dictova."""
    if not DATABASE_URL:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            if not conn.execute(
                    "SELECT to_regclass('praprod_snimka') AS t"
                    ).fetchone()["t"]:
                return []
            return conn.execute(
                "SELECT s.id,s.snapshot_id,s.ts,s.domena,s.url,s.status,"
                "s.datoteka,s.hash,s.velicina,s.sirina,s.visina,s.model,s.opis,"
                "s.opis_ts,s.greska,cd.crawling_id FROM praprod_snimka s "
                "LEFT JOIN page p ON p.id=s.page_id "
                "LEFT JOIN crawling_domain cd ON cd.id=p.crawling_domain_id "
                "WHERE (%s::int IS NULL OR cd.crawling_id=%s) "
                "ORDER BY s.ts DESC,s.id DESC",
                (pobiranje_id, pobiranje_id)).fetchall()
    except Exception:
        return []

def snimka_za_snapshot(snimke, snapshot_id):
    return next((x for x in snimke if x.get("snapshot_id") == snapshot_id),
                None)

def najnovija_snimka(snimke, domena):
    return next((x for x in snimke if x.get("domena") == domena), None)

def putanja_snimke(datoteka):
    """Puna putanja datoteke snimke unutar dopuštenih mapa.

    Zapisi snimki iz pobiranja nose relativnu putanju ispod SNIMKE_DIR,
    a stariji `page.screenshot_path` može biti apsolutan ili relativan
    prema mapi podataka. Sve izvan SNIMKE_DIR/PODACI_DIR odbija se.
    """
    if not datoteka:
        return None
    korijeni = [os.path.realpath(SNIMKE_DIR), os.path.realpath(PODACI_DIR)]
    kandidati = [datoteka] if os.path.isabs(datoteka) else [
        os.path.join(korijen, datoteka) for korijen in korijeni
    ] + [os.path.join(os.path.dirname(korijeni[0]), datoteka)]
    for kandidat in kandidati:
        puna = os.path.realpath(kandidat)
        if any(puna.startswith(korijen + os.sep) for korijen in korijeni):
            return puna
    return None


def snimka_po_id(snimka_id):
    """Snimka po ID-u, neovisno o globalno odabranom pobiranju.

    Detalj stranice u Podacima u bazi može pripadati pobiranju koje nije
    trenutačno odabrano na vrhu aplikacije; slika se tada ne smije
    izgubiti samo zbog odabira.
    """
    if not DATABASE_URL:
        return None
    try:
        snimka_id = int(snimka_id)
    except (TypeError, ValueError):
        return None
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            if not conn.execute(
                    "SELECT to_regclass('praprod_snimka') AS t"
                    ).fetchone()["t"]:
                return None
            return conn.execute(
                "SELECT id,page_id,ts,domena,url,status,datoteka,velicina,"
                "sirina,visina FROM praprod_snimka WHERE id=%s",
                (snimka_id,)).fetchone()
    except Exception:
        return None


def snimka_stranice_po_id(page_id):
    """Datoteka snimke stranice iz zapisa snimke ili screenshot_path."""
    if not DATABASE_URL:
        return None
    try:
        page_id = int(page_id)
    except (TypeError, ValueError):
        return None
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            red = conn.execute(
                "SELECT p.screenshot_path, "
                "(SELECT s.datoteka FROM praprod_snimka s "
                " WHERE s.page_id=p.id AND s.status='ok' "
                "   AND coalesce(s.datoteka,'')<>'' "
                " ORDER BY s.ts DESC,s.id DESC LIMIT 1) AS datoteka "
                "FROM page p WHERE p.id=%s", (page_id,)).fetchone()
            if not red:
                return None
            return {"datoteka": red.get("datoteka")
                    or red.get("screenshot_path")}
    except Exception:
        return None

def prikaz_snimke(snimka, naslov="Snimka stranice i opis dizajna"):
    """HTML panel snimke + vision opisa (hrvatski), za detalje."""
    if snimka is None:
        return (f'<div class="panel"><h2>{naslov}</h2>'
                '<p>Još nema snimke. Snimka se radi kao vrsta posla '
                'pobiranja koje čovjek pokrene.</p></div>')
    if snimka.get("status") == "robots-zabrana":
        return (f'<div class="panel"><h2>{naslov}</h2>'
                '<p><strong>Nije snimljeno:</strong> robots.txt zabranjuje '
                'pobiranje ove domene, pa se poštuje zabrana.</p></div>')
    if snimka.get("status") != "ok":
        return (f'<div class="panel"><h2>{naslov}</h2>'
                f'<p class="greska">Snimka nije uspjela: '
                f'{e(snimka.get("greska"))}</p></div>')
    opis = snimka.get("opis") or ""
    opis_html = (f'<div class="opis-dizajna">{e(opis)}</div>' if opis else
                 '<p>Opis dizajna još nije izrađen.</p>')
    meta = " · ".join(x for x in [
        f"model {e(snimka.get('model'))}" if snimka.get("model") else "",
        f"{snimka.get('sirina') or ''}×{snimka.get('visina') or ''}",
        (f"{round(snimka['velicina'] / 1024)} kB"
         if snimka.get("velicina") else ""),
        (f"hash {e((snimka.get('hash') or '')[:16])}…"
         if snimka.get("hash") else "")] if x)
    return f"""<div class="panel snimka-panel"><h2>{naslov}</h2>
<a href="/snimka/{snimka['id']}" target="_blank" rel="noopener">
<img class="snimka" src="/snimka/{snimka['id']}"
 alt="Snimka naslovnice domene {e(snimka.get('domena'))}" loading="lazy"></a>
<p class="meta">{meta}</p>
<h3>Opis dizajna (vision model)</h3>{opis_html}</div>"""

# --- Lighthouse i WCAG audit (praprod_lighthouse) ---

OCJENE_LH = [("performance", "Performance"),
             ("accessibility", "Accessibility"),
             ("best_practices", "Best practices"),
             ("seo", "SEO")]
METRIKE_LH = [("lcp_ms", "LCP — najveći sadržajni element"),
              ("fcp_ms", "FCP — prvi sadržajni prikaz"),
              ("si_ms", "Speed Index"),
              ("tti_ms", "TTI — vrijeme do interaktivnosti"),
              ("tbt_ms", "TBT — ukupno vrijeme blokiranja")]

def lighthouse_sve(pobiranje_id=None):
    """Svi Lighthouse auditi iz baze; prazno ako tablice još nema."""
    if not DATABASE_URL:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            if not conn.execute(
                    "SELECT to_regclass('praprod_lighthouse') AS t"
                    ).fetchone()["t"]:
                return []
            return conn.execute(
                "SELECT s.id,s.snapshot_id,s.ts,s.domena,s.url,s.status,"
                "s.final_url,s.performance,s.accessibility,s.best_practices,"
                "s.seo,s.lcp_ms,s.cls,s.tbt_ms,s.fcp_ms,s.si_ms,s.tti_ms,"
                "s.wcag,s.wcag_broj,s.lighthouse_verzija,s.greska,s.trajanje_ms,"
                "cd.crawling_id FROM praprod_lighthouse s "
                "LEFT JOIN page p ON p.id=s.page_id "
                "LEFT JOIN crawling_domain cd ON cd.id=p.crawling_domain_id "
                "WHERE (%s::int IS NULL OR cd.crawling_id=%s) "
                "ORDER BY s.ts DESC,s.id DESC",
                (pobiranje_id, pobiranje_id)).fetchall()
    except Exception:
        return []

def lighthouse_za_snapshot(auditi, snapshot_id):
    return next((x for x in auditi if x.get("snapshot_id") == snapshot_id),
                None)

def najnoviji_lighthouse(auditi, domena):
    return next((x for x in auditi if x.get("domena") == domena), None)

def _format_ms(vrijednost):
    if vrijednost is None:
        return "—"
    if vrijednost >= 1000:
        return f"{vrijednost / 1000:.1f} s".replace(".", ",")
    return f"{round(vrijednost)} ms"

def _ocjena_razred(ocjena):
    if ocjena is None:
        return "lh-bez"
    return "lh-dobra" if ocjena >= 90 else \
        "lh-srednja" if ocjena >= 50 else "lh-losa"

def prikaz_lighthouse(audit, naslov="Lighthouse i WCAG"):
    """HTML panel Lighthouse ocjena, metrika i WCAG prekršaja."""
    if audit is None:
        return (f'<div class="panel"><h2>{naslov}</h2>'
                '<p>Još nema Lighthouse audita. Audit se radi kao vrsta '
                'posla pobiranja koje čovjek pokrene.</p></div>')
    if audit.get("status") == "robots-zabrana":
        return (f'<div class="panel"><h2>{naslov}</h2>'
                '<p><strong>Nije auditirano:</strong> robots.txt zabranjuje '
                'pobiranje ove domene, pa se poštuje zabrana.</p></div>')
    if audit.get("status") != "ok":
        return (f'<div class="panel"><h2>{naslov}</h2>'
                f'<p class="greska">Lighthouse audit nije uspio: '
                f'{e(audit.get("greska"))}</p></div>')
    ocjene = "".join(
        f'<div class="lh-ocjena {_ocjena_razred(audit.get(polje))}">'
        f'<div class="lh-broj">{audit.get(polje) if audit.get(polje) is not None else "—"}</div>'
        f'<div>{naziv}</div></div>' for polje, naziv in OCJENE_LH)
    metrike = "".join(
        f"<tr><td>{naziv}</td><td><strong>"
        f"{_format_ms(audit.get(polje))}</strong></td></tr>"
        for polje, naziv in METRIKE_LH)
    cls = audit.get("cls")
    metrike += (f"<tr><td>CLS — pomak rasporeda</td><td><strong>"
                f"{f'{cls:.3f}'.replace('.', ',') if cls is not None else '—'}"
                f"</strong></td></tr>")
    preksaji = audit.get("wcag") or []
    wcag_redovi = "".join(
        f'<tr><td>{e(p.get("naslov"))}'
        f'{" <span class=meta>(axe best practice)</span>" if p.get("skupina") == "a11y-best-practices" else ""}'
        f'</td><td class="mono">{e(p.get("id"))}</td>'
        f'<td>{p.get("broj_elemenata") or 0}</td></tr>'
        for p in preksaji)
    wcag_html = (
        f"<h3>Prekršaji pristupačnosti (axe/WCAG): "
        f"{audit.get('wcag_broj') if audit.get('wcag_broj') is not None else 0}"
        f" WCAG prekršaja</h3>"
        + (f'<div class="tab-omot"><table><tr><th>Prekršaj</th>'
           f'<th>Axe pravilo</th><th>Elemenata</th></tr>{wcag_redovi}'
           f'</table></div>' if preksaji else
           "<p>Nema prekršaja pristupačnosti.</p>"))
    meta = " · ".join(x for x in [
        f"Lighthouse {e(audit.get('lighthouse_verzija'))}"
        if audit.get("lighthouse_verzija") else "",
        "mobilna emulacija, simulirano usporavanje",
        f"audit {e(oznaka_vremena(audit.get('ts')))}" if audit.get("ts") else "",
        f"konačni URL {e(audit.get('final_url'))}"
        if audit.get("final_url") and audit.get("final_url") != audit.get("url")
        else ""] if x)
    return f"""<div class="panel"><h2>{naslov}</h2>
<div class="lh-ocjene">{ocjene}</div>
<div class="detalji"><div><h3>Metrike</h3><table>{metrike}</table></div>
<div>{wcag_html}</div></div>
<p class="meta">{meta}</p></div>"""

def statistika_lighthouse(svi):
    """Prosjeci, najbolji/najgori i WCAG zbroj (najnoviji audit po domeni)."""
    najnoviji, videno = [], set()
    for x in svi:  # svi su najnoviji prvi
        if x.get("domena") not in videno:
            videno.add(x.get("domena")); najnoviji.append(x)
    ok = [x for x in najnoviji if x.get("status") == "ok"]
    prosjeci, najbolji, najgori = {}, {}, {}
    for polje, _ in OCJENE_LH:
        vrijednosti = [(x[polje], x["domena"]) for x in ok
                       if x.get(polje) is not None]
        prosjeci[polje] = (round(sum(v for v, _ in vrijednosti)
                                 / len(vrijednosti), 1)
                           if vrijednosti else None)
        najbolji[polje] = max(vrijednosti) if vrijednosti else None
        najgori[polje] = min(vrijednosti) if vrijednosti else None
    wcag_brojevi = [x["wcag_broj"] for x in ok
                    if x.get("wcag_broj") is not None]
    najcesci = Counter()
    for x in ok:
        for p in x.get("wcag") or []:
            if p.get("skupina") != "a11y-best-practices":
                najcesci[p.get("naslov") or p.get("id")] += 1
    return {
        "auditirano": len(ok),
        "robots_zabrana": sum(1 for x in najnoviji
                              if x.get("status") == "robots-zabrana"),
        "greska": sum(1 for x in najnoviji if x.get("status") == "greska"),
        "prosjeci": prosjeci, "najbolji": najbolji, "najgori": najgori,
        "wcag_prosjek": (round(sum(wcag_brojevi) / len(wcag_brojevi), 1)
                         if wcag_brojevi else None),
        "wcag_bez_preksaja": sum(1 for v in wcag_brojevi if v == 0),
        "najcesci_wcag": najcesci,
    }

def filtriraj_min_ocjena(redovi, auditi, vrsta="performance",
                         min_ocjena=None):
    """Samo domene čiji najnoviji snapshot ima ocjenu vrste >= min_ocjena."""
    if min_ocjena is None:
        return redovi
    if vrsta not in dict(OCJENE_LH):
        vrsta = "performance"
    po_snapshotu = {x.get("snapshot_id"): x for x in auditi}
    rez = []
    for r in redovi:
        audit = po_snapshotu.get(r.get("id"))
        if audit and audit.get("status") == "ok" \
                and audit.get(vrsta) is not None \
                and audit[vrsta] >= min_ocjena:
            rez.append(r)
    return rez

# --- Nove .hr domene iz CT logova (praprod_nova_domena) ---

def nove_domene_sve(pobiranje_id=None):
    """Sve domene viđene u CT logovima, najnovije prve; prazno bez tablice."""
    if not DATABASE_URL:
        return []
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            if not conn.execute(
                    "SELECT to_regclass('praprod_nova_domena') AS t"
                    ).fetchone()["t"]:
                return []
            return conn.execute(
                "SELECT d.domena,d.prvi_put_videno,d.zadnji_put_videno,"
                "d.izvor,d.primjer_host,d.u_uzorku,d.prvi_dohvat,"
                "count(c.cert_kljuc) AS broj_certifikata,"
                "array_agg(DISTINCT c.izdavatelj) FILTER "
                "(WHERE c.izdavatelj IS NOT NULL) AS izdavatelji "
                "FROM praprod_nova_domena d "
                "LEFT JOIN praprod_ct_certifikat c ON c.domena=d.domena "
                "WHERE (%s::int IS NULL OR d.domena IN (SELECT dom.domainname "
                "FROM crawling_domain cd JOIN domain_history dh "
                "ON dh.id=cd.domain_history_id JOIN domains dom "
                "ON dom.id=dh.domain_id WHERE cd.crawling_id=%s)) "
                "GROUP BY d.domena "
                "ORDER BY d.prvi_put_videno DESC,d.domena",
                (pobiranje_id, pobiranje_id)).fetchall()
    except Exception:
        return []

def dan_nove_domene(r):
    ts = _u_zagrebu(r.get("prvi_put_videno"))
    return ts.date().isoformat() if hasattr(ts, "date") else str(ts or "")[:10]

def filtriraj_nove_domene(redovi, q="", dan="", uzorak=""):
    """Pretraga po domeni/hostu/izdavatelju, filtar dana prvog viđenja i
    uzorka (uzorak='ne' samo izvan uzorka, 'da' samo u uzorku)."""
    q = q.strip().lower(); rez = []
    for r in redovi:
        if dan and dan_nove_domene(r) != dan:
            continue
        if uzorak == "ne" and r.get("u_uzorku"):
            continue
        if uzorak == "da" and not r.get("u_uzorku"):
            continue
        if q and q not in " ".join(
                [str(r.get("domena") or ""), str(r.get("primjer_host") or "")]
                + [str(x) for x in (r.get("izdavatelji") or [])]).lower():
            continue
        rez.append(r)
    return rez

def statistika_novih_domena(redovi):
    po_danu = Counter(dan_nove_domene(r) for r in redovi if dan_nove_domene(r))
    po_danu_nove = Counter(dan_nove_domene(r) for r in redovi
                           if not r.get("u_uzorku") and dan_nove_domene(r))
    return {
        "ukupno": len(redovi),
        "izvan_uzorka": sum(1 for r in redovi if not r.get("u_uzorku")),
        "u_uzorku": sum(1 for r in redovi if r.get("u_uzorku")),
        "certifikata": sum(r.get("broj_certifikata") or 0 for r in redovi),
        "dana": len(po_danu),
        "po_danu": [{"dan": dan, "ukupno": po_danu[dan],
                     "izvan_uzorka": po_danu_nove.get(dan, 0)}
                    for dan in sorted(po_danu)],
        "izdavatelji": Counter(x for r in redovi
                               for x in (r.get("izdavatelji") or [])),
    }

# --- Javni dashboard (bez prijave, samo agregati) ---
# Agregatni longitudinalni podaci .hr uzorka na /javno (hr) i
# /javno?lang=en (en) te strojno citljiv /javno.json. Nikad ne izlaze
# imena domena, naslovi, tekst, whois, tvrdnje ni odgovori strucnjaka:
# samo brojevi po statusu/kategoriji/tehnologiji/TLS-u, prosjeci
# Lighthouse/WCAG i trend promjena (link rot, drift) kroz vrijeme.
# Grafovi su serverski SVG (bez vanjskih CDN-a i bez JavaScripta),
# uz svaki graf ide tablica s istim brojevima (pristupacnost).

JAVNI_TEKST = {
 "hr": {"pobiranje": "Pobiranje", "naslov": "PRAPROD — javni pregled .hr domene",
  "podnaslov": "Praćenje i analiza promjena na .hr domeni. Agregatni rezultati dovršenog pobiranja — bez pojedinačnih domena, sadržaja stranica i osobnih podataka.",
  "projekt": "Projekt 581-UNIOS-66", "odabrano": "Odabrano pobiranje",
  "razdoblje_pobiranja": "Razdoblje pobiranja", "razine": "Razine dubine",
  "vrste_poslova": "Uključene vrste poslova",
  "domena": "Domene", "poddomena": "Poddomene", "stranice": "Stranice",
  "resursi": "Resursi", "dokumenti": "Dokumenti",
  "snapshotova": "Snapshotova ukupno", "dana": "Dana pobiranja",
  "http200": "Dostupno (HTTP 200)", "tls13": "TLS 1.3",
  "robots": "Robots zabrana pobiranja", "ukupno_hostova": "domena i poddomena",
  "od_izmjerenih": "od izmjerenih", "bez_odgovora": "Bez odgovora",
  "nalazi": "Ključni nalazi",
  "nalaz_dostupnost": "Dostupno je {pct} % domena i poddomena (HTTP 200: {n} od {ukupno}).",
  "nalaz_tehnologija": "Najčešća tehnologija je {naziv} — na {n} domena i poddomena ({pct} %).",
  "nalaz_tls": "TLS 1.3 ima {n} od {ukupno} izmjerenih poslužitelja ({pct} %).",
  "nalaz_lh": "Prosječna Lighthouse ocjena performansi je {ocjena} (auditirano: {n}).",
  "nalaz_robots": "Pobiranje je robots.txt datotekom zabranilo {n} domena i poddomena.",
  "sek_pregled": "Pregled", "sek_dostupnost": "Dostupnost i sadržaj",
  "sek_tehnologija": "Tehnologija i sigurnost", "sek_kvaliteta": "Kvaliteta i pristupačnost",
  "sek_nove": "Nove domene", "sek_metodologija": "Metodologija",
  "statusi": "HTTP statusi", "kategorije": "Po kategoriji",
  "tehnologije": "Tehnologije", "tls": "TLS verzije", "jezici": "Jezici naslovnica",
  "tehnologije_opis": "Detekcija samo s naslovnice (oznake, resursi, zaglavlja, kolačići) po otiscima webappanalyzer; jedna domena može imati više tehnologija, ista tehnologija više domena.",
  "kategorije_tehnologija": "Kategorije tehnologija",
  "tls_opis": "Zadnje mjerenje po domeni i poddomeni, samo gdje je mjerenje provedeno.",
  "pq": "Postkvantna spremnost", "pq_mjereno": "Izmjereno poslužitelja",
  "pq_podrzano": "Podržava postkvantnu grupu",
  "pq_ocjene": "Ocjene domena", "pq_slabe": "Najčešće slabe točke",
  "posta": "DNS sigurnost pošte", "posta_mjereno": "Izmjereno domena",
  "posta_ocjene": "Ocjene domena", "posta_slabe": "Najčešće slabe točke",
  "portovi": "Skeniranje portova", "portovi_mjereno": "Skenirano domena",
  "portovi_filtered": "Vatrozid zabranjuje čitanje portova",
  "portovi_najcesci": "Najčešće otvoreni portovi",
  "ai": "Spremnost za AI i strojno čitanje",
  "ai_mjereno": "Izmjereno domena",
  "ai_llms": "Ima llms.txt", "ai_ai_txt": "Ima ai.txt",
  "ai_blokira": "Blokira barem jednog AI bota",
  "ai_bez_pravila": "robots.txt bez pravila za AI botove",
  "ai_omjer": "Prosječan omjer sadržaja i šuma (%)",
  "ai_strukturirano": "Ima strukturirane podatke (JSON-LD/microdata/RDFa)",
  "ai_og": "OpenGraph potpun",
  "ai_hr_udio": "Prosječan udio hrvatskog sadržaja (%)",
  "preglednik": "Sigurnost preglednika",
  "preglednik_provjereno": "Provjereno stranica",
  "preglednik_nalazi": "Potvrđeni nalazi virusa (naziv virusa)",
  "mrezna": "Mrežna i DNS infrastruktura",
  "mrezna_mjereno": "Izmjereno domena",
  "mrezna_ipv6": "Ima IPv6 (AAAA)", "mrezna_ipv6_dostupno": "Dostupno preko IPv6",
  "mrezna_dnssec": "DNSSEC", "mrezna_spf": "SPF",
  "mrezna_dmarc": "DMARC", "mrezna_http2": "HTTP/2",
  "mrezna_http3": "HTTP/3 (QUIC) najava",
  "mrezna_asn": "Koncentracija po pružatelju (ASN)",
  "mrezna_cloud": "Koncentracija po cloud sustavu",
  "odrzivost": "Održivost i performanse (Green Web)",
  "odrzivost_mjereno": "Izmjereno domena",
  "odrzivost_tezina": "Prosječna težina naslovnice (MB)",
  "odrzivost_co2": "Prosječna procjena CO2 po posjeti (g, SWD v4)",
  "odrzivost_ocjene": "Ocjene ugljika",
  "odrzivost_moderne": "Prosječan udio WebP/AVIF slika (% bajtova)",
  "odrzivost_brotli": "Koristi Brotli ili Zstd kompresiju",
  "odrzivost_zeleni": "Zeleni hosting potvrđen",
  "odrzivost_nepoznat": "Zeleni hosting nepoznat",
  "w3c": "W3C valjanost", "w3c_provjereno": "Provjereno stranica",
  "w3c_html": "HTML bez grešaka", "w3c_css": "CSS bez grešaka",
  "lh": "Lighthouse i WCAG",
  "lh_opis": "Mobilna emulacija i simulirano usporavanje, kao PageSpeed Insights; laboratorijsko mjerenje, ne iskustvo stvarnih korisnika. Domene kojima robots.txt zabranjuje pobiranje ne auditiraju se.",
  "auditirano": "Auditirano", "greska": "Audit nije uspio",
  "prosjek": "Prosjek", "wcag_prosjek": "WCAG prekršaja po domeni (prosjek)",
  "wcag_bez": "Bez WCAG prekršaja", "najcesci_wcag": "Najčešći WCAG prekršaji (axe)",
  "trend": "Dostupnost po danu završetka domene", "dan": "Dan",
  "dostupnost": "Dostupnost %",
  "promjene": "Promjene između pobiranja (link rot i drift)",
  "razdoblje": "Razdoblje", "nestala": "Nestala", "vratila": "Vratila se",
  "promijenjena": "Promijenjena", "drift": "Semantički drift",
  "lh_trend": "Prosjeci Lighthouse po danu audita",
  "nove": "Nove .hr domene iz CT logova",
  "nove_opis": "Domene čiji je certifikat prvi put viđen u Certificate Transparency logovima otkako ih pratimo, bez imena domena. Certifikat može biti obnova, pa to nije broj novih registracija.",
  "nove_ukupno": "Viđeno domena ukupno", "nove_izvan": "Izvan uzorka",
  "nove_dan": "Prvi put viđeno tog dana",
  "metodologija": "Metodologija i ograničenja",
  "met_opseg": "Opseg ovog pobiranja", "met_kako": "Kako pobiranje radi",
  "met_ogranicenja": "Ograničenja — kako čitati brojeve",
  "met_hostova": "Domena i poddomena u opsegu", "met_stranica": "Pobranih stranica",
  "met_razine_vrijednost": "do {n}. razine od početne stranice svake domene i poddomene",
  "met_korak1_n": "1. Odabir domena",
  "met_korak1": "Početne domene zadaje voditelj pobiranja; poddomene se otkrivaju iz poveznica i ulaze u isto pobiranje. Aliasi i varijante s www prepoznaju se i ne pobiru dvaput.",
  "met_korak2_n": "2. Pobiranje",
  "met_korak2": "Poštuje se robots.txt i razmak od najmanje 2 sekunde po poslužitelju. Dubina se računa od početne stranice svake domene i poddomene zasebno; dokumenti se preuzimaju bez obzira na razinu.",
  "met_korak3_n": "3. Obrada",
  "met_korak3": "Samo uključene vrste poslova ovog pobiranja: {vrste}. Opseg snimki, Lighthouse audita i W3C provjere (naslovnice ili sve stranice) dio je postavki pobiranja.",
  "met_korak4_n": "4. Objavljivanje",
  "met_korak4": "Javno se objavljuju samo agregati dovršenog pobiranja. Imena domena, sadržaj stranica, tvrdnje stručnjaka i osobni podaci ne izlaze; tekst se anonimizira prije pohrane.",
  "met_ogr1": "Rezultati opisuju odabrani opseg ovog pobiranja, ne cijelu .hr domenu; udio se uvijek odnosi na domene i poddomene u opsegu, odnosno na izmjereni dio gdje je tako navedeno.",
  "met_ogr2": "Snimka je stanje u trenutku pobiranja: sadržaj, dostupnost i tehnologije mogu se promijeniti odmah nakon.",
  "met_ogr3": "Domene koje zabranjuju pobiranje, ne odgovaraju ili traže prijavu vide se samo u statusima — njihov sadržaj nije analiziran.",
  "met_ogr4": "Detekcija tehnologija je heuristička i samo s naslovnice, bez izvršavanja JavaScripta; zaključene tehnologije (npr. PHP uz WordPress) imaju nižu pouzdanost. Lighthouse je laboratorijsko mjerenje na mobilnoj emulaciji.",
  "met_ogr5": "Nove domene iz CT logova znače prvi viđeni certifikat, ne nužno novu registraciju domene.",
  "met_drift": "Semantički drift, gdje je prikazan, kosinusna je udaljenost embeddinga teksta naslovnice između uzastopnih pobiranja (prag 0,05).",
  "vrsta_pobiranje": "pobiranje domena", "vrsta_embedding": "embedding teksta",
  "vrsta_ocr": "OCR/vision dokumenata i slika", "vrsta_snimke": "snimke naslovnica",
  "vrsta_lighthouse": "Lighthouse/WCAG", "vrsta_tehnologije": "detekcija tehnologija",
  "vrsta_w3c": "W3C valjanost HTML i CSS", "vrsta_postkvantna": "postkvantna spremnost",
  "vrsta_semantika": "semantika i licence",
  "vrsta_sigurnost": "sigurnost i privatnost",
  "vrsta_graf": "graf poveznica", "vrsta_portovi": "skeniranje portova",
  "vrsta_preglednik": "sigurnost preglednika",
  "vrsta_ai": "spremnost za AI i strojno čitanje",
  "vrsta_mrezna": "mrežna i DNS infrastruktura",
  "vrsta_odrzivost": "održivost i performanse (Green Web)",
  "opseg_naslovnice": "samo naslovnice", "opseg_sve": "sve stranice",
  "azurirano": "Podaci do", "bez_podataka": "Još nema dovršenog pobiranja za javni pregled.",
  "preskoci": "Preskoči na sadržaj", "vrijednost": "Broj domena",
  "udio": "Udio", "tablica": "Tablica s istim brojevima",
  "json": "Strojno čitljivi agregati (JSON)"},
 "en": {"pobiranje": "Crawling", "naslov": "PRAPROD — public overview of the .hr domain",
  "podnaslov": "Tracking and analysing changes in the .hr domain. Aggregate results of a completed crawling — without individual domains, page content or personal data.",
  "projekt": "Project 581-UNIOS-66", "odabrano": "Selected crawling",
  "razdoblje_pobiranja": "Crawling period", "razine": "Depth levels",
  "vrste_poslova": "Included job types",
  "domena": "Domains", "poddomena": "Subdomains", "stranice": "Pages",
  "resursi": "Resources", "dokumenti": "Documents",
  "snapshotova": "Snapshots total", "dana": "Sampling days",
  "http200": "Reachable (HTTP 200)", "tls13": "TLS 1.3",
  "robots": "Robots disallows crawling", "ukupno_hostova": "domains and subdomains",
  "od_izmjerenih": "of those measured", "bez_odgovora": "No response",
  "nalazi": "Key findings",
  "nalaz_dostupnost": "{pct}% of domains and subdomains are reachable (HTTP 200: {n} of {ukupno}).",
  "nalaz_tehnologija": "The most common technology is {naziv} — on {n} domains and subdomains ({pct}%).",
  "nalaz_tls": "TLS 1.3 is supported by {n} of {ukupno} measured servers ({pct}%).",
  "nalaz_lh": "The average Lighthouse performance score is {ocjena} (audited: {n}).",
  "nalaz_robots": "Crawling is disallowed by robots.txt on {n} domains and subdomains.",
  "sek_pregled": "Overview", "sek_dostupnost": "Availability and content",
  "sek_tehnologija": "Technology and security", "sek_kvaliteta": "Quality and accessibility",
  "sek_nove": "New domains", "sek_metodologija": "Methodology",
  "statusi": "HTTP statuses", "kategorije": "By category",
  "tehnologije": "Technologies", "tls": "TLS versions", "jezici": "Homepage languages",
  "tehnologije_opis": "Detected from the homepage only (markup, resources, headers, cookies) using webappanalyzer fingerprints; one domain can use several technologies and one technology can appear on many domains.",
  "kategorije_tehnologija": "Technology categories",
  "tls_opis": "Latest measurement per domain and subdomain, only where a measurement was made.",
  "pq": "Post-quantum readiness", "pq_mjereno": "Servers measured",
  "pq_podrzano": "Supports a post-quantum group",
  "pq_ocjene": "Domain grades", "pq_slabe": "Most common weak points",
  "posta": "Mail DNS security", "posta_mjereno": "Domains measured",
  "posta_ocjene": "Domain grades", "posta_slabe": "Most common weak points",
  "portovi": "Port scanning", "portovi_mjereno": "Domains scanned",
  "portovi_filtered": "Firewall blocks port reading",
  "portovi_najcesci": "Most common open ports",
  "ai": "AI and machine-reading readiness",
  "ai_mjereno": "Domains measured",
  "ai_llms": "Has llms.txt", "ai_ai_txt": "Has ai.txt",
  "ai_blokira": "Blocks at least one AI bot",
  "ai_bez_pravila": "robots.txt without AI bot rules",
  "ai_omjer": "Average content-to-boilerplate ratio (%)",
  "ai_strukturirano": "Has structured data (JSON-LD/microdata/RDFa)",
  "ai_og": "Complete OpenGraph",
  "ai_hr_udio": "Average Croatian content share (%)",
  "preglednik": "Browser security",
  "preglednik_provjereno": "Pages checked",
  "preglednik_nalazi": "Confirmed virus findings (virus name)",
  "mrezna": "Network and DNS infrastructure",
  "mrezna_mjereno": "Domains measured",
  "mrezna_ipv6": "Has IPv6 (AAAA)", "mrezna_ipv6_dostupno": "Reachable over IPv6",
  "mrezna_dnssec": "DNSSEC", "mrezna_spf": "SPF",
  "mrezna_dmarc": "DMARC", "mrezna_http2": "HTTP/2",
  "mrezna_http3": "HTTP/3 (QUIC) advertised",
  "mrezna_asn": "Concentration by provider (ASN)",
  "mrezna_cloud": "Concentration by cloud system",
  "odrzivost": "Sustainability and performance (Green Web)",
  "odrzivost_mjereno": "Domains measured",
  "odrzivost_tezina": "Average homepage weight (MB)",
  "odrzivost_co2": "Average estimated CO2 per visit (g, SWD v4)",
  "odrzivost_ocjene": "Carbon ratings",
  "odrzivost_moderne": "Average WebP/AVIF image share (% of bytes)",
  "odrzivost_brotli": "Uses Brotli or Zstd compression",
  "odrzivost_zeleni": "Green hosting confirmed",
  "odrzivost_nepoznat": "Green hosting unknown",
  "w3c": "W3C validity", "w3c_provjereno": "Pages checked",
  "w3c_html": "HTML without errors", "w3c_css": "CSS without errors",
  "lh": "Lighthouse and WCAG",
  "lh_opis": "Mobile emulation with simulated throttling, as in PageSpeed Insights; a lab measurement, not real-user experience. Domains whose robots.txt disallows crawling are not audited.",
  "auditirano": "Audited", "greska": "Audit failed",
  "prosjek": "Average", "wcag_prosjek": "WCAG violations per domain (average)",
  "wcag_bez": "Without WCAG violations", "najcesci_wcag": "Most common WCAG violations (axe)",
  "trend": "Availability by domain completion day", "dan": "Day",
  "dostupnost": "Availability %",
  "promjene": "Changes between crawlings (link rot and drift)",
  "razdoblje": "Period", "nestala": "Disappeared", "vratila": "Returned",
  "promijenjena": "Changed", "drift": "Semantic drift",
  "lh_trend": "Lighthouse averages by audit day",
  "nove": "New .hr domains from CT logs",
  "nove_opis": "Domains whose certificate was first seen in Certificate Transparency logs since we started tracking, without domain names. A certificate may be a renewal, so this is not a count of new registrations.",
  "nove_ukupno": "Domains seen in total", "nove_izvan": "Outside the sample",
  "nove_dan": "First seen that day",
  "metodologija": "Methodology and limitations",
  "met_opseg": "Scope of this crawling", "met_kako": "How the crawling works",
  "met_ogranicenja": "Limitations — how to read the numbers",
  "met_hostova": "Domains and subdomains in scope", "met_stranica": "Pages crawled",
  "met_razine_vrijednost": "up to level {n} from the start page of each domain and subdomain",
  "met_korak1_n": "1. Selecting domains",
  "met_korak1": "Start domains are set by the crawling lead; subdomains are discovered from links and join the same crawling. Aliases and www variants are recognised and never crawled twice.",
  "met_korak2_n": "2. Crawling",
  "met_korak2": "robots.txt is respected with at least 2 seconds between requests to a server. Depth is counted from the start page of each domain and subdomain separately; documents are fetched regardless of level.",
  "met_korak3_n": "3. Processing",
  "met_korak3": "Only the job types included in this crawling: {vrste}. The scope of screenshots, Lighthouse audits and W3C checks (homepages or all pages) is part of the crawling settings.",
  "met_korak4_n": "4. Publishing",
  "met_korak4": "Only aggregates of a completed crawling are published. Domain names, page content, expert claims and personal data never leave the system; text is anonymised before storage.",
  "met_ogr1": "Results describe the selected scope of this crawling, not the whole .hr domain; shares always refer to the domains and subdomains in scope, or to the measured part where stated.",
  "met_ogr2": "A crawling is a snapshot in time: content, availability and technology can change immediately afterwards.",
  "met_ogr3": "Domains that disallow crawling, do not respond or require sign-in appear only in the statuses — their content was not analysed.",
  "met_ogr4": "Technology detection is heuristic and homepage-only, without executing JavaScript; implied technologies (e.g. PHP with WordPress) carry lower confidence. Lighthouse is a lab measurement on mobile emulation.",
  "met_ogr5": "New domains from CT logs mean a first-seen certificate, not necessarily a new domain registration.",
  "met_drift": "Semantic drift, where shown, is the cosine distance between homepage text embeddings of consecutive crawlings (threshold 0.05).",
  "vrsta_pobiranje": "domain crawling", "vrsta_embedding": "text embedding",
  "vrsta_ocr": "document and image OCR/vision", "vrsta_snimke": "homepage screenshots",
  "vrsta_lighthouse": "Lighthouse/WCAG", "vrsta_tehnologije": "technology detection",
  "vrsta_w3c": "W3C HTML and CSS validity", "vrsta_postkvantna": "post-quantum readiness",
  "vrsta_semantika": "semantics and licences",
  "vrsta_sigurnost": "security and privacy",
  "vrsta_graf": "link graph", "vrsta_portovi": "port scanning",
  "vrsta_preglednik": "browser security",
  "vrsta_ai": "AI and machine-reading readiness",
  "vrsta_mrezna": "network and DNS infrastructure",
  "vrsta_odrzivost": "sustainability and performance (Green Web)",
  "opseg_naslovnice": "homepages only", "opseg_sve": "all pages",
  "azurirano": "Data up to", "bez_podataka": "No completed crawling for the public overview yet.",
  "preskoci": "Skip to content", "vrijednost": "Domains",
  "udio": "Share", "tablica": "Table with the same numbers",
  "json": "Machine-readable aggregates (JSON)"}}

def javni_podaci(snapshotovi, auditi, nove=None):
    """Samo agregati; ulaz su snapshotovi, Lighthouse auditi i CT domene."""
    snapshotovi = sorted(snapshotovi, key=lambda x: (str(x.get("ts") or ""),
                                                     x.get("id") or 0),
                          reverse=True)  # najnoviji prvi
    najnoviji = najnoviji_po_domeni(snapshotovi)
    st = statistika_pobiranja(snapshotovi, najnoviji)
    lh = statistika_lighthouse(auditi)
    # trend dostupnosti: zadnji snapshot dana po domeni
    po_danu = {}
    for r in sorted(snapshotovi, key=lambda x: (str(x.get("ts") or ""),
                                                x.get("id") or 0)):
        dan = dan_snapshota(r)
        if dan:
            po_danu.setdefault(dan, {})[r["domena"]] = r
    trend = [{"dan": dan, "domena": len(po_danu[dan]),
              "http200": sum(1 for r in po_danu[dan].values()
                             if r.get("status") == 200)}
             for dan in sorted(po_danu)]
    for t in trend:
        t["dostupnost_pct"] = (round(100 * t["http200"] / t["domena"], 1)
                               if t["domena"] else None)
    promjene, parovi, _ = promjene_iz_snapshota(snapshotovi)
    trend_promjena = []
    for par in parovi:
        s = statistika_promjena(
            [p for p in promjene if p["kljuc_poslije"] == par["kljuc_poslije"]],
            par)
        trend_promjena.append({"prije": par["oznaka_prije"],
                               "poslije": par["oznaka_poslije"], **s})
    # Lighthouse prosjeci po danu audita (svi uspjeli auditi tog dana)
    lh_po_danu = {}
    for x in auditi:
        if x.get("status") == "ok" and x.get("ts"):
            lh_po_danu.setdefault(str(x["ts"])[:10], []).append(x)
    lh_trend = []
    for dan in sorted(lh_po_danu):
        red = {"dan": dan, "auditirano": len(lh_po_danu[dan])}
        for polje, _ in OCJENE_LH:
            v = [x[polje] for x in lh_po_danu[dan] if x.get(polje) is not None]
            red[polje] = round(sum(v) / len(v), 1) if v else None
        lh_trend.append(red)
    zadnji = max((str(r.get("ts") or "") for r in snapshotovi), default="")
    nove_st = statistika_novih_domena(nove or [])
    return {
        "domena": st["domena"], "snapshotova": st["snapshotova"],
        "dana": st["dana"], "http200": st["http200"],
        "bez_odgovora": st["bez_odgovora"],
        "robots_zabrana": st["robots_zabrana"], "tls13": st["tls13"],
        "statusi": dict(st["statusi"].most_common()),
        "kategorije": dict(st["kategorije"].most_common()),
        "tehnologije": dict(st["tehnologije"].most_common(15)),
        "kategorije_tehnologija": {},
        "tls": dict(Counter(r.get("tls") or "—"
                            for r in najnoviji).most_common()),
        "jezici": dict(st["jezici"].most_common(10)),
        "lighthouse": {"auditirano": lh["auditirano"],
                       "robots_zabrana": lh["robots_zabrana"],
                       "greska": lh["greska"], "prosjeci": lh["prosjeci"],
                       "wcag_prosjek": lh["wcag_prosjek"],
                       "wcag_bez_preksaja": lh["wcag_bez_preksaja"],
                       "najcesci_wcag": dict(lh["najcesci_wcag"].most_common(10))},
        "trend_dostupnosti": trend, "trend_promjena": trend_promjena,
        "trend_lighthouse": lh_trend, "podaci_do": zadnji[:16],
        "nove_domene_ct": {"ukupno": nove_st["ukupno"],
                           "izvan_uzorka": nove_st["izvan_uzorka"],
                           "u_uzorku": nove_st["u_uzorku"],
                           "certifikata": nove_st["certifikata"],
                           "po_danu": nove_st["po_danu"]}}

def javni_podaci_iz_pobiranja(pobiranje_id):
    """Agregati dovršenog pobiranja iz stvarnih tablica (ADR 0056).

    Snapshot arhiva nije izvor za javni dio: broje se domene i
    poddomene, stranice, statusi, kategorije, tehnologije, TLS
    (postkvantna mjerenja), jezici naslovnica, Lighthouse/WCAG i
    CT nove domene odabranog dovršenog pobiranja. Samo agregati,
    bez imena domena. Vraća None ako pobiranje nije dovršeno.
    """
    if not DATABASE_URL or not pobiranje_id:
        return None
    try:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            pob = conn.execute(
                "SELECT id, name, status, startdate, enddate, "
                "levels_crawling, job_crawl, job_embedding, job_ocr, "
                "job_screenshots, job_lighthouse, job_technologies, "
                "job_w3c, job_post_quantum, job_semantics, "
                "job_security_privacy, job_link_graph, "
                "job_port_scan, job_browser_security, "
                "job_ai_readiness, job_network_dns, job_green_web, "
                "screenshot_scope, lighthouse_scope, w3c_scope, "
                "browser_security_scope FROM crawling "
                "WHERE id=%s", (pobiranje_id,)).fetchone()
            if not pob or pob["status"] != "done":
                return None
            def jedan(sql, *par):
                return conn.execute(sql, par).fetchone()
            def svi(sql, *par):
                return conn.execute(sql, par).fetchall()
            osn = jedan(
                "SELECT count(*) FILTER (WHERE NOT cd.is_subdomain) AS domena,"
                " count(*) FILTER (WHERE cd.is_subdomain) AS poddomena,"
                " count(*) FILTER (WHERE cd.status_code=200) AS http200,"
                " count(*) FILTER (WHERE cd.status_code IS NULL) AS bez"
                " FROM crawling_domain cd WHERE cd.crawling_id=%s "
                "AND cd.alias_of_id IS NULL", pobiranje_id)
            str_ = jedan(
                "SELECT count(p.*) AS stranice,"
                " count(DISTINCT p.timestamp::date) AS dana,"
                " count(DISTINCT cd.id) FILTER"
                "   (WHERE p.level=1 AND p.robots_allowed IS FALSE) AS robots"
                " FROM page p JOIN crawling_domain cd"
                "   ON cd.id=p.crawling_domain_id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL",
                pobiranje_id)
            statusi = {str(r["status_code"]) if r["status_code"]
                       else "bez odgovora": r["n"] for r in svi(
                "SELECT status_code, count(*) AS n FROM crawling_domain"
                " WHERE crawling_id=%s AND alias_of_id IS NULL "
                "GROUP BY status_code"
                " ORDER BY n DESC", pobiranje_id)}
            kategorije = {(r["code"] or r["name_hr"] or "—"): r["n"]
                          for r in svi(
                "SELECT kat.code, kat.name_hr, count(*) AS n"
                " FROM crawling_domain cd"
                " LEFT JOIN domain_category kat ON kat.id=cd.category_id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "GROUP BY kat.code, kat.name_hr"
                " ORDER BY n DESC", pobiranje_id)}
            # vezna tablica (ADR 0078); jedna domena vise
            # tehnologija, ista tehnologija na vise domena
            tehnologije = {r["technology_name"]: r["n"] for r in svi(
                "SELECT t.name AS technology_name,"
                " count(DISTINCT cdt.crawling_domain_id) AS n"
                " FROM crawling_domain_technology cdt"
                " JOIN technology t ON t.id=cdt.technology_id"
                " JOIN crawling_domain cd ON cd.id=cdt.crawling_domain_id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "GROUP BY t.name"
                " ORDER BY n DESC LIMIT 15", pobiranje_id)}
            if not tehnologije:
                tehnologije = {r["technology_name"]: r["n"] for r in svi(
                    "SELECT dt.technology_name,"
                    " count(DISTINCT dt.crawling_domain_id) AS n"
                    " FROM domain_technology dt"
                    " JOIN crawling_domain cd ON cd.id=dt.crawling_domain_id"
                    " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                    "GROUP BY dt.technology_name"
                    " ORDER BY n DESC LIMIT 15", pobiranje_id)}
            kategorije_tehnologija = {
                (r["category_hr"] or r["category_en"] or "—"): r["n"]
                for r in svi(
                    "SELECT t.category_hr, t.category_en,"
                    " count(DISTINCT cdt.crawling_domain_id) AS n"
                    " FROM crawling_domain_technology cdt"
                    " JOIN technology t ON t.id=cdt.technology_id"
                    " JOIN crawling_domain cd"
                    " ON cd.id=cdt.crawling_domain_id"
                    " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                    "GROUP BY t.category_hr, t.category_en"
                    " ORDER BY n DESC LIMIT 15", pobiranje_id)}
            tls_redovi = svi(
                "SELECT DISTINCT ON (cd.id) cd.id, pq.tls_version"
                " FROM crawling_domain cd"
                " JOIN domain_pq_tls pq ON pq.crawling_domain_id=cd.id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL"
                " ORDER BY cd.id, pq.measured_at DESC", pobiranje_id)
            jezici = {(r["lang"] or "—"): r["n"] for r in svi(
                "SELECT p.lang, count(*) AS n FROM page p"
                " JOIN crawling_domain cd ON cd.id=p.crawling_domain_id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "AND p.level=1"
                " GROUP BY p.lang ORDER BY n DESC LIMIT 10", pobiranje_id)}
            trend = [{"dan": str(r["dan"]), "domena": r["n"],
                      "http200": r["http200"],
                      "dostupnost_pct": (round(100 * r["http200"] / r["n"], 1)
                                         if r["n"] else None)}
                     for r in svi(
                "SELECT enddate::date AS dan, count(*) AS n,"
                " count(*) FILTER (WHERE status_code=200) AS http200"
                " FROM crawling_domain WHERE crawling_id=%s"
                " AND alias_of_id IS NULL AND enddate IS NOT NULL "
                "GROUP BY dan ORDER BY dan",
                pobiranje_id)]
            dodatno = jedan(
                "SELECT count(DISTINCT pr.id) AS resursi,"
                " count(DISTINCT dt.id) AS dokumenti"
                " FROM crawling_domain cd"
                " JOIN page p ON p.crawling_domain_id=cd.id"
                " LEFT JOIN page_resource pr ON pr.page_id=p.id"
                " LEFT JOIN document_text dt ON dt.page_resource_id=pr.id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL",
                pobiranje_id)
            pq_redovi = svi(
                "SELECT DISTINCT ON (cd.id) pq.*"
                " FROM crawling_domain cd"
                " JOIN domain_pq_tls pq ON pq.crawling_domain_id=cd.id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL"
                " ORDER BY cd.id, pq.measured_at DESC", pobiranje_id)
            pq_st = {"mjereno": len(pq_redovi),
                     "podrzano": sum(1 for r in pq_redovi
                                     if r.get("pq_supported"))}
            pq_agregat = postkvantna_procjena.agregat(pq_redovi)
            posta_redovi = svi(
                "SELECT cd.mx_records, cd.spf_record, cd.dmarc_record,"
                " cd.dkim_selectors, cd.mta_sts_record, cd.mta_sts_policy,"
                " cd.tls_rpt_record, cd.bimi_record, cd.caa_records,"
                " cd.dnssec_enabled, cd.mail_security_checked_at"
                " FROM crawling_domain cd"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL"
                " AND cd.mail_security_checked_at IS NOT NULL",
                pobiranje_id)
            posta_agregat = dns_posta_procjena.agregat(posta_redovi)
            # Skeniranje portova (ADR 0109): javno samo agregati,
            # bez naziva domena i IP adresa.
            portovi_st = jedan(
                "SELECT count(*) AS mjereno, "
                "count(*) FILTER (WHERE s.status='filtered') "
                "AS filtered FROM domain_port_scan s "
                "JOIN crawling_domain cd "
                "ON cd.id=s.crawling_domain_id "
                "WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "AND s.finished_at IS NOT NULL", pobiranje_id)
            portovi_najcesci = {
                f"{r['port_number']}/{r['protocol']}": r["n"]
                for r in svi(
                    "SELECT o.protocol, o.port_number, "
                    "count(DISTINCT o.crawling_domain_id) AS n "
                    "FROM domain_open_port o "
                    "JOIN crawling_domain cd "
                    "ON cd.id=o.crawling_domain_id "
                    "WHERE cd.crawling_id=%s "
                    "AND cd.alias_of_id IS NULL AND o.state='open' "
                    "GROUP BY o.protocol, o.port_number "
                    "ORDER BY n DESC, o.port_number LIMIT 15",
                    pobiranje_id)}
            # Sigurnost preglednika (ADR 0112): javno samo
            # potvrđeni nalazi, naziv virusa i agregati, bez
            # naziva domene.
            preglednik_st = jedan(
                "SELECT count(*) AS provjereno FROM "
                "page_browser_security s JOIN crawling_domain cd "
                "ON cd.id=s.crawling_domain_id "
                "WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "AND s.status IN ('ok','nalaz')", pobiranje_id)
            preglednik_nalazi = {
                (r["name_hr"] or r["threat_name"] or "—"): r["n"]
                for r in svi(
                    "SELECT coalesce(t.name_hr, s.threat_name) "
                    "AS name_hr, s.threat_name, count(*) AS n "
                    "FROM page_browser_security s "
                    "JOIN crawling_domain cd "
                    "ON cd.id=s.crawling_domain_id "
                    "LEFT JOIN browser_security_finding_type t "
                    "ON t.id=s.finding_type_id "
                    "WHERE cd.crawling_id=%s "
                    "AND cd.alias_of_id IS NULL "
                    "AND s.status='nalaz' "
                    "AND s.confirmation_status='potvrdjeno' "
                    "GROUP BY t.name_hr, s.threat_name "
                    "ORDER BY n DESC", pobiranje_id)}
            # Spremnost za AI (ADR 0124): javno samo agregati,
            # bez naziva domena.
            ai_st = jedan(
                "SELECT count(DISTINCT cd.id) AS mjereno, "
                "count(DISTINCT cd.id) FILTER (WHERE t.code='llms-txt') "
                "AS llms, "
                "count(DISTINCT cd.id) FILTER (WHERE t.code='ai-txt') "
                "AS ai_txt, "
                "count(DISTINCT cd.id) FILTER "
                "(WHERE t.code='ai-bot-blokiran') AS blokira, "
                "count(DISTINCT cd.id) FILTER "
                "(WHERE t.code='robots-bez-ai-pravila') AS bez_pravila, "
                "count(DISTINCT cd.id) FILTER "
                "(WHERE t.code IN ('json-ld','microdata-rdfa')) "
                "AS strukturirano, "
                "count(DISTINCT cd.id) FILTER (WHERE t.code='og-potpun') "
                "AS og_potpun, "
                "avg(f.value_num) FILTER "
                "(WHERE t.code='omjer-sadrzaja') AS omjer, "
                "avg(f.value_num) FILTER "
                "(WHERE t.code='jezik-sadrzaja') AS hr_udio "
                "FROM crawling_domain cd "
                "LEFT JOIN domain_ai_finding f "
                "ON f.crawling_domain_id = cd.id "
                "LEFT JOIN ai_finding_type t "
                "ON t.id = f.finding_type_id "
                "WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL "
                "AND cd.ai_readiness_checked_at IS NOT NULL",
                pobiranje_id)
            # Mrežna i DNS infrastruktura (ADR 0125): javno samo
            # agregati i koncentracija, bez naziva domena.
            try:
                mrezna_st = jedan(
                    "SELECT count(*) AS mjereno, "
                    "count(*) FILTER (WHERE cardinality("
                    "n.ipv6_addresses) > 0) AS ipv6, "
                    "count(*) FILTER (WHERE n.ipv6_reachable) "
                    "AS ipv6_dostupno, "
                    "count(*) FILTER (WHERE n.dnssec_enabled) "
                    "AS dnssec, "
                    "count(*) FILTER (WHERE n.spf_record "
                    "IS NOT NULL) AS spf, "
                    "count(*) FILTER (WHERE n.dmarc_record "
                    "IS NOT NULL) AS dmarc, "
                    "count(*) FILTER (WHERE n.http2) AS http2, "
                    "count(*) FILTER (WHERE n.http3) AS http3 "
                    "FROM domain_network_dns n "
                    "JOIN crawling_domain cd "
                    "ON cd.id=n.crawling_domain_id "
                    "WHERE cd.crawling_id=%s "
                    "AND cd.alias_of_id IS NULL "
                    "AND n.status='ok'", pobiranje_id)
                mrezna_asn = {
                    (f"AS{r['asn']} {r['asn_name'] or ''}".strip()):
                    r["n"] for r in svi(
                        "SELECT n.asn, n.asn_name, count(*) AS n "
                        "FROM domain_network_dns n "
                        "JOIN crawling_domain cd "
                        "ON cd.id=n.crawling_domain_id "
                        "WHERE cd.crawling_id=%s "
                        "AND cd.alias_of_id IS NULL "
                        "AND n.asn IS NOT NULL "
                        "GROUP BY n.asn, n.asn_name "
                        "ORDER BY n DESC LIMIT 15", pobiranje_id)}
                mrezna_cloud = {
                    (r["name_hr"] or "—"): r["n"] for r in svi(
                        "SELECT cs.name_hr, count(*) AS n "
                        "FROM domain_network_dns n "
                        "JOIN crawling_domain cd "
                        "ON cd.id=n.crawling_domain_id "
                        "JOIN cloud_system cs "
                        "ON cs.id=n.cloud_system_id "
                        "WHERE cd.crawling_id=%s "
                        "AND cd.alias_of_id IS NULL "
                        "GROUP BY cs.name_hr ORDER BY n DESC",
                        pobiranje_id)}
            except Exception:
                mrezna_st = {"mjereno": 0}
                mrezna_asn, mrezna_cloud = {}, {}
            # Održivost (ADR 0126): javno samo agregati.
            try:
                odrzivost_st = jedan(
                    "SELECT count(DISTINCT cd.id) AS mjereno, "
                    "avg(f.value_num) FILTER "
                    "(WHERE t.code='tezina-stranice') AS tezina, "
                    "avg(f.value_num) FILTER "
                    "(WHERE t.code='co2-procjena') AS co2, "
                    "avg(f.value_num) FILTER "
                    "(WHERE t.code='slike-moderni-formati') "
                    "AS moderne, "
                    "count(DISTINCT cd.id) FILTER (WHERE t.code IN "
                    "('kompresija-brotli','kompresija-zstd')) "
                    "AS brotli, "
                    "count(DISTINCT cd.id) FILTER "
                    "(WHERE t.code='zeleni-hosting') AS zeleni, "
                    "count(DISTINCT cd.id) FILTER "
                    "(WHERE t.code='zeleni-hosting-nepoznat') "
                    "AS nepoznat "
                    "FROM crawling_domain cd "
                    "LEFT JOIN domain_green_finding f "
                    "ON f.crawling_domain_id = cd.id "
                    "LEFT JOIN green_finding_type t "
                    "ON t.id = f.finding_type_id "
                    "WHERE cd.crawling_id=%s "
                    "AND cd.alias_of_id IS NULL "
                    "AND cd.green_checked_at IS NOT NULL",
                    pobiranje_id)
                odrzivost_ocjene = {
                    r["value"]: r["n"] for r in svi(
                        "SELECT f.value, count(*) AS n "
                        "FROM domain_green_finding f "
                        "JOIN green_finding_type t "
                        "ON t.id = f.finding_type_id "
                        "JOIN crawling_domain cd "
                        "ON cd.id = f.crawling_domain_id "
                        "WHERE cd.crawling_id=%s "
                        "AND cd.alias_of_id IS NULL "
                        "AND t.code='ocjena-ugljika' "
                        "GROUP BY f.value", pobiranje_id)}
            except Exception:
                odrzivost_st = {"mjereno": 0}
                odrzivost_ocjene = {}
            w3c_st = jedan(
                "SELECT count(*) AS provjereno,"
                " count(*) FILTER (WHERE html_errors=0) AS html_valjano,"
                " count(*) FILTER (WHERE css_errors=0) AS css_valjano"
                " FROM page_w3c_result wr JOIN page p ON p.id=wr.page_id"
                " JOIN crawling_domain cd ON cd.id=p.crawling_domain_id"
                " WHERE cd.crawling_id=%s AND cd.alias_of_id IS NULL",
                pobiranje_id)
    except Exception:
        return None
    auditi = lighthouse_sve(pobiranje_id)
    lh = statistika_lighthouse(auditi)
    lh_po_danu = {}
    for x in auditi:
        if x.get("status") == "ok" and x.get("ts"):
            lh_po_danu.setdefault(str(x["ts"])[:10], []).append(x)
    lh_trend = []
    for dan in sorted(lh_po_danu):
        red = {"dan": dan, "auditirano": len(lh_po_danu[dan])}
        for polje, _ in OCJENE_LH:
            v = [x[polje] for x in lh_po_danu[dan] if x.get(polje) is not None]
            red[polje] = round(sum(v) / len(v), 1) if v else None
        lh_trend.append(red)
    nove_st = statistika_novih_domena(nove_domene_sve(pobiranje_id))
    kraj = pob["enddate"]
    def datum(v):
        return (v.strftime("%Y-%m-%d %H:%M")
                if hasattr(v, "strftime") else str(v or "")[:16])
    vrste = [kljuc for kljuc, stupac in (
        ("pobiranje", "job_crawl"), ("embedding", "job_embedding"),
        ("ocr", "job_ocr"), ("snimke", "job_screenshots"),
        ("lighthouse", "job_lighthouse"),
        ("tehnologije", "job_technologies"), ("w3c", "job_w3c"),
        ("postkvantna", "job_post_quantum"),
        ("semantika", "job_semantics"),
        ("sigurnost", "job_security_privacy"),
        ("graf", "job_link_graph"),
        ("portovi", "job_port_scan"),
        ("preglednik", "job_browser_security"),
        ("ai", "job_ai_readiness"),
        ("mrezna", "job_network_dns"),
        ("odrzivost", "job_green_web")) if pob.get(stupac)]
    return {
        "pobiranje_meta": {"naziv": pob["name"],
                           "pocetak": datum(pob["startdate"]),
                           "kraj": datum(kraj),
                           "razine": pob.get("levels_crawling"),
                           "vrste": vrste,
                           "opsezi": {"snimke": pob.get("screenshot_scope"),
                                      "lighthouse": pob.get("lighthouse_scope"),
                                      "w3c": pob.get("w3c_scope"),
                                      "preglednik": pob.get(
                                          "browser_security_scope")}},
        "resursi": dodatno["resursi"], "dokumenti": dodatno["dokumenti"],
        "pq": {"mjereno": pq_st["mjereno"], "podrzano": pq_st["podrzano"],
               "ocjene": pq_agregat["ocjene"],
               "slabe_tocke": pq_agregat["slabe_tocke"]},
        "posta": posta_agregat,
        "portovi": {"mjereno": portovi_st["mjereno"],
                    "filtered": portovi_st["filtered"],
                    "najcesci": portovi_najcesci},
        "preglednik": {"provjereno": preglednik_st["provjereno"],
                       "nalazi": preglednik_nalazi},
        "ai": {"mjereno": ai_st["mjereno"], "llms": ai_st["llms"],
               "ai_txt": ai_st["ai_txt"], "blokira": ai_st["blokira"],
               "bez_pravila": ai_st["bez_pravila"],
               "strukturirano": ai_st["strukturirano"],
               "og_potpun": ai_st["og_potpun"],
               "omjer": (round(ai_st["omjer"], 1)
                         if ai_st["omjer"] is not None else None),
               "hr_udio": (round(ai_st["hr_udio"], 1)
                           if ai_st["hr_udio"] is not None else None)},
        "mrezna": {**dict(mrezna_st), "asn": mrezna_asn,
                   "cloud": mrezna_cloud},
        "odrzivost": {
            "mjereno": odrzivost_st["mjereno"],
            "tezina_mb": (round(odrzivost_st["tezina"] / 1e6, 2)
                          if odrzivost_st.get("tezina") else None),
            "co2": (round(odrzivost_st["co2"], 3)
                    if odrzivost_st.get("co2") is not None else None),
            "moderne": (round(odrzivost_st["moderne"], 1)
                        if odrzivost_st.get("moderne") is not None
                        else None),
            "brotli": odrzivost_st.get("brotli") or 0,
            "zeleni": odrzivost_st.get("zeleni") or 0,
            "nepoznat": odrzivost_st.get("nepoznat") or 0,
            "ocjene": odrzivost_ocjene},
        "w3c": {"provjereno": w3c_st["provjereno"],
                "html_valjano": w3c_st["html_valjano"],
                "css_valjano": w3c_st["css_valjano"]},
        "domena": osn["domena"], "poddomena": osn["poddomena"],
        "stranice": str_["stranice"], "snapshotova": str_["stranice"],
        "dana": str_["dana"], "http200": osn["http200"],
        "bez_odgovora": osn["bez"], "robots_zabrana": str_["robots"] or 0,
        "tls13": sum(1 for r in tls_redovi
                     if "1.3" in (r["tls_version"] or "")),
        "statusi": statusi, "kategorije": kategorije,
        "tehnologije": tehnologije,
            "kategorije_tehnologija": kategorije_tehnologija,
        "tls": dict(Counter(r["tls_version"] or "—"
                            for r in tls_redovi).most_common()),
        "jezici": jezici,
        "lighthouse": {"auditirano": lh["auditirano"],
                       "robots_zabrana": lh["robots_zabrana"],
                       "greska": lh["greska"], "prosjeci": lh["prosjeci"],
                       "wcag_prosjek": lh["wcag_prosjek"],
                       "wcag_bez_preksaja": lh["wcag_bez_preksaja"],
                       "najcesci_wcag": dict(lh["najcesci_wcag"].most_common(10))},
        "trend_dostupnosti": trend, "trend_promjena": [],
        "trend_lighthouse": lh_trend,
        "podaci_do": (kraj.strftime("%Y-%m-%d %H:%M")
                      if hasattr(kraj, "strftime") else str(kraj or "")[:16]),
        "nove_domene_ct": {"ukupno": nove_st["ukupno"],
                           "izvan_uzorka": nove_st["izvan_uzorka"],
                           "u_uzorku": nove_st["u_uzorku"],
                           "certifikata": nove_st["certifikata"],
                           "po_danu": nove_st["po_danu"]}}

def _svg_stupci(brojac, oznaka):
    """Vodoravni stupci kao SVG; tablica uz graf nosi iste brojeve."""
    stavke = [(str(k), v) for k, v in brojac.items()][:15]
    if not stavke:
        return ""
    najveci = max(v for _, v in stavke) or 1
    visina = 26 * len(stavke) + 8
    redovi = []
    for i, (naziv, v) in enumerate(stavke):
        y = 4 + i * 26
        sirina = round(300 * v / najveci)
        redovi.append(
            f'<text x="0" y="{y + 15}" class="svg-tekst">{e(naziv[:28])}</text>'
            f'<rect x="190" y="{y}" width="{sirina}" height="18" rx="4" '
            f'fill="#cc2229"><title>{e(naziv)}: {v}</title></rect>'
            f'<text x="{196 + sirina}" y="{y + 15}" class="svg-tekst">{v}</text>')
    return (f'<svg viewBox="0 0 560 {visina}" role="img" '
            f'aria-label="{e(oznaka)}" class="graf">{"".join(redovi)}</svg>')

def _svg_linija(tocke, oznaka, maks=100):
    """Linijski graf vrijednosti 0..maks (None se preskace)."""
    valjane = [(i, v) for i, v in enumerate(tocke) if v is not None]
    if len(valjane) < 2:
        return ""
    n = max(len(tocke) - 1, 1)
    koord = " ".join(f"{20 + 520 * i / n:.0f},{170 - 150 * v / maks:.0f}"
                     for i, v in valjane)
    krugovi = "".join(
        f'<circle cx="{20 + 520 * i / n:.0f}" cy="{170 - 150 * v / maks:.0f}" '
        f'r="4" fill="#cc2229"><title>{v}</title></circle>'
        for i, v in valjane)
    return (f'<svg viewBox="0 0 560 190" role="img" aria-label="{e(oznaka)}" '
            f'class="graf"><line x1="20" y1="170" x2="540" y2="170" '
            f'stroke="#c9cbcc"/><polyline points="{koord}" fill="none" '
            f'stroke="#cc2229" stroke-width="3"/>{krugovi}</svg>')

def _javna_tablica(naslov, brojac, t, opis="", ukupno=None):
    """Vodoravni stupci (HTML) + sklopiva tablica s istim brojevima.

    Udio se računa prema ukupno (domene i poddomene u opsegu) kad je
    zadan, inače prema zbroju stavki."""
    if not brojac:
        return ""
    stavke = list(brojac.items())[:15]
    najveci = max(v for _, v in stavke) or 1
    baza = ukupno or sum(brojac.values()) or 1
    stupci = "".join(
        f'<div class="javni-stupac"><span class="javni-stupac-naziv">'
        f'{e(k)}</span><span class="javni-stupac-traka" aria-hidden="true">'
        f'<span style="width:{max(round(100 * v / najveci), 2)}%"></span></span>'
        f'<strong class="javni-stupac-broj">{v}</strong>'
        f'<span class="javni-stupac-udio">{round(100 * v / baza)} %</span></div>'
        for k, v in stavke)
    redovi = "".join(
        f'<tr><td>{e(k)}</td><td class="broj"><strong>{v}</strong></td>'
        f'<td class="broj">{round(100 * v / baza)} %</td></tr>'
        for k, v in brojac.items())
    return (f'<section class="panel javni-panel"><h3>{e(naslov)}</h3>'
            + (f'<p class="meta">{e(opis)}</p>' if opis else "")
            + f'{stupci}<details class="javna-tablica"><summary>'
            f'{e(t["tablica"])}</summary><div class="tab-omot"><table>'
            f'<caption class="sr-only">{e(naslov)}</caption>'
            f'<tr><th scope="col">{e(naslov)}</th>'
            f'<th scope="col" class="broj">{e(t["vrijednost"])}</th>'
            f'<th scope="col" class="broj">{e(t["udio"])}</th></tr>'
            f'{redovi}</table></div></details></section>')

def javna_stranica(podaci, lang="hr", pobiranja=None, odabrano=None):
    t = JAVNI_TEKST.get(lang, JAVNI_TEKST["hr"])
    lang = lang if lang in JAVNI_TEKST else "hr"
    drugi = "en" if lang == "hr" else "hr"
    meta = podaci.get("pobiranje_meta") or {}
    ukupno = (podaci.get("domena") or 0) + (podaci.get("poddomena") or 0)
    lh = podaci["lighthouse"]
    nove = podaci.get("nove_domene_ct") or {"ukupno": 0, "izvan_uzorka": 0,
                                            "po_danu": []}
    def broj(v):
        if v is None:
            return "—"
        if isinstance(v, float):
            s = f"{v:.1f}"
            return s.replace(".", ",") if lang == "hr" else s
        sep = "." if lang == "hr" else ","
        return f"{v:,}".replace(",", sep)
    def pct(n, baza):
        return round(100 * n / baza) if baza else 0
    # KPI kartice s kontekstom (udio / nazivnik), ne goli brojevi
    tls_mjereno = sum(podaci.get("tls", {}).values())
    kartice_podaci = [
        (t["domena"], podaci["domena"], ""),
        (t["poddomena"], podaci.get("poddomena", 0), "")]
    kartice_podaci.append(
        (t["stranice"] if "stranice" in podaci else t["snapshotova"],
         podaci.get("stranice", podaci["snapshotova"]),
         (f'{broj(podaci["resursi"])} {t["resursi"].lower()} · '
          f'{broj(podaci["dokumenti"])} {t["dokumenti"].lower()}')
         if podaci.get("resursi") else ""))
    kartice_podaci += [
        (t["http200"], podaci["http200"],
         f'{pct(podaci["http200"], ukupno)} % {t["ukupno_hostova"]}'
         if ukupno else ""),
        (t["tls13"], podaci["tls13"],
         f'{pct(podaci["tls13"], tls_mjereno)} % {t["od_izmjerenih"]}'
         if tls_mjereno else ""),
        (t["robots"], podaci["robots_zabrana"],
         f'{pct(podaci["robots_zabrana"], ukupno)} % {t["ukupno_hostova"]}'
         if ukupno else "")]
    kartice = "".join(
        f'<div class="kartica-stat javna-kartica"><div class="naziv">{e(n)}</div>'
        f'<div class="veliki">{broj(v)}</div>'
        + (f'<div class="javna-kartica-pod">{e(pod)}</div>' if pod else "")
        + "</div>" for n, v, pod in kartice_podaci)
    # ključni nalazi iz agregata (samo što podaci stvarno kažu)
    nalazi = []
    if ukupno:
        nalazi.append(t["nalaz_dostupnost"].format(
            pct=pct(podaci["http200"], ukupno), n=broj(podaci["http200"]),
            ukupno=broj(ukupno)))
    if podaci.get("tehnologije"):
        naziv, n = next(iter(podaci["tehnologije"].items()))
        nalazi.append(t["nalaz_tehnologija"].format(
            naziv=naziv, n=broj(n), pct=pct(n, ukupno)))
    if tls_mjereno:
        nalazi.append(t["nalaz_tls"].format(
            n=broj(podaci["tls13"]), ukupno=broj(tls_mjereno),
            pct=pct(podaci["tls13"], tls_mjereno)))
    if lh.get("auditirano") and lh["prosjeci"].get("performance") is not None:
        nalazi.append(t["nalaz_lh"].format(
            ocjena=broj(lh["prosjeci"]["performance"]),
            n=broj(lh["auditirano"])))
    if podaci.get("robots_zabrana"):
        nalazi.append(t["nalaz_robots"].format(
            n=broj(podaci["robots_zabrana"])))
    nalazi_html = ""
    if nalazi:
        nalazi_html = (f'<section class="panel javni-nalazi" id="pregled">'
                       f'<h2>{e(t["nalazi"])}</h2><ul>'
                       + "".join(f"<li>{e(x)}</li>" for x in nalazi)
                       + "</ul></section>")
    lh_kartice = "".join(
        f'<div class="lh-ocjena {_ocjena_razred(lh["prosjeci"][p])}">'
        f'<div class="lh-broj">{broj(lh["prosjeci"][p])}</div>'
        f'<div>{naziv} · {e(t["prosjek"])}</div></div>'
        for p, naziv in OCJENE_LH)
    def tablica_trenda(redovi, zaglavlja):
        if not redovi:
            return ""
        return ('<div class="tab-omot"><table><tr>'
                + "".join(f'<th scope="col">{e(z)}</th>' for z in zaglavlja)
                + f"</tr>{redovi}</table></div>")
    trend_redovi = "".join(
        f'<tr><td>{e(x["dan"])}</td><td class="broj">{broj(x["domena"])}</td>'
        f'<td class="broj">{broj(x["http200"])}</td>'
        f'<td class="broj">{broj(x["dostupnost_pct"])}</td></tr>'
        for x in podaci["trend_dostupnosti"])
    prom_redovi = "".join(
        f'<tr><td>{e(x["prije"])} → {e(x["poslije"])}</td>'
        f'<td class="broj">{broj(x["nestala"])}</td>'
        f'<td class="broj">{broj(x["vratila-se"])}</td>'
        f'<td class="broj">{broj(x["promijenjena"])}</td>'
        f'<td class="broj">{broj(x["drift"])}</td></tr>'
        for x in podaci["trend_promjena"])
    lh_trend_redovi = "".join(
        f'<tr><td>{e(x["dan"])}</td><td class="broj">{broj(x["auditirano"])}</td>'
        + "".join(f'<td class="broj">{broj(x[p])}</td>' for p, _ in OCJENE_LH)
        + "</tr>" for x in podaci["trend_lighthouse"])
    nove_redovi = "".join(
        f'<tr><td>{e(x["dan"])}</td><td class="broj">{broj(x["ukupno"])}</td>'
        f'<td class="broj">{broj(x["izvan_uzorka"])}</td></tr>'
        for x in nove["po_danu"])
    odabir = ""
    if pobiranja:
        opcije = "".join(
            f'<option value="{p["id"]}"'
            f'{" selected" if p["id"] == odabrano else ""}>{e(p["name"])}</option>'
            for p in pobiranja)
        odabir = (f'<form method="get" action="/javno" class="javni-odabir">'
                  f'<input type="hidden" name="lang" value="{lang}">'
                  f'<label>{e(t["pobiranje"])} <select name="pobiranje" '
                  f'onchange="this.form.submit()">{opcije}</select></label></form>')
    # hero meta iz odabranog pobiranja (bez fiksnog starog uzorka)
    hero_meta = []
    if meta.get("naziv"):
        hero_meta.append(f'{t["odabrano"]}: {meta["naziv"]}')
    if meta.get("pocetak") or meta.get("kraj"):
        hero_meta.append(f'{t["razdoblje_pobiranja"]}: '
                         f'{meta.get("pocetak", "")} – {meta.get("kraj", "")}')
    if meta.get("razine"):
        hero_meta.append(f'{t["razine"]}: {meta["razine"]}')
    hero_meta.append(f'{t["azurirano"]}: {podaci["podaci_do"]}')
    hero_meta_html = "".join(f'<span class="javna-oznaka">{e(x)}</span>'
                             for x in hero_meta if x.strip(" :–"))
    sekcije = [("pregled", t["sek_pregled"]),
               ("dostupnost", t["sek_dostupnost"]),
               ("tehnologija", t["sek_tehnologija"]),
               ("kvaliteta", t["sek_kvaliteta"]),
               ("nove-domene", t["sek_nove"]),
               ("metodologija", t["sek_metodologija"])]
    navigacija = ('<nav class="javna-navigacija" aria-label="'
                  + e(t["sek_pregled"]) + '">'
                  + "".join(f'<a href="#{sid}">{e(naziv)}</a>'
                            for sid, naziv in sekcije) + "</nav>")
    pq = podaci.get("pq") or {}
    pq_html = ""
    if pq.get("mjereno"):
        ocjene_tekst = ", ".join(
            f'{e(postkvantna_procjena.OCJENE[k][lang])}: '
            f'<strong>{broj(v)}</strong>'
            for k, v in (pq.get("ocjene") or {}).items())
        slabe_tekst = "".join(
            f'<li>{e(postkvantna_procjena.NALAZI[s["kod"]][2 if lang == "hr" else 3][0].format(x=""))}: '
            f'<strong>{broj(s["n"])}</strong></li>'
            for s in (pq.get("slabe_tocke") or [])[:8])
        pq_html = (f'<section class="panel javni-panel"><h3>{e(t["pq"])}</h3>'
                   f'<p>{e(t["pq_mjereno"])}: <strong>{broj(pq["mjereno"])}</strong><br>'
                   f'{e(t["pq_podrzano"])}: <strong>{broj(pq["podrzano"])}</strong> '
                   f'({pct(pq["podrzano"], pq["mjereno"])} %)</p>'
                   + (f'<p>{e(t["pq_ocjene"])}: {ocjene_tekst}</p>'
                      if ocjene_tekst else "")
                   + (f'<p>{e(t["pq_slabe"])}:</p><ul>{slabe_tekst}</ul>'
                      if slabe_tekst else "")
                   + '</section>')
    posta = podaci.get("posta") or {}
    posta_html = ""
    if posta.get("mjereno"):
        posta_ocjene = ", ".join(
            f'{e(dns_posta_procjena.OCJENE[k][lang])}: '
            f'<strong>{broj(v)}</strong>'
            for k, v in (posta.get("ocjene") or {}).items())
        posta_slabe = "".join(
            f'<li>{e(dns_posta_procjena.naslov_kriterija(s["kod"], lang))}: '
            f'<strong>{broj(s["n"])}</strong></li>'
            for s in (posta.get("slabe_tocke") or [])[:8])
        posta_html = (f'<section class="panel javni-panel"><h3>{e(t["posta"])}</h3>'
                      f'<p>{e(t["posta_mjereno"])}: <strong>{broj(posta["mjereno"])}</strong></p>'
                      + (f'<p>{e(t["posta_ocjene"])}: {posta_ocjene}</p>'
                         if posta_ocjene else "")
                      + (f'<p>{e(t["posta_slabe"])}:</p><ul>{posta_slabe}</ul>'
                         if posta_slabe else "")
                      + '</section>')
    portovi = podaci.get("portovi") or {}
    portovi_html = ""
    if portovi.get("mjereno"):
        najcesci = "".join(
            f'<li>{e(k)}: <strong>{broj(v)}</strong></li>'
            for k, v in (portovi.get("najcesci") or {}).items())
        portovi_html = (
            f'<section class="panel javni-panel"><h3>{e(t["portovi"])}</h3>'
            f'<p>{e(t["portovi_mjereno"])}: '
            f'<strong>{broj(portovi["mjereno"])}</strong><br>'
            f'{e(t["portovi_filtered"])}: '
            f'<strong>{broj(portovi.get("filtered") or 0)}</strong> '
            f'({pct(portovi.get("filtered") or 0, portovi["mjereno"])} %)</p>'
            + (f'<p>{e(t["portovi_najcesci"])}:</p><ul>{najcesci}</ul>'
               if najcesci else "")
            + '</section>')
    preglednik = podaci.get("preglednik") or {}
    preglednik_html = ""
    if preglednik.get("provjereno"):
        nalazi = "".join(
            f'<li>{e(k)}: <strong>{broj(v)}</strong></li>'
            for k, v in (preglednik.get("nalazi") or {}).items())
        preglednik_html = (
            f'<section class="panel javni-panel">'
            f'<h3>{e(t["preglednik"])}</h3>'
            f'<p>{e(t["preglednik_provjereno"])}: '
            f'<strong>{broj(preglednik["provjereno"])}</strong></p>'
            + (f'<p>{e(t["preglednik_nalazi"])}:</p>'
               f'<ul>{nalazi}</ul>' if nalazi else "")
            + '</section>')
    ai = podaci.get("ai") or {}
    ai_html = ""
    if ai.get("mjereno"):
        ai_redovi = "".join(
            f'<li>{e(t[kljuc])}: <strong>{broj(ai.get(polje) or 0)}'
            f'</strong> ({pct(ai.get(polje) or 0, ai["mjereno"])} %)</li>'
            for kljuc, polje in (("ai_llms", "llms"),
                                 ("ai_ai_txt", "ai_txt"),
                                 ("ai_blokira", "blokira"),
                                 ("ai_bez_pravila", "bez_pravila"),
                                 ("ai_strukturirano", "strukturirano"),
                                 ("ai_og", "og_potpun")))
        ai_prosjeci = "".join(
            f'<li>{e(t[kljuc])}: <strong>{broj(ai[polje])}</strong></li>'
            for kljuc, polje in (("ai_omjer", "omjer"),
                                 ("ai_hr_udio", "hr_udio"))
            if ai.get(polje) is not None)
        ai_html = (
            f'<section class="panel javni-panel"><h3>{e(t["ai"])}</h3>'
            f'<p>{e(t["ai_mjereno"])}: '
            f'<strong>{broj(ai["mjereno"])}</strong></p>'
            f'<ul>{ai_redovi}{ai_prosjeci}</ul></section>')
    mrezna = podaci.get("mrezna") or {}
    mrezna_html = ""
    if mrezna.get("mjereno"):
        mjereno = mrezna["mjereno"]
        redovi = "<br>".join(
            f'{e(t[kljuc])}: <strong>{broj(mrezna.get(polje) or 0)}'
            f'</strong> ({pct(mrezna.get(polje) or 0, mjereno)} %)'
            for kljuc, polje in (
                ("mrezna_ipv6", "ipv6"),
                ("mrezna_ipv6_dostupno", "ipv6_dostupno"),
                ("mrezna_dnssec", "dnssec"),
                ("mrezna_spf", "spf"), ("mrezna_dmarc", "dmarc"),
                ("mrezna_http2", "http2"),
                ("mrezna_http3", "http3")))
        asn_lista = "".join(
            f'<li>{e(k)}: <strong>{broj(v)}</strong> '
            f'({pct(v, mjereno)} %)</li>'
            for k, v in (mrezna.get("asn") or {}).items())
        cloud_lista = "".join(
            f'<li>{e(k)}: <strong>{broj(v)}</strong> '
            f'({pct(v, mjereno)} %)</li>'
            for k, v in (mrezna.get("cloud") or {}).items())
        mrezna_html = (
            f'<section class="panel javni-panel">'
            f'<h3>{e(t["mrezna"])}</h3>'
            f'<p>{e(t["mrezna_mjereno"])}: '
            f'<strong>{broj(mjereno)}</strong><br>{redovi}</p>'
            + (f'<p>{e(t["mrezna_asn"])}:</p><ul>{asn_lista}</ul>'
               if asn_lista else "")
            + (f'<p>{e(t["mrezna_cloud"])}:</p>'
               f'<ul>{cloud_lista}</ul>' if cloud_lista else "")
            + '</section>')
    odrzivost = podaci.get("odrzivost") or {}
    odrzivost_html = ""
    if odrzivost.get("mjereno"):
        mjereno_o = odrzivost["mjereno"]
        ocjene_lista = "".join(
            f'<li>{e(ocjena)}: <strong>{broj(n)}</strong> '
            f'({pct(n, mjereno_o)} %)</li>'
            for ocjena in ("A+", "A", "B", "C", "D", "E", "F")
            for n in [(odrzivost.get("ocjene") or {}).get(ocjena, 0)]
            if n)
        prosjeci = "".join(
            f'<li>{e(t[kljuc])}: <strong>{broj(odrzivost[polje])}'
            f'</strong></li>'
            for kljuc, polje in (
                ("odrzivost_tezina", "tezina_mb"),
                ("odrzivost_co2", "co2"),
                ("odrzivost_moderne", "moderne"))
            if odrzivost.get(polje) is not None)
        udjeli = "".join(
            f'<li>{e(t[kljuc])}: '
            f'<strong>{broj(odrzivost.get(polje) or 0)}</strong> '
            f'({pct(odrzivost.get(polje) or 0, mjereno_o)} %)</li>'
            for kljuc, polje in (
                ("odrzivost_brotli", "brotli"),
                ("odrzivost_zeleni", "zeleni"),
                ("odrzivost_nepoznat", "nepoznat")))
        odrzivost_html = (
            f'<section class="panel javni-panel">'
            f'<h3>{e(t["odrzivost"])}</h3>'
            f'<p>{e(t["odrzivost_mjereno"])}: '
            f'<strong>{broj(mjereno_o)}</strong></p>'
            f'<ul>{prosjeci}{udjeli}</ul>'
            + (f'<p>{e(t["odrzivost_ocjene"])}:</p>'
               f'<ul>{ocjene_lista}</ul>' if ocjene_lista else "")
            + '</section>')
    w3c = podaci.get("w3c") or {}
    w3c_html = ""
    if w3c.get("provjereno"):
        w3c_html = (f'<section class="panel javni-panel"><h3>{e(t["w3c"])}</h3>'
                    f'<p>{e(t["w3c_provjereno"])}: <strong>{broj(w3c["provjereno"])}</strong><br>'
                    f'{e(t["w3c_html"])}: <strong>{broj(w3c["html_valjano"])}</strong> '
                    f'({pct(w3c["html_valjano"], w3c["provjereno"])} %)<br>'
                    f'{e(t["w3c_css"])}: <strong>{broj(w3c["css_valjano"])}</strong> '
                    f'({pct(w3c["css_valjano"], w3c["provjereno"])} %)</p></section>')
    trend_html = ""
    if len(podaci["trend_dostupnosti"]) > 1 or prom_redovi:
        trend_html = (f'<section class="panel javni-panel"><h3>{e(t["trend"])}</h3>'
                      f'{_svg_linija([x["dostupnost_pct"] for x in podaci["trend_dostupnosti"]], t["dostupnost"])}'
                      f'{tablica_trenda(trend_redovi, [t["dan"], t["domena"], "HTTP 200", t["dostupnost"]])}'
                      + (f'<h4>{e(t["promjene"])}</h4>'
                         f'{tablica_trenda(prom_redovi, [t["razdoblje"], t["nestala"], t["vratila"], t["promijenjena"], t["drift"]])}'
                         if prom_redovi else "")
                      + "</section>")
    lh_trend_html = ""
    if len(podaci["trend_lighthouse"]) > 1:
        lh_trend_html = (f'<h4>{e(t["lh_trend"])}</h4>'
                         f'{_svg_linija([x["performance"] for x in podaci["trend_lighthouse"]], "Performance")}'
                         f'{tablica_trenda(lh_trend_redovi, [t["dan"], t["auditirano"]] + [n for _, n in OCJENE_LH])}')
    # metodologija iz stvarnog pobiranja, ne fiksni stari tekst
    vrste = meta.get("vrste") or []
    vrste_tekst = (", ".join(t.get("vrsta_" + v, v) for v in vrste)
                   if vrste else "—")
    opsezi = meta.get("opsezi") or {}
    opseg_tekst = "; ".join(
        f'{t.get("vrsta_" + k, k)}: {t.get("opseg_" + v, v)}'
        for k, v in opsezi.items() if v and k in vrste)
    opseg_redovi = [
        (t["met_hostova"], broj(ukupno)),
        (t["met_stranica"], broj(podaci.get("stranice",
                                             podaci["snapshotova"])))]
    if meta.get("razine"):
        opseg_redovi.append((t["razine"], t["met_razine_vrijednost"].format(
            n=meta["razine"])))
    if meta.get("pocetak") or meta.get("kraj"):
        opseg_redovi.append((t["razdoblje_pobiranja"],
                             f'{meta.get("pocetak", "")} – {meta.get("kraj", "")}'))
    opseg_redovi.append((t["vrste_poslova"], vrste_tekst))
    if opseg_tekst:
        opseg_redovi.append((t["sek_kvaliteta"], opseg_tekst))
    opseg_html = "".join(
        f'<div class="srv-red"><span>{e(k)}</span><strong>{e(v)}</strong></div>'
        for k, v in opseg_redovi)
    koraci = "".join(
        f'<div class="javni-korak"><h4>{e(t[n])}</h4><p>{e(tekst)}</p></div>'
        for n, tekst in (
            ("met_korak1_n", t["met_korak1"]),
            ("met_korak2_n", t["met_korak2"]),
            ("met_korak3_n", t["met_korak3"].format(vrste=vrste_tekst)),
            ("met_korak4_n", t["met_korak4"])))
    ogranicenja = [t[f"met_ogr{i}"] for i in range(1, 6)]
    if prom_redovi:
        ogranicenja.append(t["met_drift"])
    ogranicenja_html = "".join(f"<li>{e(x)}</li>" for x in ogranicenja)
    sadrzaj = f"""<section class="javni-hero">
<p class="javni-eyebrow">{e(t['projekt'])}</p>
<h1>{e(t['naslov'])}</h1><p class="javni-podnaslov">{e(t['podnaslov'])}</p>
<div class="javne-oznake">{hero_meta_html}</div>
<div class="javna-traka">{odabir}
<a class="javni-json" href="/javno.json{("?pobiranje=" + str(odabrano)) if odabrano else ""}">{e(t['json'])}</a></div>
</section>
{navigacija}
{f'<p class="greska">{e(t["bez_podataka"])}</p>' if not ukupno else ''}
<div class="kartice javne-kartice">{kartice}</div>
{nalazi_html}
<h2 class="javni-sekcija" id="dostupnost">{e(t['sek_dostupnost'])}</h2>
<div class="detalji">{_javna_tablica(t['statusi'], podaci['statusi'], t, ukupno=ukupno)}
{_javna_tablica(t['kategorije'], podaci['kategorije'], t, ukupno=ukupno)}
{_javna_tablica(t['jezici'], podaci['jezici'], t)}</div>
{trend_html}
<h2 class="javni-sekcija" id="tehnologija">{e(t['sek_tehnologija'])}</h2>
<div class="detalji">{_javna_tablica(t['tehnologije'], podaci['tehnologije'], t, t['tehnologije_opis'], ukupno)}
{_javna_tablica(t['kategorije_tehnologija'], podaci.get('kategorije_tehnologija') or {}, t, ukupno=ukupno)}
{_javna_tablica(t['tls'], podaci['tls'], t, t['tls_opis'])}
{pq_html}
{posta_html}
{portovi_html}{preglednik_html}{ai_html}{mrezna_html}{odrzivost_html}</div>
<h2 class="javni-sekcija" id="kvaliteta">{e(t['sek_kvaliteta'])}</h2>
<section class="panel javni-panel"><h3>{e(t['lh'])}</h3>
<p>{e(t['lh_opis'])}</p>
<p>{e(t['auditirano'])}: <strong>{broj(lh['auditirano'])}</strong> ·
{e(t['robots'])}: <strong>{broj(lh['robots_zabrana'])}</strong> ·
{e(t['greska'])}: <strong>{broj(lh['greska'])}</strong> ·
{e(t['wcag_prosjek'])}: <strong>{broj(lh['wcag_prosjek'])}</strong> ·
{e(t['wcag_bez'])}: <strong>{broj(lh['wcag_bez_preksaja'])}</strong></p>
<div class="lh-ocjene">{lh_kartice}</div>
{lh_trend_html}</section>
<div class="detalji">{_javna_tablica(t['najcesci_wcag'], lh['najcesci_wcag'], t)}
{w3c_html}</div>
<h2 class="javni-sekcija" id="nove-domene">{e(t['sek_nove'])}</h2>
<section class="panel javni-panel"><h3>{e(t['nove'])}</h3>
<p>{e(t['nove_opis'])}</p>
<p>{e(t['nove_ukupno'])}: <strong>{broj(nove['ukupno'])}</strong> ·
{e(t['nove_izvan'])}: <strong>{broj(nove['izvan_uzorka'])}</strong></p>
{_svg_stupci({x['dan']: x['izvan_uzorka'] for x in nove['po_danu']}, t['nove_dan'])}
{tablica_trenda(nove_redovi, [t['dan'], t['nove_dan'], t['nove_izvan']])}</section>
<h2 class="javni-sekcija" id="metodologija">{e(t['metodologija'])}</h2>
<section class="panel javni-panel javna-metodologija">
<h3>{e(t['met_opseg'])}</h3>{opseg_html}
<h3>{e(t['met_kako'])}</h3><div class="javni-koraci">{koraci}</div>
<h3>{e(t['met_ogranicenja'])}</h3><ul>{ogranicenja_html}</ul>
</section>"""
    return f"""<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{branding.FAVICON_LINK}
<meta name="description" content="{e(t['podnaslov'])}">
<title>{e(t['naslov'])}</title>{CSS_LINK}</head><body>
<a class="preskoci" href="#sadrzaj">{e(t['preskoci'])}</a>
<header class="javni-vrh"><span class="logo">{branding.LOGO_HTML}</span>
<nav aria-label="Language / Jezik"><a href="/javno?lang={drugi}" hreflang="{drugi}">
{'English' if drugi == 'en' else 'Hrvatski'}</a></nav></header>
<main id="sadrzaj" class="sadrzaj javni-sadrzaj">{sadrzaj}</main>
<footer class="sadrzaj"><p class="meta">PRAPROD · 581-UNIOS-66</p>{branding.eu_footer(lang)}</footer></body></html>"""

def e(x):
    return html.escape(str(x or ""))

def upit(parametri):
    p = {k: v for k, v in parametri.items() if v}
    return ("?" + urllib.parse.urlencode(p)) if p else ""

def parsiraj_multipart(tijelo, content_type):
    """multipart/form-data -> ({polje: [vrijednosti]}, (naziv, tekst)|None).

    Datoteka (polje datoteka) vraća se zasebno kao tekst; ostala polja
    kao kod urlencoded obrasca."""
    from email.parser import BytesParser
    from email.policy import default as email_policy
    poruka = BytesParser(policy=email_policy).parsebytes(
        b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + tijelo)
    podaci, datoteka = {}, None
    for dio in poruka.iter_parts():
        ime = dio.get_param("name", header="content-disposition")
        if not ime:
            continue
        sadrzaj = dio.get_payload(decode=True) or b""
        naziv = dio.get_filename()
        if naziv:
            datoteka = (naziv, sadrzaj.decode("utf-8-sig", "replace"))
        else:
            podaci.setdefault(ime, []).append(
                sadrzaj.decode("utf-8", "replace"))
    return podaci, datoteka

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _posalji(self, tijelo, kod=200, zaglavlja=None, tip="text/html; charset=utf-8"):
        b = tijelo if isinstance(tijelo, bytes) else tijelo.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tip)
        for k, v in (zaglavlja or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _slug(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        if "strucnjak" not in c:
            return ""
        return slug_iz_kolacica(urllib.parse.unquote(c["strucnjak"].value))

    def _pobiranje_id(self):
        """Globalno odabrano pobiranje iz kolačića (ADR 0032)."""
        pobiranja = pobiranja_sva()
        c = SimpleCookie(self.headers.get("Cookie", ""))
        try:
            odabrano = int(c["pobiranje"].value) if "pobiranje" in c else None
        except ValueError:
            odabrano = None
        if odabrano not in {p["id"] for p in pobiranja}:
            odabrano = zadano_pobiranje(pobiranja)
        self._pobiranja = pobiranja
        return odabrano

    def _jezik(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        vrijednost = c["jezik"].value if "jezik" in c else ""
        return i18n.jezik_iz_kolacica(urllib.parse.unquote(vrijednost))

    def _okvir(self, slug, naslov, sadrzaj, aktivno, sve, odg):
        lang = self._jezik()
        st = statistika(sve, odg)
        stavke = [("/", i18n.t("nav_nadzorna", lang), ""),
                  ("/podaci", i18n.t("nav_podaci", lang), ""),
                  ("/tvrdnje", i18n.t("nav_tvrdnje", lang), st["neobradeno"]),
                  ("/pobiranje", i18n.t("nav_pobiranje", lang), ""), ("/promjene", i18n.t("nav_promjene", lang), ""),
                  ("/nove-domene", i18n.t("nav_nove_domene", lang), ""),
                  ("/statistika", i18n.t("nav_statistika", lang), ""),
                  ("/w3c", i18n.t("nav_w3c", lang), ""),
                  ("/postkvantna", i18n.t("nav_postkvantna", lang), ""),
                  ("/praprod-domena",
                   i18n.t("nav_praprod_domena", lang), ""),
                  ("/graf-poveznica",
                   i18n.t("nav_graf_poveznica", lang), ""),
                  ("/izvoz", i18n.t("nav_izvoz", lang), "")]
        if uloge.smije(slug, "rag") and not je_admin(slug):
            stavke += [("/rag", i18n.t("nav_rag", lang), "")]
        if je_admin(slug):
            stavke += [(u, i18n.t(k, lang), "") for u, k in (
                ("/domene", "nav_domene"),
                ("/red", "nav_red"), ("/stranice", "nav_stranice"),
                ("/dokumenti", "nav_dokumenti"), ("/rag", "nav_rag"),
                ("/posluzitelj", "nav_posluzitelj"),
                ("/sifrarnici", "nav_sifrarnici"),
                ("/operateri", "nav_operateri"))]
        pid = getattr(self, "_pid", None)
        opcije_pob = "".join(
            f'<option value="{p["id"]}"{" selected" if p["id"] == pid else ""}>'
            f'{e(p["name"])} ({e(p["status"])})</option>'
            for p in getattr(self, "_pobiranja", []))
        odabir_pob = (f'<form method="get" action="/odabir-pobiranja">'
                      f'<label>{i18n.t("pobiranje_odabir", lang)} '
                      f'<select name="id" onchange="this.form.submit()">'
                      f'{opcije_pob}</select></label></form>'
                      if opcije_pob else "")
        nav = "".join(
            f'<a href="{u}" class="{"aktivno" if aktivno == u else ""}">{n}'
            f'{f"<span class=broj>{b}</span>" if b != "" else ""}</a>' for u, n, b in stavke)
        return f"""<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{branding.FAVICON_LINK}
<title>{e(naslov)} — PRAPROD</title>{CSS_LINK}</head><body>
<div class="okvir"><aside><div class="logo">{branding.LOGO_HTML}</div>
<nav aria-label="{i18n.t("glavni_izbornik", lang)}">{nav}</nav>
<div class="dno">{i18n.t("projekt", lang)}</div></aside>
<main><header>{odabir_pob}
<span class="korisnik">{e(ime_strucnjaka(slug))} · {e(STRUCNJACI.get(slug, ("", "", False))[1])}{" · " + e(uloge.ZADANE_ULOGE.get(uloge.uloga_operatera(slug), ("", "", ()))[0 if lang == "hr" else 1]) if uloge.uloga_operatera(slug) else ""}</span>{i18n.prekidac(lang)}<a class="odjava" href="/odjava">{i18n.t("odjava", lang)}</a></header>
<div class="sadrzaj">{sadrzaj}</div><footer class="sadrzaj">{branding.eu_footer(lang)}</footer></main></div></body></html>"""

    def _prijava_stranica(self, greska=""):
        lang = self._jezik()
        return f"""<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{branding.FAVICON_LINK}
<title>{i18n.t('prijava_naslov', lang)}</title>{CSS_LINK}</head><body>
<div class="prijava"><div class="logo">{branding.LOGO_HTML}</div>
<p>{i18n.t('prijava_opis', lang)}</p>{i18n.prekidac(lang)}
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<form method="post" action="/prijava/ldap">
<label>{i18n.t('korisnicko_ime', lang)}<input name="korisnicko_ime"
 type="text" required autocomplete="username" autofocus></label>
<label>{i18n.t('lozinka', lang)}<span class="lozinka-omot"><input name="lozinka"
 id="lozinka" type="password" required autocomplete="current-password"><button
 type="button" class="oko-lozinka" id="oko-lozinka"
 aria-label="{i18n.t('prikazi_lozinku', lang)}"
 title="{i18n.t('prikazi_lozinku', lang)}" aria-pressed="false"><svg
 viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
 stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path
 d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12"
 cy="12" r="3"/></svg></button></span></label>
<button>{i18n.t('prijava_ldap', lang)}</button></form>
<script>(function(){{var p=document.getElementById('lozinka'),
b=document.getElementById('oko-lozinka');if(!p||!b)return;
b.addEventListener('click',function(){{var v=p.type==='password';
p.type=v?'text':'password';b.setAttribute('aria-pressed',v?'true':'false');
var o=v?{i18n.t('sakrij_lozinku', lang)!r}:{i18n.t('prikazi_lozinku', lang)!r};
b.setAttribute('aria-label',o);b.title=o;p.focus();}});}})();</script>
<p class="meta">{i18n.t('ldap_pomoc', lang)}</p>
<p class="meta" style="text-align:center">{i18n.t("ili_kodom", lang)}</p>
<form method="post" action="/prijava">
<label>{i18n.t('vas_kod', lang)}<input name="kod" type="password" required
 autocomplete="current-password"></label>
<button>{i18n.t('prijava_gumb', lang)}</button></form>
<p style="text-align:center"><a href="/javno">{i18n.t("javni_pregled", lang)}</a></p>
<p class="meta">{i18n.t('kod_pomoc', lang)}</p>{branding.eu_footer(lang)}</div></body></html>"""

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        par = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        slug = self._slug()
        if url.path.startswith("/jezik/"):
            novi = i18n.jezik_iz_kolacica(url.path.rsplit("/", 1)[1])
            cilj = self.headers.get("Referer") or "/"
            self._posalji("", 303, {
                "Location": cilj,
                "Set-Cookie": f"jezik={novi}; Path=/; Max-Age=31536000; SameSite=Lax"})
            return
        if url.path == "/static/praprod.css":
            self.send_response(200)
            self.send_header("Content-Type", "text/css; charset=utf-8")
            self.send_header("Content-Length", str(len(CSS_SADRZAJ)))
            self.send_header("Cache-Control",
                             "public, max-age=31536000, immutable")
            self.end_headers()
            self.wfile.write(CSS_SADRZAJ)
            return
        if url.path.startswith("/static/leaflet-1.9.4/") or \
                url.path.startswith("/static/cosmograph-2.6.1/") or \
                url.path == "/static/karta-posluzitelja.js" or \
                url.path == "/static/cosmograph-analize.js":
            # Leaflet lokalni asseti (ADR 0062): verzija u putanji,
            # cache dug; samo datoteke ispod tvrdnje/static.
            static_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "static")
            put = os.path.normpath(os.path.join(
                static_dir, url.path[len("/static/"):]))
            tipovi = {".js": "text/javascript; charset=utf-8",
                      ".css": "text/css; charset=utf-8",
                      ".png": "image/png"}
            tip = tipovi.get(os.path.splitext(put)[1])
            if tip and put.startswith(static_dir + os.sep) and \
                    os.path.isfile(put):
                with open(put, "rb") as f:
                    tijelo = f.read()
                self.send_response(200)
                self.send_header("Content-Type", tip)
                self.send_header("Content-Length", str(len(tijelo)))
                self.send_header(
                    "Cache-Control",
                    "public, max-age=31536000, immutable"
                    if ("leaflet-1.9.4" in url.path
                        or "cosmograph-2.6.1" in url.path)
                    else "public, max-age=86400")
                self.end_headers()
                self.wfile.write(tijelo)
                return
            self._posalji("Nema", 404)
            return
        if url.path in ("/static/praprod_logo.png", "/favicon.png",
                        "/favicon.ico", "/static/eu-financira-hr.png",
                        "/static/eu-funded-en.png"):
            tijelo = (branding.LOGO_PNG
                      if url.path == "/static/praprod_logo.png"
                      else branding.EU_LOGO_PNG["hr"]
                      if url.path == "/static/eu-financira-hr.png"
                      else branding.EU_LOGO_PNG["en"]
                      if url.path == "/static/eu-funded-en.png"
                      else branding.FAVICON_PNG)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(tijelo)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(tijelo)
            return
        if url.path == "/saml/metadata":
            self._posalji(saml_prijava.metadata_xml(),
                          tip="application/samlmetadata+xml; charset=utf-8")
            return
        if url.path == "/prijava/aai":
            cilj = saml_prijava.url_prijave(self.headers.get("Host", ""))
            if cilj:
                self._posalji("", 303, {"Location": cilj})
            else:
                self._posalji(self._prijava_stranica(
                    "AAI@EduHr prijava još nije aktivna (SP čeka registraciju "
                    "kod Srca). Prijavite se kodom."), 503)
            return
        if url.path == "/odjava":
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": "strucnjak=; Path=/; Max-Age=0; HttpOnly"})
            return
        if url.path in ("/javno", "/javno.json"):
            pobiranja = [p for p in pobiranja_sva()
                         if p["status"] == "done"]
            try:
                pid = int(par.get("pobiranje", ""))
            except ValueError:
                pid = None
            if pid not in {p["id"] for p in pobiranja}:
                pid = javno_zadano_pobiranje(pobiranja)
            podaci = (javni_podaci_iz_pobiranja(pid) if pid else None) \
                or javni_podaci([], [], [])
            odabrano = next((p for p in pobiranja if p["id"] == pid), None)
            podaci["pobiranje"] = ({"id": odabrano["id"],
                                    "naziv": odabrano["name"]}
                                   if odabrano else None)
            zag = {"Cache-Control": "public, max-age=300",
                   "X-Content-Type-Options": "nosniff"}
            if url.path == "/javno.json":
                self._posalji(json.dumps(podaci, ensure_ascii=False),
                              tip="application/json; charset=utf-8",
                              zaglavlja=zag)
            else:
                self._posalji(javna_stranica(podaci, par.get("lang", "hr"),
                                         pobiranja, pid),
                              zaglavlja=zag)
            return
        if not slug:
            self._posalji(self._prijava_stranica())
            return
        if url.path == "/odabir-pobiranja":
            pobiranja = pobiranja_sva()
            try:
                pid = int(par.get("id", ""))
            except ValueError:
                pid = None
            if pid not in {p["id"] for p in pobiranja}:
                pid = zadano_pobiranje(pobiranja)
            cilj = self.headers.get("Referer") or "/"
            self._posalji("", 303, {
                "Location": cilj,
                "Set-Cookie": f"pobiranje={pid}; Path=/; Max-Age=31536000; "
                              "SameSite=Lax"})
            return
        self._pid = self._pobiranje_id()
        sve = moje_tvrdnje(tvrdnje(self._pid), slug)
        odg = odgovori_za_prikaz(slug, sve)
        if url.path == "/":
            self._nadzorna(slug, sve, odg, par)
        elif url.path == "/podaci" or url.path.startswith("/podaci/"):
            self._podaci(slug, sve, odg, par, url.path)
        elif url.path == "/tvrdnje":
            self._popis(slug, sve, odg, par)
        elif url.path.startswith("/tvrdnja/"):
            self._tvrdnja(slug, sve, odg, par, url.path.rsplit("/", 1)[1])
        elif url.path == "/pobiranje":
            self._pobiranje(slug, sve, odg, par)
        elif url.path == "/pobiranje/statistika":
            self._pobiranje_statistika(slug, sve, odg)
        elif url.path in ("/pobiranje/izvoz.csv", "/pobiranje/izvoz.json"):
            self._pobiranje_izvoz(par, url.path.endswith(".csv"))
        elif url.path.startswith("/pobiranje/"):
            self._pobiranje_detalj(slug, sve, odg, par,
                                  urllib.parse.unquote(url.path[len("/pobiranje/"):]))
        elif url.path == "/promjene":
            self._promjene(slug, sve, odg, par)
        elif url.path.startswith("/promjene/"):
            self._promjena_detalj(slug, sve, odg, par,
                                  urllib.parse.unquote(url.path[len("/promjene/"):]))
        elif url.path.startswith("/snimka-stranice/"):
            self._snimka_datoteka(url.path.rsplit("/", 1)[1],
                                  po_stranici=True)
        elif url.path.startswith("/snimka/"):
            self._snimka_datoteka(url.path.rsplit("/", 1)[1])
        elif url.path == "/nove-domene":
            self._nove_domene(slug, sve, odg, par)
        elif url.path in ("/nove-domene/izvoz.csv", "/nove-domene/izvoz.json"):
            self._nove_domene_izvoz(par, url.path.endswith(".csv"))
        elif url.path in upravljanje_ui.EKRANI:
            lang = self._jezik()
            if not (je_admin(slug) or (url.path == "/rag"
                                       and uloge.smije(slug, "rag"))):
                self._posalji(self._okvir(
                    slug, i18n.t("upravljanje", lang),
                    f"<h1>{i18n.t('upravljanje', lang)}</h1>"
                    f"<p>{i18n.t('samo_admin', lang)}</p>",
                    url.path, sve, odg))
            else:
                try:
                    sadrzaj = upravljanje_ui.EKRANI[url.path](par, lang, self._pid)
                except Exception as ex:
                    sadrzaj = f'<p class="greska">{e(ex)}</p>'
                self._posalji(self._okvir(slug, i18n.t("upravljanje", lang),
                                          sadrzaj, url.path, sve, odg))
        elif url.path == "/statistika":
            self._statistika(slug, sve, odg)
        elif url.path == "/w3c":
            self._w3c_stranica(slug, sve, odg, par)
        elif url.path == "/postkvantna":
            self._postkvantna_stranica(slug, sve, odg, par)
        elif url.path == "/praprod-domena":
            lang = self._jezik()
            try:
                sadrzaj = upravljanje_ui.ekran_praprod_domena(
                    par, lang, self._pid, voditelj=je_admin(slug))
            except Exception as ex:
                sadrzaj = f'<p class="greska">{e(ex)}</p>'
            self._posalji(self._okvir(
                slug, i18n.t("nav_praprod_domena", lang), sadrzaj,
                "/praprod-domena", sve, odg))
        elif url.path in ("/graf-poveznica/cosmograph",
                          "/graf-poveznica/cosmograph.json"):
            # Cosmograph (ADR 0119): puna sirina bez izbornika,
            # samo prijavljeni; podaci odabranog pobiranja.
            lang = self._jezik()
            vrsta = par.get("vrsta", "domene")
            try:
                if url.path.endswith(".json"):
                    podaci = upravljanje_ui.podaci_cosmograph(
                        lang, self._pid, vrsta)
                    self._posalji(
                        json.dumps(podaci, ensure_ascii=False),
                        tip="application/json; charset=utf-8")
                else:
                    self._posalji(upravljanje_ui.ekran_cosmograph(
                        lang, self._pid, vrsta))
            except Exception as ex:
                self._posalji(f'<p class="greska">{e(ex)}</p>', 500)
        elif url.path == "/graf-poveznica":
            lang = self._jezik()
            try:
                sadrzaj = upravljanje_ui.ekran_graf_poveznica(
                    par, lang, self._pid)
            except Exception as ex:
                sadrzaj = f'<p class="greska">{e(ex)}</p>'
            self._posalji(self._okvir(
                slug, i18n.t("nav_graf_poveznica", lang), sadrzaj,
                "/graf-poveznica", sve, odg))
        elif url.path == "/izvoz":
            # stručnjak izvozi samo svoje odgovore, admin sve
            c = baza()
            if je_admin(slug):
                redovi = [r for r in c.execute(
                    "SELECT tvrdnja_id,strucnjak,odluka,ispravak,ts FROM odgovori "
                    "ORDER BY ts").fetchall()
                    if r[0] in {t["id"] for t in sve}]
            else:
                redovi = c.execute(
                    "SELECT tvrdnja_id,strucnjak,odluka,ispravak,ts FROM odgovori "
                    "WHERE strucnjak=? ORDER BY ts", (slug,)).fetchall()
            lang = self._jezik()
            meta = json.dumps({"_meta": {
                "projekt": "PRAPROD 581-UNIOS-66", "jezik": lang,
                "financiranje": branding.EU_TEKST[lang]}}, ensure_ascii=False)
            tijelo = meta + "\n" + "\n".join(json.dumps(
                {"tvrdnja_id": r[0], "strucnjak": r[1],
                 "strucnjak_ime": ime_strucnjaka(r[1]), "odluka": r[2],
                 "ispravak": r[3], "ts": r[4]}, ensure_ascii=False) for r in redovi)
            self._posalji(tijelo, tip="application/x-ndjson; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-odgovori.jsonl"})
        else:
            self._posalji("Nema", 404)


    def _podaci(self, slug, sve, odg, par, putanja):
        """Podaci u bazi: top-down pobiranja -> domene -> stranica."""
        lang = self._jezik()
        dijelovi = [d for d in putanja.split("/") if d]
        if dijelovi in (["podaci", "predlozak.csv"],
                        ["podaci", "predlozak.json"]):
            from api import upravljanje as upravljanje_api
            je_csv = dijelovi[1].endswith(".csv")
            self._posalji(
                upravljanje_api.PREDLOZAK_CSV if je_csv
                else upravljanje_api.PREDLOZAK_JSON,
                tip=("text/csv; charset=utf-8" if je_csv
                     else "application/json; charset=utf-8"),
                zaglavlja={"Content-Disposition":
                           f"attachment; filename={dijelovi[1]}"})
            return
        try:
            if dijelovi == ["podaci"]:
                sadrzaj = podaci_ui.ekran_pobiranja(par, lang)
            elif dijelovi == ["podaci", "novo"]:
                sadrzaj = podaci_ui.ekran_novo_pobiranje(lang)
            elif len(dijelovi) == 3 and dijelovi[1] == "brisanje":
                sadrzaj = upravljanje_ui.ekran_brisanje(
                    lang, int(dijelovi[2]))
            elif len(dijelovi) == 3 and dijelovi[1] == "pobiranje":
                sadrzaj = podaci_ui.ekran_domene(par, lang, int(dijelovi[2]))
            elif (len(dijelovi) == 4 and dijelovi[1] == "pobiranje"
                    and dijelovi[3] == "karta"):
                sadrzaj = podaci_ui.ekran_karta(lang, int(dijelovi[2]))
            elif (len(dijelovi) == 4 and dijelovi[1] == "pobiranje"
                    and dijelovi[3] == "uredi"):
                sadrzaj = podaci_ui.ekran_uredi_pobiranje(
                    lang, int(dijelovi[2]), par)
            elif len(dijelovi) == 3 and dijelovi[1] == "domena":
                sadrzaj = podaci_ui.ekran_domena(par, lang, int(dijelovi[2]))
            elif len(dijelovi) == 3 and dijelovi[1] == "stranica":
                sadrzaj = podaci_ui.ekran_stranica(par, lang, int(dijelovi[2]))
            else:
                self._posalji("Nema", 404)
                return
        except ValueError:
            self._posalji("Nema", 404)
            return
        except Exception as ex:
            sadrzaj = f'<p class="greska">{e(ex)}</p>'
        self._posalji(self._okvir(slug, i18n.t("nav_podaci", lang),
                                  sadrzaj, "/podaci", sve, odg))

    def _w3c_stranica(self, slug, sve, odg, par):
        """W3C valjanost (ADR 0095): gore agregati odabranog
        pobiranja, dolje top-down popis domena/poddomena od najmanje
        ukupnih grešaka prema najviše. Klik na domenu (hide/show
        panel) otvara njezine greške grupirane po vrsti iz
        šifrarnika, s brojem, opisom kada se greška događa i
        najčešćim rješenjem hr/en (edukativna komponenta)."""
        lang = self._jezik()
        vrsta = par.get("vrsta", "") if par.get("vrsta") in ("html", "css") else ""
        tip = par.get("tip", "") if par.get("tip") in ("error", "warning", "info") else ""
        q = par.get("q", "")
        try:
            stranica = max(1, int(par.get("page", 1) or 1))
        except ValueError:
            stranica = 1
        po_stranici = 10
        agregati, domene, vrste_po_domeni = {}, [], {}
        ukupno_domena, greska = 0, ""
        try:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
                agregati = conn.execute(
                    "SELECT count(*) AS stranice, "
                    "count(*) FILTER (WHERE html_valid) AS html_valjane, "
                    "count(*) FILTER (WHERE css_valid) AS css_valjane, "
                    "coalesce(sum(html_errors),0) AS html_greske, "
                    "coalesce(sum(css_errors),0) AS css_greske, "
                    "coalesce(sum(html_warnings+css_warnings),0) AS upozorenja "
                    "FROM page_w3c_result r JOIN page p ON p.id=r.page_id "
                    "JOIN crawling_domain cd ON cd.id=p.crawling_domain_id "
                    "WHERE (%s::int IS NULL OR cd.crawling_id=%s)",
                    (self._pid, self._pid)).fetchone()
                # Domene/poddomene s W3C provjerom, od najmanje
                # ukupnih grešaka (error) prema najviše; filtri
                # vrsta/tip sužavaju brojanje, q traži host.
                uvjeti_e, par_e = ["TRUE"], []
                if vrsta:
                    uvjeti_e.append("e.kind=%s"); par_e.append(vrsta)
                if tip:
                    uvjeti_e.append("e.type=%s"); par_e.append(tip)
                uvjet_e = " AND ".join(uvjeti_e)
                host_sql = ("COALESCE(NULLIF(cd.normalized_host,''), "
                            "CASE WHEN cd.is_subdomain THEN "
                            "regexp_replace(split_part(split_part("
                            "cd.realurl,'://',2),'/',1),'^www\\.','') "
                            "ELSE d.domainname END)")
                osnovni = (
                    "FROM crawling_domain cd "
                    "JOIN domain_history dh ON dh.id=cd.domain_history_id "
                    "JOIN domains d ON d.id=dh.domain_id "
                    "JOIN page p ON p.crawling_domain_id=cd.id "
                    "JOIN page_w3c_result r ON r.page_id=p.id "
                    "LEFT JOIN page_w3c_error e ON e.page_id=p.id AND "
                    + uvjet_e + " "
                    "WHERE (%s::int IS NULL OR cd.crawling_id=%s) "
                    "AND cd.alias_of_id IS NULL")
                par_osnovni = par_e + [self._pid, self._pid]
                if q:
                    osnovni += f" AND {host_sql} ILIKE %s"
                    par_osnovni.append(f"%{q}%")
                ukupno_domena = conn.execute(
                    "SELECT count(*) AS n FROM (SELECT cd.id "
                    + osnovni + " GROUP BY cd.id) t",
                    par_osnovni).fetchone()["n"]
                domene = conn.execute(
                    f"SELECT cd.id, {host_sql} AS host, "
                    "count(DISTINCT r.page_id) AS stranice, "
                    "count(e.id) FILTER (WHERE e.type='error') AS greske, "
                    "count(e.id) FILTER (WHERE e.kind='html' "
                    "AND e.type='error') AS html_greske, "
                    "count(e.id) FILTER (WHERE e.kind='css' "
                    "AND e.type='error') AS css_greske, "
                    "count(e.id) FILTER (WHERE e.type='warning') "
                    "AS upozorenja, "
                    "count(e.id) FILTER (WHERE e.type='info') AS info "
                    + osnovni +
                    f" GROUP BY cd.id, {host_sql} "
                    "ORDER BY greske ASC, upozorenja ASC, host ASC "
                    "LIMIT %s OFFSET %s",
                    par_osnovni + [po_stranici,
                                   (stranica - 1) * po_stranici]).fetchall()
                if domene:
                    # Greške po vrsti samo za prikazane domene.
                    uvjeti_v = ["p.crawling_domain_id = ANY(%s)"]
                    par_v = [[d["id"] for d in domene]]
                    if vrsta:
                        uvjeti_v.append("e.kind=%s"); par_v.append(vrsta)
                    if tip:
                        uvjeti_v.append("e.type=%s"); par_v.append(tip)
                    for red in conn.execute(
                            "SELECT p.crawling_domain_id AS domena_id, "
                            "e.kind, e.type, count(*) AS broj, "
                            "t.name_hr, t.name_en, t.message_template, "
                            "t.description_hr, t.description_en, "
                            "t.solution_hr, t.solution_en "
                            "FROM page_w3c_error e "
                            "JOIN page p ON p.id=e.page_id "
                            "LEFT JOIN w3c_error_type t "
                            "ON t.id=e.error_type_id WHERE "
                            + " AND ".join(uvjeti_v) +
                            " GROUP BY p.crawling_domain_id, e.kind, "
                            "e.type, t.name_hr, t.name_en, "
                            "t.message_template, t.description_hr, "
                            "t.description_en, t.solution_hr, "
                            "t.solution_en "
                            "ORDER BY broj DESC", par_v).fetchall():
                        vrste_po_domeni.setdefault(
                            red["domena_id"], []).append(red)
        except Exception as ex:
            greska = str(ex)
        def opcije(vrijednosti, odabrano):
            return "".join(
                f'<option value="{v}"{" selected" if v == odabrano else ""}>'
                f'{v or i18n.t("sve", lang)}</option>' for v in vrijednosti)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="veliki">{e(str(v))}</div>'
            f'<div class="naziv">{e(n)}</div></div>'
            for n, v in [
                (i18n.t("nav_stranice", lang), agregati.get("stranice", 0)),
                ("HTML " + i18n.t("w3c_valjane", lang), agregati.get("html_valjane", 0)),
                ("CSS " + i18n.t("w3c_valjane", lang), agregati.get("css_valjane", 0)),
                ("HTML " + i18n.t("w3c_greske", lang), agregati.get("html_greske", 0)),
                ("CSS " + i18n.t("w3c_greske", lang), agregati.get("css_greske", 0)),
                (i18n.t("w3c_upozorenja", lang), agregati.get("upozorenja", 0))])
        def vrsta_red(r):
            naziv = (r["name_hr"] if lang == "hr" else r["name_en"]) \
                or r["name_hr"] or r["message_template"] or ""
            opis = (r["description_hr"] if lang == "hr"
                    else r["description_en"]) or ""
            rjesenje = (r["solution_hr"] if lang == "hr"
                        else r["solution_en"]) or ""
            predlozak = r["message_template"] or ""
            return (f"<tr><td>{e(naziv)}<br><span class=meta>"
                    f"{e(r['kind'])} · {e(r['type'])}"
                    f"{' · ' + e(predlozak) if predlozak else ''}</span></td>"
                    f'<td class="broj">{r["broj"]}</td>'
                    f"<td>{e(opis)}</td><td>{e(rjesenje)}</td></tr>")
        paneli = []
        for d in domene:
            vrste = vrste_po_domeni.get(d["id"], [])
            if vrste:
                tijelo = ('<div class="tab-omot"><table><thead><tr>'
                          f"<th>{i18n.t('w3c_vrsta_greske', lang)}</th>"
                          f"<th>{i18n.t('w3c_broj', lang)}</th>"
                          f"<th>{i18n.t('w3c_kada_se_dogadja', lang)}</th>"
                          f"<th>{i18n.t('w3c_rjesenje', lang)}</th>"
                          "</tr></thead><tbody>"
                          + "".join(vrsta_red(r) for r in vrste)
                          + "</tbody></table></div>")
            else:
                tijelo = f"<p>{i18n.t('w3c_bez_gresaka', lang)}</p>"
            sazetak = (
                f"{i18n.t('w3c_ukupno_gresaka', lang)}: {d['greske']} · "
                f"HTML {d['html_greske']} · CSS {d['css_greske']} · "
                f"{i18n.t('w3c_upozorenja', lang)}: {d['upozorenja']} · "
                f"{i18n.t('w3c_provjerenih_stranica', lang)}: "
                f"{d['stranice']}")
            paneli.append(
                f'<details class="panel w3c-domena"><summary>'
                f"<strong>{e(d['host'])}</strong> "
                f'<span class="meta">{e(sazetak)}</span></summary>'
                f"{tijelo}</details>")
        if not paneli and not greska:
            paneli.append(f"<p>{i18n.t('w3c_nema_domene', lang)}</p>")
        stranica_od = (f"{i18n.t('stranica_od', lang)} {stranica} · "
                       f"{i18n.t('ukupno_redova', lang)} {ukupno_domena}")
        veze = []
        def veza(n, oznaka):
            pp = {"vrsta": vrsta, "tip": tip, "q": q, "page": n}
            return (f'<a href="/w3c?{urllib.parse.urlencode(pp)}">'
                    f"{oznaka}</a>")
        if stranica > 1:
            veze.append(veza(stranica - 1, i18n.t("prethodna", lang)))
        veze.append(stranica_od)
        if stranica * po_stranici < ukupno_domena:
            veze.append(veza(stranica + 1, i18n.t("sljedeca", lang)))
        stranicenje = '<p class="stranicenje">' + " · ".join(veze) + "</p>"
        sadrzaj = f"""<h1>{i18n.t('w3c_naslov', lang)}</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>
<h2>{i18n.t('w3c_domene_najmanje', lang)}</h2>
<p>{i18n.t('w3c_domene_opis', lang)}</p>
<form class="filtri" method="get" action="/w3c">
<label>{i18n.t('vrsta', lang)} <select name="vrsta">{opcije(['', 'html', 'css'], vrsta)}</select></label>
<label>{i18n.t('tip', lang)} <select name="tip">{opcije(['', 'error', 'warning', 'info'], tip)}</select></label>
<input type="search" name="q" value="{e(q)}" placeholder="{i18n.t('domena', lang)}">
<button type="submit">{i18n.t('trazi', lang)}</button></form>
{''.join(paneli)}
{stranicenje}"""
        self._posalji(self._okvir(slug, i18n.t("nav_w3c", lang), sadrzaj,
                                  "/w3c", sve, odg))


    def _postkvantna_stranica(self, slug, sve, odg, par):
        """Postkvantna spremnost: agregati + mjerenja po domeni/valu."""
        lang = self._jezik()
        q = par.get("q", "")
        agregati, redovi, greska = {}, [], ""
        try:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
                agregati = conn.execute(
                    "SELECT count(DISTINCT q.crawling_domain_id) AS domene, "
                    "count(DISTINCT q.crawling_domain_id) FILTER "
                    "(WHERE pq_supported) AS spremne, count(*) AS mjerenja "
                    "FROM domain_pq_tls q JOIN crawling_domain cd "
                    "ON cd.id=q.crawling_domain_id "
                    "WHERE (%s::int IS NULL OR cd.crawling_id=%s)",
                    (self._pid, self._pid)).fetchone()
                redovi = conn.execute(
                    "SELECT d.domainname, q.hostname, q.measured_at, "
                    "q.tls_version, q.cipher, q.pq_supported, q.pq_groups, "
                    "q.cert_issuer, q.cert_not_after, "
                    "q.cert_signature_algorithm, q.cert_public_key_algorithm, "
                    "q.cert_key_size, q.cert_san, q.error FROM domain_pq_tls q "
                    "JOIN crawling_domain cd ON cd.id=q.crawling_domain_id "
                    "JOIN domain_history dh ON dh.id=cd.domain_history_id "
                    "JOIN domains d ON d.id=dh.domain_id "
                    "WHERE (%s='' OR d.domainname ILIKE %s) "
                    "AND (%s::int IS NULL OR cd.crawling_id=%s) "
                    "ORDER BY q.measured_at DESC LIMIT 200",
                    (q, f"%{q}%", self._pid, self._pid)).fetchall()
        except Exception as ex:
            greska = str(ex)
        pq_agregat = postkvantna_procjena.agregat(redovi, lang)
        slabe_html = ""
        if pq_agregat["slabe_tocke"]:
            po_kriteriju = postkvantna_procjena.domene_po_kriteriju(
                redovi, lang)

            def podpanel(naslov, domene):
                popis = "".join(f"<li>{e(d)}</li>" for d in domene)
                return (f'<details class="pq-podpanel"><summary>'
                        f'{e(naslov)}: <strong>{len(domene)}</strong>'
                        f'</summary><p class="meta">'
                        f'{e(i18n.t("pq_domene_kriterij", lang))}:</p>'
                        f'<ul>{popis}</ul></details>')

            ocjene_podpaneli = "".join(
                podpanel(postkvantna_procjena.OCJENE[k][lang],
                         po_kriteriju["ocjene"].get(k, []))
                for k in pq_agregat["ocjene"])
            stavke = "".join(
                podpanel(postkvantna_procjena.naslov_kriterija(
                    x["kod"], lang),
                    po_kriteriju["slabe_tocke"].get(x["kod"], []))
                for x in pq_agregat["slabe_tocke"][:10])
            slabe_html = (f'<section class="panel"><h3>'
                          f'{e(i18n.t("pq_slabe_tocke", lang))}</h3>'
                          f'<p>{e(i18n.t("pq_ocjene", lang))}:</p>'
                          f'{ocjene_podpaneli}{stavke}</section>')
        kartice = "".join(
            f'<div class="kartica-stat"><div class="veliki">{e(str(v))}</div>'
            f'<div class="naziv">{e(n)}</div></div>'
            for n, v in [(i18n.t("nav_domene", lang), agregati.get("domene", 0)),
                         (i18n.t("pq_spremne", lang), agregati.get("spremne", 0)),
                         ("mjerenja / measurements", agregati.get("mjerenja", 0))])
        tablica = "".join(
            f"<tr><td>{e(r['domainname'])}<br><span class=meta>{e(r['hostname'])}</span></td>"
            f"<td>{e(r['tls_version'] or '')}<br><span class=meta>{e(r['cipher'] or '')}</span></td>"
            f"<td>{e(postkvantna_procjena.procjeni(r, lang)['ocjena_tekst'])}<br>"
            f"{i18n.t('pq_podrzano', lang) if r['pq_supported'] else i18n.t('pq_nije', lang)}"
            f"<br><span class=meta>{e(', '.join(r['pq_groups'] or []))}</span></td>"
            f"<td>{e(r['cert_public_key_algorithm'] or '')} {e(str(r['cert_key_size'] or ''))}"
            f"<br><span class=meta>{e(r['cert_signature_algorithm'] or '')} · "
            f"{e(str(r['cert_not_after'] or '')[:10])}</span></td>"
            f"<td>{e(str(r['measured_at'])[:16])}</td></tr>" for r in redovi)
        sadrzaj = f"""<h1>{i18n.t('pq_naslov', lang)}</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>{slabe_html}
<form class="filtri" method="get" action="/postkvantna">
<input type="search" name="q" value="{e(q)}" placeholder="{i18n.t('nav_domene', lang)}">
<button type="submit">{i18n.t('pretraga_oznaka', lang)}</button></form>
<div class="tab-omot"><table><thead><tr><th>{i18n.t('nav_domene', lang)}</th>
<th>TLS</th><th>X25519MLKEM768</th><th>{i18n.t('certifikat', lang)}</th>
<th>measured_at</th></tr></thead><tbody>{tablica}</tbody></table></div>"""
        self._posalji(self._okvir(slug, i18n.t("nav_postkvantna", lang),
                                  sadrzaj, "/postkvantna", sve, odg))

    def _snimka_datoteka(self, id_tekst, po_stranici=False):
        snimka = (snimka_stranice_po_id(id_tekst) if po_stranici
                  else snimka_po_id(id_tekst))
        putanja = putanja_snimke(snimka.get("datoteka")) if snimka else None
        if not putanja or not os.path.isfile(putanja):
            self._posalji("Nema snimke", 404)
            return
        with open(putanja, "rb") as f:
            podaci = f.read()
        tip = "image/png" if putanja.endswith(".png") else "image/jpeg"
        self._posalji(podaci, tip=tip,
                      zaglavlja={"Cache-Control": "private, max-age=86400"})

    def _nadzorna(self, slug, sve, odg, par=None):
        # ADR 0129: pri otvaranju samo prvi panel (poslovi); ostali
        # paneli zasebne su poveznice i učitavaju se tek na klik.
        # Dio s tvrdnjama prikazuje se i računa samo na ?panel=tvrdnje.
        par = par or {}
        if par.get("panel") != "tvrdnje":
            try:
                panel_poslova = poslovi_ploca.panel(
                    self._jezik(), wave_id=self._pid, par=par)
            except Exception as ex:
                panel_poslova = f'<p class="greska">{e(ex)}</p>'
            self._posalji(self._okvir(
                slug, "Nadzorna ploča",
                f"<h1>Nadzorna ploča</h1>{panel_poslova}", "/", sve, odg))
            return
        st = statistika(sve, odg)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Ukupno tvrdnji", st["ukupno"]), ("Obrađeno", st["obradeno"]),
                ("Točno", st["tocno"]), ("Netočno", st["netocno"]),
                ("Ispravci", st["ispravak"]), ("Preostalo", st["neobradeno"])])
        pilot_odg = odgovori(slug) if je_admin(slug) else {}
        sljedeca = next((t for t in sve if status(t, odg) == "neobradeno"
                         and t["id"] not in pilot_odg), None)
        nastavi = (f'<p><a class="odjava" style="font-size:1.2rem;padding:1rem 2rem" '
                   f'href="/tvrdnja/{sljedeca["id"]}">Nastavite s tvrdnjom '
                   f'{sljedeca["id"]} →</a></p>' if sljedeca else
                   "<p><strong>Hvala, sve tvrdnje su obrađene.</strong></p>")
        podrucja = Counter(t.get("podrucje", "—") for t in sve)
        kat = Counter(t.get("kategorija", "—") for t in sve)
        tablica = lambda naslov, brojac: (
            f'<div class="panel"><h2>{naslov}</h2><table>'
            + "".join(f"<tr><td>{e(k)}</td><td><strong>{v}</strong></td></tr>"
                      for k, v in brojac.most_common()) + "</table></div>")
        admin_panel = ""
        if je_admin(slug):
            redovi_s = "".join(
                f"<tr><td><strong>{e(x['ime'])}</strong><br><span class='meta'>"
                f"{e(x['podrucje'])}</span></td><td>{x['ukupno']}</td>"
                f"<td>{x['obradeno']} ({x['postotak']} %)</td><td>{x['tocno']}</td>"
                f"<td>{x['netocno']}</td><td>{x['ispravak']}</td>"
                f"<td>{x['neobradeno']}</td></tr>"
                for x in statistika_po_strucnjaku(tvrdnje(self._pid), odgovori_svi()))
            admin_panel = (
                "<div class='panel' style='margin-top:1.4rem'>"
                "<h2>Paketi po stručnjaku (admin)</h2><div class='tab-omot'><table>"
                "<tr><th>Stručnjak</th><th>Paket</th><th>Obrađeno</th><th>Točno</th>"
                "<th>Netočno</th><th>Ispravci</th><th>Preostalo</th></tr>"
                f"{redovi_s}</table></div>"
                "<p class='meta'>Kao admin vidite sve pakete; u popisu tvrdnji "
                "možete filtrirati po stručnjaku.</p></div>")
        naslov_paketa = ("Svi paketi tvrdnji" if je_admin(slug) else
                         f"Vaš paket: {STRUCNJACI[slug][1]}")
        try:
            panel_poslova = poslovi_ploca.panel(self._jezik(), wave_id=self._pid, par=par)
        except Exception as ex:
            panel_poslova = f'<p class="greska">{e(ex)}</p>'
        sadrzaj = (f"<h1>Nadzorna ploča</h1>{panel_poslova}<p>{e(naslov_paketa)} — "
                   f"{e(ime_strucnjaka(slug))}.</p>"
                   f"<div class='kartice'>{kartice}</div>{nastavi}"
                   f"<div class='raspored-stupac'>{tablica('Tvrdnje po području', podrucja)}"
                   f"{tablica('Tvrdnje po kategoriji', kat)}</div>{admin_panel}")
        self._posalji(self._okvir(slug, "Nadzorna ploča", sadrzaj, "/", sve, odg))

    def _filtri_obrazac(self, sve, par, slug=""):
        podrucja = sorted({t.get("podrucje", "") for t in sve if t.get("podrucje")})
        kategorije = sorted({t.get("kategorija", "") for t in sve if t.get("kategorija")})
        def opcije(vrijednosti, odabrano, sve_naziv):
            parovi = [(v, v) if isinstance(v, str) else v for v in vrijednosti]
            return (f'<option value="">{sve_naziv}</option>' + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>{e(n)}</option>'
                for v, n in parovi))
        statusi = [("neobradeno", "Neobrađene"), ("tocno", "Točne"),
                   ("netocno", "Netočne"), ("ispravak", "Ispravci")]
        return f"""<form class="filtri" method="get" action="/tvrdnje">
<input type="search" name="q" value="{e(par.get('q',''))}" placeholder="Pretraga…" aria-label="Pretraga">
<select name="status" aria-label="Status">{opcije(statusi, par.get('status',''), 'Svi statusi')}</select>
<select name="podrucje" aria-label="Područje">{opcije(podrucja, par.get('podrucje',''), 'Sva područja')}</select>
<select name="kategorija" aria-label="Kategorija">{opcije(kategorije, par.get('kategorija',''), 'Sve kategorije')}</select>
{('<select name="strucnjak" aria-label="Stručnjak">' + opcije([(s, STRUCNJACI[s][0]) for s in STRUCNJACI], par.get('strucnjak',''), 'Svi stručnjaci') + '</select>') if je_admin(slug) else ''}
<button>Prikaži</button></form>"""

    def _popis(self, slug, sve, odg, par):
        rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                        par.get("podrucje", ""), par.get("kategorija", ""),
                        par.get("strucnjak", "") if je_admin(slug) else "")
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "status", "podrucje", "kategorija", "strucnjak")})
        pilot_odg = odgovori(slug) if je_admin(slug) else {}
        lang = self._jezik()
        redovi = "".join(
            f'<tr><td><strong>{t["id"]}</strong></td>'
            f'<td><a href="/tvrdnja/{t["id"]}{kontekst}">{e(t.get("tvrdnja",""))}</a><br>'
            f'<span class="meta">{e(t.get("domena",""))} · {e(t.get("podrucje",""))}'
            f'{" · " + e(t["kategorija"]) if t.get("kategorija") else ""}'
            f'{" · " + e(ime_strucnjaka(t.get("strucnjak",""))) if je_admin(slug) else ""}'
            f'{" · " + e(i18n.t("vasa_pilot_ocjena", lang)) + ": " + ODLUKE[pilot_odg[t["id"]]["odluka"]] if t["id"] in pilot_odg and t.get("strucnjak") != slug else ""}</span></td>'
            f'<td><span class="status-oznaka s-{status(t, odg)}">'
            f'{ODLUKE.get(status(t, odg), "Neobrađeno")}</span></td></tr>' for t in rez)
        sadrzaj = (f"<h1>Popis tvrdnji</h1>{self._filtri_obrazac(sve, par, slug)}"
                   f"<p>Prikazano <strong>{len(rez)}</strong> od {len(sve)} tvrdnji.</p>"
                   f"<table><tr><th>#</th><th>Tvrdnja</th><th>Status</th></tr>{redovi}</table>")
        self._posalji(self._okvir(slug, "Popis tvrdnji", sadrzaj, "/tvrdnje", sve, odg))

    def _tvrdnja(self, slug, sve, odg, par, id_tekst):
        try:
            tid = int(id_tekst)
        except ValueError:
            tid = None
        rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                        par.get("podrucje", ""), par.get("kategorija", ""),
                        par.get("strucnjak", "") if je_admin(slug) else "")
        if not any(t["id"] == tid for t in rez):
            rez = sve
        # sve je već suženo na paket prijavljenog (admin: sve) -> tuđa tvrdnja 404
        t = next((x for x in sve if x["id"] == tid), None)
        if t is None:
            lang = self._jezik()
            self._posalji(self._okvir(
                slug, i18n.t("tvrdnja_nema", lang),
                f"<h1>{i18n.t('tvrdnja_nema', lang)}</h1>"
                f"<p>{i18n.t('tvrdnja_nema_opis', lang)}</p>"
                f'<p><a href="/tvrdnje">{i18n.t("nav_tvrdnje", lang)}</a></p>',
                "/tvrdnje", sve, odg), 404)
            return
        i = [x["id"] for x in rez].index(tid)
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "status", "podrucje", "kategorija", "strucnjak")})
        prethodna = rez[i - 1] if i > 0 else None
        sljedeca = rez[i + 1] if i + 1 < len(rez) else None
        moj = odg.get(tid, {})
        pilot = je_admin(slug) and t.get("strucnjak") != slug
        vlastiti = odgovori(slug).get(tid, {}) if pilot else moj
        lang = self._jezik()
        popis = "".join(
            f'<li><a class="{"trenutna" if x["id"] == tid else ""}" '
            f'href="/tvrdnja/{x["id"]}{kontekst}">'
            f'<span class="tocka t-{status(x, odg)}"></span><strong>{x["id"]}.</strong> '
            f'{e(x.get("tvrdnja","")[:90])}<br><span class="meta">{e(x.get("domena",""))} · '
            f'{ODLUKE.get(status(x, odg), "Neobrađeno")}</span></a></li>' for x in rez)
        nav = f"""<div class="navigacija">
<a class="{'' if prethodna else 'onemoguceno'}"
 href="{f'/tvrdnja/{prethodna["id"]}{kontekst}' if prethodna else '#'}">← Prethodna</a>
<span>Tvrdnja {i + 1} od {len(rez)}</span>
<a class="{'' if sljedeca else 'onemoguceno'}"
 href="{f'/tvrdnja/{sljedeca["id"]}{kontekst}' if sljedeca else '#'}">Sljedeća →</a></div>"""
        if smije_ocjenjivati(slug, t):
            napomena = (f'<div class="dokaz">{e(i18n.t("pilot_ocjena_napomena", lang).format(ime=ime_strucnjaka(t.get("strucnjak", ""))))}</div>'
                        if pilot else "")
            obrazac = napomena + f"""<form method="post" action="/odgovor">
<input type="hidden" name="id" value="{tid}">
<input type="hidden" name="kontekst" value="{e(kontekst)}">
<label for="ispravak"><strong>Ispravak</strong> (ako tvrdnja nije točna, napišite kako glasi točno)</label>
<textarea id="ispravak" name="ispravak">{e(vlastiti.get('ispravak',''))}</textarea>
<div class="gumbi">
<button class="tocno" name="odluka" value="tocno" accesskey="1">✓ Točno<small>tipka 1</small></button>
<button class="netocno" name="odluka" value="netocno" accesskey="2">✗ Netočno<small>tipka 2</small></button>
<button class="ispravi" name="odluka" value="ispravak" accesskey="3">✎ Ispravi<small>tipka 3</small></button>
</div></form>"""
        else:
            obrazac = (f'<div class="dokaz"><strong>Admin pregled:</strong> ovu '
                       f'tvrdnju ocjenjuje {e(ime_strucnjaka(t.get("strucnjak","")))}; '
                       f'kao admin je vidite, ali je ne ocjenjujete umjesto '
                       f'stručnjaka.</div>')
        snimka_tvrdnje = (next((x for x in snimke_sve(self._pid)
                                if x.get("id") == t.get("snimka_id")), None)
                          if t.get("snimka_id") else None)
        sadrzaj = f"""<h1>Tvrdnja {tid}</h1><div class="raspored">
<div class="panel">
<span class="oznaka">{e(t.get('podrucje',''))}</span>
{f'<span class="oznaka">{e(t["kategorija"])}</span>' if t.get('kategorija') else ''}
<span class="oznaka">{e(t.get('domena',''))}</span>
{f'<span class="oznaka">Stručnjak: {e(ime_strucnjaka(t.get("strucnjak","")))}</span>' if je_admin(slug) else ''}
{f'<span class="status-oznaka s-{moj["odluka"]}">{i18n.t("ocjena_strucnjaka", lang) if pilot else "Vaša ocjena"}: {ODLUKE[moj["odluka"]]}</span>' if moj else ''}{f'<span class="status-oznaka s-{vlastiti["odluka"]}">{i18n.t("vasa_pilot_ocjena", lang)}: {ODLUKE[vlastiti["odluka"]]}</span>' if pilot and vlastiti else ''}
<p class="tvrdnja-tekst">{e(t.get('tvrdnja',''))}</p>
<div class="dokaz"><strong>Dokaz</strong> (izvor: {e(t.get('domena',''))}
{f" · {e(t['izvor_podatak'])}" if t.get('izvor_podatak') else ''}): {e(t.get('dokaz',''))}<br>
{f'<a href="{e(t["url"])}" target="_blank" rel="noopener">{e(t["url"])}</a>' if t.get('url') else ''}
{f' · <a href="/pobiranje/{urllib.parse.quote(t["domena"])}">Detalj domene u Pobiranju</a>' if (t.get('domena') or '').endswith('.hr') else ''}</div>
{prikaz_snimke(snimka_tvrdnje, 'Snimka naslovnice i vision opis') if snimka_tvrdnje else ''}
{obrazac}{nav}
<p class="prečaci">Tipkovnica: 1 Točno · 2 Netočno · 3 Ispravi · ← → prethodna/sljedeća</p>
</div>
<div class="panel"><h2>Popis tvrdnji</h2><ul class="popis">{popis}</ul></div></div>
<script>
document.addEventListener('keydown',function(ev){{
 if(ev.target.tagName==='TEXTAREA'||ev.target.tagName==='INPUT')return;
 var g={{'1':'.tocno','2':'.netocno','3':'.ispravi'}}[ev.key];
 if(g)document.querySelector(g).click();
 if(ev.key==='ArrowLeft'&&{json.dumps(bool(prethodna))})location.href={json.dumps(f'/tvrdnja/{prethodna["id"]}{kontekst}' if prethodna else '')};
 if(ev.key==='ArrowRight'&&{json.dumps(bool(sljedeca))})location.href={json.dumps(f'/tvrdnja/{sljedeca["id"]}{kontekst}' if sljedeca else '')};
}});
var tr=document.querySelector('.popis .trenutna');if(tr)tr.scrollIntoView({{block:'center'}});
</script>"""
        self._posalji(self._okvir(slug, f"Tvrdnja {tid}", sadrzaj, "/tvrdnje", sve, odg))

    def _pobiranje_filtri(self, najnoviji, par):
        kategorije = sorted({r["kategorija"] for r in najnoviji if r["kategorija"]})
        tehnologije = sorted({t for r in najnoviji for t in (r["tehnologije"] or [])})
        statusi = sorted({str(r["status"]) for r in najnoviji if r["status"]})
        def opcije(parovi, odabrano, sve_naziv):
            return (f'<option value="">{sve_naziv}</option>' + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>{e(n)}</option>'
                for v, n in parovi))
        return f"""<form class="filtri" method="get" action="/pobiranje">
<input type="search" name="q" value="{e(par.get('q',''))}" placeholder="Pretraga domena, naslova…" aria-label="Pretraga pobiranja">
<select name="kategorija" aria-label="Kategorija">{opcije([(k,k) for k in kategorije], par.get('kategorija',''), 'Sve kategorije')}</select>
<select name="status" aria-label="HTTP status">{opcije([(s,'HTTP '+s) for s in statusi]+[('bez','Bez odgovora')], par.get('status',''), 'Svi statusi')}</select>
<select name="robots" aria-label="Robots">{opcije([('da','Robots dopušta'),('ne','Robots zabranjuje')], par.get('robots',''), 'Robots: sve')}</select>
<select name="tehnologija" aria-label="Tehnologija">{opcije([(t,t) for t in tehnologije], par.get('tehnologija',''), 'Sve tehnologije')}</select>
<select name="vrsta_ocjene" aria-label="Vrsta Lighthouse ocjene">{''.join(f'<option value="{p}" {"selected" if p == par.get("vrsta_ocjene", "performance") else ""}>Lighthouse: {n}</option>' for p, n in OCJENE_LH)}</select>
<label>Min. ocjena <input type="number" name="min_ocjena" min="0" max="100" step="1"
 value="{e(par.get('min_ocjena',''))}" style="width:6rem" aria-label="Najmanja Lighthouse ocjena"></label>
<button>Prikaži</button></form>"""

    def _pobiranje(self, slug, sve, odg, par):
        svi, greska = snapshot_svi(self._pid)
        najnoviji = najnoviji_po_domeni(svi)
        rez = filtriraj_pobiranje(najnoviji, par.get("q", ""), par.get("kategorija", ""),
                                  par.get("status", ""), par.get("robots", ""),
                                  par.get("tehnologija", ""))
        auditi = lighthouse_sve(self._pid)
        try:
            min_ocjena = int(par["min_ocjena"]) if par.get("min_ocjena") else None
        except ValueError:
            min_ocjena = None
        rez = filtriraj_min_ocjena(rez, auditi,
                                   par.get("vrsta_ocjene", "performance"),
                                   min_ocjena)
        po_snapshotu = {x.get("snapshot_id"): x for x in auditi}
        def lh_celija(r):
            audit = po_snapshotu.get(r.get("id"))
            if not audit:
                return "—"
            if audit.get("status") == "robots-zabrana":
                return "robots-zabrana"
            if audit.get("status") != "ok":
                return "greška"
            return " · ".join(
                f'<span class="status-oznaka {_ocjena_razred(audit.get(p))}" '
                f'title="{n}">{audit.get(p) if audit.get(p) is not None else "—"}</span>'
                for p, n in OCJENE_LH)
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "kategorija", "status", "robots", "tehnologija",
                          "vrsta_ocjene", "min_ocjena")})
        st = statistika_pobiranja(svi, najnoviji)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Domene", st["domena"]), ("HTTP 200", st["http200"]),
                ("Bez odgovora", st["bez_odgovora"]), ("Robots zabrana", st["robots_zabrana"]),
                ("S embeddingom", st["embedding"]), ("Snapshotova", st["snapshotova"])])
        redovi = "".join(
            f'<tr><td><a href="/pobiranje/{urllib.parse.quote(r["domena"] or "")}{kontekst}">'
            f'<strong>{e(r["domena"])}</strong></a><br><span class="meta">{e(r["naslov"])}</span></td>'
            f'<td>{e(r["kategorija"])}</td>'
            f'<td><span class="status-oznaka s-{r["status"] or "bez"}">'
            f'{r["status"] or "bez odgovora"}</span></td>'
            f'<td>{"da" if r["robots_dopusteno"] else "<strong>ne</strong>"}</td>'
            f'<td>{e(r["jezik"])}</td><td>{e(r["tls"])}</td>'
            f'<td>{e(", ".join(r["tehnologije"] or []))}</td>'
            f'<td>{lh_celija(r)}</td>'
            f'<td>{e(str(r["ts"])[:16])}</td></tr>' for r in rez)
        sadrzaj = f"""<h1>Pobiranje .hr domena</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>
<p><a class="odjava" href="/pobiranje/statistika">Statistika pobiranja</a>
<a class="odjava" href="/pobiranje/izvoz.csv{kontekst}">Izvoz CSV</a>
<a class="odjava" href="/pobiranje/izvoz.json{kontekst}">Izvoz JSON</a></p>
{self._pobiranje_filtri(najnoviji, par)}
<p>Prikazano <strong>{len(rez)}</strong> od {len(najnoviji)} domena (najnoviji snapshot po domeni).</p>
<div class="tab-omot"><table><tr><th>Domena</th><th>Kategorija</th><th>Status</th><th>Robots</th>
<th>Jezik</th><th>TLS</th><th>Tehnologije</th>
<th>Lighthouse (P · A · BP · SEO)</th><th>Snapshot</th></tr>{redovi}</table></div>"""
        self._posalji(self._okvir(slug, "Pobiranje", sadrzaj, "/pobiranje", sve, odg))

    def _pobiranje_detalj(self, slug, sve, odg, par, domena):
        svi, greska = snapshot_svi(self._pid)
        povijest = [r for r in svi if r["domena"] == domena]
        if not povijest:
            self._posalji(self._okvir(slug, "Pobiranje",
                          f'<h1>Pobiranje</h1><p class="greska">{e(greska or "Domena nije pronađena.")}</p>',
                          "/pobiranje", sve, odg), 404)
            return
        r = povijest[0]
        najnoviji = najnoviji_po_domeni(svi)
        rez = filtriraj_pobiranje(najnoviji, par.get("q", ""), par.get("kategorija", ""),
                                  par.get("status", ""), par.get("robots", ""),
                                  par.get("tehnologija", ""))
        auditi = lighthouse_sve(self._pid)
        try:
            min_ocjena = int(par["min_ocjena"]) if par.get("min_ocjena") else None
        except ValueError:
            min_ocjena = None
        rez = filtriraj_min_ocjena(rez, auditi,
                                   par.get("vrsta_ocjene", "performance"),
                                   min_ocjena)
        if not any(x["domena"] == domena for x in rez):
            rez = najnoviji
        i = [x["domena"] for x in rez].index(domena)
        kontekst = upit({k: par.get(k, "") for k in
                         ("q", "kategorija", "status", "robots", "tehnologija",
                          "vrsta_ocjene", "min_ocjena")})
        prethodna = rez[i - 1] if i > 0 else None
        sljedeca = rez[i + 1] if i + 1 < len(rez) else None
        nav = f"""<div class="navigacija">
<a class="{'' if prethodna else 'onemoguceno'}"
 href="{f'/pobiranje/{urllib.parse.quote(prethodna["domena"])}{kontekst}' if prethodna else '#'}">← Prethodna</a>
<span>Domena {i + 1} od {len(rez)} · <a href="/pobiranje{kontekst}">natrag na popis</a></span>
<a class="{'' if sljedeca else 'onemoguceno'}"
 href="{f'/pobiranje/{urllib.parse.quote(sljedeca["domena"])}{kontekst}' if sljedeca else '#'}">Sljedeća →</a></div>"""
        dns_redovi = "".join(
            f"<tr><td><strong>{e(tip)}</strong></td><td class='mono'>"
            f"{e(', '.join(v) if isinstance(v, list) else v)}</td></tr>"
            for tip, v in sorted((r["dns"] or {}).items()))
        pov_redovi = "".join(
            f'<tr><td>{e(str(x["ts"])[:16])}</td><td>{x["status"] or "bez odgovora"}</td>'
            f'<td>{"da" if x["robots_dopusteno"] else "ne"}</td><td>{e(x["tls"])}</td>'
            f'<td>{e(", ".join(x["tehnologije"] or []))}</td>'
            f'<td class="mono">{e((x["sadrzaj_hash"] or "")[:16])}</td>'
            f'<td>{x["embedding_dim"] or "—"}</td><td>{e(x["greska"])}</td></tr>'
            for x in povijest)
        snimke = snimke_sve(self._pid)
        snimka = (snimka_za_snapshot(snimke, r.get("id"))
                  or najnovija_snimka(snimke, domena))
        audit = (lighthouse_za_snapshot(auditi, r.get("id"))
                 or najnoviji_lighthouse(auditi, domena))
        sadrzaj = f"""<h1>{e(domena)}</h1>
<span class="oznaka">{e(r['kategorija'])}</span>
<span class="status-oznaka s-{r['status'] or 'bez'}">HTTP {r['status'] or 'bez odgovora'}</span>
<span class="oznaka">robots: {'dopušta' if r['robots_dopusteno'] else 'zabranjuje'}</span>
<span class="oznaka">snapshot {e(str(r['ts'])[:16])}</span>
{f'<p class="greska">{e(r["greska"])}</p>' if r['greska'] else ''}
{nav}
<div style="margin-top:1.4rem">{prikaz_snimke(snimka)}</div>
<div style="margin-top:1.4rem">{prikaz_lighthouse(audit)}</div>
<div class="detalji" style="margin-top:1.4rem">
<div class="panel"><h2>Stranica</h2><table>
<tr><td><strong>URL</strong></td><td><a href="{e(r['url'])}" target="_blank" rel="noopener">{e(r['url'])}</a></td></tr>
<tr><td><strong>Naslov</strong></td><td>{e(r['naslov'])}</td></tr>
<tr><td><strong>Opis</strong></td><td>{e(r['opis'])}</td></tr>
<tr><td><strong>Jezik</strong></td><td>{e(r['jezik'])}</td></tr>
<tr><td><strong>Poslužitelj</strong></td><td>{e(r['server'])}</td></tr>
<tr><td><strong>Tehnologije</strong></td><td>{e(', '.join(r['tehnologije'] or []))}</td></tr>
<tr><td><strong>Hash sadržaja</strong></td><td class="mono">{e(r['sadrzaj_hash'])}</td></tr>
<tr><td><strong>Embedding</strong></td><td>{f"bge-m3, {r['embedding_dim']} dimenzija" if r['embedding_dim'] else 'nema'}</td></tr>
</table></div>
<div class="panel"><h2>TLS i DNS</h2><table>
<tr><td><strong>TLS</strong></td><td>{e(r['tls'])}</td></tr>
<tr><td><strong>Certifikat do</strong></td><td>{e(r['cert'])}</td></tr>{dns_redovi}</table></div>
<div class="panel"><h2>WHOIS (anonimizirano)</h2><pre>{e(r['whois'])}</pre></div>
<div class="panel"><h2>Anonimizirani tekst ({len(r['tekst_anon'] or '')} znakova)</h2>
<div class="tekst-okvir">{e(r['tekst_anon'])}</div></div>
</div>
<div class="panel" style="margin-top:1.4rem"><h2>Povijest snapshotova ({len(povijest)})</h2>
<div class="tab-omot"><table><tr><th>Vrijeme</th><th>Status</th><th>Robots</th><th>TLS</th>
<th>Tehnologije</th><th>Hash</th><th>Embedding dim.</th><th>Greška</th></tr>{pov_redovi}</table></div></div>
{nav}"""
        self._posalji(self._okvir(slug, domena, sadrzaj, "/pobiranje", sve, odg))

    def _pobiranje_statistika(self, slug, sve, odg):
        svi, greska = snapshot_svi(self._pid)
        najnoviji = najnoviji_po_domeni(svi)
        st = statistika_pobiranja(svi, najnoviji)
        def tablica(naslov, brojac):
            return (f'<div class="panel"><h2>{naslov}</h2><table>'
                    + "".join(f"<tr><td>{e(k)}</td><td><strong>{v}</strong></td></tr>"
                              for k, v in brojac.most_common()) + "</table></div>")
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Domene", st["domena"]), ("Snapshotova", st["snapshotova"]),
                ("Dana pobiranja", st["dana"]), ("HTTP 200", st["http200"]),
                ("TLS 1.3", st["tls13"]), ("S embeddingom", st["embedding"])])
        lh = statistika_lighthouse(lighthouse_sve(self._pid))
        def prosjek(polje):
            v = lh["prosjeci"][polje]
            return f"{v:.1f}".replace(".", ",") if v is not None else "—"
        def krajnost(polje, najbolji=True):
            x = lh["najbolji" if najbolji else "najgori"][polje]
            if not x:
                return "—"
            return (f'<a href="/pobiranje/{urllib.parse.quote(x[1] or "")}">'
                    f'{e(x[1])}</a> ({x[0]})')
        lh_redovi = "".join(
            f"<tr><td>{naziv}</td><td><strong>{prosjek(polje)}</strong></td>"
            f"<td>{krajnost(polje)}</td><td>{krajnost(polje, False)}</td></tr>"
            for polje, naziv in OCJENE_LH)
        wcag_prosjek = (f"{lh['wcag_prosjek']:.1f}".replace(".", ",")
                        if lh["wcag_prosjek"] is not None else "—")
        lh_odjeljak = f"""<h1 style="margin-top:2rem">Lighthouse i WCAG</h1>
<p>Najnoviji audit po domeni (mobilna emulacija): auditirano
<strong>{lh['auditirano']}</strong>, robots-zabrana
<strong>{lh['robots_zabrana']}</strong>, grešaka <strong>{lh['greska']}</strong>.
Prosječno WCAG prekršaja po domeni: <strong>{wcag_prosjek}</strong>;
bez WCAG prekršaja: <strong>{lh['wcag_bez_preksaja']}</strong> domena.</p>
<div class="detalji"><div class="panel"><h2>Prosjeci, najbolji i najgori</h2>
<div class="tab-omot"><table><tr><th>Kategorija</th><th>Prosjek</th>
<th>Najbolji</th><th>Najgori</th></tr>{lh_redovi}</table></div></div>
{tablica('Najčešći WCAG prekršaji (axe)', lh['najcesci_wcag'])}</div>"""
        sadrzaj = f"""<h1>Statistika pobiranja</h1>
{f'<p class="greska">{e(greska)}</p>' if greska else ''}
<div class="kartice">{kartice}</div>
<div class="detalji">{tablica('Po kategoriji', st['kategorije'])}
{tablica('Tehnologije', st['tehnologije'])}{tablica('HTTP statusi', st['statusi'])}
{tablica('Jezici', st['jezici'])}{tablica('Snapshotovi po danu', st['po_danu'])}</div>
{lh_odjeljak}"""
        self._posalji(self._okvir(slug, "Statistika pobiranja", sadrzaj,
                                  "/pobiranje", sve, odg))

    def _pobiranje_izvoz(self, par, csv_format):
        svi, _ = snapshot_svi(self._pid)
        rez = filtriraj_pobiranje(najnoviji_po_domeni(svi), par.get("q", ""),
                                  par.get("kategorija", ""), par.get("status", ""),
                                  par.get("robots", ""), par.get("tehnologija", ""))
        stupci = ["ts", "domena", "kategorija", "url", "status", "naslov", "opis", "jezik",
                  "tls", "cert", "server", "tehnologije", "dns", "whois", "sadrzaj_hash",
                  "tekst_anon", "embedding_dim", "robots_dopusteno", "greska"]
        lang = self._jezik()
        if csv_format:
            izlaz = io.StringIO()
            izlaz.write("# PRAPROD 581-UNIOS-66\n# "
                        + branding.EU_TEKST[lang] + "\n")
            pisac = csv.writer(izlaz)
            pisac.writerow(stupci)
            for r in rez:
                pisac.writerow([json.dumps(r[c], ensure_ascii=False)
                                if isinstance(r[c], (list, dict)) else r[c] for c in stupci])
            self._posalji(izlaz.getvalue(), tip="text/csv; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-pobiranje.csv"})
        else:
            podaci = [{c: (str(r[c]) if c == "ts" else r[c]) for c in stupci} for r in rez]
            self._posalji(json.dumps(
                {"meta": {"projekt": "PRAPROD 581-UNIOS-66", "jezik": lang,
                          "financiranje": branding.EU_TEKST[lang]},
                 "podaci": podaci}, ensure_ascii=False, indent=1),
                          tip="application/json; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-pobiranje.json"})


    def _promjene_podaci(self, par):
        svi, greska = snapshot_svi(self._pid)
        promjene, parovi, dani = promjene_iz_snapshota(svi)
        par_odabran = next((x for x in parovi if x["kljuc_poslije"] == par.get("dan")),
                           parovi[-1] if parovi else None)
        return svi, greska, promjene, parovi, dani, par_odabran

    @staticmethod
    def _min_drift(par):
        try:
            return float(par["min_drift"].replace(",", ".")) if par.get("min_drift") else None
        except ValueError:
            return None

    def _promjene_filtri(self, promjene, parovi, par, dan_odabran):
        kategorije = sorted({p["kategorija"] for p in promjene if p["kategorija"]})
        def opcije(parovi_opcija, odabrano, sve_naziv=None):
            pocetak = f'<option value="">{sve_naziv}</option>' if sve_naziv else ""
            return pocetak + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>{e(n)}</option>'
                for v, n in parovi_opcija)
        dani_opcije = [(x["kljuc_poslije"],
                        f'{x["oznaka_prije"]} → {x["oznaka_poslije"]}'
                        + (" (isti dan)" if x["isti_dan"] else "")) for x in parovi]
        return f"""<form class="filtri" method="get" action="/promjene">
<select name="dan" aria-label="Dan usporedbe">{opcije(dani_opcije, dan_odabran)}</select>
<select name="vrsta" aria-label="Vrsta promjene">{opcije(list(VRSTE_PROMJENA.items()), par.get('vrsta',''), 'Sve vrste')}</select>
<select name="kategorija" aria-label="Kategorija">{opcije([(k,k) for k in kategorije], par.get('kategorija',''), 'Sve kategorije')}</select>
<input type="search" name="q" value="{e(par.get('q',''))}" placeholder="Pretraga domena, naslova…" aria-label="Pretraga promjena">
<label>Min. drift <input type="number" name="min_drift" min="0" max="2" step="0.01"
 value="{e(par.get('min_drift',''))}" style="width:7rem" aria-label="Najmanji semantički drift"></label>
<button>Prikaži</button><a class="odjava" href="/promjene">Poništi filtre</a></form>"""

    def _promjene(self, slug, sve, odg, par):
        svi, greska, promjene, parovi, dani, par_odabran = self._promjene_podaci(par)
        uvod = (f"<h1>Promjene — link rot i semantički drift</h1>"
                f"<p>Usporedba zadnjeg snapshota dana po domeni, uzastopni dani pobiranja. "
                f"<strong>Nestala</strong>: prije HTTP &lt; 400, poslije 4xx/5xx ili bez odgovora. "
                f"<strong>Promijenjena</strong>: različit hash sadržaja. "
                f"<strong>Semantički drift</strong>: kosinusna udaljenost embeddinga (bge-m3), "
                f"prag {str(DRIFT_PRAG).replace('.', ',')}.</p>")
        if greska:
            self._posalji(self._okvir(slug, "Promjene",
                          uvod + f'<p class="greska">{e(greska)}</p>', "/promjene", sve, odg))
            return
        if not parovi:
            dani_tekst = ", ".join(oznaka_dana(d) for d in dani) or "nema podataka"
            sadrzaj = uvod + f"""<div class="panel"><h2>Još nema usporedbe</h2>
<p>Za promjene trebaju najmanje <strong>dva dana pobiranja</strong> (ili dva pobiranja
istog dana), a zasad postoji samo jedan dan: <strong>{e(dani_tekst)}</strong>
({len(svi)} snapshotova). Nakon sljedećeg pobiranja koje čovjek pokrene
ovdje će se prikazati nestale i vraćene domene, promjene sadržaja i
semantički drift po domeni.</p>
<p><a class="odjava" href="/pobiranje">Pregled pobiranja</a></p></div>"""
            self._posalji(self._okvir(slug, "Promjene", sadrzaj, "/promjene", sve, odg))
            return
        dan_odabran = par_odabran["kljuc_poslije"]
        promjene_para = [p for p in promjene if p["kljuc_poslije"] == dan_odabran]
        st = statistika_promjena(promjene_para, par_odabran)
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Domene uspoređene", st["domena"]), ("S promjenom", st["promjena"]),
                ("Nestale", st["nestala"]), ("Vratile se", st["vratila-se"]),
                ("Promijenjene (hash)", st["promijenjena"]),
                (f'Drift ≥ {str(DRIFT_PRAG).replace(".", ",")}', st["drift"]),
                ("Bez promjene", st["bez_promjene"])])
        rez = filtriraj_promjene(promjene, dan_odabran, par.get("vrsta", ""),
                                 par.get("kategorija", ""), par.get("q", ""),
                                 self._min_drift(par))
        kontekst = upit({k: par.get(k, "") for k in
                         ("dan", "vrsta", "kategorija", "q", "min_drift")})
        if not kontekst:
            kontekst = upit({"dan": dan_odabran})
        def oznake(p):
            return " ".join(f'<span class="status-oznaka v-{v}">{VRSTE_PROMJENA[v]}</span>'
                            for v in p["vrste"])
        def drift_prikaz(p):
            if p["drift"] is None:
                return "—"
            vrijednost = f'{p["drift"]:.4f}'.replace(".", ",")
            return (f'<span class="drift-velik">{vrijednost}</span>'
                    if p["drift"] >= DRIFT_PRAG else vrijednost)
        redovi = "".join(
            f'<tr><td><a href="/promjene/{urllib.parse.quote(p["domena"])}{kontekst}">'
            f'<strong>{e(p["domena"])}</strong></a><br><span class="meta">'
            f'{e((p["poslije"] or p["prije"] or {}).get("naslov"))}</span></td>'
            f'<td>{e(p["kategorija"])}</td><td>{oznake(p)}</td>'
            f'<td>{_prikaz_vrijednosti("status", p["prije"])} → '
            f'{_prikaz_vrijednosti("status", p["poslije"])}</td>'
            f'<td>{drift_prikaz(p)}</td>'
            f'<td>{e(", ".join(d["naziv"] for d in p["detalji"]))}</td></tr>' for p in rez)
        napomena = ('<p><strong>Napomena:</strong> zasad postoji samo jedan dan pobiranja, '
                    'pa se uspoređuju dva pobiranja istog dana. Kad dođe drugi dan, '
                    'usporedba automatski prelazi na zadnji snapshot svakog dana.</p>'
                    if par_odabran["isti_dan"] else "")
        sadrzaj = f"""{uvod}{napomena}
<p>Usporedba: <strong>{e(par_odabran['oznaka_prije'])} → {e(par_odabran['oznaka_poslije'])}</strong></p>
<div class="kartice">{kartice}</div>
{self._promjene_filtri(promjene, parovi, par, dan_odabran)}
<p>Prikazano <strong>{len(rez)}</strong> od {len(promjene_para)} promjena. Vrste se mogu
preklapati (npr. promijenjena i drift), pa zbroj kartica može biti veći od broja domena s promjenom.</p>
<div class="tab-omot"><table><tr><th>Domena</th><th>Kategorija</th><th>Vrsta</th>
<th>HTTP prije → poslije</th><th>Drift</th><th>Promijenjena polja</th></tr>{redovi}</table></div>
{f'<p>Nema promjena za odabrane filtre.</p>' if not rez else ''}"""
        self._posalji(self._okvir(slug, "Promjene", sadrzaj, "/promjene", sve, odg))

    def _promjena_detalj(self, slug, sve, odg, par, domena):
        self._snimke_cache = snimke_sve(self._pid)
        svi, greska, promjene, parovi, dani, par_odabran = self._promjene_podaci(par)
        kandidati = [p for p in promjene if p["domena"] == domena]
        p = next((x for x in kandidati
                  if par_odabran and x["kljuc_poslije"] == par_odabran["kljuc_poslije"]),
                 kandidati[0] if kandidati else None)
        if p is None:
            self._posalji(self._okvir(slug, "Promjene",
                          f'<h1>Promjene</h1><p class="greska">'
                          f'{e(greska or "Za ovu domenu nema zabilježene promjene.")}</p>'
                          f'<p><a class="odjava" href="/promjene">Natrag na promjene</a></p>',
                          "/promjene", sve, odg), 404)
            return
        kontekst = upit({k: par.get(k, "") for k in
                         ("dan", "vrsta", "kategorija", "q", "min_drift")})
        rez = filtriraj_promjene(promjene, p["kljuc_poslije"], par.get("vrsta", ""),
                                 par.get("kategorija", ""), par.get("q", ""),
                                 self._min_drift(par))
        if not any(x["domena"] == domena for x in rez):
            rez = [x for x in promjene if x["kljuc_poslije"] == p["kljuc_poslije"]]
        i = [x["domena"] for x in rez].index(domena)
        prethodna = rez[i - 1] if i > 0 else None
        sljedeca = rez[i + 1] if i + 1 < len(rez) else None
        nav = f"""<div class="navigacija">
<a class="{'' if prethodna else 'onemoguceno'}"
 href="{f'/promjene/{urllib.parse.quote(prethodna["domena"])}{kontekst}' if prethodna else '#'}">← Prethodna</a>
<span>Promjena {i + 1} od {len(rez)} · <a href="/promjene{kontekst}">natrag na popis</a></span>
<a class="{'' if sljedeca else 'onemoguceno'}"
 href="{f'/promjene/{urllib.parse.quote(sljedeca["domena"])}{kontekst}' if sljedeca else '#'}">Sljedeća →</a></div>"""
        oznake = " ".join(f'<span class="status-oznaka v-{v}">{VRSTE_PROMJENA[v]}</span>'
                          for v in p["vrste"])
        drift_tekst = ("nema embeddinga u oba snapshota" if p["drift"] is None else
                       f'{p["drift"]:.4f}'.replace(".", ",") +
                       f' (prag {str(DRIFT_PRAG).replace(".", ",")}: ' +
                       ("iznad praga" if p["drift"] >= DRIFT_PRAG else "ispod praga") + ")")
        detalji_redovi = "".join(
            f'<tr><td><strong>{e(d["naziv"])}</strong></td><td>{e(d["prije"])}</td>'
            f'<td>{e(d["poslije"])}</td></tr>' for d in p["detalji"]) or \
            '<tr><td colspan="3">Nema razlika u prikazanim poljima.</td></tr>'
        def panel(naslov, r):
            if r is None:
                return f'<div class="panel"><h2>{naslov}</h2><p>Nema snapshota.</p></div>'
            polja = [("Vrijeme", oznaka_vremena(r.get("ts"))),
                     ("URL", r.get("url")), ("HTTP status", _prikaz_vrijednosti("status", r)),
                     ("Naslov", r.get("naslov")), ("Opis", r.get("opis")),
                     ("Jezik", r.get("jezik")), ("TLS", r.get("tls")),
                     ("Certifikat do", r.get("cert")), ("Poslužitelj", r.get("server")),
                     ("Tehnologije", _prikaz_vrijednosti("tehnologije", r)),
                     ("Robots", _prikaz_vrijednosti("robots_dopusteno", r)),
                     ("Hash sadržaja", r.get("sadrzaj_hash")),
                     ("Embedding", f"bge-m3, {r.get('embedding_dim') or 0} dimenzija"
                      if r.get("embedding_dim") else "nema"),
                     ("Greška", r.get("greska"))]
            redovi = "".join(f"<tr><td><strong>{e(n)}</strong></td>"
                             f"<td class='mono'>{e(v or '—')}</td></tr>" for n, v in polja)
            tekst = (r.get("tekst_anon") or "")[:4000]
            snimka_html = prikaz_snimke(
                snimka_za_snapshot(self._snimke_cache, r.get("id")),
                "Snimka i opis dizajna")
            return f"""<div class="panel"><h2>{naslov}</h2>{snimka_html}
<table>{redovi}</table>
<h3>Anonimizirani tekst (početak)</h3><div class="tekst-okvir">{e(tekst) or '—'}</div></div>"""
        sadrzaj = f"""<h1>{e(domena)}</h1>
<span class="oznaka">{e(p['kategorija'])}</span>{oznake}
<span class="oznaka">{e(p['oznaka_prije'])} → {e(p['oznaka_poslije'])}</span>
<p><strong>Semantički drift:</strong> {e(drift_tekst)}</p>
{nav}
<div class="panel" style="margin-top:1.4rem"><h2>Što se promijenilo</h2>
<div class="tab-omot"><table><tr><th>Polje</th><th>Prije ({e(p['oznaka_prije'])})</th>
<th>Poslije ({e(p['oznaka_poslije'])})</th></tr>{detalji_redovi}</table></div></div>
<div class="detalji" style="margin-top:1.4rem">
{panel('Prije — ' + p['oznaka_prije'], p['prije'])}
{panel('Poslije — ' + p['oznaka_poslije'], p['poslije'])}
</div>{nav}"""
        self._posalji(self._okvir(slug, f"Promjena {domena}", sadrzaj,
                                  "/promjene", sve, odg))

    def _nove_domene(self, slug, sve, odg, par):
        sve_nove = nove_domene_sve(self._pid)
        st = statistika_novih_domena(sve_nove)
        rez = filtriraj_nove_domene(sve_nove, par.get("q", ""),
                                    par.get("dan", ""), par.get("uzorak", ""))
        kontekst = upit({k: par.get(k, "") for k in ("q", "dan", "uzorak")})
        dani = [x["dan"] for x in reversed(st["po_danu"])]
        def opcije(parovi, odabrano, sve_naziv):
            return (f'<option value="">{sve_naziv}</option>' + "".join(
                f'<option value="{e(v)}" {"selected" if v == odabrano else ""}>'
                f'{e(n)}</option>' for v, n in parovi))
        kartice = "".join(
            f'<div class="kartica-stat"><div class="naziv">{n}</div>'
            f'<div class="veliki">{v}</div></div>' for n, v in [
                ("Viđeno domena", st["ukupno"]),
                ("Izvan uzorka (nove)", st["izvan_uzorka"]),
                ("U uzorku od 100", st["u_uzorku"]),
                ("Certifikata", st["certifikata"]),
                ("Dana praćenja", st["dana"])])
        po_danu_redovi = "".join(
            f'<tr><td><a href="/nove-domene{upit({"dan": x["dan"]})}">'
            f'{e(oznaka_dana(x["dan"]))}</a></td><td>{x["ukupno"]}</td>'
            f'<td><strong>{x["izvan_uzorka"]}</strong></td></tr>'
            for x in reversed(st["po_danu"]))
        izdavatelji_redovi = "".join(
            f"<tr><td>{e(k)}</td><td><strong>{v}</strong></td></tr>"
            for k, v in st["izdavatelji"].most_common(15))
        # popis može biti velik (tisuće); prikazujemo prvih 200, filtri sužavaju
        prikaz = rez[:200]
        redovi = "".join(
            f'<tr><td><strong>{e(r["domena"])}</strong>'
            f'{" <span class=oznaka>u uzorku</span>" if r.get("u_uzorku") else ""}'
            f'<br><span class="meta">{e(r.get("primjer_host"))}</span></td>'
            f'<td>{e(oznaka_vremena(r.get("prvi_put_videno")))}</td>'
            f'<td>{e(oznaka_vremena(r.get("zadnji_put_videno")))}</td>'
            f'<td>{r.get("broj_certifikata") or 0}</td>'
            f'<td>{e(", ".join(r.get("izdavatelji") or []))}</td>'
            f'<td>{e(r.get("izvor"))}</td></tr>' for r in prikaz)
        sadrzaj = f"""<h1>Nove .hr domene iz CT logova</h1>
<p>Domene čiji je certifikat viđen u Certificate Transparency logovima
(CertStream), a u našoj bazi ih još nije bilo. <strong>To nije dokaz nove
registracije</strong> — certifikat može biti obnova ili prvi certifikat
stare domene; što dulje pratimo, oznaka je pouzdanija. Sakupljanje
nije samostalan zakazani posao (ADR 0105): radi samo kad ga čovjek
pokrene. Povijest unatrag prije pokretanja praćenja nije
obuhvaćena.</p>
<div class="kartice">{kartice}</div>
<div class="detalji">
<div class="panel"><h2>Statistika po danu prvog viđenja</h2>
<div class="tab-omot"><table><tr><th>Dan</th><th>Ukupno</th>
<th>Izvan uzorka</th></tr>{po_danu_redovi}</table></div></div>
<div class="panel"><h2>Izdavatelji certifikata</h2>
<div class="tab-omot"><table><tr><th>Izdavatelj</th><th>Domena</th></tr>
{izdavatelji_redovi}</table></div></div></div>
<p style="margin-top:1.4rem"><a class="odjava"
href="/nove-domene/izvoz.csv{kontekst}">Izvoz CSV</a>
<a class="odjava" href="/nove-domene/izvoz.json{kontekst}">Izvoz JSON</a></p>
<form class="filtri" method="get" action="/nove-domene">
<input type="search" name="q" value="{e(par.get('q',''))}"
 placeholder="Pretraga domena, hostova, izdavatelja…" aria-label="Pretraga novih domena">
<select name="dan" aria-label="Dan prvog viđenja">
{opcije([(d, oznaka_dana(d)) for d in dani], par.get('dan',''), 'Svi dani')}</select>
<select name="uzorak" aria-label="Uzorak">
{opcije([('ne','Samo izvan uzorka'),('da','Samo u uzorku')], par.get('uzorak',''), 'Sve domene')}</select>
<button>Prikaži</button></form>
<p>Prikazano <strong>{len(prikaz)}</strong> od {len(rez)} domena
(najnovije prve{'; suzite filtrima ili pretraživanjem' if len(rez) > 200 else ''}).</p>
<div class="tab-omot"><table><tr><th>Domena</th><th>Prvi put viđena (CT)</th>
<th>Zadnji put viđena</th><th>Certifikata</th><th>Izdavatelj</th>
<th>Izvor</th></tr>{redovi}</table></div>"""
        self._posalji(self._okvir(slug, "Nove domene", sadrzaj,
                                  "/nove-domene", sve, odg))

    def _nove_domene_izvoz(self, par, csv_format):
        rez = filtriraj_nove_domene(nove_domene_sve(self._pid), par.get("q", ""),
                                    par.get("dan", ""), par.get("uzorak", ""))
        stupci = ["domena", "prvi_put_videno", "zadnji_put_videno", "izvor",
                  "primjer_host", "u_uzorku", "broj_certifikata",
                  "izdavatelji"]
        podaci = [{c: (str(r[c]) if c.endswith("_videno") else r.get(c))
                   for c in stupci} for r in rez]
        lang = self._jezik()
        if csv_format:
            izlaz = io.StringIO()
            izlaz.write("# PRAPROD 581-UNIOS-66\n# "
                        + branding.EU_TEKST[lang] + "\n")
            pisac = csv.writer(izlaz)
            pisac.writerow(stupci)
            for r in podaci:
                pisac.writerow([", ".join(r[c]) if isinstance(r[c], list)
                                else r[c] for c in stupci])
            self._posalji(izlaz.getvalue(), tip="text/csv; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-nove-domene.csv"})
        else:
            self._posalji(json.dumps(podaci, ensure_ascii=False, indent=1,
                                     default=str),
                          tip="application/json; charset=utf-8",
                          zaglavlja={"Content-Disposition":
                                     "attachment; filename=praprod-nove-domene.json"})

    def _statistika(self, slug, sve, odg):
        st = statistika(sve, odg)
        podrucja = {}
        for t in sve:
            p = podrucja.setdefault(t.get("podrucje", "—"), Counter())
            p[status(t, odg)] += 1
        redovi_p = "".join(
            f"<tr><td>{e(p)}</td><td>{sum(b.values())}</td><td>{b['tocno']}</td>"
            f"<td>{b['netocno']}</td><td>{b['ispravak']}</td><td>{b['neobradeno']}</td></tr>"
            for p, b in sorted(podrucja.items()))
        if je_admin(slug):
            redovi_s = "".join(
                f"<tr><td><strong>{e(x['ime'])}</strong><br><span class='meta'>"
                f"{e(x['podrucje'])}</span></td><td>{x['ukupno']}</td>"
                f"<td>{x['obradeno']} ({x['postotak']} %)</td><td>{x['tocno']}</td>"
                f"<td>{x['netocno']}</td><td>{x['ispravak']}</td>"
                f"<td>{x['neobradeno']}</td><td>{x['upitne']}</td></tr>"
                for x in statistika_po_strucnjaku(tvrdnje(), odgovori_svi()))
            panel_strucnjaci = (
                "<div class='panel' style='margin-top:1.4rem'>"
                "<h2>Po stručnjaku (admin)</h2><div class='tab-omot'><table>"
                "<tr><th>Stručnjak</th><th>Paket</th><th>Obrađeno</th><th>Točno</th>"
                "<th>Netočno</th><th>Ispravci</th><th>Preostalo</th>"
                "<th>Namjerno upitne u paketu</th></tr>"
                f"{redovi_s}</table></div>"
                "<p class='meta'>Namjerno upitne tvrdnje stručnjacima se ne "
                "označuju; broj je vidljiv samo adminu.</p></div>")
        else:
            panel_strucnjaci = (
                "<div class='panel'><h2>Vaš paket</h2><table>"
                f"<tr><td>Stručnjak</td><td><strong>{e(ime_strucnjaka(slug))}</strong></td></tr>"
                f"<tr><td>Područje</td><td>{e(STRUCNJACI[slug][1])}</td></tr>"
                f"<tr><td>Obrađeno</td><td><strong>{st['obradeno']} / {st['ukupno']}"
                f"</strong></td></tr></table></div>")
        sadrzaj = f"""<h1>Statistika</h1>
<div class="kartice">{''.join(
    f'<div class="kartica-stat"><div class="naziv">{n}</div><div class="veliki">{v}</div></div>'
    for n, v in [("Ukupno", st['ukupno']), ("Obrađeno", st['obradeno']),
                 ("Točno", st['tocno']), ("Netočno", st['netocno']),
                 ("Ispravci", st['ispravak']), ("Preostalo", st['neobradeno'])])}</div>
<div class="raspored"><div class="panel"><h2>Po području</h2>
<table><tr><th>Područje</th><th>Ukupno</th><th>Točno</th><th>Netočno</th><th>Ispravci</th>
<th>Preostalo</th></tr>{redovi_p}</table></div>
{panel_strucnjaci if not je_admin(slug) else ''}</div>
{panel_strucnjaci if je_admin(slug) else ''}"""
        self._posalji(self._okvir(slug, "Statistika", sadrzaj, "/statistika", sve, odg))

    def do_POST(self):
        duljina = int(self.headers.get("Content-Length", 0))
        tijelo = self.rfile.read(duljina)
        content_type = self.headers.get("Content-Type", "")
        if content_type.startswith("multipart/form-data"):
            podaci, datoteka = parsiraj_multipart(tijelo, content_type)
            if datoteka:
                podaci["_datoteka"] = datoteka
        else:
            podaci = urllib.parse.parse_qs(tijelo.decode("utf-8"))
        if self.path == "/saml/acs":
            atributi, greska = saml_prijava.obradi_odgovor(
                self.headers.get("Host", ""), "/saml/acs",
                {k: v[0] for k, v in podaci.items()})
            slug = saml_prijava.slug_iz_atributa(atributi, STRUCNJACI) \
                if not greska else ""
            if not slug:
                self._posalji(self._prijava_stranica(greska or
                    "Vaš AAI@EduHr identitet nije na popisu stručnjaka "
                    "projekta. Javite se voditelju projekta."), 403)
                return
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": f"strucnjak={potpisani_kolacic(slug)}; "
                                                  "Path=/; HttpOnly; SameSite=Lax"})
            return
        if self.path == "/prijava/ldap":
            lang = self._jezik()
            ime = podaci.get("korisnicko_ime", [""])[0].strip()
            kljuc = (self.client_address[0], ime.lower())
            slug = ""
            if ldap_pokusaj_dopusten(kljuc):
                korisnik = ldap_prijava.autenticiraj(
                    ime, podaci.get("lozinka", [""])[0])
                svi = dict(STRUCNJACI)
                for _slug, _op in uloge.operatori().items():
                    if _op["is_active"]:
                        svi.setdefault(_slug, (_op["full_name"],
                                               _op["area"], False))
                slug = ldap_prijava.slug_iz_ldap(korisnik, svi)
                if slug and not uloge.je_aktivan(slug):
                    slug = ""
            if not slug:
                ldap_zabiljezi_neuspjeh(kljuc)
                self._posalji(self._prijava_stranica(
                    i18n.t("ldap_greska", lang)), 403)
                return
            _LDAP_POKUSAJI.pop(kljuc, None)
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": f"strucnjak={potpisani_kolacic(slug)}; "
                                                  "Path=/; HttpOnly; SameSite=Lax"})
            return
        if self.path == "/prijava":
            slug = korisnik_iz_koda(podaci.get("kod", [""])[0].strip())
            if not slug:
                self._posalji(self._prijava_stranica(
                    "Pogrešan kod za pristup. Provjerite kod koji ste dobili "
                    "od voditelja projekta."), 403)
                return
            self._posalji("", 303, {"Location": "/",
                                    "Set-Cookie": f"strucnjak={potpisani_kolacic(slug)}; "
                                                  "Path=/; HttpOnly; SameSite=Lax"})
            return
        if self.path.startswith("/upravljanje/"):
            slug = self._slug()
            akcija = self.path[len("/upravljanje/"):]
            priprema = akcija in ("val-novi", "val-uredi", "val-uvoz",
                                  "val-vrste", "val-novi-nacrt",
                                  "val-domena-brisi")
            if not slug or not (je_admin(slug) or (
                    priprema and uloge.smije(slug,
                                             "priprema_pobiranja"))):
                self._posalji("Samo voditelj projekta.", 403)
                return
            try:
                cilj = upravljanje_ui.obradi_akciju(
                    self.path[len("/upravljanje/"):], podaci, slug)
            except Exception as ex:
                self._posalji(f"Greška: {e(ex)}", 400)
                return
            self._posalji("", 303, {"Location": cilj})
            return
        if self.path == "/odgovor":
            slug = self._slug()
            if not slug:
                self._posalji("", 303, {"Location": "/"})
                return
            try:
                tid = int(podaci["id"][0])
            except (KeyError, ValueError):
                self._posalji("Nepoznata tvrdnja", 400)
                return
            odluka = podaci.get("odluka", [""])[0]
            if odluka not in ODLUKE:
                self._posalji("Nepoznata odluka", 400)
                return
            # vlastiti paket ocjenjuje stručnjak; admin (pilot) smije svaku,
            # ocjena se bilježi pod adminom (ADR 0046)
            tvrdnja = next((t for t in tvrdnje() if t["id"] == tid), None)
            if tvrdnja is None:
                self._posalji("Nema tvrdnje", 404)
                return
            if not smije_ocjenjivati(slug, tvrdnja):
                self._posalji("Ova tvrdnja pripada drugom stručnjaku.", 403)
                return
            pilot = je_admin(slug) and tvrdnja.get("strucnjak") != slug
            ispravak = podaci.get("ispravak", [""])[0].strip()
            # primarno claim_answer u PostgreSQL-u (korak 7)
            try:
                import psycopg
                with psycopg.connect(DATABASE_URL) as conn:
                    conn.execute(
                        "INSERT INTO claim_answer (claim_id, expert_id, "
                        "decision, correction_text) SELECT cl.id, e.id, %s, %s "
                        "FROM claim cl, expert e WHERE "
                        "(cl.legacy_id = %s OR (cl.legacy_id IS NULL "
                        "AND cl.id = %s)) AND e.slug = %s ON CONFLICT (claim_id, expert_id) "
                        "DO UPDATE SET decision = EXCLUDED.decision, "
                        "correction_text = EXCLUDED.correction_text, "
                        "updated_at = CURRENT_TIMESTAMP",
                        (odluka, ispravak, tid, tid, slug))
                    if not pilot:
                        # pilot ocjena ne zatvara tvrdnju stručnjaku
                        conn.execute(
                            "UPDATE claim SET status = 'answered' "
                            "WHERE legacy_id = %s OR (legacy_id IS NULL "
                            "AND id = %s)", (tid, tid))
            except Exception:
                pass
            c = baza()
            c.execute("INSERT OR REPLACE INTO odgovori(tvrdnja_id,strucnjak,odluka,ispravak) "
                      "VALUES (?,?,?,?)", (tid, slug, odluka, ispravak))
            c.commit()
            kontekst = podaci.get("kontekst", [""])[0]
            if not re.fullmatch(r"(\?[A-Za-z0-9_=&%+.-]*)?", kontekst):
                kontekst = ""
            sve = moje_tvrdnje(tvrdnje(), slug)
            odg = odgovori_za_prikaz(slug, sve)
            par = {k: v[0] for k, v in
                   urllib.parse.parse_qs(kontekst.lstrip("?")).items()}
            rez = filtriraj(sve, odg, par.get("q", ""), par.get("status", ""),
                            par.get("podrucje", ""), par.get("kategorija", ""),
                            par.get("strucnjak", "") if je_admin(slug) else "")
            # adminu se ne nudi tvrdnja koju je kao pilot već ocijenio,
            # iako je stručnjak još nije obradio
            pilot_odg = odgovori(slug) if je_admin(slug) else {}
            sljedeca = next((t for t in rez if t["id"] > tid
                             and status(t, odg) == "neobradeno"
                             and t["id"] not in pilot_odg), None) or \
                next((t for t in sve if status(t, odg) == "neobradeno"
                      and t["id"] not in pilot_odg), None)
            cilj = f"/tvrdnja/{sljedeca['id']}{kontekst}" if sljedeca else "/"
            self._posalji("", 303, {"Location": cilj})
            return
        self._posalji("Nema", 404)

if __name__ == "__main__":
    print(f"PRAPROD tvrdnje na portu {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
