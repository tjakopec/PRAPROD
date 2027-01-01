"""W3C provjera valjanosti pobranih stranica lokalnim validatorom.

Nu Html Checker (vnu) instaliran na ffosaiju, bez vanjskog W3C servisa:
  /opt/praprod/validator/vnu-runtime-image/bin/vnu  (ili env VNU_BIN)
HTML se provjerava iz sirovog HTML-a na disku (page.html_local_path),
CSS iz preuzetih .css resursa stranice. Svaka greška/upozorenje upisuje
se u page_w3c_error (vrsta html/css, tip, poruka, redak/stupac, isječak),
sažetak u page_w3c_result i page_technical_metrics.w3c_*. Svaka greška
veže se na vrstu iz šifrarnika w3c_error_type (ADR 0095); nova vrsta
upisuje se automatski s opisom i rješenjem hr/en.

Vrsta posla pobiranja (ADR 0034): trajni worker obrađuje samo pobiranja
s uključenom vrstom W3C, poštuje pauzu/nacrt i opseg (samo naslovnice
ili sve stranice); završeno pobiranje smije dovršiti provjeru.

Primjer:
  DATABASE_URL=... python scripts/w3c_validacija.py --iz-pobiranja --trajni
  DATABASE_URL=... python scripts/w3c_validacija.py --crawling-domain-id 3
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from api import w3c_greske  # noqa: E402

VNU = os.environ.get(
    "VNU_BIN", "/opt/praprod/validator/vnu-runtime-image/bin/vnu")


def pokreni_vnu(datoteke, css=False):
    """Vraća (verzija, poruke po putanji). vnu JSON piše na stderr."""
    if not datoteke:
        return "", {}
    naredba = [VNU, "--format", "json"]
    if css:
        naredba.append("--css")
    naredba += datoteke
    izlaz = subprocess.run(naredba, capture_output=True, text=True,
                           timeout=3600)
    tekst = izlaz.stderr.strip() or izlaz.stdout.strip()
    if not tekst:
        return "", {}
    podaci = json.loads(tekst)
    po_putanji = defaultdict(list)
    for poruka in podaci.get("messages", []):
        url = poruka.get("url", "")
        putanja = url[5:] if url.startswith("file:") else url
        po_putanji[putanja].append(poruka)
    return podaci.get("version", ""), po_putanji


def cisti_tekst(vrijednost):
    """Tekst za PostgreSQL: NUL bajt (U+0000) ne smije u text polje.

    vnu isječak (extract) binarne/junk stranice sadrži NUL pa je upis
    padao, cijeli batch se poništavao i worker se rušio u krug
    (ADR 0041). NUL se zamjenjuje znakom zamjene, ostalo ostaje."""
    if vrijednost is None:
        return None
    return str(vrijednost).replace("\x00", "\ufffd")


def _tip(poruka):
    if poruka.get("type") == "error":
        return "error"
    if poruka.get("subType") == "warning":
        return "warning"
    return "info"


def mete_iz_pobiranja(conn, limit=0):
    """Stranice pobiranja s uključenim W3C-om (ADR 0034); opseg
    naslovnice = razina 1, sve = sve stranice. Bez postojećeg rezultata,
    pauzirano/nacrt se ne obrađuje, završeno smije dovršiti."""
    sql = ("SELECT p.id, p.html_local_path, c.id AS crawling_id "
           "FROM page p "
           "JOIN crawling_domain cd ON cd.id = p.crawling_domain_id "
           "JOIN crawling c ON c.id = cd.crawling_id AND c.job_w3c "
           "AND c.status NOT IN ('paused','draft') "
           "WHERE p.status_code = 200 AND p.html_local_path IS NOT NULL "
           "AND (c.w3c_scope = 'sve' OR p.level = 1) "
           "AND NOT EXISTS (SELECT 1 FROM page_w3c_result r "
           "WHERE r.page_id = p.id) ORDER BY cd.crawling_id, p.id")
    if limit:
        # Preuzimanje posla advisory lockom (ADR 0063).
        sql = (f"SELECT * FROM ({sql} LIMIT {int(limit) * 8}) k "
               "WHERE pg_try_advisory_lock(7103000000000 + k.id) "
               f"LIMIT {int(limit)}")
    with conn.cursor() as cur:
        cur.execute(sql)
        return [(r[0], r[1], r[2]) for r in cur.fetchall()
                if r[1] and os.path.isfile(r[1])]


def pobiranje_obradivo(conn, crawling_id):
    """Pauza/nacrt i isključena vrsta zaustavljaju i posao u tijeku."""
    with conn.cursor() as cur:
        cur.execute("SELECT status, job_w3c FROM crawling WHERE id = %s",
                    (crawling_id,))
        red = cur.fetchone()
    return bool(red and red[1] and red[0] not in ("paused", "draft"))


def obradi_stranice(conn, stranice, obradivo=None):
    """Provjeri stranice [(page_id, html_putanja, crawling_id)] i upiši
    rezultat + detalje grešaka/upozorenja. obradivo(crawling_id) se
    provjerava prije upisa svake stranice (pauza usred batcha)."""
    if not stranice:
        return {"stranice": 0, "css_datoteke": 0, "poruke_ukupno": 0,
                "vnu": ""}
    with conn.cursor() as cur:
        css_po_stranici = defaultdict(list)
        cur.execute(
            "SELECT page_id, resource_url, local_path FROM page_resource "
            "WHERE page_id = ANY(%s) AND file_type = 'css' "
            "AND local_path IS NOT NULL",
            ([s[0] for s in stranice],))
        for page_id, resource_url, local_path in cur.fetchall():
            if os.path.isfile(local_path):
                css_po_stranici[page_id].append((resource_url, local_path))

    try:
        verzija, html_poruke = pokreni_vnu([s[1] for s in stranice])
        css_datoteke = sorted({lp for popis in css_po_stranici.values()
                               for _, lp in popis})
        _, css_poruke = pokreni_vnu(css_datoteke, css=True)
    except Exception as greska:
        # Validator nije uspio: završna greška svake stranice batcha,
        # bez ponovnog pokušaja u ovom pobiranju (ADR 0105).
        obradjeno = 0
        for page_id, _putanja, crawling_id in stranice:
            if obradivo is not None and not obradivo(crawling_id):
                continue
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO page_w3c_result (page_id, tool, "
                        "tool_version, html_valid, css_valid, error, "
                        "checked_at) VALUES (%s,'vnu','',NULL,NULL,%s,"
                        "CURRENT_TIMESTAMP) "
                        "ON CONFLICT (page_id, tool, tool_version) "
                        "DO UPDATE SET error=EXCLUDED.error, "
                        "checked_at=CURRENT_TIMESTAMP",
                        (page_id, cisti_tekst(str(greska)[:500])))
                conn.commit()
                obradjeno += 1
            except Exception:
                conn.rollback()
        return {"stranice": obradjeno, "css_datoteke": 0,
                "poruke_ukupno": 0, "vnu": "",
                "greska": str(greska)[:500]}

    ukupno_gresaka = obradjeno = 0
    for page_id, html_putanja, crawling_id in stranice:
        try:
            with conn.cursor() as cur:
                if obradivo is not None and not obradivo(crawling_id):
                    print(f"preskačem stranicu {page_id}: pobiranje "
                          "pauzirano, u nacrtu ili je W3C isključen",
                          flush=True)
                    continue
                poruke = [("html", m, None)
                          for m in html_poruke.get(html_putanja, [])]
                css_popis = css_po_stranici.get(page_id, [])
                for resource_url, local_path in css_popis:
                    poruke += [("css", m, resource_url)
                               for m in css_poruke.get(local_path, [])]
                broj = {(k, t): 0 for k in ("html", "css")
                        for t in ("error", "warning", "info")}
                for vrsta, poruka, _ in poruke:
                    broj[(vrsta, _tip(poruka))] += 1
                cur.execute(
                    "INSERT INTO page_w3c_result (page_id, tool, tool_version, "
                    "html_valid, html_errors, html_warnings, css_valid, "
                    "css_errors, css_warnings, css_files, checked_at) VALUES "
                    "(%s,'vnu',%s,%s,%s,%s,%s,%s,%s,%s,CURRENT_TIMESTAMP) "
                    "ON CONFLICT (page_id, tool, tool_version) DO UPDATE SET "
                    "html_valid=EXCLUDED.html_valid, html_errors=EXCLUDED.html_errors, "
                    "html_warnings=EXCLUDED.html_warnings, css_valid=EXCLUDED.css_valid, "
                    "css_errors=EXCLUDED.css_errors, css_warnings=EXCLUDED.css_warnings, "
                    "css_files=EXCLUDED.css_files, checked_at=CURRENT_TIMESTAMP "
                    "RETURNING id",
                    (page_id, cisti_tekst(verzija),
                     broj[("html", "error")] == 0, broj[("html", "error")],
                     broj[("html", "warning")],
                     (broj[("css", "error")] == 0) if css_popis else None,
                     broj[("css", "error")], broj[("css", "warning")],
                     len(css_popis)))
                result_id = cur.fetchone()[0]
                cur.execute("DELETE FROM page_w3c_error "
                            "WHERE page_w3c_result_id = %s", (result_id,))
                # Šifrarnik vrsta grešaka (ADR 0095): nova vrsta
                # upisuje se automatski, greška se veže na nju.
                vrste_cache = {}
                redovi = []
                for vrsta, poruka, resource_url in poruke:
                    poruka_tekst = cisti_tekst(poruka.get("message", ""))
                    kljuc = (vrsta, _tip(poruka),
                             w3c_greske.normaliziraj_poruku(poruka_tekst))
                    if kljuc not in vrste_cache:
                        vrste_cache[kljuc] = w3c_greske.osiguraj_vrstu(
                            conn, vrsta, _tip(poruka), poruka_tekst)
                    redovi.append(
                        (result_id, page_id, vrsta, _tip(poruka),
                         cisti_tekst(poruka.get("subType")), poruka_tekst,
                         poruka.get("lastLine"), poruka.get("lastColumn"),
                         cisti_tekst((poruka.get("extract") or "")[:500]),
                         cisti_tekst(resource_url), vrste_cache[kljuc]))
                cur.executemany(
                    "INSERT INTO page_w3c_error (page_w3c_result_id, page_id, "
                    "kind, type, subtype, message, line_no, column_no, "
                    "extract, resource_url, error_type_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", redovi)
                ukupno_gresaka += len(poruke)
                cur.execute(
                    "INSERT INTO page_technical_metrics (page_id, w3c_html_valid, "
                    "w3c_html_errors, w3c_css_errors) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (page_id) DO UPDATE SET "
                    "w3c_html_valid=EXCLUDED.w3c_html_valid, "
                    "w3c_html_errors=EXCLUDED.w3c_html_errors, "
                    "w3c_css_errors=EXCLUDED.w3c_css_errors",
                    (page_id, broj[("html", "error")] == 0,
                     broj[("html", "error")], broj[("css", "error")]))
                obradjeno += 1
            # Commit po stranici: jedna loša stranica ne poništava batch.
            conn.commit()
        except Exception as greska:
            conn.rollback()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO page_w3c_result (page_id, tool, "
                        "tool_version, html_valid, css_valid, error, "
                        "checked_at) VALUES (%s,'vnu','',NULL,NULL,%s,"
                        "CURRENT_TIMESTAMP) "
                        "ON CONFLICT (page_id, tool, tool_version) "
                        "DO UPDATE SET error=EXCLUDED.error, "
                        "checked_at=CURRENT_TIMESTAMP",
                        (page_id, cisti_tekst(str(greska)[:500])))
                conn.commit()
                obradjeno += 1
            except Exception:
                conn.rollback()
            print(f"W3C stranica {page_id} greška zapisana: {greska}",
                  flush=True)
    return {"stranice": obradjeno, "css_datoteke": len(css_datoteke),
            "poruke_ukupno": ukupno_gresaka, "vnu": verzija}


def main_iz_pobiranja(limit=25):
    import psycopg
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Nedostaje DATABASE_URL.", file=sys.stderr)
        return 0
    with psycopg.connect(url) as conn:
        mete = mete_iz_pobiranja(conn, limit)
        print(f"W3C meta iz pobiranja: {len(mete)}", flush=True)
        try:
            rez = obradi_stranice(
                conn, mete,
                obradivo=lambda cid: pobiranje_obradivo(conn, cid))
        finally:
            with conn.cursor() as cur:
                for m in mete:
                    cur.execute("SELECT pg_advisory_unlock(7103000000000 + %s)",
                                (m[0],))
    print(f"W3C gotovo iz pobiranja: {rez}", flush=True)
    return rez["stranice"]


def run_trajan(limit=25, poll_s=30, max_ciklusa=None,
               spavaj=time.sleep, obradi=None):
    """Trajni worker (ADR 0034): pun batch odmah nastavlja, inače spava."""
    obradi = obradi or (lambda: main_iz_pobiranja(limit))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        try:
            obradjeno = obradi() or 0
        except Exception as greska:
            # Worker ne pada: greška ciklusa ne smije u restart krug.
            print(f"W3C ciklus pao: {greska}", flush=True)
            obradjeno = 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main(argv=None):
    p = argparse.ArgumentParser(description="W3C validacija stranica (vnu)")
    p.add_argument("--crawling-domain-id", type=int, default=None)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--ponovi", action="store_true",
                   help="provjeri i već provjerene stranice")
    p.add_argument("--iz-pobiranja", action="store_true",
                   help="stranice pobiranja s uključenim W3C-om (ADR 0034)")
    p.add_argument("--trajni", action="store_true",
                   help="trajni worker: čeka stranice pobiranja (ADR 0034)")
    p.add_argument("--poll-seconds", type=int, default=30,
                   help="razmak provjere praznog reda (trajni worker)")
    args = p.parse_args(argv)

    if args.trajni:
        run_trajan(limit=args.limit or 25, poll_s=args.poll_seconds)
        return 0
    if args.iz_pobiranja:
        main_iz_pobiranja(args.limit or 25)
        return 0

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Nedostaje DATABASE_URL.", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            uvjeti = ["p.html_local_path IS NOT NULL", "p.status_code = 200"]
            parametri = []
            if args.crawling_domain_id:
                uvjeti.append("p.crawling_domain_id = %s")
                parametri.append(args.crawling_domain_id)
            if not args.ponovi:
                uvjeti.append(
                    "NOT EXISTS (SELECT 1 FROM page_w3c_result r "
                    "WHERE r.page_id = p.id)")
            sql = ("SELECT p.id, p.html_local_path, NULL FROM page p "
                   f"WHERE {' AND '.join(uvjeti)} ORDER BY p.id")
            if args.limit:
                sql += " LIMIT %s"
                parametri.append(args.limit)
            cur.execute(sql, parametri)
            stranice = [(r[0], r[1], r[2]) for r in cur.fetchall()
                        if r[1] and os.path.isfile(r[1])]
        if not stranice:
            print(json.dumps({"stranice": 0,
                              "poruka": "nema stranica za provjeru"}))
            return 0
        rez = obradi_stranice(conn, stranice)
    print(json.dumps(rez, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
