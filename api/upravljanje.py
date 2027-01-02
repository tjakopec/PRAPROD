"""Servisni sloj upravljanja PRAPROD-om za sučelje (korak 6).

Puni upravljački sustav, ne samo pregled: valovi CRUD + pokretanje/pauza,
domene CRUD/uvoz, red poslova i statusi uživo, stranice/dokumenti/RAG/
tvrdnje, šifrarnici — sve sa search/filter/pagination.

Ovaj modul je API koji sučelje poziva (u koraku 6 iza prijave u postojećoj
aplikaciji tvrdnji, port 3100; ovdje se ne otvara novi javni port).
Svaka funkcija prima psycopg vezu i vraća dict/list spremne za JSON.
Mutacije se bilježe u upravljanje_log (actor = tko je radnju izveo).
"""
import csv
import io
import json
import math
import os

STATUSI_VALA = ("draft", "active", "paused", "done")

# Vrste poslova po pobiranju (ADR 0019): ključ -> stupac u crawling.
VRSTE_POSLOVA = {
    "pobiranje": "job_crawl",
    "embedding": "job_embedding",
    "ocr": "job_ocr",
    "snimke": "job_screenshots",
    "lighthouse": "job_lighthouse",
    "tehnologije": "job_technologies",
    "w3c": "job_w3c",
    "postkvantna": "job_post_quantum",
    "semantika": "job_semantics",
    "sigurnost": "job_security_privacy",
    "graf": "job_link_graph",
    "portovi": "job_port_scan",
    "preglednik": "job_browser_security",
    "ai": "job_ai_readiness",
    "mrezna": "job_network_dns",
    "odrzivost": "job_green_web",
}
# Zadano pobiranje i tehnologije (jeftina lokalna analiza, ADR 0033);
# skupe vrste vlasnik uključuje sam.
ZADANE_VRSTE = {"pobiranje": True, "embedding": False, "ocr": False,
                "snimke": False, "lighthouse": False,
                "tehnologije": True, "w3c": False, "postkvantna": False,
                "semantika": False, "sigurnost": False, "graf": False,
                "portovi": False, "preglednik": False, "ai": False,
                "mrezna": False, "odrzivost": False}
OPSEZI = ("naslovnice", "sve")

# Broj niti pobiranja (ADR 0097): koliko domena/poddomena pobiranje
# smije raditi istodobno. Fizički strop ffosaija je 128: 32 jezgre,
# posao je mrežno vezan (razmak 2 s/host), instanca ~60 MB RSS
# (128 x 60 MB = ~7,7 GB od 512 GB), batch slice štiti web/AI,
# PostgreSQL max_connections podignut na 400 (ops/postgres-niti.sh).
ZADANO_NITI = 10
MAX_NITI = 128


def normaliziraj_niti(niti=None):
    """Broj niti -> cijeli broj u rasponu 1..MAX_NITI (zadano 10)."""
    try:
        n = int(niti)
    except (TypeError, ValueError):
        return ZADANO_NITI
    return max(1, min(MAX_NITI, n))

PREDLOZAK_CSV = ("domena,kategorija\n"
                 "primjer.hr,nepoznata\n"
                 "druga-domena.hr,nepoznata\n")
PREDLOZAK_JSON = json.dumps(
    {"domene": [{"domena": "primjer.hr", "kategorija": "nepoznata"},
                {"domena": "druga-domena.hr", "kategorija": "nepoznata"}]},
    ensure_ascii=False, indent=2) + "\n"


def normaliziraj_vrste(vrste=None):
    """Odabir vrsta poslova -> dict svih vrsta s bool vrijednostima."""
    rezultat = dict(ZADANE_VRSTE)
    if vrste:
        for kljuc in VRSTE_POSLOVA:
            if kljuc in vrste:
                rezultat[kljuc] = bool(vrste[kljuc])
    return rezultat


def normaliziraj_opseg(opseg):
    return opseg if opseg in OPSEZI else "naslovnice"


def normaliziraj_domenu(domena):
    """Upisana domena ili URL -> goli host bez www (npr. ffos.unios.hr).

    Vlasnik smije upisati i puni URL (https://www.ffos.unios.hr/);
    bez normalizacije crawler bi gradio neispravan pocetni URL.
    """
    domena = str(domena or "").strip().lower()
    if "://" in domena:
        domena = domena.split("://", 1)[1]
    domena = domena.split("/")[0].split("?")[0].split("#")[0]
    domena = domena.split("@")[-1].split(":")[0].strip(".")
    if domena.startswith("www."):
        domena = domena[4:]
    return domena


def parsiraj_domene(tekst, naziv_datoteke=""):
    """Domene iz teksta, CSV-a ili JSON-a -> [(domena, kategorija)].

    Tekst: jedna domena po retku. CSV: stupac domena (ili prvi stupac),
    opcionalno kategorija; razdjelnik , ili ;. JSON: popis nizova,
    popis objekata {domena, kategorija} ili {"domene": [...]}.
    """
    tekst = (tekst or "").strip()
    if not tekst:
        return []
    je_json = naziv_datoteke.lower().endswith(".json") or tekst[0] in "[{"
    rezultat = []
    if je_json:
        podaci = json.loads(tekst)
        if isinstance(podaci, dict):
            podaci = podaci.get("domene") or podaci.get("domains") or []
        for stavka in podaci:
            if isinstance(stavka, dict):
                domena = (stavka.get("domena") or stavka.get("domain")
                          or stavka.get("domainname") or "")
                kategorija = stavka.get("kategorija") or "nepoznata"
            else:
                domena, kategorija = str(stavka), "nepoznata"
            if str(domena).strip():
                rezultat.append((normaliziraj_domenu(domena), str(kategorija)))
        return rezultat
    retci = [r for r in tekst.splitlines() if r.strip()]
    if retci and ("," in retci[0] or ";" in retci[0]):
        razdjelnik = ";" if ";" in retci[0] else ","
        citac = csv.reader(io.StringIO(tekst), delimiter=razdjelnik)
        zaglavlje = None
        for red in citac:
            if not red or not red[0].strip():
                continue
            if zaglavlje is None and red[0].strip().lower() in (
                    "domena", "domain", "domainname"):
                zaglavlje = [s.strip().lower() for s in red]
                continue
            if zaglavlje:
                zapis = dict(zip(zaglavlje, red))
                domena = (zapis.get("domena") or zapis.get("domain")
                          or zapis.get("domainname") or red[0])
                kategorija = zapis.get("kategorija") or "nepoznata"
            else:
                domena = red[0]
                kategorija = red[1] if len(red) > 1 else "nepoznata"
            rezultat.append((normaliziraj_domenu(domena),
                             kategorija.strip() or "nepoznata"))
        return rezultat
    return [(normaliziraj_domenu(r), "nepoznata") for r in retci
            if normaliziraj_domenu(r)]
STATUSI_POSLA = ("queued", "running", "paused", "done", "failed",
                 "blocked_robots", "skipped", "cancelled")


def _stranica(page, per_page):
    page = max(1, int(page or 1))
    per_page = min(200, max(1, int(per_page or 20)))
    return page, per_page


def _rezultat(items, total, page, per_page):
    return {"items": items, "total": total, "page": page,
            "per_page": per_page, "pages": max(1, math.ceil(total / per_page))}


def _popis(conn, sql, parametri, page, per_page):
    page, per_page = _stranica(page, per_page)
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM ({sql}) t", parametri)
        total = cur.fetchone()[0]
        cur.execute(sql + " LIMIT %s OFFSET %s",
                    (*parametri, per_page, (page - 1) * per_page))
        stupci = [d.name for d in cur.description]
        items = [dict(zip(stupci, red)) for red in cur.fetchall()]
    return _rezultat(items, total, page, per_page)


def _log(cur, actor, action, entity, entity_id, details=None):
    cur.execute(
        "INSERT INTO upravljanje_log (actor, action, entity, entity_id, details) "
        "VALUES (%s,%s,%s,%s,%s)",
        (actor, action, entity, entity_id,
         json.dumps(details) if details is not None else None))


def _jedan(conn, sql, parametri):
    with conn.cursor() as cur:
        cur.execute(sql, parametri)
        red = cur.fetchone()
        if not red:
            return None
        return dict(zip([d.name for d in cur.description], red))


# ---------------------------------------------------------------- valovi
def list_waves(conn, search="", status="", page=1, per_page=20):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("c.name ILIKE %s"); parametri.append(f"%{search}%")
    if status in STATUSI_VALA:
        uvjeti.append("c.status = %s"); parametri.append(status)
    sql = (
        "SELECT c.id, c.name, c.description, c.status, c.levels_crawling, "
        "c.thread_count, "
        "c.startdate, c.enddate, count(cd.id) AS poslovi, "
        "count(cd.id) FILTER (WHERE cd.status='done') AS gotovi, "
        "count(cd.id) FILTER (WHERE cd.status='running') AS u_tijeku, "
        "count(cd.id) FILTER (WHERE cd.status='queued') AS u_redu, "
        "count(cd.id) FILTER (WHERE cd.status='failed') AS pali "
        "FROM crawling c LEFT JOIN crawling_domain cd ON cd.crawling_id = c.id "
        f"WHERE {' AND '.join(uvjeti)} GROUP BY c.id ORDER BY c.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def create_wave(conn, name, levels=1, description=None, actor="sustav",
                vrste=None, snimke_opseg="naslovnice",
                lighthouse_opseg="naslovnice", w3c_opseg="naslovnice",
                preglednik_opseg="naslovnice",
                domene=None, niti=None,
                zadnja_razina_samo_poddomene=False):
    """Novo pobiranje (ADR 0019): razina zadano 1, vrste poslova zadano
    samo pobiranje, domene se odmah stavljaju u red."""
    vrste = normaliziraj_vrste(vrste)
    niti = normaliziraj_niti(niti)
    stupci = ", ".join(VRSTE_POSLOVA[k] for k in VRSTE_POSLOVA)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO crawling (name, description, startdate, levels_crawling, "
            "thread_count, "
            f"status, is_active, {stupci}, screenshot_scope, "
            "lighthouse_scope, w3c_scope, browser_security_scope, "
            "last_level_subdomains_only) "
            "VALUES (%s,%s,CURRENT_TIMESTAMP,%s,%s,'draft',FALSE,"
            + ",".join(["%s"] * (len(VRSTE_POSLOVA) + 5))
            + ") RETURNING id",
            (name, description, levels, niti,
             *(vrste[k] for k in VRSTE_POSLOVA),
             normaliziraj_opseg(snimke_opseg),
             normaliziraj_opseg(lighthouse_opseg),
             normaliziraj_opseg(w3c_opseg),
             normaliziraj_opseg(preglednik_opseg),
             bool(zadnja_razina_samo_poddomene)))
        wave_id = cur.fetchone()[0]
        _log(cur, actor, "create", "crawling", wave_id,
             {"name": name, "vrste": vrste, "niti": niti})
    conn.commit()
    rezultat = {"id": wave_id, "status": "draft", "vrste": vrste,
                "niti": niti}
    if domene:
        rezultat["uvoz"] = import_domains_parovi(
            conn, wave_id, domene, actor=actor)
    return rezultat


def kopiraj_wave(conn, wave_id, actor="sustav"):
    """Novi nacrt (ADR 0106): kopija pobiranja u statusu nacrt.

    Kopiraju se osnovni podaci/postavke (naziv s prefiksom "Kopija",
    opis, razine, broj niti, vrste poslova i opsezi) i početne
    domene s kategorijama. Podaci samog pobiranja (stranice,
    dokumenti, rezultati, otkrivene poddomene i aliasi) ne kopiraju
    se; nove domene kreću iz reda (queued)."""
    stupci = ", ".join(VRSTE_POSLOVA[k] for k in VRSTE_POSLOVA)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT name, description, levels_crawling, thread_count, "
            f"{stupci}, screenshot_scope, lighthouse_scope, w3c_scope, "
            "browser_security_scope, last_level_subdomains_only "
            "FROM crawling WHERE id = %s", (wave_id,))
        red = cur.fetchone()
        if not red:
            raise ValueError("pobiranje ne postoji")
        naziv = ("Kopija " + red[0])[:100]
        cur.execute(
            "INSERT INTO crawling (name, description, startdate, "
            "levels_crawling, thread_count, status, is_active, "
            f"{stupci}, screenshot_scope, lighthouse_scope, w3c_scope, "
            "browser_security_scope, last_level_subdomains_only) "
            "VALUES (%s,%s,CURRENT_TIMESTAMP,%s,%s,'draft',FALSE,"
            + ",".join(["%s"] * (len(VRSTE_POSLOVA) + 5))
            + ") RETURNING id",
            (naziv, red[1], red[2], red[3], *red[4:]))
        novi_id = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO crawling_domain (domain_history_id, crawling_id, "
            "realurl, normalized_host, domain_type, tld, status, source, "
            "category_id, priority, is_subdomain) "
            "SELECT domain_history_id, %s, realurl, normalized_host, "
            "domain_type, tld, 'queued', 'kopija', category_id, priority, "
            "FALSE FROM crawling_domain WHERE crawling_id = %s "
            "AND is_subdomain = FALSE AND alias_of_id IS NULL",
            (novi_id, wave_id))
        domena = cur.rowcount
        _log(cur, actor, "kopija_nacrt", "crawling", novi_id,
             {"izvor_id": wave_id, "name": naziv, "domena": domena})
    conn.commit()
    return {"id": novi_id, "status": "draft", "name": naziv,
            "domena": domena}


