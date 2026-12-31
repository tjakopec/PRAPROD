"""Lighthouse i WCAG audit naslovnica uzorka (PRAPROD korak 4).

Za najnoviji snapshot svake domene iz uzorka pokreće Google Lighthouse
(Node LTS u /opt/praprod/node, paket u /opt/praprod/lighthouse, Chromium
iz Playwright instalacije /opt/praprod/ms-playwright preko CHROME_PATH)
i zapisuje u PostgreSQL tablicu praprod_lighthouse vezanu uz snapshot:
ocjene 0-100 (performance, accessibility, best-practices, SEO), metrike
LCP/CLS/TBT/FCP/SI/TTI i prekršaje pristupačnosti iz Lighthouse axe
audita (popis u jsonb stupcu wcag; wcag_broj broji samo prekršaje koji
nisu axe "best-practices" skupina, tj. vežu se uz WCAG kriterije).

Etika: domene kojima robots.txt zabranjuje pobiranje (robots_dopusteno =
false u snapshotu) NE auditiraju se; za njih se upisuje samo zapis sa
statusom 'robots-zabrana'. Identificiramo se istim User-Agentom kao
snapshot pobiranje (extra-headers). Zadane Lighthouse postavke: mobilna
emulacija i simulirano usporavanje mreže/CPU-a, kao u PageSpeed
Insights, radi usporedivosti kroz vrijeme.

Pokretanje (ffosai): trajni worker (ADR 0031) neprestano provjerava
stranice aktivnih i završenih pobiranja s uključenim Lighthouseom;
pauzirano i nacrt se ne obrađuju. Jednokratno:
    DATABASE_URL=<...> /opt/praprod/venv/bin/python scripts/lighthouse.py \
        --iz-pobiranja --trajni

Opcije: --limit N, --domena X, --ponovno, --timeout S (po domeni),
--iz-pobiranja, --trajni, --poll-seconds S.
Okruženje: DATABASE_URL, NODE_BIN (zadano /opt/praprod/node/bin/node),
LIGHTHOUSE_CLI (zadano /opt/praprod/lighthouse/node_modules/lighthouse/
cli/index.js), CHROME_PATH (zadano najnoviji Chromium iz
/opt/praprod/ms-playwright).
Idempotentno: snapshot koji već ima uspješan audit preskače se
(osim uz --ponovno); neuspjeli audit ponavlja se u sljedećem prolazu.
"""
import argparse, glob, json, os, subprocess, sys, tempfile, time
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "crawler"))
try:
    from utils.etika import USER_AGENT
except Exception:  # izvan repozitorija
    USER_AGENT = ("PRAPROD/1.0 (+https://praprod.ffos.hr; "
                  "istrazivacko pobiranje .hr domene)")

DB = os.environ.get("DATABASE_URL", "dbname=praprod_db user=praprod host=127.0.0.1")
NODE_BIN = os.environ.get("NODE_BIN", "/opt/praprod/node/bin/node")
LIGHTHOUSE_CLI = os.environ.get(
    "LIGHTHOUSE_CLI",
    "/opt/praprod/lighthouse/node_modules/lighthouse/cli/index.js")

KATEGORIJE = {"performance": "performance",
              "accessibility": "accessibility",
              "best-practices": "best_practices",
              "seo": "seo"}
METRIKE = {"largest-contentful-paint": "lcp_ms",
           "cumulative-layout-shift": "cls",
           "total-blocking-time": "tbt_ms",
           "first-contentful-paint": "fcp_ms",
           "speed-index": "si_ms",
           "interactive": "tti_ms"}

SHEMA = """CREATE TABLE IF NOT EXISTS praprod_lighthouse(
    id bigserial PRIMARY KEY, snapshot_id bigint, ts timestamptz NOT NULL,
    domena text, url text, status text, final_url text,
    performance int, accessibility int, best_practices int, seo int,
    lcp_ms double precision, cls double precision,
    tbt_ms double precision, fcp_ms double precision,
    si_ms double precision, tti_ms double precision,
    wcag jsonb, wcag_broj int, lighthouse_verzija text,
    greska text, trajanje_ms int,
    UNIQUE(snapshot_id))"""