def obrisi_domenu_iz_nacrta(conn, wave_id, job_id, actor="sustav"):
    """Brisanje pojedine početne domene s pobiranja u nacrtu
    (ADR 0106); izvan nacrta domena se ne briše."""
    with conn.cursor() as cur:
        if _status_pobiranja(cur, wave_id) != "draft":
            raise ValueError("domena se može obrisati samo dok je "
                             "pobiranje u statusu nacrt")
        cur.execute(
            "DELETE FROM crawling_domain WHERE id = %s "
            "AND crawling_id = %s AND is_subdomain = FALSE",
            (job_id, wave_id))
        if not cur.rowcount:
            raise ValueError("domena ne postoji na ovom pobiranju")
        _log(cur, actor, "obrisi_domenu", "crawling", wave_id,
             {"crawling_domain_id": job_id})
    conn.commit()
    return {"id": wave_id, "obrisano": 1}


STATUSI_UREDANJA = ("draft", "paused")


def provjeri_uredanje(status):
    """Podaci pobiranja mijenjaju se samo kad je zaustavljeno (pauzirano)
    ili u nacrtu; aktivno i završeno ne (odluka vlasnika 2026-12-31)."""
    if status not in STATUSI_UREDANJA:
        raise ValueError("podaci pobiranja mogu se mijenjati samo kad je "
                         "pauzirano ili u nacrtu; prvo ga pauzirajte")


def _status_pobiranja(cur, wave_id):
    cur.execute("SELECT status FROM crawling WHERE id = %s", (wave_id,))
    red = cur.fetchone()
    if not red:
        raise ValueError("pobiranje ne postoji")
    return red[0]



def _nadopuni_red_stranica(cur, wave_id):
    """Proširenje opsega/vrste u uređivanju nadopunjava page_job red
    za već pobrane stranice u opsegu (ADR 0118); trigger stvara
    poslove samo za nove stranice u opsegu."""
    cur.execute(
        "INSERT INTO page_job(kind, page_id, crawling_id) "
        "SELECT k, p.id, cd.crawling_id FROM page p "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "CROSS JOIN unnest(ARRAY['snimke','lighthouse']) k "
        "WHERE cd.crawling_id = %s AND p.status_code = 200 "
        "AND p.robots_allowed AND CASE k "
        "WHEN 'snimke' THEN c.job_screenshots "
        "AND (c.screenshot_scope = 'sve' OR p.level = 1) "
        "ELSE c.job_lighthouse "
        "AND (c.lighthouse_scope = 'sve' OR p.level = 1) END "
        "ON CONFLICT (kind, page_id) DO NOTHING", (wave_id,))


def set_job_types(conn, wave_id, vrste, snimke_opseg="naslovnice",
                  lighthouse_opseg="naslovnice", w3c_opseg="naslovnice",
                  preglednik_opseg="naslovnice", actor="sustav",
                  zadnja_razina_samo_poddomene=False):
    """Naknadno uključivanje/isključivanje vrsta poslova pobiranja."""
    vrste = normaliziraj_vrste(vrste)
    with conn.cursor() as cur:
        provjeri_uredanje(_status_pobiranja(cur, wave_id))
    postavke = ", ".join(f"{VRSTE_POSLOVA[k]} = %s" for k in VRSTE_POSLOVA)
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE crawling SET {postavke}, screenshot_scope = %s, "
            "lighthouse_scope = %s, w3c_scope = %s, "
            "browser_security_scope = %s, "
            "last_level_subdomains_only = %s WHERE id = %s",
            (*(vrste[k] for k in VRSTE_POSLOVA),
             normaliziraj_opseg(snimke_opseg),
             normaliziraj_opseg(lighthouse_opseg),
             normaliziraj_opseg(w3c_opseg),
             normaliziraj_opseg(preglednik_opseg),
             bool(zadnja_razina_samo_poddomene), wave_id))
        _nadopuni_red_stranica(cur, wave_id)
        _log(cur, actor, "vrste_poslova", "crawling", wave_id,
             {"vrste": vrste})
        izmijenjeno = cur.rowcount
    conn.commit()
    return {"id": wave_id, "vrste": vrste, "izmijenjeno": izmijenjeno}


def uredi_wave(conn, wave_id, name, levels, description, vrste,
               snimke_opseg="naslovnice", lighthouse_opseg="naslovnice",
               w3c_opseg="naslovnice", preglednik_opseg="naslovnice",
               actor="sustav", niti=None,
               zadnja_razina_samo_poddomene=False):
    """Promjena podataka pobiranja (naziv, opis, razine, vrste poslova i
    opsezi) u jednoj izmjeni; samo pauzirano ili nacrt (ADR 0021)."""
    name = (name or "").strip()
    if not name:
        raise ValueError("naziv pobiranja ne smije biti prazan")
    levels = max(1, min(6, int(levels or 1)))
    niti = normaliziraj_niti(niti)
    vrste = normaliziraj_vrste(vrste)
    postavke = ", ".join(f"{VRSTE_POSLOVA[k]} = %s" for k in VRSTE_POSLOVA)
    with conn.cursor() as cur:
        provjeri_uredanje(_status_pobiranja(cur, wave_id))
        cur.execute(
            "UPDATE crawling SET name = %s, description = %s, "
            f"levels_crawling = %s, thread_count = %s, {postavke}, "
            "screenshot_scope = %s, "
            "lighthouse_scope = %s, w3c_scope = %s, "
            "browser_security_scope = %s, "
            "last_level_subdomains_only = %s WHERE id = %s",
            (name, description or None, levels, niti,
             *(vrste[k] for k in VRSTE_POSLOVA),
             normaliziraj_opseg(snimke_opseg),
             normaliziraj_opseg(lighthouse_opseg),
             normaliziraj_opseg(w3c_opseg),
             normaliziraj_opseg(preglednik_opseg),
             bool(zadnja_razina_samo_poddomene), wave_id))
        _nadopuni_red_stranica(cur, wave_id)
        _log(cur, actor, "uredi", "crawling", wave_id,
             {"name": name, "razine": levels, "vrste": vrste, "niti": niti})
        izmijenjeno = cur.rowcount
    conn.commit()
    return {"id": wave_id, "izmijenjeno": izmijenjeno}


def update_wave(conn, wave_id, name=None, levels=None, description=None,
                actor="sustav", niti=None):
    with conn.cursor() as cur:
        provjeri_uredanje(_status_pobiranja(cur, wave_id))
    polja, parametri = [], []
    if niti is not None:
        niti = normaliziraj_niti(niti)
    for stupac, vrijednost in (("name", name), ("levels_crawling", levels),
                               ("description", description),
                               ("thread_count", niti)):
        if vrijednost is not None:
            polja.append(f"{stupac} = %s"); parametri.append(vrijednost)
    if not polja:
        return {"id": wave_id, "izmijenjeno": 0}
    with conn.cursor() as cur:
        cur.execute(f"UPDATE crawling SET {', '.join(polja)} WHERE id = %s",
                    (*parametri, wave_id))
        _log(cur, actor, "update", "crawling", wave_id)
        izmijenjeno = cur.rowcount
    conn.commit()
    return {"id": wave_id, "izmijenjeno": izmijenjeno}


NAPOMENA_PREKINUTA = "Obrada domene prekinuta od strane čovjeka."


def set_wave_status(conn, wave_id, status, actor="sustav"):
    """Pokretanje/pauza/završetak pobiranja (ADR 0114, 0116).

    Pauza zaustavlja sve vrste poslova (workeri provjeravaju status
    pobiranja). Završi je moguće samo na pauziranom pobiranju: čovjek
    prvo pauzira, pa odluči završiti. Završetak svim neodrađenim
    domenama (queued/running/paused) stavlja datum završetka, status
    cancelled i napomenu da je obrada domene prekinuta od strane
    čovjeka; nije greška i ne ponavlja se (ADR 0105).
    Jednom završeno pobiranje ne može se više pokrenuti ni
    mijenjati status (ADR 0116): za novu provjeru radi se Novi
    nacrt (kopija) i on se pokreće; promjene će se pratiti
    između dvaju pobiranja."""
    if status not in STATUSI_VALA:
        raise ValueError(f"nepoznat status vala: {status}")
    prekinuto = 0
    with conn.cursor() as cur:
        cur.execute("SELECT status FROM crawling WHERE id = %s",
                    (wave_id,))
        red = cur.fetchone()
        if not red:
            raise ValueError(f"pobiranje {wave_id} ne postoji")
        if red[0] == "done":
            raise ValueError(
                "Završeno pobiranje ne može se više pokrenuti; "
                "napravite Novi nacrt i pokrenite njega.")
        if status == "done" and red[0] != "paused":
            raise ValueError(
                "Završi je moguće samo na pauziranom pobiranju "
                f"(trenutačni status: {red[0]}); prvo pauzirajte.")
        cur.execute(
            "UPDATE crawling SET status = %s, is_active = %s, "
            "enddate = CASE WHEN %s = 'done' THEN CURRENT_TIMESTAMP "
            "WHEN %s = 'active' THEN NULL ELSE enddate END WHERE id = %s",
            (status, status == "active", status, status, wave_id))
        if status == "paused":
            cur.execute(
                "UPDATE crawling_domain SET status = 'paused' "
                "WHERE crawling_id = %s AND status = 'running'", (wave_id,))
        if status == "active":
            cur.execute(
                "UPDATE crawling_domain SET status = 'queued', locked_by = NULL, "
                "locked_at = NULL WHERE crawling_id = %s AND status = 'paused'",
                (wave_id,))
        if status == "done":
            cur.execute(
                "UPDATE crawling_domain SET status = 'cancelled', "
                "enddate = CURRENT_TIMESTAMP, locked_by = NULL, "
                "locked_at = NULL, remarks = CASE "
                "WHEN remarks IS NULL OR remarks = '' THEN %s "
                "WHEN remarks LIKE '%%' || %s || '%%' THEN remarks "
                "ELSE remarks || ' | ' || %s END "
                "WHERE crawling_id = %s "
                "AND status IN ('queued', 'running', 'paused')",
                (NAPOMENA_PREKINUTA, NAPOMENA_PREKINUTA,
                 NAPOMENA_PREKINUTA, wave_id))
            prekinuto = cur.rowcount
        _log(cur, actor, f"status:{status}", "crawling", wave_id,
             {"prekinuto_domena": prekinuto} if status == "done" else None)
    conn.commit()
    return {"id": wave_id, "status": status, "prekinuto_domena": prekinuto}


# Preostali poslovi i datum zadnjeg posla po vrsti (ADR 0044, 0105).
# Uvjeti prate workere pojedine vrste: pobiranje čeka i pojedinačno
# pauziran posao, OCR samo nepokušane dokumente i slike (zabilježena
# greška završna je i ne blokira), snimke/Lighthouse queued/running,
# tehnologije završenu domenu bez provjere, W3C stranicu bez rezultata.
_UPITI_ZAVRSETKA = {
    "pobiranje": (
        "SELECT count(*) FROM crawling_domain cd WHERE cd.crawling_id = %s "
        "AND cd.status IN ('queued','running','paused')",
        "SELECT max(cd.enddate) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    "embedding": (
        # Red embedding_job (ADR 0093); zavrsna greska ne blokira
        # zavrsetak, ali ostaje vidljiva na ploci kao greska.
        "SELECT count(*) FROM embedding_job "
        "WHERE crawling_id = %s AND status IN ('queued','running')",
        "SELECT max(tc.embedded_at) FROM text_chunk tc "
        "LEFT JOIN page p ON p.id = tc.page_id "
        "LEFT JOIN document_text dt ON dt.id = tc.document_text_id "
        "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
        "WHERE p.crawling_domain_id IN "
        "(SELECT id FROM crawling_domain WHERE crawling_id = %s) "
        "OR pr.crawling_domain_id IN "
        "(SELECT id FROM crawling_domain WHERE crawling_id = %s)"),
    "ocr": (
        "SELECT count(*) FROM page_resource pr "
        "JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id "
        "WHERE cd.crawling_id = %s AND (pr.is_document OR "
        "(pr.mime_type LIKE 'image/%%' AND "
        "coalesce(pr.file_size_bytes, 0) > 20000)) "
        "AND NOT EXISTS (SELECT 1 FROM document_text dt WHERE "
        "dt.page_resource_id = pr.id AND dt.status = 'done' "
        "AND coalesce(dt.char_count, 0) > 20) "
        "AND pr.ocr_checked_at IS NULL",
        "SELECT max(pr.ocr_checked_at) FROM page_resource pr "
        "JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    "snimke": (
        "SELECT count(*) FROM page_job j "
        "JOIN page p ON p.id = j.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "WHERE cd.crawling_id = %s AND j.kind = 'snimke' "
        "AND j.status IN ('queued','running') "
        "AND p.status_code = 200 AND p.robots_allowed "
        "AND (c.screenshot_scope = 'sve' OR p.level = 1)",
        "SELECT max(s.ts) FROM praprod_snimka s "
        "JOIN page p ON p.id = s.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    "lighthouse": (
        "SELECT count(*) FROM page_job j "
        "JOIN page p ON p.id = j.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "WHERE cd.crawling_id = %s AND j.kind = 'lighthouse' "
        "AND j.status IN ('queued','running') "
        "AND p.status_code = 200 AND p.robots_allowed "
        "AND (c.lighthouse_scope = 'sve' OR p.level = 1)",
        "SELECT max(s.ts) FROM praprod_lighthouse s "
        "JOIN page p ON p.id = s.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    "tehnologije": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.technologies_checked_at IS NULL OR "
        "cd.technologies_checked_at < cd.enddate)",
        "SELECT max(cd.technologies_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    "w3c": (
        "SELECT count(*) FROM page p "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "WHERE cd.crawling_id = %s AND p.status_code = 200 "
        "AND p.html_local_path IS NOT NULL "
        "AND (c.w3c_scope = 'sve' OR p.level = 1) "
        "AND NOT EXISTS (SELECT 1 FROM page_w3c_result r "
        "WHERE r.page_id = p.id)",
        "SELECT max(r.checked_at) FROM page_w3c_result r "
        "JOIN page p ON p.id = r.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    "postkvantna": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND NOT EXISTS "
        "(SELECT 1 FROM domain_pq_tls q "
        "WHERE q.crawling_domain_id = cd.id)",
        "SELECT max(q.measured_at) FROM domain_pq_tls q "
        "JOIN crawling_domain cd ON cd.id = q.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    # Dodatne analize (ADR 0100): završena domena bez provjere vrste.
    "semantika": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.semantics_checked_at IS NULL OR "
        "cd.semantics_checked_at < cd.enddate)",
        "SELECT max(cd.semantics_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    "sigurnost": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.security_checked_at IS NULL OR "
        "cd.security_checked_at < cd.enddate)",
        "SELECT max(cd.security_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    "graf": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.link_graph_checked_at IS NULL OR "
        "cd.link_graph_checked_at < cd.enddate)",
        "SELECT max(cd.link_graph_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    # Spremnost za AI (ADR 0124): kao ostale dodatne analize.
    "ai": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.ai_readiness_checked_at IS NULL OR "
        "cd.ai_readiness_checked_at < cd.enddate)",
        "SELECT max(cd.ai_readiness_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    # Skeniranje portova (ADR 0109): bez ponovne provjere; čeka
    # domena koja još nije provjerena (queued/running domenu drži
    # vrsta pobiranja, ovdje se broji da pobiranje ne završi prije).
    "portovi": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.alias_of_id IS NULL AND "
        "cd.ports_checked_at IS NULL",
        "SELECT max(cd.ports_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    # Sigurnost preglednika (ADR 0112): neprovjerena stranica u
    # opsegu (naslovnice / sve), bez ponovne provjere.
    "preglednik": (
        "SELECT count(*) FROM page p "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "WHERE cd.crawling_id = %s AND cd.alias_of_id IS NULL "
        "AND p.status_code = 200 AND p.robots_allowed "
        "AND (c.browser_security_scope = 'sve' OR p.level = 1) "
        "AND NOT EXISTS (SELECT 1 FROM page_browser_security s "
        "WHERE s.page_id = p.id)",
        "SELECT max(s.checked_at) FROM page_browser_security s "
        "JOIN crawling_domain cd ON cd.id = s.crawling_domain_id "
        "WHERE cd.crawling_id = %s"),
    # Održivost i performanse (ADR 0126): kao dodatne analize.
    "odrzivost": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.status = 'done' AND "
        "(cd.green_checked_at IS NULL OR "
        "cd.green_checked_at < cd.enddate)",
        "SELECT max(cd.green_checked_at) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s"),
    # Mrežna i DNS infrastruktura (ADR 0125): neprovjerena domena.
    "mrezna": (
        "SELECT count(*) FROM crawling_domain cd "
        "WHERE cd.crawling_id = %s AND cd.alias_of_id IS NULL "
        "AND cd.network_dns_checked_at IS NULL",
        "SELECT max(cd.network_dns_checked_at) "
        "FROM crawling_domain cd WHERE cd.crawling_id = %s"),
}


def _stanje_zavrsetka(cur, wave_id, vrste):
    """(preostalo po uključenoj vrsti, datum zadnjeg posla uključenih vrsta)."""
    preostalo, zadnji = {}, None
    for kljuc in VRSTE_POSLOVA:
        if not vrste.get(kljuc):
            continue
        upit_ceka, upit_zadnji = _UPITI_ZAVRSETKA[kljuc]
        parametri = (wave_id,) * upit_ceka.count("%s")
        cur.execute(upit_ceka, parametri)
        preostalo[kljuc] = int(cur.fetchone()[0] or 0)
        cur.execute(upit_zadnji, (wave_id,) * upit_zadnji.count("%s"))
        vrijeme = cur.fetchone()[0]
        if vrijeme is not None and (zadnji is None or vrijeme > zadnji):
            zadnji = vrijeme
    return preostalo, zadnji


def zavrsi_gotova_pobiranja(conn, actor="sustav"):
    """Aktivno pobiranje bez preostalih zadanih poslova -> završeno (ADR 0044).

    Zadani su samo poslovi uključenih vrsta pobiranja. Prazno pobiranje
    (bez domena) ne završava samo od sebe: vlasnik ga tek može puniti.
    Datum završetka je datum zadnjeg posla uključenih vrsta, ne trenutak
    provjere; bez ijednog zabilježenog posla uzima se trenutak provjere.
    Pauzirano i nacrt se ne diraju. Vraća popis završenih pobiranja.
    """
    stupci = ", ".join(VRSTE_POSLOVA[k] for k in VRSTE_POSLOVA)
    zavrsena = []
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT id, name, {stupci} FROM crawling "
            "WHERE status = 'active' AND EXISTS (SELECT 1 FROM "
            "crawling_domain cd WHERE cd.crawling_id = crawling.id) "
            "ORDER BY id")
        aktivna = cur.fetchall()
        for red in aktivna:
            wave_id, naziv = red[0], red[1]
            vrste = {k: bool(red[2 + i])
                     for i, k in enumerate(VRSTE_POSLOVA)}
            preostalo, zadnji = _stanje_zavrsetka(cur, wave_id, vrste)
            if sum(preostalo.values()):
                continue
            cur.execute(
                "UPDATE crawling SET status = 'done', is_active = FALSE, "
                "enddate = COALESCE(%s, CURRENT_TIMESTAMP) "
                "WHERE id = %s AND status = 'active'",
                (zadnji, wave_id))
            if cur.rowcount:
                _log(cur, actor, "status:done:auto", "crawling", wave_id,
                     {"zadnji_posao": zadnji.isoformat() if zadnji else None,
                      "vrste": vrste})
                zavrsena.append({"id": wave_id, "name": naziv,
                                 "zadnji_posao": zadnji})
    conn.commit()
    return zavrsena

STATUSI_BRISANJA = ("draft", "paused", "done")


PODACI_DIR = os.environ.get("PODACI_DIR", "/opt/praprod/podaci")
SNIMKE_DIR = os.environ.get("SNIMKE_DIR", "/opt/praprod/snimke")


def putanja_za_brisanje(putanja):
    """Puna putanja datoteke za brisanje ili None ako nije sigurna.

    HTML/resursi zapisani su apsolutno ispod PODACI_DIR, a snimke
    relativno (npr. "2026-12-31/stranica-1.jpg") ispod SNIMKE_DIR.
    Prije su relativne snimke preskakane pa su ostajale na disku.
    """
    if not putanja:
        return None
    # relativna putanja uvijek je snimka ispod SNIMKE_DIR
    baze = (PODACI_DIR, SNIMKE_DIR) if os.path.isabs(putanja) \
        else (SNIMKE_DIR,)
    for baza in baze:
        baza_real = os.path.realpath(baza)
        puna = os.path.realpath(os.path.join(baza_real, putanja))
        if puna.startswith(baza_real + os.sep):
            return puna
    return None


def provjeri_brisanje(status, naziv, potvrda):
    """Aktivno pobiranje ne može se brisati; potvrda je točan naziv."""
    if status not in STATUSI_BRISANJA:
        raise ValueError("aktivno pobiranje ne može se brisati; "
                         "prvo ga pauzirajte ili završite")
    if (potvrda or "").strip() != (naziv or "").strip():
        raise ValueError("potvrda ne odgovara nazivu pobiranja")


def provjeri_brisanje_pobiranja(conn, wave_id, potvrda):
    """Brza provjera prije asinkronog brisanja (ADR 0035); vraca naziv.

    Pogreska (aktivno pobiranje, kriva potvrda) javlja se odmah u
    zahtjevu, a samo brisanje velikog pobiranja traje minutama i radi
    u pozadini, da zahtjev ne padne na proxy timeoutu (504)."""
    with conn.cursor() as cur:
        cur.execute("SELECT name, status FROM crawling WHERE id = %s",
                    (wave_id,))
        red = cur.fetchone()
    if not red:
        raise ValueError("pobiranje ne postoji")
    naziv, status = red
    provjeri_brisanje(status, naziv, potvrda)
    return naziv


VELICINA_SERIJE_BRISANJA = 5000

_TABLICE_STRANICE = (
    "page_digital_continuity_security", "page_lighthouse_result",
    "page_network_http_telemetry", "page_seo_content_analysis",
    "page_ssl_cert_details", "page_technical_metrics",
    "page_visual_gestalt_analysis", "page_w3c_error",
    "page_w3c_result", "external_link", "page_link", "page_job",
    "page_browser_security", "praprod_lighthouse",
    "praprod_snapshot", "praprod_snimka", "document_page")


def _obrisi_datoteke_bez_reference(conn, putanje):
    """Fizicki ukloni datoteke serije bez preostale reference."""
    if not putanje:
        return 0
    popis = list(putanje)
    preostale = set()
    with conn.cursor() as cur:
        for sql in (
                "SELECT html_local_path FROM page "
                "WHERE html_local_path = ANY(%s)",
                "SELECT screenshot_path FROM page "
                "WHERE screenshot_path = ANY(%s)",
                "SELECT local_path FROM page_resource "
                "WHERE local_path = ANY(%s)",
                "SELECT local_path FROM crawling_document "
                "WHERE local_path = ANY(%s)",
                "SELECT datoteka FROM praprod_snimka "
                "WHERE datoteka = ANY(%s)"):
            cur.execute(sql, (popis,))
            preostale |= {r[0] for r in cur.fetchall() if r[0]}
    obrisano = 0
    for putanja in putanje - preostale:
        puna = putanja_za_brisanje(putanja)
        if puna:
            try:
                os.remove(puna)
                obrisano += 1
            except FileNotFoundError:
                pass
    return obrisano