def pronadi_chrome(okruzenje=None):
    """CHROME_PATH iz okruženja ili najnoviji Playwright Chromium."""
    okruzenje = os.environ if okruzenje is None else okruzenje
    if okruzenje.get("CHROME_PATH"):
        return okruzenje["CHROME_PATH"]
    kandidati = sorted(glob.glob(
        "/opt/praprod/ms-playwright/chromium-*/chrome-linux64/chrome"))
    return kandidati[-1] if kandidati else ""


def odaberi_mete(redovi, postojece, ponovno=False):
    """Iz najnovijih snapshotova odluči što raditi po domeni.

    redovi: najnoviji snapshot po domeni; postojece: {snapshot_id: audit}.
    Vraća popis (red, akcija), akcija: robots | audit | preskoci.
    """
    mete = []
    for r in redovi:
        if not r.get("robots_dopusteno", True):
            mete.append((r, "robots"))
            continue
        s = postojece.get(r.get("id"))
        if s and s.get("status") == "ok" and not ponovno:
            mete.append((r, "preskoci"))
        else:
            mete.append((r, "audit"))
    return mete


def wcag_preksaji(lhr):
    """Neuspjeli axe auditi pristupačnosti iz Lighthouse izvješća.

    Vraća popis {id, naslov, skupina, broj_elemenata}. Ručne provjere
    (score None) ne ulaze; skupina a11y-best-practices označena je
    posebno jer se ne veže izravno uz WCAG kriterij.
    """
    kategorija = (lhr.get("categories") or {}).get("accessibility") or {}
    auditi = lhr.get("audits") or {}
    preksaji = []
    for ref in kategorija.get("auditRefs") or []:
        audit = auditi.get(ref.get("id")) or {}
        ocjena = audit.get("score")
        if ocjena is None or ocjena >= 1:
            continue
        if audit.get("scoreDisplayMode") in ("manual", "notApplicable",
                                             "informative"):
            continue
        detalji = audit.get("details") or {}
        preksaji.append({
            "id": ref.get("id"),
            "naslov": audit.get("title") or ref.get("id"),
            "skupina": ref.get("group") or "",
            "broj_elemenata": len(detalji.get("items") or []),
        })
    return preksaji


def izvuci_rezultate(lhr):
    """Ocjene, metrike i WCAG prekršaji iz Lighthouse JSON izvješća."""
    kategorije = lhr.get("categories") or {}
    auditi = lhr.get("audits") or {}
    rez = {"final_url": lhr.get("finalUrl") or lhr.get("requestedUrl") or "",
           "lighthouse_verzija": lhr.get("lighthouseVersion") or ""}
    for kljuc, polje in KATEGORIJE.items():
        ocjena = (kategorije.get(kljuc) or {}).get("score")
        rez[polje] = round(ocjena * 100) if ocjena is not None else None
    for kljuc, polje in METRIKE.items():
        rez[polje] = (auditi.get(kljuc) or {}).get("numericValue")
    rez["wcag"] = wcag_preksaji(lhr)
    rez["wcag_broj"] = sum(1 for p in rez["wcag"]
                           if p["skupina"] != "a11y-best-practices")
    greska = lhr.get("runtimeError") or {}
    rez["runtime_greska"] = (f"{greska.get('code', '')}: "
                             f"{greska.get('message', '')}").strip(": ")
    return rez


def naredba(url, izlazna_datoteka):
    """Naredba za Lighthouse CLI (JSON u datoteku, ne na stdout: pri
    runtime grešci Lighthouse odreže veliki JSON na stdoutu)."""
    return [NODE_BIN, LIGHTHOUSE_CLI, url,
            "--quiet", "--output=json",
            f"--output-path={izlazna_datoteka}",
            "--only-categories=" + ",".join(KATEGORIJE),
            "--chrome-flags=--headless=new --no-sandbox --disable-gpu "
            "--disable-dev-shm-usage",
            "--max-wait-for-load=45000",
            "--extra-headers=" + json.dumps({"User-Agent": USER_AGENT})]