def delete_wave(conn, wave_id, potvrda, actor="sustav"):
    """Brise pobiranje u serijama s commitom po seriji (ADR 0130).

    Prije se sve brisalo jednom transakcijom uz ucitavanje svih
    ID-eva u memoriju i OR uvjete preko stupaca, sto je na velikom
    pobiranju skeniralo cijele tablice satima. Sada: serije od
    VELICINA_SERIJE_BRISANJA stranica, svaki stupac zasebnim
    indeksiranim upitom, commit i brisanje datoteka serije nakon
    svake serije. Datoteke su content-addressed i mogu biti
    dijeljene; uklanjaju se samo bez preostale reference.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT name, status FROM crawling WHERE id = %s",
                    (wave_id,))
        red = cur.fetchone()
        if not red:
            raise ValueError("pobiranje ne postoji")
        naziv, status = red
        provjeri_brisanje(status, naziv, potvrda)
        cur.execute("SELECT count(*) FROM crawling_domain "
                    "WHERE crawling_id = %s", (wave_id,))
        poslova = cur.fetchone()[0]
    conn.commit()
    zbroj = {"stranice": 0, "resursi": 0, "dokumenti": 0,
             "chunkovi": 0, "tvrdnje": 0, "datoteke": 0}
    while True:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT p.id, p.html_local_path, p.screenshot_path "
                "FROM page p JOIN crawling_domain cd "
                "ON cd.id = p.crawling_domain_id "
                "WHERE cd.crawling_id = %s ORDER BY p.id LIMIT %s",
                (wave_id, VELICINA_SERIJE_BRISANJA))
            stranice = cur.fetchall()
            if not stranice:
                break
            page_ids = [r[0] for r in stranice]
            putanje = {r[1] for r in stranice if r[1]} | \
                {r[2] for r in stranice if r[2]}
            cur.execute("SELECT id, local_path FROM page_resource "
                        "WHERE page_id = ANY(%s)", (page_ids,))
            resursi = cur.fetchall()
            resource_ids = [r[0] for r in resursi]
            putanje |= {r[1] for r in resursi if r[1]}
            cur.execute("SELECT datoteka FROM praprod_snimka "
                        "WHERE page_id = ANY(%s) AND datoteka <> ''",
                        (page_ids,))
            putanje |= {r[0] for r in cur.fetchall()}
            doc_ids = []
            if resource_ids:
                cur.execute("SELECT id FROM document_text "
                            "WHERE page_resource_id = ANY(%s)",
                            (resource_ids,))
                doc_ids = [r[0] for r in cur.fetchall()]
            chunk_ids = []
            cur.execute("SELECT id FROM text_chunk "
                        "WHERE page_id = ANY(%s)", (page_ids,))
            chunk_ids += [r[0] for r in cur.fetchall()]
            if doc_ids:
                cur.execute("SELECT id FROM text_chunk "
                            "WHERE document_text_id = ANY(%s)",
                            (doc_ids,))
                chunk_ids += [r[0] for r in cur.fetchall()]
            # Dokazi tvrdnji: svaki stupac zasebno (bez OR skeniranja).
            for stupac, ids in (("page_id", page_ids),
                                ("document_text_id", doc_ids),
                                ("text_chunk_id", chunk_ids)):
                if ids:
                    cur.execute(
                        f"DELETE FROM claim_evidence "
                        f"WHERE {stupac} = ANY(%s)", (ids,))
            if chunk_ids:
                cur.execute("DELETE FROM embedding_job "
                            "WHERE text_chunk_id = ANY(%s)",
                            (chunk_ids,))
            cur.execute("DELETE FROM text_chunk WHERE page_id = ANY(%s)",
                        (page_ids,))
            zbroj["chunkovi"] += cur.rowcount
            if doc_ids:
                cur.execute("DELETE FROM text_chunk "
                            "WHERE document_text_id = ANY(%s)",
                            (doc_ids,))
                zbroj["chunkovi"] += cur.rowcount
                cur.execute("DELETE FROM document_text "
                            "WHERE id = ANY(%s)", (doc_ids,))
                zbroj["dokumenti"] += cur.rowcount
            for tablica in _TABLICE_STRANICE:
                cur.execute(f"DELETE FROM {tablica} "
                            "WHERE page_id = ANY(%s)", (page_ids,))
            cur.execute("DELETE FROM page_resource "
                        "WHERE page_id = ANY(%s)", (page_ids,))
            zbroj["resursi"] += cur.rowcount
            cur.execute("DELETE FROM page WHERE id = ANY(%s)",
                        (page_ids,))
            zbroj["stranice"] += cur.rowcount
        conn.commit()
        zbroj["datoteke"] += _obrisi_datoteke_bez_reference(
            conn, putanje)
    # Ostaci na razini pobiranja i domena, takodjer u serijama.
    with conn.cursor() as cur:
        cur.execute("SELECT local_path FROM crawling_document "
                    "WHERE crawling_id = %s AND local_path IS NOT NULL",
                    (wave_id,))
        putanje_dokumenata = {r[0] for r in cur.fetchall()}
        cur.execute("DELETE FROM claim_evidence WHERE claim_id IN "
                    "(SELECT id FROM claim WHERE crawling_id = %s)",
                    (wave_id,))
        cur.execute("DELETE FROM claim_answer WHERE claim_id IN "
                    "(SELECT id FROM claim WHERE crawling_id = %s)",
                    (wave_id,))
        cur.execute("DELETE FROM claim WHERE crawling_id = %s",
                    (wave_id,))
        zbroj["tvrdnje"] = cur.rowcount
        cur.execute("DELETE FROM embedding_job WHERE crawling_id = %s",
                    (wave_id,))
        cur.execute("DELETE FROM page_job WHERE crawling_id = %s",
                    (wave_id,))
        cur.execute("DELETE FROM domain_link_edge "
                    "WHERE crawling_id = %s", (wave_id,))
        cur.execute("DELETE FROM crawling_document "
                    "WHERE crawling_id = %s", (wave_id,))
    conn.commit()
    zbroj["datoteke"] += _obrisi_datoteke_bez_reference(
        conn, putanje_dokumenata)
    while True:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM crawling_domain WHERE id IN "
                "(SELECT id FROM crawling_domain "
                "WHERE crawling_id = %s ORDER BY id LIMIT %s)",
                (wave_id, VELICINA_SERIJE_BRISANJA))
            obrisano = cur.rowcount
        conn.commit()
        if not obrisano:
            break
    with conn.cursor() as cur:
        _log(cur, actor, "delete", "crawling", wave_id,
             {"name": naziv, "status": status, "poslovi": poslova,
              **zbroj})
        cur.execute("DELETE FROM crawling WHERE id = %s", (wave_id,))
    conn.commit()
    return {"id": wave_id, "name": naziv, "poslovi": poslova, **zbroj}



# ---------------------------------------------------------------- domene
def list_domains(conn, search="", category="", source="", page=1, per_page=20,
                 wave_id=None):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("d.domainname ILIKE %s"); parametri.append(f"%{search}%")
    if category:
        uvjeti.append("kat.code = %s"); parametri.append(category)
    if source:
        uvjeti.append("d.source = %s"); parametri.append(source)
    if wave_id:
        uvjeti.append("cd.crawling_id = %s"); parametri.append(wave_id)
    sql = (
        "SELECT d.id, d.domainname, d.source AS izvor, kat.code AS kategorija, "
        "count(DISTINCT cd.id) AS poslovi, max(cd.enddate) AS zadnje_pobiranje "
        "FROM domains d "
        "LEFT JOIN domain_history dh ON dh.domain_id = d.id "
        "LEFT JOIN crawling_domain cd ON cd.domain_history_id = dh.id "
        "LEFT JOIN domain_category kat ON kat.id = cd.category_id "
        f"WHERE {' AND '.join(uvjeti)} GROUP BY d.id, d.source, kat.code "
        "ORDER BY d.domainname")
    return _popis(conn, sql, parametri, page, per_page)


def import_domains(conn, wave_id, domain_names, category="nepoznata",
                   source="uvoz", actor="sustav"):
    return import_domains_parovi(
        conn, wave_id, [(d, category) for d in domain_names],
        source=source, actor=actor)


def import_domains_parovi(conn, wave_id, parovi, source="uvoz",
                          actor="sustav"):
    """Uvoz (domena, kategorija) parova: svaka domena postaje posao."""
    uvezeno = preskoceno = 0
    with conn.cursor() as cur:
        for sirovo, category in parovi:
            domena = normaliziraj_domenu(sirovo)
            if not domena or "." not in domena:
                preskoceno += 1
                continue
            cur.execute(
                "INSERT INTO domains (domainname) VALUES (%s) "
                "ON CONFLICT (domainname) DO UPDATE SET domainname = EXCLUDED.domainname "
                "RETURNING id", (domena,))
            domain_id = cur.fetchone()[0]
            cur.execute(
                "SELECT id FROM domain_history WHERE domain_id = %s "
                "ORDER BY date_obtained DESC, id DESC LIMIT 1", (domain_id,))
            red = cur.fetchone()
            if red:
                dh_id = red[0]
            else:
                cur.execute(
                    "INSERT INTO domain_history (domain_id, date_obtained) "
                    "VALUES (%s, CURRENT_DATE) RETURNING id", (domain_id,))
                dh_id = cur.fetchone()[0]
            # Normalizacija bez www + poznati aliasi (ADR 0065).
            cur.execute(
                "SELECT id FROM crawling_domain WHERE crawling_id = %s "
                "AND alias_of_id IS NULL AND (normalized_host = %s OR "
                "(domain_history_id = %s AND is_subdomain = FALSE)) "
                "UNION SELECT crawling_domain_id "
                "FROM crawling_domain_alias WHERE crawling_id = %s "
                "AND alias_domain = %s LIMIT 1",
                (wave_id, domena, dh_id, wave_id, domena))
            if cur.fetchone():
                preskoceno += 1
                continue
            cur.execute(
                "INSERT INTO crawling_domain (domain_history_id, crawling_id, "
                "realurl, normalized_host, domain_type, tld, status, source, "
                "category_id) VALUES "
                "(%s,%s,%s,%s,'free_hr','hr','queued',%s,"
                "(SELECT id FROM domain_category WHERE code = %s)) "
                "ON CONFLICT (crawling_id, normalized_host) "
                "WHERE alias_of_id IS NULL AND normalized_host IS NOT NULL "
                "DO NOTHING RETURNING id",
                (dh_id, wave_id, f"https://www.{domena}/", domena,
                 source, category))
            if cur.fetchone():
                uvezeno += 1
            else:
                preskoceno += 1
        _log(cur, actor, "import_domains", "crawling", wave_id,
             {"uvezeno": uvezeno, "preskoceno": preskoceno})
    conn.commit()
    return {"uvezeno": uvezeno, "preskoceno": preskoceno}


# ---------------------------------------------------------------- red poslova
def list_jobs(conn, search="", status="", wave_id=None, category="", wave_id_not=None,
              page=1, per_page=20, wave_status="", samo_pocetne=False):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("d.domainname ILIKE %s"); parametri.append(f"%{search}%")
    if status in STATUSI_POSLA:
        uvjeti.append("cd.status = %s"); parametri.append(status)
    if wave_id:
        uvjeti.append("cd.crawling_id = %s"); parametri.append(wave_id)
    if category:
        uvjeti.append("kat.code = %s"); parametri.append(category)
    if wave_status in STATUSI_VALA:
        uvjeti.append("c.status = %s"); parametri.append(wave_status)
    if wave_id_not:
        uvjeti.append("cd.crawling_id <> %s"); parametri.append(wave_id_not)
    if samo_pocetne:
        uvjeti.append("cd.is_subdomain = FALSE AND cd.alias_of_id IS NULL")
    sql = (
        "SELECT cd.id, cd.crawling_id, c.name AS val, c.status AS val_status, "
        "d.domainname, cd.realurl, "
        "cd.status, cd.source, cd.priority, cd.attempts, cd.locked_by, "
        "cd.locked_at, cd.startdate, cd.enddate, cd.last_error, "
        "cd.dns_attempts, cd.dns_next_attempt_at, cd.dns_last_error, "
        "kat.code AS kategorija, cd.is_subdomain, "
        "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id) AS stranice, "
        "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id "
        " AND p.is_crawled) AS stranice_gotove, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id) AS resursi, "
        "(SELECT count(*) FROM page_resource r WHERE r.crawling_domain_id = cd.id "
        " AND r.is_document) AS dokumenti "
        "FROM crawling_domain cd "
        "JOIN crawling c ON c.id = cd.crawling_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        "LEFT JOIN domain_category kat ON kat.id = cd.category_id "
        f"WHERE {' AND '.join(uvjeti)} "
        "ORDER BY cd.priority DESC, cd.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def set_job_status(conn, job_id, status, actor="sustav"):
    """Pauza/nastavak/otkazivanje/ponovni pokušaj posla iz sučelja."""
    if status not in ("queued", "paused", "cancelled", "skipped"):
        raise ValueError(f"status se iz sučelja ne postavlja: {status}")
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE crawling_domain SET "
            # Ručni nastavak završne DNS greške resetira brojač
            # (ADR 0122); pauzirana odgoda zadržava pokušaje.
            "dns_attempts = CASE WHEN %s = 'queued' "
            "AND status = 'failed' THEN 0 ELSE dns_attempts END, "
            "dns_first_failed_at = CASE WHEN %s = 'queued' "
            "AND status = 'failed' THEN NULL "
            "ELSE dns_first_failed_at END, "
            "dns_next_attempt_at = CASE WHEN %s = 'queued' "
            "AND status = 'failed' THEN NULL "
            "ELSE dns_next_attempt_at END, "
            "dns_last_error = CASE WHEN %s = 'queued' "
            "AND status = 'failed' THEN NULL ELSE dns_last_error END, "
            "queue_order = CASE WHEN %s = 'queued' THEN nextval("
            "'crawling_domain_queue_order_seq') ELSE queue_order END, "
            "status = %s, "
            "locked_by = CASE WHEN %s = 'queued' THEN NULL ELSE locked_by END, "
            "locked_at = CASE WHEN %s = 'queued' THEN NULL ELSE locked_at END, "
            "last_error = CASE WHEN %s = 'queued' THEN NULL ELSE last_error END "
            "WHERE id = %s",
            (status, status, status, status, status, status,
             status, status, status, job_id))
        _log(cur, actor, f"status:{status}", "crawling_domain", job_id)
        izmijenjeno = cur.rowcount
    conn.commit()
    return {"id": job_id, "status": status, "izmijenjeno": izmijenjeno}


def set_job_priority(conn, job_id, priority, actor="sustav"):
    with conn.cursor() as cur:
        cur.execute("UPDATE crawling_domain SET priority = %s WHERE id = %s",
                    (int(priority), job_id))
        _log(cur, actor, "priority", "crawling_domain", job_id,
             {"priority": int(priority)})
    conn.commit()
    return {"id": job_id, "priority": int(priority)}


def set_job_category(conn, job_id, category_code, actor="sustav"):
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE crawling_domain SET category_id = "
            "(SELECT id FROM domain_category WHERE code = %s) WHERE id = %s",
            (category_code, job_id))
        _log(cur, actor, "category", "crawling_domain", job_id,
             {"category": category_code})
    conn.commit()
    return {"id": job_id, "category": category_code}


def live_status(conn, wave_id=None):
    """Statusi uživo za nadzornu ploču sučelja."""
    with conn.cursor() as cur:
        def _po_statusu(val_status):
            cur.execute(
                "SELECT cd.status, count(*) FROM crawling_domain cd "
                "JOIN crawling c ON c.id=cd.crawling_id AND c.status=%s "
                "GROUP BY cd.status", (val_status,))
            return {r[0]: r[1] for r in cur.fetchall()}
        if wave_id:
            cur.execute("SELECT cd.status, count(*) FROM crawling_domain cd "
                        "WHERE cd.crawling_id=%s GROUP BY cd.status", (wave_id,))
            poslovi = {r[0]: r[1] for r in cur.fetchall()}
        else:
            poslovi = _po_statusu("active")
        pauzirano = _po_statusu("paused")
        gotovo = _po_statusu("done")
        cur.execute("SELECT status, count(*) FROM crawling GROUP BY status")
        valovi = {r[0]: r[1] for r in cur.fetchall()}
        cur.execute(
            "SELECT cd.id, d.domainname, cd.locked_by, cd.locked_at, "
            "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id "
            " AND p.is_crawled) AS gotove, "
            "(SELECT count(*) FROM page p WHERE p.crawling_domain_id = cd.id) AS ukupno "
            "FROM crawling_domain cd "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "JOIN crawling c ON c.id = cd.crawling_id "
            "WHERE cd.status = 'running' AND (%s::int IS NULL OR cd.crawling_id=%s) "
            "ORDER BY cd.locked_at", (wave_id, wave_id))
        stupci = [d.name for d in cur.description]
        u_tijeku = [dict(zip(stupci, r)) for r in cur.fetchall()]
        w = "cd.crawling_id=%s" if wave_id else "TRUE"
        wp = (wave_id,) if wave_id else ()
        cur.execute(
            "SELECT (SELECT count(*) FROM page p JOIN crawling_domain cd "
            f" ON cd.id=p.crawling_domain_id WHERE {w}) AS stranice, "
            "(SELECT count(*) FROM page_resource r JOIN crawling_domain cd "
            f" ON cd.id=r.crawling_domain_id WHERE {w}) AS resursi, "
            "(SELECT count(*) FROM page_resource r JOIN crawling_domain cd "
            f" ON cd.id=r.crawling_domain_id WHERE r.is_document AND {w}) AS dokumenti, "
            "(SELECT count(*) FROM document_text dt JOIN page_resource r "
            " ON r.id=dt.page_resource_id JOIN crawling_domain cd "
            f" ON cd.id=r.crawling_domain_id WHERE dt.status='done' AND {w}) AS dokumenti_tekst, "
            "(SELECT count(*) FROM text_chunk tc LEFT JOIN page p ON p.id=tc.page_id "
            " LEFT JOIN document_text dt ON dt.id=tc.document_text_id "
            " LEFT JOIN page_resource r ON r.id=dt.page_resource_id "
            " JOIN crawling_domain cd ON cd.id=coalesce(p.crawling_domain_id,"
            f" r.crawling_domain_id) WHERE {w}) AS chunkovi, "
            "(SELECT count(*) FROM text_chunk tc LEFT JOIN page p ON p.id=tc.page_id "
            " LEFT JOIN document_text dt ON dt.id=tc.document_text_id "
            " LEFT JOIN page_resource r ON r.id=dt.page_resource_id "
            " JOIN crawling_domain cd ON cd.id=coalesce(p.crawling_domain_id,"
            f" r.crawling_domain_id) WHERE tc.embedding IS NOT NULL AND {w}) AS embeddingi, "
            "(SELECT count(*) FROM claim cl WHERE "
            + ("cl.crawling_id=%s" if wave_id else "TRUE") + ") AS tvrdnje, "
            "(SELECT count(*) FROM claim_answer ca JOIN claim cl ON cl.id=ca.claim_id WHERE "
            + ("cl.crawling_id=%s" if wave_id else "TRUE") + ") AS odgovori",
            wp*8)
        ukupno = dict(zip([d.name for d in cur.description], cur.fetchone()))
    return {"poslovi_po_statusu": poslovi, "pauzirano_po_statusu": pauzirano,
            "gotovo_po_statusu": gotovo, "valovi_po_statusu": valovi,
            "u_tijeku": u_tijeku, "ukupno": ukupno}


# ------------------------------------------------- stranice/dokumenti/RAG
def list_pages(conn, search="", job_id=None, level=None, status_code=None,
               page=1, per_page=20, wave_id=None):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(p.url ILIKE %s OR p.title ILIKE %s)")
        parametri += [f"%{search}%", f"%{search}%"]
    if job_id:
        uvjeti.append("p.crawling_domain_id = %s"); parametri.append(job_id)
    if level:
        uvjeti.append("p.level = %s"); parametri.append(level)
    if status_code:
        uvjeti.append("p.status_code = %s"); parametri.append(status_code)
    if wave_id:
        uvjeti.append("cd.crawling_id = %s"); parametri.append(wave_id)
    sql = (
        "SELECT p.id, p.crawling_domain_id, p.url, p.final_url, p.title, "
        "p.lang, p.level, p.status_code, p.robots_allowed, p.html_local_path, "
        "p.html_bytes, p.timestamp, d.domainname "
        "FROM page p JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY p.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def list_documents(conn, search="", job_id=None, page=1, per_page=20, wave_id=None):
    uvjeti, parametri = ["r.is_document = TRUE"], []
    if search:
        uvjeti.append("r.resource_url ILIKE %s"); parametri.append(f"%{search}%")
    if job_id:
        uvjeti.append("r.crawling_domain_id = %s"); parametri.append(job_id)
    if wave_id:
        uvjeti.append("r.crawling_domain_id IN (SELECT id FROM crawling_domain "
                      "WHERE crawling_id = %s)"); parametri.append(wave_id)
    sql = (
        "SELECT r.id, r.crawling_domain_id, r.page_id, r.resource_url, "
        "r.file_type, r.file_size_bytes, r.local_path, r.status_code, "
        "dt.id AS document_text_id, dt.status AS tekst_status, "
        "dt.char_count, dt.page_count, dt.tool "
        "FROM page_resource r "
        "LEFT JOIN document_text dt ON dt.page_resource_id = r.id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY r.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def _chunk_pripada(pobiranje_uvjet):
    """Chunk pripada pobiranju preko stranice ili dokumenta (resursa)."""
    return ("(p.crawling_domain_id IN (SELECT cd.id FROM crawling_domain cd "
            f"WHERE {pobiranje_uvjet}) "
            "OR pr.crawling_domain_id IN (SELECT cd.id FROM crawling_domain cd "
            f"WHERE {pobiranje_uvjet}))")


def rag_pobiranja(conn):
    """Pobiranja dostupna za RAG (ADR 0029): samo završena (done) i to
    samo kad su svi embedding poslovi tog pobiranja završeni, tj. nijedan
    njegov chunk više nema embedding IS NULL, a barem jedan ga ima.
    Agregacija sa strane chunkova: EXISTS oblik nad milijunima chunkova
    trajao je 15+ s, ovaj oko 1,5 s (mjereno na ffosaiju 2026-12-31)."""
    sql = (
        "SELECT c.id, c.name, c.enddate FROM crawling c "
        "JOIN (SELECT crawling_id, bool_or(bez) AS ima_bez, "
        "bool_or(NOT bez) AS ima_s FROM ("
        "SELECT cd.crawling_id, tc.embedding IS NULL AS bez "
        "FROM text_chunk tc JOIN page p ON p.id = tc.page_id "
        "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
        "WHERE cd.crawling_id IN "
        "(SELECT id FROM crawling WHERE status = 'done') "
        "UNION ALL "
        "SELECT cd.crawling_id, tc.embedding IS NULL "
        "FROM text_chunk tc "
        "JOIN document_text dt ON dt.id = tc.document_text_id "
        "JOIN page_resource pr ON pr.id = dt.page_resource_id "
        "JOIN crawling_domain cd ON cd.id = pr.crawling_domain_id "
        "WHERE cd.crawling_id IN "
        "(SELECT id FROM crawling WHERE status = 'done')"
        ") s GROUP BY crawling_id) a ON a.crawling_id = c.id "
        "WHERE c.status = 'done' AND a.ima_s AND NOT a.ima_bez "
        "ORDER BY c.enddate DESC NULLS LAST, c.id DESC")
    with conn.cursor() as cur:
        cur.execute(sql)
        stupci = [d.name for d in cur.description]
        return [dict(zip(stupci, r)) for r in cur.fetchall()]


def _rag_idjevi(conn, crawling_id=None, dostupna=None):
    """Idjevi pobiranja po kojima RAG smije pretraživati: sva dostupna
    (ADR 0029) ili samo odabrano, ako je dostupno. dostupna se može
    proslijediti da se upit ne ponavlja u istom zahtjevu."""
    if dostupna is None:
        dostupna = [r["id"] for r in rag_pobiranja(conn)]
    if crawling_id:
        return [i for i in dostupna if i == int(crawling_id)]
    return list(dostupna)


def search_chunks_vector(conn, embedding, limit=20, crawling_id=None,
                         dostupna=None):
    """RAG vektorska pretraga: kosinusna udaljenost (pgvector HNSW).
    Samo završena pobiranja sa završenim embeddingom (ADR 0029);
    crawling_id sužava na jedno takvo pobiranje."""
    idjevi = _rag_idjevi(conn, crawling_id, dostupna)
    if not idjevi:
        return []
    literal = "[" + ",".join(repr(float(x)) for x in embedding) + "]"
    sql = (
        "SELECT tc.id, tc.page_id, tc.document_text_id, tc.chunk_index, "
        "left(tc.chunk_text, 500) AS isjecak, tc.embedding_model, "
        "p.url AS page_url, pr.resource_url AS document_url, "
        "1 - (tc.embedding <=> %s::vector) AS slicnost "
        "FROM text_chunk tc "
        "LEFT JOIN page p ON p.id = tc.page_id "
        "LEFT JOIN document_text dt ON dt.id = tc.document_text_id "
        "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
        "WHERE tc.embedding IS NOT NULL AND "
        + _chunk_pripada("cd.crawling_id = ANY(%s)")
        + " ORDER BY tc.embedding <=> %s::vector LIMIT %s")
    with conn.cursor() as cur:
        cur.execute(sql, (literal, idjevi, idjevi, literal, int(limit)))
        stupci = [d.name for d in cur.description]
        return [dict(zip(stupci, r)) for r in cur.fetchall()]


def search_chunks(conn, query, page=1, per_page=20, crawling_id=None,
                  dostupna=None):
    """RAG tekstualna pretraga chunkova (rezerva uz vektorsku), s istim
    ograničenjem na završena pobiranja sa završenim embeddingom (ADR 0029)."""
    idjevi = _rag_idjevi(conn, crawling_id, dostupna)
    if not idjevi:
        page, per_page = _stranica(page, per_page)
        return _rezultat([], 0, page, per_page)
    sql = (
        "SELECT tc.id, tc.page_id, tc.document_text_id, tc.chunk_index, "
        "left(tc.chunk_text, 500) AS isjecak, tc.embedding_model, "
        "p.url AS page_url, pr.resource_url AS document_url "
        "FROM text_chunk tc "
        "LEFT JOIN page p ON p.id = tc.page_id "
        "LEFT JOIN document_text dt ON dt.id = tc.document_text_id "
        "LEFT JOIN page_resource pr ON pr.id = dt.page_resource_id "
        "WHERE tc.chunk_text ILIKE %s AND "
        + _chunk_pripada("cd.crawling_id = ANY(%s)")
        + " ORDER BY tc.id DESC")
    return _popis(conn, sql, [f"%{query}%", idjevi, idjevi], page, per_page)


# ---------------------------------------------------------------- tvrdnje
def list_claims(conn, search="", expert_slug="", status="", page=1, per_page=20,
                wave_id=None):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(cl.claim_text ILIKE %s OR cl.domain_name ILIKE %s)")
        parametri += [f"%{search}%", f"%{search}%"]
    if expert_slug:
        uvjeti.append("e.slug = %s"); parametri.append(expert_slug)
    if status:
        uvjeti.append("cl.status = %s"); parametri.append(status)
    if wave_id:
        uvjeti.append("cl.crawling_id = %s"); parametri.append(wave_id)
    sql = (
        "SELECT cl.id, cl.legacy_id, cl.area, cl.domain_name, cl.url, "
        "cl.claim_text, cl.evidence_text, cl.status, cl.crawling_id, e.slug AS strucnjak, "
        "ca.decision AS odluka FROM claim cl "
        "LEFT JOIN expert e ON e.id = cl.expert_id "
        "LEFT JOIN claim_answer ca ON ca.claim_id = cl.id "
        " AND ca.expert_id = cl.expert_id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY cl.id")
    return _popis(conn, sql, parametri, page, per_page)


def answer_claim(conn, claim_id, expert_slug, decision, correction=None,
                 actor=None):
    if decision not in ("tocno", "netocno", "ispravak"):
        raise ValueError(f"nepoznata odluka: {decision}")
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM expert WHERE slug = %s", (expert_slug,))
        red = cur.fetchone()
        if not red:
            raise ValueError(f"nepoznat stručnjak: {expert_slug}")
        cur.execute(
            "INSERT INTO claim_answer (claim_id, expert_id, decision, "
            "correction_text) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT (claim_id, expert_id) DO UPDATE SET "
            "decision = EXCLUDED.decision, "
            "correction_text = EXCLUDED.correction_text, "
            "updated_at = CURRENT_TIMESTAMP",
            (claim_id, red[0], decision, correction))
        cur.execute("UPDATE claim SET status = 'answered' WHERE id = %s",
                    (claim_id,))
        _log(cur, actor or expert_slug, f"answer:{decision}", "claim", claim_id)
    conn.commit()
    return {"claim_id": claim_id, "decision": decision}


# ---------------------------------------------------------------- šifrarnici
def list_categories(conn, search="", page=1, per_page=50):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR name_hr ILIKE %s)")
        parametri += [f"%{search}%", f"%{search}%"]
    sql = ("SELECT id, code, name_hr, name_en, name_uk, description, "
           "sort_order, is_active FROM domain_category "
           f"WHERE {' AND '.join(uvjeti)} ORDER BY sort_order, code")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_category(conn, code, name_hr, name_en=None, name_uk=None,
                    description=None, sort_order=0, is_active=True,
                    actor="sustav"):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO domain_category (code, name_hr, name_en, name_uk, "
            "description, sort_order, is_active) VALUES (%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (code) DO UPDATE SET name_hr = EXCLUDED.name_hr, "
            "name_en = EXCLUDED.name_en, name_uk = EXCLUDED.name_uk, "
            "description = EXCLUDED.description, "
            "sort_order = EXCLUDED.sort_order, is_active = EXCLUDED.is_active "
            "RETURNING id",
            (code, name_hr, name_en, name_uk, description, sort_order, is_active))
        category_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "domain_category", category_id, {"code": code})
    conn.commit()
    return {"id": category_id, "code": code}


def list_cloud_systems(conn, search="", page=1, per_page=50):
    """Šifrarnik cloud sustava (ADR 0070): CDN/cloud pružatelji
    čiji anycast IP nije lokacija poslužitelja ustanove."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR name_hr ILIKE %s "
                      "OR name_en ILIKE %s)")
        parametri += [f"%{search}%"] * 3
    sql = ("SELECT id, code, name_hr, name_en, description_hr, "
           "description_en, sort_order, is_active, "
           "(SELECT count(*) FROM crawling_domain cd "
           " WHERE cd.cloud_system_id = cloud_system.id) AS domena "
           "FROM cloud_system "
           f"WHERE {' AND '.join(uvjeti)} ORDER BY sort_order, code")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_cloud_system(conn, code, name_hr, name_en=None,
                        description_hr=None, description_en=None,
                        sort_order=0, is_active=True, actor="sustav"):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO cloud_system (code, name_hr, name_en, "
            "description_hr, description_en, sort_order, is_active) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (code) DO UPDATE SET name_hr = EXCLUDED.name_hr, "
            "name_en = EXCLUDED.name_en, "
            "description_hr = EXCLUDED.description_hr, "
            "description_en = EXCLUDED.description_en, "
            "sort_order = EXCLUDED.sort_order, "
            "is_active = EXCLUDED.is_active RETURNING id",
            (code, name_hr, name_en, description_hr, description_en,
             sort_order, is_active))
        cloud_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "cloud_system", cloud_id,
             {"code": code})
    conn.commit()
    return {"id": cloud_id, "code": code}