def pokreni_lighthouse(url, timeout=180):
    """Audit jednog URL-a; vraća dict iz izvuci_rezultate ili diže grešku."""
    okruzenje = dict(os.environ)
    okruzenje["CHROME_PATH"] = pronadi_chrome()
    okruzenje["PATH"] = (os.path.dirname(NODE_BIN) + os.pathsep
                         + okruzenje.get("PATH", ""))
    with tempfile.NamedTemporaryFile(
            suffix=".json", prefix="praprod-lighthouse-",
            delete=False) as datoteka:
        putanja = datoteka.name
    try:
        rezultat = subprocess.run(naredba(url, putanja),
                                  capture_output=True, text=True,
                                  timeout=timeout, env=okruzenje)
        try:
            with open(putanja, encoding="utf-8") as f:
                izvjesce = json.load(f)
        except Exception:
            raise RuntimeError(
                f"Lighthouse nije dao JSON (kod {rezultat.returncode}): "
                f"{(rezultat.stderr or rezultat.stdout or '')[:400]}")
    finally:
        try:
            os.unlink(putanja)
        except OSError:
            pass
    rez = izvuci_rezultate(izvjesce)
    if rez["runtime_greska"] and rez["performance"] is None:
        raise RuntimeError(f"Lighthouse runtimeError {rez['runtime_greska']}")
    return rez


def upisi(conn, r, status, rez=None, greska="", trajanje_ms=None):
    rez = rez or {}
    conn.execute(
        """INSERT INTO praprod_lighthouse(snapshot_id,ts,domena,url,status,
           final_url,performance,accessibility,best_practices,seo,lcp_ms,
           cls,tbt_ms,fcp_ms,si_ms,tti_ms,wcag,wcag_broj,
           lighthouse_verzija,greska,trajanje_ms,page_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
           %s,%s,%s,(SELECT page_id FROM praprod_snapshot WHERE id=%s))
           ON CONFLICT (snapshot_id) DO UPDATE SET ts=EXCLUDED.ts,
           status=EXCLUDED.status, final_url=EXCLUDED.final_url,
           performance=EXCLUDED.performance,
           accessibility=EXCLUDED.accessibility,
           best_practices=EXCLUDED.best_practices, seo=EXCLUDED.seo,
           lcp_ms=EXCLUDED.lcp_ms, cls=EXCLUDED.cls,
           tbt_ms=EXCLUDED.tbt_ms, fcp_ms=EXCLUDED.fcp_ms,
           si_ms=EXCLUDED.si_ms, tti_ms=EXCLUDED.tti_ms,
           wcag=EXCLUDED.wcag, wcag_broj=EXCLUDED.wcag_broj,
           lighthouse_verzija=EXCLUDED.lighthouse_verzija,
           greska=EXCLUDED.greska, trajanje_ms=EXCLUDED.trajanje_ms, page_id=EXCLUDED.page_id""",
        (r["id"], datetime.now(timezone.utc), r["domena"], r["url"], status,
         rez.get("final_url", ""), rez.get("performance"),
         rez.get("accessibility"), rez.get("best_practices"),
         rez.get("seo"), rez.get("lcp_ms"), rez.get("cls"),
         rez.get("tbt_ms"), rez.get("fcp_ms"), rez.get("si_ms"),
         rez.get("tti_ms"),
         json.dumps(rez["wcag"], ensure_ascii=False)
         if rez.get("wcag") is not None else None,
         rez.get("wcag_broj"), rez.get("lighthouse_verzija", ""),
         greska, trajanje_ms, r["id"]))


def mete_iz_pobiranja(conn, limit=0):
    """Stranice pobiranja s uključenim Lighthouseom (ADR 0019); opseg
    naslovnice = razina 1, sve = sve stranice. Bez postojećeg rezultata."""
    sql = """SELECT p.id AS page_id, p.url, d.domainname AS domena,
                    c.id AS crawling_id
             FROM page p
             JOIN crawling_domain cd ON cd.id = p.crawling_domain_id
             JOIN crawling c ON c.id = cd.crawling_id AND c.job_lighthouse AND c.status NOT IN ('paused','draft')
             JOIN domain_history dh ON dh.id = cd.domain_history_id
             JOIN domains d ON d.id = dh.domain_id
             WHERE p.status_code = 200 AND p.robots_allowed
               AND (c.lighthouse_scope = 'sve' OR p.level = 1)
               AND NOT EXISTS (SELECT 1 FROM praprod_lighthouse l
                               WHERE l.page_id = p.id AND l.status = 'ok')
               AND NOT EXISTS (SELECT 1 FROM praprod_lighthouse l
                               WHERE l.page_id = p.id AND l.status = 'greska'
                                 AND l.ts > now() - interval '1 hour')
             ORDER BY cd.crawling_id, p.id"""
    if limit:
        # Preuzimanje posla advisory lockom (ADR 0063).
        sql = (f"SELECT * FROM ({sql} LIMIT {int(limit) * 8}) k "
               "WHERE pg_try_advisory_lock(7102000000000 + k.page_id) "
               f"LIMIT {int(limit)}")
    return conn.execute(sql).fetchall()


def otkljucaj(conn, mete):
    for r in mete:
        conn.execute("SELECT pg_advisory_unlock(7102000000000 + %s)", (r["page_id"],))


def pobiranje_obradivo(conn, crawling_id):
    """Pauza/nacrt i isključena vrsta zaustavljaju i posao u tijeku."""
    red = conn.execute(
        "SELECT status, job_lighthouse FROM crawling WHERE id = %s",
        (crawling_id,)).fetchone()
    return bool(red and red["job_lighthouse"]
                and red["status"] not in ("paused", "draft"))


def upisi_stranicu(conn, r, status, rez=None, greska="", trajanje_ms=None):
    rez = rez or {}
    conn.execute(
        """INSERT INTO praprod_lighthouse(snapshot_id,ts,domena,url,status,
           final_url,performance,accessibility,best_practices,seo,lcp_ms,
           cls,tbt_ms,fcp_ms,si_ms,tti_ms,wcag,wcag_broj,
           lighthouse_verzija,greska,trajanje_ms,page_id)
           VALUES (NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
           %s,%s,%s,%s)""",
        (datetime.now(timezone.utc), r["domena"], r["url"], status,
         rez.get("final_url", ""), rez.get("performance"),
         rez.get("accessibility"), rez.get("best_practices"),
         rez.get("seo"), rez.get("lcp_ms"), rez.get("cls"),
         rez.get("tbt_ms"), rez.get("fcp_ms"), rez.get("si_ms"),
         rez.get("tti_ms"),
         json.dumps(rez["wcag"], ensure_ascii=False)
         if rez.get("wcag") is not None else None,
         rez.get("wcag_broj"), rez.get("lighthouse_verzija", ""),
         greska, trajanje_ms, r["page_id"]))


def main_iz_pobiranja(limit=0, timeout=180):
    import psycopg
    from psycopg.rows import dict_row
    broj = {"ok": 0, "greska": 0}
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        conn.execute(SHEMA)
        mete = mete_iz_pobiranja(conn, limit)
        print(f"meta iz pobiranja: {len(mete)}", flush=True)
        try:
            return _obradi_mete(conn, mete, timeout, broj)
        finally:
            otkljucaj(conn, mete)


def _obradi_mete(conn, mete, timeout, broj):
    for r in mete:
        if not pobiranje_obradivo(conn, r["crawling_id"]):
            print(f"preskačem {r['url']}: pobiranje pauzirano, "
                  "u nacrtu ili je Lighthouse isključen", flush=True)
            continue
        pocetak = time.time()
        try:
            rez = pokreni_lighthouse(r["url"], timeout=timeout)
            upisi_stranicu(conn, r, "ok", rez,
                           greska=rez["runtime_greska"][:500],
                           trajanje_ms=int(
                               (time.time() - pocetak) * 1000))
            broj["ok"] += 1
        except Exception as ex:
            upisi_stranicu(conn, r, "greska", greska=str(ex)[:500],
                           trajanje_ms=int(
                               (time.time() - pocetak) * 1000))
            broj["greska"] += 1
        conn.commit()
    print(f"gotovo iz pobiranja: {broj}", flush=True)
    return broj["ok"] + broj["greska"]