def list_technologies(conn, search="", page=1, per_page=50):
    """Šifrarnik tehnologija (ADR 0078) s brojem domena po
    tehnologiji preko vezne tablice crawling_domain_technology."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR name ILIKE %s "
                      "OR category_hr ILIKE %s OR category_en ILIKE %s)")
        parametri += [f"%{search}%"] * 4
    sql = ("SELECT id, code, name, category_code, category_hr, "
           "category_en, website, description_hr, description_en, "
           "source, sort_order, is_active, "
           "(SELECT count(*) FROM crawling_domain_technology cdt "
           " WHERE cdt.technology_id = technology.id) AS domena "
           "FROM technology "
           f"WHERE {' AND '.join(uvjeti)} "
           "ORDER BY category_hr, sort_order, name")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_technology(conn, code, name, category_hr=None,
                      category_en=None, website=None,
                      description_hr=None, description_en=None,
                      sort_order=0, is_active=True, actor="sustav"):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO technology (code, name, category_hr, "
            "category_en, website, description_hr, description_en, "
            "source, sort_order, is_active) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,'rucno',%s,%s) "
            "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, "
            "category_hr = EXCLUDED.category_hr, "
            "category_en = EXCLUDED.category_en, "
            "website = EXCLUDED.website, "
            "description_hr = EXCLUDED.description_hr, "
            "description_en = EXCLUDED.description_en, "
            "sort_order = EXCLUDED.sort_order, "
            "is_active = EXCLUDED.is_active, "
            "updated_at = CURRENT_TIMESTAMP RETURNING id",
            (code, name, category_hr, category_en, website,
             description_hr, description_en, sort_order, is_active))
        tehnologija_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "technology", tehnologija_id,
             {"code": code})
    conn.commit()
    return {"id": tehnologija_id, "code": code}


# ------------------------------------------------------ tipovi dokumenata
# Šifrarnik tipova dokumenata (ADR 0088): MIME tip, čime se obrađuje
# i status podrške. Novi format ulazi kao 'ceka-podrsku'; kad mu se
# podrška doda (status 'podrzan'), pali dokumenti tog tipa vraćaju
# se u OCR red da sljedeći put prođu.
STATUSI_PODRSKE = ("podrzan", "djelomicno", "ceka-podrsku", "nepodrzan")
KATEGORIJE_TIPA = ("dokument", "slika", "arhiva", "ostalo")


def list_document_types(conn, search="", support_status="", page=1,
                        per_page=10):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(mime_type ILIKE %s OR name_hr ILIKE %s "
                      "OR name_en ILIKE %s OR extensions ILIKE %s "
                      "OR processor ILIKE %s)")
        parametri += [f"%{search}%"] * 5
    if support_status in STATUSI_PODRSKE:
        uvjeti.append("support_status = %s")
        parametri.append(support_status)
    sql = ("SELECT id, mime_type, extensions, name_hr, name_en, "
           "description_hr, description_en, category, processor, "
           "support_status, first_seen_at, last_seen_at, sort_order, "
           "is_active, (SELECT count(*) FROM page_resource pr "
           "WHERE pr.document_type_id = document_type.id) AS dokumenata "
           "FROM document_type "
           f"WHERE {' AND '.join(uvjeti)} "
           "ORDER BY (support_status = 'ceka-podrsku') DESC, "
           "sort_order, mime_type")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_document_type(conn, mime_type, name_hr=None, name_en=None,
                         extensions=None, category="ostalo",
                         processor=None, support_status="ceka-podrsku",
                         description_hr=None, description_en=None,
                         sort_order=0, is_active=True, actor="sustav"):
    mime_type = (mime_type or "").split(";")[0].strip().lower()
    if not mime_type or "/" not in mime_type:
        raise ValueError("MIME tip mora biti oblika vrsta/podvrsta")
    if support_status not in STATUSI_PODRSKE:
        support_status = "ceka-podrsku"
    if category not in KATEGORIJE_TIPA:
        category = "ostalo"
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO document_type (mime_type, extensions, name_hr, "
            "name_en, description_hr, description_en, category, "
            "processor, support_status, sort_order, is_active) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (mime_type) DO UPDATE SET "
            "extensions = EXCLUDED.extensions, "
            "name_hr = EXCLUDED.name_hr, name_en = EXCLUDED.name_en, "
            "description_hr = EXCLUDED.description_hr, "
            "description_en = EXCLUDED.description_en, "
            "category = EXCLUDED.category, "
            "processor = EXCLUDED.processor, "
            "support_status = EXCLUDED.support_status, "
            "sort_order = EXCLUDED.sort_order, "
            "is_active = EXCLUDED.is_active, "
            "last_seen_at = CURRENT_TIMESTAMP RETURNING id",
            (mime_type, extensions, name_hr, name_en, description_hr,
             description_en, category, processor, support_status,
             sort_order, is_active))
        tip_id = cur.fetchone()[0]
        vraceno = 0
        if support_status in ("podrzan", "djelomicno"):
            # Podrška je dodana: dokumenti koji su pali na ovom
            # formatu vraćaju se u red (ADR 0088).
            cur.execute(
                "UPDATE page_resource SET ocr_checked_at = NULL, "
                "ocr_status = NULL, ocr_error = NULL "
                "WHERE document_type_id = %s "
                "AND ocr_status = 'ceka-podrsku'", (tip_id,))
            vraceno = cur.rowcount
        _log(cur, actor, "upsert", "document_type", tip_id,
             {"mime_type": mime_type, "support_status": support_status,
              "vraceno_u_red": vraceno})
    conn.commit()
    return {"id": tip_id, "mime_type": mime_type, "vraceno_u_red": vraceno}


def list_experts(conn, search="", page=1, per_page=50):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(slug ILIKE %s OR full_name ILIKE %s OR area ILIKE %s)")
        parametri += [f"%{search}%"] * 3
    sql = ("SELECT id, slug, full_name, area, is_admin, is_active, "
           "role_code, title, email, ldap_uid FROM expert "
           f"WHERE {' AND '.join(uvjeti)} ORDER BY full_name")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_expert(conn, slug, full_name, area=None, is_admin=False,
                  is_active=True, actor="sustav"):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO expert (slug, full_name, area, is_admin, is_active) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (slug) DO UPDATE SET "
            "full_name = EXCLUDED.full_name, area = EXCLUDED.area, "
            "is_admin = EXCLUDED.is_admin, is_active = EXCLUDED.is_active "
            "RETURNING id", (slug, full_name, area, is_admin, is_active))
        expert_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "expert", expert_id, {"slug": slug})
    conn.commit()
    return {"id": expert_id, "slug": slug}


# ------------------------------------------------------- operateri i uloge
# Program „Operateri“ (ADR 0080): voditelj ima sve ovlasti i upravlja
# ostalim operaterima (stručnjaci, asistenti, administrativno osoblje).
OVLASTI = ("sve", "pregled", "tvrdnje", "rag", "izvoz", "izvjestaji",
           "priprema_pobiranja", "upravljanje_pobiranjima", "sifrarnici",
           "posluzitelj", "operateri")


def list_operator_roles(conn, search="", page=1, per_page=50):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR name_hr ILIKE %s "
                      "OR name_en ILIKE %s)")
        parametri += [f"%{search}%"] * 3
    sql = ("SELECT id, code, name_hr, name_en, description_hr, "
           "description_en, permissions, sort_order, is_active, "
           "(SELECT count(*) FROM expert e "
           " WHERE e.role_code = operator_role.code) AS operatera "
           "FROM operator_role "
           f"WHERE {' AND '.join(uvjeti)} ORDER BY sort_order, code")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_operator_role(conn, code, name_hr, name_en=None,
                         description_hr=None, description_en=None,
                         permissions=None, sort_order=0, is_active=True,
                         actor="sustav"):
    code = (code or "").strip().lower()
    if not code or not (name_hr or "").strip():
        raise ValueError("uloga treba kod i naziv")
    ovlasti = [o for o in (permissions or []) if o in OVLASTI]
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO operator_role (code, name_hr, name_en, "
            "description_hr, description_en, permissions, sort_order, "
            "is_active) VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s) "
            "ON CONFLICT (code) DO UPDATE SET name_hr = EXCLUDED.name_hr, "
            "name_en = EXCLUDED.name_en, "
            "description_hr = EXCLUDED.description_hr, "
            "description_en = EXCLUDED.description_en, "
            "permissions = EXCLUDED.permissions, "
            "sort_order = EXCLUDED.sort_order, "
            "is_active = EXCLUDED.is_active RETURNING id",
            (code, name_hr.strip(), name_en, description_hr,
             description_en, json.dumps(ovlasti), sort_order, is_active))
        role_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "operator_role", role_id,
             {"code": code, "permissions": ovlasti})
    conn.commit()
    return {"id": role_id, "code": code}


def list_operators(conn, search="", role_code="", page=1, per_page=10):
    """Operateri s ulogom i brojem dodijeljenih tvrdnji (program
    Operateri); pretraživanje, filtar uloge, straničenje."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(e.slug ILIKE %s OR e.full_name ILIKE %s "
                      "OR e.area ILIKE %s OR e.email ILIKE %s "
                      "OR e.ldap_uid ILIKE %s)")
        parametri += [f"%{search}%"] * 5
    if role_code:
        uvjeti.append("e.role_code = %s")
        parametri.append(role_code)
    sql = ("SELECT e.id, e.slug, e.full_name, e.area, e.title, e.email, "
           "e.ldap_uid, e.role_code, e.is_admin, e.is_active, "
           "r.name_hr AS role_name_hr, r.name_en AS role_name_en, "
           "r.permissions AS role_permissions, "
           "(SELECT count(*) FROM claim c WHERE c.expert_id = e.id) "
           "AS tvrdnji "
           "FROM expert e LEFT JOIN operator_role r "
           "ON r.code = e.role_code "
           f"WHERE {' AND '.join(uvjeti)} "
           "ORDER BY r.sort_order NULLS LAST, e.full_name")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_operator(conn, slug, full_name, role_code, area=None,
                    title=None, email=None, ldap_uid=None, is_active=True,
                    actor="sustav"):
    """Dodaj/uredi operatera. Zaštite: voditelj ne može sam sebe
    degradirati ni deaktivirati i sustav ne smije ostati bez aktivnog
    voditelja."""
    slug = (slug or "").strip().lower()
    if not slug or not (full_name or "").strip() or not role_code:
        raise ValueError("operater treba slug, ime i ulogu")
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM operator_role WHERE code = %s "
                    "AND is_active", (role_code,))
        if not cur.fetchone():
            raise ValueError(f"nepoznata ili neaktivna uloga: {role_code}")
        cur.execute("SELECT role_code, is_active FROM expert "
                    "WHERE slug = %s", (slug,))
        postojeci = cur.fetchone()
        if actor == slug and postojeci and (
                role_code != postojeci[0] or not is_active):
            raise ValueError("vlastitu ulogu i aktivnost ne možete "
                             "mijenjati sami sebi")
        if postojeci and postojeci[0] == "voditelj" and postojeci[1] \
                and (role_code != "voditelj" or not is_active):
            cur.execute("SELECT count(*) FROM expert WHERE "
                        "role_code = 'voditelj' AND is_active "
                        "AND slug <> %s", (slug,))
            if cur.fetchone()[0] == 0:
                raise ValueError("sustav ne smije ostati bez aktivnog "
                                 "voditelja projekta")
        cur.execute(
            "INSERT INTO expert (slug, full_name, area, title, email, "
            "ldap_uid, role_code, is_admin, is_active) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (slug) DO UPDATE SET "
            "full_name = EXCLUDED.full_name, area = EXCLUDED.area, "
            "title = EXCLUDED.title, email = EXCLUDED.email, "
            "ldap_uid = EXCLUDED.ldap_uid, "
            "role_code = EXCLUDED.role_code, "
            "is_admin = EXCLUDED.is_admin, "
            "is_active = EXCLUDED.is_active RETURNING id",
            (slug, full_name.strip(), area or None, title or None,
             email or None, ldap_uid or None, role_code,
             role_code == "voditelj", is_active))
        operator_id = cur.fetchone()[0]
        _log(cur, actor, "upsert", "expert", operator_id,
             {"slug": slug, "role_code": role_code,
              "is_active": is_active})
    conn.commit()
    return {"id": operator_id, "slug": slug, "role_code": role_code}