def run_trajan(limit=5, poll_s=30, timeout=180, max_ciklusa=None,
               spavaj=time.sleep, obradi=None):
    """Trajni worker (ADR 0031): pun batch odmah nastavlja, inače spava."""
    obradi = obradi or (lambda: main_iz_pobiranja(limit, timeout))
    ukupno = ciklusi = 0
    while max_ciklusa is None or ciklusi < max_ciklusa:
        ciklusi += 1
        obradjeno = obradi() or 0
        ukupno += obradjeno
        if limit and obradjeno >= limit:
            continue
        if max_ciklusa is None or ciklusi < max_ciklusa:
            spavaj(poll_s)
    return ukupno


def main():
    ap = argparse.ArgumentParser(description="Lighthouse i WCAG audit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--domena", default="")
    ap.add_argument("--ponovno", action="store_true",
                    help="ponovno auditiraj i ono što već postoji")
    ap.add_argument("--timeout", type=int, default=180,
                    help="najdulje trajanje audita jedne domene (s)")
    ap.add_argument("--iz-pobiranja", action="store_true",
                    help="stranice pobiranja s uključenim Lighthouseom (ADR 0019)")
    ap.add_argument("--trajni", action="store_true",
                    help="trajni worker: čeka stranice pobiranja (ADR 0031)")
    ap.add_argument("--poll-seconds", type=int, default=30,
                    help="razmak provjere praznog reda (trajni worker)")
    args = ap.parse_args()
    if args.trajni:
        run_trajan(limit=args.limit or 5, poll_s=args.poll_seconds,
                   timeout=args.timeout)
        return
    if args.iz_pobiranja:
        main_iz_pobiranja(args.limit, args.timeout)
        return

    import psycopg
    from psycopg.rows import dict_row
    broj = {"ok": 0, "robots": 0, "greska": 0, "preskoceno": 0}

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        conn.execute(SHEMA)
        redovi = conn.execute(
            """SELECT DISTINCT ON (domena) id,ts,domena,url,status,
               robots_dopusteno FROM praprod_snapshot
               ORDER BY domena, ts DESC, id DESC""").fetchall()
        postojece = {s["snapshot_id"]: s for s in conn.execute(
            "SELECT snapshot_id,status FROM praprod_lighthouse").fetchall()}
        mete = odaberi_mete(redovi, postojece, args.ponovno)
        if args.domena:
            mete = [(r, a) for r, a in mete if r["domena"] == args.domena]
        if args.limit:
            mete = mete[:args.limit]
        print(f"meta: {len(mete)} (od {len(redovi)} domena), "
              f"chrome {pronadi_chrome()}", flush=True)

        for r, akcija in mete:
            pocetak = time.time()
            if akcija == "preskoci":
                broj["preskoceno"] += 1
                continue
            if akcija == "robots":
                upisi(conn, r, "robots-zabrana",
                      greska="robots.txt zabranjuje pobiranje")
                conn.commit(); broj["robots"] += 1
                print(f"{r['domena']}: robots-zabrana, ne auditiram",
                      flush=True)
                continue
            try:
                rez = pokreni_lighthouse(r["url"], timeout=args.timeout)
            except Exception as ex:
                upisi(conn, r, "greska", greska=str(ex)[:500],
                      trajanje_ms=int((time.time() - pocetak) * 1000))
                conn.commit(); broj["greska"] += 1
                print(f"{r['domena']}: GREŠKA {str(ex)[:160]}", flush=True)
                continue
            upisi(conn, r, "ok", rez,
                  greska=rez["runtime_greska"][:500],
                  trajanje_ms=int((time.time() - pocetak) * 1000))
            conn.commit(); broj["ok"] += 1
            print(f"{r['domena']}: performance {rez['performance']}, "
                  f"accessibility {rez['accessibility']}, "
                  f"best-practices {rez['best_practices']}, "
                  f"SEO {rez['seo']}, WCAG prekršaja {rez['wcag_broj']} "
                  f"({time.time() - pocetak:.0f} s)", flush=True)
    print(f"gotovo: auditirano {broj['ok']}, "
          f"robots-zabrana {broj['robots']}, grešaka {broj['greska']}, "
          f"preskočeno {broj['preskoceno']}", flush=True)


if __name__ == "__main__":
    main()