# ---------------------------------------------------------------- poslužitelj
def spremi_mjerenje_servera(conn, mjerenje, actor="sustav"):
    """Spremi jedno mjerenje poslužitelja i zabilježi tko ga je pokrenuo.

    Isti upis koriste ručna skripta (`scripts/mjerenje_servera.py`)
    i gumb „Izmjeri sada“ na ekranu Poslužitelj (ADR 0064, 0105).
    """
    stupci = ("hostname", "uptime_s", "cpu_percent", "load1", "load5",
              "load15", "ram_total_bytes", "ram_used_bytes",
              "swap_total_bytes", "swap_used_bytes", "disk", "gpu",
              "models", "ai_activity", "services", "cron", "network")
    vrijednosti = {
        k: (json.dumps(mjerenje.get(k), ensure_ascii=False)
            if isinstance(mjerenje.get(k), (dict, list))
            else mjerenje.get(k))
        for k in stupci}
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO server_metric ({', '.join(stupci)}) VALUES "
            f"({', '.join('%(' + k + ')s' for k in stupci)}) "
            "RETURNING id, measured_at", vrijednosti)
        metric_id, measured_at = cur.fetchone()
        _log(cur, actor, "measure", "server_metric", metric_id,
             {"hostname": mjerenje.get("hostname")})
    conn.commit()
    return {"id": metric_id, "measured_at": measured_at}


def latest_server_metric(conn, hostname=None):
    """Zadnje mjerenje za ekran Poslužitelj (uživo)."""
    uvjet, parametri = "", []
    if hostname:
        uvjet, parametri = "WHERE hostname = %s", [hostname]
    return _jedan(conn, f"SELECT * FROM server_metric {uvjet} "
                        "ORDER BY measured_at DESC LIMIT 1", parametri)


def list_server_metrics(conn, hostname=None, od=None, do=None,
                        page=1, per_page=100):
    """Povijest mjerenja za grafove (CPU/RAM/GPU/disk kroz vrijeme)."""
    uvjeti, parametri = ["TRUE"], []
    if hostname:
        uvjeti.append("hostname = %s"); parametri.append(hostname)
    if od:
        uvjeti.append("measured_at >= %s"); parametri.append(od)
    if do:
        uvjeti.append("measured_at <= %s"); parametri.append(do)
    sql = ("SELECT id, measured_at, hostname, uptime_s, cpu_percent, "
           "load1, load5, load15, ram_total_bytes, ram_used_bytes, "
           "disk, gpu, models, ai_activity, services, cron, network "
           f"FROM server_metric WHERE {' AND '.join(uvjeti)} "
           "ORDER BY measured_at DESC")
    return _popis(conn, sql, parametri, page, per_page)


# Oznake statusa za sučelje/izvoze na oba jezika (i18n od početka)
STATUS_OZNAKE = {
    "queued": {"hr": "U redu", "en": "Queued"},
    "running": {"hr": "U tijeku", "en": "Running"},
    "paused": {"hr": "Pauzirano", "en": "Paused"},
    "done": {"hr": "Gotovo", "en": "Done"},
    "failed": {"hr": "Palo", "en": "Failed"},
    "cancelled": {"hr": "Otkazano", "en": "Cancelled"},
    "blocked_robots": {"hr": "Blokirano (robots.txt)",
                       "en": "Blocked (robots.txt)"},
    "skipped": {"hr": "Preskočeno", "en": "Skipped"},
    "draft": {"hr": "Nacrt", "en": "Draft"},
    "active": {"hr": "Aktivno", "en": "Active"},
}


def status_oznaka(status, lang="hr"):
    lang = lang if lang in ("hr", "en") else "hr"
    return STATUS_OZNAKE.get(status, {}).get(lang, status)


# ---------------------------------------------------------------- W3C
def list_w3c_results(conn, search="", valid=None, job_id=None,
                     page=1, per_page=20, wave_id=None):
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("p.url ILIKE %s"); parametri.append(f"%{search}%")
    if valid is not None:
        uvjeti.append("r.html_valid = %s"); parametri.append(bool(valid))
    if job_id:
        uvjeti.append("p.crawling_domain_id = %s"); parametri.append(job_id)
    if wave_id:
        uvjeti.append("p.crawling_domain_id IN (SELECT id FROM crawling_domain "
                      "WHERE crawling_id = %s)"); parametri.append(wave_id)
    sql = (
        "SELECT r.id, r.page_id, p.url, p.title, r.html_valid, r.html_errors, "
        "r.html_warnings, r.css_valid, r.css_errors, r.css_warnings, "
        "r.css_files, r.tool, r.tool_version, r.checked_at "
        "FROM page_w3c_result r JOIN page p ON p.id = r.page_id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY r.html_errors DESC, r.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def list_w3c_errors(conn, search="", kind="", type_="", page_id=None,
                    page=1, per_page=20, wave_id=None):
    """Svaka W3C greška po stranici, filtri po vrsti (html/css) i tipu."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(e.message ILIKE %s OR p.url ILIKE %s)")
        parametri += [f"%{search}%", f"%{search}%"]
    if kind in ("html", "css"):
        uvjeti.append("e.kind = %s"); parametri.append(kind)
    if type_ in ("error", "warning", "info"):
        uvjeti.append("e.type = %s"); parametri.append(type_)
    if page_id:
        uvjeti.append("e.page_id = %s"); parametri.append(page_id)
    if wave_id:
        uvjeti.append("p.crawling_domain_id IN (SELECT id FROM crawling_domain "
                      "WHERE crawling_id = %s)"); parametri.append(wave_id)
    sql = (
        "SELECT e.id, e.page_id, p.url, e.kind, e.type, e.subtype, e.message, "
        "e.line_no, e.column_no, e.extract, e.resource_url "
        "FROM page_w3c_error e JOIN page p ON p.id = e.page_id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY e.page_id, e.kind, e.line_no")
    return _popis(conn, sql, parametri, page, per_page)


def w3c_aggregates(conn, job_id=None, wave_id=None):
    """Agregati za dashboard: udio valjanih, prosjek grešaka, top greške."""
    uvjet, parametri = "", []
    if job_id:
        uvjet = "WHERE p.crawling_domain_id = %s"
        parametri = [job_id]
    elif wave_id:
        uvjet = ("WHERE p.crawling_domain_id IN (SELECT id FROM "
                 "crawling_domain WHERE crawling_id = %s)")
        parametri = [wave_id]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) AS stranice, "
            "count(*) FILTER (WHERE r.html_valid) AS html_valjane, "
            "count(*) FILTER (WHERE r.css_valid) AS css_valjane, "
            "coalesce(avg(r.html_errors),0) AS html_greske_prosjek, "
            "coalesce(avg(r.css_errors),0) AS css_greske_prosjek, "
            "coalesce(sum(r.html_errors),0) AS html_greske, "
            "coalesce(sum(r.css_errors),0) AS css_greske "
            "FROM page_w3c_result r JOIN page p ON p.id = r.page_id " + uvjet,
            parametri)
        agregati = dict(zip([d.name for d in cur.description], cur.fetchone()))
        cur.execute(
            "SELECT e.kind, e.type, left(e.message, 120) AS poruka, count(*) AS broj "
            "FROM page_w3c_error e JOIN page p ON p.id = e.page_id " + uvjet +
            " GROUP BY e.kind, e.type, left(e.message, 120) "
            "ORDER BY broj DESC LIMIT 20", parametri)
        agregati["top_greske"] = [
            dict(zip([d.name for d in cur.description], r))
            for r in cur.fetchall()]
    return agregati


# ------------------------------------------------------- postkvantna TLS
def list_pq_tls(conn, search="", supported=None, wave_id=None,
                page=1, per_page=20):
    """Zadnje mjerenje po domeni u valu + povijest kroz valove."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(d.domainname ILIKE %s OR q.hostname ILIKE %s)")
        parametri += [f"%{search}%", f"%{search}%"]
    if supported is not None:
        uvjeti.append("q.pq_supported = %s"); parametri.append(bool(supported))
    if wave_id:
        uvjeti.append("cd.crawling_id = %s"); parametri.append(wave_id)
    sql = (
        "SELECT q.id, q.crawling_domain_id, cd.crawling_id, d.domainname, "
        "q.hostname, q.measured_at, q.tls_version, q.cipher, "
        "q.pq_supported, q.pq_groups, q.cert_issuer, q.cert_not_after, "
        "q.cert_signature_algorithm, q.cert_public_key_algorithm, "
        "q.cert_key_size, q.error FROM domain_pq_tls q "
        "JOIN crawling_domain cd ON cd.id = q.crawling_domain_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        f"WHERE {' AND '.join(uvjeti)} ORDER BY q.measured_at DESC, q.id DESC")
    return _popis(conn, sql, parametri, page, per_page)


def pq_aggregates(conn, wave_id=None):
    uvjet, parametri = "", []
    if wave_id:
        uvjet = "WHERE cd.crawling_id = %s"
        parametri = [wave_id]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(DISTINCT q.crawling_domain_id) AS domene, "
            "count(DISTINCT q.crawling_domain_id) FILTER "
            " (WHERE q.pq_supported) AS pq_spremne, "
            "count(*) AS mjerenja FROM domain_pq_tls q "
            "JOIN crawling_domain cd ON cd.id = q.crawling_domain_id " + uvjet,
            parametri)
        agregati = dict(zip([d.name for d in cur.description], cur.fetchone()))
        cur.execute(
            "SELECT q.tls_version, count(DISTINCT q.crawling_domain_id) AS broj "
            "FROM domain_pq_tls q JOIN crawling_domain cd "
            "ON cd.id = q.crawling_domain_id " + uvjet +
            " GROUP BY q.tls_version ORDER BY broj DESC", parametri)
        agregati["tls_verzije"] = [
            dict(zip([d.name for d in cur.description], r))
            for r in cur.fetchall()]
    return agregati


# ------------------------------------------------- šifrarnik W3C grešaka
STATUSI_OPISA = ("potpun", "ceka-opis")


def list_w3c_error_types(conn, search="", kind="", type_="",
                         description_status="", page=1, per_page=10):
    """Šifrarnik vrsta W3C grešaka (ADR 0095): naziv, opis kada se
    događa i najčešće rješenje hr/en, broj grešaka po vrsti.
    Vrste koje čekaju opis prve."""
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR message_template ILIKE %s "
                      "OR name_hr ILIKE %s OR name_en ILIKE %s)")
        parametri += [f"%{search}%"] * 4
    if kind in ("html", "css"):
        uvjeti.append("kind = %s"); parametri.append(kind)
    if type_ in ("error", "warning", "info"):
        uvjeti.append("type = %s"); parametri.append(type_)
    if description_status in STATUSI_OPISA:
        uvjeti.append("description_status = %s")
        parametri.append(description_status)
    sql = ("SELECT id, code, kind, type, message_template, name_hr, "
           "name_en, description_hr, description_en, solution_hr, "
           "solution_en, description_status, first_seen_at, "
           "last_seen_at, sort_order, is_active, "
           "(SELECT count(*) FROM page_w3c_error e "
           "WHERE e.error_type_id = w3c_error_type.id) AS gresaka "
           "FROM w3c_error_type "
           f"WHERE {' AND '.join(uvjeti)} "
           "ORDER BY (description_status = 'ceka-opis') DESC, "
           "sort_order, gresaka DESC, code")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_w3c_error_type(conn, code, name_hr=None, name_en=None,
                          description_hr=None, description_en=None,
                          solution_hr=None, solution_en=None,
                          description_status="potpun", sort_order=0,
                          is_active=True, actor="sustav"):
    """Uređivanje vrste greške u šifrarniku (voditelj dopunjuje
    opis/rješenje hr/en). Kod i predložak poruke ne mijenjaju se."""
    if description_status not in STATUSI_OPISA:
        description_status = "ceka-opis"
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE w3c_error_type SET name_hr = %s, name_en = %s, "
            "description_hr = %s, description_en = %s, "
            "solution_hr = %s, solution_en = %s, "
            "description_status = %s, sort_order = %s, "
            "is_active = %s, last_seen_at = CURRENT_TIMESTAMP "
            "WHERE code = %s RETURNING id",
            (name_hr, name_en, description_hr, description_en,
             solution_hr, solution_en, description_status, sort_order,
             is_active, code))
        red = cur.fetchone()
        if not red:
            raise ValueError(f"nepoznata vrsta W3C greške: {code}")
        _log(cur, actor, "upsert", "w3c_error_type", red[0],
             {"code": code, "description_status": description_status})
    conn.commit()
    return red[0]


# --------------------------------- šifrarnici dodatnih analiza (ADR 0100)
# Semantički tipovi/licence, sigurnosni nalazi, treće usluge i
# relacije poveznica: isti obrazac kao W3C šifrarnik (ADR 0095) —
# nova vrijednost upisuje se automatski kao „čeka opis“, voditelj
# dopunjuje naziv/opis hr/en u Šifrarnicima, promjene u log.
SIFRARNICI_ANALIZA = {
    "semantic_type": ("domain_semantic_finding", "semantic_type_id",
                      ("category",)),
    "security_finding_type": ("domain_security_finding",
                              "finding_type_id",
                              ("category", "severity", "solution_hr",
                               "solution_en")),
    "third_party_service": ("domain_third_party", "service_id",
                            ("category", "host_pattern")),
    "link_relation": ("domain_link_edge", "relation_id", ()),
    # Šifrarnik portova (ADR 0109): broj + opis hr/en.
    "port_type": ("domain_open_port", "port_type_id", ("category",)),
    # Šifrarnik vrsta nalaza Sigurnosti preglednika (ADR 0112).
    "browser_security_finding_type": (
        "page_browser_security", "finding_type_id", ("category",)),
    # Šifrarnik nalaza spremnosti za AI (ADR 0124).
    "ai_finding_type": ("domain_ai_finding", "finding_type_id",
                        ("category", "severity", "solution_hr",
                         "solution_en")),
    # Šifrarnik nalaza održivosti (ADR 0126).
    "green_finding_type": ("domain_green_finding", "finding_type_id",
                           ("category", "severity", "solution_hr",
                            "solution_en")),
}


def list_analysis_codebook(conn, tablica, search="", page=1, per_page=10):
    if tablica not in SIFRARNICI_ANALIZA:
        raise ValueError(f"nepoznat šifrarnik: {tablica}")
    vezna, fk, _dodatni = SIFRARNICI_ANALIZA[tablica]
    uvjeti, parametri = ["TRUE"], []
    if search:
        uvjeti.append("(code ILIKE %s OR name_hr ILIKE %s "
                      "OR name_en ILIKE %s)")
        parametri += [f"%{search}%"] * 3
    sql = (f"SELECT *, (SELECT count(*) FROM {vezna} v "
           f"WHERE v.{fk} = {tablica}.id) AS nalaza "
           f"FROM {tablica} WHERE {' AND '.join(uvjeti)} "
           "ORDER BY (description_status = 'ceka-opis') DESC, "
           "sort_order, nalaza DESC, code")
    return _popis(conn, sql, parametri, page, per_page)


def upsert_analysis_codebook(conn, tablica, code, name_hr=None,
                             name_en=None, description_hr=None,
                             description_en=None,
                             description_status="potpun", sort_order=0,
                             is_active=True, actor="sustav", **dodatni):
    if tablica not in SIFRARNICI_ANALIZA:
        raise ValueError(f"nepoznat šifrarnik: {tablica}")
    if description_status not in STATUSI_OPISA:
        description_status = "ceka-opis"
    _vezna, _fk, dopusteni = SIFRARNICI_ANALIZA[tablica]
    polja = {"name_hr": name_hr, "name_en": name_en,
             "description_hr": description_hr,
             "description_en": description_en,
             "description_status": description_status,
             "sort_order": sort_order, "is_active": is_active}
    for kljuc in dopusteni:
        if kljuc in dodatni and dodatni[kljuc] is not None:
            polja[kljuc] = dodatni[kljuc]
    postavke = ", ".join(f"{k} = %s" for k in polja)
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE {tablica} SET {postavke}, "
            "last_seen_at = CURRENT_TIMESTAMP WHERE code = %s "
            "RETURNING id", (*polja.values(), code))
        red = cur.fetchone()
        if not red:
            raise ValueError(f"nepoznata stavka šifrarnika: {code}")
        _log(cur, actor, "upsert", tablica, red[0],
             {"code": code, "description_status": description_status})
    conn.commit()
    return red[0]


def graf_poveznica(conn, crawling_id, search="", page=1, per_page=10):
    """Graf poveznica odabranog pobiranja (ADR 0100): top čvorovi
    (ulazne/izlazne poveznice) i bridovi s relacijom, straničenje
    po 10. Nazivi domena samo u sustavu; javno samo agregati."""
    uvjeti, parametri = ["e.crawling_id = %s"], [crawling_id]
    if search:
        uvjeti.append("(e.target_host ILIKE %s OR d.domainname ILIKE %s)")
        parametri += [f"%{search}%"] * 2
    bridovi = _popis(
        conn,
        "SELECT d.domainname AS izvor, e.target_host AS cilj, "
        "e.link_count, e.is_external, r.code AS relacija, "
        "r.name_hr AS relacija_hr, r.name_en AS relacija_en "
        "FROM domain_link_edge e "
        "JOIN crawling_domain cd ON cd.id = e.source_domain_id "
        "JOIN domain_history dh ON dh.id = cd.domain_history_id "
        "JOIN domains d ON d.id = dh.domain_id "
        "LEFT JOIN link_relation r ON r.id = e.relation_id "
        f"WHERE {' AND '.join(uvjeti)} "
        "ORDER BY e.link_count DESC, izvor, cilj",
        parametri, page, per_page)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) AS bridova, "
            "coalesce(sum(link_count),0) AS poveznica, "
            "count(DISTINCT source_domain_id) AS izvora, "
            "count(DISTINCT target_host) AS ciljeva "
            "FROM domain_link_edge WHERE crawling_id = %s",
            (crawling_id,))
        sazetak = dict(zip([d.name for d in cur.description],
                           cur.fetchone()))
        cur.execute(
            "SELECT target_host AS host, sum(link_count) AS poveznica, "
            "count(DISTINCT source_domain_id) AS izvora "
            "FROM domain_link_edge WHERE crawling_id = %s "
            "GROUP BY target_host ORDER BY poveznica DESC LIMIT 10",
            (crawling_id,))
        top_ciljevi = [dict(zip([d.name for d in cur.description], r))
                       for r in cur.fetchall()]
        cur.execute(
            "SELECT d.domainname AS host, sum(e.link_count) AS poveznica, "
            "count(DISTINCT e.target_host) AS ciljeva "
            "FROM domain_link_edge e "
            "JOIN crawling_domain cd ON cd.id = e.source_domain_id "
            "JOIN domain_history dh ON dh.id = cd.domain_history_id "
            "JOIN domains d ON d.id = dh.domain_id "
            "WHERE e.crawling_id = %s GROUP BY d.domainname "
            "ORDER BY poveznica DESC LIMIT 10", (crawling_id,))
        top_izvori = [dict(zip([d.name for d in cur.description], r))
                      for r in cur.fetchall()]
    return {"sazetak": sazetak, "bridovi": bridovi,
            "top_ciljevi": top_ciljevi, "top_izvori": top_izvori}


# Cosmograph pregled grafa (ADR 0119): čvorovi i bridovi za
# lokalni Cosmograph u novoj kartici. Dvije vrste: domene/
# poddomene (domain_link_edge) i stranice (page_link).
# Strop bridova štiti preglednik; najjači bridovi idu prvi i
# skraćivanje se javlja u metapodacima.
COSMOGRAPH_MAX_BRIDOVA = 200000


def graf_cosmograph(conn, crawling_id, vrsta="domene"):
    """Podaci za Cosmograph: {pobiranje, vrsta, cvorovi, bridovi,
    ukupno_bridova, skraceno}. Čvor: {id, naziv, vrsta, tezina};
    brid: {izvor, cilj, tezina} (id-jevi čvorova)."""
    if vrsta not in ("domene", "stranice"):
        raise ValueError("vrsta mora biti domene ili stranice")
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, name, status, startdate, enddate, "
            "levels_crawling, thread_count FROM crawling WHERE id = %s",
            (crawling_id,))
        red = cur.fetchone()
        if not red:
            raise ValueError("pobiranje ne postoji")
        pobiranje = dict(zip([d.name for d in cur.description], red))
        for k in ("startdate", "enddate"):
            pobiranje[k] = (str(pobiranje[k])[:19]
                            if pobiranje[k] else None)
        if vrsta == "domene":
            cur.execute(
                "SELECT count(*) FROM (SELECT 1 FROM domain_link_edge "
                "WHERE crawling_id = %s GROUP BY source_domain_id, "
                "target_host) t", (crawling_id,))
            ukupno = cur.fetchone()[0]
            cur.execute(
                "SELECT d.domainname AS izvor, e.target_host AS cilj, "
                "sum(e.link_count) AS tezina, bool_or(e.is_external) "
                "AS vanjski FROM domain_link_edge e "
                "JOIN crawling_domain cd ON cd.id = e.source_domain_id "
                "JOIN domain_history dh ON dh.id = cd.domain_history_id "
                "JOIN domains d ON d.id = dh.domain_id "
                "WHERE e.crawling_id = %s "
                "GROUP BY d.domainname, e.target_host "
                "ORDER BY tezina DESC LIMIT %s",
                (crawling_id, COSMOGRAPH_MAX_BRIDOVA))
            sirovi = cur.fetchall()
        else:
            cur.execute(
                "SELECT count(*) FROM page_link pl "
                "JOIN page p ON p.id = pl.page_id "
                "JOIN crawling_domain cd "
                "ON cd.id = p.crawling_domain_id "
                "WHERE cd.crawling_id = %s", (crawling_id,))
            ukupno = cur.fetchone()[0]
            cur.execute(
                "SELECT p.url AS izvor, pl.target_url AS cilj, "
                "pl.occurrences AS tezina, "
                "pl.target_host NOT LIKE '%%.hr' AS vanjski "
                "FROM page_link pl "
                "JOIN page p ON p.id = pl.page_id "
                "JOIN crawling_domain cd "
                "ON cd.id = p.crawling_domain_id "
                "WHERE cd.crawling_id = %s "
                "ORDER BY pl.occurrences DESC LIMIT %s",
                (crawling_id, COSMOGRAPH_MAX_BRIDOVA))
            sirovi = cur.fetchall()
    cvorovi, indeksi = [], {}
    def cvor(naziv, vanjski):
        if naziv not in indeksi:
            indeksi[naziv] = len(cvorovi)
            cvorovi.append({"id": len(cvorovi), "naziv": naziv,
                            "vrsta": "vanjski" if vanjski else "hr",
                            "tezina": 0})
        return indeksi[naziv]
    bridovi = []
    for izvor, cilj, tezina, vanjski in sirovi:
        i, j = cvor(izvor, False), cvor(cilj, bool(vanjski))
        cvorovi[i]["tezina"] += int(tezina)
        cvorovi[j]["tezina"] += int(tezina)
        bridovi.append({"izvor": i, "cilj": j,
                        "tezina": int(tezina)})
    return {"pobiranje": pobiranje, "vrsta": vrsta,
            "cvorovi": cvorovi, "bridovi": bridovi,
            "ukupno_bridova": ukupno,
            "skraceno": ukupno > len(bridovi)}


def potvrdi_nalaz_preglednika(conn, nalaz_id, odluka,
                              actor="sustav"):
    """Voditelj potvrđuje/odbija nalaz Sigurnosti preglednika
    prije javnog objavljivanja (ADR 0112). Javno idu samo
    potvrđeni nalazi, naziv virusa i agregati."""
    if odluka not in ("potvrdjeno", "odbijeno"):
        raise ValueError("odluka mora biti potvrdjeno ili odbijeno")
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE page_browser_security SET "
            "confirmation_status = %s, confirmed_by = %s, "
            "confirmed_at = CURRENT_TIMESTAMP "
            "WHERE id = %s AND status = 'nalaz' "
            "RETURNING crawling_domain_id",
            (odluka, actor, nalaz_id))
        red = cur.fetchone()
        if not red:
            raise ValueError("nalaz ne postoji")
        _log(cur, actor, f"preglednik_nalaz:{odluka}",
             "page_browser_security", nalaz_id,
             {"crawling_domain_id": red[0]})
    conn.commit()
    return {"id": nalaz_id, "confirmation_status": odluka,
            "crawling_domain_id": red[0]}
